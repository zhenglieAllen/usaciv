"""Wikidata：中国的港口、机场、铁路车站（名称、坐标、连接线路）。

The document
------------
Wikidata (CC0) holds, for every airport, port and railway station of China:

    the Chinese label (zh / zh-hans),
    the coordinates (P625),
    the IATA code of an airport (P239),
    the connecting lines of a railway station (P81).

This module asks for those items and reads them into a tidy interim file.

The transport
-------------
The MediaWiki API of wikidata.org is not reachable from every network — from
the network this pipeline runs in it times out — so the items are read from a
**public SPARQL mirror of the Wikidata RDF dump**:

    https://wikidata.demo.openlinksw.com/sparql

The mirror serves the same RDF as wikidata.org (Wikidata's own dumps are
public and CC0), and it answers SPARQL, which asks the question directly: the
stations that state the most connecting lines, with their names and their
coordinates, come back in one query, already ranked.

Every query is written next to its answer in `data/raw/wikidata_poi/` (the
`.rq` file is the query, the `.json` file is the answer), so a number on the
map can be traced back to the exact query that produced it — and so a later
run can answer a new question about the same items without asking again.

Why the queries are written the way they are
--------------------------------------------
Every query names the country (P17 = 中国, Q148) and asks for coordinates
(P625), so only items that really sit in China and really have a position
come back:

    ports     P31 = Q44782   港口
    airports  P31 = Q1248784 机场  (plus everything with an ICAO code, P238)
    stations  P31 = Q55488   铁路车站, and only those that state their
              connecting lines (P81) — a station without a connecting line
              cannot be a hub, and the hub rule needs the lines.

A label is taken from `zh-hans` (simplified) and, when that is missing, from
`zh`; a line or station without a Chinese label still counts, it just has no
name to show.

What this module does not do
----------------------------
It does not decide which port is a hub, which airport is large, or which
station is a railway hub: that is the builders' job, and it is done by rules
over the figures that are recorded here.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from ..core import fetch
from ..core.source import Source, SourceInfo

#: The public SPARQL mirror of the Wikidata RDF dump.
ENDPOINT = "https://wikidata.demo.openlinksw.com/sparql"

UA = {
    "User-Agent": "ChinaCivPipeline/1.0 (research; open data pipeline)",
    "Accept": "application/sparql-results+json",
}

#: The namespaces of the Wikidata RDF.
P = "http://www.wikidata.org/prop/direct/"
E = "http://www.wikidata.org/entity/"
L = "http://www.w3.org/2000/01/rdf-schema#label"

#: The country every item must belong to.
Q_CHINA = "Q148"

#: The label of an item: simplified Chinese first, then the general Chinese
#: label (which may be traditional).
_LABEL_OPT = f"""OPTIONAL {{ ?item <{L}> ?lh . FILTER(lang(?lh) = "zh-hans") }}
  OPTIONAL {{ ?item <{L}> ?lz . FILTER(lang(?lz) = "zh") FILTER(!BOUND(?lh)) }}
  BIND(COALESCE(?lh, ?lz) AS ?label)"""

#: The query for the ports of China: name and position.
QUERY_PORTS = f"""SELECT ?port ?label ?coord WHERE {{
  ?port <{P}P31> <{E}Q44782> ;
        <{P}P17> <{E}{Q_CHINA}> ;
        <{P}P625> ?coord .
  {_LABEL_OPT.replace('?item', '?port')}
}}"""

#: The query for the airports of China: name, position and IATA code.
QUERY_AIRPORTS = f"""SELECT ?airport ?label ?iata ?coord WHERE {{
  {{ ?airport <{P}P31> <{E}Q1248784> }}
  UNION
  {{ ?airport <{P}P238> ?icao }}
  ?airport <{P}P17> <{E}{Q_CHINA}> ;
           <{P}P625> ?coord .
  OPTIONAL {{ ?airport <{P}P239> ?iata }}
  {_LABEL_OPT.replace('?item', '?airport')}
}}"""

#: The query for the railway stations that state connecting lines (P81), with
#: the number of those lines and their names.
QUERY_HUBS = f"""SELECT ?station ?label ?n ?coord (GROUP_CONCAT(DISTINCT ?lineLabel; separator="|") AS ?lines) WHERE {{
  {{
    SELECT ?station (COUNT(DISTINCT ?line) AS ?n) WHERE {{
      ?station <{P}P31>/<{P}P279>* <{E}Q55488> ;
                <{P}P17> <{E}{Q_CHINA}> ;
                <{P}P81> ?line .
    }}
    GROUP BY ?station
  }}
  ?station <{P}P81> ?line .
  ?station <{P}P625> ?coord .
  OPTIONAL {{ ?line <{L}> ?lineH . FILTER(lang(?lineH) = "zh-hans") }}
  OPTIONAL {{ ?line <{L}> ?lineZ . FILTER(lang(?lineZ) = "zh") FILTER(!BOUND(?lineH)) }}
  BIND(COALESCE(?lineH, ?lineZ) AS ?lineLabel)
  {_LABEL_OPT.replace('?item', '?station')}
}}
GROUP BY ?station ?label ?n ?coord
ORDER BY DESC(?n)
LIMIT 300"""

#: The three queries, by the file they are stored under.
QUERIES = {
    "ports": QUERY_PORTS,
    "airports": QUERY_AIRPORTS,
    "stations": QUERY_HUBS,
}

#: How many times one query is tried before it is given up.
TRIES = 5


def _ask(query: str) -> dict:
    """One SPARQL query, as the endpoint's JSON answer."""
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    last: Exception | None = None
    for n in range(1, TRIES + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=600) as resp:
                payload = resp.read()
            return json.loads(payload.decode("utf-8"))
        except Exception as exc:  # the mirror is a public service: it drops connections
            last = exc
            if n == TRIES:
                break
            wait = min(30, 5 * n)
            print(f"      retry {n} after {wait}s ({exc})")
            time.sleep(wait)
    raise RuntimeError(f"the Wikidata mirror did not answer: {last}")


def _qid(uri: str) -> str:
    """The QID of an entity URI ("…/entity/Q42" → "Q42")."""
    return (uri or "").rstrip("/").rsplit("/", 1)[-1]


def _point(wkt: str) -> list[float] | None:
    """A WKT point as [lon, lat] ("POINT(121.8 31.1)" → [121.8, 31.1])."""
    if not wkt:
        return None
    text = wkt.strip()
    if not text.upper().startswith("POINT"):
        return None
    inner = text[text.find("(") + 1 : text.rfind(")")]
    parts = inner.replace(",", " ").split()
    if len(parts) < 2:
        return None
    try:
        return [round(float(parts[0]), 5), round(float(parts[1]), 5)]
    except ValueError:
        return None


def _value(row: dict, key: str) -> str | None:
    """The value of one binding of a SPARQL answer."""
    got = row.get(key)
    if not got:
        return None
    value = got.get("value")
    return value if isinstance(value, str) and value else None


def _rows(bindings: list[dict]) -> list[dict]:
    """The answer of a query, as plain rows."""
    return [row for row in (bindings or []) if isinstance(row, dict)]


def tidy_port(row: dict) -> dict | None:
    """A port of the answer: name and position."""
    lonlat = _point(_value(row, "coord") or "")
    if not lonlat:
        return None
    return {
        "qid": _qid(_value(row, "port") or ""),
        "name": _value(row, "label"),
        "lonlat": lonlat,
        "kind": "ports",
    }


def tidy_airport(row: dict) -> dict | None:
    """An airport of the answer: name, position and IATA code."""
    lonlat = _point(_value(row, "coord") or "")
    if not lonlat:
        return None
    return {
        "qid": _qid(_value(row, "airport") or ""),
        "name": _value(row, "label"),
        "iata": _value(row, "iata"),
        "lonlat": lonlat,
        "kind": "airports",
    }


def tidy_station(row: dict) -> dict | None:
    """A railway station of the answer: name, position and its connecting lines."""
    lonlat = _point(_value(row, "coord") or "")
    if not lonlat:
        return None
    names = [n for n in (_value(row, "lines") or "").split("|") if n]
    qid = _qid(_value(row, "station") or "")
    count = _value(row, "n")
    try:
        line_count = int(count) if count is not None else len(names)
    except ValueError:
        line_count = len(names)
    return {
        "qid": qid,
        "name": _value(row, "label"),
        "lonlat": lonlat,
        "kind": "stations",
        "lines": names,
        "line_count": line_count,
    }


def _dedupe(records: list[dict]) -> list[dict]:
    """One record per place.

    The airport query unions two ways of finding an airport — its class and
    its ICAO code — so an airport that has both comes back twice. Two records
    for one place would look like an ambiguous name to the join in the
    builder, so they are folded into one here (the second row fills in what
    the first one lacks, e.g. the IATA code).
    """
    out: dict[str, dict] = {}
    for rec in records:
        key = rec.get("qid")
        if not key:
            continue
        old = out.get(key)
        if old is None:
            out[key] = rec
            continue
        for field, value in rec.items():
            if value is not None and old.get(field) is None:
                old[field] = value
    return list(out.values())


class WikidataPoi(Source):
    """港口 / 机场 / 铁路车站的维基数据条目。"""

    info = SourceInfo(
        id="wikidata_poi",
        title="Wikidata：中国的港口、机场、铁路车站（名称、坐标、连接线路）",
        publisher="Wikidata / Wikimedia Foundation",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0（公有领域）",
        description=(
            "Wikidata（CC0）里的中国港口（P31=Q44782）、机场（P31=Q1248784 或有 ICAO 代码）、"
            "铁路车站（P31=Q55488 且声明了 P81 连接线路），读取其中文标签、坐标、IATA 代码与连接线路。"
            "取数经公共 SPARQL 镜像（wikidata.demo.openlinksw.com，即维基数据 RDF 转储的公开镜像）完成，"
            "查询语句与答复分别存档于 data/raw/wikidata_poi/。"
        ),
        used_for=["港口位置", "机场位置", "铁路枢纽识别", "中文地名对照"],
    )

    def fetch(self, force: bool = False) -> None:
        for kind, query in QUERIES.items():
            self._fetch_query(kind, query, force=force)

    # -- the raw answers -------------------------------------------------

    def _fetch_query(self, kind: str, query: str, force: bool = False) -> None:
        """One query: the query text and the answer, both kept."""
        url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
        self._keep_query(kind, query, url)

        def attempt(tmp):
            answer = _ask(query)
            payload = json.dumps(answer, ensure_ascii=False, sort_keys=True).encode("utf-8")
            tmp.write_bytes(payload)
            return hashlib.sha256(payload).hexdigest(), len(payload)

        fetch.download_via(self.id, url, f"{kind}.json", attempt, force=force, extra={"kind": kind})

    def _keep_query(self, kind: str, query: str, url: str) -> None:
        """Write the query next to its answer, and cite it in the manifest.

        The query is part of the provenance: the Almanac lists it beside the
        answer, so a number on the map can be traced back to the exact
        question that produced it.
        """
        rel = f"{kind}.rq"
        path = self.raw_dir / rel
        text = query.encode("utf-8")
        digest = hashlib.sha256(text).hexdigest()
        changed = not path.exists() or path.read_bytes() != text
        if changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text)
        manifest = fetch.read_manifest(self.id)
        entry = manifest.get(rel)
        if changed or not entry or entry.get("sha256") != digest:
            manifest[rel] = {
                "url": url,
                "sha256": digest,
                "bytes": len(text),
                "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "kind": kind,
                "note": "the query this answer answers",
            }
            fetch.atomic_write_text(
                fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True)
            )

    # -- the tidy records ------------------------------------------------

    def process(self) -> dict:
        out: dict = {
            "vintage": "Wikidata（经公共 SPARQL 镜像读取）",
            # The day the snapshot was read: a Wikidata statement carries no
            # statistical year, so the snapshot day is the year the figure
            # belongs to.
            "retrieved": datetime.now(timezone.utc).date().isoformat(),
            "source": "Wikidata / Wikimedia Foundation（CC0 1.0），经公共 SPARQL 镜像读取",
            "url": ENDPOINT,
            "_files": [],
        }
        for kind in ("ports", "airports", "stations"):
            path = self.raw_dir / f"{kind}.json"
            if not path.exists():
                raise FileNotFoundError(f"{path} is missing — run: python3 -m pipeline fetch wikidata_poi")
            answer = json.loads(path.read_text(encoding="utf-8"))
            rows = _rows(answer.get("results", {}).get("bindings", []))
            if kind == "ports":
                out["ports"] = _dedupe([r for r in (tidy_port(x) for x in rows) if r])
            elif kind == "airports":
                out["airports"] = _dedupe([r for r in (tidy_airport(x) for x in rows) if r])
            else:
                out["stations"] = _dedupe([r for r in (tidy_station(x) for x in rows) if r])
            out["_files"].append(f"{kind}.json")
            out["_files"].append(f"{kind}.rq")
        print(
            f"    {len(out['ports'])} ports, {len(out['airports'])} airports, "
            f"{len(out['stations'])} stations with connecting lines"
        )
        return out

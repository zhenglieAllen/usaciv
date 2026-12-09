"""poi.json — 港口、机场、铁路枢纽：地图上的三个兴趣点图层。

The three layers
----------------
* **港口** — the ports the 交通运输部 names in 《全国港口与航道布局规划》, with the
  cargo they handled in 2024 (货物吞吐量、外贸货物吞吐量、集装箱吞吐量).
* **机场** — every airport the 中国民用航空局 published a 2025 figure for
  (旅客吞吐量、货邮吞吐量、起降架次), and whether the CAAC lists it as a hub.
* **铁路枢纽** — the railway stations that state the most connecting lines in
  Wikidata (P81); a hub is a station with many lines, counted, not chosen.

Where a place stands
--------------------
The place itself comes from Wikidata (coordinates + Chinese name); the rules
for joining the official tables to those coordinates are in this module, and
every record says which rule placed it:

* ``wikidata``     — the coordinates of the Wikidata item;
* ``city_centroid``— no item was found, so the place is drawn at the centre of
  the city it belongs to (approximate, and said so in the tooltip).

A place that cannot be placed at all keeps its statistics and gets no
coordinates: it is drawn nowhere, and it is not invented.

Sizes
-----
The symbol size is a **display rank**, computed by the thresholds in
`pipeline/config/poi.json` from the published figures (cargo for a port,
passengers for an airport, connecting lines for a station). The thresholds are
a rule of this project, not an official classification, and the tooltip says
so; the CAAC's own hub list is a separate fact and is reported separately.
"""

from __future__ import annotations

from collections import Counter

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.airports import province_map
from ..core.stats import load_config
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "china_admin", "china_admin_county", "mot_ports", "caac_airports", "wikidata_poi"]
PRODUCES = ["poi.json"]

#: The suffixes an administrative name may carry (大连市 → 大连).
_PLACE_SUFFIX = ("特别行政区", "维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "自治州", "自治县", "地区", "盟", "市", "县", "区")

#: The qualifiers the transport ministry prints after a port's name.
_PORT_QUALIFIERS = (
    ("(沿海)", "沿海"),
    ("（沿海）", "沿海"),
    ("(沿江)", "沿江"),
    ("（沿江）", "沿江"),
    ("内河", "内河"),
)

#: The suffixes of a Chinese airport's name.
_AIRPORT_SUFFIX = ("国际机场", "通航机场", "通用机场", "机场")

#: The suffixes of a Chinese port's name.
_PORT_SUFFIX = ("港区", "港")


def _norm_place(name: str) -> str:
    """An administrative name without its suffix (大连市 → 大连)."""
    n = (name or "").strip()
    for suf in _PLACE_SUFFIX:
        if n.endswith(suf) and len(n) > len(suf):
            return n[: -len(suf)]
    return n


def _place_index(admin: dict) -> dict[str, list[tuple[dict, list[float]]]]:
    """City and province names → the region and its centre point."""
    idx: dict[str, list[tuple[dict, list[float]]]] = {}
    for r in admin["regions"]:
        if r.get("level") not in ("prefecture", "province"):
            continue
        centre = r.get("centroid") or r.get("center")
        if not centre:
            continue
        names = {r["name"], _norm_place(r["name"])}
        if r.get("short"):
            names.add(r["short"])
        for n in names:
            idx.setdefault(n, []).append((r, centre))
    return idx


def _port_core(name: str) -> tuple[str, str | None]:
    """The bare name of a port and the qualifier the table prints with it."""
    n = (name or "").strip()
    for suffix, label in _PORT_QUALIFIERS:
        if n.endswith(suffix):
            return n[: -len(suffix)].strip(), label
    return n, None


def _port_candidates(core: str) -> list[str]:
    """The Wikidata names a port may carry, most specific first."""
    if core.endswith(_PORT_SUFFIX):
        return [core, core + "区", core[:-1]]
    return [core + "港", core + "港区", core]


def _port_name(core: str, qualifier: str | None, matched: str | None = None) -> str:
    """The name a port carries on the map.

    The table lists 南通 twice — once for the sea port (沿海) and once for the
    river port (沿江) — and both find the same Wikidata item, so the two must
    not end up with the same name.
    """
    if qualifier and qualifier != "沿海":
        if not matched or qualifier not in matched:
            return f"{core}{'内河' if qualifier in ('沿江', '内河') else ''}港"
    return matched or f"{core}港"


def _port_index(ports: list[dict]) -> dict[str, list[dict]]:
    """Every Wikidata port under the names it may be found by."""
    idx: dict[str, list[dict]] = {}
    for p in ports:
        name = (p.get("name") or "").strip()
        if not name:
            continue
        keys = {name}
        for suf in _PORT_SUFFIX:
            if name.endswith(suf):
                keys.add(name[: -len(suf)])
                keys.add(name[: -len(suf)] + "港区")
        for k in keys:
            idx.setdefault(k, []).append(p)
    return idx


def _airport_key(name: str) -> str:
    """A Chinese airport name without its 机场 suffix (上海浦东国际机场 → 上海浦东)."""
    n = (name or "").strip()
    for suf in _AIRPORT_SUFFIX:
        if n.endswith(suf):
            return n[: -len(suf)]
    return n


def _airport_index(airports: list[dict]) -> dict[str, list[dict]]:
    """Every Wikidata airport under the name it may be found by."""
    idx: dict[str, list[dict]] = {}
    for a in airports:
        key = _airport_key(a.get("name") or "")
        if key:
            idx.setdefault(key, []).append(a)
    return idx


def _one(items: list[dict]) -> dict | None:
    """The item, when the name points at exactly one."""
    return items[0] if len(items) == 1 else None


def _tier(value: float | None, tiers: list[dict], key: str) -> int | None:
    """The display tier of a figure, by the thresholds of the configuration."""
    if value is None:
        return None
    for t in tiers:
        if value >= t[key]:
            return t["tier"]
    return tiers[-1]["tier"] if tiers else None


def _hub_tier(count: int, tier_lines: list[int]) -> int:
    """The display tier of a railway station, by the line counts in the configuration."""
    for tier, threshold in enumerate(tier_lines):
        if count >= threshold:
            return tier
    return len(tier_lines)


def _land_cell(grid: HexGrid, world: dict, cell: int) -> int:
    """The cell itself if it is Chinese land, else the nearest such cell within three rings."""
    if cell >= 0 and world["owner"][cell] >= 0:
        return cell
    for radius in range(1, 4):
        seen = {cell}
        frontier = [cell] if cell >= 0 else []
        for _ in range(radius):
            nxt = []
            for c in frontier:
                for n in grid.neighbours(c):
                    if n not in seen:
                        seen.add(n)
                        nxt.append(n)
                        if world["owner"][n] >= 0:
                            return n
            frontier = nxt
    return cell


def build() -> None:
    world = load_interim("_world")
    admin = load_interim("china_admin")
    counties_src = load_interim("china_admin_county")
    mot = load_interim("mot_ports")
    caac = load_interim("caac_airports")
    wd = load_interim("wikidata_poi")
    cfg = load_config("poi")
    # 直辖市自己就是一个地级行政区（北京的机场归北京，不归它旁边的廊坊）。
    roster = load_config("city_roster").get("cities", [])
    municipalities = {c["code"] for c in roster if c.get("level") == "municipality"}

    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    places = _place_index(admin)
    county_names = {r["code"]: r.get("name") for r in counties_src["regions"]}

    provinces = world["provinces"]
    region_by_code = {r["code"]: r for r in admin["regions"]}

    def place_at(lonlat: list[float] | None) -> dict:
        """The map position of a point: its cell and the province it falls in."""
        if not lonlat:
            return {"cell": None, "x": None, "y": None, "state": None, "province": None, "prefecture": None, "county": None}
        x, y = proj(lonlat[0], lonlat[1])
        cell = _land_cell(grid, world, grid.cell_at(x, y))
        if cell < 0:
            # The point falls outside the map (or on no Chinese land at all): the
            # place keeps its statistics and is drawn nowhere.
            return {"cell": None, "x": None, "y": None, "state": None, "province": None, "prefecture": None, "county": None}
        prov_index = world["owner"][cell]
        prov_code = provinces[prov_index] if 0 <= prov_index < len(provinces) else None
        region = region_by_code.get(prov_code) if prov_code else None
        pref_index = world["prefecture"][cell]
        pref_code = world["prefectures"][pref_index] if 0 <= pref_index < len(world["prefectures"]) else None
        county_index = world.get("county", [])[cell] if world.get("county") else -1
        county_code = world["counties"][county_index] if 0 <= county_index < len(world["counties"]) else None
        return {
            "cell": cell,
            "x": round(x, 2),
            "y": round(y, 2),
            "state": (region or {}).get("abbr") or (region or {}).get("short"),
            "province": (region or {}).get("name"),
            "prefecture": pref_code,
            "county": county_code,
            "county_name": county_names.get(county_code),
        }

    def city_centre(name: str) -> list[float] | None:
        """The centre of the city with that name, if there is one."""
        for key in (name, _norm_place(name)):
            for r, centre in places.get(key, []):
                if r.get("level") == "prefecture" and not r.get("virtual"):
                    return centre
        for key in (name, _norm_place(name)):
            for r, centre in places.get(key, []):
                return centre
        return None

    # --- ports -------------------------------------------------------------------------------------

    port_idx = _port_index(wd.get("ports", []))
    port_rows = [r for r in mot.get("rows", []) if r.get("level") == "port"]
    counts = Counter(r["name"] for r in mot.get("rows", []))
    port_rows = [r for r in port_rows if counts[r["name"]] == 1]

    cargo_ranked = sorted([r for r in port_rows if r.get("cargo") is not None], key=lambda r: -r["cargo"])
    cargo_rank = {r["name"]: i + 1 for i, r in enumerate(cargo_ranked)}

    mot_records = mot.get("records", {}).get("port", {})
    ports: list[dict] = []
    for row in sorted(port_rows, key=lambda r: cargo_rank.get(r["name"], 10**6)):
        name = row["name"]
        core, qualifier = _port_core(name)
        override = cfg.get("port_locations", {}).get(core)
        match = None
        for cand in _port_candidates(core):
            hit = _one(port_idx.get(cand, []))
            if hit:
                match = hit
                break
        lonlat = match["lonlat"] if match else None
        location = "wikidata" if match else None
        note = None
        if not lonlat and override:
            lonlat = city_centre(override["city"])
            location = "city_centroid" if lonlat else None
            note = override.get("note")
        if not lonlat:
            lonlat = city_centre(core)
            location = "city_centroid" if lonlat else None
        pos = place_at(lonlat)
        metrics = dict(mot_records.get(name, {}))
        if row.get("foreign") is not None:
            metrics["port_foreign"] = {
                "value": row["foreign"],
                "unit": "万吨",
                "year": mot.get("year"),
                "source": f"{mot.get('source')}（外贸货物吞吐量）",
                "url": mot.get("url"),
                "verified": True,
            }
        if row.get("container") is not None:
            metrics["port_container"] = {
                "value": row["container"],
                "unit": "万TEU",
                "year": mot.get("year"),
                "source": f"{mot.get('source')}（集装箱吞吐量）",
                "url": mot.get("url"),
                "verified": True,
            }
        ports.append(
            {
                "id": name,
                "name": _port_name(core, qualifier, (match or {}).get("name")),
                "table_name": name,
                "type": "coastal" if row.get("section") == "沿海" else "inland",
                "qualifier": qualifier,
                "rank": cargo_rank.get(name),
                "tier": _tier(row.get("cargo"), cfg.get("port_tiers", []), "min_cargo"),
                "cell": pos["cell"],
                "x": pos["x"],
                "y": pos["y"],
                "state": pos["state"],
                "province": pos["province"],
                "prefecture": pos["prefecture"],
                "county": pos["county"],
                "county_name": pos.get("county_name"),
                "location": location,
                "location_note": note,
                "wikidata": (match or {}).get("qid"),
                "lonlat": lonlat,
                "metrics": metrics,
            }
        )

    # --- airports ----------------------------------------------------------------------------------

    airport_idx = _airport_index(wd.get("airports", []))
    airport_prov = province_map()
    airports: list[dict] = []
    for name, rec in caac.get("records", {}).items():
        city = rec.get("city") or ""
        airport = rec.get("airport") or ""
        full = f"{city}{airport}" if airport and airport != city else city
        match = _one(airport_idx.get(full, [])) or _one(airport_idx.get(airport, []))
        lonlat = match["lonlat"] if match else None
        location = "wikidata" if match else None
        if not lonlat:
            lonlat = city_centre(city)
            location = "city_centroid" if lonlat else None
        pos = place_at(lonlat)
        # 归属以 `config/airport_provinces.json` 为准：六边形的格子太粗，
        # 边界上的机场会归错（北京大兴落在河北的格子里、铜仁凤凰落在湖南的
        # 格子里），落不下格子的机场更会整个消失。格子只管位置，不管归属。
        prov_code = airport_prov.get(name)
        region = region_by_code.get(prov_code) if prov_code else None
        state = (region or {}).get("abbr") or (region or {}).get("short")
        province = (region or {}).get("name") or pos["province"]
        prefecture = pos["prefecture"]
        if prov_code:
            # 格子判的市常常是隔壁的市（铜仁凤凰落在湖南凤凰县的格子里），
            # 所以先按机场所在的城市查行政区，查不到再退回格子。
            found = None
            for key in (city, _norm_place(city)):
                for r, _centre in places.get(key, []):
                    if r.get("level") == "prefecture":
                        found = r.get("code")
                        break
                if found:
                    break
            if found:
                prefecture = found
            elif prov_code and str(pos["prefecture"] or "").startswith(str(prov_code)[:2]):
                # 格子判的市本来就在这个省里（行政区划代码的前两位就是省）。
                prefecture = pos["prefecture"]
            elif prov_code in municipalities:
                # 直辖市（北京、上海、天津、重庆）自己就是一个地级行政区。
                prefecture = prov_code
        passengers = (rec.get("passengers") or {}).get("value")
        airports.append(
            {
                "id": name,
                "name": (match or {}).get("name") or f"{city}{airport}机场",
                "short": airport or city,
                "city": city,
                "type": "airport",
                "hub": bool(rec.get("hub")),
                "tier": _tier(passengers, cfg.get("airport_tiers", []), "min_passengers"),
                "cell": pos["cell"],
                "x": pos["x"],
                "y": pos["y"],
                "state": state or pos["state"],
                "province": province,
                "prefecture": prefecture,
                "county": pos["county"],
                "county_name": pos.get("county_name"),
                "location": location,
                "iata": (match or {}).get("iata"),
                "wikidata": (match or {}).get("qid"),
                "lonlat": lonlat,
                "metrics": {
                    k: v
                    for k, v in rec.items()
                    if isinstance(v, dict) and "value" in v
                },
                "passengers_rank": rec.get("passengers_rank"),
            }
        )
    airports.sort(key=lambda a: (-(a["metrics"].get("passengers", {}).get("value") or 0), a["id"]))

    # --- railway hubs -------------------------------------------------------------------------------

    hub_cfg = cfg.get("railhub", {})
    min_lines = int(hub_cfg.get("min_lines", 4))
    max_hubs = int(hub_cfg.get("max_hubs", 80))
    #: The line counts that separate the display tiers (the biggest first).
    tier_lines = list(hub_cfg.get("tier_lines", [8, 6]))
    stations = [s for s in wd.get("stations", []) if (s.get("line_count") or 0) >= min_lines]
    stations.sort(key=lambda s: (-(s.get("line_count") or 0), s.get("qid") or ""))
    stations = stations[:max_hubs]

    def hub_tier(count: int) -> int:
        """The display tier of a station, by the thresholds in the configuration."""
        return _hub_tier(count, tier_lines)

    railhubs: list[dict] = []
    #: Wikidata carries no statistical year, so the snapshot day is the year the
    #: figure belongs to. It is recorded in the source's interim file.
    retrieved = str(wd.get("retrieved") or "")
    rail_year = int(retrieved[:4]) if retrieved[:4].isdigit() else None
    for s in stations:
        pos = place_at(s.get("lonlat"))
        line_names = [n for n in s.get("lines", []) if n]
        railhubs.append(
            {
                "id": s.get("qid"),
                "name": s.get("name") or s.get("qid"),
                "type": "railhub",
                "tier": hub_tier(s.get("line_count") or 0),
                "line_count": s.get("line_count"),
                "lines": line_names,
                "cell": pos["cell"],
                "x": pos["x"],
                "y": pos["y"],
                "state": pos["state"],
                "province": pos["province"],
                "prefecture": pos["prefecture"],
                "county": pos["county"],
                "county_name": pos.get("county_name"),
                "location": "wikidata",
                "lonlat": s.get("lonlat"),
                "metrics": {
                    "rail_lines": {
                        "value": s.get("line_count"),
                        "unit": "条",
                        "year": rail_year,
                        "source": f"Wikidata（P81 连接线路声明，{retrieved} 抓取，CC0 1.0）",
                        "url": f"https://www.wikidata.org/wiki/{s.get('qid')}",
                        "verified": True,
                    }
                },
            }
        )

    hub_rule = (
        f"铁路枢纽的判定规则：维基数据里声明的连接线路（P81）不少于 {min_lines} 条的车站，"
        f"按连接线路数从多到少取前 {max_hubs} 个；符号大小按连接线路数分 "
        f"{len(tier_lines) + 1} 档（{'、'.join('≥' + str(t) for t in tier_lines)}、其余）。"
        + (hub_cfg.get("note") or "")
    )
    data = {
        "schema": "chinaciv-poi/1",
        "lang": "zh",
        "ports": ports,
        "airports": airports,
        "railhubs": railhubs,
        "notes": cfg.get("notes", {}),
        "rules": {
            "ports": cfg.get("notes", {}).get("port_tier"),
            "airports": cfg.get("notes", {}).get("airport_tier"),
            "railhub": hub_rule,
        },
    }
    write_web("poi.json", data)

    placed_ports = sum(1 for p in ports if p["cell"] is not None)
    placed_air = sum(1 for a in airports if a["cell"] is not None)
    print(
        f"    {len(ports)} ports ({placed_ports} placed), {len(airports)} airports ({placed_air} placed), "
        f"{len(railhubs)} railway hubs"
    )


# ---------------------------------------------------------------- check


def check(web_dir) -> list[tuple[str, str]]:
    """Check the file this builder produced.

    The rules are the ones the user asked for: a figure nobody can cite must not
    be on the map (a published value needs its unit, its year and its source),
    and a place must say where its position came from.
    """
    import json
    from pathlib import Path

    out: list[tuple[str, str]] = []
    path = Path(web_dir) / "poi.json"
    if not path.exists():
        return [("FAIL", "poi.json is missing — run: python3 -m pipeline build poi")]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [("FAIL", f"poi.json is not valid JSON ({exc})")]

    if data.get("schema") != "chinaciv-poi/1":
        out.append(("FAIL", f"schema must be chinaciv-poi/1, got {data.get('schema')!r}"))
    if data.get("lang") != "zh":
        out.append(("FAIL", f"lang must be zh, got {data.get('lang')!r}"))

    groups = {k: data.get(k) or [] for k in ("ports", "airports", "railhubs")}
    out.append(("NOTE", f"{len(groups['ports'])} ports, {len(groups['airports'])} airports, "
                        f"{len(groups['railhubs'])} railway hubs"))

    # Every published figure carries its unit, its statistical year and its source.
    bad_metric = []
    zeros = []
    for kind, rows in groups.items():
        for rec in rows:
            for key, m in (rec.get("metrics") or {}).items():
                where = f"{kind} {rec.get('id')}.{key}"
                if not isinstance(m, dict) or "value" not in m:
                    bad_metric.append(f"{where}: not a statistics record")
                    continue
                if m["value"] is None:
                    continue
                if not m.get("unit"):
                    bad_metric.append(f"{where}: a published value needs a unit")
                if m.get("year") is None:
                    bad_metric.append(f"{where}: a published value needs its statistical year")
                if not str(m.get("source") or "").strip():
                    bad_metric.append(f"{where}: a published value needs a source")
                if not str(m.get("url") or "").startswith("http"):
                    bad_metric.append(f"{where}: a published value needs its source link")
                if m["value"] == 0:
                    # The parsers read a missing figure as null, so a zero here is
                    # a figure the source prints as zero. It is worth a look, not
                    # a failure.
                    zeros.append(where)
    if bad_metric:
        out.append(("FAIL", f"{len(bad_metric)} figures cannot be cited: {bad_metric[:5]}"))
    else:
        out.append(("PASS", "every published figure carries its unit, year and source"))
    if zeros:
        out.append(("NOTE", f"{len(zeros)} figures the source prints as zero: {zeros[:5]}"))

    # Every place says where its position came from.
    bad_loc = []
    for kind, rows in groups.items():
        for rec in rows:
            loc = rec.get("location")
            if loc not in (None, "wikidata", "city_centroid"):
                bad_loc.append(f"{kind} {rec.get('id')}: unknown position source {loc!r}")
            elif loc is None and (rec.get("cell") is not None or rec.get("x") is not None):
                bad_loc.append(f"{kind} {rec.get('id')}: no position source but a position")
    if bad_loc:
        out.append(("FAIL", f"{len(bad_loc)} places do not say where they stand: {bad_loc[:5]}"))
    else:
        out.append(("PASS", "every place says where its position came from"))

    # The port ranks are a permutation of 1..N and follow the cargo.
    ranks = [p["rank"] for p in groups["ports"] if p.get("rank") is not None]
    if len(ranks) != len(set(ranks)):
        out.append(("FAIL", "the port ranks are not unique"))
    cargo = [
        (p.get("metrics", {}).get("port_throughput", {}) or {}).get("value")
        for p in groups["ports"]
        if p.get("rank") is not None
    ]
    cargo = [v for v in cargo if v is not None]
    if cargo != sorted(cargo, reverse=True):
        out.append(("FAIL", "the port ranks do not follow the cargo throughput"))
    else:
        out.append(("PASS", f"{len(ranks)} ports ranked by cargo throughput"))

    # The airports are sorted by passengers, the hubs by the lines they connect.
    pax = [
        ((a.get("metrics") or {}).get("passengers") or {}).get("value")
        for a in groups["airports"]
    ]
    pax = [v for v in pax if v is not None]
    if pax != sorted(pax, reverse=True):
        out.append(("FAIL", "the airports are not sorted by passenger throughput"))
    else:
        out.append(("PASS", f"{len(pax)} airports sorted by passenger throughput"))

    thin = [r.get("name") for r in groups["railhubs"] if not (r.get("line_count") or 0) >= 4]
    if thin:
        out.append(("FAIL", f"{len(thin)} railway hubs connect fewer than four lines: {thin[:5]}"))
    else:
        out.append(("PASS", f"{len(groups['railhubs'])} railway hubs, each with at least four lines"))

    return out


if __name__ == "__main__":
    build()

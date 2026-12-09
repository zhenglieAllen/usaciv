"""中国民用航空局：全国民用运输机场生产统计（吞吐量排名、枢纽机场分航线吞吐量）。

The document
------------
中国民用航空局 publishes the airport statistics of the year under
《全国民用运输机场生产统计公报》 on its 统计数据 page:

    https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/t20260226_230119.html

The article carries two spreadsheets of the 2025 figures:

    《2025年全国民用运输机场吞吐量排名》
        every airport of the country with its 旅客吞吐量 (passengers), 货邮吞吐量
        (freight and mail) and 起降架次 (movements) — this year, the same period
        of last year, the change in per cent, and the rank of each figure.
    《2025年全国枢纽机场分航线吞吐量》
        the hub airports (枢纽机场) with their traffic split by
        合计 / 国内航线 / 港澳台地区航线 / 国际航线.

Both are read with `core/xlsx.py` (the standard library only).

The shape of the two tables
---------------------------
Both workbooks have the same shape, and the tables are laid out for a human
reader: a row that names the measures (旅客吞吐量（人次） / 货邮吞吐量（吨） /
起降架次（架次）), and a row below it that names the four columns of each
measure:

    the ranking table   名次 / 本期完成 / 上年同期 / 比上年同期增减%
    the hub table       合计 / 国内航线 / 其中：港澳台地区航线 / 国际航线

So the columns of a measure are found by the **repeating cycle of the column
labels** (four labels, repeated once per measure) and not by where the measure
headers sit: the workbook's merged cells make their positions unreliable, and
the position of a measure's group differs between the years.

Why the tables are read by their headers
-----------------------------------------
The columns of one measure are not always in the same place, so every column is
looked up by the label above it. A figure that is not in the table is `null` —
never 0, never a guess.

What this module does not do
----------------------------
It does not say which airport is in which city, nor where the airport is, nor
whether an airport is a hub: the tables state the airport as 城市/机场 (for
instance 上海/浦东), the hub list is a separate table, and the position of an
airport is not in the CAAC tables at all. That belongs to the builders, which
know the administrative geography and the other sources.
"""

from __future__ import annotations

import re
import urllib.parse

from ..core import xlsx
from ..core.airports import city_totals, province_totals
from ..core.source import Source, SourceInfo

#: The article the two spreadsheets hang off.
ARTICLE_URL = "https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/t20260226_230119.html"
#: Where the attachments live (the links on the article are relative).
BASE = "https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/"

RANK_FILE = "airport_rank_2025.xlsx"
HUB_FILE = "hub_airports_2025.xlsx"
#: The article itself, kept next to the tables: it is where the two files hang.
ARTICLE_FILE = "article.html"
RANK_URL = BASE + "P020260226360830390937.xlsx"
HUB_URL = BASE + "P020260226360830545167.xlsx"

#: The statistical year the tables cover, and how it is named.
YEAR = 2025
VINTAGE = "2025年1-12月"
SOURCE_NAME = "中国民用航空局《2025年全国民用运输机场吞吐量排名》《2025年全国枢纽机场分航线吞吐量》"

#: The ranking table alone — it is where the passenger figures come from, and
#: it is what a province's airport total is made of.
RANK_SOURCE_NAME = "中国民用航空局《2025年全国民用运输机场吞吐量排名》"

#: The units of the three measures, as the tables name them.
UNIT_PAX = "人次"
UNIT_CARGO = "吨"
UNIT_MOV = "架次"

#: The measures of both tables: key → (header prefix, unit).
GROUPS = {
    "pax": ("旅客吞吐量", UNIT_PAX),
    "cargo": ("货邮吞吐量", UNIT_CARGO),
    "mov": ("起降架次", UNIT_MOV),
}

#: The columns a measure may have, by the words their labels carry. The first
#: match wins, so 「比上年同期增减%」 — which contains 「上年同期」 — is read as
#: the change and not as the previous year.
SUB_KEYS = (
    ("rank", ("名次", "排名")),
    ("current", ("本期完成", "本期", "合计")),
    ("change", ("增减", "增长")),
    ("prev", ("上年同期", "去年同期")),
    ("domestic", ("国内航线", "国内航班")),
    ("hktw", ("港澳台地区航线", "港澳台航线", "港澳台")),
    ("international", ("国际航线", "国际航班")),
)

#: How a column's key is written in a record: "pax", "pax_rank", …
SUFFIX = {
    "rank": "_rank",
    "current": "",
    "prev": "_prev",
    "change": "_change_pct",
    "domestic": "_domestic",
    "hktw": "_hktw",
    "international": "_international",
}

#: The keys a measure may carry, in the order they are written.
SUB_KEY_NAMES = ("rank", "current", "prev", "change", "domestic", "hktw", "international")

#: A cell that means "no figure" (the tables print a dash).
_EMPTY = {"", "-", "—", "–", "/", "N/A", "n/a", "…"}

#: The words the total rows carry (the national total, the hub total).
_TOTAL = "合计"

#: The words the article's links use to name the two tables.
_RANK_HINT = "吞吐量排名"
_HUB_HINT = "枢纽"

#: A link in the article: href and the text between the tags.
_ANCHOR = re.compile(r"<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", re.S | re.I)
#: The tags inside a link's text.
_TAGS = re.compile(r"<[^>]+>")


def _num(text: str) -> float | None:
    """A cell as a number, or None when the table states no figure."""
    if text is None:
        return None
    s = str(text).strip().replace(",", "").replace("，", "").replace(" ", "").replace(" ", "")
    if s in _EMPTY:
        return None
    s = s.rstrip("%")
    if s in _EMPTY:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _split_name(name: str) -> tuple[str, str]:
    """The city and the airport of a 城市/机场 name ("上海/浦东" → ("上海", "浦东"))."""
    name = name.strip()
    if "/" in name:
        city, airport = name.split("/", 1)
        return city.strip(), airport.strip()
    if "／" in name:
        city, airport = name.split("／", 1)
        return city.strip(), airport.strip()
    return name, name


def _header_rows(rows: list[list[str]], measures=None) -> tuple[int, int]:
    """The (group row, sub-header row) of a table, found by what they say.

    The group row is the row that names the measures (旅客吞吐量 …); the row
    below it that names their columns is the sub-header row. Both tables of the
    CAAC have this shape; where the group row sits is not used.
    """
    measures = measures or GROUPS
    prefixes = [p for p, _u in measures.values()]
    group = -1
    for i, row in enumerate(rows):
        joined = "".join(row)
        if any(p in joined for p in prefixes):
            group = i
            break
    if group < 0:
        raise RuntimeError("the table has no measure header — its layout may have changed")
    sub = -1
    for i in range(group + 1, len(rows)):
        if sum(1 for c in rows[i][1:] if c and c.strip()) >= 2:
            sub = i
            break
    if sub < 0:
        raise RuntimeError(
            "the table has no column header under the measure header — its layout may have changed"
        )
    return group, sub


def _group_spans(group_row: list[str], width: int | None = None) -> list[tuple[str, int, int]]:
    """The measure groups of a header row: (label, first column, last column).

    A merged header puts the name of the measure in its first column and leaves
    the rest of the span empty, so a group's span runs to the column before
    the next group starts. `width` is the number of columns of the table: the
    group row may be shorter than the row below it, and the last group then
    reaches to the last column of the table.
    """
    last = (width if width is not None else len(group_row)) - 1
    starts = [(i, v.strip()) for i, v in enumerate(group_row) if v and v.strip() and i > 0]
    if not starts:
        return []
    spans: list[tuple[str, int, int]] = []
    for k, (i, label) in enumerate(starts):
        end = starts[k + 1][0] - 1 if k + 1 < len(starts) else last
        spans.append((label, i, max(i, end)))
    return spans


def _period(labels: list[str]) -> int | None:
    """The length of the repeating cycle in the column labels (four in both tables).

    A cycle that covers the labels but leaves a few over is still a cycle: the
    table may carry columns the reader has not seen, and those are left alone.
    """
    n = len(labels)
    for p in range(2, n // 2 + 1):
        core = (n // p) * p
        if all(labels[i] == labels[i % p] for i in range(core)):
            return p
    return None


def _sub_key(label: str) -> str | None:
    """The key a column label belongs to, by the words it carries."""
    for key, words in SUB_KEYS:
        if any(w in label for w in words):
            return key
    return None


def _unit_of(label: str, default: str) -> str:
    """The unit a measure states in its own header ("旅客吞吐量（人次）")."""
    for unit in (UNIT_PAX, UNIT_CARGO, UNIT_MOV):
        if f"（{unit}）" in label or f"({unit})" in label:
            return unit
    return default


def _match_key(label: str, groups: dict) -> str | None:
    """The measure a header label belongs to, by the longest matching prefix."""
    best, best_len = None, 0
    for key, (prefix, _unit) in groups.items():
        if prefix in label and len(prefix) > best_len:
            best, best_len = key, len(prefix)
    return best


def _columns(group_row: list[str], sub_row: list[str], groups: dict) -> list[tuple[int, str, str]]:
    """Every column of the table: (column index, measure key, column label).

    The measures of the table are the labels of its group row, in order; the
    columns of a measure are the four labels of the sub-header row, which
    repeat once per measure. The group row's own cell positions are not used:
    the merged cells of the workbook make them unreliable.

    When the column labels do not repeat (a table laid out differently), the
    group row's own spans are used instead — the labels are still looked up by
    what they say.
    """
    labelled = [(i, c.strip()) for i, c in enumerate(sub_row) if c and c.strip()]
    labels = [c for _, c in labelled]
    measures = [c.strip() for i, c in enumerate(group_row) if i > 0 and c and c.strip()]
    period = _period(labels)
    if period:
        n_groups = len(labels) // period
        if len(measures) < n_groups:
            raise RuntimeError(
                f"the table names {len(measures)} measures but {n_groups} groups of columns — "
                "its layout may have changed"
            )
        out: list[tuple[int, str, str]] = []
        for g in range(n_groups):
            key = _match_key(measures[g], groups)
            if key is None:
                raise RuntimeError(f"the header names an unknown measure: {measures[g]!r}")
            for i, label in labelled[g * period : (g + 1) * period]:
                out.append((i, key, label))
        return out
    out = []
    for label, start, end in _group_spans(group_row, width=max(len(group_row), len(sub_row))):
        key = _match_key(label, groups)
        if key is None:
            continue
        for i, lab in labelled:
            if start <= i <= end:
                out.append((i, key, lab))
    if not out:
        raise RuntimeError("the columns of the table could not be found — its layout may have changed")
    return out


def _parse(path: str, source_url: str, groups: dict | None = None) -> tuple[list[dict], dict]:
    """The rows of one table: the airports and the total."""
    groups = groups or GROUPS
    rows = xlsx.read_sheet(path)
    if not rows:
        raise RuntimeError(f"{path} is empty")
    group_row_i, sub_row_i = _header_rows(rows, groups)
    group_row = rows[group_row_i]
    columns = _columns(group_row, rows[sub_row_i], groups)
    #: The unit each measure states in its own header ("旅客吞吐量（人次）").
    units = {
        key: _unit_of(next((c.strip() for c in group_row[1:] if c.strip() and _match_key(c.strip(), groups) == key), ""), unit)
        for key, (prefix, unit) in groups.items()
    }

    total: dict = {}
    airports: list[dict] = []
    for row in rows[sub_row_i + 1 :]:
        name = (row[0] if row else "").strip()
        if not name or name.startswith("注"):
            continue
        record: dict = {
            "name": name,
            "city": "",
            "airport": "",
            "values": {},
            "source_url": source_url,
        }
        for key in groups:
            record[f"{key}_unit"] = units.get(key)
            # Every column of a measure exists, whether or not this table
            # states it: a figure nobody published is null, not missing.
            for sub in SUB_KEY_NAMES:
                record[f"{key}{SUFFIX[sub]}"] = None
        for i, mkey, label in columns:
            cell = row[i] if i < len(row) else ""
            value = _num(cell)
            sub = _sub_key(label)
            if sub is None:
                # A column nobody can name is kept as it is, but it is not read.
                continue
            record[f"{mkey}{SUFFIX[sub]}"] = value
            record["values"].setdefault(mkey, {})[label] = value
        if _TOTAL in name:
            total = record
            continue
        city, airport = _split_name(name)
        record["city"] = city
        record["airport"] = airport
        airports.append(record)
    return airports, total


def parse_rank(path: str) -> tuple[list[dict], dict]:
    """The airports of 《全国民用运输机场吞吐量排名》 and the national total."""
    return _parse(path, RANK_URL, GROUPS)


def parse_hub(path: str) -> tuple[list[dict], dict]:
    """The hub airports of 《全国枢纽机场分航线吞吐量》 and the total."""
    return _parse(path, HUB_URL, GROUPS)


def hub_airport_names(hubs: list[dict]) -> set[str]:
    """The names of the airports the CAAC lists as 枢纽机场."""
    return {h["name"].strip() for h in hubs if h.get("name")}


def attachment_links(html: str) -> list[tuple[str, str]]:
    """Every spreadsheet the article links to: (the link's text, its URL)."""
    out: list[tuple[str, str]] = []
    for href, text in _ANCHOR.findall(html or ""):
        path = href.split("?")[0].split("#")[0].lower()
        if not path.endswith((".xlsx", ".xls")):
            continue
        label = _TAGS.sub("", text).strip()
        out.append((label, urllib.parse.urljoin(ARTICLE_URL, href)))
    return out


def find_attachments(html: str) -> tuple[str | None, str | None]:
    """The URLs of the two tables, read from the article: (ranking, hubs).

    The article is the authority on where its attachments live; the file names
    change whenever the tables are republished. A link for another year is
    only used when there is no link for this year's tables.
    """
    links = attachment_links(html)
    if not links:
        return None, None

    def pick(hint: str) -> str | None:
        for label, url in links:
            if hint in label and str(YEAR) in label:
                return url
        for label, url in links:
            if hint in label:
                return url
        return None

    return pick(_RANK_HINT), pick(_HUB_HINT)


def records(airports: list[dict], hubs: list[dict]) -> dict:
    """The airports as records, keyed by the CAAC's own 城市/机场 name.

    Every figure carries its unit, its statistical year and its source. The
    unit is the one the table's own header states; if it is not the unit this
    module expects (the tables have been republished with 万人次 before), the
    difference is reported rather than papered over.

    The hub table adds the split of a hub airport's traffic by route; its
    合计 is the same figure the ranking table states as 本期完成, and the two
    are compared here — a disagreement means a table was misread.
    """
    hub_names = hub_airport_names(hubs)
    hubs_by_name = {h["name"].strip(): h for h in hubs}
    out: dict[str, dict] = {}
    units_seen: dict[str, str] = {}
    for a in airports:
        name = a["name"]
        pax_unit = a.get("pax_unit") or UNIT_PAX
        cargo_unit = a.get("cargo_unit") or UNIT_CARGO
        mov_unit = a.get("mov_unit") or UNIT_MOV
        units_seen.setdefault("pax", pax_unit)
        units_seen.setdefault("cargo", cargo_unit)
        units_seen.setdefault("mov", mov_unit)
        rec: dict = {
            "name": name,
            "city": a["city"],
            "airport": a["airport"],
            "hub": name in hub_names,
            "passengers": {
                "value": a.get("pax"),
                "unit": pax_unit,
                "year": YEAR,
                "source": f"{SOURCE_NAME}（吞吐量排名）",
                "url": RANK_URL,
                "verified": True,
            },
            "passengers_prev": {
                "value": a.get("pax_prev"),
                "unit": pax_unit,
                "year": YEAR - 1,
                "source": f"{SOURCE_NAME}（吞吐量排名，上年同期）",
                "url": RANK_URL,
                "verified": True,
            },
            "passengers_rank": a.get("pax_rank"),
            "cargo_tons": {
                "value": a.get("cargo"),
                "unit": cargo_unit,
                "year": YEAR,
                "source": f"{SOURCE_NAME}（吞吐量排名）",
                "url": RANK_URL,
                "verified": True,
            },
            "cargo_tons_prev": {
                "value": a.get("cargo_prev"),
                "unit": cargo_unit,
                "year": YEAR - 1,
                "source": f"{SOURCE_NAME}（吞吐量排名，上年同期）",
                "url": RANK_URL,
                "verified": True,
            },
            "cargo_rank": a.get("cargo_rank"),
            "movements": {
                "value": a.get("mov"),
                "unit": mov_unit,
                "year": YEAR,
                "source": f"{SOURCE_NAME}（吞吐量排名）",
                "url": RANK_URL,
                "verified": True,
            },
            "movements_prev": {
                "value": a.get("mov_prev"),
                "unit": mov_unit,
                "year": YEAR - 1,
                "source": f"{SOURCE_NAME}（吞吐量排名，上年同期）",
                "url": RANK_URL,
                "verified": True,
            },
            "movements_rank": a.get("mov_rank"),
        }
        hub = hubs_by_name.get(name)
        if hub:
            # The split by route, as the hub table states it.
            for key, label in (
                ("domestic", "国内航线"),
                ("hktw", "港澳台地区航线"),
                ("international", "国际航线"),
            ):
                rec[f"passengers_{key}"] = {
                    "value": hub.get(f"pax_{key}"),
                    "unit": pax_unit,
                    "year": YEAR,
                    "source": f"{SOURCE_NAME}（枢纽机场分航线吞吐量）",
                    "url": HUB_URL,
                    "verified": True,
                }
            hub_total = hub.get("pax")
            if hub_total is not None and a.get("pax") is not None:
                if abs(hub_total - a["pax"]) > max(1.0, abs(a["pax"]) * 1e-6):
                    print(
                        f"    ! {name}: the hub table's 合计 ({hub_total}) and the ranking table's "
                        f"本期完成 ({a['pax']}) disagree — one of the two tables was misread"
                    )
        out[name] = rec
    expected_units = {"pax": UNIT_PAX, "cargo": UNIT_CARGO, "mov": UNIT_MOV}
    for key, unit in units_seen.items():
        if unit != expected_units[key]:
            print(
                f"    ! the table says {unit} for {key} where {expected_units[key]} was expected — "
                "the unit is kept as the table states it"
            )
    return out


class CaacAirports(Source):
    """全国民用运输机场生产统计（2025）。"""

    info = SourceInfo(
        id="caac_airports",
        title="全国民用运输机场生产统计（吞吐量排名、枢纽机场分航线吞吐量）",
        publisher="中国民用航空局",
        homepage="https://www.caac.gov.cn/XXGK/XXGK/TJSJ/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "中国民用航空局《2025年全国民用运输机场吞吐量排名》与《2025年全国枢纽机场分航线吞吐量》"
            "两份 xlsx 附表。排名表逐机场给出旅客吞吐量（人次）、货邮吞吐量（吨）、起降架次（架次）"
            "的本期完成、上年同期、增减百分比与名次；枢纽表给出民航局公布的枢纽机场及其"
            "国内/港澳台/国际航线分项。两表按表头标签定位列，不依赖列序。"
        ),
        used_for=["机场旅客吞吐量", "机场货邮吞吐量", "机场起降架次", "枢纽机场名单与航线结构"],
    )

    def fetch(self, force: bool = False) -> None:
        rank_url, hub_url = self._attachments()
        self.download(rank_url, RANK_FILE, force=force, expect_binary=True)
        self.download(hub_url, HUB_FILE, force=force, expect_binary=True)

    def _attachments(self) -> tuple[str, str]:
        """Where the two spreadsheets live.

        The article says where its attachments are, so the article is read
        first: the file names change every time the tables are republished.
        The known URLs are the fallback when the article cannot be read.
        """
        html = ""
        try:
            page = self.download(ARTICLE_URL, ARTICLE_FILE, force=False)
            html = page.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:  # the page is a convenience, not a requirement
            print(f"    ! 附表所在页面读不到（{exc}）；改用已知的附件地址")
        rank_url, hub_url = find_attachments(html)
        if rank_url and hub_url:
            print(f"    · 吞吐量排名：{rank_url}")
            print(f"    · 枢纽机场：{hub_url}")
            return rank_url, hub_url
        if html:
            print("    ! 页面里没有认出两张附表；改用已知的附件地址")
        return RANK_URL, HUB_URL

    def process(self) -> dict:
        rank_path = self.raw_dir / RANK_FILE
        hub_path = self.raw_dir / HUB_FILE
        for p in (rank_path, hub_path):
            if not p.exists():
                raise FileNotFoundError(f"{p} is missing — run: python3 -m pipeline fetch caac_airports")
        airports, total = parse_rank(str(rank_path))
        hubs, hub_total = parse_hub(str(hub_path))
        if not airports:
            raise RuntimeError("the airport ranking table came out empty — its layout may have changed")
        used = [RANK_FILE, HUB_FILE]
        if (self.raw_dir / ARTICLE_FILE).exists():
            used.append(ARTICLE_FILE)
        # 各省各机场的旅客吞吐量合计：这张表只说机场，不说省——归省是
        # `core/airports.py` 的事，依据是 `config/airport_provinces.json`。
        totals, unassigned = province_totals(
            airports, year=YEAR, source=RANK_SOURCE_NAME, url=RANK_URL
        )
        if unassigned:
            raise RuntimeError(
                "some airports could not be assigned to a province: "
                + ", ".join(unassigned)
                + " — add them to pipeline/config/airport_provinces.json"
            )
        # 图上那 21 座城市各自的机场合计：同一张表、同一把尺子。
        city_tot, without_airport = city_totals(
            airports, year=YEAR, source=RANK_SOURCE_NAME, url=RANK_URL
        )
        if without_airport:
            print(f"    · 名单上的城市里没有机场的：{', '.join(without_airport)}")
        return {
            "vintage": VINTAGE,
            "year": YEAR,
            "url": ARTICLE_URL,
            "source": SOURCE_NAME,
            "national": total,
            "hub_national": hub_total,
            "airports": airports,
            "hubs": hubs,
            "records": records(airports, hubs),
            "province_totals": totals,
            "city_totals": city_tot,
            "_files": used,
        }


if __name__ == "__main__":
    import json

    data = CaacAirports().process()
    print(json.dumps({"airports": len(data["airports"]), "hubs": len(data["hubs"])}, ensure_ascii=False))

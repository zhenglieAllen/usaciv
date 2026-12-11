"""国家知识产权局：分地区国内发明专利有效量（分省、分市）。

The document
------------
国家知识产权局 publishes 《知识产权统计年报》 every year; the table this
module reads is 表3-2「分地区国内发明专利有效量」 of the 2025 issue:

    https://www.cnipa.gov.cn/tjxx/jianbao/year2025/c/c2.html

It is the primary source for the one patent figure the provinces themselves
report: 年末拥有有效发明专利（件）.  The table gives three columns of
national figures (2020, 2024, 2025) and one row per region — 31 provinces,
Taiwan / Hong Kong / Macao, and then the fifteen 计划单列市与重点城市
(广州、长春、武汉、南京、杭州、西安、济南、沈阳、成都、大连、厦门、
哈尔滨、深圳、青岛、宁波).

Why this table and not the yearbook
-----------------------------------
《中国统计年鉴》table 20-20 「分地区国内三种专利申请数和授权数」counts
*applications and grants* — a flow.  This project's metric is 有效发明专利,
a stock: how many invention patents are still in force on the last day of the
year.  Filling one with the other would put two different things on the same
map, so this table is the one that matches the caliber.

The cross-check with the bulletins is exact: 北京's 2025 bulletin says
年末拥有有效发明专利74.8万件 (748000), and this table says 748036 — the
bulletin rounds to 万件, this table counts pieces.  The bulletins quote the
知识产权局 anyway.

What this module does not do
----------------------------
It does not decide which row is a province and which is a city — the table
just lists names.  That mapping belongs to the builders, which know the
administrative geography.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from ..core.source import Source, SourceInfo

#: The table's own page (the yearbook issue for 2025).
URL = "https://www.cnipa.gov.cn/tjxx/jianbao/year2025/c/c2.html"
FILE_NAME = "cnipa_patents_2025_3-2.html"

#: The statistical year the table's last column carries.
YEAR = 2025

#: The three national columns the table prints.
YEARS = (2020, 2024, 2025)

SOURCE_NAME = "国家知识产权局《2025知识产权统计年报》表3-2 分地区国内发明专利有效量"

#: The caliber, in the table's own words.
CALIBER = "国内发明专利有效量（年末仍在有效的国内发明专利，单位件）"

#: Rows the table prints that are neither a province nor one of our cities:
#: 台湾、香港、澳门 and 新疆兵团.  They are read, not published: this project
#: does not draw them (see the Almanac's 省级行政区 page).
NON_MAINLAND = ("台湾", "香港", "澳门", "新疆兵团")


class _TableParser(HTMLParser):
    """Every table row of the page, as a list of cell texts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            text = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            self._row.append(text)  # type: ignore[union-attr]
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(cell for cell in self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_rows(html: str) -> list[list[str]]:
    """The page's table rows, as lists of cell texts."""
    parser = _TableParser()
    parser.feed(html)
    return parser.rows


def _number(text: str) -> int | None:
    """A cell's figure, or None when the cell holds no number."""
    cleaned = re.sub(r"[,，\s]", "", text or "")
    if not cleaned or not re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
        return None
    value = float(cleaned)
    return int(value) if value.is_integer() else value


def parse_table(html: str) -> dict[str, dict[int, int]]:
    """{地区名: {年份: 件数}} — the table's own rows, read.

    The table prints the region name in the first column, its English name in
    the second, and one figure per national column (2020 / 2024 / 2025).  The
    header row says which column is which year.
    """
    rows = parse_rows(html)
    header = None
    for row in rows:
        years = [int(m.group(1)) for cell in row for m in [re.search(r"(20\d\d)", cell)] if m]
        if "地区" in "".join(row) and years:
            header = years
            break
    if not header:
        raise RuntimeError("the CNIPA table's header row (地区 … 年) was not found — the page may have changed")

    out: dict[str, dict[int, int]] = {}
    for row in rows:
        if len(row) < 2 + len(header):
            continue
        name = row[0].strip()
        if not name or name in ("地区", "单位"):
            continue
        figures = [_number(cell) for cell in row[2 : 2 + len(header)]]
        if any(f is None for f in figures):
            continue
        out[name] = {year: value for year, value in zip(header, figures) if value is not None}
    return out


def records(table: dict[str, dict[int, int]]) -> dict[str, dict]:
    """One statistics record per region, keyed by the region's name.

    Only the current year (2025) becomes a record: the older columns are
    history, and this project keeps one figure per region per metric.
    """
    out: dict[str, dict] = {}
    for name, years in table.items():
        value = years.get(YEAR)
        if value is None:
            continue
        out[name] = {
            "patents": {
                "value": value,
                "unit": "件",
                "year": YEAR,
                "source": SOURCE_NAME,
                "url": URL,
                "verified": True,
                "note": (
                    f"原文：{name} 有效发明专利 {value} 件（{YEAR}年）。"
                    "口径：国内发明专利有效量——年末仍在有效的国内发明专利，"
                    "不是当年的申请量或授权量。"
                ),
            }
        }
    return out


class CnipaPatents(Source):
    info = SourceInfo(
        id="cnipa_patents",
        title="分地区国内发明专利有效量（分省、分市）",
        publisher="国家知识产权局",
        homepage="https://www.cnipa.gov.cn/col/col61/index.html",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "国家知识产权局《知识产权统计年报》表3-2「分地区国内发明专利有效量」。"
            "表里逐个地区列出年末仍在有效的国内发明专利（件），本项目取最新一列。"
            "31 个省、台港澳与新疆兵团在前列，15 个计划单列市与重点城市"
            "（广州、长春、武汉、南京、杭州、西安、济南、沈阳、成都、大连、厦门、"
            "哈尔滨、深圳、青岛、宁波）在后——这是本项目能拿到分市专利数的官方表。"
        ),
        used_for=["有效发明专利量"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE_NAME, force=force)

    def process(self) -> dict:
        path = self.raw_dir / FILE_NAME
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing — run: python3 -m pipeline fetch cnipa_patents")
        table = parse_table(path.read_text(encoding="utf-8", errors="replace"))
        if not table:
            raise RuntimeError("the CNIPA patent table came out empty — the page may have changed")
        recs = records(table)
        return {
            "vintage": f"{YEAR}年",
            "year": YEAR,
            "url": URL,
            "source": SOURCE_NAME,
            "caliber": CALIBER,
            "records": recs,
            "rows": {name: years for name, years in table.items()},
            "names": len(recs),
            "_files": [FILE_NAME],
        }

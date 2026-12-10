"""交通运输部：港口货物、集装箱吞吐量（分省、分市）。

The document
------------
交通运输部综合规划司 publishes 《港口货物、集装箱吞吐量》 monthly; the issue
that closes the year is the annual one. This module reads the 2025 issue:

    https://xxgk.mot.gov.cn/jigou/zhghs/202601/P020260130498887936897.pdf

(The 2024 issue was still called 《2024年12月…》 and came out in March 2025;
from 2025 on the annual issue is simply 《2025年…》 and comes out in January.
The monthly issues from January to November are spreadsheets, not PDFs.)

The table has two blocks — 沿海 (coastal) and 内河 (inland). Each block opens
with its 合计 (the block total) and then lists the provinces; the indented
lines under a province are that province's ports (the first of them is marked
"其中：", "among them"). So:

* a province's port throughput is its 沿海 figure plus its 内河 figure;
* a province that appears in only one block is fully described by that one
  figure — and that figure is written in the source, which is what this module
  records;
* a province that appears in both blocks has no total written anywhere in the
  table, but its total is fully determined by the two rows the table does
  print for it: the same province's coastal ports and its inland ports. The
  table itself is a partition of the national port system into those two
  blocks — its own 全国总计 is the two block totals added up — so the two
  rows are the two halves of one figure, and their sum is the province's
  throughput under the source's own caliber.

That last sum is recorded, and marked `derived: true`, with both operands
written into the note. The province's own bulletin reports a different figure
for the same thing (its own administrative count, and for some provinces only
its coastal ports) — this project uses the ministry's figure, so that all
provinces are on one ruler. The two agree to within a fraction of a percent
everywhere except 重庆, whose bulletin counts all inland wharves while the
ministry counts only the major ports.

The note at the foot of the table states the caliber:

    自2024年起发布全国主要港口数据，主要港口来源于《全国港口与航道布局规划》。
    表中"–"表示该项数据因口径调整或变化幅度较大，不宜比较；空格表示无该项数据或为零。

so the figures are the **major ports** (《全国港口与航道布局规划》), not every
wharf in the province. Every record says so.

Why the text stream is not enough
---------------------------------
Each figure is drawn as its own block of text, the thousands are separated by
spaces inside the number, and the growth rate follows the figure it belongs to.
Read as a stream of characters, "25 073" and "-2.5" turn into one number. The
table is therefore read by position — see `core/pdftable.py`.

What this module does not do
----------------------------
It does not decide which port belongs to which province or city: the table says
"武汉", not "武汉市". That mapping belongs to the builders, which know the
administrative geography. What the source publishes is the table, read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.pdftable import number, read_table
from ..core.source import Source, SourceInfo

#: The PDF of the December issue — the whole year's figures.
PDF_URL = "https://xxgk.mot.gov.cn/jigou/zhghs/202601/P020260130498887936897.pdf"
FILE_NAME = "port_cargo_2025.pdf"

#: The statistical year the table covers, and how it is named.
YEAR = 2025
VINTAGE = "2025年"
SOURCE_NAME = "交通运输部综合规划司《2025年港口货物、集装箱吞吐量》"

#: The caliber, as the table's own note states it.
CALIBER = "主要港口口径，依据《全国港口与航道布局规划》"

#: The table is set with the province names at the left margin (x ≈ 92 pt) and
#: the individual ports indented (x ≈ 111 pt). A name that starts to the right
#: of this margin belongs to a port, not to a province.
PORT_INDENT_MIN = 100.0

#: "其中：" — the marker that introduces the ports of the province above.
_QIZHONG = "其中："

#: The heading of a block: "1.沿海合计" / "2.内河合计".
_SECTION_RE = re.compile(r"^\d+\.\s*(.+)$")


@dataclass
class PortRow:
    """One line of the table."""

    section: str  # "沿海" / "内河"
    name: str
    level: str  # "province" (a 省-level line) / "port" (a 港, indented)
    cargo: float | None = None  # 货物吞吐量, 万吨
    cargo_growth: float | None = None  # 同比增速, %
    foreign: float | None = None  # 外贸货物吞吐量, 万吨
    foreign_growth: float | None = None
    container: float | None = None  # 集装箱吞吐量, 万TEU
    container_growth: float | None = None

    def to_dict(self) -> dict:
        return {
            "section": self.section,
            "name": self.name,
            "level": self.level,
            "cargo": self.cargo,
            "cargo_growth": self.cargo_growth,
            "foreign": self.foreign,
            "foreign_growth": self.foreign_growth,
            "container": self.container,
            "container_growth": self.container_growth,
        }


@dataclass
class PortTable:
    """The whole table: the national total, the two block totals, and the lines."""

    national: dict = field(default_factory=dict)
    sections: dict = field(default_factory=dict)
    rows: list = field(default_factory=list)


def _clean(name: str) -> str:
    """A name without the "其中：" marker and without the wide spaces the table
    uses to align two-character names."""
    name = name.strip()
    if name.startswith(_QIZHONG):
        name = name[len(_QIZHONG) :].strip()
    return name.replace("　", "").replace(" ", "")


def _figures(cells: list[str]) -> dict:
    """The figures of one line, by column."""
    out = {}
    for key, idx in (
        ("cargo", 0),
        ("cargo_growth", 1),
        ("foreign", 2),
        ("foreign_growth", 3),
        ("container", 4),
        ("container_growth", 5),
    ):
        if idx < len(cells):
            out[key] = number(cells[idx])
    return out


def parse_table(data: bytes) -> PortTable:
    """Read the table out of the PDF."""
    table = PortTable()
    section = ""
    for row in read_table(data):
        name = row.name.strip()
        if not name:
            continue

        # The two block headings: "1.沿海合计" / "2.内河合计". The heading
        # carries the block's own total.
        m = _SECTION_RE.match(name)
        if m:
            section = m.group(1).strip().removesuffix("合计")
            if row.cells and number(row.cells[0]) is not None:
                table.sections[section] = _figures(row.cells)
            continue

        # A data line always states its 货物吞吐量 in the first value column;
        # the repeated table head and the footnote do not.
        if not row.cells:
            continue
        cargo = number(row.cells[0])
        if cargo is None:
            continue

        if name == "全国总计":
            table.national = _figures(row.cells)
            continue

        clean = _clean(name)
        if not clean:
            continue
        level = "port" if (row.x >= PORT_INDENT_MIN or name.startswith(_QIZHONG)) else "province"
        table.rows.append(
            PortRow(
                section=section,
                name=clean,
                level=level,
                cargo=cargo,
                cargo_growth=number(row.cells[1]) if len(row.cells) > 1 else None,
                foreign=number(row.cells[2]) if len(row.cells) > 2 else None,
                foreign_growth=number(row.cells[3]) if len(row.cells) > 3 else None,
                container=number(row.cells[4]) if len(row.cells) > 4 else None,
                container_growth=number(row.cells[5]) if len(row.cells) > 5 else None,
            )
        )
    return table


def single_section_rows(table: PortTable) -> dict[str, PortRow]:
    """The lines a name appears exactly once in.

    A province listed in both blocks is *not* among them — its two lines are
    read together by `province_totals`. A port belongs to one block or the
    other, never both, so for ports this keeps every line the table prints.
    """
    seen: dict[str, list[PortRow]] = {}
    for row in table.rows:
        seen.setdefault(row.name, []).append(row)
    return {name: rows[0] for name, rows in seen.items() if len(rows) == 1}


def province_totals(table: PortTable) -> dict[str, dict]:
    """每个省的港口货物吞吐量（全省合计），按原文读出的数。

    一个省只在一块里出现时，那一行就是它的全部，原文印着，note 里照抄。
    两块里都出现时，全省数是原文那两行相加 —— 两个操作数都是表里印着的，
    note 里两个都写出来，并标 `derived: true`。
    """
    by_name: dict[str, dict[str, float]] = {}
    for row in table.rows:
        if row.level != "province" or row.cargo is None:
            continue
        by_name.setdefault(row.name, {})[row.section] = row.cargo

    out: dict[str, dict] = {}
    for name, parts in by_name.items():
        if len(parts) == 1:
            section, cargo = next(iter(parts.items()))
            derived = False
            note = f"{section}口径；原文：{name} {cargo:g}"
        else:
            cargo = sum(parts.values())
            derived = True
            detail = " + ".join(f"{sec} {val:g}" for sec, val in parts.items())
            note = f"全省合计 = {detail}（表分沿海、内河两块列，原文两行相加）"
        out[name] = {
            "value": cargo,
            "unit": "万吨",
            "year": YEAR,
            "source": f"{SOURCE_NAME}（{CALIBER}）",
            "url": PDF_URL,
            "verified": True,
            "derived": derived,
            "note": note,
        }
    return out


def records(table: PortTable) -> dict[str, dict]:
    """The port throughput of every province and every port, as records.

    The result is keyed by the table's own groups — "province" for the
    省-level lines, "port" for the individual ports — so a builder can tell a
    province's figure from a city's. A province's figure is its 全省合计
    (`province_totals`); a port's figure is the line the table prints.
    """
    out: dict[str, dict] = {"province": {}, "port": {}}
    for name, rec in province_totals(table).items():
        out["province"][name] = {"port_throughput": rec}
    for name, row in single_section_rows(table).items():
        if row.level != "port" or row.cargo is None:
            continue
        rec = {
            "value": row.cargo,
            "unit": "万吨",
            "year": YEAR,
            "source": f"{SOURCE_NAME}（{CALIBER}）",
            "url": PDF_URL,
            "verified": True,
            "note": f"原文：{name} {row.cargo:g}",
        }
        out["port"][name] = {"port_throughput": rec}
    return out


class MotPorts(Source):
    info = SourceInfo(
        id="mot_ports",
        title="港口货物、集装箱吞吐量（分省、分市）",
        publisher="交通运输部综合规划司",
        homepage="https://xxgk.mot.gov.cn/jigou/zhghs/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "交通运输部综合规划司《2025年港口货物、集装箱吞吐量》PDF 表。"
            "表分沿海、内河两块，逐省列出港口货物吞吐量、外贸货物吞吐量与集装箱吞吐量，"
            "省下缩进行是该省的主要港口。表中注明：自2024年起发布全国主要港口数据，"
            "主要港口来源于《全国港口与航道布局规划》。"
            "本数据源按版面位置读取该表（数字各占一段、千分位带空格、增速紧跟数字，"
            "无法按字符流读取），得到各省与各港的港口货物吞吐量，单位万吨。"
            "一个省在两块里都出现时，全省合计取原文那两行相加（两个操作数都写进注记）。"
        ),
        used_for=["港口货物吞吐量", "外贸货物吞吐量", "集装箱吞吐量"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(PDF_URL, FILE_NAME, force=force, expect_binary=True)

    def process(self) -> dict:
        path = self.raw_dir / FILE_NAME
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing — run: python3 -m pipeline fetch mot_ports")
        table = parse_table(path.read_bytes())
        if not table.rows:
            raise RuntimeError("the port table came out empty — the PDF's layout may have changed")
        return {
            "vintage": VINTAGE,
            "year": YEAR,
            "url": PDF_URL,
            "source": SOURCE_NAME,
            "caliber": CALIBER,
            "national": table.national,
            "sections": table.sections,
            "rows": [r.to_dict() for r in table.rows],
            "records": records(table),
            "names": len(province_totals(table)),
            "ports": len(single_section_rows(table)),
            "_files": [FILE_NAME],
        }

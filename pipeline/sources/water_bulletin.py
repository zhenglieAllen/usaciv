"""水利部《中国水资源公报》：分省水资源总量。

The document
------------
水利部 publishes 《中国水资源公报》 every year — the official account of
where the water came from and how much of it there was. This module reads
the 2025 issue:

    http://www.mwr.gov.cn/sj/tjgb/szygb/202606/P020260629575584931085.pdf

Page 18 (printed page 13) carries 表6「2025年省级行政区水资源总量」: one row
per province, with the year's precipitation, surface water, groundwater, the
part of the groundwater that does not overlap the surface water, and the
total. The table is complete — all 31 provincial divisions plus the national
total — and the caliber is the same for every row, which is what makes the
figures comparable across provinces.

Why the ministry's table, and not the provinces' bulletins
---------------------------------------------------------
A province's own bulletin reports a water total too, but not always on the
same footing: 浙江's 2024 bulletin gave 1209 亿立方米, which is its
**long-term average**, not that year's figure — the ministry's table says
839.9 亿立方米 for 2025. So the provincial figures are not comparable with
each other, and the national total cannot be had from them either. This
project uses the ministry's table for every province, and the national figure
comes from the same table (27229.3 亿立方米), so the parts and the whole are
the same kind of number.

Reading the table
------------------
The PDF is 112 MiB and 42 pages, so only page 18 is laid out
(`pdftext.page_cells`). The rows come out by position (`pdftable`), the
figures are read as they are printed, and the identity

    水资源总量 = 地表水资源量 + 地下水与地表水资源不重复量

is checked on every row — a table read with the columns shifted would break
it, so it is the check that the columns were read in the right order.
"""

from __future__ import annotations

import re

from ..core.pdftable import number, read_page_lines
from ..core.source import Source, SourceInfo

PDF_URL = "http://www.mwr.gov.cn/sj/tjgb/szygb/202606/P020260629575584931085.pdf"
PAGE_URL = "http://www.mwr.gov.cn/sj/tjgb/szygb/202606/t20260629_2131924.html"
FILE_NAME = "china_water_bulletin_2025.pdf"

#: The year the table covers.
YEAR = 2025
VINTAGE = "2025年"
SOURCE_NAME = "水利部《中国水资源公报2025》"
CALIBER = "公报表6口径（省级行政区水资源总量，全国统一）"

#: The page 表6 is on (1-based; the page's printed number is 13).
PAGE = 18

#: The five value columns of 表6, in order.
COLUMNS = (
    "precipitation_mm",
    "surface_water",
    "groundwater",
    "groundwater_nonduplicate",
    "water_total",
)
#: The unit of the four water columns.
UNIT = "亿立方米"

#: The 31 provincial divisions, as the table names them.
PROVINCES = (
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
    "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
    "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
)


def _clean(text: str) -> str:
    """A name without the spaces the table uses to align two-character names."""
    return re.sub(r"\s+", "", text)


def parse_table(data: bytes) -> dict:
    """Read 表6 out of the PDF.

    Returns the rows: the province's figures and the national row, each with
    the line it was read from.
    """
    out: dict[str, dict] = {}
    for fields in read_page_lines(data, PAGE, ytol=3.0, gap=20.0):
        if not fields:
            continue
        name = _clean(fields[0].text)
        values = [f.text.strip() for f in fields[1:]]
        nums = [number(v) for v in values]
        nums = [n for n in nums if n is not None]
        if len(nums) < len(COLUMNS):
            continue
        row = dict(zip(COLUMNS, nums[: len(COLUMNS)]))
        row["raw"] = " ".join([name] + values)
        if name == "全国":
            out["national"] = row
        elif name in PROVINCES:
            out[name] = row
    return out


def _check_identity(rows: dict) -> None:
    """每行的水资源总量都该等于地表水资源量加上不重复的那部分地下水。

    列读错位就会破这条恒等式——所以它是「列没读串」的检查。
    """
    for name, row in rows.items():
        total = row["surface_water"] + row["groundwater_nonduplicate"]
        if abs(total - row["water_total"]) > 0.15:
            raise RuntimeError(
                f"{name} 的水资源总量对不上：地表 {row['surface_water']} + 不重复地下水 "
                f"{row['groundwater_nonduplicate']} = {total}，表里写的是 {row['water_total']}"
            )


def records(rows: dict) -> dict:
    """The figures as records: one per province, plus the national total."""
    out: dict[str, dict] = {"province": {}, "national": {}}
    for name, row in rows.items():
        rec = {
            "value": row["water_total"],
            "unit": UNIT,
            "year": YEAR,
            "source": f"{SOURCE_NAME}（{CALIBER}）",
            "url": PAGE_URL,
            "verified": True,
            "note": (
                f"原文：{row['raw']}。"
                "水资源总量 = 地表水资源量 + 地下水与地表水资源不重复量。"
            ),
        }
        if name == "national":
            out["national"]["water_resources"] = rec
        else:
            out["province"][name] = {"water_resources": rec}
    return out


class WaterBulletin(Source):
    info = SourceInfo(
        id="water_bulletin",
        title="中国水资源公报（分省水资源总量）",
        publisher="中华人民共和国水利部",
        homepage="http://www.mwr.gov.cn/sj/tjgb/szygb/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "水利部《中国水资源公报2025》PDF（112 MiB，42 页）第 18 页的表6"
            "「2025年省级行政区水资源总量」：31 个省级行政区齐全，全国合计也在表内，"
            "口径全国统一。本数据源只铺开那一页（整本太大），按版面位置读出每一行的"
            "降水量、地表水资源量、地下水资源量、地下水与地表水资源不重复量与"
            "水资源总量，单位亿立方米，并用「总量 = 地表 + 不重复地下水」这条恒等式"
            "逐行核对列没有读串。"
        ),
        used_for=["水资源总量"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(PDF_URL, FILE_NAME, force=force, expect_binary=True)

    def process(self) -> dict:
        path = self.raw_dir / FILE_NAME
        if not path.exists():
            raise FileNotFoundError(
                f"{path} is missing — run: python3 -m pipeline fetch water_bulletin"
            )
        rows = parse_table(path.read_bytes())
        if not rows:
            raise RuntimeError(
                f"第 {PAGE} 页没读出表6 —— 公报的版面可能变了（表换页或改名）"
            )
        _check_identity(rows)
        missing = [p for p in PROVINCES if p not in rows]
        if missing:
            raise RuntimeError(f"表6 里缺这些省：{'、'.join(missing)}")
        if "national" not in rows:
            raise RuntimeError("表6 里没有全国合计行")
        return {
            "vintage": VINTAGE,
            "year": YEAR,
            "url": PAGE_URL,
            "pdf": PDF_URL,
            "source": SOURCE_NAME,
            "caliber": CALIBER,
            "page": PAGE,
            "rows": rows,
            "records": records(rows),
            "_files": [FILE_NAME],
        }

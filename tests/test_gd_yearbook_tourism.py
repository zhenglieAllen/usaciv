"""《广东统计年鉴2026》表17-1 / 表17-15——抄对没有。

这一组测试守着的是**广东省档案里「旅游收入」的两格**（全口径与国内口径）。

**为什么会有这两格**：广东官方**从不单独发布国内口径的数**——省《统计公报》
整篇没有旅游收入这一段（它是矢量 PDF，正文是画上去的字形，程序读不出来），
省文旅厅对外一律用「接待游客／旅游总花费」与「入境游客／旅游外汇收入」两个词，
站内检索不到任何一条把国内口径单列的发布。**它只在这张年鉴表里**：表17-1 把
「**旅游花费**（合计）｜**国际旅游收入**｜**国内旅游花费**」三行并排印着，
而且**单位统一是亿元**（入境那一半也是人民币，不必折美元）。

⭐ **这张表有文字层**（Excel 导出的静态 HTML，机器读得出字）——**与贵州那张
jpg 表不同**，所以 `verify` 能逐字核对这两格，不必靠人对着图转录。

**为什么要有这个文件**：值是人从表里一行行抄下来的，抄错了没人抓。这个文件把
表17-1 的七列与表17-15 的二十一行写死，然后做**三道加法验抄**——同一张表里换
一列自洽的量，验某一行有没有对上行：

  1. **国内旅游花费 ＋ 国际旅游收入 ＝ 旅游花费**（七列**全部**分毫不差）；
  2. **表17-15 二十一个市相加 ＝ 全省行**（六列，2024 年国内那列差 0.01 是舍入）；
  3. **四个经济区域相加 ＝ 全省行**（三列分毫不差）。

外加**两表互证**（表17-1 的 2025 列 ＝ 表17-15 的全省行）与**一道外部互证**
（入境那半 2132.90 与省发改委、省文旅厅、文旅部三处发布的「旅游外汇收入
2132.9 亿元」分毫不差）。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pipeline" / "config" / "provinces.json"

#: 表17-1「住宿、餐饮业、旅游主要指标」——列是年份，行是指标。
#:
#: 花费三行：旅游花费（合计）｜国际旅游收入｜国内旅游花费，单位**亿元**。
#: 人次那几行是**过夜口径**（表注1），与花费行**不是同一个口径，不可相除**——
#: 它们在这里只为把表抄全，不是验抄用的。
TABLE_17_1 = {
    2010: {"total": 3809.44, "intl": 844.85, "domestic": 2964.59},
    2015: {"total": 9080.76, "intl": 1104.16, "domestic": 7976.60},
    2020: {"total": 4690.59, "intl": 162.28, "domestic": 4528.31},
    2022: {"total": 4213.51, "intl": 116.84, "domestic": 4096.67},
    2023: {"total": 9525.58, "intl": 776.50, "domestic": 8749.08},
    2024: {"total": 11033.67, "intl": 1378.33, "domestic": 9655.34},
    2025: {"total": 12413.56, "intl": 2132.90, "domestic": 10280.66},
}

#: 表17-1 里那几行**人次**（单位：万人次），抄在这里只为把表抄全。
#:
#: ⚠️ **人次行是过夜口径，花费行是全部游客口径——两者不可相除**：
#: 拿「国内旅游者 35247.67 万人次」去除「国内旅游花费 10280.66 亿元」会得出
#: 2917 元/人这种荒唐数。这是这一层最容易踩的一个坑。
VISITORS_2025 = {
    "overnight": 38489.45,
    "inbound_overnight": 3241.79,
    "foreigners": 900.11,
    "hk_macao": 2185.35,
    "taiwan": 156.32,
    "domestic_tourists": 35247.67,
}

#: 表17-15「各市旅游花费」——二十一个市，各六列：
#: 合计24｜合计25｜国际24｜国际25｜国内24｜国内25（亿元）。
CITIES = {
    "广州": (3331.18, 3598.58, 375.35, 590.82, 2955.83, 3007.76),
    "深圳": (2750.60, 3147.18, 520.25, 790.47, 2230.35, 2356.71),
    "珠海": (642.66, 733.75, 123.29, 187.47, 519.37, 546.28),
    "汕头": (185.68, 229.54, 21.52, 29.86, 164.16, 199.68),
    "佛山": (643.62, 699.05, 78.40, 112.68, 565.22, 586.37),
    "韶关": (141.71, 175.57, 4.48, 10.44, 137.23, 165.13),
    "河源": (119.49, 132.79, 3.89, 7.23, 115.60, 125.56),
    "梅州": (120.03, 131.02, 5.28, 7.53, 114.75, 123.49),
    "惠州": (494.43, 556.10, 34.51, 56.26, 459.92, 499.84),
    "汕尾": (103.30, 118.25, 10.51, 18.05, 92.79, 100.20),
    "东莞": (658.86, 791.57, 58.87, 89.93, 599.98, 701.64),
    "中山": (236.18, 269.03, 40.53, 71.36, 195.65, 197.67),
    "江门": (293.14, 326.09, 50.98, 68.14, 242.16, 257.95),
    "阳江": (155.74, 163.19, 4.45, 6.57, 151.29, 156.62),
    "湛江": (278.34, 309.30, 4.88, 10.20, 273.46, 299.10),
    "茂名": (189.28, 201.81, 2.42, 4.37, 186.86, 197.44),
    "肇庆": (179.41, 200.79, 9.04, 14.34, 170.37, 186.45),
    "清远": (207.40, 265.46, 12.70, 31.02, 194.70, 234.44),
    "潮州": (83.26, 105.58, 8.30, 13.30, 74.97, 92.28),
    "揭阳": (106.87, 132.85, 4.34, 7.22, 102.53, 125.63),
    "云浮": (112.49, 126.06, 4.34, 5.64, 108.14, 120.42),
}

#: 表17-15 的「全省」行：合计24｜合计25｜国际24｜国际25｜国内24｜国内25。
PROVINCIAL_TOTAL = (11033.67, 12413.56, 1378.33, 2132.90, 9655.34, 10280.66)

#: 表17-15 底下那四个经济区域（同样是那六列）。
REGIONS = {
    "珠三角": (9230.08, 10322.14, 1291.22, 1981.47, 7938.86, 8340.67),
    "粤东": (479.11, 586.22, 44.67, 68.43, 434.45, 517.79),
    "粤西": (623.36, 674.30, 11.75, 21.14, 611.61, 653.16),
    "粤北": (701.12, 830.90, 30.69, 61.86, 670.42, 769.04),
}

#: 表17-1 的地址。**有文字层**，机器读得出字。
URL_17_1 = "http://tjnj.gdstats.gov.cn:8080/tjnj/2026/directory/17/html/17-01.htm"
URL_17_15 = "http://tjnj.gdstats.gov.cn:8080/tjnj/2026/directory/17/html/17-15.htm"

#: 省发改委 2026-02-06 发布会与省文旅厅 2026-05-19「5·19 中国旅游日」主会场发布、
#: 文化和旅游部官网 2026-06-04《广东入境游市场增长动能持续释放》三处都写的
#: 「旅游外汇收入 2132.9 亿元」——**与年鉴的 2132.90 分毫不差**。
INBOUND_RELEASED = 2132.9

#: 深圳市文旅局《2025年工作总结》给的深圳国内旅游花费是 **2356.70** 亿元，
#: 而年鉴表17-15 给的是 **2356.71**——**两个官方数差 0.01 亿元**。
#: 记在这里，将来对账时看得见（不是抄错，是两套各自取整的数）。
SHENZHEN_CITY_BUREAU = 2356.70


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


class GuangdongYearbookTourismTest(unittest.TestCase):
    """《广东统计年鉴2026》表17-1 与表17-15 的抄录见证。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.gd = _config()["440000"]

    def test_domestic_plus_international_equals_the_total(self) -> None:
        """加法验抄①：国内旅游花费 ＋ 国际旅游收入 ＝ 旅游花费。

        七列**全部**分毫不差——这一列对不上，就是抄错了行或抄错了小数点。
        """
        for year, row in TABLE_17_1.items():
            got = row["domestic"] + row["intl"]
            self.assertAlmostEqual(
                got,
                row["total"],
                places=2,
                msg=f"{year} 年：国内 {row['domestic']} ＋ 国际 {row['intl']} ＝ "
                f"{got:.2f}，表里写的是 {row['total']}",
            )

    def test_the_cities_add_up_to_the_province(self) -> None:
        """加法验抄②：表17-15 二十一个市相加 ＝ 全省行。

        2024 年国内那一列差 0.01 亿元——各省相加的舍入，不是抄错。
        """
        labels = ("合计24", "合计25", "国际24", "国际25", "国内24", "国内25")
        for i, label in enumerate(labels):
            got = round(sum(row[i] for row in CITIES.values()), 2)
            want = PROVINCIAL_TOTAL[i]
            # 容差 0.02：2024 年国内那一列差 **0.01 亿元**——各省相加的舍入
            # （各市的数各自四舍五入到 0.01，加起来就可能差一分）。其余五列
            # 分毫不差，那道验抄才真正在守。
            self.assertAlmostEqual(
                got,
                want,
                delta=0.02,
                msg=f"{label}：二十一个市相加是 {got:.2f}，全省行是 {want:.2f}",
            )

    def test_the_four_regions_add_up_to_the_province(self) -> None:
        """加法验抄③：四个经济区域相加 ＝ 全省行（2025 年三列分毫不差）。"""
        labels = {1: "合计25", 3: "国际25", 5: "国内25"}
        for i, label in labels.items():
            got = round(sum(row[i] for row in REGIONS.values()), 2)
            want = PROVINCIAL_TOTAL[i]
            self.assertAlmostEqual(
                got, want, places=2, msg=f"{label}：四个区域相加是 {got:.2f}，全省行是 {want}"
            )

    def test_the_two_tables_agree_with_each_other(self) -> None:
        """表17-1 的 2025 列 ＝ 表17-15 的全省行——两张表说的是同一件事。"""
        row = TABLE_17_1[2025]
        self.assertAlmostEqual(row["total"], PROVINCIAL_TOTAL[1], places=2)
        self.assertAlmostEqual(row["intl"], PROVINCIAL_TOTAL[3], places=2)
        self.assertAlmostEqual(row["domestic"], PROVINCIAL_TOTAL[5], places=2)

    def test_the_inbound_half_matches_what_the_province_released(self) -> None:
        """⭐ 外部互证：入境那半与省里三处发布的「旅游外汇收入 2132.9 亿元」分毫不差。

        省发改委 2026-02-06 发布会、省文旅厅 2026-05-19「5·19 中国旅游日」主会场
        发布、文旅部官网 2026-06-04，三处都是同一个数。
        """
        self.assertAlmostEqual(TABLE_17_1[2025]["intl"], INBOUND_RELEASED, places=1)

    def test_the_two_cells_are_the_figures_this_table_prints(self) -> None:
        """档案里广东那两格，就是这张表印的数；出处要点名这张表、地址要给这个地址。"""
        full = self.gd.get("tourism_revenue") or {}
        domestic = self.gd.get("tourism_revenue_domestic") or {}
        self.assertAlmostEqual(float(full["value"]), TABLE_17_1[2025]["total"], places=2)
        self.assertAlmostEqual(
            float(domestic["value"]), TABLE_17_1[2025]["domestic"], places=2
        )
        for rec in (full, domestic):
            self.assertEqual(rec.get("year"), 2025)
            self.assertEqual(rec.get("unit"), "亿元")
            self.assertIn("表17-1", rec.get("source") or "")
            self.assertEqual(rec.get("url"), URL_17_1)

    def test_the_domestic_half_is_exactly_the_gap_to_the_inbound_half(self) -> None:
        """两格相减 ＝ 入境那半：12413.56 − 10280.66 ＝ 2132.90。

        这也是 `INBOUND_SPEND` 那道闸门对广东做的事：**全口径 − 国内那一半**
        应当正好是官方公布的入境那半。
        """
        full = float((self.gd.get("tourism_revenue") or {})["value"])
        domestic = float((self.gd.get("tourism_revenue_domestic") or {})["value"])
        self.assertAlmostEqual(full - domestic, TABLE_17_1[2025]["intl"], places=2)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

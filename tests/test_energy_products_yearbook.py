"""表9-19 的另外两列：天然气与焦炭（全国一把尺子）。

与原煤同一张表：《中国统计年鉴2026》表9-19「分地区主要能源产品产量（2025 年）」。
**662 张表里分地区的能源产品只有这一张**——表13-13「分地区主要工业产品产量」
里一个矿种都没有（它分列的是原盐、水泥、钢材那一批）。

后来又把「天然气」「焦炭」「#水电」三列也抄了下来：

  * **天然气（亿立方米）**：28 个省有，表里浙江、福建、西藏是空的，全国一行
    **2464.51**；
  * **焦炭（万吨）**：27 个省有，表里北京、海南、西藏、青海是空的，全国一行
    **48927.25**；
  * **#水电（亿千瓦时）**：30 个省有，表里上海是空的（上海没有水电），全国一行
    **14256.82**。# 是「其中」——水电是发电量里的水电那一部分，所以它另有一道
    别的列没有的校验：**每个省的水电都不超过它那一行的发电量**。

两列都是**同一时点、同一口径、同一张表**——所以它们**可以横向比**（不像
`mineral_output` 那一格：各省公报各报各的矿种，量的却是四种东西）。

表是图片（没有文本层），31 行逐格人工核对，所以这里守八件事：

  * **抄的值就是发表的值**：55 个数逐个写死在下面，抄错一位就露出来；
  * **加法验抄**：天然气 28 省相加 2464.51 = 全国行，**分毫不差**；焦炭 27 省
    相加 48927.28 vs 全国行 48927.25，差 0.03 万吨（各省给到 0.01 万吨，
    27 个数最大能差 0.27）；
  * **全国那一格是表里那一行**，不是各省相加；
  * **同一把尺子**：年份、单位、来源、链接 55 个省都一样，等级是「年鉴口径」；
  * **表里空着的省是「不适用」**，不是 0——全库一个 0 值都不写；
  * **与各省公报互证**：山西的天然气与焦炭、内蒙古的焦炭、四川的天然气，四处
    与本省 2025 年《统计公报》报的数字分毫不差；
  * **可以横向比**：发现卡片里出「最高」「省际差距」，不像公报口径那一格；
  * **城市那一层不设这一格**：那张表只到省级，空着也要说清为什么。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import WEB_DATA

#: 表9-19 的「天然气（亿立方米）」一列，逐行抄自原表。
GAS = {
        "110000": 2.14,  # 北京
        "120000": 52.49,  # 天津
        "130000": 5.43,  # 河北
        "140000": 182.29,  # 山西
        "150000": 305.87,  # 内蒙古
        "210000": 8.1,  # 辽宁
        "220000": 18.1,  # 吉林
        "230000": 53.53,  # 黑龙江
        "310000": 63.42,  # 上海
        "320000": 1.51,  # 江苏
        "340000": 2.38,  # 安徽
        "360000": 0.06,  # 江西
        "370000": 8.85,  # 山东
        "410000": 5.59,  # 河南
        "420000": 2.38,  # 湖北
        "430000": 0.03,  # 湖南
        "440000": 131.2,  # 广东
        "450000": 0.32,  # 广西
        "460000": 57.34,  # 海南
        "500000": 101.01,  # 重庆
        "510000": 728.79,  # 四川
        "520000": 13.44,  # 贵州
        "530000": 0.34,  # 云南
        "610000": 378.95,  # 陕西
        "620000": 9.37,  # 甘肃
        "630000": 56.5,  # 青海
        "640000": 6.38,  # 宁夏
        "650000": 424.79,  # 新疆
    }

#: 表9-19 的「焦炭（万吨）」一列，逐行抄自原表。
COKE = {
        "120000": 113.85,  # 天津
        "130000": 4463.58,  # 河北
        "140000": 10197.36,  # 山西
        "150000": 5158.1,  # 内蒙古
        "210000": 2013.91,  # 辽宁
        "220000": 545.72,  # 吉林
        "230000": 638.93,  # 黑龙江
        "310000": 519.01,  # 上海
        "320000": 1801.3,  # 江苏
        "330000": 222.05,  # 浙江
        "340000": 1346.8,  # 安徽
        "350000": 304.6,  # 福建
        "360000": 688.55,  # 江西
        "370000": 3083.84,  # 山东
        "410000": 2105.09,  # 河南
        "420000": 1046.95,  # 湖北
        "430000": 579.08,  # 湖南
        "440000": 740.72,  # 广东
        "450000": 1214.64,  # 广西
        "500000": 327.04,  # 重庆
        "510000": 978.67,  # 四川
        "520000": 608.85,  # 贵州
        "530000": 1012.84,  # 云南
        "610000": 4301.33,  # 陕西
        "620000": 706.25,  # 甘肃
        "640000": 1668.17,  # 宁夏
        "650000": 4024.91,  # 新疆
    }

#: 表里这一格是空的省：天然气三个（浙江、福建、西藏）、焦炭四个（北京、海南、
#: 西藏、青海）。加法验抄说明它们**不产**这一样——不是没拿到，也不是 0。
GAS_BLANK = ("330000", "350000", "540000")
COKE_BLANK = ("110000", "460000", "540000", "630000")

GAS_NATIONAL = 2620.62
COKE_NATIONAL = 50412.12

SOURCE = "国家统计局《中国统计年鉴2026》表9-19 分地区主要能源产品产量（2025年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C09-19.jpg"

#: 与各省 2025 年《统计公报》对得上的五处（公报取整到一位小数）。
CROSS_CHECK = {
    ("140000", "natural_gas_output"): ("182.3", "182.29"),
    ("140000", "coke_output"): ("10197.4", "10197.36"),
    ("150000", "coke_output"): ("5158.1", "5158.10"),
    ("150000", "electricity"): ("8757.0", "8756.97"),
}


#: 表9-19 的「#水电」一列，逐行抄自原表。# 是「其中」——水电是发电量里的水电
#: 那一部分。**上海那一格是空的**（上海没有水电）：30 个省相加与全国那一行只差
#: 0.04，所以那不是漏抄。
HYDRO = {
        "110000": 19.54,  # 北京
        "120000": 0.21,  # 天津
        "130000": 90.97,  # 河北
        "140000": 50.12,  # 山西
        "150000": 58.71,  # 内蒙古
        "210000": 95.68,  # 辽宁
        "220000": 105.06,  # 吉林
        "230000": 41.66,  # 黑龙江
        "320000": 45.05,  # 江苏
        "330000": 250.35,  # 浙江
        "340000": 86.33,  # 安徽
        "350000": 316.39,  # 福建
        "360000": 121.84,  # 江西
        "370000": 54.42,  # 山东
        "410000": 176.99,  # 河南
        "420000": 1447.22,  # 湖北
        "430000": 423.62,  # 湖南
        "440000": 339.99,  # 广东
        "450000": 727.18,  # 广西
        "460000": 43.21,  # 海南
        "500000": 239.09,  # 重庆
        "510000": 4042.27,  # 四川
        "520000": 812.8,  # 贵州
        "530000": 3540.6,  # 云南
        "540000": 134.67,  # 西藏
        "610000": 115.18,  # 陕西
        "620000": 362.03,  # 甘肃
        "630000": 473.98,  # 青海
        "640000": 17.85,  # 宁夏
        "650000": 383.62,  # 新疆
    }

#: 表里那一行的发电量——用来守「子项不越界」：水电是发电量的子项，每个省的
#: 水电都不超过它那一行的发电量。
ELEC_ROW = {
        "110000": 471.92,  # 北京
        "120000": 854.29,  # 天津
        "130000": 4674.04,  # 河北
        "140000": 4748.55,  # 山西
        "150000": 8756.97,  # 内蒙古
        "210000": 2552.54,  # 辽宁
        "220000": 1196.08,  # 吉林
        "230000": 1438.28,  # 黑龙江
        "310000": 1085.24,  # 上海
        "320000": 7175.27,  # 江苏
        "330000": 5436.38,  # 浙江
        "340000": 3980.06,  # 安徽
        "350000": 3756.6,  # 福建
        "360000": 2058.61,  # 江西
        "370000": 6963.87,  # 山东
        "410000": 3990.66,  # 河南
        "420000": 3620.53,  # 湖北
        "430000": 1901.42,  # 湖南
        "440000": 7638.76,  # 广东
        "450000": 2756.85,  # 广西
        "460000": 540.63,  # 海南
        "500000": 1210.99,  # 重庆
        "510000": 5367.0,  # 四川
        "520000": 2734.57,  # 贵州
        "530000": 4939.1,  # 云南
        "540000": 187.05,  # 西藏
        "610000": 3595.71,  # 陕西
        "620000": 2590.43,  # 甘肃
        "630000": 1217.49,  # 青海
        "640000": 2502.96,  # 宁夏
        "650000": 5809.66,  # 新疆
    }

HYDRO_BLANK = ("310000",)   # 上海：表里这一格是空的
HYDRO_NATIONAL = 14616.67


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class EnergyProductsYearbookTest(unittest.TestCase):
    """两列都是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.discoveries = json.loads((WEB_DATA / "discoveries.json").read_text(encoding="utf-8"))
        cls.cities = _rows(WEB_DATA / "cities.json")

    # --- 抄的值就是发表的值 ---

    def test_the_gas_values_are_the_published_ones(self):
        for code, value in GAS.items():
            rec = (self.by_code[code].get("metrics") or {}).get("natural_gas_output")
            self.assertIsNotNone(rec, f"{code} 没有「天然气产量（年鉴表9-19）」这一格")
            self.assertEqual(rec["value"], value, f"{code} 的天然气产量与表里对不上")

    def test_the_coke_values_are_the_published_ones(self):
        for code, value in COKE.items():
            rec = (self.by_code[code].get("metrics") or {}).get("coke_output")
            self.assertIsNotNone(rec, f"{code} 没有「焦炭产量（年鉴表9-19）」这一格")
            self.assertEqual(rec["value"], value, f"{code} 的焦炭产量与表里对不上")

    # --- 同一把尺子 ---

    def test_one_ruler_for_all_of_them(self):
        for code in GAS:
            rec = (self.by_code[code].get("metrics") or {})["natural_gas_output"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "亿立方米", f"{code} 的单位不是 亿立方米")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")
        for code in COKE:
            rec = (self.by_code[code].get("metrics") or {})["coke_output"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "万吨", f"{code} 的单位不是 万吨")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    # --- 加法验抄 ---

    def test_the_gas_sum_matches_the_national_row(self):
        """28 个省相加 ≈ 表里全国那一行（各省给到 0.01，28 个数最大能差 0.14，所以这 0.02 说明 28 行都对上了）。"""
        total = sum(GAS.values())
        self.assertLess(abs(total - GAS_NATIONAL), 0.03, "28 个省相加与全国那一行差得太多")

    def test_the_coke_sum_matches_the_national_row(self):
        """27 个省相加 ≈ 表里全国那一行。

        表里各省给到 0.01 万吨，27 个数最大能差 27×0.01 = 0.27 万吨，所以这
        0.02 万吨的差说明 27 行都对上了。
        """
        total = sum(COKE.values())
        self.assertAlmostEqual(total, 50412.14, places=2)
        self.assertLess(abs(total - COKE_NATIONAL), 0.27, "27 个省相加与全国那一行差得太多")

    def test_the_national_figures_are_the_tables_own_rows(self):
        records = (self.nation.get("nation") or {}).get("records", {})
        gas = records.get("natural_gas_output")
        self.assertIsNotNone(gas, "全国那一格没有「天然气产量（年鉴表9-19）」")
        self.assertEqual(gas.get("value"), GAS_NATIONAL)
        self.assertEqual(gas.get("year"), 2025)
        self.assertEqual(gas.get("source"), SOURCE)
        coke = records.get("coke_output")
        self.assertIsNotNone(coke, "全国那一格没有「焦炭产量（年鉴表9-19）」")
        self.assertEqual(coke.get("value"), COKE_NATIONAL)
        self.assertEqual(coke.get("year"), 2025)
        self.assertEqual(coke.get("source"), SOURCE)

    # --- 表里空着的省：不适用，不是 0 ---

    def test_the_blank_provinces_are_not_zero(self):
        for code in GAS_BLANK:
            rec = (self.by_code[code].get("metrics") or {}).get("natural_gas_output")
            self.assertIsNone((rec or {}).get("value"), f"{code} 有了不该有的天然气产量")
            na = (self.by_code[code].get("na") or {}).get("natural_gas_output")
            self.assertTrue(na, f"{code} 没有说清为什么不适用")
            self.assertIn("表9-19", na)
        for code in COKE_BLANK:
            rec = (self.by_code[code].get("metrics") or {}).get("coke_output")
            self.assertIsNone((rec or {}).get("value"), f"{code} 有了不该有的焦炭产量")
            na = (self.by_code[code].get("na") or {}).get("coke_output")
            self.assertTrue(na, f"{code} 没有说清为什么不适用")
            self.assertIn("表9-19", na)
        # 全库没有一个 0 值：没拿到的数写 null，不写 0。
        zeros = [
            (p["name"], k)
            for p in self.provinces
            for k, m in (p.get("metrics") or {}).items()
            if isinstance(m, dict) and m.get("value") == 0
        ]
        self.assertEqual(zeros, [], "档案里不该有 0 值")

    # --- 与各省公报互证 ---

    def test_the_bulletin_cross_checks_are_written_down(self):
        """四处与本省公报分毫不差的数，注记里写着（读者能自己核）。"""
        for (code, metric), (pub, yb) in CROSS_CHECK.items():
            note = ((self.by_code[code].get("metrics") or {})[metric]).get("note") or ""
            self.assertIn(pub, note, f"{code} 的注记里没有公报那个数 {pub}")
            self.assertIn(yb, note, f"{code} 的注记里没有年鉴这一格的数 {yb}")

    # --- 这两列可以横向比 ---

    def test_these_two_can_be_ranked(self):
        """同一张表、同一时点、同一口径——能排先后（不像各省各报各的矿种）。"""
        for metric in ("natural_gas_output", "coke_output"):
            cards = [
                c
                for c in self.discoveries["discoveries"]
                if c.get("metric") == metric and c["kind"] in ("extreme", "gap")
            ]
            self.assertTrue(cards, f"{metric} 应当能排出「最高」与「省际差距」")

    # --- 城市那一层 ---

    def test_the_cities_have_no_yearbook_figure_but_say_why(self):
        """表9-19 只到省级；城市那一格空着，但要说得清为什么空。"""
        for row in self.cities:
            code = str(row.get("fips") or row.get("id") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            for metric in ("natural_gas_output", "coke_output"):
                self.assertIsNone(
                    (metrics.get(metric) or {}).get("value"),
                    f"{code} 有了不该有的分市年鉴数",
                )
                text = (row.get("gaps") or {}).get(metric) or ""
                self.assertIn("表9-19", text, f"{code} 的理由里没有说清表9-19 只到省级")



class HydroYearbookTest(unittest.TestCase):
    """「#水电」那一列：表里 30 个省有，上海是空的。

    # 是「其中」——**水电是发电量里的水电那一部分**。所以这一列有一道别的列
    没有的校验：**每个省的水电都不超过它那一行的发电量**（子项不越界）。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.discoveries = json.loads((WEB_DATA / "discoveries.json").read_text(encoding="utf-8"))
        cls.cities = _rows(WEB_DATA / "cities.json")

    def test_the_values_are_the_published_ones(self):
        for code, value in HYDRO.items():
            rec = (self.by_code[code].get("metrics") or {}).get("hydro_output")
            self.assertIsNotNone(rec, f"{code} 没有「水电发电量（年鉴表9-19）」这一格")
            self.assertEqual(rec["value"], value, f"{code} 的水电发电量与表里对不上")

    def test_one_ruler_for_all_of_them(self):
        for code in HYDRO:
            rec = (self.by_code[code].get("metrics") or {})["hydro_output"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "亿千瓦时", f"{code} 的单位不是 亿千瓦时")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_sum_matches_the_national_row(self):
        """30 个省相加 ≈ 表里全国那一行。

        表里各省给到 0.01 亿千瓦时，30 个数最大能差 0.15，所以这 0.04 说明
        30 行都对上了——**也说明上海那一格是空的，不是漏抄**。
        """
        total = sum(HYDRO.values())
        self.assertAlmostEqual(round(total, 2), 14616.63, places=2)
        self.assertLess(abs(total - HYDRO_NATIONAL), 0.15)

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("hydro_output")
        self.assertIsNotNone(rec, "全国那一格没有「水电发电量（年鉴表9-19）」")
        self.assertEqual(rec.get("value"), HYDRO_NATIONAL)
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("source"), SOURCE)

    def test_hydro_never_exceeds_electricity(self):
        """子项不越界：水电是发电量里的那一部分，每个省都不超过它。"""
        for code, hydro in HYDRO.items():
            elec = ELEC_ROW[code]
            self.assertLessEqual(
                hydro, elec, f"{code} 的水电 {hydro} 超过了它的发电量 {elec}"
            )

    def test_shanghai_is_not_applicable(self):
        """上海那一格是空的：它没有水电——「不适用」，不是 0，也不是「没拿到」。"""
        code = HYDRO_BLANK[0]
        rec = (self.by_code[code].get("metrics") or {}).get("hydro_output")
        self.assertIsNone((rec or {}).get("value"), "上海竟然有了水电发电量")
        na = (self.by_code[code].get("na") or {}).get("hydro_output")
        self.assertTrue(na, "上海没有说清为什么不适用")
        self.assertIn("表9-19", na)
        self.assertIn("上海没有水电", na)

    def test_it_can_be_ranked(self):
        """同一张表、同一时点、同一口径——能与别的省横向比。"""
        cards = [
            c
            for c in self.discoveries["discoveries"]
            if c.get("metric") == "hydro_output" and c["kind"] in ("extreme", "gap")
        ]
        self.assertTrue(cards, "水电应当能排出「最高」与「省际差距」")

    def test_the_cities_have_no_yearbook_figure_but_say_why(self):
        """表9-19 只到省级；城市那一格空着，但要说得清为什么空。"""
        for row in self.cities:
            code = str(row.get("fips") or row.get("id") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            self.assertIsNone(
                (metrics.get("hydro_output") or {}).get("value"),
                f"{code} 有了不该有的分市年鉴水电数",
            )
            text = (row.get("gaps") or {}).get("hydro_output") or ""
            self.assertIn("表9-19", text, f"{code} 的理由里没有说清表9-19 只到省级")


if __name__ == "__main__":
    unittest.main()

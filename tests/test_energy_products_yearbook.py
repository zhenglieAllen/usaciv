"""表9-19 的另外两列：天然气与焦炭（全国一把尺子）。

与原煤同一张表：《中国统计年鉴2025》表9-19「分地区主要能源产品产量（2024 年）」。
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
    与本省 2024 年《统计公报》报的数字分毫不差；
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
    "110000": 1.20,    # 北京
    "120000": 45.42,   # 天津
    "130000": 5.05,    # 河北
    "140000": 167.39,  # 山西
    "150000": 309.99,  # 内蒙古
    "210000": 8.13,    # 辽宁
    "220000": 18.27,   # 吉林
    "230000": 53.85,   # 黑龙江
    "310000": 50.25,   # 上海
    "320000": 1.38,    # 江苏
    "340000": 2.54,    # 安徽
    "360000": 0.09,    # 江西
    "370000": 8.60,    # 山东
    "410000": 4.27,    # 河南
    "420000": 2.11,    # 湖北
    "430000": 0.20,    # 湖南
    "440000": 126.69,  # 广东
    "450000": 0.33,    # 广西
    "460000": 35.64,   # 海南
    "500000": 98.92,   # 重庆
    "510000": 656.68,  # 四川
    "520000": 11.91,   # 贵州
    "530000": 0.20,    # 云南
    "610000": 359.21,  # 陕西
    "620000": 9.12,    # 甘肃
    "630000": 59.46,   # 青海
    "640000": 4.86,    # 宁夏
    "650000": 422.75,  # 新疆
}

#: 表9-19 的「焦炭（万吨）」一列，逐行抄自原表。
COKE = {
    "120000": 141.93,   # 天津
    "130000": 4358.75,  # 河北
    "140000": 9211.59,  # 山西
    "150000": 5022.49,  # 内蒙古
    "210000": 1917.56,  # 辽宁
    "220000": 454.53,   # 吉林
    "230000": 661.95,   # 黑龙江
    "310000": 476.82,   # 上海
    "320000": 1840.09,  # 江苏
    "330000": 213.62,   # 浙江
    "340000": 1311.96,  # 安徽
    "350000": 293.81,   # 福建
    "360000": 665.57,   # 江西
    "370000": 3172.01,  # 山东
    "410000": 2314.58,  # 河南
    "420000": 981.58,   # 湖北
    "430000": 613.61,   # 湖南
    "440000": 746.71,   # 广东
    "450000": 1221.00,  # 广西
    "500000": 290.88,   # 重庆
    "510000": 939.61,   # 四川
    "520000": 403.02,   # 贵州
    "530000": 1035.79,  # 云南
    "610000": 4555.29,  # 陕西
    "620000": 669.78,   # 甘肃
    "640000": 1619.83,  # 宁夏
    "650000": 3792.92,  # 新疆
}

#: 表里这一格是空的省：天然气三个（浙江、福建、西藏）、焦炭四个（北京、海南、
#: 西藏、青海）。加法验抄说明它们**不产**这一样——不是没拿到，也不是 0。
GAS_BLANK = ("330000", "350000", "540000")
COKE_BLANK = ("110000", "460000", "540000", "630000")

GAS_NATIONAL = 2464.51
COKE_NATIONAL = 48927.25

SOURCE = "国家统计局《中国统计年鉴2025》表9-19 分地区主要能源产品产量（2024年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2025/html/C09-19.jpg"

#: 与各省 2024 年《统计公报》对得上的四处（公报取整到一位小数）。
CROSS_CHECK = {
    ("140000", "natural_gas_output"): ("167.4", "167.39"),
    ("140000", "coke_output"): ("9211.6", "9211.59"),
    ("150000", "coke_output"): ("5022.5", "5022.49"),
    ("510000", "natural_gas_output"): ("656.6", "656.68"),
}


#: 表9-19 的「#水电」一列，逐行抄自原表。# 是「其中」——水电是发电量里的水电
#: 那一部分。**上海那一格是空的**（上海没有水电）：30 个省相加与全国那一行只差
#: 0.01，所以那不是漏抄。
HYDRO = {
    "110000": 9.44,    # 北京
    "120000": 0.14,    # 天津
    "130000": 65.38,   # 河北
    "140000": 48.33,   # 山西
    "150000": 55.44,   # 内蒙古
    "210000": 77.71,   # 辽宁
    "220000": 124.78,  # 吉林
    "230000": 47.48,   # 黑龙江
    "320000": 32.73,   # 江苏
    "330000": 263.31,  # 浙江
    "340000": 94.52,   # 安徽
    "350000": 445.19,  # 福建
    "360000": 188.82,  # 江西
    "370000": 54.53,   # 山东
    "410000": 146.08,  # 河南
    "420000": 1305.91, # 湖北
    "430000": 509.93,  # 湖南
    "440000": 429.57,  # 广东
    "450000": 614.85,  # 广西
    "460000": 30.77,   # 海南
    "500000": 218.40,  # 重庆
    "510000": 4045.43, # 四川
    "520000": 616.60,  # 贵州
    "530000": 3304.33, # 云南
    "540000": 132.71,  # 西藏
    "610000": 88.85,   # 陕西
    "620000": 396.01,  # 甘肃
    "630000": 507.27,  # 青海
    "640000": 19.84,   # 宁夏
    "650000": 382.46,  # 新疆
}

#: 表里那一行的发电量——用来守「子项不越界」：水电是发电量的子项，每个省的
#: 水电都不超过它那一行的发电量。
ELEC_ROW = {
    "110000": 455.64, "120000": 879.95, "130000": 4334.58, "140000": 4629.49,
    "150000": 8344.00, "210000": 2379.37, "220000": 1179.62, "230000": 1372.34,
    "310000": 1078.02, "320000": 6807.37, "330000": 4983.55, "340000": 3863.46,
    "350000": 3584.41, "360000": 1963.38, "370000": 6773.25, "410000": 3832.45,
    "420000": 3498.65, "430000": 1900.11, "440000": 7354.51, "450000": 2602.85,
    "460000": 515.29, "500000": 1210.10, "510000": 5307.27, "520000": 2556.10,
    "530000": 4646.34, "540000": 171.63, "610000": 3374.06, "620000": 2271.50,
    "630000": 1153.50, "640000": 2368.02, "650000": 5478.02,
}

HYDRO_BLANK = ("310000",)   # 上海：表里这一格是空的
HYDRO_NATIONAL = 14256.82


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
            self.assertEqual(rec.get("year"), 2024, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "亿立方米", f"{code} 的单位不是 亿立方米")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")
        for code in COKE:
            rec = (self.by_code[code].get("metrics") or {})["coke_output"]
            self.assertEqual(rec.get("year"), 2024, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "万吨", f"{code} 的单位不是 万吨")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    # --- 加法验抄 ---

    def test_the_gas_sum_matches_the_national_row(self):
        """28 个省相加 = 表里全国那一行，分毫不差（差在小数最后一位以内）。"""
        total = sum(GAS.values())
        self.assertEqual(round(total, 2), GAS_NATIONAL)
        self.assertLess(abs(total - GAS_NATIONAL), 0.005)

    def test_the_coke_sum_matches_the_national_row(self):
        """27 个省相加 ≈ 表里全国那一行。

        表里各省给到 0.01 万吨，27 个数最大能差 27×0.01 = 0.27 万吨，所以这
        0.03 万吨的差说明 27 行都对上了。
        """
        total = sum(COKE.values())
        self.assertEqual(total, 48927.28)
        self.assertLess(abs(total - COKE_NATIONAL), 0.27, "27 个省相加与全国那一行差得太多")

    def test_the_national_figures_are_the_tables_own_rows(self):
        records = (self.nation.get("nation") or {}).get("records", {})
        gas = records.get("natural_gas_output")
        self.assertIsNotNone(gas, "全国那一格没有「天然气产量（年鉴表9-19）」")
        self.assertEqual(gas.get("value"), GAS_NATIONAL)
        self.assertEqual(gas.get("year"), 2024)
        self.assertEqual(gas.get("source"), SOURCE)
        coke = records.get("coke_output")
        self.assertIsNotNone(coke, "全国那一格没有「焦炭产量（年鉴表9-19）」")
        self.assertEqual(coke.get("value"), COKE_NATIONAL)
        self.assertEqual(coke.get("year"), 2024)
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
            self.assertEqual(rec.get("year"), 2024, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), "亿千瓦时", f"{code} 的单位不是 亿千瓦时")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_sum_matches_the_national_row(self):
        """30 个省相加 ≈ 表里全国那一行。

        表里各省给到 0.01 亿千瓦时，30 个数最大能差 0.15，所以这 0.01 说明
        30 行都对上了——**也说明上海那一格是空的，不是漏抄**。
        """
        total = sum(HYDRO.values())
        self.assertEqual(round(total, 2), 14256.81)
        self.assertLess(abs(total - HYDRO_NATIONAL), 0.15)

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("hydro_output")
        self.assertIsNotNone(rec, "全国那一格没有「水电发电量（年鉴表9-19）」")
        self.assertEqual(rec.get("value"), HYDRO_NATIONAL)
        self.assertEqual(rec.get("year"), 2024)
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

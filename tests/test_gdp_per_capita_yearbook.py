"""人均 GDP：全国一把尺子的那一份（《中国统计年鉴2026》表3-9）。

各省公报公布的人均地区生产总值不是同一件事：**吉林、黑龙江、上海、山东这
4 个省的公报根本不公布这一项**（原文里的「人均」是人均可支配收入与人均消费
支出），其余 27 个省有，2025 年。

全国一把尺子的是《中国统计年鉴2026》表3-9「地区生产总值（2025年）」里的
「人均地区生产总值」一列：**31 个省同一时点（2025 年）、同一口径**，可以横向
比。它与各省公报自己报的那个数不是同一时点，所以另起一格
（`gdp_per_capita_yearbook`）、另起一层（「人均 GDP」图层）。表3-9 是**分地区
表，没有全国那一行**——全国那一格取国家统计局 2025 年公报的 99665 元。

这一格是照着图片一张表抄的，所以这里守七件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个数逐个写死在下面，抄错一位就露出来；
  * **行内自洽**：每一行的三次产业增加值相加 = 地区生产总值（表里另外两列
    也抄在下面作判据）；
  * **隐含人口对得上**：人均 × 年平均常住人口 ≈ 地区生产总值，倒推出来的人口
    落在各省 2025 年公报公布的年末常住人口附近（±1%，年末与年平均本来就差
    一点）——抄错一位小数，这一关就露出来；
  * **加法验抄（这一张表唯一能做的加法）**：31 个省的地区生产总值相加
    1458468.3 亿元，比全国 2025 年的 1401879 亿元**少 0.61%**——地区数据之和
    不等于全国核算，这是统计部门自己的校正；读错一行，这一关就露出来；
  * **全国那一格不是 31 个省相加**：人均不能相加（人均是除法），它取国家
    统计局 2025 年公报的全国值；
  * **旧的那一格原封不动**：仍是各省公报自己报的 27 个省，没有被这一格顶掉。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表3-9 的一行：地区生产总值、三次产业增加值、人均地区
#: 生产总值。逐行抄自原表（表是图片，没有文本层，31 行逐格人工核对）。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最大的是广东 145846.8，最小的是西藏 3031.9。
TABLE = {
        "110000": (52073.4, 109.2, 7187.4, 44776.9, 238705),  # 北京
        "120000": (18539.8, 293.6, 6154.5, 12091.8, 135972),  # 天津
        "130000": (49305.2, 4514.5, 17622.4, 27168.3, 66936),  # 河北
        "140000": (25495.7, 1410.5, 10305.0, 13780.2, 74223),  # 山西
        "150000": (26710.3, 3036.8, 11292.7, 12380.8, 112181),  # 内蒙古
        "210000": (33182.9, 2763.0, 11027.6, 19392.4, 80094),  # 辽宁
        "220000": (14973.9, 1670.7, 4716.3, 8586.9, 64906),  # 吉林
        "230000": (16878.0, 3352.6, 4008.8, 9516.6, 55980),  # 黑龙江
        "310000": (56708.7, 99.4, 11650.6, 44958.7, 228434),  # 上海
        "320000": (142351.5, 5369.7, 60038.2, 76943.7, 167040),  # 江苏
        "330000": (94545.0, 2657.3, 35682.2, 56205.5, 141418),  # 浙江
        "340000": (52989.5, 3551.6, 20055.0, 29382.9, 86832),  # 安徽
        "350000": (60199.5, 3354.4, 25497.3, 31347.7, 143623),  # 福建
        "360000": (36020.0, 2649.9, 14274.5, 19095.6, 80259),  # 江西
        "370000": (103197.5, 6774.9, 40541.4, 55881.1, 102567),  # 山东
        "410000": (66632.8, 5538.1, 24926.8, 36167.9, 68240),  # 河南
        "420000": (62660.9, 5380.7, 21865.9, 35414.3, 107619),  # 湖北
        "430000": (55308.7, 4951.8, 19915.5, 30441.4, 84888),  # 湖南
        "440000": (145846.8, 5891.8, 54993.5, 84961.5, 113769),  # 广东
        "450000": (29727.4, 4631.7, 9577.2, 15518.5, 59443),  # 广西
        "460000": (8108.9, 1642.6, 1463.9, 5002.4, 77117),  # 海南
        "500000": (33757.9, 2124.1, 11787.7, 19846.0, 105874),  # 重庆
        "510000": (67665.3, 5751.4, 23260.2, 38653.8, 81124),  # 四川
        "520000": (23562.2, 3023.3, 7298.2, 13240.6, 61066),  # 贵州
        "530000": (32765.8, 4320.8, 10500.6, 17944.4, 70472),  # 云南
        "540000": (3031.9, 283.5, 1156.2, 1592.1, 81502),  # 西藏
        "610000": (36551.1, 2746.5, 14521.2, 19283.4, 92663),  # 陕西
        "620000": (13697.5, 1773.0, 4558.2, 7366.3, 55897),  # 甘肃
        "630000": (4121.8, 398.5, 1719.9, 2003.5, 69567),  # 青海
        "640000": (5696.5, 469.9, 2360.4, 2866.2, 77981),  # 宁夏
        "650000": (21462.1, 2816.3, 8189.9, 10456.0, 81574),  # 新疆
    }

#: 各省 2025 年公报公布的年末常住人口（万人）。抄自各省自己的统计公报——
#: 用来验「人均 × 年平均人口 ≈ 地区生产总值」：倒推出来的人口要落在这个数
#: 附近（年末与年平均本来差一点，所以留 ±1% 的余地）。
POPULATION = {
        "110000": 2180.0,  # 北京
        "120000": 1363.0,  # 天津
        "130000": 7354.0,  # 河北
        "140000": 3424.01,  # 山西
        "150000": 2374.0,  # 内蒙古
        "210000": 4131.0,  # 辽宁
        "220000": 2296.69,  # 吉林
        "230000": 3001.0,  # 黑龙江
        "310000": 2485.41,  # 上海
        "320000": 8518.0,  # 江苏
        "330000": 6701.0,  # 浙江
        "340000": 6082.0,  # 安徽
        "350000": 4190.0,  # 福建
        "360000": 4474.0,  # 江西
        "370000": 10043.0,  # 山东
        "410000": 9744,  # 河南
        "420000": 5811.0,  # 湖北
        "430000": 6492.0,  # 湖南
        "440000": 12859,  # 广东
        "450000": 4989.0,  # 广西
        "460000": 1055.0,  # 海南
        "500000": 3187.26,  # 重庆
        "510000": 8318,  # 四川
        "520000": 3857.0,  # 贵州
        "530000": 4644.0,  # 云南
        "540000": 374.0,  # 西藏
        "610000": 3936.0,  # 陕西
        "620000": 2443.0,  # 甘肃
        "630000": 592.0,  # 青海
        "640000": 732.0,  # 宁夏
        "650000": 2639.0,  # 新疆
    }

#: 31 个省的地区生产总值相加（亿元），与全国 2024 年的 1349084 亿元差 0.65%。
SUM_GDP = 1393768.5

#: 全国 2025 年的地区生产总值（亿元），国家统计局 2025 年公报。
NATIONAL_GDP = 1401879.0

#: 全国 2025 年的人均地区生产总值（元）：表3-9 没有全国那一行，这一格取
#: 国家统计局 2025 年公报的「人均国内生产总值」。
NATIONAL_PC = 99665

SOURCE = "国家统计局《中国统计年鉴2026》表3-9 地区生产总值（2025年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C03-09.jpg"
UNIT = "元/人"

#: 公报里不公布人均地区生产总价的四个省（2025 与 2026 两年的公报都没有）。
NO_BULLETIN = ("220000", "230000", "310000", "370000")


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class PerCapitaYearbookTest(unittest.TestCase):
    """这一格是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))

    def test_every_province_has_the_yearbook_figure(self):
        for code in TABLE:
            self.assertIn(code, self.by_code, f"{code} 不在档案里")
            metrics = self.by_code[code].get("metrics") or {}
            rec = metrics.get("gdp_per_capita_yearbook")
            self.assertIsNotNone(rec, f"{code} 没有「人均地区生产总值（年鉴表3-9）」这一格")
            self.assertIsNotNone(rec.get("value"), f"{code} 的这一格是空的")

    def test_one_ruler_for_all_of_them(self):
        for code in TABLE:
            rec = (self.by_code[code].get("metrics") or {})["gdp_per_capita_yearbook"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), UNIT, f"{code} 的单位不是 {UNIT}")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_values_are_the_published_ones(self):
        for code, row in TABLE.items():
            rec = (self.by_code[code].get("metrics") or {})["gdp_per_capita_yearbook"]
            self.assertEqual(rec["value"], row[4], f"{code} 的人均与表里对不上")

    def test_the_three_sectors_add_up_to_the_gdp(self):
        """行内自洽：三次产业增加值相加 = 地区生产总值。

        表里另外三列也抄在这里当判据——抄错一行或错一位小数，这一关就露出来。
        """
        for code, (gdp, p1, p2, p3, _pc) in TABLE.items():
            self.assertAlmostEqual(
                round(p1 + p2 + p3, 1), gdp, delta=0.15,
                msg=f"{code} 的三次产业相加对不上地区生产总值",
            )

    def test_the_implied_population_matches_the_bulletin(self):
        """人均 × 年平均常住人口 ≈ 地区生产总值。

        倒推出来的人口要落在各省 2025 年公报公布的年末常住人口附近——年末与
        年平均本来差一点点，所以留 ±1%。抄错一位小数，这一关就露出来。
        """
        for code, (gdp, _p1, _p2, _p3, pc) in TABLE.items():
            implied = gdp * 1e8 / pc / 1e4  # 万人
            year_end = POPULATION[code]
            self.assertAlmostEqual(
                implied / year_end, 1.0, delta=0.01,
                msg=f"{code} 倒推出来的人口 {implied:.1f} 万与公报的 {year_end} 万对不上",
            )

    def test_the_sum_of_the_gdp_column_sits_just_below_the_national_total(self):
        """加法验抄：这一张表唯一能做的加法。

        人均不能相加（人均是除法），所以验抄用的是同一张表里的地区生产总值
        那一列：31 个省相加 1340312.8 亿元，比全国 2024 年的 1349084 亿元少
        0.65%——地区数据之和不等于全国核算，是统计部门自己的校正。读错一行
        或错一位小数，这一关就露出来。
        """
        total = round(sum(row[0] for row in TABLE.values()), 1)
        self.assertAlmostEqual(total, SUM_GDP, delta=0.5)
        ratio = total / NATIONAL_GDP
        self.assertAlmostEqual(ratio, 1.0, delta=0.01)
        self.assertLess(ratio, 1.0, "31 个省相加比全国还多，这与已知的校正方向相反")

    def test_the_national_figure_is_not_a_sum_of_the_provinces(self):
        """全国那一格取国家统计局的全国值，不是 31 个省相加。"""
        rec = (self.nation.get("nation") or {}).get("records", {}).get("gdp_per_capita_yearbook")
        self.assertIsNotNone(rec, "全国那一格没有「人均地区生产总值（年鉴表3-9）」")
        self.assertEqual(rec.get("value"), NATIONAL_PC)
        self.assertEqual(rec.get("unit"), UNIT)
        self.assertEqual(rec.get("year"), 2025)
        self.assertIn("统计公报", rec.get("source") or "")
        # 人均不能相加：31 个省的人均加起来没有任何意思，全国那一格也不许
        # 由各省相加得到（见 core/stats.py 的 NOT_SUMMABLE）。
        self.assertNotEqual(rec["value"], sum(row[4] for row in TABLE.values()))

    def test_the_layer_draws_this_figure(self):
        lens = next(l for l in self.lenses["lenses"] if l["id"] == "gdp_per_capita")
        self.assertEqual(lens.get("metric"), "gdp_per_capita_yearbook")
        mapping = next(l for l in self.mapping["lenses"] if l["key"] == "gdp_per_capita")
        self.assertEqual(mapping.get("metric"), "gdp_per_capita_yearbook")
        # 图层的说明要说得出这一层用的是哪一把尺子。
        self.assertIn("表3-9", mapping.get("description") or "")
        # 31 个省都有 → 陆地上的格子全都着色（境外与海上那些格子本来就是
        # 无数据，不是这一层缺了）。
        values = lens.get("values") or []
        painted = [v for v in values if v is not None]
        self.assertEqual(len(painted), 9089, "陆地上的格子没有全部着色")

    def test_the_old_ruler_is_untouched(self):
        """各省公报自己报的那个数还在，而且没被这一格顶掉。"""
        have = [
            code
            for code, p in self.by_code.items()
            if (p.get("metrics") or {}).get("gdp_per_capita", {}).get("value") is not None
        ]
        self.assertEqual(len(have), 27, "公报口径的那一格不是 27 个省了")
        self.assertEqual(sorted(set(have) & set(NO_BULLETIN)), [], "不公布这一项的省却有值了")
        # 几处抄在这里，作为「没被动过」的凭据。
        for code, value in (("110000", 239000), ("320000", 167040), ("650000", 81574)):
            rec = (self.by_code[code].get("metrics") or {})["gdp_per_capita"]
            self.assertEqual(rec["value"], value, f"{code} 的公报口径那一格被改了")

    def test_both_rulers_are_on_the_province_profile(self):
        """两把尺子并排摆着，谁也不顶掉谁。"""
        for code in ("220000", "310000", "650000"):
            rec = (self.by_code[code].get("metrics") or {})
            self.assertIsNotNone(rec.get("gdp_per_capita_yearbook"))
        # 那 4 个省：公报那一格是空的，年鉴那一格有值——理由要说得出另一把
        # 尺子在哪。
        for code in NO_BULLETIN:
            rec = (self.by_code[code].get("metrics") or {})
            self.assertIsNone((rec.get("gdp_per_capita") or {}).get("value"))
            text = (self.by_code[code].get("gaps") or {}).get("gdp_per_capita") or ""
            self.assertIn("表3-9", text, f"{code} 的理由里没有指出年鉴那一格")
            self.assertIn("人均地区生产总值（年鉴表3-9）", text)

    def test_the_cities_have_no_yearbook_figure_but_say_why(self):
        """表3-9 只到省级；城市那一格空着，但要说得清为什么空。

        ⓘ **2027-01-02 那一轮之二改了这道闸门的措辞要求**：从前它要求每座城
        的理由里都出现「表3-9」这四个字——那是**整层**的理由（表3-9 是分省
        表，给不了分市的数）。可有些城有自己的专属理由（南昌、太原、海口），
        那些理由说的是**它们自己那一省**的情况（江西的 2026 版出了、山西的
        还没上线、海南只有 2025 版），句子里未必有「表3-9」。

        ⇒ ⇒ **要守住的是「说得清为什么空」，不是「出现哪几个字」**：理由不许
        空、不许只有一句话搪塞，且要点明是哪个表／哪条渠道的事。
        """
        cities = _rows(WEB_DATA / "cities.json")
        for row in cities:
            code = str(row.get("fips") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            self.assertIsNone(
                (metrics.get("gdp_per_capita_yearbook") or {}).get("value"),
                f"{code} 有了不该有的分市年鉴人均",
            )
            text = (row.get("gaps") or {}).get("gdp_per_capita_yearbook") or ""
            self.assertTrue(text, f"{code} 的这一格没有理由")
            self.assertGreater(
                len(text), 20, f"{code} 的理由只有一句话，说不清为什么空"
            )
            # 理由要点明是哪个表／哪条渠道的事——不能只是一句「取不到」。
            self.assertTrue(
                any(k in text for k in ("表", "年鉴", "公报")),
                f"{code} 的理由没有点明是哪个表／哪条渠道的事",
            )


if __name__ == "__main__":
    unittest.main()

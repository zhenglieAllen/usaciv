"""人均 GDP：全国一把尺子的那一份（《中国统计年鉴2025》表3-9）。

各省公报公布的人均地区生产总值不是同一件事：**吉林、黑龙江、上海、山东这
4 个省的公报根本不公布这一项**（原文里的「人均」是人均可支配收入与人均消费
支出），其余 27 个省有，2025 年。

全国一把尺子的是《中国统计年鉴2025》表3-9「地区生产总值（2024年）」里的
「人均地区生产总值」一列：**31 个省同一时点（2024 年）、同一口径**，可以横向
比。它与各省公报自己报的那个数不是同一时点，所以另起一格
（`gdp_per_capita_yearbook`）、另起一层（「人均 GDP」图层）。表3-9 是**分地区
表，没有全国那一行**——全国那一格取国家统计局 2024 年公报的 95749 元。

这一格是照着图片一张表抄的，所以这里守七件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个数逐个写死在下面，抄错一位就露出来；
  * **行内自洽**：每一行的三次产业增加值相加 = 地区生产总值（表里另外两列
    也抄在下面作判据）；
  * **隐含人口对得上**：人均 × 年平均常住人口 ≈ 地区生产总值，倒推出来的人口
    落在各省 2024 年公报公布的年末常住人口附近（±1%，年末与年平均本来就差
    一点）——抄错一位小数，这一关就露出来；
  * **加法验抄（这一张表唯一能做的加法）**：31 个省的地区生产总值相加
    1340312.8 亿元，比全国 2024 年的 1349084 亿元**少 0.65%**——地区数据之和
    不等于全国核算，这是统计部门自己的校正；读错一行，这一关就露出来；
  * **全国那一格不是 31 个省相加**：人均不能相加（人均是除法），它取国家
    统计局 2024 年公报的全国值；
  * **旧的那一格原封不动**：仍是各省公报自己报的 27 个省，没有被这一格顶掉。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2025》表3-9 的一行：地区生产总值、三次产业增加值、人均地区
#: 生产总值。逐行抄自原表（表是图片，没有文本层，31 行逐格人工核对）。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最大的是广东 141633.8，最小的是西藏 2764.9。
TABLE = {
    # code: (地区生产总值, 第一产业, 第二产业, 第三产业, 人均地区生产总值)
    "110000": (49843.1, 116.4, 7226.8, 42499.9, 228167),   # 北京
    "120000": (18024.3, 284.3, 6214.3, 11525.8, 132143),    # 天津
    "130000": (47526.9, 4522.3, 17470.5, 25534.1, 64352),   # 河北
    "140000": (25494.7, 1392.5, 11021.5, 13080.7, 73769),   # 山西
    "150000": (26314.6, 2872.6, 11604.4, 11837.6, 110011),  # 内蒙古
    "210000": (32612.7, 2565.7, 11503.3, 18543.7, 78236),   # 辽宁
    "220000": (14361.2, 1589.8, 4577.6, 8193.8, 61689),    # 吉林
    "230000": (16476.9, 3203.3, 4147.3, 9126.2, 54102),     # 黑龙江
    "310000": (53926.7, 99.7, 11637.6, 42189.4, 217140),    # 上海
    "320000": (137008.0, 5245.2, 59180.1, 72582.8, 160694),  # 江苏
    "330000": (90130.6, 2586.4, 34782.7, 52761.4, 135565),  # 浙江
    "340000": (50625.2, 3565.6, 19607.5, 27452.1, 82694),   # 安徽
    "350000": (57761.0, 3287.7, 24713.2, 29760.2, 137920),  # 福建
    "360000": (34202.5, 2605.1, 13688.5, 17908.8, 75862),   # 江西
    "370000": (98565.8, 6616.9, 39608.6, 52340.3, 97575),   # 山东
    "410000": (63590.0, 5491.4, 24346.2, 33752.4, 64888),   # 河南
    "420000": (60013.0, 5462.2, 21573.8, 32977.0, 102832),  # 湖北
    "430000": (53231.0, 4899.7, 19534.6, 28796.7, 81225),   # 湖南
    "440000": (141633.8, 5837.0, 54365.5, 81431.3, 111146),  # 广东
    "450000": (28649.4, 4751.5, 9301.0, 14596.9, 57071),    # 广西
    "460000": (7935.7, 1627.6, 1497.9, 4810.1, 75903),      # 海南
    "500000": (32193.2, 2135.8, 11690.7, 18366.7, 100903),  # 重庆
    "510000": (64697.0, 5619.9, 22816.9, 36260.2, 77333),   # 四川
    "520000": (22667.1, 2971.7, 7097.6, 12597.9, 58685),    # 贵州
    "530000": (31534.1, 4192.9, 10330.0, 17011.1, 67612),   # 云南
    "540000": (2764.9, 247.5, 1016.1, 1501.4, 75237),      # 西藏
    "610000": (35538.8, 2622.0, 14519.0, 18397.8, 89915),   # 陕西
    "620000": (13002.9, 1621.7, 4436.4, 6944.8, 52825),    # 甘肃
    "630000": (3950.8, 359.1, 1662.4, 1929.3, 66568),       # 青海
    "640000": (5502.8, 451.2, 2335.4, 2716.2, 75484),      # 宁夏
    "650000": (20534.1, 2572.0, 8135.9, 9826.2, 78660),     # 新疆
}

#: 各省 2024 年公报公布的年末常住人口（万人）。抄自各省自己的统计公报——
#: 用来验「人均 × 年平均人口 ≈ 地区生产总值」：倒推出来的人口要落在这个数
#: 附近（年末与年平均本来差一点，所以留 ±1% 的余地）。
POPULATION = {
    "110000": 2183.2,   # 北京
    "120000": 1364.0,   # 天津
    "130000": 7378.0,   # 河北
    "140000": 3445.96,  # 山西
    "150000": 2388.0,   # 内蒙古
    "210000": 4155.0,   # 辽宁
    "220000": 2317.31,  # 吉林
    "230000": 3029.0,   # 黑龙江
    "310000": 2480.26,  # 上海
    "320000": 8526.0,   # 江苏
    "330000": 6670.0,   # 浙江
    "340000": 6123.0,   # 安徽
    "350000": 4193.0,   # 福建
    "360000": 4502.01,  # 江西
    "370000": 10080.17,  # 山东
    "410000": 9785.0,   # 河南
    "420000": 5834.0,   # 湖北
    "430000": 6539.0,   # 湖南
    "440000": 12780.0,  # 广东
    "450000": 5013.0,   # 广西
    "460000": 1048.0,   # 海南
    "500000": 3190.47,  # 重庆
    "510000": 8364.0,   # 四川
    "520000": 3860.0,   # 贵州
    "530000": 4655.0,   # 云南
    "540000": 370.0,    # 西藏
    "610000": 3953.0,   # 陕西
    "620000": 2458.34,  # 甘肃
    "630000": 593.0,    # 青海
    "640000": 729.0,    # 宁夏
    "650000": 2622.8,   # 新疆
}

#: 31 个省的地区生产总值相加（亿元），与全国 2024 年的 1349084 亿元差 0.65%。
SUM_GDP = 1340312.8

#: 全国 2024 年的地区生产总值（亿元），国家统计局 2024 年公报。
NATIONAL_GDP = 1349084.0

#: 全国 2024 年的人均地区生产总值（元）：表3-9 没有全国那一行，这一格取
#: 国家统计局 2024 年公报的「人均国内生产总值」。
NATIONAL_PC = 95749

SOURCE = "国家统计局《中国统计年鉴2025》表3-9 地区生产总值（2024年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2025/html/C03-09.jpg"
UNIT = "元/人"

#: 公报里不公布人均地区生产总价的四个省（2024 与 2025 两年的公报都没有）。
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
            self.assertEqual(rec.get("year"), 2024, f"{code} 的年份不是 2024")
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

        倒推出来的人口要落在各省 2024 年公报公布的年末常住人口附近——年末与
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
        self.assertEqual(rec.get("year"), 2024)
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
        """表3-9 只到省级；城市那一格空着，但要说得清为什么空。"""
        cities = _rows(WEB_DATA / "cities.json")
        for row in cities:
            code = str(row.get("fips") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            self.assertIsNone(
                (metrics.get("gdp_per_capita_yearbook") or {}).get("value"),
                f"{code} 有了不该有的分市年鉴人均",
            )
            text = (row.get("gaps") or {}).get("gdp_per_capita_yearbook") or ""
            self.assertIn("表3-9", text, f"{code} 的理由里没有说清表3-9 只到省级")


if __name__ == "__main__":
    unittest.main()

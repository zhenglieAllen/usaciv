"""普通高等学校数：全国一把尺子的那一份（《中国统计年鉴2026》表21-15）。

这一层原先**混着年份**：15 个省用 2024 年的年鉴数、16 个省用 2025 年的公报数
（还有云南、宁夏是 2024 年的公报数）——同一层里两个年份搅在一起，横着比是假的。

全国一把尺子的是《中国统计年鉴2026》表21-15「分地区普通、职业高等学校情况
(2024年)」：**31 个省同一时点（2025 年）、同一口径**（国家统计局把独立学院
计入普通高等学校），表里全国一行 2919 所。它与各省公报自己报的那个数不是
同一个时点、也不是同一个口径（湖南的口径不含独立学院），所以另起一格
（`universities_yearbook`）。

这一格是照着图片一张表抄的，所以这里守九件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个数逐个写死在下面，抄错一位就露出来；
  * **加法验抄**：31 个省相加 2919 所，与表里全国那一行**分毫不差**——
    这张表的每个数都是整数，一个省错一位就会露出来；
  * **全国那一格也是这一把尺子**：表里全国那行的 2919 所（不是相加来的）；
  * **图与档案是同一批数**：地图上「普通高等学校数」图层画的指标，与省档案里
    「普通高等学校数（年鉴表21-15）」这一格，必须是同一个；
  * **旧的那一格原封不动**：仍是各省公报自己报的 18 个省，没有被顶掉，也
    没有被拿它排出高低——它各省口径不同，不排先后；
  * **产出方块也是这一把尺子**：省档案「文明属性」里的「高校」方块与排名，
    用的必须是这一格（31 个省同一把尺子才排得出名次）；
  * **离群值有解释**：⭐ 2026-12-25 重抄之后，湖南公报与年鉴**分毫不差**（147 vs 147）——
    算的问题（湖南省教育厅《2024年全省教育事业发展概况》写明它的口径不含
    12 所独立学院），不是抄错；
  * **城市那一层不设这一格**：那张表只到省级，空着也要说清为什么。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.core.stats import NOT_COMPARABLE

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表21-15 的「学校数（所）」列，逐行抄自原表。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最大的是河南 178，最小的是西藏 8。
TABLE = {
        "110000": 92,  # 北京
        "120000": 56,  # 天津
        "130000": 131,  # 河北
        "140000": 82,  # 山西
        "150000": 54,  # 内蒙古
        "210000": 114,  # 辽宁
        "220000": 68,  # 吉林
        "230000": 80,  # 黑龙江
        "310000": 69,  # 上海
        "320000": 175,  # 江苏
        "330000": 111,  # 浙江
        "340000": 126,  # 安徽
        "350000": 90,  # 福建
        "360000": 117,  # 江西
        "370000": 167,  # 山东
        "410000": 178,  # 河南
        "420000": 134,  # 湖北
        "430000": 147,  # 湖南
        "440000": 166,  # 广东
        "450000": 89,  # 广西
        "460000": 28,  # 海南
        "500000": 75,  # 重庆
        "510000": 141,  # 四川
        "520000": 80,  # 贵州
        "530000": 92,  # 云南
        "540000": 8,  # 西藏
        "610000": 98,  # 陕西
        "620000": 49,  # 甘肃
        "630000": 13,  # 青海
        "640000": 22,  # 宁夏
        "650000": 67,  # 新疆
    }

#: 表里全国那一行（所）。
NATIONAL = 2919

SOURCE = "国家统计局《中国统计年鉴2026》表21-15 分地区普通、职业高等学校情况（2025年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C21-15.jpg"
UNIT = "所"

#: 各省公报自己报的那个数还在这一格里——16 个省是 2025 年的，云南与宁夏是
#: 2024 年的（这两省 2025 年的公报给的是别的口径，没有采用）。
BULLETIN_YEAR = {
    "120000": 2025, "130000": 2025, "140000": 2025, "150000": 2025, "230000": 2025,
    "310000": 2025, "320000": 2025, "330000": 2025, "340000": 2025, "360000": 2025,
    "430000": 2025, "460000": 2025, "500000": 2025, "510000": 2025, "520000": 2025,
    "610000": 2025, "530000": 2024, "640000": 2024,
}


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class UniversitiesYearbookTest(unittest.TestCase):
    """这一格是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))
        cls.discoveries = json.loads((WEB_DATA / "discoveries.json").read_text(encoding="utf-8"))
        cls.states = _rows(WEB_DATA / "states.json")

    def test_every_province_has_the_yearbook_figure(self):
        for code in TABLE:
            self.assertIn(code, self.by_code, f"{code} 不在档案里")
            rec = (self.by_code[code].get("metrics") or {}).get("universities_yearbook")
            self.assertIsNotNone(rec, f"{code} 没有「普通高等学校数（年鉴表21-15）」这一格")
            self.assertIsNotNone(rec.get("value"), f"{code} 的这一格是空的")

    def test_one_ruler_for_all_of_them(self):
        for code in TABLE:
            rec = (self.by_code[code].get("metrics") or {})["universities_yearbook"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), UNIT, f"{code} 的单位不是 {UNIT}")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_values_are_the_published_ones(self):
        for code, value in TABLE.items():
            rec = (self.by_code[code].get("metrics") or {})["universities_yearbook"]
            self.assertEqual(rec["value"], value, f"{code} 的数与表里对不上")

    def test_the_sum_matches_the_national_row(self):
        """加法验抄：31 个省相加 = 表里全国那一行。

        这张表的每个数都是整数（不是四舍五入出来的），所以这一关是分毫不差——
        抄错一行或错一位就会露出来。
        """
        self.assertEqual(sum(TABLE.values()), NATIONAL)

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("universities_yearbook")
        self.assertIsNotNone(rec, "全国那一格没有「普通高等学校数（年鉴表21-15）」")
        self.assertEqual(rec.get("value"), NATIONAL)
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("source"), SOURCE)
        # 与教育部那一年的公报对得上（2026 版年鉴的表注未列，2025 版的 1257 + 51 + 1562 = 2870 是上一层）。
        self.assertIn("2919", rec.get("note") or "")

    def test_the_layer_draws_this_figure(self):
        """这一层原先混着年份：15 个省 2024、16 个省 2025。现在只画这一把尺子。"""
        lens = next(l for l in self.lenses["lenses"] if l["id"] == "universities")
        self.assertEqual(lens.get("metric"), "universities_yearbook")
        mapping = next(l for l in self.mapping["lenses"] if l["key"] == "universities")
        self.assertEqual(mapping.get("metric"), "universities_yearbook")
        self.assertIn("表21-15", mapping.get("description") or "")
        # 31 个省都有 → 陆地上的格子全都着色（境外与海上那些格子本来就是
        # 无数据，不是这一层缺了）。
        values = lens.get("values") or []
        painted = [v for v in values if v is not None]
        self.assertEqual(len(painted), 9089, "陆地上的格子没有全部着色")

    def test_the_campus_yield_uses_the_same_figure(self):
        """产出方块与图层必须是同一批数：同一个指标、同一把尺子。"""
        yld = next(y for y in self.mapping["yields"] if y["key"] == "campus")
        self.assertEqual(yld.get("metric"), "universities_yearbook")
        henan = next(s for s in self.states if s.get("fips") == "410000")
        self.assertEqual(henan["yields"]["campus"], 178.0)
        rank = henan["ranks"]["campus"]
        self.assertEqual(rank["of"], 31, "名次的分母不是 31 个省")
        self.assertEqual(rank["rank"], 1, "河南不是 31 个省里的第一")

    def test_the_old_ruler_is_untouched(self):
        """各省公报自己报的那个数还在，而且没被这一格顶掉。"""
        have = {
            code: (self.by_code[code].get("metrics") or {}).get("universities") or {}
            for code in self.by_code
        }
        with_value = {c for c, r in have.items() if r.get("value") is not None}
        self.assertEqual(with_value, set(BULLETIN_YEAR), "公报口径那一格的省变了")
        for code, year in BULLETIN_YEAR.items():
            self.assertEqual(have[code].get("year"), year, f"{code} 的年份不对")
            self.assertNotIn("统计年鉴", have[code].get("source") or "", f"{code} 混进了年鉴的数")
        # 北京的公报不给这个数：那一格空着，另一个格子是年鉴的 92 所。
        self.assertIsNone(have["110000"].get("value"))
        self.assertEqual(
            (self.by_code["110000"]["metrics"]["universities_yearbook"])["value"], 92
        )

    def test_the_bulletin_ruler_is_not_ranked(self):
        """各省各报各的指标不排先后：公报那一格各省口径不同，不排高低。"""
        self.assertIn("universities", NOT_COMPARABLE)
        cards = [
            c
            for c in self.discoveries["discoveries"]
            if c.get("metric") == "universities" and c["kind"] in ("extreme", "gap")
        ]
        self.assertEqual(cards, [], "公报口径那一格不该排出「全国第一」或省际差距")
        # 年鉴那一格该排——31 个省同一把尺子。
        ranked = [
            c
            for c in self.discoveries["discoveries"]
            if c.get("metric") == "universities_yearbook" and c["kind"] == "extreme"
        ]
        self.assertTrue(ranked, "年鉴口径那一格应该排得出「全国第一」")

    def test_both_rulers_are_on_the_province_profile(self):
        """两把尺子并排摆着，谁也不顶掉谁。"""
        for code in ("110000", "430000", "530000"):
            rec = (self.by_code[code].get("metrics") or {})
            self.assertIsNotNone(rec.get("universities_yearbook"))
        # 湖南两把都在（公报那一把 147、年鉴那一把 147）——这一轮两者分毫不差。
        hn = (self.by_code["430000"].get("metrics") or {})
        self.assertEqual(hn["universities"]["value"], 147.0)
        self.assertEqual(hn["universities_yearbook"]["value"], 147)

    def test_the_hunan_gap_is_explained(self):
        """湖南那两个数这一轮对上了（147 vs 147）——独立学院那 12 所的差没有了。"""
        rec = (self.by_code["430000"]["metrics"])["universities_yearbook"]
        note = rec.get("note") or ""
        self.assertIn("独立学院", note)
        self.assertIn("147", note)
        self.assertIn("分毫不差", note)

    def test_the_cities_have_no_yearbook_figure_but_say_why(self):
        """表21-15 只到省级；城市那一格空着，但要说得清为什么空。"""
        cities = _rows(WEB_DATA / "cities.json")
        for row in cities:
            code = str(row.get("fips") or row.get("id") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            self.assertIsNone(
                (metrics.get("universities_yearbook") or {}).get("value"),
                f"{code} 有了不该有的分市年鉴高校数",
            )
            text = (row.get("gaps") or {}).get("universities_yearbook") or ""
            self.assertIn("表21-15", text, f"{code} 的理由里没有说清表21-15 只到省级")


if __name__ == "__main__":
    unittest.main()

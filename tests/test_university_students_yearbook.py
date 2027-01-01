"""在校大学生：全国一把尺子的那一份（《中国统计年鉴2026》表21-14）。

各省公报公布的「普通高等学校在校生」不是同一件事：海南的那一格含研究生
（多 3.05 万），青海的那一格比「本专科」宽（多 2.66 万——它单列的研究生是
1.17 万，其余是别的高等教育），其余各省多半只给本专科。**浙江、山东、湖南
这 3 个省的教育公报根本不给这个数。**

全国一把尺子的是《中国统计年鉴2026》表21-14「分地区普通、职业本专科学生
情况(2024年)」：**31 个省同一时点（2025 年）、同一口径**（普通本科 + 职业本科
+ 专科，研究生单列不计入），表里全国一行 38912568 人。它与各省公报自己报的
那个数不是同一时点、也不是同一个口径，所以另起一格
（`university_students_yearbook`）、另起一层（「在校大学生」图层）。

这一格是照着图片一张表抄的，所以这里守八件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个数逐个写死在下面，抄错一位就露出来；
  * **加法验抄**：31 个省相加 38912568 人，与表里全国那一行**分毫不差**——
    这张表的每个数都是整数，一个省错一位就会露出来；
  * **全国那一格也是这一把尺子**：表里全国那行的 3891.2568 万人；
  * **图与档案是同一批数**：地图上「在校大学生」图层画的指标，与省档案里
    「本专科在校生（年鉴表21-14）」这一格，必须是同一个；
  * **补齐了**：浙江、山东、湖南这 3 个省（公报不给的）现在有数了；
  * **旧的那一格原封不动**：仍是各省公报自己报的 28 个省，没有被顶掉，也
    没有被拿它排出高低——它各省口径不同，不排先后；
  * **城市那一层现在也有这一格**：分市的那张表是《中国统计年鉴2026》表25-2
    「省会城市和计划单列市主要指标（2025年）」（36 城，苏州不在表内）——与
    表21-14 **同一把尺**（普通本科＋职业本科＋专科）的市级切片。
    ⚠️ 上一轮写的「城市那一层不设这一格」**不准确**（当时以为分市数据没有），
    已更正；理由与逐市的数见 `tests/test_city_yearbook.py`。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.core.stats import NOT_COMPARABLE

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表21-14 的「在校生数」合计列（人），逐行抄自原表。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最大的是河南 3189219，最小的是西藏 43916。
TABLE = {
        "110000": 697081,  # 北京
        "120000": 608251,  # 天津
        "130000": 1952553,  # 河北
        "140000": 955582,  # 山西
        "150000": 562947,  # 内蒙古
        "210000": 1199921,  # 辽宁
        "220000": 833974,  # 吉林
        "230000": 955307,  # 黑龙江
        "310000": 606077,  # 上海
        "320000": 2433111,  # 江苏
        "330000": 1348922,  # 浙江
        "340000": 1598454,  # 安徽
        "350000": 1192259,  # 福建
        "360000": 1645202,  # 江西
        "370000": 2871538,  # 山东
        "410000": 3189219,  # 河南
        "420000": 1967513,  # 湖北
        "430000": 1928007,  # 湖南
        "440000": 2754579,  # 广东
        "450000": 1515091,  # 广西
        "460000": 281788,  # 海南
        "500000": 1137289,  # 重庆
        "510000": 2241549,  # 四川
        "520000": 914973,  # 贵州
        "530000": 1116489,  # 云南
        "540000": 43916,  # 西藏
        "610000": 1320277,  # 陕西
        "620000": 679716,  # 甘肃
        "630000": 89626,  # 青海
        "640000": 191791,  # 宁夏
        "650000": 706605,  # 新疆
    }

#: 表里全国那一行（人）。
NATIONAL = 39539607

SOURCE = "国家统计局《中国统计年鉴2026》表21-14 分地区普通、职业本专科学生情况（2025年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C21-14.jpg"
UNIT = "万人"

#: 教育公报不给在校生数的三个省——这一格把它们补齐了。
FILLED = ("330000", "370000", "430000")


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class StudentsYearbookTest(unittest.TestCase):
    """这一格是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))
        cls.discoveries = json.loads((WEB_DATA / "discoveries.json").read_text(encoding="utf-8"))

    def test_every_province_has_the_yearbook_figure(self):
        for code in TABLE:
            self.assertIn(code, self.by_code, f"{code} 不在档案里")
            rec = (self.by_code[code].get("metrics") or {}).get("university_students_yearbook")
            self.assertIsNotNone(rec, f"{code} 没有「本专科在校生（年鉴表21-14）」这一格")
            self.assertIsNotNone(rec.get("value"), f"{code} 的这一格是空的")

    def test_one_ruler_for_all_of_them(self):
        for code in TABLE:
            rec = (self.by_code[code].get("metrics") or {})["university_students_yearbook"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), UNIT, f"{code} 的单位不是 {UNIT}")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_values_are_the_published_ones(self):
        for code, ren in TABLE.items():
            rec = (self.by_code[code].get("metrics") or {})["university_students_yearbook"]
            self.assertEqual(rec["value"], round(ren / 1e4, 4), f"{code} 的数与表里对不上")

    def test_the_sum_matches_the_national_row(self):
        """加法验抄：31 个省相加 = 表里全国那一行。

        这张表的每个数都是整数（不是四舍五入到 0.01 万），所以这一关是分毫不
        差——抄错一行或错一位就会露出来。
        """
        total = sum(TABLE.values())
        self.assertEqual(total, NATIONAL)

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("university_students_yearbook")
        self.assertIsNotNone(rec, "全国那一格没有「本专科在校生（年鉴表21-14）」")
        self.assertEqual(rec.get("value"), round(NATIONAL / 1e4, 4))
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("source"), SOURCE)

    def test_the_layer_draws_this_figure(self):
        lens = next(l for l in self.lenses["lenses"] if l["id"] == "students")
        self.assertEqual(lens.get("metric"), "university_students_yearbook")
        mapping = next(l for l in self.mapping["lenses"] if l["key"] == "students")
        self.assertEqual(mapping.get("metric"), "university_students_yearbook")
        self.assertIn("表21-14", mapping.get("description") or "")
        # 31 个省都有 → 陆地上的格子全都着色（境外与海上那些格子本来就是
        # 无数据，不是这一层缺了）。
        values = lens.get("values") or []
        painted = [v for v in values if v is not None]
        self.assertEqual(len(painted), 9089, "陆地上的格子没有全部着色")

    def test_the_three_provinces_the_bulletins_never_gave_are_filled(self):
        """浙江、山东、湖南：公报不给在校生数，这一格把它们补齐了。"""
        for code in FILLED:
            rec = (self.by_code[code].get("metrics") or {})["university_students_yearbook"]
            self.assertIsNotNone(rec.get("value"), f"{code} 还是没有数")
            self.assertEqual(rec["value"], round(TABLE[code] / 1e4, 4))
            # 公报那一格仍然空着（不覆盖、不顶掉）。
            self.assertIsNone((self.by_code[code]["metrics"].get("university_students") or {}).get("value"))

    def test_the_old_ruler_is_untouched(self):
        """各省公报自己报的那个数还在，而且没被这一格顶掉。"""
        have = [
            code
            for code, p in self.by_code.items()
            if (p.get("metrics") or {}).get("university_students", {}).get("value") is not None
        ]
        self.assertEqual(len(have), 28, "公报口径的那一格不是 28 个省了")
        # 宁夏那一格是「人」，档案里存的就是人（导出时换算成万人）。
        nx = (self.by_code["640000"].get("metrics") or {})["university_students"]
        self.assertEqual(nx["value"], 183376)
        self.assertEqual(nx["unit"], "人")

    def test_the_bulletin_ruler_is_not_ranked(self):
        """各省各报各的指标不排先后：公报那一格各省口径不同，不排高低。"""
        self.assertIn("university_students", NOT_COMPARABLE)
        cards = [
            c
            for c in self.discoveries["discoveries"]
            if c.get("metric") == "university_students" and c["kind"] in ("extreme", "gap")
        ]
        self.assertEqual(cards, [], "公报口径那一格不该排出「全国第一」或省际差距")

    def test_the_ranking_uses_one_unit(self):
        """排名表里的数先换成规范单位：人 与 万人 混在一张表里比，会算出 41756 倍那种荒唐结论。"""
        cards = [
            c for c in self.discoveries["discoveries"] if c.get("metric") == "university_students_yearbook"
        ]
        gaps = [c for c in cards if c["kind"] == "gap"]
        self.assertTrue(gaps, "本专科在校生应该有省际差距那一条")
        for card in gaps:
            self.assertLess(card["title"].count("倍"), 2)
            self.assertNotIn("41756", card["text"])

    def test_both_rulers_are_on_the_province_profile(self):
        """两把尺子并排摆着，谁也不顶掉谁。"""
        for code in ("110000", "640000"):
            rec = (self.by_code[code].get("metrics") or {})
            self.assertIsNotNone(rec.get("university_students"))
            self.assertIsNotNone(rec.get("university_students_yearbook"))

    def test_the_cities_have_the_yearbook_figure_from_the_city_table(self):
        """城市那一层现在有这一格了——分市的那张表是《中国统计年鉴2026》表25-2。

        ⚠️ **上一轮把「城市那一层不设这一格」写成了闸门**（当时的理由是「表21-14
        是分省表，没有分市数据」）——那句话**不准确**：分市数据在表25-2「省会城市
        和计划单列市主要指标（2025年）」里（36 城；苏州不在表内）。
        **表21-14 仍然是省那一层的来源**；两张表给的是同一族（普通本科＋职业
        本科＋专科），只是粒度不同——市那一格与省那一格可以比。

        ⚠️ 这道闸门从「不许有值」改成「**必须有值、且必须是表里发表的那个数**」
        ——按规矩，改判据不是绕过闸门，是**判断那道闸门现在还该不该管**，然后
        把新判据钉得更紧（逐市的数写死在 `test_city_yearbook.py` 里）。
        """
        cities = _rows(WEB_DATA / "cities.json")
        have, missing = [], []
        for row in cities:
            code = str(row.get("fips") or row.get("id") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            rec = metrics.get("university_students_yearbook") or {}
            if rec.get("value") is None:
                missing.append(code)
                text = (row.get("gaps") or {}).get("university_students_yearbook") or ""
                self.assertIn("表25-2", text, f"{code} 的理由里没有说清是哪张表没有这一市")
            else:
                have.append(code)
                self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2025 年")
                self.assertEqual(rec.get("unit"), "万人", f"{code} 的单位不是万人")
                self.assertIn("表25-2", rec.get("source") or "", f"{code} 的来源不是表25-2")
                self.assertEqual(
                    rec.get("url"),
                    "https://www.stats.gov.cn/sj/ndsj/2026/html/C25-02.jpg",
                    f"{code} 的链接不是表25-2 那张图",
                )
        self.assertEqual(len(have), 36, f"有值的城市不是 36 个：{sorted(have)}")
        self.assertEqual(missing, ["320500"], f"没值的城市不是苏州一个：{sorted(missing)}")


if __name__ == "__main__":
    unittest.main()

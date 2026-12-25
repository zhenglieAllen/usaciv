"""就业人员这一族：**一把尺子**，补上全站最后一个整站全空的指标。

**2026-12-25 那一轮之二**。这一族原本**只有全国一个数**（72504 万人，出自
《2025年国民经济和社会发展统计公报》），省档案与城市档案里**都不出现这一格**
——`promote.py` 把 `employed` 从两层里显式排除出去。

⭐⭐⭐ **本轮扫年鉴目录的结果**：《中国统计年鉴2026》**已经出版**了（上一轮
记的「尚未发布」是陈断），而它的**表4-3「分地区就业人员构成（2025年底数）」**
给的就是**年末就业人员**（全部就业人员）——

  * **31 个省同一把尺子、同一时点**（2025 年底）⇒ 能横向比；
  * **全国一行 72504 万人**，与《2025年统计公报》的「年末全国就业人员72504万人」
    **逐字相同**（城镇 47535 万人也一样）⇒ **年鉴与公报是同一把尺子**；
  * **31 个省相加也正好是 72504 万人** ⇒ 抄对没抄错的独立见证。

⚠️ **口径的坑**：表里还有「城镇」「乡村」与三次产业那几列。**城镇就业人员
是另一回事**（各省公报常报的就是那个），本库**没有**那一格——把子项当另一个
指标混进来，就是换了一个口径说同一件事。

**这个文件守八件事**：

  * **一把尺子**：31 个省同一口径、同一时点，省档案与年鉴索引是同一批数；
  * **加起来对得上**：31 个省的和 = 全国那一行（**分毫不差**，不是「差 0.02」）；
  * **全国那一格与省同一把尺子**：值与全国那一行、与公报原文，三路互证；
  * **口径词对得上**：是**年末就业人员**，不是城镇就业人员，也不是城镇新增就业；
  * **公报里的数不采信**：这一格进了 `YEARBOOK_CALIBER`；
  * **分省表的那一格不进城市层**；
  * **年鉴索引里有这一张表**，且记着它取自 2026 版；
  * **「2026 版尚未发布」这个陈断必须已经不存在**（它已经出版了），
    且**表8-21 不能照抄**（同名不同口径的活例子）。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.panel import rendered_metrics
from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import CANONICAL_UNITS, METRICS, YEARBOOK_CALIBER, load_config
from pipeline.promote import CITY_METRICS, PROVINCE_METRICS

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 表4-3「就业人员」一列，人工逐行读图转录（单位：万人，2025 年底）。
YEARBOOK = {
    "110000": 1086, "120000": 632, "130000": 3612, "140000": 1653, "150000": 1160,
    "210000": 2024, "220000": 1137, "230000": 1250, "310000": 1302, "320000": 4699,
    "330000": 3917, "340000": 3144, "350000": 2152, "360000": 2152, "370000": 5247,
    "410000": 4790, "420000": 3127, "430000": 3135, "440000": 7065, "450000": 2437,
    "460000": 553, "500000": 1613, "510000": 4626, "520000": 1864, "530000": 2659,
    "540000": 198, "610000": 2033, "620000": 1275, "630000": 262, "640000": 335,
    "650000": 1365,
}

#: 表里全国那一行：就业人员 72504 万人（城镇 47535、乡村 24969）。
NATIONAL = 72504
NATIONAL_URBAN = 47535


def _built(name: str):
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


class TestOneRuler(unittest.TestCase):
    """年末就业人员：31 个省一把尺子。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("provinces")
        cls.cities = load_config("cities")
        cls.nation = load_config("nation")
        cls.rows = {r["code"]: r for r in _built("provinces.json")}
        cls.registry = load_config("yearbook_tables")

    # ------------------------------------------------------------ 1

    def test_every_province_has_the_yearbook_figure(self):
        self.assertEqual(len(YEARBOOK), 31)
        for code, wan in YEARBOOK.items():
            rec = self.cfg[code]["employed"]
            self.assertEqual(
                rec["value"], wan, f"{code} 的就业人员不对（表里是 {wan} 万人）"
            )
            self.assertEqual(rec["unit"], "万人")
            self.assertEqual(rec["year"], 2025, "⭐ 表4-3 是 2025 年底数")
            self.assertIn("表4-3", rec["source"])
            self.assertIn("C04-03.jpg", rec["url"])
            self.assertIn("2026", rec["url"], "⭐ 这一格取自 2026 版年鉴")
            self.assertEqual(
                level_of(rec, vintage()), "yearbook", f"{code} 的等级不是「年鉴口径」"
            )

    # ------------------------------------------------------------ 2

    def test_the_thirty_one_sum_to_the_national_row(self):
        """⭐⭐⭐ 31 个省加起来 = 表里全国那一行，**分毫不差**。

        这张表给的是整数万人——一个省错一位就会露出来。
        """
        self.assertEqual(sum(YEARBOOK.values()), NATIONAL)
        # 见证：省档案里那 31 个数的和也一样
        total = sum(
            self.cfg[code]["employed"]["value"] for code in YEARBOOK
        )
        self.assertEqual(total, NATIONAL)

    # ------------------------------------------------------------ 3

    def test_the_national_figure_agrees_with_the_publication(self):
        """⭐⭐⭐ 全国那一格：**三路互证**——全国行、31 省相加、公报原文。

        全国那一格仍取《2025年统计公报》（它是全国发表的数）；年鉴表4-3 的
        全国行与它**逐字相同**，所以这不是两把尺子，是同一把尺子的两个出处。
        """
        rec = self.nation["employed"]
        self.assertEqual(rec["value"], NATIONAL)
        self.assertEqual(rec["year"], 2025)
        self.assertEqual(rec["unit"], "万人")
        self.assertIn("年末全国就业人员72504万人", rec["note"])
        self.assertIn("表4-3", rec["note"], "⭐ 全国那一格的注记必须写清年鉴那一路")
        self.assertIn("47535", rec["note"], "⭐ 城镇就业人员 47535 万人也要写进去")

    # ------------------------------------------------------------ 4

    def test_the_caliber_is_the_year_end_total_not_the_urban_one(self):
        """⭐⭐⭐ 口径词：年末**就业人员**（全部），不是城镇就业人员。"""
        self.assertEqual(CANONICAL_UNITS.get("employed"), "万人")
        for code in ("330000", "440000", "110000"):
            note = self.cfg[code]["employed"]["note"]
            self.assertIn("年末就业人员", note, f"⭐ {code} 的注记没说清是什么口径")
            self.assertIn("不是城镇就业人员", note, f"⭐ {code} 的注记没有排除城镇口径")
            self.assertIn("人工", note, f"⭐ {code} 的注记必须写明是人工核对的")

    # ------------------------------------------------------------ 5

    def test_a_bulletin_figure_never_overwrites_it(self):
        """⭐⭐⭐ 这一格由年鉴说了算：各省公报里读到的就业数字不采信。

        各省公报给的多半是**城镇**就业人员（有的只给城镇新增就业，那是另一个
        口径，单列在 `new_jobs`）——混进来就是换了一个口径。
        """
        self.assertIn("employed", YEARBOOK_CALIBER)

    # ------------------------------------------------------------ 6

    def test_the_province_only_table_does_not_reach_the_city_layer(self):
        """表4-3 是**分省**表：城市这一层不设这一格。"""
        self.assertIn("employed", METRICS)
        self.assertIn("employed", PROVINCE_METRICS)
        self.assertNotIn("employed", CITY_METRICS)
        for code, row in self.cities.items():
            self.assertNotIn(
                "employed",
                row,
                f"⭐⭐ {code} 的键集里不该有这一项——表4-3 只到省级",
            )

    # ------------------------------------------------------------ 7

    def test_the_panel_renders_exactly_what_the_archive_has(self):
        """面板渲染的指标，档案里必须有——省面板渲染了「就业人员」这一格。"""
        prov_keys, _city_keys = rendered_metrics(ROOT)
        self.assertIn("employed", prov_keys, "⭐ 省面板应当渲染就业人员这一格")
        for code in YEARBOOK:
            self.assertIn(
                "employed",
                self.rows[code]["metrics"],
                f"⭐⭐ {code} 的档案里没有「就业人员」——面板渲染了，档案里却没有",
            )

    # ------------------------------------------------------------ 8

    def test_the_almanac_must_not_say_the_2026_edition_is_unpublished(self):
        """⭐⭐⭐⭐⭐ 「《中国统计年鉴2026》尚未发布」是陈断——它已经出版了。

        而且这一轮查出一件要紧事：**表8-21 不能照抄**——2025 版它是「分地区
        森林资源情况」（第九次清查），2026 版同名表已换成「分地区森林、草原
        资源情况(2024年)」——**同名不是同口径**。
        """
        almanac = self.registry["almanac"]
        blob = json.dumps(almanac, ensure_ascii=False)
        self.assertNotIn("尚未发布", blob, "⭐⭐⭐⭐⭐ 年鉴年鉴说 2026 版没出版——它出了")
        self.assertNotIn("404", blob, "⭐⭐⭐⭐⭐ 「三个入口都是 404」是上一轮的旧探查结果")
        self.assertIn("中国统计年鉴2026", almanac["current"])
        self.assertIn("2026", almanac["url"])
        self.assertIn("表8-21", almanac["next"], "⭐ 必须写明表8-21 不能照抄")
        self.assertIn("同名不是同口径", almanac["next"])

        # 年鉴索引里得有表4-3，且记着它取自 2026 版。
        table = next(t for t in self.registry["tables"] if t["table"] == "4-3")
        self.assertEqual(table["edition"], "中国统计年鉴2026")
        self.assertEqual(table["data_year"], 2025)
        self.assertEqual([c["metric"] for c in table["columns"]], ["employed"])
        self.assertEqual(table["columns"][0]["provinces"], 31)
        self.assertEqual(table["guarded_by"], "tests/test_yearbook_employment.py")
        self.assertIn(str(NATIONAL), table["national_row"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

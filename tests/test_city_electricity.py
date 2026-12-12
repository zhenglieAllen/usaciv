"""城市那一层的发电量：另一把尺子，以及为什么它不能跟省那一层混着比。

省那一层已经统一成全国一把尺子：《中国统计年鉴2025》表9-19 的**全社会发电
量**，31 个省同一时点，相加起来就是全国那一行（差 0.02 是四舍五入）。

城市那一层没有这个条件——全国**没有**「分市全社会发电量」这张表：

* 国家统计局的分市年度库有发电量，但 data.stats.gov.cn 对非浏览器请求一律 403；
* 《中国城市统计年鉴》地级以上城市篇只有「全社会用电量」；
* 省统计年鉴里城市级的电力数据是各市电力消费量（用电量），发电量只到全省
  或单个电厂。

所以城市只有本市公报自己报的那个数，口径多半是规模以上工业——与省那一层
不是一个量。这里守四件事：

  * **两把尺子不混**：全国一把尺子的那一格（`electricity`）在 34 座城市上
    全是空的，且每一座都写着为什么空；本市公报自己报的那个数另存在
    `electricity_local` 里；
  * **口径写下来**：那 12 个数每一个都带机器可读的口径（`caliber`），说明
    里写着它与省那一层不能直接比；
  * **排名不混**：城市发电量的排名按「同一把尺子、同一时点」分组——2024 年
    的那个数不与 2025 年的数排在一起；只有它一座的那一组没有可比的对手，
    不给排名；
  * **空格有话说**：22 座没有数的城市，每一座都写着为什么没有。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.stats import load_config
from pipeline.sources.province_bulletins import RULES

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 那 12 座报了发电量的城市：(代码, 值, 年份, 口径)。
#:
#: 口径全是本市公报自己那一把尺子——多半是规模以上工业。南宁写的是「四上」
#: 企业口径，济南与哈尔滨写的是「规模以上企业」口径。
LOCAL = {
    "440100": (409.89, 2025, "规模以上工业口径"),  # 广州
    "420100": (266.75, 2025, "规模以上工业口径"),  # 武汉
    "410100": (445.3, 2025, "规模以上工业口径"),   # 郑州
    "370100": (303.1, 2025, "规模以上企业口径"),   # 济南
    "530100": (461.13, 2025, "规模以上工业口径"),  # 昆明
    "230100": (260.8, 2024, "规模以上企业口径"),   # 哈尔滨：2025 年的公报里没有
    "150100": (735.7, 2025, "规模以上工业口径"),   # 呼和浩特
    "210200": (801.9, 2025, "规模以上工业口径"),   # 大连
    "350100": (1412.54, 2025, "规模以上工业口径"), # 福州
    "450100": (137.86, 2025, "「四上」企业口径"),  # 南宁
    "650100": (409.22, 2025, "规模以上工业口径"),  # 乌鲁木齐
    "620100": (227.08, 2025, "规模以上工业口径"),  # 兰州
}

#: 2025 年那一组：11 座，彼此可比，排名 1..11。
THIS_YEAR = tuple(code for code, (_v, year, _c) in LOCAL.items() if year == 2025)
#: 2024 年那一组：只有哈尔滨一座，没有可比的对手，不给排名。
OLDER = tuple(code for code, (_v, year, _c) in LOCAL.items() if year == 2024)


def _built(name: str):
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


class TestTheCitySideHasItsOwnRuler(unittest.TestCase):
    """两把尺子分开放：全国那一把在城市上是空的，本市公报那一把在另一格里。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_the_national_ruler_slot_is_empty_for_every_city(self):
        """34 座城市的「全国一把尺子」那一格全是空的——城市这一层拿不到与
        省那一层同一个口径的发电量，所以那一格不填。"""
        self.assertEqual(len(self.cfg), 34, "城市名册不是 34 座")
        for code, row in self.cfg.items():
            self.assertIn("electricity", row, f"{code} 没有那一格")
            self.assertIsNone(row["electricity"], f"{code} 的那一格不该有值")

    def test_the_built_cities_carry_no_national_ruler_figure(self):
        """构建产物里也不能出现那一格——空就是空，不是 0，也不是别的口径。

        没有本市公报那个数的城市，能源产出那一格也应当是空的（页面上写
        「未获取」，而不是拿别的口径顶上）。
        """
        for code, city in self.rows.items():
            self.assertNotIn("electricity", city.get("metrics") or {}, code)
            if code not in LOCAL:
                self.assertIsNone((city.get("yields") or {}).get("energy"), code)

    def test_only_twelve_cities_carry_a_local_figure(self):
        with_value = [
            code
            for code, row in self.cfg.items()
            if isinstance(row.get("electricity_local"), dict)
            and row["electricity_local"].get("value") is not None
        ]
        self.assertEqual(sorted(with_value), sorted(LOCAL))

    def test_every_local_figure_says_its_caliber(self):
        """每个数都要写明它是什么口径——读者不能靠猜。"""
        for code, (value, year, caliber) in LOCAL.items():
            rec = self.cfg[code]["electricity_local"]
            self.assertEqual(rec["value"], value, code)
            self.assertEqual(rec["unit"], "亿千瓦时", code)
            self.assertEqual(rec["year"], year, code)
            self.assertTrue(rec["caliber"].startswith(caliber), f"{code} 的口径没写对")
            # 说明里要说清它与省那一层不是一回事。
            self.assertIn("不能直接比", rec["note"], code)
            self.assertIn("全社会发电量", rec["note"], code)
            self.assertIn("表9-19", rec["note"], code)

    def test_the_local_figure_reaches_the_energy_slot(self):
        """城市面板上那一格用的是本市公报的那个数，并且说得出它用的是哪把
        尺子。"""
        for code, (value, year, _c) in LOCAL.items():
            city = self.rows[code]
            self.assertEqual(city["yields"]["energy"], value, code)
            self.assertEqual(city["yield_source"]["energy"], "electricity_local", code)
            self.assertEqual(city["yield_group"]["energy"], ["electricity_local", year], code)

    def test_the_miner_reads_the_city_figure_into_the_local_slot(self):
        """规则读出来的发电量不能落进「全国一把尺子」那一格。"""
        rules = [r for r in RULES if "发电量" in r.indicator]
        self.assertTrue(rules, "发电量的规则不见了")
        for rule in rules:
            self.assertEqual(rule.metric, "electricity_local")
            self.assertIn("city", rule.scopes)


class TestTheRankingDoesNotMixRulers(unittest.TestCase):
    """排名只在同一把尺子、同一时点的城市之间。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_the_ranking_is_a_permutation_inside_each_group(self):
        """2025 年那一组是 1..11，缺一个数都不行。"""
        ranks = sorted(
            self.rows[code]["ranks"]["energy"]["rank"] for code in THIS_YEAR
        )
        self.assertEqual(ranks, list(range(1, len(THIS_YEAR) + 1)))
        for code in THIS_YEAR:
            entry = self.rows[code]["ranks"]["energy"]
            self.assertEqual(entry["of"], len(THIS_YEAR), code)
            self.assertEqual(entry["value"], self.rows[code]["yields"]["energy"], code)

    def test_the_rank_follows_the_value(self):
        """1 是最大的那个。"""
        ordered = sorted(THIS_YEAR, key=lambda c: self.rows[c]["yields"]["energy"])
        for i, code in enumerate(ordered):
            self.assertEqual(
                self.rows[code]["ranks"]["energy"]["rank"], len(ordered) - i, code
            )

    def test_the_older_figure_is_not_ranked_against_the_newer_ones(self):
        """哈尔滨那个数是 2024 年的——把它跟 2025 年的数排在一起，比的不是
        一回事。它那一组只有它一座，没有可比的对手，所以不给排名。"""
        for code in OLDER:
            city = self.rows[code]
            self.assertNotIn("energy", city["ranks"], f"{code} 不该有排名")
            self.assertEqual(city["yield_group"]["energy"][1], 2024, code)

    def test_every_note_names_both_rulers(self):
        """格子上写明它用的是哪一把尺子，以及为什么不能跟另一把直接比。"""
        for code in LOCAL:
            note = self.rows[code]["yield_notes"]["energy"]
            self.assertIn("本市发电量", note, code)
            self.assertIn("两把尺子，不能直接比", note, code)
            self.assertIn("全社会发电量", note, code)
            self.assertIn("表9-19", note, code)


class TestTheBlanksSayWhy(unittest.TestCase):
    """空着的格子要说明为什么空。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")
        cls.gaps_doc = load_config("known_gaps")
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_every_city_without_a_figure_has_a_reason(self):
        without = [code for code in self.cfg if code not in LOCAL]
        self.assertEqual(len(without), 22)
        for code in without:
            reason = (self.rows[code].get("gaps") or {}).get("electricity_local")
            self.assertTrue(reason, f"{code} 空着却没写为什么")
            self.assertNotEqual(reason.strip(), "", code)

    def test_the_national_reason_says_why_there_is_no_city_table(self):
        """全国都缺的那一条要说得出为什么——读者才能判断这不是「没查到」。"""
        reason = self.gaps_doc["by_metric"]["cities"]["electricity"]
        self.assertIn("分市全社会发电量", reason)
        self.assertIn("403", reason)
        self.assertIn("用电量", reason)

    def test_every_city_says_it_has_no_national_ruler_figure(self):
        """全国那一格为什么空，对每一座城市都写着。"""
        for code, city in self.rows.items():
            reason = (city.get("gaps") or {}).get("electricity")
            self.assertTrue(reason, f"{code} 没写为什么没有全国那一把尺子的数")
            self.assertIn("分市全社会发电量", reason, code)

    def test_the_older_figure_says_why_it_is_still_the_2024_one(self):
        """哈尔滨那一格为什么还是 2024 年的数——写清楚。"""
        reason = (self.rows["230100"].get("gaps") or {}).get("electricity_local")
        self.assertIn("2025 年的公报", reason)
        self.assertIn("用电量", reason)


class TestTheProvinceSideIsUntouched(unittest.TestCase):
    """这一轮只动城市那一侧，省那一层还是全国一把尺子。"""

    def test_the_province_layer_is_still_the_yearbook_whole_society_figure(self):
        provinces = load_config("provinces")
        for code, row in provinces.items():
            rec = row.get("electricity")
            if not isinstance(rec, dict):
                continue
            self.assertEqual(rec["year"], 2024, code)
            self.assertIn("表9-19", rec["source"], code)

    def test_the_energy_lens_still_says_whole_society(self):
        lens = [l for l in _built("lenses.json")["lenses"] if l["id"] == "energy"][0]
        self.assertIn("全社会发电量", lens["description"])
        self.assertEqual(lens["year"], 2024)


if __name__ == "__main__":
    unittest.main()

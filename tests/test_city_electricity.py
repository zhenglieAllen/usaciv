"""城市那一层的发电量：两把尺子，以及唯一一座能用同一把尺子的城市。

省那一层已经统一成全国一把尺子：《中国统计年鉴2025》表9-19 的**全社会发电
量**，31 个省同一时点，相加起来就是全国那一行（差 0.02 是四舍五入）。

城市那一层没有这个条件——全国**几乎没有**「分市全社会发电量」这张表：

* 国家统计局的分市年度库有发电量，但 data.stats.gov.cn 对非浏览器请求一律 403；
* 《中国城市统计年鉴》地级以上城市篇只有「全社会用电量」；
* 省统计年鉴里城市级的电力数据是各市电力消费量（用电量），发电量只到全省
  或单个电厂。

**唯一的例外是内蒙古**：《内蒙古统计年鉴2025》表19-35 按盟市列出发电量，
表注明说发电量那一列的统计范围是「全部工业企业」——12 个盟市相加 8344.01，
与年鉴表9-19 内蒙古全社会发电量 8344.00 只差 0.01。所以呼和浩特那一格用的
是**与省那一层同一把尺子**的数，是全国唯一一座能与省对上的城市。

这里守六件事：

  * **两把尺子不混**：全国一把尺子的那一格（`electricity`）在 37 座城市里
    只有呼和浩特填上了，其余 36 座是空的（每一座都写着为什么空）；本市公报
    自己报的那个数在 `electricity_local` 里（13 座）；
  * **口径写下来**：那 12 个数每一个都带机器可读的口径（`caliber`），说明
    里写着它与省那一层不能直接比；
  * **排名不混**：城市发电量的排名按「同一把尺子、同一时点」分组——2024 年
    的那个数不与 2025 年的数排在一起；只有它一座的那一组没有可比的对手，
    不给排名；
  * **空格有话说**：24 座没有数的城市，每一座都写着为什么没有——写的是
    「查了哪张表、那张表里怎么写的」，不是「没找到」；
  * **数有出处**：本市公报的数与省年鉴里的数互为印证时，注记里写明是哪两张
    表、两个来源同数还是差一年；
  * **省那一层不动**：年鉴那一把尺子仍然是 31 个省同一时点。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.stats import load_config
from pipeline.sources.province_bulletins import RULES

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 唯一一座能与省对上的城市：内蒙古统计年鉴表19-35 的呼和浩特。
#:
#: 口径是「全社会」——表题写着「规模以上」，但表注说明除原煤与发电量外都是
#: 规上，发电量那一列的统计范围是**全部工业企业**。判据是表注，不是比大小。
SAME_RULER = "150100"

#: 那 13 座报了发电量的城市（本市公报自己报的数）：(代码, 值, 年份, 口径)。
#:
#: 口径全是本市公报自己那一把尺子——多半是规模以上工业。南宁写的是「四上」
#: 企业口径，济南与哈尔滨写的是「规模以上企业」口径。太原那一份公报整篇是
#: 图片，它的数是人工读图转录的（口径由那句「全年规模以上工业企业…」判定）。
LOCAL = {
    "440100": (409.89, 2025, "规模以上工业口径"),  # 广州
    "420100": (266.75, 2025, "规模以上工业口径"),  # 武汉
    "410100": (445.3, 2025, "规模以上工业口径"),   # 郑州
    "370100": (303.1, 2025, "规模以上企业口径"),   # 济南
    "530100": (461.13, 2025, "规模以上工业口径"),  # 昆明
    "230100": (260.8, 2024, "规模以上企业口径"),   # 哈尔滨：2025 年的公报里没有
    "150100": (735.7, 2025, "规模以上工业口径"),   # 呼和浩特：另有一格是同把尺子的
    "210200": (801.9, 2025, "规模以上工业口径"),   # 大连
    "350100": (1412.54, 2025, "规模以上工业口径"), # 福州
    "450100": (137.86, 2025, "「四上」企业口径"),  # 南宁
    "650100": (409.22, 2025, "规模以上工业口径"),  # 乌鲁木齐
    "620100": (227.08, 2025, "规模以上工业口径"),  # 兰州
    "140100": (343.22, 2025, "规模以上工业口径"),  # 太原：公报是图片，人工读图转录
}

#: 2025 年那一组：本市公报口径，彼此可比，排名 1..10。
THIS_YEAR = tuple(
    code for code, (_v, year, _c) in LOCAL.items() if year == 2025 and code != SAME_RULER
)
#: 2024 年那一组（本市公报口径）：只有哈尔滨一座，没有可比的对手，不给排名。
OLDER = tuple(
    code for code, (_v, year, _c) in LOCAL.items() if year == 2024 and code != SAME_RULER
)

#: 年鉴里那两个互为印证的数：内蒙 12 个盟市相加 = 年鉴表9-19 的全省数。
LEAGUE_SUM = "8344.01"
PROVINCE_FIGURE = 8344.00


def _built(name: str):
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


class TestTheCitySideHasItsOwnRuler(unittest.TestCase):
    """两把尺子分开放：全国那一把只有一座城市填得上，其余退到本市公报那一把。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_only_one_city_uses_the_national_ruler(self):
        """37 座里只有呼和浩特填了全国一把尺子的那一格——全国只有内蒙古的
        年鉴给得出分市的全社会发电量。其余 36 座那一格是空的。"""
        self.assertEqual(len(self.cfg), 37, "城市名册不是 37 座")
        with_value = [c for c, r in self.cfg.items() if isinstance(r.get("electricity"), dict)]
        self.assertEqual(with_value, [SAME_RULER])
        for code, row in self.cfg.items():
            if code == SAME_RULER:
                continue
            self.assertIn("electricity", row, f"{code} 没有那一格")
            self.assertIsNone(row["electricity"], f"{code} 的那一格不该有值")

    def test_the_built_cities_carry_no_national_ruler_figure(self):
        """构建产物里也不能出现那一格——空就是空，不是 0，也不是别的口径。"""
        for code, city in self.rows.items():
            has = "electricity" in (city.get("metrics") or {})
            self.assertEqual(has, code == SAME_RULER, code)
            if code != SAME_RULER and code not in LOCAL:
                self.assertIsNone((city.get("yields") or {}).get("energy"), code)

    def test_the_cities_carrying_a_local_figure_are_exactly_those_listed(self):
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
        尺子。呼和浩特例外——它用的是全国一把尺子（见下一个测试类）。"""
        for code, (value, year, _c) in LOCAL.items():
            if code == SAME_RULER:
                continue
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


class TestTheOneCityOnTheSameRuler(unittest.TestCase):
    """呼和浩特那一格是唯一能与省对上的城市发电量。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")
        cls.provinces = load_config("provinces")
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_it_is_the_yearbook_figure(self):
        rec = self.cfg[SAME_RULER]["electricity"]
        self.assertEqual(rec["value"], 764.67)
        self.assertEqual(rec["unit"], "亿千瓦时")
        # ⚠️ 这一格停在 2024 年（表是《内蒙古统计年鉴2025》）——省那一层已到 2025 年。
        self.assertEqual(rec["year"], 2024)
        self.assertIn("表19-35", rec["source"])
        self.assertIn("各盟市", rec["source"])

    def test_the_caliber_is_written_down(self):
        """口径写在 `caliber` 里，说明里写明它凭什么是全社会。"""
        rec = self.cfg[SAME_RULER]["electricity"]
        self.assertEqual(rec["caliber"], "全社会口径")
        self.assertIn("全部工业企业", rec["note"])
        self.assertIn("表9-19", rec["note"])

    def test_the_league_sum_matches_the_province_figure(self):
        """12 个盟市相加 8344.01 = 年鉴表9-19 内蒙古全社会 8344.00——这是它
        与省那一层同一把尺子的证据（差 0.01 是四舍五入）。

        ⚠️ **2026-12-25 那一轮之二：省那一层已照 2026 版年鉴更新到 2025 年**
        （8756.97），而**本城这一格仍是 2024 年的数**（表是《内蒙古统计年鉴2025》）——
        ⭐⭐ **两者的比值正好是自治区公报说的那一年的增长**：8756.97 ÷ 8344.00
        ＝ 1.0493，而《2025年统计公报》写「发电量8757.0亿千瓦时，**增长4.9%**」
        ⇒ **两个数都站得住**：这一格是上一年、但同口径的那把尺子。
        """
        note = self.cfg[SAME_RULER]["electricity"]["note"]
        self.assertIn(LEAGUE_SUM, note)
        self.assertIn(f"{PROVINCE_FIGURE:.2f}", note)
        province = self.provinces["150000"]["electricity"]
        self.assertEqual(province["year"], 2025, "省那一层应当是 2025 年（2026 版年鉴）")
        self.assertIn("表9-19", province["source"])
        self.assertEqual(self.cfg[SAME_RULER]["electricity"]["year"], 2024)
        # 比值＝自治区公报说的那一年的增长（4.9%）
        growth = province["value"] / PROVINCE_FIGURE
        self.assertAlmostEqual(growth, 1.049, delta=0.001,
            msg="⭐⭐ 省那一层的新数 ÷ 旧数，应当正好是内蒙公报说的「增长 4.9%」")
        # 公报自己报的那个数也对得上（8757.0）
        self.assertIn("8757.0", note)
        # 省那一层的新数（2026 版年鉴的 2025 年）也要写在注记里
        self.assertIn(f"{province['value']:.2f}", note)

    def test_a_city_cannot_generate_more_than_its_province(self):
        """城市那个数不会大过全省那个数。

        ⚠️ 两者**差一年**了（省那一层是 2025 年，本城这一格是 2024 年）⇒ 只能
        比大小，不能比年份——这一格的注记里写明了这个差。
        """
        city = self.cfg[SAME_RULER]["electricity"]
        province = self.provinces["150000"]["electricity"]
        self.assertLess(city["value"], province["value"])
        self.assertEqual(city["year"], 2024)
        self.assertEqual(province["year"], 2025)
        self.assertIn("停在上一年", self.cfg[SAME_RULER]["electricity"]["note"])

    def test_it_leaves_the_other_ruler_group(self):
        """它用的是全国一把尺子，所以不进本市公报那一组。"""
        city = self.rows[SAME_RULER]
        self.assertEqual(city["yield_source"]["energy"], "electricity")
        self.assertEqual(city["yield_group"]["energy"], ["electricity", 2024])
        self.assertNotIn("energy", city["ranks"], "只有它一座的那一组不该有排名")

    def test_its_note_says_it_can_be_compared(self):
        note = self.rows[SAME_RULER]["yield_notes"]["energy"]
        self.assertIn("本市发电量 764.67", note)
        self.assertIn("同一把尺子", note)
        self.assertIn("可以直接比", note)


class TestTheRankingDoesNotMixRulers(unittest.TestCase):
    """排名只在同一把尺子、同一时点的城市之间。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_the_ranking_is_a_permutation_inside_each_group(self):
        """2025 年那一组是 1..10，缺一个数都不行。"""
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

    def test_every_note_names_its_ruler(self):
        """格子上写明它用的是哪一把尺子，以及为什么不能跟另一把直接比。"""
        for code in LOCAL:
            note = self.rows[code]["yield_notes"]["energy"]
            self.assertIn("本市发电量", note, code)
            self.assertIn("全社会发电量", note, code)
            if code == SAME_RULER:
                continue
            self.assertIn("两把尺子，不能直接比", note, code)
            self.assertIn("表9-19", note, code)


class TestTheBlanksSayWhy(unittest.TestCase):
    """空着的格子要说明为什么空——写的是查了哪张表。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")
        cls.gaps_doc = load_config("known_gaps")
        cls.rows = {c["id"]: c for c in _built("cities.json")}

    def test_every_city_without_a_figure_has_a_reason(self):
        without = [code for code in self.cfg if code not in LOCAL]
        self.assertEqual(len(without), len(self.cfg) - len(LOCAL))
        for code in without:
            reason = (self.rows[code].get("gaps") or {}).get("electricity_local")
            self.assertTrue(reason, f"{code} 空着却没写为什么")

    def test_the_national_reason_says_why_there_is_no_city_table(self):
        """全国都缺的那一条要说得出为什么——读者才能判断这不是「没查到」。"""
        reason = self.gaps_doc["by_metric"]["cities"]["electricity"]
        self.assertIn("分市全社会发电量", reason)
        self.assertIn("403", reason)
        self.assertIn("用电量", reason)

    def test_the_national_reason_names_the_one_exception(self):
        """理由里要写明唯一的例外是内蒙古——不然读者会以为一个都没有。"""
        reason = self.gaps_doc["by_metric"]["cities"]["electricity"]
        self.assertIn("内蒙古", reason)
        self.assertIn("19-35", reason)

    def test_every_city_says_it_has_no_national_ruler_figure(self):
        """全国那一格为什么空，对每一座城市都写着。"""
        for code, city in self.rows.items():
            if code == SAME_RULER:
                continue
            reason = (city.get("gaps") or {}).get("electricity")
            self.assertTrue(reason, f"{code} 没写为什么没有全国那一把尺子的数")
            self.assertIn("分市全社会发电量", reason, code)

    def test_the_empty_cities_name_the_table_that_was_checked(self):
        """空着的那些城市，写的是「查了哪张表、那张表里怎么写的」。"""
        checked = {
            "210100": "辽宁",  # 沈阳：年鉴表14-14 分市行是空的
            "510100": "四川",  # 成都：年鉴里没有分市电力表
        }
        for code, province in checked.items():
            reason = (self.rows[code].get("gaps") or {}).get("electricity_local")
            self.assertTrue(reason, code)
            self.assertIn(province, reason, f"{code} 的理由没说是哪个省的哪张表")

    def test_the_cities_with_a_figure_say_why_the_yearbook_could_not_give_it(self):
        """有数的三座（武汉、大连、乌鲁木齐）：省年鉴那张表给不了这一格——写明。"""
        for code, province in (("420100", "湖北"), ("210200", "辽宁"), ("650100", "新疆")):
            note = self.cfg[code]["electricity_local"]["note"]
            self.assertIn(province, note, code)
            self.assertIn("省年鉴给不了", note, code)

    def test_the_older_figure_says_why_it_is_still_the_2024_one(self):
        """哈尔滨那一格为什么还是 2024 年的数——写清楚。"""
        reason = (self.rows["230100"].get("gaps") or {}).get("electricity_local")
        self.assertIn("2025 年的公报", reason)
        self.assertIn("用电量", reason)


class TestTheFiguresAreCrossChecked(unittest.TestCase):
    """本市公报的数与省年鉴里的数互为印证时，注记里写明是哪两张表。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("cities")

    def test_harbin_is_the_same_number_in_two_books(self):
        """哈尔滨：公报与《黑龙江统计年鉴2025》表12-20 都是 260.8。"""
        note = self.cfg["230100"]["electricity_local"]["note"]
        self.assertIn("黑龙江统计年鉴", note)
        self.assertIn("12-20", note)
        self.assertIn("260.8", note)

    def test_zhengzhou_and_kunming_are_one_year_apart(self):
        """郑州与昆明：年鉴给的是 2024 年的同一个口径，与公报的 2025 年数
        一一对应。"""
        for code, yearbook, book in (("410100", "435.33", "河南"), ("530100", "452.41", "云南")):
            note = self.cfg[code]["electricity_local"]["note"]
            self.assertIn(book, note, code)
            self.assertIn(yearbook, note, code)

    def test_lanzhou_says_the_cross_check_was_blocked(self):
        """兰州：年鉴那张表在，但官方站点挡住了——写明「没核对上」，不装作
        核对过。"""
        note = self.cfg["620100"]["electricity_local"]["note"]
        self.assertIn("甘肃统计年鉴", note)
        self.assertIn("没能核对", note)
        self.assertIn("412", note)


class TestTheProvinceSideIsUntouched(unittest.TestCase):
    """这一轮只动城市那一侧，省那一层还是全国一把尺子。"""

    def test_the_province_layer_is_still_the_yearbook_whole_society_figure(self):
        provinces = load_config("provinces")
        for code, row in provinces.items():
            rec = row.get("electricity")
            if not isinstance(rec, dict):
                continue
            self.assertEqual(rec["year"], 2025, code)
            self.assertIn("表9-19", rec["source"], code)

    def test_the_energy_lens_still_says_whole_society(self):
        lens = [l for l in _built("lenses.json")["lenses"] if l["id"] == "energy"][0]
        self.assertIn("全社会发电量", lens["description"])
        self.assertEqual(lens["year"], 2025)


if __name__ == "__main__":
    unittest.main()

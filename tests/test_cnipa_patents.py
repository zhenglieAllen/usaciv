"""专利这一层：国家知识产权局的分地区表。

这一层原来只有 19/31 个省有数（从各省公报里读的），12 个省空着；城市只有
19/34。《2025知识产权统计年报》表3-2「分地区国内发明专利有效量」把 31 个省、
15 个计划单列市与重点城市都列了出来——口径与公报报的是同一件事（北京公报说
「年末拥有有效发明专利74.8万件」，表里是 748036 件，公报取整到万件）。

这里守三件事：

  * **读得对**：那张表是 HTML，程序读出来的是 2025 年那一列，31 个省齐全。
  * **口径对得上**：专利是**存量**（年末仍在有效），不是当年的申请量或授权量
    ——年鉴表20-20 给的是申请与授权，不能拿来填这个格子。
  * **一把尺子**：这一层原先是「18 个省用公报的数、13 个省用这张表的数」——
    同一件事的两个出处混在一层里，读者点开一个省看到的出处与另一个省不同。
    现在 **31 个省都用这张表**（`merge_ministry`：同年也顶掉），各省公报自己
    报的数接在注记里，读者看得见两个出处给的是同一个数。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.gaps import metric_reasons
from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import load_config
from pipeline.core.store import load_interim
from pipeline.sources.cnipa_patents import URL, YEAR, parse_table, records

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"
RAW_PAGE = ROOT / "data" / "raw" / "cnipa_patents" / "cnipa_patents_2025_3-2.html"

#: 那 15 个计划单列市与重点城市——本项目名册里正好都有这 15 座。
CNIPA_CITIES = (
    "广州", "长春", "武汉", "南京", "杭州", "西安", "济南", "沈阳", "成都",
    "大连", "厦门", "哈尔滨", "深圳", "青岛", "宁波",
)

PROVINCES = (
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
    "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
    "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
)


@unittest.skipUnless(RAW_PAGE.exists(), "还没有下载知识产权局的专利表")
class TestTheTable(unittest.TestCase):
    """那张表本身：读出来的是哪一年、哪些地区。

    这一节读的是 `data/raw/` 里缓存的那一页——那目录不入库，所以 CI 上跳过
    （与民航局、交通运输部、水利部那几个来源同一套规矩）。
    """

    @classmethod
    def setUpClass(cls):
        cls.html = RAW_PAGE.read_text(encoding="utf-8", errors="replace")
        cls.table = parse_table(cls.html)

    def test_the_page_is_the_one_we_cite(self):
        self.assertIn("分地区国内发明专利有效量", self.html)
        self.assertEqual(load_interim("cnipa_patents")["url"], URL)

    def test_the_three_columns_are_2020_2024_and_2025(self):
        self.assertEqual(sorted(self.table["北京"].keys()), [2020, 2024, 2025])

    def test_every_province_is_in_the_table(self):
        missing = [n for n in PROVINCES if n not in self.table]
        self.assertEqual(missing, [], f"表里没有这些省：{missing}")

    def test_the_fifteen_cities_are_in_the_table(self):
        missing = [c for c in CNIPA_CITIES if c not in self.table]
        self.assertEqual(missing, [], f"表里没有这些城市：{missing}")

    def test_the_figures_are_the_published_ones(self):
        """几个可核对的数：公报与这张表说的是同一件事。"""
        # 北京 2025 年公报：年末拥有有效发明专利 74.8 万件 = 748000，表里是 748036。
        self.assertEqual(self.table["北京"][YEAR], 748036)
        self.assertEqual(self.table["广东"][YEAR], 898648)
        self.assertEqual(self.table["西藏"][YEAR], 1542)

    def test_the_records_carry_the_metric_and_the_source(self):
        rec = records(self.table)["北京"]["patents"]
        self.assertEqual(rec["value"], 748036)
        self.assertEqual(rec["unit"], "件")
        self.assertEqual(rec["year"], YEAR)
        self.assertIn("国家知识产权局", rec["source"])
        self.assertEqual(rec["url"], URL)
        self.assertIn("有效发明专利", rec["note"])


class TestTheLayer(unittest.TestCase):
    """这一层在地图上：补上了空格，没有替换核对过的数。"""

    @classmethod
    def setUpClass(cls):
        # 读的是**构建产物**：那张表是在构建时并进去的（config 里没有它）。
        cls.provinces = {
            row["code"]: row
            for row in json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
        }
        cls.cities = {
            row.get("name"): row
            for row in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        }

    def test_every_province_has_patents_now(self):
        missing = [
            code
            for code, row in self.provinces.items()
            if not (
                isinstance((row.get("metrics") or {}).get("patents"), dict)
                and row["metrics"]["patents"].get("value") is not None
            )
        ]
        self.assertEqual(missing, [], f"这些省还没有专利数：{missing}")

    def test_the_figures_we_took_from_that_table_are_marked_as_ministry(self):
        """部委的表：全国一把尺子，标记是「部委口径」，不是「机器读出」。"""
        source = "国家知识产权局《2025知识产权统计年报》"
        found = 0
        for row in self.provinces.values():
            rec = (row.get("metrics") or {}).get("patents")
            if not isinstance(rec, dict) or source not in (rec.get("source") or ""):
                continue
            found += 1
            self.assertEqual(level_of(rec, vintage()), "ministry")
            self.assertEqual(rec["year"], YEAR)
        self.assertEqual(found, 31, "31 个省应当全部出自那张表")

    def test_the_bulletin_figures_are_kept_in_the_note(self):
        """各省公报自己报的数不丢——接在注记里，读者看得见两个出处。

        原来的做法是「merge_newer 同年不动」：这一层变成「18 个省用公报的
        数、13 个省用年鉴表的数」——同一件事的两个出处混在一层里。现在这一格
        统一用年鉴表的数（精确到件），公报那个数接在注记里。
        """
        beijing = self.provinces["110000"]["metrics"]["patents"]
        self.assertIn("国家知识产权局", beijing["source"])
        self.assertEqual(beijing["value"], 748036)
        note = beijing.get("note") or ""
        self.assertIn("748000", note, "北京公报自己报的那个数没写进注记")
        self.assertIn("北京市统计局", note, "注记里没写那个数出自哪一份公报")
        self.assertIn("年末拥有有效发明专利74.8万件", note)

    def test_all_the_provinces_come_from_that_one_table(self):
        """这一层 31 个省同出一个处——不是 18 个加 13 个。"""
        for code, row in self.provinces.items():
            rec = (row.get("metrics") or {}).get("patents")
            self.assertIsNotNone(rec, f"{code} 没有专利数")
            self.assertIn(
                "国家知识产权局",
                rec.get("source") or "",
                f"{code} 的专利数不是出自那张表",
            )
            self.assertEqual(rec["year"], YEAR)

    def test_the_fifteen_cities_are_filled(self):
        empty = [
            c
            for c in CNIPA_CITIES
            if not (
                isinstance((self.cities.get(c) or {}).get("metrics", {}).get("patents"), dict)
                and self.cities[c]["metrics"]["patents"].get("value") is not None
            )
        ]
        self.assertEqual(empty, [], f"这些城市还没有专利数：{empty}")


class TestWhatTheTableCannotFill(unittest.TestCase):
    """那张表没有的城市：说清楚为什么，不用猜。"""

    def test_the_cities_not_in_the_table_say_so(self):
        """长沙、贵阳等 6 座不在表里的城市，面板上写着为什么。"""
        reason = metric_reasons("cities").get("patents", "")
        self.assertIn("15 个计划单列市", reason)
        self.assertIn("没有这座城市", reason)


class TestTheSixCitiesThatStayEmpty(unittest.TestCase):
    """剩下这 6 座：查到了什么、为什么不填，面板上逐个写着。

    它们各自的公报里不是没有「专利」两个字，是没有**同一件事**：长沙与呼和
    浩特给的是当年的授权量（不是年末还在有效的存量），乌鲁木齐给的是每万人
    口拥有量（按人口折算与统计局的数能差 4%），贵阳、西宁、拉萨的公报里根本
    没有这个数。理由要具体到「查到了什么」，不能只写「没找到」。
    """

    SIX = {
        "430100": "授权量",       # 长沙
        "520100": "科学技术",     # 贵阳
        "650100": "每万人口",      # 乌鲁木齐
        "150100": "授权量",       # 呼和浩特
        "630100": "没有科学技术一节",  # 西宁
        "540100": "没有给出专利数",    # 拉萨
    }

    @classmethod
    def setUpClass(cls):
        cls.cities = {
            row["code"]: row
            for row in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        }

    def test_they_still_have_no_value(self):
        for code in self.SIX:
            rec = (self.cities[code].get("metrics") or {}).get("patents")
            self.assertTrue(
                rec is None or rec.get("value") is None,
                f"{code} 竟然有专利数——口径对得上吗？",
            )

    def test_each_one_says_what_was_found(self):
        for code, keyword in self.SIX.items():
            reason = (self.cities[code].get("gaps") or {}).get("patents", "")
            self.assertIn(keyword, reason, f"{code} 的理由里没写「{keyword}」")


class TestTheCitySideAndTheTwoCells(unittest.TestCase):
    """城市侧：本市自己报的那一份，与知识产权局那一份，什么时候并排摆着。

    这一层统一用知识产权局那把尺子（表3-2）。但两个官方数**有时对不上**：
    西安本市市场监管局报 124675 件、知识产权局报 126494 件，差 1.46%——
    两个数都是精确值，那不是四舍五入。

    规矩（`core/stats.py` 里 `patents_local` 那一格写着）：

      * **同一年**、差得看得见（超过 1%）⇒ 两个数**并排**摆出来，一个都不
        替读者挑。
      * 差得小的（其余 9 座有专利的城，差 0.00%～0.10%）⇒ **不并排**——两行
        几乎一样的数只会让读者问哪个对，那两个数写在主格子的注记里就够了。
      * **年份不同**的（陕西那份公报报的是 2024 年的数）⇒ 不并排、也不说
        「对不上」——那不是一个时点的两个数。

    这里守着三头：并排格该在的时候在、不该在的时候不在、并在的时候写清
    差多少。
    """

    #: 差得看得见的门槛——与 `core.stats.VISIBLE_DIFFERENCE` 同一个数。
    THRESHOLD = 0.01

    @classmethod
    def setUpClass(cls):
        cls.cities = {
            row["code"]: row
            for row in json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        }
        # 档案里（config）记的是**本市公报自己报的那一个数**——合并之前。
        cls.config = load_config("cities")
        cls.provinces = {
            row["code"]: row
            for row in json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
        }

    def _pair(self, code):
        """这座城的两个数：地图上那一格与本市公报自己报的那一个。"""
        product = (self.cities.get(code) or {}).get("metrics") or {}
        main = product.get("patents")
        bulletin = (self.config.get(code) or {}).get("patents")
        return main, bulletin

    def _is_ministry(self, rec) -> bool:
        return bool(rec) and "国家知识产权局" in (rec.get("source") or "")

    def _diff_pct(self, main, bulletin):
        a, b = main.get("value"), bulletin.get("value")
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not b:
            return None
        return abs(a - b) / abs(b)

    def test_a_visible_difference_must_be_shown_side_by_side(self):
        """同年且差得看得见 ⇒ 必须有一格并排放着本市自己报的那个数。"""
        missing = []
        for code, city in self.cities.items():
            main, bulletin = self._pair(code)
            if not self._is_ministry(main) or not isinstance(bulletin, dict):
                continue
            if bulletin.get("value") is None:
                continue
            if bulletin.get("year") != main.get("year"):
                continue
            pct = self._diff_pct(main, bulletin)
            if pct is None or pct <= self.THRESHOLD:
                continue
            local = (city.get("metrics") or {}).get("patents_local")
            if not isinstance(local, dict) or local.get("value") is None:
                missing.append(f"{city.get('name')}（差 {pct * 100:.2f}%）")
                continue
            self.assertEqual(
                local["value"],
                bulletin["value"],
                f"{city.get('name')} 并排的那一格不是本市公报自己报的数",
            )
        self.assertEqual(missing, [], f"差得看得见却没有并排摆着：{missing}")

    def test_a_difference_too_small_to_see_must_not_be_shown_side_by_side(self):
        """差得小的（≤1%）不并排——两行几乎一样的数只会让读者问哪个对。"""
        extra = []
        for code, city in self.cities.items():
            main, bulletin = self._pair(code)
            local = (city.get("metrics") or {}).get("patents_local")
            if not isinstance(local, dict) or local.get("value") is None:
                continue
            if not self._is_ministry(main) or not isinstance(bulletin, dict):
                extra.append(f"{city.get('name')}（并排的那一格没有对应的部委数）")
                continue
            pct = self._diff_pct(main, bulletin)
            same_year = bulletin.get("year") == main.get("year")
            if not same_year or pct is None or pct <= self.THRESHOLD:
                extra.append(
                    f"{city.get('name')}（差 {pct * 100:.2f}% "
                    f"{'、年份不同' if not same_year else ''}）"
                )
        self.assertEqual(extra, [], f"这些城市不该并排：{extra}")

    def test_the_side_by_side_cell_says_how_far_apart_they_are(self):
        """并在的那一格要写明：两个数各是多少、差多少、差在哪两个系统。"""
        local = (self.cities["610100"].get("metrics") or {}).get("patents_local")
        self.assertIsNotNone(local)
        note = local.get("note") or ""
        self.assertIn("124675", note, "没写本市自己报的那个数")
        self.assertIn("126494", note, "没写知识产权局报的那个数")
        self.assertIn("1.46%", note, "没写差多少")
        self.assertIn("市市场监督管理局", note, "没写差在哪两个系统")

    def test_the_main_cell_points_at_the_side_by_side_one(self):
        """主格子不能还说「两个出处给的是同一件事」——两个数差着 1.46%。"""
        main = (self.cities["610100"].get("metrics") or {}).get("patents")
        note = main.get("note") or ""
        self.assertNotIn("两个出处给的是同一件事", note)
        self.assertIn("两个出处的数对不上", note)
        self.assertIn("有效发明专利（本市公报）", note)

    def test_the_province_side_has_no_side_by_side_cell(self):
        """省那一层没有并排格：陕西那份公报是 2024 年的数，年份不同。

        陕西的公报报 118547 件（2024 年），知识产权局报 140055 件（2025
        年）——差 18%，但那不是一个时点的两个数，是**两年的数**。年份不同
        不并排（并排等于假装它们可以比），也不说「对不上」。
        """
        for code, row in self.provinces.items():
            local = (row.get("metrics") or {}).get("patents_local")
            self.assertTrue(
                local is None or local.get("value") is None,
                f"{row.get('name')} 的专利并排格竟然有值——年份不同不并排",
            )

    def test_a_different_year_is_not_called_a_disagreement(self):
        """陕西那一格：说清年份不同，不能说「对不上」。"""
        main = (self.provinces["610000"].get("metrics") or {}).get("patents")
        note = main.get("note") or ""
        self.assertIn("2024", note, "没写本市（省）那份公报是哪一年的")
        self.assertIn("不是同一个时点", note)
        self.assertNotIn("对不上", note)


if __name__ == "__main__":
    unittest.main()

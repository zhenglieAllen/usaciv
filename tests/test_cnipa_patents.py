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


if __name__ == "__main__":
    unittest.main()

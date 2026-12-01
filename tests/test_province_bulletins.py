"""省市统计公报正文：pipeline/sources/province_bulletins.py。

这个数据源把《国民经济和社会发展统计公报》正文里的数字读出来，所以测试守
的是这三条：

* **只有正文写了的数才录**，而且它得带着单位——"12.2万公里"是公路总里程，
  "高速公路5231.6公里"不是；
* **读出来的是那个数本身**，不是它旁边的那个——"铁路营业里程4730.7公里，其中
  高速铁路里程2593.6公里"里，铁路是4730.7，高铁是2593.6；
* **读出来的数真的在原文里**——每条记录都带着它被读出来的那一句，最后一层
  测试拿原始公报的文本来对。

测试分三层：规则的层（造句子，测什么该读、什么不该读）、契约的层（记录的
字段、缺数留空、冲突不挑），以及真实公报文（下载过的那几份）的层。
"""

import re
import unittest

from pipeline.core.paths import RAW
from pipeline.core.verify import _key
from pipeline.sources.province_bulletins import (
    CANONICAL_UNITS,
    RULES,
    flatten,
    footnotes,
    mine,
    resolve,
    sentences,
)

RAW_DIR = RAW / "province_bulletins"


class TestFlatten(unittest.TestCase):
    def test_the_whitespace_is_taken_out(self):
        self.assertEqual(flatten("公路总里程\n  12.2 万公里"), "公路总里程12.2万公里")

    def test_a_number_split_across_lines_is_put_back_together(self):
        # 福建的公报把 4568.67 拆成了 "4" 和 "568.67" 两段。
        self.assertEqual(flatten("营业里程\n4\n568.67\n公里"), "营业里程4568.67公里")

    def test_a_character_per_line_pdf_is_readable(self):
        # 辽宁的 PDF 每个字符单独一行。
        self.assertEqual(flatten("2\n0\n2\n4"), "2024")


class TestSentences(unittest.TestCase):
    def test_the_text_is_cut_at_the_sentence_ends(self):
        self.assertEqual(sentences("甲。乙；丙"), ["甲", "乙", "丙"])

    def test_an_empty_piece_is_dropped(self):
        self.assertEqual(sentences("甲。。乙"), ["甲", "乙"])


class TestFootnotes(unittest.TestCase):
    def test_a_note_is_read_by_its_marker(self):
        flat = flatten("[16]森林面积、森林覆盖率为2023年数据，来源于2023年林草生态综合监测。")
        self.assertIn("16", footnotes(flat))
        self.assertIn("2023年数据", footnotes(flat)["16"])

    def test_a_normal_sentence_is_not_a_note(self):
        self.assertEqual(footnotes(flatten("年末常住人口4155万人。")), {})


class TestRules(unittest.TestCase):
    """每一类指标：什么该读、什么不该读。"""

    def mine_one(self, text, metric):
        found = mine(text, 2024)
        return found.get(metric, [])

    def test_the_railway_length_is_read(self):
        cands = self.mine_one("年末铁路营业里程4730.7公里，比上年末增加。", "railway_km")
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["value"], 4730.7)
        self.assertEqual(cands[0]["unit"], "公里")

    def test_the_high_speed_railway_is_not_the_railway(self):
        # "高速铁路里程2593.6公里"是高铁，不能当成全省铁路营业里程。
        cands = self.mine_one("年末铁路营业里程4730.7公里，其中高速铁路里程2593.6公里。", "railway_km")
        self.assertEqual([c["value"] for c in cands], [4730.7])

    def test_the_high_speed_railway_is_read_as_its_own_metric(self):
        cands = self.mine_one("年末铁路营业里程4730.7公里，其中高速铁路里程2593.6公里。", "hsr_km")
        self.assertEqual([c["value"] for c in cands], [2593.6])

    def test_the_high_speed_railway_alone_is_read(self):
        cands = self.mine_one("年末高速铁路营业里程2406公里。", "hsr_km")
        self.assertEqual([c["value"] for c in cands], [2406.0])

    def test_the_expressway_is_not_the_road_length(self):
        # 高速公路里程不是公路总里程。
        cands = self.mine_one("年末公路总里程15.9万公里，其中高速公路5231.6公里。", "road_km")
        self.assertEqual([c["value"] for c in cands], [159000.0])

    def test_the_newly_built_road_is_not_the_road_length(self):
        cands = self.mine_one("全年新增公路通车里程1111.9公里，年末公路通车里程14.8万公里。", "road_km")
        self.assertEqual([c["value"] for c in cands], [148000.0])

    def test_the_graded_road_is_not_the_road_length(self):
        cands = self.mine_one("年末等级公路总里程20.1万公里，年末公路总里程15.9万公里。", "road_km")
        self.assertEqual([c["value"] for c in cands], [159000.0])

    def test_a_figure_after_a_comma_belongs_to_something_else(self):
        # "…占公路总里程的93.2%，其中高速公路5008公里"——5008 是高速的。
        cands = self.mine_one("年末公路通车里程11.15万公里，占公路总里程的93.2%，其中高速公路5008公里。", "road_km")
        self.assertEqual([c["value"] for c in cands], [111500.0])

    def test_the_metro_is_not_the_railway(self):
        # 轨道交通里根本没有"铁路"两个字，但它也不是铁路营业里程。
        cands = self.mine_one("年末轨道交通线路长577.52公里。", "railway_km")
        self.assertEqual(cands, [])

    def test_the_forest_cover_is_read(self):
        cands = self.mine_one("森林覆盖率为61.36%，比上年提高0.1个百分点。", "forest_cover")
        self.assertEqual([c["value"] for c in cands], [61.36])
        self.assertEqual(cands[0]["unit"], "%")

    def test_the_water_resources_are_read(self):
        cands = self.mine_one("全年水资源总量52.90亿立方米，比上年增长27.4%。", "water_resources")
        self.assertEqual([c["value"] for c in cands], [52.9])
        self.assertEqual(cands[0]["unit"], "亿立方米")

    def test_the_unit_decides_the_number(self):
        # 万公里换算成公里。
        cands = self.mine_one("年末公路总里程18.70万公里。", "road_km")
        self.assertEqual([c["value"] for c in cands], [187000.0])

    def test_the_conversion_leaves_no_floating_point_dust(self):
        cands = self.mine_one("年末全省公路总里程9.12万公里。", "road_km")
        self.assertEqual(cands[0]["value"], 91200.0)

    def test_a_figure_without_a_unit_is_not_read(self):
        # 没有单位的数字不说明它是什么。
        self.assertEqual(self.mine_one("年末公路总里程为159000。", "road_km"), [])

    def test_the_percent_sign_is_required_for_the_forest_cover(self):
        self.assertEqual(self.mine_one("森林覆盖率61.36。", "forest_cover"), [])

    def test_every_rule_has_a_canonical_unit(self):
        for rule in RULES:
            self.assertIn(rule.metric, CANONICAL_UNITS)


class TestYearFromFootnote(unittest.TestCase):
    """公报的注释说明这个数是上一年的，那它就记在那个年份下。"""

    TEXT = (
        "全省森林面积[16]348.1万公顷，森林覆盖率22.2%。"
        "[16]森林面积、森林覆盖率为2023年数据，来源于2023年林草生态综合监测。"
    )

    def test_a_note_that_dates_the_figure_moves_the_year(self):
        cands = mine(self.TEXT, 2024).get("forest_cover", [])
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["year"], 2023)

    def test_without_a_note_the_bulletin_year_stays(self):
        cands = mine("森林覆盖率为61.36%。", 2024).get("forest_cover", [])
        self.assertEqual(cands[0]["year"], 2024)

    def test_the_note_is_carried_along(self):
        cands = mine(self.TEXT, 2024).get("forest_cover", [])
        self.assertIn("[16]", cands[0]["footnotes"])
        self.assertIn("2023年数据", cands[0]["footnotes"])


class TestResolve(unittest.TestCase):
    def test_two_candidates_that_agree_are_taken(self):
        cands = [{"value": 6405.0}, {"value": 6405.0}]
        self.assertEqual(resolve(cands)["value"], 6405.0)

    def test_two_candidates_that_disagree_give_nothing(self):
        # 不挑一个：这份公报对同一个指标说了两个数，那它就是没定。
        self.assertIsNone(resolve([{"value": 6405.0}, {"value": 6500.0}]))

    def test_no_candidate_gives_nothing(self):
        self.assertIsNone(resolve([]))


class TestTheRealBulletins(unittest.TestCase):
    """下载过的公报：录下来的数必须真的在原文里。"""

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载省市统计公报")
        from pipeline.core.verify import page_text
        from pipeline.sources.province_bulletins import _read_document, plan

        cls.pages = {}
        cls.entries = plan()
        for entry in cls.entries:
            path = RAW_DIR / entry["path"]
            if not path.exists():
                continue
            text, faithful = _read_document(path, entry["url"])
            if text.strip():
                cls.pages[entry["path"]] = (text, faithful)
        if not cls.pages:
            raise unittest.SkipTest("还没有下载省市统计公报")

    def test_every_bulletin_of_the_plan_can_be_read(self):
        # 每份公报都能读出文本来——读不出的那份不算"未获取"，它根本没有文本层。
        paths = {e["path"] for e in self.entries}
        self.assertEqual(len(self.pages), len(paths))

    def test_every_mined_figure_is_derived_from_the_text_it_quotes(self):
        """每个数都能从它引用的那一句里重新算出来。

        "年末公路通车里程14.8万公里"记成 148000 公里——换算是这个数据源做的，
        所以测试自己再算一遍："14.8万公里"→148000，"4730.7公里"→4730.7。
        """
        checked = 0
        for path, (text, _faithful) in self.pages.items():
            for metric, cands in mine(text, 2024).items():
                for cand in cands:
                    numbers = set()
                    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(万公里|公里|%|亿立方米)", cand["quote"]):
                        v = float(num) * (10000.0 if unit == "万公里" else 1.0)
                        numbers.add(round(v, 6))
                    self.assertIn(
                        round(cand["value"], 6),
                        numbers,
                        f"{path} 的 {metric}={cand['value']:g} 算不出自「{cand['quote']}」",
                    )
                    checked += 1
        self.assertGreater(checked, 20)

    def test_the_quote_of_a_figure_is_verbatim_too(self):
        for path, (text, _faithful) in self.pages.items():
            flat = _key(flatten(text))
            for metric, cands in mine(text, 2024).items():
                for cand in cands:
                    self.assertIn(_key(cand["quote"]), flat)

    def test_the_figures_that_were_read_are_the_ones_that_are_true(self):
        # 几个手工核对过的数：它们在公报里就是这个值。
        expected = {
            ("province_210000.pdf", "railway_km"): 6405.0,
            ("province_320000.html", "railway_km"): 4730.7,
            ("province_320000.html", "hsr_km"): 2593.6,
            ("province_350000.htm", "railway_km"): 4568.67,
            ("province_110000.html", "forest_cover"): 44.95,
            ("province_140000.html", "road_km"): 148000.0,
        }
        found = 0
        for path, (text, _faithful) in self.pages.items():
            for metric, cands in mine(text, 2024).items():
                for cand in cands:
                    key = (path, metric)
                    if key in expected:
                        self.assertAlmostEqual(cand["value"], expected[key], places=3)
                        found += 1
        self.assertGreaterEqual(found, 4)


if __name__ == "__main__":
    unittest.main()

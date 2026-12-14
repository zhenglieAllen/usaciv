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
    SCALES,
    flatten,
    footnotes,
    mine,
    mine_tables,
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

    def test_the_high_speed_railway_without_the_word_length_is_read(self):
        # 「里程」二字不是每处都写：辽宁写「其中，高速铁路2387公里」、湖南写
        # 「其中，高速铁路2501.0公里」、青海写「其中高速铁路[6]218.43公里」。
        # 原来规则要求「里程」紧跟，这三处读不出来——2024 年靠人工转录拿到了，
        # 规则的这个洞一直被人工转录盖着。
        for text, value in (
            ("年末铁路营业里程6577公里，比上年末增加173公里。其中，高速铁路2387公里，增加173公里。", 2387.0),
            ("铁路营业里程6097.0公里，与上年持平。其中，高速铁路2501.0公里。", 2501.0),
            ("年末铁路营运里程2854.27公里，其中高速铁路[6]218.43公里。", 218.43),
        ):
            cands = self.mine_one(text, "hsr_km")
            self.assertEqual([c["value"] for c in cands], [value], text)

    def test_the_expressway_is_not_the_high_speed_railway(self):
        # 「里程」二字去掉以后，「高速公路2387公里」会被读成高铁——公路那条
        # 规则早用 (?<!高速) 防过这一手。这里靠写法本身挡住：「高速」必须
        # 带上「铁路」两个字才算。
        cands = self.mine_one("年末公路通车里程22.57万公里，其中，高速公路里程12050公里。", "hsr_km")
        self.assertEqual(cands, [])

    def test_a_definition_is_not_a_figure(self):
        # 青海 2025 年公报末尾的名词解释：「高速铁路是指最高营运速度达到200
        # 公里/小时及以上的铁路」——那个 200 是定义里的速度上限，不是里程。
        cands = self.mine_one("高速铁路是指最高营运速度达到200公里/小时及以上的铁路。", "hsr_km")
        self.assertEqual(cands, [])

    def test_the_urbanization_rate_in_a_table_is_read(self):
        # 陕西 2025 年的公报正文里「城镇化率」一次都没出现，比重在表1里：
        # 指标 | 年末数（万人） | 比重（%）：全省人口 3936 100.00 /
        # 其中:城镇 2644 67.17 / 乡村 1292 32.83。
        grid = [
            ["指标", "年末数（万人）", "比重（%）"],
            ["全省人口", "3936", "100.00"],
            ["其中:城镇", "2644", "67.17"],
            ["乡村", "1292", "32.83"],
        ]
        cands = mine_tables([grid], 2025).get("urbanization_rate", [])
        self.assertEqual([c["value"] for c in cands], [67.17])
        self.assertEqual(cands[0]["unit"], "%")
        self.assertTrue(cands[0].get("from_table"))

    def test_a_table_row_about_the_urban_population_is_not_the_urbanization_rate(self):
        # 「城镇」两个字在别的表里太常见（城乡消费、城镇低保……），所以行名要
        # 连「其中:」一起认。
        grid = [
            ["类别", "数量（个）", "比重（%）"],
            ["城镇低保对象", "12.3", "45.6"],
        ]
        cands = mine_tables([grid], 2025).get("urbanization_rate", [])
        self.assertEqual(cands, [])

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


class TestTheNewRules(unittest.TestCase):
    """后加的五条规则：每一条都有该读与不该读的句子。

    这几条都是**口径容易串**的指标，所以「不该读」的例子比「该读」的更要紧：
    专利的「每万人口拥有量」不是总量、收入的「城镇/农村/中位数/分区」不是全体、
    就业的「城镇新增就业」不是「就业人员」、文化产业的数可能属于上一年。
    """

    def mine_one(self, text, metric, year=2024, rejects=None):
        return mine(text, year, rejects).get(metric, [])

    # --- 有效发明专利 ---

    def test_the_valid_invention_patents_are_read(self):
        cands = self.mine_one("年末拥有有效发明专利66.3万件，增长15.5%。", "patents")
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["value"], 663000)  # 万件 → 件
        self.assertEqual(cands[0]["unit"], "件")

    def test_the_patents_written_in_pieces_are_read(self):
        cands = self.mine_one("截至年末，有效发明专利量75338件，比上年末增长。", "patents")
        self.assertEqual(cands[0]["value"], 75338)

    def test_the_patents_granted_this_year_are_not_the_stock(self):
        self.assertEqual(self.mine_one("全年发明专利授权量12.0万件，比上年增长。", "patents"), [])

    def test_the_patents_per_capita_are_not_the_stock(self):
        cands = self.mine_one("年末全省有效发明专利19.6万件，每万人口有效发明专利拥有量32.0件。", "patents")
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["value"], 196000)

    def test_the_high_value_patents_per_capita_are_not_read(self):
        self.assertEqual(self.mine_one("每万人口高价值发明专利拥有量159.81件。", "patents"), [])

    # --- 居民人均可支配收入 ---

    def test_the_per_capita_income_of_all_residents_is_read(self):
        cands = self.mine_one("全年全省居民人均可支配收入31552元，比上年增长5.4%。", "per_capita_income")
        self.assertEqual(cands[0]["value"], 31552)
        self.assertEqual(cands[0]["unit"], "元/人")

    def test_the_urban_per_capita_income_is_not_the_average(self):
        self.assertEqual(self.mine_one("按常住地分，城镇居民人均可支配收入38212元，增长4.7%。", "per_capita_income"), [])

    def test_the_rural_per_capita_income_is_not_the_average(self):
        self.assertEqual(self.mine_one("农村常住居民人均可支配收入20963元，增长6.1%。", "per_capita_income"), [])

    def test_the_median_per_capita_income_is_not_the_average(self):
        self.assertEqual(self.mine_one("居民人均可支配收入中位数30000元，增长4.9%。", "per_capita_income"), [])

    def test_a_regional_per_capita_income_is_not_the_provinces(self):
        self.assertEqual(self.mine_one("长株潭地区全体居民人均可支配收入56350元，增长4.2%。", "per_capita_income"), [])

    # --- 城镇调查失业率 ---

    def test_the_urban_survey_unemployment_rate_is_read(self):
        cands = self.mine_one("城镇调查失业率均值为4.1%。", "unemployment")
        self.assertEqual(cands[0]["value"], 4.1)
        self.assertEqual(cands[0]["unit"], "%")

    # --- 城镇新增就业 ---

    def test_the_new_urban_jobs_are_read(self):
        cands = self.mine_one("全年城镇新增就业29.9万人，比上年多增加1.8万人。", "new_jobs")
        self.assertEqual(cands[0]["value"], 29.9)
        self.assertEqual(cands[0]["unit"], "万人")

    def test_the_new_urban_jobs_written_in_people_are_read(self):
        cands = self.mine_one("全年城镇新增就业人员289000人。", "new_jobs")
        self.assertEqual(cands[0]["value"], 28.9)

    def test_the_reemployed_are_not_the_new_jobs(self):
        self.assertEqual(self.mine_one("城镇失业人员再就业26.08万人，比上年减少。", "new_jobs"), [])

    # --- 文化及相关产业增加值 ---

    def test_the_cultural_industry_value_added_is_read(self):
        cands = self.mine_one("全年文化及相关产业增加值3448亿元，比上年增长6.5%。", "gdp_tertiary_culture")
        self.assertEqual(cands[0]["value"], 3448)

    def test_a_figure_from_another_year_is_not_read(self):
        rejects = {}
        found = mine("2023年，文化及相关产业增加值7806亿元，占地区生产总值比重5.66%。", 2024, rejects)
        self.assertEqual(found.get("gdp_tertiary_culture", []), [])
        self.assertEqual(len(rejects["gdp_tertiary_culture"]), 1)
        self.assertEqual(rejects["gdp_tertiary_culture"][0]["year"], 2023)

    def test_a_figure_of_the_bulletins_own_year_is_read(self):
        cands = self.mine_one("2024年，文化及相关产业增加值7806亿元。", "gdp_tertiary_culture")
        self.assertEqual(cands[0]["value"], 7806)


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

    #: 公报本身没有文本层的：正文被排成矢量路径，机器读不出文字，只能把页面
    #: 渲染成图再人工读。广东省 2024 年那版还是 0.9 MB、有文本层（能读出两万
    #: 多字），2025 年起改成了 10 MB 的矢量 PDF（无 /ToUnicode、无嵌入字体）。
    #: 这样的公报其数值仍要齐全——缺一个就说明它被漏掉了，而不是"未获取"。
    BULLETINS_WITHOUT_TEXT_LAYER = {"province_440000.pdf"}

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载省市统计公报")
        from pipeline.core.verify import page_text
        from pipeline.sources.province_bulletins import _read_document, plan

        cls.pages = {}
        cls.years = {}
        cls.entries = plan()
        for entry in cls.entries:
            path = RAW_DIR / entry["path"]
            if not path.exists():
                continue
            text, faithful = _read_document(path, entry["url"])
            if text.strip():
                cls.pages[entry["path"]] = (text, faithful)
                cls.years[entry["path"]] = entry.get("year")
        if not cls.pages:
            raise unittest.SkipTest("还没有下载省市统计公报")

    def test_every_bulletin_of_the_plan_can_be_read(self):
        # 每份公报都能读出文本来——读不出的那份不算"未获取"，它根本没有文本层。
        paths = {e["path"] for e in self.entries}
        unreadable = paths - set(self.pages)
        self.assertEqual(
            unreadable,
            self.BULLETINS_WITHOUT_TEXT_LAYER & paths,
            "有公报读不出文本，却不在已知的无文本层名单里",
        )
        self.assertLessEqual(
            len(self.BULLETINS_WITHOUT_TEXT_LAYER), 2,
            "无文本层的公报变多了——多半是发布方改了格式，要重新核对取值方式",
        )

    def test_a_bulletin_without_a_text_layer_still_has_its_figures(self):
        """没有文本层的公报，其数值仍要齐全——缺一个就说明它被漏掉了。"""
        import json

        from pipeline.core.stats import load_config

        if not self.BULLETINS_WITHOUT_TEXT_LAYER:
            self.skipTest("没有无文本层的公报")
        config = load_config("provinces")
        for path in self.BULLETINS_WITHOUT_TEXT_LAYER:
            for entry in self.entries:
                if entry["path"] != path:
                    continue
                row = config.get(entry["code"])
                if not isinstance(row, dict):
                    continue
                figures = {
                    k: v for k, v in row.items()
                    if isinstance(v, dict) and v.get("value") is not None
                }
                self.assertGreaterEqual(
                    len(figures), 15,
                    f"{entry['code']} 的公报没有文本层，数值却只有 {len(figures)} 项——多半漏转录了",
                )

    def test_every_mined_figure_is_derived_from_the_text_it_quotes(self):
        """每个数都能从它引用的那一句里重新算出来。

        "年末公路通车里程14.8万公里"记成 148000 公里、"66.3万件"记成 663000 件——
        换算是这个数据源做的，所以测试自己再算一遍。单位与换算系数取自数据源
        自己的 SCALES（单一事实源），不是在这里另抄一份。
        """
        units = sorted({u for scales in SCALES.values() for u in scales}, key=len, reverse=True)
        pattern = r"(\d+(?:\.\d+)?)(" + "|".join(re.escape(u) for u in units) + ")"
        checked = 0
        for path, (text, _faithful) in self.pages.items():
            for metric, cands in mine(text, self.years.get(path)).items():
                for cand in cands:
                    numbers = set()
                    for num, unit in re.findall(pattern, cand["quote"]):
                        v = float(num) * SCALES.get(metric, {}).get(unit, 1.0)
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
            for metric, cands in mine(text, self.years.get(path)).items():
                for cand in cands:
                    self.assertIn(_key(cand["quote"]), flat)

    def test_the_figures_that_were_read_are_the_ones_that_are_true(self):
        # 几个手工核对过的数：它们在公报里就是这个值。
        expected = {
            ("province_210000.pdf", "railway_km"): 6577.0,
            ("province_320000.html", "railway_km"): 4730.7,
            ("province_320000.html", "hsr_km"): 2593.6,
            ("province_350000.htm", "railway_km"): 4568.67,
            ("province_110000.html", "forest_cover"): 45.04,
            ("province_140000.html", "road_km"): 149000.0,
        }
        found = 0
        for path, (text, _faithful) in self.pages.items():
            for metric, cands in mine(text, self.years.get(path)).items():
                for cand in cands:
                    key = (path, metric)
                    if key in expected:
                        self.assertAlmostEqual(cand["value"], expected[key], places=3)
                        found += 1
        self.assertGreaterEqual(found, 4)


if __name__ == "__main__":
    unittest.main()

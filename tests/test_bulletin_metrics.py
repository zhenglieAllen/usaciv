"""省市统计公报里的省情指标：15 条新规则与「读出来的数要和人读的一样」。

这个文件守两件事：

* **规则读的是哪个数**——造的句子说清楚什么该读、什么不该读。口径容易串的
  指标（人口、GDP、产业结构、在校生、床位、发电量）尤其要紧：读错一个，
  地图上就是另一个事实。
* **规则读出来的数，和人工转录的一样**——`pipeline/config/provinces.json`
  里的数是一个字一个字从公报里抄下来、核对过的。规则读同一个公报，读出来
  必须是同一个数。读不出来的那几个也写清楚为什么读不出来（数字画在图里、
  公报是整页图片、或者那个数本来就是人工加总的）。

数据没下载时（CI 里 `data/raw` 不入库）整个文件跳过。
"""

import re
import unittest

from pipeline.core.paths import RAW
from pipeline.core.stats import CANONICAL_UNITS, canonical, load_config
from pipeline.sources.province_bulletins import (
    RULES,
    flatten,
    mine,
    mine_bulletin,
    mine_tables,
    resolve,
)

RAW_DIR = RAW / "province_bulletins"

#: 这 15 个指标以前只能人工转录。
METRICS = [
    "population",
    "gdp",
    "gdp_per_capita",
    "gdp_primary",
    "gdp_secondary",
    "gdp_tertiary",
    "rnd_spend",
    "universities",
    "university_students",
    "grain_output",
    "electricity",
    "mineral_output",
    "tourism_revenue",
    "urbanization_rate",
    "hospital_beds",
]


def one(text, metric, year=2024):
    """The candidates one metric has in a piece of text."""
    return mine(text, year).get(metric, [])


class TestTheNewRules(unittest.TestCase):
    """每一条新规则：什么该读、什么不该读。"""

    # --- 人口 ---

    def test_the_population_is_read(self):
        cands = one("年末全省常住人口3445.96万人，比上年末减少20.03万人。", "population")
        self.assertEqual([c["value"] for c in cands], [3445.96])

    def test_the_urban_population_is_not_the_population(self):
        cands = one("年末全市常住人口2180.0万人，其中城镇常住人口1924.9万人。", "population")
        self.assertEqual([c["value"] for c in cands], [2180.0])

    def test_the_hukou_population_is_not_the_population(self):
        cands = one("其中，户籍常住人口1496.77万人，外来常住人口983.49万人。", "population")
        self.assertEqual(cands, [])

    def test_the_births_are_not_the_population(self):
        cands = one("全年常住人口出生11.8万人，出生率为4.75‰。", "population")
        self.assertEqual(cands, [])

    def test_the_age_groups_are_not_the_population(self):
        cands = one("2024年年末，全区0-14岁（含不满15周岁）常住人口为1038万人。", "population")
        self.assertEqual(cands, [])

    def test_the_population_written_in_people_is_read(self):
        cands = one("年末全区常住人口593万人，比上年末减少1万人。", "population")
        self.assertEqual([c["value"] for c in cands], [593.0])

    def test_the_total_population_is_read_when_the_same_sentence_says_resident(self):
        # 江西写的是「年末全省总人口为2317.31万人」，常住人口在同一句里。
        cands = one("年末全省总人口为2317.31万人，比上年减少22.10万人，其中城镇常住人口1523.89万人。", "population")
        self.assertEqual([c["value"] for c in cands], [2317.31])

    def test_the_total_population_without_the_word_resident_is_not_read(self):
        cands = one("年末全省总人口为2317.31万人，其中城镇人口1523.89万人。", "population")
        self.assertEqual(cands, [])

    # --- 地区生产总值 ---

    def test_the_gdp_is_read(self):
        cands = one("一、综合初步核算，全年全省地区生产总值63589.99亿元，比上年增长5.1%。", "gdp")
        self.assertEqual([c["value"] for c in cands], [63589.99])

    def test_the_gdp_of_a_region_is_not_the_gdp_of_the_province(self):
        # 河北写「沿海地区生产总值」「环首都地区生产总值」——那是别的范围。
        cands = one("全年地区生产总值47526.9亿元，比上年增长5.4%。全年沿海地区生产总值16855.3亿元。", "gdp")
        self.assertEqual([c["value"] for c in cands], [47526.9])

    def test_the_private_economy_is_not_the_gdp_of_the_province(self):
        # 云南两个都写：全省的第一产业增加值4193亿元，民营经济的3456.68亿元。
        # 公报先讲全省，那个就是全省的数。
        text = (
            "一、综合全年地区生产总值31534.10亿元。其中，第一产业增加值4193亿元。"
            "全年民营经济实现增加值16791.90亿元。其中，第一产业增加值3456.68亿元。"
        )
        self.assertEqual([c["value"] for c in one(text, "gdp_primary")], [4193.0])

    def test_the_gdp_per_capita_is_not_the_gdp(self):
        cands = one("全年实现地区生产总值49843.1亿元。按常住人口计算，全市人均地区生产总值为22.8万元。", "gdp")
        self.assertEqual([c["value"] for c in cands], [49843.1])

    def test_the_gdp_of_last_year_is_not_read(self):
        # 「2023年全省地区生产总值修订为60627.70亿元」出现在 2024 年的公报里。
        rejects = {}
        found = mine(
            "初步核算，全年全省地区生产总值63589.99亿元。2023年全省地区生产总值修订为60627.70亿元。",
            2024,
            rejects,
        )
        self.assertEqual([c["value"] for c in found["gdp"]], [63589.99])
        self.assertEqual(len(rejects["gdp"]), 1)

    def test_the_gdp_per_capita_written_in_ten_thousand_yuan_is_read(self):
        cands = one("按常住人口计算，全市人均地区生产总值为23.9万元（按年平均汇率折算为3.3万美元）。", "gdp_per_capita")
        self.assertEqual([c["value"] for c in cands], [239000.0])

    def test_the_gdp_per_capita_written_in_yuan_is_read(self):
        cands = one("全年人均地区生产总值132143元，比上年增长5.9%。", "gdp_per_capita")
        self.assertEqual([c["value"] for c in cands], [132143.0])

    # --- 三次产业 ---

    def test_the_three_industries_are_read(self):
        text = (
            "其中，第一产业增加值5491.40亿元，增长3.3%；"
            "第二产业增加值24346.17亿元，增长6.8%；"
            "第三产业增加值33752.42亿元，增长4.1%。"
        )
        self.assertEqual([c["value"] for c in one(text, "gdp_primary")], [5491.4])
        self.assertEqual([c["value"] for c in one(text, "gdp_secondary")], [24346.17])
        self.assertEqual([c["value"] for c in one(text, "gdp_tertiary")], [33752.42])

    def test_the_share_of_an_industry_is_not_its_value_added(self):
        cands = one("第一产业增加值占地区生产总值比重为12.5%。", "gdp_primary")
        self.assertEqual(cands, [])

    # --- 研发经费 ---

    def test_the_research_spending_is_read(self):
        cands = one("2024年，全省共投入研究与试验发展（R&D）经费666.28亿元，比上年增长10.3%。", "rnd_spend")
        self.assertEqual([c["value"] for c in cands], [666.28])

    def test_the_share_of_the_research_spending_is_not_the_spending(self):
        cands = one("全年研究与试验发展（R&D）经费支出与全省地区生产总值之比预计为1.95%。", "rnd_spend")
        self.assertEqual(cands, [])

    # --- 高等学校与在校生 ---

    def test_the_number_of_universities_is_read(self):
        cands = one("年末全省共有普通高等学校172所（含独立学院）。", "universities")
        self.assertEqual([c["value"] for c in cands], [172.0])

    def test_the_universities_written_with_a_note_are_read(self):
        cands = one("年末共有普通高等学校（含普通、职业本专科[27]）111所，普通高中57所。", "universities")
        self.assertEqual([c["value"] for c in cands], [111.0])

    def test_the_vocational_colleges_are_not_the_universities(self):
        cands = one("全市共有普通高等学校73所，成人高校3所，在渝军队院校2所，中等职业学校127所。", "universities")
        self.assertEqual([c["value"] for c in cands], [73.0])

    def test_the_students_are_read(self):
        cands = one("普通高校招生17.50万人，在校生60.54万人，毕业生16.01万人。", "university_students")
        self.assertEqual([c["value"] for c in cands], [60.54])

    def test_the_graduate_students_are_not_the_undergraduates(self):
        cands = one("全市共有研究生在校生26.93万人，普通本专科在校生58.73万人。", "university_students")
        self.assertEqual([c["value"] for c in cands], [58.73])

    def test_the_undergraduates_of_one_kind_are_not_the_total(self):
        # 山西分列本科与职业本专科，96.8 万人是两者之和——规则不做加法。
        cands = one("普通本科招生15.0万人，在校生55.4万人，毕业生14.6万人。", "university_students")
        self.assertEqual(cands, [])

    def test_the_students_of_the_primary_schools_are_not_the_university_students(self):
        cands = one("年末全省普通小学5941所，在校生390.28万人。", "university_students")
        self.assertEqual(cands, [])

    # --- 粮食、发电、矿产 ---

    def test_the_grain_output_is_read(self):
        cands = one("全年粮食产量1468.7万吨，比上年增长1.2%。", "grain_output")
        self.assertEqual([c["value"] for c in cands], [1468.7])

    def test_the_grain_output_written_in_hundred_million_jin_is_read(self):
        # 江苏写「粮食总产量762.02亿斤」——1亿斤 = 5万吨。
        cands = one("粮食总产量762.02亿斤，增长0.8%。", "grain_output")
        self.assertEqual([c["value"] for c in cands], [3810.1])

    def test_the_milestone_is_not_the_grain_output(self):
        # 「首次突破270万吨，达到270.6万吨」——270 是里程碑。
        cands = one("粮食总产量首次突破270万吨，达到270.6万吨，增长5.8%。", "grain_output")
        self.assertEqual([c["value"] for c in cands], [270.6])

    def test_the_electricity_is_read(self):
        cands = one("全年全社会发电量4516.1亿千瓦时，增长1.2%。", "electricity")
        self.assertEqual([c["value"] for c in cands], [4516.1])

    def test_the_electricity_of_the_clean_energy_is_not_the_electricity(self):
        cands = one("全年全社会发电量4646.30亿千瓦时。新能源和清洁能源发电量3763.25亿千瓦时。", "electricity")
        self.assertEqual([c["value"] for c in cands], [4646.3])

    def test_the_consumption_of_electricity_is_not_the_output(self):
        cands = one("全社会用电量1053.51亿千瓦时。", "electricity")
        self.assertEqual(cands, [])

    def test_the_coal_is_read(self):
        cands = one("全年全省原煤产量127875.2万吨，比上年下降7.2%。", "mineral_output")
        self.assertEqual([c["value"] for c in cands], [127875.2])

    def test_the_refining_of_oil_is_not_the_oil_output(self):
        cands = one("原油加工量1850.6万吨，增长13.9%。", "mineral_output")
        self.assertEqual(cands, [])

    def test_the_coal_written_in_hundred_million_tons_is_read(self):
        cands = one("规模以上工业原煤产量5.53亿吨，比上年增长1.9%。", "mineral_output")
        self.assertEqual([c["value"] for c in cands], [55300.0])

    # --- 旅游 ---

    def test_the_tourism_revenue_is_read(self):
        cands = one("实现旅游总花费7159.3亿元，增长6.5%。", "tourism_revenue")
        self.assertEqual([c["value"] for c in cands], [7159.3])

    def test_the_tourism_revenue_written_in_ten_thousand_yuan_is_read(self):
        cands = one("实现旅游总收入（花费）1.03万亿元，增长11.3%。", "tourism_revenue")
        self.assertEqual([c["value"] for c in cands], [10300.0])

    def test_the_total_is_preferred_to_the_domestic_half(self):
        # 福建两个都写：全口径 8351.14，国内 8065.16。
        text = "实现国内游客旅游花费8065.16亿元，增长17.6%。游客旅游总花费8351.14亿元。"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [8351.14])

    def test_the_domestic_tourism_is_read_when_it_is_all_there_is(self):
        cands = one("实现国内旅游收入10879.2亿元，按可比口径，比上年分别增长11.3%和12.0%。", "tourism_revenue")
        self.assertEqual([c["value"] for c in cands], [10879.2])

    # --- 城镇化率 ---

    def test_the_urbanization_rate_is_read(self):
        cands = one("常住人口城镇化率为63.42%，比上年提高0.94个百分点。", "urbanization_rate")
        self.assertEqual([c["value"] for c in cands], [63.42])

    def test_the_urbanization_rate_written_as_a_share_is_read(self):
        cands = one("城镇常住人口2285.41万人，占常住人口比重为66.32%。", "urbanization_rate")
        self.assertEqual([c["value"] for c in cands], [66.32])

    def test_the_share_of_the_men_is_not_the_urbanization_rate(self):
        cands = one("其中，男性人口3481万人，女性人口3189万人，分别占总人口的52.2%和47.8%。", "urbanization_rate")
        self.assertEqual(cands, [])

    # --- 医疗床位 ---

    def test_the_hospital_beds_are_read(self):
        cands = one("医疗卫生机构床位54.8万张，其中医院床位30.5万张。", "hospital_beds")
        self.assertEqual([c["value"] for c in cands], [548000.0])

    def test_the_beds_of_the_nursing_homes_are_not_the_hospital_beds(self):
        cands = one("年末各类提供住宿的社会服务机构2133个，床位26.7万张。", "hospital_beds")
        self.assertEqual(cands, [])

    def test_the_beds_of_the_orphanages_are_not_the_hospital_beds(self):
        cands = one("为儿童提供救助收养服务的机构68个，床位0.31万张，收养0.14万人。", "hospital_beds")
        self.assertEqual(cands, [])

    def test_the_beds_per_thousand_are_not_the_beds(self):
        cands = one("每千人口拥有医疗卫生机构床位数6.02张。", "hospital_beds")
        self.assertEqual(cands, [])


class TestTheTableFigures(unittest.TestCase):
    """公报的表格里也有数——发电量、粮食、矿产品常常只写在表里。"""

    GRID = [
        ["指 标", "绝对值（亿元）", "比上年增长（%）"],
        ["地区生产总值", "47526.9", "5.4"],
        ["第一产业增加值", "4522.3", "4.0"],
    ]

    def test_a_row_of_a_table_is_read(self):
        found = mine_tables([self.GRID], 2024)
        self.assertEqual(found["gdp"][0]["value"], 47526.9)
        self.assertEqual(found["gdp"][0]["unit"], "亿元")

    def test_the_quote_of_a_table_figure_is_the_row(self):
        found = mine_tables([self.GRID], 2024)
        self.assertIn("地区生产总值", found["gdp"][0]["quote"])

    def test_the_value_column_is_chosen_by_the_header(self):
        # 「招生数 / 在校生数 / 毕业生数」三列——要的是在校生那一列。
        grid = [
            ["指 标", "招生数（万人）", "在校生数（万人）", "毕业生数（万人）"],
            ["普通本专科", "48.8", "156.6", "48.6"],
            ["小学", "70.4", "460.3", "81.7"],
        ]
        found = mine_tables([grid], 2024)
        self.assertEqual(found["university_students"][0]["value"], 156.6)

    def test_a_unit_in_a_cell_of_its_own_is_used(self):
        grid = [
            ["产品名称", "单位", "产量", "比上年增长（%）"],
            ["原 煤", "万吨", "417.68", "-2.6"],
        ]
        found = mine_tables([grid], 2024)
        self.assertEqual(found["mineral_output"][0]["value"], 417.68)
        self.assertEqual(found["mineral_output"][0]["unit"], "万吨")

    def test_a_row_without_a_unit_is_not_read(self):
        # 没有单位的数字不说明它是什么。
        grid = [
            ["指 标", "数值"],
            ["地区生产总值", "47526.9"],
        ]
        found = mine_tables([grid], 2024)
        self.assertNotIn("gdp", found)


class TestTheMinedFiguresMatchTheHandTranscribedOnes(unittest.TestCase):
    """规则读出来的数，和人工转录的数必须是同一个数。

    `pipeline/config/provinces.json` 里的数是一个字一个字抄下来、核对过的。
    规则读同一份公报，读出来的必须是同一个数——这是这套规则唯一的验收
    标准。读不出来的那几个写在 KNOWN_GAPS 里，说清楚为什么读不出来。
    """

    #: 读不出来的那些：数字画在图里、公报是整页图片、或者那个数本来就是
    #: 人工加总的（规则不做加法）。
    KNOWN_GAPS = {
        ("140000", "university_students"): "公报分列本科与职业本专科，96.8 是人工加总",
        ("210000", "mineral_output"): "PDF 的表格读不出来（每个字单独一行）",
        ("330000", "electricity"): "发电量只画在图里",
        ("330000", "gdp_primary"): "三次产业只画在图里",
        ("330000", "gdp_secondary"): "三次产业只画在图里",
        ("330000", "gdp_tertiary"): "三次产业只画在图里",
        ("330000", "grain_output"): "粮食只画在图里",
        ("340000", "gdp_tertiary"): "第三产业只画在图里",
        ("350000", "gdp"): "GDP 只画在图里",
        ("360000", "rnd_spend"): "研发经费只画在图里",
        ("420000", "gdp"): "GDP 只画在图里",
        ("450000", "gdp"): "GDP 只画在图里",
        ("460000", "mineral_output"): "矿产品只画在图里",
        ("530000", "universities"): "公报只给「普通本科33所+高职58所」，91 是人工加总",
        ("530000", "university_students"): "公报只给「高等教育在校生」（含研究生），口径不同",
        ("640000", "electricity"): "公报是整页图片",
        ("640000", "gdp"): "公报是整页图片",
        ("640000", "mineral_output"): "公报是整页图片",
        ("640000", "universities"): "公报是整页图片",
        ("640000", "university_students"): "公报是整页图片",
    }

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载省市统计公报")
        from pipeline.sources.province_bulletins import _read_document, _read_tables

        cls.bulletins = {}
        for path in sorted(RAW_DIR.glob("*.html")) + sorted(RAW_DIR.glob("*.htm")) + sorted(RAW_DIR.glob("*.pdf")):
            code = path.stem.split("_")[0]
            if len(code) != 6:
                continue
            text, _faithful = _read_document(path, path.name)
            grids = _read_tables(path, path.name)
            if not text.strip():
                continue
            flat = flatten(text)
            m = re.search(r"(20\d{2})年[^。；！？]{0,15}国民经济和社会发展统计公报", flat)
            year = int(m.group(1)) if m else None
            cls.bulletins[code] = (year, text, grids, flat)
        if not cls.bulletins:
            raise unittest.SkipTest("还没有下载省市统计公报")
        cls.config = load_config("provinces")

    def test_every_rule_has_a_canonical_unit(self):
        for rule in RULES:
            self.assertIn(rule.metric, CANONICAL_UNITS)

    def test_the_mined_figures_are_the_hand_transcribed_ones(self):
        checked = 0
        for code, (year, text, grids, _flat) in sorted(self.bulletins.items()):
            row = self.config.get(code)
            if not isinstance(row, dict):
                continue
            found = mine_bulletin(text, grids, year, code, {})
            for metric in METRICS:
                rec = row.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                # 本地存着的公报与 config 里的数不是同一年时，不比。
                if rec.get("year") != year:
                    continue
                cands = found.get(metric, [])
                picked = resolve(cands)
                if picked is None:
                    self.assertIn(
                        (code, metric),
                        self.KNOWN_GAPS,
                        f"{code} 的 {metric} 读不出来了——如果它现在能被读出来，"
                        f"就把 KNOWN_GAPS 里那一条删掉；如果是新出现的缺口，"
                        f"得查清是公报改了格式还是规则漏了",
                    )
                    continue
                want, _unit = canonical(row, metric)
                self.assertAlmostEqual(
                    picked["value"],
                    want,
                    places=1,
                    msg=f"{code} 的 {metric} 读成了 {picked['value']}，"
                    f"人工转录的是 {want}；原文：{picked['quote'][:80]}",
                )
                checked += 1
        self.assertGreater(checked, 200, "对照到的数太少，这一层测试等于没跑")

    def test_every_mined_figure_is_quoted_from_the_bulletin(self):
        for code, (year, text, grids, flat) in sorted(self.bulletins.items()):
            found = mine_bulletin(text, grids, year, code, {})
            key = re.sub(r"[^0-9A-Za-z一-鿿]", "", flat)
            for metric, cands in found.items():
                for cand in cands:
                    self.assertIn(
                        re.sub(r"[^0-9A-Za-z一-鿿]", "", cand["quote"]),
                        key,
                        f"{code} 的 {metric} 引用了一句公报里没有的话：{cand['quote'][:60]}",
                    )

    def test_no_mined_figure_is_zero(self):
        # 没拿到的数字是「未获取」，不是 0。读出来的 0 一定是读错了。
        for code, (year, text, grids, _flat) in sorted(self.bulletins.items()):
            found = mine_bulletin(text, grids, year, code, {})
            for metric, cands in found.items():
                for cand in cands:
                    self.assertNotEqual(
                        cand["value"],
                        0,
                        f"{code} 的 {metric} 读成了 0——没拿到的数不是 0",
                    )


if __name__ == "__main__":
    unittest.main()

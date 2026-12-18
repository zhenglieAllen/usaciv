"""省市统计公报里的省情指标：17 条新规则与「读出来的数要和人读的一样」。

这个文件守两件事：

* **规则读的是哪个数**——造的句子说清楚什么该读、什么不该读。口径容易串的
  指标（人口、GDP、产业结构、在校生、床位、发电量、港口、机场）尤其要紧：
  读错一个，地图上就是另一个事实。
* **规则读出来的数，和人工转录的一样**——`pipeline/config/provinces.json`
  里的数是一个字一个字从公报里抄下来、核对过的。规则读同一个公报，读出来
  必须是同一个数。读不出来的那几个也写清楚为什么读不出来（数字画在图里、
  公报是整页图片、或者那个数本来就是人工加总的）。
* **规则读出来的数，和复核过的那一批是同一批**——人工转录只覆盖 config 里
  那几年，其余各省由 `tests/fixtures/mined_bulletins.json` 守着：490 个数，
  变了就失败，变了要人看着改。

数据没下载时（CI 里 `data/raw` 不入库）整个文件跳过。
"""

import json
import re
import unittest
from pathlib import Path

from pipeline.core.paths import RAW
from pipeline.core.stats import CALIBER_GUARD, CANONICAL_UNITS, canonical, load_config
from pipeline.sources.province_bulletins import (
    RULES,
    flatten,
    mine,
    mine_bulletin,
    mine_tables,
    resolve,
)

RAW_DIR = RAW / "province_bulletins"


def gaps_as_pairs(scope: str) -> dict[tuple[str, str], str]:
    """`pipeline/config/known_gaps.json` 摊平成 {(代码, 指标): 原因}。

    那张表现在住在 config 里，是唯一的来源：这里是规则读数与人工转录数对不上
    时的例外清单，界面上它是「未获取」与「沿用旧值」的原因。搬出测试文件，
    是因为只写在测试里的东西页面上看不见——读者看到的只是一个空格。

    `exceptions`（这一项另有出处，比如机场旅客吞吐量改由民航局提供）也在
    里头：它们同样是「规则读出来的与档案里的不是一回事」。
    """
    doc = load_config("known_gaps")
    out: dict[tuple[str, str], str] = {}
    for rows in (doc.get(scope, {}), (doc.get("exceptions") or {}).get(scope, {})):
        for code, metrics in rows.items():
            for metric, reason in metrics.items():
                out[(code, metric)] = reason
    return out

#: 这 15 个指标以前只能人工转录；后两个（港口、机场）原来也只有人工转录的
#: 2024 年数，2025 年的数由规则从公报里读出来。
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
    "port_throughput",
    "airport_passengers",
]


def one(text, metric, year=2024, scope="province"):
    """The candidates one metric has in a piece of text."""
    return mine(text, year, scope=scope).get(metric, [])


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

    def test_the_gdp_per_capita_written_as_gdp_is_read(self):
        # 合肥 2024 年的公报写「按常住人口计算，人均GDP136063元（折合19105美元）」——
        # 「人均GDP」也是官方的写法，规则原来只认「人均(地区)生产总值」，这一格
        # 只能人工抄。
        cands = one("按常住人口计算，人均GDP136063元（折合19105美元），比上年增长4.1%。", "gdp_per_capita")
        self.assertEqual([c["value"] for c in cands], [136063.0])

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

    def test_the_total_of_all_the_schools_is_not_the_students_of_the_colleges(self):
        # 苏州 2025 年：「…在校学生197.9万人，其中普通高等学校在校学生33.0万人…」
        # 197.9 万是各级各类学校的在校生合计，普通高校的在校生是 33.0 万。
        cands = one(
            "年末拥有各级各类学校868所（不含幼儿园），其中普通高等学校27所；"
            "在校学生197.9万人，其中普通高等学校在校学生33.0万人；毕业生44.9万人。",
            "university_students",
        )
        self.assertEqual([c["value"] for c in cands], [33.0])

    def test_the_students_still_come_out_when_the_qualifier_is_before_the_comma(self):
        # 北京 2025 年：「普通高等学校（含高等职业学校）本专科招生19.7万人，
        # 在校生66.6万人」——限定词在逗号前，那一句里没有第二个候选，
        # 66.6 万要照样读出来。
        cands = one(
            "普通高等学校（含高等职业学校）本专科招生19.7万人，在校生66.6万人。",
            "university_students",
        )
        self.assertEqual([c["value"] for c in cands], [66.6])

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
        # 省里读出来的是**本省公报自己报的那个数**，所以指标名是
        # electricity_local——全国一把尺子的那一格（全社会发电量）由年鉴给出。
        cands = one("全年全社会发电量4516.1亿千瓦时，增长1.2%。", "electricity_local")
        self.assertEqual([c["value"] for c in cands], [4516.1])

    def test_the_electricity_of_the_clean_energy_is_not_the_electricity(self):
        cands = one("全年全社会发电量4646.30亿千瓦时。新能源和清洁能源发电量3763.25亿千瓦时。", "electricity_local")
        self.assertEqual([c["value"] for c in cands], [4646.3])

    def test_the_consumption_of_electricity_is_not_the_output(self):
        cands = one("全社会用电量1053.51亿千瓦时。", "electricity_local")
        self.assertEqual(cands, [])

    def test_a_city_still_reports_its_own_electricity(self):
        """城市没有分市的年鉴表（年鉴只到省），所以城市只有本市公报自己报的
        那个数——它与省那一层的全社会发电量不是一把尺子，指标名是
        electricity_local，不是 electricity。"""
        text = "全年规模以上工业发电量409.89亿千瓦时，下降4.5%。"
        found = mine(text, 2025, scope="city")
        self.assertEqual([c["value"] for c in found.get("electricity_local", [])], [409.89])
        self.assertNotIn("electricity", found)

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

    def test_the_domestic_tourism_goes_to_its_own_cell(self):
        # 「实现国内旅游收入10879.2亿元」是**只是国内那一半**的数——它不能进全口径
        # 那一格（地图「旅游」图层画的是全口径），另存在「旅游收入（国内口径）」。
        text = "实现国内旅游收入10879.2亿元，按可比口径，比上年分别增长11.3%和12.0%。"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [])
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue_domestic")], [10879.2])

    def test_the_two_calibers_of_tourism_are_read_into_two_cells(self):
        # 湖南 2025：一句「国内外游客总花费11576.3亿元」（全口径），下一句
        # 「国内游客总花费11476.0亿元」（国内那一半）——两句里的数各归各的格。
        text = "国内外游客总花费11576.3亿元，增长9.0%。其中，国内游客总花费11476.0亿元，增长8.9%"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [11576.3])
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue_domestic")], [11476.0])

    def test_the_domestic_scope_in_the_same_sentence_excludes_the_full_caliber(self):
        # 河北 2024：「全年接待国内游客9.37亿人次……创收（旅游总花费）11148.3亿元」
        # ——那个花费是**国内游客**的，不能进全口径那一格。
        text = "全年接待国内游客9.37亿人次，比上年增长11.1%，创收（旅游总花费）11148.3亿元，比上年增长10.2%。"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [])

    def test_the_overnight_and_day_trip_spending_are_not_the_tourism_revenue(self):
        # 郑州 2020：「国内旅游总收入1401.1亿元……其中过夜游客总花费936.2亿元，
        # 一日游游客总花费464.8亿元」——后两个是**分项**，加起来才是 1401.1。
        text = ("国内旅游总收入1401.1亿元，下降11.5%，其中过夜游客总花费936.2亿元，"
                "下降10.6%，一日游游客总花费464.8亿元，下降12.2%")
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [])
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue_domestic")], [1401.1])

    def test_a_city_bulletin_splits_the_two_calibers_too(self):
        # 城市那一层与省同一套：济南 2025「全年接待国内游客1.3亿人次，实现国内
        # 旅游收入1399.9亿元」——国内那一半进国内口径那一格，全口径那一格空着。
        text = "全年接待国内游客1.3亿人次，实现国内旅游收入1399.9亿元，分别比上年增长10.4%、10.8%"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue", scope="city")], [])
        self.assertEqual(
            [c["value"] for c in one(text, "tourism_revenue_domestic", scope="city")], [1399.9]
        )

    def test_the_domestic_total_revenue_is_read_by_the_city_rule_too(self):
        # 银川 2025「国内旅游总收入485.01亿元」——「总」在「国内」与「收入」中间，
        # 这一种写法也要认。
        text = "国内旅游总收入485.01亿元，增长10.3%"
        self.assertEqual(
            [c["value"] for c in one(text, "tourism_revenue_domestic", scope="city")], [485.01]
        )

    def test_a_spending_whose_subject_is_the_domestic_visitors_is_the_domestic_half(self):
        """「接待国内游客X人次；实现旅游花费Y亿元」——那个 Y 是**国内**那一半。

        甘肃 2025 年：「全年共接待国内游客5.02亿人次，比上年增长11.3%；实现
        旅游花费4036亿元，增长16.9%」。**「旅游花费」这个词既不带「总」也不带
        「国内」，光看它自己是判不出口径的**——是**前一句的主语**告诉你的，
        而分号把两句隔开了，近邻窗口看不到前一句。

        佐证是公报自己给的：「旅游人均花费804元」＝ 4036 亿元 ÷ 5.02 亿**国内**
        人次 ＝ 803.98 元 ✓（分母是国内人次）。这一格曾经被当成了含入境的全口径。
        """
        text = "全年共接待国内游客5.02亿人次，比上年增长11.3%；实现旅游花费4036亿元，增长16.9%。"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [])
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue_domestic")], [4036.0])

    def test_the_same_shape_across_a_full_stop(self):
        """宁夏 2025 年是同一个形状，只是隔的是句号：「……接待国内游客9233.9
        万人次，比上年增长13.6%。旅游花费857.3亿元，增长11.8%。」"""
        text = "全年全区接待国内游客9233.9万人次，比上年增长13.6%。旅游花费857.3亿元，增长11.8%。"
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [])
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue_domestic")], [857.3])

    def test_a_total_spending_says_its_own_caliber_whatever_the_previous_sentence_says(self):
        """西藏 2025 年：「全年接待**国内外**游客7073.37万人次……接待国内游客
        7029.64万人次。**旅游总花费**816.81亿元」——816.81 带「总」字，它自己
        就是含入境的全口径，前一句那句「国内游客」说的是分项，不该把它否掉。"""
        text = (
            "全年接待国内外游客7073.37万人次，比上年增长10.71%。其中，接待入境游客43.74万人次，"
            "增长36.5%；接待国内游客7029.64万人次，增长10.6%。旅游总花费816.81亿元，增长9.5%。"
        )
        self.assertEqual([c["value"] for c in one(text, "tourism_revenue")], [816.81])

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

    # --- 港口货物吞吐量 ---

    def test_the_port_throughput_is_read(self):
        cands = one("港口货物吞吐量5.95亿吨，增长2.7%。", "port_throughput")
        self.assertEqual([c["value"] for c in cands], [59500.0])

    def test_the_port_throughput_written_in_ten_thousand_tons_is_read(self):
        cands = one("全年完成港口货物吞吐量88538.18万吨，比上年增长2.5%。", "port_throughput")
        self.assertEqual([c["value"] for c in cands], [88538.18])

    def test_the_throughput_of_one_port_is_not_the_province_throughput(self):
        # 宁波舟山港是浙江的一个港，不是全省（全省是22.2亿吨）。
        cands = one("宁波舟山港货物吞吐量14.3亿吨，连续17年居全球第一。", "port_throughput")
        self.assertEqual(cands, [])

    def test_the_foreign_trade_throughput_is_not_the_port_throughput(self):
        cands = one("全省港口货物吞吐量37.2亿吨，比上年增长3.0%。其中，外贸货物吞吐量7.1亿吨，增长5.3%。", "port_throughput")
        self.assertEqual([c["value"] for c in cands], [372000.0])

    def test_the_port_throughput_with_a_footnote_marker_is_read(self):
        # 浙江的公报把脚注号写在「港口」与「货物吞吐量」中间。
        cands = one("全省港口[6]货物吞吐量22.2亿吨，增长5.8%。", "port_throughput")
        self.assertEqual([c["value"] for c in cands], [222000.0])

    def test_the_container_throughput_is_not_the_port_throughput(self):
        cands = one("集装箱吞吐量4387万标箱，稳居全球第三。", "port_throughput")
        self.assertEqual(cands, [])

    # --- 机场旅客吞吐量 ---

    def test_the_airport_passengers_are_read(self):
        cands = one("机场旅客吞吐量1437.7万人，增长5.0%。", "airport_passengers")
        self.assertEqual([c["value"] for c in cands], [1437.7])

    def test_the_civil_aviation_passengers_are_read(self):
        cands = one("民航旅客吞吐量2142.8万人次，增长2.1%。", "airport_passengers")
        self.assertEqual([c["value"] for c in cands], [2142.8])

    def test_the_airport_passengers_of_the_previous_sentence_are_read(self):
        # 江苏把「机场」写在分句的前半句：全省机场飞机起降56.3万架次；旅客
        # 吞吐量6568.3万人次。
        cands = one("全省机场飞机起降56.3万架次，比上年增长2.6%；旅客吞吐量6568.3万人次，增长4.9%。", "airport_passengers")
        self.assertEqual([c["value"] for c in cands], [6568.3])

    def test_the_passengers_of_one_airport_are_not_the_province_passengers(self):
        # 安徽：全省是1568.9万人次，合肥新桥机场只是其中一家。
        cands = one("民航机场旅客吞吐量1568.9万人次，下降1.4%，其中合肥新桥机场旅客吞吐量1264.5万人次，增长1.3%。", "airport_passengers")
        self.assertEqual([c["value"] for c in cands], [1568.9])

    def test_a_passenger_figure_without_an_airport_is_not_read(self):
        cands = one("旅客吞吐量100万人次，增长1.0%。", "airport_passengers")
        self.assertEqual(cands, [])

    def test_the_passenger_transport_is_not_the_airport_passengers(self):
        cands = one("旅客运输量10.03亿人次，增长1.5%。", "airport_passengers")
        self.assertEqual(cands, [])

    def test_the_airport_rule_does_not_read_a_city_bulletin(self):
        # 城市的公报里说的是某一个机场（成都的「双流国际机场旅客吞吐量
        # 3243.0万人次」只是全市8733.6万人次的一半），口径与省不同。
        cands = mine(
            "机场旅客、货邮吞吐量分别达8733.6万人次、102.8万吨，其中双流国际机场旅客吞吐量3243.0万人次。",
            2025,
            scope="city",
        ).get("airport_passengers", [])
        self.assertEqual(cands, [])

    def test_the_port_rule_does_read_a_city_bulletin(self):
        cands = mine("全年港口货物吞吐量31789.62万吨，比上年增长10.9%。", 2025, scope="city").get("port_throughput", [])
        self.assertEqual([c["value"] for c in cands], [31789.62])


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

    def test_the_civil_aviation_row_of_a_transport_table_is_not_the_airport_throughput(self):
        """「各种运输方式完成旅客运输量」表里的「民航」那一行是民航客运量。

        福建 2025 年公报那张表里的「民航 4078.85 万人」是客运量：全省各机场
        的旅客吞吐量是 5487.31 万人次（厦门高崎一家就有 2919.4 万）。两个口径
        差得很远，把客运量当吞吐量，机场图层的排名就是假的。
        """
        grid = [
            ["运输方式", "旅客运输量（万人）", "比上年增长（%）"],
            ["铁路", "3120.5", "12.3"],
            ["民航", "4078.85", "7.6"],
        ]
        found = mine_tables([grid], 2025)
        self.assertNotIn("airport_passengers", found)

    def test_an_airport_throughput_row_of_a_table_is_read(self):
        """写着「吞吐量」的行才是机场旅客吞吐量。"""
        grid = [
            ["指 标", "单位", "绝对数", "比上年增长（%）"],
            ["机场旅客吞吐量", "万人次", "5487.31", "7.6"],
        ]
        found = mine_tables([grid], 2025)
        self.assertEqual([c["value"] for c in found["airport_passengers"]], [5487.31])


class TestTheMinedFiguresMatchTheHandTranscribedOnes(unittest.TestCase):
    """规则读出来的数，和人工转录的数必须是同一个数。

    `pipeline/config/provinces.json` 里的数是一个字一个字抄下来、核对过的。
    规则读同一份公报，读出来的必须是同一个数——这是这套规则唯一的验收
    标准。读不出来的那几个写在 KNOWN_GAPS 里，说清楚为什么读不出来。
    """

    #: 读不出来的那些：公报没给这个数，或者给的不是同一个口径。
    #:
    #: 这份表是 2025 年那批公报逐省核对出来的——每个省都翻过原文，写清楚
    #: 是「公报里没有」还是「口径不一样」。规则不做加法、不做除法，所以
    #: 「只给增长率」「只给占比」「只给其中一项」都读不出那个绝对数。
    #:
    #: 表在 `pipeline/config/known_gaps.json` 里（见 `gaps_as_pairs`）。
    KNOWN_GAPS = gaps_as_pairs("provinces")

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载省市统计公报")
        from pipeline.sources.province_bulletins import _read_document, _read_tables, plan

        # 读的就是管线要读的那几个文件——按 plan() 拿，而不是在目录里
        # glob（早先 glob 撞到的是上一版留下的同名旧缓存，测的不是
        # 管线正在用的那份）。
        cls.bulletins = {}
        for entry in plan():
            if entry["scope"] != "province":
                continue
            path = RAW_DIR / entry["path"]
            if not path.exists():
                continue
            code = entry["code"]
            text, _faithful = _read_document(path, entry["url"])
            grids = _read_tables(path, entry["url"])
            if not text.strip():
                continue
            flat = flatten(text)
            m = re.search(r"(20\d{2})年[^。；！？]{0,15}国民经济和社会发展统计公报", flat)
            # 公报自己的年份从正文里认；认不出（比如英文版 PDF）就用
            # config/bulletins.json 里记的那一年。
            year = int(m.group(1)) if m else entry.get("year")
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
                # 港口吞吐量与水资源总量不由公报说了算（config 里放的是交通运输部
                # 与水利部的数），这一层比的是「挖出来的数」与「人工转录的数」，
                # 这两项不在它的对照范围里。
                if metric in CALIBER_GUARD:
                    continue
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
        self.assertGreater(
            checked,
            40,
            "对照到的数太少，这一层测试等于没跑——config 里 2025 年的数只有"
            "试点的那几个省，其余各省靠下面那一层（快照）守着",
        )

    def test_the_full_caliber_is_not_the_domestic_half(self):
        """「旅游收入（全口径）」那一格，不许就是「国内那一半」那个数。

        甘肃 2025 年的公报：「全年共接待国内游客5.02亿人次；实现旅游花费4036亿元」
        ——那个 4036 是**国内**那一半（主语是「接待国内游客」，而公报自己给的
        「旅游人均花费804元」＝4036 ÷ 5.02 亿国内人次 ＝ 803.98 元 ✓）。宁夏
        2025 年是同一个形状（857.3）。两处都曾经把这一个国内口径的数当成了
        含入境的全口径——地图图层画的就是那一格，名次也按它排。

        判据：挖掘器读出的**国内口径**候选里，那一句原文**不含「国内」二字**的，
        说明它是承接「国内游客」主语来的——那么档案里的全口径那一格就**不许**
        是同一个数。广西不受牵连：它那一句是「实现国内旅游收入（花费）1.15
        万亿元」，官方自己把两半分列着说，只是精度不够（两格报的是同一个数）。
        """
        checked = 0
        for code, (year, text, grids, _flat) in sorted(self.bulletins.items()):
            row = self.config.get(code)
            if not isinstance(row, dict):
                continue
            full = row.get("tourism_revenue") or {}
            if full.get("value") is None or full.get("year") != year:
                continue
            found = mine_bulletin(text, grids, year, code, {})
            for cand in found.get("tourism_revenue_domestic", []):
                if "国内" in (cand.get("quote") or ""):
                    continue  # 官方自己分列着说的（广西），不算
                checked += 1
                self.assertNotAlmostEqual(
                    float(full["value"]),
                    float(cand["value"]),
                    places=1,
                    msg=f"{code} 的「旅游收入（全口径）」是 {full['value']}，"
                    f"而它公报里那一句「{cand['quote'][:60]}」说的是**国内**那一半",
                )
        self.assertGreaterEqual(
            checked, 1, "没有可对照的省，这道闸门等于没跑"
        )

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


class TestTheMinedCityFigures(unittest.TestCase):
    """城市：读出来的数与写回 config 的数必须是同一个数。

    `pipeline/config/cities.json` 里每座城市每个指标的数是**复核过**的：写回
    之前，人把读出来的数与上一年人工转录的数逐条比过一遍（比值离谱的、口径
    不对的挑出来查清）。这一层守着那份复核：规则改了、公报换了一版，读出来
    的数不再是复核过的那个数时，测试要失败。

    与上面那一层不同，这里比的是**所有**读出来的数，不只是与公报同一年的
    那些——城市档案里有一项是**故意不写回**的（下面 KNOWN_GAPS 里写明原因），
    写回的是人工转录的老数。
    """

    #: 读出来但**不写回**的那些：口径不对，或与人工转录的老数不是一回事。
    #:
    #: 苏州这一条已经修好了：2025 年的公报写「在校学生197.9万人，其中普通
    #: 高等学校在校学生33.0万人」——197.9 万是各级各类学校的在校生合计，
    #: 不是高等教育在校生。规则现在认得这两种写法了（同一句里带限定词的
    #: 那个胜出），读到的是 33.0 万，与档案里的一致。
    KNOWN_GAPS: dict[tuple[str, str], str] = gaps_as_pairs("cities")

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载统计公报")
        from pipeline.sources.province_bulletins import _read_document, _read_tables, plan

        cls.bulletins = {}
        for entry in plan():
            if entry["scope"] != "city":
                continue
            path = RAW_DIR / entry["path"]
            if not path.exists():
                continue
            text, _faithful = _read_document(path, entry["url"])
            grids = _read_tables(path, entry["url"])
            if not text.strip():
                continue
            flat = flatten(text)
            m = re.search(r"(20\d{2})年[^。；！？]{0,15}国民经济和社会发展统计公报", flat)
            year = int(m.group(1)) if m else entry.get("year")
            # 一座城可以有几份文件（见 plan() 里的「more」）：主文件先读，
            # 它没有的指标由后面的文件补上——这里与管线一样。
            cls.bulletins.setdefault(entry["code"], []).append((year, text, grids))
        if not cls.bulletins:
            raise unittest.SkipTest("还没有下载统计公报")
        cls.config = load_config("cities")

    def test_the_mined_city_figures_are_the_ones_we_reviewed(self):
        checked = 0
        for code, docs in sorted(self.bulletins.items()):
            row = self.config.get(code)
            if not isinstance(row, dict):
                continue
            found = {}
            for year, text, grids in docs:
                for metric, cands in mine_bulletin(text, grids, year, code, {}, scope="city").items():
                    found.setdefault(metric, cands)
            for metric, cands in found.items():
                picked = resolve(cands)
                if picked is None:
                    continue
                rec = row.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                a, _u = canonical({metric: rec}, metric)
                b, _u2 = canonical({metric: picked}, metric)
                if a is None or b is None:
                    continue
                if abs(a - b) <= max(1e-9, abs(a) * 1e-9):
                    checked += 1
                    continue
                self.assertIn(
                    (code, metric),
                    self.KNOWN_GAPS,
                    f"{code} 的 {metric} 读出来是 {b}，档案里复核过的是 {a}"
                    f"——如果读出来的那个是对的，就把档案里的数改掉；"
                    f"如果读出来的那个口径不对，就在 KNOWN_GAPS 里写明原因",
                )
        self.assertGreater(checked, 50, "能对上的数太少了，说明城市那一层没在工作")


class TestTheMinedFiguresHaveNotMoved(unittest.TestCase):
    """机器读出来的数，和复核过的那一批是同一批。

    `tests/fixtures/mined_bulletins.json` 记着 2025 年这批公报读出来的
    490 个数（30 个省）。上面那一层守的是「读出来的数等于人工转录的数」，
    但人工转录只覆盖到 config 里那几年；这一层守住全部：规则改了、公报换了
    一版、下载的缓存变了，这个数就会变，测试会失败——那时候人看着 diff 改，
    而不是让变化悄悄发生。

    这个文件是**快照**，不是「核对过的数」：对不对是 config/provinces.json
    的事。广东 2025 年的公报是扫描件 PDF，没有文字层，一个数也读不出来，
    所以它不在文件里。
    """

    @classmethod
    def setUpClass(cls):
        if not RAW_DIR.exists():
            raise unittest.SkipTest("还没有下载省市统计公报")
        from pipeline.sources.province_bulletins import _read_document, _read_tables, plan

        cls.fixed = json.loads((Path(__file__).parent / "fixtures" / "mined_bulletins.json").read_text())
        cls.mined = {}
        for entry in plan():
            if entry["scope"] != "province":
                continue
            path = RAW_DIR / entry["path"]
            if not path.exists():
                continue
            text, _faithful = _read_document(path, entry["url"])
            if not text.strip():
                continue
            grids = _read_tables(path, entry["url"])
            found = mine_bulletin(text, grids, entry.get("year"), entry.get("code"), {})
            row = {}
            for metric, candidates in found.items():
                picked = resolve(candidates)
                if picked is not None:
                    row[metric] = [picked["value"], picked["unit"]]
            cls.mined[entry["code"]] = row

    def test_the_figures_are_the_ones_we_reviewed(self):
        want = self.fixed["provinces"]
        self.assertEqual(
            sorted(self.mined),
            sorted(want),
            "读出来的省份和快照对不上——多半是某份公报换了或缓存变了",
        )
        for code in sorted(want):
            for metric, (value, unit) in want[code].items():
                got = self.mined[code].get(metric)
                self.assertIsNotNone(got, f"{code} 的 {metric} 现在读不出来了")
                self.assertAlmostEqual(got[0], value, places=4, msg=f"{code} 的 {metric} 变了")
                self.assertEqual(got[1], unit, f"{code} 的 {metric} 的单位变了")

    def test_no_figure_is_missing_from_the_snapshot(self):
        for code, row in sorted(self.mined.items()):
            for metric in row:
                self.assertIn(
                    metric,
                    self.fixed["provinces"].get(code, {}),
                    f"{code} 的 {metric} 是新读出来的——看过之后重跑 "
                    "tests/make_mined_bulletins_fixture.py",
                )

    def test_the_snapshot_is_not_empty(self):
        n = sum(len(v) for v in self.fixed["provinces"].values())
        self.assertGreater(n, 400, "快照里的数太少，这一层等于没跑")


class TestTheFootnoteYearIsTheFiguresOwnYear(unittest.TestCase):
    """脚注里的年份，只有说清「这个数是那一年（那个年末）的」时才算这个数的年份。

    西宁 2025 年公报的 GDP 脚注写「按国家统计局2018年修订的《三次产业划分规定》
    口径统计」——2018 是**口径的来历**，不是这个数的年份。原来脚注里出现的第一个
    年份一律当数据的年份，那个数因此被记成 2018 年。
    """

    def _mine(self, text: str) -> dict:
        return mine_bulletin(flatten(text), [], 2025, "630100", {}, scope="city")

    def test_a_footnote_naming_a_standard_keeps_the_bulletins_year(self):
        text = (
            "一、综合根据地区生产总值统一核算结果，全市地区生产总值[2]为1914.8亿元，"
            "按不变价格计算，比上年增长3.3%。\n"
            "[2]生产总值、各产业增加值按国家统计局2018年修订的《三次产业划分规定》"
            "口径统计，绝对数按现价计算。"
        )
        gdp = self._mine(text).get("gdp")
        self.assertIsNotNone(gdp, "这一句里的 GDP 没读出来")
        self.assertEqual(
            gdp[0]["year"], 2025, "脚注里的 2018 是口径的来历，不是这个数的年份"
        )

    def test_a_footnote_that_dates_the_figure_moves_it_to_that_year(self):
        text = (
            "一、综合全省森林面积[14]348.1万公顷，森林覆盖率为45.1%。\n"
            "[14]森林面积、森林覆盖率为2024年末数据，来源于2024年度全国森林草原"
            "湿地荒漠化普查。"
        )
        rec = self._mine(text).get("forest_cover")
        self.assertIsNotNone(rec, "这一句里的森林覆盖率没读出来")
        self.assertEqual(
            rec[0]["year"], 2024, "脚注说清是 2024 年末的数据，那个数就该记在 2024 年"
        )


if __name__ == "__main__":
    unittest.main()

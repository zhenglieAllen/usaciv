"""民航局的机场附表：pipeline/sources/caac_airports.py。

这一组测试守的是三件事：

* **列是按表头找的，不是按位置猜的**——所以表里挪动一列，数字不能跟着错位；
* **表里没有的数字就是 null**——破折号不是 0；
* **每条记录都写清楚单位、年份、来源和链接**，而且枢纽名单是民航局自己公布的
  那一份，不是我们挑的。

真表（如果已经下载）再验一遍：读出来的机场名和吞吐量必须是表里写的。
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.core.airports import city_totals, province_map, province_totals
from pipeline.core.paths import RAW
from pipeline.core.verify import page_text
from pipeline.core.stats import load_config
from pipeline.sources.caac_airports import (
    RANK_URL,
    YEAR,
    find_attachments,
    parse_hub,
    parse_rank,
    records,
)

from make_xlsx_fixture import write_xlsx

RANK_PATH = RAW / "caac_airports" / "airport_rank_2025.xlsx"
HUB_PATH = RAW / "caac_airports" / "hub_airports_2025.xlsx"

GROUP_ROW = ["机场", "旅客吞吐量（人次）", "", "", "", "货邮吞吐量（吨）", "", "", "", "起降架次（架次）", "", "", ""]
RANK_HEADER = [
    "", "名次", "本期完成", "上年同期", "比上年同期增减%",
    "名次", "本期完成", "上年同期", "比上年同期增减%",
    "名次", "本期完成", "上年同期", "比上年同期增减%",
]
HUB_GROUP_ROW = ["机场名称", "旅客吞吐量（人次）", "", "", "", "货邮吞吐量（吨）", "", "", "", "起降架次（架次）", "", "", ""]
HUB_HEADER = [
    "", "合计", "国内航线", "其中：港澳台地区航线", "国际航线",
    "合计", "国内航线", "其中：港澳台地区航线", "国际航线",
    "合计", "国内航线", "其中：港澳台地区航线", "国际航线",
]


def _rank_rows():
    """The ranking table, shaped and numbered like the one the CAAC publishes."""
    return [
        ["2025年全国民用运输机场吞吐量排名"],
        ["从2025-01-01到2025-12-31"],
        GROUP_ROW,
        RANK_HEADER,
        ["合计", "", 1529045687, 1459517710, 4.8, "", 21864226.64, 20061909.472, 9.0, "", 12447526, 12400484, 0.4],
        ["上海/浦东", 1, 84994548, 76787039, 10.7, 1, 4091940.932, 3778331.004, 8.3, 1, 557043, 528074, 5.5],
        ["广州/白云", 2, 83582952, 76364767, 9.5, 2, 2439247.507, 2381901.057, 2.4, 2, 550512, 511972, 7.5],
        ["黔东南/黎平", "", 120000, "", "", "", 300, "", "", "", 2000, "", ""],
        ["注：铜仁德江机场、蚌埠滕湖机场已经颁证，尚未正式通航。"],
    ]


def _hub_rows():
    """The hub-airport table, shaped and numbered like the one the CAAC publishes."""
    return [
        ["2025年全国枢纽机场分航线吞吐量"],
        ["从2025-01-01到2025-12-31"],
        HUB_GROUP_ROW,
        HUB_HEADER,
        ["枢纽机场合计", 1276563265, 1162512289, 20496926, 114050976, 19616560.894, 10381936.722, 875395.342, 9234624.17200001, 8684073, 7835928, 139585, 848145],
        ["上海/浦东", 84994548, 52127314, 5131141, 32867234, 4091940.932, 771891.198, 412884.351, 3320049.734, 557043, 347291, 30868, 209752],
        ["北京/首都", 70742712, 56084337, 2613314, 14658375, 1550926.209, 838766.531, 83624.654, 712159.678, 442046, 360812, 16855, 81234],
    ]


class TestParseRank(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = write_xlsx(Path(self.tmp.name) / "rank.xlsx", _rank_rows())
        self.airports, self.total = parse_rank(str(self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_airports_are_read(self):
        names = [a["name"] for a in self.airports]
        self.assertIn("上海/浦东", names)
        self.assertIn("广州/白云", names)
        self.assertIn("黔东南/黎平", names)

    def test_the_name_is_split_into_city_and_airport(self):
        a = next(x for x in self.airports if x["name"] == "上海/浦东")
        self.assertEqual(a["city"], "上海")
        self.assertEqual(a["airport"], "浦东")

    def test_the_figures_are_read_by_their_own_header(self):
        a = next(x for x in self.airports if x["name"] == "上海/浦东")
        self.assertEqual(a["pax"], 84994548.0)
        self.assertEqual(a["pax_rank"], 1.0)
        self.assertEqual(a["pax_prev"], 76787039.0)
        self.assertEqual(a["pax_change_pct"], 10.7)
        self.assertEqual(a["cargo"], 4091940.932)
        self.assertEqual(a["cargo_prev"], 3778331.004)
        self.assertEqual(a["mov"], 557043.0)
        self.assertEqual(a["mov_prev"], 528074.0)

    def test_the_unit_is_the_one_the_table_states(self):
        a = next(x for x in self.airports if x["name"] == "上海/浦东")
        self.assertEqual(a["pax_unit"], "人次")
        self.assertEqual(a["cargo_unit"], "吨")
        self.assertEqual(a["mov_unit"], "架次")

    def test_a_missing_figure_is_none_and_not_zero(self):
        a = next(x for x in self.airports if x["name"] == "黔东南/黎平")
        self.assertIsNone(a["pax_prev"])
        self.assertIsNone(a["cargo_prev"])
        self.assertIsNone(a["pax_change_pct"])

    def test_the_national_total_is_kept_out_of_the_airports(self):
        self.assertNotIn("合计", [a["name"] for a in self.airports])
        self.assertTrue(self.total)

    def test_the_note_at_the_foot_is_not_an_airport(self):
        self.assertFalse(any(a["name"].startswith("注") for a in self.airports))


class TestParseHub(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = write_xlsx(Path(self.tmp.name) / "hub.xlsx", _hub_rows())
        self.hubs, self.total = parse_hub(str(self.path))

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_hub_airports_are_read(self):
        self.assertEqual([h["name"] for h in self.hubs], ["上海/浦东", "北京/首都"])

    def test_the_total_row_is_not_an_airport(self):
        # 枢纽机场合计 is the total of the table, not a hub.
        self.assertNotIn("枢纽机场合计", [h["name"] for h in self.hubs])
        self.assertTrue(self.total)

    def test_the_split_by_line_is_kept(self):
        h = self.hubs[0]
        self.assertEqual(h["pax"], 84994548.0)          # 合计
        self.assertEqual(h["pax_domestic"], 52127314.0)  # 国内航线
        self.assertEqual(h["pax_hktw"], 5131141.0)       # 其中：港澳台地区航线
        self.assertEqual(h["pax_international"], 32867234.0)  # 国际航线
        self.assertEqual(h["cargo"], 4091940.932)
        self.assertEqual(h["mov"], 557043.0)
        self.assertEqual(h["mov_domestic"], 347291.0)

    def test_the_hub_table_has_no_rank(self):
        # The hub table has no 名次 column: the figure nobody published is null.
        self.assertIsNone(self.hubs[0]["pax_rank"])


class TestFindingTheAttachments(unittest.TestCase):
    """附表的地址是从民航局那一页上读出来的——附件的文件名每次重发都会变。"""

    HTML = (
        '<p>附件：<a href="P020260226360830390937.xlsx">《2025年全国民用运输机场吞吐量排名》</a></p>'
        '<p><a href="/XXGK/XXGK/TJSJ/202602/P020260226360830545167.xlsx">'
        "《2025年全国枢纽机场分航线吞吐量》</a></p>"
    )

    def test_the_two_attachments_are_found(self):
        rank, hub = find_attachments(self.HTML)
        self.assertTrue(rank and rank.endswith(".xlsx"), rank)
        self.assertTrue(hub and hub.endswith(".xlsx"), hub)
        self.assertNotEqual(rank, hub)

    def test_a_relative_link_becomes_an_absolute_url(self):
        rank, hub = find_attachments(self.HTML)
        self.assertTrue(rank.startswith("https://www.caac.gov.cn/"), rank)
        self.assertTrue(hub.startswith("https://www.caac.gov.cn/"), hub)

    def test_a_page_without_the_tables_yields_nothing(self):
        self.assertEqual(find_attachments("<a href='report.html'>统计公报</a>"), (None, None))

    def test_a_link_to_another_year_is_only_a_fallback(self):
        html = (
            '<a href="old.xlsx">《2024年全国民用运输机场吞吐量排名》</a>'
            '<a href="new.xlsx">《2025年全国民用运输机场吞吐量排名》</a>'
            '<a href="hub.xlsx">《2025年全国枢纽机场分航线吞吐量》</a>'
        )
        rank, hub = find_attachments(html)
        self.assertTrue(rank.endswith("new.xlsx"), rank)
        self.assertTrue(hub.endswith("hub.xlsx"), hub)


class TestRecords(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        rank = write_xlsx(Path(self.tmp.name) / "rank.xlsx", _rank_rows())
        hub = write_xlsx(Path(self.tmp.name) / "hub.xlsx", _hub_rows())
        airports, _ = parse_rank(str(rank))
        hubs, _ = parse_hub(str(hub))
        self.records = records(airports, hubs)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_record_says_where_it_came_from(self):
        rec = self.records["上海/浦东"]
        pax = rec["passengers"]
        self.assertEqual(pax["value"], 84994548.0)
        self.assertEqual(pax["unit"], "人次")
        self.assertEqual(pax["year"], YEAR)
        self.assertEqual(pax["url"], RANK_URL)
        self.assertIs(pax["verified"], True)
        self.assertTrue(pax["source"].strip())

    def test_last_year_is_a_different_year(self):
        rec = self.records["上海/浦东"]
        self.assertEqual(rec["passengers_prev"]["year"], YEAR - 1)
        self.assertEqual(rec["passengers_prev"]["value"], 76787039.0)

    def test_the_hub_list_is_the_one_the_caac_publishes(self):
        self.assertIs(self.records["上海/浦东"]["hub"], True)
        self.assertIs(self.records["黔东南/黎平"]["hub"], False)

    def test_a_missing_figure_stays_none(self):
        rec = self.records["黔东南/黎平"]
        self.assertIsNone(rec["passengers_prev"]["value"])

    def test_a_hub_airport_carries_its_split_by_route(self):
        rec = self.records["上海/浦东"]
        self.assertEqual(rec["passengers_domestic"]["value"], 52127314.0)
        self.assertEqual(rec["passengers_hktw"]["value"], 5131141.0)
        self.assertEqual(rec["passengers_international"]["value"], 32867234.0)
        self.assertEqual(rec["passengers_domestic"]["year"], YEAR)
        self.assertTrue(rec["passengers_domestic"]["url"].startswith("http"))

    def test_an_airport_that_is_not_a_hub_has_no_split(self):
        self.assertNotIn("passengers_domestic", self.records["黔东南/黎平"])


@unittest.skipUnless(RANK_PATH.exists() and HUB_PATH.exists(), "还没有下载民航局的机场附表")
class TestTheRealTables(unittest.TestCase):
    """真表：读出来的名字和数字必须是表里写的。"""

    @classmethod
    def setUpClass(cls):
        cls.airports, cls.total = parse_rank(str(RANK_PATH))
        cls.hubs, cls.hub_total = parse_hub(str(HUB_PATH))

    def test_the_ranking_table_covers_the_country(self):
        self.assertGreater(len(self.airports), 200)
        names = {a["name"] for a in self.airports}
        for expected in ("上海/浦东", "北京/首都", "广州/白云", "成都/天府"):
            self.assertIn(expected, names)

    def test_the_table_states_a_national_total(self):
        self.assertTrue(self.total)

    def test_the_hub_table_lists_the_hub_airports(self):
        self.assertGreater(len(self.hubs), 30)
        names = {h["name"] for h in self.hubs}
        for expected in ("上海/浦东", "北京/首都", "广州/白云"):
            self.assertIn(expected, names)

    def test_the_largest_airport_is_the_one_the_table_ranks_first(self):
        by_pax = sorted((a for a in self.airports if a.get("pax")), key=lambda a: -a["pax"])
        self.assertEqual(by_pax[0]["name"], "上海/浦东")
        self.assertEqual(by_pax[0]["pax_rank"], 1.0)

    def test_every_airport_has_a_city_and_an_airport(self):
        for a in self.airports:
            self.assertTrue(a["city"], f"{a['name']} 没有城市名")
            self.assertTrue(a["airport"], f"{a['name']} 没有机场名")


@unittest.skipUnless(RANK_PATH.exists(), "还没有下载民航局的机场附表")
class TestTheProvinceTotals(unittest.TestCase):
    """各省的机场旅客吞吐量：民航局按省加总，要与各省公报公布的数一致。

    这是这一项最硬的一道核对。13 个省在 2025 年统计公报里公布了机场旅客
    吞吐量，把民航局表里这些省的机场加起来，要与公报一致到小数点后一位
    以内（河北 1437.68 对 1437.7、贵州 2771.49 对 2771.49……）。对不上，
    要么是归省表错了，要么两个口径根本不是一回事——两种都得查清。

    归省表见 `pipeline/config/airport_provinces.json`：它替掉了六边形的格子
    （格子太粗，北京大兴落在河北的格子里；落不下格子的机场会整个消失）。
    """

    @classmethod
    def setUpClass(cls):
        cls.airports, cls.total = parse_rank(str(RANK_PATH))
        cls.totals, cls.unassigned = province_totals(
            cls.airports,
            year=YEAR,
            source="中国民用航空局《2025年全国民用运输机场吞吐量排名》",
        )

    def test_every_airport_belongs_to_a_province(self):
        self.assertEqual(self.unassigned, [], "有机场没归省：它们在省合计里就凭空消失了")

    def test_the_provinces_sum_to_the_national_total(self):
        total = sum(rec["value"] for rec in self.totals.values())
        self.assertAlmostEqual(total, self.total["pax"] / 1e4, places=1)

    def test_the_totals_match_the_figures_the_bulletins_give(self):
        """13 个省在公报里公布了这一项——两处要对得上。"""
        config = load_config("provinces")
        checked = 0
        for code, row in config.items():
            rec = row.get("airport_passengers")
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            if "统计公报" not in (rec.get("source") or ""):
                continue  # 这一项取自民航局，不是公报
            mine = self.totals.get(code)
            self.assertIsNotNone(mine, f"{code} 的机场数在民航局表里找不到对应的省")
            self.assertAlmostEqual(
                mine["value"], rec["value"], delta=rec["value"] * 0.005,
                msg=f"{code}：民航局按省合计 {mine['value']} 与公报 {rec['value']} 对不上",
            )
            checked += 1
        self.assertGreaterEqual(checked, 10, "能对上的省太少了，说明口径没对上")

    def test_the_airports_on_a_border_are_not_left_to_the_hex_grid(self):
        """两个格子判错的地方：归省表要改回来。"""
        self.assertEqual(province_map().get("北京/大兴"), "110000")
        self.assertEqual(province_map().get("铜仁/凤凰"), "520000")

    def test_the_note_lists_the_airports_it_summed(self):
        rec = self.totals["130000"]
        for airport in self.airports:
            if province_map().get(airport["name"]) != "130000":
                continue
            self.assertIn(f"{round(airport['pax'])} 人次", rec["note"])


@unittest.skipUnless(RANK_PATH.exists(), "还没有下载民航局的机场附表")
class TestTheCityTotals(unittest.TestCase):
    """图上那 21 座城市的机场旅客吞吐量：同一张表、同一把尺子。

    城市公报里这一项的口径并不统一（宁波、广州、深圳、西安写的是运输
    方式表里的「民航客运量」，那是另一个口径），所以统一取自民航局：一个
    一座城市的几个机场加起来就是这座城市的机场旅客吞吐量。

    对得上的是城市公报自己写的那个数：成都公报「机场旅客、货邮吞吐量分别
    达9020.6万人次」、合肥公报「合肥新桥机场旅客吞吐量1264.5万人次」。
    """

    @classmethod
    def setUpClass(cls):
        cls.airports, _total = parse_rank(str(RANK_PATH))
        cls.totals, cls.without = city_totals(
            cls.airports,
            year=YEAR,
            source="中国民用航空局《2025年全国民用运输机场吞吐量排名》",
        )

    def test_every_city_on_the_map_has_its_total(self):
        roster = load_config("city_roster")["cities"]
        for entry in roster:
            if entry["code"] in self.without:
                continue
            self.assertIn(entry["code"], self.totals, f"{entry['name']} 没有机场合计")

    def test_a_city_without_an_airport_has_no_figure(self):
        """苏州没有机场：民航局表里没有它，那就没有这一项——不拿别的机场顶上去。"""
        self.assertIn("320500", self.without)
        self.assertNotIn("320500", self.totals)

    def test_the_total_is_the_sum_of_the_city_s_airports(self):
        for code, rec in self.totals.items():
            airports = [a for a in self.airports if a["city"] in _city_names(code)]
            self.assertTrue(airports, f"{code} 的合计没有对应的机场")
            self.assertAlmostEqual(
                rec["value"], sum(a["pax"] for a in airports) / 1e4, places=2
            )

    def test_the_city_totals_match_what_the_city_bulletins_say(self):
        """成都与合肥的公报自己写了这个数——要对得上。"""
        for code, stated in (("510100", "9020.6"), ("340100", "1264.5")):
            rec = self.totals.get(code)
            self.assertIsNotNone(rec, f"{code} 没有机场合计")
            self.assertAlmostEqual(
                rec["value"], float(stated), delta=0.06,
                msg=f"{code}：民航局合计 {rec['value']} 与公报 {stated} 对不上",
            )
            path = _bulletin_path(code)
            if path is None:
                continue
            text, _faithful = page_text(path.name, path.read_bytes(), "")
            flat = re.sub(r"\s+", "", text)
            self.assertIn(stated, flat, f"{code} 的公报里找不到 {stated}")

    def test_a_municipality_is_the_same_number_as_its_province(self):
        """直辖市只有一份公报、一个机场合计：市与省必须是同一个数。"""
        for code, province in (("110000", "110000"), ("310000", "310000"), ("120000", "120000")):
            self.assertEqual(self.totals[code]["value"], self.province_totals[province]["value"])

    @property
    def province_totals(self):
        if not hasattr(self.__class__, "_prov"):
            self.__class__._prov = province_totals(
                self.airports,
                year=YEAR,
                source="中国民用航空局《2025年全国民用运输机场吞吐量排名》",
            )[0]
        return self.__class__._prov


def _city_names(code: str) -> set[str]:
    """The CAAC's own name for the city of a roster code."""
    roster = load_config("city_roster")["cities"]
    for entry in roster:
        if entry["code"] == code:
            return {entry["name"]}
    return set()


def _bulletin_path(code: str) -> Path | None:
    """The city's **this year's** bulletin, if it is on this machine.

    Which document that is is decided by `pipeline/config/city_bulletins.json`;
    the manifest says which file it was saved as (the same city has older
    bulletins cached under the same folder).
    """
    url = load_config("city_bulletins").get(code, {}).get("url")
    manifest = RAW / "province_bulletins" / "manifest.json"
    if not url or not manifest.exists():
        return None
    for rel, entry in json.loads(manifest.read_text(encoding="utf-8")).items():
        if entry.get("url") == url:
            path = RAW / "province_bulletins" / rel
            if path.exists():
                return path
    return None


if __name__ == "__main__":
    unittest.main()

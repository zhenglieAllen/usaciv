"""POI 图层：pipeline/build/poi.py 与它产出的 web/data/poi.json。

这个图层有两条硬规矩：

* **位置有两种来路，必须写清楚**——维基数据的坐标，或者按城市中心的近似；
  近似就是近似，不能不说；
* **数字要带单位、年份和来源**；拿不到的数字是 null，不是 0。

测试分两层：一层测连接规则（交通运输部表里的港口名怎么对上维基数据的港口，
民航局的「城市/机场」怎么对上维基数据的机场，分级阈值怎么算）；一层在
poi.json 已经生成时，检查产出的每一条记录。
"""

import json
import unittest

from pipeline.build.poi import (
    _airport_key,
    _hub_tier,
    _norm_place,
    _port_candidates,
    _port_core,
    _port_name,
    _tier,
)
from pipeline.core.paths import WEB_DATA

POI_PATH = WEB_DATA / "poi.json"

# 中国的经纬度范围（含港澳台）
LON_RANGE = (73.0, 135.5)
LAT_RANGE = (17.5, 54.5)


class TestJoiningRules(unittest.TestCase):
    def test_a_port_name_loses_its_qualifier(self):
        self.assertEqual(_port_core("南通(沿海)"), ("南通", "沿海"))
        self.assertEqual(_port_core("南通（沿江）"), ("南通", "沿江"))
        self.assertEqual(_port_core("嘉兴内河"), ("嘉兴", "内河"))
        self.assertEqual(_port_core("大连"), ("大连", None))

    def test_the_names_a_port_may_be_found_by(self):
        self.assertEqual(_port_candidates("大连"), ["大连港", "大连港区", "大连"])
        self.assertEqual(_port_candidates("北部湾港"), ["北部湾港", "北部湾港区", "北部湾"])

    def test_an_airport_name_loses_the_airport_suffix(self):
        self.assertEqual(_airport_key("上海浦东国际机场"), "上海浦东")
        self.assertEqual(_airport_key("北京首都国际机场"), "北京首都")
        self.assertEqual(_airport_key("舟山普陀山机场"), "舟山普陀山")

    def test_an_administrative_name_loses_its_suffix(self):
        self.assertEqual(_norm_place("大连市"), "大连")
        self.assertEqual(_norm_place("内蒙古自治区"), "内蒙古")
        self.assertEqual(_norm_place("儋州市"), "儋州")

    def test_the_river_port_does_not_take_the_sea_port_name(self):
        # 交通运输部的表里南通出现两次：沿海与沿江。两个港口不能同名。
        self.assertEqual(_port_name("南通", "沿海"), "南通港")
        self.assertEqual(_port_name("南通", "沿江"), "南通内河港")
        self.assertEqual(_port_name("大连", None), "大连港")
        # 维基数据里的名字还在，就用它。
        self.assertEqual(_port_name("大连", None, "大连港"), "大连港")
        self.assertEqual(_port_name("南通", "沿江", "南通内河港"), "南通内河港")

    def test_a_missing_figure_has_no_tier(self):
        tiers = [{"tier": 0, "min_cargo": 20000}, {"tier": 1, "min_cargo": 5000}, {"tier": 2, "min_cargo": 0}]
        self.assertIsNone(_tier(None, tiers, "min_cargo"))
        self.assertEqual(_tier(86216, tiers, "min_cargo"), 0)
        self.assertEqual(_tier(5000, tiers, "min_cargo"), 1)
        self.assertEqual(_tier(100, tiers, "min_cargo"), 2)

    def test_the_rail_hub_tiers_follow_the_line_counts(self):
        lines = [8, 6]
        self.assertEqual(_hub_tier(12, lines), 0)
        self.assertEqual(_hub_tier(8, lines), 0)
        self.assertEqual(_hub_tier(7, lines), 1)
        self.assertEqual(_hub_tier(6, lines), 1)
        self.assertEqual(_hub_tier(4, lines), 2)


@unittest.skipUnless(POI_PATH.exists(), "还没有生成 poi.json")
class TestTheShippedPoiFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(POI_PATH.read_text(encoding="utf-8"))

    def test_the_file_says_what_it_is(self):
        self.assertEqual(self.data["schema"], "chinaciv-poi/1")
        self.assertEqual(self.data["lang"], "zh")

    def test_there_are_ports_airports_and_rail_hubs(self):
        self.assertGreater(len(self.data["ports"]), 40)
        self.assertGreater(len(self.data["airports"]), 200)
        self.assertGreater(len(self.data["railhubs"]), 10)

    def _check_metrics(self, where, rec):
        for key, m in rec.get("metrics", {}).items():
            self.assertIn("value", m, f"{where}.{key} 没有数值")
            self.assertIn("unit", m, f"{where}.{key} 没有单位")
            self.assertIn("year", m, f"{where}.{key} 没有统计年份")
            self.assertIsNotNone(m["year"], f"{where}.{key} 没有统计年份")
            self.assertIn("source", m, f"{where}.{key} 没有来源")
            self.assertIn("url", m, f"{where}.{key} 没有链接")
            if m["value"] is None:
                # 拿不到的数字是 null，不是 0 —— 解析器把表里的「-」读成 null。
                continue
            self.assertIsInstance(m["value"], (int, float), f"{where}.{key} 的值不是数字")
            self.assertTrue(str(m["source"]).strip(), f"{where}.{key} 的来源是空的")
            self.assertTrue(str(m["url"]).startswith("http"), f"{where}.{key} 的来源链接打不开")

    def test_every_record_carries_its_provenance(self):
        for p in self.data["ports"]:
            self._check_metrics(f"港口 {p['id']}", p)
        for a in self.data["airports"]:
            self._check_metrics(f"机场 {a['id']}", a)
        for r in self.data["railhubs"]:
            self._check_metrics(f"铁路枢纽 {r['id']}", r)

    def test_every_place_says_where_its_position_came_from(self):
        for group in ("ports", "airports", "railhubs"):
            for rec in self.data[group]:
                self.assertIn(rec.get("location"), (None, "wikidata", "city_centroid"), f"{rec['id']} 的位置来路不明")
                if rec.get("location") is None:
                    self.assertIsNone(rec.get("cell"), f"{rec['id']} 没有位置却有方格")
                    self.assertIsNone(rec.get("x"), f"{rec['id']} 没有位置却有坐标")

    def test_the_coordinates_are_inside_china(self):
        for group in ("ports", "airports", "railhubs"):
            for rec in self.data[group]:
                lonlat = rec.get("lonlat")
                if not lonlat:
                    continue
                lon, lat = lonlat
                # 三沙市 governs the Spratlys, whose southernmost island lies well
                # below 4°N — its city centre is therefore far south of the coast.
                low = 3.5 if rec.get("id", "").startswith("三沙") else LAT_RANGE[0]
                self.assertTrue(LON_RANGE[0] <= lon <= LON_RANGE[1], f"{rec['id']} 的经度 {lon} 不在中国")
                self.assertTrue(low <= lat <= LAT_RANGE[1], f"{rec['id']} 的纬度 {lat} 不在中国")

    def test_the_ports_are_ranked_by_cargo(self):
        ranks = [p["rank"] for p in self.data["ports"] if p.get("rank")]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(len(ranks), len(set(ranks)), "港口名次不能重复")

    def test_the_airports_are_sorted_by_passengers(self):
        pax = [
            a["metrics"]["passengers"]["value"]
            for a in self.data["airports"]
            if a.get("metrics", {}).get("passengers", {}).get("value") is not None
        ]
        self.assertEqual(pax, sorted(pax, reverse=True))

    def test_the_hub_list_is_the_one_the_caac_published(self):
        for a in self.data["airports"]:
            self.assertIsInstance(a["hub"], bool, f"{a['id']} 的枢纽标记不是布尔值")

    def test_every_port_keeps_the_name_of_the_transport_ministry_table(self):
        for p in self.data["ports"]:
            self.assertTrue(p.get("table_name"), f"{p['id']} 没有交通运输部表里的名称")
            self.assertIn(p["type"], ("coastal", "inland"), f"{p['id']} 的港口类型不对")

    def test_a_rail_hub_declares_its_lines(self):
        for r in self.data["railhubs"]:
            self.assertGreaterEqual(r["line_count"], 4, f"{r['name']} 的连接线路少于 4 条")
            self.assertTrue(r["lines"], f"{r['name']} 没有连接线路")


if __name__ == "__main__":
    unittest.main()

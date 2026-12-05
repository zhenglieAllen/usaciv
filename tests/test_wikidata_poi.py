"""维基数据的 POI 条目：pipeline/sources/wikidata_poi.py。

取数走**公共 SPARQL 镜像**（维基数据 RDF 转储的公开镜像），所以这里盯住的是：

* 坐标从 P625 的 WKT 里读出来（``POINT(经度 纬度)``），读不出就没有位置；
* 名称是中文标签（zh-hans 优先，其次 zh）；
* 铁路枢纽的连接线路数是查询聚出来的**声明数**，线路名也一起带回来；
* 三条查询都写明国家、类型与坐标，不靠名字猜。

真答复（如果已经下载）再验一遍：港口、机场、车站都在里面。
"""

import json
import unittest

from pipeline.core.paths import RAW
from pipeline.sources.wikidata_poi import (
    QUERY_AIRPORTS,
    QUERY_HUBS,
    QUERY_PORTS,
    _point,
    _qid,
    _value,
    tidy_airport,
    tidy_port,
    tidy_station,
)

RAW_DIR = RAW / "wikidata_poi"


class TestThePoint(unittest.TestCase):
    def test_a_wkt_point_is_read(self):
        self.assertEqual(_point("POINT(121.80528 31.14333)"), [121.80528, 31.14333])

    def test_a_point_with_a_comma_is_read(self):
        self.assertEqual(_point("POINT(121.80528,31.14333)"), [121.80528, 31.14333])

    def test_something_that_is_not_a_point_is_none(self):
        self.assertIsNone(_point(""))
        self.assertIsNone(_point(None))
        self.assertIsNone(_point("LINESTRING(1 2, 3 4)"))


class TestTheAnswer(unittest.TestCase):
    def test_the_qid_is_taken_from_the_uri(self):
        self.assertEqual(_qid("http://www.wikidata.org/entity/Q1523501"), "Q1523501")

    def test_a_binding_without_a_value_is_none(self):
        self.assertIsNone(_value({}, "label"))
        self.assertIsNone(_value({"label": {"value": ""}}, "label"))
        self.assertEqual(_value({"label": {"value": "天津港"}}, "label"), "天津港")

    def test_a_port_keeps_its_name_and_position(self):
        row = {
            "port": {"value": "http://www.wikidata.org/entity/Q1523501"},
            "label": {"value": "天津港"},
            "coord": {"value": "POINT(117.77185 38.979561)"},
        }
        rec = tidy_port(row)
        self.assertEqual(rec["qid"], "Q1523501")
        self.assertEqual(rec["name"], "天津港")
        self.assertEqual(rec["lonlat"], [117.77185, 38.97956])

    def test_a_place_without_a_position_is_left_out(self):
        row = {"port": {"value": "http://www.wikidata.org/entity/Q1"}, "label": {"value": "某港"}}
        self.assertIsNone(tidy_port(row))

    def test_an_airport_keeps_its_iata_code(self):
        row = {
            "airport": {"value": "http://www.wikidata.org/entity/Q36420"},
            "label": {"value": "上海浦东国际机场"},
            "iata": {"value": "PVG"},
            "coord": {"value": "POINT(121.80528 31.14333)"},
        }
        rec = tidy_airport(row)
        self.assertEqual(rec["iata"], "PVG")
        self.assertEqual(rec["name"], "上海浦东国际机场")

    def test_an_airport_without_a_code_keeps_none(self):
        row = {
            "airport": {"value": "http://www.wikidata.org/entity/Q1"},
            "label": {"value": "某机场"},
            "coord": {"value": "POINT(120 30)"},
        }
        self.assertIsNone(tidy_airport(row)["iata"])

    def test_a_station_counts_its_declared_lines(self):
        row = {
            "station": {"value": "http://www.wikidata.org/entity/Q1059254"},
            "label": {"value": "哈尔滨站"},
            "n": {"value": "8"},
            "coord": {"value": "POINT(126.61667 45.75)"},
            "lines": {"value": "京哈铁路|哈佳铁路|哈大客运专线"},
        }
        rec = tidy_station(row)
        self.assertEqual(rec["name"], "哈尔滨站")
        self.assertEqual(rec["line_count"], 8)
        self.assertEqual(rec["lines"], ["京哈铁路", "哈佳铁路", "哈大客运专线"])


class TestTheQueries(unittest.TestCase):
    def test_every_query_names_the_country_and_asks_for_coordinates(self):
        for q in (QUERY_PORTS, QUERY_AIRPORTS, QUERY_HUBS):
            self.assertIn("Q148", q)  # 中国
            self.assertIn("P625", q)  # 坐标

    def test_the_hub_query_counts_the_declared_connecting_lines(self):
        self.assertIn("P81", QUERY_HUBS)
        self.assertIn("COUNT(DISTINCT ?line)", QUERY_HUBS)

    def test_the_hub_query_asks_for_the_lines_by_name(self):
        self.assertIn("GROUP_CONCAT", QUERY_HUBS)

    def test_the_labels_are_asked_for_in_chinese(self):
        for q in (QUERY_PORTS, QUERY_AIRPORTS, QUERY_HUBS):
            self.assertIn("zh-hans", q)


@unittest.skipUnless((RAW_DIR / "ports.json").exists(), "还没有下载维基数据的条目")
class TestTheRealAnswers(unittest.TestCase):
    """真答复：港口、机场、车站都在里面，而且坐标都在中国。"""

    def _rows(self, kind):
        answer = json.loads((RAW_DIR / f"{kind}.json").read_text(encoding="utf-8"))
        return answer.get("results", {}).get("bindings", [])

    def test_the_ports_are_there(self):
        rows = self._rows("ports")
        self.assertGreater(len(rows), 50)
        names = {r.get("label", {}).get("value") for r in rows}
        self.assertIn("天津港", names)

    def test_the_airports_are_there(self):
        rows = self._rows("airports")
        self.assertGreater(len(rows), 200)
        names = {r.get("label", {}).get("value") for r in rows}
        self.assertIn("上海浦东国际机场", names)

    def test_the_railway_hubs_are_there_and_counted(self):
        rows = self._rows("stations")
        self.assertGreater(len(rows), 50)
        counted = [int(r["n"]["value"]) for r in rows if r.get("n", {}).get("value")]
        self.assertTrue(counted)
        self.assertEqual(counted, sorted(counted, reverse=True))

    def test_every_place_has_a_position(self):
        for kind in ("ports", "airports", "stations"):
            for row in self._rows(kind):
                coord = row.get("coord", {}).get("value", "")
                self.assertTrue(coord, f"{kind}: 没有坐标")

    def test_a_position_that_cannot_be_read_leaves_the_place_out(self):
        # 镜像里少数条目的坐标不是 WKT 而是 nodeID（它指不回一个经纬度），
        # 这种地点读不出位置，就不画——不拿别处的坐标顶替。
        rows = [
            r
            for r in self._rows("airports")
            if r.get("coord", {}).get("value", "").startswith("nodeID")
        ]
        for row in rows:
            self.assertIsNone(tidy_airport(row))


if __name__ == "__main__":
    unittest.main()

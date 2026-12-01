"""WorldPop 格点人口数据源与「方格人口」图层的测试。

人口图层以前是**省级统计值铺到该省所有方格**——图层反映的是省与省之间的差异，
不是格级的真实分布。现在人口图层读的是 WorldPop 的格点人口（1 km 栅格聚合到
0.05° 网格，再分到方格），所以这里检查三件事：

  * 聚合规则本身是对的：格点按最近节点归属、nodata 计 0 人、行序是南边在前；
  * 数据源登记得规矩：许可、地址、年份都在，网格与高程网格对齐；
  * **最要紧的一条**：图上格子的合计必须和统计公报的省合计对得上
    （差 5% 以内），否则这张图就是在骗人。
"""

import json
import unittest
from array import array
from pathlib import Path

from pipeline.core import config
from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.core.tiff import GeoTransform, Raster
from pipeline.sources import SOURCES
from pipeline.sources.worldpop import (
    FILE,
    GRID_STEP,
    URL,
    aggregate,
    column_runs,
    grid_shape,
    node_of,
)


def make_raster(width, height, values, lon0=-0.5, lat0=1.5, step=1.0, nodata=-99999.0):
    """A tiny stand-in for the real raster: the pixel centres land exactly on
    the grid nodes, so the expected sums are obvious by hand."""
    return Raster(
        width=width,
        height=height,
        transform=GeoTransform(lon0=lon0, lat0=lat0, lon_step=step, lat_step=-step),
        values=array("f", values),
        nodata=nodata,
    )


class SourceRegistryTest(unittest.TestCase):
    def test_the_source_is_registered(self):
        ids = {s.id for s in SOURCES}
        self.assertIn("worldpop", ids)

    def test_the_source_says_where_the_data_comes_from(self):
        info = next(s.info for s in SOURCES if s.id == "worldpop")
        self.assertTrue(info.homepage.startswith("https://"))
        self.assertIn("CC BY", info.license)
        self.assertIn("2022", info.title)
        self.assertTrue(info.description)

    def test_the_download_url_is_the_published_file(self):
        self.assertTrue(URL.startswith("https://data.worldpop.org/"))
        self.assertTrue(URL.endswith(".tif"))
        self.assertEqual(FILE, URL.rsplit("/", 1)[-1])


class GridTest(unittest.TestCase):
    def test_the_grid_is_the_elevation_grid(self):
        # The population grid must sit on the same nodes as the elevation grid,
        # so the two can be compared hex by hex.
        from pipeline.sources.elevation import GRID_STEP as ELEV_STEP

        cols, rows = grid_shape(config.ELEV_WINDOW)
        self.assertEqual((cols, rows), (1241, 721))
        self.assertEqual(GRID_STEP, ELEV_STEP)

    def test_node_of_picks_the_nearest_node(self):
        self.assertEqual(node_of(0.0, 0.0, 1.0), 0)
        self.assertEqual(node_of(0.4, 0.0, 1.0), 0)
        self.assertEqual(node_of(0.6, 0.0, 1.0), 1)
        self.assertEqual(node_of(-0.2, 0.0, 1.0), 0)
        self.assertEqual(node_of(10.0, 0.0, 5.0), 2)

    def test_column_runs_group_the_columns(self):
        raster = make_raster(4, 1, [0, 0, 0, 0])
        runs = column_runs(raster, 0.0, 1.0)
        self.assertEqual(runs, [(0, 0, 1), (1, 1, 2), (2, 2, 3), (3, 3, 4)])

    def test_column_runs_merge_the_columns_of_one_node(self):
        # A 1° raster on a 2° grid: two pixels to the same node.
        raster = make_raster(4, 1, [0, 0, 0, 0], lon0=-0.5)
        runs = column_runs(raster, 0.0, 2.0)
        self.assertEqual(runs, [(0, 0, 1), (1, 1, 3), (2, 3, 4)])


class AggregateTest(unittest.TestCase):
    def test_sums_the_cells_of_a_node(self):
        # Two rows of four cells; the pixels sit exactly on the grid nodes.
        # Row 0 of the raster is the north row (lat 1), the grid's row 0 is the
        # south row (lat 0) — the same convention the elevation grid uses.
        raster = make_raster(4, 2, [10, 20, -99999.0, 40, 1, 2, 3, 4])
        values = aggregate(raster, 0.0, 0.0, 1.0, 4, 2)
        self.assertEqual(values, [1.0, 2.0, 3.0, 4.0, 10.0, 20.0, 0.0, 40.0])

    def test_nodata_counts_as_zero(self):
        raster = make_raster(2, 1, [-99999.0, -99999.0])
        values = aggregate(raster, 0.0, 0.0, 1.0, 2, 1)
        self.assertEqual(values, [0.0, 0.0])

    def test_cells_outside_the_grid_are_dropped(self):
        raster = make_raster(2, 1, [5.0, 7.0], lon0=10.0)  # far east of the grid
        values = aggregate(raster, 0.0, 0.0, 1.0, 2, 1)
        self.assertEqual(values, [0.0, 0.0])

    def test_rows_outside_the_grid_are_dropped(self):
        raster = make_raster(2, 1, [5.0, 7.0], lat0=10.0)  # far north of the grid
        values = aggregate(raster, 0.0, 0.0, 1.0, 2, 1)
        self.assertEqual(values, [0.0, 0.0])


class InterimTest(unittest.TestCase):
    """中间文件（本地缓存，没跑过 process 就跳过）。"""

    PATH = Path("data/interim/worldpop.json")

    @classmethod
    def setUpClass(cls):
        if not cls.PATH.exists():
            raise unittest.SkipTest("还没有生成 data/interim/worldpop.json")
        cls.doc = json.loads(cls.PATH.read_text(encoding="utf-8"))["data"]

    def test_the_grid_has_the_expected_shape(self):
        self.assertEqual((self.doc["cols"], self.doc["rows"]), (1241, 721))
        self.assertEqual(self.doc["step"], GRID_STEP)
        self.assertEqual(len(self.doc["values"]), 1241 * 721)

    def test_the_total_is_the_population_of_china(self):
        # WorldPop 的国别总量约 14.1 亿（联合国 2022 年估计），栅格总和应在其附近。
        self.assertGreater(self.doc["total"], 1.35e9)
        self.assertLess(self.doc["total"], 1.50e9)

    def test_no_node_holds_a_negative_population(self):
        self.assertTrue(all(v >= 0 for v in self.doc["values"]))


class ThePopulationLensTest(unittest.TestCase):
    """构建产物 web/data/lenses.json 里的「人口」图层（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        cls.lenses_path = WEB_DATA / "lenses.json"
        cls.world_path = WEB_DATA / "world.json"
        if not (cls.lenses_path.exists() and cls.world_path.exists()):
            raise unittest.SkipTest("还没有构建 web/data/lenses.json")
        cls.doc = json.loads(cls.lenses_path.read_text(encoding="utf-8"))
        cls.world = json.loads(cls.world_path.read_text(encoding="utf-8"))
        cls.lens = next(l for l in cls.doc["lenses"] if l["id"] == "population")
        cls.owner = cls.world["owner"]

    def chinese_cells(self):
        return [i for i, o in enumerate(self.owner) if o >= 0]

    def test_the_lens_reads_the_grid_not_the_province_figure(self):
        self.assertEqual(self.lens["source"], "worldpop")

    def test_the_unit_is_the_canonical_one(self):
        self.assertEqual(self.lens["unit"], "万人")

    def test_cells_outside_china_have_no_value(self):
        for i, o in enumerate(self.owner):
            if o < 0:
                self.assertIsNone(self.lens["values"][i], f"方格 {i} 在中国境外，却有数值")

    def test_the_values_are_not_a_province_figure_spread_out(self):
        # 省级口径下，同一省内所有方格的数值完全相同；格级人口必须不是这样。
        distinct = {v for v in self.lens["values"] if v is not None}
        self.assertGreater(len(distinct), 1000, "人口图层看起来还是省级数值铺开")

    def test_the_log_domain_is_positive(self):
        self.assertEqual(self.lens["scale"], "log")
        self.assertGreater(self.lens["domain"][0], 0)

    def test_the_total_on_the_map_matches_the_published_provincial_totals(self):
        """最要紧的一条：图上格子的合计要和统计公报的省合计对得上。"""
        official = 0.0
        for row in json.loads((CONFIG / "provinces.json").read_text(encoding="utf-8")).values():
            rec = row.get("population")
            if not rec or rec.get("value") is None:
                continue
            official += rec["value"] * (10000 if rec.get("unit") == "人" else 1)
        on_map = sum(self.lens["values"][i] for i in self.chinese_cells() if self.lens["values"][i])
        self.assertGreater(on_map, 0)
        self.assertLess(
            abs(on_map - official) / official,
            0.05,
            f"图上合计 {on_map:,.0f} 万人与公报合计 {official:,.0f} 万人差得太多",
        )

    def test_the_densest_hex_is_a_megacity(self):
        values = [v for v in self.lens["values"] if v is not None]
        self.assertGreater(max(values), 500, "最大的方格人口应有几百万人")
        self.assertEqual(min(values), 0, "沙漠方格应该是 0 人，而不是 null")


if __name__ == "__main__":
    unittest.main()

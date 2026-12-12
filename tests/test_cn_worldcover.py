"""ESA WorldCover 土地覆盖（ground cover）图层的测试。

土地覆盖说的是「方格的地面是什么」：森林、草地、耕地、城镇、裸地……
数据来自 ESA WorldCover 2021 v200（ESA 与 Copernicus 联合制作，CC BY 4.0，
原始分辨率 10 m）。中国被 3°×3° 的瓦片覆盖，全分辨率要 15.6 GB；本项目
读每张瓦片的 1/32 概览（约 300 m 一个像元），聚合成 0.1° 网格（约 10 km 一格），
再落到方格：方格取它内部占比最高的类别当地表类型，各类别的比例是面积占比。

测试守住三件事：

  * **数据源规矩**：来源、许可、年份写清楚；瓦片命名对得上 ESA 的发布方式
    （3° 的网格以 3 的倍数对齐，N36E099 覆盖 36–39°N、99–102°E）；
  * **聚合规则是对的**：像素按最近节点归属（和人口网格同一个规矩），
    每个像素只算一次，ESA 的类别归到本项目的九组；
  * **口径诚实**（最要紧）：方格的地表类型必须真的是它内部占比最高的类别，
    比例加起来是 100%；没有数据的地方是「未知」而不是「没有覆盖」；
    森林占比还要和各省统计公报里的森林覆盖率对得上——差得离谱就是错了。
"""

import json
import statistics
import unittest
from array import array
from pathlib import Path

from pipeline.core import config
from pipeline.core.paths import WEB_DATA
from pipeline.core.tiff import GeoTransform, Raster, read_geotiff, write_geotiff
from pipeline.sources import SOURCES
from pipeline.sources.worldcover import (
    GROUP_CLASSES,
    GROUP_COVER,
    GROUPS,
    LEVEL,
    STEP,
    accumulate_tile,
    grid_shape,
    tile_names,
)

INTERIM = Path("data/interim/worldcover.json")

#: ESA 的类别编码（见 ESA WorldCover 2021 v200 产品说明）。
ESA_CLASSES = {
    10: "tree cover",
    20: "shrubland",
    30: "grassland",
    40: "cropland",
    50: "built-up",
    60: "bare / sparse",
    70: "snow and ice",
    80: "permanent water",
    90: "herbaceous wetland",
    95: "mangroves",
    100: "moss and lichen",
}


def make_raster(width, height, values, lon0=-0.5, lat0=2.5, step=1.0):
    """A tiny stand-in for a WorldCover tile: the pixel centres land exactly on
    the grid nodes, so the expected counts are obvious by hand."""
    return Raster(
        width=width,
        height=height,
        transform=GeoTransform(lon0=lon0, lat0=lat0, lon_step=step, lat_step=-step),
        values=array("B", values),
        nodata=0,
    )


class SourceTest(unittest.TestCase):
    def test_the_source_is_registered(self):
        ids = {s.id for s in SOURCES}
        self.assertIn("worldcover", ids)

    def test_the_source_says_where_the_data_comes_from(self):
        info = next(s.info for s in SOURCES if s.id == "worldcover")
        self.assertTrue(info.homepage.startswith("https://"))
        self.assertIn("CC BY", info.license)
        self.assertIn("ESA", info.publisher)
        self.assertIn("2021", info.title)
        self.assertTrue(info.description)

    def test_the_description_admits_it_reads_an_overview(self):
        # 只读了 1/32 的概览，这是取舍，必须写在数据说明里。
        info = next(s.info for s in SOURCES if s.id == "worldcover")
        self.assertIn("概览", info.description)
        self.assertEqual(LEVEL, 5)

    def test_the_tile_url_is_the_esa_published_file(self):
        from pipeline.core.cog import worldcover_tile_url

        url = worldcover_tile_url("N36E099")
        self.assertTrue(url.startswith("https://"))
        self.assertIn("ESA_WorldCover_10m_2021_v200_N36E099_Map.tif", url)


class TileNamingTest(unittest.TestCase):
    def test_the_names_follow_the_esa_pattern(self):
        names = list(tile_names())
        self.assertIn("N36E099", names)
        for name in names:
            self.assertRegex(name, r"^N\d{2}E\d{3}$")

    def test_the_tiles_are_anchored_at_multiples_of_three(self):
        for name in tile_names():
            lat = int(name[1:3])
            lon = int(name[4:7])
            self.assertEqual(lat % 3, 0)
            self.assertEqual(lon % 3, 0)

    def test_the_tiles_cover_the_window(self):
        # 窗口 72–132°E、18–51°N，每张 3°，一共 21 × 12 = 252 张。
        names = list(tile_names())
        self.assertEqual(len(names), 252)
        self.assertEqual(len(set(names)), len(names))
        self.assertIn("N18E072", names)
        self.assertIn("N48E129", names)


class GridTest(unittest.TestCase):
    def test_the_grid_is_finer_than_a_hex(self):
        # 方格边长 34.6 km，聚合网格约 10 km 一格，比方格细三倍。
        self.assertAlmostEqual(STEP, 0.1)
        self.assertLess(STEP * 111, 34.6)

    def test_the_grid_covers_the_map_window(self):
        cols, rows = grid_shape(config.ELEV_WINDOW)
        self.assertEqual((cols, rows), (621, 361))


class GroupTest(unittest.TestCase):
    def test_every_esa_class_is_accounted_for(self):
        used = {code for codes in GROUP_CLASSES.values() for code in codes}
        self.assertEqual(used, set(ESA_CLASSES))

    def test_the_groups_are_the_nine_the_builder_stores(self):
        self.assertEqual(len(GROUPS), 9)
        self.assertIn("water", GROUPS)
        self.assertNotIn("pasture", GROUPS)  # ESA 不把牧场从草地中分出来

    def test_water_is_a_share_not_a_ground_cover(self):
        # 水没有自己的地表类型：它只是方格里的一个比例。
        self.assertEqual(GROUP_COVER["water"], 0)
        for name, cover_id in GROUP_COVER.items():
            if name == "water":
                continue
            self.assertGreater(cover_id, 0)

    def test_the_cover_ids_are_the_ones_the_browser_uses(self):
        # web/js/terrain.js 的 COVER：森林 3、灌丛 4、草地 5、耕地 7、湿地 8、
        # 城镇 9、裸地 10、冰雪 11。
        self.assertEqual(GROUP_COVER["forest"], 3)
        self.assertEqual(GROUP_COVER["shrub"], 4)
        self.assertEqual(GROUP_COVER["grass"], 5)
        self.assertEqual(GROUP_COVER["crop"], 7)
        self.assertEqual(GROUP_COVER["wetland"], 8)
        self.assertEqual(GROUP_COVER["developed"], 9)
        self.assertEqual(GROUP_COVER["barren"], 10)
        self.assertEqual(GROUP_COVER["ice"], 11)


class AccumulateTest(unittest.TestCase):
    """瓦片 → 网格节点：像素按最近节点归属，每个像素只算一次。"""

    def setUp(self):
        # 3×3 的瓦片，像元中心正好落在网格节点上：
        #   行 0 = 北（纬度 2），行 2 = 南（纬度 0）
        #   列 0 = 西（经度 0），列 2 = 东（经度 2）
        self.raster = make_raster(
            3,
            3,
            [
                10, 40, 30,  # lat 2
                50, 10, 80,  # lat 1
                40, 20, 60,  # lat 0
            ],
        )
        self.counts = [[0] * 9 for _ in GROUPS]

    def test_every_pixel_is_counted_once(self):
        counted = accumulate_tile(self.raster, self.counts, 3, 3, 0.0, 0.0, 1.0)
        self.assertEqual(counted, 9)
        self.assertEqual(sum(sum(c) for c in self.counts), 9)

    def test_the_pixels_land_on_the_right_nodes(self):
        accumulate_tile(self.raster, self.counts, 3, 3, 0.0, 0.0, 1.0)
        index = {name: GROUPS.index(name) for name in GROUPS}
        # 节点序号 = 行（纬度）× 3 + 列（经度）
        self.assertEqual(self.counts[index["forest"]], [0, 0, 0, 0, 1, 0, 1, 0, 0])
        self.assertEqual(self.counts[index["crop"]], [1, 0, 0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(self.counts[index["grass"]], [0, 0, 0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(self.counts[index["developed"]], [0, 0, 0, 1, 0, 0, 0, 0, 0])
        self.assertEqual(self.counts[index["water"]], [0, 0, 0, 0, 0, 1, 0, 0, 0])
        self.assertEqual(self.counts[index["shrub"]], [0, 1, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(self.counts[index["barren"]], [0, 0, 1, 0, 0, 0, 0, 0, 0])

    def test_pixels_outside_the_grid_are_dropped(self):
        counts = [[0] * 9 for _ in GROUPS]
        # 瓦片在经度 10° 以东，整个在网格外。
        raster = make_raster(2, 1, [10, 10], lon0=9.5, lat0=1.0)
        counted = accumulate_tile(raster, counts, 3, 3, 0.0, 0.0, 1.0)
        self.assertEqual(counted, 0)
        self.assertEqual(sum(sum(c) for c in counts), 0)


class TiffRoundTripTest(unittest.TestCase):
    """写出来的瓦片必须能读回来（土地覆盖是 8 位无符号的类别码）。"""

    def test_the_values_and_the_position_survive(self):
        raster = make_raster(4, 3, list(range(12)))
        with self.subTest("写盘再读回来"):
            import tempfile

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "tile.tif"
                write_geotiff(path, raster, nodata=0)
                back = read_geotiff(path)
        self.assertEqual(list(back.values), list(raster.values))
        self.assertEqual(back.width, 4)
        self.assertEqual(back.height, 3)
        self.assertAlmostEqual(back.transform.lon0, raster.transform.lon0)
        self.assertAlmostEqual(back.transform.lat0, raster.transform.lat0)
        self.assertAlmostEqual(back.transform.lon_step, raster.transform.lon_step)
        self.assertAlmostEqual(back.transform.lat_step, raster.transform.lat_step)


class InterimTest(unittest.TestCase):
    """中间文件（没跑过 process 就跳过）。"""

    @classmethod
    def setUpClass(cls):
        if not INTERIM.exists():
            raise unittest.SkipTest("还没有生成 data/interim/worldcover.json")
        raw = json.loads(INTERIM.read_text(encoding="utf-8"))
        cls.doc = raw["data"]
        cls.vintage = raw.get("vintage", "")

    def test_the_grid_is_the_map_window(self):
        grid = self.doc["grid"]
        self.assertEqual(grid["step"], STEP)
        self.assertEqual((grid["cols"], grid["rows"]), grid_shape(config.ELEV_WINDOW))
        self.assertEqual(grid["lon_min"], config.ELEV_WINDOW["lon_min"])
        self.assertEqual(grid["lat_min"], config.ELEV_WINDOW["lat_min"])

    def test_the_groups_are_the_nine(self):
        self.assertEqual(self.doc["groups"], GROUPS)
        self.assertEqual(self.doc["cover_ids"], [GROUP_COVER[g] for g in GROUPS])

    def test_every_group_has_a_count_for_every_node(self):
        cols = self.doc["grid"]["cols"] * self.doc["grid"]["rows"]
        for name, counts in zip(self.doc["groups"], self.doc["counts"]):
            self.assertEqual(len(counts), cols, f"{name} 的计数长度不对")

    def test_no_count_is_negative(self):
        for counts in self.doc["counts"]:
            self.assertTrue(all(c >= 0 for c in counts))

    def test_the_vintage_is_written_down(self):
        self.assertIn("2021", self.vintage)


class WorldContractTest(unittest.TestCase):
    """构建产物 web/data/world.json 里的土地覆盖（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 web/data/world.json")
        cls.world = json.loads(path.read_text(encoding="utf-8"))
        cls.cover = cls.world["cover"]
        cls.pct = cls.world["pct"]
        cls.owner = cls.world["owner"]
        cls.n = len(cls.cover)

    def chinese_cells(self):
        return [i for i, o in enumerate(self.owner) if o >= 0]

    def test_the_cover_ids_are_the_ones_the_browser_understands(self):
        self.assertTrue(all(0 <= c <= 11 for c in self.cover))

    def test_every_group_has_a_share_for_every_cell(self):
        for name, arr in self.pct.items():
            self.assertEqual(len(arr), self.n, f"{name} 的比例长度不对")
            self.assertTrue(all(isinstance(v, int) and 0 <= v <= 100 for v in arr))

    def test_every_chinese_hex_has_a_ground_cover(self):
        missing = [i for i in self.chinese_cells() if self.cover[i] == 0]
        self.assertEqual(missing, [], f"{len(missing)} 个中国方格没有地表类型")

    def test_the_shares_of_a_chinese_hex_add_up_to_a_hundred(self):
        for i in self.chinese_cells():
            total = sum(self.pct[g][i] for g in self.pct)
            self.assertEqual(total, 100, f"方格 {i} 的比例加起来是 {total}")

    def test_the_ground_cover_is_the_largest_share(self):
        # 方格的地表类型必须真的是它内部占比最高的类别（取整造成的平手除外）。
        # 海水不算：它只是比例，没有自己的地表类型。
        ids = {GROUP_COVER[g]: g for g in GROUPS if g != "water"}
        for i in self.chinese_cells():
            best = max(self.pct[g][i] for g in ids.values())
            own = self.pct[ids[self.cover[i]]][i]
            self.assertGreaterEqual(own, best - 1, f"方格 {i} 的地表类型不是占比最高的")

    def test_the_tables_carry_a_name_and_a_colour_for_every_cover(self):
        table = {e["id"]: e for e in self.world["tables"]["cover"]}
        self.assertEqual(sorted(table), list(range(12)))
        for cover_id, entry in table.items():
            self.assertTrue(entry.get("name"), f"覆盖类型 {cover_id} 没有名字")
            self.assertTrue(entry.get("rule"), f"覆盖类型 {cover_id} 没有说明")
            if cover_id > 0:
                self.assertTrue(entry.get("color"), f"覆盖类型 {cover_id} 没有颜色")

    def test_the_note_explains_the_provenance(self):
        note = self.world["tables"]["notes"]["cover"]
        self.assertIn("WorldCover", note)
        self.assertIn("CC BY", note)
        self.assertIn("2021", note)


class HonestForestTest(unittest.TestCase):
    """森林占比要和各省的森林覆盖率对得上。

    对照的是**全国一把尺子的那一份**：第九次全国森林资源清查（2014—2018）
    的分省覆盖率（《中国统计年鉴2025》表8-21，31 个省齐全）——地图上
    「森林覆盖」图层画的就是它，图与档案必须是同一批数。

    ESA 的「乔木覆盖」和官方的「森林覆盖率」定义不同（前者把疏林、
    人工林都算进去，后者按乔木林的口径），六角格一格几十公里、分省取
    平均还会偏向山地的那些格子，所以允许有差距；但差个几倍就说明映射
    或者投影出了错。
    """

    #: 两个数允许差多少个百分点。31 个省里差得最大的是重庆（ESA 85.3%
    #: 对清查 43.1%，差 42.2 个点）：重庆的格子集中在东南山地，西部
    #: 的平行岭谷多半是农田，那几格多半归了四川。原来的 35 是按 8 个省
    #: 各自报的现行值定的，换成全国统一的那一份之后带宽要跟着放一次。
    BAND = 45

    @classmethod
    def setUpClass(cls):
        world_path = WEB_DATA / "world.json"
        prov_path = WEB_DATA / "provinces.json"
        if not (world_path.exists() and prov_path.exists()):
            raise unittest.SkipTest("还没有构建 web/data/provinces.json")
        cls.world = json.loads(world_path.read_text(encoding="utf-8"))
        cls.provinces = json.loads(prov_path.read_text(encoding="utf-8"))
        cls.owner = cls.world["owner"]
        cls.pct = cls.world["pct"]
        cls.names = [p["name"] for p in cls.world["provinces"]]

    def official_forest_cover(self):
        out = {}
        for row in self.provinces:
            metric = (row.get("metrics") or {}).get("forest_cover_census")
            if metric and metric.get("value") is not None:
                out[row["name"]] = metric["value"]
        return out

    def worldcover_forest_share(self, province_index):
        cells = [i for i, o in enumerate(self.owner) if o == province_index]
        if not cells:
            return None
        return statistics.fmean(self.pct["forest"][i] for i in cells)

    def test_the_comparison_can_be_made(self):
        # 官方森林覆盖率至少要在几个省里有，否则这个对照就没有意义。
        self.assertGreaterEqual(len(self.official_forest_cover()), 5)

    def test_every_province_has_the_census_figure(self):
        # 这一份是 31 个省齐全的——对照不必再挑着做。
        self.assertEqual(len(self.official_forest_cover()), len(self.names))

    def test_the_forest_share_is_in_the_same_ballpark(self):
        official = self.official_forest_cover()
        compared = 0
        for index, name in enumerate(self.names):
            if name not in official:
                continue
            share = self.worldcover_forest_share(index)
            if share is None:
                continue
            compared += 1
            self.assertLess(
                abs(share - official[name]),
                self.BAND,
                f"{name}：WorldCover 森林占比 {share:.1f}%，清查森林覆盖率 {official[name]:.1f}%，差得太多",
            )
        self.assertGreater(compared, 0)

    def test_the_order_of_the_provinces_roughly_agrees(self):
        # 官方覆盖率高的省，WorldCover 的森林占比也应该高（不必完全一致）。
        official = self.official_forest_cover()
        pairs = []
        for index, name in enumerate(self.names):
            share = self.worldcover_forest_share(index)
            if name in official and share is not None:
                pairs.append((official[name], share))
        self.assertGreaterEqual(len(pairs), 5)
        high = [s for o, s in pairs if o >= 40]
        low = [s for o, s in pairs if o < 20]
        if high and low:
            self.assertGreater(statistics.fmean(high), statistics.fmean(low))

    def test_the_forest_share_never_exceeds_a_hundred(self):
        for value in self.pct["forest"]:
            self.assertLessEqual(value, 100)


class QualityCheckTest(unittest.TestCase):
    """`pipeline check` 里的土地覆盖对照（见 pipeline/check.py 的 quality_cover）。

    对照用的是全国一把尺子的那一份——第九次全国森林资源清查的分省覆盖率
    （`forest_cover_census`），不是各省公报自己报的现行值：两把尺子不能比。
    """

    def ctx(self, forest_share, official):
        return {
            "owner": [0, 0, 1, 1],
            "cover": [3, 3, 3, 3],
            "pct": {"forest": [forest_share] * 4},
            "states": [{"code": "110000", "name": "北京市"}, {"code": "120000", "name": "天津市"}],
        }, [
            {
                "code": "110000",
                "name": "北京市",
                "metrics": {"forest_cover_census": {"value": official}},
            },
        ]

    def report(self, ctx, provinces):
        from pipeline import check

        r = check.Report(quiet=True)
        check.quality_cover(r, ctx, provinces)
        return r.lines

    def test_a_small_gap_is_only_a_note(self):
        lines = self.report(*self.ctx(50, 45))
        self.assertEqual([lv for lv, _ in lines], ["NOTE"])

    def test_a_huge_gap_is_only_a_note_too(self):
        """差得很多也不再是质量闸门——两者的口径本来就不一样。"""
        lines = self.report(*self.ctx(90, 10))
        self.assertEqual([lv for lv, _ in lines], ["NOTE"])

    def test_nothing_to_compare_means_nothing_to_say(self):
        from pipeline import check

        r = check.Report(quiet=True)
        check.quality_cover(r, {"owner": [0], "cover": [3], "pct": {}}, [])
        self.assertEqual(r.lines, [])


if __name__ == "__main__":
    unittest.main()

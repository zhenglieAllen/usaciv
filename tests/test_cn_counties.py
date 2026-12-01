"""县级行政区（county level）的测试。

县级这一层是新加的：方格（边长约 34.6 km）记在它中心所在的县，
所以测试要守住三件事：

  * **数据源规矩**：县级边界来自 DataV，许可与年份写清楚；直辖市的区与
    省直辖县级（儋州、五指山…）也必须在里面——它们不在任何地级文件里，
    边界就在省文件里，容易漏；
  * **归属自洽**：一个方格的县必须属于它自己的地级市；
    境外方格没有县；没有方格的县不许带人口（0 是谎话）；
  * **口径诚实**：各县的「方格人口」加起来必须等于图上中国方格的人口合计，
    一分不多一分不少。
"""

import json
import unittest

from pipeline.core.paths import INTERIM, WEB_DATA
from pipeline.sources import SOURCES
from pipeline.sources.china_admin import MUNICIPALITIES, level_of, virtual_prefecture_code

COUNTY_INTERIM = INTERIM / "china_admin_county.json"


class SourceTest(unittest.TestCase):
    def test_the_source_is_registered(self):
        ids = {s.id for s in SOURCES}
        self.assertIn("china_admin_county", ids)

    def test_the_source_says_where_the_data_comes_from(self):
        info = next(s.info for s in SOURCES if s.id == "china_admin_county")
        self.assertTrue(info.homepage.startswith("https://"))
        self.assertIn("DataV", info.license)
        self.assertTrue(info.description)

    def test_the_virtual_prefecture_code(self):
        # 直辖市的区挂在「市辖区」下（110100），省直辖县级挂在「省直辖县级行政区划」下。
        self.assertEqual(virtual_prefecture_code("110000"), "110100")
        self.assertEqual(virtual_prefecture_code("310000"), "310100")
        self.assertEqual(virtual_prefecture_code("500000"), "500100")
        self.assertEqual(virtual_prefecture_code("410000"), "419000")
        self.assertEqual(virtual_prefecture_code("460000"), "469000")

    def test_the_virtual_prefecture_code_only_differs_for_municipalities(self):
        for code in ("130000", "410000", "460000", "510000", "650000"):
            self.assertTrue(virtual_prefecture_code(code).endswith("9000"))
            self.assertNotIn(code, MUNICIPALITIES)


class InterimTest(unittest.TestCase):
    """中间文件（没跑过 process 就跳过）。"""

    @classmethod
    def setUpClass(cls):
        if not COUNTY_INTERIM.exists():
            raise unittest.SkipTest("还没有生成 data/interim/china_admin_county.json")
        cls.regions = json.loads(COUNTY_INTERIM.read_text(encoding="utf-8"))["data"]["regions"]

    def counties_under(self, parent: str) -> list[str]:
        return [r["name"] for r in self.regions if r["parent"] == parent]

    def test_there_are_about_two_thousand_counties(self):
        # 民政部口径的县级行政区约 2,800 个（含直辖市的区）。
        self.assertGreater(len(self.regions), 2500)
        self.assertLess(len(self.regions), 3200)

    def test_every_county_is_at_the_county_level(self):
        for r in self.regions:
            self.assertEqual(level_of(r["code"]), "county", r["code"])
            self.assertEqual(r["level"], "county")

    def test_the_municipalities_districts_are_there(self):
        # 直辖市的区不在任何地级文件里，边界在省文件里——最容易漏掉的一批。
        for prov, n in (("110000", 16), ("310000", 16), ("120000", 16), ("500000", 38)):
            names = self.counties_under(virtual_prefecture_code(prov))
            self.assertGreaterEqual(len(names), n, f"{prov} 的区只有 {len(names)} 个")

    def test_the_province_direct_counties_are_there(self):
        # 海南省直辖县级行政区划（儋州市是地级市，五指山等是县级）。
        self.assertIn("五指山市", self.counties_under("469000"))
        self.assertIn("琼中黎族苗族自治县", self.counties_under("469000"))

    def test_a_county_without_a_boundary_is_an_offshore_district(self):
        # 三沙市的南沙区（460302）整个在 17.5°N 以南——这张图只画大陆，
        # 所以它没有边界。这样的县只能有边界的空岛（西沙区），不能被编出来。
        empty = [r for r in self.regions if not r["rings"]]
        self.assertLessEqual(len(empty), 2)
        for r in empty:
            self.assertTrue(r["code"].startswith("4603"), f"{r['name']} 没有边界，却不是离岛县")

    def test_a_county_with_a_boundary_is_not_empty(self):
        for r in self.regions:
            if r["rings"]:
                self.assertTrue(r["center"] or r["centroid"], f"{r['name']} 没有中心点")


class WorldTest(unittest.TestCase):
    """构建产物 web/data/world.json 里的县级层（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 web/data/world.json")
        cls.w = json.loads(path.read_text(encoding="utf-8"))
        cls.counties = cls.w.get("counties") or []
        if not cls.counties:
            raise unittest.SkipTest("world.json 里还没有县级层")
        cls.cty = cls.w["county"]
        cls.owner = cls.w["owner"]
        cls.pref = cls.w["prefecture"]
        cls.prov_codes = {p["fips"] for p in cls.w["states"]}
        cls.pref_codes = {p["code"] for p in cls.w["prefectures"]}

    def chinese_cells(self):
        return [i for i, o in enumerate(self.owner) if o >= 0]

    def test_every_county_belongs_to_a_known_province_and_prefecture(self):
        for c in self.counties:
            self.assertIn(c["province"], self.prov_codes, c["name"])
            self.assertIn(c["parent"], self.pref_codes, c["name"])

    def test_the_county_array_covers_every_hex(self):
        self.assertEqual(len(self.cty), len(self.owner))
        for v in self.cty:
            self.assertGreaterEqual(v, -1)
            self.assertLess(v, len(self.counties))

    def test_cells_outside_china_have_no_county(self):
        for i, o in enumerate(self.owner):
            if o < 0:
                self.assertEqual(self.cty[i], -1, f"方格 {i} 在中国境外，却有县")

    def test_a_county_without_a_hex_has_no_population(self):
        # 0 会读成「这个县没有人」——那是谎话；没有方格就是没有数字。
        for c in self.counties:
            if not c["cells"]:
                self.assertIsNone(c["pop"], f"{c['name']} 没有方格，却带着人口 {c['pop']}")

    def test_a_county_with_a_hex_has_a_population(self):
        for c in self.counties:
            if c["cells"]:
                self.assertIsNotNone(c["pop"], f"{c['name']} 有方格，却没有人口")
                self.assertGreaterEqual(c["pop"], 0)

    def test_the_county_populations_add_up_to_the_map(self):
        lens = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        population = next(l for l in lens["lenses"] if l["id"] == "population")
        # 每个方格只属于一个县，所以「有县的方格」的人口合计必须等于各县的合计。
        on_map = sum(population["values"][i] for i in self.chinese_cells() if self.cty[i] >= 0)
        by_county = sum(c["pop"] or 0 for c in self.counties)
        self.assertAlmostEqual(on_map, by_county, delta=0.5, msg=f"{on_map} vs {by_county}")

    def test_the_hexes_without_a_county_belong_to_prefectures_without_counties(self):
        # 东莞市、中山市、儋州市、嘉峪关市本来就没有下辖县，方格当然落不到县上。
        cn = self.chinese_cells()
        orphans = [i for i in cn if self.cty[i] < 0]
        self.assertLessEqual(len(orphans), 20)
        for i in orphans:
            p = self.pref[i]
            self.assertGreaterEqual(p, 0, f"方格 {i} 在中国境内却没有地级市")
            name = self.w["prefectures"][p]["name"]
            self.assertIn(name, ("东莞市", "中山市", "儋州市", "嘉峪关市"), f"{name} 应该有下辖县")

    def test_a_county_is_inside_its_own_prefecture(self):
        # 方格的县必须属于方格自己的地级市——跨市借来的不算。
        pref_of_county = {i: c["parent"] for i, c in enumerate(self.counties)}
        wrong = [
            i
            for i in self.chinese_cells()
            if self.cty[i] >= 0
            and self.pref[i] >= 0
            and pref_of_county[self.cty[i]] != self.w["prefectures"][self.pref[i]]["code"]
        ]
        self.assertEqual(wrong, [], f"有 {len(wrong)} 个方格的县不属于它自己的地级市")

    def test_most_chinese_hexes_have_a_county(self):
        cn = self.chinese_cells()
        with_county = sum(1 for i in cn if self.cty[i] >= 0)
        self.assertGreater(with_county / len(cn), 0.99)

    def test_the_provinces_have_counties(self):
        per_prov = {}
        for c in self.counties:
            per_prov[c["province"]] = per_prov.get(c["province"], 0) + 1
        for code in self.prov_codes:
            self.assertGreater(per_prov.get(code, 0), 0, f"{code} 一个县都没有")


class ConfigTest(unittest.TestCase):
    """县级的名字与人口必须来自数据，不是编的。"""

    def test_the_county_names_are_real_names(self):
        path = WEB_DATA / "world.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 web/data/world.json")
        w = json.loads(path.read_text(encoding="utf-8"))
        counties = w.get("counties") or []
        if not counties:
            raise unittest.SkipTest("world.json 里还没有县级层")
        for c in counties[:200]:
            self.assertIsInstance(c["name"], str)
            self.assertTrue(c["name"].strip())
            self.assertNotIn("测试", c["name"])


if __name__ == "__main__":
    unittest.main()

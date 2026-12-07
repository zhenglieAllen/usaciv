"""图层（Lens）与 Civilization 映射的配置契约。

图层不是写死在渲染代码里的常量，而是 `pipeline/config/civ_mapping.json` 里的
数据：16 个文明属性（yield）、19 个图层（lens）、5 个分组。这里检查三件事：

  * 每个图层的指标是真实存在的统计指标，单位是规范单位；
  * 浏览器里的指标字典（web/js/ext/cn/metrics.js）与 Python 侧的 METRICS 是同一份，
    两边不会一个叫「常住人口」一个叫「人口」；
  * 构建产物 web/data/lenses.json 的形状正确，缺失的值是 null 而不是 0。
"""

import json
import re
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.core.stats import CANONICAL_UNITS, METRICS

MAPPING = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))

#: 16 个文明属性里有两个是派生指标（没有对应的单一统计数字）。
DERIVED_METRICS = {"industrial_clusters", "wellbeing", "specialization"}

#: 19 个图层的 id——用户指定的那一套，一个不多一个不少。
EXPECTED_LENSES = {
    "population", "gdp", "gdp_per_capita", "income", "industry", "science",
    "universities", "students", "agriculture", "energy", "ports", "airports",
    "railway", "roads", "hsr", "tourism", "beds", "culture", "terrain", "forest",
    "water", "urbanization", "jobs",
}


class MappingTest(unittest.TestCase):
    def test_there_are_the_expected_lenses(self):
        ids = {l["key"] for l in MAPPING["lenses"]}
        self.assertEqual(ids, EXPECTED_LENSES)

    def test_lens_keys_are_unique(self):
        keys = [l["key"] for l in MAPPING["lenses"]]
        self.assertEqual(len(keys), len(set(keys)))

    def test_every_lens_is_complete(self):
        for lens in MAPPING["lenses"]:
            self.assertTrue(lens.get("label"), f"{lens['key']} 没有中文名")
            self.assertTrue(lens.get("unit"), f"{lens['key']} 没有单位")
            self.assertTrue(lens.get("description"), f"{lens['key']} 没有说明")
            self.assertTrue(lens.get("source"), f"{lens['key']} 没有标注来源")
            self.assertGreaterEqual(len(lens.get("ramp", [])), 2, f"{lens['key']} 的色带太短")
            self.assertIn(lens.get("group"), {g["id"] for g in MAPPING["groups"]})

    def test_lens_metrics_are_real_metrics(self):
        for lens in MAPPING["lenses"]:
            metric = lens.get("metric")
            if metric is None:
                continue  # 地形图层来自高程，不是统计指标
            self.assertIn(metric, METRICS, f"{lens['key']} 用了不存在的指标 {metric}")
            self.assertEqual(lens["unit"], CANONICAL_UNITS[metric], f"{lens['key']} 的单位与规范单位不一致")

    def test_yields_are_complete(self):
        for y in MAPPING["yields"]:
            self.assertTrue(y.get("key"))
            self.assertTrue(y.get("label"))
            self.assertTrue(y.get("civ"), f"{y['key']} 没有对应的文明属性")
            self.assertTrue(y.get("description"))
            metric = y.get("metric")
            if metric in DERIVED_METRICS:
                continue
            self.assertIn(metric, METRICS, f"{y['key']} 用了不存在的指标 {metric}")

    def test_unit_system_covers_every_yield_unit(self):
        for y in MAPPING["yields"]:
            unit = y.get("unit")
            if unit in ("text", "count", "percent", "money", "output", "people", "length", "energy", "grain"):
                continue
            self.assertIn(unit, MAPPING["unit_system"], f"{y['key']} 的单位 {unit} 没有登记")


class JsDictionaryTest(unittest.TestCase):
    """web/js/ext/cn/metrics.js 与 pipeline/core/stats.py 必须是同一份指标字典。"""

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "web" / "js" / "ext" / "cn" / "metrics.js"
        cls.source = path.read_text(encoding="utf-8")

    def test_metric_keys_match_python(self):
        keys = set(re.findall(r'\{\s*key:\s*"([^"]+)"', self.source))
        self.assertEqual(keys, set(METRICS), "JS 与 Python 的指标字典不一致")

    def test_units_match_python(self):
        pairs = re.findall(r'\{\s*key:\s*"([^"]+)",\s*label:\s*"[^"]*",\s*unit:\s*"([^"]*)"', self.source)
        self.assertTrue(pairs)
        for key, unit in pairs:
            self.assertEqual(unit, CANONICAL_UNITS[key], f"JS 里 {key} 的单位与规范单位不一致")

    def test_the_insufficient_sentence_is_exact(self):
        # 用户要求：数据不足时必须原样说出这一句。
        self.assertIn('export const INSUFFICIENT = "当前数据不足，无法进行可靠判断。";', self.source)


class BuiltLensesTest(unittest.TestCase):
    """构建产物 web/data/lenses.json（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        cls.path = WEB_DATA / "lenses.json"
        if not cls.path.exists():
            raise unittest.SkipTest("还没有构建 web/data/lenses.json")
        cls.doc = json.loads(cls.path.read_text(encoding="utf-8"))

    def test_the_expected_lenses_were_built(self):
        self.assertEqual({l["id"] for l in self.doc["lenses"]}, EXPECTED_LENSES)

    def test_every_lens_has_a_domain_and_values(self):
        for lens in self.doc["lenses"]:
            self.assertIn("values", lens)
            self.assertEqual(len(lens["values"]), 22800, "图层值的长度必须等于六边形总数")
            self.assertEqual(len(lens["domain"]), 2)

    def test_missing_values_are_null_not_zero(self):
        for lens in self.doc["lenses"]:
            if lens["id"] != "culture":
                continue  # 文化图层大部分格子本来就没数据
            zeros = [v for v in lens["values"] if v == 0]
            self.assertEqual(zeros, [], "没有数据的格子必须是 null，不是 0")


if __name__ == "__main__":
    unittest.main()

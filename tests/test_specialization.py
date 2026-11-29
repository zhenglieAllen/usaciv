"""特色产业规则引擎：规则只做判定，缺数据不等于达标。

这些测试守的是两条底线：
  1. 规则用的每个指标都必须是真实存在的统计指标（不能凭空捏一个）；
  2. 没拿到的数字一律不算达标——没有数据不等于合格。
另外还有一条回归测试守着「每万人专利数」的单位换算：人口的规范单位是「万人」，
所以专利 ÷ 人口 就是每万人专利数，不能再乘 10000。
"""

import json
import unittest

from pipeline.core.paths import CONFIG
from pipeline.core.specialization import evaluate, load_rules, specialize
from pipeline.core.stats import METRICS

CONFIG_RULES = json.loads((CONFIG / "specialization.json").read_text(encoding="utf-8"))


class RuleConfigTest(unittest.TestCase):
    def test_every_condition_uses_a_real_metric(self):
        for rule in CONFIG_RULES["rules"]:
            for cond in rule["conditions"]:
                self.assertIn(cond["metric"], METRICS, f"规则 {rule['id']} 用了不存在的指标 {cond['metric']}")
                if "ratio_of" in cond:
                    self.assertIn(cond["ratio_of"], METRICS, f"规则 {rule['id']} 的分母不是真实指标")

    def test_every_rule_is_complete(self):
        for rule in CONFIG_RULES["rules"]:
            self.assertTrue(rule.get("id"))
            self.assertTrue(rule.get("label"))
            self.assertIn(rule.get("scope"), ("city", "province"))
            self.assertTrue(rule.get("description"), f"规则 {rule['id']} 没有写清判定条件")
            self.assertTrue(rule.get("conditions"), f"规则 {rule['id']} 没有判定条件")

    def test_rule_ids_are_unique(self):
        ids = [r["id"] for r in CONFIG_RULES["rules"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_scope_filter(self):
        city_ids = {r["id"] for r in load_rules(CONFIG_RULES, "city")}
        prov_ids = {r["id"] for r in load_rules(CONFIG_RULES, "province")}
        self.assertTrue(city_ids)
        self.assertTrue(prov_ids)
        self.assertFalse(city_ids & prov_ids)


class ConditionTest(unittest.TestCase):
    def test_min_condition(self):
        rules = [{"id": "r", "label": "L", "conditions": [{"metric": "gdp", "min": 100}], "evidence": ["gdp"]}]
        hit = evaluate(rules, {"gdp": 120}, {})
        self.assertEqual([h["id"] for h in hit], ["r"])
        self.assertEqual(hit[0]["evidence"][0]["value"], 120)
        self.assertEqual(evaluate(rules, {"gdp": 80}, {}), [])

    def test_max_condition(self):
        rules = [{"id": "r", "label": "L", "conditions": [{"metric": "grain_output", "max": 10}], "evidence": ["grain_output"]}]
        # max 条件是「不高于」：5 ≤ 10 命中，50 > 10 不命中
        self.assertEqual(len(evaluate(rules, {"grain_output": 5}, {})), 1)
        self.assertEqual(evaluate(rules, {"grain_output": 50}, {}), [])

    def test_missing_metric_is_not_a_pass(self):
        rules = [{"id": "r", "label": "L", "conditions": [{"metric": "gdp", "min": 1}], "evidence": ["gdp"]}]
        self.assertEqual(evaluate(rules, {"gdp": None}, {}), [])
        self.assertEqual(evaluate(rules, {}, {}), [])

    def test_ratio_condition(self):
        rules = [
            {
                "id": "r",
                "label": "L",
                "conditions": [{"metric": "gdp_secondary", "ratio_of": "gdp", "min": 0.4}],
                "evidence": ["gdp_secondary", "gdp"],
            }
        ]
        hit = evaluate(rules, {"gdp_secondary": 500, "gdp": 1000}, {})
        self.assertEqual(len(hit), 1)
        self.assertAlmostEqual(hit[0]["evidence"][0]["ratio_value"], 0.5)
        self.assertEqual(evaluate(rules, {"gdp_secondary": 100, "gdp": 1000}, {}), [])

    def test_ratio_with_zero_denominator_is_not_a_pass(self):
        rules = [
            {
                "id": "r",
                "label": "L",
                "conditions": [{"metric": "gdp_secondary", "ratio_of": "gdp", "min": 0.4}],
                "evidence": ["gdp_secondary", "gdp"],
            }
        ]
        self.assertEqual(evaluate(rules, {"gdp_secondary": 100, "gdp": 0}, {}), [])

    def test_percentile_condition(self):
        rules = [
            {
                "id": "r",
                "label": "L",
                "conditions": [{"metric": "port_throughput", "percentile_min": 0.8}],
                "evidence": ["port_throughput"],
            }
        ]
        peers = {"port_throughput": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]}
        hit = evaluate(rules, {"port_throughput": 95}, peers)
        self.assertEqual(len(hit), 1)
        ev = hit[0]["evidence"][0]
        self.assertIn("peer_threshold", ev)
        self.assertEqual(ev["percentile_min"], 0.8)
        # 排在门槛之下就不算命中
        self.assertEqual(evaluate(rules, {"port_throughput": 5}, peers), [])

    def test_percentile_without_peers_is_not_a_pass(self):
        rules = [
            {
                "id": "r",
                "label": "L",
                "conditions": [{"metric": "port_throughput", "percentile_min": 0.8}],
                "evidence": ["port_throughput"],
            }
        ]
        self.assertEqual(evaluate(rules, {"port_throughput": 95}, {}), [])


class PatentPerCapitaTest(unittest.TestCase):
    """「每万人有效发明专利」的单位换算——曾经在这里出过数据错误。"""

    rule = next(r for r in CONFIG_RULES["rules"] if r["id"] == "tech_innovation")
    peers = {"patents": [1000, 2000, 3000], "population": [500, 600, 700]}

    def test_rule_uses_scale_one(self):
        cond = self.rule["conditions"][0]
        self.assertEqual(cond["ratio_of"], "population")
        self.assertEqual(cond.get("scale", 1), 1, "人口的规范单位是万人，专利 ÷ 人口 就是每万人专利数")

    def test_thirty_patents_per_ten_thousand_people_is_the_boundary(self):
        # 3000 件 ÷ 100 万人 = 每万人 30 件，正好达到门槛
        hit = evaluate([self.rule], {"patents": 3000, "population": 100}, self.peers)
        self.assertEqual(len(hit), 1)
        self.assertAlmostEqual(hit[0]["evidence"][0]["ratio_value"], 30.0)

    def test_below_the_boundary_does_not_pass(self):
        hit = evaluate([self.rule], {"patents": 2999, "population": 100}, self.peers)
        self.assertEqual(hit, [])


class SpecializeTest(unittest.TestCase):
    def test_specialize_returns_labels_and_primary(self):
        rules = [
            {"id": "a", "label": "甲", "priority": 10, "conditions": [{"metric": "gdp", "min": 1}]},
            {"id": "b", "label": "乙", "priority": 90, "conditions": [{"metric": "gdp", "min": 1}]},
        ]
        out = specialize([("110000", {"gdp": 10}), ("310000", {"gdp": None})], {"rules": rules}, "city")
        self.assertEqual(out["110000"]["primary"], "乙", "特征最鲜明的标签排在最前")
        self.assertEqual(len(out["110000"]["labels"]), 2)
        self.assertEqual(out["310000"]["labels"], [], "没有数据的城市不产生任何标签")
        self.assertIsNone(out["310000"]["primary"])

    def test_peers_are_only_the_same_kind(self):
        rules = [
            {
                "id": "p",
                "label": "港口",
                "conditions": [{"metric": "port_throughput", "percentile_min": 0.8}],
                "evidence": ["port_throughput"],
            }
        ]
        rows = [("a", {"port_throughput": 100}), ("b", {"port_throughput": 10})]
        out = specialize(rows, {"rules": rules}, "city")
        self.assertEqual(len(out["a"]["labels"]), 1)
        self.assertEqual(out["b"]["labels"], [])


if __name__ == "__main__":
    unittest.main()

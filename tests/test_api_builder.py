"""最小 API（pipeline/build/api.py）的契约。

这份 API 是给别人的：两个文件——``index.json``（索引）与 ``regions.json``
（省档案的表格版）。这里守四件事：

  * **单位是规范单位**：各省公报表述不同，出口时统一换算；换不成的数**不进
    API**（发一个量级不对的数比没有这个数更坏）。
  * **出处跟着数走**：每个数带统计年份、公报名与原文链接。
  * **缺的不是 0**：没拿到的指标不发表，明写进 ``missing``。
  * **浏览器那份比例表与 Python 一致**：``web/js/ext/export/table.js`` 的
    ``UNIT_SCALE`` 是 ``pipeline/core/stats.py`` 的镜像——两边不一样，导出的
    CSV 与 API 就会差一个量级。
"""

import ast
import json
import re
import unittest
from pathlib import Path

from pipeline.build.api import _record, assemble
from pipeline.core.paths import WEB, WEB_API
from pipeline.core.stats import CANONICAL_UNITS, METRICS, UNIT_SCALE

JS_TABLE = WEB / "js" / "ext" / "export" / "table.js"


def _prov(code="110000", short="北京", **metrics):
    """造一个省。metrics 的每个值是 (值, 单位, 年份)。"""
    return {
        "code": code,
        "name": short + "市",
        "short": short,
        "abbr": short[0],
        "en": "Test",
        "metrics": {
            m: {
                "value": v,
                "unit": u,
                "year": y,
                "source": "测试公报",
                "url": "https://example.test/gb",
                "verified": True,
            }
            for m, (v, u, y) in metrics.items()
        },
    }


class RecordTest(unittest.TestCase):
    """一条记录怎么变成 API 里的一条。"""

    def test_a_canonical_unit_passes_through(self):
        rec, why = _record({"population": {"value": 2180.0, "unit": "万人", "year": 2025}}, "population")
        self.assertEqual(why, "")
        self.assertEqual(rec["value"], 2180.0)
        self.assertEqual(rec["unit"], "万人")
        self.assertNotIn("converted_from", rec)

    def test_another_unit_is_converted_and_remembered(self):
        # 宁夏的在校大学生是「人」，规范单位是「万人」。
        rec, why = _record(
            {"university_students": {"value": 183376, "unit": "人", "year": 2024}}, "university_students"
        )
        self.assertEqual(why, "")
        self.assertAlmostEqual(rec["value"], 18.3376, places=6)
        self.assertEqual(rec["unit"], "万人")
        self.assertEqual(rec["converted_from"], "人")

    def test_an_unknown_unit_is_not_published(self):
        # 换不成规范单位的数不进 API——不是发出去，也不是当 0。
        rec, why = _record({"gdp": {"value": 5, "unit": "块", "year": 2025}}, "gdp")
        self.assertIsNone(rec)
        self.assertIn("块", why)

    def test_a_missing_value_is_not_a_skipped_one(self):
        rec, why = _record({}, "gdp")
        self.assertIsNone(rec)
        self.assertEqual(why, "", "没拿到与换不成单位是两回事")


class AssembleTest(unittest.TestCase):
    """整个 API 的组装。"""

    def setUp(self):
        self.provinces = [
            _prov("110000", "北京", population=(2180.0, "万人", 2025), gdp=(52073.4, "亿元", 2025)),
            _prov("120000", "天津", population=(1363.0, "万人", 2025)),
        ]
        self.index, self.regions, self.skipped = assemble(self.provinces)

    def test_every_province_is_in_the_table(self):
        self.assertEqual(len(self.regions), 2)
        self.assertEqual([r["code"] for r in self.regions], ["110000", "120000"])

    def test_missing_metrics_are_listed_not_faked(self):
        # 天津只有人口：GDP 是「未获取」，不是 0。
        tj = self.regions[1]
        self.assertNotIn("gdp", tj["metrics"])
        self.assertIn("gdp", tj["missing"])

    def test_the_index_describes_the_dataset(self):
        ds = self.index["datasets"][0]
        self.assertEqual(ds["path"], "regions.json")
        self.assertEqual(ds["rows"], 2)
        self.assertTrue(self.index["notes"], "口径说明不能是空的")
        self.assertTrue(self.index["examples"])

    def test_coverage_counts_the_provinces_that_have_a_number(self):
        fields = {f["key"]: f for f in self.index["metrics"]}
        self.assertEqual(fields["population"]["coverage"], 2)
        self.assertEqual(fields["gdp"]["coverage"], 1)
        self.assertEqual(fields["rnd_spend"]["coverage"], 0)

    def test_the_vintage_is_the_newest_year(self):
        self.assertEqual(self.index["vintage"], 2025)


class BuiltApiTest(unittest.TestCase):
    """构建产物 web/api/*.json（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        if not (WEB_API / "regions.json").exists():
            raise unittest.SkipTest("还没有构建 web/api/regions.json")
        cls.index = json.loads((WEB_API / "index.json").read_text(encoding="utf-8"))
        cls.doc = json.loads((WEB_API / "regions.json").read_text(encoding="utf-8"))

    def test_every_number_has_a_unit_a_year_and_a_source(self):
        bad = []
        for r in self.doc["regions"]:
            for key, rec in (r.get("metrics") or {}).items():
                if not isinstance(rec.get("value"), (int, float)):
                    bad.append(f"{r['short']}·{key} 不是数")
                if rec.get("unit") != CANONICAL_UNITS.get(key):
                    bad.append(f"{r['short']}·{key} 单位 {rec.get('unit')}")
                if not isinstance(rec.get("year"), int):
                    bad.append(f"{r['short']}·{key} 没有年份")
                if not rec.get("source"):
                    bad.append(f"{r['short']}·{key} 没有出处")
        self.assertEqual(bad, [], "；".join(bad[:8]))

    def test_missing_is_exactly_the_absent_metrics(self):
        for r in self.doc["regions"]:
            self.assertEqual(
                sorted(r["missing"]),
                sorted(set(METRICS) - set(r["metrics"])),
                f"{r['short']} 的 missing 与实际缺的指标对不上",
            )

    def test_no_number_is_zero_where_it_should_be_absent(self):
        # 「未获取」不能变成 0 发出去。
        zeros = [
            f"{r['short']}·{k}"
            for r in self.doc["regions"]
            for k, rec in (r.get("metrics") or {}).items()
            if rec.get("value") == 0 and k in ("population", "gdp")
        ]
        self.assertEqual(zeros, [])

    def test_the_index_points_at_files_that_exist(self):
        for ds in self.index["datasets"]:
            self.assertTrue((WEB_API / ds["path"]).exists(), f"{ds['path']} 不存在")
        self.assertEqual(self.index["vintage"], self.doc["vintage"])

    def test_the_map_data_it_points_at_exists_too(self):
        for item in self.index["map_data"]:
            path = (WEB_API / item["path"]).resolve()
            self.assertTrue(path.exists(), f"{item['path']} 不存在")


class UnitScaleSyncTest(unittest.TestCase):
    """web/js/ext/export/table.js 的比例表必须与 Python 一致。"""

    def test_the_js_table_matches(self):
        source = JS_TABLE.read_text(encoding="utf-8")
        m = re.search(r"export const UNIT_SCALE = \{(.*?)\n\};", source, re.S)
        self.assertIsNotNone(m, "table.js 里找不到 UNIT_SCALE")
        block = re.sub(r"(\w+)\s*:", r'"\1":', m.group(1))
        js = ast.literal_eval("{" + block + "}")
        self.assertEqual(
            {k: dict(v) for k, v in js.items()},
            {k: dict(v) for k, v in UNIT_SCALE.items()},
            "JS 与 Python 的单位比例表不一致",
        )


if __name__ == "__main__":
    unittest.main()

"""端到端的数据检查：构建产物必须通过 `python3 -m pipeline check`。

`check` 是数据质量的守门人：它检查每个文件���形状、统计记录的完整性、年份是否
混用、图层缺失比例，并把「未获取」和「0」区分开。这里直接跑一遍真实的检查命令，
确保没有 FAIL——这是发布前的最后一道关。
"""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from pipeline import check
from pipeline.core.paths import WEB_DATA

WEB = Path(WEB_DATA)


@unittest.skipUnless((WEB / "cities.json").exists(), "还没有构建 web/data，先跑 python3 -m pipeline build")
class CheckCommandTest(unittest.TestCase):
    def test_check_has_no_failures(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = check.main()
        out = buf.getvalue()
        self.assertEqual(code, 0, f"数据检查没有通过：\n{out}")

    def test_check_reports_the_summary_line(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            check.main()
        self.assertIn("fail", buf.getvalue())

    def test_cities_carry_the_metrics_the_city_panel_shows(self):
        cities = json.loads((WEB / "cities.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cities), 20, "首批上图的���市少于 20 座")
        for city in cities:
            self.assertIn("metrics", city)
            self.assertIn("specialization", city, "城市的特色标签必须由规则算出来，不能手写")
            self.assertIn("name", city)
            self.assertIn("states", city, "城市要指明所属省级行政区")
            for key, rec in city["metrics"].items():
                if rec is None:
                    continue
                self.assertIn("source", rec, f"{city['name']} 的 {key} 没有来源")
                self.assertIn("year", rec, f"{city['name']} 的 {key} 没有统计年份")

    def test_specialization_labels_carry_their_evidence(self):
        cities = json.loads((WEB / "cities.json").read_text(encoding="utf-8"))
        for city in cities:
            spec = city.get("specialization") or {}
            for label in spec.get("labels", []):
                self.assertTrue(label.get("description"), "特色标签必须写清判定条件")
                self.assertTrue(label.get("evidence"), "特色标签必须带它成立时用的数字")
                for ev in label["evidence"]:
                    self.assertIn("metric", ev)
                    self.assertIn("value", ev)


if __name__ == "__main__":
    unittest.main()

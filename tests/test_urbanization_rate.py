"""城镇化率：这一层原先差一个省，陕西停在了 2024 年。

陕西 2025 年的公报正文里「城镇化率」这个词**一次都没出现**——正文只写
「年末全省常住人口3936万人……其中城镇人口2644万人」，比重在表1《2025年全省
年末常住人口数及构成》里（指标 | 年末数（万人） | 比重（%）：全省人口 3936
100.00 / **其中:城镇 2644 67.17** / 乡村 1292 32.83）。

所以陕西这一格原先留着 2024 年的 66.14%，这一层是「30 个省有值，其中 29 个
是 2025 年、陕西是 2024 年」——横着比是假的。2026-12-14 那一轮给挖掘器加
了一条**只认表格**的规则，陕西补上 67.17（2025 年），这一层成了 30 个省同
一把尺子、同一时点。

上海是另一回事：它的 2025 年公报只给「常住人口2485.41万人」，**既没有城镇
人口，也没有城镇化率**——不给两个数自己算一个比例，所以它那一格空着，写明
原因。

这一组测试守五件事：陕西的值写死；它是 2025 年的数；它来自表格；这一层不再
混年份；上海空着且写明为什么。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 陕西的城镇化率：2025 年公报表1「其中:城镇」那一行的「比重」列。
SHAANXI = 67.17


def _config(name: str) -> dict:
    doc = json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))
    if name == "cities" and isinstance(doc.get("cities"), dict):
        doc = doc["cities"]
    return doc


class UrbanizationRate(unittest.TestCase):
    def test_shaanxi_is_read_from_the_table(self) -> None:
        """陕西的值就是表里那一格。"""
        rec = _config("provinces")["610000"].get("urbanization_rate")
        self.assertIsNotNone(rec, "陕西没有城镇化率")
        self.assertAlmostEqual(rec["value"], SHAANXI, places=2)
        self.assertEqual(rec["year"], 2025)
        self.assertEqual(rec["unit"], "%")
        self.assertIn("公报表格", rec.get("note") or "")

    def test_the_layer_is_one_year(self) -> None:
        """这一层不再混年份。"""
        rows = _config("provinces")
        years = {
            rows[c]["urbanization_rate"]["year"]
            for c in rows
            if rows[c].get("urbanization_rate")
        }
        self.assertEqual(years, {2025}, f"这一层又混年份了：{sorted(years)}")

    def test_the_layer_says_which_year(self) -> None:
        """图层说明里写明画的是哪一年的数。"""
        lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        layers = lenses["lenses"] if isinstance(lenses, dict) else lenses
        layer = next(l for l in layers if l.get("id") == "urbanization")
        self.assertEqual(layer.get("metric"), "urbanization_rate")
        self.assertEqual(layer.get("year"), 2025)
        self.assertIn("2025", layer.get("year_note") or "")

    def test_shanghai_is_empty_and_says_why(self) -> None:
        """上海那一格空着，理由写明「不给两个数自己算一个比例」。"""
        rows = _config("provinces")
        self.assertIsNone(rows["310000"].get("urbanization_rate"))
        gaps = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        reason = (gaps.get("provinces") or {}).get("310000", {}).get("urbanization_rate") or ""
        self.assertTrue(reason, "上海为什么没有城镇化率，界面上得看得见")
        self.assertIn("公报", reason)


if __name__ == "__main__":
    unittest.main()

"""文化产业增加值：这一层原来装着两个不是文化产业的数。

2026-12-14 那一轮修掉的三个毛病：

* **重庆（省）**那一格记着 1401.30 亿元，note 里引的是「全市**旅游及相关产业**
  实现增加值1401.30亿元」——是旅游，不是文化；
* **重庆（市）**同一格记着 1471.09 亿元，同一句话；
* **广东**那一格的年份**标错了**：2025 年的公报里写的是「**2024年**，文化及
  相关产业增加值8378.17亿元」——数没错，年份记成了 2025。

文化产业增加值的核算比别的指标晚一年，所以各省的公报报的都是**上一年的数**：
广东 2024 年的公报写「2023年，…7806亿元」、2025 年的公报写「2024年，…8378.17
亿元」；宁夏也一样（2024 年公报给 2023 年的 132.02 亿元，2025 年公报给 2024
年的 137.39 亿元）。**年份要照原文记**，记成公报年份就是把上一年的数冒充本年。

这一组测试守六件事：两个值写死；广东的年份是 2024（不是 2025）；宁夏的年份
也是 2024；重庆省与市两处都是空的且写明为什么；这一层不再混年份；全国没有
分地区文化产业增加值表这件事写在理由里。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 文化产业增加值，逐省抄自各省公报（各省的公报报的都是上一年的数）。
CULTURE = {
    # 广东：2025 年的公报里写的是「2024年，文化及相关产业增加值8378.17亿元」。
    # 2025 年的数是另一个口径（「规模以上文化及相关产业企业营业收入27730.46
    # 亿元」——营业收入，不是增加值），不填这一格。
    "440000": (8378.17, 2024),
    # 宁夏：2025 年的公报里写的是「2024年，全区文化产业增加值137.39亿元」。
    "640000": (137.39, 2024),
}


def _config(name: str) -> dict:
    doc = json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))
    if name == "cities" and isinstance(doc.get("cities"), dict):
        doc = doc["cities"]
    return doc


class CultureAddedValue(unittest.TestCase):
    def test_the_values_are_the_published_ones(self) -> None:
        """抄的值就是发表的值。"""
        rows = _config("provinces")
        for code, (value, year) in CULTURE.items():
            rec = rows[code].get("gdp_tertiary_culture")
            self.assertIsNotNone(rec, f"{code} 没有文化产业增加值")
            self.assertAlmostEqual(rec["value"], value, places=2, msg=f"{code} 的值变了")
            self.assertEqual(rec["year"], year, f"{code} 的年份变了")
            self.assertEqual(rec["unit"], "亿元")

    def test_guangdong_is_not_dated_to_the_bulletin(self) -> None:
        """广东那一格是 2024 年的数，不是 2025 年的。

        原文里「2024年，」三个字就写在数的前面——抄录时漏掉它，年份就成了
        公报年份，把上一年的数冒充本年。
        """
        rows = _config("provinces")
        rec = rows["440000"]["gdp_tertiary_culture"]
        self.assertEqual(rec["year"], 2024)
        self.assertIn("2024", (rec.get("note") or ""))

    def test_chongqing_is_empty_on_both_sides(self) -> None:
        """重庆（省与市）的那一格是空的，写明为什么。"""
        gaps = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        for scope, code in (("provinces", "500000"), ("cities", "500000")):
            rec = _config(scope)[code].get("gdp_tertiary_culture")
            self.assertIsNone(rec, f"{scope} {code} 的文化产业那一格又有数了")
            reason = (gaps.get(scope) or {}).get(code, {}).get("gdp_tertiary_culture") or ""
            self.assertIn("旅游", reason, "理由里必须点明原来那个数是旅游口径")
            self.assertIn("公报", reason, "理由里要说得清是查了哪份文件")

    def test_the_layer_is_one_year(self) -> None:
        """这一层剩下的两个省都是 2024 年的数，不混年份。"""
        rows = _config("provinces")
        years = {
            rows[c]["gdp_tertiary_culture"]["year"]
            for c in rows
            if rows[c].get("gdp_tertiary_culture")
        }
        self.assertEqual(years, {2024}, f"这一层又混年份了：{sorted(years)}")

    def test_the_layer_says_which_year(self) -> None:
        """图层说明里要写明画的是哪一年的数。"""
        lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        layers = lenses["lenses"] if isinstance(lenses, dict) else lenses
        layer = next(l for l in layers if l.get("id") == "culture")
        self.assertEqual(layer.get("metric"), "gdp_tertiary_culture")
        self.assertEqual(layer.get("year"), 2024)

    def test_no_provincial_table_exists(self) -> None:
        """全国没有分地区文化产业增加值表——理由里要写明。"""
        gaps = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        reason = (
            (gaps.get("by_metric") or {}).get("provinces", {}).get("gdp_tertiary_culture")
            or ""
        )
        self.assertTrue(reason, "文化产业这一层没有写明为什么大部分省是空的")
        self.assertTrue(
            any(k in reason for k in ("年鉴", "统计年鉴", "表", "国家统计局", "全国")),
            f"理由里没有说清查了哪里：{reason!r}",
        )


if __name__ == "__main__":
    unittest.main()

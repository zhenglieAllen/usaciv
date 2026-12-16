"""城市那一层的「人均地区生产总值」。

2026-12-15 那一轮之前，37 座城市里有 12 座是空的，理由写着一句笼统的话
（「地市级公报不载人均地区生产总值」）——**那句话是错的**：37 座里有 25 座
正是从本市公报里读到的。真正的原因是**逐城不同**：

  * 本市 2025 年的公报不报这一项（原文里的「人均」是人均可支配收入与人均
    消费支出）——这是那 11 座城的情况；
  * 本市报了这一项，但在别的文件里：市统计年鉴（上海、长沙、哈尔滨）、
    省统计年鉴的分市表（福州）、「十五五」规划纲要（青岛）、省统计局的
    综述（济南）——这六座城的数不是从公报正文里读到的，**出处与读法都得
    写清楚**；
  * 2025 年这一格沿用的是 2024 年的数（本市 2025 年还没发布），年份要跟着
    数走（上海、长沙、哈尔滨、武汉、合肥）。

这一组测试守的就是这几件事：

  1. **每一格都是官方发布的数**，不是自己拿地区生产总值除以人口算出来的
     （公报的人均按**年平均**人口算，拿年末人口除一遍出来的是另一把尺子）；
  2. **这个数与本市自己的地区生产总值、常住人口对得上**（同一年的三个数
     摆在一起，差 1% 以内）；
  3. **年份不一样时，注记要说清楚**——读者点开那一格，看得出它是哪一年的数、
     为什么不更新；
  4. **空着的格子要说得出查过哪里**。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 「人均 × 人口 ≈ 地区生产总值」允许差多少。公报的人均按年平均人口算，
#: 档案里的人口是年末人口，两者差 0.5% 上下是常事（多算或少算半个月的人）。
TOLERANCE = 0.01


def _cities() -> list[dict]:
    doc = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class CityGdpPerCapitaTest(unittest.TestCase):
    """城市人均地区生产总值这一格的不变量。"""

    def test_every_value_is_published_by_an_official_source(self) -> None:
        """每一格都得是官方发布的，并说得出是哪一份文件。"""
        checked = 0
        for city in _cities():
            rec = (city.get("metrics") or {}).get("gdp_per_capita")
            if not rec or rec.get("value") is None:
                continue
            checked += 1
            where = f"{city['name']} 的 gdp_per_capita"
            self.assertEqual(rec.get("unit"), "元/人", f"{where} 的单位不是元/人")
            self.assertIsInstance(rec.get("year"), int, f"{where} 没有统计年份")
            self.assertTrue(rec.get("source"), f"{where} 没有出处")
            self.assertTrue(
                any(k in rec["source"] for k in ("统计局", "人民政府", "规划纲要")),
                f"{where} 的出处不像官方发布：{rec['source']!r}",
            )
            self.assertTrue(
                str(rec.get("url", "")).startswith(("http://", "https://")), f"{where} 没有原文链接"
            )
            note = rec.get("note") or ""
            self.assertTrue(note, f"{where} 没有注记")
            # 要么逐字引用了原文，要么写明是人工读来的（读图转录）。
            self.assertTrue(
                "原文" in note or "人工" in note,
                f"{where} 的注记既没有原文也没有写明是人工核对：{note[:60]!r}",
            )
        self.assertGreaterEqual(checked, 30, "这一层的人均GDP几乎没有数，这道闸门没在干活")

    def test_the_value_agrees_with_the_city_gdp_and_population(self) -> None:
        """同一年的三个数要自洽：人均 × 人口 ≈ 地区生产总值。"""
        checked = 0
        for city in _cities():
            metrics = city.get("metrics") or {}
            rec = metrics.get("gdp_per_capita")
            gdp = metrics.get("gdp")
            pop = metrics.get("population")
            if not rec or rec.get("value") is None:
                continue
            if not gdp or not pop or gdp.get("value") is None or pop.get("value") is None:
                continue
            years = {rec.get("year"), gdp.get("year"), pop.get("year")}
            if len(years) != 1:
                continue  # 年份不一样的不在这里核对——第 3 条另管
            per_capita = float(rec["value"])
            calc = per_capita * float(pop["value"]) * 1e4 / 1e8  # 元/人 × 万人 → 亿元
            diff = (calc - float(gdp["value"])) / float(gdp["value"])
            checked += 1
            self.assertLessEqual(
                abs(diff),
                TOLERANCE,
                f"{city['name']} 的人均 {per_capita:.0f} 元/人 × 人口 {pop['value']} 万人 "
                f"= {calc:.1f} 亿元，与地区生产总值 {gdp['value']} 亿元差 {diff:.2%}",
            )
        self.assertGreaterEqual(checked, 20, "能核对的格子太少，这道闸门没在干活")

    def test_a_value_from_another_year_says_so(self) -> None:
        """年份与本市地区生产总值不同的，注记里要写出年份。"""
        for city in _cities():
            metrics = city.get("metrics") or {}
            rec = metrics.get("gdp_per_capita")
            gdp = metrics.get("gdp")
            if not rec or rec.get("value") is None or not gdp:
                continue
            if rec.get("year") == gdp.get("year"):
                continue
            note = rec.get("note") or ""
            self.assertIn(
                str(rec.get("year")),
                note,
                f"{city['name']} 的人均GDP是 {rec.get('year')} 年的数，注记里却没写这个年份",
            )
            self.assertIn(
                str(gdp.get("year")),
                note,
                f"{city['name']} 的人均GDP是 {rec.get('year')} 年的数，"
                f"注记里没写本市地区生产总值是 {gdp.get('year')} 年的",
            )

    def test_the_cities_without_a_value_say_where_we_looked(self) -> None:
        """空着的格子要说得出查过哪里。"""
        gaps = 0
        for city in _cities():
            metrics = city.get("metrics") or {}
            rec = metrics.get("gdp_per_capita")
            if rec and rec.get("value") is not None:
                continue
            gaps += 1
            reason = (city.get("gaps") or {}).get("gdp_per_capita") or ""
            self.assertTrue(reason, f"{city['name']} 的人均GDP是空的，却没写理由")
            self.assertTrue(
                any(k in reason for k in ("公报", "年鉴", "官方", "统计局", "纲要")),
                f"{city['name']} 的人均GDP的理由没说出查了哪里：{reason!r}",
            )
            self.assertIn("人均", reason, f"{city['name']} 的人均GDP的理由没说清是哪一项")
        self.assertGreaterEqual(gaps, 1, "这一层没有空格了，这道闸门不用再守")


if __name__ == "__main__":
    unittest.main()

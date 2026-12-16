"""城市那一层的「常住人口」。

这一层曾经空着三座城（大连、长春、南昌），而三座城的原因各不相同：

  * **大连**的 2025 年《统计公报》正文里只给**户籍人口**（607.8 万人）——那是
    另一把尺子；常住人口在市政府「人口就业」栏目里（755.7 万人）。
  * **长春**的公报写的是「年末**全市总人口**为910.50万人」——同一句里的「跨市
    净流入」与下一句的「城镇常住人口…占**常住人口**城镇化率为69.15%」说明
    这里的「总人口」就是常住人口（629.65 ÷ 69.15% = 910.56 万）。
  * **南昌**的 2025 年数市统计局还没发布（2025 年《统计公报》正文整篇是图片，
    十七页里没有人口那一节）——这一格沿用的是 2024 年末的 667.04 万人。

这一组测试守着两件事：

  1. **每一格都是官方发布的**，有出处、有原文链接、注记里逐字引了原文；
  2. **这一格给的是常住人口，不是户籍人口**——把户籍人口抄成常住人口，是这一层
     最容易犯的错（大连这两个数差着近 150 万），所以要去该市自己的公报里把
     「户籍人口」那个数找出来对一遍。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"
RAW = ROOT / "data" / "raw" / "province_bulletins"

#: 公报里「户籍人口」那一句：数与它的单位。
_HOUSEHOLD = re.compile(r"户籍(?:常住)?人口[^。；]{0,24}?([0-9]+(?:\.[0-9]+)?)\s*万人")


def _cities() -> list[dict]:
    doc = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class CityPopulationTest(unittest.TestCase):
    """常住人口这一格的不变量。"""

    def test_every_value_is_published_by_an_official_source(self) -> None:
        """每一格都要有官方出处，并逐字引了原文。"""
        checked = 0
        for city in _cities():
            rec = (city.get("metrics") or {}).get("population")
            if not rec or rec.get("value") is None:
                continue
            checked += 1
            where = f"{city['name']} 的 population"
            self.assertEqual(rec.get("unit"), "万人", f"{where} 的单位不是万人")
            self.assertIsInstance(rec.get("year"), int, f"{where} 没有统计年份")
            self.assertGreater(float(rec["value"]), 0, f"{where} 是 0 或负数")
            self.assertTrue(rec.get("source"), f"{where} 没有出处")
            self.assertTrue(
                any(k in rec["source"] for k in ("统计局", "人民政府", "政府网", "栏目")),
                f"{where} 的出处不像官方发布：{rec['source']!r}",
            )
            self.assertTrue(
                str(rec.get("url", "")).startswith(("http://", "https://")), f"{where} 没有原文链接"
            )
            note = rec.get("note") or ""
            self.assertTrue(note, f"{where} 没有注记")
            self.assertTrue(
                "原文" in note or "人工" in note,
                f"{where} 的注记既没有原文也没有写明是人工核对：{note[:60]!r}",
            )
        self.assertGreaterEqual(checked, 35, "这一层几乎没数，这道闸门没在干活")

    def test_the_value_is_not_the_household_population(self) -> None:
        """这一格给的是常住人口，不是户籍人口。

        去该市自己缓存着的公报原文里把「户籍人口……万人」那个数找出来——这一格
        的数不能是它。CI 上没有缓存的公报，跳过。
        """
        if not RAW.exists():
            raise unittest.SkipTest("没有缓存的公报原文（data/raw 不入库），这一条只在本地跑")
        from pipeline.core.stats import load_config
        from pipeline.sources import province_bulletins as pb

        bulletins = load_config("city_bulletins")
        checked = 0
        for city in _cities():
            rec = (city.get("metrics") or {}).get("population")
            if not rec or rec.get("value") is None:
                continue
            code = str(city.get("code") or city.get("fips") or "")
            entry = bulletins.get(code)
            if not isinstance(entry, dict) or not entry.get("url"):
                continue
            url = entry["url"]
            path = RAW / f"city_{code}{pb._ext(url)}"
            if not path.exists():
                continue
            text, faithful = pb._read_document(path, url)
            if not (faithful and text):
                continue
            flat = re.sub(r"\s+", "", text)
            household = {float(n) for n in _HOUSEHOLD.findall(flat)}
            if not household:
                continue
            checked += 1
            self.assertNotIn(
                float(rec["value"]),
                household,
                f"{city['name']} 的常住人口这一格 {rec['value']} 万人，"
                f"与公报里的户籍人口 {sorted(household)} 万人相同——抄错了口径",
            )
        self.assertGreaterEqual(checked, 5, "能核对的格子太少，这道闸门没在干活")


if __name__ == "__main__":
    unittest.main()

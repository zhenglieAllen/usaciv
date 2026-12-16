"""城市那一层的「旅游收入」。

这一层的数来自**十来种叫法**——旅游总收入、旅游总花费、游客总花费、游客旅游总
花费、旅游业总收入、国内旅游收入、国内旅游花费、全域旅游综合收入、文旅消费
总额、带动消费……**带「总」的是全口径，带「国内」的只是国内那一半**：上海 2025
年报的是「国内旅游收入 5666.81 亿元」，国际那一半另记在「国际旅游收入 148.35 亿
美元」里；深圳报的「国内旅游收入 2356.70 亿元」，国际那一半是「旅游外汇收入
110.67 亿美元」。**这两个数不是一回事**，所以每一格都要说清它用的是哪一个词
——不然读者拿着「北京的旅游总花费」和「上海的国内旅游收入」比大小，比的是两件
事。

所以这一层的名次**按口径分组排**：全口径的城市一组、国内口径的城市一组，年份
不同再分开一组（和发电量那一层一个做法）。第三道测试守的就是「名次不许混口
径」——这是这一层最容易出的错：数据本身都对，名次是假的。

这一组测试守的是这三件事：每一格都要有官方出处与原文引用；**注记里要写明它
用的是哪个口径词**；名次只在同一口径、同一年的城市里排。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 这一层出现过的官方叫法。注记里至少要出现一个，读者才知道这一格量的是什么。
CALIBERS = (
    "旅游总收入",
    "旅游总花费",
    "游客旅游总花费",
    "游客总花费",
    "旅游业总收入",
    "国内旅游收入",
    "国内旅游花费",
    "国内游客花费",
    "游客旅游花费",
    "旅游花费",
    "游客花费",
    "游客出游总花费",
    "旅游收入",
    "旅游综合收入",
    "全域旅游综合收入",
    "文旅消费总额",
    "带动消费",
)

#: 出处里必须出现的机构名——全是政府或事业单位，不含媒体与商业网站。
OFFICIAL_BODIES = (
    "统计局",
    "人民政府",
    "政府网",
    "政府工作报告",
    "发展改革",
    "文化和旅游",
    "文化广电旅游",
    "地方志",
    "委员会",
)


def _cities() -> list[dict]:
    doc = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class CityTourismRevenueTest(unittest.TestCase):
    """城市旅游收入这一格的不变量。"""

    def test_every_value_is_published_by_an_official_source(self) -> None:
        """每一格都要有官方出处，并逐字引了原文。"""
        checked = 0
        for city in _cities():
            rec = (city.get("metrics") or {}).get("tourism_revenue")
            if not rec or rec.get("value") is None:
                continue
            checked += 1
            where = f"{city['name']} 的 tourism_revenue"
            self.assertEqual(rec.get("unit"), "亿元", f"{where} 的单位不是亿元")
            self.assertIsInstance(rec.get("year"), int, f"{where} 没有统计年份")
            self.assertGreater(float(rec["value"]), 0, f"{where} 是 0 或负数")
            self.assertTrue(rec.get("source"), f"{where} 没有出处")
            self.assertTrue(
                any(k in rec["source"] for k in OFFICIAL_BODIES),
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
        self.assertGreaterEqual(checked, 25, "这一层几乎没有数，这道闸门没在干活")

    def test_every_value_says_which_measure_it_is(self) -> None:
        """每一格都要说清它用的是哪个口径词。"""
        for city in _cities():
            rec = (city.get("metrics") or {}).get("tourism_revenue")
            if not rec or rec.get("value") is None:
                continue
            note = rec.get("note") or ""
            self.assertTrue(
                any(word in note for word in CALIBERS),
                f"{city['name']} 的旅游收入这一格没写清用的是哪个口径词"
                f"（{', '.join(CALIBERS)}）：{note[:80]!r}",
            )

    def test_the_rank_never_mixes_two_calibers(self) -> None:
        """名次只能在同一口径、同一年的城市里排。

        这一层最隐蔽的错是：每个数都对，名次是假的。全口径的城市和国内口径的
        城市排在一条线上，读者比的是两件事。所以名次必须**分组**排，而分组键
        （年份 + 口径）必须真的被用上——这一格就是守着这件事的。
        """
        groups: dict[tuple, list[dict]] = {}
        for city in _cities():
            rec = (city.get("metrics") or {}).get("tourism_revenue")
            if not rec or rec.get("value") is None:
                continue
            key = tuple((city.get("yield_group") or {}).get("tourism") or ())
            self.assertTrue(key, f"{city['name']} 的旅游收入没有分组键")
            self.assertEqual(key[0], "tourism_revenue", f"{city['name']} 的分组键不对")
            self.assertEqual(
                key[1], rec.get("year"), f"{city['name']} 的分组键里的年份与这一格不一致"
            )
            groups.setdefault(key, []).append(city)

        for key, members in groups.items():
            where = f"分组 {key}"
            ranks = [(m.get("ranks") or {}).get("tourism") for m in members]
            if len(members) == 1:
                # 组里只有一座城——没有可比的对象，不给名次。
                self.assertIsNone(
                    ranks[0], f"{where} 只有一座城却给了名次：{ranks[0]!r}"
                )
                continue
            sizes = {r.get("of") for r in ranks if r}
            self.assertEqual(sizes, {len(members)}, f"{where} 的名次基数不对：{sizes}")
            order = sorted(r.get("rank") for r in ranks if r)
            self.assertEqual(
                order, list(range(1, len(members) + 1)), f"{where} 的名次不是 1..{len(members)}"
            )

        # 两种口径都真的存在时，它们必须分成两组、不能共用名次。
        calibers = {key[2] for key in groups if len(key) > 2}
        self.assertTrue(
            calibers <= {"", "国内口径"},
            f"这一层出现了没登记过的口径：{sorted(calibers)}",
        )


if __name__ == "__main__":
    unittest.main()

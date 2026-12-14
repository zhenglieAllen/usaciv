"""高速铁路营业里程：这一层原先混着年份，现在是一把尺子、一个时点。

这一层原先是 7 个省有值、其中 4 个停在 2024 年（辽宁、湖南、广东、青海），
3 个是 2025 年（江苏、安徽、广西）——横着比是假的。2026-12-14 那一轮把
**年份**对齐了，顺带修掉了挖掘规则里的两个洞。

**洞一：「里程」二字不是每处都写。** 辽宁写「其中，高速铁路2387公里」、湖南
写「其中，高速铁路2501.0公里」、青海写「其中高速铁路[6]218.43公里」——数在
「公里」前头，没有「里程」，规则读不出来。2024 年靠**人工转录**拿到了这三个
省，**规则的这个洞一直被人工转录盖着**。

**洞二：定义句里的数不是数。** 青海 2025 年公报末尾的名词解释里有一句
「高速铁路**是指**最高营运速度达到200公里/小时及以上的铁路」——那个 200 是
定义里的速度上限，不是青海的里程。规则现在认「是指」：定义句说的是「这个词
是什么意思」，不是「这个省有多少」。

**这一层还有一处要说清**：广东的措辞是「200km/h 以上标准**高快速铁路**运营
里程」——比「高速铁路」（250km/h 及以上）宽一层（含 200—250km/h 的线路）。
本项目自己的铁路里程规则早就用 (?<!高快速) 把这种写法排除在「铁路营业里程」
之外；这里保留广东这一格，是因为 2024 年那一格（2960 公里）用的也是同一个
措辞，两年口径一致。读数时须知这一层含 200—250km/h 的线路。

这一组测试守九件事：七个省的值写死在下面；同一把尺子、同一时点；**高速公路
不是高铁**；定义句不是数；广东的措辞写在 note 里；图层画的是这一层；缺着的
省写明为什么缺。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.sources.province_bulletins import RULES

ROOT = Path(__file__).resolve().parents[1]

#: 高速铁路营业里程，2025 年，逐省抄自各省 2025 年的统计公报。
#:
#: 六个省是机器读出来的（note 里写着「公报原文：…」），广东那一份是矢量 PDF，
#: 机器读不出来，人工把第 11 页渲染成图后逐字读的（2024 年那一格也是这么来的）。
HSR = {
    "210000": 2387.0,    # 辽宁：其中，高速铁路2387公里，增加173公里
    "320000": 2593.6,    # 江苏：其中高速铁路营业里程2593.6公里
    "340000": 2971.0,    # 安徽：其中高速铁路里程2971公里、居全国第3位
    "430000": 2501.0,    # 湖南：其中，高速铁路2501.0公里
    "440000": 3410.94,   # 广东：200km/h 以上标准高快速铁路运营里程3410.94公里
    "450000": 2487.0,    # 广西：其中，高速铁路营业里程2487公里
    "630000": 218.43,    # 青海：其中高速铁路[6]218.43公里
}


def _config(name: str) -> dict:
    return json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))


class HsrLayer(unittest.TestCase):
    def test_the_values_are_the_published_ones(self) -> None:
        """抄的值就是发表的值：七个数逐个写死。"""
        rows = _config("provinces")
        for code, value in HSR.items():
            rec = rows[code].get("hsr_km")
            self.assertIsNotNone(rec, f"{code} 没有高速铁路里程")
            self.assertAlmostEqual(rec["value"], value, places=2, msg=f"{code} 的值变了")

    def test_one_ruler_and_one_moment(self) -> None:
        """同一把尺子、同一时点：七个省都是 2025 年的数。"""
        rows = _config("provinces")
        for code in HSR:
            rec = rows[code]["hsr_km"]
            self.assertEqual(rec["year"], 2025, f"{code} 这一格不是 2025 年的数")
            self.assertEqual(rec["unit"], "公里")

    def test_the_layer_draws_this_figure(self) -> None:
        """图上「高速铁路」那一层画的就是这一格，年份说明要跟着。"""
        lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        layers = lenses["lenses"] if isinstance(lenses, dict) else lenses
        layer = next(l for l in layers if l.get("id") == "hsr")
        self.assertEqual(layer.get("metric"), "hsr_km")
        self.assertEqual(layer.get("year"), 2025)
        self.assertIn("2025", layer.get("year_note") or "")

    def test_the_whole_layer_is_one_year(self) -> None:
        """这一层不再混年份。"""
        rows = _config("provinces")
        years = {
            rows[c]["hsr_km"]["year"] for c in rows if rows[c].get("hsr_km")
        }
        self.assertEqual(years, {2025}, f"这一层又混年份了：{sorted(years)}")

    def test_the_expressway_is_not_high_speed_rail(self) -> None:
        """「高速公路2387公里」不是高铁里程。

        「里程」二字去掉以后，「高速公路」会被读成高铁——公路那条规则早用
        (?<!高速) 防过这一手（同一个坑，项目里交过一次学费）。这里靠写法本身
        挡住：「高速」必须带上「铁路」两个字才算。
        """
        rule = next(r for r in RULES if r.metric == "hsr_km")
        self.assertIsNone(
            re.search(rule.indicator, "高速公路2387公里"),
            "高速公路被读成高铁了",
        )
        self.assertIsNotNone(re.search(rule.indicator, "高速铁路2387公里"))
        self.assertIsNotNone(re.search(rule.indicator, "高速铁路营业里程2593.6公里"))
        self.assertIsNone(
            re.search(rule.indicator, "200km/h以上标准高快速铁路运营里程3410.94公里"),
            "「高快速铁路」不是高速铁路，指标词里不该出现",
        )

    def test_a_definition_is_not_a_figure(self) -> None:
        """定义句里的数不是数。

        青海 2025 年公报末尾的名词解释：「高速铁路是指最高营运速度达到200
        公里/小时及以上的铁路」——那个 200 是速度上限。
        """
        from pipeline.sources.province_bulletins import DEFINITION_WORDS

        self.assertIn("是指", DEFINITION_WORDS)
        rule = next(r for r in RULES if r.metric == "hsr_km")
        pattern = re.compile(
            rf"(?P<ind>{rule.indicator})[^。；！？，、]{{0,{rule.window}}}?"
            r"(?P<num>\d+(?:\.\d+)?)(?P<unit>公里)"
        )
        sentence = "高速铁路是指最高营运速度达到200公里/小时及以上的铁路"
        match = pattern.search(sentence)
        self.assertIsNotNone(match, "这条句子里的数读不出来了（规则写法变了？）")
        between = sentence[match.end("ind") : match.start("num")]
        self.assertTrue(
            any(w in between for w in DEFINITION_WORDS),
            "定义句没有被挡住——那个 200 会被当成青海的高铁里程",
        )

    def test_guangdong_s_wording_is_written_down(self) -> None:
        """广东那一格写的是「高快速铁路」，note 里要写明这个措辞差异。"""
        rows = _config("provinces")
        note = rows["440000"]["hsr_km"].get("note") or ""
        self.assertIn("高快速铁路", note)
        self.assertIn("200km/h", note)

    def test_the_missing_ones_say_why(self) -> None:
        """全国没有分地区的高铁里程表——缺着的省写明为什么。"""
        gaps = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        reason = (gaps.get("by_metric") or {}).get("provinces", {}).get("hsr_km") or ""
        self.assertTrue(reason, "高铁这一层没有写明为什么大部分省是空的")
        self.assertTrue(
            any(k in reason for k in ("年鉴", "统计年鉴", "表", "交通运输部", "国铁", "国家")),
            f"理由里没有说清查了哪里：{reason!r}",
        )


if __name__ == "__main__":
    unittest.main()

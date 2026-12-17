"""省那一层的「旅游收入」。

这一层**有两个口径**，原来混在一格里排着名次：

* **全口径**（`tourism_revenue`）——含入境游客的花费。地图「旅游」图层画的就是
  这一格：各省报的词不一样（「旅游总花费」「旅游业总收入」「国内外游客总花费」
  「游客旅游总花费」……），但**都是含入境的那一整个**。
* **国内口径**（`tourism_revenue_domestic`）——只算国内游客的花费。上海报的是
  「国内旅游收入 5666.81 亿元」，国际那一半另记在「国际旅游收入 148.35 亿美元」
  里；把这两类排在一条线上，比的是两件事。

所以这一层的名次只按**全口径**那一格排，地图也只画那一格；国内口径另存一格，
在档案里看得见，但不与全口径混在一起比。

这一组测试守的就是这件事：地图画的那一格必须是**同一把尺子、同一时点**，名次
不许混两格，两格的数不许互相矛盾（全口径不可能小于国内那一半）。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

FULL = "tourism_revenue"
DOMESTIC = "tourism_revenue_domestic"

#: 出处必须点名一个官方发布渠道。
#:
#: 「机关报」「日报」也在名单里：省委机关报（贵州日报、云南日报、宁夏日报……）
#: 是官方发布渠道，仓库里早有先例（宁夏那一格取的是宁夏日报数字报上刊的
#: 统计公报），这一层有些绝对额只在党报上发布（贵州的 9320.26 亿元）。
OFFICIAL = re.compile(
    r"统计局|人民政府|政府网|政府工作报告|发展改革|文化和旅游|文化广电|委员会|地方志"
    r"|新闻办|商务局|机关报|日报"
)

#: 注记里「= 甲 + 乙」那种写法：两个操作数加起来必须是这一格（容差 1%）。
SUM = re.compile(
    r"=\s*[^（(＝=]*?([0-9]+(?:\.[0-9]+)?)\s*\+\s*[^（(＝=]*?([0-9]+(?:\.[0-9]+)?)"
)


def _provinces() -> list[dict]:
    doc = json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.get("provinces", doc).values())


def _lenses() -> list[dict]:
    return json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]


class ProvinceTourismRevenueTest(unittest.TestCase):
    """省档案里「旅游收入」这一层的不变量。"""

    def test_the_map_layer_draws_one_caliber_and_one_year(self) -> None:
        """地图「旅游」图层画的那一格，必须是一把尺子、一个时点。

        这一层原先是「17 个省排一条线」——4 个省停在 2024 年，还有 4 个省报的是
        只算国内的那一半。混着铺在一条色带上，颜色不可比。
        """
        lens = next(l for l in _lenses() if l["id"] == "tourism")
        self.assertEqual(lens.get("metric"), FULL, "地图画的这一格变了——它必须是全口径那一格")
        years = {
            rec.get("year")
            for p in _provinces()
            for rec in [(p.get("metrics") or {}).get(FULL)]
            if isinstance(rec, dict) and rec.get("value") is not None
        }
        self.assertEqual(len(years), 1, f"地图那一格里混了年份：{sorted(years)}")
        self.assertGreater(len(years), 0, "地图那一格一个数都没有")

    def test_the_rank_never_mixes_the_two_cells(self) -> None:
        """名次只按全口径那一格排——国内口径另存一格，不参与。

        一座城可以两格都有数（上海：全口径 6723.65、国内 5666.81），但它排的
        是全口径那个；只报了国内那一半的省（天津、河北、内蒙古）根本不参与。
        """
        provinces = _provinces()
        full_count = sum(
            1
            for p in provinces
            if ((p.get("metrics") or {}).get(FULL) or {}).get("value") is not None
        )
        ranked = [p for p in provinces if (p.get("ranks") or {}).get("tourism")]
        self.assertGreaterEqual(len(ranked), 10, "名次几乎没有了，这道闸门没在干活")
        for p in ranked:
            full = (p.get("metrics") or {}).get(FULL) or {}
            self.assertIsNotNone(full.get("value"), f"{p['name']} 参与了名次，可它那一格是空的")
            self.assertAlmostEqual(
                float(p["ranks"]["tourism"]["value"]),
                float(full["value"]),
                places=4,
                msg=f"{p['name']} 的名次用的不是全口径那个数",
            )
        of = {p["ranks"]["tourism"]["of"] for p in ranked}
        self.assertEqual(of, {full_count}, "名次的分母与全口径那一格里的省数不符")

    def test_the_full_caliber_is_never_smaller_than_the_domestic_half(self) -> None:
        """全口径含入境，**不可能**比只算国内的那一半还小。

        同一省同一年两格都有数时，比一下——若反了，说明某一格抄错了口径。
        """
        both = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            full = m.get(FULL) or {}
            dom = m.get(DOMESTIC) or {}
            if not (isinstance(full, dict) and isinstance(dom, dict)):
                continue
            if full.get("value") is None or dom.get("value") is None:
                continue
            both += 1
            self.assertGreaterEqual(
                float(full["value"]),
                float(dom["value"]),
                f"{p['name']} 的全口径（{full['value']}）比国内那一半（{dom['value']}）还小",
            )
        self.assertGreaterEqual(both, 5, "两格都有数的省太少了，这道闸门没在干活")

    def test_the_domestic_cell_always_says_it_is_the_domestic_half(self) -> None:
        """国内口径那一格，每一格都要说得出它是国内那一半。"""
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(DOMESTIC)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "国内", note, f"{p['name']} 的国内口径那一格没说清它是国内那一半：{note[:60]!r}"
            )
        self.assertGreaterEqual(checked, 5, "国内口径那一格几乎是空的，这道闸门没在干活")

    def test_every_province_says_which_caliber_its_cell_is(self) -> None:
        """格子的悬停说明要说清这一格是哪一口径（构建时算好，前端只负责显示）。"""
        for p in _provinces():
            m = p.get("metrics") or {}
            has_full = (m.get(FULL) or {}).get("value") is not None
            has_dom = (m.get(DOMESTIC) or {}).get("value") is not None
            if not (has_full or has_dom):
                continue
            note = (p.get("yield_notes") or {}).get("tourism")
            self.assertTrue(note, f"{p['name']} 的旅游收入格子没有口径说明")
            self.assertIn("全口径", note, f"{p['name']} 的口径说明没说是哪一口径：{note[:60]!r}")

    def test_every_cell_is_published_by_an_official_source(self) -> None:
        """每一格都要说得出是谁发布的、发布在哪儿、原文长什么样。

        这一层各省各报各的——绝对额常常不在《统计公报》里（省文旅厅的报告、
        省新闻办的发布会、党报的数字报……），所以「出处」这一栏格外要紧：
        它是读者核对那一个数的唯一线索。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                checked += 1
                where = p.get("name") or p.get("code")
                self.assertEqual(rec.get("unit"), "亿元", f"{where} 的 {metric} 单位不是亿元")
                self.assertGreater(float(rec.get("value")), 0, f"{where} 的 {metric} 不是正数")
                self.assertIsInstance(rec.get("year"), int, f"{where} 的 {metric} 没写年份")
                source = rec.get("source") or ""
                self.assertRegex(
                    source, OFFICIAL, f"{where} 的 {metric} 的出处没点名官方机构：{source[:60]!r}"
                )
                self.assertTrue(
                    str(rec.get("url") or "").startswith("http"),
                    f"{where} 的 {metric} 没有可核对的地址",
                )
                note = rec.get("note") or ""
                self.assertTrue(
                    "原文" in note or "人工" in note,
                    f"{where} 的 {metric} 的注记里没有逐字原文：{note[:60]!r}",
                )
        self.assertGreaterEqual(checked, 20, "有数的格子太少了，这道闸门没在干活")

    def test_the_full_cell_says_it_is_the_full_caliber(self) -> None:
        """全口径那一格的注记必须说清：它是**含入境**的那一整个。

        这一层的名次与地图图层都按这一格排——读者若不知道它是含入境还是只算
        国内，看到的名次就会读成另一件事。
        """
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(FULL)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "全口径", note, f"{p.get('name')} 的全口径那一格没说清口径：{note[:60]!r}"
            )
        self.assertGreaterEqual(checked, 15, "全口径那一格几乎是空的，这道闸门没在干活")

    def test_the_two_cells_are_from_the_same_year(self) -> None:
        """两格都有数的省，两个数必须说的是同一年。

        全口径与国内那一半是**同一件事的两半**——跨年配对，比的就不是一件事了。
        """
        both = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            full = m.get(FULL) or {}
            dom = m.get(DOMESTIC) or {}
            if not (isinstance(full, dict) and isinstance(dom, dict)):
                continue
            if full.get("value") is None or dom.get("value") is None:
                continue
            both += 1
            self.assertEqual(
                full.get("year"),
                dom.get("year"),
                f"{p.get('name')} 的两格不是同一年：全口径 {full.get('year')}、"
                f"国内 {dom.get('year')}",
            )
        self.assertGreaterEqual(both, 5, "两格都有数的省太少了，这道闸门没在干活")

    def test_a_summed_figure_writes_out_its_operands(self) -> None:
        """人工加总的那一格：注记里两个操作数加起来必须是这一格。

        重庆那一格是加出来的（官方从没有发布过合计数），贵州那一格是用年鉴的
        两个分项验抄的——**注记里写了「= 甲 + 乙」，那两个数就得真的加起来是
        这一格**，否则读者按注记核对会算出一个不一样的数。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                hit = SUM.search(note)
                if not hit:
                    continue
                checked += 1
                a, b = float(hit.group(1)), float(hit.group(2))
                want = float(rec.get("value"))
                self.assertAlmostEqual(
                    a + b,
                    want,
                    delta=want * 0.01,
                    msg=f"{p.get('name')} 的 {metric}：注记里 {a} + {b} = {a + b}，"
                    f"这一格是 {want}",
                )
        self.assertGreaterEqual(checked, 2, "加总的格子太少了，这道闸门没在干活")


if __name__ == "__main__":
    unittest.main()

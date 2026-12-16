"""档案里的每一个数，它 note 里引用的那句话必须真的在说这一件事。

这一条闸门是 2026-12-14 那一轮加的，**当场抓到两个真错**：

* **重庆（省）**的「文化产业增加值」那一格记着 1401.30 亿元，note 里引的是
  「全市**旅游及相关产业**实现增加值1401.30亿元」——是旅游，不是文化；
* **重庆（市）**的同一格记着 1471.09 亿元，同一句话。

两个数都被当成「文化产业增加值」发布过。地图上「文化产业」这一层因此一直有
一个数**根本不是文化**（那一层本来就有 97% 是空的，所以这一格格外显眼）。

判据：note 里**机器读出来的那句引文**（`公报原文：` / `公报表格：` 之后、
人写的补充说明之前）必须含这个指标的关键词。

* 人工补的话（`人工逐行核对`、年鉴的核对过程）不算——那些 note 写的是核对
  办法，不是引文，所以闸门只看带「公报原文」「公报表格」的 note。
* 关键词按指标列在下面。**指标在表里、却带引文**的，一律失败——新加一个
  指标却不给它写关键词，等于悄悄绕过这道闸门。
"""

from __future__ import annotations

import json
import unittest

from pipeline.core.paths import CONFIG

#: 每个指标在公报里会怎么被写。引文里至少要有一个这些词。
#:
#: 写法不止一种，所以给的是一组：「高速铁路」与「高快速铁路」是两回事
#: （广东那一份写的是「200km/h 以上标准高快速铁路运营里程」），但都在这一层里。
KEYWORDS: dict[str, tuple[str, ...]] = {
    "airport_passengers": ("旅客吞吐量", "进出港旅客"),
    "electricity_local": ("发电量",),
    "forest_cover": ("森林覆盖率",),
    "gdp": ("生产总值",),
    "gdp_per_capita": ("人均",),
    "gdp_primary": ("第一产业",),
    "gdp_secondary": ("第二产业",),
    "gdp_tertiary": ("第三产业",),
    "gdp_tertiary_culture": ("文化产业", "文化及相关产业"),
    "grain_output": ("粮食",),
    "hospital_beds": ("床位", "病床"),
    "hsr_km": ("高速铁路", "高快速铁路", "高铁"),
    "mineral_output": ("原煤", "原油", "铁矿", "原铝"),
    "new_jobs": ("城镇新增就业",),
    "patents": ("专利",),
    "patents_local": ("专利",),
    "per_capita_income": ("可支配收入",),
    "population": ("人口",),
    "port_throughput": ("吞吐量",),
    "railway_km": ("铁路",),
    "rnd_spend": ("研究与试验发展", "R&D", "研发费用"),
    "road_km": ("公路",),
    "tourism_revenue": ("旅游", "游客"),
    "tourism_revenue_domestic": ("旅游", "游客"),
    "unemployment": ("失业率",),
    "universities": ("高等学校", "高等院校", "高校", "大学"),
    "university_students": ("在校生", "在校学生", "大学生", "本专科", "高等教育", "高等学校"),
    "urbanization_rate": ("城镇化率", "城镇"),
    "water_resources": ("水资源",),
}

#: 引文在 note 里的开头标记。人工补的话没有这两个标记。
QUOTE_MARKERS = ("公报原文：", "公报表格：")


def _quote(note: str) -> str:
    """note 里机器读出来的那句引文。

    `公报原文：……` 之后是引文；`**` 之后是人补的话（`note` 里 `**…**` 标强调，
    界面上会显示成强调）。所以引文取到第一个 `**` 为止。
    """
    for marker in QUOTE_MARKERS:
        if marker in note:
            text = note.split(marker, 1)[1]
            return text.split("**", 1)[0]
    return ""


def _rows(name: str) -> dict[str, dict]:
    doc = json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))
    if name == "cities" and isinstance(doc.get("cities"), dict):
        doc = doc["cities"]
    return {code: row for code, row in doc.items() if isinstance(row, dict)}


class NoteMatchesTheMetric(unittest.TestCase):
    def test_the_quote_names_the_thing_it_is_quoted_for(self) -> None:
        """引文里必须有这个指标的关键词。"""
        checked = 0
        for name in ("provinces", "cities"):
            for code, row in _rows(name).items():
                for metric, rec in row.items():
                    if not isinstance(rec, dict):
                        continue
                    quote = _quote(rec.get("note") or "")
                    if not quote:
                        continue
                    checked += 1
                    keywords = KEYWORDS.get(metric)
                    self.assertIsNotNone(
                        keywords,
                        f"{name} {code} 的 {metric} 带了引文，却没在 KEYWORDS 里写关键词——"
                        "新加指标要一并写上，否则这道闸门对它无效",
                    )
                    self.assertTrue(
                        any(k in quote for k in keywords),
                        f"{name} {code} 的 {metric} 引的那句话里没有它的关键词：{quote[:120]!r}",
                    )
        self.assertGreater(checked, 300, "引文少得不对劲，闸门可能没生效")

    def test_the_wrong_figures_are_gone(self) -> None:
        """重庆的「文化产业增加值」那两个数（其实是旅游口径）不许再回来。

        光有上面那道闸门不够：将来谁把旅游的数又抄进这一格，闸门会拦住，
        但档案里**已经**有过一次，得留一条记录说明这件事。
        """
        for name, code in (("provinces", "500000"), ("cities", "500000")):
            row = _rows(name)[code]
            rec = row.get("gdp_tertiary_culture")
            self.assertIsNone(
                rec,
                f"{name} {code} 的文化产业增加值那一格又是旅游口径的数了",
            )
            reasons = json.loads(
                (CONFIG / "known_gaps.json").read_text(encoding="utf-8")
            )
            reason = (reasons.get(name) or {}).get(code, {}).get("gdp_tertiary_culture") or ""
            self.assertIn("旅游", reason, "空着的格子必须写清为什么空")


if __name__ == "__main__":
    unittest.main()

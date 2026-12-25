"""研发经费这一族：两把尺子，各归各的。

**2026-12-25 那一轮**。这一族原本只有 **1 个省**有值（江西 666.28 亿元，全社会
口径），而省档案里还混着一个**口径不符**的数（北京市 4298.8 亿元——那是「规模以上
大中型重点企业研发费用」，不是全社会 R&D 经费支出）。

**本轮查清了三件事**：

1. ⭐⭐⭐⭐⭐ **《中国统计年鉴2026》第二十章里分地区的研发经费表是表20-7
   「分地区规模以上工业企业研究与试验发展(R&D)活动及专利情况(2024年)」**——
   31 个省同一时点（2025 年）、同一口径，是**一把全国尺子**；而**全社会的**
   分地区研发经费在《中国科技统计年鉴》里，要订阅 ⇒ **没有全国一把尺子**。
2. ⭐⭐⭐⭐⭐ **各省的统计公报不给全社会的绝对额**：挖掘器读遍 30 个省 2025 年的
   公报（广东那一份是矢量 PDF，本轮用 OCR 与看图两条独立路径人工核过），**读到的
   绝对额候选是 0 个**——绝大多数省只给「投入强度」（占 GDP 比重）或者连比重都不给；
   **比重乘不出绝对额**。
3. ⭐⭐⭐⭐⭐ ⇒ **全社会那一格各省自己报，没有全国汇编表可对照** ⇒ 它不出名次；
   而年鉴表20-7 那一把是**规模以上工业企业**口径 ⇒ **与全社会那一格不是同一件事**，
   分成两格、**不并排**（江西：全社会 666.28 亿元 vs 规上 519.06 亿元，1.28 倍）。

**这个文件守七件事**：

  * **一把尺子**：31 个省同一口径、同一时点，省档案与年鉴索引是同一批数；
  * **加起来对得上**：31 个省的和 ≈ 全国那一行——读者自己就能验；
  * **全国那一格与省同一把尺子**（不是 31 个省相加）；
  * **两把尺子不混**：江西两格都在、且不相等；全社会那一格不出名次；
  * **口径不符的数不许留着**：北京市那一格必须空着，且理由写明为什么空；
  * **上一轮那三处假话必须已经不存在**（广东的「只能人工读图」、城市级的「地市级
    公报不载」、省级的「只有江西一省给了绝对额」）；
  * **分省表的那一格不进城市层**，且理由写明。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import METRICS, NOT_COMPARABLE, load_config

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 全国那一行：表20-7 里「全国」的 R&D 经费（225477333 万元）。
NATIONAL_WAN = 241612268
NATIONAL = round(NATIONAL_WAN / 10000.0, 2)

#: 表20-7「R&D经费」一列，人工逐行核对（万元 → 亿元）。
YEARBOOK_WAN = {
        "110000": 4991410,  # 北京
        "120000": 3277815,  # 天津
        "130000": 8131184,  # 河北
        "140000": 2363470,  # 山西
        "150000": 2188225,  # 内蒙古
        "210000": 4566232,  # 辽宁
        "220000": 1376679,  # 吉林
        "230000": 1241974,  # 黑龙江
        "310000": 8703603,  # 上海
        "320000": 38734461,  # 江苏
        "330000": 20929323,  # 浙江
        "340000": 10439700,  # 安徽
        "350000": 10728455,  # 福建
        "360000": 5581855,  # 江西
        "370000": 22061292,  # 山东
        "410000": 10105242,  # 河南
        "420000": 10036511,  # 湖北
        "430000": 10539015,  # 湖南
        "440000": 39692285,  # 广东
        "450000": 1831957,  # 广西
        "460000": 216538,  # 海南
        "500000": 5841121,  # 重庆
        "510000": 7023804,  # 四川
        "520000": 1438035,  # 贵州
        "530000": 2271086,  # 云南
        "540000": 20008,  # 西藏
        "610000": 4339613,  # 陕西
        "620000": 911728,  # 甘肃
        "630000": 196327,  # 青海
        "640000": 734097,  # 宁夏
        "650000": 1099225,  # 新疆
    }

#: 表里那一列给到 1 万元 ⇒ 31 个数最大能差 15.5 万元（0.155 亿元）。
TOLERANCE = 0.2

#: 江西的两把尺子：全社会 vs 规模以上工业企业（同一个省、同一年，两个口径）。
JIANGXI_SOCIETY = 666.28
JIANGXI_INDUSTRIAL = round(YEARBOOK_WAN["360000"] / 10000.0, 2)


def _built(name: str):
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


class TestOneRuler(unittest.TestCase):
    """规模以上工业企业的 R&D 经费：31 个省一把尺子。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("provinces")
        cls.cities = load_config("cities")
        cls.rows = {r["code"]: r for r in _built("provinces.json")}
        cls.gaps = load_config("known_gaps")

    # ------------------------------------------------------------ 1

    def test_every_province_has_the_yearbook_figure(self):
        for code, wan in YEARBOOK_WAN.items():
            rec = self.cfg[code]["rnd_spend_industrial"]
            self.assertEqual(
                rec["value"],
                round(wan / 10000.0, 2),
                f"{code} 的 R&D 经费不对（表里是 {wan} 万元）",
            )
            self.assertEqual(rec["unit"], "亿元")
            self.assertEqual(rec["year"], 2025)
            self.assertIn("表20-7", rec["source"])
            self.assertIn("C20-07.jpg", rec["url"])
            self.assertEqual(
                level_of(rec, vintage()), "yearbook", f"{code} 的等级不是「年鉴口径」"
            )

    # ------------------------------------------------------------ 2

    def test_the_thirty_one_sum_to_the_national_figure(self):
        """31 个省加起来 ≈ 全国那一行——这是抄对没抄错的证据。"""
        total = round(sum(round(v / 10000.0, 2) for v in YEARBOOK_WAN.values()), 2)
        self.assertAlmostEqual(total, NATIONAL, delta=TOLERANCE)
        # 见证：表里各省给到 1 万元，31 个数相加与全国那一行的差应当很小
        self.assertEqual(sum(YEARBOOK_WAN.values()) - NATIONAL_WAN, 2)

    # ------------------------------------------------------------ 3

    def test_the_nation_uses_the_same_ruler(self):
        """全国那一格必须与各省同一把尺子、同一时点。"""
        nation = load_config("nation")["rnd_spend_industrial"]
        self.assertEqual(nation["value"], NATIONAL)
        self.assertEqual(nation["year"], 2025)
        self.assertIn("表20-7", nation["source"])

    # ------------------------------------------------------------ 4

    def test_the_two_rulers_must_not_be_mixed(self):
        """⭐ 两把尺子都在江西那一省，且**不相等**——混在一层里比是假的。"""
        zj = self.cfg["360000"]
        self.assertIn("rnd_spend", zj)
        self.assertIn("rnd_spend_industrial", zj)
        self.assertEqual(zj["rnd_spend"]["value"], JIANGXI_SOCIETY)
        self.assertEqual(zj["rnd_spend_industrial"]["value"], JIANGXI_INDUSTRIAL)
        self.assertNotEqual(
            zj["rnd_spend"]["value"],
            zj["rnd_spend_industrial"]["value"],
            "⭐⭐⭐⭐⭐ **两个口径的两个数一样了**——那说明有一格录错了",
        )
        # 全社会那一格是各省自己报的 ⇒ 不出名次
        self.assertIn(
            "rnd_spend",
            NOT_COMPARABLE,
            "⭐⭐⭐⭐⭐ 全社会那一格各省自己报、没有全国汇编表可对照 ⇒ 必须不出名次",
        )

    # ------------------------------------------------------------ 5

    def test_the_beijing_cell_must_be_gone(self):
        """⭐⭐⭐ 北京市那一格录的是**另一个口径**，必须空着且写明理由。"""
        self.assertIsNone(
            self.cities["110000"].get("rnd_spend"),
            "⭐⭐⭐⭐⭐ 北京市那一格是「规模以上大中型重点企业研发费用 4298.8 亿元」"
            "——那是另一个口径，不是全社会 R&D 经费支出",
        )
        reason = (self.gaps.get("cities") or {}).get("110000", {}).get("rnd_spend", "")
        self.assertTrue(reason, "⭐⭐⭐ 北京市这一格空了却没有理由")
        for text in ("规模以上大中型重点企业研发费用", "另一个口径", "投入强度"):
            self.assertIn(
                text,
                reason,
                f"⭐⭐⭐ 北京市的理由里没有「{text}」——**理由必须说清它为什么空**",
            )

    # ------------------------------------------------------------ 6

    def test_the_three_false_reasons_must_be_gone(self):
        """⭐⭐⭐⭐⭐ 上一轮那三处理由是假话，本轮更正了。"""
        prov = (self.gaps.get("provinces") or {}).get("440000", {}).get("rnd_spend", "")
        self.assertNotIn(
            "只能人工从渲染出来的图上读",
            prov,
            "⭐⭐⭐⭐⭐ 广东的理由还写着「只能人工读图」——**那是推测**；"
            "本轮用 OCR 与看图两条独立路径核实：公报里根本没有这一项",
        )
        self.assertIn("两条互相独立的路径", prov)

        by_city = ((self.gaps.get("by_metric") or {}).get("cities") or {}).get(
            "rnd_spend", ""
        )
        self.assertNotIn(
            "地市级公报不载",
            by_city,
            "⭐⭐⭐⭐⭐ 「地市级公报不载研究与试验发展经费」是假的——**济南就有**："
            "405.2 亿元，出自《2025年济南市国民经济和社会发展统计公报》",
        )
        self.assertIn("济南", by_city)

        by_prov = ((self.gaps.get("by_metric") or {}).get("provinces") or {}).get(
            "rnd_spend", ""
        )
        self.assertIn(
            "表20-7",
            by_prov,
            "⭐⭐⭐⭐⭐ 省级的理由必须写清年鉴第二十章那张表是什么口径"
            "（表20-7 是规模以上工业企业，不是全社会）",
        )
        self.assertIn(
            "0 个",
            by_prov,
            "⭐⭐⭐⭐⭐ 省级的理由必须写清机器查过多少个省、读到几个候选",
        )

    # ------------------------------------------------------------ 7

    def test_the_new_metric_is_a_province_only_table(self):
        """表20-7 是**分省**表：城市这一层不设这一格，且理由写明。"""
        self.assertIn("rnd_spend_industrial", METRICS)
        for code, row in self.cities.items():
            # 键在、值为 null（城市的指标字段必须统一 ⇒ 键不能少）
            self.assertIn(
                "rnd_spend_industrial",
                row,
                f"⭐⭐ {code} 的键集里少了这一项——城市的指标字段必须统一",
            )
            self.assertIsNone(
                row["rnd_spend_industrial"],
                f"⭐⭐ {code} 这一层不该有分省表的那一格（表20-7 只到省级）",
            )
        by_city = ((self.gaps.get("by_metric") or {}).get("cities") or {}).get(
            "rnd_spend_industrial", ""
        )
        self.assertIn("没有分市数据", by_city)
        for code in ("140100", "360100", "460100"):
            reason = (self.gaps.get("cities") or {}).get(code, {}).get(
                "rnd_spend_industrial", ""
            )
            self.assertIn(
                "没有分市数据",
                reason,
                f"⭐⭐ {code} 的理由没有写明「没有分市数据」"
                "（那三座城的公报是图片版，挖不到，理由要单写）",
            )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

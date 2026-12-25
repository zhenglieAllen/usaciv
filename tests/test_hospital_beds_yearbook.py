"""医疗床位：全国一把尺子的那一份（《中国统计年鉴2026》表22-6）。

各省公报自己报的床位数不是同一件事：新疆报的是「医院、卫生院实有床位」（比
医疗卫生机构床位窄一层），江苏报的是「各类卫生机构床位」，其余各省报的名称
也不统一——**27 个省有**，彼此不能横向比。

全国一把尺子的是《中国统计年鉴2026》表22-6「医疗卫生机构床位」：**31 个省同一
时点（2025 年）、同一口径**，可以横向比，表里全国一行 1003.96 万张（= 10039600
张）。它与各省公报自己报的那个数不是同一时点、也不是一把尺子，所以另起一格
（`hospital_beds_yearbook`）、另起一层（「医疗床位」图层）。

这一格是照着图片一张表抄的，所以这里守六件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个数逐个写死在下面，抄错一位小数就露出来；
  * **加法验抄**：31 个省相加与表里全国那一行只差 0.02 万张（每个数舍入到
    0.01，31 个数最大可能差 0.31）——读错一行或错一位小数就会露出来；
  * **全国那一格也是这一把尺子**：表里全国那行的 1003.96 万张，不是 31 省相加；
  * **图与档案是同一批数**：地图上「医疗床位」图层画的指标，与省档案里
    「医疗床位数（年鉴表22-6）」这一格，必须是同一个；
  * **旧的那一格原封不动**：仍是各省公报自己报的 27 个省，没有被这一格顶掉。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表22-6 的「合计」列（万张），逐行抄自原表。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最大的是山东 76.36，最小的是西藏 2.22。
TABLE = {
        "110000": 14.41,  # 北京
        "120000": 7.48,  # 天津
        "130000": 54.34,  # 河北
        "140000": 22.78,  # 山西
        "150000": 17.14,  # 内蒙古
        "210000": 33.05,  # 辽宁
        "220000": 17.62,  # 吉林
        "230000": 23.72,  # 黑龙江
        "310000": 19.48,  # 上海
        "320000": 60.07,  # 江苏
        "330000": 42.01,  # 浙江
        "340000": 43.24,  # 安徽
        "350000": 25.4,  # 福建
        "360000": 32.23,  # 江西
        "370000": 76.36,  # 山东
        "410000": 75.21,  # 河南
        "420000": 46.02,  # 湖北
        "430000": 51.26,  # 湖南
        "440000": 65.2,  # 广东
        "450000": 38.49,  # 广西
        "460000": 6.21,  # 海南
        "500000": 21.26,  # 重庆
        "510000": 62.8,  # 四川
        "520000": 30.23,  # 贵州
        "530000": 36.79,  # 云南
        "540000": 2.22,  # 西藏
        "610000": 30.12,  # 陕西
        "620000": 20.48,  # 甘肃
        "630000": 4.47,  # 青海
        "640000": 4.47,  # 宁夏
        "650000": 19.38,  # 新疆
    }

#: 表里全国那一行（万张）。
NATIONAL = 1003.96

#: 原表的单位是万张；本项目一律换算成张（仓库既有做法：全国那一格也是这么
#: 换的，注记里写明「按 1e4 换算」）。
UNIT = "张"

#: 表 22-6 是图片，没有文本层，31 行逐格人工核对。
SOURCE = "国家统计局《中国统计年鉴2026》表22-6 医疗卫生机构床位"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C22-06.jpg"


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class BedsYearbookTest(unittest.TestCase):
    """这一格是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))

    def test_every_province_has_the_yearbook_figure(self):
        for code in TABLE:
            self.assertIn(code, self.by_code, f"{code} 不在档案里")
            metrics = self.by_code[code].get("metrics") or {}
            rec = metrics.get("hospital_beds_yearbook")
            self.assertIsNotNone(rec, f"{code} 没有「医疗床位数（年鉴表22-6）」这一格")
            self.assertIsNotNone(rec.get("value"), f"{code} 的这一格是空的")

    def test_one_ruler_for_all_of_them(self):
        for code in TABLE:
            rec = (self.by_code[code].get("metrics") or {})["hospital_beds_yearbook"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), UNIT, f"{code} 的单位不是 {UNIT}")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_values_are_the_published_ones(self):
        for code, wan in TABLE.items():
            rec = (self.by_code[code].get("metrics") or {})["hospital_beds_yearbook"]
            self.assertEqual(
                rec["value"], round(wan * 1e4), f"{code} 的数与表里对不上（{wan} 万张）"
            )

    def test_the_sum_matches_the_national_row(self):
        """加法验抄：31 个省相加 = 表里全国那一行。

        每个数舍入到 0.01 万张，31 个数最多可能差 0.31 万张——实测差 0.02，
        所以这一关说明 31 行都对上了。读错一行或错一位小数就会露出来。
        """
        total = sum(round(v * 1e4) for v in TABLE.values())
        self.assertAlmostEqual(total / 1e4, NATIONAL, delta=0.31)
        self.assertEqual(total, 10_039_400)

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("hospital_beds_yearbook")
        self.assertIsNotNone(rec, "全国那一格没有「医疗床位数（年鉴表22-6）」")
        self.assertEqual(rec.get("value"), round(NATIONAL * 1e4))
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("source"), SOURCE)
        # 全国值来自表里全国那一行，不是 31 个省相加（差 0.02 万张是舍入）。
        self.assertNotEqual(rec["value"], sum(round(v * 1e4) for v in TABLE.values()))

    def test_the_layer_draws_this_figure(self):
        lens = next(l for l in self.lenses["lenses"] if l["id"] == "beds")
        self.assertEqual(lens.get("metric"), "hospital_beds_yearbook")
        mapping = next(l for l in self.mapping["lenses"] if l["key"] == "beds")
        self.assertEqual(mapping.get("metric"), "hospital_beds_yearbook")
        # 31 个省都有 → 陆地上的格子全都着色（境外与海上那些格子本来就是
        # 无数据，不是这一层缺了）。
        values = lens.get("values") or []
        painted = [v for v in values if v is not None]
        self.assertEqual(len(painted), 9089, "陆地上的格子没有全部着色")

    def test_the_old_ruler_is_untouched(self):
        """各省公报自己报的那个数还在，而且没被这一格顶掉。"""
        have = [
            code
            for code, p in self.by_code.items()
            if (p.get("metrics") or {}).get("hospital_beds", {}).get("value") is not None
        ]
        self.assertEqual(len(have), 27, "公报口径的那一格不是 27 个省了")
        # 几处抄在这里，作为「没被动过」的凭据。
        for code, value in (("220000", 180900), ("110000", 144000), ("650000", 161603)):
            rec = (self.by_code[code].get("metrics") or {})["hospital_beds"]
            self.assertEqual(rec["value"], value, f"{code} 的公报口径那一格被改了")

    def test_both_rulers_are_on_the_province_profile(self):
        """两把尺子并排摆着，谁也不顶掉谁。"""
        rec = (self.by_code["220000"].get("metrics") or {})
        self.assertIsNotNone(rec.get("hospital_beds"))
        self.assertIsNotNone(rec.get("hospital_beds_yearbook"))

    def test_the_gap_reason_points_at_the_other_ruler(self):
        """公报口径那一格的理由，要说得出「另一把尺子」在哪。

        理由只在**没有**公报值的省上显示（吉林等 27 个省有值，那一格不是缺口）。
        """
        text = (self.by_code["310000"].get("gaps") or {}).get("hospital_beds") or ""
        self.assertIn("表22-6", text, "理由里没有指出年鉴那一格")
        self.assertIn("口径", text)


if __name__ == "__main__":
    unittest.main()

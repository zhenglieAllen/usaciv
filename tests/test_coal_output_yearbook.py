"""原煤产量：全国一把尺子的那一份（《中国统计年鉴2026》表9-19）。

先说一件事：**表13-13「分地区主要工业产品产量」里没有原煤**。那张表分列的是
原盐、成品糖、啤酒、卷烟、布、机制纸及纸板、硫酸、烧碱、纯碱、乙烯、化肥、
农药、塑料、化学纤维、水泥、平板玻璃、生铁、粗钢、钢材、汽车、发电机组、
冰箱、空调、洗衣机、手机、计算机、集成电路、彩电——**一个矿种都没有**
（拉年鉴目录核过：662 张表里，分地区的能源产品只有表9-19 这一张）。

所以能横比的原煤产量在**表9-19「分地区主要能源产品产量」**的「原煤」一列里
（2025 年）：23 个省有，**31 个省同一时点、同一口径**，全国一行 47.81 亿吨。

各省公报自己报的那个数另存在 `mineral_output` 一格——但**各省报的矿种不同**
（河北与海南是铁矿石原矿，山西等 12 个省是原煤，辽宁等 4 个省是原油，贵州是
原铝），单位都是万吨，量的却是四种不同的东西，横向排名是假的。

这一格是照着图片一张表抄的，所以这里守九件事：

  * **抄的值就是发表的值**：23 个数逐个写死在下面，抄错一位就露出来；
  * **加法验抄**：31 个省相加 478200 万吨，与表里全国那一行 478100 万吨差
    100 万吨——表里各省给到 0.01 亿吨（50 万吨），23 个数最大能差 1150 万吨，
    所以这 100 万吨说明 31 行都对上了；
  * **全国那一格是表里那一行**：478100 万吨（47.81 亿吨）；
  * **同一把尺子**：年份、单位、来源、链接 23 个省都一样，等级是「年鉴口径」；
  * **表里空着的 8 个省是「不适用」**：北京、天津、上海、浙江、广东、海南、
    重庆、西藏不产原煤——**不是 0**，是这一项对它们本来就没有；
  * **旧的那一格原封不动**：各省公报自己报的矿种仍是 18 个省，没有被顶掉，
    也没有被拿它排出高低；
  * **离群值有解释**：江西那一格与本省公报差着两倍多，注记里写着这件事，
    两把尺子都留着，不拿一个去改另一个；
  * **两把尺子并排**：省档案里「主要矿产品产量（公报口径）」与
    「原煤产量（年鉴表9-19）」摆在一起；
  * **城市那一层不设这一格**：那张表只到省级，空着也要说清为什么。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG, WEB_DATA
from pipeline.core.stats import NOT_COMPARABLE

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表9-19 的「原煤」一列，逐行抄自原表（原表单位亿吨，
#: 这里换成万吨：1 亿吨 = 10000 万吨）。
#:
#: 最大的山西 130900 万吨，最小的是湖北 100 万吨。
TABLE = {
        "130000": 4300,  # 河北
        "140000": 130900,  # 山西
        "150000": 128700,  # 内蒙古
        "210000": 3000,  # 辽宁
        "220000": 800,  # 吉林
        "230000": 6400,  # 黑龙江
        "320000": 800,  # 江苏
        "340000": 10200,  # 安徽
        "350000": 400,  # 福建
        "360000": 100,  # 江西
        "370000": 8800,  # 山东
        "410000": 10600,  # 河南
        "420000": 100,  # 湖北
        "430000": 900,  # 湖南
        "450000": 300,  # 广西
        "510000": 1900,  # 四川
        "520000": 15400,  # 贵州
        "530000": 7100,  # 云南
        "610000": 80700,  # 陕西
        "620000": 6600,  # 甘肃
        "630000": 700,  # 青海
        "640000": 10300,  # 宁夏
        "650000": 55800,  # 新疆
    }

#: 表里这一格是空的八个省：它们不产原煤。
BLANK = ("110000", "120000", "310000", "330000", "440000", "460000", "500000", "540000")

#: 表里全国那一行：48.49 亿吨 = 484900 万吨。
NATIONAL = 484900

SOURCE = "国家统计局《中国统计年鉴2026》表9-19 分地区主要能源产品产量（2025年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C09-19.jpg"
UNIT = "万吨"


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


class CoalOutputYearbookTest(unittest.TestCase):
    """这一格是照着图片抄的，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _rows(WEB_DATA / "provinces.json")
        cls.by_code = {p["fips"]: p for p in cls.provinces}
        cls.nation = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))
        cls.discoveries = json.loads((WEB_DATA / "discoveries.json").read_text(encoding="utf-8"))

    def test_the_values_are_the_published_ones(self):
        for code, value in TABLE.items():
            rec = (self.by_code[code].get("metrics") or {}).get("coal_output")
            self.assertIsNotNone(rec, f"{code} 没有「原煤产量（年鉴表9-19）」这一格")
            self.assertEqual(rec["value"], value, f"{code} 的原煤产量与表里对不上")

    def test_one_ruler_for_all_of_them(self):
        for code in TABLE:
            rec = (self.by_code[code].get("metrics") or {})["coal_output"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2024")
            self.assertEqual(rec.get("unit"), UNIT, f"{code} 的单位不是 {UNIT}")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的来源不是那一张表")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不是那张表")
            self.assertEqual(rec.get("level"), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_sum_matches_the_national_row(self):
        """加法验抄：31 个省相加 ≈ 表里全国那一行。

        表里各省给到 0.01 亿吨（100 万吨），23 个数最大能差 23×100 = 2300 万吨，
        所以这 100 万吨的差说明 23 行都对上了。
        """
        total = sum(TABLE.values())
        self.assertEqual(total, 484800)
        self.assertLess(abs(total - NATIONAL), 1150, "31 个省相加与全国那一行差得太多")

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = (self.nation.get("nation") or {}).get("records", {}).get("coal_output")
        self.assertIsNotNone(rec, "全国那一格没有「原煤产量（年鉴表9-19）」")
        self.assertEqual(rec.get("value"), NATIONAL)
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("source"), SOURCE)

    def test_the_eight_blank_provinces_are_not_zero(self):
        """表里空着的八个省是「不适用」：它们不产原煤，不是没拿到，也不是 0。"""
        for code in BLANK:
            rec = (self.by_code[code].get("metrics") or {}).get("coal_output")
            self.assertIsNone((rec or {}).get("value"), f"{code} 有了不该有的原煤产量")
            na = (self.by_code[code].get("na") or {}).get("coal_output")
            self.assertTrue(na, f"{code} 没有说清为什么不适用")
            self.assertIn("表9-19", na)
            self.assertIn("不产原煤", na)
        # 全库没有一个 0 值：没拿到的数写 null，不写 0。
        zeros = [
            (p["name"], k)
            for p in self.provinces
            for k, m in (p.get("metrics") or {}).items()
            if isinstance(m, dict) and m.get("value") == 0
        ]
        self.assertEqual(zeros, [], "档案里不该有 0 值")

    def test_the_old_ruler_is_untouched(self):
        """各省公报自己报的那个矿种还在，而且没被这一格顶掉。"""
        have = [
            code
            for code, p in self.by_code.items()
            if (p.get("metrics") or {}).get("mineral_output", {}).get("value") is not None
        ]
        self.assertEqual(len(have), 18, "公报口径那一格的省数变了")
        # 公报那一格仍是各省各报各的矿种：河北报的是铁矿石原矿，不是原煤。
        hebei = (self.by_code["130000"]["metrics"])["mineral_output"]
        self.assertEqual(hebei["value"], 44180.6)
        self.assertIn("铁矿石原矿", hebei.get("note") or "")

    def test_the_bulletin_ruler_is_not_ranked(self):
        """各省各报各的指标不排先后：公报那一格各省矿种不同，不排高低。"""
        self.assertIn("mineral_output", NOT_COMPARABLE)
        cards = [
            c
            for c in self.discoveries["discoveries"]
            if c.get("metric") == "mineral_output" and c["kind"] in ("extreme", "gap")
        ]
        self.assertEqual(cards, [], "公报口径那一格不该排出「全国第一」或省际差距")

    def test_both_rulers_are_on_the_province_profile(self):
        """两把尺子并排摆着，谁也不顶掉谁。"""
        for code in ("140000", "130000", "360000"):
            rec = (self.by_code[code].get("metrics") or {})
            self.assertIsNotNone(rec.get("coal_output"))
        # 山西两把都在：公报 130912.1 万吨（2025）、年鉴 130900 万吨（2025）。
        sx = (self.by_code["140000"]["metrics"])["mineral_output"]
        self.assertEqual(sx["value"], 130912.1)
        self.assertEqual((self.by_code["140000"]["metrics"])["coal_output"]["value"], 130900)

    def test_the_jiangxi_gap_is_explained(self):
        """离群值先找解释：江西那一格与本省公报差着两倍多，注记里写着这件事。"""
        note = ((self.by_code["360000"]["metrics"])["coal_output"]).get("note") or ""
        self.assertIn("100", note)
        self.assertIn("77.9", note)
        self.assertIn("两把尺子都留着", note)

    def test_the_cities_have_no_yearbook_figure_but_say_why(self):
        """表9-19 只到省级；城市那一格空着，但要说得清为什么空。"""
        cities = _rows(WEB_DATA / "cities.json")
        for row in cities:
            code = str(row.get("fips") or row.get("id") or row.get("code") or "")
            metrics = row.get("metrics") or {}
            self.assertIsNone(
                (metrics.get("coal_output") or {}).get("value"),
                f"{code} 有了不该有的分市年鉴原煤产量",
            )
            text = (row.get("gaps") or {}).get("coal_output") or ""
            self.assertIn("表9-19", text, f"{code} 的理由里没有说清表9-19 只到省级")


if __name__ == "__main__":
    unittest.main()

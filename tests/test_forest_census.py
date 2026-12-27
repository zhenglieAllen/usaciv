"""森林覆盖率：全国一把尺子的那一份（第九次全国森林资源清查）。

各省官方公布的森林覆盖率不是同一件事：有的按年度普查成果、有的按本省
监测，浙江 2025 年还改了口径，天津那个是「一级管控区内」的，彼此不能横向
比——**2026-12-26 那一轮之九把各省林草局／省政府门户／规划文件逐个查过，
19 个省有**，其余 12 个省的官方现行值**就是那一个 2024 普查本身**（或同源的
另一种算法）⇒ 那不是另一把尺子，不另立一个数。

全国一把尺子的是《中国统计年鉴2025》表8-21「分地区森林资源情况」：**第九次
全国森林资源清查（2014—2018）**的资料，31 个省同一个时点、同一把尺子，可以
横向比，全国一行 22.96%。它与各省自己报的那个数不是一个时点，所以另起一格
（`forest_cover_census`）、另起一层（「森林覆盖（第九次清查）」）。

这一格是照着图片一张表一张表抄的，所以这里守六件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个覆盖率逐个写死在下面，抄错一位小数就露出来；
  * **图与档案是同一批数**：地图上「森林覆盖」图层画的指标，与省档案里
    「生态」这一格用的指标，必须是同一个；
  * **全国那一格也是这一把尺子**：22.96，不是另一个口径的 25.09；百分比
    不能相加，所以全国值只能来自表里全国那一行；
  * **「各省现行口径」那一格不被这一格顶掉**：它有 19 个省，各自带出处；它与
    这一格是**两把尺子**（判据是「官方现行值是不是同一个普查」）；
  * **同源的不许灌进来**：官方现行值**就是那一个 2024 普查本身**的 9 个省
    （江苏／陕西／西藏／广西／云南／内蒙古／青海／广东／四川）与同源不同算法的
    安徽、天津，必须**仍然是空的**——否则会把同一个数抄两遍，还让人以为两把尺子；
  * **缺口的理由照旧写着**：查过哪张表、为什么那一格没拿到。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG
from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 《中国统计年鉴2025》表8-21 的 31 个分省森林覆盖率（%），逐行抄自原表。
#:
#: 这是照着图片抄的，所以这份表就是「抄对没有」的判据：任何一处改动都要能
#: 说出是原表改了还是抄错了。最高的是福建 66.80，最低的是新疆 4.87。
CENSUS = {
    "110000": 43.77,  # 北京
    "120000": 12.07,  # 天津
    "130000": 26.78,  # 河北
    "140000": 20.50,  # 山西
    "150000": 22.10,  # 内蒙古
    "210000": 39.24,  # 辽宁
    "220000": 41.49,  # 吉林
    "230000": 43.78,  # 黑龙江
    "310000": 14.04,  # 上海
    "320000": 15.20,  # 江苏
    "330000": 59.43,  # 浙江
    "340000": 28.65,  # 安徽
    "350000": 66.80,  # 福建
    "360000": 61.16,  # 江西
    "370000": 17.51,  # 山东
    "410000": 24.14,  # 河南
    "420000": 39.61,  # 湖北
    "430000": 49.69,  # 湖南
    "440000": 53.52,  # 广东
    "450000": 60.17,  # 广西
    "460000": 57.36,  # 海南
    "500000": 43.11,  # 重庆
    "510000": 38.03,  # 四川
    "520000": 43.77,  # 贵州
    "530000": 55.04,  # 云南
    "540000": 12.14,  # 西藏
    "610000": 43.06,  # 陕西
    "620000": 11.33,  # 甘肃
    "630000": 5.82,   # 青海
    "640000": 12.63,  # 宁夏
    "650000": 4.87,   # 新疆
}

#: 全国那一行：表里全国合计的森林覆盖率。
NATIONAL = 22.96

#: 表8-21 的出处（每一条记录都得指着它）。
SOURCE = "国家统计局《中国统计年鉴2025》表8-21 分地区森林资源情况"
URL = "https://www.stats.gov.cn/sj/ndsj/2025/html/C08-21.jpg"

#: 清查的年份：表注1 写着「第九次全国森林资源清查（2014—2018）资料」。
CENSUS_YEAR = 2018

#: 各省自己报的现行值（口径与时点各省不同，只有 8 个省有）。这一格不动，
#: 只是记下来，好让测试守住「两把尺子没有混」。
CURRENT = {
    # ── 原有 8 个省：省/市统计公报自己报的（之四之前就在）──
    # ⚠️ **2026-12-26 那一轮之十把山西、福建、宁夏移出去了**（官方现行值查明就是
    #    那一个 2024 普查本身）⇒ 8 → 5。
    "110000": (45.04, 2025),  # 北京
    "120000": (28.5, 2025),   # 天津 ⚠️ 是「一级管控区内」的覆盖率，范围不是全市
    "330000": (58.58, 2025),  # 浙江
    "500000": (55.06, 2025),  # 重庆
    "650000": (5.6, 2025),    # 新疆
    # ── 之九新增：逐省查官方发布查到的，每条都带出处 ──
    "130000": (26.69, 2025),  # 河北 中国绿色时报（国家林草局政府网转载）
    "210000": (35.67, 2025),  # 辽宁 省政府门户「省情—资源状况」
    "220000": (45.8, 2025),   # 吉林 省政府网「省情—资源环境」（分子＝有林地）
    "230000": (45.9, 2025),   # 黑龙江 省生态环境厅《2025年生态环境状况公报》
    "310000": (19.5, 2025),   # 上海 市绿化和市容局「十四五」末
    "360000": (63.1, 2025),   # 江西 省林业局现行年度口径（《江西：亿亩山林"点翠成金"》2025-11-27）
    "370000": (18.68, 2025),  # 山东 《2025年生态环境状况公报》PDF 原值（发布会作 18.7%）
    "410000": (25.67, 2025),  # 河南 省政府门户（河南日报）
    "420000": (42.5, 2025),   # 湖北 省政府《政府工作报告》
    "430000": (54.18, 2025),  # 湖南 省林业局
    "460000": (62.03, 2025),  # 海南 省生态环境厅《2025年生态环境状况公报》（不含三沙市）
    "520000": (57.33, 2025),  # 贵州 省林业局《贵州省森林资源现状（2025）》（旧口径那一版是 63.3%）
    "620000": (13.06, 2026),  # 甘肃 省林草局「十五五」规划解读发布会
    # ── 之十三新增：安徽官方现行值查明**不是**同一个普查 ⇒ 入 ──
    "340000": (28.43, 2025),  # 安徽 省林业局《安徽林情》（2026-10-14）
}

#: **官方现行值就是这个 2024 普查本身**（分毫不差）⇒ 不是另一把尺子 ⇒ 这一格留空。
#: 四川那个 41% 是这一格 40.47% 的四舍五入，同源；天津 13.07% 的
#: 官方页面自相矛盾（林地 14.83 万 ha < 森林 15.44 万 ha）⇒ 分子存疑。
#: ⚠️ **2026-12-27 那一轮之十三把安徽移出了这个清单**：上一轮以为「安徽 28.43% 配的蓄积量
#: 26670.27 万 m³ 与这一格分毫不差 ⇒ 同一个普查、只是覆盖率算法不同」——**那是对的蓄积、
#: 错的分子**：分母反推 398.36÷28.43%＝1401.2 万 ha ＝ 安徽国土 1400.94 万 ha ⇒ **分母与这一格同**，
#: 而**分子宽 24.7 万 ha**（398.36 vs 373.6）⇒ 那 24.7 万 ha 是没有蓄积的灌木林/未成林
#: ⇒ **它是另一个数、另一把尺子（口径更宽）⇒ 入这一格**。
SAME_AS_CENSUS_2024 = (
    "320000",  # 江苏 7.53
    "610000",  # 陕西 49.69
    "540000",  # 西藏 12.54
    "450000",  # 广西 60.74
    "530000",  # 云南 57.87
    "150000",  # 内蒙古 21.98
    "630000",  # 青海 2.60
    "440000",  # 广东 56.91
    "510000",  # 四川 41%（＝40.47 的四舍五入）
    # ── 2026-12-26 那一轮之十查明的三个 ──
    "140000",  # 山西 22.8（＝22.83 的四舍五入；公报脚注自认来源是普查成果）
    "350000",  # 福建 65.85（省林业局披露的就是第四次普查结果）
    "640000",  # 宁夏（官方 2025 年公报已改报 12.98%＝普查那一格）
)
# ⚠️ **天津不在这个清单里**：它那一格**有值**（市统计公报自己报的 28.5%），
# 只是那个数是「一级管控区内」的覆盖率、范围不是全市 ⇒ 它在库里，但它的
# note 必须写清范围；它另一个全市官方值 13.07% 因分子存疑而**不入库**。


class ConfigTest(unittest.TestCase):
    """`pipeline/config/provinces.json` 里这一格本身。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")
        cls.gaps = load_config("known_gaps")

    def test_every_province_has_the_census_figure(self):
        have = [
            code
            for code, row in self.rows.items()
            if isinstance((row or {}).get("forest_cover_census"), dict)
            and (row["forest_cover_census"].get("value") is not None)
        ]
        self.assertEqual(sorted(have), sorted(CENSUS), "31 个省都要有清查这一格")

    def test_it_is_one_ruler_for_all_of_them(self):
        """同一把尺子：年份、单位、口径、来源、链接都一样。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_census")
            if not isinstance(rec, dict):
                continue
            self.assertEqual(rec.get("year"), CENSUS_YEAR, f"{code} 的年份不对")
            self.assertEqual(rec.get("unit"), "%", f"{code} 的单位不对")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的出处不对")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不对")
            self.assertIn("第九次", rec.get("caliber") or "", f"{code} 没写口径")
            self.assertIn("2018", rec.get("note") or "", f"{code} 的注记里没有清查年份")

    def test_the_values_are_the_published_ones(self):
        for code, value in CENSUS.items():
            rec = self.rows[code]["forest_cover_census"]
            self.assertEqual(rec["value"], value, f"{code} 的覆盖率抄错了")

    def test_the_extremes_are_the_published_ones(self):
        values = {
            code: r["forest_cover_census"]["value"]
            for code, r in self.rows.items()
            if isinstance(r.get("forest_cover_census"), dict)
        }
        self.assertEqual(max(values, key=values.get), "350000")   # 福建
        self.assertEqual(min(values, key=values.get), "650000")   # 新疆

    def test_no_value_is_zero_or_missing(self):
        """没抄到就是没抄到——不能写成 0，也不能是空。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_census")
            if not isinstance(rec, dict):
                continue
            value = rec.get("value")
            self.assertIsNotNone(value, f"{code} 的值是空的")
            self.assertGreater(value, 0, f"{code} 的值是 0")
            self.assertLessEqual(value, 100, f"{code} 的值超过 100")

    def test_the_old_ruler_is_left_alone(self):
        """「各省现行口径」那一格原封不动——两把尺子没有混。

        ⚠️ **2026-12-26 那一轮之九扩充过这一格**（把逐省查到的官方现行值填进去，
        8 个省 → 21 个省 → **19 个省**）⇒ 这个用例守的是「**它没被普查那一格顶掉**」：
        每个值仍是各省自己官方公布的那一个，各自带出处与年份。
        """
        have = {}
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover")
            if isinstance(rec, dict) and rec.get("value") is not None:
                have[code] = (rec["value"], rec.get("year"))
        self.assertEqual(have, CURRENT, "各省现行值那一格不该被这一格顶掉")

    def test_every_province_in_the_current_ruler_carries_its_own_source(self):
        """⭐⭐⭐ **19 个省，每个都得带出处**（之九；之十三加了安徽）。

        这一格现在混着省/市统计公报、林草局发布、省政府门户、规划文件几种来源
        ⇒ **每个数的 source／url／note 都得写清**，否则读者点开那一格不知道
        这个数是谁报的、哪一年的、什么范围。
        """
        for code, (value, year) in CURRENT.items():
            rec = self.rows[code]["forest_cover"]
            self.assertEqual(rec["value"], value, f"{code} 的值变了")
            self.assertEqual(rec["year"], year, f"{code} 的年份变了")
            self.assertEqual(rec["unit"], "%", f"{code} 的单位不对")
            self.assertTrue(rec.get("source"), f"{code} 没有写出处")
            self.assertTrue(rec.get("url", "").startswith("http"), f"{code} 没有给出处链接")
            self.assertTrue(rec.get("note"), f"{code} 没有写理由")

    def test_guizhou_uses_the_current_caliber_not_the_old_one(self):
        """⭐⭐⭐⭐ **贵州：官方同时挂着两套口径，只能用现行那一套**（之九查出来的）。

        贵州省林业局《贵州省森林资源现状（2024）》：2024 年底森林面积 1114.78 万 ha、
        覆盖率 **63.3%**（**旧口径**）；《贵州省森林资源现状（2025）》：2025 年底
        **按国家林草局最新森林覆盖率统计口径**，森林面积 1009.61 万 ha、覆盖率
        **57.33%**（**现行口径**）⇒ **两个数差 105 万 ha**。

        ⇒ 这一格装的是**现行那一套 57.33%**；那个 63.3% 是旧口径 ⇒ **不能拿它
        去比 2024 普查（57.17%）判方向**（「高 6.13 个点」全是口径差）。
        """
        rec = self.rows["520000"]["forest_cover"]
        self.assertEqual(rec["value"], 57.33, "贵州这一格装的是旧口径那个数")
        self.assertEqual(rec["year"], 2025)
        self.assertIn("旧口径", rec["note"], "贵州的注记里没有说清 63.3% 是旧口径")
        self.assertIn("10096081", rec["note"], "贵州的注记里没有那个现行口径的森林面积")
        # 那一格（2024 普查）里也不能再说 63.30%
        note24 = self.rows["520000"]["forest_cover_2024"]["note"]
        self.assertIn("57.33", note24, "普查那一格的注记里没有官方的现行值")
        self.assertNotIn("高 6.13 个点", note24.replace("「高 6.13 个点」", ""),
                         "普查那一格还在说「高 6.13 个点」")

    def test_the_official_values_that_are_the_census_itself_must_stay_empty(self):
        """⭐⭐⭐⭐ **官方现行值就是这个普查本身的那些省，这一格必须还是空的**。

        江苏 7.53／陕西 49.69／西藏 12.54／广西 60.74／云南 57.87／内蒙古 21.98／
        青海 2.60／广东 56.91 与 2024 普查**分毫不差**；四川 41% 是 40.47% 的四舍五入；
        安徽 28.43% 配的蓄积量 26670.27 万 m³ 与那一格分毫不差 ⇒ **同源、只是覆盖率
        算法不同**。⇒ 把它们灌进这一格＝同一个数抄两遍，还让人以为两把不同的尺子
        ⇒ **不许灌**。
        """
        for code in SAME_AS_CENSUS_2024:
            rec = (self.rows[code] or {}).get("forest_cover")
            self.assertIsNone(rec, f"{code} 的官方现行值就是这个普查本身 ⇒ 这一格该留空")

    def test_the_three_whose_official_value_is_the_census_must_stay_empty(self):
        """⭐⭐⭐⭐⭐ **之十：查明了官方现行值就是普查本身的那三个，必须仍是空的**。

        **山西**（省财政厅《2025年度国有资产管理情况的综合报告》2026-10-19：22.83%／
        357.67 万 ha／1.78 亿 m³）、**福建**（省林业局 2026-02-02 披露「已完成普查…
        65.85%」）、**宁夏**（《2025年国民经济和社会发展统计公报》2026-04-08：
        「2024年，全区森林覆盖率为12.98%」）——**官方现行值就是那一个 2024 普查本身**
        ⇒ 灌进这一格等于同一个数抄两遍，还让人以为有两把尺子。
        """
        for code in ("140000", "350000", "640000"):
            rec = (self.rows[code] or {}).get("forest_cover")
            self.assertIsNone(rec, f"{code} 的官方现行值就是这个普查本身 ⇒ 这一格该留空")
            reason = self.gaps["provinces"][code]["forest_cover"]
            self.assertIn("普查", reason, f"{code} 的缺口理由里没有说清为什么是普查本身")

    def test_anhui_enters_the_current_ruler_because_its_numerator_is_wider(self):
        """⭐⭐⭐⭐⭐ **安徽入这一格了**（2026-12-27 那一轮之十三）。

        上一轮以为「安徽官方现行值 28.43% 配的蓄积量 26670.27 万 m³ 与 2024 普查那一格
        **分毫不差** ⇒ 同一个普查、只是覆盖率算法不同 ⇒ 不入」——**那是对的蓄积、错的分子**：

          * 分母反推 398.36÷28.43%＝**1401.2 万 ha ＝ 安徽国土 1400.94 万 ha** ⇒ **分母与那一格同**；
          * 而**分子宽 24.7 万 ha**（398.36 vs 373.6）⇒ 那 24.7 万 ha 是**没有蓄积的灌木林/未成林**
            （蓄积量分毫不差 ⇒ 同一批乔木）⇒ **它是另一个数、另一把尺子（口径更宽）⇒ 入这一格**。

        ⇒ 而它入这一格**不改变**「2024 普查那一格判不了方向」的结论：蓄积量分毫不差、面积
        却宽 24.7 万 ha ⇒ 那差是口径差（见 `test_forest_cover_2024.py` 的
        `test_area_and_stem_volume_must_move_together`）。

        ⚠️ 顺带把「2021 新口径那个 28.26%」彻底关掉：它反推出的分子 395.91 万 ha ＝
        安徽第九次清查那个森林面积 395.85 万 ha（差 0.014%）⇒ **「老分子 ＋ 新分母」**
        ⇒ 就算拿到一手原文也**不是**三调底版的新分子 ⇒ 不可用。
        """
        rec = self.rows["340000"]["forest_cover"]
        self.assertEqual(rec["value"], 28.43, "安徽那一格的值不是 28.43")
        self.assertEqual(rec["year"], 2025, "安徽那一格的年份不对")
        self.assertEqual(rec["unit"], "%", "安徽那一格的单位不对")
        self.assertTrue(rec.get("source"), "安徽那一格没有出处")
        self.assertTrue(rec.get("url", "").startswith("http"), "安徽那一格没有链接")
        note = rec["note"]
        for token in ("398.36", "26670.27", "1401.2", "24.7", "老口径", "国土面积"):
            self.assertIn(token, note, f"安徽那一格的注记里没有 {token}")
        # ⭐ 那个 28.26% 不是官方现行的那个数，不许出现在这一格
        self.assertNotIn("28.26", note, "安徽那一格不该灌 28.26%（老分子＋新分母）")
        # ⭐ 安徽不在「同源＝不入」那个清单里了
        self.assertNotIn("340000", SAME_AS_CENSUS_2024,
                         "安徽已经入这一格 ⇒ 不该还挂在「同源不入」清单里")
        # ⭐ known_gaps 里也不该再有安徽这一格的缺口理由（那一格不空了）
        self.assertNotIn("forest_cover", self.gaps["provinces"]["340000"],
                         "安徽那一格有值了 ⇒ known_gaps 里不该再有它的缺口理由")

    def test_tianjin_is_kept_but_its_scope_is_written_down(self):
        """⚠️ **天津在库里，但它的数是「一级管控区内」的** ⇒ note 必须写清范围。

        天津另一个全市官方值 13.07%（2021 年）因官方页面自相矛盾（「林地 14.83 万 ha <
        森林 15.44 万 ha」）而**不入库** ⇒ 库里那个 28.5% 的范围说明就更要写全。
        """
        note = self.rows["120000"]["forest_cover"]["note"]
        self.assertIn("一级管控区内", note, "天津的注记里没有说清那个数的范围")

    def test_the_two_rulers_are_not_mixed_in_one_cell(self):
        """同一个省有两个数时，两个数必须不一样——否则就是抄串了。"""
        for code, (current, _year) in CURRENT.items():
            census = self.rows[code]["forest_cover_census"]["value"]
            self.assertNotEqual(census, current, f"{code} 两把尺子的数变成了同一个")


class MappingTest(unittest.TestCase):
    """图层、属性、全国值：都是同一把尺子。"""

    @classmethod
    def setUpClass(cls):
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))
        cls.nation = load_config("nation")

    def test_the_forest_layer_draws_the_census(self):
        lens = next(l for l in self.mapping["lenses"] if l["key"] == "forest")
        self.assertEqual(lens["metric"], "forest_cover_census")

    def test_the_ecology_attribute_uses_the_census(self):
        """省档案里「生态」这一格 = 图层画的那一批数。"""
        attr = next(y for y in self.mapping["yields"] if y["key"] == "ecology")
        self.assertEqual(attr["metric"], "forest_cover_census")
        self.assertFalse(attr.get("summable"), "百分比不能相加")

    def test_the_national_figure_is_the_same_ruler(self):
        rec = self.nation["forest_cover_census"]
        self.assertEqual(rec["value"], NATIONAL)
        self.assertEqual(rec["year"], CENSUS_YEAR)
        self.assertEqual(rec["unit"], "%")
        self.assertEqual(rec["source"], SOURCE)

    def test_the_national_figure_is_not_the_province_sum(self):
        """全国 22.96 不是 31 个省相加——百分比不能相加，所以别拿它当合计。"""
        total = sum(CENSUS.values())
        self.assertNotAlmostEqual(total, NATIONAL, places=1)
        self.assertGreater(total, 100)


class KnownGapsTest(unittest.TestCase):
    """没拿到的那一格，理由要写清楚查过哪张表。"""

    @classmethod
    def setUpClass(cls):
        cls.doc = load_config("known_gaps")

    def test_the_reason_points_at_the_table(self):
        reason = self.doc["by_metric"]["provinces"]["forest_cover"]
        self.assertIn("表8-21", reason)
        self.assertIn("第九次全国森林资源清查", reason)

    def test_the_census_is_not_listed_as_a_gap(self):
        """31 个省都有这一格，就不能说它缺。"""
        self.assertNotIn("forest_cover_census", self.doc.get("by_metric", {}).get("provinces", {}))
        for code, metrics in self.doc.get("provinces", {}).items():
            self.assertNotIn("forest_cover_census", metrics, f"{code} 不该把清查这一格写成缺口")


class BuiltTest(unittest.TestCase):
    """构建产物（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "provinces.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 web/data/provinces.json")
        cls.rows = json.loads(path.read_text(encoding="utf-8"))

    def test_every_province_carries_the_number(self):
        for row in self.rows:
            rec = (row.get("metrics") or {}).get("forest_cover_census")
            self.assertIsInstance(rec, dict, f"{row.get('name')} 没有清查这一格")
            self.assertEqual(rec["value"], CENSUS[row["code"]])
            self.assertEqual(rec.get("level"), "yearbook", "这一格的等级应当是「年鉴口径」")

    def test_the_profile_shows_the_same_number_as_the_layer(self):
        """档案里「生态」这一格 = 图层画的那一批数。"""
        for row in self.rows:
            self.assertEqual(row["yields"]["ecology"], CENSUS[row["code"]])

    def test_the_two_rulers_are_both_on_the_profile(self):
        """现行值那一格还在（8 个省），清查那一格 31 个省都有——两把尺子并排。"""
        both = [
            row for row in self.rows
            if (row.get("metrics") or {}).get("forest_cover", {}).get("value") is not None
        ]
        self.assertEqual(len(both), len(CURRENT))


if __name__ == "__main__":
    unittest.main()

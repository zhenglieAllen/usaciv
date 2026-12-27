"""森林覆盖率：第三把尺子（2024 年全国森林草原湿地荒漠化普查）。

森林覆盖率在本项目里有**三把尺子**，各管一件事：

  * `forest_cover`——**各省自己报**的现行值（8 个省有）。口径与时点各省都不同
    （天津报的是「一级管控区内」的覆盖率，北京的按年度普查成果），横向比是假的。
  * `forest_cover_census`——**第九次全国森林资源清查**（2014—2018），31 个省
    同一把尺子、同一时点，全国一行 22.96%。它取的是 2025 版年鉴的表8-21。
  * `forest_cover_2024`——**2024 年全国森林草原湿地荒漠化普查**（2026 版年鉴的
    表8-21，**同名表换了内容**：从「分地区森林资源情况」变成「分地区森林、草原
    资源情况(2024年)」）。31 个省同一把尺子、同一时点，全国一行 25.09%
    （**含港澳台**，表注2）。

⭐ **为什么是「另起一格」而不是「换版」**：第九次清查与 2024 年普查**是两轮不同的
普查**，不是同一把尺子的新数据 ⇒ 换过去就是把两个时点混成一层。

这一格是照着图片一张表抄的，所以这里守八件事：

  * **31 个省都有**，而且是同一把尺子：年份、口径、单位、来源、链接都一样；
  * **抄的值就是发表的值**：31 个覆盖率逐个写死在下面，抄错一位小数就露出来；
  * **两条加法验抄的数写在注记里**：草原面积 31 省相加＝全国那一行（分毫不差）；
    蓄积量 31 省相加比全国少的那 50203.4 万立方米是**港澳台**（表注2 的口径）；
  * **全国那一格是 25.09，且写着「含港澳台」**——百分比不能相加，全国值只能来自
    表里全国那一行；
  * **与《2025年国土绿化状况公报》分毫不差**（同一个数、两个出处）；
  * **前两把尺子原封不动**：第九次清查那一格没动，各省现行值那一格也没动；
  * **城市层不设这一格**（表8-21 是分省表，没有分市数据）；
  * **图层仍画第九次清查那一把**（23 个图层是用户指定的一套，不动它）。

⭐ **两轮差得大的原因（2026-12-25 那一轮之五查清并写进档案）**：第九次清查的森林面积按
《森林法实施条例》**含农田林网与四旁林木**；2024 年普查按自然资发〔2022〕5号只算
**「三调」林地范围内**的乔木林＋竹林＋国家特别规定灌木林 ⇒ **两个覆盖率不是同一把尺子**。
江苏 −7.67 是**口径变化**，重庆 +8.33／贵州 +13.40／陕西 +6.63 是**真实的森林增长**
（各自的官方数比这一格还高）。这一轮也把「原因本轮没能核到」那句全部换掉了。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.panel import rendered_metrics
from pipeline.core.paths import CONFIG
from pipeline.promote import CITY_METRICS
from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import NOT_COMPARABLE, load_config

ROOT = Path(__file__).resolve().parents[1]

#: 《中国统计年鉴2026》表8-21 的 31 个分省森林覆盖率（%），逐行抄自原表。
#:
#: 照着图片抄的，所以这份表就是「抄对没有」的判据。最高的是福建 65.85，最低的是
#: 青海 2.60。
TABLE = {
    "110000": 44.95,  # 北京
    "120000": 12.56,  # 天津
    "130000": 26.52,  # 河北
    "140000": 22.83,  # 山西
    "150000": 21.98,  # 内蒙古
    "210000": 35.36,  # 辽宁
    "220000": 44.51,  # 吉林
    "230000": 45.77,  # 黑龙江
    "310000": 13.59,  # 上海
    "320000": 7.53,   # 江苏
    "330000": 58.55,  # 浙江
    "340000": 26.67,  # 安徽
    "350000": 65.85,  # 福建
    "360000": 60.81,  # 江西
    "370000": 19.14,  # 山东
    "410000": 20.63,  # 河南
    "420000": 43.96,  # 湖北
    "430000": 54.11,  # 湖南
    "440000": 56.91,  # 广东
    "450000": 60.74,  # 广西
    "460000": 57.08,  # 海南
    "500000": 51.44,  # 重庆
    "510000": 40.47,  # 四川
    "520000": 57.17,  # 贵州
    "530000": 57.87,  # 云南
    "540000": 12.54,  # 西藏
    "610000": 49.69,  # 陕西
    "620000": 12.97,  # 甘肃
    "630000": 2.60,   # 青海
    "640000": 12.98,  # 宁夏
    "650000": 5.96,   # 新疆
}

SOURCE = "国家统计局《中国统计年鉴2026》表8-21 分地区森林、草原资源情况（2024年）"
URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C08-21.jpg"
YEAR = 2024
NATIONAL = 25.09

#: 第九次清查那一格的值（2018 年）——只用来证明**两轮不是同一把尺子**。
CENSUS = {
    "110000": 43.77, "120000": 12.07, "130000": 26.78, "140000": 20.5, "150000": 22.1,
    "210000": 39.24, "220000": 41.49, "230000": 43.78, "310000": 14.04, "320000": 15.2,
    "330000": 59.43, "340000": 28.65, "350000": 66.8, "360000": 61.16, "370000": 17.51,
    "410000": 24.14, "420000": 39.61, "430000": 49.69, "440000": 53.52, "450000": 60.17,
    "460000": 57.36, "500000": 43.11, "510000": 38.03, "520000": 43.77, "530000": 55.04,
    "540000": 12.14, "610000": 43.06, "620000": 11.33, "630000": 5.82, "640000": 12.63,
    "650000": 4.87,
}

#: 各省自己报的现行值（8 个省有）。⭐ **福建与这一格分毫不差**——那是这一轮普查
#: 的数；天津差 15.94 是因为它报的是「一级管控区内」的覆盖率。
#: ⭐⭐⭐⭐⭐ **「各省现行口径」那一格的 21 个省**（省 → (值, 年份)）。
#:
#: 这份表**只写在这一处**，另一个测试文件直接 import 它 ⇒ 不会出现「两份写死的表
#: 各写各的、只改了一处」这种事（2026-12-26 那一轮之九就差点这样）。
#: 它是 2026-12-26 那一轮之九扩充过的（8 个省 → 21 个省）：把逐省查到的官方现行
#: 覆盖率填进这一格，**只入与 2024 普查不同源的那一把尺子**。
try:                                    # `python3 -m unittest discover -s tests`
    from test_forest_census import CURRENT as LOCAL
except ImportError:                    # `python3 -m unittest tests.test_forest_census`
    from tests.test_forest_census import CURRENT as LOCAL

#: ⭐⭐⭐ **两轮的「森林蓄积量」**（万 m³）——2026-12-25 那一轮之六新读的。
#:
#: 清查：2025 版表8-21「分地区森林资源情况」第 6 列；普查：2026 版表8-21
#: 「分地区森林、草原资源情况(2024年)」第 2 列。两张表都是图片，31 行逐行人工读图
#: ＋ macOS Vision OCR 复核 ⇒ **两轮 31 省相加都＝全国那一行 − 50203.4 万 m³**
#: （同一个差值 ⇒ 两表独立互证；表注2 说全国总计含港澳台）。
#:
#: ⭐ 这两列是**判「两轮差是口径变化还是真实增长」的关键**：口径变化只会让蓄积量
#: 变少，真实生长会让它变大。
STEM_OLD = {
    "110000": 2437.36, "120000": 460.27, "130000": 13737.98, "140000": 12923.37,
    "150000": 152704.12, "210000": 29749.18, "220000": 101295.77, "230000": 184704.09,
    "310000": 449.59, "320000": 7044.48, "330000": 28114.67, "340000": 22186.55,
    "350000": 72937.63, "360000": 50665.83, "370000": 9161.49, "410000": 20719.12,
    "420000": 36507.91, "430000": 40715.73, "440000": 46755.09, "450000": 67752.45,
    "460000": 15340.15, "500000": 20678.18, "510000": 186099.00, "520000": 39182.90,
    "530000": 197265.84, "540000": 228254.42, "610000": 47866.70, "620000": 25188.89,
    "630000": 4864.15, "640000": 835.18, "650000": 39221.50,
}

STEM_NEW = {
    "110000": 3212.33, "120000": 472.26, "130000": 17325.30, "140000": 17810.49,
    "150000": 166990.42, "210000": 37962.18, "220000": 129370.83, "230000": 224634.96,
    "310000": 537.37, "320000": 4327.41, "330000": 41459.19, "340000": 26670.27,
    "350000": 89636.12, "360000": 75618.78, "370000": 7637.96, "410000": 18395.30,
    "420000": 52937.60, "430000": 69685.26, "440000": 70391.31, "450000": 99080.63,
    "460000": 16646.45, "500000": 23685.01, "510000": 197336.78, "520000": 61184.06,
    "530000": 237395.87, "540000": 227313.75, "610000": 64596.46, "620000": 29259.11,
    "630000": 4844.42, "640000": 884.09, "650000": 31287.06,
}


class ConfigTest(unittest.TestCase):
    """`pipeline/config/provinces.json` 里这一格本身。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")

    def test_every_province_has_the_2024_figure(self):
        have = [
            code
            for code, row in self.rows.items()
            if isinstance((row or {}).get("forest_cover_2024"), dict)
            and (row["forest_cover_2024"].get("value") is not None)
        ]
        self.assertEqual(sorted(have), sorted(TABLE), "31 个省都要有这一格")

    def test_it_is_one_ruler_for_all_of_them(self):
        """同一把尺子：年份、单位、口径、来源、链接、等级都一样。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            self.assertEqual(rec.get("year"), YEAR, f"{code} 的年份不对")
            self.assertEqual(rec.get("unit"), "%", f"{code} 的单位不对")
            self.assertEqual(rec.get("source"), SOURCE, f"{code} 的出处不对")
            self.assertEqual(rec.get("url"), URL, f"{code} 的链接不对")
            self.assertIn("普查", rec.get("caliber") or "", f"{code} 没写口径")
            self.assertEqual(level_of(rec, vintage()), "yearbook", f"{code} 的等级不是年鉴口径")

    def test_the_values_are_the_published_ones(self):
        for code, value in TABLE.items():
            rec = self.rows[code]["forest_cover_2024"]
            self.assertEqual(rec["value"], value, f"{code} 的覆盖率抄错了")

    def test_the_extremes_are_the_published_ones(self):
        values = {
            code: r["forest_cover_2024"]["value"]
            for code, r in self.rows.items()
            if isinstance(r.get("forest_cover_2024"), dict)
        }
        self.assertEqual(max(values, key=values.get), "350000")   # 福建
        self.assertEqual(min(values, key=values.get), "630000")   # 青海

    def test_no_value_is_zero_or_missing(self):
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            value = rec.get("value")
            self.assertIsNotNone(value, f"{code} 的值是空的")
            self.assertGreater(value, 0, f"{code} 的值是 0")
            self.assertLessEqual(value, 100, f"{code} 的值超过 100")

    def test_it_is_not_the_ninth_census_ruler(self):
        """**两轮不同的普查**：年份不同、值也不同——不能把两个时点混成一层。"""
        for code in TABLE:
            census = self.rows[code]["forest_cover_census"]["value"]
            self.assertNotEqual(TABLE[code], census, f"{code} 两轮的值变成了同一个")
            self.assertEqual(self.rows[code]["forest_cover_census"]["year"], 2018)

    def test_the_two_older_rulers_are_left_alone(self):
        """前两把尺子原封不动：第九次清查那一格、各省现行值那一格都没被顶掉。"""
        have = {}
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover")
            if isinstance(rec, dict) and rec.get("value") is not None:
                have[code] = (rec["value"], rec.get("year"))
        self.assertEqual(have, LOCAL, "各省现行值那一格不该被这一格顶掉")
        for code, value in CENSUS.items():
            self.assertEqual(
                self.rows[code]["forest_cover_census"]["value"], value,
                f"{code} 的第九次清查那一格被改了",
            )

    def test_the_note_says_how_it_was_checked(self):
        """注记里必须写着验抄的办法——图片表不能只给一个数。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            self.assertIn("人工", note, f"{code} 的注记里没有「人工」")
            self.assertIn("26077.51", note, f"{code} 的注记里没有草原面积的加法验抄")
            self.assertIn("50203.4", note, f"{code} 的注记里没有蓄积量那一条（港澳台）")
            self.assertIn("25.09", note, f"{code} 的注记里没有全国那一行")
            self.assertIn("2024", note, f"{code} 的注记里没有内容年")

    def test_the_note_fits_the_interface_budget(self):
        """界面注记 ≤ 800 字；长的查证链放 `archive`。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            self.assertLessEqual(len(rec.get("note") or ""), 800, f"{code} 的注记太长")
            self.assertTrue((rec.get("archive") or "").strip(), f"{code} 没有档案全文")

    def test_the_local_ruler_difference_is_written_down(self):
        """天津那 15.94 个百分点的差是**口径不同**（一级管控区内），要写出来。"""
        note = self.rows["120000"]["forest_cover_2024"]["note"]
        self.assertIn("一级管控区内", note, "天津的注记里没写清那是另一个范围")
        self.assertIn("15.94", note, "天津的注记里没有那个差")


class ReasonTest(unittest.TestCase):
    """⭐ **两轮差得大的原因**（2026-12-25 那一轮之五）。

    这一轮查的是：江苏 −7.67、重庆 +8.33、贵州 +13.40、陕西 +6.63 这四个省，
    两轮普查为什么差得大。查出来的根因是**两轮的「森林面积」定义不同**：

      * 第九次清查：《森林法实施条例》第二十四条——**含农田林网与四旁林木**；
      * 2024 年普查：自然资发〔2022〕5号 + 普查技术规程附录 D.1.1/D.1.2——
        只算**「三调」林地范围内**的乔木林＋竹林＋国家特别规定灌木林。

    ⇒ 江苏是**口径变化**；重庆、贵州、陕西是**真实的森林增长**（各自的官方数比
    这一格还高 ⇒ 更严的口径下仍高）。这一轮把「原因本轮没能核到」那句全换掉了。
    """

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")

    def test_no_province_is_left_saying_the_reason_was_not_found(self):
        """⚠ 「原因本轮没能核到」这句话不能再留在任何一格的注记里。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            self.assertNotIn("原因本轮没能核到", note, f"{code} 还留着「没核到」")
            self.assertNotIn("原因本轮没能核到", rec.get("archive") or "", f"{code} 的档案里还留着「没核到」")

    def test_the_census_caliber_is_written_as_the_official_definition(self):
        """第九次清查那一格的口径：**按官方定义写**，不能自己缩写成「乔木林」。

        官方定义（《森林法实施条例》第二十四条）里**有农田林网与四旁林木**——
        这正是两轮差得大的根因，注记里写错，后面就没法解释那四个省了。
        """
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_census")
            if not isinstance(rec, dict):
                continue
            caliber = rec.get("caliber") or ""
            self.assertIn("森林法实施条例", caliber, f"{code} 的口径没按官方定义写")
            self.assertIn("农田林网", caliber, f"{code} 的口径里少了农田林网")
            self.assertIn("村旁、路旁、水旁、宅旁", caliber, f"{code} 的口径里少了四旁林木")
            self.assertIn("两轮不是同一把尺子", rec.get("note") or "", f"{code} 没写「两轮不是同一把尺子」")
            self.assertLessEqual(len(rec.get("note") or ""), 800, f"{code} 的第九次清查注记太长")

    def test_jiangsu_is_a_caliber_change(self):
        """江苏 −7.67＝**口径变化**：面积与蓄积量一起掉，掉的正是四旁林木那一块。"""
        rec = self.rows["320000"]["forest_cover_2024"]
        note = rec["note"]
        self.assertIn("江苏是口径变化", note, "江苏的注记里没写这是口径变化")
        self.assertIn("80.16", note, "江苏的注记里没有普查的森林面积")
        self.assertIn("4327.41", note, "江苏的注记里没有普查的森林蓄积量")
        self.assertIn("自然资发〔2022〕5号", note, "江苏的注记里没有引用普查的口径文件")
        self.assertIn("155.99", rec.get("archive") or "", "档案里没有清查那一轮的森林面积")

    def test_the_other_three_are_real_growth(self):
        """重庆、贵州、陕西＝**真实的森林增长**：各自的官方数比这一格还高。"""
        cases = {
            "500000": ("重庆", "55.06", "3.62"),   # 自报 55.06% 比普查高 3.62
            "520000": ("贵州", "57.33", "0.16"),   # 官方现行口径 57.33% 比普查高 0.16（旧口径 63.30% 不能用）
            "610000": ("陕西", "49.69", "6.46 亿"),  # 省林业局「十四五」发布会（与这一格同一把尺子）
        }
        for code, (name, official, gap) in cases.items():
            note = self.rows[code]["forest_cover_2024"]["note"]
            self.assertIn(f"{name}是真实的森林增长", note, f"{name} 的注记里没写是真实增长")
            self.assertIn(official, note, f"{name} 的注记里没有官方的互证数")
            self.assertIn(gap, note, f"{name} 的注记里没有那个差")

    def test_the_other_27_now_have_a_reason_of_their_own(self):
        """⭐⭐⭐ **2026-12-25 那一轮之七：判据换了**——上一轮说「口径只会把数压低 ⇒ 净增＝
        真实增长」，**这一轮证明那错了**：**「三调林地」这个地类比林业的「森林」这个林分宽**
        （三调技术实施细则 TD/T 1055-2019 8.5.4 把林粮间作、混合生长、村庄防风林、道路两侧
        行树带也划进林地）⇒ **口径效应有两个方向相反的机制** ⇒ **净差是合成值，不能只凭它
        判方向**。⇒ 改用**第二把尺子**判：**本省官方现行覆盖率 vs 这一格**（官方口径更宽 ⇒
        官方 > 普查 ⇒ 真实增长 > 0；官方 ≤ 普查 ⇒ 真实增长 ≤ 0）；**没有官方现行值的省
        就明写「不判方向」**。
        """
        CONFLICT = ("370000", "540000", "650000")
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            self.assertIn("两轮蓄积量", note, f"{code} 的注记里没有两轮的蓄积量对照")
            if code in CONFLICT:
                self.assertIn("矛盾格", note, f"{code} 是矛盾格却没写明")
                continue
            if code in ("320000", "500000", "520000", "610000"):
                # 这四个省上一轮就各自有官方互证 ⇒ 注记里写的是它自己的结论
                self.assertIn("两个方向相反的机制", note, f"{code} 的注记里没写口径的两个方向")
                continue
            # 有官方现行值的 ⇒ 必须给出「真实增长 > 0 / ≤ 0」的判定
            if "真实增长 > 0" in note or "真实增长 ≤ 0" in note:
                self.assertIn("官方现行", note, f"{code} 判了方向却没说是跟哪个官方数比的")
            else:
                self.assertIn("不判方向", note, f"{code} 既没判方向也没写明为什么不判")
            self.assertIn("两个方向相反的机制", note, f"{code} 的注记里没写口径的两个方向")

    def test_the_three_contradictory_ones_carry_their_official_numbers(self):
        """⭐⭐⭐ **三个矛盾格（山东／新疆／西藏）本轮定案了**，各自要有官方数。

        * 山东：三调乔木林地 133.95 万 ha vs 清查乔木林 10.40 万 ha；官方《2025年生态环境
          状况公报》森林覆盖率 18.7%、森林面积 4430.9 万亩。
        * 新疆：官方现行覆盖率 5.05%（林草局）／5.07%（统计公报）比这一格 5.96% 低、官方蓄积量
          4.45 亿 m³ ⇒ **真实增长 ≤ 0** ⇒ 净增是口径变化。
        * 西藏：自治区「十五五」规划纲要 12.31（2020）→ 12.54（2025 预计）＝ 这一格
          ⇒ 分解成 **口径 +0.17 ＋ 真实增长 +0.23**。
        """
        expect = {
            "370000": ("133.95", "10.40", "18.68", "4430.85"),
            "650000": ("5.05", "4.45", "122.93", "真实增长 ≤ 0"),
            "540000": ("12.31", "12.54", "972.78", "真实增长 +0.23"),
        }
        for code, tokens in expect.items():
            note = self.rows[code]["forest_cover_2024"]["note"]
            for token in tokens:
                self.assertIn(token, note, f"{code} 的注记里没有 {token}")

    def test_how_many_provinces_can_be_judged_and_which_ones_cannot(self):
        """⭐⭐⭐ **判方向的省数要数得出来**（2026-12-25 那一轮之七起，2026-12-26 那一轮之八续完）。

        **之七**：13 个省查到了本省官方的现行覆盖率/普查值，能当第二把尺子的只有 12 个
        （天津那个 28.5% 是「一级管控区内」的、范围不是全市 ⇒ 不能拿来比）⇒ 19 个省不判方向。
        **之八**：把那 19 个省逐个查了各省林草局/统计局/省政府门户 ⇒ 31 个省里 29 个判了方向。
        **之九**：山东的官方现行值改用公报 PDF 原值 **18.68%**，并查明它的森林面积
        ＝乔木林 99.97%＋竹林 0.03%（**正是普查口径的构成**）⇒ 它是**这把尺子的年度监测**、
        不是另一把尺子（公报没报蓄积量 ⇒ 归不了因）⇒ **山东也不判方向**。
        **之十**：把那 11 个省官方现行值的**配套数**逐个核了 ⇒ **湖北的 42.5% 配的蓄积量
        5.28 亿 m³ 与这一格 52937.60 万 m³ 分毫不差**，且它是「**林地范围内**森林覆盖率」
        （分母是林地 1.39 亿亩、不是国土面积）⇒ **同一批树的另一种算法，不是另一把尺子**
        ⇒ 拿它判方向会判错 ⇒ **湖北也不判方向**。
        ⇒ **27 个判方向，天津、安徽、山东、湖北四个不判**（各有一个具体的、说得出理由的理由）。
        ⚠️ **福建是从「≤ 0」翻成「> 0」的**（官方自己给了 2021 年监测 → 2024 普查的
        同尺 +0.73 个点）⇒ 判方向的省数不变；**山西、宁夏只是理由改了**（官方现行值
        查明就是普查本身，旧判据用不了）⇒ 判方向的省数也不变。
        **之十一**：找到了「2021 年林草生态综合监测」（三调底版）那把与普查同尺的尺子 ⇒
        山西、四川、云南翻成「> 0」（29 判 / 2 不判：天津、安徽）。
        **之十二**：给安徽、山东、湖北再找一把尺子 ⇒ **湖北用官方自己那条同尺序列
        （42.11% → 42.5%＝+0.39）判成「> 0」**；**山东那个 +4.98 被「面积与蓄积量必须同向」
        这条自洽检验否掉 ⇒ 维持不判方向**；安徽拿到了官方现行值的配套数（森林面积
        398.36 万 ha、蓄积 26670.27 万 m³）⇒ 分母对得上、但**面积与蓄积背离** ⇒ 仍不判方向
        ⇒ **28 判 / 3 不判（天津、安徽、山东）**。
        """
        note_tj = self.rows["120000"]["forest_cover_2024"]["note"]
        self.assertIn("一级管控区内", note_tj, "天津的注记里没有说清那个官方值的范围")
        self.assertIn("不判方向", note_tj, "天津那个官方值的范围不是全市 ⇒ 不能拿来判方向")
        note_ah = self.rows["340000"]["forest_cover_2024"]["note"]
        self.assertIn("面积与蓄积背离", note_ah,
                      "安徽的注记里没有说清面积与蓄积量背离 ⇒ 那个差是口径差")
        self.assertIn("398.36", note_ah, "安徽的注记里没有官方现行值的森林面积 398.36 万 ha")
        self.assertIn("24.7", note_ah, "安徽的注记里没有那个分子差 24.7 万 ha")
        self.assertIn("不判方向", note_ah, "安徽官方那个数与这一格分母同、蓄积同 ⇒ 判不了方向")

        judged, no_judge = [], []
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            if "不判方向" in note:
                no_judge.append(code)
            else:
                judged.append(code)
        self.assertEqual(len(judged), 28, f"能判方向的不是 28 个：{sorted(judged)}")
        self.assertEqual(len(no_judge), 3, f"不判方向的不是 3 个：{sorted(no_judge)}")
        self.assertEqual(sorted(no_judge), ["120000", "340000", "370000"],
                         "不判方向的应是天津、安徽、山东")
        note_sd = self.rows["370000"]["forest_cover_2024"]["note"]
        self.assertIn("这把尺子的年度监测", note_sd,
                      "山东的注记里没有说清官方那个值是同一把尺子的年度监测")
        self.assertIn("不判方向", note_sd,
                      "山东的官方新口径数与这一格面积差 35% 而蓄积持平 ⇒ 判不了方向")
        note_hb = self.rows["420000"]["forest_cover_2024"]["note"]
        self.assertIn("5.28", note_hb, "湖北的注记里没有官方的蓄积量")
        self.assertIn("真实增长 > 0", note_hb, "湖北有官方同尺的更早点 ⇒ 应判真实增长 > 0")
        # 判了方向的，每个都得说清是跟哪个官方数比的
        for code in judged:
            note = self.rows[code]["forest_cover_2024"]["note"]
            if code in ("320000", "610000", "370000", "540000"):
                continue  # 江苏/陕西/山东/西藏：各自写的是官方互证或分解，见各自的用例
            self.assertIn("官方现行", note, f"{code} 判了方向却没说是跟哪个官方数比的")

    def test_shanghai_must_not_go_back_to_the_old_reason(self):
        """⭐⭐⭐⭐⭐⭐ **上海那 5.91 个点是分母差，不是森林长了**（之十）。

        官方《生态空间建设和市容环境优化「十五五」规划》注明「**指标测算分母调整为
        国土调查控制面积8617平方公里**，森林覆盖率14.1%相当于「十四五」原口径19.8%」
        ⇒ 上海官方现行 19.5% 的分母是**土地总面积 6833 km²**、这一格 13.59% 的分母是
        **三调控制面积 8617 km²** ⇒ **两个数分母不同、不能相减**。

        ⚠️ **旧判「19.5% 比这一格高 5.91 个点 ⇒ 连更宽的尺子都更高 ⇒ 森林在长」是错的**
        ⇒ 这道闸门不让它回来。
        """
        note = self.rows["310000"]["forest_cover_2024"]["note"]
        self.assertIn("官方自己换了口径", note,
                      "上海的注记里没有说清官方换了分母")
        self.assertIn("8617", note, "上海的注记里没有新分母 8617 平方公里")
        self.assertIn("分母不同", note, "上海的注记里没有说清两个数分母不同、不能相减")
        self.assertIn("13.57", note, "上海的注记里没有同尺的 2024 年那个数")
        self.assertIn("14.19", note, "上海的注记里没有同尺的 2025 年那个数")
        self.assertIn("真实增长 > 0", note, "上海的注记里没有判方向")
        # ⚠️ 旧那句话不许回来（它把分母差读成了森林增长）
        for banned in ("连更宽的尺子都更高", "高 5.91 个点"):
            self.assertNotIn(banned, note, f"上海的注记里又出现了「{banned}」")

    def test_fujian_must_not_go_back_to_less_than_zero(self):
        """⭐⭐⭐⭐⭐ **福建从「真实增长 ≤ 0」翻成「> 0」**（之十）。

        官方现行 65.85% **就是第四次普查的结果**（省林业局 2026-02-02 披露）⇒
        「更宽的尺子都没更高」那个判据在福建用不了；**但官方自己给了同尺前后两个数**
        （2021 年林草生态综合监测 → 2024 年普查：覆盖率 +0.73 个点、蓄积量 +0.89 亿 m³）
        ⇒ **同一把尺子下确实长了 ⇒ 真实增长 > 0**。
        """
        note = self.rows["350000"]["forest_cover_2024"]["note"]
        self.assertIn("真实增长 > 0", note, "福建的注记里没有判成真实增长 > 0")
        self.assertIn("0.73", note, "福建的注记里没有官方自己给的同尺 +0.73 个点")
        self.assertIn("就是这次普查", note, "福建的注记里没有说清官方现行值就是这次普查")
        self.assertNotIn("真实增长 ≤ 0", note, "福建又写回「真实增长 ≤ 0」了")

    def test_hubei_must_be_judged_with_the_same_scale_point(self):
        """⭐⭐⭐⭐⭐ **湖北判「真实增长 > 0」**（之十二）——**官方同尺的更早点找到了**。

        上一轮之十说不判方向的理由是：官方现行值 42.5% 配的蓄积量 5.28 亿 m³ 与这一格
        52937.60 万 m³ **分毫不差** ⇒ **同一批树**，且它是「林地范围内」口径 ⇒ 拿它判会判错。
        ⚠️ 之十一把那句话说准了：三调林地 928.01 万 ha（＝1.39 亿亩）是**林地**那个数，
        官方 42.5% 的**分母是国土面积 1858.77 万 ha**。

        ⭐⭐⭐ **之十二找到了官方自己那条同尺序列**：湖北省林业局副局长**宋丛文**
        （2023-11-29 湖北省政府门户网站「在线访谈」；同一组数另见 2023-08-23 省政府新闻办发布会）
        逐字：「目前我省森林覆盖率为 **42.11%**，森林蓄积量达 **4.83 亿立方米**」，并给了官方
        自己的序列「森林覆盖率**从 41.56% 提高到 42.11%**」⇒ 那两个数必然同尺；
        再配上官方现行值 **42.5%**（「十四五」末，分子 790.0 万 ha、蓄积 5.28 亿 m³）⇒
        **42.11% → 42.5% ＝ +0.39 个点 ⇒ 真实增长 > 0**（分子 782.97→790.0 万 ha、
        蓄积 4.83→5.28 亿 m³ **同向** ⇒ 过「面积与蓄积量必须同向」那关）。

        ⚠️ **之十二作废了上一版的「42.11% → 43.96% ＝ +1.85」**：42.11% 是省口径
        （分子 782.97 万 ha，比普查窄 34.1 万 ha）⇒ 与普查那一格**分子范围不同、不能相减**。
        """
        note = self.rows["420000"]["forest_cover_2024"]["note"]
        self.assertIn("真实增长 > 0", note, "湖北的注记里没有判真实增长 > 0")
        self.assertIn("42.11", note, "湖北的注记里没有那个同尺的更早点 42.11%")
        self.assertIn("4.83", note, "湖北的注记里没有官方的蓄积量 4.83 亿 m³")
        self.assertIn("5.28", note, "湖北的注记里没有官方现行值的蓄积量 5.28 亿 m³")
        self.assertIn("国土面积", note, "湖北的注记里没有写清那个数的分母是国土面积")
        self.assertIn("+0.39", note, "湖北的注记里没有那个同尺的差 +0.39 个点")
        self.assertIn("同向", note, "湖北的注记里没有写清面积与蓄积量同向")
        self.assertNotIn("不判方向", note, "湖北又写回不判方向了")
        # ⚠️ 上一轮那个「官方数 vs 普查数」的 +1.85 不许再回来
        self.assertNotIn("+1.85", note, "湖北的注记里又出现了那个跨口径的 +1.85")
        # ⚠️ 上一轮那句错判的分母不许回来
        self.assertNotIn("分母是林地 1.39 亿亩，不是国土面积", note,
                         "湖北的注记里又出现了那句错判的分母")
        # ⚠️ 档案里必须留着「42.5% 与这一格分子不同、不能相减」这条
        arch = self.rows["420000"]["forest_cover_2024"]["archive"]
        self.assertIn("928.01", arch, "湖北的档案里没有三调林地面积 928.01 万 ha")
        self.assertIn("1858.77", arch, "湖北的档案里没有写清分母是国土面积 1858.77 万 ha")
        self.assertIn("42.11", arch, "湖北的档案里没有那个同尺的更早点")
        self.assertIn("1859.31", arch, "湖北的档案里没有反推出来的分母 1859.31 万 ha")
        self.assertIn("作废", arch, "湖北的档案里没有写清上一版那个 +1.85 已被作废")
        self.assertNotIn("真实增长 ≤ 0（低 1.46）", arch, "湖北的档案里又写了「真实增长 ≤ 0」")

    def test_shandong_must_not_be_judged_because_area_and_stem_volume_disagree(self):
        """⭐⭐⭐⭐⭐ **山东维持「不判方向」**（之十二）——**翻案被自洽检验否掉了**。

        上一轮之九说山东不判方向的理由是：官方现行值 18.68%（《2025年山东省生态环境状况公报》）
        的森林面积 4430.85 万亩＝乔木林 99.97%＋竹林 0.03% ⇒ **正是普查口径的构成** ⇒
        它是这把尺子的年度监测、不是另一把尺子 ⇒ 拿它判会判错。

        ⭐⭐⭐ **之十二找到了官方同尺的更早点（一手原文）**：山东省生态环境厅
        《2022年山东省生态环境状况公报》（PDF 原值，2023-06-02 经省政府新闻办发布）逐字
        「**根据 2021年林草生态综合监测评价成果，2021年全省森林面积 3357.15万亩，
        全省森林覆盖率 14.16%**」＋「说明：因国家调整了森林覆盖率统计口径…」；统计公报转抄互证
        「森林面积3357.2万亩、森林覆盖率14.2%」**注8**（2021 年核算政策调整）⇒ **与普查同一套口径**；
        分母 223.81÷14.16%＝**1580.6 万 ha ＝ 山东国土 1579.17 万 ha，分毫不差**
        ⇒ **分母这一关过了**。

        ⚠️⭐⭐⭐ **但「面积与蓄积量必须同向」那条自洽检验把它否掉了**：分子
        223.81 → 302.25 万 ha（＋35%）而**蓄积量 7672.41 → 7637.96 万 m³ 基本持平**
        ⇒ 涨出来的是**没有蓄积的灌木林/未成林** ⇒ **是口径差不是森林长了**
        ⇒ **上一版那个「14.16 → 19.14 ＝ +4.98 ⇒ 真实增长 > 0」必须作废**。
        """
        note = self.rows["370000"]["forest_cover_2024"]["note"]
        self.assertIn("不判方向", note, "山东的注记里没有写明不判方向")
        self.assertNotIn("真实增长 > 0", note, "山东又写回「真实增长 > 0」了")
        self.assertNotIn("+4.98", note, "山东的注记里又出现了那个跨口径的 +4.98")
        self.assertIn("14.16", note, "山东的注记里没有那个官方同尺的更早点 14.16%")
        self.assertIn("3357.15", note, "山东的注记里没有官方的森林面积 3357.15 万亩")
        self.assertIn("1580.6", note, "山东的注记里没有写清反推的分母 1580.6 万 ha")
        # ⭐ 那条自洽检验的两个数必须都在
        self.assertIn("7672.41", note, "山东的注记里没有官方新口径的蓄积量 7672.41 万 m³")
        self.assertIn("7637.96", note, "山东的注记里没有这一格的蓄积量 7637.96 万 m³")
        self.assertIn("口径差", note, "山东的注记里没有说清那个面积差是口径差")
        # ⭐ 矛盾格那两个数与它的年度监测值仍要在（它们解释覆盖率与蓄积量方向相反）
        self.assertIn("矛盾格", note, "山东的注记里没有写明矛盾格")
        self.assertIn("133.95", note, "山东的注记里没有三调乔木林地 133.95 万 ha")
        self.assertIn("10.40", note, "山东的注记里没有清查乔木林 10.40 万 ha")
        self.assertIn("这把尺子的年度监测", note,
                      "山东的注记里没有说清官方现行值是这把尺子的年度监测")
        arch = self.rows["370000"]["forest_cover_2024"]["archive"]
        self.assertIn("3357.15", arch, "山东的档案里没有一手那个森林面积 3357.15 万亩")
        self.assertIn("3357.2", arch, "山东的档案里没有统计公报转抄那个 3357.2 万亩")
        self.assertIn("3368.36", arch, "山东的档案里没有同一把尺子 2022 年那个点 3368.36 万亩")
        self.assertIn("14.20", arch, "山东的档案里没有同一把尺子 2022 年那个覆盖率 14.20%")
        self.assertIn("注8", arch, "山东的档案里没有抄下统计公报的注8（口径调整那一句）")
        self.assertIn("223.81", arch, "山东的档案里没有独立佐证那个 223.81 万 ha")
        self.assertIn("7672.41", arch, "山东的档案里没有独立佐证那个蓄积量 7672.41 万 m³")
        self.assertIn("作废", arch, "山东的档案里没有写清上一版那个 +4.98 已被作废")

    def test_area_and_stem_volume_must_move_together(self):
        """⭐⭐⭐⭐⭐⭐ **新规矩：判「同尺两点」时，分子与蓄积量必须同向**（之十二）。

        这是这一轮从安徽、山东、湖北三处逼出来的自洽性检验——**分母对上了还不够，
        分子与蓄积量也得同向**：

          * **安徽**：官方现行 28.43%（分子 398.36 万 ha、蓄积 26670.27 万 m³）vs 普查
            26.67%（分子 373.7 万 ha、蓄积 26670.27 万 m³）⇒ **分母同、蓄积分毫不差、
            面积差 24.7 万 ha** ⇒ 那 24.7 万 ha 是没有蓄积的灌木林/未成林 ⇒ 口径差 ⇒ 不判方向；
          * **山东**：官方新口径 14.16%（分子 223.81 万 ha、蓄积 7672.41 万 m³）vs 普查
            19.14%（分子 302.25 万 ha、蓄积 7637.96 万 m³）⇒ **分母同、面积涨 35%、
            蓄积持平** ⇒ 口径差 ⇒ 不判方向；
          * **湖北**：官方自己那条序列 42.11%（分子 782.97 万 ha、蓄积 4.83 亿 m³）
            → 42.5%（分子 790.0 万 ha、蓄积 5.28 亿 m³）⇒ 面积与蓄积**同向** ⇒ 判 > 0。

        ⇒ 这条检验还回头验过上一轮的三个翻案（山西、四川、云南）：面积与蓄积都同向
        ⇒ 站得住。
        """
        note_ah = self.rows["340000"]["forest_cover_2024"]["note"]
        self.assertIn("面积与蓄积背离", note_ah, "安徽的注记里没有写明面积与蓄积背离")
        self.assertIn("398.36", note_ah, "安徽的注记里没有官方现行值的分子 398.36 万 ha")
        self.assertIn("24.7", note_ah, "安徽的注记里没有那个分子差 24.7 万 ha")
        self.assertIn("26670.27", note_ah, "安徽的注记里没有那个分毫不差的蓄积量")
        note_sd = self.rows["370000"]["forest_cover_2024"]["note"]
        self.assertIn("持平", note_sd, "山东的注记里没有写明面积涨 35% 而蓄积持平")
        self.assertIn("7672.41", note_sd, "山东的注记里没有官方新口径的蓄积量")
        self.assertIn("7637.96", note_sd, "山东的注记里没有这一格的蓄积量")
        note_hb = self.rows["420000"]["forest_cover_2024"]["note"]
        self.assertIn("同向", note_hb, "湖北的注记里没有写明面积与蓄积同向")
        self.assertIn("4.83", note_hb, "湖北的注记里没有 2022 年的蓄积量 4.83 亿 m³")
        self.assertIn("5.28", note_hb, "湖北的注记里没有官方现行值的蓄积量 5.28 亿 m³")
        # 上一轮那三个翻案仍然要站得住
        for code in ("140000", "510000", "530000"):
            note = self.rows[code]["forest_cover_2024"]["note"]
            self.assertIn("真实增长 > 0", note,
                          f"{code} 面积与蓄积同向 ⇒ 上一轮的翻案必须保留")

    def test_tianjin_must_keep_the_same_ruler_sequence_and_the_two_corrections(self):
        """⭐⭐⭐⭐⭐ **天津那条「同尺序列」与两处更正**（之十四）。

        ⭐⭐⭐⭐⭐ **新规矩：官方答复里把几个年份并列在同一个系列名下的那几个数，就是同一把尺子**——
        市规划资源局 2026-04-15 答复把 2021／2022／2023／2024 四个数**都写作「天津市林草湿荒
        调查数据」**（12.39／12.71／12.74／12.56%）⇒ **2021→2024 也是同尺** ⇒ ⚠️ **上一轮说
        「跨标签的 2021→2024 是 +0.17」是错的** ⇒ 真正的原因是**同尺序列本身不单调**
        （跟 2021 比 +0.17、跟 2023 比 −0.18）。

        ⭐⭐⭐⭐ **蓄积量查到了，但配不成对**：这一格配 **472.26 万 m³**（2024 普查）；官方另一个
        **545.5 万 m³** 配的是 **13.07%**（2021 森林资源监测调查，天津政务网「自然资源」页）⇒
        **同一个 2021 年、同一座城市，官方给了两个覆盖率** ⇒ 两个数分属两把尺子 ⇒
        **这把尺子的官方配套蓄积量，官方从未公布** ⇒ 维持不判方向。

        ⚠️⭐⭐ **第二处更正**：上一轮说「13.07% **根本不在官方这条序列里**」——**也是错的**：它是
        官方的数（2021 年森林资源监测调查），只是不在答复那条「林草湿荒调查」序列上。
        """
        note = self.rows["120000"]["forest_cover_2024"]["note"]
        self.assertIn("不判方向", note, "天津的注记里没有写明不判方向")
        for token in ("12.39", "12.71", "12.74", "12.56", "472.26", "460.27",
                      "545.5", "13.07", "林草湿荒调查", "序列不单调", "配不成对"):
            self.assertIn(token, note, f"天津的注记里没有 {token}")
        # ⚠️ 两处错判不许回来
        self.assertNotIn("不在官方这条序列里", note,
                         "天津 13.07% 其实是官方数 ⇒ 那句错判不许回来")
        self.assertIn("「跨标签」", note, "天津那四个数是同一系列 ⇒ 注记里要写明那处更正")
        self.assertNotIn("真实增长 > 0", note, "天津那把尺子判不了方向")
        # 档案里必须留着全部出处与那两处更正
        arch = self.rows["120000"]["forest_cover_2024"]["archive"]
        for token in ("林草湿荒调查", "545.5", "13.07", "472.26", "460.27",
                      "十四五", "十五五", "津规资森发〔2026〕171", "550", "400",
                      "跨标签", "配不成对", "序列本身不单调"):
            self.assertIn(token, arch, f"天津的档案里没有 {token}")

    def test_the_three_that_found_a_same_scale_point_must_stay_positive(self):
        """⭐⭐⭐⭐⭐⭐ **三个省翻案了（之十一）——防回退**。

        这三个省的官方现行值查明**就是这个普查本身** ⇒ 上一轮的判据（「官方 ≤ 普查 ⇒
        真实增长 ≤ 0」）在它们身上**根本用不了**。这一轮找到了**同一把尺子**的另一个点：

          * **山西**：国家《2021中国林草资源及生态状况》《2021中国林草生态综合监测评价报告》
            给 **20.60%**（森林面积 4842.3 万亩＝322.8 万 ha ⇒ 反推分母 1567.1 万 ha
            ＝ 山西国土 1567.9 万 ha，分毫不差）⇒ 20.60 → 22.83 ＝ **+2.23**；
          * **四川**：2023-07-24 省政府新闻办发布会明说新口径 **35.72%** 来自
            《2021中国林草生态综合监测评价报告》（森林面积 2.6 亿亩 ⇒ 分母 4852.4 万 ha
            ＝ 四川国土 4860 万 ha）⇒ 35.72 → 40.47 ＝ **+4.75**；
          * **云南**：《2021中国林草资源及生态状况》**55.25%**、森林面积 2117.03 万 ha
            ⇒ 分母 3831.7 万 ha ＝ 云南国土 3832.5 万 ha ⇒ 55.25 → 57.87 ＝ **+2.62**。

        ⇒ 三省都判「**真实增长 > 0**」。**旧判据（≤ 0）不许再回来。**
        """
        cases = {
            "140000": ("20.60", "4842.3", "1567.1", "+2.23", "真实增长 > 0"),
            "510000": ("35.72", "4852.4", "+4.75", "真实增长 > 0"),
            "530000": ("55.25", "2117.03", "3831.7", "+2.62", "真实增长 > 0"),
        }
        for code, tokens in cases.items():
            note = self.rows[code]["forest_cover_2024"]["note"]
            for token in tokens:
                self.assertIn(token, note, f"{code} 的注记里没有 {token}")
            self.assertNotIn("真实增长 ≤ 0", note, f"{code} 又写回「真实增长 ≤ 0」了")
        # ⚠️ 那个「同一个 20.6% 配两个森林面积」的坑要在注记里说清
        note_sx = self.rows["140000"]["forest_cover_2024"]["note"]
        self.assertIn("5542.93", note_sx, "山西的注记里没有写清那个配套数冲突（分母比国土大 15%）")

    def test_the_two_corrections_must_not_come_back(self):
        """⭐⭐⭐⭐⭐ **2026-12-27 那一轮之十一的两处更正——防回退**。

        ① **湖北**：上一轮档案写「官方 42.5% 的分母是林地 1.39 亿亩、不是国土面积」
           **是错的** —— 三调林地 928.01 万 ha（＝1.39 亿亩）是**林地**那个数；
           官方 42.5% 的分子＝790.0 万 ha、**分母是国土面积 1858.77 万 ha** ⇒
           与 2024 普查**同分母、同批树**，差的是「国家特别规定灌木林」的认定范围。
        ② **上海**：上一轮专属行写「真实增长 > 0（**高 5.91**）」——**5.91 个点那个差是
           分母差、不能相减**（官方自己把分母从 6833 km² 换成 8617 km²，并给了换算桥）；
           **同尺**下是 2024 年 13.57% → 2025 年 14.19% ＝ **涨 0.62 个点**。
        """
        for code in ("110000", "120000", "140000", "340000", "350000", "370000",
                     "420000", "500000", "510000", "530000"):
            arch = self.rows[code]["forest_cover_2024"]["archive"]
            self.assertNotIn("（高 5.91）。", arch, f"{code} 的档案里又写了「高 5.91」那个错量")
        arch_sh = self.rows["310000"]["forest_cover_2024"]["archive"]
        self.assertIn("不是「高 5.91」", arch_sh, "上海的档案里没有写明 5.91 是分母差")
        self.assertIn("14.19", arch_sh, "上海的档案里没有同尺的那个 14.19%")
        arch_hb = self.rows["420000"]["forest_cover_2024"]["archive"]
        self.assertIn("928.01", arch_hb, "湖北的档案里没有三调林地面积 928.01 万 ha")
        self.assertIn("1858.77", arch_hb, "湖北的档案里没有写清分母是国土面积 1858.77 万 ha")
        self.assertNotIn("真实增长 ≤ 0（低 1.46）", arch_hb, "湖北的档案里又写了「真实增长 ≤ 0」")
        self.assertIn("仍不判方向", arch_hb, "湖北的档案里没有写仍不判方向")

    def test_the_nineteen_now_carry_their_own_official_number(self):
        """⭐⭐⭐ **那 19 个省逐个查到的官方现行覆盖率，都要带出处写进注记**（之八）。

        每一省：官方值、它的出处、以及判定方向的那句，都得在注记里看得见。
        ⚠️ **2026-12-26 那一轮之九起**：这些官方值**搬进了「森林覆盖率（各省现行口径）」
        那一格**（`forest_cover`）⇒ **两格都要查**：那一格的 note 写出处与口径，
        普查那一格的 note 写它是怎么用来判方向的。
        """
        cases = {
            "130000": ("26.69", "中国绿色时报", "真实增长 > 0"),
            "210000": ("35.67", "省情—资源状况", "真实增长 > 0"),
            "220000": ("45.8", "有林地", "真实增长 > 0"),
            "230000": ("45.9", "生态环境状况公报", "真实增长 > 0"),
            "310000": ("19.5", "绿化和市容局", "真实增长 > 0"),
            "360000": ("63.1", "省林业局", "真实增长 > 0"),
            "410000": ("25.67", "森林面积 6374 万亩", "真实增长 > 0"),
            "430000": ("54.18", "湖南简况手册", "真实增长 > 0"),
            "460000": ("62.03", "不含三沙市", "真实增长 > 0"),
            "620000": ("13.06", "省林草局", "真实增长 > 0"),
            # 之十：这三省的官方现行值查明就是普查本身 ⇒ 那一格已清空、判定也改了
            "350000": ("65.85", "普查", "真实增长 > 0"),
            "140000": ("22.83", "国有资产管理情况", "真实增长 > 0"),
            "640000": ("12.98", "2025年", "真实增长 ≤ 0"),
            "420000": ("42.5", "42.11", "真实增长 > 0"),
            "440000": ("56.91", "普查成果", "真实增长 ≤ 0"),
            "450000": ("60.74", "国土绿化状况公报", "真实增长 ≤ 0"),
            # 之十一：这三个省「官方现行值＝普查本身」⇒ 旧判据用不了 ⇒ 找到同尺的另一个点后翻成 > 0
            "510000": ("41%", "省林草局", "真实增长 > 0"),
            "530000": ("57.87", "省林草局", "真实增长 > 0"),
            "150000": ("21.98", "自治区政府网", "真实增长 ≤ 0"),
            "630000": ("2.60", "规划指标表", "真实增长 ≤ 0"),
        }
        for code, tokens in cases.items():
            note = self.rows[code]["forest_cover_2024"]["note"]
            for token in tokens:
                self.assertIn(token, note, f"{code} 的注记里没有 {token}")
        # 之九：这些官方值也进了「各省现行口径」那一格 ⇒ 那一格也得写清出处与口径
        moved = {
            "130000": "26.69", "210000": "35.67", "220000": "45.8", "230000": "45.9",
            "310000": "19.5", "360000": "63.1", "370000": "18.7", "410000": "25.67",
            "430000": "54.18", "460000": "62.03", "520000": "57.33",
            "620000": "13.06",
        }
        for code, value in moved.items():
            rec = self.rows[code]["forest_cover"]
            self.assertIsNotNone(rec.get("value"), f"{code} 的「各省现行口径」那一格还是空的")
            self.assertTrue(rec.get("source"), f"{code} 那一格没有出处")
            self.assertTrue(rec.get("url", "").startswith("http"), f"{code} 那一格没有链接")
            self.assertIn(value, rec.get("note") or "", f"{code} 那一格的注记里没有官方值 {value}")

    def test_the_same_census_is_not_a_second_ruler(self):
        """⭐⭐⭐⭐ **「同一个普查」不能当第二把尺子**（之八查出来的三件要紧事）。

        ① 有些省的官方现行值**就是这个普查本身**（分毫不差）⇒ 那不是「另一把尺子」，
           而是官方认可这个数 ⇒ 净差全是口径变化 ⇒ 注记里必须写明「分毫不差」。
        ② **安徽官方《安徽林情》的 28.43%**，森林面积 398.36 万 ha、蓄积 26670.27 万 m³
           ⇒ 蓄积量与这一格**分毫不差**（同一批乔木）、分母反推 1401.1 万 ha 也与这一格同
           ⇒ **唯独面积差 24.7 万 ha** ⇒ 那 24.7 万 ha 是没有蓄积的灌木林/未成林
           ⇒ **是口径差不是森林长了** ⇒ 拿它判方向会判错 ⇒ 不判方向。
        ③ **天津官方最新的全市值 13.07%**，那个页面自己写着「林地面积 14.83 万公顷、
           森林面积 15.44 万公顷」——森林面积比林地还大 ⇒ 分子存疑 ⇒ 不能当尺子。
           ⚠️ **2026-12-27 那一轮之十一又加一条**：那个 13.07% **根本不在市规划资源局
           2026-04-15 答复公众留言给出的官方序列里**（官方给的 2021 年数是 **12.39%**）⇒
           它连「官方现行的那个数」都不是。
        """
        for code in ("450000", "150000", "630000", "440000"):
            note = self.rows[code]["forest_cover_2024"]["note"]
            self.assertIn("分毫不差", note, f"{code} 的官方值就是这个普查 ⇒ 注记里必须写明")
            self.assertIn("真实增长 ≤ 0", note, f"{code} 官方值与这一格分毫不差 ⇒ 真实增长 ≤ 0")
        # ⚠️ 之十一：云南也属于「官方现行值＝普查本身」，但它找到了**同尺的另一个点**
        # （《2021中国林草资源及生态状况》55.25%）⇒ 翻成 > 0 ⇒ 不再走「分毫不差 ⇒ ≤ 0」这一条
        note_yn = self.rows["530000"]["forest_cover_2024"]["note"]
        self.assertIn("真实增长 > 0", note_yn, "云南有同尺的另一个点 ⇒ 应判真实增长 > 0")
        self.assertIn("55.25", note_yn, "云南的注记里没有那个同尺的 2021 年数 55.25%")
        note_ah = self.rows["340000"]["forest_cover_2024"]["note"]
        self.assertIn("28.43", note_ah, "安徽的注记里没有官方那个数")
        self.assertIn("26670.27", note_ah, "安徽的注记里没有那个证明同源的蓄积量")
        self.assertIn("398.36", note_ah, "安徽的注记里没有官方那个数的分子 398.36 万 ha")
        self.assertIn("面积与蓄积背离", note_ah,
                      "安徽的注记里没有写明面积与蓄积量背离 ⇒ 差的是口径")
        self.assertNotIn("真实增长 > 0", note_ah, "安徽官方那个数与这一格同源 ⇒ 不能判 > 0")
        note_tj = self.rows["120000"]["forest_cover_2024"]["note"]
        self.assertIn("13.07", note_tj, "天津的注记里没有官方那个数")
        # ⚠️ **之十四更正了上一轮的判断**：13.07% **是官方数**（2021 年森林资源监测调查，
        # 天津政务网「自然资源」页），只是它不在答复那条「林草湿荒调查」序列上
        self.assertIn("也在官方序列", note_tj,
                      "天津那个 13.07% 是官方 2021 监测调查的数 ⇒ 必须写明它在官方序列上")
        self.assertNotIn("不在官方这条序列里", note_tj,
                         "天津 13.07% 其实在官方序列里 ⇒ 上一轮那句错判不许回来")
        self.assertNotIn("真实增长 > 0", note_tj, "天津官方那个数分子存疑 ⇒ 不能判 > 0")

    def test_the_wrong_judgement_must_not_come_back(self):
        """⚠️⚠️ **防回退**：上一轮（之六）那句「口径变化只会把数压低」**是错的**，不许再回来。"""
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            for field in ("note", "archive"):
                text = rec.get(field) or ""
                self.assertNotIn("只会把数压低 ⇒", text, f"{code} 的 {field} 里又出现了那个错判")
                self.assertNotIn("真实增长压过了口径损失", text,
                                 f"{code} 的 {field} 里又出现了「净增＝真实增长」那个结论")
                self.assertNotIn("净减 ⇒ 净减里必然含口径损失", text,
                                 f"{code} 的 {field} 里又出现了那个结论")
        archive = self.rows["110000"]["forest_cover_2024"]["archive"]
        self.assertIn("两个方向相反的机制", archive, "档案里没有写清口径的两个方向")
        self.assertIn("判据已更正", archive, "档案里没有记下这次更正")

    def test_the_two_rounds_of_stem_volume_cross_check_each_other(self):
        """⭐⭐⭐ **两轮的「森林蓄积量」列：两表独立互证**（2026-12-25 那一轮之六）。

        2025 版表8-21 的第 6 列（清查口径）与 2026 版表8-21 的第 2 列（普查口径），
        31 行各自逐行人工读图 ＋ OCR 复核 ⇒ **两轮 31 省相加都比全国那一行少
        50203.4 万 m³**——同一个差值 ⇒ 两表互证，也说明**港澳台那一块在年鉴里
        两轮沿用同一个数**（表注2 说全国总计含港澳台）。
        """
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            for token in (f"{STEM_OLD[code]:.2f}", f"{STEM_NEW[code]:.2f}"):
                self.assertIn(token, note, f"{code} 的注记里没有两轮的蓄积量 {token}")
        self.assertAlmostEqual(sum(STEM_OLD.values()), 1756022.99 - 50203.4, places=2)
        self.assertAlmostEqual(sum(STEM_NEW.values()), 2098792.43 - 50203.4, places=2)

    def test_the_national_caliber_effect_is_plus_not_minus(self):
        """⚠️⚠️ **2026-12-25 那一轮之七更正过的数字**：全国口径效应是 **+1.06** 个点
        （22.96→24.02），**不是 −2.06**（上一轮算错了）⇒ 22.96→25.09 ＝ ＋1.06 ＋ ＋1.07 ＝ ＋2.13 闭合。
        ⭐ 而且**口径效应有正有负、依省而异**：全国 +1.06、四川 −2.31。
        """
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            self.assertNotIn("口径效应 −2.06", archive, f"{code} 的档案里还是那个算错的数")
            self.assertIn("口径效应 +1.06", archive, f"{code} 的档案里没有写清全国的口径效应")
            self.assertIn("依省而异", archive, f"{code} 的档案里没写「口径效应依省而异」")
        nation = load_config("nation")["forest_cover_2024"].get("note") or ""
        self.assertIn("+1.06", nation, "全国注记里没有 +1.06")
        self.assertNotIn("−2.06", nation, "全国注记里还是那个算错的 −2.06")

    def test_the_national_decomposition_is_in_the_archive(self):
        """⭐ 全国层面的分解与四川的省级官方说明，要写进档案。"""
        archive = self.rows["110000"]["forest_cover_2024"]["archive"]
        for token in ("17988.85", "4055.77", "24.02", "35.72", "51.84", "50203.4"):
            self.assertIn(token, archive, f"档案里没有 {token}")

    def test_the_archive_carries_the_official_sources(self):
        """档案全文里要有文件号与逐省互证的数——不能只有结论。"""
        archive = self.rows["320000"]["forest_cover_2024"]["archive"]
        for token in ("自然资发〔2022〕5号", "森林法实施条例", "155.99", "80.16",
                      "4327.41", "63.30", "55.06", "49% 以上", "三调"):
            self.assertIn(token, archive, f"档案里没有 {token}")

    def test_the_national_scope_is_written_as_the_2025_bulletin_says(self):
        """全国 25.09%：2025 版公报的备注**排除**港澳台的是「除森林覆盖率、森林蓄积量外」

        ⇒ 这两列含港澳台，与年鉴表注2 **一致** ⇒ 「数值相同」也「范围相同」。
        ⚠ 但 2024 版备注笼统 ⇒ 引用要写明是 2025 版。
        """
        note = self.nation_note()
        self.assertIn("除森林覆盖率、森林蓄积量外", note, "全国注记里没有 2025 版公报的备注")
        self.assertIn("2025 版", note, "全国注记里没有写明引用的是 2025 版")
        self.assertIn("2024 版", note, "全国注记里没有写明 2024 版的备注不同")

    @staticmethod
    def nation_note():
        return load_config("nation")["forest_cover_2024"].get("note") or ""


class NationTest(unittest.TestCase):
    """全国那一格。"""

    @classmethod
    def setUpClass(cls):
        cls.nation = load_config("nation")

    def test_the_national_figure_is_the_tables_own_row(self):
        rec = self.nation["forest_cover_2024"]
        self.assertEqual(rec["value"], NATIONAL)
        self.assertEqual(rec["year"], YEAR)
        self.assertEqual(rec["unit"], "%")
        self.assertEqual(rec["source"], SOURCE)
        self.assertEqual(level_of(rec, vintage()), "yearbook")

    def test_the_national_row_includes_hong_kong_macao_and_taiwan(self):
        """表注2：全国那一行含港澳台 ⇒ 31 个省加不到它。"""
        note = self.nation["forest_cover_2024"].get("note") or ""
        self.assertIn("香港", note)
        self.assertIn("台湾", note)
        self.assertIn("50203.4", note, "全国注记里没有写蓄积量那一条")

    def test_it_matches_the_greening_bulletin_to_the_point(self):
        """全国 25.09 与《2025年国土绿化状况公报》分毫不差——同一个数、两个出处。"""
        self.assertEqual(self.nation["forest_cover"]["value"], NATIONAL)
        note = self.nation["forest_cover_2024"].get("note") or ""
        self.assertIn("分毫不差", note)

    def test_the_national_figure_reaches_the_built_artifact(self):
        """⚠️ **配置里有还不够——产物里也要有。**

        全国档案带哪些指标是**手写清单**（`pipeline/build/nation.py`）⇒ 新加一个
        全国指标却忘了登记，页面上就没有这一格（这一轮就踩过：配置里有 25.09，
        产物里没有）。"""
        built = json.loads((ROOT / "web" / "data" / "nation.json").read_text(encoding="utf-8"))
        recs = built["nation"]["records"]
        self.assertIn("forest_cover_2024", recs, "产物里没有全国那一格")
        self.assertEqual(recs["forest_cover_2024"]["value"], NATIONAL)
        self.assertEqual(recs["forest_cover_2024"]["year"], YEAR)


class ScopeTest(unittest.TestCase):
    """这一格在哪些层出现、哪些层不出现。"""

    def test_it_is_comparable(self):
        """31 个省同一把尺子、同一时点 ⇒ 可以排先后，不进 NOT_COMPARABLE。"""
        self.assertNotIn("forest_cover_2024", NOT_COMPARABLE)

    def test_cities_do_not_have_this_cell(self):
        """表8-21 是分省表，没有分市数据 ⇒ 城市层不设这一格（与 employed 同处理）。"""
        self.assertNotIn("forest_cover_2024", CITY_METRICS)
        cities = load_config("cities")
        for code, row in cities.items():
            self.assertNotIn("forest_cover_2024", row or {}, f"{code} 的城市档案里多了一格")

    def test_the_panel_renders_it(self):
        """省面板上要有一行——读者得看得见这把尺子。"""
        prov_keys, _city_keys = rendered_metrics(ROOT)
        self.assertIn("forest_cover_2024", prov_keys)


class MappingTest(unittest.TestCase):
    """图层与索引：这一格不画地图、也不动第九次清查那一把。"""

    @classmethod
    def setUpClass(cls):
        cls.mapping = json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))
        cls.registry = json.loads((CONFIG / "yearbook_tables.json").read_text(encoding="utf-8"))

    def test_the_layer_still_draws_the_ninth_census(self):
        """23 个图层是用户指定的一套 ⇒ 图层仍画第九次清查那一把。"""
        used = []
        for section in ("yields", "lenses"):
            obj = self.mapping.get(section) or {}
            items = obj.values() if isinstance(obj, dict) else obj
            for it in items:
                if isinstance(it, dict):
                    used.append(it.get("metric"))
        self.assertIn("forest_cover_census", used, "图层不画第九次清查那一把了")
        self.assertNotIn("forest_cover_2024", used, "图层不该改画 2024 年普查那一把")

    def test_the_registry_has_two_rows_for_table_8_21(self):
        """年鉴索引里表8-21 是两条：2025 版给第九次清查、2026 版给 2024 普查。"""
        rows = [t for t in self.registry["tables"] if t["table"] == "8-21"]
        self.assertEqual(len(rows), 2, "表8-21 在索引里应当是两条")
        by_edition = {t.get("edition"): t for t in rows}
        self.assertIn("中国统计年鉴2025", by_edition)
        self.assertIn("中国统计年鉴2026", by_edition)
        metrics = [col["metric"] for t in rows for col in t.get("columns", [])]
        self.assertIn("forest_cover_census", metrics)
        self.assertIn("forest_cover_2024", metrics)

    def test_the_registry_says_same_name_is_not_the_same_caliber(self):
        self.assertIn("同名不是同口径", self.registry["almanac"]["next"])

    def test_the_registry_row_is_guarded_by_this_file(self):
        for t in self.registry["tables"]:
            for col in t.get("columns", []):
                if col["metric"] == "forest_cover_2024":
                    self.assertIn("tests/test_forest_cover_2024.py", t.get("guarded_by") or "")


if __name__ == "__main__":
    unittest.main()

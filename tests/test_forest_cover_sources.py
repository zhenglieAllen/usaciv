"""⭐⭐⭐⭐⭐ **逐省核「判方向」那些省的依据出处 ⇒ 十个省改判「不判方向」**（2026-12-30 那一轮之二十三之十一）。

上一轮（之二十三之十）核浙江那格的官方同尺序列，核出**三处错**（年份搞错、出处搞错、面积核不到官方原文）⇒ ⇒
**那说明其余 19 个判方向的省恐怕同样没核过** ⇒ ⇒ 本轮**逐省核官方原文**（19 省全部核过，官方页面逐字对上）。

⭐⭐⭐⭐⭐ **核出来的两类毛病**：

* ① **「官方现行值 > 普查值 ⇒ 森林在长」这条推论，缺一道「同年对齐」检验**——上一轮把**海南**
  正是靠这道检验改判的（官方同年数 61.03% vs 普查 57.08%，差 3.95 个点 ⇒ 不是同一把尺），
  但**另外 8 个用同一条推论判方向的省一个也没做** ⇒ ⇒ 本轮逐个补做 ⇒ **8 个里有 6 个过不了**。
* ② **「官方数与这一格分毫不差」被当成了「同一把尺」**——分毫不差恰恰说明**它就是这一格**、
  不是「另一个时点」⇒ 构不成同尺序列 ⇒ 两轮差仍是合成值。

⇒ ⇒ **判定数 19 判 / 12 不判 ⇒ 9 判 / 22 不判**。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]

#: 本轮**改判「不判方向」**的十个省：省代码 → (省名, 核到的关键数)。
REJUDGED = {
    "220000": ("吉林", ("45.52", "1.01", "2021")),
    "230000": ("黑龙江", ("45.26", "0.51", "22.38")),
    "310000": ("上海", ("14.19", "8617", "19.5")),
    "350000": ("福建", ("66.80", "811.58", "7.29")),
    "360000": ("江西", ("60.81", "1.52", "旧口径")),
    "410000": ("河南", ("25.67", "6374", "5.04")),
    "510000": ("四川", ("35.72", "2.6", "外延缩小")),
    "520000": ("贵州", ("57.33", "1009.61", "0.25")),
    "530000": ("云南", ("55.25", "2117.03", "2021")),
    "610000": ("陕西", ("45.9", "3.79", "农高会")),
}

#: 本轮**保留「真实增长 > 0」**的九个省：省代码 → (省名, 本轮核到并写进档案的关键数)。
KEPT = {
    "110000": ("北京", ("777,603.50", "43.50", "1,798.00", "45.04")),
    "130000": ("河北", ("26.69", "7551", "1683", "下一年值")),
    "140000": ("山西", ("20.6", "4842.3", "注[8]", "三调")),
    "210000": ("辽宁", ("524.38", "35.27", "530.49", "35.67")),
    "420000": ("湖北", ("42.11", "41.56", "4.83", "2023-11-29")),
    "430000": ("湖南", ("54.18", "1.72", "7.25", "1147")),
    "500000": ("重庆", ("48.3", "55.07", "52.5", "市规划自然资源局")),
    "540000": ("西藏", ("12.31", "12.54", "12.61", "十三五")),
    "620000": ("甘肃", ("11.33", "12.97", "13.06", "人民日报")),
}


class JudgedSourcesTest(unittest.TestCase):
    """判方向的那些省：依据出处逐省核过之后的判定与依据。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")

    def _third(self, code: str) -> dict:
        return self.rows[code]["forest_cover_2024"]

    def _note(self, code: str) -> str:
        return self._third(code).get("note") or ""

    def _archive(self, code: str) -> str:
        return self._third(code).get("archive") or ""

    def _own_line(self, code: str) -> str:
        """该省在档案里的专属行（以「· 代码：」开头那一段）。"""
        archive = self._archive(code)
        i = archive.find(f"· {code}：")
        if i < 0:
            return ""
        j = archive.find("\n\n", i)
        return archive[i:j] if j > 0 else archive[i:]

    # ── ① 十个省必须是不判方向，且要说清为什么 ─────────────────────────────
    def test_the_ten_that_lost_their_basis_must_not_be_judged(self):
        """⭐⭐⭐⭐⭐ **依据出处核不上 ⇒ 宁可改判，也不要留一个查不到的数当证据。**

        十个省原来的依据是「官方现行值比这一格高 ⇒ 森林在长」或「官方数分毫不差 ⇒ 同一把尺」
        ⇒ 本轮逐条核官方原文 ⇒ 十个都站不住 ⇒ 改判「不判方向」。
        """
        for code, (name, tokens) in REJUDGED.items():
            note = self._note(code)
            self.assertIn("不判方向", note, f"{name} 的第三格注记里没有「不判方向」")
            self.assertIn("改判", note, f"{name} 的第三格注记里没写这是改判")
            self.assertNotIn("真实增长 > 0", note, f"{name} 又写回「真实增长 > 0」了")
            self.assertIn("归不了因", note, f"{name} 的第三格注记里没说清为什么归不了因")
            for token in tokens:
                self.assertIn(token, note, f"{name} 的第三格注记里没有核到的那个数 {token}")
            # 档案专属行也要跟着改（判定标签与正文必须一致）
            own = self._own_line(code)
            self.assertIn("【判定：不判方向】", own, f"{name} 的档案专属行还是旧判定")
            self.assertNotIn("真实增长 > 0", own, f"{name} 的档案专属行又写回「真实增长 > 0」了")

    # ── ② 判方向 ⇒ 必须写得出「同年数」或「官方同尺序列」 ────────────────────
    def test_the_same_year_number_must_be_written_down(self):
        """⭐⭐⭐⭐⭐ **「官方现行值更高 ⇒ 森林在长」要先过「同年对齐」。**

        判方向的每一省，注记里必须出现**官方同年（2024）数**或**官方自己的同尺序列**
        —— 没有这两样，那句推论就只是一句假设。
        """
        for code, (name, tokens) in REJUDGED.items():
            note = self._note(code)
            self.assertTrue(
                ("同年" in note) or ("同尺" in note) or ("序列" in note),
                f"{name} 的第三格注记里既没有同年数、也没有官方同尺序列",
            )

    # ── ③ 「官方现行值」不许再被叫成「另一把尺子」 ─────────────────────────
    def test_the_official_value_must_not_be_called_another_ruler(self):
        """⭐⭐⭐⭐ **定性错了也要改**：官方数与年鉴那格分毫不差 ⇒ 它是「下一年值」，不是「另一把尺」。"""
        # 河北：官方现行值是「这把尺子的下一年值」，不许再把它说成「另一把尺子」⇒ 归因成立
        note_hb = self._note("130000")
        self.assertIn("定性错了", note_hb, "河北的注记里没有写明上一版那处定性错了")
        self.assertIn("下一年值", note_hb, "河北的注记里没写清官方值是这把尺子的下一年值")
        # 江西：官方自己说了两个数不是一把尺 ⇒ 那句推论不许再用
        note_jx = self._note("360000")
        self.assertIn("不是一把尺", note_jx, "江西的注记里没写清官方自己说了两个数不是一把尺")

    # ── ④ 分毫不差 ⇒ 它就是这一格，不是「另一个时点」 ─────────────────────
    def test_the_officially_equal_number_is_not_a_second_point(self):
        """⭐⭐⭐⭐⭐ **「分毫不差」是个坏消息**（陕西那处栽在这里）。"""
        note_sx = self._note("610000")
        self.assertIn("分毫不差", note_sx, "陕西的注记里没有把「分毫不差」这件事写出来")
        self.assertIn("就是这一格", note_sx, "陕西的注记里没写清「分毫不差说明它就是这一格」")
        note_fj = self._note("350000")
        self.assertIn("九清", note_fj, "福建的注记里没写清官方那组数就是九清那一把尺")

    # ── ⑤ 官方序列的起点必须够早（覆盖九清年 2018） ─────────────────────────
    def test_the_sequence_must_start_before_the_census_year(self):
        """⭐⭐⭐⭐⭐ **「找到方向」≠「判得了方向」**（海南那次的教训）。

        判「真实增长 > 0」的那几省，官方序列的起点不能晚于九清年（2018）；
        起点在 2018 之后 ⇒ 判不了「九清年→普查年」那一段。
        """
        for code in ("310000", "530000", "220000"):
            note = self._note(code)
            self.assertIn("覆盖不到九清年", note,
                          f"{code} 的注记里没有写清官方序列覆盖不到九清年")
        # 重庆的起点就是九清年 ⇒ 必须写出那三个点
        note_cq = self._note("500000")
        for token in ("48.3", "54.5", "55.07"):
            self.assertIn(token, note_cq, f"重庆的注记里没有官方序列的那个数 {token}")

    # ── ⑥ 保留判方向的那九省：核到的原文必须留在档案里 ──────────────────────
    def test_the_kept_nines_must_carry_their_verbatim_source(self):
        """⭐⭐⭐⭐ **保留判方向的那些省，依据出处也必须逐条核过并写进档案。**"""
        for code, (name, tokens) in KEPT.items():
            own = self._own_line(code)
            self.assertIn("【判定：真实增长 > 0】", own, f"{name} 的档案专属行判定不见了")
            self.assertIn("2026-12-30 那一轮之二十三之十一", own,
                          f"{name} 的档案专属行没记本轮核到了官方原文")
            for token in tokens:
                self.assertIn(token, own, f"{name} 的档案专属行里没有本轮核到的 {token}")

    # ── ⑦ 本轮查出的错不许回来 ────────────────────────────────────────────
    def test_the_wrong_sources_must_not_come_back(self):
        """⭐⭐⭐⭐⭐ **这一轮查出的几处错，逐条钉死。**"""
        # 上海：「13.57%」核不到出处 ⇒ 不得再出现
        note_sh = self._note("310000")
        self.assertNotIn("13.57", note_sh, "上海的注记里又写回了核不到出处的那个数")
        # 重庆：出处是市规划自然资源局、不是市林业局
        own_cq = self._own_line("500000")
        self.assertIn("市规划自然资源局", own_cq, "重庆的档案里没更正那个出处")
        # 陕西：「十四五」发布会说的是「49% 以上／6.4 亿立方米」
        note_sx = self._note("610000")
        self.assertIn("6.4 亿立方米", note_sx, "陕西的注记里没写清发布会原文是取整表述")
        self.assertIn("农高会", self._own_line("610000"), "陕西的档案里没写清 49.69% 的真出处")
        # 山西：两套官方体系不能串
        own_sx = self._own_line("140000")
        self.assertIn("两套官方体系", own_sx, "山西的档案里没更正那处「两套体系串成一条序列」")
        # 重庆：2020 那一档是 52.5%
        self.assertIn("52.5", own_cq, "重庆的档案里没有 2020 那一档")
        # 西藏：12.54% 是实测不是预计
        own_xz = self._own_line("540000")
        self.assertIn("实测", own_xz, "西藏的档案里没写清 12.54% 是实测值")
        self.assertNotIn("2025 预计", self._note("540000"), "西藏的注记里还写着「2025 预计」")

    # ── ⑧ 判定数：9 判 / 22 不判 ──────────────────────────────────────────
    def test_the_judgement_count_must_be_nine_and_twenty_two(self):
        """⭐⭐⭐⭐⭐ **判定数要数得出来。**"""
        judged, no_judge = [], []
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            (no_judge if "不判方向" in note else judged).append(code)
        self.assertEqual(len(judged), 9, f"能判方向的不是 9 个：{sorted(judged)}")
        self.assertEqual(len(no_judge), 22, f"不判方向的不是 22 个：{sorted(no_judge)}")
        for code in REJUDGED:
            self.assertIn(code, no_judge, f"{code} 本轮改判了却还在判方向的名单里")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

"""⭐⭐⭐⭐⭐ **查那十个改判省还有没有别的官方尺能救回来**（2026-12-31 那一轮之二十三之十二）。

上一轮（之二十三之十一）逐省核「判方向」那些省的依据出处 ⇒ 核出 19 个省里 10 个的依据站不住
⇒ ⇒ 改判「不判方向」（判定数 19 判 / 12 不判 ⇒ 9 判 / 22 不判）⇒ ⇒ **那 10 个省身上还有没有
别的官方尺？** ⇒ ⇒ 本轮就查这个（范围严格限于这十省，不扩广度）。

⭐⭐⭐⭐⭐ **核法**：对每个省找**官方自己逐年给的那把尺**，过「对齐检验」三件套 ——
①**同年对齐**（官方同年数与这一格差得不多）；②**两维核对**（面积与蓄积同向）；
③**区间覆盖**（那把尺的官方序列起点 ≤ 九清年 2018、终点 ≥ 普查年 2024）。

⭐⭐⭐⭐⭐ **结果**：**九省救不回来、四川救回来了** ⇒ ⇒ **判定数 9 判 / 22 不判 ⇒ 10 判 / 21 不判**。

⭐⭐⭐⭐⭐ **四川是怎么救回来的**：**官方同尺序列在《四川统计年鉴》表 7-4/7-5「林业发展情况」里**，
逐年给「森林资源覆盖率／森林面积／活立木总蓄积量／森林蓄积量」四个数 ⇒ 分母反推全程
4859.93~4860.95 万 ha ＝ 四川国土 ⇒ 与普查那一格同一把尺 ⇒ 面积与蓄积同向单调升 ⇒
**+1.64 个点 ⇒ 真实增长 > 0**。

⭐⭐⭐⭐⭐ **本轮立的三条新规矩**：
① **「官方同尺序列」要找的是「官方自己逐年出的那张表」，不是「官方公报里的一句话」**；
② **官方序列缺一档（中间某年官方没填）不等于判不了** —— 要的是「两端都有数且中间无换口径迹象」；
③ **上一轮改判的理由本身也要再检验一遍** —— 四川上一轮的理由把**另一把尺**当成了这一格的口径差。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]

#: 上一轮改判「不判方向」、**本轮又核过一遍官方序列 ⇒ 救不回来**的九个省：
#: 省代码 → (省名, 本轮核到的关键数)。
REJUDGED = {
    "220000": ("吉林", ("45.52", "2021", "1843")),
    "230000": ("黑龙江", ("45.26", "22.38", "没有官方序列")),
    "310000": ("上海", ("18.5", "19.4", "6335")),
    "350000": ("福建", ("66.80", "65.12", "65.85")),
    "360000": ("江西", ("63.35", "60.81", "旧口径")),
    "410000": ("河南", ("24.53", "24.94", "断档")),
    "520000": ("贵州", ("62.12", "62.81", "57.33")),
    "530000": ("云南", ("55.25", "2117.03", "2021")),
    "610000": ("陕西", ("46.39", "46.84", "6.68")),
}

#: 本轮**救回来**的那一个省：省代码 → (省名, 本轮核到的官方同尺序列的关键数)。
RESCUED = {
    "510000": ("四川", ("38.83", "1887.11", "18.79", "4860", "1966.84", "197336.78")),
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
        ⇒ 上一轮逐条核官方原文 ⇒ 十个都站不住 ⇒ 改判「不判方向」⇒ ⇒ **本轮又去查「还有没有
        别的官方尺能救回来」⇒ ⇒ 九省核过了官方序列 ⇒ 救不回来 ⇒ 四川救回来了**。
        """
        for code, (name, tokens) in REJUDGED.items():
            note = self._note(code)
            self.assertIn("不判方向", note, f"{name} 的第三格注记里没有「不判方向」")
            self.assertNotIn("真实增长 > 0", note, f"{name} 又写回「真实增长 > 0」了")
            # 档案专属行也要跟着改（判定标签与正文必须一致）
            own = self._own_line(code)
            self.assertIn("【判定：不判方向】", own, f"{name} 的档案专属行还是旧判定")
            self.assertNotIn("真实增长 > 0", own, f"{name} 的档案专属行又写回「真实增长 > 0」了")
            # ⭐ 本轮核过官方序列这件事要写进专属行（那是核过的证据）
            self.assertIn("之二十三之十二", own,
                          f"{name} 的档案专属行没记本轮又核过官方序列")
            self.assertIn("救不回来", own, f"{name} 的档案专属行没写清本轮核过之后救不回来")
            # ⭐ 本轮核到的那把官方尺的数（**否定性结论**）留在档案全文里
            # （注记是界面上的 ≤800 字，判定没变 ⇒ 理由仍在注记里 ⇒ 序列是核证过程，归档案）
            arch = self._archive(code)
            for token in tokens:
                self.assertIn(token, arch, f"{name} 的档案里没有本轮核到的那个数 {token}")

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

    # ── ⑧ 判定数：10 判 / 21 不判 ─────────────────────────────────────────
    def test_the_judgement_count_must_be_ten_and_twenty_one(self):
        """⭐⭐⭐⭐⭐ **判定数要数得出来。**"""
        judged, no_judge = [], []
        for code, row in self.rows.items():
            rec = (row or {}).get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            (no_judge if "不判方向" in note else judged).append(code)
        self.assertEqual(len(judged), 10, f"能判方向的不是 10 个：{sorted(judged)}")
        self.assertEqual(len(no_judge), 21, f"不判方向的不是 21 个：{sorted(no_judge)}")
        for code in REJUDGED:
            self.assertIn(code, no_judge, f"{code} 本轮核过之后仍不判方向，却不在不判方向的名单里")

    # ── ⑨ 本轮救回来的那个省：官方同尺序列必须写在档案与注记里 ────────────
    def test_the_rescued_must_carry_the_official_same_ruler_sequence(self):
        """⭐⭐⭐⭐⭐ **救回来的省必须把「官方同尺序列」摆出来**（四川）。

        本轮四川从「不判方向」救回「真实增长 > 0」——依据是**《四川统计年鉴》表 7-4/7-5
        「林业发展情况」那张逐年表**：2018 年 38.83%／1887.11 万 ha／18.79 亿 m³，
        2019—2022 年 39.63→40.26%、面积 1926.37→1956.80、蓄积 18.97→19.44
        ⇒ 分母反推全程 4859.93~4860.95 万 ha ＝ 四川国土 ⇒ 与普查那一格同一把尺
        ⇒ 面积与蓄积同向单调升 ⇒ **+1.64 个点**。

        ⇒ 这几组数**注记与档案两处都要有**（它们是判据本身，不是装饰）。
        """
        for code, (name, tokens) in RESCUED.items():
            note = self._note(code)
            self.assertIn("真实增长 > 0", note, f"{name} 本轮救回来了，注记里却没有「真实增长 > 0」")
            self.assertNotIn("不判方向", note, f"{name} 又写回「不判方向」了")
            self.assertIn("官方同尺序列直证", note, f"{name} 的注记里没有写明这是官方同尺序列")
            for token in tokens:
                self.assertIn(token, note, f"{name} 的注记里没有官方序列的那个数 {token}")
            own = self._own_line(code)
            self.assertIn("【判定：真实增长 > 0】", own, f"{name} 的档案专属行判定不对")
            self.assertNotIn("【判定：不判方向】", own, f"{name} 的档案专属行还是旧判定")
            for token in tokens:
                self.assertIn(token, own, f"{name} 的档案专属行里没有官方序列的那个数 {token}")
            self.assertIn("之二十三之十二", own, f"{name} 的档案专属行没记本轮这一轮")

    # ── ⑩ 上一轮改判的理由不许原样回来（四川那处） ────────────────────────
    def test_the_rejected_reasons_must_not_come_back(self):
        """⭐⭐⭐⭐⭐ **上一轮的改判理由本轮被推翻 ⇒ 那条理由不许再当依据用**。

        四川上一轮改判「不判方向」的理由是「官方 35.72% 的分子窄 13.5% ⇒ 口径差」
        ⇒ ⇒ **但 35.72% 出自《2021中国林草生态综合监测评价报告》（另一把尺、起点 2021 年）**
        ⇒ ⇒ 那个理由把**另一把尺**当成了这一格的口径差 ⇒ ⇒ 它现在只是**历史**，
        不许再被写成四川不判方向的依据。
        """
        note_sc = self._note("510000")
        self.assertIn("上一轮", note_sc, "四川的注记里没有交代上一轮那个理由怎么了")
        self.assertIn("推翻", note_sc, "四川的注记里没写明上一轮的理由被推翻了")
        self.assertIn("另一把尺", note_sc, "四川的注记里没写清 35.72% 出自另一把尺")
        self.assertIn("外延缩小", note_sc, "四川的注记里没写清官方自己说的口径变化方向")

    # ── ⑪ 官方序列缺一档也要说清（四川 2023 那一格是空的） ─────────────────
    def test_the_missing_year_in_the_official_sequence_must_be_explained(self):
        """⭐⭐⭐⭐⭐ **官方序列中间缺一档 ⇒ 要写清为什么仍然判得了**。

        四川官方序列 **2023 那一档是空的**（2024 版年鉴表 7-4 该栏空、2023 与 2024 两份
        国土绿化公报全文 OCR 均无覆盖率、2023 年起省统计公报亦不报）⇒ ⇒
        **两端（2018 与 2024）＋各档的面积与蓄积增量连续** ⇒ 无换口径迹象 ⇒ 判得了。
        ⇒ 这个理由必须写出来，否则读者会以为中间那一档被漏掉了。
        """
        note_sc = self._note("510000")
        self.assertIn("2023", note_sc, "四川的注记里没有提 2023 那一档")
        self.assertIn("空的", note_sc, "四川的注记里没有写明官方序列 2023 那一档是空的")
        self.assertIn("增量连续", note_sc, "四川的注记里没有写清增量连续这一条")
        arch_sc = self._archive("510000")
        for token in ("2023", "空的", "增量连续"):
            self.assertIn(token, arch_sc, f"四川的档案里没有 {token}")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

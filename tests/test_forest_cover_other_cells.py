"""⭐⭐⭐⭐⭐ **另两格也要核「正文 vs 标签」**（2026-12-29 那一轮之二十三之三）。

上一轮（之二十三之二）核的是第三格（2024 年普查）——**31 个省「正文结论 vs 标签」逐个核**，
抓出江苏那一处真矛盾。⇒ 这一轮把同一把尺子用到**另外两格**上：

  * `forest_cover`——**各省自己报的现行值**（19 个省有值）。它只负责说清「这个数出自哪里、
    是什么口径、跟 2024 普查那一格是什么关系」；**判定不在这一格做**（在第三格做）。
  * `forest_cover_census`——**第九次全国森林资源清查**（31 个省同一把尺子、同一时点）。
    它的正文结论全省逐字相同（「两轮不是同一把尺子 ⇒ 分两格摆着、不混比」）⇒ 无矛盾。

这一轮机器+人工核出来的**真错误只有一个，但很实**：

  🔴 **辽宁（210000）那一格抄串了黑龙江的数**——原注记写「省林草局那一套（2020年）是 47.3%…
  2024年公报作 45.26%」。逐条核实：
      * **47.3% ＝ 黑龙江** 2020 年底森林面积 2150 万 ha 的省林草局口径
        （《黑龙江省林地保护利用规划(2010-2020年)》目标值，2021-05 央广网/黑龙江日报复核）；
      * **45.26% ＝ 黑龙江**《2024年黑龙江省生态环境状况公报》森林覆盖率
        （蓄积 22.38 亿 m³，2025-06-05 省生态环境厅发布会）；
      * **辽宁 2024 年统计公报里根本没有「森林覆盖率」这一项**
        （省统计局 2025-03-31 发布，正文只报造林 65.8／抚育 50.1／育苗 16.0 千公顷、
        零星植树 0.6 亿株、采伐蓄积 381.5 万 m³）；
      * 辽宁自己 2020 年的省林草局口径是 **42%**（《辽宁省「十四五」林业草原发展规划》
        辽政办发〔2022〕4号 专栏1：森林面积 612.9 万 ha、蓄积 3.47 亿 m³）。
  ⇒ 抄串的根子：**两省的注记里有一句逐字相同的话**（见下面 `test_the_two_provinces_must_not_share_a_sentence`），
    而那句里的两个数都是黑龙江的 ⇒ **它是被整句搬过去的**。

⭐⭐⭐⭐⭐ **教训（承上一轮）**：**核一个省的证据要去「同一个省」的那几格找**——这一轮连着看
才发现：辽宁/黑龙江的「更宽的尺子」证据在**它们自己那一格**（`forest_cover`）里，
而这一格的注记本身却抄串了 ⇒ ⇒ **证据所在的那一格，本身也要核**。

这一轮落成**六道机器闸门**（把这一轮的手工审计变成机器能抓的东西）：

  1. `test_the_two_provinces_must_not_share_a_sentence`——**两省的注记不得有逐字相同的长句**
     （≥ 25 字）⇒ 抄串当场露出来。
  2. `test_every_number_in_the_note_must_exist_in_its_own_province`——**注记里每个百分数
     必须在本省那几格（普查格 + 第三格）里有出处**（少数官方原文自带的除外，逐个列名）⇒
     **别省的数据不许出现在本省的注记里**。
  3. `test_the_current_ruler_cell_must_say_how_it_relates_to_the_census_cell`——**19 个有值的省，
     这一格必须写清与 2024 普查那一格的关系**（不能只抄原文）。
  4. `test_the_current_ruler_cell_must_not_give_its_own_verdict`——**这一格不自己下判定**；
     凡出现方向词，必须与第三格的标签一致（格三说「不判方向」，格一就不许说「真实增长」）。
  5. `test_the_census_cell_is_identical_for_all_thirty_one_provinces`——**第九次清查那一格
     31 省逐字相同**，且**不含任何方向判定词**（它是第三格的前置事实，不下判定）。
  6. `test_the_two_older_cells_carry_no_verdict_of_their_own`——**这两格都不许出现
     「真实增长 > 0／≤ 0」这种标签**；判定标签只归第三格一处。
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]

#: `forest_cover`（各省现行口径）这一格有值的 19 个省。
WITH_CURRENT = (
    "110000", "120000", "130000", "210000", "220000", "230000", "310000", "330000",
    "340000", "360000", "370000", "410000", "420000", "430000", "460000", "500000",
    "520000", "620000", "650000",
)

#: 这一格注记里出现的、**官方原文自带、不是森林覆盖率**的百分数 ⇒ 不在「必须在本省有出处」
#: 的检查范围里（它们是同一段原文里的别的指标）。逐个列名，理由写在后面。
NOT_COVER_RATES = {
    ("110000", "49.97"): "城市绿化覆盖率（同一段原文里的另一个指标）",
    ("110000", "17.30"): "人均公园绿地面积 17.30 平方米（原文自带，另一个指标）",
    ("120000", "66.4"): "蓝绿空间占比（原文自带，另一个指标）",
    ("130000", "73"): "草原综合植被盖度（原文自带，另一个指标）",
    ("220000", "45.52"): "《吉林统计年鉴2025》表1-2 的 2024 年值（另一个官方来源）",
    ("310000", "18.49"): "「十三五」末同口径值（原文自带）",
    ("360000", "63.35"): "省林业局 2024-09 的另一版表述（另一个官方来源）",
    ("420000", "95.2"): "国控断面水质优良比例（原文自带，另一个指标）",
    ("460000", "56.77"): "林草湿荒普查口径（第三把尺子，官方原文自带）",
    ("520000", "63.3"): "旧口径 63.3%（另一个官方来源，本省自己的旧数）",
    ("620000", "53.03"): "草原综合植被盖度（原文自带，另一个指标）",
    ("620000", "53.51"): "草原综合植被盖度（原文自带，另一个指标）",
}

#: 方向判定词：**只允许出现在第三格**（`forest_cover_2024`）。
VERDICT_WORDS = (
    "真实增长 > 0",
    "真实增长 ≤ 0",
    "真实增长",
    "不判方向",
    "判不了方向",
    "判方向",
    "在长",
)


def _pct_tokens(text: str) -> set[str]:
    """抽出文本里的百分数 token（去掉 % 与全角 ％）。"""
    return {m.group(1) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[%％]", text or "")}


def _has_token(text: str, token: str) -> bool:
    """token 是否作为**完整的数**出现在文本里（避免 26.67 命中 126.67）。"""
    return re.search(r"(?<![\d.])" + re.escape(token) + r"(?![\d.])", text or "") is not None


class OtherCellsTest(unittest.TestCase):
    """另两格的「正文 vs 标签」闸门。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")

    # ── ① 抄串：两省注记不得有逐字相同的长句 ──────────────────────────────
    def test_the_two_provinces_must_not_share_a_sentence(self):
        """🔴 **辽宁那一格抄串了黑龙江的数** ⇒ 抄串的机器特征是「逐字相同的长句」。

        改成这样就能当场抓到：任何两省的 `forest_cover` 注记里出现 **≥ 28 字的逐字相同
        连续片段** ⇒ 报错。（模板句「⚠ 这是 **2025 年**的官方数。原文：「」只有 18 字，
        后头跟着各省自己的原文开头 ⇒ 实测最长撞到 27 字 ⇒ 阈值取 28 不误报。）
        """
        notes = {c: ((self.rows[c].get("forest_cover") or {}).get("note") or "")
                 for c in WITH_CURRENT}
        codes = sorted(notes)
        for i in range(len(codes)):
            for j in range(i + 1, len(codes)):
                a, b = notes[codes[i]], notes[codes[j]]
                for size in range(28, min(len(a), len(b)) + 1):
                    hit = None
                    for start in range(len(a) - size + 1):
                        if a[start:start + size] in b:
                            hit = a[start:start + size]
                            break
                    if hit is None:
                        break
                    self.fail(
                        f"{codes[i]} 与 {codes[j]} 的「各省现行口径」注记里有 {len(hit)} 字"
                        f"逐字相同：{hit!r} ⇒ 抄串（或模板句太长），必须改写成各省自己的话"
                    )

    # ── ② 别省的数据不许出现在本省注记里 ────────────────────────────────
    def test_every_number_in_the_note_must_exist_in_its_own_province(self):
        """⭐⭐⭐⭐⭐ **注记里每个百分数必须在本省那几格里有出处**。

        「出处」＝ 本省的 `forest_cover_census` 注记 ＋ 本省 `forest_cover_2024` 的注记与档案。
        **否则它就是从别省搬来的**（本轮抓到辽宁的 45.26%／47.3%）。
        官方原文自带的别的指标（城市绿化覆盖率、草原盖度……）在 `NOT_COVER_RATES` 里逐个列名。
        """
        for code in WITH_CURRENT:
            note = (self.rows[code].get("forest_cover") or {}).get("note") or ""
            own = "\n".join([
                (self.rows[code].get("forest_cover_census") or {}).get("note") or "",
                (self.rows[code].get("forest_cover_2024") or {}).get("note") or "",
                (self.rows[code].get("forest_cover_2024") or {}).get("archive") or "",
            ])
            for token in sorted(_pct_tokens(note), key=float):
                if (code, token) in NOT_COVER_RATES:
                    continue
                self.assertTrue(
                    _has_token(own, token),
                    f"{code} 的「各省现行口径」注记里的 {token}% 在本省那几格（普查格 + 2024 格）里"
                    f"查不到出处 ⇒ 可能是别省的数据 ⇒ 要么补出处，要么删掉"
                )

    # ── ③ 这一格必须写清与普查那一格的关系 ────────────────────────────────
    def test_the_current_ruler_cell_must_say_how_it_relates_to_the_census_cell(self):
        """⭐⭐⭐⭐ **19 个有值的省，这一格必须写清与 2024 普查那一格的关系**。

        只抄官方原文不够——读者看到这一格，得知道它跟普查那一格是不是一把尺子
        （北京/重庆/新疆三处本轮补上）。
        """
        for code in WITH_CURRENT:
            note = (self.rows[code].get("forest_cover") or {}).get("note") or ""
            self.assertTrue(
                "2024 普查" in note or "普查那一格" in note or "2024 年普查" in note,
                f"{code} 的「各省现行口径」注记里没说清它与 2024 普查那一格的关系"
            )

    # ── ④ 这一格不自己下判定（方向词只归第三格） ─────────────────────────
    def test_the_current_ruler_cell_must_not_give_its_own_verdict(self):
        """⭐⭐⭐⭐⭐ **判定只在第三格做**；这一格若出现方向词，必须与第三格的标签一致。

        本轮抓到贵州（520000）：这一格写「那 6 个点全是口径差，不是真实增长」，
        而第三格的标签是「真实增长 > 0」⇒ 两格并排读打架。修法：把那 6 个点**限定清楚**
        （是 63.3% → 57.33% 之间那 6 个点，不是 57.33% vs 57.17% 那 0.16 个点）。
        ⚠️ **判据不能只禁这个词**——贵州那句「不是真实增长」本身是对的（那 6 个点确实是口径差），
        错的是**没说是哪 6 个点** ⇒ ⇒ 所以判据是：**凡出现「不是真实增长」，必须同时点名
        63.3% 与 57.33% 这两个数**（点名了就不与第三格的标签打架）。
        """
        for code in WITH_CURRENT:
            note = (self.rows[code].get("forest_cover") or {}).get("note") or ""
            third = (self.rows[code].get("forest_cover_2024") or {}).get("note") or ""
            if "真实增长" in note:
                self.assertIn("真实增长 > 0", third,
                              f"{code} 这一格说了「真实增长」，但第三格不是「真实增长 > 0」")
                if "不是真实增长" in note:
                    self.assertTrue(
                        "63.3%" in note and "57.33%" in note,
                        f"{code} 这一格写「不是真实增长」却没点名是哪两个数之差 ⇒ "
                        f"读者会以为它说的是与 2024 普查那一格的差 ⇒ 与第三格的标签打架"
                    )
            if "不判方向" in note:
                self.assertIn("不判方向", third,
                              f"{code} 这一格说了「不判方向」，但第三格的标签不是「不判方向」")

    # ── ⑤ 第九次清查那一格：31 省逐字相同、且不下判定 ────────────────────
    def test_the_census_cell_is_identical_for_all_thirty_one_provinces(self):
        """⭐⭐⭐ **第九次清查那一格 31 省逐字相同**（它是全省共用的前置事实）。

        逐字相同 ⇒ 不会某个省偷偷多出一个判定、或少写一句口径。
        """
        notes = {(self.rows[c].get("forest_cover_census") or {}).get("note") or ""
                 for c in sorted(self.rows)}
        self.assertEqual(len(notes), 1,
                         f"第九次清查那一格的注记不是 31 省逐字相同：{len(notes)} 种")
        only = notes.pop()
        self.assertIn("两轮不是同一把尺子", only)
        for word in VERDICT_WORDS:
            self.assertNotIn(word, only,
                             f"第九次清查那一格里出现了判定词「{word}」⇒ 判定只归第三格一处")

    # ── ⑥ 这两格都不许带判定标签 ────────────────────────────────────────
    def test_the_two_older_cells_carry_no_verdict_of_their_own(self):
        """⭐⭐⭐⭐ **另两格都不许出现「真实增长 > 0／≤ 0」这种标签**。

        标签只归第三格一处 ⇒ 这样「标签在哪儿」永远只有一个答案，
        不会出现「格一说不判方向、格三说真实增长」这种并排打架。
        """
        for code in sorted(self.rows):
            for cell in ("forest_cover", "forest_cover_census"):
                note = (self.rows[code].get(cell) or {}).get("note") or ""
                for word in ("真实增长 > 0", "真实增长 ≤ 0"):
                    self.assertNotIn(
                        word, note,
                        f"{code} 的「{cell}」那一格里出现了判定标签「{word}」"
                        f"⇒ 判定只归第三格一处")


if __name__ == "__main__":
    unittest.main()

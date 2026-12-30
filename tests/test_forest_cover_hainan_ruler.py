"""⭐⭐⭐⭐⭐ **海南 56.77% 那把尺的官方同尺序列**（2026-12-30 那一轮之二十三之四）。

上一轮（之二十三之三）核的是「另两格的正文 vs 标签」，抓出**辽宁那一格抄串了黑龙江的数**；
本轮接着上一轮留下的那件活——**「海南 56.77% 那一把尺只查到了 2023 年一个点 ⇒ 找它的官方同尺序列」**。

⭐ **核出来的东西**：

  * **官方同尺序列是三个点**（省林业局 2024-04-18 官网原文：「经监测，我省森林覆盖率 56.77%，
    森林蓄积量 1.64 亿立方米，与 2022 年同口径相比，森林覆盖率上升了 0.06%，森林蓄积量增加了
    386 万立方米。」）⇒ **2022 56.71%／16014 万 m³ → 2023 56.77%／16400 → 2024 57.08%／16646.45**
    ⇒ 覆盖率 ＋0.37 个点、蓄积 ＋632 万 m³（＋3.95 %）**同向上涨**；
  * ⭐⭐⭐⭐⭐ **56.77% 与 2024 普查那一格（57.08%）是同一把尺**——官方同篇明写 2024 年普查
    「**在现有林草生态综合年度监测基础上，整合了……荒漠化沙化调查、石漠化调查、草原普查等任务**」
    ＋「深化完善『**三调**』一张图」＋建森林草原湿地荒漠化普查数据库＋国家林草局中南调查规划设计院
    全流程技术支撑 ⇒ **2024 普查与年度监测同一族、同一底版**；
  * ⇒ ⇒ **上一轮格一里「56.77% 是第三把尺子、不是 2024 普查那一格」是错的** ⇒ 本轮更正。

⭐⭐⭐⭐⭐ **但方向清楚 ≠ 判得了方向**：**「对齐检验」第三件是「官方同尺序列**且覆盖要判定的区间**」**
——这里序列有了、**起点却是 2022 年，覆盖不到九清年（2018）** ⇒ ⇒ **海南维持「不判方向」**
（判定数不变：20 判 / 11 不判）。

这一轮落成**三道机器闸门**：

  1. `test_the_official_same_ruler_sequence_must_be_written_down`——**海南格一必须写清
     「与 2024 普查那一格是同一把尺」**，**且不许再出现「第三把尺子」「不是 2024 普查那一格」这种错话**
     （上一轮就是错在这）；同时必须写出官方同尺序列的三个点 56.71／56.77／57.08。
  2. `test_the_judgement_cell_must_carry_the_fifth_reason`——**第三格必须写「之二十三之四补第五条」**
     ＋ 三个点 ＋ **「起点 2022 年」「覆盖不到九清年」**（写清「序列有了但区间没覆盖」这件事）。
  3. `test_the_archive_line_must_not_contradict_the_tag`——**档案专属行的判定必须与第三格的标签一致**
     ⇒ 上一轮漏改的那处「标签 vs 正文」打架（海南专属行还留着旧结论「真实增长 > 0」），机器当场抓出来。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]

#: 海南这一族官方同尺序列的三个点（省林业局 2024-04-18 官网原文 + 官方自己给的差值）。
SEQUENCE = ("56.71", "56.77", "57.08")

#: 上一轮写错的那句话（格一里）——**不许回来**。
WRONG_PHRASES = ("第三把尺子", "不是 2024 普查那一格", "也不是 2024 普查那一格")


class HainanRulerTest(unittest.TestCase):
    """海南那一族（林草湿荒普查口径）的官方同尺序列。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")
        cls.hn = cls.rows["460000"]

    # ── ① 格一必须写清「与 2024 普查那一格是同一把尺」 ──────────────────────
    def test_the_official_same_ruler_sequence_must_be_written_down(self):
        """⭐⭐⭐⭐⭐ **上一轮格一写错了 ⇒ 这道闸门不让它回来**。

        上一轮写「省林业局另有林草湿荒普查口径 56.77%……那是**第三把尺子**，不是这一格、
        也不是 2024 普查那一格（57.08%）」⇒ **后半句是错的**：官方同篇明写 2024 年普查
        「在现有林草生态综合年度监测基础上，整合了……荒漠化沙化调查、石漠化调查、草原普查等任务」
        ＋「深化完善『三调』一张图」＋建普查数据库＋中南院全流程技术支撑
        ⇒ **56.77%（2023 监测）与 57.08%（2024 普查）是同一族、同一底版 ⇒ 同一把尺**。
        """
        note = (self.hn.get("forest_cover") or {}).get("note") or ""
        self.assertTrue(note.strip(), "海南的「各省现行口径」那一格没有注记")
        for phrase in WRONG_PHRASES:
            self.assertNotIn(phrase, note,
                             f"海南格一里又出现了上一轮那句错话「{phrase}」")
        self.assertIn("同一把尺", note,
                      "海南格一里没有写清它与 2024 普查那一格是同一把尺")
        # 官方同尺序列的三个点都要在
        for point in SEQUENCE:
            self.assertIn(point, note,
                          f"海南格一里没有官方同尺序列的那个点 {point}")
        # 出处要能查
        self.assertIn("省林业局", note, "海南格一里没有写出官方出处的单位")

    # ── ② 第三格必须写清「序列有了但区间没覆盖」 ───────────────────────────
    def test_the_judgement_cell_must_carry_the_fifth_reason(self):
        """⭐⭐⭐⭐⭐ **「找到方向」与「判得了方向」是两件事**。

        三调族官方同尺序列 2022→2024 覆盖率与蓄积同向上涨 ⇒ **那一段的方向是「真实增长 > 0」**；
        **但起点 2022 年 ⇒ 覆盖不到九清年（2018）⇒ 判不了九清→普查那一段** ⇒ **维持「不判方向」**。
        ⇒ 这三件（序列、起点、区间没覆盖）都得在注记里看得见。
        """
        note = (self.hn.get("forest_cover_2024") or {}).get("note") or ""
        self.assertIn("之二十三之四补第五条", note,
                      "海南第三格没有写这一轮补的第五条")
        for point in SEQUENCE:
            self.assertIn(point, note,
                          f"海南第三格里没有官方同尺序列的那个点 {point}")
        self.assertIn("起点 2022 年", note,
                      "海南第三格里没有写清官方序列的起点是 2022 年")
        self.assertIn("覆盖不到九清年", note,
                      "海南第三格里没有写清这一段覆盖不到九清年")
        # 判定标签不变
        self.assertIn("不判方向", note, "海南第三格的判定标签不见了")
        self.assertNotIn("真实增长 > 0", note,
                         "海南第三格又写回「真实增长 > 0」了——那一段覆盖不到九清年")

    # ── ③ 档案专属行的判定必须与第三格的标签一致 ───────────────────────────
    def test_the_archive_line_must_not_contradict_the_tag(self):
        """⭐⭐⭐⭐⭐ **标签与正文打架要变成机器闸门**。

        上一轮把海南的标签从「真实增长 > 0」改成「不判方向」时，**档案专属行里那句旧结论
        「⇒ 真实增长 > 0（高 4.95）」没有跟着改** ⇒ 同一个省的档案里，标签与正文打架。
        ⇒ 这道闸门查**专属行里出现判定标签时，必须与该省第三格的标签一致**。

        ⚠ **本轮只查海南**（不扩广度）：**内蒙古、山东、广东、广西、青海**五省的专属行
        同样留着旧标签（见档案㉔段⑤）⇒ **下一轮改掉后再把范围扩到 31 省**。
        """
        for code in ("460000",):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            archive = rec.get("archive") or ""
            tag = "不判方向" if "不判方向" in note else (
                "真实增长 > 0" if "真实增长 > 0" in note else None)
            self.assertIsNotNone(tag, f"{code} 的第三格没有判定标签")
            marker = f"· {code}："
            i = archive.find(marker)
            self.assertGreater(i, 0, f"{code} 的档案里找不到它的专属行")
            j = archive.find("\n", i)
            line = archive[i:j] if j > 0 else archive[i:]
            # 专属行里出现的方向判定标签（正面或反面都算）
            found = [w for w in ("真实增长 > 0", "真实增长 ≤ 0") if w in line]
            if found:
                self.assertEqual(
                    found, [tag],
                    f"{code} 的档案专属行里的判定 {found} 与第三格的标签「{tag}」打架"
                    f" ⇒ 上一轮改标签时漏改了这一行",
                )


if __name__ == "__main__":
    unittest.main()

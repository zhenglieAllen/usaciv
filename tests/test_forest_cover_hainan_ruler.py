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

    # ── ③ 档案专属行「给出的结论」必须与第三格的标签一致 ───────────────────
    @staticmethod
    def _verdict_of(note: str) -> str | None:
        """这一格的**判定标签**＝**最后一个**判定表述（结论那句）。

        ⚠ **不能取第一个**：广东那一格的注记里「不判方向」出现**两次**——前面是
        「**⚠ 改判「不判方向」**」（说改判这件事），**最后一句才是结论**
        ⇒ 取第一个会把「标签被改错」那种情形**漏检**掉（标签改成「真实增长 > 0」时，
        前面那句「改判「不判方向」」还在 ⇒ 取第一个仍判成「不判方向」⇒ 闸门不报）。
        """
        tag = None
        for w in ("真实增长 > 0", "真实增长 ≤ 0", "不判方向"):
            i = note.rfind(w)
            if i >= 0 and (tag is None or i > tag[0]):
                tag = (i, w)
        return tag[1] if tag else None

    def test_the_archive_line_must_not_contradict_the_tag(self):
        """⭐⭐⭐⭐⭐ **标签与正文打架要变成机器闸门**。

        上一轮把海南的标签从「真实增长 > 0」改成「不判方向」时，**档案专属行里那句旧结论
        「⇒ 真实增长 > 0（高 4.95）」没有跟着改** ⇒ 同一个省的档案里，标签与正文打架。

        ⭐⭐⭐⭐⭐ **判据为什么只查「结论」而不是整行**：**档案里允许引述被推翻的旧推论**——
        **山东**那一行就明确写着「上一版的『14.16 → 19.14 ＝ +4.98 ⇒ 真实增长 > 0』**作废**」
        ＋「若认可同尺就是 −0.46 个点 ⇒ 真实增长 ≤ 0」（**条件句**，后面跟的是「不判方向」）⇒
        **那些是更正记录、必须留着** ⇒ ⇒ **只有「这一行给出的结论」（行末那一句）才必须与标签一致**。

        ⚠ **上一轮本闸门只查海南**（内蒙古、山东、广东、广西、青海五省同样留着旧标签），
        **本轮已把那五省改掉，并把范围扩到 31 省**。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            archive = rec.get("archive") or ""
            tag = self._verdict_of(note)
            if tag is None:
                continue          # 没有标签的省先不管（那是另一轮的事）
            marker = f"· {code}："
            i = archive.find(marker)
            self.assertGreater(i, 0, f"{code} 的档案里找不到它的专属行")
            j = archive.find("\n", i)
            line = archive[i:j] if j > 0 else archive[i:]
            # 这一行「给出的结论」＝ **行末那 200 字**（结论必在行末；行中间的那些是
            # 引述的、已作废的旧推论——山东那一行就明确写着「上一版的『… ⇒ 真实增长 > 0』作废」，
            # 那些是更正记录、必须留着 ⇒ 所以只查行末，不查整行）
            verdict = line[-200:]
            # 结论里出现的三种说法都要看：**方向标签**（真实增长 > 0／≤ 0）与
            # **「不判方向」**（含「维持」「仍」两种写法）——**两个方向都得查**，
            # 否则「标签被改错」那一种情形会漏检（专属行写「不判方向」、标签被改成
            # 「真实增长 > 0」时，专属行里根本没有「真实增长 > 0」这个字样）
            found = [w for w in ("真实增长 > 0", "真实增长 ≤ 0") if w in verdict]
            says_no_judge = any(w in verdict for w in ("不判方向", "维持不判方向", "仍不判方向"))
            if found:
                self.assertEqual(
                    found, [tag],
                    f"{code} 的档案专属行末尾的结论里的判定 {found} 与第三格的标签「{tag}」打架"
                    f" ⇒ 改标签时漏改了这一行",
                )
            elif says_no_judge:
                self.assertEqual(
                    tag, "不判方向",
                    f"{code} 的档案专属行末尾写的是「不判方向」，但第三格的标签是「{tag}」"
                    f" ⇒ 两处打架（改标签时漏改了这一行，或标签本身被改错了）",
                )

    # ── ④ 标签是「不判方向」的省，专属行必须把这个结论写出来 ───────────────
    def test_the_archive_line_must_say_the_cannot_be_judged_verdict(self):
        """⭐⭐⭐⭐⭐ **「不判方向」这个结论，专属行里也得写出来**。

        上一轮改标签时，内蒙古、广东、广西、青海四省的专属行只留了一句
        「⇒ 真实增长 ≤ 0（与这一格分毫不差）」——**既与标签打架，也没说清为什么**；
        山东那一行则收在「⚠ 矛盾格：…」上，**行尾没有一句结论**。
        ⇒ ⇒ **凡标签是「不判方向」的省，专属行里必须出现这个结论**
        （「不判方向」／「维持不判方向」／「仍不判方向」都算）。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            if "不判方向" not in note:
                continue
            archive = rec.get("archive") or ""
            marker = f"· {code}："
            i = archive.find(marker)
            self.assertGreater(i, 0, f"{code} 的档案里找不到它的专属行")
            j = archive.find("\n", i)
            line = archive[i:j] if j > 0 else archive[i:]
            self.assertTrue(
                any(w in line for w in ("不判方向", "维持不判方向", "仍不判方向")),
                f"{code} 的第三格标签是「不判方向」，但档案专属行里没有写出这个结论"
                f" ⇒ 读者读到这一行会以为这一省判了方向",
            )


if __name__ == "__main__":
    unittest.main()

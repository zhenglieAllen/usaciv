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

import re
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

    @staticmethod
    def _own_line(code: str, archive: str) -> str:
        """这一省在档案里的**专属行**（从「· {code}：」到第一个换行）。"""
        i = archive.find(f"· {code}：")
        if i < 0:
            return ""
        j = archive.find("\n", i)
        return archive[i:j] if j > 0 else archive[i:]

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

    # ── ③ 档案专属行的显式标记必须与第三格的标签一致 ───────────────────────
    @staticmethod
    def _verdict_of(note: str) -> str | None:
        """这一格的**判定**＝**最后一个**判定表述，归成三类。

        ⭐⭐⭐⭐⭐ **为什么不能靠「找几个标签字样」**：注记里的判定表述**远不止三种**——
        「真实增长 > 0」（多数省）、「真实增长 ≤ 0」、「**真实增长 +0.23**」（西藏型，带具体数）、
        「**真实增长由官方同尺序列直接见证**」（重庆型，**没有那个符号**）、裸的「**真实增长**」（陕西型）
        ⇒ ⇒ **只有「不判方向」与「真实增长」两个前缀是稳定的** ⇒ ⇒ **标签＝最后一个判定表述**，
        按「≤ 0」与否归成三类。

        ⚠ **不能取第一个**：广东那一格的注记里「不判方向」出现**两次**——前面是
        「**⚠ 改判「不判方向」**」（说改判这件事），**最后一句才是结论**
        ⇒ 取第一个会把「标签被改错」那种情形**漏检**掉。
        """
        if not note:
            return None
        pos = []
        for w in ("不判方向", "真实增长"):
            for m in re.finditer(re.escape(w), note):
                pos.append((m.start(), w))
        if not pos:
            return None
        i, w = max(pos)
        seg = note[i:i + 40]
        if w == "不判方向":
            return "不判方向"
        if "≤ 0" in seg or "≤0" in seg:
            return "真实增长 ≤ 0"
        return "真实增长 > 0"

    def test_the_archive_line_must_not_contradict_the_tag(self):
        """⭐⭐⭐⭐⭐ **标签与正文打架要变成机器闸门** —— **判据 v2：从「猜」改成「查标记」**。

        **上一轮的判据是「行末那 200 字」** ⇒ 本轮量过之后发现它**站不住**：
        ①**结论的位置不固定**——天津/山西/上海/安徽/山东/湖北/四川的结论在**行中间**
        （离行末 85～471 字，后面是支撑说明）；②**七个省的专属行压根没有结论**
        （110000/330000/350000/500000/520000/540000/610000）——它们的行里**没有**
        「真实增长 > 0／≤ 0」的字样 ⇒ **旧判据对它们根本没在检查**。

        ⇒ ⇒ **判据 v2：每一省的专属行末尾写一个显式标记「【判定：X】」**
        ⇒ **位置无关、措辞无关、不会被引述误伤**（引述里不会有「【判定：」这种标记）⇒ ⇒
        这道闸门查的是：**标记有且仅有一个，且它的值 ＝ 第三格的判定**。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            archive = rec.get("archive") or ""
            tag = self._verdict_of(note)
            self.assertIsNotNone(tag, f"{code} 的第三格取不出判定（判定表述的写法变了？）")
            line = self._own_line(code, archive)
            marks = re.findall(r"【判定：([^】]+)】", line)
            self.assertEqual(
                len(marks), 1,
                f"{code} 的档案专属行里「【判定：…】」标记有 {len(marks)} 个（应为 1）"
                f" ⇒ 重复插入或漏写 ⇒ {marks}",
            )
            self.assertEqual(
                marks[0], tag,
                f"{code} 的档案专属行的标记「【判定：{marks[0]}】」与第三格的判定「{tag}」打架"
                f" ⇒ 改标签时漏改了这一行",
            )

    # ── ④ 标记之后不得再有任何判定表述 ─────────────────────────────────────
    def test_the_verdict_mark_must_be_the_last_word(self):
        """⭐⭐⭐⭐⭐ **标记是这一行的最终结论 ⇒ 它后面不许再有判定表述**。

        ⚠ 本轮就抓到过一处：**天津**那一行的结论被**重复插入了两次**
        （「⇒ ⇒ 维持不判方向（…）」连着出现两遍 ⇒ 读者读到最后一句时，
        看到的是同一个结论的两份拷贝）⇒ ⇒ **标记之后不得再有「真实增长」或「不判方向」**
        ⇒ 重复、改口、事后补话，都会被抓到。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            line = self._own_line(code, archive)
            m = re.search(r"【判定：[^】]+】", line)
            self.assertIsNotNone(m, f"{code} 的档案专属行末尾没有「【判定：…】」标记")
            tail = line[m.end():]
            for w in ("真实增长", "不判方向"):
                self.assertNotIn(
                    w, tail,
                    f"{code} 的档案专属行里，「【判定：…】」标记之后又出现了「{w}」"
                    f" ⇒ 标记必须是这一行的最终结论（重复插入／事后改口都会被抓出来）",
                )

    # ── 判据 v3 的共用件：把「这一行自己给出的结论」和「引述／条件」分开 ─────
    #: **引述／条件引导词**——判定表述前面出现这些，说明那一句**不是这一行给出的结论**
    #: （是引述作废的旧推论、或带条件的假设）⇒ 不参与一致性检查。
    QUOTE_MARKERS = ("作废", "上一版", "前一版", "改判", "更正", "若", "如果", "假如", "假设")

    #: **引述窗口**：只看判定表述**紧邻之前**这么多字（不是行尾、不是整行）⇒
    #: 判据锚定在「判定表述自己身上」，与它在行里的位置无关。
    QUOTE_WINDOW = 30

    #: ⭐⭐⭐⭐⭐ **否定前缀**（之二十三之十一新增）——「**不是**真实增长」「**不是**判方向」
    #: 这类写法里，判定词前面紧挨着否定词 ⇒ 那一句**恰恰是在说不判这个方向**
    #: ⇒ 它**不是这一行给出的结论**（恰恰相反）⇒ 不参与一致性检查。
    #: ⚠ **不修这一条的后果**：之二十三之十一改判十省后，江西/四川/陕西的注记与专属行
    #: 都写着「那 +2.29 个点是口径差，**不是真实增长**」⇒ 闸门把里面的「真实增长」
    #: 当成了这一行自己的结论 ⇒ **报告说「结论是『真实增长 > 0』」** ⇒ 假阳性。
    NEGATION_MARKERS = ("不是", "并非", "算不上", "谈不上", "称不上")

    #: **否定词的紧邻窗口**：否定前缀必须在判定词**紧邻之前**（中间只隔标点与空格）。
    NEGATION_WINDOW = 4

    @staticmethod
    def _verdict_of_segment(seg: str, word: str) -> str:
        """把一段判定表述归成三类（与 `_verdict_of` 同一套规则）。"""
        if word == "不判方向":
            return "不判方向"
        if "≤ 0" in seg or "≤0" in seg:
            return "真实增长 ≤ 0"
        return "真实增长 > 0"

    @staticmethod
    def _inside_quotes(body: str, pos: int) -> bool:
        """判定表述是不是落在中文引号里（＝被引述的，不是这一行自己的结论）。

        ⚠ **必须配对扫描、不能只看「最近的引号」**：天津那一行的引号是成对的
        （19 开 19 闭），但 1575↔1594 已经配成一对 ⇒ 1569 处**不在**引号里；
        若用「往前找最近的「、往后找最近的」」⇒ 会把 1594 之后、1913 之前那一整段
        误判成「在引号里」⇒ 天津的两处真结论就被白白豁免掉。
        ⇒ ⇒ **逐字扫一遍、维护引号深度** ⇒ 只按「这个位置有没有开着引号」判断。
        """
        depth = 0
        for i, ch in enumerate(body):
            if ch == "「":
                depth += 1
            elif ch == "」":
                depth = max(0, depth - 1)
            if i == pos:
                return depth > 0
        return False

    @classmethod
    def _conclusion_phrases(cls, line: str) -> list[tuple[int, str, str]]:
        """这一行里**这一行自己给出的**判定表述（引述／条件除外）。

        ⭐⭐⭐⭐⭐ **为什么豁免引述与条件**：档案里**允许引述作废的旧推论**——
        山东那一行写着「上一版的『… ⇒ 真实增长 > 0』**作废**」和「**若**认可同尺就是
        … ⇒ 真实增长 ≤ 0」⇒ 这两处**故意与标签相反** ⇒ ⇒ 豁免必须精确，
        免得把「引述旧推论」当成「这一行打架」。
        """
        body = re.sub(r"\*\*【判定：[^*]*】\*\*", "", line)
        taken: list[tuple[int, int]] = []
        hits: list[tuple[int, str]] = []
        for w in ("不判方向", "真实增长"):
            for m in re.finditer(re.escape(w), body):
                if any(m.start() < e and m.start() >= s for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                hits.append((m.start(), w))
        out: list[tuple[int, str, str]] = []
        for pos, w in sorted(hits):
            if cls._inside_quotes(body, pos):
                continue  # 引述
            pre = body[max(0, pos - cls.QUOTE_WINDOW):pos]
            if any(q in pre for q in cls.QUOTE_MARKERS):
                continue  # 引述作废的旧推论／带条件的假设
            # ⭐⭐⭐⭐⭐ 之二十三之十一：否定前缀豁免 ——「不是真实增长」不是结论
            near = body[max(0, pos - cls.NEGATION_WINDOW):pos]
            if any(q in near for q in cls.NEGATION_MARKERS):
                continue  # 这一句恰恰是在「不判这个方向」
            out.append((pos, w, cls._verdict_of_segment(body[pos:pos + 40], w)))
        return out

    # ── ⑥ 行内的结论句必须与行末标记一致（引述／条件除外） ──────────────────
    def test_every_conclusion_phrase_must_agree_with_the_mark(self):
        """⭐⭐⭐⭐⭐ **判据 v3：光有标记还不够 ⇒ 行里的结论句也得跟它一致**。

        判据 v2（只查标记）有个**盲区**：有人改了**标记之前**的结论句、却没改标记
        ⇒ 闸门不报 ⇒ 而那**正是**上一轮要抓的「正文 vs 标签打架」。

        ⇒ ⇒ **v3 ＝ 标记定位 ＋ 全行结论句一致性**：行里每一个**这一行自己给出的**
        判定表述都必须与标记同值；只有**引述**（落在引号里、或前面带「作废／上一版／
        改判／更正／若…」）才豁免。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            line = self._own_line(code, archive)
            m = re.search(r"【判定：([^】]+)】", line)
            self.assertIsNotNone(m, f"{code} 的档案专属行末尾没有「【判定：…】」标记")
            mark = m.group(1)
            for pos, _w, verdict in self._conclusion_phrases(line):
                self.assertEqual(
                    verdict, mark,
                    f"{code} 的档案专属行 @{pos} 处给出的结论是「{verdict}」，"
                    f"与行末标记「【判定：{mark}】」打架 ⇒ 这一行的结论与标签不是一回事",
                )

    # ── ⑦ 每一省的专属行都必须给出结论句（封住「压根没有结论」那个坑） ──────
    def test_every_province_line_must_carry_a_conclusion_phrase(self):
        """⭐⭐⭐⭐⭐ **上一轮查出来的坑：七个省的专属行压根没有结论**。

        110000/330000/350000/500000/520000/540000/610000 的行里**没有**任何判定表述
        ⇒ 旧判据（查行末 200 字）对它们**根本没在检查**。
        ⇒ ⇒ 这道闸门保证：**每一省都至少有一个受检的结论句** ⇒ 以后谁把结论删了
        （只留标记）也会被抓出来。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            line = self._own_line(code, archive)
            phrases = self._conclusion_phrases(line)
            self.assertTrue(
                phrases,
                f"{code} 的档案专属行里没有受检的结论句（判定表述都落在引述里、或压根没写）"
                f" ⇒ 这一行没有自己的结论 ⇒ 读者读到最后也不知道这一省判了什么",
            )

    # ── ⑧ 专属行里不得有「相邻」的重复片段（同一段被插入两遍） ──────────────
    #: **相邻重复的最小片段长度**——同一段被「插入两遍」时，两遍是**紧挨着**的
    #: ⇒ 判据＝**相邻两段长度 ≥ 20 字的片段逐字相同**。
    #: ⚠ **阈值为什么是 20**：本轮量过 31 个省的专属行 ⇒ **12 字以上就没有相邻重复**
    #: ⇒ 取 20 是留足余量、不误报。
    DUP_MIN = 20

    @staticmethod
    def _adjacent_repeat(line: str, n: int) -> str | None:
        """相邻重复的片段（两段紧挨着、逐字相同）；没有就返回 `None`。

        ⭐⭐⭐⭐⭐ **这里踩过一个坑（第一版闸门就是这么写错的）**：第一版是
        「找两个**长度恰好 = n** 的窗口相距 n」⇒ ⇒ **漏检**——插入的两段长度是
        **句长**（上海那句 39 字）⇒ 周期是 39 ≠ 20 ⇒ 找不到 ⇒ **闸门看着在、
        实际抓不到**（第一轮反向验证就是在这儿报「0 FAIL」的）。

        ⇒ ⇒ **正解：找任意长度 ≥ n 的平方串**——对每个起点 i，先用 `str.find`
        找出「前 n 字」在后面**第二次**出现的位置 j ⇒ 候选周期 p ＝ j − i ⇒
        再验 `line[i:i+p] == line[j:j+p]`（那两段是不是逐字相同）⇒ 通过即是命中。
        """
        for i in range(len(line) - 2 * n + 1):
            head = line[i:i + n]
            j = line.find(head, i + 1)
            while j >= 0:
                p = j - i
                if line[i:i + p] == line[j:j + p]:
                    return line[i:i + p]
                j = line.find(head, j + 1)
        return None

    def test_no_province_line_may_repeat_the_same_passage_twice(self):
        """⭐⭐⭐⭐⭐ **上一轮那个缺陷，四道闸门全都抓不到** —— 这一道就是补它的。

        **上一轮（之二十三之五）在天津那一行上抓到过一个真缺陷**：结论被
        **重复插入了两次**（「⇒ ⇒ 维持不判方向（…）」连着两遍 ⇒ 读者读到最后一句
        看到的是同一结论的两份拷贝）。

        ⚠ **加了这个标记之后，它反而抓不到了**：那两遍若都落在**标记之前** ⇒
        ③（标记与标签一致）、④（标记之后没有判定表述）、⑥（结论句与标记一致）、
        ⑦（每省有结论句）**四道全都放行** ⇒ ⇒ **这一道补的就是这个盲区**。

        ⚠ **这道只抓「相邻」的重复**：判据是**紧挨着的两段**逐字相同 ⇒ 非相邻的
        重复抓不到——**而那不是漏洞**：天津那一行现在有两处「维持不判方向」，
        **相距 730 字**（中间是「这一格的分母不是国土面积」那一整段论证）⇒
        **那是两段独立论证各自的结论、不是重复插入** ⇒ ⇒ **抓「间隔重复」会误伤它**。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            line = self._own_line(code, archive)
            dup = self._adjacent_repeat(line, self.DUP_MIN)
            self.assertIsNone(
                dup,
                f"{code} 的档案专属行里有相邻重复的片段（≥{self.DUP_MIN} 字）："
                f"「{dup}」⇒ 同一段被插入了两遍 ⇒ 读者读到最后一句看到的是两份拷贝",
            )

    # ── ⑨ 档案里的量化陈述必须与实测一致（把抄错的数钉死） ──────────────────
    def test_the_quantified_claims_in_the_archive_must_match_the_measurement(self):
        """⭐⭐⭐⭐⭐ **本轮栽了两次「拍脑袋的数」** —— 这一道把它们钉死。

        **上一轮（之二十三之六）**把「结论离行末多少字」写成「离行末 **85～471 字**」
        ⇒ ⇒ **那不是量出来的，是抄错的**：实测（当时那一版档案）是 **7～471 字**
        （海南的结论离行末只有 **7 字**），而且落在「行末 200 字」窗口外的是**四省**
        （安徽 223／山西 224／上海 225／湖北 471），**不是**档案里写的那七省。
        **本轮**又写了「上海那句 **39 字**」⇒ ⇒ 实测是 **40 字**。

        ⇒ ⇒ **教训：量出来的数要当场写进档案，别凭记忆抄** ⇒ ⇒
        **这一道闸门把错话钉死、把对的话钉住**：档案里必须写着实测值，
        且**不许再出现**那两个抄错的字样。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            self.assertIn(
                "7～471 字", archive,
                f"{code} 的档案里没有写实测的「7～471 字」⇒ 量化陈述与实测对不上",
            )
            self.assertNotIn(
                "85～471", archive,
                f"{code} 的档案里又出现了抄错的「85～471」——那是上一轮凭记忆抄的数",
            )
            self.assertIn(
                "上海那句 **40 字**", archive,
                f"{code} 的档案里没有写实测的「上海那句 40 字」",
            )
            self.assertNotIn(
                "上海那句 **39 字**", archive,
                f"{code} 的档案里又出现了抄错的「上海那句 39 字」",
            )
        # ⚠ 这里**曾经**还想加一条「直接量上海那一行的结论句长度」⇒ ⇒ **太脆**：
        # 换个写法（哪怕只是插进一个「）就误报 ⇒ ⇒ 改成下面那道**不依赖档案文本**的
        # 逻辑自证（闸门⑪）：它守的是「闸门⑧ 不能被改回固定窗口」这条**实现性质**。

    # ── ⑩ 档案里的引号必须配平（引述豁免能工作的前提） ──────────────────────
    @staticmethod
    def _quote_depth(s: str) -> tuple[bool, int]:
        """逐字扫引号深度 ⇒ (有没有出现负深度, 扫完的最终深度)。"""
        depth = 0
        neg = False
        for ch in s:
            if ch == "「":
                depth += 1
            elif ch == "」":
                depth -= 1
                if depth < 0:
                    neg = True
        return neg, depth

    def test_the_quotes_in_the_archive_must_be_balanced(self):
        """⭐⭐⭐⭐⭐ **闸门⑥的引述豁免依赖「引号成对」** —— 这一道是它的前提。

        豁免判据是「**落在引号里**的判定表述」⇒ ⇒ **靠引号深度扫出来的** ⇒ ⇒
        若某处引号不成对（多一个「 或多一个」）⇒ 深度会**整段偏移**
        （那一段之后的判定表述**全被当成引述**）⇒ ⇒ **真结论被白白豁免** ⇒ ⇒
        闸门⑥就**看不见**它们了 ⇒ ⇒ **引号配平是闸门⑥能工作的前提**。

        ⚠ **本轮就抓到一处**：31 个省**共享段**里有一个**没闭合的「**
        （更早那一轮写的模板句「⚠ 这是 **2025 年**的官方数。原文：「」本身 18 字」
        —— 外层的「 和内层的「 都写了、却只闭了一个）⇒ 已修 ⇒ ⇒ **这一道就是防它的**。

        ⚠ **判据不是「个数相等」**：个数相等也可能错位（先出现闭引号）⇒ ⇒ **要查两件**：
        ①**任何时刻深度不得为负**（不能先出现闭引号）；
        ②**扫到最后深度必须回到 0**（不能有没闭合的引号）。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            archive = rec.get("archive") or ""
            neg, depth = self._quote_depth(archive)
            self.assertFalse(
                neg,
                f"{code} 的档案里有**先出现**的闭引号 ⇒ 引号错位 ⇒ "
                f"引述豁免会整段偏移 ⇒ 闸门⑥看不见真结论",
            )
            self.assertEqual(
                depth, 0,
                f"{code} 的档案里有 {depth} 个没闭合的开引号 ⇒ "
                f"引述豁免会整段偏移 ⇒ 闸门⑥看不见真结论",
            )

    # ── ⑪ 闸门⑧ 的判据不能被改回「固定 20 字窗口」（逻辑自证） ──────────────
    def test_the_adjacent_repeat_detector_must_not_be_a_fixed_window(self):
        """⭐⭐⭐⭐⭐ **守住「判据的粒度必须与缺陷的粒度对齐」这条实现性质**。

        闸门⑧ 若写成「找两个长度**恰好 = 20** 的窗口相距 20」⇒ ⇒ **漏检**——
        插入的两段长度是**句长**（40 字）⇒ 真正的重复**相距 40**、而那两段的
        前 20 字与后 20 字**并不相同** ⇒ 固定窗口的算法找不到。

        ⇒ ⇒ 这一条**在内存里**把两种算法都跑一遍：同一份「被插入两遍的文本」
        ⇒ **固定窗口的算法找不到、平方串的算法找得到** ⇒ ⇒
        **闸门⑧ 一旦被改回固定窗口，当场报错**（而且**不依赖档案文本**，
        改档案不会误报它——这正是闸门⑨ 那条「量上海那句长度」栽的跟头）。
        """
        piece = "⇒ **真实增长 > 0**（⚠ **2026-12-27 那一轮之十一更正**"
        doubled = piece + piece
        # ① 「固定 20 字窗口、相距 20」的算法 ⇒ 必须**找不到**
        fixed = None
        for i in range(len(doubled) - 40 + 1):
            if doubled[i:i + 20] == doubled[i + 20:i + 40]:
                fixed = doubled[i:i + 20]
                break
        self.assertIsNone(
            fixed,
            "「固定 20 字窗口」的算法居然抓到了 ⇒ 那被插入的两段就不是句长 ⇒ "
            "这条自证的前提变了 ⇒ 重新想",
        )
        # ② 闸门⑧ 的平方串算法 ⇒ 必须**找得到**
        self.assertIsNotNone(
            self._adjacent_repeat(doubled, 20),
            "闸门⑧的平方串算法抓不到「同一段被插入两遍」⇒ 闸门⑧坏了",
        )

    # ── ⑫ 第三格注记内部：它自己的结论必须与它自己的标签一致 ───────────────
    def test_the_judgement_cell_must_carry_its_own_conclusion(self):
        """⭐⭐⭐⭐⭐ **第三格注记内部也要守「正文 vs 标签」** —— 之前只有档案专属行有闸门。

        现有那套闸门只管**档案专属行**；**第三格 `note` 自己内部**的正文结论
        与它自己的标签 ⇒ 还是**靠人读** ⇒ ⇒ 本轮把它也变成机器闸门。

        ⭐⭐⭐⭐⭐ **本轮抓到的问题：标签不能只由引述决定。**
        **海南/宁夏/新疆**三省的第三格里，「不判方向」**只出现在引述里**
        （「⚠ 改判「不判方向」」）⇒ ⇒ 标签是从**引述**中提取的 ⇒ ⇒
        **改那个引述就改了标签** ⇒ ⇒ 「正文 vs 标签」这条关系**没有被守住**。
        ⇒ ⇒ 已把那三省的结论改写成**自己的话**（「判不了方向」→「**不判方向**」）。

        ⇒ ⇒ 判据两件：①**第三格必须有一句自己的结论**（至少一个**不受豁免**的判定表述）；
        ②**所有受检的判定表述都要与标签一致**（⇒ 标签不许只由引述决定）。
        ⇒ ⇒ 豁免规则与闸门⑥**同一套**（引号里的 ＋ 前 30 字带引述／条件词的）
        ⇒ **一份规则、两处用**（专属行与第三格）。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            tag = self._verdict_of(note)
            self.assertIsNotNone(tag, f"{code} 的第三格取不出判定")
            phrases = self._conclusion_phrases(note)
            self.assertTrue(
                phrases,
                f"{code} 的第三格里没有受检的结论句（判定表述都落在引述里、或压根没写）"
                f" ⇒ 它的标签是从**引述**里提取的 ⇒ 改那个引述就改了标签",
            )
            for pos, _w, verdict in phrases:
                self.assertEqual(
                    verdict, tag,
                    f"{code} 的第三格 @{pos} 处给出的结论是「{verdict}」，"
                    f"与这一格自己的标签「{tag}」打架",
                )

    # ── ⑤ 第三格的判定必须能被识别（防止写出第四种写法而闸门看不见） ────────
    def test_every_province_verdict_is_machine_readable(self):
        """⭐⭐⭐⭐⭐ **判定表述的写法只有三种，闸门才认得**。

        西藏写的是「**真实增长 +0.23**」、重庆写的是「**真实增长由官方同尺序列直接见证**」、
        陕西是**裸的「真实增长」** ⇒ ⇒ **只认「不判方向」与「真实增长」两个前缀**。
        ⇒ 这道闸门保证：**31 个省的第三格，闸门都看得见它们的判定**（不会因为换了一种写法
        就让那一省从检查里悄悄消失）。
        """
        for code in sorted(self.rows):
            rec = self.rows[code].get("forest_cover_2024")
            if not isinstance(rec, dict):
                continue
            note = rec.get("note") or ""
            self.assertIsNotNone(
                self._verdict_of(note),
                f"{code} 的第三格注记里没有机器读得出的判定表述 ⇒ 闸门看不见这一省",
            )


if __name__ == "__main__":
    unittest.main()

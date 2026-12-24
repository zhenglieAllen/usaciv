"""注记的两栏：界面注记（`note`）与档案全文（`archive`）。

**2026-12-24 那一轮之八**。起因：浙江「旅游收入（国内口径）」那一格的注记长到
**56,215 字**，而它是**直接塞进 DOM 的 `title` 属性**的——读者点开一个格子，
看到的是五万六千字的悬停提示。那一格加上一格全口径（12,551 字），
**两格占全站注记总量（324,233 字）的 26%**，而其余 27 省的同族注记都在
495–1,376 字之间。

**这一族分两栏**：界面注记（读者在悬停提示里读的那一段）与档案全文（这一格
几轮攒下来的完整查证链，折叠在面板的「展开完整查证链」里）。规矩写在
`docs/DATA_CONTRACTS.md` 的「注记的两栏」一节。

**这个文件守九件事**：

  1. ⭐⭐⭐⭐⭐ **界面注记 ≤ 800 字**——它是悬停提示，不是档案柜；
  2. ⭐⭐⭐⭐⭐ **分层的记录必须有档案全文，且档案 ≥ 界面注记**——不许把内容
     悄悄丢掉；
  3. ⭐⭐⭐⭐⭐ **分层前后逐字引文一模一样**（`verify._quote_of`）——引文被截短
     或被挪到别处，`verify` 就会去来源页面上核一个不存在的句子；
  4. ⭐⭐⭐⭐⭐ **分层前后算式一模一样**（`verify._expression`）——人工加总那
     几格的算式丢了，`verify` 会**静默地**不再校验「两个操作数加起来等于
     这一格」；
  5. ⭐⭐⭐⭐⭐ **界面注记里「原文：」有且仅有 1 个、在末尾**，其后是完整的
     逐字引文；
  6. ⭐⭐⭐⭐⭐ **「人工」的出现在否分层前后不变**——`provenance.method_of` 判
     「人工核对」读的就是界面注记，少了它账本的五档计数就悄悄漂移；
  7. ⭐⭐⭐⭐⭐ **前端不许把档案全文塞进 `title`**——那是这一轮要治的病；
  8. ⭐⭐⭐⭐⭐ **本轮的对表结论与那几个数必须在浙江档案里**（口径锁死＋
     全国尺子止于 2019）——本轮的核心产出；
  9. ⭐⭐⭐⭐⭐ **上一轮那句陈断必须已经不存在**（「年鉴第十七章只有全国口径…
     没有分地区旅游收入表」）——它被本轮核目录的结果推翻了。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core import verify
from pipeline.core.paths import CONFIG, WEB_DATA

ROOT = Path(__file__).resolve().parents[1]

#: 界面注记的字数上限。依据：其余各省同族注记在 495–1,376 字之间，
#: 800 不会误伤正常的那些。
NOTE_LIMIT = 800

#: 本轮拆分的那 12 格（`kind`, 代码, 指标）。
SPLIT = [
    ("provinces", "330000", "tourism_revenue"),
    ("provinces", "330000", "tourism_revenue_domestic"),
    ("provinces", "420000", "tourism_revenue"),
    ("provinces", "440000", "tourism_revenue"),
    ("provinces", "440000", "tourism_revenue_domestic"),
    ("provinces", "500000", "tourism_revenue"),
    ("provinces", "520000", "tourism_revenue"),
    ("provinces", "520000", "tourism_revenue_domestic"),
    ("provinces", "610000", "tourism_revenue"),
    ("cities", "330100", "tourism_revenue"),
    ("cities", "330100", "tourism_revenue_domestic"),
    ("cities", "330200", "tourism_revenue_domestic"),
]

#: 本轮对表用到的那些数——**每一个都得在档案里**。
CROSS_CHECK_NUMBERS = (
    "2668.24",  # 中国年鉴 2023 版表 17-13 浙江行 2019 列（百万美元）
    "266823",  # 浙江年鉴 2023 版表 11-13 的 2019 行（万美元）
    "467.11",  # 中国年鉴 2023 版表 17-14 浙江行 2019 列（万人次）
    "467.1137",  # 浙江年鉴 2023 版表 11-13 的 2019 行（万人次，档案里按万人次写）
    "6788.47",  # 2015 年：断点前的那一列，逐格精确相等
    "2595.79",  # 2018 年：断点后的那一一列
    "1372855",  # 港澳台同胞（加法验抄用）
    "64.75",  # 2000 年「#外国人」——唯一差得看得见的一格
    "643840",  # 2000 年浙江的「#外国人」
)


def _config(name: str) -> dict:
    return json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))


def _built(name: str) -> list[dict]:
    doc = json.loads((WEB_DATA / f"{name}.json").read_text(encoding="utf-8"))
    if isinstance(doc, dict):
        doc = doc.get(name, doc)
    return list(doc.values()) if isinstance(doc, dict) else list(doc)


def _records() -> list[tuple[str, str, str, dict]]:
    """（来源, 代码, 指标, 记录）——config 与产物各来一遍。"""
    out: list[tuple[str, str, str, dict]] = []
    for kind in ("provinces", "cities"):
        for code, row in _config(kind).items():
            for metric, rec in (row or {}).items():
                if isinstance(rec, dict):
                    out.append((f"config/{kind}", code, metric, rec))
    for kind in ("provinces", "cities"):
        for row in _built(kind):
            for metric, rec in (row.get("metrics") or {}).items():
                if isinstance(rec, dict):
                    out.append((f"built/{kind}", row.get("code") or "", metric, rec))
    return out


class NoteArchiveTest(unittest.TestCase):
    """界面注记与档案全文的分工。"""

    # ------------------------------------------------------------ 1

    def test_the_interface_note_must_stay_short(self) -> None:
        """⭐⭐⭐⭐⭐ 界面注记 ≤ 800 字——它是悬停提示，不是档案柜。"""
        bad = [
            f"{src}·{code}·{metric}（{len(rec.get('note') or '')} 字）"
            for src, code, metric, rec in _records()
            if len(rec.get("note") or "") > NOTE_LIMIT
        ]
        self.assertEqual(
            bad,
            [],
            f"⭐⭐⭐⭐⭐ **这些界面注记超过 {NOTE_LIMIT} 字**——"
            f"读者点开一个格子不该读到一整本书：{', '.join(bad[:8])}",
        )

    # ------------------------------------------------------------ 2

    def test_a_split_record_must_keep_its_archive(self) -> None:
        """⭐⭐⭐⭐⭐ 分了层的记录必须有档案全文，且档案 ≥ 界面注记。"""
        for kind, code, metric in SPLIT:
            rec = _config(kind)[code][metric]
            archive = rec.get("archive") or ""
            note = rec.get("note") or ""
            self.assertTrue(
                archive,
                f"⭐⭐⭐⭐⭐ {code}·{metric} 分层了却没有档案全文——"
                f"**内容不许在分层里丢掉**",
            )
            self.assertGreaterEqual(
                len(archive),
                len(note),
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的档案全文比界面注记还短——分层反了",
            )

    # ------------------------------------------------------------ 3

    def test_the_quote_must_survive_the_split(self) -> None:
        """⭐⭐⭐⭐⭐ 分层前后逐字引文一模一样。"""
        for kind, code, metric in SPLIT:
            rec = _config(kind)[code][metric]
            note, archive = rec.get("note") or "", rec.get("archive") or ""
            self.assertEqual(
                verify._quote_of(note),
                verify._quote_of(archive),
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的逐字引文在分层里变了——"
                f"**引文被截短或挪走，`verify` 就会去来源页面上核一个不存在的句子**",
            )

    # ------------------------------------------------------------ 4

    def test_the_expression_must_survive_the_split(self) -> None:
        """⭐⭐⭐⭐⭐ 分层前后算式一模一样——人工加总那几格靠它。"""

        def expr(text: str):
            parsed = verify._expression(text)
            return None if parsed is None else (parsed[0], parsed[1])

        for kind, code, metric in SPLIT:
            rec = _config(kind)[code][metric]
            note, archive = rec.get("note") or "", rec.get("archive") or ""
            self.assertEqual(
                expr(note),
                expr(archive),
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的算式在分层里变了——"
                f"**算式丢了，`verify` 会静默地不再校验人工加总**",
            )

    # ------------------------------------------------------------ 5

    def test_the_interface_note_keeps_one_quote_at_the_end(self) -> None:
        """⭐⭐⭐⭐⭐ 分层那 12 条的界面注记：「原文：」有且仅有 1 个、在末尾。

        ⚠️ **只查分层那 12 条，不查全库**：全库里有 **24 条**注记的「原文：」
        出现两次（多半是引了两份来源的短注记），那是**既有情况**，不在这一轮
        范围内。`verify._quote_of` 取的是**第一个**「原文：」之后的文本，
        多出来的那个不会影响它。⭐ **这一道闸门查的是「分层有没有把引文拆坏」**。
        """
        for kind, code, metric in SPLIT:
            note = (_config(kind)[code][metric]).get("note") or ""
            count = note.count("原文：")
            self.assertEqual(
                count,
                1,
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的界面注记里「原文：」出现了 {count} 次",
            )
            quote = verify._quote_of(note)
            self.assertTrue(
                quote and note.rstrip().endswith(quote.rstrip()),
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的界面注记末尾不是那段逐字引文",
            )

    # ------------------------------------------------------------ 6

    def test_the_word_manual_must_survive_the_split(self) -> None:
        """⭐⭐⭐⭐⭐ 「人工」的出现在否分层前后不变——账本档位靠它。"""
        for kind, code, metric in SPLIT:
            rec = _config(kind)[code][metric]
            note, archive = rec.get("note") or "", rec.get("archive") or ""
            self.assertEqual(
                ("人工" in note),
                ("人工" in archive),
                f"⭐⭐⭐⭐⭐ {code}·{metric} 的「人工」在分层里变了——"
                f"**`provenance.method_of` 读的是界面注记，少了它账本会悄悄漂**",
            )

    # ------------------------------------------------------------ 7

    def test_the_archive_must_not_go_into_the_title_attribute(self) -> None:
        """⭐⭐⭐⭐⭐ 前端不许把档案全文塞进 `title`。"""
        src = (ROOT / "web" / "js" / "ui" / "infoPanel.js").read_text(encoding="utf-8")
        title_lines = [
            line for line in src.splitlines() if "title=" in line and "esc(tip)" in line
        ]
        self.assertTrue(title_lines, "信息面板那一行的 `title=` 找不到了")
        for line in title_lines:
            self.assertNotIn(
                "archive",
                line,
                "⭐⭐⭐⭐⭐ **档案全文被塞进 `title` 属性了**——"
                "那是 DOM 属性，浏览器拿它当悬停提示：浙江那一格是五万八千字",
            )
        self.assertIn(
            "note-archive",
            src,
            "⭐⭐⭐⭐⭐ 界面里没有「展开完整查证链」那个折叠区——"
            "**档案全文要有地方给读者看**",
        )

    # ------------------------------------------------------------ 8

    def test_the_cross_check_conclusion_must_be_in_the_zhejiang_archive(self) -> None:
        """⭐⭐⭐⭐⭐ 本轮的对表结论与那几个数必须在浙江档案里。"""
        zj = _config("provinces")["330000"]
        for metric in ("tourism_revenue", "tourism_revenue_domestic"):
            text = (zj[metric].get("note") or "") + (zj[metric].get("archive") or "")
            for num in CROSS_CHECK_NUMBERS:
                self.assertIn(
                    num,
                    text,
                    f"⭐⭐⭐⭐⭐ 浙江 {metric} 的档案里没有 {num}——**结论要有数**",
                )
            for phrase in ("口径锁死", "止于 2019", "读图所得"):
                self.assertIn(
                    phrase,
                    text,
                    f"⭐⭐⭐⭐⭐ 浙江 {metric} 的档案里没有「{phrase}」——"
                    f"**本轮的判定必须写在档案里**",
                )

    # ------------------------------------------------------------ 9

    def test_the_stale_claim_must_be_gone(self) -> None:
        """⭐⭐⭐⭐⭐ 上一轮那句「没有分地区旅游收入表」必须已经不存在。

        本轮把《中国统计年鉴》2017—2025 版的目录页逐版拉下来核过：第十七章
        **有**「分地区国际旅游收入」与「分地区接待入境过夜游客」（到 2023 版为止，
        内容年止于 2019）⇒ 那句陈断被推翻了。
        """
        stale = (
            "年鉴第十七章只有全国口径的旅游发展情况，没有分地区旅游收入表",
            "全国没有一把分地区的尺子",
        )
        for path in (
            CONFIG / "civ_mapping.json",
            CONFIG / "known_gaps.json",
            ROOT / "docs" / "DATA_SOURCE_PLAN.md",
        ):
            text = path.read_text(encoding="utf-8")
            for phrase in stale:
                self.assertNotIn(
                    phrase,
                    text,
                    f"⭐⭐⭐⭐⭐ **{path.name} 里还留着「{phrase}」**——"
                    f"它被本轮核目录的结果推翻了：第十七章**有**那两张分地区表，"
                    f"只是**内容年止于 2019**",
                )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

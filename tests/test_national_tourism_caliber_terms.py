"""国家层面的口径词——国统制〔2024〕65 号与《中国统计年鉴》第 17 章。

**这一轮（2026-12-24 那一轮之七）问的是**：这一族的「口径词」，官方到底给没给？

**答案是：给了，但不在浙江那一层。**

* ⭐⭐⭐⭐⭐ **国家层面有两处官方文本给了逐字口径词**：
  （一）国家统计局《中国统计年鉴》第 17 章「主要统计指标解释」（**HTML 版**，
  2017—2021 五年同一路径）——「入境游客（即入境旅游人数）」「国内游客」
  「国际旅游收入」「国内旅游收入（旅游总花费）」；
  （二）国家《全国文化文物和旅游统计调查制度》（国统制〔2024〕65 号）本身——
  ⭐⭐ **国家统计局官网那一份只有六节、没有《主要指标解释》**；完整正文在
  济源市文旅局挂的一份 PDF（**首页写着「（报批稿）」**）里，其「（四）旅游部分」
  第 4—9、23、27、28、36 条逐字给出了这一族的口径词。
* ⭐⭐⭐⭐⭐ **⇒ 上一轮写在浙江档案里的「官方没给口径词」是错的，本轮更正**——
  **漏的是「浙江那一份」，不是国家那一层**。
* ⭐⭐⭐⭐⭐⭐⭐⭐ **但「这一族仍然不入库」的结论没变**，理由换成三条可核的：
  ① 浙江年鉴在线版仍没有《主要统计指标解释》章节；② **同名不等于同口径**
  （国家年鉴 **2024 版起把指标改了名**）；③ 浙江 11-13 分市相加 **51115** ≠
  全省 **45759**（2023 年，多 11.7%），官方无解释。

**广东那份「指标解释」与国家那份不是同一段文字**：逐条程序化比对（去条号与
空白后 difflib.SequenceMatcher）——「旅游花费」＝国家第 27 条**照抄**（相似度
0.9680）、「国际旅游收入」＝国家第 28 条**照抄**（0.8438）、「入境旅游人数」
**不是**第 4／5／6 条，而是**旧一代口径**（与《中国统计年鉴2006》第⑴条相似度
0.9498，只差 5 处字）⇒ 广东那份是「两条照抄现行制度 ＋ 一条沿用旧口径」的
混合体。

**这个文件守五件事**：

  1. ⭐⭐⭐⭐⭐ **国家那几条逐字原文必须原样出现在浙江档案里**——否则读者无从
     核对「口径词到底有没有」；
  2. ⭐⭐⭐⭐⭐ **上一轮那句「官方没给口径词」必须已经不存在**——它写在档案里
     会误导读者说国家没定义；
  3. ⭐⭐⭐⭐⭐ **新的三条不入库理由必须在档案里**——换了理由就得把理由写全，
     否则「不入库」就没有依据；
  4. ⭐⭐⭐⭐⭐⭐ **广东那份「不是同一段文字」这个结论与三个相似度必须在广东
     档案里**——本轮的核心产出；
  5. ⭐⭐ **四个数一个都不能动**（12485.9／12179.5／12413.56／10280.66），
     且**广东那两格的注记里不能出现「人工」**——`provenance.method_of` 见
     「人工」即判 manual，加进去会把 `method` 悄悄改掉。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pipeline" / "config" / "provinces.json"

FULL = "tourism_revenue"
DOMESTIC = "tourism_revenue_domestic"

#: 本轮一个数值都不许动。
KEEP = {
    ("330000", FULL): 12485.9,
    ("330000", DOMESTIC): 12179.5,
    ("440000", FULL): 12413.56,
    ("440000", DOMESTIC): 10280.66,
}

# ============================================================
# 国家《全国文化文物和旅游统计调查制度》（国统制〔2024〕65 号）报批稿 PDF
# 「四、主要指标解释」→「（四）旅游部分」的逐字（第 161、162 页已转图核对）。
# ============================================================

NAT_INBOUND_4 = "入境游客包括入境过夜游客和入境一日游客两类。"
NAT_OVERNIGHT_5 = (
    "指入境游客中在中国（内地）的旅游住宿单位内至少停留一夜的外国人、港澳台同胞。"
)
NAT_ONEDAY_6 = (
    "入境一日游游客：指入境游客中，未在中国（内地）旅游住宿单位内过夜的外国人、港澳台同胞。"
)
NAT_DOMESTIC_7 = "国内游客：是指离开惯常居住（生活）、工作（上学）环境（社区、村庄）"
NAT_PER_CAPITA_23 = (
    "国内游客人均花费：指一定时期内每个游客在旅游目的国或旅游目的地的平均支出额"
)
NAT_EXPENDITURE_27 = (
    "旅游花费：游客在旅游过程中（或游客的代表为游客）支付的一切旅游支出。"
)
NAT_INTL_28 = (
    "国际旅游收入：入境游客在中国（内地）境内旅行、游览过程中用于交通、参观游览、"
    "住宿、餐饮、购物、娱乐等全部花费。"
)

#: 国家统计局《中国统计年鉴》第 17 章「主要统计指标解释」（**HTML 版**，
#: 2017—2021 五年同一路径）的逐字。
CSY_INBOUND = (
    "入境游客　指报告期内来中国（大陆）观光、度假、探亲访友、就医疗养、购物、"
    "参加会议或从事经济、文化、体育、宗教活动的外国人、港澳台同胞等游客（即入境"
    "旅游人数）。"
)
CSY_DOMESTIC_INCOME = (
    "国内旅游收入（旅游总花费）　指国内游客在国内旅行、游览过程中用于交通、"
    "参观游览、住宿、餐饮、购物、娱乐等全部花费。"
)

#: 上一轮写进浙江档案、**本轮已被更正**的那一句（旧句必须消失）。
STALE_CLAIM = "官方没给「国内旅游人数／收入」的统计范围"
STALE_CLAIM_2 = "官方没给口径词这一条没有变"


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _plain(text: str) -> str:
    """面板上真正出现的那段字。

    ⭐ `web/js/format.js` 的 `plain()` 把 `**` 去掉；档案里定义名是加粗的，
    所以「读者看到的逐字原文」要去掉星号再比。空白（含全角空格）也一并
    去掉——年鉴的排版里词条与释义之间有时是全角空格，有时是换行。
    """
    return re.sub(r"\s+", "", text.replace("**", ""))


class NationalTourismCaliberTermsTest(unittest.TestCase):
    """国家层面的口径词：找到了，但不在浙江那一层。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.provinces = _config()

    def _note(self, code: str, key: str) -> str:
        """界面注记（读者在悬停提示里看到的那一段）。"""
        return (self.provinces[code].get(key) or {}).get("note") or ""

    def _record(self, code: str, key: str) -> str:
        """**整条记录**：界面注记 ＋ 档案全文（`archive`）。

        ⭐ **2026-12-24 那一轮之八起，档案分成了两栏**：界面注记（≤800 字）与
        档案全文（几万字的查证链，折叠在面板的「展开完整查证链」里）。
        「档案里必须写着 X」这种断言查的是**整条记录**——档案全文不是可选的装饰，
        它是档案本身。⚠️ **唯独「不能出现『人工』」那道必须只查界面注记**：
        `provenance.method_of` 判档位读的是 `note`，不是 `archive`。
        """
        rec = self.provinces[code].get(key) or {}
        return (rec.get("note") or "") + (rec.get("archive") or "")

    # ------------------------------------------------------------ 1

    def test_the_national_definitions_must_be_quoted_in_the_zhejiang_note(self) -> None:
        """⭐⭐⭐⭐⭐ 国家那几条逐字原文，必须原样出现在浙江档案里。

        这正是本轮要回答的问题：**这一族的口径词，国家到底给没给**。档案里若
        只有一句「国家给了」，读者无从核对；逐字原文与出处必须落在档案里。
        """
        note = _plain(self._record("330000", DOMESTIC))
        for text in (
            NAT_INBOUND_4,
            NAT_OVERNIGHT_5,
            NAT_ONEDAY_6,
            NAT_DOMESTIC_7,
            NAT_PER_CAPITA_23,
            NAT_EXPENDITURE_27,
            NAT_INTL_28,
            CSY_INBOUND,
            CSY_DOMESTIC_INCOME,
        ):
            self.assertIn(
                _plain(text),
                note,
                f"浙江档案里没有逐字引国家的那一条——"
                f"⭐⭐⭐⭐⭐ **这一轮的落点就是「国家层面给了口径词」，"
                f"逐字原文必须落在档案里**：{text[:40]!r}",
            )

    def test_the_two_national_sources_must_be_named(self) -> None:
        """⭐⭐⭐⭐⭐ 两处出处的名字与地址都要在档案里。"""
        note = self._record("330000", DOMESTIC)
        for text in (
            "国统制〔2024〕65 号",
            "中国统计年鉴",
            "zb17.htm",
            "stats.gov.cn",
            "wglj.jiyuan.gov.cn",
            "报批稿",
        ):
            self.assertIn(
                text,
                note,
                f"浙江档案里没有写出国家层面的出处「{text}」——"
                f"⭐⭐⭐⭐⭐ **每个数都要有官方出处 + 逐字原文 + 口径词**",
            )

    # ------------------------------------------------------------ 2

    def test_the_stale_claim_must_be_gone(self) -> None:
        """⭐⭐⭐⭐⭐ 上一轮那句「官方没给口径词」必须已经不存在。

        它已经**错了**——国家给了。留着它，读者会以为国家没定义这一族。
        """
        note = self._record("330000", DOMESTIC)
        self.assertNotIn(
            STALE_CLAIM,
            note,
            "⭐⭐⭐⭐⭐ **上一轮那句「官方没给『国内旅游人数／收入』的统计范围」"
            "还留在档案里**——它已经被本轮更正了（国家层面给了口径词）",
        )
        self.assertNotIn(
            STALE_CLAIM_2,
            note,
            "⭐⭐⭐⭐⭐ **「官方没给口径词这一条没有变」还留在档案里**——"
            "这一条正是本轮要更正的那句",
        )
        self.assertIn(
            "漏的是浙江那一份，不是国家那一层",
            note,
            "⭐⭐⭐⭐⭐ **更正必须写清「漏的是哪一层」**，否则读者不知道"
            "到底谁给了、谁没给",
        )

    # ------------------------------------------------------------ 3

    def test_the_three_new_reasons_must_be_written_down(self) -> None:
        """⭐⭐⭐⭐⭐ 换了理由，就得把三条都写全。"""
        note = self._record("330000", DOMESTIC)
        for text in (
            "浙江年鉴在线版没有《主要统计指标解释》章节",
            "同名不等于同口径",
            "入境游客总花费",
            "国内游客出游总花费",
            "51115",
            "45759",
            "11.7%",
        ):
            self.assertIn(
                text,
                note,
                f"浙江档案里没有写新的不入库理由里的「{text}」——"
                f"⭐⭐⭐⭐⭐ **更正理由不等于推翻结论：结论仍是这一族不入库，"
                f"理由必须写全**",
            )
        self.assertIn(
            "这一族仍然不入库",
            note,
            "⭐⭐⭐⭐⭐ **结论「这一族仍然不入库」必须留着**——"
            "本轮只是把理由从错的那条换成能核的三条",
        )

    # ------------------------------------------------------------ 4

    def test_the_guangdong_note_must_say_it_is_not_the_same_wording(self) -> None:
        """⭐⭐⭐⭐⭐⭐ 广东那份「指标解释」与国家那份**不是同一段文字**。"""
        note = self._record("440000", FULL)
        for text in (
            "不是同一段文字",
            "照抄",
            "0.9680",
            "0.8438",
            "0.9498",
            "八项排除",
            "中国统计年鉴2006",
            "5 处",
        ):
            self.assertIn(
                text,
                note,
                f"广东档案里没有写「{text}」——⭐⭐⭐⭐⭐⭐ **本轮的核心产出就是"
                f"「广东那份『指标解释』与国家那份是不是同一段文字」的答案**",
            )

    def test_the_guangdong_domestic_note_must_name_the_renamed_indicators(self) -> None:
        """⭐⭐⭐⭐⭐ 国家那两个口径词 2024 年起改了名，广东追的是制度那一刀。"""
        note = self._record("440000", DOMESTIC)
        for text in (
            "入境游客总花费",
            "国内游客出游总花费",
            "国际旅游收入",
            "国内旅游收入(旅游总花费)",
        ):
            self.assertIn(
                text,
                note,
                f"广东国内口径那一格没有写国家指标的新旧名「{text}」——"
                f"⭐⭐⭐⭐⭐ **广东表注第 2 条那句改名，追的是哪一刀，必须写清**",
            )

    # ------------------------------------------------------------ 5

    def test_the_four_figures_must_not_move(self) -> None:
        """⭐ 本轮一个数值都不许动。"""
        for (code, key), value in KEEP.items():
            self.assertEqual(
                (self.provinces[code].get(key) or {}).get("value"),
                value,
                f"{code} 的 {key} 变了——⭐ **本轮只查口径词，一个数都不许动**",
            )

    def test_the_guangdong_notes_must_not_gain_the_word_manual(self) -> None:
        """⭐⭐ 广东那两格的注记里**不能出现「人工」**。

        `provenance.method_of` 见「人工」即判 manual ⇒ 加进去会把这两格的
        `method` 从 machine 悄悄改成 manual，账本对不上。
        """
        for key in (FULL, DOMESTIC):
            # ⚠️ 只查界面注记：`method_of` 读的是 `note`，不是 `archive`。
            note = self._note("440000", key)
            self.assertNotIn(
                "人工",
                note,
                f"广东 {key} 的注记里出现了「人工」——⭐⭐ **那会让 provenance "
                f"把 method 判成 manual**，本轮一个字数都没动，不该改账",
            )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

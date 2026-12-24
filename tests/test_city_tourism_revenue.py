"""城市那一层的「旅游收入」：**两个口径，分成两格**。

这一层的数来自**十来种叫法**——旅游总收入、旅游总花费、游客总花费、游客旅游总
花费、旅游业总收入、国内旅游收入、国内旅游花费、全域旅游综合收入、文旅消费
总额、带动消费……而且这些叫法里**藏着两个口径**：

* **全口径**（含入境游客的花费）：「旅游总收入」「旅游总花费」「游客旅游总花费」
  「旅游综合收入」「文旅消费总额」……37 座城里 27 座报的是这一口；
* **国内口径**（只算国内游客那一半）：「国内旅游收入」「国内游客总花费」……

**这两个数不是一回事**：上海 2025 年报的是「国内旅游收入 5666.81 亿元」，国际那
一半另记在「国际旅游收入 148.35 亿美元」里；深圳报的「国内旅游收入 2356.70 亿
元」，国际那一半是「旅游外汇收入 110.67 亿美元」。**把这两类排成一条线，名次是
假的**——所以城市档案把两个口径**分成两格**（`tourism_revenue` 与
`tourism_revenue_domestic`），城市面板上也是两行，读者看得见本市报的是哪一格。

这一组测试守的就是这件事：

* 每一格都要有官方出处、原文引用与**口径词**（它量的是哪一半）；
* 一座城的两格里，全口径的那一格**不小于**国内那一半（对不上就是抄错了）；
* **名次不混口径**——全口径的城市一组、国内口径的城市一组，年份不同再分开
  一组；产出那一格（文明属性里的「旅游」）取的是哪一格、是哪一年，也得写明；
* 没有全口径的城市（天津、沈阳、合肥…）也不许空着：理由写在档案里。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 全口径那一格的口径词。**前面不许是「国内」**——「国内旅游收入」是另一半，
#: 不是这一格（与挖掘器那条规则同一把尺子：挖掘器也是这么分的）。
#: ⚠️ **「全域旅游综合收入」「旅游综合收入」不是全口径的口径词**——2026-12-20 那一轮
#: 查清了：浙江与浙江各市的「全域旅游」那一族（手机信令测人数、短信抽样调查测算花费）
#: **只算境内游客（省内＋省外），不含入境那半**；官方把入境那一半**分节、分调查**地
#: 另发（省文旅厅的报告、杭州市文广旅游局的文件都是两组并列指标），人数的客源分解
#: 也是穷尽的、没有境外这一类。**「全域」是地域口径，不是含入境的口径。**
#:
#: ⭐ 所以这两个词从全口径的名单里**拿掉**了——一个格若拿「全域旅游综合收入」来充
#: 全口径，这道闸门会当场抓住它（它必须改说「全口径」，并写出两个操作数）。
FULL_CALIBER = re.compile(
    r"(?<!国内)(?:"
    r"游客旅游总花费|游客出游总花费|文旅消费总额|全口径|"
    r"游客总花费|旅游总花费|旅游总收入|旅游业总收入|游客花费|"
    r"旅游花费|旅游收入|带动消费"
    r")"
)

#: 国内口径那一格的口径词。
#: 国内口径的口径词——除了全国制度那套「国内旅游收入」，还有浙江那一族的
#: 「**全域旅游综合收入**」（境内游客那一半，2026-12-20 查清）。
#:
#: ⚠️ **裸的「旅游综合收入」不能进这张表**：⭐ **同一个词在不同省是不同的口径**——
#: 湖北说的「旅游综合收入1.05万亿元」**含入境**（它自己给的人次9.95亿明确含入境
#: 205.74万人次，2019年那张表也是「总收入 ＝ 国内旅游收入 ＋ 入境旅游外汇收入」
#: 分列着、加法验抄 6743.99 ＋ 183.10 ≈ 6927.38 ✓）；浙江说的「全域旅游综合收入」
#: **不含入境**。⭐ **口径词不能判口径**——所以只收**不带歧义**的那个词。
DOMESTIC_CALIBER = re.compile(
    r"国内旅游(?:综合)?(?:总)?(?:收入|花费)|国内游客[^，。；！？]{0,10}(?:花费|收入|消费)"
    r"|国内口径|国内那一半|只是国内|全域旅游综合收入"
)

#: 出处里必须出现的机构名——全是政府或事业单位，不含媒体与商业网站。
OFFICIAL_BODIES = (
    "统计局",
    "人民政府",
    "政府网",
    "政府工作报告",
    "发展改革",
    "文化和旅游",
    "文化广电旅游",
    "地方志",
    "委员会",
    # 政府的新闻办（市政府新闻办发布的那场发布会）也是官方发布渠道——2026-12-17
    # 天津 2025 年的「国内游客旅游花费3200亿元」就是天津市政府新闻办的一场
    # 新闻发布会给的（副市长答记者问）。
    "新闻办",
)

#: 两格的名字：全口径那一格与国内口径那一格。
FULL = "tourism_revenue"
DOMESTIC = "tourism_revenue_domestic"


def _cities() -> list[dict]:
    doc = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


def _rec(city: dict, key: str) -> dict | None:
    rec = (city.get("metrics") or {}).get(key)
    return rec if isinstance(rec, dict) and rec.get("value") is not None else None


def _full(rec: dict) -> str:
    """这一格的正文：界面注记 ＋ 档案全文（`archive`）。

    ⭐ **2026-12-24 那一轮之八起档案分两栏**：界面注记（≤800 字，读者在悬停
    提示里读的那一段）与档案全文（这一格几轮攒下来的完整查证链，折叠在面板的
    「展开完整查证链」里）。**「档案里必须写着 X」查的是整条记录**。
    """
    return (rec.get("note") or "") + (rec.get("archive") or "")


def _plain(note: str) -> str:
    """注记去掉强调的星号——界面上那些星号是排版，不是内容。"""
    return (note or "").replace("*", "")


class CityTourismRevenueTest(unittest.TestCase):
    """城市旅游收入这两格的不变量。"""

    def test_every_value_is_published_by_an_official_source(self) -> None:
        """每一格都要有官方出处，并逐字引了原文。"""
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                checked += 1
                where = f"{city['name']} 的 {key}"
                self.assertEqual(rec.get("unit"), "亿元", f"{where} 的单位不是亿元")
                self.assertIsInstance(rec.get("year"), int, f"{where} 没有统计年份")
                self.assertGreater(float(rec["value"]), 0, f"{where} 是 0 或负数")
                self.assertTrue(rec.get("source"), f"{where} 没有出处")
                self.assertTrue(
                    any(k in rec["source"] for k in OFFICIAL_BODIES),
                    f"{where} 的出处不像官方发布：{rec['source']!r}",
                )
                self.assertTrue(
                    str(rec.get("url", "")).startswith(("http://", "https://")), f"{where} 没有原文链接"
                )
                note = _full(rec)
                self.assertTrue(note, f"{where} 没有注记")
                self.assertTrue(
                    "原文" in note or "人工" in note,
                    f"{where} 的注记既没有原文也没有写明是人工核对：{note[:60]!r}",
                )
        self.assertGreaterEqual(checked, 40, "这一层几乎没有数，这道闸门没在干活")

    def test_every_cell_says_which_measure_it_is(self) -> None:
        """每一格都要说清它量的是哪一半。

        全口径那一格不许拿国内口径的数来充数（「国内旅游收入」的前面是「国内」，
        那个词组不算全口径的口径词）；国内那一格不许只写一句「旅游收入」——
        读者看不出它是国内那一半。
        """
        for city in _cities():
            full = _rec(city, FULL)
            if full is not None:
                note = _plain(_full(full))
                self.assertTrue(
                    FULL_CALIBER.search(note),
                    f"{city['name']} 的全口径那一格没有写明全口径的口径词"
                    f"（{note[:80]!r}）——它要么把国内口径的数放进了这一格，"
                    f"要么注记里没写清它量的是什么",
                )
            domestic = _rec(city, DOMESTIC)
            if domestic is not None:
                note = _plain(_full(domestic))
                self.assertTrue(
                    DOMESTIC_CALIBER.search(note),
                    f"{city['name']} 的国内口径那一格没有写明它是国内那一半：{note[:80]!r}",
                )

    def test_the_full_caliber_is_never_below_the_domestic_half(self) -> None:
        """一座城的两格里，全口径的那一格不小于国内那一半。

        全口径含入境、国内口径不含——**全口径必然不小于国内口径**。反过来说，
        就是抄错了：把国内那一半当全口径（上海、深圳），或者把全口径当国内那一
        半（那就小了）。
        """
        both = 0
        for city in _cities():
            full = _rec(city, FULL)
            domestic = _rec(city, DOMESTIC)
            if full is None or domestic is None:
                continue
            both += 1
            self.assertGreaterEqual(
                float(full["value"]),
                float(domestic["value"]),
                f"{city['name']} 的全口径（{full['value']}）比国内那一半"
                f"（{domestic['value']}）还小——全口径含入境，不可能更小",
            )
        self.assertGreaterEqual(both, 5, "两格都有的城市太少，这道闸门没在干活")

    def test_a_summed_figure_writes_out_its_operands(self) -> None:
        """人工加总的格子：注记里要写得出「= A + B」，而且加出来就是这一格。

        有些城市官方**从没有发布过合计数**——重庆的旅游收入就是这样：市文旅委
        只分列国内游客花费与入境游客花费（《2025年重庆市旅游业统计公报》里
        只有入境那半 24.83 亿美元），所以那一格是把两个官方数加起来得来的。
        注记里写不出那两个操作数，读者就没法自己验；写出来了却加不出这一格，
        就是抄错了。

        容差 1%：济南那一格是官方自己发布的合计（1405.5），注记里的加法算出
        1405.58——差的是两个官方数各自四舍五入到 0.1 亿元。
        """
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _plain(_full(rec))
                m = re.search(
                    r"=\s*[^（(＝=]*?([0-9]+(?:\.[0-9]+)?)\s*\+\s*[^（(＝=]*?([0-9]+(?:\.[0-9]+)?)",
                    note,
                )
                if not m:
                    continue
                checked += 1
                a, b = float(m.group(1)), float(m.group(2))
                total = a + b
                self.assertAlmostEqual(
                    total,
                    float(rec["value"]),
                    delta=max(abs(float(rec["value"])) * 0.01, 0.01),
                    msg=f"{city['name']} 的 {key} 是加总的：注记里的操作数 {a} + {b} = {total}，"
                    f"加不出这一格 {rec['value']}",
                )
        self.assertGreaterEqual(checked, 1, "这一层没有人工加总的格子了——那道闸门没在干活")

    def test_the_full_caliber_cell_says_it_holds_the_inbound_half(self) -> None:
        """全口径那一格的注记必须点明「入境」——读者要知道它含的是哪一半。

        ⭐ **这道闸门是 2026-12-21 那一轮加的**，因为那天查出了一件事：
        **同一个词在不同省是不同的口径**——湖北说的「旅游综合收入1.05万亿元」
        **含入境**（它给的人次9.95亿明确含入境205.74万人次），浙江说的
        「全域旅游综合收入」**不含入境**。⭐ **所以「口径词」判不了口径**，
        每一格只能靠**自己的注记**说清它含不含入境——这一层原来没有这道闸门
        （省那层有）。

        这一层现在有 30 座城的全口径格，读者得能在悬停里看到「它含入境那半」。
        """
        checked = 0
        for city in _cities():
            rec = _rec(city, FULL)
            if rec is None:
                continue
            checked += 1
            note = _full(rec)
            self.assertIn(
                "入境",
                note,
                f"{city.get('name')} 的全口径那一格没说清它含入境的那一半：{note[:70]!r}",
            )
        self.assertGreaterEqual(checked, 20, "全口径那一格几乎没数，这道闸门没在干活")

    def test_a_summed_up_full_caliber_has_its_domestic_half_next_to_it(self) -> None:
        """人工加总出来的**全口径**那一格，同一个地方必须另有一格「国内口径」。

        人工加总的两个操作数里必有一个是**国内那一半**（全口径 ＝ 国内 ＋ 入境）——
        所以那一格旁边就得有国内口径那一格，读者才看得见那个操作数是从哪来的，
        也才核得清「全口径 − 国内 ＝ 入境那半」。

        2026-12-20 那一轮查浙江的口径时又用上了这条：浙江的全口径是人工加总出来的
        （境内 12179.5 ＋ 入境 42.9 亿美元折 306.4 ＝ 12485.9），而国内口径那一格
        就是那个 12179.5。
        """
        checked = 0
        for city in _cities():
            rec = ((city.get("metrics") or {}) or {}).get(FULL) or {}
            if not rec.get("derived"):
                continue
            checked += 1
            dom = ((city.get("metrics") or {}) or {}).get(DOMESTIC) or {}
            self.assertIsNotNone(
                dom.get("value"),
                f"{city.get('name')} 的全口径那一格是人工加总出来的，"
                f"却没有「旅游收入（国内口径）」那一格——那个操作数是从哪来的？",
            )
        self.assertGreaterEqual(checked, 3, "人工加总出来的格子太少了，这道闸门没在干活")

    def test_the_domestic_cell_names_the_half_it_leaves_out(self) -> None:
        """国内口径那一格，注记里必须点名它**排除掉的那一半**——「入境」两个字。

        与全口径那一格那道闸门是一对：全口径那一格说清它**含着**谁，国内这一
        格就得说清它**排除了**谁。读者看悬停时得知道有个入境的那一半被扣在外头
        ——否则这一格和全口径那一格摆在一起，看着像两个数，其实一个是另一个
        扣掉了一块。

        ⭐ 判据是「入境」两个字，**不要求写法统一**（北京写「不含入境」、天津写
        「只是国内那一半」、苏州写「其中旅游外汇收入」——各省各报各的）。
        """
        checked = 0
        for city in _cities():
            rec = _rec(city, DOMESTIC)
            if rec is None:
                continue
            checked += 1
            note = _full(rec)
            self.assertIn(
                "入境",
                note,
                f"{city.get('name')} 的国内口径那一格没说清它**排除掉的**是哪一半：{note[:70]!r}",
            )
        self.assertGreaterEqual(checked, 15, "国内口径那一格几乎是空的，这道闸门没在干活")

    def test_a_self_made_caliber_word_needs_a_measurement_basis(self) -> None:
        """拿「全域旅游综合收入」这种**自创系列的词**当口径依据的格子，
        必须给出官方**怎么调查的**根据——只凭这个词定口径，不作数。

        ⭐ **这道闸门是 2026-12-21 那一轮加的**：那天查清楚了「口径词能不能判
        口径，取决于那个词是不是全国制度的词」——浙江与浙江各市的
        「全域旅游综合收入」是**自创**的一套监测（手机信令测人数＋短信抽样调查
        测花费），官方从来没有写过它含不含入境；查省文旅厅的采购文件才查出来：
        **入境那半在浙江是另一个项目**（口岸现场抽样＋住宿单位/旅行社抽样，测
        「来浙入境游客人均天花费」），而「全域旅游综合收入」是短信调查测算的。

        ⭐ **所以注记里必须写出「官方怎么调查的」**（抽样调查／采购需求／
        统计调查制度／官方分列的表／客源分解穷尽）——能复查的东西不是一个词。
        """
        basis = ("抽样调查", "短信调查", "采购", "统计调查制度", "分列", "客源分解")
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(b in note for b in basis),
                    f"{city.get('name')} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没写官方是怎么调查的（{note[:70]!r}）",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_a_self_made_indicator_needs_the_official_parallel_evidence(self) -> None:
        """拿「全域旅游综合收入」这个**自创系列词**当口径依据的格子，必须再给出
        两样东西：①**官方自己把另一半单列**的证据，或②**官方自己的测算办法**——
        **一个词不是证据，办法才是。**

        ⭐ **这道闸门是 2026-12-21 那一轮之二加的**：那一轮查到了这个指标在**制度层**的
        位置——⭐ **「全域旅游综合收入」这个指标名，在浙江的统计调查制度里一次都没出现过**
        （《浙江省旅游统计调查制度》2018-05-30 版**72 页全文**：「全域」**0 次**、
        「综合收入」**0 次**，59 个主要指标解释里没有它；2024-03-28 版《主要内容》把
        「旅游消费结构调查」与「入境游客抽样调查」列为**两项并列的调查**）。
        ⭐ **它不是制度里的指标，是手机信令＋短信抽样那套大数据监测的产物**——
        **所以「这个词属于哪一族」只能靠官方自己怎么发布来判断**。

        ⭐ 官方发布层的证据有两条：①**官方把入境那半分列在另一段**（杭州市文广旅游局
        《2025年1-9月杭州市旅游经济形势分析》：「一、总体情况」给境内那一半、
        「二、主要特点 2.入境旅游增长强劲…」给入境那一半）；②**官方自己点明了测算办法**
        （同稿：「根据省文化广电和旅游厅**手机信令旅游大数据监测**…全域旅游综合收入…」）。

        ⚠️ 这道闸门**只守「词有歧义」的那一族**。
        """
        parallel = ("单列", "分列", "另列", "两个并列指标", "两项并列")
        how = ("信令", "短信抽样调查", "人均花费")
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "入境",
                    note,
                    f"{city.get('name')} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没点名入境那半：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in parallel) or any(k in note for k in how),
                    f"{city.get('name')} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没给出官方把另一半单列的证据、也没给出官方自己的测算办法"
                    f"（{note[:70]!r}）",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_two_look_alike_names_are_told_apart(self) -> None:
        """同一格里若同时提到「全域旅游统计」与「全域旅游综合收入」，**必须把两者分清**。

        ⭐ **这道闸门是 2026-12-21 那一轮之二加的**：那一轮查出了一处**必须更正的说法**——
        **「全域旅游统计」＝全域旅游*产业*统计**（测旅游产业增加值、防统计对象漏统），
        **「全域旅游综合收入」＝手机信令＋短信抽样的大数据监测**（在《浙江省旅游统计
        调查制度》里一次都没出现过）——**两个名字长得很像，但不是一套东西**。
        ⚠️ **2026-12-21 那一轮之三补上了一句**：这一族**另有**一部制度——《浙江省旅游大数据
        监测制度》（浙统制〔2022〕1号），那部制度里的指标名是「全域客流」「国内旅游收入」，
        **不是**「全域旅游人数」「全域旅游综合收入」——**两套叫法指的是同一件事**。

        ⚠️ 上一轮的注记把 21 号文说成「这一族口径的源头文件」，那是错的：21 号文是
        「全域旅游统计」这个**制度**的工作部署文件（**全文公开渠道不可得**，只能据
        武义询标书与云和办法转引），**不是「全域旅游综合收入」这个指标的源头文件**。
        """
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if "全域旅游统计" not in note or "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("产业统计", "增加值", "不是一回事")),
                    f"{city.get('name')} 的 {key} 同时提到「全域旅游统计」与「全域旅游综合收入」，"
                    f"却没把两者分清——**它们不是一套东西**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_a_self_made_indicator_must_point_at_the_system_it_stands_on(self) -> None:
        """拿「全域旅游综合收入」当口径依据的格子，**必须指出它站在哪部制度上**。

        ⭐ **这道闸门是 2026-12-21 那一轮之三加的**，因为那一轮查到了这一族的**制度依据**：
        省统计局「统计制度／国家（地方）制度」栏目 2022-01-18 发布的《**浙江省旅游大数据
        监测制度主要内容**（省文旅厅）》——**一份经省统计局审批的省级部门统计调查项目**
        （《2022年1-3月经批准的省级部门统计调查项目目录》第2行：「省文旅厅｜浙江省旅游
        大数据监测制度｜浙统制〔2022〕1号｜2025年1月」；2025 年 1 月到期，内容并进
        《浙江省文化和旅游统计调查制度》浙统制〔2025〕4号，至 2028 年 1 月）。
        ⭐ 那部制度里的指标名是「**全域客流**」「**国内旅游收入**」，逐字「**监测对象为
        来浙旅游的国内游客**」——**制度层就把入境排除在外**。

        ⚠️ 所以「这个词在制度里一次都没出现过」这句话**只对《浙江省旅游统计调查制度》
        成立**——这一族**另有**一部制度。**不许让读者以为它是个没有制度依据的野生词。**
        """
        anchors = ("大数据监测制度", "全域客流", "国内旅游收入")
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                # ⭐ **用「全域客流」当触发器，不用「全域旅游综合收入」**——
                # 后者是**各省都在用的自创系列词**，别的省提到它常常是在**对比**
                # 浙江这一族，不是自称（看主语判口径）。「全域客流」是这一族在
                # **制度层**独有的名字，只有真在这一族里的格子才会写它。
                if "全域客流" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in anchors),
                    f"{city.get('name')} 的 {key} 写到了这一族的制度层指标名「全域客流」，"
                    f"却没指出它站在哪部统计调查制度上"
                    f"（这一族的制度依据是《浙江省旅游大数据监测制度》）：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("国内游客", "入境")),
                    f"{city.get('name')} 的 {key} 写到了这一族的制度层指标名「全域客流」，"
                    f"却没写明它的**监测对象**——这一族的监测对象是「来浙旅游的国内游客」，"
                    f"**入境那半在制度层就被排除了**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_system_name_and_the_release_name_are_not_swapped(self) -> None:
        """制度里的叫法与发布里的叫法**不是同一个字面**，两样都出现时必须点明是同一件事。

        ⭐ **这一轮撞上了一个新的「长得像的名字」，而且方向跟上一道闸门相反**：
        这一族的事实在**制度里叫**「全域客流」「国内旅游收入」，在**发布稿里叫**「全域
        旅游人数」「全域旅游综合收入」。⚠️ **看着像两个指标，其实是一件事的两套叫法**
        （制度说测什么，发布说叫什么）——注记里**必须点明这一点**，否则读者会以为某个市
        有两个不同的全域旅游指标。

        ⭐ **两组「长得像的名字」，方向相反，分清了档案才不乱**：
        * 「全域旅游统计」 vs 「全域旅游综合收入」——**不是一回事**（全域旅游*产业*统计
          测的是旅游产业增加值 vs 信令＋短信这套大数据监测）；见上一道闸门；
        * 「全域客流」 vs 「全域旅游人数」——**是同一回事**（制度叫法 vs 发布叫法）；
          这道闸门守的就是它。
        """
        # ⭐ **触发器是「全域客流」**——这一族在**制度层**独有的名字。**不能拿
        # 「全域旅游综合收入」当触发器**：那是各省都在用的自创系列词，别的省提到它
        # 常常是在**对比**浙江这一族，不是自称（看主语判口径）。
        system_side = ("全域客流",)
        release_side = ("全域旅游人数", "全域旅游综合收入")
        telling = ("同一件事", "两套叫法", "同一个东西", "分别叫", "不是两个指标")
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if not (
                    any(k in note for k in system_side)
                    and any(k in note for k in release_side)
                ):
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in telling),
                    f"{city.get('name')} 的 {key} 同时写了制度里的叫法与发布里的叫法，"
                    f"却没点明它们是**同一件事的两套叫法**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_monitoring_object_must_say_where_hkmacao_taiwan_goes(self) -> None:
        """「监测对象＝国内游客」的格子，**必须写明港澳台算哪一半**。

        ⭐ **这道闸门是 2026-12-22 那一轮加的**，因为那一轮填上了一个**真实的口径
        缝隙**：这一族的监测对象写的是「来浙旅游的**国内游客**」，而《大数据监测制度》
        全篇「港澳台」**0 次**——**「国内游客」含不含港澳台，制度文本回答不了**。
        ⭐⭐⭐ **答案在《浙江省旅游统计调查制度》2018-05-30 版 72 页全文的 59 个主要指标
        解释里**，逐字：「**入境游客**：…**外国人、港澳台同胞**等游客(即入境旅游人数)」
        ／「**国内游客**：…**中国(大陆)居民**」／「判定一个游客是国际游客、还是国内游客，
        **不是根据这个游客的国籍，而是根据他的常住国或常住地而定**」——
        ⭐ **港澳台同胞算入境、不算国内**。

        ⭐ 所以「监测对象＝国内游客」**既不含入境、也不含港澳台**；⭐ **这一族把境内那半
        与入境那半相加，不会把港澳台算两遍**——**这一格如果没有这句话，读的人无从知道
        两个操作数在身份口径上分不分得开**。
        """
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if "监测对象" not in note or "国内游客" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "港澳台",
                    note,
                    f"{city.get('name')} 的 {key} 拿「来浙旅游的国内游客」当监测对象，"
                    f"却没写明**港澳台算哪一半**——官方定义是「港澳台同胞算入境、"
                    f"不算国内」：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_headcount_must_say_it_is_deduplicated(self) -> None:
        """「全域旅游人数」与「接待…人次」放在一起时，**必须出现「去重」**。

        ⭐ **这道闸门是 2026-12-22 那一轮加的**，因为那一轮撞到了官方自己写的
        「去重后」三个字（温州市文化广电旅游局 2026-02-25 稿逐字）：「温州市各县（市、区）
        **合计接待游客1262.8万人次**、接待过夜游客591.2万人次，**去重后全域旅游人数
        719万人次**」——⭐ **官方明写「去重后」**：**各县接待人次不能相加当全域旅游人数**。

        ⭐ **这是「加法验口径」的一条反例**：数都出自官方稿，但**接待人次与全域人数不是
        同一口径**，中间隔着一个去重。注记里两个数并排却不写「去重」，读者一加就错。
        """
        checked = 0
        for city in _cities():
            for key in (FULL, DOMESTIC):
                rec = _rec(city, key)
                if rec is None:
                    continue
                note = _full(rec)
                if "全域旅游人数" not in note or "接待" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "去重",
                    note,
                    f"{city.get('name')} 的 {key} 把「全域旅游人数」与「接待…人次」放在一起，"
                    f"却没写**去重**——官方明写「去重后全域旅游人数」，"
                    f"**各县接待人次不能相加当全域旅游人数**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_rank_never_mixes_two_calibers(self) -> None:
        """名次只能在同一口径、同一年的城市里排。

        这一层最隐蔽的错是：每个数都对，名次是假的。全口径的城市和国内口径的
        城市排在一条线上，读者比的是两件事。所以名次必须**分组**排，而分组键
        （指标 + 年份 + 口径）必须真的被用上——这一格就是守着这件事的。
        """
        groups: dict[tuple, list[dict]] = {}
        for city in _cities():
            group_key = tuple((city.get("yield_group") or {}).get("tourism") or ())
            value = (city.get("yields") or {}).get("tourism")
            if value is None:
                continue
            self.assertEqual(len(group_key), 3, f"{city['name']} 的旅游分组键不完整：{group_key}")
            metric, year, caliber = group_key
            self.assertIn(metric, (FULL, DOMESTIC), f"{city['name']} 的分组键里的指标不对")
            self.assertIn(caliber, ("全口径", "国内口径"), f"{city['name']} 的口径没登记")
            # 分组键里的那一格，得真是这座城有数的那一格。
            source = _rec(city, metric)
            self.assertIsNotNone(source, f"{city['name']} 的分组键指向一个空着的格子")
            self.assertEqual(source.get("year"), year, f"{city['name']} 的分组键里的年份与那一格不一致")
            self.assertAlmostEqual(
                float(source["value"]), float(value), places=6,
                msg=f"{city['name']} 的旅游产出与它那一格对不上",
            )
            groups.setdefault(group_key, []).append(city)

        for key, members in groups.items():
            where = f"分组 {key}"
            ranks = [(m.get("ranks") or {}).get("tourism") for m in members]
            if len(members) == 1:
                # 组里只有一座城——没有可比的对象，不给名次。
                self.assertIsNone(
                    ranks[0], f"{where} 只有一座城却给了名次：{ranks[0]!r}"
                )
                continue
            sizes = {r.get("of") for r in ranks if r}
            self.assertEqual(sizes, {len(members)}, f"{where} 的名次基数不对：{sizes}")
            order = sorted(r.get("rank") for r in ranks if r)
            self.assertEqual(
                order, list(range(1, len(members) + 1)), f"{where} 的名次不是 1..{len(members)}"
            )

        # 两个口径必须真的分成两组，不能共用名次。
        by_caliber: dict[str, set] = {}
        for key in groups:
            by_caliber.setdefault(key[2], set()).add(key[0])
        self.assertEqual(
            sorted(by_caliber), ["全口径", "国内口径"],
            f"这一层出现的口径不对：{sorted(by_caliber)}",
        )
        self.assertEqual(by_caliber["全口径"], {FULL}, "全口径那一组里混进了别的指标")
        self.assertEqual(by_caliber["国内口径"], {DOMESTIC}, "国内口径那一组里混进了别的指标")

    def test_the_yield_says_which_caliber_it_is(self) -> None:
        """产出那一格（文明属性里的「旅游」）取的是哪一格，写在说明里。

        只报国内口径的城市（天津、沈阳、合肥…）没有全口径的数，它们的产出取的是
        国内那一格——格子上要写明，否则读者以为那 27 座城与这 10 座城是一回事。
        """
        checked = 0
        for city in _cities():
            value = (city.get("yields") or {}).get("tourism")
            if value is None:
                continue
            checked += 1
            note = (city.get("yield_notes") or {}).get("tourism") or ""
            self.assertTrue(note, f"{city['name']} 的旅游产出没有说明")
            key = tuple((city.get("yield_group") or {}).get("tourism") or ())
            caliber = key[2] if len(key) > 2 else ""
            self.assertIn(
                caliber,
                note,
                f"{city['name']} 的旅游产出说明里没有说它是哪一口径（{caliber}）：{note[:60]!r}",
            )
            self.assertIn("名次", note, f"{city['name']} 的旅游产出说明里没说不与别的口径混排")
        self.assertGreaterEqual(checked, 30, "产出那一格几乎没有数，这道闸门没在干活")

    def test_a_city_without_the_full_caliber_says_why(self) -> None:
        """没有全口径的城市，空着的格子要说得清为什么。

        这 10 座城（天津、沈阳、合肥…）报的是国内那一半——理由写在档案里，
        读者在界面上看得见「未获取：……」，而不是一个光秃秃的空格。
        """
        without = [c for c in _cities() if _rec(c, FULL) is None]
        self.assertGreaterEqual(len(without), 5, "没有全口径的城市太少，这道闸门没在干活")
        for city in without:
            reason = (city.get("gaps") or {}).get(FULL)
            self.assertTrue(reason, f"{city['name']} 的全口径那一格空着，却没写理由")
            self.assertGreater(len(reason), 20, f"{city['name']} 的理由太短，说不清")


if __name__ == "__main__":
    unittest.main()

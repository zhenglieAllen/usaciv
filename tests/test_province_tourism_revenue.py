"""省那一层的「旅游收入」。

这一层**有两个口径**，原来混在一格里排着名次：

* **全口径**（`tourism_revenue`）——含入境游客的花费。地图「旅游」图层画的就是
  这一格：各省报的词不一样（「旅游总花费」「旅游业总收入」「国内外游客总花费」
  「游客旅游总花费」……），但**都是含入境的那一整个**。
* **国内口径**（`tourism_revenue_domestic`）——只算国内游客的花费。上海报的是
  「国内旅游收入 5666.81 亿元」，国际那一半另记在「国际旅游收入 148.35 亿美元」
  里；把这两类排在一条线上，比的是两件事。

所以这一层的名次只按**全口径**那一格排，地图也只画那一格；国内口径另存一格，
在档案里看得见，但不与全口径混在一起比。

这一组测试守的就是这件事：地图画的那一格必须是**同一把尺子、同一时点**，名次
不许混两格，两格的数不许互相矛盾（全口径不可能小于国内那一半）。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipeline.core.stats import METRIC_LABELS
from pipeline.core.verify import _expression

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

FULL = "tourism_revenue"
DOMESTIC = "tourism_revenue_domestic"

#: 出处必须点名一个官方发布渠道。
#:
#: 「机关报」「日报」也在名单里：省委机关报（贵州日报、云南日报、宁夏日报……）
#: 是官方发布渠道，仓库里早有先例（宁夏那一格取的是宁夏日报数字报上刊的
#: 统计公报），这一层有些绝对额只在党报上发布（贵州的 9320.26 亿元）。
OFFICIAL = re.compile(
    r"统计局|人民政府|政府网|政府工作报告|发展改革|文化和旅游|文化广电|委员会|地方志"
    r"|新闻办|商务局|机关报|日报"
)

def _operands(note: str):
    """注记里写下的算式：算出来的数、每一项、运算符，以及那一段文字。

    「= 甲 + 乙」（重庆、甘肃：国内那一半 ＋ 入境那一半）与「= 甲 − 乙」
    （黑龙江、福建：全口径 − 入境那一半）都是同一句承诺——「这一格是人工算出来
    的」，只是方向不同。**项数也不限两个**：哪几项加起来是这一格，注记里就写
    哪几项。

    ⚠️ **贵州那一格一度让人以为要靠「九个市州相加」才算出来——不是。** 那一格
    是《贵州统计年鉴2026》表18-1 印的数；而九个市州的数相加**不等于**全省
    （人次多 11.34%、花费多 2.11%，2024 年同向同量级——市州的人次被重复计，
    省里那一格是去重后的口径）。详见 `docs/CHINACIV_ROADMAP.md` 那一轮。

    解析器只有一份，在 `pipeline/core/verify.py` 里（闸门与 `verify` 用同一套）。
    """
    parsed = _expression(note)
    if parsed is None:
        return None
    nums, signs, hit = parsed
    got = nums[0]
    for sign, num in zip(signs, nums[1:]):
        got = got + num if sign == "+" else got - num
    return got, nums, signs, hit


#: 一个**钱数**。人次是人的个数，花费是钱，两回事——这一层最常见的错就是把
#: 「接待入境游客 114.6 万人次」当成入境那一半的花费。
MONEY = re.compile(r"[0-9]+(?:\.[0-9]+)?\s*(?:万亿元|亿元|亿美元|万美元|万元|元)")

#: 「人次」被写成了钱——「接待入境游客 114.6 万人次（合 114.6 亿元）」这种。
#: 读者按注记一算，「入境那半」就成了 114.6 元。
BAD_UNIT = re.compile(r"[0-9.]+\s*万人次[^。；]{0,8}(?:亿元|万元|美元|元)")

#: 区间数与下界：**不能**拿来拼出一个「全年数」。
#:
#: 「上半年 9125.05 亿元」「前三季度 1.27 万亿元」「1—8 月 2.6 亿美元」是区间；
#: 「超 8243 亿元」「预计突破万亿元」「将达」是下界。两者都不是全年定稿，
#: 加起来也不是全年数。
PARTIAL = re.compile(
    r"上半年|前三季度|前三个季度|前八个月|前8个月|前11个月|前十一个月"
    r"|1\s*[-—－~至]\s*(?:8|9|10|11)\s*月"
    r"|预计|将达|超\s*[0-9]|超过\s*[0-9]|突破\s*[0-9]"
)

#: 国家统计局《中华人民共和国2025年国民经济和社会发展统计公报》：「全年人民币
#: 平均汇率为1美元兑7.1429元人民币」——折美元那半时用它。
USD_RATE_2025 = 7.1429

#: 2025 年**把入境那半的花费单独给了**的那些省：出处、原文、金额、币种。
#:
#: 两格都有数的省，「全口径 − 国内那一半」应当**正好是这一半**——对不上，说明某一格
#: 抄错了口径，或两格根本不是同一件事。31 个省里现在有 **15 个省**给出了入境那半的
#: 花费（9 个在《统计公报》里，另 6 个在文旅厅的发布、人大建议答复、新闻办发布会、
#: 省年鉴的表里），所以这道闸门守的是那 15 个省；其余 16 个省只给国内那一半或只给
#: 增速——**它们那一格之所以空着，缺的就是这个钱数**。
INBOUND_SPEND = {
    "110000": (
        "北京市统计局 国家统计局北京调查总队《北京市2025年国民经济和社会发展统计公报》",
        "接待入境游客548.0万人次，增长39.0%，入境游客总花费70.8亿美元，增长44.3%",
        70.8, "亿美元",
    ),
    "310000": (
        "上海市统计局 国家统计局上海调查总队《上海市2025年国民经济和社会发展统计公报》",
        "全年国际旅游收入148.35亿美元，增长33.8%",
        148.35, "亿美元",
    ),
    "320000": (
        "江苏省统计局 国家统计局江苏调查总队《江苏省2025年国民经济和社会发展统计公报》",
        "旅游外汇收入42.2亿美元，增长24.3%",
        42.2, "亿美元",
    ),
    "430000": (
        "湖南省统计局 国家统计局湖南调查总队《湖南省2025年国民经济和社会发展统计公报》",
        "入境游客总花费14.1亿美元，增长25.5%",
        14.1, "亿美元",
    ),
    "500000": (
        "重庆市文化和旅游发展委员会《2025年重庆市旅游业统计公报》",
        "实现入境游客花费24.83亿美元，同比增长93.0%",
        24.83, "亿美元",
    ),
    "540000": (
        "西藏自治区统计局 国家统计局西藏调查总队《西藏自治区2025年国民经济和社会发展统计公报》",
        "其中，国际旅游收入18547万美元，增长22.9%",
        18547, "万美元",
    ),
    "620000": (
        "甘肃省统计局 国家统计局甘肃调查总队《甘肃省2025年国民经济和社会发展统计公报》",
        "国际旅游外汇收入1.77亿美元，增长80.3%",
        1.77, "亿美元",
    ),
    "630000": (
        "青海省统计局 国家统计局青海调查总队《青海省2025年国民经济和社会发展统计公报》",
        "国际旅游收入2.00亿元，增长1.1倍",
        2.0, "亿元人民币",
    ),
    "650000": (
        "新疆维吾尔自治区统计局 国家统计局新疆调查总队"
        "《新疆维吾尔自治区2025年国民经济和社会发展统计公报》",
        "国际旅游收入20.65亿美元，增长6.2%",
        20.65, "亿美元",
    ),
    # 黑龙江也不在《统计公报》里：全口径出自省文旅厅，入境那半出自省政府
    # 新闻办转发的那场旅发大会新闻发布会（省文旅厅副厅长发布）——**直接就是
    # 人民币**，不必折美元。
    "230000": (
        "黑龙江省人民政府网《释放旅发红利、优化文旅服务 黑龙江入境旅游量质齐升》"
        "（2026-07-01，报道 2026-06-30 第八届黑龙江省旅游产业发展大会新闻发布会上"
        "省文旅厅的发布）",
        "2025年，黑龙江省接待入境游客177.4万人次，同比增长47.8%，实现入境旅游收入191.9亿元，同比增长52.3%",
        191.9, "亿元人民币",
    ),
    # 海南与福建的入境那半也不在《统计公报》里：海南是省旅文厅的统计表
    # （「入境游客总花费」一行，单位万美元），福建是省文旅厅人大建议答复
    # （「入境游客旅游花费65.61亿美元」）。两处都是全年定稿。
    "460000": (
        "海南省旅游和文化广电体育厅《2025年12月旅游统计》（2026-01-16，"
        "「全省旅游接待情况表」）",
        "（二）入境游客总花费（万美元） 14140.02 63.1 101045.88 62.8",
        101045.88, "万美元",
    ),
    "350000": (
        "福建省文化和旅游厅《关于省十四届人大四次会议第1607号建议的答复》"
        "（闽文旅建议〔2026〕108号，2026-05-22）",
        "2025年，全省接待入境旅游人数555.25万人次、比上年增长51.2%，"
        "入境游客旅游花费65.61亿美元、同比增长63.2%，位于全国前列",
        65.61, "亿美元",
    ),
    # 陕西不在《统计公报》里——入境那半出自省人大常委会的《旅游法》《旅游
    # 条例》执法检查报告（陕西省人民政府网转载《陕西日报》2026-11-25），
    # 而且**这一半直接就是人民币**，不必折美元。
    "610000": (
        "陕西省人民代表大会常务委员会第二十六次会议听取的省人大常委会执法检查组"
        "《关于检查《中华人民共和国旅游法》《陕西省旅游条例》实施情况的报告》"
        "（2026-11-23，陕西省人民政府网转载《陕西日报》2026-11-25）",
        "接待入境游客92.67万人次、总花费100.56亿元",
        100.56, "亿元人民币",
    ),
    # 贵州也不在《统计公报》里——**官方从不把境内与入境分列**：省《统计公报》、
    # 省文旅厅的发布、省委机关报的专栏都只给合计或只给增速。唯一分开列着的
    # 是《贵州统计年鉴2026》表18-1「旅游业」（贵州省统计局宏观数据库在线版）：
    # 「旅游总花费 9320.26｜入境旅游花费 42719.80 万美元｜国内旅游花费 9289.9」。
    # **这一格是读图转录的**——年鉴的表是图片，没有文字层。
    "520000": (
        "贵州省统计局《贵州统计年鉴2026》表18-1「旅游业」（贵州宏观数据库在线版）",
        "入境旅游花费（万美元）42719.80",
        42719.80, "万美元",
    ),
    # 广东也不在《统计公报》里——省《统计公报》是矢量 PDF，正文里**一个旅游数字
    # 都没有**；入境那半出自《广东统计年鉴2026》表17-1「国际旅游收入 2132.90」
    # （单位就是亿元，不必折美元），而省发改委 2026-02-06 发布会、广东省文旅厅
    # 2026-05-19「5·19 中国旅游日」主会场发布、文化和旅游部官网 2026-06-04
    # 《广东入境游市场增长动能持续释放》都写的「旅游外汇收入 2132.9 亿元」——
    # **一个数，四个出处，人民币**。
    # 浙江那一格是**人工加总**出来的（官方从未发布合计数）：境内游客那一半
    # 12179.5 亿元（＝「全域旅游综合收入」，信令＋短信抽样那一族，**不含入境那半**）
    # ＋ 入境那半 42.9 亿美元（同一份报告）按 7.1429 折 306.4 ＝ 12485.9 亿元。
    # 「两格相减 = 入境那半」在这里是**人工加总的自我核对**：306.4 = 42.9 × 7.1429。
    "330000": (
        "浙江省文化广电和旅游厅《2025年浙江省旅游经济报告》"
        "（2026-02-28 发布；央广网 2026-03-02 报道）",
        "实现国际旅游收入42.9亿美元，同比增长27.5%",
        42.9, "亿美元",
    ),
    "440000": (
        "广东省统计局《广东统计年鉴2026》表17-1「住宿、餐饮业、旅游主要指标」"
        "（广东省发展改革委 2026-02-06 发布会、广东省文化和旅游厅 2026-05-19"
        "「5·19 中国旅游日」主会场发布、文化和旅游部官网 2026-06-04"
        "《广东入境游市场增长动能持续释放》三处发布同一个数）",
        "旅游外汇收入 2132.9 亿元",
        2132.9, "亿元人民币",
    ),
}


def _inbound_cny(amount: float, unit: str) -> float:
    """公报里那半，成人民币（亿元）。"""
    if unit == "亿元人民币":
        return amount
    if unit == "万美元":
        return amount * USD_RATE_2025 / 10000
    return amount * USD_RATE_2025


def _provinces() -> list[dict]:
    doc = json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.get("provinces", doc).values())


def _lenses() -> list[dict]:
    return json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]


class ProvinceTourismRevenueTest(unittest.TestCase):
    """省档案里「旅游收入」这一层的不变量。"""

    def test_the_map_layer_draws_one_caliber_and_one_year(self) -> None:
        """地图「旅游」图层画的那一格，必须是一把尺子、一个时点。

        这一层原先是「17 个省排一条线」——4 个省停在 2024 年，还有 4 个省报的是
        只算国内的那一半。混着铺在一条色带上，颜色不可比。
        """
        lens = next(l for l in _lenses() if l["id"] == "tourism")
        self.assertEqual(lens.get("metric"), FULL, "地图画的这一格变了——它必须是全口径那一格")
        years = {
            rec.get("year")
            for p in _provinces()
            for rec in [(p.get("metrics") or {}).get(FULL)]
            if isinstance(rec, dict) and rec.get("value") is not None
        }
        self.assertEqual(len(years), 1, f"地图那一格里混了年份：{sorted(years)}")
        self.assertGreater(len(years), 0, "地图那一格一个数都没有")

    def test_the_rank_never_mixes_the_two_cells(self) -> None:
        """名次只按全口径那一格排——国内口径另存一格，不参与。

        一座城可以两格都有数（上海：全口径 6723.65、国内 5666.81），但它排的
        是全口径那个；只报了国内那一半的省（天津、河北、内蒙古）根本不参与。
        """
        provinces = _provinces()
        full_count = sum(
            1
            for p in provinces
            if ((p.get("metrics") or {}).get(FULL) or {}).get("value") is not None
        )
        ranked = [p for p in provinces if (p.get("ranks") or {}).get("tourism")]
        self.assertGreaterEqual(len(ranked), 10, "名次几乎没有了，这道闸门没在干活")
        for p in ranked:
            full = (p.get("metrics") or {}).get(FULL) or {}
            self.assertIsNotNone(full.get("value"), f"{p['name']} 参与了名次，可它那一格是空的")
            self.assertAlmostEqual(
                float(p["ranks"]["tourism"]["value"]),
                float(full["value"]),
                places=4,
                msg=f"{p['name']} 的名次用的不是全口径那个数",
            )
        of = {p["ranks"]["tourism"]["of"] for p in ranked}
        self.assertEqual(of, {full_count}, "名次的分母与全口径那一格里的省数不符")

    def test_the_full_caliber_is_never_smaller_than_the_domestic_half(self) -> None:
        """全口径含入境，**不可能**比只算国内的那一半还小。

        同一省同一年两格都有数时，比一下——若反了，说明某一格抄错了口径。
        """
        both = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            full = m.get(FULL) or {}
            dom = m.get(DOMESTIC) or {}
            if not (isinstance(full, dict) and isinstance(dom, dict)):
                continue
            if full.get("value") is None or dom.get("value") is None:
                continue
            both += 1
            self.assertGreaterEqual(
                float(full["value"]),
                float(dom["value"]),
                f"{p['name']} 的全口径（{full['value']}）比国内那一半（{dom['value']}）还小",
            )
        self.assertGreaterEqual(both, 5, "两格都有数的省太少了，这道闸门没在干活")

    def test_the_two_cells_differ_by_exactly_the_inbound_half(self) -> None:
        """两格都有数的省：「全口径 − 国内那一半」就是入境那半。

        9 个省 2025 年的《统计公报》把入境那半的花费单独给了（人民币或美元）——
        两格相减应当与它对得上（美元按国家统计局 2025 年的平均汇率 7.1429 折成
        人民币，容差 1%）。差得多，就说明某一格抄错了口径，或两格根本不是同一件事。
        """
        checked = 0
        for p in _provinces():
            code = str(p.get("fips") or p.get("code"))
            if code not in INBOUND_SPEND:
                continue
            m = p.get("metrics") or {}
            full = m.get(FULL) or {}
            dom = m.get(DOMESTIC) or {}
            if full.get("value") is None:
                continue
            _src, quote, amount, unit = INBOUND_SPEND[code]
            cny = _inbound_cny(amount, unit)
            if dom.get("value") is None:
                # 只有全口径那一格：入境那半不能比它还多。
                self.assertLess(
                    cny, float(full["value"]), f"{p.get('name')} 的入境那半比全口径还大"
                )
                continue
            checked += 1
            implied = float(full["value"]) - float(dom["value"])
            self.assertAlmostEqual(
                implied,
                cny,
                delta=cny * 0.01,
                msg=f"{p.get('name')}：全口径 {full['value']} − 国内 {dom['value']} = "
                f"{implied:.2f}，而公报说入境那半是 {cny:.2f} 亿元（原文：{quote[:40]}…）",
            )
        self.assertGreaterEqual(checked, 5, "能这样两两对上的省太少了，这道闸门没在干活")

    def test_the_domestic_cell_always_says_it_is_the_domestic_half(self) -> None:
        """国内口径那一格，每一格都要说得出它是国内那一半。"""
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(DOMESTIC)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "国内", note, f"{p['name']} 的国内口径那一格没说清它是国内那一半：{note[:60]!r}"
            )
        self.assertGreaterEqual(checked, 5, "国内口径那一格几乎是空的，这道闸门没在干活")

    def test_the_domestic_cell_names_the_half_it_leaves_out(self) -> None:
        """国内口径那一格，注记里必须点名它**排除掉的那一半**——「入境」两个字。

        这一层原来只有一道「说了『国内』没有」的闸门：国内那一半说清了，可**被
        排除掉的另一半一个字都没提**。读者在悬停里看到「国内旅游花费 618.12
        亿元」，无从知道还有个入境的那一半被扣在外头——而这一层最重要的名次
        （全口径那一格）恰恰是含入境的那一整个。

        2026-12-21 那一轮补上这道闸门的时候，一口气改了六个省（京苏湘藏青新）
        的注记——它们的注记原本只有机器读出的那一句引文。

        ⭐ 判据是「入境」两个字，**不要求写法统一**：各省各报各的，官方怎么写
        怎么说（江苏写「国内旅游收入」、新疆写「国内旅游花费」）。
        """
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(DOMESTIC)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "入境",
                note,
                f"{p['name']} 的国内口径那一格没说清它**排除掉的**是哪一半：{note[:70]!r}",
            )
        self.assertGreaterEqual(checked, 20, "国内口径那一格几乎是空的，这道闸门没在干活")

    def test_a_self_made_caliber_word_needs_a_measurement_basis(self) -> None:
        """拿「全域旅游综合收入」这种**自创系列的词**当口径依据的格子，
        必须给出官方**怎么调查的**根据——只凭这个词定口径，不作数。

        ⭐ **这道闸门是 2026-12-21 那一轮加的**，因为那天查到了这件事的根：
        **「口径词能不能判口径，取决于那个词是不是全国制度的词。」**
        「旅游总收入」「旅游总花费」是那套制度的词（含入境）；而浙江的
        「全域旅游综合收入」是浙江**自创**的一套监测（手机信令测人数＋短信抽样
        调查测花费），**它含不含入境，官方从来没有写过一句话**——查采购文件才
        查出来：入境那半在浙江是**另一个项目**（口岸现场抽样＋住宿单位/旅行社
        抽样，测「来浙入境游客人均天花费」），而「全域旅游综合收入」是短信调查
        测算的。

        ⭐ **所以注记里必须写出「官方怎么调查的」**（抽样调查／采购需求／
        统计调查制度／官方分列的表／客源分解穷尽）——这才是能复查的东西，
        一个词不是。
        """
        basis = ("抽样调查", "短信调查", "采购", "统计调查制度", "分列", "客源分解")
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(b in note for b in basis),
                    f"{p['name']} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没写官方是怎么调查的（{note[:70]!r}）",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_a_self_made_indicator_needs_the_official_parallel_evidence(self) -> None:
        """拿「全域旅游综合收入」这个**自创系列词**当口径依据的格子，必须再给出
        两样东西：①**官方自己把另一半单列**的证据，或②**官方自己的测算办法**——
        **一个词不是证据，办法才是。**

        ⭐ **这道闸门是 2026-12-21 那一轮之二加的**，因为那一轮查到了这个指标在**制度层**
        的位置：⭐ **「全域旅游综合收入」这个指标名，在《浙江省旅游统计调查制度》里一次都没
        出现过**——2018-05-30 版**72 页全文**里「全域」**0 次**、「综合收入」**0 次**，
        **59 个主要指标解释里没有它**；2024-03-28 版《主要内容》把「旅游消费结构调查」
        与「入境游客抽样调查」列为**两项并列的调查**。
        ⭐ **也就是说：它不是那部统计调查制度里的指标，是手机信令＋短信抽样那套大数据监测的
        产物**——**所以「这个词属于哪一族」只能靠官方自己怎么发布来判断，不能靠制度名
        去找**。
        ⚠️ **2026-12-21 那一轮之三补上了一句**：这一族**另有**一部制度——《浙江省旅游大数据
        监测制度》（浙统制〔2022〕1号）——那部制度里的指标名是「全域客流」「国内旅游收入」，
        **不是**「全域旅游人数」「全域旅游综合收入」。所以「制度里没有它」这句话**只对
        《浙江省旅游统计调查制度》成立**，见下面那道闸门。

        ⭐ 而官方发布层的证据有两条（这一轮补上的）：
        * **官方把入境那半分列在另一段**（省文旅厅发布稿：「一、总体情况」给境内那一半、
          「入境游方面，根据抽样调查推算…」给入境那一半）；
        * **官方自己点明了测算办法**（同稿：「根据**手机信令大数据监测**…全域旅游人数…
          根据**短信抽样调查测算**…旅游综合收入…」）。

        ⚠️ 这道闸门**只守「词有歧义」的那一族**：别的词（旅游总收入、旅游总花费）是
        全国制度的词，制度里查得到；**只有自创系列的词才需要额外的证据**。
        """
        parallel = ("单列", "分列", "另列", "两个并列指标", "两项并列")
        how = ("信令", "短信抽样调查", "人均花费")
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "入境",
                    note,
                    f"{p['name']} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没点名入境那半：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in parallel) or any(k in note for k in how),
                    f"{p['name']} 的 {key} 拿「全域旅游综合收入」当口径依据，"
                    f"却没给出官方把另一半单列的证据、也没给出官方自己的测算办法"
                    f"（{note[:70]!r}）",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_two_look_alike_names_are_told_apart(self) -> None:
        """同一格里若同时提到「全域旅游统计」与「全域旅游综合收入」，**必须把两者分清**。

        ⭐ **这道闸门是 2026-12-21 那一轮之二加的**，因为那一轮查出了一处**必须更正的说法**：
        **「全域旅游统计」与「全域旅游综合收入」不是一回事，名字长得很像而已。**
        * 「全域旅游统计」＝**全域旅游产业统计**——测**旅游产业增加值**、防**统计对象漏统**
          （省统计局 2017 三篇稿：「五个统一」；「旅游消费结构调查是推算涉旅行业旅游消费
          比例、**测算旅游产业增加值**的一项基础性工作」）；
        * 「全域旅游综合收入」＝**手机信令＋短信抽样的大数据监测**——**在统计调查制度里
          一次都没出现过**（2018 版 72 页全文：「全域」0 次、「综合收入」0 次）。

        ⚠️ **上一轮的注记把 21 号文说成「这一族口径的源头文件」——那是错的**，那一轮已经
        改成「21 号文是『全域旅游统计』这个**制度**的工作部署文件，不是『全域旅游综合
        收入』这个**指标**的源头文件」（21 号文全文公开渠道不可得，只能据武义询标书与
        云和办法转引）。

        所以：两个名字同处一格时，必须出现「产业统计」「增加值」或「不是一回事」这类
        分清的话——**不许让读者以为它们是一套东西**。
        """
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游统计" not in note or "全域旅游综合收入" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("产业统计", "增加值", "不是一回事")),
                    f"{p['name']} 的 {key} 同时提到「全域旅游统计」与「全域旅游综合收入」，"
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
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                # ⭐ **用「全域客流」当触发器，不用「全域旅游综合收入」**——
                # 后者是**各省都在用的自创系列词**：湖北那一格就提到它，可是那是
                # **在对比浙江这一族**（「注意别把这一族的词与浙江那一族混起来」：
                # 湖北的「旅游综合收入」含入境，浙江的「全域旅游综合收入」不含入境）。
                # ⭐ **看主语判口径**：「全域客流」是这一族在**制度层**独有的名字，
                # 只有真在这一族里的格子才会写它。
                if "全域客流" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in anchors),
                    f"{p['name']} 的 {key} 写到了这一族的制度层指标名「全域客流」，"
                    f"却没指出它站在哪部统计调查制度上"
                    f"（这一族的制度依据是《浙江省旅游大数据监测制度》）：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("国内游客", "入境")),
                    f"{p['name']} 的 {key} 写到了这一族的制度层指标名「全域客流」，"
                    f"却没写明它的**监测对象**——这一族的监测对象是「来浙旅游的国内游客」，"
                    f"**入境那半在制度层就被排除了**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_system_name_and_the_release_name_are_not_swapped(self) -> None:
        """制度里的叫法与发布里的叫法**不是同一个字面**，两样都出现时必须点明是同一件事。

        ⭐ **这一轮撞上了一个新的「长得像的名字」，而且方向跟上一道闸门相反**：
        这一族的事实在**制度里叫**「全域客流」「国内旅游收入」，在**发布稿里叫**「全域
        旅游人数」「全域旅游综合收入」。⚠️ **看着像两个指标，其实是一件事的两套叫法**
        （制度说测什么，发布说叫什么）——注记里**必须点明这一点**，否则读者会以为浙江
        有两个不同的全域旅游指标。

        ⭐ **两组「长得像的名字」，方向相反，分清了档案才不乱**：
        * 「全域旅游统计」 vs 「全域旅游综合收入」——**不是一回事**（全域旅游*产业*统计
          测的是旅游产业增加值 vs 信令＋短信这套大数据监测）；见上一道闸门；
        * 「全域客流」 vs 「全域旅游人数」——**是同一回事**（制度叫法 vs 发布叫法）；
          这道闸门守的就是它。
        """
        # ⭐ **触发器是「全域客流」**——这一族在**制度层**独有的名字。**不能拿
        # 「全域旅游综合收入」当触发器**：那是各省都在用的自创系列词，湖北那一格
        # 提到它是在**对比**浙江这一族，不是自称（看主语判口径）。
        system_side = ("全域客流",)
        release_side = ("全域旅游人数", "全域旅游综合收入")
        telling = ("同一件事", "两套叫法", "同一个东西", "分别叫", "不是两个指标")
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if not (
                    any(k in note for k in system_side)
                    and any(k in note for k in release_side)
                ):
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in telling),
                    f"{p['name']} 的 {key} 同时写了制度里的叫法与发布里的叫法，"
                    f"却没点明它们是**同一件事的两套叫法**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_two_families_of_similar_names_are_not_mixed(self) -> None:
        """「全域旅游人数／全域旅游综合收入」与「旅游总人数／旅游总花费」**不是一回事**。

        ⭐ **这道闸门是 2026-12-21 那一轮之三加的**，那一轮撞上了**第三组**「长得像的名字」：
        制度体系（国统制〔2024〕65号《全国文化文物和旅游统计调查制度》与浙统制〔2025〕4号
        《浙江省文化和旅游统计调查制度》）那一族的指标叫「**旅游总人数**」「**旅游总花费**」
        ——舟山市文旅局 2026 年度表的表注逐字：「…**月度、季度数据不统计，仅统计年度数据。
        原"旅游总收入"指标在新制度下名为"旅游总花费"**」；丽水市文旅局 2025 年度表用的也
        是「旅游总人数／旅游总花费」。⭐ **而这一族是省文旅厅自办的大数据监测**（手机信令
        ＋短信抽样），月度与假日都出。

        ⚠️ **两套名字都带「旅游…数…花费」，数量级差很多、测法完全不同**（抽样推算 vs
        信令＋短信；只出年度 vs 月度假日）——**混用、相加、互相验证，三样都不许**。
        注记里同时写到这两套名字时，**必须把这一点写出来**。

        ⭐ 三组「长得像的名字」，方向各不相同，分清了档案才不乱：
        * 「全域旅游统计」 vs 「全域旅游综合收入」——**不是一回事**（产业增加值 vs 信令＋短信）；
        * 「全域客流」 vs 「全域旅游人数」——**是同一件事的两套叫法**（制度 vs 发布）；
        * 「旅游总人数／旅游总花费」 vs 「全域旅游人数／全域旅游综合收入」——**不是一回事**
          （制度体系 vs 文旅厅自办监测）；这道闸门守的就是它。
        """
        family_a = ("旅游总人数", "旅游总花费")
        family_b = ("全域旅游人数", "全域旅游综合收入")
        telling = ("不是一回事", "不可混用", "不许混用", "不许相加", "另一套", "两套", "制度体系")
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if not (any(k in note for k in family_a) and any(k in note for k in family_b)):
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in telling),
                    f"{p['name']} 的 {key} 同时写了「旅游总人数／旅游总花费」与"
                    f"「全域旅游人数／全域旅游综合收入」，却没把两套指标体系分清"
                    f"——**它们不是一回事，不许混用、不许相加**：{note[:70]!r}",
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

        ⭐ 所以「监测对象＝国内游客」**既不含入境、也不含港澳台**；⭐ **全口径那一格把
        境内那半与入境那半相加，不会把港澳台算两遍**——**这一格如果没有这句话，读的人
        无从知道两个操作数在身份口径上分不分得开**。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "监测对象" not in note or "国内游客" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "港澳台",
                    note,
                    f"{p['name']} 的 {key} 拿「来浙旅游的国内游客」当监测对象，"
                    f"却没写明**港澳台算哪一半**——官方定义是「港澳台同胞算入境、"
                    f"不算国内」：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_the_classification_must_carry_its_scope_and_its_absence(self) -> None:
        """引用《浙江全域旅游产业统计分类》的格子，**必须给出它的统计范围与「原件不公开」**。

        ⭐ **这道闸门是 2026-12-22 那一轮加的**：那一轮把分类（2019）**原件仍不
        公开**这件事查实了（省统计局「国家（地方）制度」栏目 1088 条、「规定标准」252 条
        全量枚举**零命中**；省文旅厅站检索**零命中**；全省检索 44 条逐条核对无原件），
        ⭐⭐⭐ **但它的统计范围查到了**——官方落地形态是《浙江省旅游消费结构调查方案
        （2020年专项调查）》（省统计局，2019-08-26）里的**表1（消费者 25 个类目）＋表2
        （经营者 70 个类目）＝95 个涉旅类目**，并有**三源交叉验证**（方案表格程序化计数、
        表3「涉及行业代码」去重、2026-08-31 温州市文旅局比选公告逐字）。

        ⭐ 所以注记里**既不能只说「查不到」**（那会低估已经拿到的东西），**也不能只写
        「95 个类目」**（那会让人以为原件公开了）——**两句都要有**。
        """
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游产业统计分类" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("95 个", "95个", "25 ＋ 70", "涉旅行业")),
                    f"{p['name']} 的 {key} 引用了《浙江全域旅游产业统计分类》，"
                    f"却没给出它的**统计范围**——官方落地形态是《旅游消费结构调查方案》的"
                    f"表1（消费者 25 个类目）＋表2（经营者 70 个类目）＝95 个涉旅类目"
                    f"：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("不公开", "未公开", "取不到", "零命中")),
                    f"{p['name']} 的 {key} 引用了《浙江全域旅游产业统计分类》，"
                    f"却没写明**原件不公开**——那份文件在公开渠道查不到，"
                    f"档案引的是它的官方落地形态：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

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
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游人数" not in note or "接待" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "去重",
                    note,
                    f"{p['name']} 的 {key} 把「全域旅游人数」与「接待…人次」放在一起，"
                    f"却没写**去重**——官方明写「去重后全域旅游人数」，"
                    f"**各县接待人次不能相加当全域旅游人数**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 2, "这一族太少了，这道闸门没在干活")

    def test_every_province_says_which_caliber_its_cell_is(self) -> None:
        """格子的悬停说明要说清这一格是哪一口径（构建时算好，前端只负责显示）。"""
        for p in _provinces():
            m = p.get("metrics") or {}
            has_full = (m.get(FULL) or {}).get("value") is not None
            has_dom = (m.get(DOMESTIC) or {}).get("value") is not None
            if not (has_full or has_dom):
                continue
            note = (p.get("yield_notes") or {}).get("tourism")
            self.assertTrue(note, f"{p['name']} 的旅游收入格子没有口径说明")
            self.assertIn("全口径", note, f"{p['name']} 的口径说明没说是哪一口径：{note[:60]!r}")

    def test_every_cell_is_published_by_an_official_source(self) -> None:
        """每一格都要说得出是谁发布的、发布在哪儿、原文长什么样。

        这一层各省各报各的——绝对额常常不在《统计公报》里（省文旅厅的报告、
        省新闻办的发布会、党报的数字报……），所以「出处」这一栏格外要紧：
        它是读者核对那一个数的唯一线索。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                checked += 1
                where = p.get("name") or p.get("code")
                self.assertEqual(rec.get("unit"), "亿元", f"{where} 的 {metric} 单位不是亿元")
                self.assertGreater(float(rec.get("value")), 0, f"{where} 的 {metric} 不是正数")
                self.assertIsInstance(rec.get("year"), int, f"{where} 的 {metric} 没写年份")
                source = rec.get("source") or ""
                self.assertRegex(
                    source, OFFICIAL, f"{where} 的 {metric} 的出处没点名官方机构：{source[:60]!r}"
                )
                self.assertTrue(
                    str(rec.get("url") or "").startswith("http"),
                    f"{where} 的 {metric} 没有可核对的地址",
                )
                note = rec.get("note") or ""
                self.assertTrue(
                    "原文" in note or "人工" in note,
                    f"{where} 的 {metric} 的注记里没有逐字原文：{note[:60]!r}",
                )
        self.assertGreaterEqual(checked, 20, "有数的格子太少了，这道闸门没在干活")

    def test_the_full_cell_says_it_is_the_full_caliber(self) -> None:
        """全口径那一格的注记必须说清：它是**含入境**的那一整个。

        这一层的名次与地图图层都按这一格排——读者若不知道它是含入境还是只算
        国内，看到的名次就会读成另一件事。
        """
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(FULL)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "全口径", note, f"{p.get('name')} 的全口径那一格没说清口径：{note[:60]!r}"
            )
        self.assertGreaterEqual(checked, 15, "全口径那一格几乎是空的，这道闸门没在干活")

    def test_the_two_cells_are_from_the_same_year(self) -> None:
        """两格都有数的省，两个数必须说的是同一年。

        全口径与国内那一半是**同一件事的两半**——跨年配对，比的就不是一件事了。
        """
        both = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            full = m.get(FULL) or {}
            dom = m.get(DOMESTIC) or {}
            if not (isinstance(full, dict) and isinstance(dom, dict)):
                continue
            if full.get("value") is None or dom.get("value") is None:
                continue
            both += 1
            self.assertEqual(
                full.get("year"),
                dom.get("year"),
                f"{p.get('name')} 的两格不是同一年：全口径 {full.get('year')}、"
                f"国内 {dom.get('year')}",
            )
        self.assertGreaterEqual(both, 5, "两格都有数的省太少了，这道闸门没在干活")

    def test_a_summed_figure_writes_out_its_operands(self) -> None:
        """人工算出来的那一格：注记里两个操作数算出来必须是这一格。

        重庆那一格是加出来的（官方从没有发布过合计数），黑龙江那一格是减出来
        的（官方只报合计与入境那半，国内那一半没有单独发布过）——**注记里写了
        「= 甲 + 乙」或「= 甲 − 乙」，那两个数就得真的算出这一格**，否则读者按
        注记核对会算出一个不一样的数。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                ops = _operands(note)
                if not ops:
                    continue
                checked += 1
                got, nums, _signs, _hit = ops
                want = float(rec.get("value"))
                self.assertAlmostEqual(
                    got,
                    want,
                    delta=want * 0.01,
                    msg=f"{p.get('name')} 的 {metric}：注记里那几项加起来是 {got}，"
                    f"这一格是 {want}",
                )
        self.assertGreaterEqual(checked, 2, "人工算出来的格子太少了，这道闸门没在干活")

    def test_a_derived_figure_says_how_it_was_added_up(self) -> None:
        """标了「人工加总」的那一格，注记里**必须**写出两个操作数。

        上一道闸门有个漏洞：它只查「注记里**出现了**算式」的那些格子——
        标了 `derived` 却没写操作数的，它反倒当这一格不是算出来的，跳过去了。
        读者按注记核对时无从下手：这一格到底是怎么算出来的？

        这道闸门把那个漏洞堵上：`derived` 是档案对读者的一句承诺（这一格是
        人工算出来的），承诺了就得把算式写在注记里。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                if not rec.get("derived"):
                    continue
                checked += 1
                note = rec.get("note") or ""
                ops = _operands(note)
                self.assertIsNotNone(
                    ops,
                    f"{p.get('name')} 的 {metric} 标了 derived（人工算出来的），"
                    f"注记里却没有写出算式：{note[:80]!r}",
                )
                got, nums, _signs, _hit = ops
                want = float(rec.get("value"))
                self.assertAlmostEqual(
                    got,
                    want,
                    delta=want * 0.01,
                    msg=f"{p.get('name')} 的 {metric}：注记里那几项加起来是 {got}，"
                    f"这一格是 {want}",
                )
        self.assertGreaterEqual(checked, 2, "人工算出来的格子太少了，这道闸门没在干活")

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
        for p in _provinces():
            rec = ((p.get("metrics") or {}) or {}).get(FULL) or {}
            if not rec.get("derived"):
                continue
            checked += 1
            dom = ((p.get("metrics") or {}) or {}).get(DOMESTIC) or {}
            self.assertIsNotNone(
                dom.get("value"),
                f"{p.get('name')} 的全口径那一格是人工加总出来的，"
                f"却没有「旅游收入（国内口径）」那一格——那个操作数是从哪来的？",
            )
        self.assertGreaterEqual(checked, 3, "人工加总出来的格子太少了，这道闸门没在干活")

    def test_the_full_cell_names_the_inbound_half_it_contains(self) -> None:
        """全口径那一格的注记必须点明「入境」——读者要知道它含的是哪一半。

        这一层各省各报各的词：「旅游总花费」「旅游业总收入」「游客总花费」
        「全域旅游综合收入」「旅游综合收入」……**光看词看不出含不含入境**。
        所以每一格都得在自己的注记里说清：这一格是含入境游客的花费。

        这道闸门是 2026-12-17 那一轮加的：湖北那一格用的是一个谁也没见过的词
        「旅游综合收入」，读者若不点明「含入境」，就只能靠猜；而它的口径还得
        靠湖北自己 2019 年那张分列表（总收入 = 入境 + 国内）才坐得实。
        """
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(FULL)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "入境",
                note,
                f"{p.get('name')} 的全口径那一格没说清它含入境的那一半：{note[:70]!r}",
            )
        self.assertGreaterEqual(checked, 15, "全口径那一格几乎是空的，这道闸门没在干活")

    def test_a_cell_read_from_another_document_is_not_labelled_machine_read(self) -> None:
        """出处不是《统计公报》的那几格，不许标成「机器读出」。

        页面上每一格都带一枚标记，五档里「机器读出」写的是「由程序从这份公报的
        正文或表格里读出来，附了原文那一句」。**这一层有一半的格子的出处不是
        公报**——省文旅厅的报告、新闻办的发布会、党报专栏、省人大常委会的执法
        检查报告——那些数是**人**对着原文核对出来的，标成「机器读出」就是给读者
        撒了一个谎（而且这类谎很难被发现：数是对的，只有那枚标记不对）。

        判据就是出处本身：出处里点着《统计公报》的，程序确实是从它读出来的；
        出处是别的文件的，那一格必须写明是人工核对的（`core/provenance.py` 靠
        注记里的「人工」两个字判这一档）。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                source = rec.get("source") or ""
                if "统计公报" in source:
                    continue  # 出处就是本省公报：程序确实是从它读出来的
                checked += 1
                self.assertNotEqual(
                    rec.get("level"),
                    "mined",
                    f"{p.get('name')} 的 {metric} 的出处不是《统计公报》"
                    f"（{source[:40]}…），却标着「机器读出」——那一格是人核对出来的",
                )
        self.assertGreaterEqual(checked, 5, "出处非公报的格子太少了，这道闸门没在干活")

    def test_the_inbound_half_has_a_money_amount_not_only_a_visitor_count(self) -> None:
        """全口径那一格的注记里，得有一个**钱数**；人次不许被写成钱。

        这一层最容易出的错，是把「接待入境游客 114.6 万人次」当成入境那一半的
        花费——人次是人的个数，花费是钱，两回事；读者按注记一算，「入境那半」
        就成了 114.6 元。

        2026-12-18 那一轮专门查 8 个省的入境花费绝对额时，这件事撞得很实：
        好几省（河北、辽宁、江西、安徽、内蒙古）的官方材料里入境**只给人次**，
        花钱的那一半压根没有——它们那一格之所以空着，缺的就是这个钱数。

        这道闸门两头都守：注记里有一个钱数（这一格的值本身就是个钱数，所以
        第一头几乎恒真；第二头才要紧——「人次」与「钱」不许混着写）。
        """
        checked = 0
        for p in _provinces():
            rec = (p.get("metrics") or {}).get(FULL)
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            checked += 1
            note = rec.get("note") or ""
            self.assertIn(
                "入境",
                note,
                f"{p.get('name')} 的全口径那一格没说清它含入境的那一半：{note[:70]!r}",
            )
            self.assertRegex(
                note,
                MONEY,
                f"{p.get('name')} 的全口径那一格的注记里一个钱数都没有：{note[:90]!r}",
            )
            bad = BAD_UNIT.search(note)
            self.assertIsNone(
                bad,
                f"{p.get('name')} 的全口径那一格把人次写成了钱"
                f"（{bad.group(0) if bad else ''}）：{note[:90]!r}",
            )
        self.assertGreaterEqual(checked, 15, "全口径那一格几乎是空的，这道闸门没在干活")

    def test_the_operands_are_not_so_coarse_that_the_arithmetic_is_fake(self) -> None:
        """人工算出来的那一格：操作数不许是「万亿」那种粗数。

        2026-12-18 那一轮查 8 个省的国内口径时，撞上了这个坑：广东报的是
        「旅游总花费 **1.24 万亿元**」、河南是「旅游收入 **1.08 万亿元**」——
        「万亿」只有两三位有效数字，把它当成操作数去相减，减出来的是**假精度**
        （1.24 万亿的真值在 12350—12450 之间，差 ±50 亿；减出来的「10267.1」
        看着精确到一位小数，其实连一个亿都靠不住）。

        所以相减只在两个操作数都是精确值时才成立（黑龙江 4312.4 − 191.9、
        贵州 9320.26 − 30.52）；被写成「万亿」的数不能参与算术。

        ⭐⭐⭐ **2026-12-21 那一轮之三把这条收窄成「算式附近不许有『万亿』」**（原来是不限
        整篇注记）。**收窄的理由不是纵容，是这道闸门本来就不许拦逐字引用**：浙江这一族
        的**官方指标名**就叫「**全域旅游综合收入（万亿元）**」——《浙江省"十五五"旅游业发展
        规划》指标表第 4 行的单位是「万亿元」。⭐ **不收窄的话，档案连官方的单位名都没法
        逐字引用**，与「每个数都要有逐字原文」这条规矩直接冲突。
        ⭐ **真实的缺陷照样抓得住**：「全口径 = 1.24 万亿元 + 306.4 = 12485.9」里的「万亿」
        **就在算式窗口内**，照样红。⭐ 而且这跟同文件的姊妹闸门（区间数与下界词）是**同一
        个写法**——它也只看「紧挨着操作数的地方」。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                if not rec.get("derived"):
                    continue
                checked += 1
                note = rec.get("note") or ""
                parsed = _operands(note)
                self.assertIsNotNone(
                    parsed,
                    f"{p.get('name')} 的 {metric} 标了 derived（人工算出来的），"
                    f"注记里却没有写出算式：{note[:80]!r}",
                )
                hit = parsed[3]
                window = note[max(0, hit.start() - 40) : hit.end() + 20]
                self.assertNotIn(
                    "万亿",
                    window,
                    f"{p.get('name')} 的 {metric} 是人工算出来的，**操作数**里却有「万亿」"
                    f"那种粗数——减出来的是假精度：{window!r}",
                )
        self.assertGreaterEqual(checked, 2, "人工算出来的格子太少了，这道闸门没在干活")

    def test_the_operands_are_not_partial_or_estimated(self) -> None:
        """人工加总的那一格，两个操作数**都得是全年的定稿数**。

        「上半年 9125.05 亿元」「前三季度 1.27 万亿元」「1—8 月 2.6 亿美元」是
        区间，「超 8243 亿元」「预计突破万亿元」是下界——它们都不是全年数，
        两个这样的数加起来更不是。

        上一道闸门只守「两个操作数加起来等于这一格」，没管这两个数**从哪来**；
        这道闸门把那一头堵上：注记里紧挨着操作数的地方不许出现区间词与下界词。
        """
        checked = 0
        for p in _provinces():
            m = p.get("metrics") or {}
            for metric in (FULL, DOMESTIC):
                rec = m.get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                if not rec.get("derived"):
                    continue
                note = rec.get("note") or ""
                ops = _operands(note)
                self.assertIsNotNone(
                    ops,
                    f"{p.get('name')} 的 {metric} 标了 derived（人工算出来的），"
                    f"注记里却没有写出算式：{note[:80]!r}",
                )
                checked += 1
                hit = ops[3]
                window = note[max(0, hit.start() - 30) : hit.end() + 15]
                bad = PARTIAL.search(window)
                self.assertIsNone(
                    bad,
                    f"{p.get('name')} 的 {metric}：操作数旁边有区间数或下界"
                    f"（{bad.group(0) if bad else ''}）——那不是全年定稿：{window!r}",
                )
        self.assertGreaterEqual(checked, 2, "加总的格子太少了，这道闸门没在干活")

    def test_the_two_nines_fives_are_not_taken_for_one_and_the_same(self) -> None:
        """引用「95 个涉旅类目」的格子，**必须写清这两个「95」不是同一集合**。

        ⭐ **这道闸门是 2026-12-22 那一轮之二加的**：那一轮把上一轮写错的一处
        掰正了——上一轮在档案里写「表3「涉及行业代码」去重后**正好 95 个代码**，
        与表1/表2 **一一对应**」，⭐ **那是错的，两个「95」数值相同、成员不同**：
        ① 表1（消费者 25）＋表2（经营者 70）＝95，但**这 70 与那 25 有 4 个类目
        重叠**（5411 公共电汽车客运、5412 城市轨道交通、5414 公共自行车服务、
        5419 其他城市公共交通——它们既是消费者又是经营者）⇒ 不重复的只有 **91 个**；
        ② 表3 用的是**实施代码**（层级更细），去重后 95 个＝**91 − {62, 713} ＋
        {6210, 6220, 623, 6241, 6291, 7130}**。⭐⭐⭐ **两个 95 是巧合，不是互相印证**。

        ⭐ 所以注记里**光写「95 个涉旅类目」不够**——读者会默认它是**一个**清单；
        档案必须同时给出 **25 ＋ 70** 这个官方算法**和**去重后的 91／重叠这件事。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "涉旅类目" not in note or "95 个" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    re.search(r"25\s*[＋+]\s*70", note),
                    f"{p.get('name')} 的 {key} 引用了 95 个涉旅类目，"
                    f"却没写出官方的算法「25（消费者）＋ 70（经营者）」——"
                    f"读的人无从知道这 95 个是怎么来的：{note[:70]!r}",
                )
                self.assertTrue(
                    "91" in note and ("重叠" in note or "差" in note),
                    f"{p.get('name')} 的 {key} 引用了 95 个涉旅类目，"
                    f"却没写明**表1 与表2 有 4 个类目重叠（不重复的只有 91 个）**——"
                    f"**表3 那个 95 与表1/表2 那个 95 成员不同，别当互相印证**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_a_cited_approval_number_must_say_if_its_text_is_obtainable(self) -> None:
        """引用了批准文号的格子，**必须写明那份制度的正文取不取得到**。

        ⭐ **这道闸门是 2026-12-22 那一轮之二加的**：那一轮攻的是《浙江省旅游
        统计调查制度》2019-04-08 版（**浙统制〔2019〕17号**），⭐⭐⭐ **正文不可得，
        而且是做过校准的不可得**——那份附件在 `/cms_files/jcms1/web3077/site/attach/0/`
        静态路径下同样 404，而**同路径下确实存在的 2018 版能拿到 1,345,867 字节**⇒
        **文件本身被删了，不是路由失效**；检索索引里附件正文字段长度为 0；Wayback
        没有它的快照；老域名不解析。

        ⭐ 所以「引用了某个批准文号」这句话本身是**不够的**——**读者会以为那份制度
        是公开可查的**。档案必须同时写明**取不到**（以及查过哪儿、怎么查的）。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "浙统制〔2019〕17号" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("不可得", "取不到", "404", "未公开", "已删")),
                    f"{p.get('name')} 的 {key} 引用了浙统制〔2019〕17号，"
                    f"却没写明**那份制度的正文取不到**——它已被从存储里删掉，"
                    f"档案引的是别的官方文件里对它的逐字转述：{note[:70]!r}",
                )
                self.assertIn(
                    "正文",
                    note,
                    f"{p.get('name')} 的 {key} 说这份制度「取不到」，却没说是**哪一部分**取不到"
                    f"——**正文（总说明／统计范围／指标解释）与报表部分要分开说**："
                    f"报表部分在省文旅厅自己的招标文件里拿到了 13 张表（连表头都抄了），"
                    f"正文那几章才真的没有：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_consumption_structure_survey_must_carry_its_local_name(self) -> None:
        """引用「旅游消费结构调查」的格子，**必须写出它在市县层的另一个叫法**。

        ⭐ **这道闸门是 2026-12-22 那一轮之三加的**：那一轮把政采云那 295 个扫描件
        OCR 了一遍，挖出的条款逐条回公告页核对了清晰原文——⭐⭐⭐ **三份不同的官方
        文件（诸暨 2018 招标公告、越城区 2021 合同公告、萧山 2024 交易公告）里，
        同一件事被写成三个样子**：

        * 「**旅游消费系数测算**」（诸暨市《全域旅游产业名录库创建服务采购》公开招标公告）
        * 「**旅游消费结构系数调查**」（绍兴市越城区《全域旅游产业统计调查项目》合同公告）
        * 「**旅游消费系数补充调查**」（杭州市萧山区《2024年萧山区文旅局旅游统计项目》交易公告）

        ⭐⭐⭐ **「旅游消费系数」＝「旅游消费结构调查」**——**查市县文件时按「消费系数」
        搜，按「消费结构」搜是搜不到的**。⇒ **档案只写「旅游消费结构调查」，读者拿着
        这个词去市县文件里找，就找不到它指的是同一件事**。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "旅游消费结构调查" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "旅游消费系数",
                    note,
                    f"{p.get('name')} 的 {key} 引用了「旅游消费结构调查」，"
                    f"却没写它在市县层的另一个叫法「旅游消费系数」——"
                    f"三份官方文件（诸暨 2018、越城区 2021、萧山 2024）都这么写，"
                    f"读者按档案里的词去市县文件里搜会搜不到：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_holiday_data_must_say_which_level_it_is(self) -> None:
        """说「假日旅游监测报表」的格子，**必须分清省里与市县两个层级**。

        ⭐ **这道闸门是 2026-12-22 那一轮之三加的**：那一轮 OCR 出来的市县合同
        逐字写着三件市县层的事——**现场问卷里的一场**（南浔「要求法定节假日一场」）、
        **假日分析报告**（衢州市《大数据赋能旅游统计》竞争性磋商公告「月度分析报告、
        年度分析报告2份、**假日分析报告**」）、**对49家单位做假日统计**（萧山 2024）；
        而**省里**是《浙江省旅游经济运行监测制度》里的**假日旅游监测报表（浙旅监测4表）**
        （春节假日开始前15日-5日、国庆假日9月15日-25日网上填报）。

        ⭐⭐⭐ **一个填的是表，一个是把数据催上来**——**名字像，不是同一件事**。
        ⇒ **档案只写省里那一层，读者会以为市县也是这么测的**。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "假日旅游监测报表" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "市县",
                    note,
                    f"{p.get('name')} 的 {key} 说了「假日旅游监测报表」（省里那一层），"
                    f"却没写**市县那一层**——市县是现场问卷里的一场、假日分析报告、"
                    f"对49家单位做假日统计，**一个填表、一个催数据，名字像不是同一件事**："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_holiday_system_must_carry_its_approval_number_and_deadline(self) -> None:
        """引了「全国假日旅游统计调查制度」的格子，**必须写出它的批准文号与有效期**。

        ⭐ **这道闸门是 2026-12-23 那一轮加的**：那一轮把这份母制度取到了——正文六条
        逐字在国家统计局官网上（https://www.stats.gov.cn/fw/bmdcxmsp/bmzd/202302/
        t20230215_1907070.html ），批准文号与有效期在《公告：2020 年 12 月》的审批
        目录里（https://www.stats.gov.cn/fw/bmdcxmsp/bmdcspgg/202302/t20230215_1906886.html ）。

        ⭐⭐⭐ **为什么必须写**：档案里引的母制度是《**全国文化文物和旅游统计调查制度**》
        （国统制〔2024〕65号），而衢州那份招标文件提到的是《**全国假日旅游统计调查制度**》
        （**国统制〔2020〕196号**，至 2023 年 12 月）——⭐ **这是两部不同的制度**。
        ⇒ **只写制度名不写文号，读者会以为它们是同一份**，而它们的有效期与内容都不一样。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全国假日旅游统计调查制度" not in note:
                    continue
                checked += 1
                self.assertIn(
                    "国统制〔2020〕196号",
                    note,
                    f"{p.get('name')} 的 {key} 引了《全国假日旅游统计调查制度》，"
                    f"却没写它的批准文号——**它跟档案里引的《全国文化文物和旅游统计调查制度》"
                    f"（国统制〔2024〕65号）是两部不同的制度**，只写名字会让人当成同一份："
                    f"{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("2023 年 12 月", "2023年12月")),
                    f"{p.get('name')} 的 {key} 引了这份制度，却没写它的有效期至 2023 年 12 月——"
                    f"**有效期是这一轮最要紧的一条**（它已经不在国家统计局的年度有效目录里了）："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_holiday_system_must_say_it_left_the_valid_catalogue(self) -> None:
        """引了「国统制〔2020〕196号」的格子，**必须写明它已不在有效目录里**。

        ⭐ **这道闸门是 2026-12-23 那一轮加的**：那一轮逐期查了国家统计局「部门统计
        调查项目审批公示」栏目 2025 年 3 月至 2026 年 6 月共 14 期，⭐⭐ **逐期的项目表里
        都没有「文化和旅游部」这一行**；⭐⭐⭐ 又查了《公告：2025 年政府部门统计调查项目
        目录》（2026-04-02），它逐字写「截至 2025 年 12 月 31 日……**在有效时限内的**」，
        而**文旅部在有效目录里只有 1 项**（全国文化文物和旅游统计调查制度），⭐ **「假日」
        在这份年度有效目录里出现 0 次**。

        ⚠️⭐⭐⭐ **但数据还在照发**——文旅部 2025、2026 两年的春节发布稿逐字同构
        （「经文化和旅游部数据中心测算，春节假日9天，全国国内出游5.96亿人次……」），
        ⭐⭐ **文旅部《文化和旅游统计管理办法》第二十二条写的是「对未标明规定标志或者
        超过有效期限的统计调查表，统计调查对象有权拒绝填报」**。
        ⇒ **这两件事必须分开写**：不能因为制度过期就说数据是假的，也不能因为数据照发
        就说制度还在有效期内。**只写文号不写有效期状态，读者会以为它还在有效期内。**
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "国统制〔2020〕196号" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("不在有效目录", "有效目录里", "有效期至", "有效期", "过期")),
                    f"{p.get('name')} 的 {key} 引了国统制〔2020〕196号，"
                    f"却没写**这份制度已经不在国家统计局的年度有效目录里**"
                    f"（文旅部在有效目录里只有 1 项）——⭐ **读者会以为它还在有效期内**："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_holiday_numbers_must_say_which_caliber_they_are(self) -> None:
        """注记里同时出现全国与浙江的假日数，**必须说清一个「出游」、一个「接待」**。

        ⭐ **这道闸门是 2026-12-23 那一轮加的**：那一轮把母制度的正文取到了，⭐⭐⭐
        **「三、调查对象和范围」逐字写的是「对全国国内游客开展假日旅游测算」**——
        **国家那一套测的是「出游」**；而浙江省文化广电和旅游厅发的是「**累计全域旅游
        人数**」「全域旅游综合收入」——**测的是「接待」**。

        ⚠️⭐⭐⭐ **两个数一个 5.96 亿人次、一个 4604.3 万人次，量级接近，最容易被写成
        「浙江占全国 7.7%」**——⭐ **但一个是出游人次、一个是接待人次，不能相除**。
        ⇒ 档案只要同时引了这两个数，就必须把口径差写出来。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "5.96 亿" not in note and "4604.3" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    "出游" in note and "接待" in note,
                    f"{p.get('name')} 的 {key} 引了假日的全国数与浙江数，"
                    f"却没把两个口径说清——⭐ **国家那一套是「出游」（制度逐字写的是"
                    f"「对全国国内游客开展假日旅游测算」），浙江那一套是「接待」"
                    f"（「累计全域旅游人数」）**，⭐ **一个是 5.96 亿人次、一个是 4604.3 万人次，"
                    f"不能相除、不能写成占比**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("不能相除", "不可相除", "不可比", "不能互相印证")),
                    f"{p.get('name')} 的 {key} 引了两个口径不同的假日数，"
                    f"却没写明**它们不可相除**——⚠️ **两个数量级接近，最容易被误写成占比**："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_classification_must_carry_its_three_levels(self) -> None:
        """引了《全域旅游产业统计分类》的格子，**必须写出它的三层结构与三个数**。

        ⭐ **这道闸门是 2026-12-23 那一轮之二加的**：那一轮把**文件本体**拿到了——
        浙旅政法〔2017〕66 号《关于开展全省全域旅游统计工作的通知》**附件 2**
        《浙江全域旅游产业统计分类（试行）》（PDF 全文 6 页、62,757 字、有文字层），
        ⭐⭐⭐ 「三、结构编码」逐字：「第一层为大类……共 **13 个大类**；第二层为中类……
        共 **34 个中类**；第三层为小类……共 **92 个小类**」。

        ⭐⭐⭐ **而档案原先只写了「13 个行业大类、92 个行业小类」，漏了中间那层「34 个中类」**——
        三层结构缺一层，读者按「13／92」去数会对不上，也解释不了为什么抽样方案里写
        「按**行业中类（小类）**进行分层」。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "全域旅游产业统计分类" not in note:
                    continue
                checked += 1
                for label, token in (
                    ("大类数", "13 个大类"),
                    ("中类数", "34 个中类"),
                    ("小类数", "92 个小类"),
                ):
                    self.assertIn(
                        token,
                        note,
                        f"{p.get('name')} 的 {key} 引了《全域旅游产业统计分类》，"
                        f"却没写它的{label}（{token}）——⭐⭐ **它是三层结构"
                        f"（大类／中类／小类），漏掉中间那层，读者按两个数去数会对不上**："
                        f"{note[:70]!r}",
                    )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_ninety_two_and_the_ninety_five_must_not_be_read_as_one_series(self) -> None:
        """注记里同时出现 92 与 95，**必须说清它们不是同一序列的前后两期**。

        ⭐ **这道闸门是 2026-12-23 那一轮之二加的**：那一轮核出来的结论是——⭐⭐⭐
        **「2019 年去掉『试行』之后类目数从 92 变成 95」这个说法不成立**：

        * **92** ＝ 试行版分类表**第三层（小类）**的个数（三层结构 13／34／92），
          数的是**全域旅游产业的统计范围**；
        * **95** ＝ 消费结构调查方案**表 1（消费者 25 个）＋表 2（经营者 70 个）**的
          涉旅行业条目数，数的是**消费结构调查的调查范围**；⭐⭐ **去重后只有 91**
          （交集是 5411／5412／5414／5419 这 4 个公共交通类目）；
        * ⭐⭐⭐ **而那份表 1/表 2 的底稿是「2017 年 5 月 10 日修改稿」**（方案的 Word
          域代码里逐字留着工作簿路径）——比《分类（2019）》还早两年。

        ⚠️⭐⭐⭐ **一个是小类、一个是行业条目，层级不同、口径不同，不能相减、不能当成
        版本演进**。⇒ 档案只要同时引了这两个数，就必须把它们的来路分开写。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "92 个小类" not in note:
                    continue
                checked += 1
                self.assertTrue(
                    any(k in note for k in ("25 个", "25＋", "25 ＋", "表 1")),
                    f"{p.get('name')} 的 {key} 写了「92 个小类」，"
                    f"却没写另一个数「95」是怎么来的——⭐⭐ **95 是消费结构调查方案表 1"
                    f"（消费者）与表 2（经营者）列的涉旅行业条目数，不是分类表的类目数**："
                    f"{note[:70]!r}",
                )
                self.assertTrue(
                    any(
                        k in note
                        for k in ("不可比", "不是同一", "不能相减", "不构成", "同一个序列")
                    ),
                    f"{p.get('name')} 的 {key} 同时写了 92 与 95，"
                    f"却没写明**它们不是同一序列的前后两期**——⚠️⭐⭐ **一个是分类表的小类数、"
                    f"一个是调查方案的行业条目数，相减或当成版本演进都是错的**："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_lishui_thirteen_thirty_eight_eighty_eight_must_come_with_its_qualifiers(
        self,
    ) -> None:
        """引了丽水那套「13／38／88」的格子，必须把它**来路与不可比**写全。

        ⭐⭐ **这道闸门是 2026-12-23 那一轮之三加的**：那一轮把丽水这套查清了——
        它**不是分类表**，是丽水市自编的《全域旅游产业增加值测算方案》里的一套
        行业划分；那三个数目前**只在第三方文库**（xiexiebang／daodoc／xiaomilidoc
        三处同源），**正本未获**。

        ⭐⭐⭐⭐⭐ **而最要紧的一条，读者只看数字是看不出来的**：那份逐字写着
        「该层对应《国民经济行业分类》的行业代码有 **363 个小类**」——**丽水那 88 个
        小类，是把 363 个国标行业小类归并出来的**；而省版那 92 个小类与
        GB/T 4754-2011 的四位码一一对应。⇒ **88 看着比 92 少 4 个，实际覆盖的
        国标行业码多 271 个 ⇒ 两个数不是一把尺子，不可比、不可相减。**

        ⚠️⭐⭐ **还有一句自述自己就对不齐**：「比国家分类标准增加4类／多21个小类」
        ——大类那栏 13 减 4 得 9（国家 **2018** 版的大类数），小类那栏 88 减 21 得
        67（国家 **2015** 版的小类数）⇒ **引用它必须写清版本**，否则读者按 2018
        版算会得 23 而不是 21。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "88 个小类" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertIn(
                    "363",
                    note,
                    f"{where} 写了「88 个小类」，却没写**它对应 363 个国标行业小类**——"
                    f"⭐⭐⭐ **不写这一条，读者会以为「88」比省版的「92」少 4 个、"
                    f"是同一把尺子下的子集**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(
                        k in note
                        for k in ("不可比", "不是同一把尺子", "不可相减", "不能相减", "更不能相减")
                    ),
                    f"{where} 同时写了 88 与 92，"
                    f"却没写明**这两个数不是一把尺子**——⚠️⭐⭐⭐ **市级归并口径与省级"
                    f"分类口径不能相减**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("正本未获", "第三方")),
                    f"{where} 引了丽水那套 13／38／88，"
                    f"却没写**它的出处性质**——⭐⭐ **那三个数目前只在第三方文库站上，"
                    f"丽水市政府网与市统计局站内检索均无此件 ⇒ 正本未获，"
                    f"不能当官方数用**：{note[:70]!r}",
                )
                self.assertTrue(
                    "2015" in note and "2018" in note,
                    f"{where} 写了「比国家分类标准多 21 个小类」，"
                    f"却没写**它比的是哪一版**——⚠️⭐⭐ **大类那栏对国家 2018 版、"
                    f"小类那栏对国家 2015 版，两版混在一句话里；读者按 2018 版算"
                    f"会得 23 而不是 21**：{note[:70]!r}",
                )
                self.assertIn(
                    "丽水",
                    note,
                    f"{where} 写了「88 个小类」，却没点出**这是丽水市那套**——"
                    f"读者会当成浙江省级分类：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_value_added_family_must_carry_the_cross_year_warning(self) -> None:
        """引了「全域旅游产业增加值」那两个省域数的格子，必须写明**跨年不可比**。

        ⭐⭐ **这道闸门是 2026-12-23 那一轮之三加的**：那一轮从省统计局官网拿到
        两篇一手发布——2018-11-24 逐字「前三季度，全域旅游产业增加值**3005亿元**
        ……占全省GDP的**7.6%**」、2019-11-04 逐字「前三季度，全域旅游产业增加值
        **3108亿元**……**比上年同期增长10.9%**……占全省GDP的**7.8%**」。

        ⭐⭐⭐⭐⭐ **而这两个数自己就对不上**：3108 ÷ 3005 只等于 1.034（实涨
        3.4%），与官方「增长 10.9%」差 7.5 个百分点 ⇒ **两期的数不是同一个测算
        版本（基数被重算过）**。⇒ 这一族**不可跨年相减、不可拿两期直接算增长率**。

        ⭐⭐ 仙居县统计局 2024-04-12 逐字正对应这件事：「准确把握**年报的新变化、
        新要求和新口径**」。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "3005" not in note and "3108" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertIn(
                    "3108",
                    note,
                    f"{where} 引了「3005」这个数，就得把两期一起给出——"
                    f"⭐⭐ **单期数看不出口径变了**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(
                        k in note
                        for k in (
                            "不可跨年相减",
                            "不是同一个测算版本",
                            "新口径",
                            "不可拿两期直接算增长率",
                        )
                    ),
                    f"{where} 引了省统计局那两期「全域旅游产业增加值」，"
                    f"却没写**这一族跨年不能直接比**——⚠️⭐⭐⭐ **官方自己的两期数"
                    f"对不上（3108 ÷ 3005 只等于 1.034，官方却写「增长 10.9%」）"
                    f"⇒ 基数被重算过 ⇒ 相减或相除都是错的**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_provincial_value_added_share_must_say_it_has_no_caliber(self) -> None:
        """引了省级那个「旅游产业增加值占GDP比重」的格子，必须写明**官方没给口径**。

        ⭐⭐ **这道闸门是 2026-12-23 那一轮之四加的**：那一轮把「省里那张全域旅游产业
        测算表」在公开层面的形态找到了——**省级规划里的那张指标表**
        （《浙江省"十五五"旅游业发展规划》，**浙政办发〔2026〕21号**，2026-05-07 印发）
        第 1 行：「旅游产业增加值占GDP比重（%）」2024 年实际值 **6.4**、2030 年目标 7.0 左右。

        ⭐⭐⭐⭐⭐ **而官方没给这一族的任何口径说明**——那张表只有指标名与数，**没有统计
        范围、没有计算方法**。⇒ ⭐⭐⭐⭐⭐ **所以本库不把它当一个数据格入库**：规矩要求
        每一个数有官方出处、逐字原文与**口径词**，而官方恰恰没给这一族的口径词；
        而且它与「全域旅游综合收入」（信令＋短信）是不是两个不同的东西，官方一个字
        也没说 ⇒ 「口径真的不同才并排」在这里无法判定。

        ⚠️⭐⭐⭐⭐⭐ **这条闸门还守着「不新增数据格」这个决定**：指标字典里不许出现
        「旅游产业增加值」这一族——将来谁想随手加一格 6.4%，这道闸门会挡住。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "旅游产业增加值占GDP比重" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertTrue(
                    any(k in note for k in ("没给", "没有统计范围", "口径说明")),
                    f"{where} 引了省级那个「旅游产业增加值占GDP比重」，"
                    f"却没写**官方没给这一族的口径说明**——⚠️⭐⭐⭐⭐ **那张表只有指标名与数，"
                    f"没有统计范围、没有计算方法；官方连它与「全域旅游综合收入」是不是两个"
                    f"东西都没说 ⇒ 不能当一个有口径词的数入库**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("7.6", "6.1", "动过好几轮", "换过好几轮")),
                    f"{where} 引了 6.4%，却没写**这一族的比重官方自己动过好几轮**"
                    f"——⚠️⭐⭐⭐⭐ **省统计局 2018 前三季度 7.6%、2019 前三季度 7.8%、"
                    f"2022 目标 7.5%、2023 实绩 6.1%、2024 实绩 6.4% ⇒ 不是一条稳定的序列**："
                    f"{note[:70]!r}",
                )
                self.assertTrue(
                    "年鉴" in note and any(k in note for k in ("没有", "没在", "未")),
                    f"{where} 引了 6.4%，却没写**绝对额官方没在年鉴里发布**"
                    f"——⭐⭐⭐⭐⭐ **《浙江统计年鉴2024》11-14 与 17-16 逐条核过，"
                    f"都没有这一族 ⇒ 省里没发布绝对额，本库也就没有可入的数**：{note[:70]!r}",
                )

        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

        # ⭐⭐⭐⭐⭐ **守住「不新增数据格」**：指标字典里不许出现这一族。
        for label in METRIC_LABELS.values():
            self.assertNotIn(
                "旅游产业增加值",
                label,
                f"指标字典里多出了「{label}」——⚠️⭐⭐⭐⭐⭐ **官方没给这一族的口径词，"
                f"本库不把它当数据格入库**（那一轮的决定）：{label!r}",
            )

    def test_the_yearbook_city_sum_must_say_people_are_double_counted(self) -> None:
        """引了年鉴那两组分市加总的数，必须写明**人次不可加、收入可加**。

        ⭐⭐⭐⭐⭐⭐ **这道闸门是 2026-12-23 那一轮之四加的**：那一轮把
        《浙江统计年鉴2024》11-14（全省）与 17-16（分市）逐字核了，并对 2023 年做了
        加法验算——**分市国内旅游收入相加 6913 亿元 ≈ 全省 6853 亿元（差 0.88%，在
        四舍五入范围内）✔；但分市国内游客相加 51115 万人次 ≠ 全省 45759 万人次
        （多 11.7%）⇒ 人次被重复计了**。

        ⇒ ⭐⭐⭐⭐⭐ **⇒ 若引用年鉴这一族：收入可加、人次不可加。**
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                if "51115" not in note and "6913" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertIn(
                    "51115",
                    note,
                    f"{where} 引了分市加总的数，就得把两组数一起给出——"
                    f"⭐⭐ **只给一组，读者看不出哪一组被重复计了**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("人次被重复计", "人次不可加", "重复计")),
                    f"{where} 引了年鉴分市加总的数，"
                    f"却没写**人次被重复计**——⚠️⭐⭐⭐⭐⭐ **分市人数相加 51115 比全省 "
                    f"45759 多 11.7%，而分市收入相加 6913 对全省 6853 只差 0.88% "
                    f"⇒ 收入可加、人次不可加**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_yearbook_visitor_series_must_say_where_its_breakpoint_is(self) -> None:
        """引了年鉴 11-13／11-14／11-15 那一族的格子，必须写明**断点在哪一侧、哪一年**。

        ⭐⭐ **这道闸门是 2026-12-23 那一轮之五加的**：那一轮把断点定位了，而且
        **推翻了上一轮自己的怀疑**——

        * ⭐⭐⭐⭐⭐ **官方标出来的断点在入境侧、2018 年**：表 11-15 的表注逐字「自2018年年报
          开始，全省入境旅游统计口径调整为"住宿单位接待入境过夜游客"」；表 11-13 的表注
          逐字「2018年起入境旅游者口径和范围调整为入境过夜游客; 1979-1999年旅游者人数中
          包括华侨。」
        * ⭐⭐⭐⭐⭐⭐ **国内侧（表 11-14）官方一个字都没标断点**，而且 2018-2024 的逐年人均
          （1438.1／1486.4／1450.4／1663.4／1596.7／1497.8／1652.7 元）**连续在同一档**
          ⇒ **2023→2024 的大涨是真实增长**（人数 +47.3%、收入 +62.5%、人均 +10.3%）。
        * ⭐⭐⭐⭐⭐⭐ **两版年鉴的 2018-2023 那一段逐字相同** ⇒ 年鉴没有重订历史数据。
        """

        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                # ⭐⭐⭐ **触发词必须限定在「浙江年鉴」这一族**：别的省年鉴里也有同名的
                # ⭐⭐⭐ 「旅游事业发展情况」（内蒙古年鉴 2025 表 12-10 就是一张），
                # ⭐⭐⭐ **那道断点是浙江年鉴的断点，与它们无关**。
                if "浙江统计年鉴" not in note:
                    continue
                if "旅游事业发展情况" not in note and "11-14" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertTrue(
                    "2018" in note,
                    f"{where} 引了年鉴 11-14 那一族，"
                    f"却没写**官方标出来的断点在 2018 年**——⚠️⭐⭐⭐⭐⭐ **入境侧表注逐字"
                    f"「自2018年年报开始，全省入境旅游统计口径调整为\"住宿单位接待入境过夜游客\"」"
                    f"⇒ 入境数 2017 年 12117339 人次降到 2018 年 4567577（-62.3%）、创汇同步降"
                    f"68.6% ⇒ 那是口径变更，不是增长**：{note[:70]!r}",
                )
                self.assertTrue(
                    any(k in note for k in ("入境侧", "入境那一侧", "入境统计口径")),
                    f"{where} 引了年鉴那一族，"
                    f"却没写**断点是在入境那一侧**——⚠️⭐⭐⭐⭐⭐ **国内侧（表 11-14）官方一个字"
                    f"都没标断点，把断点说成「国内侧改了口径」就是替官方写**：{note[:70]!r}",
                )
                self.assertTrue(
                    "人均" in note and any(k in note for k in ("连续", "同一档")),
                    f"{where} 引了年鉴那一族，"
                    f"却没写**国内侧的逐年人均是连续的**——⚠️⭐⭐⭐⭐⭐ **2018-2024 的人均"
                    f"（1438.1／1486.4／1450.4／1663.4／1596.7／1497.8／1652.7 元）全在"
                    f"1394～1653 元这一档 ⇒ 2023→2024 的大涨是真实增长，不是口径变更**："
                    f"{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")

    def test_the_breakpoint_must_be_limited_to_this_province(self) -> None:
        """⭐⭐⭐⭐⭐⭐ **「断点在哪」这句话只能限定在本省，而且必须带那条保留。**

        ⭐⭐⭐⭐⭐⭐ **这道闸门是 2026-12-23 那一轮之六加的**：那一轮横向查了四省
        的年鉴旅游表，**答案是「断点提示不相似」**——

        * 浙江：断点标在**入境侧、2018 年**（表 11-15／11-13 的表注）；
        * 广东：《广东统计年鉴2026》表 17-1 表注第 1 条 —— **2020 年**，明写
          「接待过夜旅游者人数、**旅游收入**均与2019年以前年份不可比」
          （⭐⭐⭐⭐⭐ **它连花费行一起断了**）；
        * 天津：《天津统计年鉴2025》表 18-7／18-8／18-9 —— 一条表注都没有；
        * 广西：《广西统计年鉴2025》表 17-5 —— 表注只讲星级饭店。

        ⇒ ⭐⭐⭐⭐⭐ **两个后果，缺一不可**：

        1. **不能把别省的断点提示当成本省的** ⇒ 档案里写了断点，就要写明那是
           **浙江本省**的断点；
        2. ⭐⭐⭐⭐⭐⭐⭐⭐ **广东同族在 2020 年跨过一刀（连国内那一半一起），而浙江
           表 11-14 官方一个字没标、人均也连续** ⇒ ⭐⭐⭐⭐⭐ **「国内侧无断点」
           只能理解成「浙江年鉴没标、而且人均连续」，不能理解成「没换过口径」**
           ⇒ 这条保留必须一起写。
        """
        checked = 0
        for p in _provinces():
            for key in (FULL, DOMESTIC):
                rec = (p.get("metrics") or {}).get(key)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                note = rec.get("note") or ""
                # ⭐⭐⭐ 触发词限定在「浙江年鉴」这一族（与上一道闸门同一条理由：
                # ⭐⭐⭐ 别的省年鉴里也有同名的「旅游事业发展情况」）。
                if "浙江统计年鉴" not in note:
                    continue
                if "旅游事业发展情况" not in note and "11-14" not in note:
                    continue
                checked += 1
                where = f"{p.get('name')} 的 {key}"
                self.assertTrue(
                    any(k in note for k in ("不相似", "只限浙江本省", "本省")),
                    f"{where} 引了年鉴 11-14 那一族，"
                    f"却没写**这个断点只是浙江本省的**——⚠️⭐⭐⭐⭐⭐ **各省年鉴的断点"
                    f"提示不相似：广东在 2020 年（表17-1 表注第 1 条，连「旅游收入」"
                    f"一起断了）、天津与广西根本不标** ⇒ 拿别省的断点提示去推本省"
                    f"就是替官方写：{note[:70]!r}",
                )
                self.assertTrue(
                    "不能理解成" in note,
                    f"{where} 引了年鉴 11-14 那一族，"
                    f"却没写那条保留——⚠️⭐⭐⭐⭐⭐⭐ **广东同族（连国内那一半）在 2020 "
                    f"年明确跨过一刀，浙江这边官方没有说明 ⇒ 「浙江国内侧无断点」"
                    f"只能理解成「浙江年鉴没标、而且人均连续」，不能理解成「没换过"
                    f"口径」**：{note[:70]!r}",
                )
        self.assertGreaterEqual(checked, 1, "这一族太少了，这道闸门没在干活")


if __name__ == "__main__":
    unittest.main()

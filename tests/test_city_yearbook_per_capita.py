"""城市层的「人均地区生产总值（年鉴口径）」：取数做完了，结论是仍然不填。

2027-01-02 那一轮把上一轮查清的渠道真正走了一遍——各省统计年鉴的「分市」
表里确实有人均地区生产总值，抄回来了，抄的是原表里的原始单元值。**抄回来的
数与本市公报自己报的那个数分毫不差**（郑州 116264＝116264、广州 168279＝
168279、深圳 213763＝213763、西安 105308＝105308）⇒ ⇒ 它不是一把独立的新尺
子，只是同一份数据的另一个出处 ⇒ ⇒ 这一格不填。

ⓘ **这一族的问题从来不是「取不到数」，是「取到的数撑不起一把尺子」**——
床位那一族是因为各省「医院」的内涵不同；这一族是因为三条实证理由：

  * **① 与公报口径同源同数** ⇒ 摆上去只是多一行一模一样的数；
  * **② 年份不齐** ⇒ 2026 版年鉴（2025 年数据）只有 11 个省出了，其余省
    的年鉴最新只到 2024 年 ⇒ 两种年份混在一层里比是假的；
  * **③ 拼不成全国尺子** ⇒ 每省一把尺子，且分市行加总与全省对不上（河北
    差 +1.70%）。

这一族的闸门在这里。**闸门对着本轮自己的失败模式配**：有人顺手填上 ⇒
槽位闸门；理由被改回「还没取数」⇒ 防回退闸门；理由里的实测数字与账本对
不上 ⇒ 数字闸门；只写一句「不设」而不说清为什么 ⇒ 理由闸门。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pipeline" / "config"

#: 这一族的指标键（城市层）。
METRIC = "gdp_per_capita_yearbook"

#: 2027-01-02 那一轮**亲手读过原表**、确认了「与本市公报同源同数」的八座城。
#: 键是城市代码，值是（省年鉴表号与表名、年鉴里那个数、公报里那个数）。
SAME_AS_BULLETIN = {
    "410100": ("河南表2-10", 116264, 116264),
    "440100": ("广东表2-27", 168279, 168279),
    "440300": ("广东表2-27", 213763, 213763),
    "610100": ("陕西表3-9", 105308, 105308),
    "350100": ("福建表21-1", 177562, 177562),
    "350200": ("福建表21-1", 167622, 167622),
    "620100": ("甘肃表3-9", 87841, 87841),
    "520100": ("贵州表25-1-1", 90995, 90995),
}

#: 那一轮实测的**对齐检验**结果：省年鉴的分市尺子与国家年鉴表3-9 是同一把尺子。
#: （省年鉴全省行的人均，国家年鉴表3-9 该省的人均，两者之差）
ALIGNMENT = {
    "350000": ("福建年鉴全省行 143623", "表3-9 福建 143623", 0.0),
    "370000": ("山东年鉴全省行 102566.69", "表3-9 山东 102567", 1.0),
}

#: 出了 2026 版（收录 2025 年数据）的省。**与账本里数的那几个省必须一致**——
#: 闸门 `test_the_province_list_in_the_reason_matches_the_gate` 盯着这件事。
#: 出了 2026 版（收录 2025 年数据）的省：**省名 → 代码**。
#: 键是省名，因为账本里写的是省名（「黑龙江表3-8」）；闸门要能两边对上。
PROVINCES_WITH_2026 = {
    "广东": "440000",
    "山东": "370000",
    "福建": "350000",
    "河南": "410000",
    "陕西": "610000",
    "内蒙古": "150000",
    "黑龙江": "230000",
    "贵州": "520000",
    "甘肃": "620000",
    "安徽": "340000",
    "江西": "360000",
}


def _cities_config() -> dict:
    return json.loads((CONFIG / "cities.json").read_text(encoding="utf-8"))


def _city_reason() -> str:
    doc = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
    return (doc.get("by_metric") or {}).get("cities", {}).get(METRIC, "")


class CityYearbookPerCapitaTest(unittest.TestCase):
    """城市层的「人均GDP·年鉴口径」这一格。"""

    def test_the_cities_have_no_yearbook_per_capita(self) -> None:
        """这一格仍然空着——37 座城一座都不填。"""
        for code, row in _cities_config().items():
            rec = row.get(METRIC)
            self.assertTrue(
                rec is None or rec.get("value") is None,
                f"{code} 有了分市年鉴人均GDP——2027-01-02 那一轮的结论是这一格不填"
                "（与公报同源同数、年份不齐、拼不成全国尺子）",
            )

    def test_the_reason_says_why_and_not_merely_that_it_is_missing(self) -> None:
        """理由要说清**为什么**不填——不是「还没取数」。"""
        text = _city_reason()
        self.assertTrue(text, "城市层这一格没有理由了")
        # 上一轮那句话已经过期了：取数做完了。
        self.assertNotIn(
            "还没有取数",
            text,
            "理由还写着「还没有取数」——2027-01-02 那一轮已经把数取回来了",
        )
        for claim in (
            "同一个数",      # ① 与公报口径同源同数
            "年份不齐",      # ② 年份不齐
            "一把尺子",      # ③ 拼不成全国尺子
            "年平均常住人口",  # 分母口径（顺带钉死的那件事）
            "表3-9",          # 与国家年鉴尺子对齐的那件事
        ):
            self.assertIn(claim, text, f"理由里没有说清「{claim}」")

    def test_the_reason_keeps_naming_the_national_table(self) -> None:
        """理由要指出国家年鉴那一层为什么给不了分市的数（表3-9 只到省级）。"""
        self.assertIn("表3-9", _city_reason())

    def test_the_yearbook_numbers_agree_with_the_bulletins(self) -> None:
        """那一轮抄回来的数，与本市公报自己报的数**分毫不差**。

        这一条是「这一格不填」的第一条理由的凭据——若哪天它们对不上了，
        说明省年鉴那一路给的是**另一把尺子**，那时这一格的结论要重估。
        """
        cities = _cities_config()
        for code, (table, yearbook, bulletin) in SAME_AS_BULLETIN.items():
            rec = (cities.get(code) or {}).get("gdp_per_capita") or {}
            self.assertIsNotNone(
                rec.get("value"), f"{code} 连公报口径都没有了，理由要重估"
            )
            self.assertEqual(
                rec["value"], bulletin,
                f"{code}：年鉴 {table} 给 {yearbook}，公报给 {bulletin}——"
                "对不上了，说明年鉴那一路是另一把尺子",
            )
            self.assertEqual(
                rec["value"], yearbook,
                f"{code}：账本里公报口径是 {rec['value']}，"
                f"而 {table} 给的是 {yearbook}",
            )

    def test_the_yearbook_scale_matches_the_national_one(self) -> None:
        """省年鉴分市尺子与国家年鉴表3-9 是同一把尺子（对齐检验）。"""
        text = _city_reason()
        for province, (yearbook, national, diff) in ALIGNMENT.items():
            # 只认「那个数」——措辞随人变，数不该变。
            self.assertIn(
                yearbook.split()[-1],
                text,
                f"{province} 的对齐结果（{yearbook} 对 {national}）没写进理由",
            )
        # 差得有限——说明是同一把尺子，不是各算各的。
        self.assertLessEqual(max(d for _, _, d in ALIGNMENT.values()), 1.0)

    def test_the_exceptions_to_agreeing_with_the_bulletins_are_years(self) -> None:
        """「同一个数」这条理由的**反例也只能是年份差，不能是口径差**。

        安徽合肥是唯一的反例：它的公报口径停在 2024 年的 136063，而安徽年鉴
        表2-18 给的是 2025 年的 142050 ⇒ ⇒ 差的是**年份**（正是理由②说的那
        一条），不是口径 ⇒ ⇒ 它不是一把新的尺子。

        若哪天合肥的公报口径更新到 2025 年，它就该回到「分毫不差」那一列里；
        反过来，若有哪座城出现**同年但不同数**，那一格就得重估。
        """
        cities = _cities_config()
        #: 同年但不同的那些城：年鉴的数与公报的数都记在这里，供人核。
        exceptions = {
            "340100": ("合肥", 136063, 2024, 142050, 2025),
        }
        for code, (name, bulletin, b_year, yearbook, y_year) in exceptions.items():
            rec = (cities.get(code) or {}).get("gdp_per_capita") or {}
            self.assertEqual(
                rec.get("value"), bulletin, f"{name} 的公报口径数变了"
            )
            self.assertEqual(
                rec.get("year"), b_year, f"{name} 的公报口径年份变了"
            )
            self.assertNotEqual(
                b_year, y_year,
                f"{name} 现在与年鉴是同一年了——这一格不填的理由①要重估",
            )
        # 理由里要写出这个反例。
        text = _city_reason()
        self.assertIn("合肥", text, "理由里没有写出合肥这个反例")

    def test_the_cities_that_need_the_yearbook_cannot_all_be_filled(self) -> None:
        """**「年份不齐」不是「暂时不齐」，是「按现在的出版节奏补不齐」**。

        本项目有 8 座城的公报口径停在 2024 年（上海、武汉、长沙、合肥、哈尔
        滨、长春）或压根没有（大连、海口）——这 8 座正是最该由省年鉴补上的。
        若它们所在省都出了 2026 版（2025 年数据），这一层就能补齐、这一格
        也许就值得再议；**实测是补不齐**：8 座里只有 2 座所在省出了 2026 版。

        这一条把理由②钉在账本上：有人把某座城的公报口径更新到 2025 年，
        「不齐」的理由就该重估——闸门要跟着响。
        """
        cities = _cities_config()
        roster = json.loads(
            (CONFIG / "city_roster.json").read_text(encoding="utf-8")
        )
        province_of = {c["code"]: c["province"] for c in roster["cities"]}
        name_of = {c["code"]: c["name"] for c in roster["cities"]}

        need = []
        for code, row in cities.items():
            rec = row.get("gdp_per_capita") or {}
            if rec.get("value") is None or rec.get("year") != 2025:
                need.append(code)
        codes = set(PROVINCES_WITH_2026.values())
        fillable = [c for c in need if province_of.get(c) in codes]
        self.assertLess(
            len(fillable), len(need),
            f"这 {len(need)} 座城（{', '.join(name_of.get(c, c) for c in need)}）"
            f"现在都有 2025 年的数了——「年份不齐」这条理由要重估，"
            f"这一格的结论也许该重新考虑",
        )
        # 理由里要把这件事说出来。
        text = _city_reason()
        for claim in ("2024 年", "补不齐"):
            self.assertIn(claim, text, f"理由里没有说清「{claim}」")

    def test_the_cities_with_their_own_reason_still_say_the_three_claims(self) -> None:
        """**逐城专属理由不许把那三条挤掉。**

        有三座城有自己的专属理由（南昌、太原、海口），它们盖在整层理由上——
        若专属理由只说「江西的表出了」而没说「为什么这一格还是不填」，
        读者在南昌面板上就看不到那三条共同理由了。
        """
        doc = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        per_city = doc.get("cities") or {}
        for code in ("360100", "140100", "460100"):
            text = (per_city.get(code) or {}).get(METRIC) or ""
            self.assertTrue(text, f"{code} 的专属理由空了")
            for claim in ("不是一把独立的新尺子", "年份不齐", "拼不成全国一把尺子"):
                self.assertIn(claim, text, f"{code} 的专属理由把「{claim}」挤掉了")

    def test_the_reason_names_each_provinces_own_situation(self) -> None:
        """**不许把各省的情况笼统成一句「其余省只到 2024 年」**。

        这一轮差点犯这个错：把「11 个省有 2026 版」写成「其余省只到 2024 年」，
        而实际上**海南的 2026 版出了**（只是全卷没有那张表）、**浙江的书出了**
        （只是电子表格没上线）、**青海的书里根本没有那张表**——三省的状况各
        不相同，笼统一句就变成了假话。

        ⇒ ⇒ 闸门盯着：这几个省各自的情况必须出现在理由里。
        """
        text = _city_reason()
        for province, claim in (
            ("海南", "全卷没有一张分市人均GDP表"),
            ("浙江", "电子表格尚未上线"),
            ("青海", "没有分市州人均GDP表"),
            ("新疆", "2015 年"),
            ("西藏", "没有在线年鉴"),
        ):
            self.assertIn(province, text, f"理由里没有提到{province}")
            self.assertIn(claim, text, f"理由里没有说清{province}的情况")

    def test_the_province_list_in_the_reason_matches_the_gate(self) -> None:
        """**账本里数的那几个省，与闸门里数的那几个省，必须是同一批。**

        这一轮就漂过一次：账本写了 11 个省（多了江西），闸门里的清单还是 10 个
        ——两处各说各话，谁也没发现。⇒ ⇒ **两处必须互相核**。
        """
        text = _city_reason()
        # 账本里的说法：「只有 N 个省出了（广东表2-27、……、江西表1-15）」
        m = re.search(r"只有 (\d+) 个省出了", text)
        self.assertIsNotNone(m, "理由里没有数出有几个省出了 2026 版")
        said = int(m.group(1))
        self.assertEqual(
            said, len(PROVINCES_WITH_2026),
            f"理由里说 {said} 个省出了 2026 版，闸门里数的是 "
            f"{len(PROVINCES_WITH_2026)} 个——两处对不上",
        )
        # 每一个省都要在理由里被点到名。
        for province in PROVINCES_WITH_2026:
            self.assertIn(
                province,
                text,
                f"{province} 出了 2026 版，但理由里没有提到它",
            )

    def test_the_docs_say_the_same_province_count_as_the_ledger(self) -> None:
        """**文档里那个「几个省出了 2026 版」，必须与账本是同一个数。**

        这一族已经漂过两次：①账本 11 个 vs 闸门清单 10 个（上一轮抓出，加了闸门）；
        ②账本 11 个 vs README 说 10 个 vs《数据契约》说 9 个（这一轮抓出）——
        **闸门只盯着账本与闸门自己，文档就没人管了**。⇒ ⇒ **文档也得进来核**，
        否则读者在 README 上读到的「10 个省」与界面上那行理由对不上。

        ⚠️ 只核**这一族**（分市人均GDP 的 2026 版年鉴）那一句；文档里别处
        出现的「9 个省」（例如入境旅游那一族）是另一件事，不许误伤。
        """
        text = _city_reason()
        m = re.search(r"只有 (\d+) 个省出了", text)
        self.assertIsNotNone(m, "理由里没有数出有几个省出了 2026 版")
        said = int(m.group(1))

        # README：「……的 2026 版有 2025 年数据：广东、……」
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        m = re.search(r"(\d+) 个省(?:\*\*)?的 2026 版有 2025 年数据", readme)
        self.assertIsNotNone(m, "README 里没有写「几个省的 2026 版有 2025 年数据」")
        self.assertEqual(
            int(m.group(1)),
            said,
            f"README 说 {m.group(1)} 个省，账本说 {said} 个——两处对不上",
        )

        # 《数据契约》：「只有 N 个省出了」
        contracts = (ROOT / "docs" / "DATA_CONTRACTS.md").read_text(encoding="utf-8")
        m = re.search(r"各省年鉴的 2026 版（2025 年数据）只有 \*?\*?(\d+) 个省", contracts)
        self.assertIsNotNone(m, "《数据契约》里没有写「几个省出了 2026 版」")
        self.assertEqual(
            int(m.group(1)),
            said,
            f"《数据契约》说 {m.group(1)} 个省，账本说 {said} 个——两处对不上",
        )

    def test_the_docs_do_not_say_the_numbers_are_still_to_be_fetched(self) -> None:
        """**文档不许写回「待取数」**——数已经取回来了，结论是「仍然不填」。

        《数据契约》那张表原来那一行写的是「渠道已通（省级年鉴分市表），**待
        取数**」与「**取到之后可以**横向比」——两处都是这一轮之前的旧状态：
        数已经取回来了，而且取回来之后**并不能**横向比。⇒ ⇒ 读者照着旧句
        会以为只差把数抄上去。
        """
        for path in (
            ROOT / "docs" / "DATA_CONTRACTS.md",
            ROOT / "README.md",
        ):
            text = path.read_text(encoding="utf-8")
            for wrong in ("待取数", "取到之后可以"):
                # 用 assertFalse 而不是 assertNotIn：后者会把整个文件塞进失败
                # 消息里（几十万字），失败时看不出问题在哪。
                self.assertFalse(
                    wrong in text,
                    f"{path.name} 里还写着「{wrong}」——数已经取回来了，"
                    f"结论是「仍然不填」",
                )

    def test_the_reason_does_not_claim_the_channel_is_missing(self) -> None:
        """**没查就不给原因**——渠道是通的，理由不能说「取不到」。"""
        text = _city_reason()
        for wrong in ("取不到", "无法获取", "没有这个表", "查不到"):
            self.assertNotIn(
                wrong, text, f"理由里写着「{wrong}」——渠道是通的，2027-01-02 那一轮走通了"
            )


if __name__ == "__main__":
    unittest.main()

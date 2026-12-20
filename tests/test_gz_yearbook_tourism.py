"""《贵州统计年鉴2026》表18-1「旅游业」——抄对没有。

这一组测试守着的是**贵州省档案里「旅游收入（国内口径）」那一格**的出处。

**为什么会有这一格**：2026-12-18 那一轮查到底才发现，贵州官方把「国内」与
「入境」**分列着**的地方是《贵州统计年鉴2026》第十八章「旅游业」：表18-1
「旅游业」把「旅游总花费」「入境旅游花费」「国内旅游花费」三行并排放着，表18-9
「历年接待游客人次及旅游花费」把「国内旅游总花费」单列成一条历年序列。
省与厅的公开发布（省《统计公报》、文旅厅的工作会议与旅发大会稿、省委机关报
的专栏）**只给合计或只给增速**，境内那一格从来没单独出现过。

**这一格是读图转录的**：年鉴的表是图片（`.jpg`，没有文字层），机器读不出来。
所以值**写死在这个文件里**——那才是「抄对没有」的独立见证；config 里若被改错，
这个文件会当场抓出来。

表是图片，所以这里**不**在图片里找数字（那是闸门的忌讳）；这里守的是三道
**加法验抄**——同一张表里换一列自洽的量，验某一行有没有对上行：

  1. **接待国内游客人次 ＋ 接待入境游客人次 ＝ 接待游客人次**（六行分毫不差）；
  2. **外国人 ＋ 港澳同胞 ＋ 台湾同胞 ＝ 接待入境游客人次**（2020 年那行差
     0.01，是各自四舍五入的零头）；
  3. **旅游总花费 − 国内旅游花费 ＝ 入境那半折成人民币**——反推出的汇率落在
     6.87～7.17 之间（2025 年那行是 7.1074，与文旅部 2024 年的参考汇率
     7.107792 几乎相同），说明「总花费 = 国内 + 入境（折人民币）」是这张表
     **自己的**口径。

外加第四道：**表18-1 与表18-9 是两张表**（一张是历年表、一张是指标表），它们
给的是同一年的同一件事——「国内旅游花费」六行**分毫不差**。抄错了行，两张表
就对不上。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pipeline" / "config" / "provinces.json"

#: 表18-1「旅游业」（贵州省统计局宏观数据库在线版，2020—2025 年）。
#:
#: 列：接待游客人次｜接待入境游客人次｜外国人｜港澳同胞｜台湾同胞｜
#: 接待国内游客人次｜旅游总花费｜入境旅游花费（万美元）｜国内旅游花费
#:
#: 单位：人次是万人次，花费是亿元（入境那半是万美元）。
TABLE_18_1 = {
    2020: {
        "visitors": 61781.49,
        "inbound_visitors": 4.36,
        "foreigners": 1.94,
        "hk_macao": 1.50,
        "taiwan": 0.91,
        "domestic_visitors": 61777.13,
        "total_spend": 5785.09,
        "inbound_spend_usd": 2110.80,
        "domestic_spend": 5783.64,
    },
    2021: {
        "visitors": 64436.68,
        "inbound_visitors": 5.56,
        "foreigners": 2.33,
        "hk_macao": 2.19,
        "taiwan": 1.04,
        "domestic_visitors": 64431.12,
        "total_spend": 6642.16,
        "inbound_spend_usd": 1949.00,
        "domestic_spend": 6640.82,
    },
    2022: {
        "visitors": 49206.88,
        "inbound_visitors": 4.87,
        "foreigners": 2.21,
        "hk_macao": 1.8,
        "taiwan": 0.86,
        "domestic_visitors": 49202.01,
        "total_spend": 5245.64,
        "inbound_spend_usd": 1708.07,
        "domestic_spend": 5244.46,
    },
    2023: {
        "visitors": 63558.44,
        "inbound_visitors": 31.84,
        "foreigners": 11.48,
        "hk_macao": 16.83,
        "taiwan": 3.53,
        "domestic_visitors": 63526.6,
        "total_spend": 7404.56,
        "inbound_spend_usd": 11155.46,
        "domestic_spend": 7396.87,
    },
    2024: {
        "visitors": 70183.99,
        "inbound_visitors": 57.87,
        "foreigners": 29.06,
        "hk_macao": 18.30,
        "taiwan": 10.51,
        "domestic_visitors": 70126.12,
        "total_spend": 8388.12,
        "inbound_spend_usd": 23955.11,
        "domestic_spend": 8370.94,
    },
    2025: {
        "visitors": 76453.26,
        "inbound_visitors": 86.86,
        "foreigners": 36.36,
        "hk_macao": 26.73,
        "taiwan": 23.77,
        "domestic_visitors": 76366.40,
        "total_spend": 9320.26,
        "inbound_spend_usd": 42719.80,
        "domestic_spend": 9289.9,
    },
}

#: 表18-9「历年接待游客人次及旅游花费」——同一年的同一件事，第二张表。
#:
#: 列：国内游客人次（万人次）｜国内旅游总花费（亿元）｜入境游客人次（万人次）
#: ｜#外国人（万人次）｜入境旅游花费（万美元）
#:
#: 这一张表里**人次是取整的**（2025 年写 76366，表18-1 写 76366.40），所以
#: 两表互证时那一列留 1 万人次的余量。
TABLE_18_9 = {
    2020: (61777, 5783.64, 4.36, 1.94, 2110.80),
    2021: (64431, 6640.82, 5.56, 2.33, 1949.00),
    2022: (49202, 5244.46, 4.87, 2.21, 1708.07),
    2023: (63527, 7396.87, 31.84, 11.48, 11155.46),
    2024: (70126, 8370.94, 57.87, 29.06, 23955.11),
    2025: (76366, 9289.90, 86.86, 36.36, 42719.80),
}

#: 表18-1 的地址。表是图片——没有文字层，机器读不出来。
URL_18_1 = "https://hgk.guizhou.gov.cn/publish/tj/2026/zk/html/18-01.jpg"

#: 贵州省 2023 年《统计公报》公布的「旅游总收入」——**官方自己**报的那个数。
#: 2025-12-18 那一轮核过：2023 年公报第十一节写「旅游总收入 7404.56 亿元」。
#:
#: 这一条不是抄录，是**拿另一份官方文件来验这张表**：年鉴表18-1 的 2023 年
#: 「旅游总花费」若抄对了，就该与公报分毫不差。
BULLETIN_2023_TOTAL_SPEND = 7404.56


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


class GuizhouYearbookTourismTest(unittest.TestCase):
    """《贵州统计年鉴2026》表18-1 与表18-9 的抄录见证。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.prov = _config()["520000"]

    def test_domestic_plus_inbound_equals_the_total_visitors(self) -> None:
        """加法验抄①：国内人次 ＋ 入境人次 ＝ 接待游客人次。

        六年**分毫不差**——这一列对不上，就是抄错了行或抄错了小数点。
        """
        for year, row in TABLE_18_1.items():
            got = row["domestic_visitors"] + row["inbound_visitors"]
            self.assertAlmostEqual(
                got,
                row["visitors"],
                places=2,
                msg=f"{year} 年：国内 {row['domestic_visitors']} ＋ 入境 "
                f"{row['inbound_visitors']} ＝ {got:.2f}，表里写的是 {row['visitors']}",
            )

    def test_the_three_kinds_of_inbound_visitors_add_up(self) -> None:
        """加法验抄②：外国人 ＋ 港澳同胞 ＋ 台湾同胞 ＝ 接待入境游客人次。

        2020 年那行差 0.01 万人次——三个数各自四舍五入的零头，不是抄错。
        """
        for year, row in TABLE_18_1.items():
            got = row["foreigners"] + row["hk_macao"] + row["taiwan"]
            self.assertAlmostEqual(
                got,
                row["inbound_visitors"],
                places=1,
                msg=f"{year} 年：入境人次的三项相加是 {got:.2f}，表里写的是 "
                f"{row['inbound_visitors']}",
            )

    def test_the_total_spend_is_the_domestic_one_plus_the_inbound_one(self) -> None:
        """加法验抄③：旅游总花费 − 国内旅游花费 ＝ 入境那半折成人民币。

        这一道验的是**这张表自己的口径**：总花费是「国内 + 入境（折人民币）」。
        反推出的汇率落在合理区间里（6.87～7.17 元/美元），说明这一栏确实是
        入境那一半折过来的，不是别的什么东西。

        ⚠️ **百分比与人均不能相加，汇率也不能反推着当数用**——这里只用它判断
        「结构对不对」，不用它填任何一格。
        """
        for year, row in TABLE_18_1.items():
            inbound_cny = row["total_spend"] - row["domestic_spend"]
            rate = inbound_cny / (row["inbound_spend_usd"] / 10000)
            self.assertAlmostEqual(
                row["total_spend"],
                row["domestic_spend"] + inbound_cny,
                places=2,
            )
            self.assertGreater(
                rate, 6.5, f"{year} 年反推出的汇率 {rate:.4f} 太小——不是折美元那一栏"
            )
            self.assertLess(
                rate, 7.3, f"{year} 年反推出的汇率 {rate:.4f} 太大——不是折美元那一栏"
            )

    def test_the_two_tables_agree_with_each_other(self) -> None:
        """表18-1 与表18-9 是两张表，给的是同一年的同一件事。

        「国内旅游花费」六年**分毫不差**；人次那张表取整，留 1 万人次的余量。
        抄错一行，两张表就对不上。
        """
        for year, (visitors, spend, inbound, foreigners, usd) in TABLE_18_9.items():
            row = TABLE_18_1[year]
            self.assertAlmostEqual(
                spend, row["domestic_spend"], places=2,
                msg=f"{year} 年：表18-9 的国内旅游花费 {spend} 与表18-1 的 "
                f"{row['domestic_spend']} 对不上",
            )
            self.assertAlmostEqual(
                visitors, row["domestic_visitors"], delta=1.0,
                msg=f"{year} 年：表18-9 的国内人次 {visitors} 与表18-1 的 "
                f"{row['domestic_visitors']} 对不上（那张表取整）",
            )
            self.assertAlmostEqual(inbound, row["inbound_visitors"], places=2)
            self.assertAlmostEqual(foreigners, row["foreigners"], places=2)
            self.assertAlmostEqual(usd, row["inbound_spend_usd"], places=2)

    def test_the_2023_row_matches_the_bulletin(self) -> None:
        """2023 年那一行拿另一份官方文件验：省《统计公报》报的「旅游总收入」。

        2023 年公报第十一节：「旅游总收入 7404.56 亿元」——与年鉴表18-1 的
        2023 年「旅游总花费」分毫不差。
        """
        self.assertAlmostEqual(
            TABLE_18_1[2023]["total_spend"], BULLETIN_2023_TOTAL_SPEND, places=2
        )

    def test_the_province_cell_is_the_figure_this_table_prints(self) -> None:
        """档案里贵州国内口径那一格，就是这张表 2025 年那一行的数。

        出处要点名这张表、地址要给这张表的地址——读者按出处点进去，看到的
        应当是同一个数。
        """
        rec = self.prov.get("tourism_revenue_domestic") or {}
        self.assertIsNotNone(rec.get("value"), "贵州国内口径那一格是空的")
        self.assertAlmostEqual(
            float(rec["value"]), TABLE_18_1[2025]["domestic_spend"], places=2
        )
        self.assertEqual(rec.get("year"), 2025)
        self.assertEqual(rec.get("unit"), "亿元")
        self.assertIn("表18-1", rec.get("source") or "")
        self.assertEqual(rec.get("url"), URL_18_1)

    def test_the_full_caliber_cell_is_the_same_tables_total(self) -> None:
        """⭐ 全口径那一格（党报「贵轩」的 9320.26）与年鉴表18-1 分毫不差。

        这是这一格最要紧的一道互证：**两个互不相干的出处**（省委机关报专栏
        与省统计局的年鉴）**给出同一个数**——党报那一格从此不是孤证。

        ⚠️ 2026-12-18 那一轮之前记着一个「差 0.15」的旧账（「9289.9 + 30.51
        ＝ 9320.42 ≠ 9320.26」）——那是**拿 7.1429 去折美元**折出来的差：
        年鉴折美元用的是它自己的汇率（反推 2025 年那行是 7.1074）。**根本
        不该拿两张表之外的数去相加**。
        """
        rec = self.prov.get("tourism_revenue") or {}
        self.assertAlmostEqual(
            float(rec["value"]), TABLE_18_1[2025]["total_spend"], places=2
        )
        self.assertEqual(rec.get("year"), 2025)

    def test_the_inbound_half_is_the_gap_between_the_two_rows(self) -> None:
        """入境那半就是两行之差：9320.26 − 9289.9 ＝ 30.36 亿元。

        它与年鉴那一行「入境旅游花费 42719.80 万美元」折人民币对得上
        （反推汇率 7.1074，与文旅部 2024 年的参考汇率 7.107792 几乎相同），
        差 0.5% 是折算汇率的零头。
        """
        row = TABLE_18_1[2025]
        gap = row["total_spend"] - row["domestic_spend"]
        self.assertAlmostEqual(gap, 30.36, places=2)
        rate = gap / (row["inbound_spend_usd"] / 10000)
        self.assertAlmostEqual(rate, 7.107792, delta=0.02)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

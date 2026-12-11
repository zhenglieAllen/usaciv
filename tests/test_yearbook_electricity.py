"""发电量这一层：一把尺子。

这一层原来是最不齐的一层：19 个省报的是各省公报自己那个口径（多半是**规模
以上工业发电量**），12 个省用的是《中国统计年鉴》表9-19 的**全社会发电量**，
两种口径差 8%—12%，画在一张图上比是假的。

现在这一层统一成全国一把尺子：31 个省都用表9-19 的全社会发电量（2024 年），
全国那一行是 100868.81，31 个省相加是 100868.83——差 0.02 是各行四舍五入。
各省公报自己报的那个数没有丢，另有单独一格（`electricity_local`）。

这里守四件事：

  * **一把尺子**：31 个省同一口径、同一时点，图层与省档案是同一批数；
  * **加起来对得上**：31 个省的和 ≈ 全国那一行——读者自己就能验；
  * **没丢数**：各省公报自己报的数还在另一格里，且与年鉴那个数确实不同
    （规上的一定偏低），不是抄错了；
  * **历史不接错**：年鉴只有一年，所以「历年」那一栏里不该出现发电量这一行
    （一年的数不叫时间轴）；各省自己报的那把尺子的历史照旧在。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"

#: 全国那一行：表9-19 里「全国」的发电量。
NATIONAL = 100868.81

#: 表9-19「分地区主要能源产品产量（2024年）」的发电量列，人工逐行核对。
YEARBOOK = {
    "110000": 455.64, "120000": 879.95, "130000": 4334.58, "140000": 4629.49,
    "150000": 8344.00, "210000": 2379.37, "220000": 1179.62, "230000": 1372.34,
    "310000": 1078.02, "320000": 6807.37, "330000": 4983.55, "340000": 3863.46,
    "350000": 3584.41, "360000": 1963.38, "370000": 6773.25, "410000": 3832.45,
    "420000": 3498.65, "430000": 1900.11, "440000": 7354.51, "450000": 2602.85,
    "460000": 515.29, "500000": 1210.10, "510000": 5307.27, "520000": 2556.10,
    "530000": 4646.34, "540000": 171.63, "610000": 3374.06, "620000": 2271.50,
    "630000": 1153.50, "640000": 2368.02, "650000": 5478.02,
}

#: 各省公报自己报的那个数是**规模以上工业**口径的——表题写着「规模以上工业企业
#: 主要产品产量」，或那句话跟在「规模以上工业原煤产量」后面。它们比年鉴的全
#: 社会数低（浙江、宁夏几乎一样高：那两个省的规上与全社会几乎重合）。
INDUSTRIAL = (
    "230000", "330000", "340000", "350000", "360000", "410000", "430000", "440000",
    "450000", "510000", "530000", "540000", "610000", "630000", "640000", "650000",
)

#: 那 3 个省公报报的就是全社会：山西在能源段，内蒙古那句的增长率与年鉴同年
#: 分毫不差，吉林那张表是「主要能源产品产量」（含火力发电量）。
WHOLE_SOCIETY = ("140000", "150000", "220000")


def _built(name: str):
    return json.loads((WEB_DATA / name).read_text(encoding="utf-8"))


class TestOneRuler(unittest.TestCase):
    """这一层是一把尺子：31 个省同一口径、同一时点。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("provinces")
        cls.rows = {r["code"]: r for r in _built("provinces.json")}

    def test_every_province_has_the_yearbook_figure(self):
        for code, value in YEARBOOK.items():
            rec = self.cfg[code]["electricity"]
            self.assertEqual(rec["value"], value, f"{code} 的发电量不对")
            self.assertEqual(rec["unit"], "亿千瓦时")
            self.assertEqual(rec["year"], 2024)
            self.assertIn("表9-19", rec["source"])
            self.assertEqual(level_of(rec, vintage()), "yearbook")

    def test_the_thirty_one_sum_to_the_national_figure(self):
        """31 个省加起来 ≈ 全国那一行——这是抄对没抄错的证据。"""
        total = round(sum(v for v in YEARBOOK.values()), 2)
        self.assertAlmostEqual(total, NATIONAL, delta=0.05)

    def test_the_nation_uses_the_same_ruler(self):
        """全国那一格必须与各省同一把尺子、同一时点，否则「全国」的比值是
        拿两把尺子比。"""
        nation = load_config("nation")["electricity"]
        self.assertEqual(nation["value"], NATIONAL)
        self.assertEqual(nation["year"], 2024)
        self.assertIn("表9-19", nation["source"])

    def test_the_layer_and_the_profile_are_the_same_numbers(self):
        """图层画的与省档案里的是同一批数——差一个就会「图与档案不是同一批数」。"""
        lens = [l for l in _built("lenses.json")["lenses"] if l["id"] == "energy"][0]
        values = {v for v in lens["values"] if v is not None}
        for code, value in YEARBOOK.items():
            self.assertIn(value, values, f"{code} 的发电量没画到图上")
        self.assertEqual(lens["year"], 2024)
        self.assertIn("都是 2024 年的", lens["year_note"])

    def test_the_built_profiles_carry_the_yearbook_figure(self):
        for code, value in YEARBOOK.items():
            rec = self.rows[code]["metrics"]["electricity"]
            self.assertEqual(rec["value"], value)
            self.assertEqual(rec["year"], 2024)


class TestTheOtherRulerIsKept(unittest.TestCase):
    """各省公报自己报的那个数还在另一格里。"""

    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config("provinces")

    def test_the_bulletins_own_figure_is_kept(self):
        kept = [
            code
            for code, row in self.cfg.items()
            if isinstance(row.get("electricity_local"), dict)
            and row["electricity_local"].get("value") is not None
        ]
        self.assertEqual(len(kept), 19, f"保留的公报口径发电量不对：{sorted(kept)}")

    def test_the_industrial_figures_are_really_smaller(self):
        """规上口径高不过全社会。

        同年的（2024 那几个）直接比：规上 ≤ 全社会。浙江与宁夏几乎一样高
        （那个省的规上与全社会几乎重合），黑龙江与青海低一截。
        2025 年的那几个与年鉴差一年，所以拿「全社会基准 + 一年」做上限——
        高过 10% 就不是同一个量了。
        """
        same_year = ("230000", "330000", "630000", "640000")
        for code in same_year:
            local = self.cfg[code]["electricity_local"]["value"]
            yearbook = self.cfg[code]["electricity"]["value"]
            self.assertLessEqual(local, yearbook, f"{code} 的规上数高过全社会数")
        for code in INDUSTRIAL:
            local = self.cfg[code]["electricity_local"]["value"]
            yearbook = self.cfg[code]["electricity"]["value"]
            self.assertLess(local, yearbook * 1.1, f"{code} 的规上数高得不像规上")

    def test_the_whole_society_figures_are_not_smaller(self):
        """那 3 个省公报报的就是全社会——它们的数与年鉴那个数相等或更高
        （年份更新）。"""
        for code in WHOLE_SOCIETY:
            local = self.cfg[code]["electricity_local"]["value"]
            yearbook = self.cfg[code]["electricity"]["value"]
            self.assertGreaterEqual(local * 0.99, yearbook, f"{code} 低了，那不是全社会口径")
            self.assertIn("全社会口径", self.cfg[code]["electricity_local"]["note"])

    def test_the_caliber_is_written_down(self):
        """每一条都写明它是什么口径——读者不能靠猜。"""
        for code in INDUSTRIAL:
            self.assertIn("规模以上工业口径", self.cfg[code]["electricity_local"]["note"], code)
        for code in WHOLE_SOCIETY:
            self.assertIn("全社会口径", self.cfg[code]["electricity_local"]["note"], code)


class TestTheTimeline(unittest.TestCase):
    """历年那一栏：一年的数不叫时间轴。"""

    @classmethod
    def setUpClass(cls):
        cls.history = _built("history.json")["provinces"]

    def test_no_province_has_a_one_year_electricity_line(self):
        """年鉴只有 2024 一年，所以「发电量」这一行不该出现（只有两点以上
        才上时间轴）。"""
        with_line = [
            code
            for code, series in self.history.items()
            if "electricity" in series
        ]
        self.assertEqual(with_line, [], f"这些省多了一条只有一年的发电量线：{with_line}")

    def test_the_local_lines_are_whole_lines(self):
        """各省自己报的那把尺子的历史照旧在，而且每一个点都来自公报。"""
        n = 0
        for code, series in self.history.items():
            line = series.get("electricity_local")
            if not line:
                continue
            n += 1
            self.assertGreaterEqual(len(line), 2, f"{code} 的线只有一个点")
            for point in line:
                self.assertIn("公报", point["source"] or "", f"{code} 的点不是从公报来的")
        self.assertGreaterEqual(n, 20, "各省自己报的那把尺子的历史少得可疑")


if __name__ == "__main__":
    unittest.main()

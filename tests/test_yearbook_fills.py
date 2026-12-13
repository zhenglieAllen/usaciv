"""年鉴补上的那两个数：普通高等学校数与发电量。

这两项都出自《中国统计年鉴2025》的分省表：

  * **表21-15「分地区普通、职业高等学校情况（2024年）」**——学校数（所）。
    最早是给 13 个省补空（公报里没有这一项的），后来**整层统一**成这一张表
    （31 个省同一把尺子、同一时点，全国那一行 2870 所与 31 个省相加分毫不
    差）；各省公报自己报的那个数（16 个省 2025 年）另存一格，没有丢。
    整层的事由 `tests/test_universities_yearbook.py` 守。
  * **表9-19「分地区主要能源产品产量」**——发电量（亿千瓦时），先补了 12 个省，
    后来**整层统一**成这一张表（31 个省同一把尺子、同一时点，全国那一行
    100868.81 与 31 个省相加的 100868.83 相差 0.02）；各省公报自己报的那个数
    （多半是规模以上工业口径）另存一格，没有丢。整层的事由
    `tests/test_yearbook_electricity.py` 守。

表是**图片**（年鉴以 .jpg 发布，没有文本层），数字是人工逐行核对的。
核对的办法是拿同一张表里别的列与别的来源对照：表21-15 的学校数与各省
2024 年公报逐个吻合，表9-19 的发电量与全国合计对得上。

这里守三件事：填的省是对的、值是对的、口径写清楚了。
"""

from __future__ import annotations

import unittest

from pipeline.core.provenance import level_of, vintage
from pipeline.core.stats import load_config


class TestTheYearbookFills(unittest.TestCase):
    """这一轮用年鉴的分省表补上的数：口径对得上，标记是「年鉴口径」。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_config("provinces")

    def test_the_universities_we_took_from_the_yearbook(self):
        """表21-15「分地区普通、职业高等学校情况（2024年）」。

        最早只给 13 个省补空，现在整层都是这一张表：31 个省同一把尺子。
        """
        expect = {
            "110000": 92, "120000": 56, "130000": 129, "140000": 83, "150000": 54,
            "210000": 114, "220000": 67, "230000": 78, "310000": 69, "320000": 172,
            "330000": 109, "340000": 125, "350000": 88, "360000": 111, "370000": 161,
            "410000": 174, "420000": 133, "430000": 140, "440000": 165, "450000": 89,
            "460000": 26, "500000": 73, "510000": 139, "520000": 80, "530000": 91,
            "540000": 7, "610000": 97, "620000": 50, "630000": 13, "640000": 22,
            "650000": 63,
        }
        for code, value in expect.items():
            rec = self.rows[code]["universities_yearbook"]
            self.assertEqual(rec["value"], value, f"{code} 的高校数不对")
            self.assertEqual(rec["unit"], "所")
            self.assertEqual(rec["year"], 2024)
            self.assertIn("表21-15", rec["source"])
            self.assertEqual(level_of(rec, vintage()), "yearbook")

    def test_the_electricity_we_took_from_the_yearbook(self):
        """表9-19「分地区主要能源产品产量」，全社会发电量（2024年）。"""
        expect = {
            "110000": 455.64, "120000": 879.95, "130000": 4334.58, "210000": 2379.37,
            "310000": 1078.02, "320000": 6807.37, "370000": 6773.25, "420000": 3498.65,
            "460000": 515.29, "500000": 1210.10, "520000": 2556.10, "620000": 2271.50,
        }
        for code, value in expect.items():
            rec = self.rows[code]["electricity"]
            self.assertEqual(rec["value"], value, f"{code} 的发电量不对")
            self.assertEqual(rec["unit"], "亿千瓦时")
            self.assertEqual(rec["year"], 2024)
            self.assertIn("表9-19", rec["source"])
            self.assertEqual(level_of(rec, vintage()), "yearbook")
            # 口径写清楚：全社会发电量 ≠ 规模以上工业发电量。
            self.assertIn("全社会", rec["note"])

    def test_no_province_is_left_without_these_two(self):
        for metric in ("universities_yearbook", "electricity"):
            missing = [
                code
                for code, row in self.rows.items()
                if not (isinstance(row.get(metric), dict) and row[metric].get("value") is not None)
            ]
            self.assertEqual(missing, [], f"这些省还没有{metric}：{missing}")



"""年鉴补上的那两个数：普通高等学校数与发电量。

这两项都出自《中国统计年鉴2026》的分省表：

  * **表21-15「分地区普通、职业高等学校情况（2025年）」**——学校数（所）。
    最早是给 13 个省补空（公报里没有这一项的），后来**整层统一**成这一张表
    （31 个省同一把尺子、同一时点，全国那一行 2919 所与 31 个省相加分毫不
    差）；各省公报自己报的那个数（16 个省 2025 年）另存一格，没有丢。
    整层的事由 `tests/test_universities_yearbook.py` 守。
  * **表9-19「分地区主要能源产品产量」**——发电量（亿千瓦时），先补了 12 个省，
    后来**整层统一**成这一张表（31 个省同一把尺子、同一时点，全国那一行
    105752.49 与 31 个省相加的 105752.51 相差 0.02）；各省公报自己报的那个数
    （多半是规模以上工业口径）另存一格，没有丢。整层的事由
    `tests/test_yearbook_electricity.py` 守。

表是**图片**（年鉴以 .jpg 发布，没有文本层），数字是人工逐行核对的。
核对的办法是拿同一张表里别的列与别的来源对照：表21-15 的学校数与各省
2025 年公报逐个吻合，表9-19 的发电量与全国合计对得上。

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
        """表21-15「分地区普通、职业高等学校情况（2025年）」。

        最早只给 13 个省补空，现在整层都是这一张表：31 个省同一把尺子。
        """
        expect = {
            "110000": 92,  # 北京
            "120000": 56,  # 天津
            "130000": 131,  # 河北
            "140000": 82,  # 山西
            "150000": 54,  # 内蒙古
            "210000": 114,  # 辽宁
            "220000": 68,  # 吉林
            "230000": 80,  # 黑龙江
            "310000": 69,  # 上海
            "320000": 175,  # 江苏
            "330000": 111,  # 浙江
            "340000": 126,  # 安徽
            "350000": 90,  # 福建
            "360000": 117,  # 江西
            "370000": 167,  # 山东
            "410000": 178,  # 河南
            "420000": 134,  # 湖北
            "430000": 147,  # 湖南
            "440000": 166,  # 广东
            "450000": 89,  # 广西
            "460000": 28,  # 海南
            "500000": 75,  # 重庆
            "510000": 141,  # 四川
            "520000": 80,  # 贵州
            "530000": 92,  # 云南
            "540000": 8,  # 西藏
            "610000": 98,  # 陕西
            "620000": 49,  # 甘肃
            "630000": 13,  # 青海
            "640000": 22,  # 宁夏
            "650000": 67,  # 新疆
        }
        for code, value in expect.items():
            rec = self.rows[code]["universities_yearbook"]
            self.assertEqual(rec["value"], value, f"{code} 的高校数不对")
            self.assertEqual(rec["unit"], "所")
            self.assertEqual(rec["year"], 2025)
            self.assertIn("表21-15", rec["source"])
            self.assertEqual(level_of(rec, vintage()), "yearbook")

    def test_the_electricity_we_took_from_the_yearbook(self):
        """表9-19「分地区主要能源产品产量」，全社会发电量（2025年）。"""
        expect = {
            "110000": 471.92,  # 北京
            "120000": 854.29,  # 天津
            "130000": 4674.04,  # 河北
            "210000": 2552.54,  # 辽宁
            "310000": 1085.24,  # 上海
            "320000": 7175.27,  # 江苏
            "370000": 6963.87,  # 山东
            "420000": 3620.53,  # 湖北
            "460000": 540.63,  # 海南
            "500000": 1210.99,  # 重庆
            "520000": 2734.57,  # 贵州
            "620000": 2590.43,  # 甘肃
        }
        for code, value in expect.items():
            rec = self.rows[code]["electricity"]
            self.assertEqual(rec["value"], value, f"{code} 的发电量不对")
            self.assertEqual(rec["unit"], "亿千瓦时")
            self.assertEqual(rec["year"], 2025)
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



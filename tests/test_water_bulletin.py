"""水利部《中国水资源公报》的表6：pipeline/sources/water_bulletin.py。

这个数据源守的是三条：

* 31 个省级行政区一个不缺——缺了就报错，不出「只有几个省有」的数据；
* 全国合计也在表里，所以分省与全国是同一套口径下的两个数；
* 列没有读串——每行都验一遍「水资源总量 = 地表水资源量 + 地下水与地表水资源
  不重复量」，这条恒等式破了就是列错位了。

真实 PDF 有 112 MiB，CI 里没有，所以那部分会跳过；规则那一层用造出来的行测。
"""

import unittest
from unittest import mock

from pipeline.core.paths import RAW
from pipeline.sources.water_bulletin import (
    COLUMNS,
    FILE_NAME,
    PAGE,
    PROVINCES,
    UNIT,
    YEAR,
    _check_identity,
    parse_table,
    records,
)

PDF_PATH = RAW / "water_bulletin" / FILE_NAME


def _line(name, values):
    """One line of 表6, as the reader hands it over."""
    from pipeline.core.pdftable import Field

    fields = [Field(0.0, 10.0, name)]
    x = 60.0
    for v in values:
        fields.append(Field(x, x + 10.0, v))
        x += 40.0
    return fields


class TestParseTable(unittest.TestCase):
    def setUp(self):
        lines = [
            _line("省 级 行 政 区", ["降水量/mm", "地表水资源量/亿m³"]),
            _line("全 国", ["683.4", "26034.0", "8105.6", "1195.3", "27229.3"]),
            _line("北 京", ["917.0", "35.7", "46.1", "26.1", "61.8"]),
            _line("重 庆", ["1220.5", "580.0", "111.3", "0.0", "580.0"]),
            _line("江 苏", ["988.5", "295.7", "112.4", "60.8", "356.5"]),
        ]
        with mock.patch(
            "pipeline.sources.water_bulletin.read_page_lines", return_value=lines
        ):
            self.rows = parse_table(b"")

    def test_the_national_row_is_taken_out_of_the_provinces(self):
        self.assertIn("national", self.rows)
        self.assertEqual(self.rows["national"]["water_total"], 27229.3)

    def test_a_province_is_read_with_its_own_row(self):
        row = self.rows["重庆"]
        self.assertEqual(row["water_total"], 580.0)
        self.assertEqual(row["surface_water"], 580.0)
        self.assertEqual(row["groundwater_nonduplicate"], 0.0)

    def test_the_line_it_came_from_is_kept(self):
        self.assertIn("重庆", self.rows["重庆"]["raw"])
        self.assertIn("580.0", self.rows["重庆"]["raw"])

    def test_the_columns_keep_their_order(self):
        row = self.rows["江苏"]
        self.assertEqual(list(row)[: len(COLUMNS)], list(COLUMNS))


class TestIdentity(unittest.TestCase):
    def test_a_row_whose_columns_are_shifted_is_caught(self):
        rows = {
            "江苏": {
                "surface_water": 295.7,
                "groundwater_nonduplicate": 60.8,
                "water_total": 112.4,  # 错位：这是地下水那一列
            }
        }
        with self.assertRaises(RuntimeError):
            _check_identity(rows)

    def test_a_row_that_adds_up_passes(self):
        rows = {
            "江苏": {
                "surface_water": 295.7,
                "groundwater_nonduplicate": 60.8,
                "water_total": 356.5,
            }
        }
        _check_identity(rows)  # 不抛异常就是过了


class TestRecords(unittest.TestCase):
    def setUp(self):
        rows = {
            "national": {"water_total": 27229.3, "raw": "全国 27229.3"},
            "重庆": {"water_total": 580.0, "raw": "重庆 580.0"},
        }
        self.records = records(rows)

    def test_a_record_says_where_it_came_from(self):
        rec = self.records["province"]["重庆"]["water_resources"]
        self.assertEqual(rec["value"], 580.0)
        self.assertEqual(rec["unit"], UNIT)
        self.assertEqual(rec["year"], YEAR)
        self.assertIs(rec["verified"], True)
        self.assertIn("重庆", rec["note"])

    def test_the_national_total_is_a_record_too(self):
        rec = self.records["national"]["water_resources"]
        self.assertEqual(rec["value"], 27229.3)


@unittest.skipUnless(PDF_PATH.exists(), "还没有下载《中国水资源公报2025》")
class TestTheRealTable(unittest.TestCase):
    """那份 PDF 本身：读出来的东西必须真的在表里。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_table(PDF_PATH.read_bytes())

    def test_every_province_is_there(self):
        missing = [p for p in PROVINCES if p not in self.rows]
        self.assertEqual(missing, [], f"表6 里缺这些省：{'、'.join(missing)}")

    def test_the_national_total_is_there_too(self):
        self.assertIn("national", self.rows)
        self.assertEqual(self.rows["national"]["water_total"], 27229.3)

    def test_every_row_adds_up(self):
        _check_identity(self.rows)

    def test_the_page_is_the_one_the_table_is_on(self):
        self.assertEqual(PAGE, 18)


if __name__ == "__main__":
    unittest.main()

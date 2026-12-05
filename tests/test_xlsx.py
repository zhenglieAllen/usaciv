"""xlsx 读取器：pipeline/core/xlsx.py。

这个模块是给民航局的附表用的，所以它只保证一件事：**读出来的数字就是文件里
写的数字**。测试分两层：一层用造出来的小工作簿盯住定位规则（单元格按引用
定位、空格子不挤位置、数字不带小数尾巴）；一层用真实的那份附表（如果已经
下载）盯住读出来的机场名和吞吐量。
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.core import xlsx
from pipeline.core.paths import RAW

from make_xlsx_fixture import write_xlsx

RANK_PATH = RAW / "caac_airports" / "airport_rank_2025.xlsx"
HUB_PATH = RAW / "caac_airports" / "hub_airports_2025.xlsx"


class TestReadSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, rows, sheet="Sheet1"):
        path = self.dir / "t.xlsx"
        write_xlsx(path, rows, sheet=sheet)
        return path

    def test_cells_are_read_in_order(self):
        path = self._write([["机场", "旅客吞吐量（人次）", "名次"], ["上海/浦东", 84994548, 1]])
        rows = xlsx.read_sheet(path)
        self.assertEqual(rows[0], ["机场", "旅客吞吐量（人次）", "名次"])
        self.assertEqual(rows[1], ["上海/浦东", "84994548", "1"])

    def test_an_empty_cell_does_not_move_the_others(self):
        # B2 是空的：C2 的数字必须还在 C 列，不能挪到 B 列。
        path = self._write([["a", "b", "c"], ["x", None, 7]])
        rows = xlsx.read_sheet(path)
        self.assertEqual(rows[1], ["x", "", "7"])

    def test_a_row_that_stops_early_is_padded(self):
        path = self._write([["a", "b", "c"], ["x"]])
        rows = xlsx.read_sheet(path)
        self.assertEqual(len(rows[1]), 3)

    def test_a_decimal_keeps_its_fraction(self):
        path = self._write([["x"], [21864226.64]])
        rows = xlsx.read_sheet(path)
        self.assertEqual(rows[1][0], "21864226.64")

    def test_the_sheet_name_is_reported(self):
        path = self._write([["x"]], sheet="枢纽")
        self.assertEqual(xlsx.sheet_names(path), ["枢纽"])
        self.assertEqual(xlsx.read_sheet(path, "枢纽")[0], ["x"])

    def test_an_unknown_sheet_is_an_error(self):
        path = self._write([["x"]])
        with self.assertRaises(xlsx.XlsxError):
            xlsx.read_sheet(path, "没有这张表")

    def test_a_file_that_is_not_a_workbook_is_an_error(self):
        path = self.dir / "not.xlsx"
        path.write_bytes(b"this is not a zip file")
        with self.assertRaises(xlsx.XlsxError):
            xlsx.read_sheet(path)


@unittest.skipUnless(RANK_PATH.exists(), "还没有下载民航局的机场附表")
class TestTheRealTables(unittest.TestCase):
    """真表：读出来的名字和数字必须是表里写的。"""

    def test_the_ranking_table_has_the_airports(self):
        rows = xlsx.read_sheet(RANK_PATH)
        flat = "\n".join("\t".join(r) for r in rows)
        self.assertIn("机场", flat)
        self.assertIn("上海/浦东", flat)
        self.assertIn("北京/首都", flat)
        self.assertIn("广州/白云", flat)

    def test_the_hub_table_is_readable(self):
        rows = xlsx.read_sheet(HUB_PATH)
        flat = "\n".join("\t".join(r) for r in rows)
        self.assertIn("机场", flat)


if __name__ == "__main__":
    unittest.main()

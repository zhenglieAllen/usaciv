"""交通运输部的港口表：pipeline/sources/mot_ports.py。

这个数据源守的是两条硬规矩：

* 录下来的数都能追到原文：只在一块里出现的省，录那一行；两块里都出现的省，
  录原文那两行**相加**（两个操作数都写进注记，并标 `derived`）——表本身就是
  把全国港口系统分成沿海、内河两块，同一个省的两行是它自己的两半；
* 每条记录都要带单位、年份、来源和可点开的链接，而且数字必须真的在原文里。

所以测试分两层：一层用造出来的表格行测解析规则（分块、缩进、"其中："、
两块都有的省相加），一层用真实的那份 PDF 测录下来的数字确实在原文里。
"""

import unittest
from unittest import mock

from pipeline.core.paths import RAW
from pipeline.core.pdftext import extract_text
from pipeline.core.verify import _key
from pipeline.sources.mot_ports import (
    CALIBER,
    FILE_NAME,
    PDF_URL,
    YEAR,
    PortRow,
    PortTable,
    parse_table,
    records,
    single_section_rows,
)

PDF_PATH = RAW / "mot_ports" / FILE_NAME


def _row(name, x, cells, section="沿海"):
    """A row of the table, as the reader hands it over."""
    from pipeline.core.pdftable import Row

    return Row(name, x, cells)


def _fake_rows():
    """The rows of a table shaped like the real one.

    Two blocks, a national total, provinces at the left margin, ports
    indented, and one province that shows up in both blocks.
    """
    return [
        _row("全国总计", 92.0, ["1759501", "3.7", "539688", "6.9", "33200", "7.0"], ""),
        _row("1.沿海合计", 92.0, ["1121779", "3.5", "483867", "6.9", "29160", "7.2"], ""),
        _row("辽宁", 92.0, ["75167", "-0.2", "25073", "-3.4", "1347", "4.5"], "沿海"),
        _row("其中：大连", 111.4, ["31930", "1.1", "13188", "-2.5", "540", "7.4"], "沿海"),
        _row("其中：营口", 111.4, ["21858", "-2.6", "7433", "-5.3", "556", "7.3"], "沿海"),
        _row("江苏", 92.0, ["563796", "8.2", "212731", "10.5", "7539", "8.8"], "沿海"),
        _row("其中：连云港", 111.4, ["34620", "7.1", "17783", "11.6", "6699", "10.0"], "沿海"),
        _row("2.内河合计", 92.0, ["637721", "3.9", "55822", "7.5", "4040", "5.2"], ""),
        _row("江苏", 92.0, ["12345", "1.1", "2345", "2.2", "345", "3.3"], "内河"),
        _row("其中：南京", 111.4, ["26981", "1.5", "3456", "2.2", "456", "3.3"], "内河"),
        _row("江西", 92.0, ["28356", "5.5", "640", "6.0", "70", "7.1"], "内河"),
        _row("货物、集装箱吞吐量（万TEU）", 92.0, ["—", "—", "—", "—", "—", "—"], "内河"),
    ]


class TestParseTable(unittest.TestCase):
    def setUp(self):
        with mock.patch("pipeline.sources.mot_ports.read_table", return_value=_fake_rows()):
            self.table = parse_table(b"")

    def test_the_national_total_is_taken_out_of_the_lines(self):
        self.assertEqual(self.table.national["cargo"], 1759501.0)
        self.assertEqual(self.table.national["container"], 33200.0)
        self.assertNotIn("全国总计", [r.name for r in self.table.rows])

    def test_the_two_block_totals_are_kept_apart(self):
        self.assertEqual(self.table.sections["沿海"]["cargo"], 1121779.0)
        self.assertEqual(self.table.sections["内河"]["cargo"], 637721.0)

    def test_a_line_belongs_to_the_block_it_is_printed_in(self):
        rows = {r.name: r for r in self.table.rows}
        self.assertEqual(rows["辽宁"].section, "沿海")
        self.assertEqual(rows["江西"].section, "内河")

    def test_a_name_without_a_figure_is_not_a_line(self):
        # The repeated table head is not a province.
        self.assertNotIn("货物、集装箱吞吐量（万TEU）", [r.name for r in self.table.rows])

    def test_the_marker_of_a_port_is_taken_off_the_name(self):
        rows = {r.name: r for r in self.table.rows}
        self.assertIn("大连", rows)
        self.assertNotIn("其中：大连", rows)

    def test_an_indented_name_is_a_port_and_a_flush_one_is_a_province(self):
        rows = {r.name: r for r in self.table.rows}
        self.assertEqual(rows["辽宁"].level, "province")
        self.assertEqual(rows["大连"].level, "port")

    def test_the_figures_of_a_line_are_read_by_column(self):
        rows = {r.name: r for r in self.table.rows}
        self.assertEqual(rows["辽宁"].cargo, 75167.0)
        self.assertEqual(rows["辽宁"].cargo_growth, -0.2)
        self.assertEqual(rows["辽宁"].foreign, 25073.0)
        self.assertEqual(rows["大连"].container, 540.0)


class TestSingleSectionRows(unittest.TestCase):
    def setUp(self):
        with mock.patch("pipeline.sources.mot_ports.read_table", return_value=_fake_rows()):
            self.table = parse_table(b"")

    def test_a_name_that_appears_in_both_blocks_is_left_out(self):
        # 江苏 is printed in 沿海 and again in 内河; its total is a sum of two
        # published figures, and this project publishes nobody's sums.
        single = single_section_rows(self.table)
        self.assertNotIn("江苏", single)

    def test_a_name_that_appears_once_is_kept(self):
        single = single_section_rows(self.table)
        self.assertIn("辽宁", single)
        self.assertIn("江西", single)
        self.assertEqual(single["江西"].cargo, 28356.0)


class TestRecords(unittest.TestCase):
    def setUp(self):
        with mock.patch("pipeline.sources.mot_ports.read_table", return_value=_fake_rows()):
            self.table = parse_table(b"")
        self.records = records(self.table)

    def test_a_record_says_where_it_came_from(self):
        rec = self.records["province"]["辽宁"]["port_throughput"]
        self.assertEqual(rec["value"], 75167.0)
        self.assertEqual(rec["unit"], "万吨")
        self.assertEqual(rec["year"], YEAR)
        self.assertEqual(rec["url"], PDF_URL)
        self.assertIs(rec["verified"], True)
        self.assertIn(CALIBER, rec["source"])

    def test_the_note_quotes_the_source_verbatim(self):
        rec = self.records["port"]["大连"]["port_throughput"]
        self.assertIn("原文", rec["note"])
        self.assertIn("大连", rec["note"])
        self.assertIn("31930", rec["note"])

    def test_the_provinces_and_the_ports_are_kept_apart(self):
        self.assertIn("辽宁", self.records["province"])
        self.assertIn("大连", self.records["port"])
        self.assertNotIn("大连", self.records["province"])
        self.assertNotIn("辽宁", self.records["port"])

    def test_a_name_in_both_blocks_is_added_up(self):
        """两块里都有的省：全省数是原文那两行相加，两个操作数都写进注记。"""
        rec = self.records["province"]["江苏"]["port_throughput"]
        self.assertEqual(rec["value"], 563796 + 12345)
        self.assertIs(rec["derived"], True)
        self.assertIn("563796", rec["note"])
        self.assertIn("12345", rec["note"])

    def test_a_name_in_one_block_is_not_added_up(self):
        rec = self.records["province"]["辽宁"]["port_throughput"]
        self.assertEqual(rec["value"], 75167.0)
        self.assertIs(rec["derived"], False)

    def test_a_province_is_not_taken_for_a_port(self):
        self.assertNotIn("江苏", self.records["port"])


@unittest.skipUnless(PDF_PATH.exists(), "还没有下载交通运输部的港口表")
class TestTheRealTable(unittest.TestCase):
    """The PDF itself: what is recorded must really be in it."""

    @classmethod
    def setUpClass(cls):
        cls.data = PDF_PATH.read_bytes()
        cls.table = parse_table(cls.data)
        cls.flat = _key(extract_text(cls.data))

    def test_the_national_total_is_the_one_the_table_prints(self):
        self.assertEqual(self.table.national["cargo"], 1833806.0)
        self.assertIn("1833806", self.flat)

    def test_the_two_blocks_add_up_to_the_national_total(self):
        coastal = self.table.sections["沿海"]["cargo"]
        inland = self.table.sections["内河"]["cargo"]
        self.assertAlmostEqual(coastal + inland, self.table.national["cargo"], delta=1.0)

    def test_every_recorded_figure_is_in_the_pdf(self):
        recs = records(self.table)
        checked = 0
        for group in ("province", "port"):
            for name, row in recs[group].items():
                rec = row["port_throughput"]
                if rec.get("derived"):
                    # 全省合计是原文两行相加——两个操作数各自都该在 PDF 里，
                    # 那个和本身当然不在。
                    for part in rec["note"].split("=")[1].split("（")[0].split("+"):
                        figure = part.split()[-1]
                        self.assertIn(
                            _key(f"{name} {figure}"),
                            self.flat,
                            f"{name} 的 {figure} 万吨在 PDF 里找不到",
                        )
                    continue
                # The name and the figure stand next to each other in the table;
                # the brackets a name may carry ("南通(沿海)") are punctuation
                # and do not count when the two are compared.
                self.assertIn(
                    _key(f"{name} {rec['value']:g}"),
                    self.flat,
                    f"{name} 的港口吞吐量 {rec['value']:g} 万吨在 PDF 里找不到",
                )
                checked += 1
        self.assertGreater(checked, 50)

    def test_the_table_names_provinces_and_ports(self):
        names = {r.name for r in self.table.rows}
        for expected in ("辽宁", "上海", "广东", "大连", "青岛", "武汉"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()

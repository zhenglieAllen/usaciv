"""The PDF table reader: pipeline/core/pdftable.py.

The reader's whole job is to put a table's cells back into their columns. The
table it is tested on is built here the way the real ones are drawn: every
digit is a block of text of its own, the figures of a column are aligned on
their right edge, and the thousands are separated by spaces. A table read as a
stream of characters would be one long line of digits there — so the position
of every cell is what the reader has to get right.
"""

import unittest

from pipeline.core.pdftable import Field, number, read_fields, read_grid, read_table

SIZE = 10.0
#: The width of one digit (half an em) — the reader assumes narrow glyphs.
ADV = SIZE * 0.5


def _pdf(content: bytes) -> bytes:
    """A one-page PDF whose content stream is `content`."""
    out = bytearray(b"%PDF-1.4\n")
    out += b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    out += b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    out += (
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
    )
    out += b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    out += b"5 0 obj\n<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream\nendobj\n"
    out += b"trailer\n<< /Root 1 0 R >>\n"
    return bytes(out)


def _cell(x: float, y: float, text: str) -> bytes:
    """One cell of the table: a block of text of its own.

    The newline at the end matters: without it two cells would run into each
    other ("ETBT"), and the reader would no longer see where one block of text
    ends and the next begins.
    """
    return b"BT /F1 %g Tf %g %g Td (%s) Tj ET\n" % (SIZE, x, y, text.encode("ascii"))


def _number_at(x: float, y: float, text: str) -> bytes:
    """A figure, drawn digit by digit and aligned on its right edge at `x`.

    The thousands separator is a space of its own — which is how the tables
    this reader was written for are drawn.
    """
    out = b""
    groups = text.split(" ")
    width = sum(len(g) for g in groups) + (len(groups) - 1)
    pen = x - width * ADV
    for i, group in enumerate(groups):
        if i:
            out += _cell(pen, y, " ")
            pen += ADV
        for ch in group:
            out += _cell(pen, y, ch)
            pen += ADV
    return out


def _table_pdf(rows: list, rights: list, name_x: float = 50.0, y0: float = 700.0) -> bytes:
    """A PDF with a right-aligned table.

    `rows` is a list of (name, [figure, …]); `rights` the right edge of each
    column. The name is one block of text at `name_x`.
    """
    content = b""
    for i, (name, values) in enumerate(rows):
        y = y0 - i * 14
        content += _cell(name_x, y, name)
        for value, right in zip(values, rights):
            if value:
                content += _number_at(right, y, value)
    return _pdf(content)


class TestReadTable(unittest.TestCase):
    def setUp(self):
        self.data = _table_pdf(
            [
                ("Total", ["1759501", "3.7", "539688"]),
                ("Coastal", ["1121779", "3.5", "483867"]),
                ("Delta", ["28356", "5.5", "640"]),
            ],
            rights=[300.0, 360.0, 420.0],
        )

    def test_the_figures_land_in_their_columns(self):
        grid = read_grid(self.data)
        self.assertEqual(grid[0], ["Total", "1759501", "3.7", "539688"])
        self.assertEqual(grid[2], ["Delta", "28356", "5.5", "640"])

    def test_the_name_of_the_line_comes_first(self):
        grid = read_grid(self.data)
        self.assertEqual([row[0] for row in grid], ["Total", "Coastal", "Delta"])

    def test_a_thousands_separator_does_not_split_the_number(self):
        # The thousands separator is a space of its own — the reader must keep
        # the number whole, not cut it in two.
        data = _table_pdf(
            [("Wide", ["25 073", "1.2"]), ("Narrow", ["11", "2.3"]), ("Other", ["22", "3.4"])],
            rights=[300.0, 360.0],
        )
        grid = read_grid(data)
        self.assertEqual(grid[0][1], "25073")
        self.assertEqual(number(grid[0][1]), 25073)

    def test_the_indentation_of_the_name_is_kept(self):
        # A table of provinces and ports: the ports are indented, and that is
        # how a reader tells the two apart.
        data = _table_pdf(
            [("Shandong", ["207387"]), ("Qingdao", ["71227"])],
            rights=[300.0],
            name_x=92.0,
        )
        rows = read_table(data)
        self.assertAlmostEqual(rows[0].x, 92.0)

    def test_a_gap_in_the_table_leaves_the_cell_empty(self):
        # The source leaves a cell empty; the reader must leave it empty too,
        # and must not pull the next column's figure into it.
        data = _table_pdf(
            [
                ("A", ["11", "1.0"]),
                ("Gap", ["", "2.0"]),
                ("B", ["22", "3.0"]),
                ("C", ["33", "4.0"]),
            ],
            rights=[300.0, 360.0],
        )
        grid = read_grid(data)
        self.assertEqual(grid[1][1], "")
        self.assertEqual(grid[1][2], "2.0")


class TestReadFields(unittest.TestCase):
    def test_a_line_is_a_name_and_its_figures(self):
        data = _table_pdf([("Total", ["1759501", "3.7"])], rights=[300.0, 360.0])
        lines = read_fields(data)
        self.assertEqual(len(lines), 1)
        self.assertIsInstance(lines[0][0], Field)
        self.assertEqual(lines[0][0].text, "Total")
        self.assertEqual(len(lines[0]), 3)

    def test_the_right_edge_of_a_column_is_the_same_on_every_line(self):
        data = _table_pdf(
            [("A", ["111", "22"]), ("B", ["3333", "44"])],
            rights=[300.0, 360.0],
        )
        lines = read_fields(data)
        first = [f.x1 for f in lines[0][1:]]
        second = [f.x1 for f in lines[1][1:]]
        self.assertEqual(first, second)


class TestNumber(unittest.TestCase):
    def test_a_plain_figure(self):
        self.assertEqual(number("28356"), 28356)

    def test_a_figure_with_a_thousands_separator(self):
        self.assertEqual(number("25 073"), 25073)

    def test_a_negative_growth_rate(self):
        self.assertEqual(number("-2.5"), -2.5)

    def test_a_decimal_figure(self):
        self.assertEqual(number("3.7"), 3.7)

    def test_no_figure_at_all(self):
        self.assertIsNone(number(""))
        self.assertIsNone(number("–"))
        self.assertIsNone(number("…"))
        self.assertIsNone(number("-"))


if __name__ == "__main__":
    unittest.main()

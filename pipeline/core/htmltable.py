"""Read the tables out of an HTML page, in pure Python, standard library only.

Why this exists
---------------
Several provincial statistical communiqués publish their figures as HTML
tables: "指 标 | 绝对值（亿元）| 比上年增长（%）| 比重（%）" with a row
"地区生产总值 | 47526.9 | 5.4 | 100.0". The running text of those bulletins
mentions only some of the figures — the 发电量, the 粮食产量 and the
主要矿产品产量 of a province often appear **only** in a table.

Reading them out of the page's text does not work: `core/verify.py` strips
the tags, so the cells run together and the column that holds the value is
lost ("地区生产总值47526.95.4100.0" — which number is the value?).
The tags are the structure, so the tables are read from the markup.

What comes out
--------------
`read_tables(html)` gives a list of grids: one grid per `<table>`, one list
per row, one string per cell. A cell that spans several columns takes one
column each, so a row can be read by column index without counting `<td>`s by
hand; the text stays in the first of the spanned columns and the others are
empty — a row read this way says exactly what the page says.

The units of a table live in its header ("绝对值（亿元）"), not in the cells,
so a table read this way has to be read together with its header. That is
what `pipeline/sources/province_bulletins.py` does with it.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser


class _TableParser(HTMLParser):
    """Collect the tables of a page as grids of cell text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._stack: list[list[list[str]]] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._span = 1
        self._sups: list[int] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self._stack.append(self._table)
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
            self._span = 1
            for name, value in attrs:
                if name.lower() == "colspan" and value and value.isdigit():
                    self._span = max(1, int(value))
        elif tag in ("sup", "sub") and self._cell is not None:
            # A footnote marker in a cell: 「396.85<sup>2</sup>」 would read
            # as 396.852. Turn it back into a marker, so the number ends
            # where it ends.
            self._sups.append(len(self._cell))

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = self._stack.pop() if self._stack else None
        elif tag == "tr" and self._table is not None and self._row is not None:
            self._table.append(self._row)
            self._row = None
        elif tag in ("sup", "sub") and self._cell is not None and self._sups:
            start = self._sups.pop()
            inner = "".join(self._cell[start:])
            from .verify import sup_marker

            self._cell[start:] = [sup_marker(inner)]
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            # A cell that spans several columns still takes one column each,
            # so a row can be read by column index — but the text stays in
            # the first of them and the rest are empty. Repeating the text
            # would make the row read differently from the page: 吉林's
            # 「原油 | 万吨 | 396.85 | -1.5」 has its growth rate in a cell
            # with colspan=2, and the page says it once.
            self._row.append(text)
            self._row.extend([""] * (self._span - 1))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def read_tables(html: str) -> list[list[list[str]]]:
    """Every table of the page, as grids of cell text.

    A table with no rows at all is dropped — it is a layout table (a box
    around the text), not a table of figures.
    """
    parser = _TableParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # a malformed page still gives the tables read so far
        pass
    out = []
    for grid in parser.tables:
        rows = [r for r in grid if any(c.strip() for c in r)]
        if len(rows) >= 2:
            out.append(rows)
    return out


def unit_of(header_cell: str) -> str | None:
    """The unit a table header states, e.g. "绝对值（亿元）" → "亿元"."""
    m = re.search(r"[（(]\s*([一-鿿%]+)\s*[）)]", header_cell or "")
    return m.group(1) if m else None

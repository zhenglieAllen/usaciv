"""Read a table out of a PDF, in pure Python, standard library only.

The Ministry of Transport publishes its port statistics as a PDF whose table
is drawn one cell at a time: every number is a block of glyphs, separated
from the next column by a wide gap, and the numbers of a column are aligned
on their right edge. Reading that as a stream of characters gives a number
whose digits are split and a growth rate that runs into it.

So the table is read by position:

1. the blocks of text become **cells** (see `pdftext.extract_page_cells`);
2. cells on the same line become a **row**;
3. cells that follow each other closely become a **field** — one number, with
   the spaces that separate its thousands;
4. the right edge of a field is where its column ends, because the table is
   right-aligned — so the right edges of all the fields, taken together,
   are the columns.

What comes out is a grid: one row per line, one column per value column,
the first column being the name.
"""

from __future__ import annotations

from dataclasses import dataclass

from .pdftext import extract_page_cells, page_cells


@dataclass
class Field:
    """A run of text that belongs together — one number, usually."""

    x0: float  # where it starts
    x1: float  # where it ends (its right edge, for a right-aligned table)
    text: str


@dataclass
class Row:
    """One line of the table: its name, and the value columns under it."""

    name: str
    x: float  # where the name starts — the table's own indentation
    cells: list[str]  # the value columns, left to right


def _fields_of_row(cells: list, gap: float) -> list[Field]:
    """The cells of one line, merged into fields."""
    fields: list[Field] = []
    for cell in cells:
        if fields and cell.x - fields[-1].x1 <= gap:
            fields[-1].text += cell.text
            if cell.text.strip():
                fields[-1].x1 = max(fields[-1].x1, cell.x)
            fields[-1].x0 = min(fields[-1].x0, cell.x)
        else:
            fields.append(Field(cell.x, cell.x, cell.text))
    return [f for f in fields if f.text.strip()]


def _lines_of_page(cells: list, ytol: float, gap: float) -> list[list[Field]]:
    """The lines of one page, top first.

    A line is a set of cells whose baselines are within `ytol` of each
    other. The baselines of the same line are not quite equal — the name of
    a line is often set a fraction lower than its figures — so the cells are
    walked down the page and a new line starts when the baseline drops away.
    """
    lines: list[list[Field]] = []
    current: list = []
    anchor = 0.0
    for cell in sorted(cells, key=lambda c: -c.y):
        if current and abs(anchor - cell.y) > ytol:
            fields = _fields_of_row(sorted(current, key=lambda c: c.x), gap)
            if fields:
                lines.append(fields)
            current = []
        if not current:
            anchor = cell.y
        current.append(cell)
    if current:
        fields = _fields_of_row(sorted(current, key=lambda c: c.x), gap)
        if fields:
            lines.append(fields)
    return lines


def read_fields(data: bytes, ytol: float = 2.0, gap: float = 20.0) -> list[list[Field]]:
    """The table's lines, each a list of fields.

    The first field of a line is its name; the rest are the values.
    """
    lines: list[list[Field]] = []
    for cells in extract_page_cells(data):
        lines.extend(_lines_of_page(cells, ytol, gap))
    return lines


def read_page_lines(
    data: bytes, page: int, ytol: float = 2.0, gap: float = 20.0
) -> list[list[Field]]:
    """The lines of one page (1-based), each a list of fields.

    For a document too big to lay out page by page: only the page that
    holds the table is read.
    """
    return _lines_of_page(page_cells(data, page), ytol, gap)


def _is_number(text: str) -> bool:
    """True for a field that holds a figure (and not for a heading)."""
    cleaned = "".join(ch for ch in text if ch not in " -+·,")
    if not cleaned:
        return False
    return all(ch.isdigit() or ch in ".%" for ch in cleaned)


def _bands(ends: list[float], tol: float) -> list[float]:
    """The right edges of the value columns, from the right edges of the fields.

    A table that is right-aligned puts every number of a column on the same
    right edge, so the edges that repeat are the columns.
    """
    bands: list[float] = []
    for end in sorted(ends):
        if bands and end - bands[-1] <= tol:
            bands[-1] = (bands[-1] + end) / 2
        else:
            bands.append(end)
    return bands


def read_table(
    data: bytes, ytol: float = 2.0, gap: float = 20.0, tol: float = 6.0, min_rows: int = 3
) -> list[Row]:
    """The table as rows: the name of the line, its indentation, and its figures.

    The value columns are told by the figures: a heading is not right-aligned,
    so it does not vote for a column. A band that only a stray cell voted for
    is not a column either.
    """
    lines = read_fields(data, ytol=ytol, gap=gap)
    if not lines:
        return []

    votes: list[float] = []
    for line in lines:
        for field in line[1:]:
            if _is_number(field.text):
                votes.append(field.x1)
    bands = _bands(votes, tol)
    if not bands:
        return [Row(line[0].text.strip(), line[0].x0, []) for line in lines]

    support: dict[int, int] = {i: 0 for i in range(len(bands))}
    for line in lines:
        for field in line[1:]:
            if not _is_number(field.text):
                continue
            best = min(range(len(bands)), key=lambda i: abs(bands[i] - field.x1))
            support[best] += 1
    bands = [b for i, b in enumerate(bands) if support[i] >= min_rows]

    rows: list[Row] = []
    for line in lines:
        cells = [""] * len(bands)
        for field in line[1:]:
            if not bands:
                continue
            best = min(range(len(bands)), key=lambda i: abs(bands[i] - field.x1))
            text = field.text.strip()
            if text and not cells[best]:
                cells[best] = text
        rows.append(Row(line[0].text.strip(), line[0].x0, cells))
    return rows


def read_grid(
    data: bytes, ytol: float = 2.0, gap: float = 20.0, tol: float = 6.0, min_rows: int = 3
) -> list[list[str]]:
    """The table as a grid of strings.

    The first column is the name of the line; the rest are the value
    columns, left to right. A cell that the source leaves empty is empty
    here too.
    """
    return [[row.name, *row.cells] for row in read_table(data, ytol=ytol, gap=gap, tol=tol, min_rows=min_rows)]


def number(text: str) -> float | None:
    """The figure a cell states, or None when it states none.

    A cell of a Chinese statistical table holds a number that may be written
    with spaces between the thousands ("25 073"), or with a dash or an
    ellipsis when the source has no figure.
    """
    cleaned = "".join(ch for ch in text if ch.isdigit() or ch in ".-")
    if not cleaned or set(cleaned) <= {"-", "."}:
        return None
    negative = cleaned.startswith("-")
    cleaned = cleaned.lstrip("-")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return -value if negative else value

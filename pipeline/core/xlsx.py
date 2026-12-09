"""Read an .xlsx workbook with the standard library only.

An .xlsx file is a zip archive of XML parts:

    xl/workbook.xml            the sheet names
    xl/_rels/workbook.xml.rels which sheet part belongs to which name
    xl/sharedStrings.xml       the strings the cells refer to by index
    xl/worksheets/sheetN.xml   the cells

Only the two things this project needs are implemented: the cell values of a
sheet, as strings, in row and column order. No styling, no formulas (the
cached value in ``<v>`` is read, the formula itself is not), no dates.

Why a hand-written reader
-------------------------
The pipeline is standard-library only — no openpyxl, no pandas. The publishers
that publish statistics as .xlsx (the CAAC airport tables, for one) are read
here with this module, so the bytes on disk stay the bytes the publisher
served, and the numbers that reach the map are the numbers in the file.

A cell's position is taken from its reference (``B7``), not from the order the
cells appear in: a row may omit empty cells entirely, and a merged header puts
its text in the top-left cell of the merge, leaving the rest of the span
empty. That is why :func:`read_sheet` returns full rows with empty strings for
the gaps.
"""

from __future__ import annotations

import re
import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

#: The SpreadsheetML namespace.
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
#: The relationship namespace (which sheet part a sheet name points at).
RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

#: ``B7`` → 1 (zero-based column).
_CELL_REF = re.compile(r"([A-Z]+)")


class XlsxError(RuntimeError):
    """The file is not an .xlsx this module can read."""


def _q(tag: str, ns: str = MAIN) -> str:
    return f"{{{ns}}}{tag}"


def _col_index(ref: str) -> int:
    """The zero-based column of a cell reference ("B7" → 1)."""
    m = _CELL_REF.match(ref or "")
    if not m:
        return 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _text(node: ET.Element | None) -> str:
    """All the text of a node, runs joined (a shared string may be split)."""
    if node is None:
        return ""
    return "".join(t.text or "" for t in node.iter(_q("t")))


def _number(raw: str) -> str:
    """A cell's number as a plain string ("84994548", "21.5")."""
    try:
        val = float(raw)
    except ValueError:
        return raw
    if val.is_integer() and abs(val) < 1e15:
        return str(int(val))
    return repr(val)


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        data = zf.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ET.fromstring(data)
    return [_text(si) for si in root.findall(_q("si"))]


def _sheet_parts(zf: zipfile.ZipFile) -> dict[str, str]:
    """Sheet name → the zip path of its worksheet part."""
    try:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
    except KeyError as exc:
        raise XlsxError("xl/workbook.xml is missing — not an .xlsx file") from exc
    try:
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    except KeyError:
        rels = None
    targets: dict[str, str] = {}
    if rels is not None:
        for rel in rels:
            rid = rel.get("Id")
            target = rel.get("Target") or ""
            if not rid or not target:
                continue
            if target.startswith("/"):
                path = target.lstrip("/")
            else:
                path = "xl/" + target.lstrip("./")
            targets[rid] = path
    out: dict[str, str] = {}
    sheets = wb.find(_q("sheets"))
    for i, sheet in enumerate(sheets or []):
        name = sheet.get("name") or f"Sheet{i + 1}"
        rid = sheet.get(_q("id", RELS))
        path = targets.get(rid)
        if path is None:
            # Fall back to the sheet order when the relationships are missing.
            path = f"xl/worksheets/sheet{i + 1}.xml"
        out[name] = path
    return out


def _rows_of(zf: zipfile.ZipFile, part: str, label: str) -> list[list[str]]:
    """The rows of one sheet of an open workbook."""
    try:
        data = zf.read(part)
    except KeyError as exc:
        raise XlsxError(f"{label}: the worksheet part of {part!r} is missing") from exc
    strings = _shared_strings(zf)
    root = ET.fromstring(data)

    rows: list[list[str]] = []
    sheet_data = root.find(_q("sheetData"))
    for row in sheet_data or []:
        cells: dict[int, str] = {}
        for c in row.findall(_q("c")):
            idx = _col_index(c.get("r") or "")
            ctype = c.get("t")
            value = ""
            if ctype == "s":
                v = c.find(_q("v"))
                if v is not None and (v.text or "").strip().isdigit():
                    i = int(v.text.strip())
                    value = strings[i] if 0 <= i < len(strings) else ""
            elif ctype == "inlineStr":
                value = _text(c.find(_q("is")))
            elif ctype == "b":
                v = c.find(_q("v"))
                value = "TRUE" if v is not None and (v.text or "").strip() == "1" else "FALSE"
            else:
                v = c.find(_q("v"))
                if v is not None and v.text is not None:
                    value = _number(v.text.strip())
            cells[idx] = value
        width = max(cells) + 1 if cells else 0
        rows.append([cells.get(i, "") for i in range(width)])
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def read_sheet(path: str | Path, sheet: str | None = None) -> list[list[str]]:
    """The cells of one sheet, as rows of strings.

    `sheet` picks the sheet by name; without it the first sheet is read.
    Empty cells are empty strings, so every row has the same length as the
    widest row of the sheet.
    """
    path = Path(path)
    if not path.exists():
        raise XlsxError(f"{path} does not exist")
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise XlsxError(f"{path} is not a zip file — not an .xlsx workbook") from exc
    with zf:
        parts = _sheet_parts(zf)
        if not parts:
            raise XlsxError(f"{path} has no sheets")
        name = sheet or next(iter(parts))
        if name not in parts:
            raise XlsxError(f"{path} has no sheet {name!r} (it has {', '.join(parts)})")
        return _rows_of(zf, parts[name], str(path))


def read_sheet_bytes(body: bytes, sheet: str | None = None) -> list[list[str]]:
    """The cells of one sheet of a workbook held in memory."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile as exc:
        raise XlsxError("the bytes are not a zip file — not an .xlsx workbook") from exc
    with zf:
        parts = _sheet_parts(zf)
        if not parts:
            raise XlsxError("the workbook has no sheets")
        name = sheet or next(iter(parts))
        if name not in parts:
            raise XlsxError(f"the workbook has no sheet {name!r}")
        return _rows_of(zf, parts[name], "the workbook")


def text_of(body: bytes) -> str:
    """Every cell of every sheet of a workbook, as one text.

    A workbook has no "text", but its cells are its text: the honesty gate
    looks for a figure in a document, and a number that is really in the
    table has to be findable there.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile as exc:
        raise XlsxError("the bytes are not a zip file — not an .xlsx workbook") from exc
    out: list[str] = []
    with zf:
        for name, part in _sheet_parts(zf).items():
            for row in _rows_of(zf, part, name):
                out.extend(c for c in row if c)
    return " ".join(out)


def sheet_names(path: str | Path) -> list[str]:
    """The names of the sheets of a workbook, in workbook order."""
    path = Path(path)
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise XlsxError(f"{path} is not a zip file — not an .xlsx workbook") from exc
    with zf:
        return list(_sheet_parts(zf))


def read_workbook(path: str | Path) -> dict[str, list[list[str]]]:
    """Every sheet of a workbook, as rows of strings."""
    path = Path(path)
    out: dict[str, list[list[str]]] = {}
    for name in sheet_names(path):
        out[name] = read_sheet(path, name)
    return out

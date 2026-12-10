"""Extract the text of a PDF, in pure Python, standard library only.

Several official Chinese statistical communiqués are published as PDF (the
Harbin one, for instance). To check that a number we recorded really appears in
its source, the page has to be readable as text — so this module decodes the
PDF far enough to pull the characters out.

It handles the subset the government PDFs use:

- uncompressed or FlateDecode streams, with the optional PNG row predictor;
- **object streams** (`/ObjStm`), which is how every PDF 1.5+ file packs most
  of its objects — the 2024 Guangdong communiqué is one of them;
- Type0/Identity-H fonts whose glyphs are mapped by a ToUnicode CMap
  (bfchar and bfrange), plus simple fonts whose bytes are read as Latin-1 so
  that digits survive;
- text inside Form XObjects, which is where Word-generated PDFs often put it.

Scanned PDFs (page images, no text layer) yield nothing — that is reported
honestly rather than guessed at.

`pipeline/core/pngread.py` does the same job for PNG tiles; this is its twin
for the PDF side, and for the same reason: no Pillow, no numpy, no OCR.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass


# --------------------------------------------------------------------- objects


def _objects(data: bytes) -> dict[int, bytes]:
    """Every object in the file, by object number.

    Objects live either directly in the file (`N 0 obj ... endobj`) or packed
    inside an object stream (`/ObjStm`), which is a Flate-compressed blob
    holding a list of `objnum offset` pairs followed by the bodies.
    """
    objs: dict[int, bytes] = {}
    for m in re.finditer(rb"(?<![0-9])(\d+)\s+0\s+obj\b(.*?)\bendobj", data, re.S):
        objs[int(m.group(1))] = m.group(2)

    for body in list(objs.values()):
        if b"/ObjStm" not in body:
            continue
        s = _stream(body)
        if not s:
            continue
        n = _int_prop(body, b"/N")
        first = _int_prop(body, b"/First")
        if n is None or first is None or first > len(s):
            continue
        nums = [int(x) for x in re.findall(rb"\d+", s[:first])]
        pairs = list(zip(nums[0::2], nums[1::2]))
        for i, (onum, off) in enumerate(pairs):
            end = pairs[i + 1][1] + first if i + 1 < len(pairs) else len(s)
            objs.setdefault(onum, s[first + off : end])
    return objs


def _int_prop(body: bytes, name: bytes) -> int | None:
    m = re.search(re.escape(name) + rb"\s+(\d+)", body)
    return int(m.group(1)) if m else None


def _png_predictor(data: bytes, colors: int, bpc: int, columns: int) -> bytes:
    """Undo the PNG row filters a /Predictor 12 stream may use."""
    bpp = max(1, (colors * bpc + 7) // 8)
    rowlen = (columns * colors * bpc + 7) // 8
    out = bytearray()
    prev = bytearray(rowlen)
    i = 0
    while i < len(data):
        ft = data[i]
        i += 1
        row = bytearray(data[i : i + rowlen])
        i += rowlen
        if len(row) < rowlen:
            row += bytes(rowlen - len(row))
        if ft == 1:
            for j in range(bpp, rowlen):
                row[j] = (row[j] + row[j - bpp]) & 0xFF
        elif ft == 2:
            for j in range(rowlen):
                row[j] = (row[j] + prev[j]) & 0xFF
        elif ft == 3:
            for j in range(rowlen):
                left = row[j - bpp] if j >= bpp else 0
                row[j] = (row[j] + ((left + prev[j]) >> 1)) & 0xFF
        elif ft == 4:
            for j in range(rowlen):
                a = row[j - bpp] if j >= bpp else 0
                b = prev[j]
                c = prev[j - bpp] if j >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[j] = (row[j] + pr) & 0xFF
        out += row
        prev = row
    return bytes(out)


def _stream(body: bytes) -> bytes | None:
    """The decoded content of a stream object, or None."""
    m = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, re.S)
    if not m:
        return None
    raw = m.group(1)
    header = body.split(b"stream", 1)[0]
    if b"FlateDecode" in header:
        for cand in (raw, raw.lstrip(b"\r\n"), raw.rstrip(b"\r\n")):
            try:
                data = zlib.decompress(cand)
            except zlib.error:
                continue
            pm = re.search(rb"/Predictor\s+(\d+)", header)
            if pm and int(pm.group(1)) >= 10:
                colors = _int_prop(header, b"/Colors") or 1
                bpc = _int_prop(header, b"/BitsPerComponent") or 8
                columns = _int_prop(header, b"/Columns") or 1
                try:
                    return _png_predictor(data, colors, bpc, columns)
                except Exception:
                    return data
            return data
        return None
    return raw


# ------------------------------------------------------------------------ fonts


def _utf16be(hexstr: bytes) -> str:
    """The character a CMap's `<XXXX>` destination stands for."""
    try:
        return bytes.fromhex(hexstr.decode()).decode("utf-16-be")
    except (ValueError, UnicodeDecodeError):
        return ""


#: One CMap block: `beginbfchar … endbfchar` or `beginbfrange … endbfrange`.
#: The backreference matters — the two kinds must not be mixed, or the tail of
#: a range and the head of the next block get read as one entry.
_CMAP_BLOCK = re.compile(rb"begin(bfchar|bfrange)\b(.*?)\bend\1", re.S)


def _parse_cmap(data: bytes) -> dict[int, str]:
    """The code → unicode mapping of a ToUnicode CMap.

    Read block by block. The two kinds of block look alike — a bfchar holds
    `<code> <character>`, a bfrange holds `<first> <last> <character>` — and
    when they are scanned as one flat run of three hex numbers, the *last* code
    of a range gets glued to the *character* of the next bfchar. That entry
    then claims the whole range and fills thousands of codes with junk, which
    is how the Xi'an and Chengdu communiqués came out as gibberish.
    """
    mp: dict[int, str] = {}
    for kind, body in _CMAP_BLOCK.findall(data):
        if kind == b"bfchar":
            for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", body):
                mp[int(src, 16)] = _utf16be(dst)
            continue
        for lo, hi, dst, arr in re.findall(
            rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[(.*?)\])",
            body,
            re.S,
        ):
            first, last = int(lo, 16), int(hi, 16)
            if arr:
                # `<first> <last> [<c1> <c2> …]` — one destination per code.
                for i, item in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", arr)):
                    if first + i > last:
                        break
                    mp[first + i] = _utf16be(item)
                continue
            base = int(dst, 16)
            for i in range(first, last + 1):
                if base + (i - first) > 0x10FFFF:
                    break
                mp[i] = chr(base + (i - first))
    return mp


def _font_maps(objs: dict[int, bytes]) -> dict[int, dict[int, str]]:
    """The CMap of every font object that has one."""
    maps: dict[int, dict[int, str]] = {}
    for num, body in objs.items():
        if b"stream" not in body:
            continue
        s = _stream(body)
        if s and (b"beginbfchar" in s or b"beginbfrange" in s):
            maps[num] = _parse_cmap(s)
    return maps


def _is_two_byte(body: bytes) -> bool:
    """True for composite (Type0) fonts, whose codes are two bytes wide."""
    m = re.search(rb"/Subtype\s*/Type0", body)
    if m:
        return True
    return b"/Type0" in body and b"/Identity-H" in body


# ---------------------------------------------------------------------- pages


def _dict_of(objs: dict[int, bytes], body: bytes, name: bytes) -> bytes:
    """The dictionary named `name`, whether it is inline or an indirect ref."""
    m = re.search(re.escape(name) + rb"\s+(\d+)\s+0\s+R", body)
    if m:
        return objs.get(int(m.group(1)), b"")
    m = re.search(re.escape(name) + rb"\s*<<", body)
    if not m:
        return b""
    # A balanced << >> slice, so nested dictionaries do not cut it short.
    depth = 0
    for i in range(m.end() - 2, len(body) - 1):
        if body[i : i + 2] == b"<<":
            depth += 1
        elif body[i : i + 2] == b">>":
            depth -= 1
            if depth == 0:
                return body[m.start() : i + 2]
    return b""


def _dict_part(body: bytes) -> bytes:
    """The dictionary of an object, without its (binary) stream data."""
    i = body.find(b"stream")
    return body if i < 0 else body[:i]


def _page_order(objs: dict[int, bytes]) -> list[int]:
    """The page objects, in document order.

    The order comes from the page tree (`/Type /Pages` → `/Kids`), because
    object numbers do not follow the reading order once a file uses object
    streams. If the tree cannot be found, object numbers are used instead.
    """
    order: list[int] = []
    seen: set[int] = set()

    def walk(num: int) -> None:
        if num in seen:
            return
        seen.add(num)
        body = objs.get(num, b"")
        kids = re.search(rb"/Kids\s*\[(.*?)\]", body, re.S)
        if kids:
            for ref in re.findall(rb"(\d+)\s+0\s+R", kids.group(1)):
                walk(int(ref))
        elif re.search(rb"/Type\s*/Page(?![sA-Za-z])", _dict_part(body)):
            order.append(num)

    root = None
    for _num, body in objs.items():
        if re.search(rb"/Type\s*/Catalog", _dict_part(body)):
            m = re.search(rb"/Pages\s+(\d+)\s+0\s+R", body)
            if m:
                root = int(m.group(1))
                break
    if root is not None:
        walk(root)
    if not order:
        for num, body in sorted(objs.items()):
            if re.search(rb"/Type\s*/Page(?![sA-Za-z])", _dict_part(body)):
                order.append(num)
    return order


def _unescape(literal: bytes) -> str:
    """The text of a PDF literal string `(like this)`, with its escapes undone."""
    out: list[str] = []
    i = 0
    while i < len(literal):
        ch = literal[i]
        if ch != 0x5C:  # backslash
            out.append(chr(ch))
            i += 1
            continue
        i += 1
        if i >= len(literal):
            break
        esc = literal[i]
        simple = {0x6E: "\n", 0x72: "\r", 0x74: "\t", 0x62: "\b", 0x66: "\f"}
        if esc in simple:
            out.append(simple[esc])
            i += 1
        elif 0x30 <= esc <= 0x37:  # octal
            j = i
            while j < len(literal) and j < i + 3 and 0x30 <= literal[j] <= 0x37:
                j += 1
            out.append(chr(int(literal[i:j], 8)))
            i = j
        elif esc in (0x0A, 0x0D):  # line continuation
            i += 1
        else:
            out.append(chr(esc))
            i += 1
    return "".join(out)


def _text_from_content(objs: dict[int, bytes], content: bytes, fonts: dict[str, tuple[dict[int, str], bool]]) -> str:
    """The text of one content stream, given the fonts it may use."""
    chunks: list[str] = []
    cur_map: dict[int, str] = {}
    cur_two = True

    pattern = re.compile(
        rb"/(?P<font>[A-Za-z0-9#+_.-]+)\s+[\d.]+\s+Tf"
        rb"|<(?P<hex>[0-9A-Fa-f\s]*)>\s*Tj"
        rb"|\[(?P<arr>.*?)\]\s*TJ"
        rb"|\((?P<lit>(?:\\.|[^\\()])*)\)\s*(?P<litop>Tj|')"
        rb"|(?P<nl>T\*|Td|TD|TL)",
        re.S,
    )

    for m in pattern.finditer(content):
        if m.group("font"):
            name = m.group("font").decode("latin-1")
            cur_map, cur_two = fonts.get(name, ({}, True))
        elif m.group("hex") is not None:
            chunks.append(_decode_hex(m.group("hex"), cur_map, cur_two))
        elif m.group("arr") is not None:
            for hx in re.findall(rb"<([0-9A-Fa-f\s]*)>", m.group("arr")):
                chunks.append(_decode_hex(hx, cur_map, cur_two))
            for lit in re.findall(rb"\((?:\\.|[^\\()])*\)", m.group("arr")):
                chunks.append(_decode_literal(lit[1:-1], cur_map, cur_two))
        elif m.group("lit") is not None:
            chunks.append(_decode_literal(m.group("lit"), cur_map, cur_two))
        else:
            chunks.append("\n")
    return "".join(chunks)


def _decode_literal(literal: bytes, cmap: dict[int, str], two_byte: bool) -> str:
    """The text of a literal string `(like this)` shown with the current font.

    A writer may put the character codes in the string itself instead of in a
    hex string — 辽宁 2025 年的公报 PDF 就是这么写的：中文那些字节是字形码，
    要用字体的 CMap 翻过来，否则读出来是一串 `!"#$%&` 这样的乱码。没有 CMap
    的字体（英文字体）里的字节就是字面量，照旧看。
    """
    text = _unescape(literal)
    if not cmap:
        return text
    codes = [ord(c) for c in text]
    out = []
    if two_byte:
        for i in range(0, len(codes) - 1, 2):
            out.append(cmap.get(codes[i] * 256 + codes[i + 1], ""))
    else:
        for code in codes:
            out.append(cmap.get(code, chr(code)))
    return "".join(out)


def _decode_hex(h: bytes, cmap: dict[int, str], two_byte: bool) -> str:
    """Decode a hex string into text, using the font's CMap when it has one."""
    h = re.sub(rb"\s", b"", h)
    if not h:
        return ""
    width = 4 if two_byte else 2
    out = []
    for i in range(0, len(h) - width + 1, width):
        code = int(h[i : i + width], 16)
        if code in cmap:
            out.append(cmap[code])
        elif not two_byte and 0x20 <= code < 0x7F:
            out.append(chr(code))
        elif not two_byte and code >= 0xA0:
            out.append(bytes([code]).decode("latin-1", "replace"))
    return "".join(out)


def _font_table(objs: dict[int, bytes], res: bytes, cmap_objs: dict[int, dict[int, str]]) -> dict[str, tuple[dict[int, str], bool]]:
    """name → (cmap, two_byte) for every font in a resource dictionary."""
    fonts: dict[str, tuple[dict[int, str], bool]] = {}
    fdict = _dict_of(objs, res, b"/Font")
    if not fdict:
        return fonts
    for name, ref in re.findall(rb"/([A-Za-z0-9#+_.-]+)\s+(\d+)\s+0\s+R", fdict):
        fbody = objs.get(int(ref), b"")
        m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", fbody)
        cmap = cmap_objs.get(int(m.group(1)), {}) if m else {}
        fonts[name.decode("latin-1")] = (cmap, _is_two_byte(fbody))
    return fonts


def _extract(objs: dict[int, bytes], body: bytes, cmap_objs: dict[int, dict[int, str]], depth: int = 0) -> str:
    """The text of one page, following Form XObjects."""
    res = _dict_of(objs, body, b"/Resources")
    fonts = _font_table(objs, res, cmap_objs)

    streams: list[bytes] = []
    cm = re.search(rb"/Contents\s+(\d+)\s+0\s+R", body)
    if cm:
        s = _stream(objs.get(int(cm.group(1)), b""))
        if s:
            streams.append(s)
    else:
        arr = re.search(rb"/Contents\s*\[(.*?)\]", body, re.S)
        if arr:
            for ref in re.findall(rb"(\d+)\s+0\s+R", arr.group(1)):
                s = _stream(objs.get(int(ref), b""))
                if s:
                    streams.append(s)
        else:
            inline = re.search(rb"/Contents\s*<<(.*?)>>\s*(?:/|>>)", body, re.S)
            if inline:
                s = _stream(inline.group(0))
                if s:
                    streams.append(s)

    out = "".join(_text_from_content(objs, s, fonts) for s in streams)

    if depth < 3:
        xdict = _dict_of(objs, res, b"/XObject")
        for _name, ref in re.findall(rb"/([A-Za-z0-9#+_.-]+)\s+(\d+)\s+0\s+R", xdict):
            xbody = objs.get(int(ref), b"")
            if b"/Form" in xbody[:400]:
                out += _extract(objs, xbody, cmap_objs, depth + 1)
    return out


def extract_pages(data: bytes) -> list[str]:
    """The text of every page, in page order. Empty strings for pages with no text."""
    objs = _objects(data)
    cmap_objs = _font_maps(objs)
    return [_extract(objs, objs.get(num, b""), cmap_objs) for num in _page_order(objs)]


# ------------------------------------------------------------------- positions
#
# A table is not a stream of characters: it is characters that sit in columns.
# To read one, we need to know *where* each piece of text was put on the page,
# so the operators that move the text are interpreted as well.

Matrix = tuple[float, float, float, float, float, float]  # a b c d e f


def _mul(m1: Matrix, m2: Matrix) -> Matrix:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def _translate(tx: float, ty: float) -> Matrix:
    return (1.0, 0.0, 0.0, 1.0, tx, ty)


@dataclass
class Run:
    """One piece of text, and where it was put on the page."""

    x: float
    y: float
    text: str


@dataclass
class Cell:
    """One cell of a table: a block of text, and where the block sits."""

    x: float
    y: float
    text: str


def _runs_from_content(content: bytes, fonts: dict[str, tuple[dict[int, str], bool]]) -> list[list[Run]]:
    """The text of one content stream, as blocks of positioned runs.

    A `BT`/`ET` block is one group of text — in a table, one cell. Keeping
    the blocks apart is what tells a cell of "25 073" from three cells of
    "25", "073" and something else.

    The graphics state is followed (`q`/`Q`, `cm`) and so is the text state
    (`BT`/`ET`, `Tm`, `Td`, `TD`, `T*`), so that the position of a piece of
    text is where the page actually shows it.
    """
    blocks: list[list[Run]] = []
    cur: list[Run] = []
    ctm: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack: list[Matrix] = []
    tm: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    tlm: Matrix = tm
    leading = 0.0
    size = 10.0
    cur_map: dict[int, str] = {}
    cur_two = True

    pattern = re.compile(
        rb"(?P<q>\bq\b)"
        rb"|(?P<Q>\bQ\b)"
        rb"|(?P<bt>\bBT\b)"
        rb"|(?P<et>\bET\b)"
        rb"|(?P<cm>[-0-9.]+)\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+cm"
        rb"|(?P<tm>[-0-9.]+)\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+Tm"
        rb"|(?P<td>[-0-9.]+)\s+[-0-9.]+\s+(?P<tdop>Td|TD)"
        rb"|(?P<tl>[-0-9.]+)\s+TL"
        rb"|(?P<star>T\*)"
        rb"|/(?P<font>[A-Za-z0-9#+_.-]+)\s+(?P<size>[\d.]+)\s+Tf"
        rb"|<(?P<hex>[0-9A-Fa-f\s]*)>\s*Tj"
        rb"|\[(?P<arr>.*?)\]\s*TJ"
        rb"|\((?P<lit>(?:\\.|[^\\()])*)\)\s*(?P<litop>Tj|')",
        re.S,
    )

    def place() -> tuple[float, float]:
        m = _mul(tm, ctm)
        return m[4], m[5]

    def show(text: str) -> None:
        """Record a piece of text and step the pen over it."""
        nonlocal tm
        if not text:
            return
        x, y = place()
        cur.append(Run(x, y, text))
        tm = _mul(_translate(_advance(text, size), 0.0), tm)

    for m in pattern.finditer(content):
        if m.group("q"):
            stack.append(ctm)
        elif m.group("Q"):
            if stack:
                ctm = stack.pop()
        elif m.group("bt"):
            tm = tlm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif m.group("et"):
            if cur:
                blocks.append(cur)
                cur = []
        elif m.group("cm"):
            nums = tuple(float(v) for v in m.group(0).split()[:6])
            ctm = _mul(nums, ctm)  # type: ignore[arg-type]
        elif m.group("tm"):
            nums = tuple(float(v) for v in m.group(0).split()[:6])
            tm = tlm = nums  # type: ignore[assignment]
        elif m.group("td"):
            tx, ty = (float(v) for v in m.group(0).split()[:2])
            if m.group("tdop") == b"TD":
                leading = -ty
            tlm = _mul(_translate(tx, ty), tlm)
            tm = tlm
        elif m.group("tl"):
            leading = float(m.group("tl"))
        elif m.group("star"):
            tlm = _mul(_translate(0.0, -leading), tlm)
            tm = tlm
        elif m.group("font"):
            cur_map, cur_two = fonts.get(m.group("font").decode("latin-1"), ({}, True))
            size = float(m.group("size"))
        elif m.group("hex") is not None:
            show(_decode_hex(m.group("hex"), cur_map, cur_two))
        elif m.group("arr") is not None:
            for piece in re.finditer(
                rb"<([0-9A-Fa-f\s]*)>|\((?:\\.|[^\\()])*\)", m.group("arr")
            ):
                if piece.group(1) is not None:
                    show(_decode_hex(piece.group(1), cur_map, cur_two))
                else:
                    show(_decode_literal(piece.group(0)[1:-1], cur_map, cur_two))
        elif m.group("lit") is not None:
            show(_decode_literal(m.group("lit"), cur_map, cur_two))
    if cur:
        blocks.append(cur)
    return blocks


def _advance(text: str, size: float) -> float:
    """How far the pen moves over a piece of text.

    The real width comes from the font's /Widths array, which is a lot of
    machinery for one number; a full-width character is taken as one em and
    a narrow one as half an em, which is close enough to keep the columns of a
    table apart.
    """
    width = 0.0
    for ch in text:
        width += size if ord(ch) > 0x2E80 else size * 0.5
    return width


def _extract_runs(
    objs: dict[int, bytes],
    body: bytes,
    cmap_objs: dict[int, dict[int, str]],
    depth: int = 0,
    inherited: bytes = b"",
) -> list[list[Run]]:
    """The positioned text of one page, as blocks, following Form XObjects."""
    res = _dict_of(objs, body, b"/Resources") or inherited
    fonts = _font_table(objs, res, cmap_objs)

    streams: list[bytes] = []
    cm = re.search(rb"/Contents\s+(\d+)\s+0\s+R", body)
    if cm:
        s = _stream(objs.get(int(cm.group(1)), b""))
        if s:
            streams.append(s)
    else:
        arr = re.search(rb"/Contents\s*\[(.*?)\]", body, re.S)
        if arr:
            for ref in re.findall(rb"(\d+)\s+0\s+R", arr.group(1)):
                s = _stream(objs.get(int(ref), b""))
                if s:
                    streams.append(s)

    blocks: list[list[Run]] = []
    for s in streams:
        blocks.extend(_runs_from_content(s, fonts))

    if depth < 3:
        xdict = _dict_of(objs, res, b"/XObject")
        for _name, ref in re.findall(rb"/([A-Za-z0-9#+_.-]+)\s+(\d+)\s+0\s+R", xdict):
            xbody = objs.get(int(ref), b"")
            if b"/Form" in xbody[:400]:
                blocks.extend(_extract_runs(objs, xbody, cmap_objs, depth + 1, res))
    return blocks


def extract_page_runs(data: bytes) -> list[list[Run]]:
    """The positioned text of every page, one flat list per page."""
    objs = _objects(data)
    cmap_objs = _font_maps(objs)
    return [
        [run for block in _extract_runs(objs, objs.get(num, b""), cmap_objs) for run in block]
        for num in _page_order(objs)
    ]


def extract_page_cells(data: bytes) -> list[list[Cell]]:
    """The cells of every page: one cell per block of text.

    A cell knows where it sits and what it says. A number is one cell, even
    when its digits are drawn one by one — which is how the Ministry of
    Transport's tables are drawn.
    """
    objs = _objects(data)
    cmap_objs = _font_maps(objs)
    pages: list[list[Cell]] = []
    for num in _page_order(objs):
        cells: list[Cell] = []
        for block in _extract_runs(objs, objs.get(num, b""), cmap_objs):
            text = "".join(run.text for run in block)
            if not text.strip():
                continue
            cells.append(Cell(min(run.x for run in block), block[0].y, text))
        pages.append(cells)
    return pages


def page_cells(data: bytes, page: int) -> list[Cell]:
    """The cells of one page (1-based), in no particular order.

    A document can be big — the Ministry of Water Resources' bulletin is
    112 MiB — and most of the time one table on one page is all that is
    wanted, so the other pages are never laid out.
    """
    objs = _objects(data)
    cmap_objs = _font_maps(objs)
    order = _page_order(objs)
    if not 1 <= page <= len(order):
        raise IndexError(f"这个 PDF 有 {len(order)} 页，没有第 {page} 页")
    cells: list[Cell] = []
    for block in _extract_runs(objs, objs.get(order[page - 1], b""), cmap_objs):
        text = "".join(run.text for run in block)
        if not text.strip():
            continue
        cells.append(Cell(min(run.x for run in block), block[0].y, text))
    return cells


def extract_rows(data: bytes, ytol: float = 3.0) -> list[list[tuple[float, str]]]:
    """The pages' text as rows: (x, text) cells, top row first.

    Cells are grouped by their baseline (within `ytol`) and ordered left to
    right, which is what a table needs.
    """
    rows: list[list[tuple[float, str]]] = []
    for cells in extract_page_cells(data):
        by_y: dict[int, list[Cell]] = {}
        for cell in cells:
            by_y.setdefault(round(cell.y / ytol), []).append(cell)
        for key in sorted(by_y, reverse=True):
            rows.append(sorted(((c.x, c.text) for c in by_y[key]), key=lambda p: p[0]))
    return rows


def extract_text(data: bytes) -> str:
    """All the text of the document, pages joined by a newline."""
    return "\n".join(extract_pages(data))

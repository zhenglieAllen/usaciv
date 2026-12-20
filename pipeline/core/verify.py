"""Check that every number we recorded really appears in the page it cites.

The project's one rule about data is that a figure must be traceable: it comes
from a named official publication, for a named year, in a named unit, at a URL
the reader can open. This module turns that rule into something executable —
it fetches each cited URL and looks for the number (or, better, for the
sentence we quoted from the publication).

Three outcomes per record:

- ``ok``          the quoted sentence, or failing that the number itself, was
                  found in the publication;
- ``mismatch``    the publication was read but does not contain the number —
                  the figure (or the quote) is wrong, and the record must not
                  ship;
- ``unreadable``  the publication could not be fetched, or its text could
                  only be recovered heuristically (a legacy binary ``.doc``).
                  That is *not* a proof of anything, so it is reported
                  separately and never counted as a pass.

Several provincial communiqués are published as a web page whose real content
is an attachment (a ``.doc`` or ``.docx``). The page is followed into its
attachments, because the citation is the page and the words are in the file.

Nothing here guesses: a missing value stays missing.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .paths import RAW

#: Where the fetched pages are cached, so a second run does not re-download.
CACHE = RAW / "verify-cache"

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

#: Extensions worth following when a bulletin is published as an attachment.
#: Only documents: an ".html" link is another page, and following those would
#: wander off into the site (some sites link a whole column of them).
_ATTACHMENT_EXT = (
    ".doc",
    ".docx",
    ".pdf",
    ".xls",
    ".xlsx",
    ".wps",
    ".zip",
    ".txt",
)


@dataclass
class Record:
    """One statistic that claims a source."""

    where: str  # "北京市" / "合肥"
    metric: str  # "population"
    value: float
    unit: str
    year: int
    source: str
    url: str
    note: str = ""


@dataclass
class Document:
    """One readable document: the cited page, or one of its attachments."""

    url: str
    text: str
    faithful: bool = True  # False when the text was only recovered heuristically
    images_only: bool = False  # the page publishes the document as images
    tables_as_images: bool = False  # the page publishes (some of) its tables as pictures
    is_image: bool = False  # the document IS a picture (e.g. a yearbook table published as .jpg)
    no_text_layer: bool = False  # a document whose text is drawn as shapes (no text to look in)


@dataclass
class Outcome:
    rec: Record
    status: str  # "ok" | "mismatch" | "unreadable"
    detail: str = ""
    matched_on: str = ""  # "quote" | "number"
    cached: bool = False


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)

    @property
    def ok(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.status == "ok"]

    @property
    def mismatch(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.status == "mismatch"]

    @property
    def unreadable(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.status == "unreadable"]

    def summary(self) -> str:
        return (
            f"verify: {len(self.ok)} ok, {len(self.mismatch)} mismatch, "
            f"{len(self.unreadable)} unreadable, {len(self.outcomes)} checked"
        )


def _key(text: str) -> str:
    """Text reduced to its letters and digits — so punctuation and whitespace
    differences between the source page and our quote do not matter."""
    return "".join(ch for ch in text if ch.isalnum())


#: 这些字样出现在页面里，说明这一回读到的是**人机校验或访问拦截页**，不是公报
#: 本身。那种页面上当然没有那个数——但那是「这一次没读到」，不是「这个数错了」。
#: 写成 mismatch 会冤枉对的数，所以单列出来。
CHALLENGE_MARKERS = (
    "请开启javascript",
    "请开启java",
    "安全验证",
    "访问验证",
    "人机验证",
    "请输入验证码",
    "captcha",
    "checkingyourbrowser",
    "enablejavascript",
)


def _number_variants(value: float) -> list[str]:
    """The ways a number may be written in a Chinese official text."""
    out: list[str] = []
    v = float(value)
    plain = f"{v:g}"
    out.append(plain)
    if plain.endswith(".0"):
        out.append(plain[:-2])
    # thousands separators: 5,106.6
    if "." in plain:
        head, tail = plain.split(".", 1)
        head = f"{int(head):,}"
        out.append(f"{head}.{tail}")
        out.append(f"{head}")
    else:
        out.append(f"{int(v):,}")
    return list(dict.fromkeys(out))


def _quote_of(note: str) -> str:
    """The sentence we quoted from the publication, if the note has one."""
    if not note:
        return ""
    m = re.search(r"原文[：:]\s*(.+)", note, re.S)
    return (m.group(1) if m else note).strip()


def _expression(note: str) -> tuple[list[float], list[str], "re.Match[str]"] | None:
    """The arithmetic a note writes down: its terms and its operators.

    The note of a figure somebody worked out says how it was worked out:
    "= 甲 + 乙"（重庆、甘肃）, "= 甲 − 乙"（黑龙江、福建）.  **The number of
    terms is not fixed at two**——whatever terms add up to the figure are the
    ones the note names.

    A term may carry a label ("全口径 9406.45", "沿海 177653"); the figure is
    the last number in it.  The expression ends at the first bracket or the
    second "=", so the sentence after the arithmetic is not part of it.
    """
    if not note:
        return None
    # 注记里可能有别的「=」（「× 1.099 = 3221 ✓」那一类验算），所以逐个试：
    # **第一个能解析成算式的那个**才是这一格自己的算式。
    for m in re.finditer(r"=\s*([^（(＝=]+)", note):
        parts = re.split(r"\s*([+\-−])\s*", m.group(1))
        if len(parts) < 3:
            continue
        nums: list[float] = []
        signs: list[str] = []
        bad = False
        for i, part in enumerate(parts):
            if i % 2 == 0:
                found = re.findall(r"([0-9]+(?:\.[0-9]+)?)", part)
                if not found:
                    bad = True
                    break
                nums.append(float(found[-1]))
            else:
                signs.append(part)
        if bad:
            continue
        return nums, signs, m
    return None


def _sum_operands(note: str) -> list[float]:
    """The figures a published figure is built from, if the note says so.

    Some tables print a figure in two rows instead of printing the total: the
    交通运输部's port table lists every province once under 沿海 and once under
    内河, so a province's throughput is the sum of the two rows it has — and
    the total itself appears nowhere in the document.  The note writes the two
    operands down ("全省合计 = 沿海 177653 + 内河 44076"), and that is what
    the gate checks: both operands in the text, and they add up to what we
    published.

    A **difference** is the same promise written the other way round: some
    provinces publish the total and the inbound half separately and never the
    domestic half, so that half is "= 4312.4 − 191.9"（全口径 − 入境那半）.
    The second operand comes back negative, so the two still add up to the
    figure we published — one rule, two ways of writing it.

    The expression may have **any number of terms**: a province's figure
    summed over its cities is written the same way, with one term each.
    """
    parsed = _expression(note)
    if parsed is None:
        return []
    nums, signs, _m = parsed
    out = [nums[0]]
    for sign, num in zip(signs, nums[1:]):
        out.append(num if sign == "+" else -num)
    return out


def _numbers_in(text: str) -> list[str]:
    """The figures written in a passage.

    A source may write a figure in another unit than the one we recorded it
    in — "公路通车里程9.12万公里" for a 91200 公里 record. When the recorded
    value is not in the text, the figures of our own quote are the next thing
    to look for.
    """
    out = []
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
        num = m.group(0)
        digits = num.replace(",", "")
        if len(digits) >= 3 and digits not in out:
            out.append(num)
    return out


def _fetch(url: str, timeout: float = 30.0) -> tuple[bytes, str]:
    """(bytes, content-type) for a URL, or raise.

    TLS is verified exactly like `pipeline/core/fetch.py` does it — a page that
    cannot prove its certificate is reported as unreadable, not fetched anyway.
    """
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _UA,
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*",
            "Accept-Encoding": "identity",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(), resp.headers.get("Content-Type", "")
    except http.client.HTTPException as exc:
        # 连接中途断了——读一半的 PDF 尤其常见（2026-12-13 抽查时撞上一次：
        # 7.4 MB 读了一半，服务器说还有 110 MB）。那是「这一页没读到」，不是
        # 「这个数对不上」：转成 URLError，调用方一律按 unreadable 记，闸门
        # 不会因为一次网络抽风就把发布挡住，也不会冤枉一个对的数。
        raise urllib.error.URLError(f"{type(exc).__name__}: {exc}") from exc


def _decode(body: bytes, content_type: str) -> str:
    """Decode a page, guessing its charset the way a browser would.

    Provincial sites still serve GB2312/GBK, and reading them as UTF-8 turns
    every Chinese character into a replacement sign — which would silently
    make a correct quote fail to match.
    """
    encs: list[str] = []
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if m:
        encs.append(m.group(1))
    m = re.search(rb'charset=["\']?([\w-]+)', body[:4096], re.I)
    if m:
        encs.append(m.group(1).decode("ascii", "ignore"))
    encs += ["utf-8", "gb18030"]
    for enc in encs:
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


#: 上标/下标的记号。公报文里的脚注号常写成上标：内蒙古把「[3]」拆成三个
#: 上标（`[`、`3`、`]`），宁夏写成一个裸数字（`2`），浙江写成一个完整的
#: 「[11]」。上标去掉之后脚注号就贴在数字前面——「生产总值`2`5696.49亿元」
#: 被读成 25696.49 亿元——所以上标要先还原成「[N]」这样的脚注号。
_SUP_MARK = "\x00"


def sup_marker(inner: str) -> str:
    """The text of a superscript, as a footnote marker: 「[3]」."""
    digits = re.sub(r"[^0-9]", "", inner)
    if digits:
        return f"[{digits}]"
    return re.sub(r"\s+", " ", inner).strip()


def _strip_html(raw: str) -> str:
    """The visible text of an HTML page."""
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    # 一串挨着的上标算一个脚注号（内蒙古的「[」「3」「]」是三个上标）。
    for tag in ("sup", "sub"):
        raw = re.sub(
            rf"(?is)(?:\s*<{tag}[^>]*>.*?</{tag}>)+",
            lambda m: _SUP_MARK + re.sub(r"(?s)<[^>]+>", "", m.group(0)) + _SUP_MARK,
            raw,
        )
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = re.sub(
        _SUP_MARK + r"([^" + _SUP_MARK + r"]*)" + _SUP_MARK,
        lambda m: sup_marker(m.group(1)),
        raw,
    )
    import html as _html

    return _html.unescape(raw)


def _attachments(url: str, raw_html: str) -> list[str]:
    """The document attachments linked from a page."""
    out: list[str] = []
    for m in re.finditer(r'(?:href|src)\s*=\s*["\']([^"\'>]+)["\']', raw_html, re.I):
        link = m.group(1).strip()
        # Only the path tells us the file type: a tracking link may end with
        # "...index.html" inside its query string.
        path = urlsplit(link).path.lower()
        if not any(path.endswith(ext) for ext in _ATTACHMENT_EXT):
            continue
        out.append(urljoin(url, link))
    return list(dict.fromkeys(out))


def _image_count(raw_html: str) -> int:
    """How many images a page links to."""
    n = 0
    for m in re.finditer(r'(?:href|src)\s*=\s*["\']([^"\'>]+)["\']', raw_html, re.I):
        low = m.group(1).strip().lower()
        if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
            n += 1
    return n


#: An image this big is a table or a chart, not a logo.
_TABLE_IMAGE_PX = 200


def _table_images(raw_html: str) -> int:
    """How many images a page publishes as tables.

    Several provincial bureaux publish the tables of their communiqué as
    pictures. A figure read out of such a table cannot be checked against the
    text — there is no text for it — so the gate must not call it wrong; it
    must say that it needs a human. Logos and banners do not count: only the
    images big enough to be a table do.
    """
    n = 0
    for m in re.finditer(r"<img[^>]+>", raw_html, re.I):
        tag = m.group(0)
        w = re.search(r"width\s*=\s*[\"']?(\d+)", tag, re.I)
        h = re.search(r"height\s*=\s*[\"']?(\d+)", tag, re.I)
        big = max(int(w.group(1)) if w else 0, int(h.group(1)) if h else 0)
        if big >= _TABLE_IMAGE_PX:
            n += 1
    return n


def _page_text(url: str, body: bytes, content_type: str) -> tuple[str, bool]:
    """The readable text of a fetched document, and whether it is faithful.

    A PDF is read with `pdftext`, a Word document with `docread`, a workbook
    with `xlsx`. A legacy binary `.doc` is only recoverable heuristically,
    and says so.
    """
    low = url.lower()
    is_pdf = "pdf" in content_type.lower() or low.endswith(".pdf") or body[:5] == b"%PDF-"
    if is_pdf:
        from .pdftext import extract_text

        return extract_text(body), True

    if low.endswith((".xlsx", ".xlsm")):
        from .xlsx import text_of

        return text_of(body), True

    if low.endswith(".doc") or low.endswith(".docx") or body[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or body[:2] == b"PK":
        from .docread import extract

        return extract(body, url)

    raw = _decode(body, content_type)
    return _strip_html(raw), True


#: Public names for the two helpers above. Other modules read documents the
#: same way the gate does — one decoder, one PDF/Word/HTML reader — so the
#: rule for "what does this page say" lives in exactly one place.
decode_bytes = _decode
page_text = _page_text


def _cache_path(url: str) -> Path:
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".bin")


#: One lock per URL. Many records cite the same page (a table of figures is
#: cited by every row of it), and the check runs in parallel — without a lock
#: the threads would fetch the same PDF at the same time and write over each
#: other's cache file.
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(url: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(url, threading.Lock())


def _write_cache(path: Path, body: bytes) -> None:
    """Write the cache file atomically.

    A reader must never see half a document: a PDF cut in the middle parses
    into something that looks like a document with different text, and the
    figures would be reported as missing.
    """
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(body)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _load(url: str, use_cache: bool) -> tuple[bytes, str, bool]:
    """(body, content-type, cached) for a URL."""
    path = _cache_path(url)
    with _lock_for(url):
        if use_cache and path.exists():
            return path.read_bytes(), "cached", True
        body, ctype = _fetch(url)
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            _write_cache(path, body)
        except OSError:
            pass
        return body, ctype, False


def _is_image(body: bytes, ctype: str) -> bool:
    """True when the downloaded bytes are a picture (no text layer to look in)."""
    if ctype and not ctype == "cached" and ctype.lower().startswith("image/"):
        return True
    return body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n" or body[:6] in (b"GIF87a", b"GIF89a")


def _no_text_layer(body: bytes, url: str, text: str) -> bool:
    """True when a document is big but its text cannot be extracted.

    Some publishers draw the text of a communiqué as vector paths instead of
    embedding fonts: Guangdong's 2025 bulletin is 10 MB of shapes with no
    /ToUnicode anywhere. There is then nothing for the gate to look in, which
    is not the same as the number being absent — so it must be reported as
    unreadable rather than as a mismatch.
    """
    low = url.lower()
    binary = low.endswith((".pdf", ".doc", ".docx")) or body[:5] == b"%PDF-"
    return binary and len(body) > 200_000 and len(_key(text)) < 200


def _documents(rec: Record, use_cache: bool) -> tuple[list[Document], list[str]]:
    """The cited page and its attachments, plus the errors met on the way."""
    docs: list[Document] = []
    errors: list[str] = []
    try:
        body, ctype, _cached = _load(rec.url, use_cache)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return [], [f"{type(exc).__name__}: {exc}"]

    try:
        text, faithful = _page_text(rec.url, body, ctype)
    except Exception as exc:  # a malformed document must not take the run down
        return [], [f"decode failed: {exc}"]

    raw = _decode(body, ctype) if not rec.url.lower().endswith((".pdf", ".doc", ".docx")) else ""
    # Some provincial bureaux publish the communiqué itself as a run of page
    # images. There is no text to look in, which is not the same as the number
    # being absent — so it is reported as unreadable, not as a mismatch.
    images_only = bool(raw) and len(_key(text)) < 1500 and _image_count(raw) >= 3
    # A page that publishes its tables as pictures has no text for the figures
    # in them; the gate must know that before it calls a figure wrong.
    tables_as_images = bool(raw) and _table_images(raw) > 0
    # The document may BE a picture: the 中国统计年鉴 publishes its tables as
    # .jpg (there is no text layer at all). That is unreadable, not a mismatch.
    is_image = _is_image(body, ctype) or rec.url.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp"))

    docs.append(Document(rec.url, text, faithful, images_only, tables_as_images, is_image,
                         _no_text_layer(body, rec.url, text)))

    # A bulletin published as an attachment: follow the link into the file.
    for link in _attachments(rec.url, raw):
        try:
            abody, actype, _c = _load(link, use_cache)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            errors.append(f"{link}: {type(exc).__name__}")
            continue
        try:
            atext, afaithful = _page_text(link, abody, actype)
        except Exception:
            continue
        if atext.strip():
            docs.append(Document(link, atext, afaithful, no_text_layer=_no_text_layer(abody, link, atext)))
    return docs, errors


def _match(docs: list[Document], rec: Record) -> tuple[str, str, str]:
    """Find the number (or the quote) in the documents.

    Returns (status, detail, matched_on) where status is "ok", "mismatch" or
    "unreadable" and matched_on is "quote" or "number".
    """
    quote = _quote_of(rec.note)
    variants = [v for v in _number_variants(rec.value) if _key(v)]
    quote_figures = [n for n in _numbers_in(quote) if _key(n)]
    faithful_hit = ""
    heuristic_quote = ""
    images_only = False
    tables_as_images = False
    saw_image = False
    no_text_layer = False
    # A quote that names a table ("表3 …") is a figure read out of a table.
    quotes_a_table = bool(re.search(r"表\s*\d|^表", quote))
    # A figure that is the sum of two rows the source prints separately: the
    # total itself is nowhere in the document, so look for the two operands
    # the note names, and check that they add up to what we published. (The
    # 交通运输部's port table prints every province once under 沿海 and once
    # under 内河.)  When the note is of that shape, the figures inside it are
    # the operands — not another way of writing our number — so the
    # "our value uses another unit" fallback must not treat one of them as
    # proof.
    operands = _sum_operands(rec.note)
    is_sum = bool(operands) and abs(sum(operands) - float(rec.value)) < 1e-6

    for doc in docs:
        if doc.images_only:
            images_only = True
        if doc.tables_as_images:
            tables_as_images = True
        if doc.is_image:
            saw_image = True
            # 一张图片的「正文」是二进制，不是文字。**在里面找数字，找到也
            # 说明不了任何事**：年鉴把表发布成 .jpg，北京那一格的 455.64 会
            # 取整成 455，而 JPEG 的二进制里恰好有「455」三个字节——闸门就
            # 报了「找到该数，通过」。那不是核对过，那是撞上了。所以图片不进
            # 查找，直接落到「unreadable：这张表得靠人看」。
            continue
        if doc.no_text_layer:
            no_text_layer = True
        flat = _key(doc.text)
        if not flat:
            continue
        quote_hit = bool(quote) and bool(_key(quote)) and _key(quote) in flat
        if doc.images_only:
            # 这一页把公报**发布成图片**——上面那点文字是导航（标题里就有
            # 「2025年」，日期里就有「2026」），不是公报正文。**短数字在导航里
            # 撞上是常事，不算核对过**：改这一处之前，太原与南昌那几格读图
            # 转录的数就是这样「核对通过」的——它其实一个字也没核对。
            # 但一段长引文原句逐字出现在页面上，说明这段文字就是正文（导航
            # 凑不出这么长的一句），那才算数。
            if quote_hit and doc.faithful:
                detail = "" if doc.url == rec.url else f"found in attachment {doc.url}"
                return "ok", detail, "quote"
            continue
        if is_sum and all(_key(f"{abs(o):g}") in flat for o in operands):
            written = " ".join(
                (f"+ {abs(o):g}" if o >= 0 else f"− {abs(o):g}")
                for o in operands[1:]
            )
            return (
                "ok",
                f"the figure is built from figures printed in the source "
                f"({abs(operands[0]):g} {written})",
                "sum",
            )
        if quote_hit:
            if doc.faithful:
                detail = "" if doc.url == rec.url else f"found in attachment {doc.url}"
                return "ok", detail, "quote"
            heuristic_quote = doc.url
            continue
        for v in variants:
            if _key(v) in flat:
                if doc.faithful:
                    return "ok", "quote not found verbatim, number present", "number"
                if not faithful_hit:
                    faithful_hit = doc.url
                break
        else:
            # The source may write the figure in another unit than ours.
            for n in ([] if operands else quote_figures):
                if _key(n) in flat:
                    if doc.faithful:
                        return (
                            "ok",
                            f"the figure {n} of our quote is in the text (our value uses another unit)",
                            "quote-figure",
                        )
                    if not faithful_hit:
                        faithful_hit = doc.url
                    break
            continue

    if heuristic_quote:
        return "ok", f"quote found in attachment {heuristic_quote} (text recovered heuristically)", "quote"
    if images_only:
        return (
            "unreadable",
            "the page publishes the document as images — there is no text layer to look in",
            "",
        )
    if tables_as_images and quotes_a_table:
        # The figure is in a table, and this page publishes its tables as
        # pictures: there is no text for the gate to find it in. That is not
        # proof that the figure is wrong — it is proof that it needs a human.
        return (
            "unreadable",
            "the figure is in a table that this page publishes as an image — "
            "there is no text layer to check it against; needs manual confirmation",
            "",
        )
    if saw_image:
        # The source IS a picture (a yearbook table published as .jpg). There
        # is no text layer at all, so the number cannot be found in it — that
        # is not proof that the figure is wrong; it needs a human.
        return (
            "unreadable",
            "the source is a picture — there is no text layer to check the figure "
            "against; needs manual confirmation",
            "",
        )
    if no_text_layer:
        # The document is big but its text is drawn as shapes, so there is
        # nothing to look the figure up in. Calling that a mismatch would
        # accuse correct figures of being wrong; it needs a human, not a verdict.
        return (
            "unreadable",
            "the source is a document with no text layer (the text is drawn as shapes) — "
            "there is nothing to check the figure against; needs manual confirmation",
            "",
        )
    if faithful_hit:
        return (
            "unreadable",
            f"number appears in {faithful_hit}, whose text is only recoverable heuristically — "
            "needs manual confirmation",
            "number",
        )
    for doc in docs:
        flat = _key(doc.text)
        if flat and any(marker in flat for marker in CHALLENGE_MARKERS):
            return (
                "unreadable",
                "这一回读到的是人机校验或访问拦截页，不是公报本身——那个数没有被否证，"
                "只是这一次没有读到",
                "",
            )
    return "mismatch", "neither the quoted sentence nor the number appears", ""


def check_record(rec: Record, use_cache: bool = True) -> Outcome:
    """Fetch the source of one record and look for the number."""
    docs, errors = _documents(rec, use_cache)
    if not docs:
        return Outcome(rec, "unreadable", errors[0] if errors else "could not read the source")

    status, detail, matched_on = _match(docs, rec)
    if status == "mismatch" and errors:
        # The page had no number and its attachment could not be read: that is
        # not proof that the number is wrong.
        return Outcome(rec, "unreadable", f"attachment unreadable: {'; '.join(errors)}")
    return Outcome(rec, status, detail, matched_on)


def check_all(recs: list[Record], jobs: int = 8, use_cache: bool = True) -> Report:
    """Check every record, in parallel."""
    report = Report()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for outcome in pool.map(lambda r: check_record(r, use_cache), recs):
            report.outcomes.append(outcome)
    return report


def load_records(config_dir: Path) -> list[Record]:
    """Every statistic in pipeline/config/*.json that cites a source."""
    recs: list[Record] = []
    for path in sorted(config_dir.glob("*.json")):
        if path.name in ("city_roster.json", "specialization.json", "civ_mapping.json"):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data.get("rows") if isinstance(data, dict) and "rows" in data else data
        if isinstance(rows, dict):
            items = list(rows.items())
        else:
            items = [(str(i), r) for i, r in enumerate(rows)]
        for key, row in items:
            if not isinstance(row, dict):
                continue
            stats = row.get("stats") if isinstance(row.get("stats"), dict) else row
            where = row.get("name") or key
            for metric, rec in stats.items():
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                url = rec.get("url")
                if not url:
                    continue
                recs.append(
                    Record(
                        where=str(where),
                        metric=metric,
                        value=float(rec["value"]),
                        unit=rec.get("unit", ""),
                        year=int(rec.get("year") or 0),
                        source=rec.get("source", ""),
                        url=url,
                        note=rec.get("note", ""),
                    )
                )
    return recs


def load_interim_records(interim_dir: Path) -> list[Record]:
    """Every statistic a source recorded in data/interim/*.json.

    A source that reads a table of figures writes them under "records", keyed
    by the name the source itself uses and grouped the way the source groups
    them (a province's line apart from a port's). Those records are checked by
    the same gate as the hand-read ones: a figure a source produced must still
    be found in the page it cites — being read out of a machine-readable table
    is not a reason to stop checking.
    """
    recs: list[Record] = []
    for path in sorted(interim_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get("records"), dict):
            continue
        for group, named in data["records"].items():
            if not isinstance(named, dict):
                continue
            for name, stats in named.items():
                if not isinstance(stats, dict):
                    continue
                for metric, rec in stats.items():
                    if (
                        isinstance(rec, dict)
                        and "value" not in rec
                        and rec
                        and all(isinstance(v, dict) for v in rec.values())
                    ):
                        # 往年那一批多一层年份：{年份: {指标: 记录}}。
                        for metric2, r2 in rec.items():
                            if not isinstance(r2, dict) or r2.get("value") is None:
                                continue
                            url = r2.get("url")
                            if not url:
                                continue
                            recs.append(
                                Record(
                                    where=f"{group}/{name}",
                                    metric=metric2,
                                    value=float(r2["value"]),
                                    unit=r2.get("unit", ""),
                                    year=int(r2.get("year") or 0),
                                    source=r2.get("source", ""),
                                    url=url,
                                    note=r2.get("note", ""),
                                )
                            )
                        continue
                    if not isinstance(rec, dict) or rec.get("value") is None:
                        continue
                    url = rec.get("url")
                    if not url:
                        continue
                    recs.append(
                        Record(
                            where=f"{group}/{name}",
                            metric=metric,
                            value=float(rec["value"]),
                            unit=rec.get("unit", ""),
                            year=int(rec.get("year") or 0),
                            source=rec.get("source", ""),
                            url=url,
                            note=rec.get("note", ""),
                        )
                    )
    return recs

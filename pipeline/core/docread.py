"""Read the text of a Word document, in pure Python, standard library only.

Some provincial statistical communiqués are published as an attachment rather
than as a web page — Qinghai's is a `.doc`, Qingdao's is a `.docx`. To check
that a number we recorded really appears in its source, those attachments have
to be readable as text too.

Two formats, two levels of confidence:

- `.docx` is a ZIP of XML parts; `word/document.xml` holds the text, and the
  standard library reads it exactly. This is a *faithful* reading.
- `.doc` is the old binary format (an OLE2 compound file). The text inside it
  is not addressed by any standard-library reader, so this module recovers it
  heuristically — it scans for runs of UTF-16LE characters that look like
  text. That is a *guess*: the caller is told so, and a guess is never
  allowed to pass as proof.

This is the twin of `pipeline/core/pdftext.py`: same reason (no third-party
libraries), same promise (a scanned or unreadable document yields nothing,
and nothing is invented).
"""

from __future__ import annotations

import io
import re
import zipfile

#: Characters that plausibly belong to a Chinese document's text.
_TEXT_OK = re.compile(r"[ -~一-鿿　-〿＀-￯‘’“”·—…‘’]")


def is_ole2(data: bytes) -> bool:
    """True if the bytes are an OLE2 compound file (the old .doc format)."""
    return data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def extract_docx(data: bytes) -> str:
    """The text of a .docx document — read exactly, from its XML parts."""
    out: list[str] = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in sorted(z.namelist()):
            if not name.startswith("word/"):
                continue
            if not re.fullmatch(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml", name):
                continue
            xml = z.read(name).decode("utf-8", "replace")
            xml = re.sub(r"</w:p>", "\n", xml)
            xml = re.sub(r"<w:tab/>", "\t", xml)
            out.append(re.sub(r"<[^>]+>", "", xml))
    return "\n".join(out)


def extract_doc(data: bytes) -> str:
    """The text of a legacy .doc document, recovered heuristically.

    The result is a *candidate* text: it may contain fragments that were not
    really text. Callers must treat a match found here as a hint, not proof.
    """
    out: list[str] = []
    run: list[str] = []

    def flush() -> None:
        if len(run) >= 4:
            out.append("".join(run))
        run.clear()

    for i in range(0, len(data) - 1, 2):
        code = data[i] | (data[i + 1] << 8)
        if code == 0 or 0xD800 <= code <= 0xDFFF:
            flush()
            continue
        ch = chr(code)
        if _TEXT_OK.match(ch):
            run.append(ch)
        else:
            flush()
    flush()
    return "\n".join(out)


def extract(data: bytes, url: str = "") -> tuple[str, bool]:
    """(text, faithful) for a Word document.

    `faithful` is False when the text was only recovered heuristically (a
    legacy `.doc`), so the caller knows not to treat a match as proof.
    """
    low = url.lower()
    if is_ole2(data):
        return extract_doc(data), False
    if low.endswith(".docx") or data[:2] == b"PK":
        try:
            return extract_docx(data), True
        except (zipfile.BadZipFile, KeyError):
            return "", False
    if low.endswith(".doc"):
        return extract_doc(data), False
    return "", False

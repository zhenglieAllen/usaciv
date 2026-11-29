"""A minimal PNG reader, standard library only.

The pipeline reads one kind of PNG: 8-bit, non-interlaced, truecolour (with or
without an alpha channel) — the Mapzen/Nextzen *terrarium* terrain tiles. That
is a small enough subset to decode here, which keeps the pipeline free of
third-party dependencies (no Pillow, no numpy).

The decoder returns the raw samples; interpreting them as elevation is the
caller's business (terrarium packs the height into the RGB triple).
"""

from __future__ import annotations

import struct
import zlib

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class PngError(ValueError):
    """The bytes are not a PNG this reader can handle."""


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_rgb(data: bytes) -> tuple[int, int, bytearray]:
    """Decode an 8-bit non-interlaced truecolour PNG.

    Returns (width, height, pixels) where `pixels` holds `width * height * 3`
    bytes of RGB, row by row from the top. Alpha is dropped.
    """
    if not data.startswith(_PNG_MAGIC):
        raise PngError("not a PNG file")
    pos = 8
    idat: list[bytes] = []
    width = height = depth = colour = interlace = 0
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            width, height, depth, colour, _comp, _filt, interlace = struct.unpack(">IIBBBBB", body[:13])
        elif ctype == b"IDAT":
            idat.append(body)
        elif ctype == b"IEND":
            break
        pos += 12 + length
    if depth != 8 or colour not in (2, 6) or interlace != 0:
        raise PngError(f"unsupported PNG (depth {depth}, colour type {colour}, interlace {interlace})")
    if not idat:
        raise PngError("PNG without image data")

    raw = zlib.decompress(b"".join(idat))
    bpp = 3 if colour == 2 else 4
    stride = width * bpp
    if len(raw) < height * (stride + 1):
        raise PngError("truncated PNG image data")

    out = bytearray(height * stride)
    prev = bytearray(stride)
    src = 0
    dst = 0
    for _ in range(height):
        ftype = raw[src]
        src += 1
        line = bytearray(raw[src:src + stride])
        src += stride
        if ftype == 0:
            pass
        elif ftype == 1:  # Sub: each byte adds the one to its left
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif ftype == 2:  # Up: each byte adds the one above it
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:  # Average
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                up = prev[x]
                upleft = prev[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + _paeth(left, up, upleft)) & 0xFF
        else:
            raise PngError(f"unknown PNG filter type {ftype}")
        out[dst:dst + stride] = line
        dst += stride
        prev = line
    if bpp == 4:  # drop the alpha channel
        rgb = bytearray(width * height * 3)
        for i in range(width * height):
            rgb[i * 3:i * 3 + 3] = out[i * 4:i * 4 + 3]
        return width, height, rgb
    return width, height, out

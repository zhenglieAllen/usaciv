"""Reading the GeoTIFF that WorldPop ships — standard library only.

The gridded-population source is a GeoTIFF.  This module reads the exact
flavour WorldPop publishes:

* classic TIFF or BigTIFF, one band, 32-bit float samples;
* strips, LZW-compressed (uncompressed and Deflate also work);
* the horizontal-differencing predictor, which libtiff applies to the *bit
  pattern* of the sample rather than to its numeric value;
* the GeoTIFF tags that place the grid on the globe (ModelPixelScale +
  ModelTiepoint): a north-up geographic grid, a fixed fraction of a degree per
  pixel.

Nothing else is supported.  Several bands, tiles, other sample types and other
predictors are refused with a clear error rather than read as something they
are not: the project has no third-party dependencies, and a raster the reader
does not understand must never quietly become numbers on the map.
"""

from __future__ import annotations

import struct
import sys
import zlib
from array import array
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path

# TIFF field types and the number of bytes each value takes.
_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 16: 8, 17: 8, 18: 8}

TAG_WIDTH, TAG_HEIGHT, TAG_BITS, TAG_COMPRESSION = 256, 257, 258, 259
TAG_STRIP_OFFSETS, TAG_SAMPLES, TAG_ROWS_PER_STRIP, TAG_STRIP_BYTES = 273, 277, 278, 279
TAG_PLANAR, TAG_PREDICTOR, TAG_FORMAT = 284, 317, 339
TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_NODATA = 33550, 33922, 42113

COMPRESSION_NONE, COMPRESSION_LZW, COMPRESSION_DEFLATE = 1, 5, 8
SAMPLE_UINT, SAMPLE_INT, SAMPLE_FLOAT = 1, 2, 3

#: array type codes for the sample widths, used to undo the predictor.
_UNSIGNED_CODE = {8: "B", 16: "H", 32: "I", 64: "Q"}
#: array type codes for the sample values themselves.
_VALUE_CODE = {(16, SAMPLE_UINT): "H", (32, SAMPLE_UINT): "I", (32, SAMPLE_INT): "i", (32, SAMPLE_FLOAT): "f"}


class TiffError(ValueError):
    """The file is a TIFF this reader does not support."""


def lzw_decode(data: bytes) -> bytes:
    """Decode a TIFF LZW strip (compression 5).

    TIFF's LZW is the usual LZW with two differences from the original GIF
    variant: the codes are packed most-significant-bit first, and the width
    grows one code early (the "early change"), so the switch from 9 to 10 bits
    happens when the next code would be 511 rather than 512.
    """
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    width = 9
    prev = None
    bitpos = 0
    nbits = len(data) * 8
    while bitpos + width <= nbits:
        # The code may straddle three bytes; read them and pick the bits out.
        byte_i = bitpos >> 3
        chunk = data[byte_i : byte_i + 3]
        chunk = chunk + b"\x00" * (3 - len(chunk))
        word = (chunk[0] << 16) | (chunk[1] << 8) | chunk[2]
        code = (word >> (24 - (bitpos & 7) - width)) & ((1 << width) - 1)
        bitpos += width

        if code == 257:  # end of information
            break
        if code == 256:  # clear the table
            table = [bytes([i]) for i in range(256)] + [b"", b""]
            width = 9
            prev = None
            continue

        if prev is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        else:
            entry = prev + prev[:1]
            table.append(entry)
        out += entry
        prev = entry
        if len(table) == (1 << width) - 1 and width < 12:
            width += 1
    return bytes(out)


@dataclass(frozen=True)
class GeoTransform:
    """Where the grid sits: a rectangle in degrees.

    `lon0`/`lat0` are the coordinates of the *upper left corner* of the raster
    and `lon_step`/`lat_step` the size of one pixel (lat_step is negative when
    the rows run north to south, which is the usual case).
    """

    lon0: float
    lat0: float
    lon_step: float
    lat_step: float

    def lonlat(self, col: float, row: float) -> tuple[float, float]:
        """The longitude/latitude of a pixel *centre* (col, row are 0-based)."""
        return self.lon0 + (col + 0.5) * self.lon_step, self.lat0 + (row + 0.5) * self.lat_step

    def pixel(self, lon: float, lat: float) -> tuple[float, float]:
        """The fractional pixel coordinates of a longitude/latitude."""
        return (lon - self.lon0) / self.lon_step - 0.5, (lat - self.lat0) / self.lat_step - 0.5


@dataclass
class Raster:
    """A decoded single-band raster."""

    width: int
    height: int
    transform: GeoTransform
    values: array
    nodata: float | None = None

    def row_lat(self, row: int) -> float:
        """The latitude of the centre of a row."""
        return self.transform.lat0 + (row + 0.5) * self.transform.lat_step

    def col_lon(self, col: int) -> float:
        """The longitude of the centre of a column."""
        return self.transform.lon0 + (col + 0.5) * self.transform.lon_step

    def at(self, row: int, col: int) -> float:
        return self.values[row * self.width + col]


def _read_ifd(data: bytes, offset: int, big: bool, bo: str) -> dict[int, tuple[int, int, bytes]]:
    """The tags of one image file directory: {tag: (type, count, raw bytes)}."""
    if big:
        count = struct.unpack(bo + "Q", data[offset : offset + 8])[0]
        pos, entry_size, inline = offset + 8, 20, 8
    else:
        count = struct.unpack(bo + "H", data[offset : offset + 2])[0]
        pos, entry_size, inline = offset + 2, 12, 4
    tags: dict[int, tuple[int, int, bytes]] = {}
    for _ in range(count):
        tag, typ = struct.unpack(bo + "HH", data[pos : pos + 4])
        if big:
            cnt = struct.unpack(bo + "Q", data[pos + 4 : pos + 12])[0]
            value_at = pos + 12
        else:
            cnt = struct.unpack(bo + "I", data[pos + 4 : pos + 8])[0]
            value_at = pos + 8
        size = _TYPE_SIZE.get(typ, 0) * cnt
        if size <= inline:
            raw = data[value_at : value_at + size]
        else:
            pointer = struct.unpack(bo + ("Q" if big else "I"), data[value_at : value_at + inline])[0]
            raw = data[pointer : pointer + size]
        tags[tag] = (typ, cnt, raw)
        pos += entry_size
    return tags


def _values(tags: dict[int, tuple[int, int, bytes]], tag: int, bo: str) -> list:
    """The numbers behind a tag (ASCII tags come back as strings)."""
    if tag not in tags:
        return []
    typ, cnt, raw = tags[tag]
    if typ == 2:
        return [raw.split(b"\x00")[0].decode("ascii", "replace")]
    if typ == 3:
        return list(struct.unpack(bo + f"{cnt}H", raw))
    if typ in (4, 16):
        return list(struct.unpack(bo + (f"{cnt}I" if typ == 4 else f"{cnt}Q"), raw))
    if typ == 1:
        return list(raw)
    if typ == 12:
        return list(struct.unpack(bo + f"{cnt}d", raw))
    if typ == 11:
        return list(struct.unpack(bo + f"{cnt}f", raw))
    return []


def _undo_predictor(buf: bytes, width: int, rows: int, bits: int, big_endian: bool) -> bytes:
    """Undo libtiff's horizontal differencing.

    The predictor differences the *bit pattern* of the sample, not its
    numeric value, so the reconstruction is a running sum of the unsigned
    integers of the sample width, taken modulo 2^bits, and the result is read
    back as the original sample type.
    """
    code = _UNSIGNED_CODE.get(bits)
    if code is None:
        raise TiffError(f"不支持的位深：{bits} 位")
    sample_bytes = bits // 8
    row_bytes = width * sample_bytes
    mask = (1 << bits) - 1
    native_big = sys.byteorder == "big"
    out = bytearray(len(buf))
    for r in range(rows):
        row = buf[r * row_bytes : (r + 1) * row_bytes]
        words = array(code)
        words.frombytes(row)
        if big_endian != native_big:
            words.byteswap()
        summed = array(code, [v & mask for v in accumulate(words)])
        if big_endian != native_big:
            summed.byteswap()
        out[r * row_bytes : (r + 1) * row_bytes] = summed.tobytes()
    return bytes(out)


def _decode_strip(raw: bytes, compression: int) -> bytes:
    if compression == COMPRESSION_NONE:
        return raw
    if compression == COMPRESSION_LZW:
        return lzw_decode(raw)
    if compression == COMPRESSION_DEFLATE:
        return zlib.decompress(raw)
    raise TiffError(f"不支持的压缩方式：{compression}")


def read_geotiff(path: str | Path) -> Raster:
    """Read a single-band GeoTIFF into a `Raster`.

    The file must be a (Big)TIFF with one band of 16/32-bit samples, stored in
    strips, optionally LZW- or Deflate-compressed and optionally with the
    horizontal-differencing predictor.
    """
    data = Path(path).read_bytes()
    if len(data) < 8:
        raise TiffError("文件太短，不是 TIFF")
    bo = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else None
    if bo is None:
        raise TiffError("不是 TIFF：缺少字节序标记")
    big_endian = bo == ">"
    magic = struct.unpack(bo + "H", data[2:4])[0]
    if magic == 42:
        big = False
        ifd_offset = struct.unpack(bo + "I", data[4:8])[0]
    elif magic == 43:
        big = True
        offset_size = struct.unpack(bo + "H", data[4:6])[0]
        if offset_size != 8:
            raise TiffError(f"不支持的 BigTIFF 偏移宽度：{offset_size}")
        ifd_offset = struct.unpack(bo + "Q", data[8:16])[0]
    else:
        raise TiffError(f"不是 TIFF：魔数 {magic}")

    tags = _read_ifd(data, ifd_offset, big, bo)

    def one(tag: int, default=None):
        vals = _values(tags, tag, bo)
        return vals[0] if vals else default

    width = one(TAG_WIDTH)
    height = one(TAG_HEIGHT)
    bits = one(TAG_BITS)
    compression = one(TAG_COMPRESSION, COMPRESSION_NONE)
    samples = one(TAG_SAMPLES, 1)
    rows_per_strip = one(TAG_ROWS_PER_STRIP, height)
    planar = one(TAG_PLANAR, 1)
    predictor = one(TAG_PREDICTOR, 1)
    fmt = one(TAG_FORMAT, SAMPLE_UINT)

    if samples != 1:
        raise TiffError(f"只支持单波段的文件，这个文件有 {samples} 个波段")
    if planar != 1:
        raise TiffError(f"只支持平面式存储，这个文件是 {planar}")
    if predictor not in (1, 2):
        raise TiffError(f"不支持的预测器：{predictor}")
    code = _VALUE_CODE.get((bits, fmt))
    if code is None:
        raise TiffError(f"不支持的样本类型：{bits} 位 / 格式 {fmt}")

    offsets = _values(tags, TAG_STRIP_OFFSETS, bo)
    counts = _values(tags, TAG_STRIP_BYTES, bo)
    if not offsets or not counts:
        raise TiffError("文件里没有条带数据（可能是分块的 GeoTIFF，本读取器不支持）")

    values = array(code)
    row = 0
    for offset, length in zip(offsets, counts):
        raw = data[offset : offset + length]
        decoded = _decode_strip(raw, compression)
        rows_here = min(rows_per_strip, height - row)
        row_bytes = width * (bits // 8)
        decoded = decoded[: rows_here * row_bytes]
        if predictor == 2:
            decoded = _undo_predictor(decoded, width, rows_here, bits, big_endian)
        block = array(code)
        block.frombytes(decoded)
        values.extend(block)
        row += rows_here
        if row >= height:
            break

    scale = _values(tags, TAG_PIXEL_SCALE, bo)
    tie = _values(tags, TAG_TIEPOINT, bo)
    if len(scale) < 2 or len(tie) < 6:
        raise TiffError("文件缺少 GeoTIFF 的位置标签（ModelPixelScale / ModelTiepoint）")
    # GeoTIFF stores the origin of the *upper left* corner and a positive y
    # scale; the rows of a north-up raster therefore run south, i.e. the
    # latitude decreases with the row number.
    lon0 = tie[3] + (0 - tie[0]) * scale[0]
    lat0 = tie[4] - (0 - tie[1]) * abs(scale[1])
    transform = GeoTransform(lon0=lon0, lat0=lat0, lon_step=scale[0], lat_step=-abs(scale[1]))

    nodata = None
    if TAG_NODATA in tags:
        raw = tags[TAG_NODATA][2]
        try:
            nodata = float(raw.split(b"\x00")[0].decode("ascii").strip())
        except (ValueError, UnicodeDecodeError):
            nodata = None

    return Raster(width=width, height=height, transform=transform, values=values, nodata=nodata)

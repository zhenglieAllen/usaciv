"""Reading GeoTIFFs — standard library only.

The gridded-population source is a GeoTIFF, and so is the land-cover source.
This module reads the flavours those two publish:

* classic TIFF or BigTIFF, one band, 8/16/32-bit samples;
* strips *or* tiles, uncompressed, LZW- or Deflate-compressed;
* the horizontal-differencing predictor, which libtiff applies to the *bit
  pattern* of the sample rather than to its numeric value;
* the GeoTIFF tags that place the grid on the globe (ModelPixelScale +
  ModelTiepoint): a north-up geographic grid, a fixed fraction of a degree per
  pixel;
* the reduced-resolution overviews a cloud-optimised GeoTIFF carries — the
  same pixels, coarsened, which is how a 67 MB tile can be read as a 100 kB
  range request.

Nothing else is supported.  Several bands, other sample types and other
predictors are refused with a clear error rather than read as something they
are not: the project has no third-party dependencies, and a raster the reader
does not understand must never quietly become numbers on the map.

Reading does not need a local file: everything goes through a `read(offset,
length)` callable, so the same code reads a file on disk and a tile on a
server (see `pipeline/core/cog.py` for the HTTP range reader).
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
TAG_TILE_WIDTH, TAG_TILE_LENGTH = 322, 323
TAG_TILE_OFFSETS, TAG_TILE_BYTES = 324, 325
TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_NODATA = 33550, 33922, 42113

COMPRESSION_NONE, COMPRESSION_LZW, COMPRESSION_DEFLATE = 1, 5, 8
SAMPLE_UINT, SAMPLE_INT, SAMPLE_FLOAT = 1, 2, 3

#: array type codes for the sample widths, used to undo the predictor.
_UNSIGNED_CODE = {8: "B", 16: "H", 32: "I", 64: "Q"}
#: array type codes for the sample values themselves.
_VALUE_CODE = {
    (8, SAMPLE_UINT): "B",
    (16, SAMPLE_UINT): "H",
    (32, SAMPLE_UINT): "I",
    (32, SAMPLE_INT): "i",
    (32, SAMPLE_FLOAT): "f",
}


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


def _read_ifd(read, offset: int, big: bool, bo: str) -> dict[int, tuple[int, int, bytes]]:
    """The tags of one image file directory: {tag: (type, count, raw bytes)}.

    `read(offset, length)` returns the bytes; it is a callable so the same
    code reads a local file and a remote tile (a range request at a time).
    """
    if big:
        count = struct.unpack(bo + "Q", read(offset, 8))[0]
        start, entry_size, inline = offset + 8, 20, 8
    else:
        count = struct.unpack(bo + "H", read(offset, 2))[0]
        start, entry_size, inline = offset + 2, 12, 4
    raw_dir = read(start, count * entry_size)
    tags: dict[int, tuple[int, int, bytes]] = {}
    for i in range(count):
        at = i * entry_size
        tag, typ = struct.unpack(bo + "HH", raw_dir[at : at + 4])
        if big:
            cnt = struct.unpack(bo + "Q", raw_dir[at + 4 : at + 12])[0]
            value_at = at + 12
        else:
            cnt = struct.unpack(bo + "I", raw_dir[at + 4 : at + 8])[0]
            value_at = at + 8
        size = _TYPE_SIZE.get(typ, 0) * cnt
        if size <= inline:
            raw = raw_dir[value_at : value_at + size]
        else:
            pointer = struct.unpack(bo + ("Q" if big else "I"), raw_dir[value_at : value_at + inline])[0]
            raw = read(pointer, size)
        tags[tag] = (typ, cnt, raw)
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

    The file must be a (Big)TIFF with one band of 8/16/32-bit samples, stored
    in strips or tiles, optionally LZW- or Deflate-compressed and optionally
    with the horizontal-differencing predictor.
    """
    data = Path(path).read_bytes()
    return read_geotiff_bytes(data)


def read_geotiff_bytes(data: bytes, *, level: int = 0) -> Raster:
    """Read a GeoTIFF that is already in memory."""
    return read_geotiff_source(lambda off, ln: data[off : off + ln], len(data), level=level)


def read_geotiff_source(read, size: int, *, level: int = 0) -> Raster:
    """Read a GeoTIFF through a random-access reader.

    `read(offset, length)` returns the requested bytes.  `level` picks the
    image: 0 is the full resolution, 1 and up are the reduced-resolution
    overviews of a cloud-optimised GeoTIFF (the same data, coarsened).  The
    overviews carry no position tags of their own — they are placed by the
    full-resolution image they belong to.
    """
    if size < 8:
        raise TiffError("文件太短，不是 TIFF")
    head = read(0, 8)
    bo = "<" if head[:2] == b"II" else ">" if head[:2] == b"MM" else None
    if bo is None:
        raise TiffError("不是 TIFF：缺少字节序标记")
    big_endian = bo == ">"
    magic = struct.unpack(bo + "H", head[2:4])[0]
    if magic == 42:
        big = False
        ifd_offset = struct.unpack(bo + "I", head[4:8])[0]
    elif magic == 43:
        big = True
        offset_size = struct.unpack(bo + "H", head[4:6])[0]
        if offset_size != 8:
            raise TiffError(f"不支持的 BigTIFF 偏移宽度：{offset_size}")
        ifd_offset = struct.unpack(bo + "Q", read(8, 8))[0]
    else:
        raise TiffError(f"不是 TIFF：魔数 {magic}")

    # The overviews sit in the chain of image file directories; the base
    # image is the first one.
    base_tags = _read_ifd(read, ifd_offset, big, bo)
    tags = base_tags
    for _ in range(level):
        nxt = _next_ifd(read, ifd_offset, big, bo)
        if not nxt:
            raise TiffError(f"文件里没有第 {level} 级概览")
        ifd_offset = nxt
        tags = _read_ifd(read, ifd_offset, big, bo)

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

    values = array(code)
    tile_width = one(TAG_TILE_WIDTH)
    tile_length = one(TAG_TILE_LENGTH)
    if tile_width and tile_length:
        values = _read_tiles(read, tags, bo, width, height, tile_width, tile_length, compression, predictor, bits, big_endian, code)
    else:
        offsets = _values(tags, TAG_STRIP_OFFSETS, bo)
        counts = _values(tags, TAG_STRIP_BYTES, bo)
        if not offsets or not counts:
            raise TiffError("文件里既没有条带数据也没有分块数据")
        row = 0
        for offset, length in zip(offsets, counts):
            raw = read(offset, length)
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

    # The position tags live in the base image; an overview is the same
    # rectangle with a coarser pixel.
    scale = _values(base_tags, TAG_PIXEL_SCALE, bo)
    tie = _values(base_tags, TAG_TIEPOINT, bo)
    if len(scale) < 2 or len(tie) < 6:
        raise TiffError("文件缺少 GeoTIFF 的位置标签（ModelPixelScale / ModelTiepoint）")
    # GeoTIFF stores the origin of the *upper left* corner and a positive y
    # scale; the rows of a north-up raster therefore run south, i.e. the
    # latitude decreases with the row number.
    lon0 = tie[3] + (0 - tie[0]) * scale[0]
    lat0 = tie[4] - (0 - tie[1]) * abs(scale[1])
    base_width = _values(base_tags, TAG_WIDTH, bo)[0]
    zoom = base_width / width if width else 1.0
    transform = GeoTransform(
        lon0=lon0, lat0=lat0, lon_step=scale[0] * zoom, lat_step=-abs(scale[1]) * zoom
    )

    nodata = None
    if TAG_NODATA in tags:
        raw = tags[TAG_NODATA][2]
        try:
            nodata = float(raw.split(b"\x00")[0].decode("ascii").strip())
        except (ValueError, UnicodeDecodeError):
            nodata = None

    return Raster(width=width, height=height, transform=transform, values=values, nodata=nodata)


def _next_ifd(read, offset: int, big: bool, bo: str) -> int:
    """The offset of the image file directory that follows this one (0 if none)."""
    if big:
        count = struct.unpack(bo + "Q", read(offset, 8))[0]
        pos = offset + 8 + count * 20
    else:
        count = struct.unpack(bo + "H", read(offset, 2))[0]
        pos = offset + 2 + count * 12
    size = 8 if big else 4
    raw = read(pos, size)
    return struct.unpack(bo + ("Q" if big else "I"), raw)[0]


def _read_tiles(read, tags, bo, width, height, tile_width, tile_length, compression, predictor, bits, big_endian, code):
    """Assemble a tiled image into one flat array of samples."""
    offsets = _values(tags, TAG_TILE_OFFSETS, bo)
    counts = _values(tags, TAG_TILE_BYTES, bo)
    if not offsets or not counts:
        raise TiffError("文件里没有分块数据")
    across = (width + tile_width - 1) // tile_width
    values = array(code, [0]) * (width * height)
    for index, (offset, length) in enumerate(zip(offsets, counts)):
        decoded = _decode_strip(read(offset, length), compression)
        tile = array(code)
        tile.frombytes(decoded[: tile_length * tile_width * (bits // 8)])
        if predictor == 2:
            tile = array(code)
            tile.frombytes(_undo_predictor(tile.tobytes(), tile_width, tile_length, bits, big_endian))
        tile_row, tile_col = divmod(index, across)
        top = tile_row * tile_length
        left = tile_col * tile_width
        rows_here = min(tile_length, height - top)
        cols_here = min(tile_width, width - left)
        for r in range(rows_here):
            start = r * tile_width
            at = (top + r) * width + left
            values[at : at + cols_here] = tile[start : start + cols_here]
    return values



#: The sample widths this writer can write, with the array type code and the
#: TIFF sample format.
_WRITE_FORMATS = {
    "B": (8, SAMPLE_UINT),
    "H": (16, SAMPLE_UINT),
    "I": (32, SAMPLE_UINT),
    "f": (32, SAMPLE_FLOAT),
}


def write_geotiff(path: str | Path, raster: Raster, *, nodata: float | None = None) -> None:
    """Write a single-band GeoTIFF: classic TIFF, one Deflate-compressed strip.

    This is the counterpart of `read_geotiff`: the pipeline saves the raster
    it pulled from a server (a land-cover tile, say) as a plain file, so the
    cleaning step works from the disk and not from the network.
    """
    code = raster.values.typecode
    if code not in _WRITE_FORMATS:
        raise TiffError(f"不能写入的样本类型：{code}")
    bits, fmt = _WRITE_FORMATS[code]
    raw = raster.values.tobytes()
    compressed = zlib.compress(raw, 6)

    bo = "<"
    entries: list[tuple[int, int, int, bytes]] = []  # tag, type, count, payload (inline or blob)

    def add(tag: int, typ: int, count: int, payload: bytes) -> None:
        entries.append((tag, typ, count, payload))

    add(256, 3, 1, struct.pack(bo + "H", raster.width))
    add(257, 3, 1, struct.pack(bo + "H", raster.height))
    add(258, 3, 1, struct.pack(bo + "H", bits))
    add(259, 3, 1, struct.pack(bo + "H", COMPRESSION_DEFLATE))
    add(262, 3, 1, struct.pack(bo + "H", 1))  # PhotometricInterpretation: BlackIsZero
    add(277, 3, 1, struct.pack(bo + "H", 1))  # SamplesPerPixel
    add(278, 3, 1, struct.pack(bo + "H", raster.height))  # RowsPerStrip: one strip
    add(284, 3, 1, struct.pack(bo + "H", 1))  # PlanarConfiguration: chunky
    add(339, 3, 1, struct.pack(bo + "H", fmt))
    add(33550, 12, 3, struct.pack(bo + "3d", abs(raster.transform.lon_step), abs(raster.transform.lat_step), 0.0))
    add(
        33922,
        12,
        6,
        struct.pack(bo + "6d", 0.0, 0.0, 0.0, raster.transform.lon0, raster.transform.lat0, 0.0),
    )
    if nodata is not None:
        add(42113, 2, len(str(nodata)) + 1, str(nodata).encode("ascii") + b"\x00")

        # Lay the file out: header, image directory, then the blobs that do not
    # fit inline (the sample data, the doubles, the text).  The two strip
    # tags carry a 4-byte value each, so they fit inline and do not move the
    # blobs — they can be added after the layout is known.
    ifd_offset = 8
    ifd_size = 2 + 12 * (len(entries) + 2) + 4
    blob_offset = ifd_offset + ifd_size
    blobs: list[bytes] = []
    packed: list[tuple[int, int, int, bytes, int]] = []
    for tag, typ, count, payload in entries:
        if len(payload) <= 4:
            packed.append((tag, typ, count, payload, 0))
        else:
            packed.append((tag, typ, count, payload, blob_offset))
            blobs.append(payload)
            blob_offset += len(payload) + (len(payload) & 1)
    strip_offset = blob_offset
    blobs.append(compressed)
    packed.append((273, 4, 1, struct.pack(bo + "I", strip_offset), 0))
    packed.append((279, 4, 1, struct.pack(bo + "I", len(compressed)), 0))

    out = bytearray()
    out += b"II" + struct.pack(bo + "H", 42) + struct.pack(bo + "I", ifd_offset)
    out += struct.pack(bo + "H", len(packed))
    for tag, typ, count, payload, offset in packed:
        out += struct.pack(bo + "HHI", tag, typ, count)
        if offset:
            out += struct.pack(bo + "I", offset)
        else:
            out += payload + b"\x00" * (4 - len(payload))
    out += struct.pack(bo + "I", 0)  # no further image directory
    for blob in blobs:
        out += blob
        if len(blob) & 1:
            out += b"\x00"
    Path(path).write_bytes(bytes(out))

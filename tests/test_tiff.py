"""GeoTIFF 读取器（pipeline/core/tiff.py）的测试。

WorldPop 的格点人口是一份 BigTIFF（LZW 压缩 + 水平差分预测器），项目又只许用
标准库，所以这个读取器是自己写的。测试分三层：

  * **自己造的字节**：测试里手写一个最小的 GeoTIFF（未压缩 / 带预测器 / LZW），
    读回来必须一模一样——这样不依赖任何外部文件；
  * **LZW 往返**：测试里也写一个编码器，编码—解码必须还原；
  * **真实文件**：如果本地缓存了 WorldPop 的 tif，就拿几个黄金值对一遍
    （上海 downtown 的像元、nodata、地理定位），没有缓存就跳过。
"""

import math
import struct
import tempfile
import unittest
from array import array
from pathlib import Path

from pipeline.core.tiff import GeoTransform, Raster, TiffError, lzw_decode, read_geotiff

# --- 一个最小的 GeoTIFF 写入器（只在测试里用） ----------------------------------

T_SHORT, T_LONG, T_ASCII, T_FLOAT, T_DOUBLE = 3, 4, 2, 11, 12


def _pack(type_, values):
    if type_ == T_SHORT:
        return struct.pack("<%dH" % len(values), *values)
    if type_ == T_LONG:
        return struct.pack("<%dI" % len(values), *values)
    if type_ == T_ASCII:
        return values
    if type_ == T_FLOAT:
        return struct.pack("<%df" % len(values), *values)
    if type_ == T_DOUBLE:
        return struct.pack("<%dd" % len(values), *values)
    raise ValueError(type_)


def build_tiff(
    width,
    height,
    samples,
    *,
    predictor=1,
    compression=1,
    pixel_scale=(0.01, 0.01, 0.0),
    tiepoint=(0.0, 0.0, 0.0, 100.0, 50.0, 0.0),
    nodata=None,
    samples_per_pixel=1,
    planar=1,
    compression_tag=None,
    magic=42,
):
    """A minimal single-band GeoTIFF, built here so the reader is tested against
    bytes we control rather than against a file that happens to be on disk."""
    data = struct.pack("<%df" % len(samples), *samples)
    if predictor == 2:
        data = encode_predictor(data, width)
    if compression == 5:
        data = lzw_encode(data)

    entries = [
        (256, T_LONG, [width]),
        (257, T_LONG, [height]),
        (258, T_SHORT, [32]),
        (259, T_SHORT, [compression if compression_tag is None else compression_tag]),
        (277, T_SHORT, [samples_per_pixel]),
        (284, T_SHORT, [planar]),
        (317, T_SHORT, [predictor]),
        (339, T_SHORT, [3]),  # SampleFormat: IEEE floating point
        (33550, T_DOUBLE, list(pixel_scale)),
        (33922, T_DOUBLE, list(tiepoint)),
    ]
    if nodata is not None:
        entries.append((42113, T_ASCII, nodata.encode("ascii") + b"\x00"))

    # Layout: header | IFD | the values too big for the inline field | the strip.
    big = magic == 43
    header_size = 16 if big else 8
    entry_size = 20 if big else 12
    inline = 8 if big else 4
    all_entries = [
        (256, T_LONG, [width]),
        (257, T_LONG, [height]),
        (258, T_SHORT, [32]),
        (259, T_SHORT, [compression if compression_tag is None else compression_tag]),
        (273, T_LONG, [0]),  # StripOffsets — the real offset is filled in below
        (277, T_SHORT, [samples_per_pixel]),
        (278, T_LONG, [height]),
        (279, T_LONG, [len(data)]),
        (284, T_SHORT, [planar]),
        (317, T_SHORT, [predictor]),
        (339, T_SHORT, [3]),  # SampleFormat: IEEE floating point
    ] + [e for e in entries if e[0] in (33550, 33922, 42113)]
    all_entries.sort(key=lambda e: e[0])

    ifd_offset = header_size
    ifd_size = (8 if big else 2) + entry_size * len(all_entries) + (8 if big else 4)
    ext_offset = ifd_offset + ifd_size

    external = b""
    ext_offsets = {}
    for tag, type_, values in all_entries:
        raw = _pack(type_, values)
        if len(raw) <= inline:
            continue
        ext_offsets[tag] = ext_offset + len(external)
        external += raw
    strip_offset = ext_offset + len(external)

    # The strip offset is only known now, so fill it in.
    all_entries = [
        (tag, type_, [strip_offset] if tag == 273 else values) for tag, type_, values in all_entries
    ]

    out = bytearray()
    out += b"II" + struct.pack("<H", magic)
    if big:
        out += struct.pack("<HH", 8, 0) + struct.pack("<Q", ifd_offset)
    else:
        out += struct.pack("<I", ifd_offset)

    body = bytearray()
    body += struct.pack("<Q" if big else "<H", len(all_entries))
    for tag, type_, values in all_entries:
        raw = _pack(type_, values)
        count = len(raw) if type_ == T_ASCII else len(values)
        if big:
            body += struct.pack("<HHQ", tag, type_, count)
        else:
            body += struct.pack("<HHI", tag, type_, count)
        if len(raw) <= inline:
            body += raw + b"\x00" * (inline - len(raw))
        else:
            body += struct.pack("<Q" if big else "<I", ext_offsets[tag])
    body += struct.pack("<Q" if big else "<I", 0)  # no next IFD

    out += body
    assert len(out) == ext_offset, (len(out), ext_offset)
    out += external
    out += data
    return bytes(out)


def encode_predictor(data: bytes, width: int) -> bytes:
    """The writer's side of libtiff's horizontal differencing.

    The difference is taken on the samples' *bit patterns* as unsigned integers,
    which is what libtiff does — differencing the float values would be wrong.
    """
    out = bytearray()
    row_bytes = width * 4
    for r in range(len(data) // row_bytes):
        row = data[r * row_bytes : (r + 1) * row_bytes]
        words = array("I")
        words.frombytes(row)
        diffs = [words[0]] + [(words[i] - words[i - 1]) & 0xFFFFFFFF for i in range(1, len(words))]
        out += array("I", diffs).tobytes()
    return bytes(out)


def lzw_encode(data: bytes) -> bytes:
    """TIFF's LZW, the writer's side (the reader's side is in core/tiff.py).

    Codes are packed most-significant-bit first and the code width grows one
    code early ("early change"), exactly as the decoder expects.
    """
    out = bytearray()
    state = {"buf": 0, "bits": 0}

    def emit(code, width):
        state["buf"] = (state["buf"] << width) | code
        state["bits"] += width
        while state["bits"] >= 8:
            state["bits"] -= 8
            out.append((state["buf"] >> state["bits"]) & 0xFF)

    table = {bytes([i]): i for i in range(256)}
    next_code = 258
    width = 9
    emit(256, width)  # clear
    prefix = b""
    for byte in data:
        chunk = bytes([byte])
        if prefix + chunk in table:
            prefix += chunk
            continue
        emit(table[prefix], width)
        table[prefix + chunk] = next_code
        next_code += 1
        # The encoder's table is one entry ahead of the decoder's (the decoder
        # can only create an entry once it reads the next code), so the width
        # changes when the next code to assign reaches 2^width.
        if next_code == (1 << width) and width < 12:
            width += 1
        prefix = chunk
    if prefix:
        emit(table[prefix], width)
    emit(257, width)  # end of information
    if state["bits"]:
        out.append((state["buf"] << (8 - state["bits"])) & 0xFF)
    return bytes(out)


def write_temp(data: bytes) -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=".tif", delete=False)
    tmp.write(data)
    tmp.close()
    return Path(tmp.name)


class LzwTest(unittest.TestCase):
    def test_round_trip(self):
        for payload in (b"", b"a", b"abababab", bytes(range(256)), b"the quick brown fox " * 40):
            self.assertEqual(lzw_decode(lzw_encode(payload)), payload)

    def test_round_trip_of_a_long_run(self):
        # Long runs make the code table grow past 9, 10 and 11 bits — the width
        # changes are where a wrong "early change" would show up.
        payload = bytes(5000)
        self.assertEqual(lzw_decode(lzw_encode(payload)), payload)

    def test_round_trip_of_a_noisy_payload(self):
        payload = bytes((i * 37 + (i // 13)) % 251 for i in range(9000))
        self.assertEqual(lzw_decode(lzw_encode(payload)), payload)


class GeoTransformTest(unittest.TestCase):
    def test_pixel_centres_and_the_inverse(self):
        t = GeoTransform(lon0=73.0, lat0=54.0, lon_step=0.05, lat_step=-0.05)
        self.assertAlmostEqual(t.lonlat(0, 0)[0], 73.025)
        self.assertAlmostEqual(t.lonlat(0, 0)[1], 53.975)
        col, row = t.pixel(73.025, 53.975)
        self.assertAlmostEqual(col, 0.0)
        self.assertAlmostEqual(row, 0.0)

    def test_rows_run_south(self):
        t = GeoTransform(lon0=0.0, lat0=10.0, lon_step=1.0, lat_step=-1.0)
        self.assertGreater(t.lonlat(0, 0)[1], t.lonlat(0, 1)[1])


class ReadGeoTiffTest(unittest.TestCase):
    def test_reads_a_plain_geotiff(self):
        samples = [1.5, 2.5, 3.5, 4.5, -99999.0, 6.5]
        path = write_temp(build_tiff(3, 2, samples, nodata="-99999"))
        raster = read_geotiff(path)
        self.assertEqual(raster.width, 3)
        self.assertEqual(raster.height, 2)
        self.assertEqual(list(raster.values), samples)
        self.assertEqual(raster.nodata, -99999.0)
        self.assertAlmostEqual(raster.transform.lon0, 100.0)
        self.assertAlmostEqual(raster.transform.lat0, 50.0)
        self.assertAlmostEqual(raster.transform.lat_step, -0.01)
        self.assertAlmostEqual(raster.col_lon(0), 100.005)
        self.assertAlmostEqual(raster.row_lat(0), 49.995)

    def test_undoes_the_horizontal_predictor(self):
        samples = [1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5]
        path = write_temp(build_tiff(4, 2, samples, predictor=2))
        raster = read_geotiff(path)
        self.assertEqual(list(raster.values), samples)

    def test_reads_an_lzw_strip(self):
        samples = [float(i) * 0.25 for i in range(64)]
        path = write_temp(build_tiff(8, 8, samples, compression=5))
        raster = read_geotiff(path)
        self.assertEqual(list(raster.values), samples)

    def test_reads_a_big_tiff(self):
        samples = [float(i) for i in range(16)]
        path = write_temp(build_tiff(4, 4, samples, magic=43))
        raster = read_geotiff(path)
        self.assertEqual(list(raster.values), samples)

    def test_refuses_a_file_that_is_not_a_tiff(self):
        path = write_temp(b"this is not a tiff at all")
        with self.assertRaises(TiffError):
            read_geotiff(path)

    def test_refuses_a_file_that_is_too_short(self):
        path = write_temp(b"II")
        with self.assertRaises(TiffError):
            read_geotiff(path)

    def test_refuses_several_bands(self):
        path = write_temp(build_tiff(2, 2, [1.0, 2.0, 3.0, 4.0], samples_per_pixel=2))
        with self.assertRaises(TiffError):
            read_geotiff(path)

    def test_refuses_a_compression_it_does_not_know(self):
        path = write_temp(build_tiff(2, 2, [1.0, 2.0, 3.0, 4.0], compression_tag=7))
        with self.assertRaises(TiffError):
            read_geotiff(path)

    def test_refuses_a_predictor_it_does_not_know(self):
        path = write_temp(build_tiff(2, 2, [1.0, 2.0, 3.0, 4.0], predictor=3))
        with self.assertRaises(TiffError):
            read_geotiff(path)


class TheRealWorldPopFileTest(unittest.TestCase):
    """The published raster itself: a few golden values, if it is cached."""

    PATH = Path("data/raw/worldpop/chn_ppp_2022_1km_UNadj_constrained.tif")

    @classmethod
    def setUpClass(cls):
        if not cls.PATH.exists():
            raise unittest.SkipTest("本地没有缓存 WorldPop 的 tif，跳过")
        cls.raster = read_geotiff(cls.PATH)

    def test_the_raster_is_the_one_we_think_it_is(self):
        self.assertEqual((self.raster.width, self.raster.height), (7345, 4503))
        self.assertEqual(self.raster.nodata, -99999.0)
        self.assertAlmostEqual(self.raster.transform.lon_step, 0.0083333333)
        self.assertAlmostEqual(self.raster.transform.lat_step, -0.0083333333)

    def test_the_grid_sits_over_china(self):
        self.assertAlmostEqual(self.raster.transform.lon0, 73.558740593, places=6)
        self.assertAlmostEqual(self.raster.transform.lat0, 53.561249986, places=6)

    def test_shanghai_downtown(self):
        # 121.4546°E, 31.2571°N — the densest pixel of the whole raster.
        col, row = 5747, 2676
        self.assertAlmostEqual(self.raster.col_lon(col), 121.4545737, places=5)
        self.assertAlmostEqual(self.raster.row_lat(row), 31.2570834, places=5)
        self.assertAlmostEqual(self.raster.at(row, col), 45289.6796875, places=4)

    def test_the_sea_is_nodata(self):
        self.assertEqual(self.raster.at(0, 0), -99999.0)


if __name__ == "__main__":
    unittest.main()

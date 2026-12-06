"""Shapefile 读取器：pipeline/core/shapefile.py。

这个读取器读的是 Natural Earth 官方 CDN 上的 .shp 与 .dbf，所以测试分两层：

* **格式层** —— 造一份最小的 .shp 与 .dbf（自己按规范拼字节），测读出来
  是不是原样：几何的每一段点列、属性的字段类型（数字转 float、字符串去空格、
  被删除的记录跳过）。
* **真实层** —— 如果本机缓存了 Natural Earth 的 1:10m 道路 zip（data/raw 下），
  就读真文件，测它的要素数与坐标范围（经纬度）。

没有真文件时，真实层整组跳过——测试不许因为没网而红。
"""

import struct
import unittest
import zipfile

from pipeline.core.paths import RAW
from pipeline.core.shapefile import ShapefileError, read_dbf, read_features, read_shp

RAW_DIR = RAW / "natural_earth_roads" / "10m"


def _polyline_record(parts: list[list[tuple[float, float]]]) -> bytes:
    """一条 PolyLine 记录的内容（不含记录头）。"""
    num_parts = len(parts)
    num_points = sum(len(p) for p in parts)
    xs = [pt[0] for part in parts for pt in part]
    ys = [pt[1] for part in parts for pt in part]
    body = struct.pack("<i", 3)
    body += struct.pack("<4d", min(xs), min(ys), max(xs), max(ys))
    body += struct.pack("<ii", num_parts, num_points)
    start = 0
    for part in parts:
        body += struct.pack("<i", start)
        start += len(part)
    for x, y in zip(xs, ys):
        body += struct.pack("<2d", x, y)
    return body


def _shp(parts_list: list[list[list[tuple[float, float]]]]) -> bytes:
    body = b""
    for i, parts in enumerate(parts_list):
        content = _polyline_record(parts)
        body += struct.pack(">ii", i + 1, len(content) // 2) + content
    head = bytearray(100)
    struct.pack_into(">i", head, 0, 9994)
    struct.pack_into(">i", head, 24, (100 + len(body)) // 2)
    struct.pack_into("<i", head, 28, 1000)
    struct.pack_into("<i", head, 32, 3)
    struct.pack_into("<4d", head, 36, 0.0, 0.0, 1.0, 1.0)
    return bytes(head) + body


def _dbf(fields: list[tuple[str, str, int]], rows: list[list]) -> bytes:
    header_len = 32 + 32 * len(fields) + 1
    record_len = 1 + sum(f[2] for f in fields)
    head = bytearray(header_len)
    head[0] = 0x03
    struct.pack_into("<I", head, 4, len(rows))
    struct.pack_into("<H", head, 8, header_len)
    struct.pack_into("<H", head, 10, record_len)
    at = 32
    for name, kind, length in fields:
        desc = bytearray(32)
        desc[: len(name)] = name.encode("latin-1")
        desc[11] = ord(kind)
        desc[16] = length
        head[at : at + 32] = desc
        at += 32
    head[-1] = 0x0D
    body = b""
    for row in rows:
        rec = bytearray(record_len)
        pos = 1
        for (name, kind, length), value in zip(fields, row):
            text = "" if value is None else str(value)
            rec[pos : pos + length] = text.encode("latin-1")[:length].ljust(length)
            pos += length
        body += bytes(rec)
    return bytes(head) + body


class TestReadShp(unittest.TestCase):
    def test_a_polyline_comes_back_with_its_parts(self):
        data = _shp([[[(1.0, 2.0), (3.0, 4.0)], [(5.0, 6.0)]]])
        shapes = read_shp(data)
        self.assertEqual(len(shapes), 1)
        self.assertEqual(shapes[0]["type"], "MultiLineString")
        self.assertEqual(shapes[0]["coordinates"], [[(1.0, 2.0), (3.0, 4.0)], [(5.0, 6.0)]])

    def test_several_records_are_separate_features(self):
        data = _shp([[[(1.0, 2.0), (3.0, 4.0)]], [[(5.0, 6.0), (7.0, 8.0)]]])
        shapes = read_shp(data)
        self.assertEqual(len(shapes), 2)
        self.assertEqual(shapes[1]["coordinates"], [[(5.0, 6.0), (7.0, 8.0)]])

    def test_bytes_that_are_not_a_shapefile_are_refused(self):
        with self.assertRaises(ShapefileError):
            read_shp(b"not a shapefile at all" + b"\x00" * 100)

    def test_a_truncated_file_is_refused(self):
        with self.assertRaises(ShapefileError):
            read_shp(b"\x00" * 10)


class TestReadDbf(unittest.TestCase):
    def test_a_number_becomes_a_float_and_a_string_stays_a_string(self):
        data = _dbf([("scalerank", "N", 10), ("type", "C", 20)], [["7", "Major Highway"]])
        rows = read_dbf(data)
        self.assertEqual(rows, [{"scalerank": 7.0, "type": "Major Highway"}])

    def test_an_empty_number_is_missing_and_not_zero(self):
        data = _dbf([("scalerank", "N", 10)], [["   "]])
        self.assertIsNone(read_dbf(data)[0]["scalerank"])

    def test_a_deleted_record_is_skipped(self):
        data = bytearray(_dbf([("name", "C", 5)], [["ab"], ["cd"]]))
        first_len = 32 + 32 + 1  # 文件头 + 一个字段描述 + 结束符 = 第一条记录的位置
        data[first_len] = ord("*")
        rows = read_dbf(bytes(data))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "cd")  # 第一条被标记删除，只剩第二条


class TestReadFeatures(unittest.TestCase):
    def test_geometry_and_attributes_are_paired_in_order(self):
        shp = _shp([[[(1.0, 2.0), (3.0, 4.0)]], [[(5.0, 6.0), (7.0, 8.0)]]])
        dbf = _dbf([("name", "C", 8)], [["first"], ["second"]])
        features = read_features(shp, dbf)
        self.assertEqual([f["properties"]["name"] for f in features], ["first", "second"])
        self.assertEqual(features[1]["geometry"]["coordinates"], [[(5.0, 6.0), (7.0, 8.0)]])


class TestRealNaturalEarthFile(unittest.TestCase):
    """真文件：Natural Earth 1:10m 道路（下载过才测）。"""

    ZIP = RAW_DIR / "ne_10m_roads.zip"

    def setUp(self):
        if not self.ZIP.exists():
            self.skipTest("ne_10m_roads.zip is not cached — run: python3 -m pipeline fetch natural_earth_roads")

    def test_the_real_file_reads_and_its_coordinates_are_longitudes(self):
        with zipfile.ZipFile(self.ZIP) as zf:
            features = read_features(zf.read("ne_10m_roads.shp"), zf.read("ne_10m_roads.dbf"))
        self.assertGreater(len(features), 1000)
        sample = features[0]
        self.assertEqual(sample["geometry"]["type"], "MultiLineString")
        lon, lat = sample["geometry"]["coordinates"][0][0]
        self.assertTrue(-180 <= lon <= 180, lon)
        self.assertTrue(-90 <= lat <= 90, lat)

    def test_the_real_file_has_the_attributes_the_builder_reads(self):
        with zipfile.ZipFile(self.ZIP) as zf:
            features = read_features(zf.read("ne_10m_roads.shp"), zf.read("ne_10m_roads.dbf"))
        props = features[0]["properties"]
        for key in ("type", "expressway", "scalerank", "continent"):
            self.assertIn(key, props)


if __name__ == "__main__":
    unittest.main()

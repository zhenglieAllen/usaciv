"""Shapefile（.shp + .dbf）读取器 —— 纯标准库。

为什么自己写
------------
这个项目一个第三方库都不装（`pyproject.toml` 里 `dependencies = []`），而
Natural Earth 官方 CDN（naciscdn.org）只提供 **shapefile**（zip 里装着
.shp / .dbf / .shx / .prj）。所以这里实现读这两种格式所需的最小部分：

* **.shp** —— 几何。100 字节文件头，之后每条记录一个 8 字节头（记录号、内容
  长度）+ 内容。内容的第一个 int32 是形状类型：1 = Point，3 = PolyLine，
  5 = Polygon。PolyLine 与 Polygon 的内容布局相同：外接框（4 个 double）、
  段数、点数、每段的起始点下标、然后是点。
* **.dbf** —— 属性。32 字节文件头，之后 32 字节一个字段描述（名字 11 字节、
  类型 1 字节、长度 1 字节、小数位 1 字节），再之后是定长记录。字段类型
  `C` 是字符串，`N`/`F` 是数字（转 float），`L` 是逻辑值，`D` 是日期。

坐标
----
Natural Earth 10m 的要素层（道路、铁路）的 .prj 是 `GEOGCS["GCS_WGS_1984"]`，
**坐标本身就是经纬度**（度），不需要反算投影。这里不做任何猜测：读到什么
坐标就返回什么坐标，由调用方按 .prj 决定怎么用。
"""

from __future__ import annotations

import struct
from typing import Any

# .shp 里的形状类型
_SHAPE_POINT = 1
_SHAPE_POLYLINE = 3
_SHAPE_POLYGON = 5
_SHAPE_MULTIPOINT = 8
_SHAPE_POLYLINE_Z = 13
_SHAPE_POLYGON_Z = 15
_SHAPE_MULTIPOINT_Z = 18
_SHAPE_POLYLINE_M = 23
_SHAPE_POLYGON_M = 25
_SHAPE_MULTIPOINT_M = 28

_HEADER = 100
_RECORD_HEADER = 8


class ShapefileError(ValueError):
    """The bytes are not a shapefile (or not a dbf) we can read."""


# --- .dbf --------------------------------------------------------------------


def _decode_field(raw: bytes, kind: str) -> Any:
    text = raw.decode("latin-1").strip()
    if kind in ("N", "F", "B", "I", "Y"):
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None
    if kind == "L":
        return text.upper() in ("T", "Y")
    return text


def read_dbf(data: bytes) -> list[dict]:
    """DBF → 属性行列表（一行一个 dict）。被删除的记录（行首 '*'）跳过。"""
    if len(data) < 32:
        raise ShapefileError("dbf file is too short")
    n_records = struct.unpack("<I", data[4:8])[0]
    header_len, record_len = struct.unpack("<HH", data[8:12])

    fields: list[tuple[str, str, int]] = []
    off = 32
    while off + 32 <= len(data) and data[off] != 0x0D:
        desc = data[off : off + 32]
        name = desc[:11].split(b"\x00")[0].decode("latin-1").strip()
        kind = chr(desc[11])
        length = desc[16]
        fields.append((name, kind, length))
        off += 32

    rows: list[dict] = []
    pos = header_len
    for _ in range(n_records):
        if pos + record_len > len(data):
            break
        record = data[pos : pos + record_len]
        pos += record_len
        if record[:1] == b"*":
            continue  # deleted
        values: dict[str, Any] = {}
        at = 1
        for name, kind, length in fields:
            values[name] = _decode_field(record[at : at + length], kind)
            at += length
        rows.append(values)
    return rows


# --- .shp --------------------------------------------------------------------


def _read_parts(payload: bytes, at: int) -> list[list[tuple[float, float]]]:
    """PolyLine/Polygon 的内容 → 每一段的点列。

    `at` 指向 numParts：内容布局是 形状类型(4) + 外接框(32) + numParts(4) +
    numPoints(4) + 各段起点 + 点。
    """
    num_parts, num_points = struct.unpack("<ii", payload[at : at + 8])
    at += 8
    starts = list(struct.unpack(f"<{num_parts}i", payload[at : at + 4 * num_parts]))
    at += 4 * num_parts
    flat = struct.unpack(f"<{2 * num_points}d", payload[at : at + 16 * num_points])
    points = [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)]
    parts: list[list[tuple[float, float]]] = []
    for k, start in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(points)
        parts.append(points[start:end])
    return parts


def read_shp(data: bytes) -> list[dict]:
    """SHP → 几何列表，每项 {"type": …, "coordinates": …}。"""
    if len(data) < _HEADER:
        raise ShapefileError("shp file is too short")
    code = struct.unpack(">i", data[0:4])[0]
    if code != 9994:
        raise ShapefileError(f"not a shapefile (file code {code})")

    out: list[dict] = []
    off = _HEADER
    total = len(data)
    while off + _RECORD_HEADER <= total:
        _, content_len = struct.unpack(">ii", data[off : off + _RECORD_HEADER])
        off += _RECORD_HEADER
        end = off + content_len * 2
        if end > total:
            break
        payload = data[off:end]
        off = end
        if not payload:
            continue
        shape_type = struct.unpack("<i", payload[:4])[0]
        if shape_type == _SHAPE_POINT:
            x, y = struct.unpack("<dd", payload[4:20])
            out.append({"type": "Point", "coordinates": (x, y)})
        elif shape_type in (_SHAPE_POLYLINE, _SHAPE_POLYLINE_Z, _SHAPE_POLYLINE_M):
            out.append({"type": "MultiLineString", "coordinates": _read_parts(payload, 36)})
        elif shape_type in (_SHAPE_POLYGON, _SHAPE_POLYGON_Z, _SHAPE_POLYGON_M):
            out.append({"type": "MultiPolygon", "coordinates": _read_parts(payload, 36)})
        elif shape_type in (_SHAPE_MULTIPOINT, _SHAPE_MULTIPOINT_Z, _SHAPE_MULTIPOINT_M):
            num_points = struct.unpack("<i", payload[36:40])[0]
            flat = struct.unpack(f"<{2 * num_points}d", payload[40 : 40 + 16 * num_points])
            out.append(
                {
                    "type": "MultiPoint",
                    "coordinates": [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)],
                }
            )
        else:
            continue  # 空形状等：跳过
    return out


def read_features(shp_data: bytes, dbf_data: bytes) -> list[dict]:
    """几何与属性配对：每项 {"geometry": …, "properties": {…}}。

    属性比几何多（或少）都不报错：多出来的属性忽略，少了的那条几何没有属性。
    """
    shapes = read_shp(shp_data)
    rows = read_dbf(dbf_data)
    features: list[dict] = []
    for i, geometry in enumerate(shapes):
        properties = rows[i] if i < len(rows) else {}
        features.append({"geometry": geometry, "properties": properties})
    return features

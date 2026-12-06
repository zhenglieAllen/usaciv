"""infrastructure.json — 地图上的道路与铁路（示意线位）。

线要素不是统计数字，是**画在地图上的线**。Natural Earth 1:10m 的道路与铁路
线来自若干年前的一次 OSM 抽取，线位是历史的、网络也比现实稀疏得多；这里
只把它当**地图艺术**（地图上哪些格子之间有路、有铁路），不当成任何统计口径
的证据——统计口径的交通数字走交通运输部与国家铁路局那条线（见
`docs/DATA_SOURCE_PLAN.md`）。

从线到格子
----------
* 折线先投影到地图公里，再**每 4 公里取一个样点**；每个样点落到它所在的
  六边形格子里。
* 只擦到格子**角**的样点丢掉（离顶点太近）：否则一条沿着格子边界走的路会
  在两排格子之间来回跳，画出锯齿。
* 样点落在网格外或他国国土上时，这条线在此**断开**——不跨过缺口连线。
* 两个相邻样点落在同一格子里就没有连线；落在**相邻**格子里才连一条。
  偶尔会差两格（样点正好落在角上被丢掉），这时用**六边形直线**把缺口补上。
* 每一对格子只出现一次，**取最好的等级**：一段高速不会同时又算成一段国道。

等级
----
* 道路：`0` = 高速公路（Natural Earth 标了 `expressway` 或 `level=Interstate`），
  `1` = 国道与主干道（其余）。
* 铁路：`0` = 干线铁路（Natural Earth 的 `scalerank ≤ 5`），`1` = 支线铁路。

边界
----
连线的一端必须是中国陆地（`owner >= 0`），两端都不能是他国陆地（`owner == -2`）；
跨水的连线保留（桥和港口本来就连着水的那一侧）。
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "natural_earth_roads"]
PRODUCES = ["infrastructure.json"]

#: 每隔多少公里取一个样点。
SAMPLE_KM = 4.0
#: 样点离所在格子的顶点近于这个比例（× 半径）时丢掉：这个格子只是被擦了个角。
CORNER_DROP = 0.22

ROAD_CLASSES = [
    {"id": "expressway", "name": "高速公路"},
    {"id": "other", "name": "国道与其他道路"},
]
RAIL_TIERS = [
    {"id": "main", "name": "干线铁路"},
    {"id": "secondary", "name": "支线铁路"},
]

RULES = {
    "roads": "Natural Earth 1:10m 道路；标了 expressway（高速）为 0 级，其余（国道与一般道路）为 1 级。"
    "在中国境内 Natural Earth 不给道路名称，也不给国别代码，所以图上只有线位。",
    "rail": "Natural Earth 1:10m 铁路；scalerank ≤ 6 为干线（0 级），≥ 7 为支线（1 级）。"
    "这一层数据来自若干年前的一次 OSM 抽取，分级粗糙，只作示意。",
    "sampling": "折线每 4 公里取一个样点，只擦到格角与落在网格外、他国国土上的样点丢弃。",
}

#: 六边形的六个顶点的方位角（度，点朝上，y 向下）。
_VERTEX_ANGLES = (30, 90, 150, 210, 270, 330)


# --- 六边形坐标 -------------------------------------------------------------


def _axial(grid: HexGrid, index: int) -> tuple[int, int]:
    """格子的偏移坐标 (col, row) → 轴向坐标 (q, r)。"""
    col, row = grid.col_row(index)
    return col - (row - (row & 1)) // 2, row


def _offset(grid: HexGrid, q: int, r: int) -> int:
    """轴向坐标 → 格子序号；不在网格里则是 -1。"""
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def _cube_round(x: float, y: float, z: float) -> tuple[int, int, int]:
    """立方坐标取整（用 floor(v+0.5)，与 JS 侧的 Math.round 一致）。"""
    rx, ry, rz = math.floor(x + 0.5), math.floor(y + 0.5), math.floor(z + 0.5)
    dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        rz = -rx - ry
    else:
        ry = -rx - rz
    return rx, ry, rz


def _hex_line(grid: HexGrid, a: int, b: int) -> list[int]:
    """从格子 a 到格子 b 的六边形直线（cube 插值），含两端。"""
    q1, r1 = _axial(grid, a)
    q2, r2 = _axial(grid, b)
    x1, y1, z1 = q1, r1, -q1 - r1
    x2, y2, z2 = q2, r2, -q2 - r2
    n = max(abs(x2 - x1), abs(y2 - y1), abs(z2 - z1))
    out: list[int] = []
    for i in range(n + 1):
        t = i / n if n else 0.0
        rx, ry, _ = _cube_round(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, z1 + (z2 - z1) * t)
        cell = _offset(grid, rx, ry)
        if cell >= 0:
            out.append(cell)
    return out


# --- 折线取样 ---------------------------------------------------------------


def _walk(points: list[tuple[float, float]], step: float):
    """沿折线每 `step` 公里取一个点（含起点）。"""
    if not points:
        return
    yield points[0]
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        if seg <= 0:
            continue
        d = step - (total % step)
        while d < seg:
            f = d / seg
            yield (x1 + (x2 - x1) * f, y1 + (y2 - y1) * f)
            d += step
        total += seg


def _vertex_distance(grid: HexGrid, cell: int, x: float, y: float) -> float:
    """点 (x, y) 到所在格子最近顶点的距离（地图公里）。"""
    col, row = grid.col_row(cell)
    cx, cy = grid.center(col, row)
    best = float("inf")
    for ang in _VERTEX_ANGLES:
        th = math.radians(ang)
        vx = cx + grid.radius * math.cos(th)
        vy = cy + grid.radius * math.sin(th)
        best = min(best, math.hypot(x - vx, y - vy))
    return best


# --- 分级 -------------------------------------------------------------------


def road_class(feature: dict) -> int:
    """道路等级：0 = 高速公路，1 = 国道与主干道。"""
    if feature.get("expressway") == 1:
        return 0
    if (feature.get("level") or "") == "Interstate":
        return 0
    return 1


def rail_tier(feature: dict) -> int:
    """铁路等级：0 = 干线（scalerank ≤ 6），1 = 支线。"""
    rank = feature.get("scalerank")
    try:
        rank = float(rank)
    except (TypeError, ValueError):
        rank = None
    if rank is None:
        return 0 if "Main" in (feature.get("category") or "") else 1
    return 0 if rank <= 6 else 1


# --- 连线 -------------------------------------------------------------------


def _link_pairs(grid: HexGrid, a: int, b: int) -> list[tuple[int, int]]:
    """两个格子之间要连的相邻格对；相邻就是一对，不是相邻就用六边形直线补。"""
    if a == b:
        return []
    if b in grid.neighbours(a):
        return [(a, b)]
    line = _hex_line(grid, a, b)
    return [(line[i], line[i + 1]) for i in range(len(line) - 1)]


def _collect(grid: HexGrid, owner: list[int], lines: list, classify) -> dict[tuple[int, int], int]:
    """把所有折线变成「格子对 → 等级」。等级取最好的（数字小的更好）。"""
    best: dict[tuple[int, int], int] = {}
    for feature in lines:
        cls = classify(feature)
        for poly in feature.get("lines") or []:
            pts = [(x, y) for x, y in poly]
            prev = None
            for (x, y) in _walk(pts, SAMPLE_KM):
                cell = grid.cell_at(x, y)
                if cell < 0 or owner[cell] == -2:
                    prev = None  # 出图或在他国：断开
                    continue
                if _vertex_distance(grid, cell, x, y) < CORNER_DROP * grid.radius:
                    prev = None  # 只擦到格角：丢掉
                    continue
                if prev is not None and prev != cell:
                    for u, v in _link_pairs(grid, prev, cell):
                        if owner[u] == -2 or owner[v] == -2:
                            continue
                        if owner[u] < 0 and owner[v] < 0:
                            continue  # 两端都在水面上：不画
                        key = (u, v) if u < v else (v, u)
                        if key not in best or cls < best[key]:
                            best[key] = cls
                prev = cell
    return best


def check(web_dir) -> list[tuple[str, str]]:
    """Check the file this builder produced.

    The rules: a link joins two **neighbouring** cells, it appears once, it is
    not on foreign ground, and it carries a class the legend knows.
    """
    import json
    from pathlib import Path

    from ..core.hexgrid import HexGrid

    out: list[tuple[str, str]] = []
    path = Path(web_dir) / "infrastructure.json"
    if not path.exists():
        return [("FAIL", "infrastructure.json is missing — run: python3 -m pipeline build infrastructure")]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [("FAIL", f"infrastructure.json is not valid JSON ({exc})")]

    if data.get("schema") != "chinaciv-infrastructure/1":
        out.append(("FAIL", f"schema must be chinaciv-infrastructure/1, got {data.get('schema')!r}"))
    if data.get("lang") != "zh":
        out.append(("FAIL", f"lang must be zh, got {data.get('lang')!r}"))

    world_path = Path(web_dir) / "world.json"
    if not world_path.exists():
        return out + [("FAIL", "world.json is missing — the link check needs the grid")]
    world = json.loads(world_path.read_text(encoding="utf-8"))
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    size = len(owner)

    road_classes = {c["id"] for c in data.get("road_classes") or []}
    rail_tiers = {t["id"] for t in data.get("rail_tiers") or []}

    for key, groups in (("roads", road_classes), ("rail", rail_tiers)):
        links = data.get(key) or []
        bad_shape, bad_order, bad_cell, not_neighbours, dupes, foreign = [], [], [], [], [], []
        seen: set[tuple[int, int]] = set()
        for link in links:
            if not (isinstance(link, list) and len(link) == 3):
                bad_shape.append(repr(link)[:40])
                continue
            a, b, cls = link
            if not (isinstance(a, int) and isinstance(b, int) and isinstance(cls, int)):
                bad_shape.append(repr(link)[:40])
                continue
            if a >= b:
                bad_order.append(f"{a},{b}")
            if not (0 <= a < size and 0 <= b < size):
                bad_cell.append(f"{a},{b}")
                continue
            if (a, b) in seen:
                dupes.append(f"{a},{b}")
            seen.add((a, b))
            if b not in grid.neighbours(a):
                not_neighbours.append(f"{a},{b}")
            if owner[a] == -2 or owner[b] == -2:
                foreign.append(f"{a},{b}")
        for label, bad in (("not [a, b, class]", bad_shape), ("a is not below b", bad_order),
                           ("outside the grid", bad_cell), ("not neighbours", not_neighbours),
                           ("appears twice", dupes), ("on foreign ground", foreign)):
            if bad:
                out.append(("FAIL", f"{key}: {len(bad)} link(s) {label} — {bad[:3]}"))
        out.append(("NOTE", f"{len(links)} {key} links"))

    if data.get("sources") != ["natural_earth_roads"]:
        out.append(("WARN", f"sources should be ['natural_earth_roads'], got {data.get('sources')!r}"))
    return out


def build() -> None:
    world = load_interim("_world")
    src = load_interim("natural_earth_roads")

    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    proj = MapProjection(**world["projection"])

    def to_km(poly):
        return [proj(lon, lat) for lon, lat in poly]

    roads_src = []
    for f in src.get("roads") or []:
        g = dict(f)
        g["lines"] = [to_km(poly) for poly in f.get("lines") or []]
        roads_src.append(g)
    rail_src = []
    for f in src.get("rail") or []:
        g = dict(f)
        g["lines"] = [to_km(poly) for poly in f.get("lines") or []]
        rail_src.append(g)

    road_links = _collect(grid, owner, roads_src, road_class)
    rail_links = _collect(grid, owner, rail_src, rail_tier)

    roads = [[u, v, c] for (u, v), c in sorted(road_links.items())]
    rail = [[u, v, t] for (u, v), t in sorted(rail_links.items())]

    write_web(
        "infrastructure.json",
        {
            "schema": "chinaciv-infrastructure/1",
            "lang": "zh",
            "vintage": {
                "roads": src.get("vintage") or "Natural Earth 1:10m",
                "rail": src.get("vintage") or "Natural Earth 1:10m",
            },
            "sources": ["natural_earth_roads"],
            "rules": RULES,
            "road_classes": ROAD_CLASSES,
            "rail_tiers": RAIL_TIERS,
            "roads": roads,
            "rail": rail,
        },
    )
    cells = len({c for link in roads + rail for c in link[:2]})
    print(
        f"    {len(roads)} road links ({ROAD_CLASSES[0]['name']} "
        f"{sum(1 for r in roads if r[2] == 0)}), "
        f"{len(rail)} rail links ({RAIL_TIERS[0]['name']} "
        f"{sum(1 for r in rail if r[2] == 0)}), {cells} cells touched"
    )


if __name__ == "__main__":
    build()

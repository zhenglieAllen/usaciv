"""The map itself: hex grid, land/water, relief, province, prefecture and county ownership, rivers.

Saves interim "_world" (grid + projection + per-cell province/prefecture/county/water/relief/population)
so the other builders can drop their data onto the same hexes.

The ownership layer is the administrative boundary data, not the elevation: a hex
belongs to the province (and prefecture) that holds most of its seven sample
points.  China is drawn from the DataV administrative polygons, whose coastline
follows the real one, so the sea is whatever is outside every province — no
raster needed for the outline.

A note on the two levels:

* **province** — always known for every Chinese hex (Inner Mongolia's own
  polygon is unusable in the source, so its outline is the union of its
  prefectures, which tile it exactly).
* **prefecture** — known for every hex inside a prefecture polygon.  The four
  municipalities are one prefecture each (市辖区, e.g. 110100), so their hexes
  carry that code; the same holds for the 省直辖县级行政区划 (419000, 469000).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

from ..core import config
from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["china_admin", "natural_earth", "elevation", "worldpop", "worldcover", "china_admin_county"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = config.HEX_RADIUS_KM
MARGIN_KM = config.MARGIN_KM

# Cell owner codes (besides a province index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and the Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of elevation samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "陆地", "rule": "中心点加六个采样点中，至少四个落在省界或邻国界之内。"},
    {"id": OCEAN, "name": "远海", "color": "#1b4266", "rule": "深于 200 m 且不邻接陆地的海域。"},
    {"id": COAST, "name": "近海", "color": "#2d6d97", "rule": "邻接陆地的海域，或浅于 200 m。"},
    {"id": LAKE, "name": "湖泊", "color": "#3a80b0", "rule": "以湖泊为主的水域方格。"},
]
WATER_NOTE = (
    "省界与邻国界来自 DataV.GeoAtlas，湖泊来自 Natural Earth 1:50m。两者不同源，岸线不会完全重合："
    "落在界外但平均高程为正、且四邻以上为陆地的海域方格会被判回陆地（沿江狭长地带）。"
    "潮汐海湾（杭州湾、辽东湾等）若中心为海且平均高程不高于海平面，则保留为水域。"
    "海域方格的高程取水下样本的均值，即平均水深。"
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "平原", "rule": "方格内高程标准差小于 85 m。"},
    {"id": HILLS, "name": "丘陵", "rule": "高程标准差 ≥ 85 m。"},
    {"id": MOUNTAINS, "name": "山地", "rule": "高程标准差 ≥ 260 m，或平均高程 ≥ 2,300 m。"},
    {"id": PEAKS, "name": "高峰", "rule": "平均高程 ≥ 2,700 m（高山带）。"},
]
RELIEF_NOTE = (
    "来自 terrarium 地形高程瓦片（zoom 6，约 2.4 km/像素），重采样到 0.05° 网格（约 5.5 km 一格），"
    "每个 20 km 方格约 13 个采样点；只取高于 −100 m 的样本，湾与海底不计入。"
)
POP_NOTE = (
    "格级人口来自 WorldPop 2022 年 1 km 格点人口估算（constrained，已按联合国人口估计调整国别总量），"
    "聚合到 0.05° 网格（约 5.5 km 一格）后分到方格：方格的人口是落在它里面的网格节点之和。"
    "栅格里没有人烟的格点按 0 人计入（与 WorldPop 自身的国别总量口径一致），"
    "所以沙漠方格读 0；只有完全落在人口栅格之外、一个采样点也没有的方格才留空（未获取）。"
)

#: The ground-cover ids the browser knows (see web/js/terrain.js).  ESA's
#: WorldCover does not tell decididuous from evergreen forest, nor pasture
#: from grassland, so those three ids never appear — the table says so.
COVER_TABLE = [
    {"id": 0, "name": "未知", "rule": "没有土地覆盖数据的方格：按高程着色。"},
    {"id": 1, "name": "落叶林", "color": "#4f7a35", "rule": "本数据集不产生：WorldCover 不区分落叶与常绿。"},
    {"id": 2, "name": "常绿林", "color": "#2f5f3a", "rule": "本数据集不产生：WorldCover 不区分落叶与常绿。"},
    {"id": 3, "name": "乔木（森林）", "color": "#436d36", "rule": "方格内乔木覆盖占比最高（ESA 类别 10，红树林 95 并入）。"},
    {"id": 4, "name": "灌丛", "color": "#b8a26a", "rule": "方格内灌丛占比最高（ESA 类别 20）。"},
    {"id": 5, "name": "草地", "color": "#9fb35a", "rule": "方格内草地占比最高（ESA 类别 30）。"},
    {"id": 6, "name": "牧场", "color": "#a8b862", "rule": "本数据集不产生：WorldCover 不区分牧场与草地。"},
    {"id": 7, "name": "耕地", "color": "#c2b65c", "rule": "方格内耕地占比最高（ESA 类别 40）。"},
    {"id": 8, "name": "湿地", "color": "#4f7f68", "rule": "方格内湿地占比最高（ESA 类别 90）。"},
    {"id": 9, "name": "城镇建设用地", "color": "#8c8780", "rule": "方格内建成区占比最高（ESA 类别 50）。"},
    {"id": 10, "name": "裸地 · 荒漠", "color": "#b9ab94", "rule": "方格内裸地、稀疏植被占比最高（ESA 类别 60，苔藓地衣 100 并入）。"},
    {"id": 11, "name": "冰雪", "color": "#e8eef2", "rule": "方格内积雪与冰占比最高（ESA 类别 70）。"},
]
COVER_NOTE = (
    "地表覆盖来自 ESA WorldCover 2021 v200（ESA WorldCover consortium，基于 Copernicus Sentinel 影像，许可 CC BY 4.0）。"
    "原始数据是 10 m 分辨率的全球土地覆盖图；本项目读取每张 3°×3° 瓦片的 1/32 概览（约 300 m 一个像元），"
    "聚合到 0.1° 网格（约 10 km 一格，比方格细三倍），再落到方格："
    "方格的地表类型取它内部占比最高的类别，各类别的比例是方格内网格节点的面积占比（合计约 100%）。"
    "海水（ESA 类别 80）只作为比例单列，不作为地表类型。"
)


def classify_relief(mean: float, std: float) -> int:
    if mean >= 2700:
        return PEAKS
    if std >= 260 or mean >= 2300:
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def build() -> None:
    admin = load_interim("china_admin")
    ne = load_interim("natural_earth")
    elev_src = load_interim("elevation")

    regions = admin["regions"]
    provinces = sorted([r for r in regions if r["level"] == "province"], key=lambda r: r["code"])
    prefectures = sorted([r for r in regions if r["level"] == "prefecture"], key=lambda r: r["code"])
    prov_index = {r["code"]: i for i, r in enumerate(provinces)}
    pref_index = {r["code"]: i for i, r in enumerate(prefectures)}
    # The virtual prefecture of a province (市辖区 / 省直辖县级行政区划), if it has one.
    virtual_of = {r["parent"]: r["code"] for r in prefectures if r.get("virtual")}

    # Projection: fit China with a margin.
    probe = MapProjection(0, 0, 0)
    xs, ys = [], []
    for r in provinces:
        for ring in r["rings"]:
            for lon, lat in ring:
                x, y = probe.raw(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    prov_list = [p for p in provinces if p["rings"]]
    prov_idx = ShapeIndex([shape(p["rings"]) for p in prov_list], cell_km=120)
    prov_shape_to_index = {k: prov_index[p["code"]] for k, p in enumerate(prov_list)}
    real_prefs = [p for p in prefectures if p["rings"]]
    pref_idx = ShapeIndex([shape(p["rings"]) for p in real_prefs], cell_km=60)
    pref_shape_to_index = {k: pref_index[p["code"]] for k, p in enumerate(real_prefs)}
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    e_lon, e_lat, e_step, e_cols = elev_src["lon_min"], elev_src["lat_min"], elev_src["step"], elev_src["cols"]
    e_rows = elev_src["rows"]
    e_values = elev_src["values"]
    for r in range(e_rows):
        lat = e_lat + r * e_step
        row = r * e_cols
        for c in range(e_cols):
            alt = e_values[row + c]
            i = grid.cell_at(*proj(e_lon + c * e_step, lat))
            if i < 0:
                continue
            if alt < 0:
                below_sea[i] += 1
                below_sum[i] += alt
            for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
                st[0] += 1
                st[1] += alt
                st[2] += alt * alt
            if alt >= LAND_MIN_ALT_M:
                samples_land[i].append(alt)

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    def elev_at(lon: float, lat: float) -> float | None:
        """The elevation (m) of the nearest elevation-grid node, or None outside the window."""
        c = int(round((lon - e_lon) / e_step))
        r = int(round((lat - e_lat) / e_step))
        if c < 0 or c >= e_cols or r < 0 or r >= e_rows:
            return None
        return e_values[r * e_cols + c]

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is a lake, a province,
    # foreign land or open sea; the majority decides (the centre breaks ties).
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := prov_idx.locate(x, y)) >= 0:
                # Administrative polygons are cut along the coast, but they still carry a
                # little water with them; where the ground is below sea level it is sea.
                alt = elev_at(*proj.inverse(x, y))
                kinds.append(prov_shape_to_index[s] if alt is None or alt >= 0 else "sea")
            elif foreign_idx.locate(x, y) >= 0:
                # A neighbouring country's polygon may claim water — Natural Earth's Hong
                # Kong polygon, for instance, runs straight across Shenzhen Bay. Only
                # count it as foreign land where the ground is above sea level.
                alt = elev_at(*proj.inverse(x, y))
                kinds.append(FOREIGN if alt is None or alt >= 0 else "sea")
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays and estuaries are narrower than half a hex; keep them water when the centre is
        # sea and the hex is mostly at or below sea level.
        tidal = (
            kinds[0] == "sea" and m_all is not None
            and (m_all <= 0 or below_sea[i] / max(1, stats_all[i][0]) >= TIDAL_SEA_SHARE)
        )
        if len(land) * 2 > len(kinds) and not tidal:
            cn = [k for k in land if k >= 0]
            n_foreign = len(land) - len(cn)
            if len(cn) > n_foreign or (len(cn) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(cn, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: the boundary data and the elevation grid don't meet exactly, leaving water hexes on
    # land along the coast. A non-lake water hex whose mean elevation is above sea level becomes land
    # if at least 4 of its neighbours are land, or if it touches both Chinese and foreign land.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and below_sea[i] < TIDAL_SEA_SHARE * max(1, stats_all[i][0]) and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land")

    # --- prefectures for Chinese cells ------------------------------------------------------------
    prefecture = [-1] * grid.size
    pref_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        samples = []
        for dx, dy in offsets:
            k = pref_idx.locate(cx + dx, cy + dy)
            samples.append(pref_shape_to_index[k] if k >= 0 else -1)
        pref_samples[i] = samples
    # A hex's prefecture must belong to the hex's own province, so the samples are
    # filtered by province first and the centre wins whenever it is still a candidate.
    pref_parent = [p["parent"] for p in prefectures]
    borrowed = 0
    off_province = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        prov_code = provinces[owner[i]]["code"]
        smp = pref_samples[i]
        same = [k for k in smp if k >= 0 and pref_parent[k] == prov_code]
        if same:
            prefecture[i] = smp[0] if smp[0] in same else Counter(same).most_common(1)[0][0]
            continue
        # None of the seven points fell in this hex's own province: a coastal sliver, or a
        # municipality whose districts are county-level. Such a hex borrows the most common
        # prefecture of its same-province neighbours.
        nb = [
            k
            for j in grid.neighbours(i)
            if owner[j] == owner[i]
            for k in pref_samples[j]
            if k >= 0 and pref_parent[k] == prov_code
        ]
        if nb:
            prefecture[i] = Counter(nb).most_common(1)[0][0]
            borrowed += 1
            continue
        valid = [k for k in smp if k >= 0]
        if valid:
            off_province += 1
            prefecture[i] = Counter(valid).most_common(1)[0][0]
            continue
        # The province has no prefecture of its own: it takes the province's virtual one.
        vcode = virtual_of.get(prov_code)
        prefecture[i] = pref_index[vcode] if vcode else -1
    missing_pref = sum(1 for i in range(grid.size) if owner[i] >= 0 and prefecture[i] < 0)
    print(
        f"    {borrowed} hexes borrowed a neighbour's prefecture; {off_province} hexes took a prefecture "
        f"of another province; {missing_pref} Chinese hexes without a prefecture"
    )

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- gridded population per hex (WorldPop) ----------------------------------------------------
    # Every 0.05° node of the population grid holds a *total* (the population of the
    # 1 km cells around it), and a node belongs to the hex its centre falls in.  A hex
    # with no node at all has no population figure: that is "not obtained", not zero.
    # A hex whose nodes are all empty genuinely holds nobody, and reads 0.
    pop_src = load_interim("worldpop")
    p_lon, p_lat, p_step, p_cols = pop_src["lon_min"], pop_src["lat_min"], pop_src["step"], pop_src["cols"]
    p_rows, p_values = pop_src["rows"], pop_src["values"]
    pop_sum = [0] * grid.size
    pop_nodes = [0] * grid.size
    for r in range(p_rows):
        lat = p_lat + r * p_step
        row = r * p_cols
        for c in range(p_cols):
            i = grid.cell_at(*proj(p_lon + c * p_step, lat))
            if i < 0:
                continue
            pop_nodes[i] += 1
            pop_sum[i] += p_values[row + c]
    pop = [None] * grid.size
    for i in range(grid.size):
        if pop_nodes[i]:
            pop[i] = round(pop_sum[i] / 10000, 2)  # 人 → 万人
    cn_pop = sum(pop_sum[i] for i in range(grid.size) if owner[i] >= 0)
    print(
        f"    {sum(1 for v in pop if v is not None)} hexes carry a population figure; "
        f"{cn_pop:,} people inside the Chinese hexes"
    )

    # --- land cover per hex (ESA WorldCover) ---------------------------------------------------
    # The source counts how much of every 0.1° node is forest, cropland, water and so on.
    # A hex takes the type that covers most of it, and the shares become the mix that tints it.
    wc = load_interim("worldcover")
    w_grid = wc["grid"]
    w_lon, w_lat, w_step = w_grid["lon_min"], w_grid["lat_min"], w_grid["step"]
    w_cols, w_rows = w_grid["cols"], w_grid["rows"]
    w_counts, w_groups, w_ids = wc["counts"], wc["groups"], wc["cover_ids"]
    hex_counts = [[0] * len(w_groups) for _ in range(grid.size)]
    for r in range(w_rows):
        lat = w_lat + r * w_step
        row = r * w_cols
        for c in range(w_cols):
            i = grid.cell_at(*proj(w_lon + c * w_step, lat))
            if i < 0:
                continue
            cell = hex_counts[i]
            for gi, counts in enumerate(w_counts):
                cell[gi] += counts[row + c]
    cover = [0] * grid.size
    pct = {name: [0] * grid.size for name in w_groups}
    for i in range(grid.size):
        cell = hex_counts[i]
        total = sum(cell)
        if not total:
            continue  # no land-cover sample in this hex: unknown, not "no cover"
        best, best_value = -1, 0
        for gi in range(len(w_groups)):
            if w_ids[gi] == 0:
                continue  # water is a share, not a ground cover
            if cell[gi] > best_value:
                best, best_value = gi, cell[gi]
        if best >= 0:
            cover[i] = w_ids[best]
        # The shares are whole percentages that add up to exactly 100: the
        # largest-remainder method hands the leftover points to the groups
        # that lost the most in the rounding.
        raw = [100.0 * c / total for c in cell]
        whole = [int(x) for x in raw]
        leftover = 100 - sum(whole)
        for gi in sorted(range(len(cell)), key=lambda g: raw[g] - whole[g], reverse=True)[:leftover]:
            whole[gi] += 1
        for gi, name in enumerate(w_groups):
            pct[name][i] = whole[gi]
    cn_cover = sum(1 for i in range(grid.size) if owner[i] >= 0 and cover[i])
    print(
        f"    {cn_cover} of {sum(1 for o in owner if o >= 0)} Chinese hexes carry a land cover; "
        f"{len(w_groups)} groups counted"
    )

    # --- counties (县级行政区) ------------------------------------------------------------------
    # The third level, one below the prefecture: a hex belongs to the county that holds
    # most of its seven sample points — but only among the counties of the hex's *own*
    # prefecture, the same rule the prefecture attribution uses one level up.
    county_src = load_interim("china_admin_county")
    counties = sorted(
        [r for r in county_src["regions"] if r["level"] == "county"], key=lambda r: r["code"]
    )
    county_parent = [r["parent"] for r in counties]
    county_shapes = [
        Shape([[proj(lon, lat) for lon, lat in ring] for ring in c["rings"]]) for c in counties
    ]
    county_buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    COUNTY_CELL_KM = 30.0
    for k, s in enumerate(county_shapes):
        x0, y0, x1, y1 = s.bbox
        for gx in range(int(x0 // COUNTY_CELL_KM), int(x1 // COUNTY_CELL_KM) + 1):
            for gy in range(int(y0 // COUNTY_CELL_KM), int(y1 // COUNTY_CELL_KM) + 1):
                county_buckets[(gx, gy)].append(k)

    def county_at(x: float, y: float, pref_code: str | None) -> int:
        """The county of `pref_code` that contains the point, or -1."""
        for k in county_buckets.get((int(x // COUNTY_CELL_KM), int(y // COUNTY_CELL_KM)), ()):
            if pref_code and county_parent[k] != pref_code:
                continue
            if county_shapes[k].contains(x, y):
                return k
        return -1

    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        pref_code = prefectures[prefecture[i]]["code"] if prefecture[i] >= 0 else None
        county_samples[i] = [
            county_at(cx + dx, cy + dy, pref_code) for dx, dy in offsets
        ]
    borrowed_county = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        smp = county_samples[i]
        valid = [k for k in smp if k >= 0]
        if valid:
            county[i] = smp[0] if smp[0] >= 0 else Counter(valid).most_common(1)[0][0]
            continue
        # None of the seven points fell in a county of this hex's own prefecture: a
        # coastal sliver, or a hex that straddles a county line. It borrows the most
        # common county of its same-prefecture neighbours.
        nb = [
            k
            for j in grid.neighbours(i)
            if prefecture[j] == prefecture[i]
            for k in county_samples[j]
            if k >= 0
        ]
        if nb:
            county[i] = Counter(nb).most_common(1)[0][0]
            borrowed_county += 1
    county_cells = [0] * len(counties)
    county_pop = [0.0] * len(counties)
    for i in range(grid.size):
        k = county[i]
        if k < 0:
            continue
        county_cells[k] += 1
        if pop[i] is not None:
            county_pop[k] += pop[i]
    county_prov = []
    for c in counties:
        pi = pref_index.get(c["parent"])
        county_prov.append(prefectures[pi]["parent"] if pi is not None else c["parent"][:2] + "0000")
    no_county = sum(1 for i in range(grid.size) if owner[i] >= 0 and county[i] < 0)
    print(
        f"    {len(counties)} counties; {borrowed_county} hexes borrowed a neighbour's county; "
        f"{no_county} Chinese hexes without a county"
    )

    # --- rivers ----------------------------------------------------------------------------------
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > 8:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 4.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})

    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": COVER_TABLE,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "population": POP_NOTE, "cover": COVER_NOTE},
    }
    provinces_out = [
        {"code": p["code"], "fips": p["code"], "abbr": p.get("abbr"), "name": p["name"],
         "short": p.get("short"), "en": p.get("en"),
         "center": p.get("center"), "centroid": p.get("centroid"), "rings_source": p.get("rings_source")}
        for p in provinces
    ]
    prefectures_out = [
        {"code": p["code"], "name": p["name"], "province": p["parent"], "virtual": bool(p.get("virtual"))}
        for p in prefectures
    ]
    counties_out = [
        {"code": c["code"], "name": c["name"], "parent": c["parent"], "province": county_prov[k],
         "cells": county_cells[k], "pop": round(county_pop[k], 2) if county_cells[k] else None}
        for k, c in enumerate(counties)
    ]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "projection": proj.to_dict(),
            "owner": owner,
            "prefecture": prefecture,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "provinces": provinces_out,
            # The browser's data model still calls the top-level divisions "states";
            # for ChinaCiv that array holds the 31 mainland provinces. Both keys
            # carry the same records so either name can be used.
            "states": provinces_out,
            "prefectures": prefectures_out,
            "counties": counties_out,
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "prefecture": prefecture,
            "pref_samples": pref_samples,
            "county": county,
            "provinces": [p["code"] for p in provinces],
            "prefectures": [p["code"] for p in prefectures],
            "counties": [c["code"] for c in counties],
            "water": water,
            "relief": relief,
            "elev": elev,
            "pop": pop,
        },
    )

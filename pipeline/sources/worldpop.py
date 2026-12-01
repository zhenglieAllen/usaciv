"""WorldPop gridded population for China — the grid behind the hex population.

What it is
----------
WorldPop publishes an estimated number of people per grid cell, modelled from
census counts, remote sensing and random forests.  For China the 2022 release
comes as a single GeoTIFF at 1 km resolution:

    https://data.worldpop.org/GIS/Population/Global_2021_2022_1km_UNadj/
        constrained/2022/CHN/chn_ppp_2022_1km_UNadj_constrained.tif

"Constrained" means the country total was adjusted to the UN population
estimate and the model was kept inside the built-up extent, so the raster adds
up to roughly the population of China rather than to the sum of its parts.
The file is CC BY 4.0, so the map can ship the numbers with the attribution.

Why not the 100 m release
-------------------------
The 100 m file for China is 5 GB and holds 3·10^9 pixels; reading it with the
standard library alone would take hours.  At 1 km the raster is 19 MB and
7 345 × 4 503 pixels, and one 1 km cell is already far finer than a 20 km hex
(the hex grid of this map).  The 100 m version would add detail no cell on the
map can show.

What comes out
--------------
The population of every 0.05° node of the same regular grid the elevation
source uses (about 5.5 km a node, so roughly six nodes across a hex).  The
value at a node is the *total* population of the 1 km cells around it, not a
sample of one: a node with no one in it is 0, which is what the model says.

The raster marks the cells it has no population for as nodata (-99999) — the
sea, but also the Taklamakan and the Gobi.  Those cells count as 0 people,
which is the same reading WorldPop itself uses when it sums a country.  The
map only shows hexes on Chinese land, so the sea never enters a number.
"""

from __future__ import annotations

import math
from itertools import accumulate

from ..core import config
from ..core.source import Source, SourceInfo
from ..core.tiff import read_geotiff

FILE = "chn_ppp_2022_1km_UNadj_constrained.tif"
URL = (
    "https://data.worldpop.org/GIS/Population/Global_2021_2022_1km_UNadj/"
    "constrained/2022/CHN/chn_ppp_2022_1km_UNadj_constrained.tif"
)

#: The regular grid the population is aggregated onto — the same nodes the
#: elevation source uses, so the two interim grids line up.
GRID_STEP = 0.05


def grid_shape(window: dict) -> tuple[int, int]:
    """(cols, rows) of the aggregation grid over the map window."""
    cols = int(round((window["lon_max"] - window["lon_min"]) / GRID_STEP)) + 1
    rows = int(round((window["lat_max"] - window["lat_min"]) / GRID_STEP)) + 1
    return cols, rows


def node_of(value: float, origin: float, step: float) -> int:
    """The index of the grid node a coordinate belongs to (nearest node).

    Node 0 sits on `origin`; each following node is `step` further along.
    """
    return int(math.floor((value - origin) / step + 0.5))


def column_runs(raster, lon_min: float, step: float) -> list[tuple[int, int, int]]:
    """The columns of the raster, grouped into the grid nodes they fall in.

    Returns [(node, first column, last column + 1)].  A raster's columns all
    share one longitude range, so the groups are contiguous — that is what
    makes the aggregation a handful of slice sums instead of 33 million
    lookups.
    """
    bins = [node_of(raster.col_lon(c), lon_min, step) for c in range(raster.width)]
    runs = []
    start = 0
    for c in range(1, len(bins) + 1):
        if c == len(bins) or bins[c] != bins[start]:
            runs.append((bins[start], start, c))
            start = c
    return runs


def aggregate(raster, lon_min: float, lat_min: float, step: float, cols: int, rows: int) -> list[float]:
    """The population of every node of the aggregation grid.

    Each 1 km cell of the raster belongs to the node whose centre is nearest,
    and a node's value is the sum of the cells that belong to it.  Nodata
    (the model found no population) counts as zero.
    """
    total = [0.0] * (cols * rows)
    width = raster.width
    runs = column_runs(raster, lon_min, step)

    for r in range(raster.height):
        node = node_of(raster.row_lat(r), lat_min, step)
        if not 0 <= node < rows:
            continue
        row = raster.values[r * width : (r + 1) * width]
        # Nodata is negative and real population is not, so clipping at zero
        # turns "nobody here" into a zero without asking about every pixel.
        masked = [v if v > 0.0 else 0.0 for v in row]
        # prefix[k] is the sum of the first k cells of the row.
        prefix = list(accumulate(masked, initial=0.0))
        base = node * cols
        for b, start, end in runs:
            if 0 <= b < cols:
                total[base + b] += prefix[end] - prefix[start]

    return total


class WorldPopGrid(Source):
    info = SourceInfo(
        id="worldpop",
        title="WorldPop 格点人口（2022 年 1 km）",
        publisher="WorldPop（南安普顿大学、路易斯维尔大学等）",
        homepage="https://www.worldpop.org/",
        license="Creative Commons Attribution 4.0 International（CC BY 4.0）",
        description="中国 2022 年 1 km 分辨率格点人口估算（constrained，已按联合国人口估计调整国别总量），"
        f"聚合到 {GRID_STEP}° 的规则经纬网格（每个节点是该范围内的人口总数，不是采样值）。"
        "栅格里没有人烟的格点标为 nodata，按 0 人计入（与 WorldPop 自身的国别总量口径一致）。",
        used_for=["方格人口（格级人口图层）", "人口在方格之间的真实分布"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        window = config.ELEV_WINDOW
        cols, rows = grid_shape(window)
        raster = read_geotiff(self.raw_dir / FILE)

        values = aggregate(raster, window["lon_min"], window["lat_min"], GRID_STEP, cols, rows)
        # People are counted in whole persons; a fraction of a person is noise.
        values = [round(v) for v in values]
        total = sum(values)

        print(
            f"    {cols}×{rows} grid at {GRID_STEP}°, {total:,} people"
            f"（{raster.width}×{raster.height} raster at {raster.transform.lon_step}°）"
        )
        return {
            "vintage": "WorldPop 2022（1 km，constrained）",
            "_files": [FILE],
            "lon_min": window["lon_min"],
            "lat_min": window["lat_min"],
            "step": GRID_STEP,
            "cols": cols,
            "rows": rows,
            "total": total,
            "values": values,
        }

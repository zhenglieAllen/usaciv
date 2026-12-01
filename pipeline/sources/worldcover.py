"""ESA WorldCover land cover for China — the ground cover behind the hexes.

What it is
----------
ESA's WorldCover 2021 v200 is a 10 m global land-cover map built from
Sentinel-1 and Sentinel-2 imagery by the ESA WorldCover consortium and
published under CC BY 4.0.  Each pixel carries one of eleven class codes:

    10 tree cover        20 shrubland        30 grassland      40 cropland
    50 built-up          60 bare / sparse    70 snow & ice     80 permanent water
    90 herbaceous wetland  95 mangroves     100 moss & lichen

China is covered by 3°×3° tiles
(`ESA_WorldCover_10m_2021_v200_N36E099_Map.tif` and its neighbours), each
36,000×36,000 pixels — 67 MB.  The 252 tiles that touch this map's window
would be 15.6 GB.

Why the overview and not the full tile
--------------------------------------
The published files are *cloud-optimised*: they carry a pyramid of
reduced-resolution overviews, and a client may ask for a byte range instead
of the whole file.  This source reads the 1/32 overview of every tile
(1,125×1,125, about 300 m a pixel), which costs a couple of hundred kilobytes
per tile instead of 67 MB — and 300 m is still thirty times finer than the
grid the counts are aggregated onto, and eight times finer than the hexes the
map draws (34.6 km across).

What comes out
--------------
How much of every 0.1° node (about 10 km) is forest, shrub, grassland,
cropland, built-up, wetland, bare ground, snow or water.  The browser turns
those shares into the ground cover of a hex: the hex takes the type that
covers most of it, and the shares become the mix that tints it.
"""

from __future__ import annotations

import hashlib
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..core import config, fetch
from ..core.cog import HttpRangeFile, worldcover_tile_url
from ..core.source import Source, SourceInfo
from ..core.tiff import read_geotiff, read_geotiff_source, write_geotiff
from .worldpop import column_runs, node_of

#: The aggregation grid: one node per 0.1° (about 10 km), a third of a hex.
STEP = 0.1

#: Which overview of the cloud-optimised tile to read.  Level 0 is the full
#: 36,000×36,000 raster; level 5 is 1,125×1,125 — about 300 m a pixel.
LEVEL = 5

#: The first megabyte of the file holds the image directories of every
#: overview level and the pixels of the small ones.  One request for it
#: replaces the dozens of tiny ones the reader would otherwise make.
PREFETCH = 1 << 20

#: How many tiles to fetch at a time.  A range request to the blob store
#: costs about a second whatever its size, so the tiles are fetched in
#: parallel.
WORKERS = 8

#: ESA's class codes → the groups this project counts.  Mangroves are counted
#: as forest and moss/lichen as bare ground: both are too small in China to
#: deserve a group of their own.
GROUP_CLASSES = {
    "forest": (10, 95),
    "shrub": (20,),
    "grass": (30,),
    "crop": (40,),
    "developed": (50,),
    "wetland": (90,),
    "barren": (60, 100),
    "ice": (70,),
    "water": (80,),
}

#: The groups, in the order the interim file stores them.
GROUPS = list(GROUP_CLASSES)

#: The ground-cover id (the browser's contract, see web/js/terrain.js) each
#: group maps to.  Water has none: it is a share, not a ground cover.
GROUP_COVER = {
    "forest": 3,
    "shrub": 4,
    "grass": 5,
    "crop": 7,
    "developed": 9,
    "wetland": 8,
    "barren": 10,
    "ice": 11,
    "water": 0,
}


def grid_shape(window: dict, step: float = STEP) -> tuple[int, int]:
    """(cols, rows) of the aggregation grid over the map window."""
    cols = int(round((window["lon_max"] - window["lon_min"]) / step)) + 1
    rows = int(round((window["lat_max"] - window["lat_min"]) / step)) + 1
    return cols, rows


def tile_names(lon_min: int = 72, lon_max: int = 132, lat_min: int = 18, lat_max: int = 51):
    """The ESA tile names that cover the map window (3°×3° each).

    The tiles are named after their south-west corner, and the 3° grid is
    anchored at multiples of three: N36E099 covers 36–39°N, 99–102°E.
    """
    for lat in range(lat_min, lat_max + 1, 3):
        for lon in range(lon_min, lon_max + 1, 3):
            yield f"N{lat:02d}E{lon:03d}"


def accumulate_tile(raster, counts, cols: int, rows: int, lon_min: float, lat_min: float, step: float) -> int:
    """Add one tile's class counts to the grid-node counts.

    `counts` holds one list per group, each `cols × rows` long.  Every pixel
    of the tile is counted in the node whose centre is nearest — the same rule
    the population grid uses, so the two line up node by node.  Returns the
    number of pixels that were counted.
    """
    buf = raster.values.tobytes()
    width = raster.width
    runs = column_runs(raster, lon_min, step)
    counted = 0
    for r in range(raster.height):
        nrow = node_of(raster.row_lat(r), lat_min, step)
        if not 0 <= nrow < rows:
            continue
        base = nrow * cols
        at = r * width
        for ncol, first, last in runs:
            if not 0 <= ncol < cols:
                continue
            idx = base + ncol
            for gi, classes in enumerate(GROUP_CLASSES.values()):
                n = 0
                for code in classes:
                    n += buf.count(code, at + first, at + last)
                counts[gi][idx] += n
            counted += (last - first)
    return counted


class WorldCover(Source):
    info = SourceInfo(
        id="worldcover",
        title="ESA WorldCover 土地覆盖（2021 年 v200）",
        publisher="ESA WorldCover consortium（ESA，含 Copernicus Sentinel 数据）",
        homepage="https://esa-worldcover.org",
        license="Creative Commons Attribution 4.0 International（CC BY 4.0）",
        description="ESA WorldCover 2021 年 v200 全球土地覆盖图（10 m 原始分辨率，基于 Sentinel-1 与 Sentinel-2 影像）。"
        f"本项目读取每张 3°×3° 瓦片的 1/32 概览（约 300 m 一个像元），聚合成 {STEP}° 网格"
        "（约 10 km 一格，比方格细三倍），再落到方格：方格的地表类型取它内部占比最高的类别，"
        "各类别的比例是方格内网格节点的面积占比。海水（ESA 类别 80）只作为比例单列，不作为地表类型。",
        used_for=["方格地表覆盖（土地覆盖图层）", "森林、农田与城镇在方格之间的真实分布"],
    )

    def fetch(self, force=False):
        names = list(tile_names())
        todo = [n for n in names if force or not (self.raw_dir / f"{n}.tif").exists()]
        if not todo:
            print(f"    {len(names)} tiles already cached")
            return
        print(f"    {len(todo)} ESA WorldCover tiles, overview level {LEVEL} (about 300 m a pixel)")
        published = 0
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for ok in pool.map(lambda name: self._fetch_tile(name, force=force), todo):
                published += bool(ok)
        absent = len(todo) - published
        if absent:
            print(f"    {absent} tile(s) are not published by ESA (open sea): nothing to cover there")

    def _fetch_tile(self, name: str, force: bool = False) -> bool:
        """Fetch one tile's overview into the cache. False when ESA has no such tile."""
        href = worldcover_tile_url(name)
        rel = f"{name}.tif"

        def attempt(tmp: Path) -> tuple[str, int]:
            src = HttpRangeFile(href)
            src.prefetch(0, PREFETCH)
            raster = read_geotiff_source(src.read, src.size, level=LEVEL)
            write_geotiff(tmp, raster, nodata=0)
            data = Path(tmp).read_bytes()
            return hashlib.sha256(data).hexdigest(), len(data)

        try:
            fetch.download_via(
                self.id,
                href,
                rel,
                attempt,
                force=force,
                extra={
                    "product": "ESA WorldCover 2021 v200",
                    "overview_level": LEVEL,
                    "pixel_degrees": round(3.0 / 1125, 8),
                    "note": "只保存了第 5 级概览（1/32，约 300 m 一个像元），不是原始的 10 m 全分辨率瓦片",
                },
            )
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return False
            raise
        return True

    def process(self):
        window = config.ELEV_WINDOW
        cols, rows = grid_shape(window)
        counts = [[0] * (cols * rows) for _ in GROUPS]
        files = []
        pixels = 0
        for name in tile_names():
            path = self.raw_dir / f"{name}.tif"
            if not path.exists():
                continue
            raster = read_geotiff(path)
            pixels += accumulate_tile(raster, counts, cols, rows, window["lon_min"], window["lat_min"], STEP)
            files.append(f"{name}.tif")
        covered = sum(1 for i in range(cols * rows) if any(c[i] for c in counts))
        print(
            f"    {len(files)} tiles, {pixels:,} pixels at about 300 m, "
            f"{covered:,} of {cols * rows:,} grid nodes carry a class"
        )
        return {
            "vintage": "ESA WorldCover 2021 v200",
            "_files": files,
            "grid": {
                "lon_min": window["lon_min"],
                "lat_min": window["lat_min"],
                "step": STEP,
                "cols": cols,
                "rows": rows,
            },
            "groups": GROUPS,
            "cover_ids": [GROUP_COVER[g] for g in GROUPS],
            "counts": counts,
        }

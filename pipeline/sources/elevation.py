"""Elevation for the China map — Mapzen/Nextzen *terrarium* tiles.

Why not ETOPO via NOAA ERDDAP (what the US pipeline uses)?  The ERDDAP host
was unreliable when this pipeline was written — a request for the China window
either answered in ten seconds or hung for minutes — and ETOPO's 1 arc-minute
grid is nine times coarser than what this map needs.  The terrarium tiles are
served from the AWS Open Data bucket ``elevation-tiles-prod``:

    https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png

They are 256×256 PNGs of RGB, where the height in metres is packed as

    height = (R * 256 + G + B / 256) - 32768

so a sea-floor depth comes out negative (the East China Sea reads −61 m off
Zhoushan, the Tibetan Plateau 3656 m at Lhasa, Qinghai Lake 3194 m).  The
terrain is stitched from SRTM, GMTED, NED, ETOPO1 and the national DEMs of
several countries, so the values are the usual ~10 m vertical accuracy away
from the mountains.

At zoom 6 one tile spans 5.625° of longitude — about 2.4 km per pixel over
China — which is still ten-odd samples across a 25 km hex, and finer than the
0.05° grid the elevation is resampled onto.  The China window (73°E–135°E,
18°N–54°N) needs 117 tiles at zoom 6; zoom 7 would triple the download
(408 tiles) for detail the grid throws away.
"""

from __future__ import annotations

import math

from ..core import config
from ..core.pngread import decode_rgb
from ..core.source import Source, SourceInfo

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 6
TILE_PX = 256
#: The regular grid the elevation is resampled onto, in degrees.
GRID_STEP = 0.05


def tile_range(lon_min: float, lon_max: float, lat_min: float, lat_max: float, z: int) -> range:
    n = 2 ** z
    x0 = int((lon_min + 180.0) / 360.0 * n)
    x1 = int((lon_max + 180.0) / 360.0 * n)
    y0 = int((1.0 - math.asinh(math.tan(math.radians(lat_max))) / math.pi) / 2.0 * n)
    y1 = int((1.0 - math.asinh(math.tan(math.radians(lat_min))) / math.pi) / 2.0 * n)
    return x0, x1, y0, y1


def _lon_to_px(lon: float, z: int) -> float:
    return (lon + 180.0) / 360.0 * (2 ** z) * TILE_PX


def _lat_to_px(lat: float, z: int) -> float:
    return (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * (2 ** z) * TILE_PX


def _height(r: int, g: int, b: int) -> float:
    return (r * 256 + g + b / 256) - 32768


class ElevationTiles(Source):
    info = SourceInfo(
        id="elevation",
        title="地形高程瓦片（terrarium）",
        publisher="Nextzen / Mapzen Terrain Tiles (AWS Open Data)",
        homepage="https://registry.opendata.aws/terrain-tiles/",
        license="Mapzen Terrain Tiles — free to use with attribution; underlying data are open (SRTM, GMTED, NED, ETOPO1)",
        description="全球 1:2 万分之一级别的地形高程瓦片（Web Mercator PNG，高度打包在 RGB 中），"
        f"取 zoom {ZOOM}（中国境内约 2.4 km/像素），重采样到 {GRID_STEP}° 的规则经纬网格。"
        "海面以下为负值（海深）。",
        used_for=["地形起伏（平原/丘陵/山地/高峰）", "山体阴影", "海岸与近海", "山峰与河流位置"],
    )

    def _tiles(self) -> list[tuple[int, int]]:
        w = config.ELEV_WINDOW
        x0, x1, y0, y1 = tile_range(w["lon_min"], w["lon_max"], w["lat_min"], w["lat_max"], ZOOM)
        return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def fetch(self, force=False):
        for x, y in self._tiles():
            self.download(TILE_URL.format(z=ZOOM, x=x, y=y), f"{ZOOM}/{x}/{y}.png", force=force)

    def process(self):
        w = config.ELEV_WINDOW
        lon_min, lat_min = w["lon_min"], w["lat_min"]
        cols = int(round((w["lon_max"] - lon_min) / GRID_STEP)) + 1
        rows = int(round((w["lat_max"] - lat_min) / GRID_STEP)) + 1
        values = [0] * (cols * rows)

        # Grid row 0 is the southern edge; rows grow northwards.
        row_lat = [lat_min + r * GRID_STEP for r in range(rows)]
        row_px = [_lat_to_px(la, ZOOM) for la in row_lat]

        for x, y in self._tiles():
            p = self.raw_dir / f"{ZOOM}/{x}/{y}.png"
            tw, th, px = decode_rgb(p.read_bytes())
            # The grid columns that fall inside this tile.
            lon0 = x * 360.0 / 2 ** ZOOM - 180.0
            lon1 = (x + 1) * 360.0 / 2 ** ZOOM - 180.0
            c0 = max(0, int(math.ceil((lon0 - lon_min) / GRID_STEP - 1e-9)))
            c1 = min(cols - 1, int(math.floor((lon1 - lon_min) / GRID_STEP + 1e-9)))
            if c0 > c1:
                continue
            col_px = [_lon_to_px(lon_min + c * GRID_STEP, ZOOM) for c in range(c0, c1 + 1)]
            tx0, ty0 = x * TILE_PX, y * TILE_PX
            for r in range(rows):
                gy = row_px[r]
                py = int(gy) - ty0
                if py < 0 or py >= th:
                    continue
                base = py * tw
                for c in range(c0, c1 + 1):
                    pxi = int(col_px[c - c0]) - tx0
                    if pxi < 0 or pxi >= tw:
                        continue
                    o = (base + pxi) * 3
                    values[r * cols + c] = int(round(_height(px[o], px[o + 1], px[o + 2])))

        sea = sum(1 for v in values if v <= 0)
        print(f"    {cols}×{rows} grid at {GRID_STEP}°, {sea} cells at or below sea level")
        return {
            "vintage": f"Mapzen terrarium tiles, zoom {ZOOM}, resampled to {GRID_STEP}°",
            "_files": [f"{ZOOM}/{x}/{y}.png" for x, y in self._tiles()],
            "lon_min": lon_min,
            "lat_min": lat_min,
            "step": GRID_STEP,
            "cols": cols,
            "rows": rows,
            "values": values,
        }

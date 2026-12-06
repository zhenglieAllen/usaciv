"""Natural Earth vector layers for the China window.

The same pinned release as the US pipeline (natural-earth-vector v5.1.2, public
domain), cropped to the China map window and filtered to China:

* `ne_50m_admin_0_countries` → the neighbouring countries, drawn as fogged land
  (Mongolia, Russia, Kazakhstan, Kyrgyzstan, Tajikistan, Afghanistan, Pakistan,
  India, Nepal, Bhutan, Myanmar, Laos, Vietnam, North Korea).
* `ne_50m_lakes`            → the great lakes (青海湖, 鄱阳湖, 洞庭湖, 太湖 …).
* `ne_50m_rivers_lake_centerlines` → the rivers (长江, 黄河, 珠江, 松花江 …).
* `ne_10m_roads` / `ne_10m_railroads` → the transport network.

The 1:50m layers come as GeoJSON from a pinned GitHub release; the 1:10m
transport layers come as **shapefiles** from Natural Earth's own CDN, because
that is where the publisher serves them (see `NaturalEarthRoads`).

Note on the transport layers: Natural Earth's 1:10m roads and railroads carry
historic alignments and are sparse over China (they follow the OpenStreetMap
extract of a few years ago). They are drawn as map art, never as statistics —
the transport *statistics* come from the Chinese sources listed in
DATA_SOURCE_PLAN.md.
"""

from __future__ import annotations

from ..core.geo import bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.shapefile import read_features
from ..core.source import Source, SourceInfo

# Pinned to a release tag so the content (and sha256) cannot change under the same URL.
TAG = "v5.1.2"
#: Mirrors of the same release, tried in order. raw.githubusercontent.com refuses
#: connections from some networks (it resets the TLS handshake), so a CDN mirror of
#: the very same tag is tried first; the manifest records the URL actually used.
#:
#: 三个镜像各有各的脾气（本网络实测）：jsdelivr 会被限流——回 200，正文却是
#: "429 Too Many Requests"，读的时候认得出来并丢掉重取；raw.githubusercontent.com
#: 直接断开；gh-proxy.com 是 raw.githubusercontent.com 的转发代理，能拿到同一份内容，
#: 只是慢。三个都失败才报错。
BASES = [
    f"https://fastly.jsdelivr.net/gh/nvkelso/natural-earth-vector@{TAG}/geojson",
    f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson",
    f"https://gh-proxy.com/https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson",
]
# lon/lat window around China and the map margin.
BBOX = (73.0, 18.0, 135.0, 54.0)
#: Natural Earth's own country code for China.
CHN = "CHN"


def _download_any(source: Source, name: str, rel_path: str, force: bool = False):
    """Download `<name>.geojson` from the first mirror that answers.

    The mirrors serve the same pinned release, so the content is identical; only
    the URL recorded in the manifest differs.

    `expect_binary` matters here: a mirror that is rate-limiting answers with a
    200 and an HTML page, and that page must not be cached as if it were data.
    """
    last = None
    for base in BASES:
        try:
            return source.download(f"{base}/{name}.geojson", rel_path, force=force, expect_binary=True)
        except Exception as exc:  # unreachable host, refused connection, HTTP error
            last = exc
            print(f"      mirror unavailable ({base}): {exc}")
    raise last


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:50m (countries, lakes, rivers) — China window",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="China's neighbouring countries (drawn fogged), the great lakes and the major rivers, "
        f"cropped to the map window. Files are pinned to the natural-earth-vector release {TAG}.",
        used_for=["邻国陆地（雾化显示）", "湖泊", "河流"],
    )

    FILES = ["ne_50m_admin_0_countries", "ne_50m_lakes", "ne_50m_rivers_lake_centerlines"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            _download_any(self, name, self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        # Every country other than China that has land in the window, keeping only
        # its rings there, so foreign coasts inside the map are land rather than sea.
        countries = []
        for f in self._features("ne_50m_admin_0_countries"):
            p = f["properties"]
            if p.get("ADM0_A3") == CHN:
                continue
            rings = [r for r in geojson_rings(f["geometry"]) if bbox_intersects(r, BBOX)]
            if rings:
                countries.append({"name": p.get("ADMIN"), "rings": rings})
        lakes = []
        for f in self._features("ne_50m_lakes"):
            rings = geojson_rings(f["geometry"])
            if rings and bbox_intersects(rings[0], BBOX):
                lakes.append({"name": f["properties"].get("name"), "rings": rings})
        rivers = []
        for f in self._features("ne_50m_rivers_lake_centerlines"):
            p = f["properties"]
            for line in geojson_lines(f["geometry"]):
                if bbox_intersects(line, BBOX):
                    rivers.append(
                        {"name": p.get("name"), "rank": p.get("scalerank", 10), "featurecla": p.get("featurecla"), "line": line}
                    )
        print(f"    {len(countries)} neighbouring countries, {len(lakes)} lakes, {len(rivers)} rivers")
        return {
            "vintage": f"Natural Earth {TAG} (1:50m)",
            "_files": [self._path(n) for n in self.FILES],
            "countries": countries,
            "lakes": lakes,
            "rivers": rivers,
        }


class NaturalEarthRoads(Source):
    """Natural Earth 1:10m roads and railroads, China window.

    A separate source from the 1:50m set so the map's land and water (which the
    `world` builder reads) do not depend on these two large files.

    Where the files come from
    -------------------------
    The official Natural Earth CDN (`naciscdn.org`) serves these layers as
    **shapefiles** (a zip with .shp/.dbf/.shx/.prj), not as GeoJSON; the
    GeoJSON copies live in a GitHub repository whose mirrors are rate-limited
    from some networks. So the shapefile is what this source reads, with a
    reader of our own (`pipeline/core/shapefile.py`).

    What the data does and does not have
    -------------------------------------
    This is **map art, not statistics**: the alignments come from an OSM extract
    of a few years ago, carry no traffic, owner or route number, and the network
    is much sparser than reality. In the China window Natural Earth gives us
    **geometry only** — the road layer has no names and no country codes for
    Asia, and the railroad layer has no name field at all. So the map draws
    *where lines run*, and says so; it does not claim which expressway this is.

    Filtering: the `continent` field (Asia) plus the map window, then the
    builder clips what is left to Chinese ground.
    """

    info = SourceInfo(
        id="natural_earth_roads",
        title="Natural Earth 1:10m roads and railroads — China window",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="中国窗口内的主要道路与铁路（1:10m 线要素），作为地图艺术绘制（格与格之间的连线），"
        "不是统计口径：线位是历史的、没有交通量与权属信息，网络也比现实稀疏得多。"
        "取自 Natural Earth 官方 CDN 的 shapefile；在中国窗口内 Natural Earth 只给几何，"
        "没有道路名称与国别代码，铁路层甚至没有名称字段——所以图上只画「线在哪里」，"
        "不声称这是哪条高速。",
        used_for=["地图上的高速与国道", "地图上的铁路"],
    )

    #: 官方 CDN 上的 zip（shapefile）。
    BASE = "https://naciscdn.org/naturalearth/10m/cultural"
    FILES = {"roads": "ne_10m_roads", "rail": "ne_10m_railroads"}

    def _zip_path(self, stem):
        return f"10m/{stem}.zip"

    def fetch(self, force=False):
        # 旧的 GeoJSON 缓存（jsdelivr 限流时抓到的是 "429 Too Many Requests" 正文）不再用，丢掉。
        for stem in self.FILES.values():
            self.discard(f"{TAG}/{stem}.geojson")
        for stem in self.FILES.values():
            self.download(
                f"{self.BASE}/{stem}.zip",
                self._zip_path(stem),
                force=force,
                expect_binary=True,
            )

    def _features(self, stem):
        """zip 里的 shapefile → 要素列表（几何 + 属性）。"""
        import zipfile

        path = self.raw_dir / self._zip_path(stem)
        with zipfile.ZipFile(path) as zf:
            return read_features(zf.read(f"{stem}.shp"), zf.read(f"{stem}.dbf"))

    def _version(self):
        """zip 里的 VERSION.txt —— 这两层要素自己的版本号。"""
        import zipfile

        path = self.raw_dir / self._zip_path(self.FILES["roads"])
        if not path.exists():
            return None
        with zipfile.ZipFile(path) as zf:
            name = f"{self.FILES['roads']}.VERSION.txt"
            if name not in zf.namelist():
                return None
            return zf.read(name).decode("latin-1").strip()

    def process(self):
        roads, rail, types = [], [], {}
        for f in self._features(self.FILES["roads"]):
            p = f["properties"]
            if p.get("continent") != "Asia" or p.get("featurecla") == "Ferry":
                continue
            types[p.get("type")] = types.get(p.get("type"), 0) + 1
            lines = [ln for ln in f["geometry"]["coordinates"] if bbox_intersects(ln, BBOX)]
            if not lines:
                continue
            roads.append({
                "level": p.get("level") or None,
                "type": p.get("type") or None,
                "name": (str(p.get("name")).strip() or None) if p.get("name") not in (None, "") else None,
                "expressway": 1 if p.get("expressway") else 0,
                "scalerank": p.get("scalerank"),
                "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines],
            })
        for f in self._features(self.FILES["rail"]):
            p = f["properties"]
            if p.get("continent") != "Asia" or p.get("featurecla") == "Railroad ferry":
                continue
            lines = [ln for ln in f["geometry"]["coordinates"] if bbox_intersects(ln, BBOX)]
            if lines:
                rail.append({"scalerank": p.get("scalerank"), "category": p.get("category"),
                             "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines]})
        version = self._version()
        vintage = f"Natural Earth 1:10m (v{version})" if version else "Natural Earth 1:10m"
        print(f"    {len(roads)} road features in the window ({types}), {len(rail)} rail features")
        return {
            "vintage": vintage,
            "_files": [self._zip_path(s) for s in self.FILES.values()],
            "roads": roads,
            "rail": rail,
        }

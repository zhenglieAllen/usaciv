"""Natural Earth vector layers for the China window.

The same pinned release as the US pipeline (natural-earth-vector v5.1.2, public
domain), cropped to the China map window and filtered to China:

* `ne_50m_admin_0_countries` → the neighbouring countries, drawn as fogged land
  (Mongolia, Russia, Kazakhstan, Kyrgyzstan, Tajikistan, Afghanistan, Pakistan,
  India, Nepal, Bhutan, Myanmar, Laos, Vietnam, North Korea).
* `ne_50m_lakes`            → the great lakes (青海湖, 鄱阳湖, 洞庭湖, 太湖 …).
* `ne_50m_rivers_lake_centerlines` → the rivers (长江, 黄河, 珠江, 松花江 …).
* `ne_10m_roads` / `ne_10m_railroads` → the transport network.

Note on the transport layers: Natural Earth's 1:10m roads and railroads carry
historic alignments and are sparse over China (they follow the OpenStreetMap
extract of a few years ago). They are drawn as map art, never as statistics —
the transport *statistics* come from the Chinese sources listed in
DATA_SOURCE_PLAN.md.
"""

from __future__ import annotations

from ..core.geo import bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

# Pinned to a release tag so the content (and sha256) cannot change under the same URL.
TAG = "v5.1.2"
#: Mirrors of the same release, tried in order. raw.githubusercontent.com refuses
#: connections from some networks (it resets the TLS handshake), so a CDN mirror of
#: the very same tag is tried first; the manifest records the URL actually used.
BASES = [
    f"https://fastly.jsdelivr.net/gh/nvkelso/natural-earth-vector@{TAG}/geojson",
    f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson",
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


def _is_geojson(path) -> bool:
    """True if the cached file starts like a GeoJSON document.

    A mirror that rate-limits answers 200 with an HTML page; such a file must
    never be read as data, so it is discarded and fetched again.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(64)
    except OSError:
        return False
    return head.lstrip()[:1] == b"{"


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
    """

    info = SourceInfo(
        id="natural_earth_roads",
        title="Natural Earth 1:10m roads and railroads — China window",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="China's major roads and railroads as 1:10m line work. Shown as map art (roads and rail "
        "between hex centres), not as statistics: the alignments are historic, carry no traffic or owner data, "
        f"and the network is much sparser than reality. Files are pinned to the release {TAG}.",
        used_for=["地图上的高速与国道", "地图上的铁路"],
    )

    FILES = ["ne_10m_roads", "ne_10m_railroads"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            rel = self._path(name)
            cached = self.raw_dir / rel
            if cached.exists() and not _is_geojson(cached):
                print(f"    ! {rel} is not GeoJSON (a mirror's error page?) — discarded, fetching again")
                self.discard(rel)
            _download_any(self, name, rel, force=force)

    def process(self):
        for name in self.FILES:
            path = self.raw_dir / self._path(name)
            if path.exists() and not _is_geojson(path):
                self.discard(self._path(name))
                raise RuntimeError(
                    f"{path} is not a GeoJSON file (a mirror's error page) — it was discarded; "
                    "run: python3 -m pipeline fetch natural_earth_roads"
                )
        roads, rail, types = [], [], {}
        for f in load_geojson(self.raw_dir / self._path("ne_10m_roads")):
            p = f["properties"]
            if p.get("sov_a3") != CHN or p.get("featurecla") == "Ferry":
                continue
            types[p.get("type")] = types.get(p.get("type"), 0) + 1
            if p.get("type") == "Ferry Route":
                continue
            lines = [ln for ln in geojson_lines(f["geometry"]) if bbox_intersects(ln, BBOX)]
            if not lines:
                continue
            roads.append({
                "level": p.get("level") or None,
                "type": p.get("type") or None,
                "name": (str(p.get("name")).strip() or None) if p.get("name") not in (None, "") else None,
                "expressway": 1 if p.get("expressway") == 1 else 0,
                "scalerank": p.get("scalerank"),
                "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines],
            })
        for f in load_geojson(self.raw_dir / self._path("ne_10m_railroads")):
            p = f["properties"]
            # No country field: the bbox keeps neighbouring lines too; the builder clips to Chinese land.
            lines = [ln for ln in geojson_lines(f["geometry"]) if bbox_intersects(ln, BBOX)]
            if lines:
                rail.append({"scalerank": p.get("scalerank"), "category": p.get("category"),
                             "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines]})
        print(f"    {len(roads)} Chinese road features ({types}), {len(rail)} rail features in the map window")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path(n) for n in self.FILES],
            "roads": roads,
            "rail": rail,
        }

"""Administrative boundaries of China (省 / 地级 / 县级).

Source: 阿里云 DataV.GeoAtlas 行政区划边界服务 (geo.datav.aliyun.com/areas_v3).
Each region is served as GeoJSON keyed by its GB/T 2260 行政区划代码 (adcode):

    https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json   → the 34 province-level units
    https://geo.datav.aliyun.com/areas_v3/bound/440000_full.json   → the 21 prefectures of Guangdong
    https://geo.datav.aliyun.com/areas_v3/bound/440100_full.json   → the 11 counties of Guangzhou

Two things about this source drive the design of the whole ChinaCiv data model:

1.  **The level of a unit comes from its adcode, not from the file.**  The service
    labels 济源市 (419001, a 省直辖县级市) as a "city" because it is a 市, but
    419001 % 100 != 0 makes it a *county*.  So the levels are derived here:

        code % 10000 == 0 → province   (110000 北京市)
        code % 100   == 0 → prefecture (440100 广州市)
        otherwise       → county     (440103 荔湾区)

2.  **A province's outline is checked before it is used.**  Every province-level
    unit in this service comes back as a real polygon (内蒙古's is a single
    1,913-point ring that traces the whole province), but the code does not
    assume that: a province whose geometry cannot enclose an area falls back to
    the union of its prefectures, which tile it, so the even-odd rule over their
    rings gives the province area.  Which of the two was used is recorded per
    province in `rings_source`, so the Almanac can say where an outline came
    from.

The output is one flat, unified list of regions so the rest of the pipeline never
has to care whether a unit is a province, a prefecture or a county.
"""

from __future__ import annotations

import json

from ..core.config import EXCLUDED_PROVINCES, PROVINCE_ABBR, PROVINCE_EN, PROVINCE_SHORT
from ..core.source import Source, SourceInfo

BASE = "https://geo.datav.aliyun.com/areas_v3/bound"
COUNTRY_CODE = "100000"
#: The DataV service carries the nine-dash line as a separate, code-less feature
#: ("100000_JD"). It is not an administrative unit and is left out.
SOUTH_CHINA_SEA_CODE = "100000_JD"

HEADERS = {"Referer": "https://datav.aliyun.com/"}

PROVINCE = "province"
PREFECTURE = "prefecture"
COUNTY = "county"

#: The four municipalities: their districts sit directly under the province, and
#: NBS models them under a virtual prefecture (110100 市辖区).
MUNICIPALITIES = ("110000", "120000", "310000", "500000")


def level_of(code: str) -> str:
    """The administrative level of an adcode (see the module docstring)."""
    n = int(code)
    if n % 10000 == 0:
        return PROVINCE
    if n % 100 == 0:
        return PREFECTURE
    return COUNTY


def virtual_prefecture_code(province_code: str) -> str:
    """The virtual prefecture a province's direct county children hang under.

    A municipality's districts and the 省直辖县级行政区划 (济源市, 儋州市 …) sit
    directly under the province; NBS models them under a virtual prefecture.
    The rule is the same in the province source and the county source, so a
    county's `parent` is always a prefecture code that exists in `china_admin`.
    """
    return province_code[:2] + ("0100" if province_code in MUNICIPALITIES else "9000")


def rings_of(feature: dict) -> list[list[tuple[float, float]]]:
    """The GeoJSON (Multi)Polygon rings of a feature, in lon/lat."""
    geom = feature.get("geometry") or {}
    coords = geom.get("coordinates") or []
    polys = [coords] if geom.get("type") == "Polygon" else coords if geom.get("type") == "MultiPolygon" else []
    return [[(round(float(x), 5), round(float(y), 5)) for x, y in ring] for poly in polys for ring in poly]


def has_area(rings: list[list[tuple[float, float]]]) -> bool:
    """True when at least one ring can enclose an area (three or more points).

    A ring of fewer than three points fills nothing and cannot be used for a
    point-in-region test; the source is checked for this rather than assumed.
    """
    return any(len(r) >= 3 for r in rings)


#: South China Sea islands sit far below the Chinese mainland.  Phase 1 maps the
#: mainland, so rings that lie entirely below this latitude are left out: keeping
#: them would stretch the map ~1,400 km south for a handful of reefs, and the
#: nine-dash line is carried by a separate, code-less feature in this service.
MAINLAND_SOUTH_LIMIT = 17.5


def mainland_rings(rings: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """The rings that belong to the mainland map (see MAINLAND_SOUTH_LIMIT)."""
    keep = []
    for r in rings:
        if len(r) >= 3 and max(lat for _, lat in r) < MAINLAND_SOUTH_LIMIT:
            continue
        keep.append(r)
    return keep


class _AdminFiles:
    """Shared download/cache helpers for the administrative-boundary files."""

    def __init__(self, source: Source):
        self.source = source

    def path(self, code: str) -> str:
        return f"{code}_full.json"

    def get(self, code: str, force: bool = False) -> list[dict]:
        """Download (or reuse) the children file of `code` and return its features."""
        url = f"{BASE}/{self.path(code)}"
        p = self.source.download(url, self.path(code), force=force, headers=HEADERS)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        return data.get("features") or []

    def country(self, force: bool = False) -> list[dict]:
        return self.get(COUNTRY_CODE, force=force)


def _province_features(files: _AdminFiles, force: bool = False) -> list[dict]:
    """The province-level features of mainland China (Taiwan, Hong Kong and Macau excluded in Phase 1)."""
    out = []
    for f in files.country(force=force):
        p = f.get("properties") or {}
        code = str(p.get("adcode") or "")
        if not code.isdigit() or code == COUNTRY_CODE or code == SOUTH_CHINA_SEA_CODE:
            continue
        if code in EXCLUDED_PROVINCES:
            continue
        out.append(f)
    return out


class ChinaAdmin(Source):
    """Province-level and prefecture-level boundaries."""

    info = SourceInfo(
        id="china_admin",
        title="中国行政区划边界（省级 / 地级）",
        publisher="阿里云 DataV.GeoAtlas（数据源：国家地理信息公共服务平台）",
        homepage="https://datav.aliyun.com/portal/school/atlas/area_selector",
        license="DataV.GeoAtlas 开放使用（免费，保留来源署名）；商用需向阿里云另行授权",
        description="34 个省级行政区与其下的地级行政区边界，GB/T 2260 行政区划代码为唯一主键。"
        "几何经过该服务的概化处理，用于方格地图的省/地级归属判定。",
        used_for=["省级行政区边界与归属", "地级行政区边界与归属", "省/市点击查询", "Explorer 的行政区筛选"],
    )

    def fetch(self, force=False):
        files = _AdminFiles(self)
        files.country(force=force)
        for f in _province_features(files):
            files.get(str(f["properties"]["adcode"]), force=force)

    def province_codes(self, force=False) -> list[str]:
        """The adcodes of the province-level units (Taiwan, Hong Kong and Macau excluded in Phase 1)."""
        return [str(f["properties"]["adcode"]) for f in _province_features(_AdminFiles(self), force=force)]

    def process(self):
        files = _AdminFiles(self)
        regions: list[dict] = []
        used: list[str] = [files.path(COUNTRY_CODE)]

        for f in _province_features(files):
            props = f.get("properties") or {}
            code = str(props["adcode"])
            prov_rings = mainland_rings(rings_of(f))
            children = files.get(code)
            used.append(files.path(code))

            # A municipality's districts sit directly under the province; NBS models
            # them under a virtual prefecture (110100 市辖区).  The same trick covers
            # the 省直辖县级行政区划 (419000, 469000).
            county_children = [
                str((cf.get("properties") or {}).get("adcode"))
                for cf in children
                if str((cf.get("properties") or {}).get("adcode") or "").isdigit()
                and level_of(str((cf["properties"])["adcode"])) == COUNTY
            ]
            virtual = None
            if county_children:
                virtual = (
                    virtual_prefecture_code(code),
                    "市辖区" if code in MUNICIPALITIES else "省直辖县级行政区划",
                )
                regions.append({
                    "code": virtual[0], "name": virtual[1], "level": PREFECTURE, "parent": code,
                    "center": None, "centroid": None, "rings": [], "virtual": True,
                })

            pref_rings: list[list[tuple[float, float]]] = []
            for cf in children:
                cp = cf.get("properties") or {}
                ccode = str(cp.get("adcode") or "")
                if not ccode.isdigit():
                    continue
                cl = level_of(ccode)
                if cl == PREFECTURE:
                    crings = mainland_rings(rings_of(cf))
                    pref_rings.extend(crings)
                    regions.append({
                        "code": ccode, "name": cp.get("name"), "level": PREFECTURE, "parent": code,
                        "center": cp.get("center"), "centroid": cp.get("centroid"),
                        "rings": crings, "virtual": False,
                    })
                elif cl == COUNTY and virtual:
                    regions.append({
                        "code": ccode, "name": cp.get("name"), "level": COUNTY, "parent": virtual[0],
                        "center": cp.get("center"), "centroid": cp.get("centroid"),
                        "rings": [], "virtual": False,
                    })

            # The province's own outline: the province file's polygon when it is a
            # real polygon, otherwise the union of its prefectures (which tile it).
            if has_area(prov_rings):
                prov_outline, prov_src = prov_rings, "datav"
            else:
                prov_outline, prov_src = pref_rings, "prefecture-union"

            regions.append({
                "code": code, "name": props.get("name"), "level": PROVINCE, "parent": COUNTRY_CODE,
                "center": props.get("center"), "centroid": props.get("centroid"),
                "rings": prov_outline, "rings_source": prov_src,
                "abbr": PROVINCE_ABBR.get(code), "en": PROVINCE_EN.get(code),
                "short": PROVINCE_SHORT.get(code), "virtual": False,
            })

        n_prov = sum(1 for r in regions if r["level"] == PROVINCE)
        print(f"    {n_prov} provinces, {len(regions)} regions in total")
        return {
            "vintage": "DataV.GeoAtlas 行政区划边界（截至 2024 年区划）",
            "_files": used,
            "regions": regions,
        }


class ChinaAdminCounty(Source):
    """County-level boundaries (县级行政区).

    A separate source from the province/prefecture one so the `world` builder
    does not depend on ~330 extra downloads: the hex grid only needs the
    prefecture level; the county level is used later for spreading population
    and statistics onto the hexes.
    """

    info = SourceInfo(
        id="china_admin_county",
        title="中国行政区划边界（县级）",
        publisher="阿里云 DataV.GeoAtlas（数据源：国家地理信息公共服务平台）",
        homepage="https://datav.aliyun.com/portal/school/atlas/area_selector",
        license="DataV.GeoAtlas 开放使用（免费，保留来源署名）；商用需向阿里云另行授权",
        description="全国地级与直辖市区划下的县级行政区（县、市、区）边界，"
        "GB/T 2260 行政区划代码为唯一主键。",
        used_for=["县级人口与经济统计的空间匹配", "县级地形归属", "Explorer 的县级下钻"],
    )

    def fetch(self, force=False):
        files = _AdminFiles(self)
        files.country(force=force)
        for pcode in self.parent_codes(force=force):
            files.get(pcode, force=force)

    def parent_codes(self, force=False) -> list[str]:
        """The codes that have children: every prefecture and municipality."""
        files = _AdminFiles(self)
        codes: list[str] = []
        for f in _province_features(files, force=force):
            for cf in files.get(str(f["properties"]["adcode"])):
                cp = cf.get("properties") or {}
                ccode = str(cp.get("adcode") or "")
                if ccode.isdigit() and (cp.get("childrenNum") or 0) > 0:
                    codes.append(ccode)
        return codes

    def process(self):
        files = _AdminFiles(self)
        regions: list[dict] = []
        used: list[str] = []
        for pcode in self.parent_codes():
            for f in files.get(pcode):
                p = f.get("properties") or {}
                code = str(p.get("adcode") or "")
                if not code.isdigit() or level_of(code) != COUNTY:
                    continue
                regions.append({
                    "code": code, "name": p.get("name"), "level": COUNTY,
                    "parent": pcode, "center": p.get("center"), "centroid": p.get("centroid"),
                    "rings": mainland_rings(rings_of(f)),
                })
            used.append(files.path(pcode))

        # The counties that sit directly under a province: a municipality's districts
        # (北京市的东城区 …) and the 省直辖县级行政区划 (济源市, 儋州市 …).  They are
        # not in any prefecture file — their boundary is already in the province file,
        # so no extra download is needed.  Their parent is the province's virtual
        # prefecture, exactly as in the province source.
        for pf in _province_features(files):
            pcode = str(pf["properties"]["adcode"])
            children = files.get(pcode)
            used.append(files.path(pcode))
            direct = [
                cf for cf in children
                if str((cf.get("properties") or {}).get("adcode") or "").isdigit()
                and level_of(str(cf["properties"]["adcode"])) == COUNTY
            ]
            if not direct:
                continue
            virtual = virtual_prefecture_code(pcode)
            for cf in direct:
                cp = cf.get("properties") or {}
                regions.append({
                    "code": str(cp["adcode"]), "name": cp.get("name"), "level": COUNTY,
                    "parent": virtual, "center": cp.get("center"), "centroid": cp.get("centroid"),
                    "rings": mainland_rings(rings_of(cf)),
                })
        print(f"    {len(regions)} counties")
        return {
            "vintage": "DataV.GeoAtlas 行政区划边界（县级，截至 2024 年区划）",
            "_files": used,
            "regions": regions,
        }


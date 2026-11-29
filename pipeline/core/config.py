"""ChinaCiv map constants — one place for every tunable number.

The projection is the CGCS2000 / 国家测绘局 Albers equal-area conic used for
China's national mapping products: standard parallels 25°N and 47°N, latitude
of origin 35°N, central meridian 105°E. Equal-area matters here: a hex on the
map covers the same ground everywhere, so per-hex densities are honest.

Every number the map depends on lives here so a reader can see the whole
geography of the project at once, and so the data pipeline and the browser
agree on them (the browser gets the projection back through the `_world`
interim, never by re-deriving it).
"""

from __future__ import annotations

# --- projection -------------------------------------------------------------

#: Albers standard parallels (degrees north).
LAT1 = 25.0
LAT2 = 47.0
#: Latitude of origin (degrees north).
LAT0 = 35.0
#: Central meridian (degrees east).
LON0 = 105.0

#: Ellipsoid: CGCS2000 (GRS80), the reference frame of China's national mapping.
EARTH_A = 6378137.0
EARTH_INV_F = 298.257222101

#: Projection parameters, as a dict, so they round-trip through the `_world` interim.
PROJECTION = {
    "lat1": LAT1,
    "lat2": LAT2,
    "lat0": LAT0,
    "lon0": LON0,
    "a": EARTH_A,
    "inv_f": EARTH_INV_F,
}

# --- the map grid -----------------------------------------------------------

#: Hex radius in kilometres. 20 km gives roughly 1,040 km² per hex — the same
#: grain USACiv uses for the lower 48, but fine enough that the smaller
#: municipalities (深圳, 中山, 珠海 …) still own a hex of their own: at 25 km the
#: hex holding 深圳's centroid had its centre out in the Hong Kong bay. Mainland
#: China (about 9.6 million km² of land) comes to ~22,800 hexes.
HEX_RADIUS_KM = 20.0

#: Blank border drawn around the map rectangle, in kilometres.
MARGIN_KM = 200.0

#: The longitude/latitude window the map covers. It is wider than China so the
#: neighbours (Mongolia, Russia, India, Vietnam, …) are drawn as fogged foreign
#: land rather than as ocean, and so the seas around the coast are water.
MAP_WINDOW = {
    "lon_min": 73.0,
    "lon_max": 135.0,
    "lat_min": 18.0,
    "lat_max": 54.0,
}

#: The window the elevation grid is downloaded for (ETOPO1 is global, so this
#: is just a crop).
ELEV_WINDOW = {
    "lon_min": 73.0,
    "lon_max": 135.0,
    "lat_min": 18.0,
    "lat_max": 54.0,
}

# --- administrative divisions ------------------------------------------------

#: Administrative levels, from the top down. `code` is the GB/T 2260 行政区划代码.
LEVELS = ("province", "prefecture", "county")

#: Province-level codes excluded from the mainland map in Phase 1.
#: 710000 Taiwan, 810000 Hong Kong, 820000 Macau — they are Phase 2.
EXCLUDED_PROVINCES = ("710000", "810000", "820000")

#: Short names shown on the map and in the UI, for the province-level divisions.
PROVINCE_ABBR = {
    "110000": "京", "120000": "津", "130000": "冀", "140000": "晋", "150000": "蒙",
    "210000": "辽", "220000": "吉", "230000": "黑", "310000": "沪", "320000": "苏",
    "330000": "浙", "340000": "皖", "350000": "闽", "360000": "赣", "370000": "鲁",
    "410000": "豫", "420000": "鄂", "430000": "湘", "440000": "粤", "450000": "桂",
    "460000": "琼", "500000": "渝", "510000": "川", "520000": "贵", "530000": "云",
    "540000": "藏", "610000": "陕", "620000": "甘", "630000": "青", "640000": "宁",
    "650000": "新", "710000": "台", "810000": "港", "820000": "澳",
}

#: The two-to-three character names used on the map (the official names carry
#: the suffix — 省 / 市 / 自治区 / 特别行政区 — which is too long for a label).
PROVINCE_SHORT = {
    "110000": "北京", "120000": "天津", "130000": "河北", "140000": "山西",
    "150000": "内蒙古", "210000": "辽宁", "220000": "吉林", "230000": "黑龙江",
    "310000": "上海", "320000": "江苏", "330000": "浙江", "340000": "安徽",
    "350000": "福建", "360000": "江西", "370000": "山东", "410000": "河南",
    "420000": "湖北", "430000": "湖南", "440000": "广东", "450000": "广西",
    "460000": "海南", "500000": "重庆", "510000": "四川", "520000": "贵州",
    "530000": "云南", "540000": "西藏", "610000": "陕西", "620000": "甘肃",
    "630000": "青海", "640000": "宁夏", "650000": "新疆", "710000": "台湾",
    "810000": "香港", "820000": "澳门",
}

#: Full names of the province-level divisions, in the standard order the
#: National Bureau of Statistics uses. Used for the map's label fallback and to
#: give the provinces a stable English name for the Almanac.
PROVINCE_EN = {
    "110000": "Beijing", "120000": "Tianjin", "130000": "Hebei", "140000": "Shanxi",
    "150000": "Inner Mongolia", "210000": "Liaoning", "220000": "Jilin",
    "230000": "Heilongjiang", "310000": "Shanghai", "320000": "Jiangsu",
    "330000": "Zhejiang", "340000": "Anhui", "350000": "Fujian", "360000": "Jiangxi",
    "370000": "Shandong", "410000": "Henan", "420000": "Hubei", "430000": "Hunan",
    "440000": "Guangdong", "450000": "Guangxi", "460000": "Hainan", "500000": "Chongqing",
    "510000": "Sichuan", "520000": "Guizhou", "530000": "Yunnan", "540000": "Tibet",
    "610000": "Shaanxi", "620000": "Gansu", "630000": "Qinghai", "640000": "Ningxia",
    "650000": "Xinjiang", "710000": "Taiwan", "810000": "Hong Kong", "820000": "Macau",
}

#: The phase-1 mainland provinces: 22 provinces + 5 autonomous regions +
#: 4 municipalities, in the National Bureau of Statistics order.
MAINLAND_PROVINCES = (
    "110000", "120000", "130000", "140000", "150000", "210000", "220000", "230000",
    "310000", "320000", "330000", "340000", "350000", "360000", "370000", "410000",
    "420000", "430000", "440000", "450000", "460000", "500000", "510000", "520000",
    "530000", "540000", "610000", "620000", "630000", "640000", "650000",
)

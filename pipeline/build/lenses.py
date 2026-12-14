"""lenses.json — the 23 China map lenses, as data.

A lens is a per-hex overlay: the same colours the map draws, the same legend,
the same tooltip number, the same ranking in the city panel. Which statistic a
lens shows, in which unit, with which colours, is decided by
`pipeline/config/civ_mapping.json` — not by this file and not by the browser.
Change the config and the map changes.

How the values reach the hexes:

* Statistics are published per province (省/直辖市). Every hex of a province
  therefore shows that province's figure. A figure nobody has published stays
  `null`, and the hex is drawn in the "no data" colour instead of a made-up one.
* The terrain lens reads the elevation of the hex itself.
* The population lens reads the hex's own gridded population (WorldPop), so the
  map shows where people actually live rather than the province's average.

The colour scale spans the 2nd–98th percentile of the hexes that have a value,
so a single outlier province cannot flatten the whole map; the legend says so.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.stats import (
    canonical,
    load_config,
    merge_bulletins,
    merge_ministry,
    merge_newer,
)
from ..core.store import load_interim, write_web

REQUIRES = [
    "_world",
    "china_admin",
    "mot_ports",
    "province_bulletins",
    "caac_airports",
    "water_bulletin",
]
PRODUCES = ["lenses.json"]

DOMAIN_NOTE = " 颜色覆盖有值格子的第 2–98 百分位，超出区间的按端点颜色绘制。"

# The terrain lens is not a statistic: it reads the hex's own elevation.
ELEVATION_LENSES = {"terrain"}

#: Lenses that read a grid instead of a province statistic.  The source id says
#: which grid: "worldpop" is the gridded population (WorldPop), aggregated onto
#: the hexes by build/world.py.  Every other lens shows the province's own
#: published figure.
GRID_SOURCES = {"worldpop"}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward.

    On a log scale only positive values count: zero and negative values have no
    place on a logarithmic ramp.
    """
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo = vals[int(0.02 * (len(vals) - 1))]
    hi = vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def year_note(years: list[int]) -> tuple[int | None, str]:
    """这一层画的是哪一年的数，写成一句话。

    省份的统计年份不一定相同：有的省还没公布今年的数据，那一格画的就是去年的。
    图例要把这件事写出来——不然读者会把 2024 与 2025 的数当成同一年比。

    返回 (最新年份, 给人看的一句话)。years 是**有这一项数据的那些省**的统计年份。
    """
    if not years:
        return None, ""
    counts = Counter(years)
    latest = max(counts)
    if len(counts) == 1:
        return latest, f"{len(years)} 个省有这一项，都是 {latest} 年的数据"
    parts = "，".join(f"{counts[y]} 个是 {y} 年的" for y in sorted(counts, reverse=True))
    return latest, f"{len(years)} 个省有这一项：{parts}"


def build() -> None:
    world = load_interim("_world")
    mapping = load_config("civ_mapping")
    prov_stats = load_config("provinces")  # {"<adcode>": {metric: record}}
    # 图层画的数要与省档案里的数是同一批：省档案是「人工转录 + 挖掘结果」合并出来的，
    # 图层也用同一套合并——否则「城镇新增就业」这类只存在于挖掘结果里的指标会画不出来。
    # 合并口径与 build/provinces.py 是**同一个函数** merge_bulletins：新年份顶掉旧年份，
    # 公路/铁路里程仍用年鉴的分省口径（不采公报里的数）。
    # （原先这里用的是 merge_missing——只填空缺，于是图层停在 config 里的旧年份，
    #  省档案却已经是新年份，图与档案差了一年。）
    bulletins = load_interim("province_bulletins").get("records", {}).get("province", {})
    for code, row in prov_stats.items():
        extra = bulletins.get(code)
        if extra:
            merge_bulletins(row, extra)

    # 港口货物吞吐量：交通运输部《2025年港口货物、集装箱吞吐量》逐省的主要港口
    # 口径。这一项与 build/provinces.py 走的是同一套合并（merge_newer），
    # 省档案与图层因此是同一批数——原先这里根本没并它，图上只有 14 个省有港口
    # 这一层，档案里却有 21 个，两边的数还各是各的口径。
    admin = load_interim("china_admin")
    meta = {r["code"]: r for r in admin["regions"]}
    ports = load_interim("mot_ports").get("records", {}).get("province", {})
    for code, row in prov_stats.items():
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        rec = ports.get(name)
        if rec:
            merge_newer(row, rec)

    # 水资源总量：水利部《中国水资源公报2025》表6，31 个省齐全，全国统一口径。
    # 与 build/provinces.py 走同一套合并（merge_newer），所以图与档案是同一批数。
    water = load_interim("water_bulletin").get("records", {}).get("province", {})
    for code, row in prov_stats.items():
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        rec = water.get(name)
        if rec:
            merge_newer(row, rec)

    # 机场旅客吞吐量：民航局排名表里逐个机场的数按省加总（口径全国一个样）。
    # 合并口径与 build/provinces.py 一样是 merge_ministry——**同年也顶掉**：
    # 31 个省统一用民航局这一份，13 个省公报自己报的那个数接在注记里。
    airport_totals = load_interim("caac_airports").get("province_totals", {})
    for code, row in prov_stats.items():
        rec = airport_totals.get(code)
        if rec:
            merge_ministry(row, {"airport_passengers": rec}, "民航局那一份")

    # 有效发明专利：国家知识产权局《2025知识产权统计年报》表3-2 的分省表。
    # 与 build/provinces.py 走同一套合并（merge_ministry）——少了这一段，图上
    # 的科技层会少 12 个省，而省档案里那 12 个省是有数的：图与档案不是同一批数。
    # 同年也顶掉：31 个省统一用年报表这一份（精确到件），各省公报自己报的数
    # 接在注记里。
    patents = load_interim("cnipa_patents").get("records", {})
    for code, row in prov_stats.items():
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        rec = patents.get(name)
        if rec:
            merge_ministry(row, rec, "知识产权局那一份")

    owner = world["owner"]
    provinces = world["provinces"]
    size = len(owner)

    # The value each province contributes, per metric.
    metrics = {L["metric"] for L in mapping["lenses"] if L.get("metric")}
    prov_value: dict[str, dict[str, float | None]] = {}
    # 每个省每个指标的统计年份：图例要写明这一层画的是哪一年的数。
    prov_year: dict[str, dict[str, int | None]] = {}
    for code in provinces:
        row = prov_stats.get(code, {})
        prov_value[code] = {m: canonical(row, m)[0] for m in metrics}
        prov_year[code] = {
            m: (row.get(m) or {}).get("year") if isinstance(row.get(m), dict) else None
            for m in metrics
        }

    lenses = []
    for L in mapping["lenses"]:
        key = L["key"]
        source = L.get("source", "china_statistics")
        if key in ELEVATION_LENSES:
            # The terrain lens reads the hex's own elevation — but only on Chinese
            # ground: a lens value outside the country would be a number the map has
            # no place for.
            values = [world["elev"][i] if owner[i] >= 0 else None for i in range(size)]
            source = "elevation"
        elif source in GRID_SOURCES:
            # The population lens reads the hex's own gridded population (WorldPop),
            # not the province's published figure spread over all its hexes.  The
            # units already match the canonical one (万人), and a hex without a
            # single grid node stays null: that is "not obtained", not zero.
            values = [world["pop"][i] if owner[i] >= 0 else None for i in range(size)]
        else:
            metric = L["metric"]
            values = [None] * size
            for i, p in enumerate(owner):
                if p < 0:
                    continue
                v = prov_value[provinces[p]].get(metric)
                values[i] = v

        scale = L.get("scale", "linear")
        domain = percentile_domain(values, scale == "log")
        if domain is None and key == "terrain":
            domain = [0, 3000]

        lens = {
            "id": key,
            "group": L.get("group", "population"),
            "name": L["label"],
            # 这个图层画的是哪个指标。浏览器要知道它，才能说准按钮上写什么——
            # 一个指标的「在地图上着色」按钮，写的必须是这个图层真正的指标。
            "metric": L.get("metric"),
            "icon": L.get("icon"),
            "emoji": L.get("emoji"),
            "unit": L.get("unit"),
            "format": L.get("format", "float"),
            "scale": scale,
            "higher_is": L.get("higher_is", "more"),
            "ramp": L.get("ramp"),
            "source": source,
            "description": (L.get("description") or "") + DOMAIN_NOTE,
            "values": values,
        }
        if domain:
            lens["domain"] = domain
        # 这一层的数据是哪一年的：省份的统计年份可能不同（旧年份的是上一年的数）。
        # 格级图层（人口/地形）不是逐年统计，没有年份可言。
        if L.get("metric"):
            yrs = [
                y
                for y in (prov_year.get(code, {}).get(L["metric"]) for code in provinces)
                if isinstance(y, int)
            ]
            latest, note = year_note(yrs)
            if latest is not None:
                lens["year"] = latest
                lens["year_note"] = note
        lenses.append(lens)

    years = set()
    for code in provinces:
        for m, rec in (prov_stats.get(code) or {}).items():
            if isinstance(rec, dict) and rec.get("year"):
                years.add(rec["year"])
    vintage = str(max(years)) if years else None

    write_web("lenses.json", {"vintage": vintage, "groups": mapping.get("groups", []), "lenses": lenses})

    empty = [l["id"] for l in lenses if not any(v is not None for v in l["values"])]
    print(
        f"    {len(lenses)} lenses"
        + (f"; with no data yet: {', '.join(empty)}" if empty else "")
    )


if __name__ == "__main__":
    build()

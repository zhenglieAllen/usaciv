"""cities.json — the 20 first-batch Chinese cities, on the hex map.

A city is placed at the centroid of its own administrative geometry (the one
fetched by `pipeline/sources/china_admin.py`), projected into map km and
snapped to the hex that contains it. The centroid is not hand-written here, so
the banner lands on the city without anybody tuning a coordinate by hand.

Every statistic on a city carries its unit, its statistical year and its
source. A metric that was not obtained is `null` — never 0, never a guess.
The figures come from `pipeline/config/cities.json`, a hand-checked file that
records the 《国民经济和社会发展统计公报》 each number was read from.

Fields the browser expects keep their USACiv names (`states`, `yields`,
`gdp_by_industry`, …) so that the whole front end works unchanged; what
changed is what is inside them: Chinese provinces, Chinese industries, Chinese
units.
"""

from __future__ import annotations

from ..core import gaps, provenance
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.specialization import specialize
from ..core.stats import (
    CITY_NOT_COMPARABLE,
    METRIC_LABELS,
    METRICS,
    canonical,
    canonical_record,
    load_config,
    merge_missing,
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
    "history_bulletins",
    "cnipa_patents",
]
PRODUCES = ["cities.json"]

# The Civilization attributes a city reports on, and the statistic behind each.
# The order matches the nation's yield board so the two can be compared.
CITY_YIELDS = [
    ("population", "population"),
    ("gold", "gdp"),
    ("production", "gdp_secondary"),
    ("science", "patents"),
    ("culture", "gdp_tertiary_culture"),
    ("tourism", "tourism_revenue"),
    ("food", "grain_output"),
    ("energy", "electricity"),
    ("campus", "universities"),
    ("trade", "port_throughput"),
    ("connectivity", "railway_km"),
    ("ecology", "forest_cover"),
]

#: 城市那一层的「能源产出」先用哪一格，没有再退到哪一格。
#:
#: 省那一层是全社会发电量（《中国统计年鉴2025》表9-19，全国一把尺子）。城市
#: 这一层全国没有「分市全社会发电量」这张表：国家统计局的分市库有发电量，
#: 但国家统计局的分市年度库没有发电量这一项（老接口 easyquery.htm 已下线，
#: 新平台「主要城市年度数据」可免登录取数，39 个指标里没有发电量）；《中国城市统计年鉴》城市篇
#: 只有「全社会用电量」；省统计年鉴里城市级的电力数据是各市电力消费量
#: （用电量），发电量只到全省或单个电厂。所以城市只有本市公报自己报的那个
#: 数，口径多半是规模以上工业——它与年鉴那一把尺子不是一回事。
#:
#: 于是：先用 `electricity`（全社会，有就填），没有就退到 `electricity_local`
#: （本市公报口径）。退回来的那些，格子上要写明用的是哪把尺子，排名也只在
#: 同一把尺子、同一时点的城市之间进行。
#:
#: 全国只有一个省给得出**分市**的全社会发电量：内蒙古统计年鉴表19-35 按盟市
#: 列出发电量，表注明说发电量列统计范围为全部工业企业（12 个盟市相加 8344.01
#: = 年鉴表9-19 内蒙古全社会 8344.00）。所以呼和浩特那一格用的是全国一把
#: 尺子，其余城市退到本市公报那一把。
ENERGY_FALLBACK = "electricity_local"

#: 城市那一层的「旅游产出」先用哪一格，没有再退到哪一格。
#:
#: 旅游收入**有两个口径**：全口径（含入境游客的花费）与国内口径（只算国内
#: 游客那一半）。城市档案把两个口径**分成两格**（与省档案同一套做法）：
#: `tourism_revenue` 是全口径，`tourism_revenue_domestic` 是国内口径。
#:
#: 于是：先用 `tourism_revenue`（全口径，有就填），没有再退到
#: `tourism_revenue_domestic`（国内口径）。退回来的那些（天津、沈阳、合肥…）
#: 格子上要写明用的是哪一口径，排名也只在**同一口径、同一时点**的城市之间
#: 进行——把两个口径排成一条线，名次是假的（深圳报的是国内口径 2356.70 亿元，
#: 它的实际数还多四分之一）。
TOURISM_FALLBACK = "tourism_revenue_domestic"


def _norm(name: str) -> str:
    """A city name without its 市/区/县 suffix, for tolerant lookups."""
    return name.rstrip("市辖区县")


def _lookup(stats: dict, code: str, name: str, full: str) -> dict:
    """The statistics row for a city, found by adcode or by name."""
    for key in (code, full, name, _norm(full), _norm(name)):
        row = stats.get(key)
        if isinstance(row, dict):
            return row
    # A file that nests rows under "cities" instead of flat.
    nested = stats.get("cities")
    if isinstance(nested, dict):
        for key in (code, full, name, _norm(full), _norm(name)):
            row = nested.get(key)
            if isinstance(row, dict):
                return row
    return {}


def _land_cell(grid: HexGrid, world: dict, cell: int) -> int:
    """The cell itself if it is Chinese land, else the nearest such cell within three rings.

    "Chinese land" means a cell owned by a province: the sea, a lake and a
    neighbour's territory all do not count, so a city whose administrative centre
    sits in a bay moves to the nearest hex that is actually Chinese ground.
    """
    if cell >= 0 and world["owner"][cell] >= 0:
        return cell
    for radius in range(1, 4):
        seen = {cell}
        frontier = [cell] if cell >= 0 else []
        for _ in range(radius):
            nxt = []
            for c in frontier:
                for n in grid.neighbours(c):
                    if n not in seen:
                        seen.add(n)
                        nxt.append(n)
                        if world["owner"][n] >= 0:
                            return n
            frontier = nxt
    return cell


def build() -> None:
    world = load_interim("_world")
    admin = load_interim("china_admin")
    roster = load_config("city_roster").get("cities", [])
    stats = load_config("cities")
    # 本轮刷新的年份：用来分「机器读出」与「沿用旧值」。
    vintage = provenance.vintage()
    # 往年那批公报读出来的数（历年时间轴的数据源）。
    hist_city = load_interim("history_bulletins").get("records", {}).get("city", {})

    # 港口货物吞吐量：交通运输部《2025年港口货物、集装箱吞吐量》里逐行列出的
    # 主要港口。直辖市在表里是省一级的行，地级市是缩进的港口行，两边分开取。
    # 只补 config 里没有的城市——已经人工核对过的数字不覆盖。
    mot = load_interim("mot_ports").get("records", {})
    for entry in roster:
        row = _lookup(stats, entry["code"], entry["name"], entry.get("full") or entry["name"])
        if not row:
            row = stats.setdefault(entry["code"], {})
        group = "province" if entry.get("level") == "municipality" else "port"
        merge_missing(row, mot.get(group, {}).get(entry["name"], {}))

    # 统计公报正文里明写的交通与生态指标（铁路/高速铁路/公路里程、森林覆盖率、
    # 水资源总量）。数字是从该市自己的公报正文里读出来的，附了原文。
    # 只补 config 里没有的字段——已经人工核对过的数字不覆盖。
    bulletins = load_interim("province_bulletins").get("records", {}).get("city", {})
    for entry in roster:
        row = _lookup(stats, entry["code"], entry["name"], entry.get("full") or entry["name"])
        if not row:
            row = stats.setdefault(entry["code"], {})
        merge_newer(row, bulletins.get(entry["code"], {}))

    # 机场旅客吞吐量：民航局《全国民用运输机场吞吐量排名》里每个机场一个数，
    # 一座城市的几个机场加起来就是这座城市的机场旅客吞吐量——与各省的合计
    # 同一把尺子。城市公报里那一项的口径并不统一（宁波写的是「民航客运
    # 量」，广州、深圳写的是运输方式表里的「民航」一行），所以这一项统一
    # 取自民航局。它比 config 里人工转录的 2024 年数新，因此覆盖之。
    caac = load_interim("caac_airports").get("city_totals", {})
    for entry in roster:
        row = _lookup(stats, entry["code"], entry["name"], entry.get("full") or entry["name"])
        if not row:
            row = stats.setdefault(entry["code"], {})
        merge_newer(row, {"airport_passengers": caac[entry["code"]]} if entry["code"] in caac else {})

    # 有效发明专利：国家知识产权局《2025知识产权统计年报》表3-2「分地区国内
    # 发明专利有效量」。那张表里有 15 个计划单列市与重点城市——广州、长春、
    # 武汉、南京、杭州、西安、济南、沈阳、成都、大连、厦门、哈尔滨、深圳、
    # 青岛、宁波——加上四个直辖市，是唯一一份官方的分市专利数。
    #
    # 合并用 merge_ministry（与省那一层同一套）：**同年也顶掉**。这一项原先是
    # 「本市公报自己报的数」与「知识产权局那一份」混在一层里——读者点开一座城
    # 看到的出处与另一座不同。图上一个颜色底下两套来源，不能这样。
    # 本市公报自己报的数不丢：它接在这一格的注记里。
    #
    # **两个官方数对得上时没什么可说的，对不上时才是问题**：西安本市市场监管
    # 局报 124675 件、知识产权局报 126494 件，差 1.46%（两个数都是精确值，
    # 那不是四舍五入）——这样的城市另设一格 `patents_local`，两个数并排摆
    # 出来，注记写明差多少（见 `core/stats.py` 里那一格与
    # `known_gaps.json` 的理由）。
    cnipa = load_interim("cnipa_patents").get("records", {})
    for entry in roster:
        row = _lookup(stats, entry["code"], entry["name"], entry.get("full") or entry["name"])
        if not row:
            row = stats.setdefault(entry["code"], {})
        merge_ministry(row, cnipa.get(entry["name"], {}), "知识产权局那一份", scope="市")
        # 并排的那一格在这儿：**两个官方数差得看得见**（超过 1%，那不是四舍五入
        # 的零头）时，注记里那句「两个出处给的是同一件事」就是假的，得指出去——
        # 另一个数在旁边的「有效发明专利（本市公报）」那一行里。
        local = row.get("patents_local")
        main = row.get("patents")
        if (
            isinstance(local, dict)
            and local.get("value") is not None
            and isinstance(main, dict)
            and main.get("value") is not None
        ):
            label = METRIC_LABELS.get("patents_local", "本市公报")
            note = (main.get("note") or "").rstrip()
            if note.endswith("】"):
                note = (
                    note[:-1]
                    + f"另一个数并排摆在旁边的「{label}」那一行里，两个数都摆着，"
                    + "不替读者挑一个。】"
                )
                main["note"] = note

    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    regions = {r["code"]: r for r in admin["regions"]}

    # Province index → the province's abbreviation (the browser's "state" field).
    # The browser matches `city.states` against `world.json states[].abbr`, so this
    # must be the abbreviation ("京"), not the short name ("北京").
    prov_short = {}
    for i, code in enumerate(world["provinces"]):
        rec = regions.get(code, {})
        prov_short[i] = rec.get("abbr") or rec.get("short") or rec.get("name") or code

    # Prefecture index → code, and code → the hexes that belong to it.
    pref_code = world["prefectures"]
    by_pref: dict[str, list[int]] = {}
    for i, pref in enumerate(world["prefecture"]):
        if pref < 0:
            continue
        code = pref_code[pref]
        by_pref.setdefault(code, []).append(i)

    cities = []
    for entry in roster:
        code = entry["code"]
        name = entry["name"]
        full = entry.get("full") or name
        region = regions.get(code, {})
        lonlat = region.get("centroid") or region.get("center")
        if not lonlat:
            print(f"    ! {name}: no geometry in china_admin, skipped")
            continue
        x, y = proj(lonlat[0], lonlat[1])
        cell = _land_cell(grid, world, grid.cell_at(x, y))

        row = _lookup(stats, code, name, full)
        metrics = {}
        for key, mrec in row.items():
            if not isinstance(mrec, dict) or "value" not in mrec:
                continue
            metrics[key] = provenance.attach(
                canonical_record(row, key), vintage,
                manual=gaps.is_manual_document("cities", code),
            )

        yields = {}
        # 这一格产出用的是哪个指标、哪一年：发电量可能是全社会（年鉴），也
        # 可能是本市公报自己报的数（多半规上），两把尺子，不能排在一起比。
        yield_source = {}
        yield_group = {}
        yield_notes = {}
        for yield_key, metric in CITY_YIELDS:
            v, _u = canonical(row, metric)
            if yield_key == "energy":
                if v is None:
                    v, _u = canonical(row, ENERGY_FALLBACK)
                    if v is not None:
                        yield_source[yield_key] = ENERGY_FALLBACK
                else:
                    yield_source[yield_key] = metric
                if v is not None:
                    rec = metrics.get(yield_source[yield_key]) or {}
                    caliber = rec.get("caliber") or "本市公报自己报的那个数"
                    year = rec.get("year")
                    yield_group[yield_key] = (yield_source[yield_key], year)
                    if yield_source[yield_key] == "electricity":
                        # 全国一把尺子的那一格：与省那一层同一把尺子、同一时点，
                        # 可以直接比（全国只有内蒙古的年鉴给得出分市的这个口径）。
                        yield_notes[yield_key] = (
                            f"本市发电量 {v:,.2f} 亿千瓦时（"
                            + (f"{year} 年，" if year else "")
                            + f"{caliber}）——与省那一层是同一把尺子"
                            "（全社会发电量），可以直接比。"
                        )
                    else:
                        yield_notes[yield_key] = (
                            f"本市发电量 {v:,.2f} 亿千瓦时（"
                            + (f"{year} 年，" if year else "")
                            + f"{caliber}）。省那一层是全社会发电量"
                            "（《中国统计年鉴2025》表9-19，2024 年）——两把尺子，不能直接比。"
                        )
            if yield_key == "tourism":
                # 旅游收入有**两个口径**：全口径（含入境游客的花费）与「国内旅
                # 游收入」（只有国内那一半）。上海报的是国内 5666.81 亿元、国
                # 际另记 148.35 亿美元；深圳报的是国内 2356.70 亿元、外汇
                # 110.67 亿美元——**把这两类排在一条线上，名次是假的**（深圳的
                # 实际数比它报的国内口径多约四分之一）。
                #
                # 所以这一项先用全口径那一格（`tourism_revenue`），没有再退到
                # 国内口径那一格（`tourism_revenue_domestic`）——退回来的那些城
                # 市，格子与名次都要写明是哪一口径。
                #
                # 分组键是 `(指标, 年份, 口径)`——年份留在第 1 位，后面那段
                # 「这一格画的是哪一年的数」按 `yield_group[1]` 取年份。
                if v is None:
                    v, _u = canonical(row, TOURISM_FALLBACK)
                    if v is not None:
                        yield_source[yield_key] = TOURISM_FALLBACK
                else:
                    yield_source[yield_key] = metric
                if v is not None:
                    rec = metrics.get(yield_source[yield_key]) or {}
                    year = rec.get("year")
                    domestic = yield_source[yield_key] == TOURISM_FALLBACK
                    caliber = "国内口径" if domestic else "全口径"
                    yield_group[yield_key] = (yield_source[yield_key], year, caliber)
                    if domestic:
                        yield_notes[yield_key] = (
                            f"本市旅游收入 {v:,.2f} 亿元（"
                            + (f"{year} 年，" if year else "")
                            + "**国内口径**：只算国内游客的花费，不含入境"
                            "——本市没发布过全口径的数；名次只在同一口径的城市里排。"
                        )
                    else:
                        yield_notes[yield_key] = (
                            f"本市旅游收入 {v:,.2f} 亿元（"
                            + (f"{year} 年，" if year else "")
                            + "全口径：含入境游客的花费）——只报国内口径的城市"
                            "（天津、沈阳、合肥…）在另一组里，名次不与它们混排。"
                        )
            yields[yield_key] = v
            if v is not None and yield_key not in yield_group:
                # 排名的分组键：**同一把尺子、同一时点**。
                #
                # 这一层原先是「全部城市排一条线」——合肥的高校数停在 2024 年、
                # 长沙的粮食停在 2024 年、天津的旅游停在 2024 年，混着年份的
                # 名次是假的。发电量那一条早就是分组排的（它有两种口径），其余
                # 十一条一直不是。分组键在这里补齐，闸门（check.py）按同一套
                # 规则验。
                rec = metrics.get(metric) or {}
                yield_group[yield_key] = (metric, rec.get("year"))
            if yield_key == "campus" and v is not None:
                # 城市这一层的普通高等学校数是本市公报自己报的那个数（自己的
                # 口径、自己的年份）；省那一层用的是年鉴表21-15（全国一把尺子，
                # 2024 年）。两把尺子，不能直接比——说明写在这里，构建时算好，
                # 前端只负责显示。
                rec = metrics.get("universities") or {}
                year = rec.get("year")
                yield_notes[yield_key] = (
                    f"本市普通高等学校 {v:.0f} 所（"
                    + (f"{year} 年，" if year else "")
                    + "本市公报自己报的口径）。省那一层是《中国统计年鉴2025》"
                    "表21-15（2024 年，31 个省同一把尺子）——两把尺子，不能直接比。"
                )
            if yield_key == "ecology" and v is not None:
                # 城市这一层的森林覆盖率是本市公报自己报的那个数（自己的口径、
                # 自己的时点）；省那一层用的是第九次全国森林资源清查（全国一把
                # 尺子，2018 年）。两把尺子，不能直接比——说明写在这里，构建时
                # 算好，前端只负责显示。
                rec = metrics.get("forest_cover") or {}
                year = rec.get("year")
                yield_notes[yield_key] = (
                    f"本市森林覆盖率 {v:.2f}%（"
                    + (f"{year} 年，" if year else "")
                    + "本市公报自己报的口径）。省那一层是第九次全国森林资源清查"
                    "（《中国统计年鉴2025》表8-21，2018 年）——两把尺子，不能直接比。"
                )
            if yield_key == "culture" and v is not None:
                # 文化产业增加值：各省报的范围就不同（广东报「文化及相关产业
                # 增加值」、宁夏报「文化产业增加值」），全国也没有分地区这张表
                # （《中国统计年鉴2025》表23-29 给的是规模以上文化及相关产业的
                # **法人单位数**，不是增加值）。所以这一项不出名次——说明写在
                # 这里，构建时算好，前端只负责显示。
                rec = metrics.get("gdp_tertiary_culture") or {}
                year = rec.get("year")
                yield_notes[yield_key] = (
                    f"本市文化产业增加值 {v:,.2f} 亿元（"
                    + (f"{year} 年，" if year else "")
                    + "本市公报自己报的口径）。各省报的范围就不同——广东报的是"
                    "「文化及相关产业增加值」，宁夏报的是「文化产业增加值」，"
                    "全国也没有分地区的文化产业增加值表。**这一项不排名**："
                    "口径不同，排先后是假的。"
                )

        pop, _ = canonical(row, "population")
        gdp, _ = canonical(row, "gdp")
        # 历年常住人口：往年那批公报里读出来的（history_bulletins 的中间文件），
        # 加上档案里复核过的今年那个。城市详情面板里那条小折线画的就是它。
        pop_series: dict[str, float] = {}
        for year, metrics_by_year in (hist_city.get(code) or {}).items():
            rec = metrics_by_year.get("population")
            if isinstance(rec, dict) and rec.get("value") is not None:
                pop_series[str(int(year))] = rec["value"]
        pop_rec = metrics.get("population") or {}
        if pop_rec.get("value") is not None and isinstance(pop_rec.get("year"), int):
            pop_series[str(pop_rec["year"])] = pop_rec["value"]
        pop_rec = metrics.get("population") or {}
        gdp_rec = metrics.get("gdp") or {}

        # The city's footprint: the hexes of its own prefecture (地级行政区). A
        # prefecture smaller than one hex (深圳, 中山 …) owns no hex at all; such a
        # city keeps the hex it stands on. It never falls back to the whole province —
        # that would paint the province as the city.
        footprint = set(by_pref.get(code, []))
        footprint.add(cell)
        footprint = sorted(footprint)
        prefectures_of = sorted(
            {pref_code[world["prefecture"][c]] for c in footprint if world["prefecture"][c] >= 0}
        )

        prov_index = world["provinces"].index(entry["province"]) if entry["province"] in world["provinces"] else -1
        cities.append(
            {
                "id": code,
                "code": code,
                "name": name,
                "full": full,
                "level": entry.get("level", "prefecture"),
                "cell": cell,
                "capital": bool(entry.get("capital")),
                "population": pop,
                "population_unit": pop_rec.get("unit"),
                "population_year": pop_rec.get("year"),
                "gdp": gdp,
                "gdp_unit": gdp_rec.get("unit"),
                "gdp_year": gdp_rec.get("year"),
                "gdp_per_capita": canonical(row, "gdp_per_capita")[0],
                # The browser's "states" field: the province this city sits in.
                "states": [prov_short[prov_index]] if prov_index >= 0 else [],
                "province": entry["province"],
                "metro": False,
                "footprint": footprint,
                "counties": prefectures_of,
                "yields": yields,
                # 这一格产出用的是哪把尺子（发电量有两把）、以及写好的说明。
                "yield_source": yield_source,
                "yield_group": {k: list(v) for k, v in yield_group.items()},
                "yield_notes": yield_notes,
                "jobs": {},
                "employed": None,
                "gdp_by_industry": {
                    "primary": canonical(row, "gdp_primary")[0],
                    "secondary": canonical(row, "gdp_secondary")[0],
                    "tertiary": canonical(row, "gdp_tertiary")[0],
                },
                "growth": None,
                "growth_years": None,
                "median_income": canonical(row, "per_capita_income")[0],
                "median_rent": None,
                "home_value": None,
                "rent_burden": None,
                "unemployment": None,
                "pop_series": pop_series,
                "peers": [],
                "ranks": {},
                # The full records: value, unit, statistical year, source, url.
                "metrics": metrics,
                # 这座城市这一批数的小结：面板底部那一行（构建时算好的句子）。
                "ledger": provenance.summarize(metrics),
                # 缺的那些指标为什么缺：页面上写「未获取：原因」。
                "gaps": gaps.missing_gaps(
                    "cities", code, row, vintage, gaps.not_applicable_for("cities", code)
                ),
                # 有些格子空着是因为这一项对这座城市**本来就没有**（内陆城市
                # 没有列入全国主要港口）——跟「没取到数」分开标。
                "na": gaps.not_applicable_for("cities", code),
                "lonlat": [round(lonlat[0], 5), round(lonlat[1], 5)],
            }
        )

    # 名次：只在**同一把尺子、同一时点**的城市之间排。
    #
    # 这一层原先是「有数的城市排一条线」——合肥的高校数停在 2024 年、长沙的
    # 粮食停在 2024 年、天津的旅游停在 2024 年，混着年份的名次是假的。发电量
    # 那一条早就是分组排的（它有两种口径：全社会与本市公报），其余十一条一直
    # 不是。分组键在上面算好了（`yield_group`），闸门（check.py）按同一套规则
    # 验——原先那条「分组」只对发电量生效，是两边规则不一致造成的。
    #
    # 组里只有一座时不给名次：没有可比的对手，名次是空的。
    for yield_key, _metric in CITY_YIELDS:
        if yield_key in CITY_NOT_COMPARABLE:
            # 各省各报各的指标，排先后是假的——只出值与说明，不出名次。
            # 说明写在 yield_notes 里（构建时算好，前端只负责显示）。
            continue
        groups: dict = {}
        for c in cities:
            if c["yields"].get(yield_key) is None:
                continue
            key = tuple((c.get("yield_group") or {}).get(yield_key) or ())
            groups.setdefault(key, []).append(c)
        for group in groups.values():
            if len(group) < 2:
                continue
            group.sort(key=lambda c: c["yields"][yield_key], reverse=True)
            for i, c in enumerate(group):
                c["ranks"][yield_key] = {
                    "rank": i + 1,
                    "value": c["yields"][yield_key],
                    "of": len(group),
                }

    # 这一格画的是哪一年的数，写成一句话。
    #
    # 省那一层有 lenses 的 year_note（「17 个省有这一项：13 个是 2025 年的，
    # 4 个是 2024 年的」）。城市这一层没有图层对象——那 9 个产出是每座
    # 城市一张卡片——所以这句话挂在**年份不是最新的那几座城市**的卡片上：
    # 读者看见「粮食 213.49 万吨」时，得知道它是 2024 年的数，别的城市是
    # 2025 年的。原有的说明（哪把尺子）不动，年份这句接在后面。
    #
    # 统计**按同一把尺子、同一口径**的那几座城（分组键去掉年份就是它们的
    # 「同类」）：旅游收入有两个口径，拿全口径的城市去数「有几座是 2025 年的」
    # 是在数另一件事。
    for yield_key, _metric in CITY_YIELDS:
        peers: dict[tuple, list[int]] = {}
        for c in cities:
            if c["yields"].get(yield_key) is None:
                continue
            group = (c.get("yield_group") or {}).get(yield_key) or ()
            if len(group) < 2:
                continue
            # 分组键是 `[指标, 年份, 口径]`——去掉**年份**那一项就是「同类」。
            peers.setdefault((group[0], *group[2:]), []).append(group[1])
        for key, years in peers.items():
            years = [y for y in years if isinstance(y, int)]
            if not years:
                continue
            newest = max(years)
            older = len(years) - sum(1 for y in years if y == newest)
            if not older:
                continue  # 全是同一年，不用说
            for c in cities:
                group = (c.get("yield_group") or {}).get(yield_key) or ()
                if len(group) < 2 or (group[0], *group[2:]) != key:
                    continue
                if not isinstance(group[1], int) or group[1] == newest:
                    continue
                sentence = (
                    f"这一格是 {group[1]} 年的数——同一把尺子、同一口径的那 "
                    f"{len(years)} 座城市里，有 {len(years) - older} 座是 {newest} 年的。"
                )
                note = (c.get("yield_notes") or {}).get(yield_key)
                c.setdefault("yield_notes", {})[yield_key] = f"{note} {sentence}" if note else sentence

    # Nearest peers by population (the browser shows them as "similar cities").
    pops = [c for c in cities if c["population"] is not None]
    for c in cities:
        if c["population"] is None:
            continue
        others = sorted(
            (o for o in pops if o["id"] != c["id"]),
            key=lambda o: abs(o["population"] - c["population"]),
        )[:5]
        c["peers"] = [o["id"] for o in others]

    # The city's character, computed from its numbers by the rules in
    # pipeline/config/specialization.json — never written by hand, and never
    # invented: a rule whose data is missing simply does not match.
    spec_cfg = load_config("specialization")
    spec = specialize(
        [
            (r["code"], {m: canonical(_lookup(stats, r["code"], r["name"], r.get("full") or r["name"]), m)[0] for m in METRICS})
            for r in roster
        ],
        spec_cfg,
        scope="city",
    )
    for c in cities:
        c["specialization"] = spec.get(c["id"], {"labels": [], "primary": None})

    cities.sort(key=lambda c: (-(c["population"] or 0), c["id"]))
    write_web("cities.json", cities)

    with_pop = sum(1 for c in cities if c["population"] is not None)
    with_gdp = sum(1 for c in cities if c["gdp"] is not None)
    print(
        f"    {len(cities)} cities; population on {with_pop}/{len(cities)}, GDP on {with_gdp}/{len(cities)}"
        + ("" if with_pop == len(cities) else f"; {len(cities) - with_pop} without population (shown as 未获取)")
    )


if __name__ == "__main__":
    build()

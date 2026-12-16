"""Provinces: the province-level profile and the label anchor on the hex map.

The label anchor is the province's "pole of inaccessibility" on the hex map (the
hex farthest from the border, by hex steps, or one nearly as deep that fits a
bigger name), turned along the province's long axis when that helps, and sized
to fit the run of the province's own hexes through the anchor.  It is the same
algorithm the US pipeline uses for states, over the same hex grid.

The economic and demographic fields start out as `null` here and are filled in
by the statistics sources once they are wired up (see DATA_SOURCE_PLAN.md).
`null` means "not measured yet" — it is never a stand-in for zero.
"""

from __future__ import annotations

import math
from collections import deque

from ..core import gaps, provenance
from ..core.hexgrid import HexGrid
from ..core.specialization import specialize
from ..core.stats import (
    METRICS,
    canonical,
    canonical_record,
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
    "cnipa_patents",
]
PRODUCES = ["provinces.json", "states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0  # suggested font height range, map km

# Which statistic feeds which Civilization attribute. The same list the nation
# and the cities use, so a province, a city and the country can be compared.
YIELD_METRICS = [
    ("population", "population"),
    ("gold", "gdp"),
    ("production", "gdp_secondary"),
    ("science", "patents"),
    ("culture", "gdp_tertiary_culture"),
    ("tourism", "tourism_revenue"),
    ("food", "grain_output"),
    ("energy", "electricity"),
    # 「高校」这一格用**年鉴表21-15 的分省值**（2024 年，31 个省同一把尺子、
    # 同一时点，可以横向比），与地图上「普通高等学校数」图层画的是同一批数。
    # 各省公报自己报的那个数（16 个省 2025 年，口径各省不同——湖南的口径不含
    # 独立学院）另存一格，不混进这一格比。
    ("campus", "universities_yearbook"),
    ("trade", "port_throughput"),
    ("connectivity", "railway_km"),
    # 「生态」这一格用**第九次全国森林资源清查**的分省覆盖率（31 个省同一把
    # 尺子、同一时点，可以横向比），与地图上「森林覆盖」图层画的是同一批数
    # ——图层与档案必须是同一批数。各省公报自己报的那个现行值（口径与时点
    # 各省不同，只有 8 个省有）另存在 `forest_cover` 一格，不混进这一格比。
    ("ecology", "forest_cover_census"),
]

#: 公路里程与铁路营业里程**统一用年鉴的分省口径**，不采公报里的数。
#: `pipeline/config/provinces.json` 里逐条写着为什么：公报取整（「22.57 万
#: 公里」），年鉴给的是精确值；而且各省公报的铁路营业里程与年鉴的分省口径
#: 本来就不同（辽宁公报 6405 公里 vs 年鉴 6915 公里，江苏 4730.7 vs 4816，
#: 甘肃 5106.6 vs 5797）。若让公报的数按「新年份顶掉旧年份」顶上去，同一个
#: 图层里就会两种口径并存——这正是要防的口径冲突。年鉴 2026 未发布前，这
#: 两项各省都停在 2024 年底数，面板照实标年份。
#: 常量本身在 `core/stats.py`（YEARBOOK_CALIBER），合并口径是 `merge_bulletins`。


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for province index `s`, or None if it owns no hex.

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    # Multi-source BFS from the border hexes inward.
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    # Principal axis of the hex centres. Labels stay horizontal unless tilting them
    # along a clearly elongated province (at most 45°) allows a much bigger name.
    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # (-90°, 90°], clockwise on screen
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        """Distance (km) from (x, y) along (ux, uy) before leaving the province's hexes."""
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        """Font height (km) for a label centred on hex c at angle t: ~0.6 em per character
        over 90% of the local run through c, and no taller than 80% of the local breadth.
        The run is then re-measured along the label's top and bottom edges (twice), so the
        whole box, not just its centre line, stays inside the province."""
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / (0.6 * max(len(name), 4)))
            offsets = [0.0, h / 2, -h / 2]
        return h

    # Candidates: the pole of inaccessibility and hexes nearly as deep; pick the one (and angle)
    # that fits the biggest label, a tilted label only if it is 25% bigger than a flat one.
    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


def build() -> None:
    world = load_interim("_world")
    admin = load_interim("china_admin")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    meta = {r["code"]: r for r in admin["regions"]}
    stat = load_config("provinces")  # {"<adcode>": {metric: record}}
    # 本轮刷新的年份：用来分「机器读出」与「沿用旧值」。
    vintage = provenance.vintage()

    # 港口货物吞吐量：交通运输部《2025年港口货物、集装箱吞吐量》里逐省列出的
    # 主要港口口径。这一项全国一把尺子——各省公报报的是另一个口径（有的只
    # 报沿海港口、有的报全省所有港口），所以公报里的数不采信（见
    # core/stats.py 的 MINISTRY_CALIBER）。合并用 merge_newer：config 里那个数是
    # 人工核对过的、与交通部同口径的数，同年不动；等交通部出了新一年的表，
    # 新数顶上来。
    ports = load_interim("mot_ports").get("records", {}).get("province", {})
    for code in world["provinces"]:
        row = stat.setdefault(code, {})
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        merge_newer(row, ports.get(name, {}))

    # 水资源总量：水利部《中国水资源公报2025》表6「2025年省级行政区水资源
    # 总量」，31 个省齐全，全国统一口径。这一项也不采各省公报（浙江的公报报
    # 的是多年平均，不是那一年的数），所以同样走 merge_newer。
    water = load_interim("water_bulletin").get("records", {}).get("province", {})
    for code in world["provinces"]:
        row = stat.setdefault(code, {})
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        merge_newer(row, water.get(name, {}))

    # 有效发明专利：国家知识产权局《2025知识产权统计年报》表3-2「分地区国内
    # 发明专利有效量」，31 个省齐全，全国一把尺子——各省公报报的是同一件事
    # （北京公报说「年末拥有有效发明专利74.8万件」，表里是 748036 件，公报取整
    # 到万件）。
    #
    # 合并用 merge_ministry：**同年也顶掉**。这一项原先是「18 个省用公报的
    # 数、13 个省用年报表的数」——同一件事的两个出处混在一层里，读者点开一个
    # 省看到的出处与另一个省不同。31 个省统一用年报表这一份（精确到件），
    # 各省公报自己报的数接在注记里，读者看得见两个出处给的是同一个数。
    patents = load_interim("cnipa_patents").get("records", {})
    for code in world["provinces"]:
        row = stat.setdefault(code, {})
        name = meta.get(code, {}).get("short") or meta.get(code, {}).get("name") or ""
        merge_ministry(row, patents.get(name, {}), "知识产权局那一份")

    # 统计公报正文与表格里读出来的指标：交通、生态、科技、民生，以及人口、
    # 经济总量、产业结构这些原本只能人工转录的。数字是从该省自己的公报里
    # 读出来的，附了原文。
    # 口径是**逐指标**的：新年份的数字顶掉旧年份的，同一年的不动（config 里
    # 那个数是人核对过的），新公报没提到的指标留着旧数（连同它自己的年份，
    # 面板据此说明「本省这一项还是 2024 年的」）。
    bulletins = load_interim("province_bulletins").get("records", {}).get("province", {})
    for code in world["provinces"]:
        row = stat.setdefault(code, {})
        # 合并口径统一走 merge_bulletins：新年份顶掉旧年份，但公路/铁路里程
        # 一律用年鉴的分省口径，不采公报里的数。
        merge_bulletins(row, bulletins.get(code, {}))

    # 机场旅客吞吐量：中国民用航空局《全国民用运输机场吞吐量排名》里逐个机场
    # 的旅客吞吐量，按省加总，31 个省齐全，全国一把尺子。各省公报这一项的
    # 口径不统一（有的只给「民航客运量」，那是另一个口径），所以这一项统一
    # 用民航局的口径。
    #
    # 合并用 merge_ministry：**同年也顶掉**。这一项原先是「18 个省用民航局
    # 的数、13 个省用公报的数」——两个出处混在一层里。31 个省统一用民航局
    # 这一份（每个机场的数与全省合计都写在注记里），13 个省公报自己报的数
    # 接在后面。
    airport_totals = load_interim("caac_airports").get("province_totals", {})
    for code in world["provinces"]:
        rec = airport_totals.get(code)
        if rec:
            merge_ministry(stat.setdefault(code, {}), {"airport_passengers": rec}, "民航局那一份")

    provinces = []
    for i, code in enumerate(world["provinces"]):
        m = meta.get(code, {})
        row = stat.get(code, {})
        yields = {k: canonical(row, metric)[0] for k, metric in YIELD_METRICS}
        # 名次按「同一把尺子、同一时点」分组（和城市那一层一个做法）。
        #
        # 这一层原先是「有数的省排一条线」——**旅游收入那一格混着口径**：有的省
        # 报的是含入境游客的花费（全口径），有的报的是「国内旅游收入」（只是国
        # 内那一半），还有的停在 2024 年。混着排的名次是假的，所以它分成两格
        # （`tourism_revenue` 全口径、`tourism_revenue_domestic` 国内口径），名次
        # 再按年份分组。
        yield_group = {}
        for yield_key, metric in YIELD_METRICS:
            if yields.get(yield_key) is None:
                continue
            rec = canonical_record(row, metric) or {}
            yield_group[yield_key] = (metric, rec.get("year"), rec.get("caliber") or "")
        pop, _ = canonical(row, "population")
        gdp, _ = canonical(row, "gdp")
        pop_rec = row.get("population") or {}
        gdp_rec = row.get("gdp") or {}
        # 每条记录都带上它的来源等级；这一省这一批数的小结也是构建时算好的。
        # 这一份文件程序读不出来的话（广东 2025 年那版是矢量 PDF），档案里的
        # 数就是人抄的——不能标成「机器读出」。
        manual = gaps.is_manual_document("provinces", code)
        metrics = {
            k: provenance.attach(v, vintage, manual=manual)
            for k, v in row.items()
            if isinstance(v, dict) and "value" in v
        }
        # 每一格用的是哪把尺子：写在格子的悬停说明里（构建时算好，前端只负责
        # 显示）。旅游收入这一格有两个口径，所以要说清这一格是哪一口径。
        yield_notes: dict[str, str] = {}
        if "tourism" in yield_group:
            yield_notes["tourism"] = (
                "这一格是**全口径**：含入境游客的花费。有的省只报「国内旅游收入」"
                "（只是国内那一半），那另一半在「旅游收入（国内口径）」那一格——"
                "两格不是一回事，不放在一起比。"
            )
        elif "tourism_revenue_domestic" in metrics:
            yield_notes["tourism"] = (
                "这一格是**全口径**（含入境游客的花费），本省报的是"
                "「国内旅游收入」「国内游客总花费」那一类说法——只是国内那一半，"
                "那个数在「旅游收入（国内口径）」那一格，不与这一格比。"
            )
        provinces.append(
            {
                "code": code,
                # The browser still speaks "state" internally (USACiv's data model);
                # `fips` is that field, and for China it carries the GB/T 2260 code.
                "fips": code,
                "abbr": m.get("abbr"),
                "name": m.get("name"),
                "short": m.get("short"),
                "en": m.get("en"),
                # Statistics arrive with the statistical sources; null means "not measured yet".
                "population": pop,
                "population_unit": pop_rec.get("unit") if isinstance(pop_rec, dict) else None,
                "population_year": pop_rec.get("year") if isinstance(pop_rec, dict) else None,
                "gdp": gdp,
                "gdp_unit": gdp_rec.get("unit") if isinstance(gdp_rec, dict) else None,
                "gdp_year": gdp_rec.get("year") if isinstance(gdp_rec, dict) else None,
                "gdp_per_capita": canonical(row, "gdp_per_capita")[0],
                "yields": yields,
                # 名次的分组键与格子的悬停说明（城市那一层早就是这么做的）。
                "yield_group": {k: list(v) for k, v in yield_group.items()},
                "yield_notes": yield_notes,
                "ranks": {},
                "metrics": metrics,
                # 这一省这一批数的小结：面板底部那一行（构建时算好的句子）。
                "ledger": provenance.summarize(metrics),
                # 缺的那些指标为什么缺：页面上写「未获取：原因」，而不是一个
                # 让人猜的空格。
                "gaps": gaps.missing_gaps(
                    "provinces", code, row, vintage, gaps.not_applicable_for("provinces", code)
                ),
                # 有些格子空着是因为这一项对这一省**本来就没有**（内陆省份没有
                # 主要港口、西藏没有高速铁路）——跟「没取到数」分开标。
                "na": gaps.not_applicable_for("provinces", code),
                "label": label_anchor(grid, owner, i, m.get("short") or m.get("name") or code),
            }
        )

    # 名次：只在**同一把尺子、同一时点**的省之间排。
    #
    # 原先这一层是「有数的省排一条线」——旅游收入那一格混着口径（含入境 vs
    # 只是国内那一半）与年份，混着排的名次是假的。分组键在上面算好了
    # （`yield_group`），和城市那一层一个做法。组里只有一座时不给名次：没有
    # 可比的对手，名次是空的。
    for yield_key, _metric in YIELD_METRICS:
        groups: dict = {}
        for p in provinces:
            if p["yields"].get(yield_key) is None:
                continue
            key = tuple((p.get("yield_group") or {}).get(yield_key) or ())
            groups.setdefault(key, []).append(p)
        for group in groups.values():
            if len(group) < 2:
                continue
            group.sort(key=lambda p: p["yields"][yield_key], reverse=True)
            for i, p in enumerate(group):
                p["ranks"][yield_key] = {
                    "rank": i + 1,
                    "value": p["yields"][yield_key],
                    "of": len(group),
                }

    # The province's own character, computed from its numbers by the rules in
    # pipeline/config/specialization.json — never written by hand.
    spec_cfg = load_config("specialization")
    spec = specialize(
        [(code, {m: canonical(stat.get(code, {}), m)[0] for m in METRICS}) for code in world["provinces"]],
        spec_cfg,
        scope="province",
    )
    for p in provinces:
        p["specialization"] = spec.get(p["code"], {"labels": [], "primary": None})

    write_web("provinces.json", provinces)
    # The same file under the legacy name the browser asks for.
    write_web("states.json", provinces)
    no_label = [p["abbr"] for p in provinces if not p["label"]]
    with_pop = sum(1 for p in provinces if p["population"] is not None)
    with_port = sum(1 for p in provinces if p["yields"].get("trade") is not None)
    print(
        f"    {len(provinces)} provinces; population on {with_pop}/{len(provinces)}"
        f", port throughput on {with_port}/{len(provinces)}"
        + (f"; no hexes (no label anchor): {', '.join(no_label)}" if no_label else "")
    )

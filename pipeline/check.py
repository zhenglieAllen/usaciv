"""Validate web/data/*.json for ChinaCiv and report data quality.

    python3 -m pipeline check

Part 1 checks each file's shape: required keys, types, per-cell array lengths
and value ranges, cross references (lens sources, province order, city adcodes).

Part 2 is a data-quality report: how much of each statistic was actually
obtained, cities on water or sharing a cell, provinces without hexes, lens null
shares, rivers outside the map.

Every line is PASS, WARN or FAIL (NOTE for information). The exit code is 1 if
anything FAILed.

The rules that differ from a normal dataset, because the user asked for them:

* A statistic that was not obtained is `null`, never 0. So a null is not a
  defect — a *populated* value that has no unit, no statistical year or no
  source is. `check_stats_record` enforces that: a number nobody can cite must
  not appear on the map.
* Figures from different statistical years are different facts. The year of
  every metric is reported, never merged.
* Percentages are stored as percentages (65.2), not as fractions (0.652).

Part 3 runs builder-level checks: any module in pipeline/build/ may define

    def check(web_dir: Path) -> list[tuple[str, str]]   # [(level, message)], level in PASS/NOTE/WARN/FAIL

to validate the files it PRODUCES, so a new builder never has to edit this file. It is discovered
automatically (see run_builder_checks); a check that raises is reported as a FAIL with the error.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .core.paths import CONFIG, INTERIM, WEB_DATA
from .core.stats import CITY_NOT_COMPARABLE, load_config

# A lens that has no data at all yet is reported, not warned about: the data
# sources are still being collected. A lens that is *partly* filled is a WARN,
# because a half-filled map invites the reader to compare what is there.
LENS_NULL_WARN = 0.5

REQUIRED = [
    "world.json",
    "cities.json",
    "provinces.json",
    "states.json",
    "nation.json",
    "lenses.json",
    "sources.json",
]
OPTIONAL = [
    "resources.json",
    "poi.json",
    "infrastructure.json",
    "military.json",
    "wonders.json",
    "trade.json",
]

WATER_IDS = range(0, 4)
RELIEF_IDS = range(0, 4)
COVER_IDS = range(0, 12)

# The Civilization attributes a region (a province or a city) reports on.
# The same list for provinces and cities, so the two can be compared directly.
REGION_YIELDS = [
    "population",
    "gold",
    "production",
    "science",
    "culture",
    "tourism",
    "food",
    "energy",
    "campus",
    "trade",
    "connectivity",
    "ecology",
]

LENS_FORMATS = {"int", "float", "pct", "category", "minutes", "years", "usd"}
LENS_SCALES = {"log", "linear"}
HIGHER_IS = {"more", "less", "good", "bad", "neutral"}
# nation.json's yields carry the Civilization attribute name, not a currency.
YIELD_UNITS = {"people", "money", "count", "output", "percent", "text", "length"}
COLOR = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?$")
ADCODE = re.compile(r"\d{6}")  # GB/T 2260 administrative division code
ECON_NUMBERS = [
    "population",
    "employed",
    "median_income",
    "median_rent",
    "home_value",
    "unemployment",
    "rent_burden",
    "gdp",
]
ECON_KEYS = [
    "population",
    "employed",
    "yields",
    "jobs",
    "median_income",
    "median_rent",
    "home_value",
    "unemployment",
    "rent_burden",
    "gdp",
    "gdp_year",
    "growth",
    "growth_years",
]
# The national record: the Chinese nation publishes its population, its GDP and the
# three sectors of the economy — not the American housing market.
NATION_ECON_KEYS = [
    "population",
    "population_year",
    "gdp",
    "gdp_year",
    "gdp_per_capita",
    "growth",
    "growth_years",
    "unemployment",
    "employed",
    "jobs",
    "yields",
    "gdp_by_industry",
    "gdp_industry_units",
]
GROWTH_MAX = 0.25  # the pipeline nulls |growth| above this
PEERS = 5
# A statistics record: what every published figure must carry.
STAT_KEYS = ["value", "unit", "year", "source", "url", "verified"]
# The provenance levels a published figure must carry: how it was obtained and
# whose ruler it follows. See pipeline/core/provenance.py.
STAT_LEVELS = {"mined", "manual", "carried", "ministry", "yearbook"}


# ---------------------------------------------------------------- reporting


class Report:
    """Collects PASS/WARN/FAIL/NOTE lines and prints them as they come."""

    def __init__(self, quiet: bool = False):
        self.lines: list[tuple[str, str]] = []
        self.quiet = quiet

    def _add(self, level: str, msg: str) -> None:
        self.lines.append((level, msg))
        if not self.quiet:
            print(f"  {level:4}  {msg}")

    def ok(self, msg):
        self._add("PASS", msg)

    def warn(self, msg):
        self._add("WARN", msg)

    def fail(self, msg):
        self._add("FAIL", msg)

    def note(self, msg):
        self._add("NOTE", msg)

    def section(self, title):
        if not self.quiet:
            print(f"\n[{title}]")

    def count(self, level: str) -> int:
        return sum(1 for lv, _ in self.lines if lv == level)

    @property
    def failed(self) -> bool:
        return self.count("FAIL") > 0


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sample(items, n=5) -> str:
    items = list(items)
    more = f" … (+{len(items) - n})" if len(items) > n else ""
    return ", ".join(str(x) for x in items[:n]) + more


def need_keys(r: Report, what: str, obj, keys) -> bool:
    """FAIL (once per object kind) if `obj` is not a dict or lacks keys. Returns True if all present."""
    if not isinstance(obj, dict):
        r.fail(f"{what}: expected an object, got {type(obj).__name__}")
        return False
    missing = [k for k in keys if k not in obj]
    if missing:
        r.fail(f"{what}: missing {', '.join(missing)}")
        return False
    return True


def check_cells(r: Report, name: str, arr, n: int, lo=None, hi=None, *, kind="int") -> bool:
    """A per-cell array: length n, every value an int (or number) within [lo, hi]."""
    if not isinstance(arr, list) or len(arr) != n:
        got = len(arr) if isinstance(arr, list) else type(arr).__name__
        r.fail(f"{name}: expected {n} values, got {got}")
        return False
    test = is_int if kind == "int" else is_num
    bad = [
        i
        for i, v in enumerate(arr)
        if not test(v) or (lo is not None and v < lo) or (hi is not None and v > hi)
    ]
    if bad:
        r.fail(f"{name}: {len(bad)} values not {kind} in [{lo}, {hi}] (cells {_sample(bad)}; e.g. {arr[bad[0]]!r})")
        return False
    return True


# ---------------------------------------------------------------- validators


def check_world(r: Report, w) -> dict | None:
    """Validate world.json. Returns a context (n, owner, provinces, …) for the other checks."""
    if not isinstance(w, dict):
        r.fail("world.json: not an object")
        return None
    fails_before = r.count("FAIL")
    if w.get("version") != 2:
        r.fail(f"world.json: version is {w.get('version')!r}, expected 2")
    if not need_keys(r, "world.json grid", w.get("grid"), ["radius", "cols", "rows"]):
        return None
    g = w["grid"]
    if not (
        is_num(g["radius"])
        and g["radius"] > 0
        and is_int(g["cols"])
        and is_int(g["rows"])
        and g["cols"] > 0
        and g["rows"] > 0
    ):
        r.fail(f"world.json grid: bad values {g}")
        return None
    n = g["cols"] * g["rows"]
    need_keys(
        r,
        "world.json",
        w,
        [
            "width",
            "height",
            "margin",
            "owner",
            "prefecture",
            "elev",
            "elev_max",
            "water",
            "relief",
            "tables",
            "states",
            "prefectures",
            "rivers",
        ],
    )
    for k in ("width", "height", "margin"):
        if k in w and not is_num(w[k]):
            r.fail(f"world.json {k}: not a number ({w[k]!r})")

    states = w.get("states") or []
    prefectures = w.get("prefectures") or []
    if not all(isinstance(s, dict) and {"code", "fips", "abbr", "name"} <= s.keys() for s in states):
        r.fail("world.json states: every entry needs code, fips, abbr, name")
    if not all(isinstance(p, dict) and {"code", "name", "province"} <= p.keys() for p in prefectures):
        r.fail("world.json prefectures: every entry needs code, name, province")
    bad_code = [
        s.get("code") for s in states if not (isinstance(s.get("code"), str) and ADCODE.fullmatch(s["code"]))
    ]
    if bad_code:
        r.fail(f"world.json states: province codes must be 6-digit GB/T 2260 codes: {_sample(bad_code)}")
    bad_pref = [
        p.get("code")
        for p in prefectures
        if not (isinstance(p.get("code"), str) and ADCODE.fullmatch(p["code"]))
    ]
    if bad_pref:
        r.fail(f"world.json prefectures: codes must be 6-digit GB/T 2260 codes: {_sample(bad_pref)}")
    prov_codes = {s.get("code") for s in states}
    orphan = [p.get("code") for p in prefectures if p.get("province") not in prov_codes]
    if orphan:
        r.fail(f"world.json prefectures: {len(orphan)} belong to no province: {_sample(orphan)}")
    # `provinces` and `states` are the same array under two names: the browser
    # still speaks "states" internally, the data speaks "provinces".
    if "provinces" in w and w["provinces"] != states:
        r.fail("world.json: provinces and states must carry the same records")

    ok = True
    owner = w.get("owner")
    ok &= check_cells(r, "world.json owner", owner, n, -2, len(states) - 1)
    ok &= check_cells(r, "world.json prefecture", w.get("prefecture"), n, -1, len(prefectures) - 1)
    ok &= check_cells(r, "world.json elev", w.get("elev"), n, kind="num")
    if "elev_max" in w:
        ok &= check_cells(r, "world.json elev_max", w["elev_max"], n, 0, 9000, kind="num")
    water = w.get("water")
    ok &= check_cells(r, "world.json water", water, n, 0, 3)
    ok &= check_cells(r, "world.json relief", w.get("relief"), n, 0, 3)
    owner_ok = isinstance(owner, list) and len(owner) == n and all(is_int(v) for v in owner)

    if owner_ok and isinstance(water, list) and len(water) == n:
        wet_land = sum(1 for o, wt in zip(owner, water) if o >= 0 and wt != 0)
        if wet_land:
            r.fail(f"world.json: {wet_land} cells owned by a province are marked as water")
        elev = w.get("elev")
        if isinstance(elev, list) and len(elev) == n:
            high = [i for i, (wt, e) in enumerate(zip(water, elev)) if wt != 0 and is_num(e) and e > 0]
            if high:
                r.fail(f"world.json elev: {len(high)} water cells have elev > 0 (water depth is <= 0)")
            low = [i for i, (o, e) in enumerate(zip(owner, elev)) if o >= 0 and is_num(e) and e < -50]
            if low:
                r.fail(f"world.json elev: {len(low)} land cells have elev < -50 m (cells {_sample(low)})")

    # Every Chinese hex must belong to a prefecture; a hex without one cannot
    # be attributed to a 地级行政区 in the Explorer.
    pref = w.get("prefecture")
    if owner_ok and isinstance(pref, list) and len(pref) == n:
        orphan_cells = [
            i for i, (o, p) in enumerate(zip(owner, pref)) if o >= 0 and p < 0
        ]
        if orphan_cells:
            r.fail(
                f"world.json prefecture: {len(orphan_cells)} Chinese cells belong to no prefecture "
                f"(cells {_sample(orphan_cells)})"
            )

    # Counties (县级行政区): every Chinese hex belongs to one — except in the
    # prefectures that have no counties at all (东莞市、中山市、儋州市、嘉峪关市 …).
    counties = w.get("counties") or []
    if counties:
        if not all(isinstance(c, dict) and {"code", "name", "province", "parent"} <= c.keys() for c in counties):
            r.fail("world.json counties: every entry needs code, name, province, parent")
        bad_ccode = [
            c.get("code")
            for c in counties
            if not (isinstance(c.get("code"), str) and ADCODE.fullmatch(c["code"]))
        ]
        if bad_ccode:
            r.fail(f"world.json counties: codes must be 6-digit GB/T 2260 codes: {_sample(bad_ccode)}")
        pref_codes = {p.get("code") for p in prefectures}
        orphan_c = [c.get("code") for c in counties if c.get("parent") not in pref_codes]
        if orphan_c:
            r.fail(f"world.json counties: {len(orphan_c)} belong to no prefecture: {_sample(orphan_c)}")
        orphan_cp = [c.get("code") for c in counties if c.get("province") not in prov_codes]
        if orphan_cp:
            r.fail(f"world.json counties: {len(orphan_cp)} belong to no province: {_sample(orphan_cp)}")
        ok &= check_cells(r, "world.json county", w.get("county"), n, -1, len(counties) - 1)
        # A county without a hex has no population figure — 0 would be a lie.
        bad_pop = [c.get("code") for c in counties if not c.get("cells") and c.get("pop") is not None]
        if bad_pop:
            r.fail(
                f"world.json counties: {len(bad_pop)} counties without a hex still carry a population: "
                f"{_sample(bad_pop)}"
            )
        cty = w.get("county")
        pref = w.get("prefecture")
        if owner_ok and isinstance(cty, list) and len(cty) == n:
            pref_has_county = {c.get("parent") for c in counties}
            orphans = [
                i
                for i, (o, cf) in enumerate(zip(owner, cty))
                if o >= 0 and cf < 0 and pref and pref[i] >= 0 and pref[i] in pref_has_county
            ]
            if orphans:
                r.fail(
                    f"world.json county: {len(orphans)} Chinese cells belong to no county although their "
                    f"prefecture has counties (cells {_sample(orphans)})"
                )
            no_county = [i for i, (o, cf) in enumerate(zip(owner, cty)) if o >= 0 and cf < 0]
            if no_county:
                r.note(
                    f"world.json county: {len(no_county)} Chinese cells sit in a prefecture without counties "
                    f"(东莞市、中山市、儋州市、嘉峪关市 …) — 没有县级可属，不是数据缺失"
                )

    tables = w.get("tables")
    if "tables" in w and need_keys(r, "world.json tables", tables, ["water", "relief"]):
        for t, ids in (("water", WATER_IDS), ("relief", RELIEF_IDS)):
            got = sorted(e.get("id") for e in tables[t] if isinstance(e, dict))
            if got != list(ids) or not all("name" in e for e in tables[t]):
                r.fail(f"world.json tables.{t}: expected ids {list(ids)} with names, got {got}")

    # Ground cover (ESA WorldCover): every cell carries a cover id, and the
    # shares that tint it are percentages of the cell's area.
    cover = w.get("cover")
    if cover is not None:
        cover_ok = check_cells(r, "world.json cover", cover, n, 0, 11)
        ok &= cover_ok
        pct = w.get("pct")
        if not isinstance(pct, dict) or not pct:
            r.fail("world.json pct: expected an object of per-group share arrays")
        else:
            for key, arr in pct.items():
                ok &= check_cells(r, f"world.json pct.{key}", arr, n, 0, 100, kind="num")
            # A cell with a cover must have at least one share, and the shares
            # of a cell may not exceed 100% of its area.
            if isinstance(cover, list) and len(cover) == n:
                over = [
                    i
                    for i in range(n)
                    if cover[i] > 0 and sum(float(pct[k][i]) for k in pct) > 100
                ]
                if over:
                    r.fail(
                        f"world.json pct: {len(over)} cells have shares above 100% "
                        f"(cells {_sample(over)})"
                    )
                empty = [i for i in range(n) if cover[i] > 0 and not any(float(pct[k][i]) for k in pct)]
                if empty:
                    r.fail(
                        f"world.json pct: {len(empty)} cells have a ground cover but no share at all "
                        f"(cells {_sample(empty)})"
                    )
                if cover_ok and not over and not empty:
                    chinese = sum(1 for i in range(n) if isinstance(owner, list) and owner[i] >= 0)
                    r.ok(
                        f"world.json cover: {chinese} Chinese hexes carry a ground cover, "
                        f"{len(pct)} share groups"
                    )
    if isinstance(tables, dict) and "cover" in tables:
        got = sorted(e.get("id") for e in tables["cover"] if isinstance(e, dict))
        if got != list(COVER_IDS) or not all("name" in e for e in tables["cover"]):
            r.fail(f"world.json tables.cover: expected ids {list(COVER_IDS)} with names, got {got}")

    rivers = w.get("rivers") or []
    bad = [
        i
        for i, rv in enumerate(rivers)
        if not isinstance(rv, dict)
        or not {"name", "rank", "pts"} <= rv.keys()
        or not is_int(rv["rank"])
        or not isinstance(rv["pts"], list)
        or len(rv["pts"]) < 4
        or len(rv["pts"]) % 2
        or not all(is_num(v) for v in rv["pts"])
    ]
    if bad:
        r.fail(f"world.json rivers: {len(bad)} malformed (need name, int rank, pts=[x0,y0,x1,y1,…])")

    if ok and r.count("FAIL") == fails_before:
        r.ok(
            f"world.json: {g['cols']}×{g['rows']} grid ({n} hexes), "
            f"{len(states)} provinces, {len(prefectures)} prefectures, "
            f"{len(counties)} counties, {len(rivers)} rivers"
        )
    return {
        "n": n,
        "grid": g,
        "owner": owner if owner_ok else None,
        "states": states,
        "prefectures": prefectures,
        "width": w.get("width"),
        "height": w.get("height"),
        "rivers": rivers,
        "cover": w.get("cover"),
        "pct": w.get("pct"),
    }


def check_city_roster(r: Report) -> None:
    """名册里的城市必须同时有今年的公报地址。

    名册与地址必须同时落地：只有名册没有地址的城市，在界面上是一个什么都
    没有的空壳，比没有更糟。名册先加了 12 座、地址还没跟上——工作区就那样
    停了半天——所以这条写成闸门，不写成注释。

    例外只有一处：`known_gaps.json` 的 `absent_cities` 里写明了原因的城市
    （那一座暂时进不来，例如公报只发图片版）。
    """
    roster = load_config("city_roster").get("cities", [])
    if not roster:
        return
    bulletins = load_config("city_bulletins")
    absent = load_config("known_gaps").get("absent_cities", {})
    vintage = max(
        (b.get("year") for b in bulletins.values() if isinstance(b, dict) and isinstance(b.get("year"), int)),
        default=None,
    )
    no_addr, stale = [], []
    for entry in roster:
        code = str(entry.get("code") or "")
        rec = bulletins.get(code)
        if not isinstance(rec, dict) or not rec.get("url"):
            if code not in absent:
                no_addr.append(f"{entry.get('name') or code}")
            continue
        year = rec.get("year")
        if vintage and isinstance(year, int) and year < vintage:
            stale.append(f"{entry.get('name') or code}（{year}）")
    if no_addr:
        r.fail(
            f"名册里有 {len(no_addr)} 座城市没有今年的公报地址：{', '.join(no_addr[:8])}"
            "——名册与地址必须同时落地（例外写进 known_gaps.json 的 absent_cities）"
        )
    if stale:
        r.fail(
            f"名册里有 {len(stale)} 座城市指向的不是今年的公报：{', '.join(stale[:8])}"
        )
    if not no_addr and not stale:
        r.ok(
            f"名册里的 {len(roster)} 座城市都有今年的公报地址"
            f"（{', '.join(e.get('name', '') for e in roster[:3])} …）"
        )


def check_stats_record(r: Report, what: str, key: str, rec) -> None:
    """One statistics record.

    A null value means "not obtained" and is fine. A number that is present must
    carry its unit, its statistical year and its source — otherwise nobody can
    cite it and it must not be on the map. It must also say **how it was
    obtained** (`level`): machine-read, checked by hand, carried over from last
    year, a ministry's own figure or the yearbook's. A reader who cannot tell
    those apart has to guess how much to trust the number.
    """
    if not isinstance(rec, dict):
        r.fail(f"{what} {key}: expected a statistics record, got {type(rec).__name__}")
        return
    missing = [k for k in STAT_KEYS if k not in rec]
    if missing:
        r.fail(f"{what} {key}: statistics record missing {', '.join(missing)}")
        return
    if rec["value"] is None:
        return
    if not is_num(rec["value"]):
        r.fail(f"{what} {key}: value must be a number or null, got {rec['value']!r}")
    if not rec.get("unit"):
        r.fail(f"{what} {key}: a published value needs a unit")
    if not is_int(rec.get("year")):
        r.fail(f"{what} {key}: a published value needs its statistical year, got {rec.get('year')!r}")
    if not rec.get("source"):
        r.fail(f"{what} {key}: a published value needs a source")
    if not isinstance(rec.get("verified"), bool):
        r.fail(f"{what} {key}: 'verified' must be true/false")
    if rec.get("level") not in STAT_LEVELS:
        r.fail(
            f"{what} {key}: a published value needs its provenance level"
            f"（{', '.join(sorted(STAT_LEVELS))}）, got {rec.get('level')!r}"
        )


def _check_econ(r: Report, what: str, obj: dict, yield_keys) -> None:
    """The economic fields shared by cities, provinces and the nation."""
    bad = [k for k in ECON_NUMBERS if k in obj and obj[k] is not None and not is_num(obj[k])]
    if bad:
        r.fail(f"{what}: non-numeric {', '.join(bad)}")
    y = obj.get("yields")
    if not isinstance(y, dict) or set(y) != set(yield_keys) or not all(
        v is None or is_num(v) for v in y.values()
    ):
        r.fail(f"{what}: yields must have exactly {list(yield_keys)} with number|null values, got {y!r}"[:240])
    # A province carries no employment split, so `jobs` is optional — but when it is
    # there it must be a table of industry → number|null.
    if "jobs" in obj and obj["jobs"] is not None:
        if not isinstance(obj["jobs"], dict) or not all(
            v is None or is_num(v) for v in obj["jobs"].values()
        ):
            r.fail(f"{what}: jobs must be {{industry: number|null}}")
    # 中国的失业率、租金负担是百分数（5.1 表示 5.1%），不是 0..1 的分数。
    for k in ("unemployment", "rent_burden"):
        v = obj.get(k)
        if is_num(v) and not 0 <= v <= 100:
            r.fail(f"{what}: {k}={v} is not a percentage within 0..100")
    g, gy = obj.get("growth"), obj.get("growth_years")
    if g is not None and not (is_num(g) and abs(g) <= GROWTH_MAX):
        r.fail(f"{what}: growth={g!r} must be null or a fraction within ±{GROWTH_MAX:.0%}")
    if gy is not None and not (
        isinstance(gy, list) and len(gy) == 2 and all(is_int(v) for v in gy) and gy[0] < gy[1]
    ):
        r.fail(f"{what}: growth_years must be null or [earlier, later] ints, got {gy!r}")
    elif g is not None and gy is None:
        r.fail(f"{what}: growth without growth_years")


def check_cities(r: Report, cities, ctx: dict | None, yield_keys=REGION_YIELDS) -> None:
    if not isinstance(cities, list) or not cities:
        r.fail("cities.json: expected a non-empty list")
        return
    fails_before = r.count("FAIL")
    keys = ["id", "code", "name", "full", "level", "cell", "capital", "states", "province"] + ECON_KEYS
    missing = Counter(k for c in cities for k in keys if not isinstance(c, dict) or k not in c)
    if missing:
        r.fail(f"cities.json: missing keys {dict(missing)} (counts of cities)")
    ids = Counter(c.get("id") for c in cities)
    dup = [i for i, k in ids.items() if k > 1]
    if dup:
        r.fail(f"cities.json: duplicate ids {_sample(dup)}")
    bad_id = [
        c.get("id") for c in cities if not (isinstance(c.get("id"), str) and ADCODE.fullmatch(c["id"]))
    ]
    if bad_id:
        r.fail(f"cities.json: ids must be 6-digit GB/T 2260 codes: {_sample(bad_id)}")
    # Population may be null (not obtained yet) but never 0 and never unsorted.
    bad_pop = [
        c.get("name")
        for c in cities
        if c.get("population") is not None
        and not (is_num(c["population"]) and c["population"] > 0)
    ]
    if bad_pop:
        r.fail(f"cities.json: a population must be null or > 0, got 0/negative for {_sample(bad_pop)}")
    pops = [c.get("population") for c in cities]
    have = [p for p in pops if p is not None]
    if have != sorted(have, reverse=True):
        r.fail("cities.json: not sorted by population, descending (nulls last)")
    capitals = [c.get("name") for c in cities if c.get("capital") is True]
    if len(capitals) != 1:
        r.warn(f"cities.json: expected exactly one capital (北京), found {capitals}")
    n = ctx["n"] if ctx else None
    abbrs = (
        {s.get("abbr") for s in ctx["states"] if isinstance(s, dict)}
        if ctx and ctx["states"]
        else None
    )
    pref_codes = (
        {p.get("code") for p in ctx["prefectures"] if isinstance(p, dict)}
        if ctx and ctx["prefectures"]
        else None
    )
    for c in cities:
        what = f"cities.json {c.get('id')} {c.get('name')}"
        if not is_int(c.get("cell")):
            r.fail(f"{what}: cell {c.get('cell')!r} is not an int")
        elif n is not None and not 0 <= c["cell"] < n:
            r.fail(f"{what}: cell {c.get('cell')!r} out of range")
        if not isinstance(c.get("states"), list) or not c.get("states"):
            r.fail(f"{what}: states must be a non-empty list")
        elif abbrs is not None and not set(c["states"]) <= abbrs:
            r.fail(
                f"{what}: states {sorted(set(map(str, c['states'])) - abbrs)} "
                "are not world.json province abbreviations"
            )
        if not isinstance(c.get("capital"), bool):
            r.fail(f"{what}: capital must be true/false")
        _check_econ(r, what, c, yield_keys)
        _check_city_view(r, what, c, ctx, set(ids), pref_codes)
        if r.count("FAIL") - fails_before > 20:
            r.fail("cities.json: too many errors, stopping")
            return
    _check_city_ranks(r, cities, list(yield_keys))
    if r.count("FAIL") == fails_before:
        r.ok(
            f"cities.json: {len(cities)} cities, footprints "
            f"{sum(len(c.get('footprint') or []) for c in cities)} hexes, "
            "ranks are 1..N permutations"
        )


def _check_city_view(
    r: Report, what: str, c: dict, ctx: dict | None, ids: set, pref_codes: set | None
) -> None:
    """footprint, prefectures, lonlat, peers of one city (ranks are checked across cities)."""
    fp = c.get("footprint")
    if not (isinstance(fp, list) and fp and all(is_int(v) for v in fp) and fp == sorted(set(fp))):
        r.fail(f"{what}: footprint must be a non-empty sorted list of distinct cell ints")
    else:
        if c.get("cell") not in fp:
            r.fail(f"{what}: footprint does not include the city's own cell {c.get('cell')}")
        owner = ctx["owner"] if ctx else None
        if owner and any(not 0 <= v < ctx["n"] or owner[v] < 0 for v in fp):
            r.fail(f"{what}: footprint has cells that are not Chinese land")
    ll = c.get("lonlat")
    if not (isinstance(ll, list) and len(ll) == 2 and all(is_num(v) for v in ll)):
        r.fail(f"{what}: lonlat must be [lon, lat] numbers")
    elif not (-180 <= ll[0] <= 180 and -90 <= ll[1] <= 90):
        r.fail(f"{what}: lonlat {ll} is not a valid coordinate")
    ps = c.get("counties")
    if not isinstance(ps, list) or not all(isinstance(g, str) and ADCODE.fullmatch(g) for g in ps):
        r.fail(f"{what}: prefectures must be a list of 6-digit GB/T 2260 codes")
    elif pref_codes is not None and not set(ps) <= pref_codes:
        r.fail(f"{what}: prefectures {sorted(set(ps) - pref_codes)} are not world.json prefectures")
    # Peers are the cities of a similar size — which needs a population to compare.
    # A city whose population is not obtained yet has no peers, and that is not an error.
    peers, n_peers = c.get("peers"), min(PEERS, len(ids) - 1)
    if c.get("population") is None:
        if peers not in (None, []):
            r.fail(f"{what}: peers must be empty while the population is unknown, got {peers!r}"[:200])
    elif not (
        isinstance(peers, list)
        and len(peers) == n_peers
        and len(set(peers)) == len(peers)
        and c.get("id") not in peers
        and set(peers) <= ids
    ):
        r.fail(f"{what}: peers must be {n_peers} distinct other city ids, got {peers!r}"[:200])


def _check_city_ranks(r: Report, cities: list, keys: list) -> None:
    """ranks: per key the non-null ranks are a permutation of 1..N, null exactly where the value is.

    发电量是分组的：城市那一层有两种口径（全社会与本市公报），也可能差一年
    （2025 年的公报里没有这一项的城市还留着 2024 年的数），所以它按「同一把
    尺子、同一时点」分组排名——分组由 build/cities.py 写在 `yield_group` 里。
    只有它一座的那一组没有可比的对手，不给排名：把 2024 年的数跟 2025 年的
    数排在一起，比的不是一回事。
    """

    def value(c, k):
        return (c.get("yields") or {}).get(k)

    rows = [c for c in cities if isinstance(c, dict)]
    bad = [
        c.get("id")
        for c in rows
        if not isinstance(c.get("ranks"), dict) or set(c["ranks"]) - set(keys)
    ]
    if bad:
        r.fail(f"cities.json ranks: must only carry {keys} ({_sample(bad)})")
        return
    for k in keys:
        if k in CITY_NOT_COMPARABLE:
            # 这一项各省各报各的，排先后是假的——**不许有名次**。
            ranked = [c.get("id") for c in rows if (c.get("ranks") or {}).get(k)]
            if ranked:
                r.fail(f"cities.json ranks.{k}: 这一项不该有名次，却给了 {_sample(ranked)}")
            continue
        groups: dict = {}
        for c in rows:
            g = (c.get("yield_group") or {}).get(k)
            groups.setdefault(tuple(g) if isinstance(g, (list, tuple)) else (), []).append(c)
        for group in groups.values():
            ranked = [(c["ranks"].get(k), value(c, k), c.get("id")) for c in group]
            if len(group) == 1:
                # 只有它一座：没有可比的对手，不给排名。
                lone = [i for rk, _v, i in ranked if rk is not None]
                if lone:
                    r.fail(f"cities.json ranks.{k}: {lone[0]} is alone in its group and must not be ranked")
                continue
            mismatch = [i for rk, v, i in ranked if (rk is None) != (v is None)]
            have = sorted((rk, v) for rk, v, _ in ranked if is_int(rk) and is_num(v))
            if mismatch:
                r.fail(f"cities.json ranks.{k}: rank and value disagree on null for {_sample(mismatch)}")
            if [rk for rk, _ in have] != list(range(1, len(have) + 1)):
                r.fail(f"cities.json ranks.{k}: not a permutation of 1..{len(have)}")
            elif any(
                have[i][1] < have[i + 1][1] - 1e-9 * abs(have[i + 1][1]) for i in range(len(have) - 1)
            ):
                r.fail(f"cities.json ranks.{k}: rank order does not follow the value (1 = highest)")


def check_provinces(
    r: Report, name: str, provinces, ctx: dict | None, yield_keys=REGION_YIELDS
) -> None:
    """provinces.json (and its twin states.json): the province-level profiles."""
    if not isinstance(provinces, list) or not provinces:
        r.fail(f"{name}: expected a non-empty list")
        return
    fails_before = r.count("FAIL")
    if ctx and [p.get("code") for p in provinces] != [s.get("code") for s in ctx["states"]]:
        r.fail(f"{name}: not in the same order (code) as world.json provinces")
    for p in provinces:
        what = f"{name} {p.get('abbr') if isinstance(p, dict) else p!r}"
        if not need_keys(
            r, what, p, ["code", "fips", "abbr", "name", "yields", "ranks", "metrics", "label"]
        ):
            continue
        if p.get("code") != p.get("fips"):
            r.fail(f"{what}: fips must carry the GB/T 2260 code, got {p.get('fips')!r}")
        _check_econ(r, what, p, yield_keys)
        lab = p.get("label")
        if lab is not None and not (
            isinstance(lab, dict)
            and all(is_num(lab.get(k)) for k in ("x", "y", "angle", "size"))
        ):
            r.fail(f"{what}: label must be {{x, y, angle, size}} numbers")
        for mk, rec in (p.get("metrics") or {}).items():
            check_stats_record(r, what, mk, rec)
        if r.count("FAIL") - fails_before > 20:
            r.fail(f"{name}: too many errors, stopping")
            return
    _check_ranks(r, provinces, yield_keys)
    if r.count("FAIL") == fails_before:
        r.ok(f"{name}: {len(provinces)} provinces, ranks are 1..N permutations ordered by yield")


def _check_ranks(r: Report, provinces: list, yield_keys) -> None:
    """Per yield key: ranks of provinces with a yield are a permutation of 1..N, null where the yield is null."""
    rows = [
        p
        for p in provinces
        if isinstance(p, dict)
        and isinstance(p.get("ranks"), dict)
        and isinstance(p.get("yields"), dict)
    ]
    for k in yield_keys:
        ranked = [(p["ranks"].get(k), p["yields"].get(k), p.get("abbr")) for p in rows]
        mismatch = [a for rk, y, a in ranked if (rk is None) != (y is None)]
        have = sorted((rk, y, a) for rk, y, a in ranked if is_int(rk) and is_num(y))
        if mismatch:
            r.fail(f"ranks.{k}: rank and yield disagree on null for {_sample(mismatch)}")
        if [rk for rk, _, _ in have] != list(range(1, len(have) + 1)):
            r.fail(f"ranks.{k}: not a permutation of 1..{len(have)}")
        elif any(have[i][1] < have[i + 1][1] for i in range(len(have) - 1)):
            r.fail(f"ranks.{k}: rank order does not follow the yield (1 = largest)")


def check_nation(r: Report, nat) -> list[str]:
    """Validate nation.json; returns the yield keys it defines."""
    if not need_keys(
        r,
        "nation.json",
        nat,
        ["vintage", "year", "gdp_vintage", "name", "nation", "yields", "industries"],
    ):
        return list(REGION_YIELDS)
    fails_before = r.count("FAIL")
    # The vintage is the statistical year of the data. It is null while no
    # national figure has been obtained — that is not an error, but it is
    # reported, because "中国 2024" must not be implied by silence.
    if nat["vintage"] is not None and not isinstance(nat["vintage"], str):
        r.fail("nation.json: vintage must be a string or null")
    if nat["year"] is not None and not is_int(nat["year"]):
        r.fail("nation.json: year must be an int or null")
    if nat["gdp_vintage"] is not None and not isinstance(nat["gdp_vintage"], str):
        r.fail("nation.json: gdp_vintage must be a string or null")
    keys = []
    for y in nat["yields"]:
        if not need_keys(
            r,
            f"nation.json yield {y.get('key') if isinstance(y, dict) else y!r}",
            y,
            ["key", "icon", "emoji", "label", "color", "unit", "description"],
        ):
            continue
        keys.append(y["key"])
        if y["unit"] not in YIELD_UNITS or not COLOR.match(str(y["color"])):
            r.fail(
                f"nation.json yield {y['key']}: unit must be one of {sorted(YIELD_UNITS)} and color #hex"
            )
    if not isinstance(nat["industries"], dict) or not all(
        isinstance(v, str) for v in nat["industries"].values()
    ):
        r.fail("nation.json: industries must be {key: label}")
    if need_keys(r, "nation.json nation", nat["nation"], NATION_ECON_KEYS):
        _check_econ(r, "nation.json nation", nat["nation"], keys)
    if r.count("FAIL") == fails_before:
        r.ok(f"nation.json: vintage {nat['vintage']!r}, {len(keys)} Civilization attributes")
    return keys


def check_lenses(r: Report, doc, ctx: dict | None, source_ids: set | None) -> None:
    if not need_keys(r, "lenses.json", doc, ["vintage", "groups", "lenses"]):
        return
    fails_before = r.count("FAIL")
    groups = {g.get("id") for g in doc["groups"] if isinstance(g, dict) and "name" in g}
    if len(groups) != len(doc["groups"]):
        r.fail("lenses.json groups: every group needs id and name")
    ids = Counter(l.get("id") for l in doc["lenses"] if isinstance(l, dict))
    if any(k > 1 for k in ids.values()):
        r.fail(f"lenses.json: duplicate lens ids {[i for i, k in ids.items() if k > 1]}")
    keys = [
        "id",
        "group",
        "name",
        "icon",
        "emoji",
        "unit",
        "format",
        "scale",
        "ramp",
        "higher_is",
        "source",
        "description",
        "values",
    ]
    for lens in doc["lenses"]:
        what = f"lenses.json {lens.get('id') if isinstance(lens, dict) else lens!r}"
        if not need_keys(r, what, lens, keys):
            continue
        if lens["group"] not in groups:
            r.fail(f"{what}: unknown group {lens['group']!r}")
        if (
            lens["format"] not in LENS_FORMATS
            or lens["scale"] not in LENS_SCALES
            or lens["higher_is"] not in HIGHER_IS
        ):
            r.fail(
                f"{what}: format/scale/higher_is must be one of {sorted(LENS_FORMATS)}/"
                f"{sorted(LENS_SCALES)}/{sorted(HIGHER_IS)}"
            )
        if not lens.get("unit"):
            r.fail(f"{what}: a lens needs a unit")
        d = lens.get("domain")
        if d is not None and not (
            isinstance(d, list) and len(d) == 2 and all(is_num(v) for v in d) and d[0] < d[1]
        ):
            r.fail(f"{what}: domain must be null or [lo, hi] with lo < hi: {d!r}")
        if lens["scale"] == "log" and isinstance(d, list) and d[0] <= 0:
            r.fail(f"{what}: a log scale needs a domain with lo > 0")
        if not (
            isinstance(lens["ramp"], list)
            and len(lens["ramp"]) >= 2
            and all(COLOR.match(str(c)) for c in lens["ramp"])
        ):
            r.fail(f"{what}: ramp must be ≥2 #hex colours")
        if source_ids is not None and lens["source"] not in source_ids:
            r.warn(f"{what}: source {lens['source']!r} is not in sources.json")
        if "note" in lens and not (lens["note"] is None or isinstance(lens["note"], str)):
            r.fail(f"{what}: note must be a string or null")
        vals = lens["values"]
        if ctx is None:
            continue
        if not isinstance(vals, list) or len(vals) != ctx["n"]:
            r.fail(
                f"{what}: values must have {ctx['n']} entries, "
                f"got {len(vals) if isinstance(vals, list) else type(vals).__name__}"
            )
            continue
        bad = [i for i, v in enumerate(vals) if v is not None and not is_num(v)]
        if bad:
            r.fail(f"{what}: {len(bad)} values are neither number nor null (cells {_sample(bad)})")
        if ctx["owner"]:
            off = [i for i, v in enumerate(vals) if v is not None and ctx["owner"][i] < 0]
            if off:
                r.fail(f"{what}: {len(off)} values on cells outside China (must be null)")
        # Percentages in ChinaCiv are stored as percentages (65.2), not fractions.
        if lens["format"] == "pct" and any(
            is_num(v) and not -1e-9 <= v <= 100 + 1e-9 for v in vals
        ):
            r.fail(
                f"{what}: format pct but some values are outside 0..100 "
                "(percentages are stored as percentages)"
            )
    if r.count("FAIL") == fails_before:
        r.ok(f"lenses.json: {len(doc['lenses'])} lenses in {len(groups)} groups")


def check_sources(r: Report, doc) -> set | None:
    if not isinstance(doc, list):
        r.fail("sources.json: expected a list")
        return None
    fails_before = r.count("FAIL")
    keys = [
        "id",
        "title",
        "publisher",
        "homepage",
        "license",
        "description",
        "used_for",
        "vintage",
        "files",
    ]
    ids = set()
    for s in doc:
        what = f"sources.json {s.get('id') if isinstance(s, dict) else s!r}"
        if not need_keys(r, what, s, keys):
            continue
        if s["id"] in ids:
            r.fail(f"{what}: duplicate id")
        ids.add(s["id"])
        bad = [
            f
            for f in s["files"]
            if not isinstance(f, dict)
            or not {"file", "url", "retrieved", "sha256", "bytes"} <= f.keys()
        ]
        if bad:
            r.fail(f"{what}: {len(bad)} file entries lack file/url/retrieved/sha256/bytes")
        if not s["files"]:
            r.warn(f"{what}: no files cited (not fetched yet?)")
        if not str(s.get("license") or "").strip():
            r.fail(f"{what}: a source needs a licence")
    if r.count("FAIL") == fails_before:
        r.ok(
            f"sources.json: {len(doc)} sources, "
            f"{sum(len(s['files']) for s in doc if isinstance(s, dict))} files"
        )
    return ids


# ---------------------------------------------------------------- data quality


def _interim(interim_dir: Path, name: str):
    p = interim_dir / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


def quality_cities(r: Report, ctx: dict, cities: list) -> None:
    owner = ctx["owner"]
    if owner:
        wet = [
            (c.get("name"), c.get("cell"))
            for c in cities
            if is_int(c.get("cell")) and 0 <= c["cell"] < ctx["n"] and owner[c["cell"]] < 0
        ]
        (r.warn if wet else r.ok)(
            f"cities on non-land cells: {len(wet)}"
            + (f" ({_sample([n for n, _ in wet], 8)})" if wet else "")
        )
    by_cell = defaultdict(list)
    for c in cities:
        by_cell[c.get("cell")].append(c.get("name"))
    shared = {cell: names for cell, names in by_cell.items() if len(names) > 1}
    (r.warn if shared else r.ok)(
        f"cells holding more than one city: {len(shared)}"
        + (f" ({_sample(['+'.join(v) for v in shared.values()], 6)})" if shared else "")
    )


def quality_provinces(r: Report, ctx: dict, provinces: list) -> None:
    """Every province must own at least one hex, and every owned hex must be Chinese land."""
    owner = ctx["owner"]
    if not owner:
        return
    counts = Counter(o for o in owner if o >= 0)
    empty = [p.get("abbr") for i, p in enumerate(ctx["states"]) if counts.get(i, 0) == 0]
    (r.warn if empty else r.ok)(
        f"provinces without a single hex: {len(empty)}"
        + (f" ({_sample(empty, 8)})" if empty else "")
    )
    foreign = sum(1 for o in owner if o == -2)
    water = sum(1 for o in owner if o == -1)
    land = sum(1 for o in owner if o >= 0)
    r.note(
        f"map: {land} hexes of Chinese land, {water} hexes of water, "
        f"{foreign} hexes outside the border"
    )
    unknown = [
        p.get("abbr")
        for p in provinces
        if p.get("code") not in {s.get("code") for s in ctx["states"]}
    ]
    if unknown:
        r.fail(f"provinces.json: codes not in world.json: {_sample(unknown)}")


def quality_coverage(r: Report, name: str, rows: list, metrics: list[str]) -> None:
    """How many rows carry each metric.

    A metric nobody has obtained yet is a NOTE — the data sources are still
    being collected. It is never silently dropped and never turned into a 0.
    """
    if not rows:
        return
    got = {}
    for m in metrics:
        have = sum(
            1 for row in rows if (row.get("metrics") or {}).get(m, {}).get("value") is not None
        )
        got[m] = have
    total = len(rows)
    none = [m for m, n in got.items() if n == 0]
    full = [m for m, n in got.items() if n == total]
    part = {m: n for m, n in got.items() if 0 < n < total}
    r.note(
        f"{name}: {total} rows, {len(full)} metrics complete, {len(part)} partial, "
        f"{len(none)} not obtained"
    )
    if part:
        r.note(f"{name} partial metrics: {part}")
    if none:
        r.note(f"{name} metrics without data yet: {', '.join(none)}")


def quality_years(r: Report, name: str, rows: list, metrics: list[str]) -> None:
    """The statistical year of every metric, so different years stay visible."""
    years = defaultdict(set)
    for row in rows:
        for m in metrics:
            rec = (row.get("metrics") or {}).get(m) or {}
            if rec.get("value") is not None and rec.get("year"):
                years[m].add(rec["year"])
    mixed = {m: sorted(y) for m, y in years.items() if len(y) > 1}
    if mixed:
        r.note(f"{name}: metrics reported for more than one year: {mixed}")
    if years:
        all_years = sorted({y for ys in years.values() for y in ys})
        r.note(f"{name}: statistical years in use: {all_years}")


def quality_lens_nulls(r: Report, ctx: dict, lenses: dict) -> None:
    if not ctx["owner"]:
        return
    cn = [i for i, o in enumerate(ctx["owner"]) if o >= 0]
    for lens in lenses.get("lenses", []):
        vals = lens.get("values") if isinstance(lens, dict) else None
        if not isinstance(vals, list) or len(vals) != ctx["n"] or not cn:
            continue
        nulls = sum(1 for i in cn if vals[i] is None)
        share = nulls / len(cn)
        if share == 1:
            r.note(f"lens {lens.get('id')}: no data yet (all {len(cn)} Chinese hexes are null)")
        elif share > LENS_NULL_WARN:
            r.warn(f"lens {lens.get('id')}: {share:.0%} of the Chinese hexes are null")
        else:
            r.ok(f"lens {lens.get('id')}: {share:.0%} of the Chinese hexes are null")


def quality_rivers(r: Report, ctx: dict) -> None:
    W, H = ctx["width"], ctx["height"]
    if not (is_num(W) and is_num(H)):
        return
    outside_all, stray = [], 0
    for rv in ctx["rivers"]:
        pts = rv.get("pts") if isinstance(rv, dict) else None
        if not isinstance(pts, list):
            continue
        inside = [0 <= pts[j] <= W and 0 <= pts[j + 1] <= H for j in range(0, len(pts) - 1, 2)]
        if not any(inside):
            outside_all.append(rv.get("name"))
        stray += inside.count(False)
    if outside_all:
        r.warn(f"rivers entirely outside the map: {len(outside_all)} ({_sample(outside_all)})")
    elif stray:
        r.warn(f"rivers: {stray} vertices outside the map")
    else:
        r.ok(f"rivers: all {len(ctx['rivers'])} inside the map")


#: 森林覆盖率这一项，用来跟 WorldCover 对照的是**第九次全国森林资源清查**的
#: 分省覆盖率：31 个省同一把尺子、同一时点，对照才有意义。各省公报自己报的
#: 那个现行值口径各省不同（天津 2025 年的公报写的是「一级管控区内森林覆盖率」，
#: 那是管控区里的覆盖率，不是全市的），不参与这一对照。
FOREST_COVER_METRIC = "forest_cover_census"


def quality_cover(r: Report, ctx: dict, provinces: list) -> None:
    """The land cover against the official forest coverage — as a hint, not a gate.

    ESA's "tree cover" and the 森林覆盖率 are not the same thing (the first
    counts every canopy, the second the surveyed 森林面积 per 《森林法实施条例》). So a gap of a few
    points is normal, and a bigger gap is not proof that the mapping or the
    projection is wrong — it is usually the caliber. This is reported as a
    hint: it tells a reader where the two numbers differ, it does not fail the
    build.

    对照用的是全国一把尺子的那一份（第九次全国森林资源清查的分省覆盖率），
    不是各省公报自己报的那个现行值——两把尺子不能比。
    """
    pct = ctx.get("pct")
    owner = ctx.get("owner")
    cover = ctx.get("cover")
    if not (isinstance(pct, dict) and isinstance(owner, list) and isinstance(cover, list)):
        return
    forest = pct.get("forest")
    if not isinstance(forest, list):
        return
    per_province: dict[int, list[int]] = {}
    for i, o in enumerate(owner):
        if o >= 0:
            per_province.setdefault(o, []).append(i)
    code_index = {s.get("code"): k for k, s in enumerate(ctx.get("states") or [])}
    compared = []
    for row in provinces:
        metric = (row.get("metrics") or {}).get(FOREST_COVER_METRIC)
        if not metric or metric.get("value") is None:
            continue
        index = code_index.get(row.get("code"))
        if index is None:
            continue
        cells = per_province.get(index)
        if not cells:
            continue
        share = sum(forest[i] for i in cells) / len(cells)
        compared.append((abs(share - metric["value"]), row.get("name"), metric["value"], share))
    if not compared:
        return
    compared.sort(reverse=True)
    worst = compared[0]
    text = (
        f"land cover: WorldCover 森林占比与省级森林覆盖率（{FOREST_COVER_METRIC}）"
        f"对照了 {len(compared)} 个省，"
        f"最大偏差 {worst[1]} {worst[3]:.1f}% 对 {worst[2]:.1f}%"
    )
    text += "（两者口径不同：ESA 计入疏林与人工林，清查口径是乔木林＋竹林＋国家特别规定的灌木林＋农田林网与四旁林木；对照的这一份 31 个省同一把尺子，可以横向比）"
    r.note(text)


# ---------------------------------------------------------------- entry point


def _load(r: Report, web_dir: Path, name: str, required: bool):
    p = web_dir / name
    if not p.exists():
        (r.fail if required else r.note)(
            f"{name}: missing" + ("" if required else " (optional, skipped)")
        )
        return None
    try:
        return json.loads(p.read_text())
    except ValueError as exc:
        r.fail(f"{name}: invalid JSON ({exc})")
        return None


LEVELS = ("PASS", "NOTE", "WARN", "FAIL")


def builder_checks() -> list[tuple[str, object]]:
    """(builder module name, check function) for every pipeline/build module that defines check(web_dir)."""
    import importlib
    import pkgutil

    from . import build as build_pkg

    out = []
    for m in sorted(pkgutil.iter_modules(build_pkg.__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{build_pkg.__name__}.{m.name}")
        fn = getattr(mod, "check", None)
        if callable(fn):
            out.append((m.name, fn))
    return out


def run_builder_checks(r: Report, web_dir: Path, checks=None) -> None:
    """Run each builder's check(web_dir) and add its lines to the report (prefixed with the builder name)."""
    checks = builder_checks() if checks is None else checks
    if not checks:
        return
    r.section("builder checks")
    for name, fn in checks:
        try:
            lines = fn(web_dir) or []
        except Exception as exc:  # a broken check must not hide the rest of the report
            r.fail(f"{name}: check() raised {type(exc).__name__}: {exc}")
            continue
        for item in lines:
            try:
                level, msg = item
            except (TypeError, ValueError):
                r.fail(f"{name}: check() returned {item!r}, expected (level, message)")
                continue
            level = str(level).upper()
            if level not in LEVELS:
                r.fail(f"{name}: unknown level {level!r} for: {msg}")
                continue
            r._add(level, f"{name}: {msg}")



def check_publish_readiness(r: Report, web_dir: Path, docs: dict) -> None:
    """发布前自检：产物是不是最新的，界面上出现的东西是不是都在。

    这一节是 2026-12-14 那一轮加的。那一轮交出去的东西里**有一个数是旧的**
    （改了档案里那一格却没重建），而闸门全绿——闸门查的是产物的**形状**，
    查不出产物**新不新**。

    所以这里查三件事：

    * **产物是从当前这版档案算出来的**：账本里记着构建时那批 `pipeline/config`
      的**内容指纹**，这里重算一遍，对不上就是「改了档案没重建」。
      比 mtime 不行：CI 里所有文件都是 checkout 的时间，一律相等。
    * **界面上真正出现的指标都在档案里**：指标表从前端代码里取（不手抄——
      2026-12-13 那一轮就是手抄漏了两个，抓到「面板渲染了档案里没有的指标」）。
    * **API 里给出的指标覆盖界面上出现的那些**：导出的表与面板是同一批指标。
    """
    from .core.panel import rendered_metrics
    from .core.store import config_fingerprint

    # ① 指纹
    # （账本不在 REQUIRED/OPTIONAL 里——`check` 平时不读它。这里自己读一份。）
    ledger = None
    ledger_path = Path(web_dir) / "provenance.json"
    if ledger_path.exists():
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            r.fail(f"provenance.json 不是合法的 JSON：{exc}")
    recorded = ledger.get("config_fingerprint") if isinstance(ledger, dict) else None
    current = config_fingerprint()
    if not recorded:
        r.fail(
            "provenance.json: 没记构建时那版档案的指纹——重新构建一次"
            "（python3 -m pipeline build --force）"
        )
    elif recorded != current:
        r.fail(
            "产物比档案旧：账本记的指纹与当前的 pipeline/config 对不上。"
            "改了档案却没重建，页面上是旧数——重新构建"
            "（python3 -m pipeline build --force）"
        )
    else:
        r.ok("产物是从当前这版档案算出来的（内容指纹对得上）")

    # ② 界面上真正出现的指标 ⊆ 档案里的指标
    root = Path(web_dir).parent.parent
    try:
        prov_keys, city_keys = rendered_metrics(root)
    except OSError as exc:
        r.fail(f"读前端源码失败：{exc}")
        return
    for scope, keys in (("provinces", prov_keys), ("cities", city_keys)):
        rows = docs.get(f"{scope}.json")
        if not isinstance(rows, list):
            continue
        have = {
            m
            for row in rows
            if isinstance(row, dict)
            for m in (row.get("metrics") or {})
        }
        missing = sorted(k for k in keys if k not in have)
        if missing:
            r.fail(f"{scope}: 面板渲染了这几个指标，档案里却没有：{missing}")
        elif keys:
            r.ok(f"{scope}: 面板渲染的 {len(keys)} 个指标都在档案里")

    # ③ 年鉴口径的指标都在索引里
    # （索引是「2026 版年鉴出版时照着什么重抄」的重抄清单。漏了一条 = 那张表
    #   出版时被忘了抄。）
    reg_path = CONFIG / "yearbook_tables.json"
    if reg_path.exists():
        try:
            reg = json.loads(reg_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            r.fail(f"yearbook_tables.json 不是合法的 JSON：{exc}")
            reg = None
        if reg is not None:
            # 索引分两段：《中国统计年鉴》的分地区表（全国一把尺子）与各省
            # 自己的年鉴里那一张只覆盖本省的表（一省一把尺子）。两段都算数。
            indexed = {
                col.get("metric")
                for section in ("tables", "provincial_tables")
                for table in reg.get(section) or []
                for col in table.get("columns") or []
            }
            used = set()
            for rows in (docs.get("provinces.json"), docs.get("states.json")):
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            for metric, rec in (row.get("metrics") or {}).items():
                                if isinstance(rec, dict) and "统计年鉴" in (rec.get("source") or ""):
                                    used.add(metric)
            missing = sorted(used - indexed)
            if missing:
                r.fail(f"年鉴口径的这几个指标没进 yearbook_tables.json：{missing}")
            elif used:
                r.ok(f"年鉴口径的 {len(used)} 个指标都在 yearbook_tables.json 里")

    # ④ API 的字段覆盖界面上出现的指标
    # （API 不在 web/data/ 里——它在 web/api/，`pipeline check` 看不到它，
    #   由构建器自己的 check 负责；这里自己读一份。）
    api_path = Path(web_dir).parent / "api" / "index.json"
    api_index = None
    if api_path.exists():
        try:
            api_index = json.loads(api_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            r.fail(f"api/index.json 不是合法的 JSON：{exc}")
    if isinstance(api_index, dict):
        fields = {
            f.get("key")
            for ds in api_index.get("datasets") or []
            if isinstance(ds, dict)
            for f in ds.get("fields") or []
            if isinstance(f, dict)
        }
        wanted = prov_keys | city_keys
        missing = sorted(k for k in wanted if k not in fields)
        if missing:
            r.fail(f"api/index.json: 面板上有的这几个指标，API 里没有：{missing}")
        elif wanted:
            r.ok(f"api/index.json: 面板上的 {len(wanted)} 个指标 API 里都有")

def run(
    web_dir: Path = WEB_DATA,
    interim_dir: Path = INTERIM,
    quiet: bool = False,
    builder_checks_=None,
) -> Report:
    """Run every check and return the report.

    builder_checks_: None = discover the builder check() functions (part 3); a list of (name, fn) to run those
    instead; [] to skip part 3.
    """
    r = Report(quiet)
    r.section("contracts")
    docs = {name: _load(r, web_dir, name, True) for name in REQUIRED}
    docs.update({name: _load(r, web_dir, name, False) for name in OPTIONAL})
    ctx = check_world(r, docs["world.json"]) if docs["world.json"] is not None else None
    source_ids = check_sources(r, docs["sources.json"]) if docs["sources.json"] is not None else None
    yield_keys = (
        check_nation(r, docs["nation.json"])
        if docs["nation.json"] is not None
        else list(REGION_YIELDS)
    )
    if docs["cities.json"] is not None:
        check_cities(r, docs["cities.json"], ctx, REGION_YIELDS)
    if docs["provinces.json"] is not None:
        check_provinces(r, "provinces.json", docs["provinces.json"], ctx, REGION_YIELDS)
    if docs["states.json"] is not None:
        check_provinces(r, "states.json", docs["states.json"], ctx, REGION_YIELDS)
    if (
        isinstance(docs["provinces.json"], list)
        and isinstance(docs["states.json"], list)
        and docs["provinces.json"] != docs["states.json"]
    ):
        r.fail("states.json and provinces.json must carry the same provinces")
    if docs["lenses.json"] is not None:
        check_lenses(r, docs["lenses.json"], ctx, source_ids)
    # 配置之间的约束：名册里的城市必须同时有今年的公报地址。
    check_city_roster(r)

    r.section("发布前自检")
    check_publish_readiness(r, web_dir, docs)

    r.section("data quality")
    if ctx is None:
        r.note("world.json unusable; skipping the data-quality report")
        run_builder_checks(r, web_dir, builder_checks_)
        return r
    metrics = sorted(
        {
            k
            for rows in (docs["provinces.json"], docs["cities.json"])
            if isinstance(rows, list)
            for row in rows
            if isinstance(row, dict)
            for k in (row.get("metrics") or {})
        }
    )
    if isinstance(docs["cities.json"], list):
        cities = [c for c in docs["cities.json"] if isinstance(c, dict)]
        quality_cities(r, ctx, cities)
        quality_coverage(r, "cities", cities, metrics)
        quality_years(r, "cities", cities, metrics)
    if isinstance(docs["provinces.json"], list):
        provinces = [p for p in docs["provinces.json"] if isinstance(p, dict)]
        quality_provinces(r, ctx, provinces)
        quality_coverage(r, "provinces", provinces, metrics)
        quality_years(r, "provinces", provinces, metrics)
        quality_cover(r, ctx, provinces)
    if isinstance(docs["lenses.json"], dict):
        quality_lens_nulls(r, ctx, docs["lenses.json"])
    quality_rivers(r, ctx)
    run_builder_checks(r, web_dir, builder_checks_)
    return r


def main(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM) -> int:
    r = run(web_dir, interim_dir)
    print(f"\ncheck: {r.count('PASS')} pass, {r.count('WARN')} warn, {r.count('FAIL')} fail")
    return 1 if r.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

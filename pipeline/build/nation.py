"""nation.json — the national yield board, built from the Civilization mapping.

The mapping itself lives in `pipeline/config/civ_mapping.json`, a hand-edited data
file: which Chinese statistic becomes which Civilization attribute. Nothing about
the mapping is written into the rendering code — the browser reads the yields
array that this builder produces, so changing the mapping is a one-file change.

Where a national figure comes from, in order of preference:

1. **the published national figure** — `pipeline/config/nation.json` holds what
   《中华人民共和国国民经济和社会发展统计公报》 and the ministries published for
   the country as a whole, each with its unit, statistical year and source;
2. **the sum of the provinces** — and only when every one of the 31 provinces
   carries the metric. A "national" total that silently covers half the country
   is not a national figure, so it stays `null` instead.

Two more rules apply:

* a metric that nobody published stays `null` — "not measured" is not zero;
* a **percentage** is never summed — 31 个省的覆盖率加起来没有意义，它只能
  来自公布的全国值（森林覆盖率的全国值就是 22.96%，来自年鉴表8-21 全国那一行）；
* a metric whose provinces disagree about the statistical year is not summed at
  all (see `stats.sum_canonical`), because a total nobody could cite is worse
  than no total.
"""

from __future__ import annotations

import json

from ..core.paths import CONFIG
from ..core.stats import CANONICAL_UNITS, NOT_SUMMABLE, canonical_record, load_config, sum_canonical
from ..core.store import load_interim, write_web

REQUIRES = ["_world"]
PRODUCES = ["nation.json", "civ_mapping.json"]

#: The metrics the national board shows as a number of their own.
NATIONAL_METRICS = (
    "population",
    "gdp",
    "gdp_per_capita",
    # 人均地区生产总价的年鉴那一把尺子（2024 年，31 个省同一时点）。表3-9 是
    # 分地区表，**没有全国那一行**，所以全国这一格取国家统计局 2024 年公报的
    # 全国人均地区生产总值（同年、同一定义）；它不是 31 个省相加——人均不能
    # 相加（见 core/stats.py 的 NOT_SUMMABLE）。
    "gdp_per_capita_yearbook",
    "gdp_primary",
    "gdp_secondary",
    "gdp_tertiary",
    "grain_output",
    "electricity",
    "patents",
    "rnd_spend",
    # 规模以上工业企业的 R&D 经费（2024 年）：表20-7 的全国那一行 22547.73 亿元
    # （225477333 万元）。⚠️ 与上面那一格（全社会、2025 年）**既不同口径也不同年**。
    "rnd_spend_industrial",
    "universities",
    # 普通高等学校数的年鉴那一把尺子（2024 年）：31 个省同一时点、同一口径。
    # 全国这一格取表里全国那一行 2870 所（不是 31 个省相加——虽然相加恰好
    # 也等于它，分毫不差，但全国那一格按规矩取表里印的那一行）。
    "universities_yearbook",
    "university_students",
    # 本专科在校生（2024 年）：31 个省同一把尺子、同一时点。全国这一格取表
    # 里全国那一行（3891.2568 万人），不是 31 个省相加。
    "university_students_yearbook",
    # 原煤产量（2024 年）：表9-19「分地区主要能源产品产量」的「原煤」一列，
    # 31 个省同一把尺子、同一时点。全国这一格取表里全国那一行 47.81 亿吨
    # = 478100 万吨（不是 31 个省相加——相加是 47.82，差 0.01 是各省四舍五入）。
    "coal_output",
    # 表9-19 的另外两列（2024 年，与原煤同一张表、同一把尺子）：天然气
    # 28 个省有（表里浙江、福建、西藏是空的），全国一行 2464.51 亿立方米；
    # 焦炭 27 个省有（表里北京、海南、西藏、青海是空的），全国一行
    # 48927.25 万吨。两格都取表里全国那一行，不是各省相加（相加恰好也等于
    # 2464.51；焦炭相加是 48927.28，差 0.03 是各省给到 0.01 万吨的舍入）。
    "natural_gas_output",
    "coke_output",
    # 表9-19 的「#水电」一列（2024 年，与发电量同一张表）：# 是「其中」——水电是
    # 发电量里的水电那一部分。30 个省有（表里上海是空的），全国一行
    # 14256.82 亿千瓦时；30 个省相加是 14256.81，差 0.01 是各省给到 0.01 的舍入。
    "hydro_output",
    "tourism_revenue",
    "port_throughput",
    "airport_passengers",
    "railway_km",
    "hsr_km",
    "road_km",
    "forest_cover",
    # 第九次全国森林资源清查（2014—2018）的分省覆盖率：全国一行 22.96%，与
    # 31 个省同一把尺子、同一时点。省那一层画的是这一格，全国这一格就得是
    # 同一把尺子。
    "forest_cover_census",
    # 2024 年全国森林草原湿地荒漠化普查（2026 版年鉴表8-21）：全国一行
    # 25.09%，**含港澳台**（表注2）。省那一层是同一把尺子的分省值 ⇒ 全国这一格
    # 必须是同一把尺子、同一时点。
    "forest_cover_2024",
    # 医疗卫生机构床位（2024 年）：31 个省同一把尺子、同一时点。全国这一格取
    # 表里全国那一行（1029.84 万张），不是 31 个省相加。
    "hospital_beds_yearbook",
    "urbanization_rate",
    "per_capita_income",
    "water_resources",
    "employed",
    "unemployment",
)


def load_mapping() -> dict:
    """The hand-written Civilization mapping (pipeline/config/civ_mapping.json)."""
    return json.loads((CONFIG / "civ_mapping.json").read_text(encoding="utf-8"))


def build() -> None:
    mapping = load_mapping()
    world = load_interim("_world")
    stat = load_config("provinces")  # {"<adcode>": {metric: record}}
    nat_stat = load_config("nation")  # {metric: record} — the published national figures
    rows = [stat.get(code, {}) for code in world["provinces"]]

    def published(metric: str) -> dict | None:
        """The national figure for a metric, from the national source, or None."""
        rec = nat_stat.get(metric)
        if not isinstance(rec, dict) or rec.get("value") is None:
            return None
        return rec

    def summed(metric: str) -> dict | None:
        """The national figure for a metric, as the sum of the provinces — only when
        every province carries it, and only when the metric can be added up at all."""
        if CANONICAL_UNITS.get(metric) == "%":
            return None  # 百分比不能相加：31 个省的覆盖率加起来没有意义
        if metric in NOT_SUMMABLE:
            return None  # 人均不能相加：31 个省的人均加起来没有意义
        total, unit, y = sum_canonical(rows, metric, require_all=True)
        if total is None:
            return None
        return {
            "value": total,
            "unit": unit,
            "year": y,
            "source": "各省市《国民经济和社会发展统计公报》合计",
            "url": "",
            "verified": False,
            "note": "由 31 个省级单位的同口径数字相加得到",
        }

    def national(metric: str) -> dict | None:
        """The national record for a metric: the published one, else the province sum."""
        rec = published(metric)
        if rec is not None:
            return canonical_record(rec, metric) or rec
        return summed(metric)

    # The national totals and their units, years and sources.
    nation = {}
    years = set()
    records = {}
    for key in NATIONAL_METRICS:
        rec = national(key)
        records[key] = rec
        nation[key] = rec["value"] if rec else None
        nation[f"{key}_unit"] = rec.get("unit") if rec else None
        nation[f"{key}_year"] = rec.get("year") if rec else None
        if rec and rec.get("year"):
            years.add(rec["year"])

    # The national per-capita figure: the published one, or the national GDP divided
    # by the national population — the two totals must be of the same year to be
    # divided at all.
    if nation["gdp_per_capita"] is None and nation["gdp"] is not None and nation["population"]:
        if nation["gdp_year"] == nation["population_year"]:
            nation["gdp_per_capita"] = round(nation["gdp"] / nation["population"] * 1e4, 1)
            nation["gdp_per_capita_unit"] = "元/人"
            nation["gdp_per_capita_year"] = nation["gdp_year"]

    # The three sectors of the national economy.
    by_industry = {}
    for key in ("gdp_primary", "gdp_secondary", "gdp_tertiary"):
        rec = national(key)
        by_industry[key] = {
            "value": rec["value"] if rec else None,
            "unit": rec.get("unit") if rec else None,
            "year": rec.get("year") if rec else None,
        }

    # The national Civilization attributes. A yield whose metric can be summed takes
    # the national total; a yield that only exists as a published percentage (the
    # forest cover) takes the published national figure; a yield that is a composite
    # of city attributes (民生, 城市特色) has no national value at all.
    nat_yields = {}
    for y in mapping["yields"]:
        metric = y.get("metric")
        if not y.get("national") or not metric:
            nat_yields[y["key"]] = None
            continue
        if y.get("summable"):
            rec = national(metric)
            nat_yields[y["key"]] = rec["value"] if rec else None
        else:
            rec = published(metric)
            nat_yields[y["key"]] = rec["value"] if rec else None

    nat_year = sorted(years)[-1] if years else None
    nation_doc = {
        "population": nation["population"],
        "population_unit": nation["population_unit"],
        "population_year": nation["population_year"],
        "gdp": nation["gdp"],
        "gdp_unit": nation["gdp_unit"],
        "gdp_year": nation["gdp_year"],
        "gdp_per_capita": nation["gdp_per_capita"],
        "gdp_per_capita_unit": nation["gdp_per_capita_unit"],
        "gdp_per_capita_year": nation["gdp_per_capita_year"],
        "growth": None,
        "growth_years": None,
        "unemployment": nation["unemployment"],
        "employed": nation["employed"],
        "jobs": {},
        "yields": nat_yields,
        "gdp_by_industry": {k: v["value"] for k, v in by_industry.items()},
        "gdp_industry_units": {k: v["unit"] for k, v in by_industry.items()},
        # Every national figure with its unit, statistical year and source, so that
        # the panel can show where a number came from.
        "records": {k: v for k, v in records.items() if v},
    }

    yields = []
    for y in mapping["yields"]:
        yields.append(
            {
                "key": y["key"],
                "icon": y["icon"],
                "emoji": y.get("emoji"),
                "label": y["label"],
                "color": y["color"],
                "unit": y["unit"],
                "unit_label": y.get("unit_label"),
                "civ": y["civ"],
                "metric": y["metric"],
                "national": bool(y.get("national")),
                "description": y["description"],
            }
        )

    industries = {k: v["label"] for k, v in mapping.get("industries", {}).items()}
    gdp_industries = dict(industries)

    doc = {
        "vintage": str(nat_year) if nat_year else None,
        "year": nat_year,
        "gdp_vintage": str(nation["gdp_year"]) if nation["gdp_year"] else None,
        "name": mapping.get("nation", {}).get("name", "中国"),
        "en": mapping.get("nation", {}).get("en", "China"),
        "nation": nation_doc,
        "yields": yields,
        "industries": industries,
        "gdp_industries": gdp_industries,
        "mapping_version": mapping.get("version"),
    }
    write_web("nation.json", doc)
    write_web("civ_mapping.json", mapping)

    missing = [k for k in ("population", "gdp") if nation_doc[k] is None]
    have = sum(1 for v in nat_yields.values() if v is not None)
    print(
        f"    national year {nat_year}; {have}/{len(nat_yields)} Civilization attributes with a value"
        + (f"; still missing: {', '.join(missing)}" if missing else "")
    )


if __name__ == "__main__":
    build()

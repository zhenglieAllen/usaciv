"""provenance.json — 这批数是怎么来的：一本账。

页面上每个数旁边有一枚小标记（机器读出 / 人工核对 / 沿用旧值 / 部委口径 /
年鉴口径），那枚标记是怎么算出来的，写在 `pipeline/core/provenance.py`。
这个文件是那本账的**明细**：逐个省、逐座城市、逐个指标，记着它的标记与年份。

三件规矩：

  * **句子在构建时算好。** 前端不自己编汇总——账本里写着一句话，前端原样显示。
  * **只有拿到的数才进账。** 没拿到的指标在 `gaps` 里，逐条写着为什么没拿到。
  * **不改数。** 这个文件不碰任何数值，只是给已有的数补一份「怎么来的」。
"""

from __future__ import annotations

from datetime import date

from ..core.provenance import LEVELS
from ..core.store import config_fingerprint, load_web, write_web

REQUIRES = ["provinces.json", "cities.json"]
PRODUCES = ["provenance.json"]

#: 标记在账本里的次序——先说数据多新，再说数怎么来的。
LEVEL_ORDER = ("mined", "manual", "carried", "ministry", "yearbook")


def _entries(rows: list[dict]) -> tuple[dict, dict, dict]:
    """(逐条明细, 按标记的计数, 按年份的计数)。"""
    detail: dict[str, dict] = {}
    by_level: dict[str, int] = {}
    by_year: dict[str, int] = {}
    for row in rows:
        code = str(row.get("code") or row.get("id") or "")
        metrics = row.get("metrics") or {}
        entry: dict[str, dict] = {}
        for key, rec in metrics.items():
            if not isinstance(rec, dict):
                continue
            level = rec.get("level")
            if not level:
                continue
            entry[key] = {"level": level, "year": rec.get("year")}
            by_level[level] = by_level.get(level, 0) + 1
            year = rec.get("year")
            if isinstance(year, int):
                by_year[str(year)] = by_year.get(str(year), 0) + 1
        if entry:
            detail[code] = entry
    return detail, by_level, by_year


def _scope_summary(rows: list[dict]) -> dict:
    """一个范围（省 / 市）的汇总：多少个数、按标记多少、按年份多少。"""
    _detail, by_level, by_year = _entries(rows)
    gaps = sum(len(r.get("gaps") or {}) for r in rows)
    na = sum(len(r.get("na") or {}) for r in rows)
    return {
        "total": sum(by_level.values()),
        "by_level": {k: by_level[k] for k in LEVEL_ORDER if k in by_level},
        "by_year": dict(sorted(by_year.items())),
        "gaps": gaps,
        "na": na,
    }


def _summary_line(summary: dict) -> str:
    """一句话的全局总览。构建时算好，前端原样显示。"""
    total = summary["total"]
    parts = []
    for key in LEVEL_ORDER:
        n = summary["by_level"].get(key, 0)
        if n:
            parts.append(f"{n} 个{LEVELS[key]['label']}")
    years = summary["by_year"]
    newest = max(years, key=int) if years else None
    newest_part = f"其中 {years.get(newest, 0)} 个是 {newest} 年的。" if newest else ""
    na = summary.get("na") or 0
    na_part = f"另有 {na} 项不适用（这一项对那个地方本来就没有）。" if na else ""
    return f"{total} 个数里，{'、'.join(parts)}；{newest_part}{na_part}"


def build() -> None:
    provinces = load_web("provinces.json") or []
    cities = load_web("cities.json") or []

    prov_detail, prov_level, prov_year = _entries(provinces)
    city_detail, city_level, city_year = _entries(cities)

    by_level: dict[str, int] = {}
    for src in (prov_level, city_level):
        for k, v in src.items():
            by_level[k] = by_level.get(k, 0) + v
    by_year: dict[str, int] = {}
    for src in (prov_year, city_year):
        for k, v in src.items():
            by_year[k] = by_year.get(k, 0) + v

    summary = {
        "total": sum(by_level.values()),
        "by_level": {k: by_level[k] for k in LEVEL_ORDER if k in by_level},
        "by_year": dict(sorted(by_year.items())),
        "gaps": sum(len(r.get("gaps") or {}) for r in provinces) + sum(len(r.get("gaps") or {}) for r in cities),
        "na": sum(len(r.get("na") or {}) for r in provinces) + sum(len(r.get("na") or {}) for r in cities),
        "provinces": _scope_summary(provinces),
        "cities": _scope_summary(cities),
    }

    write_web(
        "provenance.json",
        {
            "generated": date.today().isoformat(),
            "vintage": max((int(y) for y in by_year), default=None),
            # 这一版的数是从**哪一版档案**算出来的。改了档案却没重建，
            # 产物就是旧的——闸门查形状查不出来，指纹查得出（check.py 的
            # 「发布前自检」一节）。
            "config_fingerprint": config_fingerprint(),
            "levels": [{"id": k, **LEVELS[k]} for k in LEVEL_ORDER],
            "summary": summary,
            "summary_line": _summary_line(summary),
            "provinces": prov_detail,
            "cities": city_detail,
        },
    )
    print(f"    {summary['total']} 个数：{_summary_line(summary)}")


if __name__ == "__main__":
    build()

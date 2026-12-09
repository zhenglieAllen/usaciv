"""history.json —— 历年时间轴。

时间轴上的每一个点都是某一份《国民经济和社会发展统计公报》里的某一句话：
2024 年的数从 2024 年那份公报里读出来（`pipeline/sources/history_bulletins.py`，
与今年这一批**同一套规则**），2025 年的数是档案里复核过的那批
（`pipeline/config/provinces.json` 与 `cities.json`）。

三条规矩：

  * **只有两年都有的指标才上时间轴**——一个点不叫时间轴。
  * **口径一致才有可比性**。往年与今年用同一套规则，同一个指标的护栏
    （「民航客运量不是机场旅客吞吐量」「垃圾焚烧发电量不是全省发电量」……）
    对两年同样生效；读不出来的年份就缺着，不拿别的年份的数顶上去。
  * **出处跟着点走**：每个点带自己的年份、单位、来源与链接，读者能一路
    点回那份公报里的那一句。
"""

from __future__ import annotations

from ..core.stats import METRIC_LABELS, load_config
from ..core.store import load_interim, write_web

#: 往年那批数由这个数据源读出来（今年那批在 config 里）。
REQUIRES = ["history_bulletins"]
PRODUCES = ["history.json"]


def _series(records: dict, current: dict) -> dict[str, list[dict]]:
    """One region's metrics, each a list of points by year."""
    by_metric: dict[str, dict[int, dict]] = {}
    for year, metrics in (records or {}).items():
        for metric, rec in metrics.items():
            if not isinstance(rec, dict) or rec.get("value") is None:
                continue
            by_metric.setdefault(metric, {})[int(year)] = rec
    for metric, rec in (current or {}).items():
        if not isinstance(rec, dict) or rec.get("value") is None:
            continue
        year = rec.get("year")
        if not isinstance(year, int):
            continue
        # 档案里那个数是复核过的：与往年的同一年撞上时，以它为准。
        by_metric.setdefault(metric, {})[year] = rec
    out: dict[str, list[dict]] = {}
    for metric, points in by_metric.items():
        if len(points) < 2:
            continue
        out[metric] = [
            {
                "year": year,
                "value": points[year]["value"],
                "unit": points[year].get("unit"),
                "source": points[year].get("source"),
                "url": points[year].get("url"),
                "note": points[year].get("note"),
                "label": METRIC_LABELS.get(metric, metric),
            }
            for year in sorted(points)
        ]
    return out


def build() -> None:
    history = load_interim("history_bulletins").get("records", {})
    provinces = load_config("provinces")
    cities = load_config("cities")

    out: dict = {"schema": "chinaciv-history/1", "lang": "zh", "provinces": {}, "cities": {}}
    years: set[int] = set()
    for scope, key in (("province", "provinces"), ("city", "cities")):
        cfg = provinces if scope == "province" else cities
        rows = history.get(scope, {})
        for code, current in cfg.items():
            if not isinstance(current, dict):
                continue
            series = _series(rows.get(code) or {}, current)
            if not series:
                continue
            out[key][code] = series
            for points in series.values():
                years.update(p["year"] for p in points)
    out["years"] = sorted(years)

    write_web("history.json", out)
    n_prov = len(out["provinces"])
    n_city = len(out["cities"])
    points = sum(len(p) for r in out["provinces"].values() for p in r.values())
    points += sum(len(p) for r in out["cities"].values() for p in r.values())
    print(
        f"    历年时间轴：{len(out['years'])} 个年份（{', '.join(str(y) for y in out['years'])}），"
        f"{n_prov} 个省、{n_city} 座城市，{points} 个点"
    )


if __name__ == "__main__":
    build()

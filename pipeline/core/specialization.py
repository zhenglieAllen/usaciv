"""城市特色产业 —— 由真实数据按规则算出来，不是人工指定，也不是模型编的。

一条规则长这样（写在 `pipeline/config/specialization.json` 里，是可读可改的数据文件）：

    {
      "id": "manufacturing",
      "label": "制造业中心",
      "conditions": [
        {"metric": "gdp_secondary", "ratio_of": "gdp", "min": 0.40}
      ],
      "evidence": ["gdp_secondary", "gdp"]
    }

条件有三种，都只用真实统计数字：

* `{"metric": m, "min": x}` / `{"max": x}` —— 这个指标本身不低于 / 不高于 x；
* `{"metric": m, "ratio_of": other, "scale": k, "min": r}` —— 这个指标除以另一个
  指标（可带倍数）后不小于 r。人口这个指标的单位是「万人」，所以「每万人专利数」
  就是 `专利 ÷ 人口`（scale 取 1），不要再乘 10000；
* `{"metric": m, "percentile_min": p}` —— 这个指标在同期同类地区里排在第 p
  百分位以上（城市之间比城市，省份之间比省份）。

规则命中才显示标签，没命中就不显示；命中的每一条都带着它用的数字作为证据，
界面上可以点开看这个「制造业中心」是根据哪个数、哪一年、哪个来源算出来的。

数字不够时（指标为 null）规则不算命中——缺数据不等于达标。
"""

from __future__ import annotations

from .stats import METRICS


def _percentile(values: list[float], p: float) -> float | None:
    """The p-th percentile of `values` (0..1), or None when there is nothing to compare."""
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    idx = p * (len(vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (idx - lo)


def _condition_met(cond: dict, values: dict, peers: dict) -> tuple[bool, dict | None]:
    """(does it hold, the number it was judged by)."""
    metric = cond.get("metric")
    if metric not in METRICS:
        return False, None
    v = values.get(metric)
    if v is None:
        return False, None  # 没拿到数字：不等于达标

    if "percentile_min" in cond:
        p = cond["percentile_min"]
        threshold = _percentile(peers.get(metric, []), p)
        if threshold is None:
            return False, None
        return v >= threshold, {"metric": metric, "value": v, "peer_threshold": threshold, "percentile_min": p}

    if "ratio_of" in cond:
        other = values.get(cond["ratio_of"])
        if other in (None, 0):
            return False, None
        scale = cond.get("scale", 1)
        r = v / other * scale
        bound = cond.get("min", cond.get("max"))
        ok = (r >= bound) if "min" in cond else (r <= bound)
        return ok, {"metric": metric, "value": v, "ratio_of": cond["ratio_of"], "ratio_value": r, "scale": scale}

    if "min" in cond:
        return v >= cond["min"], {"metric": metric, "value": v, "min": cond["min"]}
    if "max" in cond:
        return v <= cond["max"], {"metric": metric, "value": v, "max": cond["max"]}
    return False, None


def _fill_placeholders(description: str, rule: dict, peers: dict) -> str:
    """把描述里的 `{n}` 换成「这个指标有数的那些城市有多少座」。

    ⭐ 那个数**不该手写**——手写的会自己变旧（这一族曾经写死「首批 21 个城市」，
    而城市名册早就是 37 座）。`peers` 是同一类地区里这个指标**有值的那些**
    （缺数的不进 peers），所以它的长度就是那个数。
    """
    if "{n}" not in description:
        return description
    metric = None
    for cond in rule.get("conditions", []):
        if cond.get("metric"):
            metric = cond["metric"]
            break
    n = len(peers.get(metric) or []) if metric else 0
    return description.replace("{n}", str(n))


def evaluate(rules: list[dict], values: dict, peers: dict) -> list[dict]:
    """The rules `values` matches, most distinctive first.

    `values` is {metric: value} for one city or province; `peers` is
    {metric: [values of the same kind]} so percentile conditions have something to
    compare against. Every returned rule carries the evidence it was judged on.
    """
    hits = []
    for rule in rules:
        evidence = []
        ok = True
        for cond in rule.get("conditions", []):
            passed, num = _condition_met(cond, values, peers)
            if not passed:
                ok = False
                break
            if num:
                evidence.append(num)
        if not ok:
            continue
        hits.append(
            {
                "id": rule["id"],
                "label": rule["label"],
                "emoji": rule.get("emoji"),
                "civ": rule.get("civ"),
                "description": _fill_placeholders(rule.get("description", ""), rule, peers),
                "priority": rule.get("priority", 0),
                "evidence": evidence,
            }
        )
    hits.sort(key=lambda h: (-h["priority"], h["id"]))
    return hits


def load_rules(config: dict, scope: str = "city") -> list[dict]:
    """The rules of one scope (city / province) from the hand-edited config."""
    return [r for r in config.get("rules", []) if r.get("scope", "city") == scope]


def specialize(rows: list[tuple[str, dict]], config: dict, scope: str = "city") -> dict:
    """The specialisation of every row, keyed by code.

    `rows` is [(code, {metric: value})] for one kind of area (cities, or
    provinces). The peers for the percentile rules are the other rows of the same
    kind — a city is compared with cities, a province with provinces.
    """
    rules = load_rules(config, scope)
    peers: dict[str, list[float]] = {}
    for _code, values in rows:
        for metric, v in values.items():
            if v is not None:
                peers.setdefault(metric, []).append(v)
    out = {}
    for code, values in rows:
        hits = evaluate(rules, values, peers)
        out[code] = {
            "labels": hits,
            "primary": hits[0]["label"] if hits else None,
        }
    return out

"""api/index.json + api/regions.json —— 给别人的数。

最小 API，两个文件：

  * ``index.json``   索引：有哪些数据、每项什么口径、怎么取；
  * ``regions.json`` 省级统计数据：31 个省、27 项指标，每个数带着自己的
    年份、公报名与原文链接。

三条规矩：

  * **单位一律换算成规范单位**（万人、亿元……）。各省公报表述不同，出口时统一；
    换算过的记下 ``converted_from``，让人知道原文写的是什么。
  * **出处跟着数走**。没有年份、没有出处的数不发。
  * **没拿到的不发**。``null`` 不进 API——``missing`` 里逐个列出哪一项没拿到，
    使用者不必猜「0 是什么意思」。

数据来自 ``web/data/provinces.json``（省档案：人工转录 + 公报自动读数合并的
结果），所以 API 与地图上画的是同一批数。
"""

from __future__ import annotations

import json
from datetime import date

from ..core.paths import WEB_API
from ..core.stats import CANONICAL_UNITS, METRIC_LABELS, METRICS, canonical
from ..core.store import load_web, write_json

#: 这两个文件由别的 builder 产出；写在这里，构建顺序就排在它们后面。
REQUIRES = ["provinces.json", "lenses.json"]
PRODUCES = ["api/index.json", "api/regions.json"]

#: API 版本。改了字段的形状才动它（改数不动它）。
API_VERSION = "1.0"

#: 站点地址。放在 index.json 里，别人不必猜路径。
BASE_URL = "https://zhenglieallen.github.io/usaciv/api/"

#: 口径说明——放在 index.json 里，用数据的人不必翻源码。
NOTES = [
    "每个数都带自己的统计年份：各省公布的时间不一定相同，同一个指标画在同一张"
    "图上时，有的省可能还停在旧年份。",
    "单位一律是规范单位（人口万人、GDP 亿元、粮食万吨……）。原文用别的单位写的，"
    "记录里的 converted_from 说明原文写的是什么。",
    "没拿到的指标不进数据：每个省另有 missing 列表，写明哪几项是「未获取」"
    "（不是 0）。",
    "公路里程与铁路营业里程用的是《中国统计年鉴》的分省口径，不是各省公报里的"
    "数——各省公报在这两项上与年鉴不同。",
    "每个数还带一个等级（level）：机器读出 / 人工核对 / 沿用旧值 / 部委口径 / "
    "年鉴口径——它说明这个数是谁读出来的、用的是哪把尺子。",
    "数据来自各省统计局、国家统计局公布的统计公报与统计年鉴，版权归原出处；"
    "每条记录都带着原文链接。",
]

#: 地图本身用的数据文件，发布在同一个站点上，一并告诉别人去哪儿取。
MAP_DATA = [
    ("world.json", "六边形地图的格子、归属与高程"),
    ("provinces.json", "省档案：31 个省的全部指标与排名"),
    ("cities.json", "城市：坐标、产出与所属省"),
    ("lenses.json", "23 个数据图层：每层的指标、单位与色阶"),
    ("discoveries.json", "地图自己算出来的结论（极值、差距、缺口、反差）"),
    ("sources.json", "每一个数出自哪一份文件"),
]


def _record(metrics: dict, key: str) -> tuple[dict | None, str]:
    """一条指标记录，换算成规范单位。

    返回 (记录, 跳过的原因)。跳过的原因非空时，这条数**不进 API**——把一个
    换不成规范单位的数原样发出去，等于发了一个量级不对的数。
    """
    m = metrics.get(key)
    if not isinstance(m, dict) or m.get("value") is None:
        return None, ""
    val, unit = canonical(metrics, key)
    if val is None:
        return None, f"单位「{m.get('unit')}」换不成规范单位「{CANONICAL_UNITS.get(key)}」"
    rec = {
        # 六位小数：换算过的数（人 → 万人）会带上浮点噪声（183376 × 1e-4 =
        # 18.337600000000002），那是算出来的痕迹，不是数的一部分。
        "value": round(val, 6),
        "unit": unit,
        "year": m.get("year"),
        "source": m.get("source"),
        "url": m.get("url"),
        # 这个数怎么来的：机器读出 / 人工核对 / 沿用旧值 / 部委口径 / 年鉴口径。
        # 用数据的人第一件事就是问「这个数能不能用」——等级就是答案。
        "level": m.get("level"),
    }
    if m.get("unit") and m.get("unit") != unit:
        rec["converted_from"] = m["unit"]
    if m.get("note"):
        rec["note"] = m["note"]
    # 档案全文（`archive`）：这一格的完整查证链。**界面上它折叠着，
    # 但 API 必须带上**——API 是「这个数能追到出处」这条承诺的机器可读那一份，
    # 藏起来等于把最硬的证据挪到读者看不见的地方。
    if m.get("archive"):
        rec["archive"] = m["archive"]
    if m.get("verified"):
        rec["verified"] = True
    return rec, ""


def assemble(provinces: list[dict]) -> tuple[dict, list[dict], list[str]]:
    """把省档案摊成 API 的两个文档。纯函数——不写文件，方便测试。

    返回 (index, regions, skipped)。skipped 是换不成规范单位、因而不进 API
    的那些数（连同原因）；它们**不是**没拿到，所以不算 missing。
    """
    regions = []
    coverage: dict[str, int] = {}
    years: set[int] = set()
    skipped: list[str] = []

    for p in provinces:
        metrics = p.get("metrics") or {}
        out_metrics: dict[str, dict] = {}
        missing: list[str] = []
        for key in METRICS:
            rec, why = _record(metrics, key)
            if rec is None:
                if why:
                    skipped.append(f"{p.get('short') or p.get('code')}·{key}（{why}）")
                else:
                    missing.append(key)
                continue
            out_metrics[key] = rec
            coverage[key] = coverage.get(key, 0) + 1
            if isinstance(rec.get("year"), int):
                years.add(rec["year"])
        regions.append(
            {
                "code": p["code"],
                "name": p.get("name"),
                "short": p.get("short"),
                "abbr": p.get("abbr"),
                "en": p.get("en"),
                "metrics": out_metrics,
                # 没拿到的指标：明写出来，不让人以为「没有这一项」。
                "missing": missing,
            }
        )

    vintage = max(years) if years else None

    fields = [
        {
            "key": key,
            "label": METRIC_LABELS.get(key, key),
            "unit": CANONICAL_UNITS.get(key),
            "coverage": coverage.get(key, 0),
        }
        for key in METRICS
    ]

    index = {
        "title": "ChinaCiv 数据 API",
        "description": (
            "中国 31 个省级行政区的公开统计数据，取自各省统计局与国家统计局公布的"
            "统计公报与统计年鉴。每个数带着自己的年份与出处。"
        ),
        "version": API_VERSION,
        "generated": date.today().isoformat(),
        "vintage": vintage,
        "base_url": BASE_URL,
        "datasets": [
            {
                "id": "regions",
                "title": "省级统计数据",
                "description": (
                    f"{len(regions)} 个省、{len(METRICS)} 项指标；每条记录带单位、"
                    "统计年份、公报名与原文链接。"
                ),
                "format": "json",
                "path": "regions.json",
                "rows": len(regions),
                "fields": fields,
            }
        ],
        "metrics": fields,
        "notes": NOTES,
        "map_data": [{"path": f"../data/{p}", "description": d} for p, d in MAP_DATA],
        "examples": [
            {
                "title": "取全部省级数据",
                "curl": f"curl {BASE_URL}regions.json",
            },
            {
                "title": "只看人口这一项（jq）",
                "curl": (
                    f"curl -s {BASE_URL}regions.json "
                    "| jq '.regions[] | {name, pop: .metrics.population.value}'"
                ),
            },
        ],
    }
    return index, regions, skipped


def build() -> None:
    provinces = load_web("provinces.json")
    index, regions, skipped = assemble(provinces)

    write_json(WEB_API / "index.json", index)
    write_json(
        WEB_API / "regions.json",
        {
            "title": "ChinaCiv 省级统计数据",
            "version": API_VERSION,
            "generated": index["generated"],
            "vintage": index["vintage"],
            "regions": regions,
        },
    )
    n_numbers = sum(len(r["metrics"]) for r in regions)
    print(
        f"    {len(regions)} 个省，{n_numbers} 个数"
        + (f"；跳过了 {len(skipped)} 条换不成规范单位的" if skipped else "")
    )
    for s in skipped:
        print(f"      · {s}")


def check(web_dir) -> list[tuple[str, str]]:
    """检查这份 API：该有的出处一个不少，单位是规范单位，缺的不是 0。"""
    from pathlib import Path

    out: list[tuple[str, str]] = []
    api_dir = Path(web_dir).parent / "api"
    index_path, regions_path = api_dir / "index.json", api_dir / "regions.json"
    for p in (index_path, regions_path):
        if not p.exists():
            return [("FAIL", f"{p.name} is missing — run: python3 -m pipeline build api")]
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
        doc = json.loads(regions_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [("FAIL", f"api JSON is invalid ({exc})")]

    regions = doc.get("regions") or []
    if not regions:
        return [("FAIL", "regions.json has no regions")]

    no_source, no_year, bad_unit, value_not_num, no_level = [], [], [], [], []
    for r in regions:
        for key, rec in (r.get("metrics") or {}).items():
            if not isinstance(rec, dict):
                continue
            if not isinstance(rec.get("value"), (int, float)):
                value_not_num.append(f"{r.get('short')}·{key}")
            if not rec.get("source"):
                no_source.append(f"{r.get('short')}·{key}")
            if not isinstance(rec.get("year"), int):
                no_year.append(f"{r.get('short')}·{key}")
            if not rec.get("level"):
                no_level.append(f"{r.get('short')}·{key}")
            canon = CANONICAL_UNITS.get(key)
            if canon and rec.get("unit") != canon:
                bad_unit.append(f"{r.get('short')}·{key}（{rec.get('unit')}）")
    problems = {
        "没有出处的数": no_source,
        "没有年份的数": no_year,
        "单位不是规范单位": bad_unit,
        "值不是数": value_not_num,
        "没有来源等级的数": no_level,
    }
    bad = {label: items for label, items in problems.items() if items}
    if bad:
        for label, items in bad.items():
            out.append(("FAIL", f"{len(items)} 个{label}：{', '.join(items[:6])}"))
    else:
        out.append(("PASS", f"每个数都带出处、年份、来源等级与规范单位（{len(regions)} 个省）"))

    # 索引说的数据集必须真的在。
    for ds in index.get("datasets") or []:
        target = api_dir / (ds.get("path") or "")
        if not target.exists():
            out.append(("FAIL", f"index.json 指向的 {ds.get('path')} 不存在"))
    if index.get("vintage") != doc.get("vintage"):
        out.append(("FAIL", "index.json 与 regions.json 的 vintage 不一致"))
    else:
        out.append(("PASS", f"索引与数据的年份一致（{index.get('vintage')}）"))

    # 缺的要写进 missing，不能悄悄发 0。
    bad_missing = [
        r.get("short") for r in regions if not isinstance(r.get("missing"), list)
    ]
    if bad_missing:
        out.append(("FAIL", f"{len(bad_missing)} 个省没有 missing 列表：{', '.join(bad_missing[:6])}"))
    else:
        total_missing = sum(len(r["missing"]) for r in regions)
        out.append(("NOTE", f"{total_missing} 个「未获取」的指标在 missing 里，没有当成 0 发出去"))
    return out


if __name__ == "__main__":
    build()

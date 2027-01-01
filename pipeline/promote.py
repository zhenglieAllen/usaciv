"""把从统计公报里读出来的数写回 `pipeline/config/provinces.json`。

一年的刷新是这样走完的：

1. `python3 -m pipeline fetch province_bulletins` —— 改了 `config/bulletins.json`
   里的地址才需要重下；
2. `python3 -m pipeline process province_bulletins` —— 规则从正文和表格里把数
   读出来，写进 `data/interim/province_bulletins.json`；
3. **人看一遍**：读出来的数与上一年人工转录的值逐条比一遍（同一指标、同一个
   省，比的是「有没有道理」），不合常理的挑出来查清是公报改了格式还是规则
   漏了。复核过的批次，`tests/fixtures/mined_bulletins.json` 记着；
4. `python3 -m pipeline.promote --apply` —— 把复核过的数写回 config。

为什么写回 config：`provinces.json` 是「核对过的数」的所在，是**验收标准**
（规则读同一份公报，读出来的数必须和它一样），也是某个省某项指标的**兜底**
（新公报没提这一项时，面板上留的是它连同它自己的年份）。不写回去的话，
明年的验收标准还是 2024 年的数，明年读出来的 2026 年只能跟 2024 年比，
中间那一年凭空消失。

写回的三条规矩：

* **同一年不动**。config 里那个数是核对过的；读出来的数与它同年却不一样，
  是**冲突**，报出来，不覆盖（多半是某一边的口径错了，人来判）。
* **不由公报说了算的几项不写回**。公路里程与铁路营业里程用年鉴的分省口径，
  港口货物吞吐量用交通运输部的口径，公报里的数不采信（各省公报在这几项上
  取整或口径本就不同）——见 `core/stats.py` 的 `CALIBER_GUARD`。
* 写回去的数**带着它被读出来的那一句原文**，出处与年份逐条记着。

默认只报不改（dry run），看过再说 `--apply`。
"""

from __future__ import annotations

import json
import sys

from .core.paths import CONFIG, ROOT
from .core.stats import CALIBER_GUARD, METRICS, canonical, load_config

INTERIM = ROOT / "data" / "interim" / "province_bulletins.json"
PROVINCES = CONFIG / "provinces.json"
CITIES = CONFIG / "cities.json"

#: 这两项用年鉴的分省口径，不采公报里的数——与 build/provinces.py 同一套。
#: 集合本身在 core/stats.py 里：免得三处各写一份、改一处漏一处。

#: 每个省的指标字段都一样：core/stats.py 的 METRICS。
#: （`employed` 从前是排除在外面的——那时它**只有全国口径**；2026-12-25 那一轮
#: 之二补上了《中国统计年鉴2026》表4-3 的分省值，省这一层有这一格了。）
PROVINCE_METRICS = [
    m
    for m in METRICS
    # 城市这一层才有的三个「市政·绿化」指标：住建部《中国城市建设统计年鉴》
    # 表1-1-1 是**按城市分列**的表（37 座城市），省那一层没有可对照的数；
    # 而「建成区」本身就是**城市**的概念——省没有建成区。
    # ⇒ 这一层不设这三个指标（与 `employed`、`forest_cover_2024` 同一处理：
    #   这一层没有那张表 ⇒ 这一层不设这个指标）。
    if m not in ("green_cover_rate", "green_space_rate", "park_green_per_capita")
]

#: 城市的指标字段：与省的一样，只是没有「城镇新增就业」「城镇调查失业率」
#: （城市的公报不报这两个）、与「就业人员」「森林覆盖率（2024 年普查）」
#: （**那两张都是分省表，没有分市数据**）。
#: 挖掘器读到的这几项不写进城市档案——档案的字段是固定的，浏览器与测试都按
#: 这个字段表走。
#: 旅游收入的两个口径**城市也是两格**（`tourism_revenue` 全口径、
#: `tourism_revenue_domestic` 国内口径）：城市档案把两个口径分开摆，界面上
#: 也是两行，读者看得见本市报的是哪一格。
CITY_METRICS = [
    m
    for m in METRICS
    if m not in ("new_jobs", "employed", "unemployment", "forest_cover_2024")
]


def _order_key(metric: str) -> tuple[int, str]:
    """指标在 config 里的位置：按 core/stats.py 的 METRICS 顺序。"""
    try:
        return (METRICS.index(metric), "")
    except ValueError:
        return (len(METRICS), metric)


def _sorted_metrics(metrics: dict) -> list[str]:
    return sorted(metrics, key=_order_key)


def mined(scope: str = "province") -> tuple[dict[str, dict[str, dict]], str]:
    """管线这一轮读出来的数：{省: {指标: 记录}}，以及中间文件的处理时间。"""
    if not INTERIM.exists():
        raise SystemExit(
            "还没有中间文件——先跑 `python3 -m pipeline process province_bulletins`"
        )
    data = json.loads(INTERIM.read_text(encoding="utf-8"))
    return data.get("data", {}).get("records", {}).get(scope, {}), data.get("processed", "")


def _same_value(old: dict, new: dict, metric: str) -> bool:
    """旧记录与新记录说的是不是同一个数（单位不同也算同一个）。"""
    a, _u1 = canonical({metric: old}, metric)
    b, _u2 = canonical({metric: new}, metric)
    if a is None or b is None:
        return False
    return abs(a - b) <= max(1e-9, abs(a) * 1e-9)


def plan(config: dict, records: dict, take_mined: set[tuple[str, str]] | None = None,
         metrics: list[str] | None = None, skip: set[tuple[str, str]] | None = None,
         skip_caliber: bool = True) -> tuple[list[dict], list[dict]]:
    """要写回的那些，以及写回前得由人判的那些（同年的冲突）。

    `take_mined` 是人判过的那些「同年却不一样」：以读出来的数为准。山西的
    森林覆盖率就是这样——2024 年的公报里 22.2% 是**2023 年末**的数（记在
    2024 名下），2025 年的公报里 22.8% 是 **2024 年末**的数（脚注[14]说明
    来自 2024 年度森林草原湿地荒漠化普查成果）。两个数不是同一年，撞的是
    记年份的规矩不同：以读出来的为准，把新的那个数写回去。

    `skip` 是人判过的那些「读出来的数是另一个口径」：不写回，config 里那个
    核对过的数留着（城市档案里那些）。`metrics` 是这一份档案的指标字段表。

    `skip_caliber` 是「不由公报说了算」那一道护栏（core/stats.py 的
    CALIBER_GUARD）：省档案里公路里程与铁路营业里程用《中国统计年鉴》的分省
    口径，港口货物吞吐量用交通运输部的口径，公报里的数不采信（各省公报在这
    几项上取整或口径本就不同）。**城市档案里公路与铁路本来就是公报口径**
    （没有分市年鉴数据），所以城市不跳过它们——写回的是同一个口径，不会混。
    """
    take_mined = take_mined or set()
    skip = skip or set()
    changes: list[dict] = []
    conflicts: list[dict] = []
    for code, row in sorted(config.items()):
        if not isinstance(row, dict):
            continue
        got = records.get(code) or {}
        for metric in _sorted_metrics(got):
            if skip_caliber and metric in CALIBER_GUARD:
                continue
            if metrics is not None and metric not in metrics:
                continue
            if (code, metric) in skip:
                continue
            new = got[metric]
            if not isinstance(new, dict) or new.get("value") is None:
                continue
            old = row.get(metric)
            if isinstance(old, dict) and old.get("value") is not None:
                old_year = old.get("year")
                new_year = new.get("year")
                if isinstance(old_year, int) and isinstance(new_year, int):
                    if old_year > new_year:
                        continue  # config 更新，不动
                    if old_year == new_year:
                        if _same_value(old, new, metric):
                            continue  # 同一年同一个数，config 里的不动
                        if (code, metric) not in take_mined:
                            conflicts.append({"code": code, "metric": metric, "old": old, "new": new})
                            continue  # 同一年却不一样，是冲突，人来判
                        changes.append({"code": code, "metric": metric, "old": old, "new": new})
                        continue
            changes.append({"code": code, "metric": metric, "old": old, "new": new})
    return changes, conflicts


def apply(config: dict, changes: list[dict], metrics: list[str] | None = None) -> dict:
    """把 changes 写进 config（不动别的）。返回写回后的 config。

    每个省的指标字段都一样：少了的补成 null（未获取），这样浏览器的指标
    字典、面板与测试都不必为某个省少一个字段操心。
    """
    for change in changes:
        code, metric = change["code"], change["metric"]
        row = config[code]
        row[metric] = dict(change["new"])
    for code, row in config.items():
        if not isinstance(row, dict):
            continue
        for metric in metrics or PROVINCE_METRICS:
            row.setdefault(metric, None)
        # 键按 METRICS 的顺序排，和这个文件本来的样子一致。
        config[code] = {k: row[k] for k in _sorted_metrics(row)}
    return config


def _fmt(rec: dict | None) -> str:
    if not isinstance(rec, dict) or rec.get("value") is None:
        return "（无）"
    return f"{rec['value']} {rec.get('unit') or ''}（{rec.get('year')}）"


def apply_airports(config: dict) -> list[dict]:
    """把民航局的机场合计写进城市的档案。

    城市公报里「机场旅客吞吐量」那一项的口径并不统一：宁波、广州、深圳、
    西安写的是运输方式表里的「民航客运量」（另一个口径），成都写的是全市
    两个机场加起来的数。民航局那张表全国一个样——每个机场一个数，一座
    城市的几个机场加起来就是这座城市的机场旅客吞吐量，与各省的合计同一把
    尺子。

    所以这一项整条换过来：旧的人工转录值（2024 年）作废，换成民航局 2025
    年的数，note 里写着每个机场各自的数，读者能一条条对。
    """
    from .core.airports import city_roster_map  # noqa: F401  (记录归属来源)
    from .core.store import load_interim

    totals = load_interim("caac_airports").get("city_totals", {})
    changes: list[dict] = []
    rows = config.get("cities", config)
    for code, rec in sorted(totals.items()):
        row = rows.get(code)
        if not isinstance(row, dict):
            continue
        old = row.get("airport_passengers")
        if isinstance(old, dict) and old.get("value") == rec.get("value") and old.get("year") == rec.get("year"):
            continue
        row["airport_passengers"] = dict(rec)
        changes.append({"code": code, "metric": "airport_passengers", "old": old, "new": rec})
    return changes


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    write = "--apply" in argv
    cities = "--cities" in argv
    airports = "--airports" in argv
    take_mined = set()
    skip = set()
    for arg in argv:
        if arg.startswith("--take-mined="):
            for pair in arg.split("=", 1)[1].split(","):
                code, _, metric = pair.partition(":")
                if code and metric:
                    take_mined.add((code, metric))
        if arg.startswith("--skip="):
            for pair in arg.split("=", 1)[1].split(","):
                code, _, metric = pair.partition(":")
                if code and metric:
                    skip.add((code, metric))
    if cities:
        config = load_config("cities")
        path = CITIES
        metrics = CITY_METRICS
        scope = "city"
        what = "城市"
    else:
        config = load_config("provinces")
        path = PROVINCES
        metrics = PROVINCE_METRICS
        scope = "province"
        what = "省"
    records, processed = mined(scope)
    changes, conflicts = plan(config, records, take_mined, metrics, skip, skip_caliber=not cities)
    print(f"中间文件处理于 {processed}；{what}要写回 {len(changes)} 条，同年冲突 {len(conflicts)} 条")
    for conflict in conflicts:
        print(f"  ⚠ 冲突 {conflict['code']} {conflict['metric']}："
              f"config {_fmt(conflict['old'])} vs 读出来的 {_fmt(conflict['new'])}"
              f" —— 不覆盖，人来判")
    for change in changes:
        print(f"  {change['code']} {change['metric']}: {_fmt(change['old'])} → {_fmt(change['new'])}")
    if conflicts:
        print("有同年冲突，先判清楚再写（判完了用 --take-mined=省:指标 指定以读出来的为准）。")
        return 1
    if airports and not cities:
        print("！--airports 只对城市用（加 --cities）")
        return 1
    if not write:
        if airports:
            swaps = apply_airports(config)
            for swap in swaps:
                print(f"  {swap['code']} {swap['metric']}: {_fmt(swap['old'])} → {_fmt(swap['new'])}"
                      "（民航局口径）")
            print(f"机场旅客吞吐量换口径 {len(swaps)} 条")
        print("（dry run：加 --apply 才写）")
        return 0
    apply(config, changes, metrics)
    if airports:
        swaps = apply_airports(config)
        print(f"机场旅客吞吐量换口径 {len(swaps)} 条")
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写回 {path}（{len(changes)} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

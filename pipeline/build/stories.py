"""stories.json —— 精选故事。

发现模块说的是「一条结论」；故事说的是「一条线索」：几个结论串成一条线，
读者跟着点几步，明白某个指标背后的结构。

四条硬规矩：

  * **故事里的数不许手写**。正文里的每个数字都在构建时从省档案算出来——
    正文用 ``{占位符}``，构建时填上；填不上就让构建失败。一个写死的数字，
    明年数据一更新就是错的。
  * **只说有的**。没拿到的指标不参与排名，也不假装它是 0；故事里要写清楚
    这一项有几个省有、哪几个省没有。
  * **出处跟着故事走**。每一步写明这些数出自哪一年的公报、几个省有。
  * **每一步都要说清地图在干什么**：切哪个图层、点亮哪几个省，写在步骤里。

数据来自 ``web/data/provinces.json``，与地图上画的是同一批数。
"""

from __future__ import annotations

import re

from ..core.stats import METRIC_LABELS, canonical
from ..core.store import load_web, write_web
from .discoveries import fmt

#: 这两个文件由别的 builder 产出；写在这里，构建顺序就排在它们后面。
REQUIRES = ["provinces.json", "lenses.json"]
PRODUCES = ["stories.json"]

#: 正文里的占位符：{名字}。构建时填不上就报错。
PLACEHOLDER = re.compile(r"\{(\w+)\}")

#: 排名差要差这么多才值得说——差一名不算错位。
MIN_RANK_GAP = 5


def render(template: str, values: dict) -> str:
    """把正文里的 {占位符} 填上。

    填不上就抛错：宁可让构建失败，也不要一篇里留着 {gdp_top} 这种半成品，
    更不要一个写死的数字混进去。
    """

    def sub(m):
        key = m.group(1)
        if key not in values:
            raise KeyError(f"故事正文里的占位符 {key} 没有值")
        return str(values[key])

    return PLACEHOLDER.sub(sub, template)


class Book:
    """一次构建里看全部省份的数：取值、排名、覆盖、谁缺。"""

    def __init__(self, provinces: list[dict]):
        self.provinces = provinces
        self.by_code = {p["code"]: p for p in provinces}
        self.name = {p["code"]: (p.get("short") or p.get("name") or p["code"]) for p in provinces}
        self.values: dict[str, dict[str, float]] = {}
        self.records: dict[str, dict[str, dict]] = {}
        for p in provinces:
            metrics = p.get("metrics") or {}
            for key, rec in metrics.items():
                val, _unit = canonical(metrics, key)
                if val is None:
                    continue
                self.values.setdefault(key, {})[p["code"]] = val
                self.records.setdefault(key, {})[p["code"]] = rec
        # 每个指标的顺序：值从大到小的省份代码。
        self.order = {
            key: [c for c, _ in sorted(vals.items(), key=lambda kv: -kv[1])]
            for key, vals in self.values.items()
        }

    def value(self, metric: str, code: str) -> float | None:
        return (self.values.get(metric) or {}).get(code)

    def rank(self, metric: str, code: str) -> int | None:
        order = self.order.get(metric) or []
        return order.index(code) + 1 if code in order else None

    def cover(self, metric: str) -> int:
        return len(self.values.get(metric) or {})

    def missing(self, metric: str) -> list[str]:
        """没有这一项的省（按省名排）。"""
        have = set(self.values.get(metric) or {})
        return sorted(self.name[c] for c in self.by_code if c not in have)

    def years(self, metric: str) -> list[int]:
        ys = {r.get("year") for r in (self.records.get(metric) or {}).values()}
        return sorted(y for y in ys if isinstance(y, int))

    def top(self, metric: str, n: int = 5) -> list[tuple[str, float]]:
        out = []
        for code in (self.order.get(metric) or [])[:n]:
            out.append((code, self.values[metric][code]))
        return out


def _lens_index(lenses: list[dict]) -> dict[str, dict]:
    """metric → 那个以它为指标的图层。"""
    return {l["metric"]: l for l in lenses if l.get("metric")}


def _figure(title: str, rows: list[dict], unit: str, note: str = "", metric: str = "") -> dict:
    """一张条形图。value 是数（前端按它画长度），text 是写给人看的数。

    metric 写清这张图画的是哪个指标（派生指标就写清楚是怎么算的），测试要靠
    它核对：图上的每个数都必须与省档案里的数一样。
    """
    return {
        "title": title,
        "unit": unit,
        "note": note,
        "metric": metric,
        "rows": rows,
    }


def _bars(book: Book, metric: str, n: int = 5, highlight: set[str] | None = None) -> list[dict]:
    """前 n 名的条形图。"""
    highlight = highlight or set()
    rows = []
    for code, val in book.top(metric, n):
        rows.append(
            {
                "code": code,
                "name": book.name[code],
                "value": val,
                "text": fmt(val),
                "highlight": code in highlight,
            }
        )
    return rows


def _stat(label: str, name: str, value, unit: str = "") -> dict:
    return {"label": label, "name": name, "value": str(value), "unit": unit}


def _step(
    *,
    ident: str,
    title: str,
    text: str,
    values: dict,
    lens: dict | None,
    focus: list[str],
    book: Book,
    stats: list[dict] | None = None,
    figure: dict | None = None,
    source: str = "",
    lens_note: str = "",
) -> dict:
    """一步。焦点省份的名字跟代码放在一起：前端不必再翻 world.json。"""
    return {
        "id": ident,
        "title": title,
        "text": render(text, values),
        "lens": lens.get("id") if lens else None,
        "lens_name": lens.get("name") if lens else None,
        # 这个图层画的是哪个指标（null = 它不是按某个省指标画的，例如人口图层
        # 画的是格子上的人口）。前端要靠它把话说准。
        "lens_metric": lens.get("metric") if lens else None,
        "lens_note": lens_note,
        "focus": focus,
        "focus_names": [book.name[c] for c in focus],
        "stats": stats or [],
        "figure": figure,
        "source": source,
    }


def _source(book: Book, metric: str) -> str:
    """这一步的数出自哪儿：指标名 + 年份 + 几个省有。"""
    label = METRIC_LABELS.get(metric, metric)
    years = book.years(metric)
    span = "、".join(str(y) for y in years) if years else "年份不详"
    missing = book.missing(metric)
    tail = f"，{len(missing)} 个省没这一项（{'、'.join(missing[:4])}）" if missing else ""
    return f"{label}（{span} 年，{book.cover(metric)} 个省有{tail}）"


def story_per_head(book: Book, lens_of: dict, lens_by_key: dict) -> dict:
    """《账要算到人头上》——总量榜与人均榜说的不是同一件事。"""
    gdp, inc = "gdp", "per_capita_income"
    if book.cover(gdp) < 20 or book.cover(inc) < 20:
        raise ValueError("GDP 或人均可支配收入覆盖的省份太少，这条故事讲不了")

    g_top, g_second = book.order[gdp][0], book.order[gdp][1]
    i_top_code, i_low_code = book.order[inc][0], book.order[inc][-1]
    i_top = book.value(inc, i_top_code)
    i_low = book.value(inc, i_low_code)

    # 名次错位：收入名次远好于总量名次的那个省，与远差的那个省。
    best = worst = None
    for code in book.order[gdp]:
        if code not in book.order[inc]:
            continue
        gap = book.rank(inc, code) - book.rank(gdp, code)
        if best is None or gap < best[0]:
            best = (gap, code)
        if worst is None or gap > worst[0]:
            worst = (gap, code)
    if not best or not worst or abs(best[0]) < MIN_RANK_GAP or abs(worst[0]) < MIN_RANK_GAP:
        raise ValueError("总量与人均的名次没有明显错位，这条故事讲不了")
    a_code, b_code = best[1], worst[1]

    v = {
        "gt": book.name[g_top],
        "gt_v": fmt(book.value(gdp, g_top)),
        "gs": book.name[g_second],
        "gs_v": fmt(book.value(gdp, g_second)),
        "gd": fmt(book.value(gdp, g_top) - book.value(gdp, g_second)),
        "g_list": "、".join(book.name[c] for c, _ in book.top(gdp, 5)),
        "it": book.name[i_top_code],
        "it_v": fmt(i_top),
        "il": book.name[i_low_code],
        "il_v": fmt(i_low),
        "ir": f"{i_top / i_low:.2f}",
        "ic": book.cover(inc),
        "im": "、".join(book.missing(inc)) or "无",
        "a": book.name[a_code],
        "a_g": book.rank(gdp, a_code),
        "a_i": book.rank(inc, a_code),
        "b": book.name[b_code],
        "b_g": book.rank(gdp, b_code),
        "b_i": book.rank(inc, b_code),
    }

    steps = [
        _step(
            ident="per-head-1",
            title="先看总量",
            text=(
                "先看总量：{gt}的地区生产总值 {gt_v} 亿元，全国第一；第二名 {gs} "
                "{gs_v} 亿元，差 {gd} 亿元。前五名是 {g_list}。这一栏比的是省有多大，"
                "不是人有多富。"
            ),
            values=v,
            lens=lens_of.get(gdp),
            focus=[g_top],
            book=book,
            stats=[
                _stat("第一", book.name[g_top], fmt(book.value(gdp, g_top)), "亿元"),
                _stat("第二", book.name[g_second], fmt(book.value(gdp, g_second)), "亿元"),
            ],
            figure=_figure(
                f"{METRIC_LABELS[gdp]}（亿元）",
                _bars(book, gdp, 5, {g_top}),
                "亿元",
                f"{book.cover(gdp)} 个省，按 2025 年公报的数排。",
                metric=gdp,
            ),
            source=_source(book, gdp),
        ),
        _step(
            ident="per-head-2",
            title="换成人均",
            text=(
                "换成居民人均可支配收入：{it} {it_v} 元排第一，是最低的 {il}（{il_v} 元）"
                "的 {ir} 倍。这一项 {ic} 个省有数字（{im}没有）。同一张地图换一个颜色，"
                "排在最前面的就换了人。"
            ),
            values=v,
            lens=lens_of.get(inc),
            focus=[i_top_code],
            book=book,
            stats=[
                _stat("最高", book.name[i_top_code], fmt(i_top), "元/人"),
                _stat("最低", book.name[i_low_code], fmt(i_low), "元/人"),
            ],
            figure=_figure(
                f"{METRIC_LABELS[inc]}（元/人）",
                _bars(book, inc, 5, {i_top_code}),
                "元/人",
                f"{book.cover(inc)} 个省。",
                metric=inc,
            ),
            source=_source(book, inc),
        ),
        _step(
            ident="per-head-3",
            title="两个名次",
            text=(
                "同一个省，两个名次：{a}的 GDP 全国第 {a_g}，人均可支配收入第 {a_i}；"
                "{b}的 GDP 第 {b_g}，人均收入第 {b_i}。总量榜说的是省有多大，人均榜说的"
                "是人有多富——这两张榜不是一回事。"
            ),
            values=v,
            lens=lens_of.get(gdp),
            focus=[a_code, b_code],
            book=book,
            stats=[
                _stat(f"{book.name[a_code]}·总量", "GDP", f"第 {v['a_g']}", ""),
                _stat(f"{book.name[a_code]}·人均", "可支配收入", f"第 {v['a_i']}", ""),
                _stat(f"{book.name[b_code]}·总量", "GDP", f"第 {v['b_g']}", ""),
                _stat(f"{book.name[b_code]}·人均", "可支配收入", f"第 {v['b_i']}", ""),
            ],
            figure=None,
            source=f"{_source(book, gdp)}；{_source(book, inc)}",
        ),
    ]

    return {
        "id": "per-head",
        "kicker": "总量与人均",
        "title": "账要算到人头上",
        "lede": render(
            "同一个省，可以有完全不同的两张名次：一张按省有多大排，一张按人有多富排。"
            "这两个数都出自各省 {year} 年的统计公报，差得远的地方比差得大的地方更值得看。",
            {**v, "year": book.years(gdp)[-1] if book.years(gdp) else "—"},
        ),
        "metric": gdp,
        "steps": steps,
    }


def story_grain(book: Book, lens_of: dict, lens_by_key: dict) -> dict:
    """《粮食是从地图上运走的》——产量是省的事，人均是人的事。"""
    grain, pop = "grain_output", "population"
    if book.cover(grain) < 20 or book.cover(pop) < 20:
        raise ValueError("粮食产量或人口覆盖的省份太少，这条故事讲不了")

    # 人均粮食：产量 ÷ 人口，只在两个数都有的省上算。
    per_capita = {}
    for code, g in book.values[grain].items():
        p = book.value(pop, code)
        if p:
            per_capita[code] = g / p * 1000  # 公斤/人
    if len(per_capita) < 20:
        raise ValueError("能算人均粮食的省份太少，这条故事讲不了")
    pc_order = sorted(per_capita, key=lambda c: -per_capita[c])
    hi, lo = pc_order[0], pc_order[-1]

    g_codes = book.order[grain][:3]
    g1, g2, g3 = g_codes
    total = sum(book.values[grain].values())
    top3 = sum(book.value(grain, c) for c in g_codes)
    # 人最多的省：人口第一。
    p1 = book.order[pop][0]

    v = {
        "g1": book.name[g1],
        "g1_v": fmt(book.value(grain, g1)),
        "g1_g": book.rank(grain, g1),
        "g1_p": book.rank(pop, g1),
        "g1_pc": fmt(per_capita[g1]),
        "g2": book.name[g2],
        "g2_v": fmt(book.value(grain, g2)),
        "g2_g": book.rank(grain, g2),
        "g2_p": book.rank(pop, g2),
        "g3": book.name[g3],
        "g3_v": fmt(book.value(grain, g3)),
        "g3_g": book.rank(grain, g3),
        "g3_p": book.rank(pop, g3),
        "gt3_v": fmt(top3),
        "gt3_s": f"{top3 / total * 100:.1f}%",
        "gc": book.cover(grain),
        "gm": "、".join(book.missing(grain)) or "无",
        "lo": book.name[lo],
        "lo_v": fmt(book.value(grain, lo)),
        "lo_pc": fmt(per_capita[lo]),
        "ratio": f"{per_capita[hi] / per_capita[lo]:.0f}",
        "p1": book.name[p1],
        "p1_p": book.rank(pop, p1),
        "p1_g": book.rank(grain, p1),
    }

    steps = [
        _step(
            ident="grain-1",
            title="谁在产粮",
            text=(
                "{g1}的粮食产量 {g1_v} 万吨，全国第一；{g2} {g2_v} 万吨、{g3} "
                "{g3_v} 万吨紧随其后。前三名合计 {gt3_v} 万吨，占这 {gc} 个省合计的 "
                "{gt3_s}（{gm}的公报没给这个数）。这一栏是省的榜。"
            ),
            values=v,
            lens=lens_of.get(grain),
            focus=[g1, g2, g3],
            book=book,
            stats=[
                _stat("第一", book.name[g1], fmt(book.value(grain, g1)), "万吨"),
                _stat("第二", book.name[g2], fmt(book.value(grain, g2)), "万吨"),
                _stat("第三", book.name[g3], fmt(book.value(grain, g3)), "万吨"),
            ],
            figure=_figure(
                f"{METRIC_LABELS[grain]}（万吨）",
                _bars(book, grain, 6, {g1}),
                "万吨",
                f"{book.cover(grain)} 个省。",
                metric=grain,
            ),
            source=_source(book, grain),
        ),
        _step(
            ident="grain-2",
            title="吃饭的是另一批省",
            text=(
                "但吃饭的不是这批省。{g1}的人口只排全国第 {g1_p}，产粮却排第 {g1_g}；"
                "{g2}人口第 {g2_p}、产粮第 {g2_g}；{g3}人口第 {g3_p}、产粮第 {g3_g}。"
                "人最多的 {p1}（人口第 {p1_p}），产粮排第 {p1_g}。把地图换成人口，这几个"
                "省一下子暗下去。"
            ),
            values=v,
            lens=lens_by_key.get("population"),
            lens_note="「人口」图层画的是每个格子上的人口（WorldPop 网格），不是各省的人口数。",
            focus=[g1, g2, g3],
            book=book,
            stats=[
                _stat(f"{book.name[g1]}·产粮", "全国", f"第 {v['g1_g']}", ""),
                _stat(f"{book.name[g1]}·人口", "全国", f"第 {v['g1_p']}", ""),
                _stat(f"{book.name[p1]}·人口", "全国", f"第 {v['p1_p']}", ""),
                _stat(f"{book.name[p1]}·产粮", "全国", f"第 {v['p1_g']}", ""),
            ],
            figure=_figure(
                "产粮前六名的人口（万人）",
                [
                    {
                        "code": c,
                        "name": book.name[c],
                        "value": book.value(pop, c),
                        "text": fmt(book.value(pop, c)),
                        "highlight": c in {g1, g2, g3},
                    }
                    for c in book.order[grain][:6]
                ],
                "万人",
                "同一批省，换一个指标看：人并不都在粮食多的地方。",
                metric=pop,
            ),
            source=f"{_source(book, pop)}；{_source(book, grain)}",
        ),
        _step(
            ident="grain-3",
            title="人均",
            text=(
                "把产量除以人口：{g1}人均 {g1_pc} 公斤，{lo}只有 {lo_pc} 公斤，差 "
                "{ratio} 倍。同一张图、同一个指标，一边是全国第一，一边是最后一名。"
                "产粮大省与吃饭大省不是同一批省——粮食要从地图的这一头运到那一头。"
            ),
            values=v,
            lens=lens_of.get(grain),
            focus=[hi, lo],
            book=book,
            stats=[
                _stat(f"{book.name[hi]}·人均", "粮食产量", fmt(per_capita[hi]), "公斤/人"),
                _stat(f"{book.name[lo]}·人均", "粮食产量", fmt(per_capita[lo]), "公斤/人"),
                _stat("相差", "倍", v["ratio"], "倍"),
            ],
            figure=_figure(
                "人均粮食产量（公斤/人）",
                [
                    {
                        "code": c,
                        "name": book.name[c],
                        "value": per_capita[c],
                        "text": fmt(per_capita[c]),
                        "highlight": c in {hi, lo},
                    }
                    for c in pc_order[:3] + pc_order[-3:]
                ],
                "公斤/人",
                "前三与后三。人均粮食是产量除以人口，不是产量。",
                metric=f"{grain} ÷ {pop}",
            ),
            source=f"{_source(book, grain)}；{_source(book, pop)}",
        ),
    ]

    return {
        "id": "grain",
        "kicker": "产粮大省与吃饭大省",
        "title": "粮食是从地图上运走的",
        "lede": render(
            "粮食产量是省的事，人均粮食是人的事。这两个数一除，地图上的颜色整个翻过来："
            "产粮最多的省，与粮食最不够的省，中间隔着 {ratio} 倍。",
            v,
        ),
        "metric": grain,
        "steps": steps,
    }


def build() -> None:
    provinces = load_web("provinces.json")
    lenses = load_web("lenses.json").get("lenses", [])
    lens_of = _lens_index(lenses)
    book = Book(provinces)

    lens_by_key = {l["id"]: l for l in lenses}
    stories = [story_per_head(book, lens_of, lens_by_key), story_grain(book, lens_of, lens_by_key)]

    years = set()
    for p in provinces:
        for rec in (p.get("metrics") or {}).values():
            if isinstance(rec.get("year"), int):
                years.add(rec["year"])

    write_web(
        "stories.json",
        {
            "vintage": max(years) if years else None,
            "provinces": len(provinces),
            "stories": stories,
        },
    )
    print(f"    {len(stories)} 个故事，" + "，".join(f"{s['title']}（{len(s['steps'])} 步）" for s in stories))


if __name__ == "__main__":
    build()

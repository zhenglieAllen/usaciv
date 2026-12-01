"""统计公报正文：把公报里明写的交通、生态指标读出来（分省、分市）。

Why this source exists
----------------------
The figures on the map come from the 《国民经济和社会发展统计公报》 of the
provinces and of the cities. So far they were transcribed by hand into
`pipeline/config/provinces.json` and `pipeline/config/cities.json`, which means
the metrics that a bulletin does not spell out in its running text — and the
ones nobody transcribed — are `null` on the map. Railway length was the worst:
12 of 31 provinces had it, and 2 of 21 cities.

This module takes the other route: it downloads the very bulletins the config
files cite, reads their text, and mines the sentences that state a figure. The
bulletin URL is the one already recorded in the config, so a mined figure is
cited by exactly the page a hand-transcribed one would be cited by.

What it mines
-------------
Only metrics whose number appears in the running text, with an explicit
indicator phrase and an explicit unit:

* 铁路营业里程 / 铁路运营里程 / 铁路营运里程 → `railway_km` (公里)
* 高速铁路里程 / 高铁里程 → `hsr_km` (公里)
* 公路总里程 / 公路通车里程 → `road_km` (公里)
* 森林覆盖率 → `forest_cover` (%)
* 水资源总量 → `water_resources` (亿立方米)

Rules the module obeys
----------------------
* **A number is only read where its unit says what it is.** "铁路营业里程达到
  1.2 万公里" is 12000 公里; "森林覆盖率达到 61.36%" is 61.36.
* **The right figure, not the neighbouring one.** "高速公路里程 5231.6 公里" is
  not the province's road length, "新增公路通车里程 1111.9 公里" is not its
  road length either, "等级公路总里程" is not "公路总里程", and the high-speed
  railway inside "铁路营业里程 4730.7 公里，其中高速铁路里程 2593.6 公里" is
  not the railway length. Each indicator therefore refuses the words that
  would change its meaning, and the number has to follow it in the same
  clause — a comma starts a new statement.
* **Every record carries the sentence it was read from.** The sentence is in
  `note`, so a reader can check the number against the sentence without
  opening the bulletin. A footnote of the bulletin (a "[16]" note that says
  the figure is from an earlier year) is carried along with it, and a figure
  the footnote dates to another year is recorded under *that* year.
* **Conflicting sentences produce no record.** If a bulletin states two
  different values for the same metric, this module does not pick one — the
  candidate list is kept in the interim file and the metric stays `null`.
* **A missing figure stays missing.** Nothing is interpolated, averaged or
  carried over from another year.

How the text is read
--------------------
The bulletins are laid out for people, not for machines: the HTML splits a
number across `<span>` elements ("4" and "568.67" for 4568.67), and one
province's PDF puts every character on a line of its own. The text is
therefore flattened (all whitespace removed) before the figures are read, and
the passage a figure was found in is quoted from that flattened text — which is
the same text the honesty gate (`core/verify.py`) sees, so the quote matches
the page verbatim.

The unit conversions are the ones in `core/stats.py`: 公里, %, 亿立方米.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.source import Source, SourceInfo
from ..core.stats import load_config

#: The metrics this module mines, and their canonical unit (core/stats.py).
CANONICAL_UNITS = {
    "railway_km": "公里",
    "hsr_km": "公里",
    "road_km": "公里",
    "forest_cover": "%",
    "water_resources": "亿立方米",
}


@dataclass(frozen=True)
class Rule:
    """How to read one metric out of a bulletin's text.

    `indicator` is the phrase that names the thing; the number follows it
    within `window` characters of the same clause, followed by the unit. The
    look-behinds in the indicator are what keep the neighbouring figures out —
    see the module docstring.
    """

    metric: str
    indicator: str
    window: int = 40
    #: Units the number may carry. "万公里" comes first so it wins over "公里".
    units: tuple[str, ...] = ("公里",)


#: The mining rules, in the words the bulletins use.
RULES: tuple[Rule, ...] = (
    # 高速铁路 is counted as high-speed rail, not as the province's railway length.
    Rule("railway_km", r"(?<!高速)(?<!高快速)铁路(?:营业|运营|营运|通车|总)?里程", units=("万公里", "公里")),
    Rule("hsr_km", r"(?:高速|高铁)(?:铁路)?(?:营业|运营|营运|通车|总)?里程", units=("万公里", "公里")),
    # 高速公路 / 等级公路 / 新增公路 are not the province's road length.
    Rule("road_km", r"(?<!高速)(?<!等级)(?<!新增)(?<!新建)公路(?:总|通车|运营|建成)?里程", units=("万公里", "公里")),
    Rule("forest_cover", r"森林覆盖率", units=("%",)),
    Rule("water_resources", r"水资源总量", units=("亿立方米",)),
)

#: A number, with or without a decimal part.
_NUM = r"\d+(?:\.\d+)?"

#: The sentence ends of a Chinese bulletin.
_SENT_END = "。；！？"

#: How much of the passage around a figure is quoted.
_QUOTE = 60


def _dominant(row: dict) -> dict | None:
    """The bulletin a statistics row is read from.

    The config records the bulletin URL next to each figure; the URL that most
    figures of a row cite is that row's bulletin.
    """
    tally: dict[str, dict] = {}
    for rec in row.values():
        if not isinstance(rec, dict):
            continue
        url = rec.get("url")
        if not url:
            continue
        slot = tally.setdefault(url, {"url": url, "count": 0, "source": None, "year": None})
        slot["count"] += 1
        if rec.get("source"):
            slot["source"] = rec.get("source")
        if rec.get("year"):
            slot["year"] = rec.get("year")
    if not tally:
        return None
    return max(tally.values(), key=lambda s: s["count"])


def _ext(url: str) -> str:
    """The file suffix a bulletin is stored under."""
    low = url.split("?")[0].lower()
    for ext in (".pdf", ".doc", ".docx", ".htm", ".html"):
        if low.endswith(ext):
            return ext
    return ".html"


def plan() -> list[dict]:
    """Every bulletin to read: the provinces' and the cities'.

    One entry per bulletin: `{scope, code, url, source, year, path}`. A city
    that has its own bulletin gets its own entry; the four municipalities
    (北京 上海 天津 重庆) are published by the same bureau as the province, so
    they share one downloaded file.
    """
    provinces = load_config("provinces")
    cities = load_config("cities")
    if isinstance(cities.get("cities"), dict):
        cities = cities["cities"]
    out: list[dict] = []
    by_url: dict[str, str] = {}
    for scope, rows in (("province", provinces), ("city", cities)):
        for code, row in rows.items():
            if not isinstance(row, dict):
                continue
            bulletin = _dominant(row)
            if not bulletin:
                continue
            url = bulletin["url"]
            path = by_url.get(url)
            if path is None:
                path = f"{scope}_{code}{_ext(url)}"
                by_url[url] = path
            out.append(
                {
                    "scope": scope,
                    "code": code,
                    "url": url,
                    "source": bulletin.get("source"),
                    "year": bulletin.get("year"),
                    "path": path,
                }
            )
    return out


def flatten(text: str) -> str:
    """The bulletin's text without any whitespace.

    The pages are laid out for people: a number is split across `<span>`
    elements ("4" + "568.67" for 4568.67) and one province's PDF puts every
    character on a line of its own. Removing the whitespace joins those
    pieces back together — and it is exactly the text the honesty gate sees
    (its `_key` drops whitespace too), so a quote taken from here still matches
    the page verbatim.
    """
    return re.sub(r"\s+", "", text)


def sentences(flat: str) -> list[str]:
    """The flattened text, cut at the bulletin's sentence ends."""
    parts = re.split(f"[{_SENT_END}]", flat)
    return [p for p in parts if p]


def footnotes(flat: str) -> dict[str, str]:
    """The bulletin's footnotes, by their marker.

    A footnote is a sentence that opens with its marker, e.g.
    "[16]森林面积、森林覆盖率为2023年数据，来源于2023年林草生态综合监测。"
    """
    out: dict[str, str] = {}
    for sent in sentences(flat):
        m = re.match(r"^\[(\d{1,3})\](.+)$", sent)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _number(s: str) -> float | None:
    return float(s.replace(",", ""))


def mine(text: str, year: int | None = None) -> dict[str, list[dict]]:
    """Every candidate figure the text states, by metric.

    Returns `{metric: [{"value", "unit", "quote", "footnotes", "year"}, …]}` —
    more than one candidate per metric when the bulletin states the metric
    more than once.
    """
    flat = flatten(text)
    notes = footnotes(flat)
    out: dict[str, list[dict]] = {}
    for rule in RULES:
        found: list[dict] = []
        unit_alt = "|".join(re.escape(u) for u in rule.units)
        # The number has to follow the indicator in the same clause: a comma
        # starts a new statement, and a figure after it belongs to something
        # else ("公路总里程11.15万公里，占公路总里程的93.2%，其中高速公路5008公里"
        # is one sentence but three figures, and only the first one is the
        # province's road length).
        gap = f"[^{_SENT_END}，、]{{0,{rule.window}}}?"
        pat = re.compile(rule.indicator + gap + f"({_NUM})({unit_alt})")
        for sent in sentences(flat):
            for m in pat.finditer(sent):
                value = _number(m.group(1))
                if value is None:
                    continue
                unit = m.group(2)
                if unit == "万公里":
                    value = round(value * 10000, 6)
                # The quote is the passage around the figure — a long sentence
                # (a whole table) would drown it.
                quote = sent[max(0, m.start() - _QUOTE) : m.end() + _QUOTE]
                # A footnote qualifies the figure it stands next to, so only
                # the markers between the indicator and the number (or just
                # before the indicator) belong to it.
                marks = re.findall(r"\[(\d{1,3})\]", sent[max(0, m.start() - 20) : m.start(1)])
                marks = [m_ for m_ in marks if m_ in notes]
                foot = "".join(f"[{m_}]{notes[m_]}" for m_ in marks)
                out_year = year
                if foot:
                    years = re.findall(r"(20\d{2})年", foot)
                    if years:
                        out_year = int(years[0])
                found.append(
                    {
                        "value": value,
                        "unit": CANONICAL_UNITS[rule.metric],
                        "quote": quote,
                        "footnotes": foot,
                        "year": out_year,
                    }
                )
        if found:
            out[rule.metric] = found
    return out


def resolve(candidates: list[dict]) -> dict | None:
    """The figure to publish, or None when the candidates disagree."""
    if not candidates:
        return None
    values = {round(c["value"], 4) for c in candidates}
    if len(values) != 1:
        return None
    return candidates[0]


def _read_document(path, url: str) -> tuple[str, bool]:
    """The text of a downloaded bulletin, and whether the reading is faithful."""
    from ..core.verify import page_text

    body = path.read_bytes()
    return page_text(url, body, "")


class ProvinceBulletins(Source):
    info = SourceInfo(
        id="province_bulletins",
        title="省市统计公报正文（铁路、公路、森林、水资源）",
        publisher="各省、各市统计局与调查总队",
        homepage="https://www.stats.gov.cn/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "各省、各市《国民经济和社会发展统计公报》全文。公报正文里明写的交通与生态指标"
            "（铁路营业里程、高速铁路里程、公路里程、森林覆盖率、水资源总量）由本数据源"
            "从正文中读出：指标词后面必须跟着带单位的数字，单位决定数值口径"
            "（万公里换算成公里，百分比与亿立方米照抄）；高速公路里程、等级公路总里程、"
            "新增公路通车里程都不算作公路总里程，高速铁路里程也不算作铁路营业里程。"
            "每条记录都带着它被读出来的那一句原文，以及该省该市公报的链接；"
            "同一指标在正文中出现互相矛盾的两个数时，本数据源不挑一个，"
            "该指标留空为 null，冲突的候选值记录在中间文件里供人工核对。"
        ),
        used_for=["铁路营业里程", "高速铁路里程", "公路里程", "森林覆盖率", "水资源总量"],
    )

    def fetch(self, force: bool = False) -> None:
        for entry in plan():
            binary = _ext(entry["url"]) in (".pdf", ".doc", ".docx")
            self.download(entry["url"], entry["path"], force=force, expect_binary=binary)

    def process(self) -> dict:
        records: dict[str, dict[str, dict]] = {"province": {}, "city": {}}
        conflicts: dict[str, dict] = {}
        used: list[str] = []
        for entry in plan():
            path = self.raw_dir / entry["path"]
            if not path.exists():
                continue
            if path.name not in used:
                used.append(path.name)
            text, faithful = _read_document(path, entry["url"])
            if not text.strip():
                continue
            found = mine(text, entry.get("year"))
            row = {}
            for metric_name, candidates in found.items():
                picked = resolve(candidates)
                if picked is None:
                    conflicts.setdefault(f"{entry['scope']}:{entry['code']}", {})[metric_name] = candidates
                    continue
                note = picked["quote"]
                if picked["footnotes"]:
                    note = f"{picked['footnotes']} 公报原文：{note}"
                else:
                    note = f"公报原文：{note}"
                row[metric_name] = {
                    "value": picked["value"],
                    "unit": picked["unit"],
                    "year": picked["year"],
                    "source": entry.get("source"),
                    "url": entry["url"],
                    "verified": bool(faithful),
                    "note": note,
                }
            if row:
                records[entry["scope"]][entry["code"]] = row
        return {
            "records": records,
            "conflicts": conflicts,
            "provinces": len(records["province"]),
            "cities": len(records["city"]),
            "bulletins": len(plan()),
            "_files": sorted(used),
        }

"""每个数怎么来的：口径（哪把尺子）与提取方式（谁把它录进来的）。

一条统计记录本来就带着 `year`（哪一年的）、`source`（出自哪份文件）、
`url`（原文链接）与 `note`（原文那一句）。这个模块补上的是**最后一块拼图**：
读者在页面上看到一个数时，还应当知道它是用哪把尺子量的、是谁把它读出来的。

两条轴，各有各的判据：

* **口径（caliber）**——这个数出自哪一把尺子：
  * `bulletin` 该省/市自己的《国民经济和社会发展统计公报》；
  * `ministry` 部委的表（交通运输部、水利部、中国民用航空局）——全国一把尺子；
  * `yearbook`《中国统计年鉴》的分省表。
  判据是 `source` 里点名的是哪一份文件。那是铁证，不是推测。

* **提取方式（method）**——这个数是谁录进来的：
  * `machine` 机器从公报的正文或表格里读出来的，附了原文；
  * `manual` 人对着原文一行行核对出来的（`note` 里写着「人工」）；
  * `carried` 上一轮转录的数，本轮公报里没有这一项，留着它连同它自己的年份。

  判据是 `note` 与 `year`：`note` 里写着「人工」的是人工核对；年份等于本轮
  刷新年份的是本轮机器读出来的；比它早的是上一轮留下来的。

两条轴合成页面上那一枚标记（`level_of()`）：部委口径与年鉴口径先说口径，
其余按提取方式分——「机器读出」「人工核对」「沿用旧值」。

**为什么不用 note 的措辞来判机器还是人工**：`note` 里写着「公报原文：…」的
既有机器读出来的，也有上一轮人抄的——两者的措辞一样，分不出来。所以这里只
认两类铁证：`source` 指向哪份文件（口径），以及 `year` 是不是本轮（提取方式）。
分不出来的就不猜。

`vintage()` 是「本轮刷新的年份」，取自 `config/nation.json` 里那些数自己的
年份的最大值——全国板子写的是哪一年，整个站就是哪一年。
"""

from __future__ import annotations

import re

from .stats import load_config

#: 部委的表。source 里出现这些名字，说明这个数不是该省自己的公报说了算。
MINISTRY_SOURCES = ("交通运输部", "水利部", "中国民用航空局", "国家知识产权局")

#: 《中国统计年鉴》的分省表。
YEARBOOK_SOURCES = ("中国统计年鉴",)

#: 口径。
CALIBERS = ("bulletin", "ministry", "yearbook")

#: 提取方式。
METHODS = ("machine", "manual", "carried")

#: 页面上那一枚标记。五档，每档一句话说清楚它意味着什么。
LEVELS: dict[str, dict[str, str]] = {
    "mined": {
        "label": "机器读出",
        "blurb": "由程序从这份公报的正文或表格里读出来，附了原文那一句。",
    },
    "manual": {
        "label": "人工核对",
        "blurb": "人对着原文一行行核对出来的——表是图片，机器读不出字。",
    },
    "carried": {
        "label": "沿用旧值",
        "blurb": "本轮没有更新：留着上一轮那份公报里读出来的数（年份在后面写着）。",
    },
    "ministry": {
        "label": "部委口径",
        "blurb": "全国一把尺子：交通运输部、水利部、中国民用航空局或国家知识产权局的表，不由各省自己报。",
    },
    "yearbook": {
        "label": "年鉴口径",
        "blurb": "《中国统计年鉴》的分省表——全国一把尺子。表是图片，人工逐行核对；与各省公报自己的口径或年份不同。",
    },
}


def vintage() -> int:
    """本轮刷新的年份：全国板子（config/nation.json）里那些数自己的年份的最大值。"""
    nation = load_config("nation")
    years = [
        rec.get("year")
        for rec in nation.values()
        if isinstance(rec, dict) and isinstance(rec.get("year"), int)
    ]
    return max(years) if years else 0


def caliber_of(record: dict) -> str:
    """这个数的口径：bulletin / ministry / yearbook。

    判据是 `source` 点名的是哪一份文件。source 认不出来时算 `bulletin`
    （该省/市自己的公报）——那是绝大多数数的情况。
    """
    source = (record.get("source") or "") if isinstance(record, dict) else ""
    if any(name in source for name in YEARBOOK_SOURCES):
        return "yearbook"
    if any(name in source for name in MINISTRY_SOURCES):
        return "ministry"
    return "bulletin"


def doc_year(source: str | None) -> int | None:
    """出处那份文件是哪一年的。

    `source` 里点着文件名：《北京市2025年国民经济和社会发展统计公报》、
    《中国统计年鉴2025》、《2025年全国民用运输机场吞吐量排名》——取文件名里
    第一个四位年份就是那份文件的年份。认不出来就返回 None（不猜）。
    """
    if not source:
        return None
    m = re.search(r"(19|20)\d{2}", source)
    return int(m.group(0)) if m else None


def method_of(record: dict, year: int, manual: bool = False) -> str:
    """这个数的提取方式：machine / manual / carried。

    * `manual`：`note` 里写着「人工」，或者 `manual` 为真——那是人一行行核对
      出来的，明明白白写着；`manual` 为真时还有一种来由：**那份文件程序读不
      出来**（广东 2025 年那版是矢量 PDF，没有文字层），档案里的数只能是人
      抄的。
    * `machine`：出处那份文件就是本轮的那一份——本轮从公报里读出来的数。
    * `carried`：出处是更早的那一份——上一轮读出来的数，本轮没更新。

    **判的是出处文件的年份，不是记录自己的年份**：2025 年的公报里写着
    「森林覆盖率为 2024 年末数据」（脚注写明），那个数是本轮机器读出来的，
    只是它本身是上一年的数——记录里的 `year` 记的是 2024，可它不是「沿用
    旧值」。把这两件事弄混，读者就会以为那个数没人去读。
    """
    note = (record.get("note") or "") if isinstance(record, dict) else ""
    if manual or "人工" in note:
        return "manual"
    src_year = doc_year((record.get("source") or "") if isinstance(record, dict) else "")
    if src_year is None:
        src_year = record.get("year") if isinstance(record, dict) else None
    if isinstance(src_year, int) and year and src_year >= year:
        return "machine"
    return "carried"


def level_of(record: dict, year: int, manual: bool = False) -> str:
    """页面上那一枚标记：五档里的一档。

    部委口径与年鉴口径先说口径——这两项的数本来就是全国一把尺子，怎么读出来
    的不是读者要问的问题。其余按提取方式分：机器读出、人工核对、沿用旧值。
    """
    caliber = caliber_of(record)
    if caliber in ("ministry", "yearbook"):
        return caliber
    return {"machine": "mined", "manual": "manual", "carried": "carried"}[
        method_of(record, year, manual)
    ]


def attach(record: dict, year: int, manual: bool = False) -> dict:
    """给一条统计记录加上 `level`（那一枚标记）。不改原记录。

    `manual` 为真时，那条记录是**人抄的**——那份文件程序读不出来
    （见 `core/gaps.py` 的 `is_manual_document`）。
    """
    out = dict(record)
    out["level"] = level_of(record, year, manual)
    return out


#: 标记的次序：先说数据多新，再说数怎么来的。
LEVEL_ORDER = ("mined", "manual", "carried", "ministry", "yearbook")


def summarize(metrics: dict) -> dict:
    """一组指标的小结：按标记分多少，以及一句话。

    面板底部那一行「27 项指标：24 项机器读出、2 项沿用旧值」就是它——
    **构建时算好**，前端只负责显示（原话是那句「句子在构建时算好，前端
    不自己编」）。
    """
    by_level: dict[str, int] = {}
    for rec in (metrics or {}).values():
        if not isinstance(rec, dict):
            continue
        level = rec.get("level")
        if not level:
            continue
        by_level[level] = by_level.get(level, 0) + 1
    total = sum(by_level.values())
    parts = [
        f"{by_level[k]} 项{LEVELS[k]['label']}"
        for k in LEVEL_ORDER
        if by_level.get(k)
    ]
    return {
        "total": total,
        "by_level": {k: by_level[k] for k in LEVEL_ORDER if k in by_level},
        "line": f"{total} 项指标：{'、'.join(parts)}" if parts else "",
    }


def level_label(level: str | None) -> str:
    """标记的中文名。认不出来的标记就原样返回，不编。"""
    entry = LEVELS.get(level or "")
    return entry["label"] if entry else (level or "")


def level_blurb(level: str | None) -> str:
    """标记的一句话说明。"""
    entry = LEVELS.get(level or "")
    return entry["blurb"] if entry else ""

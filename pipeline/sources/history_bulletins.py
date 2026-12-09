"""往年《国民经济和社会发展统计公报》：历年时间轴的数据来源。

今年刷的那一份记在 `pipeline/config/bulletins.json`（各省）与
`pipeline/config/city_bulletins.json`（各城市）；**往年**的一份记在
`pipeline/config/history_urls.json` 里。这个数据源把那些往年的公报读下来，
用**同一套规则**（`province_bulletins.py` 的 RULES）读出正文与表格里的数，
按年份记下来——时间轴上的每一个点，都是某一份公报里的某一句话。

为什么与今年这一批共用一套规则
------------------------------
时间轴的价值在于可比。同一个指标在 2024 年和 2025 年必须是同一个口径，
否则那条曲线画的是两件事。所以读数只有一套规则、一个来源文件
（`province_bulletins.py`），往年与今年走的是同一段代码；口径的护栏
（「民航客运量不是机场旅客吞吐量」「垃圾焚烧发电量不是全省发电量」……）
对往年同样生效。

读不出来的不硬凑
----------------
广东 2024 年那版是 PDF（有文字层），2025 年那版是矢量 PDF（读不出来）；
青海 2024 年那版是旧格式 `.doc`（只能猜测还原）。读不出来的年份就缺着，
时间轴上那一段是空的——不拿别的年份的数顶上去。
"""

from __future__ import annotations

import json

from ..core.source import Source, SourceInfo
from ..core.stats import load_config
from .province_bulletins import _read_document, _read_tables, mine_bulletin, resolve

#: 往年公报的清单：{范围: {代码: {年份: {url, source}}}}。
CONFIG_NAME = "history_urls"


def _ext(url: str) -> str:
    """The file extension of a URL (so a PDF is saved as a PDF)."""
    low = url.lower().split("?")[0].split("#")[0]
    for ext in (".pdf", ".doc", ".docx", ".htm", ".html"):
        if low.endswith(ext):
            return ext
    return ".html"


def plan() -> list[dict]:
    """Every past bulletin to read: `{scope, code, year, url, source, path}`."""
    cfg = load_config(CONFIG_NAME)
    out: list[dict] = []
    for scope in ("province", "city"):
        rows = cfg.get(scope)
        if not isinstance(rows, dict):
            continue
        for code, years in sorted(rows.items()):
            if not isinstance(years, dict):
                continue
            for year, entry in sorted(years.items()):
                if not isinstance(entry, dict) or not entry.get("url"):
                    continue
                url = entry["url"]
                out.append(
                    {
                        "scope": scope,
                        "code": code,
                        "year": int(year),
                        "url": url,
                        "source": entry.get("source"),
                        "path": f"{scope}_{year}_{code}{_ext(url)}",
                    }
                )
    return out


class HistoryBulletins(Source):
    info = SourceInfo(
        id="history_bulletins",
        title="往年省市统计公报正文（历年时间轴）",
        publisher="各省、各市统计局与调查总队",
        homepage="https://www.stats.gov.cn/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "往年（今年之前的那些年）《国民经济和社会发展统计公报》全文，"
            "用与今年这一批**同一套规则**读出正文与表格里的数，按年份记下来——"
            "时间轴上的每一个点都来自某一份公报里的某一句话，规则的口径护栏"
            "对往年同样生效。往年公报的地址记在 `pipeline/config/history_urls.json`。"
        ),
        used_for=["历年时间轴"],
    )

    def fetch(self, force: bool = False) -> None:
        for entry in plan():
            binary = _ext(entry["url"]) in (".pdf", ".doc", ".docx")
            self.download(entry["url"], entry["path"], force=force, expect_binary=binary)

    def process(self) -> dict:
        records: dict[str, dict[str, dict[str, dict]]] = {"province": {}, "city": {}}
        rejects: dict[str, list] = {}
        used: list[str] = []
        for entry in plan():
            path = self.raw_dir / entry["path"]
            if not path.exists():
                continue
            if path.name not in used:
                used.append(path.name)
            text, faithful = _read_document(path, entry["url"])
            grids = _read_tables(path, entry["url"])
            if not text.strip() and not grids:
                continue
            found = mine_bulletin(
                text, grids, entry["year"], entry["code"], rejects, entry["scope"]
            )
            row: dict[str, dict] = {}
            for metric_name, candidates in found.items():
                picked = resolve(candidates)
                if picked is None:
                    continue
                note = picked["quote"]
                if picked.get("from_table"):
                    note = f"公报表格：{note}"
                elif picked["footnotes"]:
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
                records[entry["scope"]].setdefault(entry["code"], {})[str(entry["year"])] = row
        return {
            "records": records,
            "year_mismatch": rejects,
            "bulletins": len(plan()),
            "_files": sorted(used),
        }


if __name__ == "__main__":
    print(json.dumps({"bulletins": len(plan())}, ensure_ascii=False))

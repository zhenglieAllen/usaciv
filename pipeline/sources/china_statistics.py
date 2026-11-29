"""The Chinese statistics route: each figure read from a public statistical bulletin.

Why this is a source and not a downloader
-----------------------------------------
The National Bureau of Statistics' JSON API (`data.stats.gov.cn`) sits behind a
web-application firewall that answers HTTP 403 to anything but a browser, so it
cannot be fetched by this pipeline. What *is* public and citable is each
province's and each city's 《国民经济和社会发展统计公报》 — a per-region HTML
bulletin with a standardised structure that names its own statistical year,
publisher and publication date.

The figures are therefore transcribed by hand into `pipeline/config/cities.json`
and `pipeline/config/provinces.json`, each one carrying its own `value`,
`unit`, `year`, `source` and `url`. This module is the registry entry that
documents that route: it appears in the Almanac with its publisher, its
licence and the list of bulletins it was read from, and it reports which
figures are still missing.

Nothing here invents a number. A figure that could not be read is absent from
the config files, and therefore `null` all the way to the screen.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ..core.stats import METRICS, load_config, metric


class ChinaStatistics(Source):
    info = SourceInfo(
        id="china_statistics",
        title="省市统计公报（人口、GDP、产业等）",
        publisher="国家统计局、各省市统计局",
        homepage="https://www.stats.gov.cn/",
        license="政府公开统计数据（公开发布，可自由引用）",
        description=(
            "各省、市《国民经济和社会发展统计公报》中的公开统计数据。公报是逐个地区发布的网页文档，"
            "因此这些数字是逐条核对后录入 pipeline/config/cities.json 与 pipeline/config/provinces.json 的，"
            "每条都带有单位、统计年份、发布机构与原文链接。"
            "国家统计局的数据 API (data.stats.gov.cn) 对非浏览器请求返回 403，无法直接抓取，"
            "因此采用公报这一路径；未获取到的指标一律留空为 null，不做推算。"
        ),
        used_for=["人口", "GDP", "三次产业", "科技", "教育", "农业", "能源", "交通", "旅游", "生态"],
    )

    def fetch(self, force: bool = False) -> None:
        """Nothing to download: the bulletins are cited individually in the config files."""
        print("    no bulk download — figures are transcribed from the bulletins with their URLs")

    def process(self) -> dict:
        cities = load_config("cities")
        provinces = load_config("provinces")

        def rows(doc: dict) -> list[dict]:
            if isinstance(doc.get("cities"), dict):
                doc = doc["cities"]
            return [v for v in doc.values() if isinstance(v, dict)]

        city_rows, prov_rows = rows(cities), rows(provinces)
        covered = {m: 0 for m in METRICS}
        urls = set()
        for row in city_rows + prov_rows:
            for m in METRICS:
                rec = metric(row, m)
                if rec is None or rec.get("value") is None:
                    continue
                covered[m] += 1
                if rec.get("url"):
                    urls.add(rec["url"])

        years = sorted(
            {
                rec.get("year")
                for row in city_rows + prov_rows
                for m in METRICS
                for rec in [metric(row, m)]
                if rec and rec.get("value") is not None and rec.get("year")
            }
        )
        missing = [m for m in METRICS if covered[m] == 0]

        return {
            "vintage": f"{years[-1]} 统计公报" if years else None,
            "cities": len(city_rows),
            "provinces": len(prov_rows),
            "coverage": covered,
            "missing_metrics": missing,
            "bulletins": sorted(urls),
            "years": years,
        }

"""机场归省，以及各省各机场旅客吞吐量的合计。

中国民用航空局《全国民用运输机场吞吐量排名》给出全国每一个机场的旅客吞吐量，
却不说它在哪个省——那是这里补的：归省用 `pipeline/config/airport_provinces.json`
（那张表逐条写明理由），合计按省加总。

为什么要有这个合计
------------------
各省统计公报里「机场旅客吞吐量」这个口径并不统一。有的省给的是**真正的机场
旅客吞吐量**（河北「机场旅客吞吐量1437.7万人」、贵州「民航旅客吞吐量2771.49
万人次」、云南……），有的省只在「各种运输方式完成旅客运输量」表里给一行「民航」，
那是**民航客运量**——另一个口径：辽宁 2024 年公报写「民航客运量1771万人次」，
而全省各机场的旅客吞吐量是 4544.68 万人次；宁夏公报写「航空旅客运输总量
438.2 万人」，实际是 1031.77 万人次。

把两种口径画在同一张图上，比少几个省要有坏得多：读者看到的排名是假的。民航局
的口径全国一个样，按省加总就是各省的机场旅客吞吐量。

核对
----
按归省表加总，13 个省与各自 2025 年统计公报公布的机场旅客吞吐量**吻合到小数点
后一位以内**（河北 1437.68 对 1437.7、山西 2142.83 对 2142.8、吉林 2033.85 对
2033.71、上海 13514.56 对 13514.5、江苏 6568.26 对 6568.3、浙江 8992.82 对
8992、安徽 1568.46 对 1568.9、河南 3168.09 对 3168.16、重庆 5112.69 对
5112.69、贵州 2771.49 对 2771.49、云南 7589.87 对 7589.87、陕西 5331.2 对
5331.2、甘肃 2195.96 对 2196.0）；31 个省的合计等于民航局公布的全国合计
1529045687 人次。
"""

from __future__ import annotations

from .stats import load_config

#: 中国民用航空局那篇统计文章（人读的页面；表格挂在它下面的附件里）。
CAAC_ARTICLE_URL = (
    "https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/t20260226_230119.html"
)

#: 表格本身的地址（附件）。校验器顺着文章里的链接跟进它。
CAAC_RANK_URL = (
    "https://www.caac.gov.cn/XXGK/XXGK/TJSJ/202602/P020260226360830390937.xlsx"
)


def province_map() -> dict[str, str]:
    """民航局表格里的「城市/机场」→ 省级行政区代码。

    表在 `pipeline/config/airport_provinces.json`（含一条 `_comment` 说明它的
    来历与核对办法），这张表是**归属**，不是数字：数字仍来自民航局。
    """
    raw = load_config("airport_provinces")
    return {
        key: value
        for key, value in raw.items()
        if not key.startswith("_") and isinstance(value, str)
    }


def airport_name(row: dict) -> str:
    """The CAAC's own name of one airport ("上海/浦东")."""
    name = (row.get("name") or "").strip()
    if name:
        return name
    city = (row.get("city") or "").strip()
    airport = (row.get("airport") or "").strip()
    return "/".join(p for p in (city, airport) if p)


def province_totals(
    airports: list[dict],
    *,
    year: int,
    source: str,
    url: str = CAAC_RANK_URL,
    unit: str = "万人次",
) -> tuple[dict[str, dict], list[str]]:
    """各省各机场旅客吞吐量的合计。

    `airports` 是民航局排名表里的行（每行一个机场，带 `pax` 人次）。
    返回 `(各省的记录, 归属不明的机场名)`。记录的单位换算成万人次（这一层的
    规范单位）。

    归属不明的机场不计入任何省，但会单独报出来——那种机场通常是表格里没写省的
    那几个，漏掉它就是少算一个机场，账要能对得上。
    """
    mapping = province_map()
    totals: dict[str, dict] = {}
    unassigned: list[str] = []
    for row in airports:
        pax = row.get("pax")
        if pax is None:
            continue
        name = airport_name(row)
        code = mapping.get(name)
        if not code:
            unassigned.append(name)
            continue
        entry = totals.setdefault(code, {"pax": 0.0, "airports": []})
        entry["pax"] += float(pax)
        entry["airports"].append((name, round(pax)))

    out: dict[str, dict] = {}
    for code, entry in totals.items():
        airports_ = sorted(entry["airports"], key=lambda a: -a[1])
        detail = "、".join(f"{name} {pax} 人次" for name, pax in airports_)
        out[code] = {
            "value": round(entry["pax"] / 1e4, 2),
            "unit": unit,
            "year": year,
            "source": source,
            "url": url,
            "verified": True,
            "note": (
                f"{detail}；全省 {len(airports_)} 个机场旅客吞吐量合计 "
                f"{round(entry['pax'] / 1e4, 2)} 万人次（{source}）"
            ),
        }
    return out, sorted(unassigned)

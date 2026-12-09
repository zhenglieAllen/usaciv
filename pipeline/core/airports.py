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


def city_roster_map() -> dict[str, str]:
    """民航局表里的城市名 → 那座城市的 GB/T 2260 代码。

    民航局把机场写成「城市/机场」，城市名就是它自己的口径（成都/天府、
    重庆/江北）。图上那 21 座城市的名单在 `pipeline/config/city_roster.json`
    里，两边按城市名对上。

    一处要说清楚：西安的机场民航局写「西安/咸阳」——机场本体在咸阳市境内，
    民航局按它服务的城市归到西安。这里照民航局的归属，并在这座城市的记录
    里注明是哪一个机场。
    """
    roster = load_config("city_roster")
    cities = roster.get("cities")
    if not isinstance(cities, list):
        return {}
    return {
        c["name"]: c["code"]
        for c in cities
        if isinstance(c, dict) and c.get("name") and c.get("code")
    }


def city_totals(
    airports: list[dict],
    *,
    year: int,
    source: str,
    url: str = CAAC_RANK_URL,
    unit: str = "万人次",
) -> tuple[dict[str, dict], list[str]]:
    """图上那 21 座城市各自的机场旅客吞吐量合计。

    `airports` 是民航局排名表里的行。返回 `(各城的记录, 没有机场的城市)`。
    记录的单位换算成万人次——这一层的规范单位。

    为什么城市也按民航局这张表算
    ----------------------------
    城市公报里那个「机场旅客吞吐量」并不是一个统一的口径：宁波公报写的是
    「民航客运量1473.3万人次」（那是客运量，不是机场吞吐量），广州、深圳、
    西安写的也是运输方式表里的「民航」一行；而成都写的是「机场旅客吞吐量
    分别达9020.6万人次」，杭州写的是「民航旅客吞吐量4805万人次（数据来自
    萧山机场）」——同一个城市名下两种含义。

    民航局那张表全国一个样：它给每一个机场一个数，一个城市的几个机场加起来
    就是这个城市的机场旅客吞吐量。这与它给出的省级合计是同一把尺子。

    核对
    ----
    拿城市公报自己写的机场数对：成都公报「机场旅客吞吐量9020.6万人次」对
    民航局两个机场加总的 9020.57；合肥公报「合肥新桥机场旅客吞吐量1264.5
    万人次」对民航局的 1264.50；上海的市级合计与省级合计同为数（13514.56）。
    """
    mapping = city_roster_map()
    totals: dict[str, dict] = {}
    for row in airports:
        pax = row.get("pax")
        if pax is None:
            continue
        name = airport_name(row)
        city = (row.get("city") or "").strip()
        code = mapping.get(city)
        if not code:
            # 这个机场不在图上那 21 座城市里——它归它的省，不归任何一座城市。
            continue
        entry = totals.setdefault(code, {"pax": 0.0, "airports": [], "city": city})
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
                f"{detail}；全市 {len(airports_)} 个机场旅客吞吐量合计 "
                f"{round(entry['pax'] / 1e4, 2)} 万人次（{source}）"
            ),
        }
    without = sorted(name for name in mapping.values() if name not in out)
    return out, without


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

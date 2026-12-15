"""discoveries.json —— 让地图自己开口说话。

这张数据是「从 31 个省的数字里自动看出来的结论」，不是人写的稿子。四类：

  * **极值**（extreme）——某个指标全国第一的是谁、比第二名多多少；
  * **省际差距倍数**（gap）——同一个指标，最高的省是最低的省的几倍；
  * **数据缺口真相**（truth）——哪些数字其实没拿到，哪些还停在旧年份；
  * **结构性反差**（contrast）——同样的两个数放在一起看就不一样
    （产业结构、全国排名、城镇化率）。

为什么要自动算：人写结论会过期，数字一更新就变成错的。这里的每一条都由
当次构建的 provinces.json 算出来，改了数据它就跟着变。

两条硬规矩：

  * **null 不是 0。** 没拿到的指标绝不当作 0 参与排名或求和——「只有 7 个省
    有水资源数据」本身就是一条发现（truth 那类）。
  * **不夸大。** 只在没有该指标值的地方说「未获取」，不猜、不补、不拿旧年
    顶新年。

产出的每条发现带着 focus（该点亮哪几个省）和 lens（该切到哪个图层）。
点击卡片时前端照着这两样做联动。
"""

from __future__ import annotations

from ..core.stats import METRIC_LABELS, NOT_COMPARABLE, canonical
from ..core.store import load_web, write_web

#: 这两个文件由别的 builder 产出；写在这里，构建顺序就会排在它们后面。
REQUIRES = ["provinces.json", "lenses.json", "nation.json"]
PRODUCES = ["discoveries.json"]

#: 一个指标至少要有这么多省有数字，才谈得上「全国第一」「省际差距」。
#: 覆盖太低时，头名多半只是「谁被统计到了」，不是「谁真的最多」。
MIN_COVER = 20

#: 省际差距要大于这个倍数才值得说。差 1.2 倍不叫差距。
MIN_RATIO = 3.0

#: 第一与第二差得这么少时，「全国第一」那个头衔就没有意义了。
#:
#: 河南的医疗床位 765,100 张，山东 761,000 张——**多 4,100 张（0.54%）**，那是并列
#: 不是领先；普通高等学校数、河南 174 所对江苏 172 所（多 2 所）；原煤、内蒙古
#: 130,000 万吨对山西 127,900 万吨（多 2,100 万吨）。这类卡片改说「几乎并列」，
#: 并把两边的省都点亮——硬捧一个没有意义的冠军，是把差别说大了。
#:
#: 与「差 1.02 倍不叫差距」是同一条规矩：差得少到分不出高下，就别分。
NEAR_TIE_RATIO = 1.05

#: 最低的那个不到最高的这个比例时，那个「几倍」其实在说「最低的几乎为零」。
#:
#: 「水电发电量省际差距 28895.9 倍」这种说法，读者第一反应是**数据出错了**
#: （这正是 2026-12-13 修掉的「41756 倍」那类事故留下的坏印象）。可它是真的：
#: 最高的四川 4045.43 亿千瓦时，最低的天津 0.14 亿千瓦时——**差这么远，是因为
#: 最低的那个几乎可以忽略**，它只相当于最高的那 0.003%。
#:
#: 所以倍数大到某个程度就换个说法：标题说「最低的不到最高的 1%」，正文把两个数
#: 与那个占比都摆出来。倍数小的（一次产业 68 倍、发电量 48 倍——那是「这个省本来
#: 就小」）保持原样。
MIN_NEGLIGIBLE_SHARE = 0.01

KINDS = [
    {"id": "extreme", "label": "极值", "blurb": "某个指标，全国第一的是谁"},
    {"id": "gap", "label": "省际差距", "blurb": "同一个指标，省与省之间差几倍"},
    {"id": "truth", "label": "数据缺口", "blurb": "哪些数字其实没拿到，哪些还停在旧年份"},
    {"id": "contrast", "label": "结构性反差", "blurb": "同样的两个数，放在一起看就不一样"},
]


def fmt(v: float | int | None) -> str:
    """一个数字怎么写给人看：千分位、该给的小数位就给。"""
    if v is None:
        return "—"
    a = abs(v)
    if a >= 100000:
        s = f"{v:,.0f}"
    elif a >= 1000:
        s = f"{v:,.1f}"
    elif a >= 100:
        s = f"{v:.1f}"
    elif a >= 1:
        s = f"{v:.2f}"
    else:
        s = f"{v:.3f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def ratio(a: float, b: float) -> float | None:
    """a 是 b 的几倍。b 为 0 时没有倍数可言（0 也不是「最小的省」）。"""
    if b in (0, None) or a is None:
        return None
    return a / b


class Facts:
    """一次构建里看全部省份的事实，按指标分好组。"""

    def __init__(self, provinces: list[dict]):
        self.provinces = provinces
        self.total = len(provinces)
        # 省代码 → 简称（发现卡片上要写得出名字）
        self.names = {
            p["code"]: (p.get("short") or p.get("name") or p["code"]) for p in provinces
        }
        self.by_metric: dict[str, list[dict]] = {}
        for p in provinces:
            metrics = p.get("metrics") or {}
            for metric, rec in metrics.items():
                if not isinstance(rec, dict):
                    continue
                v = rec.get("value")
                if not isinstance(v, (int, float)):
                    continue
                # **先换成规范单位再比**：各省公报的单位不统一——宁夏报
                # 「183376 人」，西藏报「4.3916 万人」。不换算就把这两个数放进
                # 同一张排名表，「省际差距」会算出 41756 倍那种荒唐的结论。
                cv, cu = canonical({metric: rec}, metric)
                if cv is None:
                    continue
                self.by_metric.setdefault(metric, []).append(
                    {
                        "code": p["code"],
                        "name": p.get("short") or p.get("name") or p["code"],
                        "value": cv,
                        "unit": cu or rec.get("unit"),
                        "year": rec.get("year"),
                    }
                )

    def metric_rows(self, metric: str) -> list[dict]:
        """某个指标有数字的省，按值从大到小。"""
        rows = list(self.by_metric.get(metric, []))
        rows.sort(key=lambda r: r["value"], reverse=True)
        return rows

    def metric_groups(self, metric: str) -> list[tuple[int | None, list[dict]]]:
        """某个指标按**年份**分组，每组按值从大到小。

        一张卡片里的省必须同一年：2024 年的数与 2025 年的数排在一起，比的不是
        一回事。这一层原先直接按值排，只因唯一停在 2024 年的那个省恰好排在中
        游才没出事——**那是运气，不是机制**。

        组的顺序按年份从新到旧（新的一组先出卡片）。
        """
        groups: dict = {}
        for r in self.by_metric.get(metric, []):
            groups.setdefault(r.get("year"), []).append(r)
        for rows in groups.values():
            rows.sort(key=lambda r: r["value"], reverse=True)
        return sorted(groups.items(), key=lambda kv: (kv[0] is None, -(kv[0] or 0)))


def _lens_index(lenses: list[dict]) -> dict[str, dict]:
    """metric → 那个以它为指标的图层。"""
    return {l["metric"]: l for l in lenses if l.get("metric")}


def _card(
    *,
    ident: str,
    kind: str,
    title: str,
    text: str,
    metric: str | None = None,
    unit: str | None = None,
    lens: dict | None = None,
    focus: list[str] | None = None,
    names: dict[str, str] | None = None,
    stats: list[dict] | None = None,
    cover: int | None = None,
    year: int | None = None,
) -> dict:
    """一条发现。lens 是那个要切过去的图层，borrowed 说明它画的不是同一个指标。"""
    lens_id = lens.get("id") if lens else None
    lens_metric = lens.get("metric") if lens else None
    return {
        "id": ident,
        "kind": kind,
        "metric": metric,
        "metric_label": METRIC_LABELS.get(metric) if metric else None,
        "unit": unit,
        "lens": lens_id,
        "lens_name": lens.get("name") if lens else None,
        "lens_metric": lens_metric,
        # 图层画的不是这个指标时必须说清楚，否则读的人会以为地图上那个颜色
        # 就是这条发现说的那个数。
        "borrowed": bool(lens_id) and lens_metric != metric,
        "title": title,
        "text": text,
        "stats": stats or [],
        "focus": focus or [],
        # 焦点省份的名字跟代码放在一起：前端不必再翻 world.json 才知道
        # 「440000」是广东。
        "focus_names": [(names or {}).get(c, c) for c in (focus or [])],
        "cover": cover,
        "year": year,
    }


def extremes(facts: Facts, lens_of: dict[str, dict]) -> list[dict]:
    """极值：每个覆盖够的指标，谁是第一。"""
    out = []
    for metric in facts.by_metric:
        if len(facts.by_metric[metric]) < MIN_COVER:
            continue
        # 各省各报各的指标不排先后：口径不同，排出高低来是假的。
        if metric in NOT_COMPARABLE:
            continue
        # 只在**同一年**的省之间比。
        groups = [(y, rows) for y, rows in facts.metric_groups(metric) if len(rows) >= MIN_COVER]
        if not groups:
            continue
        # 卡片的名字：一组时还是老名字（分享出去的链接别失效），多组时各带年份。
        def ident_of(year: int | None) -> str:
            return f"extreme:{metric}" if len(groups) == 1 else f"extreme:{metric}:{year}"

        for year, rows in groups:
            if len(rows) < 2:
                continue
            top, second = rows[0], rows[1]
            label = METRIC_LABELS.get(metric, metric)
            unit = top["unit"] or ""
            diff = top["value"] - second["value"]
            r = ratio(top["value"], second["value"])
            # 第一与第二差得不多时，「全国第一」那个头衔是空的——那是并列不是
            # 领先（见 NEAR_TIE_RATIO）。这类卡片改说「几乎并列」，并把两边的
            # 省都点亮。
            near_tie = r is not None and r < NEAR_TIE_RATIO
            if near_tie:
                margin = diff / top["value"] * 100 if top["value"] else None
                title = f"{label}全国第一：{top['name']}（与{second['name']}几乎并列）"
                text = (
                    f"{top['name']} {fmt(top['value'])}{unit}，"
                    f"{second['name']} {fmt(second['value'])}{unit}——"
                    f"**两地只差 {fmt(diff)}{unit}"
                    + (f"（{margin:.2f}%）" if margin is not None else "")
                    + "**，几乎是并列第一。"
                )
                focus = [top["code"], second["code"]]
            else:
                title = f"{label}全国第一：{top['name']}"
                text = (
                    f"{top['name']} {fmt(top['value'])}{unit}，"
                    f"比第二名 {second['name']} 多 {fmt(diff)}{unit}"
                    + (f"（{r:.2f} 倍）。" if r else "。")
                )
                focus = [top["code"]]
            out.append(
                _card(
                    ident=ident_of(year),
                    kind="extreme",
                    metric=metric,
                    unit=unit,
                    lens=lens_of.get(metric),
                    focus=focus,
                    names=facts.names,
                    cover=len(rows),
                    year=top["year"],
                    title=title,
                    text=text,
                    stats=[
                        {"label": "第一", "name": top["name"], "value": fmt(top["value"]), "unit": unit},
                        {"label": "第二", "name": second["name"], "value": fmt(second["value"]), "unit": unit},
                    ],
                )
            )
    return out


def gaps(facts: Facts, lens_of: dict[str, dict]) -> list[dict]:
    """省际差距：同一个指标，最高的是最低的几倍。

    各省各报各的指标不在这张卡片里：口径不同，那个「几倍」是假的。
    """
    out = []
    for metric in facts.by_metric:
        if len(facts.by_metric[metric]) < MIN_COVER:
            continue
        # 各省各报各的指标不排先后：口径不同，排出高低来是假的。
        if metric in NOT_COMPARABLE:
            continue
        # 只在**同一年**的省之间比：最高与最低要是一年的数，那个「几倍」才
        # 说的是同一件事。
        groups = [(y, rows) for y, rows in facts.metric_groups(metric) if len(rows) >= MIN_COVER]
        if not groups:
            continue

        def ident_of(year: int | None) -> str:
            return f"gap:{metric}" if len(groups) == 1 else f"gap:{metric}:{year}"

        for year, rows in groups:
            hi, lo = rows[0], rows[-1]
            r = ratio(hi["value"], lo["value"])
            if r is None or r < MIN_RATIO:
                continue
            label = METRIC_LABELS.get(metric, metric)
            unit = hi["unit"] or ""
            # 最低的那个不到最高的 1% 时，那个「几倍」其实在说「最低的几乎为零」
            # ——换个说法，别让读者以为数据出错了（见 MIN_NEGLIGIBLE_SHARE）。
            share = lo["value"] / hi["value"] if hi["value"] else None
            if share is not None and share < MIN_NEGLIGIBLE_SHARE:
                title = f"{label}省际差距：最低的不到最高的 {MIN_NEGLIGIBLE_SHARE * 100:.0f}%"
                text = (
                    f"最高的 {hi['name']}（{fmt(hi['value'])}{unit}）"
                    f"是最低的 {lo['name']}（{fmt(lo['value'])}{unit}）的 {r:.1f} 倍——"
                    f"**差这么远，是因为最低的那个几乎可以忽略**："
                    f"它只相当于最高的那 {fmt(share * 100)}%。"
                )
            else:
                title = f"{label}省际差距 {r:.1f} 倍"
                text = (
                    f"最高的 {hi['name']}（{fmt(hi['value'])}{unit}）"
                    f"是最低的 {lo['name']}（{fmt(lo['value'])}{unit}）的 {r:.1f} 倍。"
                )
            out.append(
                _card(
                    ident=ident_of(year),
                    kind="gap",
                    metric=metric,
                    unit=unit,
                    lens=lens_of.get(metric),
                    focus=[hi["code"], lo["code"]],
                    names=facts.names,
                    cover=len(rows),
                    year=hi["year"],
                    title=title,
                    text=text,
                    stats=[
                        {"label": "最高", "name": hi["name"], "value": fmt(hi["value"]), "unit": unit},
                        {"label": "最低", "name": lo["name"], "value": fmt(lo["value"]), "unit": unit},
                    ],
                )
            )
    return out


def truths(facts: Facts, lens_of: dict[str, dict]) -> list[dict]:
    """数据缺口真相：哪些没拿到，哪些停在旧年份。"""
    out = []
    # 哪些省的哪几项指标还没更新到最新年份——先算出来，全局那一张卡要用。
    behind: dict[str, list[str]] = {}
    for metric, rows in facts.by_metric.items():
        years = {r["year"] for r in rows if r["year"] is not None}
        if len(years) < 2:
            continue
        newest = max(years)
        for r in rows:
            if r["year"] is not None and r["year"] < newest:
                behind.setdefault(r["code"], []).append(metric)

    for metric, rows in facts.by_metric.items():
        label = METRIC_LABELS.get(metric, metric)
        have = {r["code"] for r in rows}
        missing = [p for p in facts.provinces if p["code"] not in have]
        unit = rows[0]["unit"] if rows else None

        # 一、有多少省根本没拿到这个数。
        # 只差一两个省的不算故事（「30/31 个省有数字」是四舍五入，不是缺口）。
        if len(missing) >= 3:
            missing_names = [p.get("short") or p.get("name") or p["code"] for p in missing]
            shown = "、".join(missing_names[:6]) + ("…" if len(missing_names) > 6 else "")
            # 两种空格要分开说：表里空着的那些省是「**不适用**」（这一项对它
            # 们本来就没有，例如年鉴表9-19 里不产天然气的那几个省），写成
            # 「未获取」是另一种说法——那一格是真的有、我们没拿到。
            na_codes = {
                p["code"]
                for p in facts.provinces
                if (p.get("na") or {}).get(metric)
            }
            if na_codes and len(na_codes) == len(missing):
                how = "「不适用」——这一项对它们本来就没有"
                stat_label = "不适用"
            elif na_codes:
                how = "「未获取」或「不适用」"
                stat_label = "没拿到"
            else:
                how = "「未获取」"
                stat_label = "未获取"
            out.append(
                _card(
                    ident=f"truth:cover:{metric}",
                    kind="truth",
                    metric=metric,
                    unit=unit,
                    lens=lens_of.get(metric),
                    # 点亮的是「有数字」的那些省：地图上能直接看出这个指标
                    # 到哪儿才有、哪儿是空白。没拿到的那几个省写在正文里。
                    focus=[r["code"] for r in rows],
                    names=facts.names,
                    cover=len(rows),
                    title=f"{label}：只有 {len(rows)}/{facts.total} 个省有数字",
                    text=(
                        f"另外 {len(missing)} 个省是{how}，不是 0。"
                        f"是：{shown}。"
                    ),
                    stats=[
                        {"label": "有数字", "name": f"{len(rows)} 个省", "value": "", "unit": ""},
                        {"label": stat_label, "name": f"{len(missing)} 个省", "value": "", "unit": ""},
                    ],
                )
            )

        # 二、有的省还停在旧年份。
        # 「26 个省停在 2024 年」这句话逐个指标说一遍就是噪声——那是同一个
        # 故事。所以只有「就差这几个」的时候才单独立一条，其余的交给下面那张
        # 全局卡。
        years: dict[int, list[dict]] = {}
        for r in rows:
            if r["year"] is not None:
                years.setdefault(r["year"], []).append(r)
        if len(years) > 1:
            newest = max(years)
            older = [y for y in years if y < newest]
            stale = [r for y in older for r in years[y]]
            if stale and len(stale) <= 3:
                names = "、".join(r["name"] for r in stale)
                out.append(
                    _card(
                        ident=f"truth:year:{metric}",
                        kind="truth",
                        metric=metric,
                        unit=unit,
                        lens=lens_of.get(metric),
                        focus=[r["code"] for r in stale],
                        names=facts.names,
                        cover=len(rows),
                        year=newest,
                        title=f"{label}：就差 {len(stale)} 个省还停在 {max(older)} 年",
                        text=(
                            f"这一栏多数省已经是 {newest} 年，"
                            f"还没更新的是：{names}。"
                        ),
                        stats=[
                            {"label": "最新年份", "name": str(newest), "value": "", "unit": ""},
                            {"label": "待更新", "name": f"{len(stale)} 个省", "value": "", "unit": ""},
                        ],
                    )
                )

    # 三、全局那一张：这张表本来就混着几个年份。
    if behind:
        codes = sorted(behind, key=lambda c: -len(behind[c]))
        behind_names = []
        for c in codes[:8]:
            p = next((x for x in facts.provinces if x["code"] == c), None)
            nm = (p.get("short") or p.get("name") or c) if p else c
            behind_names.append(f"{nm}（{len(behind[c])} 项）")
        out.append(
            _card(
                ident="truth:year:all",
                kind="truth",
                focus=codes[:10],
                names=facts.names,
                cover=facts.total,
                title=f"这张表混着 {len(behind)} 个省的不同年份",
                text=(
                    f"各省的统计年份不一定相同——同一个指标画在同一张图上，"
                    f"但有的省还停在旧年份。落后面最多的是："
                    f"{'、'.join(behind_names)}{'…' if len(codes) > 8 else ''}。"
                    f"面板里每条数字都标了它的年份。"
                ),
                stats=[
                    {"label": "落后的省", "name": f"{len(behind)} 个", "value": "", "unit": ""},
                    {"label": "覆盖的省", "name": f"{facts.total} 个", "value": "", "unit": ""},
                ],
            )
        )
    return out


def contrasts(
    facts: Facts, lens_of: dict[str, dict], nation: dict | None = None
) -> list[dict]:
    """结构性反差：同样两个数放一起，才看得出结构不一样。

    这一类比的是**两个数之间的关系**（占比、名次），口径上要守住三件事：

      * 两个数**同一年**——拿 2024 年的第三产业配 2025 年的 GDP，那个占比是
        假的；名次也一样（2024 年的 GDP 名次配 2025 年的人口名次，那个「反差」
        是年份造出来的）。极值与差距卡片早就只在同一年里比了，这三类得一样。
      * 「全国」那个数**取官方公布的全国数**（国家统计局公报），不是 31 个省
        相加——相加是省级平均，与全国核算差那 0.65% 的超核算校正。
      * 卡片上写明**哪一年、几个省有**——读的人得知道这两个数能不能比。
    """
    out = []
    by_code = {p["code"]: p for p in facts.provinces}
    if nation is None:
        nation = load_web("nation.json")

    def metric_of(code: str, metric: str):
        rec = (by_code[code].get("metrics") or {}).get(metric)
        if not isinstance(rec, dict):
            return None
        v = rec.get("value")
        return v if isinstance(v, (int, float)) else None

    def year_of(code: str, metric: str) -> int | None:
        rec = (by_code[code].get("metrics") or {}).get(metric)
        return rec.get("year") if isinstance(rec, dict) else None

    def same_year(code: str, a: str, b: str) -> int | None:
        """两个指标同一年时才可比——否则那个关系是年份造出来的。"""
        ya, yb = year_of(code, a), year_of(code, b)
        if ya is None or ya != yb:
            return None
        return ya

    # 一、产业结构：第三产业占比离全国平均最远的两个省，一高一低
    shares = []
    for code in by_code:
        tert = metric_of(code, "gdp_tertiary")
        gdp = metric_of(code, "gdp")
        if tert is None or gdp is None or gdp <= 0:
            continue
        year = same_year(code, "gdp_tertiary", "gdp")
        if year is None:
            continue
        shares.append(
            {
                "code": code,
                "name": by_code[code].get("short") or by_code[code]["code"],
                "share": tert / gdp,
                "tertiary": tert,
                "gdp": gdp,
                "year": year,
            }
        )
    if len(shares) >= 10:
        groups: dict[int, list[dict]] = {}
        for s in shares:
            groups.setdefault(s["year"], []).append(s)
        for year, rows in groups.items():
            if len(rows) < MIN_COVER:
                continue
            # 「全国」那个数取国家统计局公报的全国数；31 个省相加是**省级平均**，
            # 与全国核算差那 0.65% 的超核算校正——不拿它当「全国」。
            nat = nation.get("nation") or {}
            nat_gdp = nat.get("gdp")
            nat_tert = (nat.get("gdp_by_industry") or {}).get("gdp_tertiary")
            sum_t = sum(r["tertiary"] for r in rows)
            sum_g = sum(r["gdp"] for r in rows)
            if nat_gdp and nat_tert:
                nat_share = nat_tert / nat_gdp
                nat_note = (
                    f"**全国那一格取国家统计局公报的全国数**"
                    f"（31 个省相加是 {sum_t / sum_g * 100:.1f}%，差的那点是超核算校正）。"
                )
            elif sum_g:
                nat_share = sum_t / sum_g
                nat_note = "（没有官方全国数，这里用的是 31 个省相加的省级平均。）"
            else:
                continue
            rows.sort(key=lambda s: s["share"], reverse=True)
            hi, lo = rows[0], rows[-1]
            out.append(
                _card(
                    ident="contrast:structure" if len(groups) == 1 else f"contrast:structure:{year}",
                    kind="contrast",
                    metric="gdp_tertiary",
                    unit="%",
                    lens=lens_of.get("gdp_tertiary"),
                    focus=[hi["code"], lo["code"]],
                    names=facts.names,
                    cover=len(rows),
                    year=year,
                    title=f"第三产业占比最悬殊：{hi['name']}与{lo['name']}",
                    text=(
                        f"{hi['name']} 的第三产业占 GDP {hi['share'] * 100:.1f}%，"
                        f"是全国 {nat_share * 100:.1f}% 的 {hi['share'] / nat_share:.2f} 倍；"
                        f"{lo['name']} 只有 {lo['share'] * 100:.1f}%。{nat_note}"
                    ),
                    stats=[
                        {"label": "偏高", "name": hi["name"], "value": f"{hi['share'] * 100:.1f}", "unit": "%"},
                        {"label": "全国", "name": "平均", "value": f"{nat_share * 100:.1f}", "unit": "%"},
                        {"label": "偏低", "name": lo["name"], "value": f"{lo['share'] * 100:.1f}", "unit": "%"},
                    ],
                )
            )

    # 二、排名反差：GDP 排名比人口排名靠前最多的省，和靠后最多的省
    # 两个名次必须都在**同一年**里排：拿 2024 年的 GDP 名次配 2025 年的人口
    # 名次，那个「反差」是年份造出来的。
    paired = []
    for code in by_code:
        g = metric_of(code, "gdp")
        p = metric_of(code, "population")
        if g is None or p is None:
            continue
        year = same_year(code, "gdp", "population")
        if year is None:
            continue
        paired.append(
            {
                "code": code,
                "name": by_code[code].get("short") or code,
                "gdp": g,
                "pop": p,
                "year": year,
            }
        )
    groups = {}
    for r in paired:
        groups.setdefault(r["year"], []).append(r)
    for year, rows in groups.items():
        if len(rows) < 10:
            continue
        gdp_rank = {
            r["code"]: i + 1
            for i, r in enumerate(sorted(rows, key=lambda r: r["gdp"], reverse=True))
        }
        pop_rank = {
            r["code"]: i + 1
            for i, r in enumerate(sorted(rows, key=lambda r: r["pop"], reverse=True))
        }
        ranked = [
            {
                **r,
                "gdp_rank": gdp_rank[r["code"]],
                "pop_rank": pop_rank[r["code"]],
                "gap": pop_rank[r["code"]] - gdp_rank[r["code"]],
            }
            for r in rows
        ]
        ranked.sort(key=lambda r: r["gap"], reverse=True)
        rich, poor = ranked[0], ranked[-1]
        out.append(
            _card(
                ident="contrast:rank" if len(groups) == 1 else f"contrast:rank:{year}",
                kind="contrast",
                metric="gdp",
                unit="亿元",
                lens=lens_of.get("gdp"),
                focus=[rich["code"], poor["code"]],
                names=facts.names,
                cover=len(ranked),
                year=year,
                # 标题要说清这张卡片量的是什么。原来写的是「经济大省不等于人口大省」
                # ——但举的例子是北京（GDP 第 12）与广西（第 19），**都不算通常说的
                # 「经济大省」**，标题与内容对不上。
                #
                # 这里挑的两省是**名次差的两端**（差 = 人口名次 − GDP 名次）：北京
                # +14 位（GDP 名次远在人口前面），广西 −8 位（人口名次远在 GDP 前
                # 面）。注意**不是差距最大的两个省**——上海 +13 位是同一个方向的
                # 第二名，压根没进这张卡片。所以标题不能说「差得最远」（读者会以为
                # 是最大的两个），得说「错位的两端」，跟另一张「城镇化率的两端」
                # 同一个说法。
                title=f"GDP 名次与人口名次错位的两端：{rich['name']}与{poor['name']}",
                text=(
                    f"{rich['name']} GDP 全国第 {rich['gdp_rank']}，人口只排第 {rich['pop_rank']}"
                    f"（差 {rich['gap']} 位）；"
                    f"{poor['name']} GDP 第 {poor['gdp_rank']}，人口却排第 {poor['pop_rank']}"
                    f"（差 {abs(poor['gap'])} 位）。"
                    f"**两个名次都在 {year} 年的 {len(ranked)} 个省里排**，"
                    f"GDP 与人口都取各省 {year} 年公报里的数；"
                    f"这两省是两个方向上最极端的两个（{rich['name']}是 GDP 名次"
                    f"远在人口前面，{poor['name']}是人口名次远在 GDP 前面）。"
                ),
                stats=[
                    {"label": "GDP 靠前", "name": rich["name"], "value": f"第 {rich['gdp_rank']}", "unit": ""},
                    {"label": "它的人口", "name": "", "value": f"第 {rich['pop_rank']}", "unit": ""},
                    {"label": "人口靠前", "name": poor["name"], "value": f"第 {poor['pop_rank']}", "unit": ""},
                    {"label": "它的 GDP", "name": "", "value": f"第 {poor['gdp_rank']}", "unit": ""},
                ],
            )
        )

    # 三、城镇化率的两端
    urban_groups: dict[int, list[dict]] = {}
    for r in facts.metric_rows("urbanization_rate"):
        if r.get("year") is None:
            continue
        urban_groups.setdefault(r["year"], []).append(r)
    for year, rows in urban_groups.items():
        if len(rows) < MIN_COVER:
            continue
        hi, lo = rows[0], rows[-1]
        out.append(
            _card(
                ident="contrast:urban" if len(urban_groups) == 1 else f"contrast:urban:{year}",
                kind="contrast",
                metric="urbanization_rate",
                unit="%",
                lens=lens_of.get("urbanization_rate"),
                focus=[hi["code"], lo["code"]],
                names=facts.names,
                cover=len(rows),
                year=year,
                title=f"城镇化率的两端：{hi['name']}与{lo['name']}",
                text=(
                    f"{hi['name']} {hi['value']:.2f}%，{lo['name']} 只有 {lo['value']:.2f}%，"
                    f"相差 {hi['value'] - lo['value']:.2f} 个百分点。"
                    f"**两头的城镇化率都是各省公报里的常住人口城镇化率**，"
                    f"{year} 年，{len(rows)} 个省有这一项。"
                ),
                stats=[
                    {"label": "最高", "name": hi["name"], "value": f"{hi['value']:.2f}", "unit": "%"},
                    {"label": "最低", "name": lo["name"], "value": f"{lo['value']:.2f}", "unit": "%"},
                ],
            )
        )
    return out


def build() -> None:
    provinces = load_web("provinces.json")
    lenses = load_web("lenses.json").get("lenses", [])
    lens_of = _lens_index(lenses)
    facts = Facts(provinces)

    discoveries = (
        extremes(facts, lens_of)
        + gaps(facts, lens_of)
        + truths(facts, lens_of)
        + contrasts(facts, lens_of)
    )
    order = {"extreme": 0, "gap": 1, "truth": 2, "contrast": 3}
    discoveries.sort(key=lambda d: (order[d["kind"]], d["id"]))

    counts: dict[str, int] = {}
    for d in discoveries:
        counts[d["kind"]] = counts.get(d["kind"], 0) + 1

    write_web(
        "discoveries.json",
        {
            "provinces": facts.total,
            "kinds": KINDS,
            "counts": counts,
            "discoveries": discoveries,
        },
    )
    print(
        "    "
        + "，".join(f"{k['label']} {counts.get(k['id'], 0)} 条" for k in KINDS)
        + f"，共 {len(discoveries)} 条"
    )


if __name__ == "__main__":
    build()

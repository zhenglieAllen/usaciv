"""The shape of a statistics value, and how values are aggregated.

A statistic is never a bare number. It is a record:

    {"value": 21843.0, "unit": "亿元", "year": 2024,
     "source": "北京市统计局《2024年北京市国民经济和社会发展统计公报》",
     "url": "https://...", "verified": true}

`value` may be `null`, which means "not obtained". That `null` travels through the
whole pipeline unchanged: it is never rounded to 0, never averaged away, and the
UI renders it as "未获取". A missing statistic and a statistic that happens to be
zero are different facts and must stay different all the way to the screen.

The same rule applies to the statistical year: two figures of the same metric from
different years are not added together. `sum_metric` refuses to sum across years
and returns `None` instead, so a national total can never silently mix 2023 and
2024 figures.
"""

from __future__ import annotations

import json
from pathlib import Path

from .paths import CONFIG

# Every metric the pipeline knows how to carry. The keys match the `metric`
# fields of pipeline/config/civ_mapping.json.
METRICS = (
    "population",
    "gdp",
    "gdp_per_capita",
    # 人均地区生产总价的**第二把尺子**：《中国统计年鉴2025》表3-9「地区生产总值
    # （2024年）」里的「人均地区生产总值」一列——31 个省同一时点（2024 年）、
    # 同一口径，其中 4 个省（吉林、黑龙江、上海、山东）的公报根本不公布这个
    # 数。各省公报自己报的那个数（27 个省有，2025 年）另存在 `gdp_per_capita`
    # 一格，不与这一格混用（年份不同）。
    "gdp_per_capita_yearbook",
    "gdp_primary",
    "gdp_secondary",
    "gdp_tertiary",
    "gdp_tertiary_culture",
    "patents",
    # 有效发明专利的**第二把尺子**：本市自己报的那一份。
    #
    # 国家知识产权局《2025知识产权统计年报》表3-2「分地区国内发明专利有效量」
    # 是全国一把尺子（同口径、同时点），市与市之间可比——`patents` 那一格
    # 统一用它（见 `core.stats.merge_ministry`）。**但两个官方数有时对不上**：
    # 西安本市市场监管局在公报里报的是 124675 件，知识产权局那张表是 126494
    # 件，差 1819 件（1.46%）——**那不是四舍五入**（两个数都是精确值）。
    #
    # 差得看得见时（超过 1%），两个数**并排摆出来**：这一格放本市自己报的那一
    # 份，注记写明差多少、差在哪两个系统。差得小的（其余 9 座有专利的城，
    # 差 0.00%～0.10%，是市局与国家局对账的零头）不并排——两行几乎一样的
    # 数只会让读者问哪个对；那两个数写在 `patents` 那一格的注记里。
    "patents_local",
    "rnd_spend",
    # 研发经费的**第二把尺子**：《中国统计年鉴2025》表20-7「分地区规模以上工业企业
    # 研究与试验发展(R&D)活动及专利情况(2024年)」——31 个省同一时点（2024 年）、
    # 同一口径。它是**规模以上工业企业**的 R&D 经费，**不是全社会**；全社会那一把
    # （`rnd_spend`）各省自己报，没有全国分地区表可对照 ⇒ 两把尺子不并排。
    "rnd_spend_industrial",
    "universities",
    # 普通高等学校数的**第二把尺子**：《中国统计年鉴2025》表21-15「分地区普通、
    # 职业高等学校情况(2024年)」——31 个省同一时点（2024 年）、同一口径
    # （国家统计局把独立学院计入普通高等学校），全国一行 2870 所，31 个省
    # 相加与全国那一行分毫不差。各省公报自己报的那个数（16 个省 2025 年，
    # 另有云南、宁夏 2024 年的）另存在 `universities` 一格，不与这一格混用
    # （年份不同，混在一层里会把 2024 与 2025 搅在一起）。
    "universities_yearbook",
    "university_students",
    # 本专科在校生的**第二把尺子**：《中国统计年鉴2025》表21-14「分地区普通、
    # 职业本专科学生情况(2024年)」——31 个省同一时点（2024 年）、同一口径
    # （普通本科 + 职业本科 + 专科，研究生单列不计入），浙江、山东、湖南这
    # 3 个省的教育公报不给这个数。各省公报自己报的那个数（28 个省有，口径
    # 各省不同——海南含研究生、青海比本专科宽）另存在 `university_students`
    # 一格，不混进这一格比。
    "university_students_yearbook",
    "grain_output",
    "electricity",
    # 本省公报自己报的发电量：口径各省不一（多半是规模以上工业），与上面的
    # 全社会发电量不是同一件事，另起一格留着，不混进同一层里比。
    "electricity_local",
    "mineral_output",
    # 原煤产量的**全国一把尺子的那一份**：《中国统计年鉴2025》表9-19「分地区
    # 主要能源产品产量」的「原煤」一列（2024 年）——23 个省有（表里另外 8 个省
    # 这一格是空的，它们不产原煤），31 个省同一时点、同一口径，全国一行
    # 47.81 亿吨。上面的 `mineral_output` 是**各省公报自己报的**那一个矿种
    # （各省报的矿种各不相同：铁矿石原矿、原煤、原油、原铝——单位都是万吨，
    # 量的却是四种东西），横向排名是假的，所以不排名。
    "coal_output",
    # 表9-19 的另外两列：**天然气**（28 个省有，表里浙江、福建、西藏是空的）与
    # **焦炭**（27 个省有，表里北京、海南、西藏、青海是空的）。同一张表、同一
    # 时点（2024 年）、同一口径——与原煤一样是「全国一把尺子」，所以这两列
    # **可以横向比**（原煤那一列的 23 个省也是这么比的）。全国一行分别是
    # 2464.51 亿立方米与 48927.25 万吨。
    "natural_gas_output",
    "coke_output",
    # 表9-19 的第五列：**水电**（# 是「其中」——水电是发电量里的水电那一部分）。
    # 30 个省有（表里上海是空的——上海没有水电），全国一行 14256.82 亿千瓦时。
    # 同一张表、同一时点、同一口径，**能与别的省横向比**，并且每个省的水电都
    # 不超过它那一行的发电量（子项不越界）。
    "hydro_output",
    # 旅游收入**有两个口径**。`tourism_revenue` 是全口径（含入境游客的花费），
    # 地图「旅游」图层画的就是它；`tourism_revenue_domestic` 是**只是国内那一
    # 半**的那一格（上海、河北、内蒙古、天津的公报报的是这个）——另存一格，
    # 不与全口径混在一层里比（两类的数差得可不少：上海的国际那半就占它国内
    # 那半的四分之一）。
    "tourism_revenue",
    "tourism_revenue_domestic",
    "port_throughput",
    "airport_passengers",
    "railway_km",
    "hsr_km",
    "road_km",
    "forest_cover",
    # 森林覆盖率（第九次全国森林资源清查 2014—2018）：31 个省同一把尺子、同一
    # 时点，可以横向比。各省公报自己报的那个数（有的按年度监测、有的按本省
    # 现行口径）口径与时点都不同，另起一格，不混进同一层里比。
    "forest_cover_census",
    # 森林覆盖率（2024 年全国森林草原湿地荒漠化普查）：**又一把尺子**——
    # 《中国统计年鉴2026》表8-21 的「森林覆盖率」一列，31 个省同一把尺子、
    # 同一时点（2024 年），可以横向比。与 `forest_cover_census`（第九次清查
    # 2014—2018）**不是同一轮普查**，不混比；与 `forest_cover`（各省自己报的
    # 现行值，8 个省，口径与时点各省都不同）也不是一把尺子。
    "forest_cover_2024",
    "water_resources",
    "urbanization_rate",
    "per_capita_income",
    "hospital_beds",
    # 医疗床位的**第二把尺子**：《中国统计年鉴2025》表22-6「医疗卫生机构床位」
    # （2024 年），31 个省同一时点、同一口径。各省公报自己报的那个数（27 个省
    # 有，口径各省不同）另存在 `hospital_beds` 一格，不混进这一格比。
    "hospital_beds_yearbook",
    # 城镇新增就业：公报里最常写的那个就业数字（当年新增，不是就业人员数）。
    # 与「就业人员」（employed）不是一个口径，所以单列一个指标。
    "new_jobs",
    # 就业人员：**年末就业人员**（全部就业人员，不是城镇就业人员）。
    # 《中国统计年鉴2026》表4-3「分地区就业人员构成（2025年底数）」给了分省值：
    # 31 个省同一把尺子、同一时点，全国一行 72504 万人——与《2025年统计公报》
    # 的「年末全国就业人员72504万人」逐字相同，31 个省相加也正好是 72504。
    # ⇒ 这一格由年鉴说了算，公报里读到的数不采信（见 `YEARBOOK_CALIBER`）。
    "employed",
    # 城镇调查失业率：各省公报给的是「城镇调查失业率均值」，口径一致，但
    # 不是每个省都公布（没公布的记 null）。
    "unemployment",
    # 城市这一层才有的三个「市政·绿化」指标：住建部《中国城市建设统计年鉴2025》
    # 表1-1-1「2025年全国城市市政公用设施水平（按城市分列）」——37 座城市同一
    # 时点（2025 年）、同一把尺子（**城市建设统计体系**，与森林清查那一族不是
    # 一回事），表是 Excel（文字层完整，xlrd 直读）。
    # 口径（用年鉴自己同年另两张表逐城复算，33 城三项差 0.000%）：
    #   建成区绿化覆盖率＝建成区绿化覆盖面积÷建成区面积；
    #   建成区绿地率＝建成区绿地面积÷建成区面积；
    #   人均公园绿地面积＝公园绿地面积÷（城区人口＋城区暂住人口）
    #   ——**分母是城区人口（含暂住人口），不是全市常住人口**。
    # **省那一层不设这三个指标**（省没有「建成区」这个概念）——见 `promote.py`
    # 的 `PROVINCE_METRICS` 排除表。
    "green_cover_rate",
    "green_space_rate",
    "park_green_per_capita",
)


def record(
    value,
    *,
    unit: str | None = None,
    year: int | None = None,
    source: str | None = None,
    url: str | None = None,
    verified: bool = False,
    note: str | None = None,
) -> dict:
    """One statistics record. `value` may be None ("not obtained")."""
    rec = {
        "value": value,
        "unit": unit,
        "year": year,
        "source": source,
        "url": url,
        "verified": bool(verified),
    }
    if note:
        rec["note"] = note
    return rec


def load_config(name: str) -> dict:
    """Read a hand-checked statistics file from pipeline/config/ (missing → {})."""
    path = CONFIG / f"{name}.json"
    if not path.exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


#: The two metrics that do **not** come from a province's own bulletin.
#:
#: The road and railway network figures are published per province in the
#: 《中国统计年鉴》, and the province's bulletin reports a different figure for
#: the same thing (its own administrative count). The yearbook figure is the
#: one this project uses — so a number read out of a bulletin must never
#: replace it.
#:
#: 发电量也是同一回事，而且差得更多：《中国统计年鉴》表9-19 给的是**全社会
#: 发电量**，各省公报报的多半是**规模以上工业发电量**——江西差 8%、湖南差 12%、
#: 河南差 10%，把两种口径画在一张图上比是假的。31 个省都用年鉴那一把尺子，
#: 全国 100868.81 与 31 个省相加的 100868.83 只差 0.02（四舍五入）——读者
#: 自己就能验。各省公报自己报的那个数没有丢，另有单独一格
#: （`electricity_local`——本省公报口径发电量）。
#:
#: 就业人员也是年鉴说了算的：表4-3 给的是**年末就业人员**（全部就业人员），
#: 31 个省同一把尺子、同一时点（2025 年底），全国一行 72504 万人。各省公报
#: 给的就业数字多半是**城镇**就业人员（有的只给城镇新增就业，那是另一口径，
#: 单列在 `new_jobs`）——两者不能混着比，所以公报里读到的数一律不采信。
YEARBOOK_CALIBER = {"road_km", "railway_km", "electricity", "rnd_spend_industrial", "employed"}

#: 部委口径：这两项不由各省自己的公报说了算，全国一把尺子。
#:
#: 港口货物吞吐量用交通运输部《港口货物、集装箱吞吐量》的口径（主要港口，
#: 依据《全国港口与航道布局规划》）。各省公报报的是另一个口径——有的只报沿海
#: 港口（河北、福建、山东），有的报全省所有港口（重庆），有的报主要港口
#: （海南）——混在一张图上比是假的。
#:
#: 水资源总量用水利部《中国水资源公报》表6的口径。浙江的公报报的是**多年
#: 平均**（2024 年那份是 1209 亿立方米），公报的水资源总量根本不是那一年的数。
MINISTRY_CALIBER = {"port_throughput", "water_resources"}

#: 这些指标不由公报说了算：公报里读出来的数一律不采信。
CALIBER_GUARD = YEARBOOK_CALIBER | MINISTRY_CALIBER

#: 这些指标在省一层是**各省自己报**的：各省的口径不同，横向比是假的。
#:
#: 它们每一个在 `known_gaps.json` 的理由里都写着这句话——「混在一层里比是假的」
#: 「不能横向比」「横向排名是假的」。所以拿它们算「省际差距倍数」或者排出
#: 「全国第一」，等于用一把尺子不一样的数排高低：
#:
#:   * `hospital_beds`——新疆报的是「医院、卫生院实有床位」，窄一层；
#:   * `forest_cover`——各省的时点与口径都不同；
#:   * `electricity_local`——3 个省报全社会口径，其余报规模以上工业口径；
#:   * `mineral_output`——各省报的是四种不同的矿（煤、油、矿石、铝）；
#:   * `university_students`——各省公报报的「普通高等学校在校生」口径各不
#:     相同：海南含研究生（多 3.05 万），青海比本专科宽（多 2.66 万），
#:     另一些省只给本专科，横向比是假的。
#:
#: 它们的**全国一把尺子**另有一格（`hospital_beds_yearbook`、
#: `forest_cover_census`、`forest_cover_2024`、`electricity`、
#: `university_students_yearbook`），那一格可以排。
NOT_COMPARABLE = {
    "hospital_beds",
    "forest_cover",
    "electricity_local",
    "mineral_output",
    "university_students",
    # 各省公报自己报的普通高等学校数：口径各省不同——湖南 2024 年的公报
    # 报 128 所（本科 41 所 + 高职高专 87 所，**不含 12 所独立学院**），
    # 而年鉴表21-15 把独立学院计入，是 140 所。同一件事两种数法，排先后
    # 排出来的名次可能是错的，所以这一格不排名；可横向比的是年鉴那一格
    # （31 个省同一把尺子，地图上「普通高等学校数」图层画的就是它）。
    "universities",
    # 研发经费支出（全社会口径）：**各省自己报**，没有全国分地区表可对照——
    # 《中国统计年鉴》第二十章分地区的那张表是**规模以上工业企业**口径（另存
    # `rnd_spend_industrial`），全社会的分地区数据在《中国科技统计年鉴》里，要订阅。
    # ⇒ 这一格不出名次（目前只有江西一省有值：2024 年 666.28 亿元）。
    "rnd_spend",
}

#: 城市这一层**不出名次**的产出（产出键，不是指标名）。
#:
#: 与 `NOT_COMPARABLE` 同一套道理：各省各报各的指标，排先后是假的。
#:
#: * `campus`（普通高等学校数）——省那一层已经把它列进 `NOT_COMPARABLE`
#:   （湖南的口径不含 12 所独立学院）；城市侧不认就是自相矛盾。
#: * `ecology`（森林覆盖率）——各省的口径与时点都不同（有的按年度普查成果、
#:   有的按本省监测）。
#: * `culture`（文化产业增加值）——各省报的范围不同（广东报「文化及相关产业
#:   增加值」，宁夏报「文化产业增加值」）。
#:
#: 这三项只出值与说明（说明写在 `yield_notes` 里，构建时算好），不出名次。
#: 构建器（build/cities.py）与闸门（check.py）都从这一处取。
CITY_NOT_COMPARABLE = ("campus", "ecology", "culture")


#: 这些指标**不能相加**：人均是除法，不是加法——31 个省的人均加起来没有意义。
#: 全国那一格只能来自全国发表的数（国家统计局的全国公报），不能由各省相加
#: 得到。`build/nation.py` 的加总兜底因此跳过这几项。
NOT_SUMMABLE = {
    "gdp_per_capita",
    "gdp_per_capita_yearbook",
    "per_capita_income",
    # 比率与人均不能相加：建成区绿化覆盖率、建成区绿地率都是「面积÷面积」，
    # 人均公园绿地面积是「面积÷人口」——31 个省（或 37 座城市）加起来没有意义。
    "green_cover_rate",
    "green_space_rate",
    "park_green_per_capita",
}


def merge_bulletins(row: dict, extra: dict) -> list[str]:
    """Merge the figures read out of a bulletin into `row` (see merge_newer).

    The caliber-guarded metrics are left out: 公路里程与铁路营业里程一律用
    《中国统计年鉴》的分省口径，港口货物吞吐量一律用交通运输部的口径，公报里的
    数不采信（各省公报在这几项上与它们各自的口径不同）。

    Every builder that shows these figures has to merge them the same way, or
    the map and the province profile end up quoting two different numbers for
    the same metric — so they all come through this one function.
    """
    return merge_newer(row, {k: v for k, v in extra.items() if k not in CALIBER_GUARD})


def merge_missing(row: dict, extra: dict) -> list[str]:
    """Fill the metrics `row` does not have from `extra`; returns what was filled.

    A figure that is already there is never replaced. The figures in
    pipeline/config/ were read by a person out of a bulletin and checked one
    by one; a figure read out of a table may fill a hole but may not overrule
    one. A metric that is absent and a metric whose value is `null` are the
    same hole — both are filled.
    """
    filled: list[str] = []
    for key, rec in extra.items():
        if not isinstance(rec, dict) or rec.get("value") is None:
            continue
        cur = row.get(key)
        if isinstance(cur, dict) and cur.get("value") is not None:
            continue
        row[key] = rec
        filled.append(key)
    return filled


def merge_newer(row: dict, extra: dict) -> list[str]:
    """Fill the metrics `row` does not have from `extra`, and take the newer year.

    This is the rule the yearly refresh follows, metric by metric: a figure
    of a later year replaces the one the config has, a figure of the same year
    does not (the config's number was checked by a person), and a metric the
    new bulletin does not mention keeps the older figure — with that figure's
    own year, so the panel can say "this province's 2024 figure".

    Returns the metrics that were filled or replaced.
    """
    changed: list[str] = []
    for key, rec in extra.items():
        if not isinstance(rec, dict) or rec.get("value") is None:
            continue
        cur = row.get(key)
        if not isinstance(cur, dict) or cur.get("value") is None:
            row[key] = rec
            changed.append(key)
            continue
        cur_year = cur.get("year")
        new_year = rec.get("year")
        if isinstance(cur_year, int) and isinstance(new_year, int) and new_year > cur_year:
            row[key] = rec
            changed.append(key)
    return changed


#: 部委口径的出处（判「这一格是不是也来自部委」用）。
#:
#: 中国民用航空局与国家知识产权局那两份表最容易被搞混：档案里 18 个省的
#: 机场旅客吞吐量早就换成了民航局的数，那 18 行的 `source` 与部委记录里的
#: `source` 几乎一样、只是标题多了一个——**只比字符串会把部委的记录当成
#: 公报的记录接一遍**，写出「该省自己的公报报的是民航局的数」这种鬼话。
MINISTRY_SOURCES = ("交通运输部", "水利部", "中国民用航空局", "国家知识产权局")

#: 《中国统计年鉴》的分省表。
YEARBOOK_SOURCES = ("中国统计年鉴",)


def merge_ministry(
    row: dict, extra: dict, what: str = "部委那一份", scope: str = "省"
) -> list[str]:
    """部委的表顶掉**同年**的公报值。

    与 `merge_newer` 不同：**同一年也顶掉**。

    为什么：部委的表是一把尺子（31 个省同一个口径、同一时点），公报里那一格
    是各省自己报的——同一件事的两个出处混在一层里，读者点开一个省看到的出处
    与另一个省不同，图上一个颜色底下是两套来源。

    公报原来那个数**不丢**：它被写进新记录的注记里（"…自己那份公报报的是…"），
    连**年份**与**差多少**一起写出来。差得看得见时（超过 1%，那不是四舍五入
    的零头）另设一格把两个数并排摆着（城市侧的 `patents_local` 就是这么来的），
    注记里那句「两个出处给的是同一件事」也就换成了「两个出处的数对不上」。

    `extra` 里没有的那一项（部委的表没有这一格）不动。
    """
    changed: list[str] = []
    for key, rec in extra.items():
        if not isinstance(rec, dict) or rec.get("value") is None:
            continue
        cur = row.get(key)
        new = dict(rec)
        if isinstance(cur, dict) and cur.get("value") is not None:
            cur_year = cur.get("year")
            new_year = rec.get("year")
            # 公报里那个数更新时不顶掉——它更近。
            if (
                isinstance(cur_year, int)
                and isinstance(new_year, int)
                and cur_year > new_year
            ):
                continue
            if _is_a_bulletin(cur):
                new["note"] = _with_the_bulletin_figure(rec, cur, what, scope)
        row[key] = new
        changed.append(key)
    return changed


def _is_a_bulletin(rec: dict) -> bool:
    """这一格的值是从该省自己的公报里读出来的吗？

    判的是**出处是不是部委的表**——不是比字符串。中国民用航空局那 18 个省
    的档案值本来就是民航局的数，与部委记录里的 `source` 只差一个标题；只比
    字符串会把部委的记录当成公报的记录接一遍，写出「该省自己的公报报的是
    民航局的数」这种鬼话。
    """
    source = (rec.get("source") or "") if isinstance(rec, dict) else ""
    if any(name in source for name in MINISTRY_SOURCES):
        return False
    if any(name in source for name in YEARBOOK_SOURCES):
        return False
    return True


def _with_the_bulletin_figure(
    ministry: dict, bulletin: dict, what: str, scope: str = "省"
) -> str:
    """部委那一格的注记后面，接上公报原来报的那个数。

    注记只说**看得见的事实**：公报那一格是哪一年的、两个出处差多少、这一格
    用部委那一份。**不写「两个出处给的是同一个数」这种话**——两个数差得看得
    见时那句话是假的（西安的专利两个官方数差 1.46%，两个数都并排摆着）。
    年份不同也要说出来（陕西那份公报报的是 2024 年的数，与这一格不是一个时
    点），否则读者会把它当成同一年的另一个数。
    """
    value = bulletin.get("value")
    unit = bulletin.get("unit") or ""
    old_note = (bulletin.get("note") or "").strip()
    source = bulletin.get("source") or f"{scope}自己那份公报"
    # 公报原文那一段原来就带着「公报原文：」这个标记，别再套一层。
    if old_note.startswith("公报原文："):
        quote = old_note
    else:
        quote = f"公报原文：{old_note}" if old_note else ""
    b_year = bulletin.get("year")
    m_year = ministry.get("year")
    year_word = ""
    if isinstance(b_year, int) and isinstance(m_year, int) and b_year != m_year:
        year_word = f"{b_year}年的"
    tail = (
        f"【{what}（{ministry.get('source') or ''}）统一了这一格。"
        f"{scope}自己那份{year_word}公报报的是 {value} {unit}".rstrip()
    )
    if quote:
        tail += f"——{quote}"
    tail += f"（出自{source}）。"
    tail += _how_the_two_numbers_compare(ministry, bulletin)
    tail += "这一格用部委那一份。】"
    return ((ministry.get("note") or "").rstrip() + tail)


#: 两个出处的数差到这个比例就算「差得看得见」——超过它就不只是四舍五入的
#: 零头，读者有权看见两个数（见 `core.stats` 里 `patents_local` 那一格）。
#: 与城市侧并排规则用的是同一个阈值。
VISIBLE_DIFFERENCE = 0.01


def _how_the_two_numbers_compare(ministry: dict, bulletin: dict) -> str:
    """两个出处的数差多少——差得看得见就把数写出来。

    **年份不同先说年份不同**：陕西那份公报报的是 2024 年的数，与这一格的
    2025 年不是一个时点，两个数本来就不该相等——说「对不上」是把年份的事
    说成口径的事。
    """
    a = ministry.get("value")
    b = bulletin.get("value")
    unit = ministry.get("unit") or bulletin.get("unit") or ""
    a_year = ministry.get("year")
    b_year = bulletin.get("year")
    if isinstance(a_year, int) and isinstance(b_year, int) and a_year != b_year:
        return (
            f"它自己那份不是同一个时点的数（{b_year} 年 vs {a_year} 年），"
            "两个数不能直接比——"
        )
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not b:
        return "两个出处的数没法比。"
    diff = abs(a - b)
    if diff == 0:
        return "两个出处给的是同一个数，"
    pct = diff / abs(b) * 100
    if pct <= VISIBLE_DIFFERENCE * 100:
        # 差得小：多半是公报取整到「万件」留下的零头——说清楚差多少，但不
        # 造一个「对不上」的结论。
        return f"两个出端口径是同一件事、数值差 {diff:g} {unit}（{pct:.2f}%），"
    return f"两个出处的数对不上——差 {diff:g} {unit}（{pct:.2f}%），"


def metric(rec: dict, key: str) -> dict | None:
    """The statistics record for `key` in `rec`, or None when the row has no entry."""
    if not isinstance(rec, dict):
        return None
    v = rec.get(key)
    return v if isinstance(v, dict) else None


def value(rec: dict, key: str) -> float | None:
    """The number for `key`, or None when it was not obtained."""
    m = metric(rec, key)
    if m is None:
        return None
    v = m.get("value")
    return None if v is None else float(v)


def year(rec: dict, key: str) -> int | None:
    m = metric(rec, key)
    return None if m is None else m.get("year")


def unit(rec: dict, key: str) -> str | None:
    m = metric(rec, key)
    return None if m is None else m.get("unit")


def sum_metric(rows: list[dict], key: str) -> tuple[float | None, str | None, int | None]:
    """Sum one metric over rows.

    Returns (total, unit, year). `total` is None when no row carries the metric,
    and also when the rows disagree about the statistical year — a total that
    mixed two years would be a number nobody could cite.
    """
    total = 0.0
    u = None
    y = None
    seen = False
    for r in rows:
        m = metric(r, key)
        if m is None or m.get("value") is None:
            continue
        if not seen:
            u = m.get("unit")
            y = m.get("year")
            seen = True
        elif m.get("year") != y:
            return None, u, None
        total += float(m["value"])
    return (total if seen else None), u, y


def coverage(rows: list[dict], key: str) -> tuple[int, int]:
    """(how many rows carry the metric, how many rows there are)."""
    have = sum(1 for r in rows if value(r, key) is not None)
    return have, len(rows)


def sum_canonical(rows: list[dict], key: str, require_all: bool = False) -> tuple[float | None, str | None, int | None]:
    """Sum one metric over rows, converting every row into the canonical unit first.

    `sum_metric` adds the published numbers as they are; this one converts them
    first, so a province that published its population in 人 and a province that
    published it in 万人 still add up. The same rule applies: rows that disagree
    about the statistical year are not summed at all.

    `require_all` refuses the total unless every row carries the metric: a figure
    that silently covers part of the country is not a national figure.
    """
    total = 0.0
    unit = CANONICAL_UNITS.get(key)
    y = None
    seen = False
    missing = False
    for r in rows:
        m = metric(r, key)
        if m is None or m.get("value") is None:
            missing = True
            continue
        v, _u = canonical(r, key)
        if v is None:
            missing = True
            continue
        if not seen:
            y = m.get("year")
            seen = True
        elif m.get("year") != y:
            return None, unit, None
        total += v
    if require_all and missing:
        return None, unit, None
    return (total if seen else None), unit, y


# --- units ------------------------------------------------------------------
#
# Chinese statistical bulletins state the same fact in different units: a
# prefecture writes 常住人口 in 万人, a municipality in 人; GDP may be in 元,
# 万元, 亿元 or 万亿元. Every metric therefore has one canonical unit, and
# every other unit is converted into it. Without this, a ranking over 20 cities
# would silently compare 2184 (万人) against 21,843,000 (人).

CANONICAL_UNITS = {
    "population": "万人",
    "gdp": "亿元",
    "gdp_per_capita": "元/人",
    "gdp_per_capita_yearbook": "元/人",
    "gdp_primary": "亿元",
    "gdp_secondary": "亿元",
    "gdp_tertiary": "亿元",
    "gdp_tertiary_culture": "亿元",
    "patents": "件",
    "patents_local": "件",
    "rnd_spend": "亿元",
    "rnd_spend_industrial": "亿元",
    "universities": "所",
    "universities_yearbook": "所",
    "university_students": "万人",
    "university_students_yearbook": "万人",
    "green_cover_rate": "%",
    "green_space_rate": "%",
    "park_green_per_capita": "平方米",
    "grain_output": "万吨",
    "electricity": "亿千瓦时",
    "electricity_local": "亿千瓦时",
    "mineral_output": "万吨",
    "coal_output": "万吨",
    "natural_gas_output": "亿立方米",
    "coke_output": "万吨",
    "hydro_output": "亿千瓦时",
    "tourism_revenue": "亿元",
    "tourism_revenue_domestic": "亿元",
    "port_throughput": "万吨",
    "airport_passengers": "万人次",
    "railway_km": "公里",
    "hsr_km": "公里",
    "road_km": "公里",
    "forest_cover": "%",
    "forest_cover_census": "%",
    "forest_cover_2024": "%",
    "water_resources": "亿立方米",
    "urbanization_rate": "%",
    "per_capita_income": "元/人",
    "hospital_beds": "张",
    "hospital_beds_yearbook": "张",
    "new_jobs": "万人",
    # 只在全国层面出现的两个指标（各省公报的口径不统一），同样定死单位。
    "employed": "万人",
    "unemployment": "%",
}

#: 每个指标的中文名。浏览器那边也有一份（web/js/ext/cn/metrics.js），两边必须一致——
#: 发现模块生成的卡片是中文的，它的名字不能跟顾问面板里叫的不一样。
#: tests/test_cn_lenses.py 里的 JsDictionaryTest 会逐条核对。
METRIC_LABELS = {
    "population": "常住人口",
    "gdp": "地区生产总值",
    "gdp_per_capita": "人均地区生产总值（公报口径）",
    "gdp_per_capita_yearbook": "人均地区生产总值（年鉴表3-9）",
    "gdp_primary": "第一产业增加值",
    "gdp_secondary": "第二产业增加值",
    "gdp_tertiary": "第三产业增加值",
    "gdp_tertiary_culture": "文化产业增加值",
    "patents": "有效发明专利",
    "patents_local": "有效发明专利（本市公报）",
    "rnd_spend": "研发经费支出",
    "rnd_spend_industrial": "规模以上工业企业 R&D 经费",
    "universities": "普通高等学校数（公报口径）",
    "universities_yearbook": "普通高等学校数（年鉴表21-15）",
    "university_students": "在校大学生（公报口径）",
    "university_students_yearbook": "本专科在校生（年鉴表21-14）",
    "green_cover_rate": "建成区绿化覆盖率（城建年鉴表1-1-1）",
    "green_space_rate": "建成区绿地率（城建年鉴表1-1-1）",
    "park_green_per_capita": "人均公园绿地面积（城建年鉴表1-1-1）",
    "grain_output": "粮食产量",
    "electricity": "发电量",
    "electricity_local": "公报口径发电量",
    "mineral_output": "主要矿产品产量",
    "coal_output": "原煤产量（年鉴表9-19）",
    "natural_gas_output": "天然气产量（年鉴表9-19）",
    "coke_output": "焦炭产量（年鉴表9-19）",
    "hydro_output": "水电发电量（年鉴表9-19）",
    # 标签不写「总收入」：这一层有**两个口径**——有的报的是「国内旅游收入」（只是
    # 国内那一半），有的是「旅游总花费」（含入境游客的花费）。标签断言一个口径，
    # 格子里的注记写着另一个，就自相矛盾了。通称是「旅游收入」。
    "tourism_revenue": "旅游收入",
    # 国内口径那一半：只有国内游客的花费，不含入境。与全口径那一格不是一回事，
    # 不混在一层里比。
    "tourism_revenue_domestic": "旅游收入（国内口径）",
    "port_throughput": "港口货物吞吐量",
    "airport_passengers": "机场旅客吞吐量",
    "railway_km": "铁路营业里程",
    "hsr_km": "高速铁路里程",
    "road_km": "公路里程",
    "forest_cover": "森林覆盖率",
    "forest_cover_census": "森林覆盖率（第九次清查）",
    "forest_cover_2024": "森林覆盖率（2024 年普查）",
    "water_resources": "水资源总量",
    "urbanization_rate": "城镇化率",
    "per_capita_income": "人均可支配收入",
    "hospital_beds": "医疗床位数（公报口径）",
    "hospital_beds_yearbook": "医疗床位数（年鉴表22-6）",
    "new_jobs": "城镇新增就业",
    "employed": "就业人员",
    "unemployment": "城镇调查失业率",
}

# unit → multiplier into the canonical unit
UNIT_SCALE = {
    "population": {"人": 1e-4, "万人": 1.0, "亿人": 1e4},
    "gdp": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "gdp_primary": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "gdp_secondary": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "gdp_tertiary": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "gdp_tertiary_culture": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "tourism_revenue": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "tourism_revenue_domestic": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "rnd_spend": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "rnd_spend_industrial": {"元": 1e-8, "万元": 1e-4, "亿元": 1.0, "万亿元": 1e4},
    "university_students": {"人": 1e-4, "万人": 1.0, "亿人": 1e4},
    "university_students_yearbook": {"人": 1e-4, "万人": 1.0, "亿人": 1e4},
    "green_cover_rate": {"%": 1.0},
    "green_space_rate": {"%": 1.0},
    "park_green_per_capita": {"平方米": 1.0, "公顷": 1e4, "㎡": 1.0},
    # 专利：有的公报写「66.3 万件」，有的写「75338 件」，规范单位是件。
    "patents": {"件": 1.0, "万件": 1e4},
    "patents_local": {"件": 1.0, "万件": 1e4},
    # 原煤产量：年鉴表9-19 给的是「亿吨」，规范单位是万吨。
    "coal_output": {"吨": 1e-4, "万吨": 1.0, "亿吨": 1e4},
    # 天然气：年鉴表9-19 给的是「亿立方米」，规范单位是亿立方米。
    "natural_gas_output": {"立方米": 1e-8, "万立方米": 1e-4, "亿立方米": 1.0},
    # 焦炭：年鉴表9-19 给的是「万吨」，规范单位是万吨。
    "coke_output": {"吨": 1e-4, "万吨": 1.0},
    # 城镇新增就业：有的写「29.9 万人」，有的写「289000 人」。
    "new_jobs": {"人": 1e-4, "万人": 1.0},
    # 就业人员：年鉴表4-3 给的是「万人」，规范单位是万人。
    "employed": {"人": 1e-4, "万人": 1.0},
}


def canonical(rec: dict, key: str) -> tuple[float | None, str | None]:
    """(value in the canonical unit, canonical unit) for `key`, or (None, unit).

    A record whose unit is not convertible is reported as `None` rather than
    passed through with the wrong scale.
    """
    m = metric(rec, key)
    if m is None or m.get("value") is None:
        return None, CANONICAL_UNITS.get(key)
    raw_unit = (m.get("unit") or CANONICAL_UNITS.get(key) or "").strip()
    canon = CANONICAL_UNITS.get(key)
    if raw_unit == canon or not canon:
        return float(m["value"]), raw_unit or canon
    scale = UNIT_SCALE.get(key, {}).get(raw_unit)
    if scale is None:
        return None, raw_unit
    return float(m["value"]) * scale, canon


def canonical_record(rec: dict, key: str) -> dict | None:
    """The record for `key` with its value converted into the canonical unit."""
    m = metric(rec, key)
    if m is None:
        return None
    val, unit = canonical(rec, key)
    if unit != m.get("unit"):
        m = dict(m, unit=unit, converted_from=m.get("unit"))
    return dict(m, value=val)

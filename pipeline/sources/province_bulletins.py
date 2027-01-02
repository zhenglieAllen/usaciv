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
Metrics whose number appears in the bulletin, with an explicit indicator
phrase and an explicit unit — in the running text **and in the tables**
(发电量、粮食产量、主要矿产品产量有一半的省只写在表里):

* 铁路营业里程 / 铁路运营里程 / 铁路营运里程 → `railway_km` (公里)
* 高速铁路里程 / 高铁里程 → `hsr_km` (公里)
* 公路总里程 / 公路通车里程 → `road_km` (公里)
* 森林覆盖率 → `forest_cover` (%)
* 水资源总量 → `water_resources` (亿立方米)
* 有效发明专利、居民人均可支配收入、城镇新增就业、城镇调查失业率、
  文化及相关产业增加值 —— 这 5 类是后加的。
* 常住人口、地区生产总值、人均地区生产总值、三次产业增加值、研究与试验
  发展经费、普通高等学校、在校大学生、粮食产量、发电量、主要矿产品产量、
  旅游总收入、城镇化率、医疗床位数 —— **这 12 类原本只能人工转录**
  （15 个指标连同三次产业拆开算是 15 条规则）。它们是每年都要重付的那笔
  人工费：15 个指标 × 31 个省 ≈ 465 个数。
* 港口货物吞吐量 → `port_throughput` (万吨)、机场旅客吞吐量 →
  `airport_passengers` (万人次) —— **这 2 类是 2025 年那轮刷新时加的**：
  港口的口径是「全省合计」（宁波舟山港、九江港那样的单个港不算），机场的
  口径是「全省各机场合计」（上海写「进出港旅客」，浙江写「全年旅客吞吐量」，
  江苏把「机场」两个字写在分句的前半句）。机场那条只对省适用：城市公报里
  说的是某一个机场（成都的「双流国际机场旅客吞吐量3243.0万人次」只是全市
  8733.6万人次的一半），口径不同。

How the figures are checked
---------------------------
The acceptance standard is **the hand-transcribed numbers**: the rules read
the same bulletin, and what they read must be the number that a person read
and checked into `pipeline/config/provinces.json`. Measured: **275 figures
the same, 0 different, 0 conflicts**. The 20 that cannot be read are listed,
with their reasons, in `tests/test_bulletin_metrics.py` — a figure that only
exists as a picture, a bulletin published as images, or a figure that was
hand-summed in the first place (this module does not add up).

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
* **A part of the province is not the province.** 河北's 「沿海地区生产总值」,
  四川's 「民族自治地方」, 云南's 「民营经济」, 养老机构的床位, 清洁能源的
  发电量, 研究生的在校生 —— none of them is the province's own figure, so
  each rule refuses the words that mark them.
* **A milestone is not a figure.** 「粮食总产量首次突破 270 万吨，达到 270.6
  万吨」states 270.6.
* **The first figure the bulletin gives is this year's.** A 统计公报 opens
  with its 综合 section, where the province's own figures are; the later
  mentions are sub-groups or another caliber. The ones that are dropped are
  kept in the interim file, not thrown away.

How the text is read
--------------------
The bulletins are laid out for people, not for machines: the HTML splits a
number across `<span>` elements ("4" and "568.67" for 4568.67), and one
province's PDF puts every character on a line of its own. The text is
therefore flattened (all whitespace removed) before the figures are read, and
the passage a figure was found in is quoted from that flattened text — which is
the same text the honesty gate (`core/verify.py`) sees, so the quote matches
the page verbatim.

The unit conversions are the ones in `core/stats.py`: 公里, %, 亿立方米,
万人, 亿元, 元/人, 万吨, 亿千瓦时, 张, 所.

The tables are read separately (`core/htmltable.py`): the visible text of a
page has its tables flattened into one long line, so the table's rows and
columns only exist in the markup.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from ..core.source import Source, SourceInfo
from ..core.stats import CANONICAL_UNITS, load_config

#: The canonical unit of every metric this module mines comes from core/stats.py
#: (one source of truth: the unit the pipeline and the browser agree on).


@dataclass(frozen=True)
class Rule:
    """How to read one metric out of a bulletin's text.

    `indicator` is the phrase that names the thing; the number follows it
    within `window` characters of the same clause, followed by the unit. The
    look-behinds in the indicator are what keep the neighbouring figures out —
    see the module docstring.

    `year_guard` rejects a figure whose own clause says it belongs to another
    year ("2023年，文化及相关产业增加值7806亿元" in a 2024 bulletin). Without it
    that figure would be filed under the bulletin's year.

    `forbid` lists the words that must **not** appear just in front of the
    indicator: "每万人口有效发明专利拥有量" is a per-capita figure, not the
    province's stock of patents, and "农村牧区居民人均可支配收入" is one group
    of residents, not all of them. `forbid_after` does the same for the words
    between the indicator and the number ("居民人均可支配收入中位数30000元" is
    a median, not an average). `forbid_re` is the same check for the cases
    where a plain word list is not enough: "普通**本科**在校生" is not the
    本专科 total, but "普通本专科在校生" is — so the word has to be read
    with its surroundings, which a regular expression can do and a word list
    cannot.

    `prefer_first` says which of several figures to keep when a bulletin
    states the same metric more than once. A 统计公报 opens with its 综合
    section, where the province's own figures are; the later mentions are
    sub-groups (民营经济, 民族自治地方, 三大经济圈) or another caliber
    (规模以上工业 vs 全社会). For those metrics the **first** figure is the
    province's, and the others are kept in the interim file instead of being
    thrown away — a reader can check them by hand.

    `table_labels` are the row names the same metric has in the bulletin's
    **tables** ("地区生产总值", "发电量", "粮食"). Many provinces state the
    发电量, the 粮食产量 or the 主要矿产品产量 only in a table.

    `variants` are the several names one metric has (原煤 / 原油 /
    铁矿石原矿); the one that matched is recorded in the candidate, so the
    caller can pick the product this province publishes.
    """

    metric: str
    indicator: str
    window: int = 40
    #: Units the number may carry. "万公里" comes first so it wins over "公里".
    units: tuple[str, ...] = ("公里",)
    #: True if a year in front of the figure disqualifies it.
    year_guard: bool = False
    #: Words that must not appear in front of the indicator.
    forbid: tuple[str, ...] = ()
    #: Words that must not appear between the indicator and the number.
    forbid_after: tuple[str, ...] = ()
    #: A pattern that must not appear in front of the indicator.
    forbid_re: str = ""
    #: A pattern that must appear in front of the indicator.
    require_re: str = ""
    #: The forbid words count even when the clause qualifies the figure.
    #:
    #: Normally a qualifier in the clause ("全省共有…") excuses the forbid
    #: words, because they may belong to a neighbouring clause. But for some
    #: metrics the forbidden words are what the figure *is*: 陕西 2025 年的
    #: 公报里「全省共有社会福利收养性单位1000个，床位138749张」说的是
    #: 福利院的床位，不是医疗床位——「全省」不能把它赦免。
    strict_forbid: bool = False
    #: The forbid words are looked for in the clause the indicator is in,
    #: not in the whole sentence around it.
    #:
    #: Some indicators come in a list, each with its own figure: 陕西 2025
    #: 年的公报写「研究生…在学研究生23.58万人；普通、职业本专科招生38.89
    #: 万人，在校生132.03万人；成人本专科…在校生27.68万人；网络本专科在校
    #: 生3.54万人」。The forbidden words of one member of that list must
    #: not condemn the next one — but they must condemn their own.
    forbid_in_clause: bool = False
    #: A pattern that must not appear in the text just in front of the
    #: indicator — the wider window, not the clause.
    #:
    #: Some sub-figures say what they are in the clause *before* the one the
    #: indicator stands in: 山西 2025 年的公报把本专科在校生拆成两半说
    #: ——「普通本科招生15.5万人，在校生56.0万人，毕业生14.5万人。职业
    #: 本专科招生14.0万人，在校生39.6万人」——「在校生」紧跟在逗号后头，
    #: 它自己那个子句是空的，「职业本专科」在它前一个子句里。两个数各是
    #: 一个分项，加起来才是本专科在校生（规则不做加法），所以那个省的这一
    #: 项读不出来。这一条挡的是「职业本专科」这种写法，「普通、职业本科
    #: 专」（河北、辽宁、吉林、黑龙江、陕西）是合计，留着。
    forbid_near_re: str = ""
    #: A pattern that must not appear in the **previous sentence** — the one
    #: before the figure's own, reached over a 。 or ； but never over a ，.
    #:
    #: 「全年共接待国内游客5.02亿人次，比上年增长11.3%；实现旅游花费4036亿元」
    #: ——「旅游花费」那一句的主语是上一句的「国内游客」，所以那个花费是**国内**
    #: 那一半。But 分号 is a sentence end (`_SENT_END`), so the near context
    #: (`_CONTEXT`) never reaches back to it. 甘肃 2025 年的公报就是这么写的，
    #: 而它的 4036 亿元被当成了含入境的全口径。
    #:
    #: 只跨 `。；`、**不跨 `，`**，是因为逗号分隔的是并列的两个数（福建：「国内
    #: 游客旅游花费8065.16亿元，游客旅游总花费8351.14亿元」）——前一个带「国内」
    #: 不能把后一个否掉。
    forbid_prev_re: str = ""
    #: When the **indicator itself** matches this, the previous sentence is not
    #: consulted at all — the word says what the figure is, in both directions.
    #:
    #: 西藏 2025 年的公报：「全年接待国内外游客7073.37万人次…接待国内游客
    #: 7029.64万人次。**旅游总花费**816.81亿元…其中，国际旅游收入18547万美元；
    #: 国内旅游花费803.68亿元」——816.81 带「总」字，它自己就是含入境的全口径，
    #: 前一句那句「国内游客」说的是分项，不该把它否掉。甘肃的「旅游花费
    #: 4036亿元」不带「总」也不带「国内」，那才是要看前一句的那种。
    #:
    #: 反过来，「国内游客总花费11476.0亿元」（湖南）这类**词里自带「国内」**的，
    #: 它的口径是自己说清的，也不需要前一句来作证。
    prev_exempt_indicator: str = ""
    #: A pattern that **must** appear in the previous sentence for the figure
    #: to be read at all — the mirror image of `forbid_prev_re`.
    #:
    #: 甘肃 2025 年：「全年共接待国内游客5.02亿人次，比上年增长11.3%；实现
    #: 旅游花费4036亿元」——那个「旅游花费」不带「国内」也不带「总」，光看它
    #: 自己是判不出口径的；但**前一句的主语是「国内游客」**，所以它是国内那
    #: 一半。宁夏 2025 年写的是同一个形状。
    require_prev_re: str = ""
    #: How many characters in front of the indicator the forbid words are
    #: looked for in. 8 is enough for a qualifier that sits right next to the
    #: indicator; some metrics need more ("（含不满15周岁）常住人口").
    forbid_window: int = 8
    #: The sentence must contain this string, or the figure is not read.
    require: str = ""
    #: When a sentence holds both a qualified figure ("普通高等学校在校学生
    #: 33.0万人") and an unqualified one ("在校学生197.9万人"), the
    #: unqualified one is the **total**, not the qualified thing: 苏州 2025
    #: 年的公报写「各级各类学校868所……在校学生197.9万人，其中普通高等学校
    #: 在校学生33.0万人」——197.9 万是各级各类学校的总数，不是普通高校的
    #: 在校生。With this on, the qualified figure wins inside its sentence.
    prefer_qualified: bool = False
    #: Keep the first figure when the bulletin states the metric several times.
    prefer_first: bool = False
    #: When several figures are stated, the ones whose wording matches these
    #: patterns come first — "游客旅游总花费" is the whole thing, while
    #: "国内游客旅游花费" is only the domestic half of it. The first pattern
    #: that matches decides; a figure that matches none of them comes last.
    prefer_order: tuple[str, ...] = ()
    #: The row names this metric has in the bulletin's tables.
    table_labels: tuple[str, ...] = ()
    #: The header of the column that holds the value ("绝对数（万吨）",
    #: "在校生数（万人）"). Without it, the first number of the row is taken,
    #: which is the wrong one when the row has several (招生 / 在校 / 毕业).
    table_value: tuple[str, ...] = ()
    #: The several names one metric has; the one that matched is recorded.
    variants: tuple[str, ...] = ()
    #: The scopes this rule may read ("province" / "city").
    #:
    #: 港口与机场的数字，省级是「全省合计」，市级常常是「某一个港」「某一个
    #: 机场」——成都的公报写「双流国际机场旅客吞吐量3243.0万人次」，那只是
    #: 全市 8733.6万人次的一半（双流 + 天府）。所以机场那条只对省适用；
    #: 城市公报里的这两项仍由人工转录，口径写在 config/cities.json 的 note 里。
    scopes: tuple[str, ...] = ("province", "city")
    #: True for a rule that reads a bulletin's **tables** only.
    #:
    #: 陕西 2025 年的公报把城镇人口的比重放在表1里（「指标 | 年末数（万人） |
    #: 比重（%）」：全省人口 3936 100.00 / **其中:城镇 2644 67.17** / 乡村 1292
    #: 32.83），正文里「城镇化率」这个词**一次都没出现**——正文只写「年末全省
    #: 常住人口3936万人……其中城镇人口2644万人」。所以这一条没有正文的指标词，
    #: 它只认表里那一行。
    table_only: bool = False


#: 发电量：省与城读的是同一个词，归档到不同的指标名。
#:
#: 「全社会发电量」与「规模以上工业发电量」是两个口径，哪个先写就是哪个
#: （prefer_first）。「全社会用电量」不是发电量，「新能源和清洁能源发电量」
#: 是这个省的一部分——「垃圾焚烧发电量」也是（济南 2025 年的公报里就只写了
#: 这一项：12.7 亿千瓦时）。
#:
#: **省**的那一格是全国一把尺子的：《中国统计年鉴》表9-19 的全社会发电量。
#: 公报读出来的数是本省自己报的那把尺子（多半是规模以上工业），另存
#: `electricity_local`——两把尺子不能混在一层里比，所以它们是两个指标。
#:
#: **城市**没有分市的年鉴表（年鉴只到省），所以城市那一格就是它自己报的数，
#: 指标名仍是 `electricity`。
_ELECTRICITY = Rule(
    "electricity_local",
    r"发电量",
    units=("亿千瓦时", "亿千瓦小时", "万千瓦时"), window=12, year_guard=True, prefer_first=True,
    forbid=("用电",),
    forbid_re=r"新能源|新型|清洁能源|绿色能源|可再生|非化石|火电|火力|水电|水力|风电|风力|光伏|太阳能|核电|垃圾焚烧|焚烧|余热|余压|生物质|燃气|煤气|煤电",
    table_labels=(r"^发电量",), table_value=(r"产量", r"绝对数", r"绝对值"),
    scopes=("province",),
)


#: 旅游收入：全口径那一格。
#:
#: 各省各城的叫法有六七种——旅游总收入、旅游总花费、游客旅游总花费、旅游业总收
#: 入、旅游花费……**这一层有两个口径**：带「总」「国内外」的是**全口径**（含入境
#: 游客的花费），带「国内」的**只是国内那一半**。
#:
#: 两层档案都把两个口径**分成两格**：`tourism_revenue` 是全口径（地图「旅游」图层
#: 画的就是它），`tourism_revenue_domestic` 是国内口径（另存一格）。
#:
#: 全口径这一格**排除**国内口径的数，判据是**指标词前面那一句里**有没有「国内」：
#: 河北 2024 年那句「全年接待国内游客9.37亿人次……创收（旅游总花费）11148.3亿元」
#: ——那个花费是**国内游客**的花费，所以它不能进全口径那一格；而福建同一份公报
#: 里「国内游客旅游花费8065.16亿元」与「游客旅游总花费8351.14亿元」是**两句**，
#: 全口径那个数的前一句里没有「国内」，照收不误。「国内外游客」（山东、湖南、
#: 广西、苏州、厦门、乌鲁木齐）是**含入境**的全口径，所以排除的写法是
#: 「国内(?!外)」——「国内外」这两个字连着「外」，不算「只是国内」。
#:
#: 城市那一层用同一条规则：呼和浩特「接待国内旅游人数6001.2万人次，实现旅游
#: 收入920.2亿元」——那个收入是那批国内游客的花费（与河北同一写法），所以也
#: 不能进全口径那一格。
#:
#: 「**过夜**游客总花费」「**一日游**游客总花费」是**分项**（郑州 2020 年的公报：
#: 「国内旅游总收入1401.1亿元……其中过夜游客总花费936.2亿元，一日游游客总花费
#: 464.8亿元」——936.2 与 464.8 加起来才是 1401.1），不是这座城的旅游收入，所以
#: 指标词前面带这两个字的**不算**。
_TOURISM_FULL = Rule(
    "tourism_revenue",
    r"(?:旅游总(?:收入|花费)|旅游业总收入|旅游收入|"
    r"(?<!过夜)(?<!一日游)游客[^，。；！？]{0,4}花费|旅游花费|旅总花费)",
    units=("万亿元", "亿元"), window=14, year_guard=True, prefer_first=True,
    forbid_re=r"国内(?!外)",
    # 「全年共接待国内游客5.02亿人次，比上年增长11.3%；实现旅游花费4036亿元」
    # （甘肃 2025 年）——「国内」在**前一句**里（分号隔开），近邻窗口够不着，
    # 所以那个 4036 亿元是**国内**那一半，不是含入境的全口径。宁夏 2025 年
    # 写的是同一个形状，只是隔的是句号。
    forbid_prev_re=r"国内(?!外)(?:游客|旅游人数|旅游人次|游客人数)",
    # 「旅游总花费」「旅游总收入」「游客旅游总花费」自带一个「总」字——那个词自己
    # 就说了它是含入境的全口径，不必再看前一句主语是谁（西藏 2025 年：
    # 「旅游总花费816.81亿元」，前一句是「接待国内游客7029.64万人次」，那是分项）。
    # 「国内」同理：词里自带「国内」的（湖南「国内游客总花费11476.0亿元」、
    # 福建「国内游客旅游花费8065.16亿元」），口径是自己说清的，前一句不参与判断。
    prev_exempt_indicator=r"总|国内",
    prefer_order=(r"(?<!国内)游客.*花费", r"旅游总花费", r"旅总花费", r"旅游总收入", r"旅游业总收入",
                  r"旅游收入", r"旅游花费"),
    table_labels=(r"旅游总收入", r"旅游收入"), table_value=(r"收入", r"绝对数", r"绝对值"),
    scopes=("province", "city"),
)


#: The mining rules, in the words the bulletins use.
#: ⭐⭐⭐⭐⭐ **逐省的「这个指标在这一省不许读」**（2026-12-26 那一轮之十）。
#:
#: 「森林覆盖率（各省现行口径）」那一格收的是**各省自己报的现行值**——但有些省
#: 公报里那个数**就是那一个 2024 普查本身**，不是另一把尺子：
#:
#:   * **山西**（2025 年统计公报）：「全省森林面积 [14] 357.7 万公顷，森林覆盖率
#:     22.8%」，脚注[14] 自己写着「森林面积、森林覆盖率为2024年末数据，**来源于
#:     2024年度全国森林草原湿地荒漠化普查成果**」；
#:   * **福建**（2025 年统计公报）：「森林覆盖率65.85%」——省林业局 2026-02-02
#:     向媒体披露「我省已完成全国森林草原湿地荒漠化普查各项工作，统计结果显示
#:     全省森林覆盖率增长至65.85%」。
#:
#: 这两个数灌进那一格＝**同一个数抄两遍**，还让人以为有两把尺子 ⇒ 挡掉。
#:
#: **为什么在这里挡、而不是在配置里写 `null`**：配置里写 `null` 只是"这里没有
#: 数"，构建时 `merge_bulletins` 还会把公报正文读出来的那个数填回去 ⇒ 挡在
#: **读出来的那一步**才真的挡得住。宁夏不用列在这里——它公报里那句写的是
#: 「2024年，全区森林覆盖率为12.98%」，`year_guard` 已经把它挡了（年份不是
#: 本年）。
#:
#: **判据是「官方现行值是不是另一个统计产品」，不是文字**——所以这张表按省列，
#: 不写正则：同样的句式在别的省是另一回事（山西那句的「森林面积…万公顷，」
#: 在别的省后面跟的是别的东西）。
BULLETIN_EXCLUDE: dict[str, tuple[str, ...]] = {
    "140000": ("forest_cover",),   # 山西：公报那个数脚注自认来自普查成果
    "350000": ("forest_cover",),   # 福建：省林业局披露那就是第四次普查结果
}

RULES: tuple[Rule, ...] = (
    # 高速铁路 is counted as high-speed rail, not as the province's railway length.
    #
    # 「里程」二字不是每处都写：「其中，高速铁路2387公里」（辽宁）、「其中，高速
    # 铁路2501.0公里」（湖南）、「其中高速铁路[6]218.43公里」（青海）——这三处
    # 原来读不出来，2024 年靠人工转录拿到了，**规则的这个洞一直被人工转录
    # 盖着**。「里程」去掉以后要挡住两件事：
    #
    #   * **高速公路不是高铁**——「高速公路2387公里」会被读成该省的高铁里程。
    #     公路那条规则早用 (?<!高速) 防过这一手（同一个坑，项目里交过一次学费）。
    #     这里靠写法本身挡住：「高速」必须带上「铁路」两个字才算。
    #   * **一条线自己的长度不是全省的高铁里程**——「京沪高铁全长1318公里」。
    #     指标词与数之间的字（forbid_after）挡掉「全长」。
    #
    # 「高快速铁路」（广东：「其中200km/h以上标准高快速铁路运营里程2960公里」）
    # **不是**高速铁路——铁路那条规则早用 (?<!高快速) 把它排除在外了。
    Rule("railway_km", r"(?<!高速)(?<!高快速)铁路(?:营业|运营|营运|通车|总)?里程", units=("万公里", "公里")),
    Rule("hsr_km", r"(?:高速铁路|高铁)(?:营业|运营|营运|通车|总)?(?:里程)?",
         units=("万公里", "公里"), forbid_after=("全长", "约")),
    # 高速公路 / 等级公路 / 新增公路 are not the province's road length.
    Rule("road_km", r"(?<!高速)(?<!等级)(?<!新增)(?<!新建)公路(?:总|通车|运营|建成)?里程", units=("万公里", "公里")),
    # 森林覆盖率与水资源总量：有的公报写明这是上一年的数（宁夏 2025 年的
    # 公报里「2024年，全区森林覆盖率为12.98%」），别年的数不记在本年名下。
    # 天津 2025 年的公报写的是「一级管控区内森林覆盖率达到28.5%」——那是市内
    # 管控区里的覆盖率，不是全市的森林覆盖率。这不是一个口径的差异，是一个
    # 范围都不一样的数：挡掉，别让它冒充该省的森林覆盖率。
    Rule("forest_cover", r"森林覆盖率", units=("%",), year_guard=True,
         forbid=("一级管控区内",)),
    Rule("water_resources", r"水资源总量", units=("亿立方米",), year_guard=True),
    # 科技：年末「有效发明专利」。「发明专利授权量」是当年授权，「每万人口高价值
    # 发明专利拥有量」是另一个指标——两者的指标词里都没有「有效」二字，
    # 但「每万人口有效发明专利拥有量」有，所以要在指标词前面挡掉。
    Rule("patents", r"有效发明专利(?:量|拥有量)?|(?<!高价值)发明专利有效量", units=("万件", "件"), year_guard=True,
         window=8, forbid=("每万人口", "万人口", "每万人", "万人")),
    # 民生：全体居民人均可支配收入。「城镇居民」「农村牧区居民」是分项，不是全体。
    Rule("per_capita_income", r"居民人均可支配收入", units=("元",), year_guard=True,
         window=8, forbid=("城镇", "农村", "牧区", "地区"), forbid_after=("中位数",)),
    # 人口：城镇调查失业率。
    Rule("unemployment", r"城镇调查失业率(?:均值|平均)?", units=("%", "％"), year_guard=True, window=8),
    # 人口：城镇新增就业——当年新增的人数，与「就业人员」不是一个口径。
    Rule("new_jobs", r"城镇新增就业(?:人员)?", units=("万人", "人"), year_guard=True, window=8),
    # 文化：文化及相关产业增加值。
    #
    # 两种写法：「文化及相关产业增加值」（广东）、「文化产业增加值」（宁夏）。
    # **「旅游及相关产业实现增加值」（重庆）不是文化**——那是旅游口径，横着比
    # 是假的，指标词里没有「文化」，规则读不到它，那一格只能空着并写明原因。
    Rule("gdp_tertiary_culture", r"文化(?:及相关产业|产业)?增加值", units=("亿元",),
         year_guard=True, window=8),

    # --- 省情基本面：人口、经济总量、产业结构 ------------------------------
    #
    # 这几条是「全省的数」，而公报里同一个词也会说别的东西：分市、分区、
    # 民营经济、民族自治地方、规模以上工业。它们的共同点是**不是全省**，
    # 所以每一条都带 forbid（词）与 prefer_first（取第一个出现的数）。

    # 人口：年末常住人口。「城镇常住人口」「户籍常住人口」「外来常住人口」
    # 「常住人口出生人口」「0-14岁常住人口」都不是全省的人口。
    Rule("population", r"(?:年末)?(?:全省|全市|全区)?常住(?:总)?人口(?:总数|总量)?(?:为)?",
         units=("亿人", "万人", "人"), window=8, year_guard=True, prefer_first=True,
         forbid=("城镇", "乡村", "农村", "户籍", "外来", "出生", "死亡", "周岁", "岁", "迁移", "流动", "密度"),
         forbid_after=("出生", "死亡", "周岁", "岁", "构成", "结构", "就业"),
         forbid_window=12, table_labels=(r"^(?:全省|全市|全区)?常住(?:总)?人口$", r"^年末常住人口", r"^常住人口$"),
         table_value=(r"年末数", r"绝对数", r"绝对值")),
    # 有些省把常住人口写成「全省总人口」（江西：「年末全省总人口为2317.31万人，
    # 其中城镇常住人口1523.89万人」）——同一句里出现了「常住人口」，才认它。
    Rule("population", r"(?:全省|全市|全区)总人口(?:为)?",
         units=("亿人", "万人", "人"), window=8, year_guard=True, prefer_first=True,
         require="常住人口", forbid=("户籍",)),

    # 经济总量：地区生产总值。「人均地区生产总值」是另一个指标；
    # 「沿海地区生产总值」「三大经济圈实现地区生产总值」「川渝两省市地区
    # 生产总值」是别的范围，靠 forbid 与 prefer_first 挡掉。
    # 「全省地区生产总值突破10万亿元大关」里的 10 万亿是**里程碑**，不是
    # 经济总量——山东 2025 年的公报开头就是这么写的，真正的数在同一篇里
    # 的综合部分（「全年实现地区生产总值103197.5亿元」）。指标词与数字
    # 之间出现「突破」这类词，就是里程碑，挡掉。
    Rule("gdp", r"(?:地区|全省|全区|全市|我省|本省)生产总值",
         units=("万亿元", "亿元", "万元"), window=14, year_guard=True, prefer_first=True,
         forbid=("人均", "万元地区生产总值"),
         forbid_after=("能耗", "比重", "增长", "率",
                        "突破", "超过", "迈过", "站上", "跨过", "大关", "关口", "里程碑"),
         table_labels=(r"^地区生产总值$",), table_value=(r"绝对值", r"绝对数", r"本年")),
    # 也有不写「地区」两个字的：宁夏 2025 年的公报写「初步核算，全年全区实现
    # 生产总值5696.49亿元」。「实现」两个字把它与「人均生产总值」分开，
    # 「全区/全省/…」把它与某个片区的生产总值分开。
    Rule("gdp", r"实现生产总值",
         units=("万亿元", "亿元", "万元"), window=14, year_guard=True, prefer_first=True,
         forbid=("人均",),
         forbid_after=("能耗", "比重", "增长", "率",
                        "突破", "超过", "迈过", "站上", "跨过", "大关", "关口", "里程碑"),
         require_re=r"(?:全区|全省|全市|我省|本省|本市|本区)"),

    # 合肥 2025 年的公报写「初步核算，全年生产总值（GDP）[2] 14210亿元」——
    # 既没有「地区」两个字，也没有「实现」，只有「全年」三个字。
    Rule("gdp", r"全年生产总值",
         units=("万亿元", "亿元", "万元"), window=14, year_guard=True, prefer_first=True,
         forbid=("人均",),
         forbid_after=("能耗", "比重", "增长", "率",
                       "突破", "超过", "迈过", "站上", "跨过", "大关", "关口", "里程碑"),
         require_re=r"(?:全区|全省|全市|我省|本省|本市|本区|初步核算)"),

    # 人均地区生产总值：有的省写「23.9万元」，有的写「239000元」。
    #
    # 合肥的公报写的是「按常住人口计算，人均GDP136063元（折合19105美元）」——
    # **「人均GDP」也是官方的写法**，规则读不到，这一格就只能人工抄（2024
    # 年那一格就是人工抄的）。两种写法一起收进来。
    Rule("gdp_per_capita", r"人均(?:地区)?生产总值(?:为)?|人均GDP",
         units=("万元", "元"), window=14, year_guard=True, prefer_first=True,
         forbid=("全体",), table_labels=(r"^人均(?:地区)?生产总值$",)),

    # 三次产业增加值：全省的三个数在同一句里（"其中，第一产业增加值…；
    # 第二产业增加值…；第三产业增加值…"）。「三次产业结构」不是增加值。
    #
    # 括注也得容得下：有的稿子写「第三产业（服务业）增加值3827.59亿元」
    # （太原 2025 年的经济运行情况），少了那三个字就整句读不出来——
    # 三次产业加起来的数因此对不上地区生产总值。括注可以夹在产业名与
    # 「增加值」之间，也可以跟在「增加值」后面。
    Rule("gdp_primary", r"第一产业(?:\[\d{1,3}\])?(?:\s*[（(][^）)]{0,10}[）)])?增加值(?:\s*[（(][^）)]{0,10}[）)])?",
         units=("亿元", "万元"), window=8, year_guard=True,
         prefer_first=True, forbid_after=("比重",), table_labels=(r"第一产业增加值",),
         table_value=(r"绝对值", r"绝对数")),
    Rule("gdp_secondary", r"第二产业(?:\[\d{1,3}\])?(?:\s*[（(][^）)]{0,10}[）)])?增加值(?:\s*[（(][^）)]{0,10}[）)])?",
         units=("亿元", "万元"), window=8, year_guard=True,
         prefer_first=True, forbid_after=("比重",), table_labels=(r"第二产业增加值",),
         table_value=(r"绝对值", r"绝对数")),
    Rule("gdp_tertiary", r"第三产业(?:\[\d{1,3}\])?(?:\s*[（(][^）)]{0,10}[）)])?增加值(?:\s*[（(][^）)]{0,10}[）)])?",
         units=("亿元", "万元"), window=8, year_guard=True,
         prefer_first=True, forbid_after=("比重",), table_labels=(r"第三产业增加值",),
         table_value=(r"绝对值", r"绝对数")),

    # 研发经费：研究与试验发展（R&D）经费支出。只有个别省在公报里写它。
    Rule("rnd_spend", r"研究与试验发展(?:\s*[（(]R&D[）)])?\s*经费(?:支出|投入)?",
         units=("亿元", "万元"), window=20, year_guard=True, prefer_first=True,
         table_labels=(r"研究与试验发展",), table_value=(r"绝对数", r"绝对值", r"R&D")),

    # 高等学校：普通高等学校/普通高校/普通高等教育学校/普通高等院校的所数。
    # 「招生」「在校生」是别的数，「研究生院校」也不是普通高等学校。
    Rule("universities", r"(?:普通(?:、职业)?|普通、职业)(?:高等教育学校|高等学校|高等院校|高校)(?:（[^）]{0,20}）)?|在[甬蓉]高校",
         units=("所",), window=12, year_guard=True, prefer_first=True,
         forbid_after=("招生", "在校", "毕业", "学生", "教师"),
         table_labels=(r"普通高等学校", r"^普通高校", r"驻济高等学校", r"在[甬蓉]高校"), table_value=(r"学校数", r"所数", r"绝对数")),

    # 在校大学生：本专科在校生（研究生单列，不计入）。「普通本科在校生」
    # 「职业本专科在校生」「特殊教育在校生」「普通小学在校生」各是一个
    # 分项，不是合计，所以按所在的那一句挡掉。
    Rule("university_students", r"在校(?:生|学生|大学生)(?:数)?",
         units=("万人", "人"), window=16, year_guard=True, prefer_first=True,
         # 「职业」要分三种：「职业本专科」是分项（挡掉），「普通、职业本专科」
         # 是合计（留），「普通高等学校（含高等职业学校）」里的那个「职业」
         # 也不是分项——北京 2025 年的公报写「普通高等学校（含高等职业学
         # 校）本专科招生19.7万人，在校生66.6万人」，66.6 万就是普通高校
         # 的合计数。山西的公报把合计拆成两半分着说：「普通本科……在校生
         # 56.0万人。职业本专科……在校生39.6万人」——56.0 与 39.6 各是一
         # 个分项，两个加起来才是本专科在校生，规则不做加法，所以那个省
         # 这一项读不出来（见 KNOWN_GAPS）。
         forbid_re=r"(?<!普通、)(?<!高等)本科(?!专科)|(?<!普通、)(?<!高等)职业(?!本专科)|研究生|硕士|博士|特殊教育|小学|初中|高中|中等职业|成人|网络|民办",
         # 「民办普通高校」的在校生不是本专科在校生：上海 2020、2021 两年的
         # 公报写「全市共有民办普通高校19所，在校学生12.59万人」——「民办」在
         # 前半句（「，」之前），而 forbid_re 查的是指标所在的那半句，所以它从
         # 前半句漏了过来，把民办高校的人数当成了全市的高校人数（同一份公报
         # 里普通高校的在校生是 50 多万，差出 300%）。查前一句就能挡住。
         forbid_near_re=r"(?<!普通、)职业本专科|民办",
         require_re=r"(?:本专科|普通高校|普通(?:、)?(?:职业)?高等(?:学校|院校)|普通大学|普通(?:、职业)?高等教育|在[甬蓉]高校)",
         strict_forbid=True, forbid_in_clause=True, prefer_qualified=True,
         table_labels=(r"在校(?:生|学生)", r"普通高等教育", r"普通.*本?专科", r"驻济高等学校", r"在[甬蓉]高校"),
         table_value=(r"在校生", r"在校学生")),

    # 粮食产量：有的省写万吨，有的写「762.02亿斤」（1亿斤 = 5万吨）。
    # 「粮食总产量首次突破270万吨，达到270.6万吨」里，270 是里程碑不是
    # 产量——「达到」后面的那个才是。
    Rule("grain_output", r"(?:粮食(?:总)?产量首次突破[^。；！？]{0,16}?达到|粮食(?:总)?产量)",
         units=("万吨", "亿斤", "斤", "吨"), window=12, year_guard=True, prefer_first=True,
         forbid_after=("突破", "超过"),
         table_labels=(r"^粮食$", r"^粮食总产量$"), table_value=(r"产量", r"绝对数", r"绝对值")),

    # 发电量：省与城都存进 electricity_local。
    #
    # 全国一把尺子的那一格（全社会发电量）由年鉴给出，那是**省**一层的数。
    # 城市那一层全国没有「分市全社会发电量」这张表：国家统计局的分市库有
    # 发电量，但国家统计局的分市年度库没有发电量这一项（老接口 easyquery.htm
    # 已下线，新平台可免登录取数，39 个指标里没有发电量）；《中国城市统计年鉴》
    # 城市篇只有「全社会用电量」；省统计年鉴里城市级的电力数据是各市电力
    # 消费量（用电量），发电量只到全省或单个电厂。所以城市只有本市公报自己
    # 报的那个数，口径多半是规模以上工业——它与年鉴那一把尺子不是一回事，
    # 另存一格，绝不混进同一层里比。
    replace(_ELECTRICITY, scopes=("province", "city")),

    # 旅游收入：各省的叫法有六七种——旅游总收入、旅游总花费、游客旅游总
    # 花费、旅游业总收入、旅游花费……**这一层有两个口径**：带「总」「国内外」
    # 的是**全口径**（含入境游客的花费），带「国内」的**只是国内那一半**。
    #
    # 两口径分成两格：`tourism_revenue` 是全口径（地图「旅游」图层画的就是
    # 它），`tourism_revenue_domestic` 是国内口径（另存一格，只在档案里）。
    #
    # 全口径这一格**排除**国内口径的数，判据是**同一句里**有没有「国内」：
    # 河北 2024 年那句「全年接待国内游客9.37亿人次……创收（旅游总花费）
    # 11148.3亿元」——那个花费是**国内游客**的花费，所以它不能进全口径那一格；
    # 而福建同一份公报里「国内游客旅游花费8065.16亿元」与「游客旅游总花费
    # 8351.14亿元」是**两句**，全口径那个数的前一句里没有「国内」，照收不误。
    # 「国内外游客」（山东、湖南、广西）是**含入境**的全口径，所以排除的写法
    # 是「国内(?!外)」——「国内外」这两个字连着「外」，不算「只是国内」。
    _TOURISM_FULL,

    # 国内口径那一半：说法的词里就带着「国内」——「国内旅游收入」（天津、上海、
    # 深圳、济南、兰州、南宁）、「国内游客旅游花费」（福建）、「国内游客总花费」
    # （内蒙古 2025）、「国内旅游花费」（新疆，它是全口径 3700.89 里单列出来的
    # 那一半）、「国内旅游总收入」（银川）。这一格**只认词里带「国内」的说法**：
    # 河北那种「先说国内游客人次、下一句才说旅游总花费」的写法认不出来（那句话
    # 里两个词分属两个口径），那个数由档案里人工核对过的那一格带着。
    #
    # 省与城用同一条：城市那一层也是**两个格**（`tourism_revenue` 全口径、
    # `tourism_revenue_domestic` 国内口径），只是城市没有自己的图层，所以两格
    # 都摆在城市的文旅那两行里。
    Rule("tourism_revenue_domestic",
         r"(?:国内旅游(?:综合)?(?:总)?(?:收入|花费)|国内游客[^，。；！？]{0,6}(?:花费|收入)"
         r"|(?<!总)旅游(?:综合)?收入|(?<!总)旅游花费)",
         units=("万亿元", "亿元"), window=14, year_guard=True, prefer_first=True,
         # 第三支（「不带『总』的旅游花费/旅游收入」）只在**前一句的主语是国内游客**
         # 时才算数——那种写法里这个数自己没说是哪一口径（甘肃 2025：「全年共接待
         # 国内游客5.02亿人次；实现旅游花费4036亿元」），是前一句告诉你的。
         # 前两支（词里自带「国内」）口径是自己说清的，前一句不参与判断。
         require_prev_re=r"国内(?!外)(?:游客|旅游人数|旅游人次|游客人数)",
         prev_exempt_indicator=r"总|国内",
         scopes=("province", "city")),

    # 城镇化率：三种写法——「常住人口城镇化率为X%」「城镇化率为X%」
    # 「城镇人口X万人，占常住人口的比重为X%」。年龄组的人口占比也是
    # 「占常住人口的比重」，不是城镇化率。
    Rule("urbanization_rate", r"(?:常住人口)?城镇化率(?:为)?",
         units=("%", "％"), window=12, year_guard=True, prefer_first=True,
         table_labels=(r"城镇化率",), table_value=(r"比重", r"年末数", r"绝对数")),
    # 「城镇人口占总人口的比重」也是城镇化率。但「男性人口……分别占总人口
    # 的52.1%和47.9%」不是——同一个句子里还有别的分母的主体时，看的是
    # 最近的那一个：句子里出现「男性/女性/性别/乡村/农村」就说明这个比例
    # 不是城镇的。浙江 2025 年的公报里，那句性别比排在「年末常住人口城镇化
    # 率为76.4%」前面，靠这条规则才不至于读成 52.1%。
    Rule("urbanization_rate", r"占(?:年末)?(?:常住人口|总人口)(?:的)?(?:比重)?(?:为)?",
         units=("%", "％"), window=8, year_guard=True, prefer_first=True,
         forbid_re=r"周岁|出生|死亡|男性|女性|性别|乡村|农村", require_re=r"城镇",
         strict_forbid=True),
    # 城镇化率也有只出现在表里的：陕西 2025 年的公报正文写的是「年末全省常住
    # 人口3936万人……其中城镇人口2644万人」，**「城镇化率」这个词一次都没出现**，
    # 比重在表1《2025年全省年末常住人口数及构成》里（指标 | 年末数（万人） |
    # 比重（%）：全省人口 3936 100.00 / 其中:城镇 2644 67.17 / 乡村 1292 32.83）。
    # 这一条**只认表里「其中:城镇」那一行**——「城镇」两个字在别的表里太常见
    # （城乡消费、城镇低保、城镇建设……），所以行名要连「其中:」一起认。
    Rule("urbanization_rate", r"(?!)", units=("%", "％"),
         table_labels=(r"其中[:：]城镇$",), table_value=(r"比重",),
         table_only=True),
    # 《人口主要数据公报》的写法：城乡构成那一节直接说「居住在城镇的人口为
    # 4995526人，占比90.40%」（太原 2025 年）——**「城镇化率」这三个字一次都
    # 没出现**，占的分母是「全市常住人口」，也不是字面写出来的。上一条规则
    # 认的是「占…常住人口…比重」，这里没有那个分母，所以读不出来。
    # 指示词只认「城镇…人口…占比」，「乡村」那一半自然落选。
    Rule("urbanization_rate", r"(?:居住在)?城镇(?:的)?人口(?:为|有)?[^。；！？]{0,16}?占比",
         units=("%", "％"), window=10, year_guard=True, prefer_first=True,
         forbid_re=r"男性|女性|性别|出生|死亡|乡村|农村|农民工|外来",
         require_re=r"城镇", strict_forbid=True),

    # 医疗床位数：医疗卫生机构（实有）床位。「每千人口床位数」是另一个
    # 指标；养老院、社会服务机构的床位也是「床位」，但不是医疗的。
    Rule("hospital_beds", r"(?:医疗卫生机构|医疗卫生|医疗机构|卫生机构|各类卫生机构)?(?:实有)?(?:床位|病床)(?:数)?(?:为)?",
         units=("万张", "张"), window=16, year_guard=True, prefer_first=True,
         forbid=("每千人口", "每万人", "编制"),
         # 口径要与人工转录的那批一致：「医疗卫生机构床位」。陕西写的是
         # 「全省共有床位30.97万张，其中，医院病床…，卫生院床位…」——也是
         # 医疗卫生机构的口径。只有「医院床位」「乡镇卫生院床位」比它窄
         # 一层——那是另一个指标，不能拿来填同一个格子。
         forbid_re=r"养老|社会服务|社会工作|民政|福利|提供住宿|殡葬|托养|敬老|收养|救助|医院|卫生院",
         require_re=r"(?:医疗卫生机构|医疗卫生|医疗机构|卫生机构|卫生事业|医疗|全省|全市|全区|本省|本市)",
         strict_forbid=True,
         table_labels=(r"床位", r"医疗卫生机构床位"), table_value=(r"床位", r"绝对数", r"绝对值")),

    # 主要矿产品产量：每个省的主导矿种不同（山西是煤、黑龙江是原油、
    # 海南是铁矿），所以这条规则把几个矿种都读出来，由调用方按各省的
    # 矿种挑——见 pipeline/config/minerals.json。
    Rule("mineral_output", r"(?:原煤|天然原油|原油|铁矿石原矿|铁矿石|原铝|电解铝)",
         variants=("原煤", "天然原油", "原油", "铁矿石原矿", "铁矿石", "原铝", "电解铝"),
         units=("亿吨", "万吨"), window=12, year_guard=True, forbid_after=("加工",),
         table_labels=(r"^原煤$", r"^原油$", r"^天然原油$", r"^铁矿石原矿$", r"^铁矿石（原矿）$", r"^原铝$"),
         table_value=(r"产量", r"绝对数", r"绝对值")),

    # 港口货物吞吐量：全省（全港）的合计，不是某一个港口的。
    # 指标词里必须有「港口」两个字——「宁波舟山港货物吞吐量14.3亿吨」
    # （浙江）、「九江港完成货物吞吐量2.4亿吨」（江西）是单个港口，不是全省。
    # 「其中，外贸货物吞吐量7.1亿吨」（江苏）是外贸那一半，也不是：指标词
    # 连着「货物吞吐量」，中间没有「港口」，自然落选。
    # 「港口[6]货物吞吐量」里的脚注号在两个词中间（浙江），要容得下。
    Rule("port_throughput", r"(?:完成)?港口(?:\[\d{1,3}\])?(?:完成)?货物吞吐量|港域(?:货物)?吞吐量|(?<!舟山)港货物吞吐量",
         units=("亿吨", "万吨"), window=12, year_guard=True, prefer_first=True),

    # 机场旅客吞吐量：各省的叫法有六种——机场旅客吞吐量、民航旅客吞吐量、
    # 空港旅客吞吐量、民用航空旅客吞吐量、进出港旅客（上海）、「全年旅客
    # 吞吐量」（浙江：「有民航机场8个，全年旅客吞吐量8992万人」）。
    # 「旅客吞吐量」这个词本身不说明是机场的，得看它前面有没有机场、民航、
    # 空港、航空这些词——江苏的写法是「全省机场飞机起降56.3万架次…；旅客
    # 吞吐量6568.3万人次」，机场两个字在前一个分句里，所以要求这个词在指标
    # 前面 40 个字之内出现。
    # 上海的「进出港旅客13514.5万人次」后面还有「境内航线…9373.5万人次」
    # 「境外…4141.1万人次」两个分项：取第一个（prefer_first），两个分项
    # 留在中间文件里供人工核对。
    Rule("airport_passengers", r"旅客吞吐量",
         variants=(r"旅客吞吐量", r"进出港旅客"),
         units=("万人次", "万人", "亿人次"), window=12, year_guard=True, prefer_first=True,
         require_re=r"机场|空港|民航|民用航空|航空|起降航班|航班起降|进出港",
         scopes=("province",),
         # 表里只有写着「吞吐量」的行才收。「各种运输方式完成旅客运输量」表的
         # 「民航」那一行是**民航客运量**，不是机场旅客吞吐量——辽宁 2024 年
         # 公报写「民航客运量1771万人次」，而全省各机场的旅客吞吐量是
         # 4544.68 万人次；宁夏写「航空旅客运输总量438.2万人」，实际是
         # 1031.77 万人次。两种口径混在一张图上，排名就是假的。
         table_labels=(r"^航空旅客吞吐量$", r"^机场旅客吞吐量$"),
         table_value=(r"绝对数", r"绝对值", r"本年")),
)

#: 公报里的单位 → 规范单位（与 core/stats.py 的 UNIT_SCALE 同一套口径）。
SCALES = {
    "railway_km": {"万公里": 1e4, "公里": 1.0},
    "hsr_km": {"万公里": 1e4, "公里": 1.0},
    "road_km": {"万公里": 1e4, "公里": 1.0},
    "forest_cover": {"%": 1.0},
    "water_resources": {"亿立方米": 1.0},
    "patents": {"万件": 1e4, "件": 1.0},
    "per_capita_income": {"元": 1.0},
    "unemployment": {"%": 1.0, "％": 1.0},
    "new_jobs": {"人": 1e-4, "万人": 1.0},
    "gdp_tertiary_culture": {"亿元": 1.0},
    # 人口：有的省写「2180.0万人」，有的写「2.18亿人」。
    "population": {"亿人": 1e4, "万人": 1.0, "人": 1e-4},
    # 经济总量：万亿元 / 亿元 / 万元。
    "gdp": {"万亿元": 1e4, "亿元": 1.0, "万元": 1e-4},
    "gdp_primary": {"亿元": 1.0, "万元": 1e-4},
    "gdp_secondary": {"亿元": 1.0, "万元": 1e-4},
    "gdp_tertiary": {"亿元": 1.0, "万元": 1e-4},
    # 人均地区生产总值：北京写「23.9万元」，规范单位是元/人。
    "gdp_per_capita": {"万元": 1e4, "元": 1.0},
    "rnd_spend": {"亿元": 1.0, "万元": 1e-4},
    "universities": {"所": 1.0},
    "university_students": {"万人": 1.0, "人": 1e-4},
    # 粮食：江苏的公报写「粮食总产量762.02亿斤」——1亿斤 = 5万吨。
    "grain_output": {"万吨": 1.0, "亿斤": 5.0, "斤": 5e-8, "吨": 1e-4},
    "electricity_local": {"亿千瓦时": 1.0, "亿千瓦小时": 1.0, "万千瓦时": 1e-4},
    "electricity": {"亿千瓦时": 1.0, "亿千瓦小时": 1.0, "万千瓦时": 1e-4},
    "tourism_revenue": {"万亿元": 1e4, "亿元": 1.0},
    "tourism_revenue_domestic": {"万亿元": 1e4, "亿元": 1.0},
    "urbanization_rate": {"%": 1.0, "％": 1.0},
    "hospital_beds": {"万张": 1e4, "张": 1.0},
    # 矿产品：新疆写「原煤产量5.53亿吨」。
    "mineral_output": {"亿吨": 1e4, "万吨": 1.0},
    # 港口货物吞吐量：1亿吨 = 10000万吨。
    "port_throughput": {"亿吨": 1e4, "万吨": 1.0},
    # 机场旅客吞吐量：1亿人次 = 10000万人次。
    "airport_passengers": {"万人次": 1.0, "万人": 1.0, "亿人次": 1e4},
}

#: A number, with or without a decimal part.
_NUM = r"\d+(?:\.\d+)?"

#: The sentence ends of a Chinese bulletin.
_SENT_END = "。；！？"

#: 定义句里的话不是数。
#:
#: 青海 2025 年的公报末尾有一整块名词解释：「规模以上工业企业统计口径为…
#: 装备制造业包括…高速铁路**是指**最高营运速度达到200公里/小时及以上的铁路。
#: 高速公路不包含一级公路。…」——那个 200 是**定义里的速度上限**，不是青海的
#: 高铁里程。
#:
#: 判据是指标词与数之间出现「是指」：定义句说的是「这个词是什么意思」，
#: 不是「这个省有多少」。全省 34 座城 + 31 个省的公报里，这样的假候选只有
#: 这一条，但规则要按类别挡，不是按这一条挡。
DEFINITION_WORDS = ("是指",)

#: How much of the passage around a figure is quoted.
_QUOTE = 60

#: How many characters in front of an indicator the context reaches back to.
#: It has to be enough to cross a comma: "研究生招生3.42万人，在校生10.32万人"
#: says what the 在校生 is about only before the comma.
_CONTEXT = 40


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

    Which bulletin a province's figures come from is decided by
    `pipeline/config/bulletins.json` — the province's **current** bulletin,
    the one this year's refresh reads. A city's comes from
    `pipeline/config/city_bulletins.json`, which says the same thing for the
    21 cities. The metric records in `pipeline/config/provinces.json` (and
    `cities.json`) keep their own citation (which year, which document): a
    figure the new bulletin does not mention keeps the old bulletin and the
    old year, and says so.
    """
    provinces = load_config("provinces")
    cities = load_config("cities")
    if isinstance(cities.get("cities"), dict):
        cities = cities["cities"]
    bulletins = load_config("bulletins")
    city_bulletins = load_config("city_bulletins")
    out: list[dict] = []
    by_url: dict[str, str] = {}
    for scope, rows in (("province", provinces), ("city", cities)):
        for code, row in rows.items():
            if not isinstance(row, dict):
                continue
            bulletin = None
            pinned = bulletins.get(code) if scope == "province" else city_bulletins.get(code)
            if isinstance(pinned, dict) and pinned.get("url"):
                bulletin = pinned
            if bulletin is None:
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
            # 一座城可以有几份文件：有些城市的公报整篇是图片（读不出一个字），
            # 同一个数就写在别的官方文件里——太原的《经济运行情况》与《人口
            # 主要数据公报》，海口的《统计公报》（报纸刊载）与政府网的「人口」
            # 栏目。主文件先读，它没有的指标由后面的文件补上（见 process()）。
            for n, extra in enumerate(bulletin.get("more", []) or [], start=1):
                if not isinstance(extra, dict) or not extra.get("url"):
                    continue
                extra_url = extra["url"]
                extra_path = by_url.get(extra_url)
                if extra_path is None:
                    extra_path = f"{scope}_{code}_x{n}{_ext(extra_url)}"
                    by_url[extra_url] = extra_path
                out.append(
                    {
                        "scope": scope,
                        "code": code,
                        "url": extra_url,
                        "source": extra.get("source"),
                        "year": extra.get("year"),
                        "path": extra_path,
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


def _clause_before(sent: str, start: int) -> str:
    """The text of the clause the indicator stands in.

    A clause ends at a comma or a full stop: "年末全省共有医疗卫生机构(含诊所、
    村卫生室)3.9万个，床位23.0万张" — the 床位 is in a clause that still
    says 医疗卫生机构, so the words in front of it are what say *what* the
    figure is about.
    """
    cut = max(
        sent.rfind("，", 0, start),
        sent.rfind("、", 0, start),
        sent.rfind("；", 0, start),
        sent.rfind("。", 0, start),
        sent.rfind("：", 0, start),
    )
    return sent[cut + 1 : start]


def _prev_sentence(flat: str, at: int) -> str:
    """The sentence before the one the indicator stands in.

    「全年共接待国内游客5.02亿人次，比上年增长11.3%；实现旅游花费4036亿元」
    ——「旅游花费」那一句的主语是上一句的「国内游客」，所以那个花费是**国内**
    那一半，不是含入境的全口径。

    分号也是句子结束符（`_SENT_END`），所以近邻窗口（`_CONTEXT`）只看得到本
    句，看不到上一句。这一条把上一句取出来：**只跨 `。；`、不跨 `，`**——逗号
    分隔的是并列的两个数（福建：「国内游客旅游花费8065.16亿元，游客旅游总花费
    8351.14亿元」），前一个带「国内」不能把后一个否掉。
    """
    cut = max(flat.rfind(c, 0, at) for c in _SENT_END)
    if cut < 0:
        return ""
    prev = max(flat.rfind(c, 0, cut) for c in _SENT_END)
    return flat[prev + 1 : cut]


def _keep_qualified(cands: list[dict]) -> list[dict]:
    """Drop the unqualified figures of a sentence that has a qualified one.

    "在校学生197.9万人，其中普通高等学校在校学生33.0万人" — the first
    figure is the total of every school in the city, the second one the
    students of the higher education schools. Only the second one is what
    the metric means, so inside a sentence that has one, the unqualified
    figure goes.
    """
    qualified = {c.get("_sentence") for c in cands if c.get("_qualified")}
    return [
        c
        for c in cands
        if c.get("_qualified") or c.get("_sentence") not in qualified
    ]


def _keep_first(rule: Rule, cands: list[dict], rejects: dict | None) -> list[dict]:
    """Keep the first figure when the bulletin states the metric more than once.

    The figures that are dropped are not thrown away: they go into `rejects`
    with the reason, so that a reader can check them by hand.
    """
    first = cands[0]
    keep = [c for c in cands if round(c["value"], 4) == round(first["value"], 4)]
    others = [c for c in cands if round(c["value"], 4) != round(first["value"], 4)]
    if others and rejects is not None:
        for c in others:
            rejects.setdefault(rule.metric, []).append(
                {
                    "value": c["value"],
                    "unit": c["unit"],
                    "year": c.get("year"),
                    "reason": "同一公报里的另一种口径",
                    "quote": c["quote"],
                }
            )
    return keep


def _year_scope(sent: str, start: int) -> str:
    """The text a figure's own year may be stated in: its clause and the one
    before it.

    "2023年，文化及相关产业增加值7806亿元" — the year is in the clause
    before the figure. But 福建 2025 年的公报 opens with the title and the
    publication date in the same "sentence" ("2025年福建省…统计公报[1]…2026
    年3月19日一、综合初步核算，全年实现地区生产总值…"), and scanning that
    would read the publication date as another year's figure.
    """
    head = sent[:start]
    cuts = [head.rfind(c) for c in "，、；。："]
    cut = max(cuts)
    if cut < 0:
        return head
    earlier = [c for c in cuts if c < cut]
    return head[max(earlier) + 1 :] if earlier else head


def mine(
    text: str,
    year: int | None = None,
    rejects: dict | None = None,
    scope: str = "province",
) -> dict[str, list[dict]]:
    """Every candidate figure the text states, by metric.

    Returns `{metric: [{"value", "unit", "quote", "footnotes", "year"}, …]}` —
    more than one candidate per metric when the bulletin states the metric
    more than once.

    `rejects`, when given, collects the figures that were **not** accepted:
    the ones that belong to another year ("2023年，…增加值7806亿元" in a 2024
    bulletin) and the ones that state another caliber of the same metric
    (the 民营经济's 第一产业增加值). They can be looked at by hand instead of
    vanishing.

    `scope` says whose bulletin this is ("province" / "city"): a rule that
    reads a figure only for the province as a whole is skipped for a city.
    """
    flat = flatten(text)
    notes = footnotes(flat)
    out: dict[str, list[dict]] = {}
    for rule in RULES:
        if scope not in rule.scopes:
            continue
        if rule.table_only:
            continue
        found: list[tuple[int, dict]] = []
        unit_alt = "|".join(re.escape(u) for u in rule.units)
        indicators = rule.variants if rule.variants else (rule.indicator,)
        # The number has to follow the indicator in the same clause: a comma
        # starts a new statement, and a figure after it belongs to something
        # else ("公路总里程11.15万公里，占公路总里程的93.2%，其中高速公路5008公里"
        # is one sentence but three figures, and only the first one is the
        # province's road length).
        gap = f"[^{_SENT_END}，、]{{0,{rule.window}}}?"
        offset = 0
        for sent in sentences(flat):
            # Where the sentence starts in the whole text: the candidates are
            # sorted by that, so "the first figure the bulletin gives" means
            # the first one *in the text*, not the first one of the last
            # sentence that happened to match.
            sent_at = flat.find(sent, offset)
            if sent_at < 0:
                sent_at = offset
            offset = sent_at + len(sent)
            for ind in indicators:
                pat = re.compile(rf"(?P<ind>{ind}){gap}(?P<num>{_NUM})(?P<unit>{unit_alt})")
                for m in pat.finditer(sent):
                    # The indicator must not be a sub-figure of something else
                    # ("每万人口有效发明专利拥有量" is per capita, not the stock).
                    prefix = sent[max(0, m.start() - rule.forbid_window) : m.start()]
                    if rule.forbid and any(w in prefix for w in rule.forbid):
                        continue
                    # Two contexts, because they answer two different
                    # questions. The **sentence** context says what the
                    # figure is about: "研究生招生3.42万人，在校生10.32万人"
                    # — the 在校生 there is the students of the graduate
                    # schools. The **wider** context says which kind of
                    # figure it is: "普通本科在校生" is not the 本专科
                    # total, and the qualifier is often in the sentence
                    # before ("……普通高等学校。在校学生31.81万人").
                    at = sent_at + m.start()
                    near = sent[max(0, m.start() - _CONTEXT) : m.start()]
                    wide = flat[max(0, at - _CONTEXT) : at]
                    # The clause the indicator is in, with the indicator
                    # itself: "普通本专科在校生". A qualifier here says what
                    # the figure is about, even when the clause before it
                    # talked about something else ("……研究生在校生26.93万人，
                    # 普通本专科在校生58.73万人").
                    clause = _clause_before(sent, m.start()) + m.group("ind")
                    qualified = bool(rule.require_re and re.search(rule.require_re, clause))
                    # The words that disqualify a figure: in the sentence
                    # around it, or (for figures that come in a list) only
                    # in the clause the figure is in.
                    forbid_scope = (clause + m.group("ind")) if rule.forbid_in_clause else near
                    if rule.forbid_re and (not qualified or rule.strict_forbid) and re.search(rule.forbid_re, forbid_scope):
                        continue
                    if rule.forbid_near_re and re.search(rule.forbid_near_re, near):
                        continue
                    # The **previous sentence** may say what the figure is
                    # about: 甘肃 2025 年的公报把「国内游客」与它的花费分在
                    # 两句里（分号隔开），近邻窗口看不到它。
                    if (
                        rule.forbid_prev_re
                        and not (
                            rule.prev_exempt_indicator
                            and re.search(rule.prev_exempt_indicator, m.group("ind"))
                        )
                        and re.search(rule.forbid_prev_re, _prev_sentence(flat, at))
                    ):
                        continue
                    if (
                        rule.require_prev_re
                        and not (
                            rule.prev_exempt_indicator
                            and re.search(rule.prev_exempt_indicator, m.group("ind"))
                        )
                        and not re.search(rule.require_prev_re, _prev_sentence(flat, at))
                    ):
                        continue
                    if rule.require_re and not qualified and not re.search(rule.require_re, wide):
                        continue
                    if rule.require and rule.require not in sent:
                        continue
                    # The words between the indicator and the number — not the
                    # indicator itself, which can be long.
                    between = sent[m.end("ind") : m.start("num")]
                    if rule.forbid_after and any(w in between for w in rule.forbid_after):
                        continue
                    # A definition is not a figure ("高速铁路是指最高营运速度达到
                    # 200公里/小时及以上的铁路" — that 200 is a speed limit).
                    if any(w in between for w in DEFINITION_WORDS):
                        continue
                    value = _number(m.group("num"))
                    if value is None:
                        continue
                    unit = m.group("unit")
                    # A figure that says which year it belongs to is only
                    # accepted when that is the bulletin's own year ("2023年，
                    # 文化及相关产业增加值7806亿元" in a 2024 bulletin is last
                    # year's figure). The whole clause before the indicator is
                    # looked at, because the year is often a clause away
                    # ("…规定，2023年全省地区生产总值修订为60627.70亿元").
                    if rule.year_guard and year is not None:
                        # The year is looked for in the clause the figure is
                        # in, not in the whole sentence: 福建 2025 年的公报
                        # 开头是「2025年福建省…统计公报[1]福建省统计局…2026年3
                        # 月19日一、综合初步核算，全年实现地区生产总值…」
                        # ——标题与正文之间没有句号，按整句扫就会把公报
                        # 的发布日期当成「别的年份」。
                        others = [y for y in re.findall(r"(20\d{2})年", _year_scope(sent, m.start())) if int(y) != year]
                        if others:
                            if rejects is not None:
                                rejects.setdefault(rule.metric, []).append(
                                    {
                                        "value": value,
                                        "unit": unit,
                                        "year": int(others[0]),
                                        "reason": "别的年份",
                                        "quote": sent[max(0, m.start() - _QUOTE) : m.end() + _QUOTE],
                                    }
                                )
                            continue
                    scale = SCALES.get(rule.metric, {}).get(unit)
                    if scale is not None and scale != 1.0:
                        value = round(value * scale, 6)
                    # The quote is the passage around the figure — a long
                    # sentence (a whole table) would drown it.
                    quote = sent[max(0, m.start() - _QUOTE) : m.end() + _QUOTE]
                    # A footnote qualifies the figure it stands next to, so only
                    # the markers between the indicator and the number (or just
                    # before the indicator) belong to it.
                    marks = re.findall(r"\[(\d{1,3})\]", sent[max(0, m.start() - 20) : m.start("num")])
                    marks = [m_ for m_ in marks if m_ in notes]
                    foot = "".join(f"[{m_}]{notes[m_]}" for m_ in marks)
                    out_year = year
                    if foot:
                        # 脚注里的年份只有说清「这个数是那一年（那个年末）的」
                        # 时才算这个数的年份：
                        # 「森林覆盖率为2024年末数据」→ 2024；
                        # 「错年使用2024年数据」→ 2024。
                        # 「按国家统计局2018年修订的《三次产业划分规定》口径
                        # 统计」里的 2018 是**口径的来历**，「2026年3月31日」
                        # 是发布日期——两者都不是这个数的年份。
                        years = re.findall(r"(20\d{2})年(?:末|度|全年|的?数据|的?数)", foot)
                        if years:
                            out_year = int(years[0])
                    cand = {
                        "value": value,
                        "unit": CANONICAL_UNITS[rule.metric],
                        "quote": quote,
                        "footnotes": foot,
                        "year": out_year,
                        # Whether the figure's own clause named the thing it is
                        # about, and which sentence it stands in — both are
                        # needed by `prefer_qualified`, and both are dropped
                        # before the candidates leave this function.
                        "_qualified": qualified,
                        "_sentence": sent_at,
                    }
                    if rule.variants:
                        cand["variant"] = m.group("ind")
                    # Which of the rule's preferred wordings this figure uses:
                    # "游客旅游总花费" is the whole thing, "国内游客旅游花费"
                    # is only half of it.
                    prio = len(rule.prefer_order)
                    if rule.prefer_order:
                        around = _clause_before(sent, m.start()) + m.group("ind")
                        for i, pat in enumerate(rule.prefer_order):
                            if re.search(pat, around):
                                prio = i
                                break
                    found.append((prio, sent_at + m.start(), cand))
        if not found:
            continue
        found.sort(key=lambda p: (p[0], p[1]) if rule.prefer_order else p[1])
        cands = [c for _, _, c in found]
        if rule.prefer_qualified:
            cands = _keep_qualified(cands)
        if rule.prefer_first:
            cands = _keep_first(rule, cands, rejects)
        for c in cands:
            c.pop("_qualified", None)
            c.pop("_sentence", None)
        out[rule.metric] = cands
    return out


def _cell_number(text: str) -> float | None:
    """The figure a table cell states, or None when it states none.

    A cell of a Chinese statistical table holds a number, or a dash ("—")
    when the source has no figure.
    """
    cleaned = re.sub(r"[\s,]", "", text or "")
    if not cleaned or not re.fullmatch(r"-?\d+(?:\.\d+)?", cleaned):
        return None
    return float(cleaned)


def mine_tables(
    grids,
    year: int | None = None,
    rejects: dict | None = None,
    scope: str = "province",
) -> dict[str, list[dict]]:
    """Every candidate figure the bulletin's **tables** state, by metric.

    A provincial bulletin often prints a figure only in a table: the 发电量,
    the 粮食产量 and the 主要矿产品产量 of half the provinces live there, and
    the running text does not mention them at all.

    The unit is in the table's header ("绝对值（亿元）") or in a cell of its
    own ("发电量 | 亿千瓦小时 | 7094.56"), so a value is read together with
    its unit — a number without a unit says nothing about what it is.
    """
    from ..core.htmltable import unit_of

    out: dict[str, list[dict]] = {}
    for grid in grids:
        if len(grid) < 2:
            continue
        header = grid[0]
        for row in grid[1:]:
            if not row or not row[0].strip():
                continue
            label = row[0].strip()
            # A table writes "粮 食" with a space in it, and puts the unit
            # into the row name ("原油（万吨）"): the row name is the same
            # word either way.
            tight = re.sub(r"\s+", "", label)
            tight = re.sub(r"[（(][^）)]*[）)]$", "", tight)
            for rule in RULES:
                if not rule.table_labels:
                    continue
                if scope not in rule.scopes:
                    continue
                if not any(re.match(p, tight) for p in rule.table_labels):
                    continue
                unit = None
                value = None
                col = None
                # A table that has a 单位 column puts the unit in a cell of
                # its own: "原煤 | 万吨 | 2161.9 | 4.2".
                for cell in row[1:]:
                    cell = (cell or "").strip()
                    if cell and cell in SCALES.get(rule.metric, {}):
                        unit = cell
                        break
                # The column the value is in: the header says which one.
                vcol = None
                if rule.table_value:
                    for i, h in enumerate(header):
                        if i and any(re.search(p, h or "") for p in rule.table_value):
                            vcol = i
                            break
                if vcol is not None and vcol < len(row):
                    value = _cell_number((row[vcol] or "").strip())
                    col = vcol
                    if unit is None:
                        unit = unit_of(header[vcol]) or unit_of(label)
                if value is None:
                    for i, cell in enumerate(row[1:], 1):
                        cell = (cell or "").strip()
                        if not cell:
                            continue
                        v = _cell_number(cell)
                        if v is not None:
                            value = v
                            col = i
                            break
                if value is None:
                    continue
                if unit is None and col is not None and col < len(header):
                    unit = unit_of(header[col])
                scale = SCALES.get(rule.metric, {}).get(unit or "")
                if scale is None:
                    continue
                if scale != 1.0:
                    value = round(value * scale, 6)
                quote = " | ".join(c.strip() for c in row if c and c.strip())
                cand = {
                    "value": value,
                    "unit": CANONICAL_UNITS[rule.metric],
                    "quote": quote,
                    "footnotes": "",
                    "year": year,
                    "from_table": True,
                }
                if rule.variants:
                    cand["variant"] = tight
                out.setdefault(rule.metric, []).append(cand)
    for metric, cands in out.items():
        rule = next((r for r in RULES if r.metric == metric and r.prefer_first), None)
        if rule is not None:
            out[metric] = _keep_first(rule, cands, rejects)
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


def _read_tables(path, url: str) -> list[list[list[str]]]:
    """The tables of a downloaded bulletin.

    An HTML bulletin keeps its tables in the markup — the visible text of the
    page has them flattened into one long line, so the tables have to be read
    from the tags. A PDF's tables are read by position (`core/pdftable.py`).
    A Word document's tables are not read: their figures are either in the
    running text or in images.
    """
    low = url.lower()
    body = path.read_bytes()
    if "pdf" in low or body[:5] == b"%PDF-":
        from ..core.pdftable import read_grid

        try:
            return [g for g in read_grid(body) if len(g) >= 2]
        except Exception:
            return []
    if low.endswith((".doc", ".docx")) or body[:2] == b"PK" or body[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\x1e":
        return []
    from ..core.htmltable import read_tables
    from ..core.verify import decode_bytes

    return read_tables(decode_bytes(body, ""))


def mine_bulletin(
    text: str,
    grids,
    year: int | None,
    code: str | None = None,
    rejects: dict | None = None,
    scope: str = "province",
) -> dict[str, list[dict]]:
    """Every candidate figure one bulletin states, from its text and its tables.

    This is what the data source does with a bulletin; it is a function of its
    own so that the tests can check the same code the pipeline runs.

    `code` is the province's code: it says which mineral that province
    publishes (山西 mines coal, 海南 mines iron ore), so the coal of another
    province is not its 主要矿产品产量.

    `scope` says whose bulletin this is ("province" / "city").
    """
    products = load_config("minerals")
    found = mine(text, year, rejects, scope) if text.strip() else {}
    for metric_name, candidates in mine_tables(grids, year, rejects, scope).items():
        found.setdefault(metric_name, []).extend(candidates)
    # 逐省排除：这一省公报里的这个指标**不是该省的「现行口径」值**（山西、福建的
    # 森林覆盖率就是那一个 2024 普查本身）⇒ 连读都不读。
    for metric_name in BULLETIN_EXCLUDE.get(code or "", ()):
        if found.pop(metric_name, None) is not None and rejects is not None:
            rejects.setdefault(metric_name, []).append(
                {
                    "code": code,
                    "reason": "这一省公报里的这个数就是那一个 2024 普查本身，不是另一把尺子",
                }
            )
    # 主导矿种每个省不同，所以按各省的矿种挑：这个省报的是煤，那原油的
    # 产量就不算它的「主要矿产品产量」。
    if "mineral_output" in found:
        want = (products.get(code) or {}).get("product")
        picked = [
            c
            for c in found["mineral_output"]
            if want and (want in (c.get("variant") or "") or (c.get("variant") or "") in want)
        ]
        if picked:
            found["mineral_output"] = picked
        else:
            found.pop("mineral_output", None)
    # 正文与表格都可能是同一个指标的两种口径：先出现的那个是本省的。
    for metric_name, candidates in list(found.items()):
        rule = next((r for r in RULES if r.metric == metric_name and r.prefer_first), None)
        if rule is not None:
            found[metric_name] = _keep_first(rule, candidates, rejects)
    _check_the_three_industries(found, rejects)
    return found


#: 三次产业之和与地区生产总值允许的偏差（1%，够放下各处的四舍五入）
_INDUSTRY_TOLERANCE = 0.01


def _check_the_three_industries(found: dict[str, list[dict]], rejects: dict | None) -> None:
    """三次产业之和应当等于地区生产总值；对不上，其中必有一个读错了。

    这道校验是给「脚注号粘在数字前」那类错数准备的：宁夏日报 2025 年的
    公报把脚注写成上标，`生产总值<上标>2</上标>5696.49亿元`，数字被读成
    25696.49 亿元——比真值大 4.5 倍。四个数对不上，就不采信那个对不上的，
    宁可留空。
    """
    names = ("gdp", "gdp_primary", "gdp_secondary", "gdp_tertiary")
    if not all(name in found for name in names):
        return
    picked = {}
    for name in names:
        one = resolve(found[name])
        if one is None:
            return
        picked[name] = one
    total = picked["gdp_primary"]["value"] + picked["gdp_secondary"]["value"] + picked["gdp_tertiary"]["value"]
    gdp = picked["gdp"]["value"]
    if abs(total - gdp) <= abs(gdp) * _INDUSTRY_TOLERANCE:
        return
    if rejects is not None:
        rejects.setdefault("gdp", []).append(
            {
                "value": gdp,
                "unit": picked["gdp"].get("unit"),
                "year": picked["gdp"].get("year"),
                "reason": f"与三次产业之和不符（三次产业合计 {total:.2f} 亿元）",
                "quote": picked["gdp"].get("quote", "")[:120],
            }
        )
    found.pop("gdp", None)


class ProvinceBulletins(Source):
    info = SourceInfo(
        id="province_bulletins",
        title="省市统计公报正文（交通、生态、科技、民生）",
        publisher="各省、各市统计局与调查总队",
        homepage="https://www.stats.gov.cn/",
        license="政府公开发布的统计资料（可自由引用）",
        description=(
            "各省、各市《国民经济和社会发展统计公报》全文。公报正文与表里明写的指标"
            "由本数据源读出（铁路营业里程、高速铁路里程、公路里程、森林覆盖率、"
            "水资源总量、有效发明专利、居民人均可支配收入、城镇新增就业、"
            "城镇调查失业率、文化及相关产业增加值，以及人口、经济总量、产业结构、"
            "科技、教育、粮食、发电量、矿产品、旅游、城镇化率、医疗床位、"
            "港口货物吞吐量、机场旅客吞吐量）：指标词后面必须跟着"
            "带单位的数字，单位决定数值口径（万公里换算成公里、万件换算成件，"
            "百分比与亿立方米照抄）；高速公路里程、等级公路总里程、新增公路通车里程"
            "都不算作公路总里程，高速铁路里程也不算作铁路营业里程；"
            "「每万人口有效发明专利拥有量」不是专利总量，「城镇/农村/中位数/分区」的"
            "人均可支配收入不是全体居民的数字；"
            "港口货物吞吐量是全省合计（宁波舟山港那样的单个港不算），"
            "机场旅客吞吐量是全省各机场合计（上海的「进出港旅客」、"
            "浙江的「全年旅客吞吐量」都是它）；"
            "**别年的数字不记在本年名下**（「2023年，……增加值7806亿元」出现在 2024 年的"
            "公报里会被挡下，候选值留在中间文件里供人工核对）。"
            "每条记录都带着它被读出来的那一句原文，以及该省该市公报的链接；"
            "同一指标在正文中出现互相矛盾的两个数时，本数据源不挑一个，"
            "该指标留空为 null，冲突的候选值记在中间文件里供人工核对。"
        ),
        used_for=[
            "铁路营业里程", "高速铁路里程", "公路里程", "森林覆盖率", "水资源总量",
            "有效发明专利", "居民人均可支配收入", "城镇新增就业", "城镇调查失业率",
            "文化及相关产业增加值", "港口货物吞吐量", "机场旅客吞吐量",
        ],
    )

    def fetch(self, force: bool = False) -> None:
        for entry in plan():
            binary = _ext(entry["url"]) in (".pdf", ".doc", ".docx")
            try:
                self.download(entry["url"], entry["path"], force=force, expect_binary=binary)
            except Exception as exc:
                # 一份公报抓不到，不该让整条流水线停下——合肥统计局的站挂着
                # 人机校验，它那一份就抓不动。记一笔，继续下一份；这一份今年
                # 的数只能留在旧年份，界面上照旧写着「2024 年的」。
                print(
                    f"    ! {entry['scope']} {entry['code']} 的公报抓不到（{exc}）；"
                    "这一份今年不刷新"
                )

    def process(self) -> dict:
        records: dict[str, dict[str, dict]] = {"province": {}, "city": {}}
        conflicts: dict[str, dict] = {}
        rejects: dict[str, list] = {}
        used: list[str] = []
        for entry in plan():
            path = self.raw_dir / entry["path"]
            if not path.exists():
                print(f"    ! 没有 {entry['scope']} {entry['code']} 的公报文件；这一份今年不刷新")
                continue
            if path.name not in used:
                used.append(path.name)
            text, faithful = _read_document(path, entry["url"])
            grids = _read_tables(path, entry["url"])
            if not text.strip() and not grids:
                continue
            found = mine_bulletin(text, grids, entry.get("year"), entry.get("code"), rejects, entry["scope"])
            row = {}
            for metric_name, candidates in found.items():
                picked = resolve(candidates)
                if picked is None:
                    conflicts.setdefault(f"{entry['scope']}:{entry['code']}", {})[metric_name] = candidates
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
                # 一座城有几份文件时（见 plan()），后面的文件只补前面没有的
                # 指标——主文件说了算；每条指标各自记着自己那份文件的出处，
                # 所以界面上「这个数出自哪一份」说得清。
                bucket = records[entry["scope"]].setdefault(entry["code"], {})
                for metric_name, record in row.items():
                    bucket.setdefault(metric_name, record)
        return {
            "records": records,
            "conflicts": conflicts,
            "year_mismatch": rejects,
            "provinces": len(records["province"]),
            "cities": len(records["city"]),
            "bulletins": len(plan()),
            "_files": sorted(used),
        }

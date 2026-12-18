# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: Albers equal-area, origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`) are fine.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs), `owner` (省下标，
  `-2` = 他国国土 / 海域)、`prefecture`、`county`、`elev`、`water`、`cover`、`pct`（与 world.json 同）、
  `provinces`/`states`（31 个省级单位，顺序与 world.json 的 `states` 相同；`states` 里每项带 `code`、
  `fips`（同一个 GB/T 2260 代码）、`abbr`（省简称）、`name`、`short`、`en`、`center`、`centroid`）、
  `counties`（2,844 个县区，带 `code`、`name`、`parent`、`province`、`cells`、`pop`）。
  Builders that need to know whether a cell is land must use `owner[cell] >= 0`.
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()` for the
  leading block of a big sorted file), which cache them and record provenance in `data/raw/<id>/manifest.json`;
  `Source.discard(rel_path)` forgets a cached file that turned out to be bad. All three wrap `core.fetch`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.
## 省市统计公报正文（`pipeline/sources/province_bulletins.py`）

各省、各市的《国民经济和社会发展统计公报》被下载、读成文字，**从正文和表格里读出 28 类指标**。
每个读出来的数是一条统计记录，字段与 `pipeline/config/provinces.json` 里的完全一样：

```jsonc
{"value": 7378.0, "unit": "万人", "year": 2024,
 "source": "河北省统计局…《河北省2024年国民经济和社会发展统计公报》",
 "url": "https://tjj.hebei.gov.cn/…", "verified": true,
 "note": "公报原文：年末全省常住人口7378万人，比上年末增加…"}
```

* `note` 的前缀说明这个数是从哪儿来的：**「公报原文：」**是正文里的一句，
  **「公报表格：」**是表格里的一行（行内各格用 ` | ` 分开）。
* 读数规则在 `RULES` 里（指标词、单位、口径护栏）。同一指标在正文里读到
  互相矛盾的两个数时**不挑一个**：该指标留空，两个候选值记在中间文件的
  `conflicts` 里；被挡下的（别年的数、另一种口径的数）记在 `year_mismatch` 里。
* 单位一律换算成规范单位（`core/stats.py` 的 `CANONICAL_UNITS`）：万公里 → 公里、
  亿斤 → 万吨（1亿斤 = 5万吨）、万元 → 元/人、亿千瓦小时 → 亿千瓦时。
* **主导矿种逐省不同**（山西是煤、海南是铁矿、广东是石油），记在
  `pipeline/config/minerals.json`：`{code: {"product": "原煤", "name": "煤炭"}}`。
  公报里别的矿种的产量不算这个省的「主要矿产品产量」。
* **港口吞吐量与机场吞吐量的口径，各由部委统一**：
  * **港口货物吞吐量取自交通运输部《2025年港口货物、集装箱吞吐量》**——主要港口
    口径，依据《全国港口与航道布局规划》。表分沿海、内河两块，一个省只在一块里
    出现时录那一行；两块里都出现时，全省合计取原文那两行相加（两个操作数都写进
    注记，标 `derived`）。21 个省有这个数，10 个省没有主要港口。各省公报报的
    港口数是另一套口径（有的只报沿海、有的报全省所有港），一律不采信——注记里
    留着公报自己报的那个数，让人看出两把尺子差在哪。
  * **机场旅客吞吐量取自中国民用航空局**（见下），机场算的是全省各机场之和
    （上海的「进出港旅客」、浙江的「全年旅客吞吐量」都是它）。城市按民航局的
    口径：一座城市的几个机场加起来就是这座城市的机场旅客吞吐量（成都的
    「机场旅客吞吐量9020.6万人次」= 天府5668.67 + 双流3351.89），与各省的合计
    同一把尺子。
  * **城市档案里的港口吞吐量来自该市自己的公报**（那是这座城市自己的港，与省
    档案里「全省主要港口」不是一回事）；宁波的「宁波港域」与交通部的
    「宁波舟山港」也不是同一个东西，所以城市这一项不并部委的数。
* **「民航客运量」不是「机场旅客吞吐量」**。各省公报的口径不统一：有的给
  真正的机场吞吐量（河北「机场旅客吞吐量1437.7万人」、贵州「民航旅客吞吐量
  2771.49万人次」），有的只在「各种运输方式完成旅客运输量」表里给一行「民航」
  ——那是客运量（辽宁 2024 年写「民航客运量1771万人次」，而全省各机场的
  吞吐量是 4544.68 万人次）。**31 个省的机场旅客吞吐量统一取自中国民用
  航空局《2025年全国民用运输机场吞吐量排名》按该省各机场加总**（13 个省
  公报里也公布了同一口径的数，与民航局逐个机场加出来的结果**吻合到小数点
  后一位以内**）；归省表在 `pipeline/config/airport_provinces.json`（268 个
  机场逐个写明，六边形的格子太粗，北京大兴落在河北的格子里、铜仁凤凰落在
  湖南的格子里，另有 20 个机场落不下格子会整个消失）。规则不采信客运量，
  挡下的候选记在中间文件里。**34 座城市的机场旅客吞吐量也统一取自这张表**
  （城市公报里这一项的口径本来不统一：宁波、广州、深圳、西安写的是运输方式
  表里的「民航客运量」，那是另一个口径）。21 座里 20 座有机场——苏州没有，
  那一项就空着，不拿别的机场顶上去。
* **各省今年刷哪一份公报**，记在 `pipeline/config/bulletins.json`：
  `{code: {"url": …, "year": 2025, "source": …}}`；**各市的**记在
  `pipeline/config/city_bulletins.json`（同构）。`provinces.json` 与
  `cities.json` 里的每条指标记录**各自记着自己那一年**的出处（有的还是
  2024 年的公报），两者不是一回事：配置文件指「今年读哪一份」，指标记录指
  「这个数是哪一年、哪份文件里的」。
* 验收分三层（`tests/test_bulletin_metrics.py`）：
  1. **规则层**：造句子，什么该读、什么不该读（口径容易串的指标：人口、GDP、
     产业结构、在校生、床位、发电量）。
  2. **人工转录层**：`pipeline/config/provinces.json` 里核对过的数是验收标准，
     规则读同一份公报，读出来的数必须一模一样。**2025 年那批已写回 config**，
     这一层现在逐条对照 **444 个数**（30 个省；港口吞吐量与水资源总量不由
     公报说了算，不在这一层的对照范围里）；读不出来的那 57 条写在那份
     测试的 `KNOWN_GAPS` 里，各有原因（公报没给这个数、只给了增长率或占比、
     给的是另一个口径、或者那个数本来就是人工加总的）。
  3. **快照层**：`tests/fixtures/mined_bulletins.json` 记着 2025 年这批公报
     读出来的 **487 个数**（30 个省），规则一改、缓存一换，这个文件就与代码
     对不上，测试失败——要人看着 diff 改。用 `tests/make_mined_bulletins_fixture.py`
     重新生成。广东 2025 年的公报是扫描件 PDF，没有文字层，一个数也读不出来。
* **写回 config**（`python3 -m pipeline promote`）：一年的刷新走完
  「下载 → 读数 → **人复核一遍** → 写回」。写回的三条规矩：同一年不动
  （与 config 里那个数同年却不一样，是冲突，报出来由人判，`--take-mined=省:指标`
  才能以读出来的为准）；**不由公报说了算的四项不写回**（公路里程与铁路营业
  里程用年鉴的分省口径，港口货物吞吐量用交通运输部的口径，水资源总量用水利部
  的口径——见 `core/stats.py` 的 `CALIBER_GUARD`）；写回去的数带着它被读出来的
  那一句原文。写回后 config 里 30 个省、28 个
  指标字段（各省字段一律一样，没有的记 null）。
* 口径护栏（`RULES` 里每条规则的 `forbid`/`forbid_re`/`forbid_after`/
  `strict_forbid`/`forbid_in_clause`/`forbid_near_re`）挡的是这些：
  「突破10万亿元大关」不是 GDP，是里程碑；「男性人口占52.1%」不是城镇化率；
  「医院、卫生院实有床位」比「医疗卫生机构床位」窄一层；「可再生能源发电量」
  不是全省发电量；「职业本专科在校生」不是本专科在校生合计；
  「一级管控区内森林覆盖率」不是全市的森林覆盖率（范围都不一样）。
* 两道**自洽校验**：三次产业之和与地区生产总值对不上（差超过 1%）时，
  GDP 那个数不采信（宁夏 2025 年的公报把脚注号写成上标，数字读成了
  25696.49 亿元）；公路里程与铁路营业里程**统一用年鉴的分省口径**，不采
  公报里的数（各省公报取整，且与年鉴口径本就不同）。
* **水资源总量来自水利部《中国水资源公报》**（新增数据源
  `pipeline/sources/water_bulletin.py`）：第 18 页的表6「2025年省级行政区
  水资源总量」，31 个省齐全，全国合计 27229.3 亿立方米也在表里，所以分省与
  全国是同一套口径。整本 112 MiB，所以只铺开那一页。列读串了会破
  「总量 = 地表 + 不重复地下水」这条恒等式，所以逐行验一遍——它就是「列没读
  串」的检查。各省公报报的水资源总量不采信：浙江公报报的是**多年平均**
  （2024 年那份写 1209 亿立方米），不是那一年的数。

## world.json

```jsonc
{
  "version": 2,
  "grid": {"radius": 25, "cols": 117, "rows": 90},
  "width": 5002.0, "height": 3301.7, "margin": 200,
  "owner":  [int],   // -1 water, -2 foreign land (Canada, Mexico, the Caribbean), >=0 index into states
  "county": [int],   // index into counties, -1 if none
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // optional: metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (alpine). 0 for water. A hex whose lower 60% of land
                     // samples is flat lowland (spread < 60 m, under 400 m) is eased one class (valley floors)
  "cover":  [int],   // land-cover id (see tables.cover). 0 = unknown/none (no land-cover sample)
  "pct": {           // share of the cell's area per group, 0..100 ints (the nine groups sum to 100)
    "forest": [int], "shrub": [int], "grass": [int], "crop": [int], "developed": [int],
    "wetland": [int], "barren": [int], "ice": [int], "water": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 3, "name": "乔木（森林）", "color": "#436d36", "rule": "..."}, ...],
    "notes":  {"cover": "地表覆盖的来源、年份、许可与聚合口径……", ...}
  },
  "states":   [{"fips": "01", "abbr": "AL", "name": "Alabama"}],
  "counties": [{"geoid": "01001", "name": "Autauga County"}],
  "rivers":   [{"name": "Mississippi", "rank": 1, "pts": [x0, y0, x1, y1, ...]}]   // clipped to the map; no lake centerlines
}
```

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub (scrub & desert) ·
5 grassland · 6 pasture · 7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice.

中国构建（`pipeline/build/world.py`）：地表覆盖来自 **ESA WorldCover 2021 v200**
（CC BY 4.0），读每张 3°×3° 瓦片的 1/32 概览（约 300 m 一个像元），聚合成 0.1° 网格
（约 10 km 一格）再落到方格。

- **`cover`**：方格内部**占比最高**的类别（同一套编号）。**海水只作比例，不作类型**；
  没有采样点的方格记 0（未知），不是「没有覆盖」。
- **`pct`**：九组类别在方格内的**面积占比**（整数，合计正好 100%，最大余数法取整）。
  `water` 是海水的占比，其余八组各对应一个地表类型。
- **1、2、6 三类本数据集不产生**：WorldCover 不区分落叶林与常绿林，
  也不把牧场从草地中分开——图例里写明，不编。
- 美国原项目的数据源是 NLCD，组的个数与口径都不同；两边的**编号**相同、**语义**不同。

## cities.json

37 座城市，按人口降序。每座城市是一份**档案**：指标取自该市自己的《国民经济和社会发展统计公报》，
逐条记着单位、统计年份、发布机构与原文链接。2025 年那批城市公报已经读进来
（地址在 `pipeline/config/city_bulletins.json`）。一座城的数可以**分写在几份文件
里**（有的城市《统计公报》正文整篇是图片，只好读同一份公报的文字版：太原读
统计局自己的《经济运行情况》与《人口主要数据公报》，南昌读市政府网的发布稿，
海口读《海口日报》刊载的全文）——`city_bulletins.json` 的 `more` 里可以再列几份，
**每条指标各自记着自己那份文件的出处**。

```jsonc
{
  "id": "500000",            // GB/T 2260 行政区划代码
  "code": "500000",
  "name": "重庆", "full": "重庆市",
  "level": "municipality",   // municipality | prefecture
  "cell": 14985,             // 城旗所在的中国陆地格子（owner >= 0）
  "capital": false,          // 是否首都
  "population": 3187.26, "population_unit": "万人", "population_year": 2025,
  "gdp": 33757.93, "gdp_unit": "亿元", "gdp_year": 2025,
  "gdp_per_capita": 105874.0,
  "states": ["渝"], "province": "500000",
  "metro": false,
  "footprint": [14985],      // 这座城市在图上的格子
  "counties": ["500100"],    // 所属县区（GB/T 2260）
  "yields": {"population": 3187.26, "gold": 33757.93, "production": 11787.74, "science": 82300.0,
             "culture": 1401.3, "tourism": null, "food": 1112.47, "energy": null, "campus": 75.0,
             "trade": 24516.32, "connectivity": 3130.0, "ecology": 55.06},
  "jobs": {}, "employed": null,
  "gdp_by_industry": {"primary": 2124.14, "secondary": 11787.74, "tertiary": 19846.05},
  "growth": null, "growth_years": null,      // 中国侧还没有逐年人口序列，一律 null
  "median_income": 41580.0, "median_rent": null, "home_value": null, "rent_burden": null,
  "unemployment": null,
  "pop_series": {},
  "peers": ["310000", "110000", "510100", "440100", "440300"],   // 人口最接近的另外几座城市
  "ranks": {"population": {"rank": 1, "value": 3190.47, "of": 21},
            "science": {"rank": 10, "value": 73200.0, "of": 13}},
  "yield_source": {"energy": "electricity_local"},      // 这一格产出用的是哪个指标
  "yield_group": {"energy": ["electricity_local", 2025]},  // 排名按它分组
  "yield_notes": {"energy": "本市发电量 409.89 亿千瓦时（2025 年，规模以上工业口径）。…"},
  "metrics": {"population": {"value": 3190.47, "unit": "万人", "year": 2024, "source": "…",
                             "url": "…", "verified": true, "note": "公报原文：…",
                             "level": "mined"}, "…": {}},
  "gaps": {"tourism_revenue": "只给乡村旅游接待人次，不给旅游总收入"},
  "ledger": {"total": 22, "by_level": {"mined": 16, "carried": 1, "ministry": 3, "yearbook": 2},
             "line": "22 项指标：16 项机器读出、1 项沿用旧值、3 项部委口径、2 项年鉴口径"},
  "lonlat": [107.8839, 30.0673],
  "specialization": {"labels": [{"id": "university_city", "label": "高校之城", "civ": "Campus",
                                 "description": "普通高等学校数排在首批 21 个城市的前 25%",
                                 "evidence": [{"metric": "universities", "value": 73.0,
                                               "peer_threshold": 59.0, "percentile_min": 0.75}]}]}
}
```

* **`metrics`** 是这座城市的档案本体：每个指标一条记录，带单位、统计年份、来源与原文。
  **拿不到的指标不进这个字典**（不是 0）——面板上显示「未获取」。
* **`level`**（每条指标记录）：这个数怎么来的——见下面「来源等级与缺口」一节。
* **`gaps`**：这一项**为什么没有**（没拿到，或本轮没更新）——面板上写在「未获取」
  后面，不再是一个让人猜的空格。理由记在 `pipeline/config/known_gaps.json` 里。
* **`ledger`**：这一批数的小结，**构建时算好**（前端不自己编）；面板底部显示
  `ledger.line` 那一行。
* **`population` 是常住人口，不是户籍人口。** 两个数差得很远（大连 2025 年：
  常住 755.7 万、户籍 607.8 万——抄错口径就是把两个数差了近 150 万的人）。三处
  容易看走眼：
  1. **公报正文只给户籍人口**时，常住人口要到统计局的「人口」栏目或市情简介里
     去找（大连市人民政府网「人口就业」栏目，页面标注内容来源「市统计局」）；
  2. **公报写「全市总人口」**时，要看它指的是哪一把尺子——长春 2025 年的公报写
     「年末全市总人口为910.50万人，跨市净流入6.42万人。其中，城镇常住人口
     629.65万人，占总人口比重（常住人口城镇化率）为69.15%」，629.65 ÷ 69.15%
     = 910.56 万，说明那里的「总人口」就是**常住人口**；
  3. **抽样调查的数与年度公报的数不能直接相减**（南昌 2024 年报的 667.04 万，
     与网上流传的「2025 年 665.23 万」不是一回事——后者是拿全省总数减出来的
     推算值，市统计局自己还没发布 2025 年的数）。
  `tests/test_city_population.py` 守着这一层：每一格都要有官方出处与原文引用，
  **且不能等于该市公报里的户籍人口**。
* **`yields`** 是把指标映射成「文明属性」之后的那一份，供顶栏与产出方块用；
  一个属性对应哪个指标，写在 `pipeline/config/civ_mapping.json` 里。
* **`ranks`**：在 21 座城市里的名次，1 为最大。**分母 `of` 是真正有这一项数据的城市数**
  （没数据的不参与排名），不是 21。
  **发电量是分组排名的**：城市那一层有两把尺子（全国一把尺子的全社会发电量与
  本市公报自己报的那个数），也可能差一年，所以它按「同一把尺子、同一时点」
  分组——分组键写在 `yield_group` 里。只有它一座的那一组没有可比的对手，
  **不给排名**（把 2024 年的数跟 2025 年的数排在一起，比的不是一回事）。
* **旅游收入有两个口径，档案里分成两格，名次分开排。** 这一层的数来自十来种官方
  叫法（旅游总收入、旅游总花费、游客总花费、旅游业总收入、全域旅游综合收入、文旅
  消费总额、带动消费……），**带「总」的是全口径，带「国内」的只是国内那一半**：
  上海 2025 年报的是「国内旅游收入 5666.81 亿元」，国际那一半另记在「国际旅游
  收入 148.35 亿美元」里；深圳报的「国内旅游收入 2356.70 亿元」，国际那一半是
  「旅游外汇收入 110.67 亿美元」——**光国际那一半就比国内那一半还多约四分之一**。
  把这两个口径排在一条线上，**名次是假的**。所以（与省那一层同一套做法）：
  * `metrics.tourism_revenue` 是**全口径**（含入境游客的花费），**31 座城**；
  * `metrics.tourism_revenue_domestic` 是**国内口径**（只算国内游客那一半），
    **17 座城**（其中 6 座只报得出这一半）；
  * 每一格的注记里**必须写明它用的是哪个官方叫法**（读者才知道这一格量的是
    哪一半）；**全口径那一格必然不小于国内那一半**（含入境 vs 不含入境）；
  * **全口径那一格可以是官方没有发布过的合计，由两个官方数相加得到**——重庆
    就是这样：市文旅委《2025年重庆市旅游业统计公报》只分列国内游客花费与入境
    游客花费（24.83 亿美元），**官方从没有发布过合计数**（2024 年版同样两格分开）。
    这种格子的规矩与港口吞吐量那一层同一套（交通运输部的表把一个省分两块印，
    全省合计取原文两行相加）：**两个操作数都写进注记**（含折算用的汇率与出处）、
    **算式写进注记**（「全口径 = 5579 + 177.36 = 5756.36」）、**标 `derived`**，
    闸门 `tests/test_city_tourism_revenue.py` 核着「注记里的两个数加起来就是
    这一格」（容差 1%，因为官方发布的那个数自己四舍五入过）。**与港口那一层不同
    的是**：重庆那两个操作数**分属两份文件**（国内那半在提案答复函里、入境那半
    在统计公报里），入境那半是美元，要按国家统计局公布的**当年平均汇率**折成
    人民币——**汇率也要写进注记**（2025 年是 1 美元兑 7.1429 元人民币）。
    **两个官方数打架时取定稿、照实写另一个**（市统计局给的是 23.98 亿美元，
    比文旅委那份少 3.5%），注记里写着差多少、差在哪两份文件。
    **两个操作数出自同一份文件时更好**——天津就是这样：《天津统计年鉴2025》表18-7
    给国内那一半（2930.98 亿元，与《统计公报》分毫不差）、表18-9 给入境那一半
    （49957 万美元），**同一本年鉴、同一把尺子、同一年**（2024）。
  * `yield_group` 的分组键是 **`[指标键, 年份, 口径]`**——口径不同就不排在一起，
    年份不同再分一组。城市那一层的产出（文明属性里的「旅游」）先用全口径那一格，
    没有再退到国内口径那一格（`yield_source` 记着退到了哪一格），**退回来的那些
    名次只在同一口径的城市里排**。
  `tests/test_city_tourism_revenue.py` 守着这几件事：官方出处与原文引用、每格写明
  口径词、**全口径 ≥ 国内那一半**、**名次不混口径**（组内名次必须是 1..n，只有
  一座城的那一组不给名次）、没有全口径的城市空着的那格有理由。
* **`yield_source`**：这一格产出用的是哪个指标键。发电量有两个可能的来源：
  `electricity`（全国一把尺子的全社会发电量，34 座城市里只有呼和浩特有）与
  `electricity_local`（本市公报自己报的那个数，多半是规模以上工业，12 座）。
  旅游收入也是两个可能的来源：`tourism_revenue`（全口径）与
  `tourism_revenue_domestic`（国内口径，只报得出这一半的 6 座城用这一格）。
* **`yield_group`**：排名分组键 `[指标键, 年份]`；**旅游收入是 `[指标键, 年份, 口径]`**
  （那一层有两个口径，见上）。
* **`yield_notes`**：写好的说明——格子上写明这个数用的是哪一把尺子、为什么不能
  与另一把直接比。**构建时算好**，前端不自己编。
* **`growth` / `pop_series`**：中国侧还没有逐年的城市人口序列，一律 `null`——不推算、不外推。
* **`peers`**：人口最接近的另外几座城市的 id。
* **`specialization`**：由 `pipeline/config/specialization.json` 的规则算出来的城市特色；
  每一条都带着它成立时用的那个数（`evidence`），界面上逐条可查。

## history.json

**历年时间轴**：同一个指标，这几年各是多少。

时间轴上的每一个点都是某一份《国民经济和社会发展统计公报》里的某一句话：
往年的数从往年那一份公报里读出来（`pipeline/sources/history_bulletins.py`，
与今年这一批**同一套规则**），2025 年的数是档案里复核过的那批。

```jsonc
{
  "schema": "chinaciv-history/1", "lang": "zh",
  "years": [2020, 2021, 2022, 2023, 2024, 2025],
  "provinces": {
    "110000": {
      "gdp": [
        {"year": 2024, "value": 49843.1, "unit": "亿元", "source": "北京市统计局…《北京市2024年…统计公报》",
         "url": "https://…", "note": "公报原文：…", "label": "地区生产总值"},
        {"year": 2025, "value": 52073.4, "unit": "亿元", "source": "…", "url": "https://…", "note": "…", "label": "地区生产总值"}
      ]
    }
  },
  "cities": { "110000": { … } }
}
```

三条规矩：

* **至少两年都有的指标才上时间轴**——一个点不叫时间轴。
* **口径一致才有可比性**。往年与今年用同一套规则，同一个指标的护栏
  （「民航客运量不是机场旅客吞吐量」「垃圾焚烧发电量不是全省发电量」……）
  对两年同样生效；读不出来的年份就缺着，**不拿别的年份的数顶上去**。
* **出处跟着点走**：每个点带自己的年份、单位、来源与链接，读者能一路点回
  那份公报里的那一句。

往年公报的地址记在 `pipeline/config/history_urls.json`（今年刷的那一份不在
那里：各省在 `bulletins.json`、各城市在 `city_bulletins.json`）。现在有
2020–2025 六年：31 个省、21 座城市，每一份地址都实抓验证过（抓不到的
就不写进去——时间轴上宁可缺一段，也不放一条打不开的地址）；读数的规则与
今年这一批是同一套。

## states.json 与 provinces.json

**两个文件内容完全相同**（`pipeline check` 会核对这一点）——`states.json` 是上游 USACiv
留下的名字，`provinces.json` 是这个项目的叫法。两份都按 `world.json` 的省份顺序排。

31 个省级行政区，每省一份档案，字段与 cities.json 相同（`population`、`gdp`、`yields`、
`ranks`、`metrics`……），另加：

```jsonc
{
  "code": "110000",          // GB/T 2260 行政区划代码
  "fips": "110000",          // 上游留下的字段名，装的是同一个代码
  "abbr": "京", "short": "北京", "name": "北京市", "en": "Beijing",
  "label": {"x": 3775.9, "y": 1740.0, "angle": 0.0, "size": 28.1},   // 省名标注的建议锚点
  "specialization": {"labels": [{"id": "tech_province", "label": "科技创新大省", "…": "…"}]}
}
```

* **`metrics`**：与城市一样是档案本体，指标取自该省自己的统计公报。
  **四项例外**（`core/stats.py` 的 `CALIBER_GUARD`）：公路里程与铁路营业里程
  统一用《中国统计年鉴》的分省口径，港口货物吞吐量统一用交通运输部的口径，
  水资源总量统一用水利部的口径——这四项都不采各省公报里的数（各省公报在这
  几项上与它们各自的口径不同）。所以图上与档案里这几项停在权威来源发布的那
  一年，直到下一份出来——面板照实标年份。
* **`label`**：省名标注的建议锚点与字号（`size` 是建议的字体高度，图上 km）；
  没有格子的省份是 `null`。
* **`ranks`**：在 31 个省级单位里的名次，分母是真正有这一项数据的省数。
  **名次按「同一把尺子、同一时点」分组**（分组键写在 `yield_group` 里，和城市那一层
  一个做法）：组里只有一座时不给名次——没有可比的对手，名次是空的。
* **`tourism_revenue` 有两个口径，分成两格**：`tourism_revenue` 是**全口径**（含入境
  游客的花费，地图「旅游」图层画的就是它，14 个省、全是 2025 年）；
  `tourism_revenue_domestic` 是**只算国内游客的花费**（11 个省，另存一格）。
  原来 17 个省混在一格里——4 个省报的是国内口径（上海报「国内旅游收入 5666.81 亿元」、
  国际那半另记在「国际旅游收入 148.35 亿美元」里；河北、内蒙古、天津同类），4 个省
  停在 2024 年——混着排的名次与混着铺的色带都是假的。现在名次只按全口径那一格排，
  **只报了国内口径的那三个省不参与排名**；两格在档案里各显示一行（省面板的
  「旅游收入（全口径）」与「旅游收入（国内口径）」）。
  `tests/test_province_tourism_revenue.py` 守着四件事：地图画的那一格是同一把尺子、
  同一时点；名次不混两格；全口径不小于国内那一半；每一格都说得清自己是哪一口径。

## 来源等级与缺口（level / gaps / ledger）

一条统计记录本来就带着 `year`（哪一年的）、`source`（出自哪份文件）、`url`（原文链接）
与 `note`（原文那一句）。`level` 补上的是**最后一块拼图**：这个数是谁读出来的、
用的是哪把尺子。判定写在 `pipeline/core/provenance.py`，规矩只有两条，都得是铁证：

| 档 | 判据 | 含义 |
|---|---|---|
| `mined` | 出处是本轮那份文件，且程序读过它 | 机器从公报正文或表格里读出来的，附了原文 |
| `manual` | `note` 里写着「人工」，或**那份文件程序读不出来** | 人一行行核对出来的（广东 2025 年那版是矢量 PDF，没有文字层） |
| `carried` | 出处是更早的那一份 | 上一轮读出来的数，本轮没更新（年份在后面写着） |
| `ministry` | `source` 点名的是部委的表 | 交通运输部、水利部、中国民用航空局、国家知识产权局——全国一把尺子 |
| `yearbook` | `source` 点名的是《中国统计年鉴》 | 分省表；表是图片，人工逐行核对，与各省公报的口径或年份不同 |

**判的是出处文件的年份，不是记录自己的年份**：2025 年的公报里写着「森林覆盖率为 2024 年末
数据」（脚注写明），那个数是本轮机器读出来的，只是它本身是上一年的数——不能因为
`year` 写着 2024 就说它是「沿用旧值」。

**`gaps` 为什么要有**：原来「读不出来的那 80 条」只住在 `tests/test_bulletin_metrics.py`
的 `KNOWN_GAPS` 里——只有测试知道，页面上看不见，读者看到一个空格只能猜。现在它们在
`pipeline/config/known_gaps.json` 里（分三节）：

| 节 | 是什么 | 谁用 |
|---|---|---|
| `provinces` / `cities` | 这一项**没拿到本轮的新数**（值是 null，或值是更早年份的） | 界面：写「未获取：原因」 |
| `exceptions` | 值是有的，但**不是从这份公报里读的**（机场旅客吞吐量改由民航局提供；新疆的床位比医疗卫生机构床位窄一层） | 规则验收：读出来的与档案里的不是一回事 |
| `manual_documents` | **程序读不出来的文件**（广东 2025 年那版是矢量 PDF） | 账本：那一批数标「人工核对」，不是「机器读出」 |
| `by_metric` | **全国都缺**的理由：官方的表要么没有这一项，要么是另一个口径（表23-29 给的是文化企业数而不是增加值；各省公报自己报的森林覆盖率各省口径不同，全国统一的那一份另存一格） | 界面：所有缺这一项的省/市共用这一句理由 |
| `not_applicable` | **这一项对这里本来就没有**：内陆省份没有主要港口、西藏至今没有高速铁路 | 界面：写「不适用（原因）」，与「未获取」分开标 |

还有一节 `absent_cities`：本来应该有、但暂时进不来的城市（太原、南昌、海口的公报只发
图片版，兰州的统计局站挂人机校验），写清楚为什么。**名册与地址必须同时落地**——
`pipeline check` 有一条闸门守着：名册里的城市必须有今年的公报地址，否则 FAIL。

**空格有两种来由**（`not_applicable` 与其余各节）：一种是「这一项有，我们没拿到数」
（`provinces` / `cities` / `by_metric`），另一种是「这一项对这里本来就没有」
（`not_applicable`：内陆省份没有主要港口、西藏至今没有高速铁路）。页面上分开标——
前者写「未获取（原因）」，后者写「不适用（原因）」，各带一枚标记。产物里各省各一座
城市多一个 `na` 字段（`{指标: 原因}`），由 `pipeline/core/gaps.py` 的
`not_applicable_for()` 填。

**两种空格不同时出现在一格**：一个格子要么是「未获取」（带一句为什么没拿到），
要么是「不适用」（带一句为什么本来就没有），不会两句都挂——读者看到「不适用」
却又看到「没拿到」的理由，会以为它也是没查出来的结果。所以 `missing_gaps()` 收
`not_applicable_for()` 的结果，把那些指标从「为什么没拿到」里去掉（`pipeline/core/gaps.py`）。

**每一个空格都要有理由**（2026-12-13 起由闸门守着，`tests/test_gap_reasons.py`）：
省与城市档案里任何一个没有值的指标，都必须有一句理由——查的是哪张表、哪一年的
公报、公报给的是不是另一个口径，还是全国就没有这张表。写着「公报里没有这一项」
的，那道闸门还会拿挖掘器自己的规则把 2025 年公报原文再搜一遍，确认真的读不出来：
理由不许是编的。

**这一轮用部委与年鉴的表补了空缺**（`pipeline/sources/cnipa_patents.py` 与
`pipeline/config/provinces.json` 里逐条转录的年鉴数）：

| 指标 | 来源 | 补上了 | 口径 |
|---|---|---|---|
| 有效发明专利 | 国家知识产权局《2025知识产权统计年报》表3-2 | 12 个省、9 座城市 | 与公报同一件事（北京公报 74.8 万件 = 表里 748036 件） |
| 发电量 | 《中国统计年鉴2025》表9-19 | **整层 31 个省** | **全社会发电量**（2024 年），全国一把尺子、同一时点；全国 100868.81 与 31 个省相加的 100868.83 相差 0.02 |
| 本省公报口径发电量 | 各省自己的统计公报 | 19 个省 | 各省公报自己报的那个数（16 个省是**规模以上工业**口径、3 个是全社会），另存一格，不与上面那格混着比 |
| 本市公报口径发电量 | 各市自己的统计公报 | **12 座城市** | 城市那一层全国几乎没有「分市全社会发电量」这张表（data.stats.gov.cn 对非浏览器请求 403；《中国城市统计年鉴》城市篇只有用电量；省年鉴分市的是用电量或单个电厂），所以城市大多只有本市公报自己报的那个数，**多半是规模以上工业口径**——与省那一层不是一把尺子。另存一格（`electricity_local`），排名按「同一把尺子、同一时点」分组 |
| 分市全社会发电量 | 《内蒙古统计年鉴2025》表19-35 | **1 座城市**（呼和浩特） | 唯一的例外：那张表按盟市列出发电量，表注明说发电量那一列统计范围为「全部工业企业」——12 个盟市相加 8344.01 = 年鉴表9-19 内蒙古全社会 8344.00，与省那一层**同一把尺子、同一时点**。其余 33 座城市的全国那一把尺子格子是空的，各自写着为什么空 |
| 医疗床位数（年鉴表22-6） | 《中国统计年鉴2025》表22-6 | **整层 31 个省** | **全国一把尺子、同一时点**（2024 年），全国一行 1029.84 万张 = 10298400 张。与各省公报自己报的那个数（27 个省有，口径各省不同）**不是同一把尺子**，另存一格（`hospital_beds_yearbook`），不混进同一层里比；地图「医疗床位」图层与省档案的「医疗床位数（年鉴表22-6）」这一格画的都是这一批数。加法验抄：31 省相加 1029.82 万张，与全国那一行只差 0.02 万张 |
| 森林覆盖率（第九次清查） | 《中国统计年鉴2025》表8-21 | **整层 31 个省** | **全国一把尺子、同一时点**（第九次全国森林资源清查 2014—2018），全国一行 22.96%。与各省公报自己报的现行值（只有 8 个省有，口径与时点各省不同）**不是同一把尺子**，另存一格（`forest_cover_census`），不混进同一层里比；地图「森林覆盖（第九次清查）」图层与省档案的「生态」这一格画的都是这一批数 |
| 人均地区生产总值（年鉴表3-9） | 《中国统计年鉴2025》表3-9 | **整层 31 个省** | **全国一把尺子、同一时点**（2024 年），表是**分地区表、没有全国那一行**——全国那一格取国家统计局 2024 年公报的 95749 元。吉林、黑龙江、上海、山东这 4 个省的公报根本不公布这一项，只有这张表是全的。与各省公报自己报的那个数（27 个省有，2025 年）**不是同一时点**，另存一格（`gdp_per_capita_yearbook`），不混进同一层里比；地图「人均 GDP」图层与省档案的「人均地区生产总值（年鉴表3-9）」这一格画的都是这一批数。验抄换了个法子：人均不能相加，能加的是同一张表的地区生产总值列（31 省相加比全国少 0.65%），另加两道自查（三次产业相加 = 地区生产总值；人均 × 年平均人口 ≈ 地区生产总值） |
| 本专科在校生（年鉴表21-14） | 《中国统计年鉴2025》表21-14 | **整层 31 个省** | **全国一把尺子、同一时点**（2024 年，普通本科 + 职业本科 + 专科，研究生单列不计入），全国一行 3891.2568 万人。浙江、山东、湖南这 3 个省的教育公报不给这个数，只有这张表是全的。与各省公报自己报的那个数（28 个省有，多为 2025 年）**既不是同一时点也不是同一口径**（海南含研究生、青海比本专科宽），另存一格（`university_students_yearbook`），不混进同一层里比、也不拿它排先后；地图「在校大学生」图层与省档案的「本专科在校生（年鉴表21-14）」这一格画的都是这一批数。加法验抄：31 省相加 38912568 人，与全国那一行分毫不差 |
| 普通高等学校数（年鉴表21-15） | 《中国统计年鉴2025》表21-15 | **整层 31 个省** | **全国一把尺子、同一时点**（2024 年），全国一行 2870 所（国家统计局把独立学院计入普通高等学校）。这一层原先混着年份（15 个省 2024 年、16 个省 2025 年），现在整层统一成这一张表。与各省公报自己报的那个数（18 个省有）**不是同一时点，也不是同一把尺子**（湖南的口径不含独立学院：2024 年公报报 128 所 = 本科 41 + 高职高专 87，年鉴 140 = 128 + 12），另存一格（`universities`），不混进这一层里比、也不拿它排先后；地图「普通高等学校」图层与省档案的「普通高等学校数（年鉴表21-15）」这一格画的都是这一批数。加法验抄：31 省相加 2870 所，与全国那一行分毫不差 |
| 原煤产量（年鉴表9-19） | 《中国统计年鉴2025》表9-19 | **23 个省**（另外 8 个省表里这一格是空的） | **全国一把尺子、同一时点**（2024 年），全国一行 47.81 亿吨 = 478100 万吨。**表13-13「分地区主要工业产品产量」里没有原煤**——它分列的是原盐、水泥、钢材那一批；662 张表里分地区的能源产品只有表9-19 这一张。各省公报自己报的那个数（18 个省有）**各省报的矿种不同**（河北与海南是铁矿石原矿，山西等 12 个省是原煤，辽宁等 4 个省是原油，贵州是原铝），另存一格（`mineral_output`），不排名；原油、铁矿石原矿、原铝这三个矿种全国没有分省的年鉴表。加法验抄：31 省相加 47.82 亿吨，与全国那一行差 0.01（各省给到 0.01 亿吨的舍入） |

补空不覆盖：`merge_newer` 同年不动，所以各省公报里人工核对过的数一个也没换。

## 尺子的层级与取舍（哪一层该用哪一把）

**一把尺子**：同一层里，所有省的值来自**同一个口径、同一时点**。做不到这一条，
那个排名与那个颜色都是假的——读者看到「江苏第一」，却不知道江苏的数是公报口径
的、上海的数是部委口径的。

三个来源，各有各的位置：

| 来源 | 例子 | 优点 | 代价 |
|---|---|---|---|
| **部委的表** | 交通运输部（港口）、水利部（水资源）、中国民用航空局（机场）、国家知识产权局（专利） | 31 个省同一个口径、同一时点 | 只有它有的那几项 |
| **年鉴的分地区表** | 《中国统计年鉴2025》表3-9 / 8-21 / 9-19 / 16-3 / 21-14 / 21-15 / 22-6 | 同一口径、同一时点，31 个省齐全 | **数据年份是 2024**（2026 版尚未发布） |
| **各省自己的公报** | 各省《国民经济和社会发展统计公报》 | **最新**（2025） | 各省口径与年份可能不齐，缺得也乱七八糟 |

### 该用哪一把

* **年鉴只在那一层已经坏掉时用。** 那一层混着年份、混着口径、或者缺得太多，
  横向比不了——这时候一把上一年但齐的尺子，比一堆各说各话的数强。
  **一把已经可比的 2025 年尺子，不该被一把可比的 2024 年尺子换掉**（换了是拿旧
  换新，读者看到的最新的那个数反而没了）。例：城镇化率、人均可支配收入、人口
  这三层现在是干净的 2025 年数，**不换**；高校数、发电量、床位那几层原先混着年
  份或各省各报各的，**换了**。
* **部委的表能用就用。** 它与公报报的是**同一件事**（专利都是年末仍有效的国内
  发明专利，机场都是旅客吞吐量），只是出处更统一。31 个省同出一个处，图上一个
  颜色底下不再有两套来源。公报原来报的数**不丢**——并排保留，或接在这一格的
  注记里（「该省自己的公报报的是 748000 件——公报原文：年末拥有有效发明专利74.8
  万件」），读者看得见两个出处给的是同一个数。
* **两把尺子并排，只在口径真的不同的时候。** 「文化及相关产业增加值」（广东）与
  「文化产业增加值」（宁夏）不是一件事——那种才并排，而且**标题要写明是哪一把**
  （「人均地区生产总值（公报口径）」/「（年鉴表3-9）」）。口径不同的那一格进
  `NOT_COMPARABLE`（`core/stats.py`），不排名——排出来的名次是假的。
* **一张年鉴表里的几列，往往就是好几把尺子。** 表9-19「分地区主要能源产品
  产量（2024 年）」的**原煤、天然气、焦炭、发电量、水电**五列，同一张表、
  同一时点、同一口径——五列之间**可以横向比**（山西的焦炭与河北的焦炭比得）。
  **子项与母项也要对得上**：表头写「#水电」的那个 # 是「其中」——水电是发电量
  里的水电那一部分，所以**每个省的水电都不超过它那一行的发电量**（四川 4045.43
  ≤ 5307.27）；这一条本身就是一个闸门，抄错一行就会越界。
  但**各省公报自己报的那一格**比不了（河北报铁矿石原矿、山西报原煤、辽宁报
  原油、贵州报原铝——单位都是万吨，量的却是四种东西），所以那一格不排名，
  另存一格并排摆着。
* **表里空着的格子写「不适用」，不写 0**——而且「不适用」要有证据：**加法验抄**
  （各省相加 = 表里全国那一行）正是「空格是『没有』而不是『漏抄』」的证据。
  天然气 28 省相加 2464.51 = 全国行分毫不差，所以浙江、福建、西藏那三个空格
  是真的没有；焦炭 27 省相加 48927.28 vs 全国 48927.25（差 0.03 是各省给到
  0.01 万吨的舍入），北京、海南、西藏、青海那四个空格同理。
* **城市那一层的人均 GDP，尺子有五处，都是官方的。** 37 座城市里，公报正文报
  这一项的只有 26 座（原文里的「人均」常常是人均可支配收入与人均消费支出）；另外
  9 座的数来自别的官方文件——**本市统计局的答复**（厦门 167622 元）、**省统计年鉴
  的分市表**（福州 177562 元，那张表是图片，读图转录）、**省统计局的综述**
  （济南 148560 元）、**「十五五」规划纲要**（青岛 16.8 万元）、**市长的政府工作
  报告**（西宁「超过 7.7 万元」）、**市政府网站刊载的报纸稿**（南昌 12.22 万元）、
  **本市统计年鉴**（上海 21.71 万元、长沙 14.4525 万元、哈尔滨 6.1266 万元——这三
  座 2025 年还没发布，用的是 2024 年的数）。这一层**不排先后**，但每格都要写明
  出处与年份；混着年份的格子，**年份跟着数走**（界面上写着）。跟着来的三条：
  1. **不拿「地区生产总值 ÷ 年末常住人口」换算**——公报的人均按**年平均**人口算，
     拿年末人口除一遍出来的是另一把尺子（网上流传的「2025 年人均 GDP」大多是这
     么除出来的）。
  2. **每一格都要过「人均 × 年平均人口 ≈ 地区生产总值」**（差 1% 以内）——那是官方
     数自洽的证据，也是抄错时的报警器。
  3. **官方给的是概数或下限时，如实写**（青岛 168000 是纲要取整到 0.1 万元；西宁
     77000 是「超过 7.7 万元」的下限），并把性质写进注记。
* **口径相同、两个官方数对不上时，按差多大分开处理。** 差得看得见（超过 1%）
  就**把两个数并排摆出来**，一个都不替读者挑——西安本市市场监管局在公报里报
  124675 件、国家知识产权局报 126494 件，差 1819 件（1.46%），两个数都是精确
  值，那不是四舍五入。差得小的（≤1%，多半是公报取整到「万件」留下的零头）
  **不并排**：两行几乎一样的数只会让读者问哪个对，那两个数写在主格子的注记里
  就够了。**年份不同的更不并排**（陕西那份公报报的是 2024 年的数——不是一个
  时点的两个数，摆在一起比是假的），注记里要写清「不是同一个时点」，也**不**
  说「对不上」（那把年份的事说成了口径的事）。这条由
  `tests/test_cnipa_patents.py::TestTheCitySideAndTheTwoCells` 守着。
* **各省自己报的那一层，口径按「这个词在这个省是什么意思」判，不是按字面。**
  省那层的旅游收入是活例子：**云南有两个官方的 2025 年「旅游总花费」**——省府
  新闻发布会的 1.27 万亿元（含入境那半：接待游客 7.82 亿人次里含入境游客 864.26
  万人次）与云南日报的 12495.78 亿元（只算国内那半：接待游客 7.77 亿人次），
  **字面一模一样**。分清靠的是《云南统计年鉴2025》表12-1 的 2024 年基数乘各自的
  增速：69931.24 × 1.118 = 7.82 亿人次、11391.15 × 1.115 = 12701 ≈ 1.27 万亿元 ✓
  （含入境那一条）；69605.25 × 1.116 = 7.77 亿人次、11289.84 × 1.107 = 12495.87 ≈
  12495.78 ✓（国内那一条）。**江西是同一个坑的另一个形状**：发布会的「接待游客
  6.28 亿人次、总花费 6806 亿元」字面上没有「国内」，但江西自己这一条序列一直
  叫「年度**国内**旅游总收入」「国内游客花费」——所以它落在国内那一格，入境那半
  官方没有发布。**判据两条：这个省自己怎么叫这一条序列；它的基数能不能与官方
  给的增速对得上。** 两条都对不上，就别猜——那一格空着写明理由。
* **「这个词是什么意思」要靠那个省自己的表来判，不是靠词，也不是靠报道的标题。**
  2026-12-17 那一轮补湖北那一格时踩过两下：
  1. **词不认得，就去查它自己那张分列的表。** 湖北报的是「**旅游综合收入**」——
     谁也没见过这个词，光看词判不出它含不含入境。判据是湖北自己的两张表：
     《湖北统计年鉴》表0510「湖北旅游主要指标」把「旅游总收入｜国内旅游收入｜
     外汇收入｜入境游客」分列着；省文旅厅 2019 年那张表把「总收入 = 入境 + 国内」
     明明白白写着（**加法验抄**：入境 26.54 亿美元折 183.10 亿元 + 国内 6743.99 =
     6927.09 ≈ 表里那个总收入 6927.38 ✓）。**一个省自己分列过，就按它分列的口径
     读；没分列过，就查它的年鉴与统计公报有没有分列过的那张表。**
  2. **别照着标题判。** 上一轮把湖北那格记成「『超1.05万亿元』是下界、而且是
     『文旅综合收入』那个更宽的口径」——**两处都不对**：报告正文里那句是「**实现**
     旅游综合收入1.05万亿元」（**定稿，没有「超」**），而且词是「**旅游**综合收入」
     不是「文旅综合收入」（文化加旅游那个宽口径）。**当时是照着标题里的「超」字与
     「文旅」两个字判的，没有回到原文。** 头条标题可以概括、可以省略、可以用一个
     更宽的词概括；**数据以正文为准**。
  这一格的注记因此要写清三件事：**这一格是含入境的那一整个**（读者不能靠猜）、
  **依据是哪张分列的表**（口径的凭据）、**与上一年自洽**（10500 ÷ 9011.61 =
  +16.52%，与报告公布的增速分毫不差 ✓）。
* **官方从未发布过合计数时，人工加总可以入库——但要写出两个操作数。** 重庆与天津
  早就是先例（境内 + 入境折人民币）；2026-12-17 那一轮又多了两例：
  1. **天津**：官方从没有发布过旅游收入合计（它报的一直是「国内游客旅游花费」
     那一半，入境那半另记在「国际旅游外汇收入」里）→ 全口径 = 3200 + 入境 6.7
     亿美元按 7.1429 折 47.86 = **3247.86**，标 `derived`。
  2. **陕西**：省人大常委会的《旅游法》《旅游条例》执法检查报告里**一句话给了两半**
     ——「接待国内游客8.6亿人次、总花费8243.79亿元，接待入境游客92.67万人次、总
     花费100.56亿元」，**入境那半直接就是人民币**，不必折算 → 全口径 = 8243.79 +
     100.56 = **8344.35**，标 `derived`。
  两条规矩跟着来：**注记里「= 甲 + 乙」那两个数必须真的加起来是这一格**
  （`tests/test_province_tourism_revenue.py` 守着，容差 1%）；**标了 `derived`
  就必须把两个操作数写出来**——`derived` 是档案对读者的一句承诺（这一格是人工加
  总的），承诺了就得让读者能自己算一遍。
  **而另一种形状不要混**：湖北那一格是**官方直接发布的合计数**（「旅游综合收入
  1.05 万亿元」），**不标 `derived`**——它不是加出来的，标成加总的等于告诉读者
  一个假故事。
### 几条跟着来的规矩

* **年份照原文记，不是照公报的年份记。** 2025 年的公报里写着「2024年，文化及
  相关产业增加值8378.17亿元」，这一格就记 2024。脚注里的年份同样算数（脚注写
  明「森林覆盖率为2024年末数据」的，那个数是 2024 年的）。**数对了年份标错，
  跟抄错一样坏**——2026-12-14 那一轮就抓到过一个。
* **两格能对上的，才算同一件事。** 省那层的「全口径」与「国内那一半」是同一件事
  的两半——**「全口径 − 国内那一半」应当正好是入境那半**。31 个省 2025 年的
  《统计公报》里只有 9 个省把入境那半的花费单独给了（北京、上海、江苏、湖南、
  重庆、西藏、甘肃、青海、新疆），这 9 个省两两对得上（差 0.02%～0.89%，是各省
  给到不同精度的舍入）——**对不上，就说明某一格抄错了口径，或两格根本不是同一
  件事**。这条由 `tests/test_province_tourism_revenue.py` 守着。
* **百分比与人均不能相加。** 人均是除法，31 个省的人均加起来没有意义；全国那一
  格只能来自全国发表的数（`NOT_SUMMABLE`）。
* **每一层都要写明自己画的是哪一年的数**（`lenses.json` 的 `year` 与
  `year_note`），而且那句话是**构建时算好的**，前端不自己编。
* **年鉴表用哪几张、怎么验抄的**：`pipeline/config/yearbook_tables.json` 是一张
  索引（表号、表名、地址、哪一年、哪一列、口径、全国行、验抄办法、守它的测试
  文件）。**索引里不存 31 行的值**——值写死在各自的测试里，那才是「抄对没有」
  的独立见证。2026 版年鉴出版时，照着这张索引逐张重抄就是重抄清单。
* **读图转录的数要认**（`verified: false`）：有的源整篇是图片（年鉴的表、三座
  省会那几份《统计公报》），机器读不出来，只能人读图转录。这时那一格要写明
  **读的是第几页/第几张图**与**核对办法**（同表自洽：三次产业相加 = GDP、
  高等教育 = 研究生 + 普通高校 + 成人高校；两个独立来源互证：公报里的机场
  旅客吞吐量与民航局那张表分毫不差；倒推：人均 × 人口 ≈ GDP）。**没有这三样
  之一的读图数，不要进档案。**
* **页面上那一枚标记要诚实。** 五档里「机器读出」写的是「由程序从这份公报的正文
  或表格里读出来，附了原文那一句」——**出处不是《统计公报》的那几格，就不是程序
  读出来的**（省文旅厅的报告、新闻办的发布会、党报专栏、省人大常委会的执法检查
  报告……那些数是**人**对着原文核对出来的）。**数是对的、只有那枚标记不对的谎，
  比数错更难发现**：读者点开看数字没问题，就信了那枚标记。所以那一格的注记要
  写明是人工核对的（`core/provenance.py` 靠注记里的「人工」两个字判这一档）。
  2026-12-17 那一轮一次改了 10 格的标记——它们此前都写着「机器读出」，而出处
  没有一份是公报。`tests/test_province_tourism_revenue.py` 现在守着这一层。
* **注记里的引文标记只能有一个。** `verify` 取的是**第一个**「原文：」之后的
  **全部**文字当引文，去页面上逐字找。所以：①引文后面如果还跟着解释，那段解释
  也会被当成引文，逐字匹配必然失败；②「原文：」出现两次，取的是第一次之后的
  那一大段。**要么引文是注记的最后一句，要么把「原文：」只留一处**（开头写
  「人工核对：」——「人工」两个字够判等级了）。2026-12-17 那一轮为此把 10 格的
  注记开头从「人工核对原文：」改成「人工核对：」，让末尾那句引文成为唯一的
  「原文：」。
* **区间数与下界，不能拼出一个「全年数」。** 「上半年 9125.05 亿元」「前三季度 1.27
  万亿元」「1—8 月 2.6 亿美元」是区间，「超 8243 亿元」「预计突破万亿元」「将达」
  是下界——**两个这样的数加起来也不是全年数**。人工加总的那一格，两个操作数都得
  是全年的定稿数（`tests/test_province_tourism_revenue.py` 守着：注记里紧挨着
  操作数的地方不许出现区间词与下界词）。这个坑不是假想的：2026-12-18 那一轮查
  8 个省的入境花费绝对额时，好几个省手里**是有**入境花费的——官方只是**按区间
  发**（内蒙古 2026 年 1—8 月 87.8 亿元、安徽 2025 年上半年 1.8 亿美元），
  拿它推全年是自己做算术，不是官方发布的数。
* **找不到数的时候，把「查过哪里、为什么用不上」写进理由，还要把制度性的根因
  写进去。** 2026-12-18 那一轮专门查省那层 8 个省（河北、山西、内蒙古、辽宁、
  吉林、安徽、江西、四川）的入境花费绝对额，**一个都没有拿到 2025 年的全年
  数**——但这不是「没查」：根子是 2020 年底《全国文化文物和旅游统计调查制度》
  修订后**各省旅游业数据由文化和旅游部统一测算并反馈**，反馈之前各省不得对外
  公布（山西文旅厅的政务留言答复就是这么写的），而且**入境旅游抽样调查 2021—
  2022 年根本没有做**（天津文旅局 2025-07-17 的官方答复）。**「钥匙在文旅厅的
  答复里」**——天津那份答复给出了文旅部反馈下来的分省入境外汇收入（2023 年
  37238.08 万美元、2024 年 49956.58 万美元，还附文旅部当年的参考汇率 7.1691
  与 7.107792）。所以写理由时要把这些写进去，读者才知道这一格为什么空着，
  以及空着的**不是没找**。另有一条渠道也记下了：2026 年全国人大常委会《旅游法》
  执法检查（山西、黑龙江、福建、贵州、陕西、新疆实地检查，内蒙古、浙江、山东、
  江西、重庆、甘肃受委托检查）——**省人大常委会的执法检查报告是这一层绝对额
  的好来源**（陕西、湖北两省的就是从那儿来的），但山西与江西的报告全文都没公开。
* **一个数说的是哪一批人的花费，要看它的主语，不是看它前面那半句话。**
  「全年共接待**国内游客** 5.02亿人次；实现**旅游花费** 4036亿元」——「旅游花费」
  这个词既不带「总」也不带「国内」，**光看它自己是判不出口径的**，是**前一句的
  主语**告诉你的：那是国内游客的花费。甘肃 2025 年与宁夏 2025 年都是这个形状，
  而这两处都曾把这一个国内口径的数当成了含入境的全口径——地图「旅游」图层画的
  就是那一格，名次也按它排。两条判据：
  ① **指标词自带「总」或「国内」的，口径是自己说清的**，不必看前一句（西藏
     「旅游总花费816.81亿元」是含入境的全口径，它前一句那句「接待国内游客
     7029.64万人次」说的是分项）；
  ② **不带这两个字的，看前一句的主语**——但只看**跨分号或句号**的那一句，
     **不跨逗号**（福建「国内游客旅游花费8065.16亿元，游客旅游总花费8351.14
     亿元」是逗号分隔的两个并列数，前一个带「国内」不能把后一个否掉）。
  挖掘规则照此改了（`pipeline/sources/province_bulletins.py` 的 `forbid_prev_re`
  与 `require_prev_re`），`tests/test_bulletin_metrics.py` 守着三种句形；另有一道
  闸门在真公报文上比对「档案里的全口径那一格」与「挖掘器读出的国内那一半」——
  两个数一样，就是口径错了。

## provenance.json

那本账的明细：逐个省、逐座城市、逐个指标，记着它的等级与年份。由
`pipeline/build/provenance.py` 产出（`REQUIRES` 是 `provinces.json` 与 `cities.json`）。

```jsonc
{
  "generated": "2026-12-11",
  "vintage": 2025,
  "levels": [{"id": "mined", "label": "机器读出", "blurb": "…"}, "…": {}],
  "summary": {"total": 1395, "by_level": {"mined": 936, "manual": 19, "carried": 38,
                                           "ministry": 131, "yearbook": 271},
              "by_year": {"2025": 1082, "2024": 280, "2018": 31, "2023": 1, "2022": 1},
              "gaps": 822, "na": 35, "provinces": {"…": {}}, "cities": {"…": {}}},
  "summary_line": "1395 个数里，936 个机器读出、19 个人工核对、…；其中 1082 个是 2025 年的。另有 35 项不适用（这一项对那个地方本来就没有）。",
  "provinces": {"110000": {"population": {"level": "mined", "year": 2025}, "…": {}}},
  "cities": {"110000": {"population": {"level": "mined", "year": 2025}, "…": {}}}
}
```

* **`summary_line`** 是构建时算好的那一句总览，前端原样显示（年鉴页的「数据怎么来的」）。
* **它不改任何数**，只是给已有的数补一份「怎么来的」。
* 等级的五档与 `web/js/ui/provenance.js` 的 `LEVELS` 是同一套词——
  `tests/test_provenance.py` 与 `tests/js/provenance.test.js` 两边都核一遍。

## nation.json

顶栏那排全国数字，以及「全国报告」面板里的内容。

```jsonc
{
  "vintage": "2025", "year": 2025, "gdp_vintage": "2025",   // 这些数的最新统计年份
  "name": "中国", "en": "China",
  "nation": {
    "population": 140489.0, "population_unit": "万人", "population_year": 2025,
    "gdp": 1401879.0, "gdp_unit": "亿元", "gdp_year": 2025,
    "gdp_per_capita": 99665.0, "gdp_per_capita_unit": "元/人", "gdp_per_capita_year": 2025,
    "growth": null, "growth_years": null,
    "unemployment": 5.2, "employed": 72504.0, "jobs": {},
    "yields": {"population": 140489.0, "gold": 1401879.0, "production": 499653.0, "…": null},
    "gdp_by_industry": {"gdp_primary": 93347.0, "gdp_secondary": 499653.0, "gdp_tertiary": 808879.0},
    "gdp_industry_units": {"gdp_primary": "亿元", "gdp_secondary": "亿元", "gdp_tertiary": "亿元"},
    "records": {"population": {"value": 140489.0, "unit": "万人", "year": 2025,
                               "source": "国家统计局《2025年国民经济和社会发展统计公报》…",
                               "url": "…", "verified": true, "note": "公报原文：…"}, "…": {}}
  },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "粮食", "color": "#7fbf3f",
              "unit": "workers|usd", "civ": "Food", "metric": "grain_output",
              "national": true, "description": "…"}],
  "industries": {"agriculture": "农业"},
  "gdp_industries": {"agriculture": "农业"},
  "mapping_version": "…"
}
```

* **`records`** 是每个全国数字的出处：单位、统计年份、发布文件、原文链接、原文那一句。
  **全国数字优先用公布的数**（国家统计局与各部委的公报）；只有在 31 个省全部有同一
  指标、且年份一致时才用「各省相加」——半数省份的和不叫全国数字。
* **`year` / `vintage`**：所有全国记录里最新的那一年。顶栏显示的「统计年份」就是它，
  地图上各省的年份各自标在图例与面板里（各省不必在同一年公布）。
* **`yields`**：文明属性到指标的映射结果；`civ_mapping.json` 是这份映射的来源。

## lenses.json

Produced by `pipeline/build/lenses.py`（`REQUIRES = ["_world", "china_admin", "mot_ports",
"province_bulletins", "caac_airports", "water_bulletin"]`）。

```jsonc
{
  "vintage": "2025",
  "groups": [{"id": "population", "name": "人口经济"}, {"id": "innovation", "name": "产业创新"},
             {"id": "resources", "name": "资源环境"}, {"id": "connectivity", "name": "互联互通"},
             {"id": "culture", "name": "文博民生"}],
  "lenses": [{
    "id": "gdp", "group": "population", "name": "地区生产总值", "icon": "y-gdp", "emoji": "💰",
    "metric": "gdp",           // 这个图层画的是哪个指标；格级图层（人口、地形）为 null
    "unit": "亿元", "format": "int|float|pct|text",   // pct 值是 0..1 的比例
    "scale": "log|linear", "domain": [3000, 150000],   // 有值格子的第 2–98 百分位，构建时算好
    "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
    "higher_is": "more|good|bad",
    "source": "china_statistics", "description": "…",
    "values": [number|null],   // 每个格子一个值；中国陆地之外的格子是 null
    "year": 2025,              // 这一层画的是哪一年的数
    "year_note": "31 个省有这一项，都是 2025 年的数据"   // 各省年份不同，这句话写明差别
  }]
}
```

* **`values`** 的长度是 `grid.cols * grid.rows`（22,800）；`null` 是「没拿到」，不是 0。
  省级的指标铺到该省的所有格子上；**人口图层画的是格级人口**（WorldPop 网格），
  **地形图层画的是格子自己的高程**——这两层没有 `metric`。
* **`year` 与 `year_note`**：各省公布的统计年份不一定相同（有的是 2025，有的还是 2024）。
  图例里要写明这一层画的是哪一年的数，否则读者会把 2024 与 2025 当成同一年比。
  `year_note` 是在构建时从省档案算出来的（`pipeline/build/lenses.py` 的 `year_note()`），
  **前端不自己编这句话**。
* **`domain`** 是有值格子的第 2–98 百分位（向外取整），所以一个离群省压不平整张图；
  `description` 里写着这件事。超出区间的按端点颜色画。
* **中国这边没有分类图层**（`format: "category"`）——上游美版有（宗教传统、最大教派等），
  那些图层在中国没有对应物，见下面「美版专有的图层文件」。

## discoveries.json

Produced by `pipeline/build/discoveries.py` (reads `provinces.json` + `lenses.json`;
`REQUIRES = ["provinces.json", "lenses.json"]` puts it after them in the build order).

The conclusions the map draws from the province numbers — computed at build time, so
they follow the data instead of going stale.

```jsonc
{
  "provinces": 31,
  "kinds": [{"id": "extreme", "label": "极值", "blurb": "某个指标，全国第一的是谁"},
            {"id": "gap",     "label": "省际差距", "blurb": "同一个指标，省与省之间差几倍"},
            {"id": "truth",   "label": "数据缺口", "blurb": "哪些数字其实没拿到，哪些还停在旧年份"},
            {"id": "contrast","label": "结构性反差", "blurb": "同样的两个数，放在一起看就不一样"}],
  "counts": {"extreme": 16, "gap": 15, "truth": 18, "contrast": 3},
  "discoveries": [{
    "id": "extreme:gdp",          // unique; "<kind>:<metric>" or "<kind>:<metric>:<qualifier>"
    "kind": "extreme",            // one of the ids above
    "metric": "gdp",              // the metric this discovery is about (null for the global year card)
    "metric_label": "地区生产总值",
    "unit": "亿元",
    "lens": "gdp",                // the lens to switch the map to (null when the metric has none)
    "lens_name": "地区生产总值",
    "lens_metric": "gdp",         // what that lens actually draws
    "borrowed": false,            // true when lens_metric != metric — the card must then say so
    "title": "地区生产总值全国第一：广东",
    "text": "广东 145,847亿元，比第二名 江苏 多 8,838.8亿元（1.06 倍）。",
    "stats": [{"label": "第一", "name": "广东", "value": "145,847", "unit": "亿元"}],
    "focus": ["440000"],          // the province codes to light up on the map
    "focus_names": ["广东"],       // their names, parallel to focus
    "cover": 31,                  // how many provinces carry the metric (a number)
    "year": 2025                  // the statistical year, when the whole metric shares one
  }]
}
```

**Rules the builder obeys** (each has a test in `tests/test_discoveries.py`):

* **A missing value is never zero.** Only provinces that carry the metric take part in
  a ranking; a province that did not report it is never "the smallest". `cover` says
  how many provinces were counted.
* **A gap below 3× is not a gap**, and a metric carried by fewer than 20 provinces is
  not ranked at all — "全国第一" among three reporting provinces usually means "the
  only one that was measured".
* **Contrast cards compare two numbers, so they must be comparable.** The two
  numbers have to be **from the same year** (a 2024 tertiary share over a 2025 GDP
  is a made-up share; a 2024 GDP rank against a 2025 population rank is a made-up
  contrast), the "national" figure comes from the **published national number**
  (31 provinces summed is a *provincial average* — 57.6% against the national
  accounts' 57.7%, the difference being the 0.65% 超核算校正), and every such card
  carries its **year** and how many provinces took part.
* **A contrast card's title says what it measures.** "经济大省不等于人口大省" was a
  slogan, not a description — the two provinces it highlighted (北京 GDP #12, 广西 #19)
  are not "经济大省" by anyone's reckoning, so the headline contradicted its own
  content. The title now states the measurement: "GDP 名次与人口名次错位的两端：
  北京与广西". It must not overstate it either: the two provinces are the two **ends**
  of the signed gap (北京 +14 places, 广西 −8 — the gap being population rank minus
  GDP rank), **not the two biggest gaps** (上海 +13 is the runner-up in the same
  direction and never appears in the card), so "差得最远" would be false.
* **A near tie is not a crown.** When the largest province holds less than 1.05× the
  second one, "全国第一" is an empty title — 河南's hospital beds beat 山东's by
  4,100 (0.54%), that is a tie, not a lead. Such a card says "几乎并列", gives the
  margin instead of the multiple, and lights up **both** provinces. Hard-crowning a
  meaningless winner states the difference bigger than it is.
  (`NEAR_TIE_RATIO` in `pipeline/build/discoveries.py`.)
* **A huge ratio gets a different sentence.** When the smallest province holds less
  than 1% of the largest one, the headline stops being the multiple ("28895.9 倍" —
  which reads like a broken number, the way the 41756× card did) and says what the
  multiple actually means: the minimum is negligible. The multiple stays in the body
  — it is true — but the title carries the story. (`MIN_NEGLIGIBLE_SHARE` in
  `pipeline/build/discoveries.py`.)
* **A metric missing in one or two provinces is not a story**; a coverage card needs
  at least three missing provinces.
* **The year card is per-metric only when a couple of provinces lag.** "26 provinces
  are still on 2024" said once per metric is the same sentence 23 times, so it is one
  global card (`truth:year:all`) instead.
* **A borrowed lens is flagged.** When the layer a discovery points at draws a
  different metric, `borrowed` is true and the card says "该指标没有自己的图层"
  instead of claiming the map is coloured by that metric.

`check` does not treat this file as a data source: it holds no measured figures of
its own, only computed ones, and every number in it comes from `provinces.json`.

## stories.json

Produced by `pipeline/build/stories.py` (reads `provinces.json` + `lenses.json`;
`REQUIRES = ["provinces.json", "lenses.json"]`).

A discovery is one conclusion; a story is a line of enquiry, walked one step at a
time. The panel switches the map's lens and lights up the provinces of each step.

```jsonc
{
  "vintage": 2025,
  "provinces": 31,
  "stories": [{
    "id": "grain",
    "kicker": "产粮大省与吃饭大省",
    "title": "粮食是从地图上运走的",
    "lede": "粮食产量是省的事，人均粮食是人的事。……",
    "metric": "grain_output",
    "steps": [{
      "id": "grain-1",
      "title": "谁在产粮",
      "text": "黑龙江的粮食产量 8,200.3 万吨，全国第一；……",
      "lens": "agriculture",     // the lens to switch to (null = the map does not change)
      "lens_name": "粮食产量",
      "lens_metric": "grain_output",  // what that lens actually draws (null for a grid lens)
      "lens_note": "",            // required when lens_metric is null: say what the lens draws
      "focus": ["230000"],        // the province codes to light up
      "focus_names": ["黑龙江"],
      "stats": [{"label": "第一", "name": "黑龙江", "value": "8,200.3", "unit": "万吨"}],
      "figure": {                 // optional; rows carry the number and its written form
        "title": "粮食产量（万吨）",
        "unit": "万吨",
        "note": "30 个省。",
        "metric": "grain_output", // what the bars show ("grain_output ÷ population" for a derived one)
        "rows": [{"code": "230000", "name": "黑龙江", "value": 8200.3, "text": "8,200.3", "highlight": true}]
      },
      "source": "粮食产量（2025 年，30 个省有，1 个省没这一项（海南））"
    }]
  }]
}
```

**Rules the builder obeys** (each has a test in `tests/test_stories.py`):

* **No number in a story is written by hand.** The prose holds `{placeholders}`; the
  builder fills them from the province records, and a placeholder it cannot fill is
  an error — the build fails rather than shipping a half-written story.
* **The bars match the records.** Every row of a figure is compared with the same
  metric in `provinces.json` (a derived figure states how it is derived).
* **A step says where its numbers come from**: the metric, the year(s), how many
  provinces carry it, and which ones do not.
* **A lens that draws something else says so.** The population lens draws the
  population of each hex (WorldPop), not the province figure, so that step carries
  a `lens_note` and the panel prints it.
* **Data that cannot carry a story means no story.** Too few provinces, or no real
  rank mismatch, raises instead of inventing one.

## web/api/index.json and web/api/regions.json

Produced by `pipeline/build/api.py` (reads `provinces.json`; writes into `web/api/`,
which the site publishes under `/api/`). The minimal public API: an index and one
table.

```jsonc
// web/api/index.json
{
  "title": "ChinaCiv 数据 API",
  "version": "1.0",
  "generated": "2026-12-08",
  "vintage": 2025,
  "base_url": "https://zhenglieallen.github.io/usaciv/api/",
  "datasets": [{
    "id": "regions",
    "path": "regions.json",
    "format": "json",
    "rows": 31,
    "fields": [{"key": "population", "label": "常住人口", "unit": "万人", "coverage": 31}]
  }],
  "metrics": [ /* the same field list */ ],
  "notes": [ /* the calibre rules, in Chinese */ ],
  "map_data": [{"path": "../data/provinces.json", "description": "…"}],
  "examples": [{"title": "取全部省级数据", "curl": "curl …"}]
}

// web/api/regions.json
{
  "title": "ChinaCiv 省级统计数据",
  "version": "1.0",
  "generated": "2026-12-08",
  "vintage": 2025,
  "regions": [{
    "code": "110000",
    "name": "北京市", "short": "北京", "abbr": "京", "en": "Beijing",
    "metrics": {
      "population": {
        "value": 2180.0, "unit": "万人", "year": 2025,
        "source": "北京市统计局 …《北京市2025年国民经济和社会发展统计公报》",
        "url": "https://tjj.beijing.gov.cn/…",
        "note": "公报原文：年末全市常住人口[4]2180.0万人，比上年末减少3.2万人。",
        "verified": true,
        "level": "mined",        // 这个数怎么来的：mined/manual/carried/ministry/yearbook
        "converted_from": "人"   // present when the source wrote another unit
      }
    },
    "missing": ["rnd_spend", "port_throughput"]   // metrics that were not obtained
  }]
}
```

**Rules the builder obeys** (each has a test in `tests/test_api_builder.py`):

* **Units are canonical.** Every value is converted to the canonical unit of its
  metric (`万人`, `亿元`, …); a value whose unit cannot be converted is **not
  published** — a wrong magnitude is worse than no number. `converted_from` records
  what the source wrote.
* **Provenance travels with the number**: the statistical year, the bulletin's
  title and its URL. A number without a source is not published.
* **How it was obtained travels too** (`level`): `mined` / `manual` / `carried` /
  `ministry` / `yearbook` — see 「来源等级与缺口」 above. A user of the API asks
  "can I use this number" first; the level is the answer.
* **A missing metric is missing, not zero.** It is left out of `metrics` and listed
  in `missing`; no consumer has to guess what "0" meant.
* **The index points at files that exist**, and both files carry the same `vintage`.

The browser exports the same numbers as CSV (`web/js/ext/export/`): the current
layer's table and the full province table, with a BOM for Excel, RFC-style quoting,
and a guard against spreadsheet formulas.

## 美版专有的文件（本项目没有）

上游 USACiv 有这么几个文件，中国这边**一个都没有**，也不需要：

| 文件 | 是什么 | 中国这边对应的东西 |
|---|---|---|
| `resources.json` | 电站、油气田、矿点等**资源点**（EIA 等） | 没有这一层；能源、矿产走统计公报与部委年鉴（见 `nation.json` 的 `records`） |
| `counties.json` | 美国的县（county）级面板 | 有县，但走 `world.json` 的县表 + 县级下钻，不做独立文件 |
| `citizens.json` | 逐县的人口明细（ACS） | 无——中国侧的人口是格级 WorldPop 与省/市公报 |
| `districts.json` | 选区（district）边界 | 无 |
| `trade.json` | 贸易路线 | 无 |
| `military.json` | 军事单位 | 无 |
| `wonders.json` | 地图奇观 | 无 |
| `disasters.json` | 灾害记录 | 无 |

保留这张表是为了说清一件事：前端代码里凡是碰到这些文件名的分支，都是为美国版留的，
在中国这边走不到（`manifest.json` 的 `optional` 里没有它们，扩展不装、开关不出现）。
这一层的边界由 `web/js/main.js` 的 `OPTIONAL_FILES` 与 `pipeline/build/manifest.py`
的 `OPTIONAL` 一起守着——**两处都要加**，浏览器才会去请求。

## Optional map-layer files

下列文件都是**可选的**：没有它们，应用与 `check` 照样跑，每个 builder 用自己的
`check(web_dir)` 校验自己那份文件（见 Pipeline conventions）。

* `infrastructure.json` —— 道路与铁路的折线（`web/data/infrastructure.json`）。
* `poi.json` —— 港口、机场、铁路枢纽（`web/data/poi.json`）。
* `discoveries.json` —— 地图自己算出来的结论（极值、省际差距、数据缺口、结构性反差）。
* `stories.json` —— 精选故事，每一步都写明切到哪个图层、点亮哪些省。
* `manifest.json` —— 哪些可选文件在这次构建里真的存在。

共同约定：

* 顶层都有 `"schema"`、`"lang": "zh"`、`"vintage"`（一句话或按部分分的字典）与
  `"sources"`（数据源 id，年鉴要引它们）。
* `cell` 是 world.json 的格子下标（中国陆地格子 `owner >= 0`）；`x`、`y` 是地图公里。
  `state` 是省简称（京、粤……），`province` 是省名，`county` 是 GB/T 2260 的县区代码。
* **货币是人民币**，单位一律规范单位（万人、亿元、万吨……）；原文用别的单位写的，
  记录里的 `converted_from` 说明原文写的是什么。
* **`null` 是「没拿到」，不是 0**。
* **规则写在文件里**（`rules`），界面的提示框与年鉴可以照原话引用。

### infrastructure.json (eager)

**China 版（当前实现）**：只有**道路与铁路**；港口、机场、铁路枢纽在**另一个文件**
`poi.json`（见上面那节）。中国版由 `pipeline/build/infrastructure.py` 从
`natural_earth_roads`（Natural Earth 1:10m，官方 CDN 的 shapefile，5.0.0）生成，
约 87 kB：

```jsonc
{
  "schema": "chinaciv-infrastructure/1",
  "lang": "zh",
  "vintage": {"roads": "Natural Earth 1:10m (v5.0.0)", "rail": "Natural Earth 1:10m (v5.0.0)"},
  "sources": ["natural_earth_roads"],
  "rules": {"roads": "…", "rail": "…", "sampling": "…"},   // 分级与取样规则，UI 可以引用
  "road_classes": [{"id": "expressway", "name": "高速公路"}, {"id": "other", "name": "国道与其他道路"}],
  "rail_tiers": [{"id": "main", "name": "干线铁路"}, {"id": "secondary", "name": "支线铁路"}],
  "roads": [[1181, 1182, 1], …],   // [格子 a, 格子 b, 等级下标]；a < b，相邻格对，同一对只出现一次
  "rail": [[1483, 1484, 1], …]     // [格子 a, 格子 b, 干线/支线下标]
}
```

* **只有几何，没有名字**：Natural Earth 在中国境内不给道路名称与国别代码，铁路层连
  `name` 字段都没有。图上画的是「线在哪里」，不是「哪一条高速」——提示框与年鉴都这么写。
* 折线每 4 公里取一个样点；只擦到**格角**的样点丢掉（否则沿着格子边界走的路会在两排格子
  之间来回跳）；样点落在网格外或他国国土上时线在此断开。
* 每一对格子只出现一次，**取最好的等级**（高速不会同时又算成一般道路）。
* 一端必须是中国陆地（`owner >= 0`），两端都不能是他国国土（`owner == -2`）；跨水的连线保留。
* `roads` 的等级：0 = 高速（Natural Earth 标了 `expressway`），1 = 其余。
  `rail` 的等级：0 = 干线（`scalerank ≤ 6`），1 = 支线。
* 前端把它读成「道路」「铁路」两个静态图层（`web/js/ext/layers/`），只有
  `data/manifest.json` 的 `optional` 列出了这个文件，开关才会出现。
  **路网只归这个文件所有**：`poi.json` 到达时不得把路网清掉（`tests/js/layers-model.test.js` 守着这条）。

<details>
<summary>美版契约（参考，本项目未使用）</summary>

Tile improvements: roads and rail rasterised onto hex links (no polylines), plus ports and airports as sites. Built by
`pipeline/build/infrastructure.py` from `natural_earth_roads` (NE 1:10m roads + railroads, pinned v5.1.2), `usace_ports`
and `faa_airports` (both in `pipeline/sources/transport_hubs.py`). About 200 kB.

```jsonc
{
  "version": 1,
  "vintage": {"roads": "Natural Earth v5.1.2 (1:10m)", "rail": "…", "ports": "USACE principal ports, CY2023 tonnage",
              "airports": "FAA CY2025 enplanements, CY2025 all-cargo"},
  "sources": ["natural_earth_roads", "usace_ports", "faa_airports"],
  "rules": {"roads": "…", "rail": "…", "ports": "…", "airports": "…"},   // selection rules, quotable in the UI
  "road_classes": [{"id": "interstate", "name": "Interstate"}, {"id": "major", "name": "Major highway"}],
  "rail_tiers": [{"id": "main", "name": "Main line"}, {"id": "secondary", "name": "Secondary line"}],
  "hubs": {"L": "Large hub", "M": "Medium hub", "S": "Small hub", "N": "Nonhub primary"},
  "roads": [[3721, 3722, 0, "I-95"]],   // [cell a, cell b, class index, route name or null]; a < b, neighbours, unique pair
  "rail": [[3721, 3845, 0]],            // [a, b, tier index]; a < b, neighbours, unique pair
  "ports": [{"id": "2031", "name": "Houston Port Authority", "type": "coastal|great_lakes|inland", "rank": 1,
             "tons": 309531236, "domestic": …, "foreign": …, "imports": …, "exports": …, "year": 2023,   // short tons
             "x": …, "y": …, "cell": 9123, "county": "48201", "cbsa": "26420", "state": "TX"}],     // sorted by rank
  "airports": [{"id": "ATL", "name": "Hartsfield/Jackson Atlanta International", "city": "Atlanta", "hub": "L|M|S|N|null",
                "enplanements": 51459786, "enplanements_prev": 52511402, "cargo_lbs": 2864017498 | null, "year": 2025,
                "x": …, "y": …, "cell": …, "county": …, "cbsa": …, "state": "GA"}]   // sorted by enplanements, desc
}
```

* **Links** join **neighbouring** cells, at least one end on US land (`owner >= 0`) and neither end foreign land
  (`owner == -2`). Each line is sampled every 4 km, gaps are filled by a hex line walk, and a cell the line only clips
  at a corner is dropped (so a road along a row boundary does not zigzag). A pair appears once, with its best class
  (an Interstate link is never also a major link). Rail samples inside Canada or Mexico are dropped.
* **Road classes**: 0 = every NE road with `level == "Interstate"`; 1 = other roads at NE scale rank ≤ 6 plus
  expressways typed "Major Highway"/"Beltway". Route names: `I-95`, `US 101`, or the NE name for state roads; where
  several routes share a link the lowest number wins. **Rail tiers**: 0 = NE scale rank ≤ 5, 1 = 6–7.
  Natural Earth road and rail work is map art, not statistics (older alignment, about half the real rail network).
* **Ports**: USACE principal ports in the lower 48 (port-area centroid; long river ports are approximate). **Airports**:
  every primary airport (`hub` L/M/S/N) plus every airport in FAA's all-cargo table (`hub` null if not primary),
  placed by FAA id with the NASR airport master. `enplanements` null when the airport is only in the cargo table;
  `cargo_lbs` (all-cargo landed weight) null when it is not in the cargo table (not zero cargo).
* A site's `cell` is the US land cell at its point, else the nearest within 2 hexes; `x`/`y` stay the true position (a
  port's may be on water). `county`/`cbsa` come from that cell's centre county (OMB delineation, cities.json ids only).
  Tons and pounds are as published (short tons, landed lbs).

</details>

### poi.json (eager)

ChinaCiv's three point layers: **ports, airports and railway hubs**. Built by `pipeline/build/poi.py` from
`mot_ports` (交通运输部《2025年港口货物、集装箱吞吐量》), `caac_airports` (中国民用航空局《2025年全国民用运输机场
吞吐量排名》《2025年全国枢纽机场分航线吞吐量》) and `wikidata_poi` (Wikidata: Chinese names, coordinates, IATA codes,
connecting lines). The front end reads it as the `hubs` layer of `web/js/ext/layers/`.

```jsonc
{
  "schema": "chinaciv-poi/1",
  "lang": "zh",
  "ports": [{"id": "大连", "name": "大连港", "table_name": "大连", "type": "coastal|inland", "qualifier": "沿海|null",
             "rank": 3, "tier": 0,                       // tier = display size, from pipeline/config/poi.json
             "cell": 9123, "x": …, "y": …,              // map position (km) and its hex
             "state": "辽", "province": "辽宁省", "prefecture": "210200", "county": "210202", "county_name": "…",
             "location": "wikidata|city_centroid|null", // where the position came from
             "location_note": "…", "wikidata": "Q123", "lonlat": [121.6, 38.9],
             "metrics": {"port_throughput": {"value": 31930, "unit": "万吨", "year": 2024, "source": "…", "url": "…", "verified": true},
                         "port_foreign": {…}, "port_container": {…}}}],   // sorted by rank
  "airports": [{"id": "上海/浦东", "name": "上海浦东国际机场", "short": "浦东", "city": "上海", "hub": true,
                "tier": 0, "iata": "PVG", "passengers_rank": 1, "cell": …, "x": …, "y": …, "state": "沪",
                "province": "上海市", "location": "wikidata", "lonlat": [121.8, 31.14],
                "metrics": {"passengers": {…}, "passengers_prev": {…}, "cargo_tons": {…}, "movements": {…}}}],  // sorted by passengers
  "railhubs": [{"id": "Q123", "name": "北京站", "type": "railhub", "tier": 0, "line_count": 8,
                "lines": ["京沪线", "京广线"], "cell": …, "x": …, "y": …, "location": "wikidata",
                "metrics": {"rail_lines": {"value": 8, "unit": "条", "year": 2026, "source": "Wikidata（P81）", "url": "…"}}}],
  "notes": {…},     // the thresholds in words, quotable in the tooltip
  "rules": {"ports": "…", "airports": "…", "railhub": "…"}
}
```

* **The figures** are the published ones, each with its unit, its statistical year and its source: a port's cargo,
  foreign cargo and containers (交通运输部, 2024, 万吨 / 万TEU); an airport's passengers, freight and movements
  (民航局, 2025, 人次 / 吨 / 架次, with the previous year alongside); a station's connecting lines (Wikidata, 条).
  A figure the table does not state is `null`, never 0.
* **A Wikidata statement carries no statistical year**, so the year of a rail hub's line count is the year the
  snapshot was read (`wikidata_poi.retrieved`, recorded in the interim file and named in the metric's source).
* **`tier` is this project's display rank**, not an official class: ports by cargo (≥20 000 万吨 / ≥5 000 万吨 /
  below), airports by 2025 passengers (≥30 M / ≥5 M / ≥500 k / below), stations by connecting lines. The thresholds
  live in `pipeline/config/poi.json`; the tooltip says which rule applies. The CAAC's own hub list is a separate
  fact (`hub`), reported separately.
* **`location` says how a place was placed**: `wikidata` (its Wikidata coordinates) or `city_centroid` (no item was
  found, so the place is drawn at the centre of its city — approximate, and said so in the tooltip). A place with
  neither keeps its figures and gets no coordinates: it is drawn nowhere and nothing is invented.
* **`table_name`** is the name the 交通运输部 table prints (「南通(沿海)」), next to the
  port's own name (「南通港」) — the two are not the same string, and both are kept.
* **`cell`** is the Chinese land cell at the point (the nearest one within three rings if the point is at sea);
  `x`/`y` stay the true position.

## 美版专有的图层文件（本项目没有）

`trade.json`、`military.json`、`wonders.json`、`disasters.json`、`citizens.json`、
`districts.json` 都是上游 USACiv 的图层——贸易路线、军事单位、地图奇观、灾害记录、
逐县人口、选区。中国这边**一个都没有**：中国的地图上没有这些图层，也就没有对应的
开关。`web/js/ext/layers/` 只装本项目自己有的那几层（道路、铁路、港口、机场、
铁路枢纽），`data/manifest.json` 的 `optional` 里出现哪个文件，开关才出现。

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, forts, ports, airports, wonders and trade routes). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. **文件不在
  `data/manifest.json` 的 `optional` 里，就永远不会被请求**——控制台不留 404，「地图」菜单
  也不出现空开关。中国这边在册的：`infrastructure`、`poi`（首帧后自动请求）；
  `discoveries`、`stories`（用到时才请求）。

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (province names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, **65 sites** (ports, airports, railway hubs).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,hubs`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash); false if no toggle has that id (yet). **只有 `data/manifest.json` 的 `optional` 里有的文件
才会生成开关**——中国这边是 `roads`、`rail`、`hubs` 三个。

**URL.** Core keys: `lens`, `city`（行政区划代码，如 `440300`）, `state`（省代码或简称）, `at`,
plus extension keys (`advisor`, `layers`, `discover`, `story`, `view`, ...).
* `#state=` accepts a province code (`440000`), a short name (`粤`) or a full name (`广东省`); a link keeps the form it
  was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView`; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `ports`, `airports`,
  `railhubs`（中国这边有的三类）, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "port"|"airport"|"railhub", data}`; the advisors rely on that shape for map-to-dashboard links, so keep it.
  （上游美版的 `fort`/`range`/`wonder`/`route` 形状代码还在，但中国没有对应的数据文件，
  走不到那条分支。）

**Who reads which fields.** 顾问（`web/js/ext/advisors/cn/`）读 `provinces.json` 与 `cities.json`
里的指标；城市视图（`web/js/ext/cityView/`）读 `cities.json`；地图美术（`web/js/ext/layers/`）
读 `poi.json` 与 `infrastructure.json`。改这些文件里的字段名时，要同时改对应扩展。

**Lenses.** Legend ticks print numbers only (plus short units: %, 亿元, 万吨…); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("亿元"), not part of the number. `lens.note` is shown in the legend, and so is
`lens.year_note`（这一层画的是哪一年的数）。`format: "category"` lenses get a swatch legend (see lenses.json).

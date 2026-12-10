# ChinaCiv 架构说明（ARCHITECTURE.md）

> 中国数字文明地图 —— 把 Karpathy 的 USACiv 改造为中国版的 Civilization 式六边形地图。
>
> 本文描述**已完成**的架构与**已确定**的技术决策；尚未实现的部分明确标注为「计划」。
> 配套文档：`DATA_SOURCE_PLAN.md`（数据源与来源清单）、`CHINACIV_ROADMAP.md`（阶段与验收）。

---

## 1. 一句话概括

ChinaCiv 不是一个新写的项目，而是**在 USACiv 的骨架上换掉地理与数据**：
渲染层（Canvas 2D + 原生 ES Module）、交互层（缩放/平移/点击/搜索）、
Lens 图层机制、Advisors/Explorer 扩展点、构建管线（Python 标准库、无第三方依赖）
全部沿用；被替换的是**投影**、**行政区划**、**数据源**与**统计口径**。

## 2. 目录结构

```
chinaciv/
├── pipeline/                  # 数据管线（Python 3.11+，仅标准库）
│   ├── core/                  # 与地理无关的通用件
│   │   ├── config.py          #   全部可调常数（投影参数、网格半径、行政区代码表）
│   │   ├── geo.py             #   投影与几何（Albers、Shape/ShapeIndex、GeoJSON/KML 解析）
│   │   ├── hexgrid.py         #   六边形网格（与 web/js/hex.js 一一对应）
│   │   ├── pngread.py         #   纯 Python PNG 解码（读地形瓦片）
│   │   ├── tiff.py            #   纯 Python GeoTIFF 解码/编码（LZW + 水平预测器，读 WorldPop 与 WorldCover）
│   │   ├── cog.py             #   按字节区间读云优化 GeoTIFF（HTTP Range，ESA WorldCover 瓦片）
│   │   ├── fetch.py           #   带溯源的下载缓存（manifest.json 记录 sha256）
│   │   ├── source.py          #   Source 契约（fetch / process）
│   │   ├── store.py           #   原子写入、interim 读写
│   │   ├── stats.py           #   指标字典与规范单位（与 web/js/ext/cn/metrics.js 一致）
│   │   ├── specialization.py  #   城市特色规则引擎（条件判定 + 证据）
│   │   ├── xlsx.py           #   纯 Python .xlsx 读取（zipfile + ElementTree，零依赖）
│   │   ├── htmltable.py      #   纯 Python HTML 表格读取（公报里一半的数只在表里）
│   │   └── paths.py           #   目录约定
│   ├── sources/               # 数据源：一个来源一个模块
│   │   ├── china_admin.py     #   DataV.GeoAtlas 省级/地级边界
│   │   ├── china_admin_county.py # DataV.GeoAtlas 县级边界
│   │   ├── elevation.py       #   terrarium 地形高程瓦片
│   │   ├── worldpop.py        #   WorldPop 2022 年 1 km 格点人口（constrained）
│   │   ├── worldcover.py      #   ESA WorldCover 2021 v200 土地覆盖（3°×3° 瓦片的 1/32 概览）
│   │   ├── mot_ports.py       #   交通运输部《港口货物、集装箱吞吐量》（PDF 按版面位置读）
│   │   ├── caac_airports.py   #   民航局《机场吞吐量排名》《枢纽机场分航线吞吐量》（xlsx 按表头读）
│   │   ├── water_bulletin.py #   水利部《中国水资源公报》表6 分省水资源总量（只铺开那一页）
│   │   ├── wikidata_poi.py    #   Wikidata 港口/机场/铁路车站（公共 SPARQL 镜像，CC0）
│   │   ├── history_bulletins.py # 往年省市统计公报（与今年同一套规则读数）
│   │   └── natural_earth.py   #   Natural Earth 1:50m / 1:10m（裁剪到中国窗口）
│   ├── build/                 # 构建器：interim → web/data
│   │   ├── world.py           #   六边形网格、陆地/水域、地形、地表覆盖、省/市归属、河流
│   │   ├── provinces.py       #   省份档案与地图标注锚点
│   │   ├── cities.py          #   城市档案 + 特色计算
│   │   ├── lenses.py          #   23 个 Lens 的方格数值
│   │   ├── poi.py             #   港口、机场、铁路枢纽（位置来路与分级规则）
│   │   ├── nation.py          #   全国数据 + Civilization 属性
│   │   ├── discoveries.py     #   发现模块：极值 / 省际差距 / 数据缺口 / 结构性反差
│   │   ├── stories.py         #   精选故事：线索 + 步骤（数在构建时算出，正文不写死）
│   │   └── api.py             #   最小数据 API：web/api/index.json + regions.json
│   ├── config/                # 手写的数据与配置（版本控制内的唯一"真值"来源）
│   │   ├── cities.json        #   21 城统计记录（value/unit/year/source/url/verified）
│   │   ├── provinces.json     #   31 省统计记录（核对过的数：27 个指标字段，各省一律一样）
│   │   ├── bulletins.json     #   31 省**当前那一年**的统计公报（url/year/source）——今年刷哪一份
│   │   ├── minerals.json      #   各省主导矿种（山西煤、海南铁矿、广东石油）
│   │   ├── nation.json        #   全国统计记录
│   │   ├── poi.json           #   POI 分级阈值与人工核对的位置对照
│   │   ├── specialization.json#   城市特色规则（阈值写在数据文件里，不写在代码里）
│   │   └── civ_mapping.json   #   Civilization 属性 ← 中国指标的映射
│   ├── promote.py             # 把复核过的公报读数写回 config/provinces.json（默认只报不改）
│   ├── package.py             # 打包：整站 zip 与源码 zip（帮助页链接到后者）
│   ├── publish.py             # 手动触发自动发布（本地先跑同样的三道闸门）
│   └── check.py               # 数据质量检查（PASS/NOTE/WARN/FAIL）
├── web/                       # 静态站点（浏览器直接打开，无构建步骤）
│   ├── index.html
│   ├── api/                   #   最小数据 API（index.json + regions.json）
│   ├── css/
│   └── js/
│       ├── main.js            #   主循环与装配
│       ├── world.js           #   世界数据准备、Lens 着色、标注
│       ├── hex.js  camera.js  color.js  format.js  icons.js  terrain.js
│       ├── app/               #   api.js（扩展 API）、search.js、share.js、help.js、urlstate.js
│       ├── render/            #   map.js、overlays.js、banners.js、snapshot.js、art/*
│       ├── ui/                #   topbar、lenses、tooltip、minimap、pedia、statePanel、cityPanel、intro …
│       └── ext/               #   扩展层
│           ├── cn/metrics.js  #     中国指标字典（顾问与城市详情共用）
│           ├── cityView/cn/   #     中国城市详情面板（6 个分页）
│           ├── layers/cn/     #     中国 POI 提示框（港口/机场/铁路枢纽）
│           ├── advisors/cn/   #     九位顾问的视图与数据层
│           ├── discover/      #     发现模块：卡片列表 + 点一下切图层点亮省份
│           ├── stories/       #     精选故事：步骤 + 条形图 + 地图联动
│           └── export/        #     导出：当前图层 / 全部指标 → CSV
├── data/
│   ├── raw/<source_id>/       #   原样下载 + manifest.json（URL、sha256、时间）
│   ├── interim/               #   每个来源/构建器的中间产物（带 vintage）
│   └── processed/ hex/ cities/ provinces/   # 计划：供分析使用的导出目录
├── docs/
│   ├── DATA_CONTRACTS.md      #   数据契约（沿用 USACiv，按中国数据模型增补）
│   ├── ARCHITECTURE.md        #   本文
│   ├── DATA_SOURCE_PLAN.md    #   数据源计划
│   ├── CHINACIV_ROADMAP.md    #   路线图与验收
│   ├── REFRESH.md             #   一年一次的刷新：顺序、命令、踩过的坑
│   └── images/                #   文档配图
├── tools/                     #   一年一次用得上的小工具（不是管线的一部分）
│   ├── find_history_urls.md   #   找往年公报地址的提示词模板（给子代理用）
│   └── check_history_urls.py  #   逐条实抓校验那些地址，合格的才进 config
├── tests/                     # 单元测试（Python unittest + JavaScript node --test）
│   ├── fixtures/              #   黄金样本（hex_cases.json 等）
│   └── js/                    #   JS 测试（node --test）
├── package.json               # 只有 "type": "module"，没有 npm 依赖
├── pyproject.toml
└── README.md
```

## 3. 复用与替换：逐项对照

| USACIV 部件 | 处理方式 | 说明 |
|---|---|---|
| `pipeline/core/hexgrid.py` | **原样复用** | 与国家无关。`web/js/hex.js` 与之逐行对应 |
| `pipeline/core/fetch.py` / `store.py` / `source.py` / `paths.py` | **原样复用** | 下载缓存、原子写、来源契约 |
| `pipeline/core/geo.py` | **改造复用** | `Albers` / `AlbersEllipsoid` / `MapProjection` 参数化；投影参数随 `to_dict()` 进入 `_world`，浏览器读同一份 |
| `pipeline/core/config.py` | **新增** | 原工程把常数散落在各 builder 里；中国版集中一处，便于核对 |
| `pipeline/core/pngread.py` | **新增** | 读 terrarium 瓦片，避免引入 Pillow/numpy |
| `pipeline/build/world.py` | **改造复用** | 保留 7 点采样归属算法、坡度分级、河道裁剪；换掉数据源与行政层级 |
| `pipeline/build/provinces.py` | **由 `states.py` 改造** | `label_anchor`（标注锚点）算法原样保留 |
| `pipeline/sources/natural_earth.py` | **改造复用** | 换 BBOX 窗口、过滤 `ADM0_A3 == "CHN"` |
| `web/js/**` | **保留架构，逐层改造** | 见 §6 |
| `pipeline/sources/acs.py` `bea_gdp.py` `bls_qcew.py` … | **不复用** | 美国专属统计源，中国用统计公报体系（见 DATA_SOURCE_PLAN.md） |

## 4. 坐标与投影

### 4.1 投影

ChinaCiv 使用 **CGCS2000 Albers 等积圆锥投影**（中国国家测绘产品的标准参数）：

| 参数 | 值 | 含义 |
|---|---|---|
| `lat1` | 25° | 第一标准纬线 |
| `lat2` | 47° | 第二标准纬线 |
| `lat0` | 35° | 纬度原点 |
| `lon0` | 105° | 中央经线 |
| 椭球 | CGCS2000 / GRS80 | `a = 6378137.0`，`1/f = 298.257222101` |

**为什么是等积投影**：六边形是「一格代表一片地」的地图，只有等积投影才能保证每个格子覆盖的
实际面积一致，人口密度、GDP 密度这类指标才不会被投影拉伸。

投影参数不写死在渲染代码里，而是随 `world.json` 的 `projection` 字段下发，
浏览器与管线使用**同一组参数**——这是 USACiv 里 `MapProjection(**world["projection"])`
这一约定在换国家后的自然延续。

### 4.2 地图坐标系（"map km"）

与 USACiv 完全一致：

- 投影后的公里坐标整体平移，使左上角为 `(0, 0)`；
- **y 轴向下**（与屏幕坐标一致）；
- 六边形为**尖顶（pointy-top）**，**odd-r 偏移**排布，
  `x = √3·R·(col + 0.5·(row & 1))`，`y = 1.5·R·row`；
- 格子索引 `index = row·cols + col`。

`pipeline/core/hexgrid.py` 与 `web/js/hex.js` 是这套约定的两份实现，**修改时必须同步**。

### 4.3 网格规格

| 参数 | 值 | 理由 |
|---|---|---|
| `HEX_RADIUS_KM` | 25 km | 单格约 1,600 km²。陆地约 960 万 km² → 约 6,000 个陆地格，密度与 USACiv 的下48州相当 |
| `MARGIN_KM` | 200 km | 地图四周留白，让邻国与外海进入画面 |

## 5. 行政区划数据模型（统一模型）

### 5.1 层级与编码

采用 **GB/T 2260 行政区划代码（adcode）** 作为唯一主键：

| 层级 | 判定规则 | 例 |
|---|---|---|
| `province` 省级 | `code % 10000 == 0` | `110000` 北京市 |
| `prefecture` 地级 | `code % 100 == 0` | `440100` 广州市 |
| `county` 县级 | 其余 | `440103` 荔湾区 |

**层级由代码判定，而不是由来源文件的 `level` 字段判定**——DataV.GeoAtlas 把
`419001 济源市`（省直辖县级市）标成 `"city"`，但它按代码属于县级。

### 5.2 统一区域表

所有层级进同一张扁平表 `regions[]`，每条记录：

```
{code, name, level, parent, center, centroid, rings, abbr, en, virtual, rings_source}
```

- `level`：`province` / `prefecture` / `county`；
- `parent`：上一级 adcode（省级为 `"100000"`）；
- `rings`：经纬度的环列表（GeoJSON MultiPolygon 展平）；
- `virtual`：`true` 表示**虚拟上级**，用于保持层级完整——
  - 直辖市（北京/天津/上海/重庆）的区县直接挂在省级下，用 `110100 市辖区` 等虚拟地级承接；
  - 省直辖县级行政区划用 `419000`（河南）、`429000`（湖北）、`469000`（海南）、`659000`（新疆）承接；
- `rings_source`：`datav`（省级文件的多边形）或 `prefecture-union`（由下级合并），
  记录该省界线的来源，供 Almanac 溯源。

### 5.3 方格归属

方格归属**以行政区划多边形为准，而非高程栅格**：

- 每个方格取 **7 个采样点**（中心 + 6 个 60% 半径方向的点）；
- 落入某省的点计该省，少数决（平票时中心点说了算）；
- 四个以上采样点落海则为水域方格；邻接陆地的浅水为「近海」，深水为「远海」，
  落在 Natural Earth 湖泊多边形内的为「湖泊」；
- 随后做「狭缝修正」：界外但平均高程为正、四邻以上为陆地的海域方格判回陆地。

**省级归属对所有中国方格都是已知的**；**地级归属**对所有落在地级多边形内的方格已知，
直辖市方格统一记为其虚拟地级代码。

**县级归属**同样按「7 点采样、少数决」判定，但样本取自县多边形，且只在本方格
自己的地级市范围内取样——借邻市的县来归属会让「县 → 地级市」的层级说乱。
7 个点都没落进县里，就沿用地级市内的邻格所属的县（记为借来的县），仍找不到就是无县。
一个方格（边长约 34.6 km）**整体记在它中心所在的县**，所以小县常常一个方格也没有，
大县会把邻县的边缘人口一起算进来——面板里的「方格人口」是这个口径，
**不是统计公报的县人口**。东莞市、中山市、儋州市、嘉峪关市本来就没有下辖县，
它们的方格记为无县，不编一个县出来。

### 5.4 与 USACiv 的差异

`world.json` 相比 USACiv 增删：

- `states` → **`provinces`**（数组），新增 **`prefectures`**（数组）；
  **两者同时导出**（`states` 与 `provinces` 内容相同），浏览器内部继续用 `states`；
- `owner` 语义不变（省份索引，`-1` 水域、`-2` 邻国），新增 `prefecture`（地级索引）
  与 `county`（县级索引，`-1` 无县）；
- 新增 `counties`（数组，每项 `{code, name, parent, province, cells, pop}`）：
  `cells` 是该县占到的方格数，`pop` 是这些方格的人口合计（万人）；
  没有方格的县 `pop` 为 `null`——**不用 0 顶替**，0 会被读成「这个县没有人」；
- `cover` / `pct`（土地覆盖）**已接上**：ESA WorldCover 2021 v200（CC BY 4.0），3°×3° 瓦片的 1/32 概览 → 0.1° 网格 → 方格；`pct` 是各方格各地表类型的占比；
- 新增 `projection`（供浏览器复算经纬度）。

## 6. 前端改造（沿用 USACiv 架构）

| 层面 | 动作 |
|---|---|
| `web/js/render/art/terrain.js` | 硬编码的 Albers 参数（`lat1 29.5 / lat2 45.5 / lat0 37.5 / lon0 -96`）改为读取 `world.json` 的 `projection`；`SHIPPED_PROJ` 换成中国网格常量 |
| `web/js/world.js` | 投影参数改从 `world.json` 读；省数据**同时**以 `provinces` 与 `states` 两个键发出；标注字体改为中文字体栈 |
| `web/js/ui/statePanel.js` | **保留原文件名与内部命名**（`states` / `fips` / `city.states`），只把文案改成「省份」，缺失字段显示「未获取」 |
| `web/js/app/search.js` | 搜索索引改为省级 + 城市（中文名可搜） |
| `web/js/ext/cn/metrics.js` | **新增**：中国指标字典，顾问与城市详情共用一份 |
| `web/js/ext/cityView/cn/screen.js` | **新增**：中国城市详情面板（概览 / 经济 / 产业与科技 / 城市特色 / 交通·能源·生态 / 城市对比） |
| `web/js/ext/advisors/cn/` | **新增**：九位顾问的视图（`views.js`）与数据层（`data.js`） |
| `web/js/ext/discover/` | **新增**：发现模块——卡片列表（`cards.js` 纯函数）、数据模型（`model.js`）、面板与联动（`index.js`） |
| `web/css/style.css` | 字体栈加入中文字体（`PingFang SC / Microsoft YaHei / Noto Sans CJK SC`；宋体族 `Songti SC / SimSun / Noto Serif CJK SC`） |
| 全部 UI 文案 | 中文化 |

### 6.1 为什么浏览器侧还叫 `states`

USACiv 的浏览器内部接口（`world.states[]`、`city.states`（省简称，如「京」）、
`fips`（中国的 GB/T 2260 adcode）、`stateIndex`）被**整条扩展链**使用：
`render/map.js`、`ui/statePanel.js`、`ui/lenses.js`、`app/search.js`、`ext/cityView/**`
都依赖这些名字。**改名等于重写**，与「不要重写、不破坏原有功能」相违背。

因此采取的方案是：**数据层面用中国语义，代码层面保留原命名**——

- `web/data/provinces.json` 同时导出 `provinces`（新名）与 `states`（原名，内容相同）；
- `city.states` 存的是**省级简称**（「京」「粤」「沪」），不是英文州名；
- `fips` 存的是中国的 adcode（6 位），而不是美国 FIPS；
- 文案层面全部显示「北京市」「广东省」等正式名称，界面上看不到 `states` 这个词。

这样既满足「不重写」，又不让用户看到美国的语义。

## 7. 数据流

```
sources/*            interim/*.json                 web/data/*.json
─────────────        ─────────────                 ───────────────
china_admin     ┐
china_admin_county ├→ build/world.py  ──→ _world ──→ build/provinces.py → provinces.json + states.json
natural_earth   ┤        │
elevation       ┘        └─────────────────────────→ world.json

sources/province_bulletins ┐
config/bulletins.json（各省今年那份公报的地址）┤
config/minerals.json（各省主导矿种）┴→ interim（正文与表格里读出的 27 类指标，
        合并进 provinces.json：新年份顶掉旧年份，同一年不动）

config/cities.json  ──→ build/cities.py  ───────────→ cities.json
config/city_bulletins.json（各市今年那份公报的地址）┐
config/history_urls.json（往年那些年的地址）┤
sources/history_bulletins（往年那一批数）┴→ build/history.py ──→ history.json（历年时间轴）
config/provinces.json┐                    ├─→ build/lenses.py ───→ lenses.json（23 个图层）
config/nation.json  ┘                    └─→ build/nation.py  ──→ nation.json + civ_mapping.json
config/specialization.json ──→ core/specialization.py（规则引擎，写进 cities.json 的 features）

provinces.json  ┐
lenses.json     ┴─→ build/discoveries.py ─────────→ discoveries.json（发现：极值/差距/缺口/反差）

provinces.json  ┐
lenses.json     ┴─→ build/stories.py ────────────→ stories.json（精选故事：步骤 + 图 + 出处）
                                  ↑ 正文里的数在构建时从省档案算出（{占位符} → 填上）

provinces.json  ┐
                ├─→ build/api.py ───────────────→ web/api/index.json + web/api/regions.json
                │   （单位换算成规范单位，出处跟着数走，缺的写进 missing）

mot_ports       ┐
caac_airports   ├─→ build/poi.py ────────────────→ poi.json（港口 / 机场 / 铁路枢纽）
wikidata_poi    ┘   ↑ config/poi.json（分级阈值）
                   └── _world（方格归属）+ china_admin（行政区中心）
```

规则（沿用 USACiv）：

1. **来源只管来源**：source 不知道六边形、不知道城市、不知道 UI；
2. **构建器声明依赖**：`REQUIRES` / `PRODUCES`，按依赖顺序运行，按 mtime 判断是否过期；
3. **每个文件带溯源**：`data/raw/<id>/manifest.json` 记录 URL、sha256、字节数、获取时间；
4. **interim 带 vintage**：每个中间产物记录数据年份/版本；
5. **缺失即 `null`**：`null` 表示「没有数据」，**绝不用 0 代替未知**；
6. **Mock 必须标注**：任何 Mock 数据都带 `mock: true` 与说明，绝不冒充真实数据。

## 8. 测试与质量闸门

- `python3 -m pipeline check`：校验 `web/data/*.json`，输出 PASS/NOTE/WARN/FAIL 报告；
  **FAIL 才退出非零**，缺失的输出记为 NOTE（不算失败）。当前 **35 pass / 8 warn / 0 fail**；
- `tests/`：**545 项 Python 测试**（标准库 `unittest`），覆盖行政区层级判定、投影往返、
  方格归属、单位换算、**特色规则引擎**、手写数据文件完整性（每个数字都有
  单位 / 年份 / 来源；缺数据必须是 `null` 而不是 0）、图层与 Civilization 映射契约、
  **JS 指标字典与 Python 指标字典一致**、**GeoTIFF 读取器**（自写的 LZW 与水平预测器，
  含真实 WorldPop 文件的黄金值）、**格级人口的聚合规则与诚实性**
  （图上格子的合计须与统计公报的省合计差 5% 以内）、**县级归属的自洽性**
  （方格的县必须属于它自己的地级市、没有方格的县不许带人口、各县的方格人口
  合计须与图上合计一致）、**土地覆盖的聚合规则与口径诚实性**
  （瓦片命名、像素按最近节点归属、方格的类型必须是内部占比最高的类别、
  比例合计 100%、没有数据记「未知」、森林占比与省级森林覆盖率逐省对照）、
  **xlsx 读取器与民航局附表**（按表头标签定位列、缺数是 null 不是 0、
  枢纽表的航线结构）、**POI 图层**（连接规则、位置来路、分级阈值、产出的每条记录）、
  `pipeline check` 端到端；
- `tests/js/`：**113 项 JavaScript 测试**（`node --test`，Node 内置，无 npm 依赖），
  覆盖指标字典、数字排版、顾问数据层、图层数值与图例刻度的排版、县级列表的排版与口径，
  以及**六边形网格的黄金样本回放**
  （`tests/fixtures/hex_cases.json`，861 个 `cellAt` 样本）——
  这是 `pipeline/core/hexgrid.py` 与 `web/js/hex.js` 两份实现不跑偏的唯一保障；
- `tests/test_js_suite.py` 把 JS 套件并入 Python 测试命令，一条命令跑完两侧；
- `tests/test_package.py` 守发布物：源码 zip 打得出来、**包里不能有它自己**
  （源码清单里有 `web/`，上一轮的 zip 会被打进下一轮的包里），以及发布工作流
  「先打包源码、再上传发布目录」的顺序——帮助页那个下载链接线上不能是 404；
- 每个阶段结束必须跑通全部测试并汇报。

## 9. 已知取舍与风险

| 项 | 取舍 | 影响 |
|---|---|---|
| **方格数值多数是省级口径铺格** | `build/lenses.py` 把省统计值铺到该省的所有方格（地形是格级实测；**人口已是格级**，读 WorldPop） | 除地形与人口外，图层反映的是**省际差异**，不是格级真实分布 |
| 格级人口与公报合计差 1.09% | WorldPop 是建模数据，行政区边界与方格边界对不齐 | 图上 138,758 万人 vs 公报 140,289 万人；另有 3,830 万人（2.69%）落在判为海域/境外的格子上（海岸线判读问题）。如实记录在 README 与 `tests/test_worldpop.py` |
| 地形类型 | 由**高程**（平原/丘陵/山地/高峰）+ **水域**（海/湖）+ **土地覆盖**（ESA WorldCover）三者共同决定 | 用户要求的十类地形里，「平原/草原/森林/沙漠/农田/城市」由土地覆盖给出；「山地/河流/湖泊/海岸」仍由高程与水域近似 |
| 土地覆盖只读 1/32 概览 | 全分辨率瓦片共 15.6 GB，概览约 300 m 一个像元 | 比方格（34.6 km）细八倍、比聚合网格（10 km）细三倍；代价是小于 300 m 的地物（田埂、小林块）被抹平 |
| 土地覆盖与官方森林覆盖率口径不同 | ESA 计入疏林与人工林，官方按乔木林统计 | 逐省对照，差 35 个百分点以上即报警；实测最大偏差是重庆（85.3% 对 55.1%） |
| Natural Earth 道路稀疏 | 中国境内 1:10m 道路较少且为历史走向 | 交通图层只能作示意，统计口径另取交通部数据 |
| 县级边界下载量大 | 约 360 次请求 | 与 `world` 构建解耦，`china_admin_county` 是独立来源 |
| 县级「方格人口」不是县人口 | 一个方格（边长约 34.6 km）整体记在它中心所在的县 | 小县常常一个方格也没有（显示原因，不写 0）；大县会把邻县边缘人口算进来。面板与 README 都写明这是方格人口合计，不是统计公报的县人口 |
| 15 个方格没有县 | 东莞市、中山市、儋州市、嘉峪关市本来就没有下辖县 | 这 15 个方格记为「无县」，不编一个县出来；对应的 825 万人口不计入任何县 |
| 投影球面近似 | 地图网格用球面 Albers | 误差 < 0.1%，等积性质保留 |
| 浏览器内部仍叫 `states` | 见 §6.1 | 有意的取舍：保留原扩展链，不重写 |

# ChinaCiv 路线图（CHINACIV_ROADMAP.md）

> 阶段划分、每阶段的交付物、验收标准与**当前进度**。
> 配套文档：[`README.md`](../README.md)（怎么跑）、[`ARCHITECTURE.md`](ARCHITECTURE.md)（架构与复用对照）、
> [`DATA_SOURCE_PLAN.md`](DATA_SOURCE_PLAN.md)（数据源清单）、[`DATA_CONTRACTS.md`](DATA_CONTRACTS.md)（数据契约）。

图例：✅ 已完成　🔄 进行中　⬜ 未开始

---

## 阶段总览

| 阶段 | 名称 | 状态 | 核心产出 |
|---|---|---|---|
| 1 | 研究与原项目跑通 | ✅ | `ARCHITECTURE.md`、`DATA_SOURCE_PLAN.md`、`CHINACIV_ROADMAP.md`、可运行的原项目 |
| 2 | 中国底图：行政区划 + 六边形网格 + 地图交互 | ✅ | `world.json`、31 省界、中文化界面、可缩放可点击可搜索 |
| 3 | 人口 / GDP / 城市数据 / 城市详情 | ✅ | 31 省 + 21 城档案、城市详情面板（6 个分页） |
| 4 | Lens / 城市对比 / Explorer | ✅ | 19 个 Lens、2–5 城对比、省市比较与散点图、县级下钻 |
| 5 | 产业 / 科技 / 能源 / 交通 / 高校 / 土地覆盖 | 🔄（统计指标与土地覆盖已有，线要素待补） | 25 项统计指标、19 图层、ESA WorldCover 地表覆盖；POI / 交通线要素未接 |
| 6 | Advisors / 城市特色自动计算 / Civilization 映射 | ✅ | 9 位顾问、规则引擎、`civ_mapping.json` |
| 7 | 性能、测试、数据质量校验、部署 | ✅（数据补齐持续进行） | 253 项 Python + 58 项 JavaScript 测试、`pipeline check` 零 FAIL、部署说明 |

---

## 阶段 1：研究与原项目跑通 ✅

**目标**：读懂 USACiv，不重写，只换地理与数据。

- [x] 通读原项目：渲染层（`web/js/render/*`）、六边形网格（`web/js/hex.js`）、
      数据管线（`pipeline/*`）、数据源管理、缓存与构建顺序、Lens 机制、
      城市详情、Explorer、Advisors、地图交互。
- [x] `docs/ARCHITECTURE.md`——逐项说明哪些代码**原样复用**、哪些**改造**、哪些**不复用**。
- [x] `docs/DATA_SOURCE_PLAN.md`——每个数据源的 URL、年份、单位、许可、缺口与替代方案。
- [x] 中国参数化的几何层：`pipeline/core/config.py`（投影参数、行政区代码表）、
      `pipeline/core/geo.py`（Albers 参数化 + `MapProjection.raw()`）。
- [x] 中国数据源：`china_admin`（省/地级）、`elevation`（terrarium 瓦片）、
      `natural_earth`、`china_statistics`（统计公报）。
- [x] 中国构建器：`build/world.py`（六边形网格）、`build/provinces.py`（省份档案 + 标注锚点）。
- [x] 纯 Python PNG 解码器 `pipeline/core/pngread.py`（避免引入 Pillow/numpy）。

**关键发现**（影响后续所有阶段）：

1. **行政区划层级必须由 adcode 判定**，不能信来源的 `level` 字段；
2. **直辖市需要虚拟地级**（`110100 市辖区` 等）承接区县，否则层级断裂；
3. **19 个 Lens 是数据不是图层**——进 `lenses.json`（管线构建），不是 19 个 JS 图层；
4. **城市特色必须 Python 侧定规则、JS 侧只渲染**（照搬 `pipeline/build/districts.py` +
   `ext/cityView/districts.js` 的分工）；
5. **六边形网格两侧靠人工保持同步**——现在补上了 JS 侧黄金样本回放测试
   （`tests/js/hex.test.js` 对 `tests/fixtures/hex_cases.json`）。

---

## 阶段 2：中国底图 ✅

**目标**：打开网站能看到中国大陆的六边形地图，能缩放、平移、点省份。

### 2.1 管线侧

- [x] `pipeline/core/hexgrid.py` + `web/js/hex.js` 网格约定一致（pointy-top / odd-r / y 向下），
      并有黄金样本回放测试守住。
- [x] 中国 Albers 参数进入 `world.json.projection`，浏览器读同一份参数
      （`render/art/terrain.js` 的默认值改为 25/47/35/105，不再是美国的 29.5/45.5/37.5/-96）。
- [x] `build/world.py`：7 点采样归属、狭缝修正、地形分级、河流裁剪、省/市归属。
- [x] `build/provinces.py`：`label_anchor` 标注锚点（照搬原 `states.py` 的极点算法）。
- [x] 31 个省级行政区的边界与归属，来源记录在 `sources.json`（阿里云 DataV.GeoAtlas）。
- [x] **补齐县级**：`china_admin_county` 独立来源（DataV.GeoAtlas，2,844 个县、区），
      县级边界进 `world.json` 的 `counties`，方格的县归属进 `world.json` 的 `county`；
      直辖市的区与省直辖县级（儋州、五指山等）也在内——它们不在任何地级文件里，
      边界在省文件里，最容易漏。

### 2.2 前端侧

- [x] `web/js/world.js`：读取 `world.json.projection`；省级数据同时以 `provinces` 与
      `states` 两个键发出，浏览器内部沿用 `states` 命名（**不改原项目的接口**），
      省名显示为「北京市」「内蒙古自治区」等正式名称。
- [x] `web/js/ui/statePanel.js`：文案中文化，缺失字段显示「未获取」。
- [x] `web/js/app/search.js`：搜索覆盖省级行政区与城市（中文名可搜）。
- [x] `web/js/main.js`：文案中文化，全国数据条、图例、年鉴全部走中国的字段。
- [x] `web/index.html`：标题 `ChinaCiv — 中国数字文明地图`、meta description、图标。
- [x] `web/css/style.css`：字体栈加入中文字体（`PingFang SC / Microsoft YaHei / Noto Sans CJK SC`，
      宋体族 `Songti SC / SimSun / Noto Serif CJK SC`）。

### 2.3 验收（对应任务书第一阶段验收项）

| 验收项 | 状态 | 证据 |
|---|---|---|
| 项目能运行 | ✅ | `python3 -m pipeline serve` → http://127.0.0.1:8765 |
| 显示中国大陆地图 | ✅ | 22,800 格网格，9,089 格落在大陆上 |
| 可缩放 | ✅ | 滚轮 / +- / 双击 / 捏合 |
| 可平移 | ✅ | 拖拽 / WASD / 方向键 |
| 显示省级区划 | ✅ | 31 省轮廓与省名标注 |
| 点击省份显示信息 | ✅ | 省份面板（人口、GDP、排名、来源） |
| 支持城市搜索 | ✅ | 顶栏搜索（省 + 市） |
| ≥20 个城市 | ✅ | 21 座 |
| 城市字段结构统一 | ✅ | `tests/test_cn_data.py` 校验 21 城指标字段完全一致 |
| 缺失数据显示明确 | ✅ | 显示「未获取」，`null` 不写成 0 |
| README | ✅ | `README.md` |
| 数据源文档 | ✅ | `docs/DATA_SOURCE_PLAN.md` |
| 测试 | ✅ | 217 项 Python（`unittest discover`）+ 53 项 JavaScript（`node --test`） |
| 可本地部署 | ✅ | 纯静态站点，README「部署」一节 |

---

## 阶段 3：人口 / GDP / 城市数据 / 城市详情 ✅

- [x] **省级统计**：31 个大陆省（自治区、直辖市）的常住人口、GDP、人均 GDP、
      三次产业、专利、高校、粮食、发电量、旅游、港口、机场、铁路、高铁、公路、
      森林覆盖率、水资源、城镇化率、可支配收入、医疗床位等 25 项指标，
      全部来自各省市《国民经济和社会发展统计公报》，每项带 `source / year / unit / url`。
- [x] **21 城档案**：北京 上海 深圳 广州 杭州 成都 重庆 武汉 南京 苏州 西安 天津 郑州
      青岛 宁波 厦门 长沙 合肥 济南 昆明 哈尔滨（任务书列了 21 座，首批 20 座 + 哈尔滨）。
- [x] **城市详情面板**（`web/js/ext/cityView/cn/screen.js`）：概览 / 经济 / 产业与科技 /
      城市特色 / 交通·能源·生态 / 城市对比 六个分页，含人口、GDP、人均 GDP、
      三次产业结构、有效发明专利、高校、科研投入、交通、能源、特殊化标签与证据。
- [x] **缺失即缺失**：字段缺失显示「未获取」，并区分「0」与「无数据」。
- [x] **数据来源面板（年鉴）**：列出每个来源的 URL、年份、单位。
- [x] **方格人口**：WorldPop 2022 年 1 km 格点人口（constrained，CC BY 4.0）
      → 0.05° 网格 → 方格（`pipeline/sources/worldpop.py`、`pipeline/build/world.py`）。
      人口图层现在是**格级口径**：方格的人口是落在它里面的网格节点之和，
      图上合计 138,758 万人，与 31 省公报合计 140,630 万人差 1.33%
      （行政区边界与方格边界对不齐所致，README 已写明）。
      自写的 GeoTIFF 读取器（`pipeline/core/tiff.py`，标准库实现 LZW 与水平预测器）
      负责解这份 BigTIFF。
      其余图层的数值仍是**省级口径铺到该省所有格子**（`build/lenses.py`），
      图例与年鉴里注明口径，避免误读。

---

## 阶段 4：Lens / 城市对比 / Explorer ✅

- [x] **19 个 Lens**：人口、GDP、人均GDP、工业、科技、高校、农业、能源、交通、
      港口、机场、铁路、高铁、旅游、文化、地形、森林、水资源、城镇化。
      全部由 `pipeline/build/lenses.py` 生成进 `lenses.json`（**数据，不是 JS 图层**）。
- [x] **切换 Lens 即联动**：地图着色、图例、指标条、格子提示、城市排名同时更新
      （实测 19 个图层逐个切换，重绘 26–50 ms）。
- [x] **城市对比**：选 2–5 城，比较人口 / GDP / 人均GDP / 第二产业 / 有效发明专利 /
      普通高校 / 粮食产量 / 港口吞吐量 / 铁路里程，面板内可点城市名跳转。
- [x] **Explorer**：省 / 市两级比较、指标排序、表格、柱状图、散点图、地图联动
      （九位顾问共用的 `ext/advisors/core/*` 组件）。
- [x] **县级下钻**：省级面板列出本省各县、区及「方格人口」，点一个县就高亮它占的方格
      并把镜头飞过去；tooltip 加上「县 · 地级市 · 省」三级。口径写在面板里：
      方格（边长约 34.6 km）整体记在它中心所在的县，所以「方格人口」不是公报的县人口；
      没有方格中心的县显示原因而不是 0。

---

## 阶段 5：产业 / 科技 / 能源 / 交通 / 高校 / 土地覆盖 🔄

- [x] **专项指标**（25 项，见阶段 3）：工业产值（第二产业增加值）、研发投入、专利、
      高校数、发电量、粮食产量、港口吞吐量、机场客流、铁路里程、高铁里程、公路里程、
      旅游收入、森林覆盖率、水资源总量、城镇化率等，逐条带来源与年份。
- [x] **土地覆盖**：ESA WorldCover 2021 v200（CC BY 4.0）→
      方格的地面类型（`pipeline/sources/worldcover.py`）。中国被 3°×3° 瓦片覆盖，
      全分辨率 15.6 GB；读每张瓦片的 **1/32 概览**（约 300 m 一个像元，
      240 张瓦片共 2.99 亿个像元），聚合成 **0.1° 网格**（约 10 km 一格，
      比方格细三倍），再落到方格：**方格取内部占比最高的类别**当类型，
      各类别的**面积占比**是配比（合计 100%）。9,089 个中国方格全部有类型。
      瓦片直接从 ESA 的公开对象存储取字节区间（`pipeline/core/cog.py`），
      逐张记录 URL、时间戳与 sha256。诚实的地方：WorldCover 不区分落叶/常绿、
      不把牧场从草地分开，这两类在图例里写明「本数据集不产生」；
      海水只作比例不作类型；**森林占比与省级森林覆盖率逐省对照**，
      差 35 个百分点以上就报警。
- [ ] **POI**：港口、机场、铁路枢纽（OSM Overpass / Geofabrik 中国 extract）。
- [ ] **交通线要素图层**：铁路与公路的线图层（Natural Earth 1:10m 作示意层；
      统计口径另取交通运输部数据）。
- [x] **港口吞吐量**：交通运输部《2024年12月港口货物、集装箱吞吐量》
      （`pipeline/sources/mot_ports.py`）——该表按版面位置读取（每个数字是独立一段文字，
      千分位带空格），省级 21/31、城市 15/21；口径是**主要港口**
      （依据《全国港口与航道布局规划》），沿海/内河两块都有的省份留空而不相加。
- [x] **统计公报正文挖掘**（`pipeline/sources/province_bulletins.py`）：把各省、各市
      《国民经济和社会发展统计公报》**正文全文**下载下来，从正文里读出明写的
      **铁路营业里程、高速铁路里程、公路里程、森林覆盖率、水资源总量**，
      并把读到的那一句原文一起存进 `note`（`原文：…`）。
      规则很窄：指标词后面必须跟着带单位的数字（单位决定口径，「万公里」换算成
      「公里」）；高速公路里程、等级公路总里程、新增公路通车里程都不算公路总里程；
      高速铁路里程不算铁路营业里程；轨道交通更不算。同一指标在正文里出现互相矛盾
      的两个数时**不挑一个**，该指标留空，候选值记在中间文件里供人工核对。
      公报注释里若写明这个数是上一年的（如「森林面积为2023年数据」），
      年份就跟着注释走。
      实测覆盖 20 个省、7 个市，**读出来的数与 `pipeline/config/` 里人工转录的数
      逐条一致（新增 0 条、冲突 0 条）**——这是对人工转录的一次独立复核，
      同时也说明这批公报正文里确实没有更多这类数字。
- [ ] **缺口最大的是分市口径**：科技 51%、高校 57%、交通/铁路 72%、港口 77%、
      森林 77%、高铁 82%、水资源 90%、文化 97% 的格子上还是「未获取」。
      下一步是补这些指标的**分市/分省官方表**（铁路、公路走交通运输部与国家铁路局，
      森林与水资源走各省的年鉴与公报）。
      已确认：**地市级公报本身不载铁路营业里程、森林覆盖率与水资源总量**
      （直辖市的公报就是省级公报，才载这些数），所以市级这几项必须另找
      **年鉴口径**的表，公报正文这条路已经走到头。

---

## 阶段 6：Advisors / 城市特色 / Civilization 映射 ✅

- [x] **规则引擎** `pipeline/core/specialization.py` + `pipeline/config/specialization.json`：
      阈值写在**配置数据文件**里（不是代码常量），命中与否连同**证据字段**
      （用了哪个数、阈值多少、来源年份）一起写进 `web/data/cities.json`。
      条件有三种：`min`/`max`、`ratio_of`+`scale`、`percentile_min`（同类地区比较）。
      **缺数据的指标一律不判为达标。**
- [x] **9 位顾问**（`web/js/ext/advisors/cn/views.js`）：经济、人口、科技、产业、
      农业、能源、交通、文化、地理。数据不足时原样输出
      **「当前数据不足，无法进行可靠判断。」**
- [x] **Civilization 映射** `pipeline/config/civ_mapping.json`：**独立配置**，
      人口→Population、GDP→Gold、工业→Production、研发/专利→Science、
      文化产业→Culture、旅游→Tourism、粮食→Food、发电量→Energy、矿产→Strategic Resources、
      高校→Campus、港口→Trade、铁路→Trade/Connectivity、
      医疗/教育/收入→City Wellbeing、森林→Ecology、产业集群→Industrial District、
      城市特色产业→City Specialization。**渲染代码里没有硬编码的映射**——
      删掉配置里的条目，对应属性立即消失。
- [x] **指标字典单一来源** `web/js/ext/cn/metrics.js`：顾问面板与城市详情面板共用一份；
      `tests/test_cn_lenses.py` 从 Python 侧校验它与 `pipeline/core/stats.py` 的
      指标集合、单位完全一致。

---

## 阶段 7：性能、测试、数据质量、部署 ✅

- [x] `tests/`：**216 项 Python 测试**（行政区层级判定、投影往返、方格归属、
      单位换算、特色规则引擎、手写数据文件完整性、图层与映射契约、
      PDF 表格读取、引用链接逐条核对、统计公报正文挖掘规则、
      GeoTIFF 读取器（LZW、水平预测器、真实 WorldPop 黄金值）、
      格级人口的聚合规则与诚实性（图上合计须与公报合计差 5% 以内）、
      县级归属的自洽性（县必须属于它自己的地级市、没有方格的县不许带人口、
      各县方格人口合计须与图上合计一致）、
      `pipeline check` 端到端）
      + 1 项调用 JS 套件的测试 = `unittest discover` 共 **217 项**。
- [x] **JS 侧六边形同步测试** `tests/js/hex.test.js`：用
      `tests/fixtures/hex_cases.json` 回放 `web/js/hex.js`（861 个 cellAt 黄金样本）。
- [x] **JS 测试基础设施**：`node --test`（Node 内置，无需 npm 依赖），
      **53 项 JavaScript 测试**（指标字典、数字排版、顾问数据层、六边形网格、
      信息面板的排名与百分比排版、县级列表的排版与口径、图层数值与图例刻度的排版）。
      `tests/test_js_suite.py` 把 JS 套件并入
      Python 测试命令，两个命令分别跑 **217 项**与 **53 项**。
- [x] `python3 -m pipeline check` 覆盖全部 `web/data/*.json`，FAIL 才退出非零；
      当前 **21 pass / 10 warn / 0 fail**（10 条 WARN：1 条是尚未抓取数据的
      `china_statistics` 来源，9 条是科技/高校/交通/港口/铁路/高铁/文化/森林/水
      几个图层在方格上大面积为空——都是如实记录的缺口，不是 FAIL）。
- [x] 性能：实测首屏 DOMContentLoaded 151 ms，19 个图层切换重绘 26–50 ms
      （22,800 格），总传输 4.4 MB（其中 `lenses.json` 2.3 MB 是大头）。
- [x] 部署：纯静态托管，`README.md`「部署」一节 + `python3 -m pipeline package`。

---

## 贯穿全程的原则（每次提交都要复核）

1. **复用优先**：改动前先找 USACiv 里已有的实现，找不到才新写。
2. **不破坏原功能**：Lens 机制、相机、搜索、URL 状态、扩展 API 都必须仍然可用。
3. **每个字段带来源、年份、单位**。
4. **缺失写 `null`，绝不编造**。
5. **不同统计年份要显式区分**（如「2023 年常住人口」与「2024 年 GDP」分开标注）。
6. **拿不到真实数据时**：先建接口与 Mock，**明确标注 Mock**，绝不冒充真实数据。
7. **每阶段结束跑测试并汇报**：完成内容 / 修改文件 / 技术决策 / 测试结果 /
   数据缺失情况 / 下一阶段任务。

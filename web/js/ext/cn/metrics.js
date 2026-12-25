// 中国统计指标的公共字典：顾问面板和城市详情面板共用一份，避免两边对同一个
// 指标叫不同的名字、或用不同的单位。
//
// 规范单位在这里定死（万人、亿元、件、公里……），数据的 metric 记录里也带同样的
// unit，两者必须一致；排版时用 format.js 的 cnValue()，不要再做第二次缩放。

/** 缺数据时必须说出的那句话。 */
export const INSUFFICIENT = "当前数据不足，无法进行可靠判断。";

/** 没有拿到的指标显示什么——不是 0，是「未获取」。 */
export const MISSING = "未获取";

// lens 指该指标在地图上对应的图层（lenses.json 里的 id）。为 null 表示它没有自己的
// 图层——那个按钮就不出现，而不是指到一个不相干的图层上去让人误以为那就是它。
export const METRICS = [
  { key: "population", label: "常住人口", unit: "万人", lens: "population", group: "人口" },
  { key: "gdp", label: "地区生产总值", unit: "亿元", lens: "gdp", group: "经济" },
  // 人均地区生产总值有两把尺子：各省公报自己报的那个数（27 个省有，2025 年；
  // 吉林、黑龙江、上海、山东的公报根本不公布这一项）与《中国统计年鉴2026》
  // 表3-9 的分省值（31 个省同一时点、同一口径，2025 年）。图层画的是年鉴那
  // 一把（31 个省齐全，可以横向比）；公报那一把只与它并排摆着，不指着一个
  // 不相干的图层。
  // 标签不写「（公报口径）」了：城市这一层的数，2026-12-15 那一轮之后来源
  // 不止一种——本市的公报、本市/本省的统计年鉴、「十五五」规划纲要、省统计局的
  // 综述，都给得出人均地区生产总值，都按年平均常住人口算。写死「公报口径」
  // 会对着一格年鉴的数说假话。出处与年份本来就写在每一格旁边。
  { key: "gdp_per_capita", label: "人均地区生产总值", unit: "元/人", lens: null, group: "经济" },
  { key: "gdp_per_capita_yearbook", label: "人均地区生产总值（年鉴表3-9）", unit: "元/人", lens: "gdp_per_capita", group: "经济" },
  { key: "gdp_primary", label: "第一产业增加值", unit: "亿元", lens: "agriculture", group: "经济" },
  { key: "gdp_secondary", label: "第二产业增加值", unit: "亿元", lens: "industry", group: "经济" },
  { key: "gdp_tertiary", label: "第三产业增加值", unit: "亿元", lens: "gdp", group: "经济" },
  { key: "gdp_tertiary_culture", label: "文化产业增加值", unit: "亿元", lens: "culture", group: "文化" },
  { key: "patents", label: "有效发明专利", unit: "件", lens: "science", group: "科技" },
  // 有效发明专利的**第二把尺子**：本市自己报的那一份。国家知识产权局
  // 《2025知识产权统计年报》表3-2 是全国一把尺子（同口径、同时点），`patents`
  // 那一格统一用它；两个官方数对不上且差得看得见时（超过 1%），两个数并排摆
  // 出来——西安本市市场监管局报 124675 件、知识产权局报 126494 件，差 1.46%，
  // 那不是四舍五入。差得小的（其余九座城，差 0.00%～0.10%）不并排：两行几乎
  // 一样的数只会让读者问哪个对；那两个数写在 `patents` 那一格的注记里。
  { key: "patents_local", label: "有效发明专利（本市公报）", unit: "件", lens: null, group: "科技" },
  // 研发经费支出：只有江西一个省有值，全国没有分地区的研发经费表。「科技」
  // 那一层画的是专利，不是这一项——所以它不指着一个不相干的图层（指错了，
  // 读者会以为那一层就是研发经费）。
  { key: "rnd_spend", label: "研发经费支出", unit: "亿元", lens: null, group: "科技" },
  // 研发经费的第二把尺子：年鉴表20-7「分地区规模以上工业企业研究与试验发展(R&D)
  // 活动及专利情况(2024年)」——31 个省同一时点、同一口径，全国一把尺子。
  // 它是**规模以上工业企业**的 R&D 经费，不是全社会（全社会那一格是各省自己报的
  // 「rnd_spend」，没有全国分地区表可对照）——两把尺子不并排，也不排名混排。
  { key: "rnd_spend_industrial", label: "规模以上工业企业 R&D 经费（年鉴表20-7）", unit: "亿元", lens: null, group: "科技" },
  // 普通高等学校数有两把尺子：各省公报自己报的那个数（16 个省有 2025 年的，
  // 另有云南、宁夏 2024 年的；口径各省不同——湖南的口径不含独立学院）与
  // 《中国统计年鉴2026》表21-15 的分省值（2025 年，31 个省同一把尺子、同一时点，
  // 全国 2919 所）。图层画的是年鉴那一把；公报那一把只与它并排摆着，不指着一个
  // 不相干的图层。
  { key: "universities", label: "普通高等学校数（公报口径）", unit: "所", lens: null, group: "科技" },
  { key: "universities_yearbook", label: "普通高等学校数（年鉴表21-15）", unit: "所", lens: "universities", group: "科技" },
  // 在校大学生有两把尺子：各省公报自己报的那个数（28 个省有，多为 2025 年，
  // 口径各省不同——海南含研究生、青海比本专科宽）与《中国统计年鉴2026》
  // 表21-14 的分省本专科在校生（2025 年，31 个省同一把尺子）。图层画的是年鉴
  // 那一把；公报那一把只与它并排摆着，不指着一个不相干的图层。
  { key: "university_students", label: "在校大学生（公报口径）", unit: "万人", lens: null, group: "科技" },
  { key: "university_students_yearbook", label: "本专科在校生（年鉴表21-14）", unit: "万人", lens: "students", group: "科技" },
  { key: "grain_output", label: "粮食产量", unit: "万吨", lens: "agriculture", group: "农业" },
  { key: "electricity", label: "发电量", unit: "亿千瓦时", lens: "energy", group: "能源" },
  // 发电量（全社会，年鉴口径）与各省公报自己报的那个数（多半是规模以上工业
  // 口径）是两把尺子，不能混在一层里比——所以是两个指标，各归各的。
  { key: "electricity_local", label: "公报口径发电量", unit: "亿千瓦时", lens: null, group: "能源" },
  // 主要矿产品产量：各省公报自己报的那一个矿种——河北与海南是铁矿石原矿，
  // 山西等 12 个省是原煤，辽宁等 4 个省是原油，贵州是原铝。单位都是万吨，量的
  // 却是四种不同的东西，横向排名是假的，所以它没有自己的图层。
  { key: "mineral_output", label: "主要矿产品产量", unit: "万吨", lens: null, group: "能源" },
  // 原煤产量：年鉴表9-19 的「原煤」一列（2024 年，23 个省同一把尺子、同一时点）。
  // 能横比的是它，不是上面那把尺子。它没有自己的图层（那 23 个图层是用户指定的
  // 一套，一个不多一个不少），只在省档案里与公报那一格并排摆着。
  { key: "coal_output", label: "原煤产量（年鉴表9-19）", unit: "万吨", lens: null, group: "能源" },
  // 天然气与焦炭：与原煤**同一张表**（《中国统计年鉴2026》表9-19「分地区主要
  // 能源产品产量」，2025 年）——同一时点、同一口径，**可以横向比**（原煤那一列
  // 也是这么比的：山西、内蒙古、贵州的数能排先后）。表里空着的省是空着，不写 0。
  // 同样没有自己的图层（那 23 个图层是用户指定的一套，一个不多一个不少）。
  { key: "natural_gas_output", label: "天然气产量（年鉴表9-19）", unit: "亿立方米", lens: null, group: "能源" },
  { key: "coke_output", label: "焦炭产量（年鉴表9-19）", unit: "万吨", lens: null, group: "能源" },
  // 水电：表9-19 最后一列，表头写的是「#水电」——# 是「其中」，水电是发电量里的
  // 那一部分。30 个省有（上海没有水电，表里是空的），全国一行 14256.82 亿千瓦时。
  { key: "hydro_output", label: "水电发电量（年鉴表9-19）", unit: "亿千瓦时", lens: null, group: "能源" },
  // 标签不写「总收入」：这一层有**两个口径**——有的城市报的是「国内旅游收入」
  // （只是国内那一半），有的是「旅游总花费」（含入境游客的花费）。标签断言一个
  // 口径，格子里的注记写着另一个，就自相矛盾了。通称是「旅游收入」，具体用的是
  // 哪个官方叫法写在那一格的注记里。
  { key: "tourism_revenue", label: "旅游收入", unit: "亿元", lens: "tourism", group: "文化" },
  // 国内口径那一半（省档案里另存一格）：只有国内游客的花费，不含入境。
  { key: "tourism_revenue_domestic", label: "旅游收入（国内口径）", unit: "亿元", lens: null, group: "文化" },
  { key: "port_throughput", label: "港口货物吞吐量", unit: "万吨", lens: "ports", group: "交通" },
  { key: "airport_passengers", label: "机场旅客吞吐量", unit: "万人次", lens: "airports", group: "交通" },
  { key: "railway_km", label: "铁路营业里程", unit: "公里", lens: "railway", group: "交通" },
  { key: "hsr_km", label: "高速铁路里程", unit: "公里", lens: "hsr", group: "交通" },
  { key: "road_km", label: "公路里程", unit: "公里", lens: "roads", group: "交通" },
  // 各省自己报的现行森林覆盖率：口径与时点各省不同，只有 8 个省有。它不是
  // 地图上那个「森林覆盖」图层画的东西，所以不指着一个图层（跟「公报口径
  // 发电量」一样）。
  { key: "forest_cover", label: "森林覆盖率", unit: "%", lens: null, group: "地理" },
  // 第九次全国森林资源清查（2014—2018）的分省值：31 个省同一把尺子、同一时点，
  // 可以横向比；与各省自己报的现行值不是同一个时点，所以另起一格。图层画的
  // 就是它。
  { key: "forest_cover_census", label: "森林覆盖率（第九次清查）", unit: "%", lens: "forest", group: "地理" },
  // 森林覆盖率的**第三把尺子**：《中国统计年鉴2026》表8-21 的「森林覆盖率」
  // 一列（2024 年全国森林草原湿地荒漠化普查）——31 个省同一把尺子、同一时点，
  // 可以横向比。与第九次清查那一把**不是同一轮普查**，不混比；与各省自己报的
  // 现行值（8 个省，口径与时点各省都不同）也不是一把尺子。图层画的是第九次
  // 清查那一把（23 个图层是定死的一套），这一把只在档案里并排摆着。
  { key: "forest_cover_2024", label: "森林覆盖率（2024 年普查）", unit: "%", lens: null, group: "地理" },
  { key: "water_resources", label: "水资源总量", unit: "亿立方米", lens: "water", group: "地理" },
  { key: "urbanization_rate", label: "城镇化率", unit: "%", lens: "urbanization", group: "人口" },
  { key: "per_capita_income", label: "人均可支配收入", unit: "元/人", lens: "income", group: "民生" },
  // 医疗床位有两把尺子：各省公报自己报的那个数（27 个省有，口径各省不同——
  // 新疆是「医院、卫生院实有床位」，窄一层），与《中国统计年鉴2026》表22-6 的
  // 分省表（31 个省同一时点、同一口径）。图层画的是年鉴那一把；公报那一把
  // 只在档案里与它并排摆着，不指着一个不相干的图层。
  { key: "hospital_beds", label: "医疗床位数（公报口径）", unit: "张", lens: null, group: "民生" },
  { key: "hospital_beds_yearbook", label: "医疗床位数（年鉴表22-6）", unit: "张", lens: "beds", group: "民生" },
  // 就业人员：**年末就业人员**（全部就业人员）。全国一个数是 72504 万人
  // （《2025年统计公报》）；省这一层用的是《中国统计年鉴2026》表4-3 的分省值
  // （2025 年底，31 个省同一把尺子、同一时点，全国一行同样是 72504 万人），
  // 能横向比。它没有自己的图层（图层是用户指定的一套，一个不多一个不少）。
  // ⚠️ **城镇就业人员是另一回事**（各省公报常报的那个），本库没有那一格；
  // 城市层也不设这一格——表4-3 只到省级。
  { key: "employed", label: "就业人员", unit: "万人", lens: null, group: "人口" },
  // 城镇新增就业：当年新增的人数，与「就业人员」不是一个口径，单列一个指标。
  { key: "new_jobs", label: "城镇新增就业", unit: "万人", lens: "jobs", group: "人口" },
  { key: "unemployment", label: "城镇调查失业率", unit: "%", lens: null, group: "人口" },
];

export const METRIC = new Map(METRICS.map((m) => [m.key, m]));

/** 指标的中文名（未知指标回退到 key，不猜）。 */
export const metricLabel = (key) => METRIC.get(key)?.label || key;

/** 指标的规范单位（未知指标没有单位）。 */
export const metricUnit = (key) => METRIC.get(key)?.unit || "";

/** 该指标在地图上有没有对应的图层（由 lenses.json 决定，代码不写死）。 */
export const metricLens = (key) => METRIC.get(key)?.lens || null;

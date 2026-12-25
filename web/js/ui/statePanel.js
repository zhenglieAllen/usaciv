import { css } from "../color.js";
import { esc, popShort } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, showPanel, countyTable, metricRow } from "./infoPanel.js";
import { historyFor } from "./history.js";
import { ledgerLine } from "./provenance.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by fips.
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || "省级行政区";
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr)).slice(0, 8);
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => {
          const multi = (c.states || []).length > 1 ? `<span class="muted"> · ${esc(c.states.join("–"))}</span>` : "";
          return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.full || c.name)}">
            <span class="cr-name">${isCapital(c) ? "★ " : ""}${esc(c.name)}${multi}</span>
            <span class="cr-pop">${c.population == null ? "未获取" : `${popShort(c.population)} ${esc(c.population_unit || "万人")}`}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
        })
        .join("")}</div>`
    : `<p class="muted">本省暂无纳入统计的城市数据。</p>`;

  const hasEcon = st.population != null || st.yields;
  // 森林覆盖率有三把尺子：各省自己报的现行值（口径与时点各省不同）、第九次
  // 全国森林资源清查的全国统一值（2018 年，31 个省同一时点，可横向比）、以及
  // 2024 年全国森林草原湿地荒漠化普查的全国统一值（**另一轮普查**，同样 31 个
  // 省同一时点，可横向比）。三把都摆出来，各自带自己的出处标记——只摆一个，
  // 读者就不知道它跟别的省能不能比。
  const forestRows =
    (st.metrics?.forest_cover?.value != null
      ? metricRow("l-forest", "🌲", "森林覆盖率（各省现行口径）", st, "forest_cover")
      : "") +
    metricRow("l-forest", "🌲", "森林覆盖率（第九次清查）", st, "forest_cover_census") +
    metricRow(null, "🌲", "森林覆盖率（2024 年普查）", st, "forest_cover_2024");
  // 在校大学生也有两把尺子：各省公报自己报的那个数（28 个省有，口径各省不同
  // ——海南含研究生、青海比本专科宽）与《中国统计年鉴2026》表21-14 的本专科
  // 在校生（2025 年，31 个省同一把尺子——地图上「在校大学生」图层画的就是
  // 它）。两把都摆出来，各自带自己的出处标记。
  const studentRows =
    (st.metrics?.university_students?.value != null
      ? metricRow(null, "🎓", "在校大学生（公报口径）", st, "university_students")
      : "") +
    metricRow(null, "🎓", "本专科在校生（年鉴表21-14）", st, "university_students_yearbook");
  // 普通高等学校数也有两把尺子：各省公报自己报的那个数（16 个省 2025 年，
  // 另有云南、宁夏 2024 年的；口径各省不同——湖南的口径不含独立学院）与
  // 《中国统计年鉴2026》表21-15 的分省值（2025 年，31 个省同一把尺子、同一
  // 时点——地图上「普通高等学校数」图层画的就是它）。两把都摆出来，各自带
  // 自己的出处标记。
  const campusRows =
    (st.metrics?.universities?.value != null
      ? metricRow(null, "🎓", "普通高等学校数（公报口径）", st, "universities")
      : "") +
    metricRow(null, "🎓", "普通高等学校数（年鉴表21-15）", st, "universities_yearbook");
  // 就业人员：这一格**只有一把尺子**——《中国统计年鉴2026》表4-3「分地区就业人员
  // 构成（2025年底数）」的**年末就业人员**（全部就业人员）：31 个省同一把尺子、
  // 同一时点，全国一行 72504 万人，与《2025年统计公报》的「年末全国就业人员
  // 72504万人」逐字相同（31 个省相加也正好是 72504）⇒ 能横向比。
  // ⚠️ **城镇就业人员是另一回事**（各省公报常报的那个），本库没有那一格；
  // 表4-3 里「城镇」那一列是同一个口径的子项，不能混进来当另一个指标。
  const employmentRows = metricRow(null, "👷", "就业人员（年鉴表4-3）", st, "employed");
  // 矿产也有两把尺子：各省公报自己报的那一个矿种（河北与海南是铁矿石原矿，
  // 山西等 12 个省是原煤，辽宁等 4 个省是原油，贵州是原铝——单位都是万吨，量的
  // 却是四种不同的东西，横向排名是假的）与《中国统计年鉴2026》表9-19 的「原煤」
  // 一列（2025 年，23 个省同一把尺子、同一时点）。
  const mineralRows =
    (st.metrics?.mineral_output?.value != null
      ? metricRow(null, "⛏️", "主要矿产品产量（公报口径）", st, "mineral_output")
      : "");
  // 《中国统计年鉴2026》表9-19「分地区主要能源产品产量」的五列：发电量（全社会）、
  // #水电、原煤、天然气、焦炭。同一张表、同一时点（2025 年）、同一口径——五列
  // 之间**能与别的省横向比**。表里空着的省是空着，不写 0（上海没有水电）。
  // 它们都没有自己的图层（那 23 个图层是用户指定的一套，一个不多一个不少）。
  const energyRows =
    metricRow(null, "⚡", "发电量（全社会，年鉴表9-19）", st, "electricity") +
    metricRow(null, "⚡", "其中：水电发电量（年鉴表9-19）", st, "hydro_output") +
    metricRow(null, "⛏️", "原煤产量（年鉴表9-19）", st, "coal_output") +
    metricRow(null, "⛏️", "天然气产量（年鉴表9-19）", st, "natural_gas_output") +
    metricRow(null, "⛏️", "焦炭产量（年鉴表9-19）", st, "coke_output");
  // 旅游收入有两个口径：全口径（含入境游客的花费，地图「旅游」图层画的就是
  // 它）与国内口径（只是国内那一半）。天津、河北、内蒙古报的只有国内那一半，
  // 它们的数在这一格里，不与全口径那一格比。
  const tourismRows =
    metricRow(null, "🧳", "旅游收入（全口径）", st, "tourism_revenue") +
    (st.metrics?.tourism_revenue_domestic?.value != null
      ? metricRow(null, "🧳", "旅游收入（国内口径）", st, "tourism_revenue_domestic")
      : "");
  // 县级行政区（方格归属）：本省每个县有多少方格中心落在境内、这些方格的人口合计。
  const counties = (w.raw.counties || []).filter((c) => c.province === geo.fips);
  const prefName = (code) => (w.raw.prefectures || []).find((p) => p.code === code)?.name || "";
  const countyHtml = countyTable(counties, prefName);
  // 历年：同一个指标这几年各是多少（history.json 里有两年的数才上）。
  const histHtml = historyFor(ctx.history, "provinces", geo.fips);
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `${esc(abbr)}${geo.fips ? ` · 行政区划代码 ${esc(geo.fips)}` : ""}`,
    headExtra: hasEcon ? popLine(st) : "",
    sections: [
      st.yields && { title: "文明属性 · 在省级行政区中的排名", html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count, "省级行政区", st.yield_notes)}</div>` },
      hasEcon && { title: "民生与经济", html: amenities(st, n) + gdpRow(st) + employmentRows + forestRows + studentRows + campusRows + mineralRows + energyRows + tourismRows },
      st.jobs && { title: "主要产业 · 就业分布", html: industries(st, nation, 8) },
      histHtml && { title: "历年", html: histHtml },
      { title: "主要城市", html: cityRows },
      countyHtml && { title: `县级行政区 · 方格归属（${counties.length} 个县、区）`, html: countyHtml },
      !hasEcon && { title: "数据", html: `<p class="muted">本次数据构建尚未包含省级统计数据（provinces.json 缺失）。</p>` },
    ],
    foot: `数据来源：${esc(nation.vintage || "尚未标注统计年份")}${nation.gdp_vintage ? `；GDP：${esc(nation.gdp_vintage)}` : ""}。排名在有该指标的省级行政区之间比较（1 为最大），所以每项的分母不同——没统计到这一项的省不参与排名。${
      ledgerLine(st) ? `<br>${esc(ledgerLine(st))}。` : ""
    }`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
      panel.querySelectorAll("[data-county]").forEach((b) => {
        b.onclick = () => ctx.onCounty?.(b.dataset.county);
      });
    },
  });
}

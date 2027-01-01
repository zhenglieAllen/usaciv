// 中国城市详情面板（ChinaCiv 的 City View）。
//
// 面板里的每个数字都来自 cities.json 里这座城市的 metrics 记录：值、单位、统计年份、
// 来源（省市统计局的《国民经济和社会发展统计公报》）。没有拿到的指标显示「未获取」，
// 不用 0 顶替，也不插值。
//
// 「城市特色」不是写死的标签：它是 pipeline/config/specialization.json 里的规则用
// 这座城市的真实指标算出来的，这里只把命中的标签和它判定时用的证据（数字、年份、
// 来源）如实显示出来。
//
// 样式沿用 cityview.css 里已有的类（cv-sec / cv-card / cv-stat / cv-inds / cv-cmp…），
// 只有新增的特色卡片（cv-spec*）另加了几条规则。
import { emph, esc, pct, cnValue, plain, yieldCell } from "../../../format.js";
import { css } from "../../../color.js";
import { icon, glyph } from "../../../ui/icon.js";
import { bar, meter, sparkline } from "../charts.js";
import { metricLabel, metricUnit, MISSING } from "../../cn/metrics.js";
import { goToSection } from "../screen.js";

const TABS = [
  ["overview", "概览", "pop"],
  ["economy", "经济", "y-gold"],
  ["industry", "产业与科技", "y-science"],
  ["feature", "城市特色", "y-culture"],
  ["transport", "交通·能源·生态", "resources"],
  ["compare", "城市对比", "layers"],
];

const LEVEL = { municipality: "直辖市", prefecture: "地级市" };

// Civilization 属性的中文名（nation.json 的 yields 里 civ 字段是 Civ 英文名）。
const CIV_CN = {
  Population: "人口", Gold: "财富", Production: "产能", Science: "科技", Culture: "文化",
  Tourism: "旅游", Food: "粮食", Energy: "能源", "Strategic Resources": "战略资源",
  Campus: "高校", Trade: "贸易", "Trade/Connectivity": "贸易与交通", "City Wellbeing": "城市民生",
  Ecology: "生态", "Industrial District": "产业集群", "City Specialization": "城市特色",
};

const recOf = (c, key) => c?.metrics?.[key] || null;
const valOf = (c, key) => recOf(c, key)?.value ?? null;

/** 指标的显示值：没拿到就是「未获取」（不是 0）。 */
function fmtMetric(c, key) {
  const r = recOf(c, key);
  if (!r || r.value == null) return MISSING;
  return cnValue(r.value, r.unit || metricUnit(key));
}

/** 统计年份：数据里带年份才显示，不猜。 */
const yearOf = (c, key) => recOf(c, key)?.year;

/** 这个指标在所有城市里的最大值（用来画条）。 */
function maxOf(list, key) {
  let m = 0;
  for (const c of list) {
    const v = valOf(c, key);
    if (Number.isFinite(v) && v > m) m = v;
  }
  return m;
}

/** 这一格的注记（当悬停文字用）：这一格是哪一口径、两个官方数差多少，都写在那里。 */
const noteOf = (c, key) => {
  const n = recOf(c, key)?.note;
  return n ? plain(n) : undefined;
};

/** 有这个指标的城市数（百分位规则要拿它当「同类地区」的数量）。 */
function countWith(list, key) {
  let n = 0;
  for (const c of list) if (valOf(c, key) != null) n++;
  return n;
}

const round2 = (x) => {
  const r = Math.round(x * 100) / 100;
  return Number.isInteger(r) ? String(r) : r.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
};

// --- header --------------------------------------------------------------------------------------------------------
function rankBadge(rank, label) {
  if (!rank || rank.rank == null) return "";
  const tier = rank.rank <= 5 ? "gold" : rank.rank <= 10 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(label)}：第 ${rank.rank} 名 / 共 ${rank.of} 个（1 为最高）">
    <span class="cv-medal">#${rank.rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function header(m) {
  const c = m.city;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="打开${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const r = c.ranks || {};
  const pop = valOf(c, "population");
  const gdp = valOf(c, "gdp");
  const pc = valOf(c, "gdp_per_capita");
  const kind = LEVEL[c.level] || "城市";
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="关闭城市详情（Esc）" title="返回地图（Esc）">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">城市详情 · ${kind}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${pop == null ? MISSING : esc(round2(pop))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${c.capital ? `<span class="cv-cap" title="首都">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} 常住人口</span><b>${pop == null ? MISSING : cnValue(pop, "万人")}</b>${
        yearOf(c, "population") ? `<span class="cv-sub">${yearOf(c, "population")} 年</span>` : ""}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} 地区生产总值</span><b>${gdp == null ? MISSING : cnValue(gdp, "亿元")}</b>${
        yearOf(c, "gdp") ? `<span class="cv-sub">${yearOf(c, "gdp")} 年</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="在 ${m.cityList.length} 个城市中的排名">
      ${rankBadge(r.population, "常住人口")}
      ${rankBadge(r.gold, "地区生产总值")}
      ${rankBadge(r.production, "第二产业")}
      ${pc == null ? "" : `<div class="cv-rank txt" title="人均地区生产总值 ${cnValue(pc, "元/人")}"><span class="cv-medal">${cnValue(pc, "元/人")}</span><span class="cv-rank-l">人均 GDP</span></div>`}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="城市详情分区">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- 一条指标行 ---------------------------------------------------------------------------------------------------
function statRow(c, key, { ic, fallback, max, suffix, label, tip: tipOpt } = {}) {
  const r = recOf(c, key);
  const v = r?.value ?? null;
  const unit = r?.unit || metricUnit(key);
  const sub = [];
  if (r?.year) sub.push(`${r.year} 年`);
  if (suffix) sub.push(suffix(v));
  // 缺了的那一格要说得出为什么：城市档案里带着理由（gaps）与「本来就没有」
  // （na）。原来这里只写「未获取」三个字，读者只能猜是哪种。
  const why = v == null ? c.gaps?.[key] || c.na?.[key] : null;
  const tip = tipOpt ?? (why ? plain(why) : r?.source || "尚未获取公开数据");
  return `<div class="cv-stat" title="${esc(tip)}">
    <div class="cv-stat-top"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label || metricLabel(key))}</span>
      <span class="sv"><b>${v == null ? MISSING : cnValue(v, unit)}</b>${sub.length ? `<small>${esc(sub.join(" · "))}</small>` : ""}</span></div>
    ${meter(v, null, max || 1)}
  </div>`;
}

// 排名小注：第几 / 共几个。
function rankNote(rank, of) {
  if (!rank || rank.rank == null) return "";
  return `<small>第 ${rank.rank} / ${rank.of || of} 名</small>`;
}

// --- 概览 --------------------------------------------------------------------------------------------------------
function overview(m) {
  const c = m.city;
  const list = m.cityList;
  const r = c.ranks || {};
  const maxGdp = maxOf(list, "gdp") || 1;
  const maxPc = maxOf(list, "gdp_per_capita") || 1;
  const series = Object.entries(c.pop_series || {})
    .filter(([, v]) => Number.isFinite(v))
    .map(([y, v]) => ({ year: +y, value: v }))
    .sort((a, b) => a.year - b.year);

  const civGrid = (m.nation?.yields || []).map((y) => {
    const v = c.yields?.[y.key];
    const cell = yieldCell(y, v);
    const unit = cell.unit ? ` <span class="muted">${esc(cell.unit)}</span>` : "";
    // 提示框优先用构建时算好的说明（哪把尺子、这一格是哪一年的数）——
    // 没有才退回产出自己的描述（省侧面板里的 yieldGrid 就是这么做的）。
    const note = c.yield_notes?.[y.key];
    const title = note || `${y.label}：${y.description || ""}`;
    return `<div class="yield-tile" title="${esc(title)}">
      <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
      <div class="val" style="color:${esc(y.color)}">${cell.value}${unit}</div>
      <div class="lbl">${esc(y.label)}</div></div>`;
  }).join("");

  return `
  <section class="cv-sec" id="cv-overview" data-sec="overview" aria-labelledby="cv-h-overview">
    <h3 id="cv-h-overview">${icon("pop", "👥", { size: 15 })}概览</h3>
    <div class="cv-gdp">
      <div><span class="lbl">常住人口</span><b>${fmtMetric(c, "population")}</b>${rankNote(r.population, list.length)}</div>
      <div><span class="lbl">地区生产总值</span><b>${fmtMetric(c, "gdp")}</b>${rankNote(r.gold, list.length)}</div>
      <div><span class="lbl">人均地区生产总值</span><b>${fmtMetric(c, "gdp_per_capita")}</b>${
        yearOf(c, "gdp_per_capita") ? `<small>${yearOf(c, "gdp_per_capita")} 年</small>` : ""}</div>
    </div>
    <h4 class="cv-h4">民生</h4>
    <div class="cv-stats">
      ${statRow(c, "urbanization_rate", { ic: "l-developed", fallback: "🏙", max: 100 })}
      ${statRow(c, "per_capita_income", { ic: "l-income", fallback: "💵", max: maxPc })}
      ${statRow(c, "hospital_beds", { ic: "unemployment", fallback: "🏥", max: maxOf(list, "hospital_beds") || 1 })}
      ${statRow(c, "new_jobs", { ic: "pop", fallback: "👥", max: maxOf(list, "new_jobs") || 1 })}
      ${statRow(c, "unemployment", { ic: "unemployment", fallback: "😐", max: 10 })}
    </div>
    <h4 class="cv-h4">人口变化</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>常住人口（按年）</span></div>
      ${series.length >= 2
        ? sparkline(series, { fmt: (v) => cnValue(v, "万人"), title: `${c.name} 常住人口（按年）` })
        : `<p class="muted cv-note">历史数据未获取：目前只有当期的统计公报数值，没有逐年序列。</p>`}
    </div>
    <h4 class="cv-h4">文明属性</h4>
    <div class="yield-grid">${civGrid}</div>
    <p class="cv-note">文明属性由 pipeline/config/civ_mapping.json 映射：人口、财富、产能、科技、文化、旅游、粮食、能源、矿产、高校、贸易、交通、民生、生态、产业集群、城市特色。没有数据的属性显示「未获取」。</p>
  </section>`;
}

// --- 经济 --------------------------------------------------------------------------------------------------------
const INDUSTRY_ROWS = [
  { key: "gdp_primary", label: "第一产业", color: "#4f7a2a", icon: "y-food" },
  { key: "gdp_secondary", label: "第二产业", color: "#9a5a22", icon: "y-production" },
  { key: "gdp_tertiary", label: "第三产业", color: "#2a5f86", icon: "y-gold" },
];

function economy(m) {
  const c = m.city;
  const gdp = valOf(c, "gdp");
  const rows = INDUSTRY_ROWS.map((r) => {
    const v = valOf(c, r.key);
    const share = v != null && gdp ? v / gdp : null;
    return `<div class="cv-ind" title="${esc(metricLabel(r.key))}：${v == null ? MISSING : cnValue(v, "亿元")}${
      share == null ? "" : `（占地区生产总值 ${pct(share)}）`}">
      <span class="cv-ind-ic" style="--bg:${esc(r.color)}">${icon(r.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(r.label)}</span>
      <span class="cv-ind-v">${v == null ? MISSING : cnValue(v, "亿元")} <small>${share == null ? "" : pct(share, 1)}</small></span>
      ${bar(share || 0, r.color)}
    </div>`;
  }).join("");

  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}经济</h3>
    <div class="cv-gdp">
      <div><span class="lbl">地区生产总值</span><b>${fmtMetric(c, "gdp")}</b>${
        yearOf(c, "gdp") ? `<small>${yearOf(c, "gdp")} 年</small>` : ""}</div>
      <div><span class="lbl">人均地区生产总值</span><b>${fmtMetric(c, "gdp_per_capita")}</b>${
        yearOf(c, "gdp_per_capita") ? `<small>${yearOf(c, "gdp_per_capita")} 年</small>` : ""}</div>
      <div><span class="lbl">人均可支配收入</span><b>${fmtMetric(c, "per_capita_income")}</b>${
        yearOf(c, "per_capita_income") ? `<small>${yearOf(c, "per_capita_income")} 年</small>` : ""}</div>
    </div>
    <h4 class="cv-h4">产业结构 <span class="muted">占地区生产总值的比重</span></h4>
    <div class="cv-inds">${rows}</div>
    <h4 class="cv-h4">文旅</h4>
    <div class="cv-stats">
      ${statRow(c, "tourism_revenue", { ic: "y-culture", fallback: "🧳", max: maxOf(m.cityList, "tourism_revenue") || 1, tip: noteOf(c, "tourism_revenue") })}
      ${recOf(c, "tourism_revenue_domestic") ? statRow(c, "tourism_revenue_domestic", { ic: "y-culture", fallback: "🧳", max: maxOf(m.cityList, "tourism_revenue_domestic") || 1, tip: noteOf(c, "tourism_revenue_domestic") }) : ""}
      ${statRow(c, "gdp_tertiary_culture", { ic: "y-culture", fallback: "🎭", max: maxOf(m.cityList, "gdp_tertiary_culture") || 1 })}
    </div>
    <p class="cv-note">旅游收入有两个口径：全口径（含入境游客的花费）与国内口径（只算国内游客那一半）。上面第一行是全口径（本市没发布过全口径的数时写「未获取」，旁边有原因），第二行是国内口径（本市报了这一半才摆出来）；名次也只在同一口径的城市里排。</p>
    <p class="cv-note">产业结构按《统计公报》的三次产业增加值与地区生产总值计算；占比的分母是这座城市的地区生产总值，不是全国。</p>
  </section>`;
}

// --- 产业与科技 --------------------------------------------------------------------------------------------------
function industry(m) {
  const c = m.city;
  const list = m.cityList;
  const pop = valOf(c, "population");
  const patents = valOf(c, "patents");
  const perWan = patents != null && pop ? patents / pop : null;
  // 专利那两格把记录里的注记当悬停文字：两个官方数差多少、差在哪两个系统，
  // 都写在那条注记里（出处的名字读者在下面那行已经看得见，不必再悬停一次）。
  const tipOf = (key) => noteOf(c, key);
  return `
  <section class="cv-sec" id="cv-industry" data-sec="industry" aria-labelledby="cv-h-industry">
    <h3 id="cv-h-industry">${icon("y-science", "🔬", { size: 15 })}产业与科技</h3>
    <div class="cv-stats">
      ${statRow(c, "patents", { ic: "y-science", fallback: "🔬", max: maxOf(list, "patents") || 1,
        tip: tipOf("patents"),
        suffix: (v) => (v == null || !pop ? "" : `每万人 ${round2(v / pop)} 件`) })}
      ${recOf(c, "patents_local") ? statRow(c, "patents_local", { ic: "y-science", fallback: "🔬", max: maxOf(list, "patents_local") || 1, tip: tipOf("patents_local") }) : ""}
      ${statRow(c, "rnd_spend", { ic: "y-science", fallback: "🧪", max: maxOf(list, "rnd_spend") || 1 })}
      ${statRow(c, "universities", { ic: "pedia", fallback: "🎓", max: maxOf(list, "universities") || 1 })}
      ${statRow(c, "university_students", { ic: "pedia", fallback: "👨‍🎓", max: maxOf(list, "university_students") || 1 })}
      ${recOf(c, "university_students_yearbook") ? statRow(c, "university_students_yearbook", { ic: "pedia", fallback: "👨‍🎓", max: maxOf(list, "university_students_yearbook") || 1, label: "普通、职业本专科在校学生数（年鉴表25-2）", tip: tipOf("university_students_yearbook") }) : ""}
      ${statRow(c, "grain_output", { ic: "y-food", fallback: "🌾", max: maxOf(list, "grain_output") || 1 })}
    </div>
    ${perWan == null ? `<p class="muted cv-note">每万人有效发明专利：${MISSING}（缺专利数或常住人口，不估算）。</p>` : ""}
    <p class="cv-note">「每万人有效发明专利」= 有效发明专利（件）÷ 常住人口（万人）；专利口径取国家知识产权局《2025知识产权统计年报》表3-2「分地区国内发明专利有效量」（年末仍在有效的国内发明专利）——本市自己报的那一份在个别城市并排摆着（两个官方数差得超过 1% 时），差多少写在注记里；统计年份见每项下方的年份。</p>
  </section>`;
}

// --- 城市特色 ----------------------------------------------------------------------------------------------------
/** 一条证据：指标名 + 数字 + 年份 + 判定过程。 */
function evidenceLine(c, e, peerCount) {
  const key = e.metric;
  const r = recOf(c, key);
  const unit = r?.unit || metricUnit(key);
  const v = e.value ?? r?.value ?? null;
  let line = `${metricLabel(key)} ${v == null ? MISSING : cnValue(v, unit)}`;
  if (r?.year) line += `（${r.year} 年）`;
  if (e.ratio_of) {
    const dUnit = metricUnit(e.ratio_of);
    const denom = valOf(c, e.ratio_of);
    const ratio = e.ratio_value / (e.scale || 1);
    line += unit === dUnit
      ? `，占 ${pct(ratio, 1)}`
      : `，即每${dUnit} ${round2(ratio)} ${unit}`;
    if (denom != null) line += `（${metricLabel(e.ratio_of)} ${cnValue(denom, dUnit)}）`;
  } else if (e.peer_threshold != null) {
    const top = Math.round((1 - e.percentile_min) * 100);
    line += `，在 ${peerCount} 个同类地区中位于前 ${top}%（门槛 ${cnValue(e.peer_threshold, unit)}）`;
  } else if (e.min != null) {
    line += `，不低于 ${cnValue(e.min, unit)}`;
  } else if (e.max != null) {
    line += `，不高于 ${cnValue(e.max, unit)}`;
  }
  return line;
}

function feature(m) {
  const c = m.city;
  const spec = c.specialization || {};
  const labels = spec.labels || [];
  const list = m.cityList;
  const body = labels.length
    ? labels.map((l) => {
      const ev = (l.evidence || []).map((e) => {
        const src = recOf(c, e.metric)?.source;
        return `<li>${esc(evidenceLine(c, e, countWith(list, e.metric)))}</li>${
          src ? `<li class="cv-spec-src">来源：${esc(src)}</li>` : ""}`;
      }).join("");
      const civ = l.civ ? `${esc(l.civ)}${CIV_CN[l.civ] ? ` · ${esc(CIV_CN[l.civ])}` : ""}` : "";
      return `<div class="cv-spec${l.id === spec.primary ? " primary" : ""}">
        <div class="cv-spec-h"><span class="cv-spec-e">${esc(l.emoji || "🏙️")}</span><b>${esc(l.label)}</b>
          ${civ ? `<span class="cv-spec-civ">${civ}</span>` : ""}</div>
        <p class="cv-spec-d">${emph(l.description || "")}</p>
        <ul class="cv-spec-ev">${ev}</ul>
      </div>`;
    }).join("")
    : `<p class="muted cv-note">当前数据不足，无法进行可靠判断。</p>`;

  return `
  <section class="cv-sec" id="cv-feature" data-sec="feature" aria-labelledby="cv-h-feature">
    <h3 id="cv-h-feature">${icon("y-culture", "🏙️", { size: 15 })}城市特色</h3>
    ${spec.primary ? `<p class="cv-lead">主要特色：<b>${esc(spec.primary)}</b>（共 ${labels.length} 项，全部由规则按真实数据判定）</p>` : ""}
    <div class="cv-specs">${body}</div>
    <p class="cv-note">特色标签由 pipeline/config/specialization.json 的规则算出：只有指标本身达到门槛（或在同类地区中排在指定百分位）才会出现，缺数据的指标不参与判定。上面每一条都写明了判定时用的数字、年份和来源。</p>
  </section>`;
}

// --- 交通·能源·生态 ----------------------------------------------------------------------------------------------
function transport(m) {
  const c = m.city;
  const list = m.cityList;
  return `
  <section class="cv-sec" id="cv-transport" data-sec="transport" aria-labelledby="cv-h-transport">
    <h3 id="cv-h-transport">${icon("resources", "⛏️", { size: 15 })}交通 · 能源 · 生态</h3>
    <h4 class="cv-h4">交通</h4>
    <div class="cv-stats">
      ${statRow(c, "railway_km", { ic: "layers", fallback: "🚄", max: maxOf(list, "railway_km") || 1 })}
      ${statRow(c, "hsr_km", { ic: "layers", fallback: "🚅", max: maxOf(list, "hsr_km") || 1 })}
      ${statRow(c, "road_km", { ic: "t-road", fallback: "🛣", max: maxOf(list, "road_km") || 1 })}
      ${statRow(c, "port_throughput", { ic: "d-harbor", fallback: "⚓", max: maxOf(list, "port_throughput") || 1 })}
      ${statRow(c, "airport_passengers", { ic: "d-aerodrome", fallback: "✈️", max: maxOf(list, "airport_passengers") || 1 })}
    </div>
    <h4 class="cv-h4">能源与资源</h4>
    <div class="cv-stats">
      ${c.metrics?.electricity ? statRow(c, "electricity", { ic: "y-production", fallback: "⚡", max: maxOf(list, "electricity") || 1 }) : ""}
      ${statRow(c, "electricity_local", { ic: "y-production", fallback: "⚡", max: maxOf(list, "electricity_local") || 1 })}
      ${statRow(c, "mineral_output", { ic: "resources", fallback: "⛏️", max: maxOf(list, "mineral_output") || 1 })}
    </div>
    <h4 class="cv-h4">生态</h4>
    <div class="cv-stats">
      ${statRow(c, "forest_cover", { ic: "l-forest", fallback: "🌲", max: 100, label: "森林覆盖率（本市公报口径）" })}
      ${statRow(c, "water_resources", { ic: "l-farmland", fallback: "💧", max: maxOf(list, "water_resources") || 1 })}
      ${statRow(c, "green_cover_rate", { ic: "l-forest", fallback: "🌳", max: 100, label: "建成区绿化覆盖率", tip: noteOf(c, "green_cover_rate") })}
      ${statRow(c, "green_space_rate", { ic: "l-forest", fallback: "🌱", max: 100, label: "建成区绿地率", tip: noteOf(c, "green_space_rate") })}
      ${statRow(c, "park_green_per_capita", { ic: "l-forest", fallback: "🏞", max: maxOf(list, "park_green_per_capita") || 1, label: "人均公园绿地面积", tip: noteOf(c, "park_green_per_capita") })}
    </div>
    <p class="cv-note">建成区绿化覆盖率、建成区绿地率、人均公园绿地面积出自住房和城乡建设部《中国城市建设统计年鉴2025》表1-1-1（2025 年，本项目这 ${list.length} 座城市同一把尺子、同一时点）：覆盖率＝建成区绿化覆盖面积÷建成区面积，绿地率＝建成区绿地面积÷建成区面积，人均公园绿地面积＝公园绿地面积÷（**城区人口＋城区暂住人口**）——**分母是城区人口，不是全市常住人口**，不与上面那些「人均」同族、不参与名次；北京市这三项是「该市调查面积内数据」。</p>
    <p class="cv-note">条形的长短是这座城市在 ${list.length} 个城市里的相对位置（同一指标的最大值为满格），不是全国占比。</p>
  </section>`;
}

// --- 城市对比 ----------------------------------------------------------------------------------------------------
const CMP_COLS = [
  ["人口", "population"], ["地区生产总值", "gdp"], ["人均 GDP", "gdp_per_capita"],
  ["第二产业", "gdp_secondary"], ["有效发明专利", "patents"], ["普通高校", "universities"],
  ["粮食产量", "grain_output"], ["港口吞吐量", "port_throughput"], ["铁路里程", "railway_km"],
];

function compareTable(m) {
  const rows = [m.city, ...(m.peers || [])];
  const maxes = CMP_COLS.map(([, key]) => maxOf(m.cityList, key) || 1);
  return `<div class="cv-cmp-scroll"><div class="cv-cmp cn" role="table" aria-label="${esc(m.city.name)} 与同类城市的对比">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">城市</span>${
      CMP_COLS.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0
        ? `<b class="cv-cmp-n">${esc(c.name)}</b>`
        : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="打开${esc(c.full || c.name)}">${esc(c.name)}</button>`}
        <small>${esc((c.states || []).join("·"))}</small></span>
      ${CMP_COLS.map(([, key], j) => {
        const v = valOf(c, key);
        const col = k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? MISSING : cnValue(v, metricUnit(key))}</em>${
          bar(v == null ? 0 : v / maxes[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div></div>`;
}

function compare(m) {
  const peers = m.peers || [];
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}城市对比</h3>
    <p class="cv-lead">${peers.length
      ? `下面是常住人口最接近的 ${peers.length} 个城市。点一个城市名可以直接打开它。`
      : "没有可对比的同类城市。"}</p>
    ${peers.length ? `<div data-compare>${compareTable(m)}</div>` : `<p class="muted cv-note">当前数据不足，无法进行可靠判断。</p>`}
  </section>`;
}

// --- footer ------------------------------------------------------------------------------------------------------
function footer(m) {
  const c = m.city;
  const recs = Object.values(c.metrics || {});
  const years = [...new Set(recs.map((r) => r.year).filter(Boolean))].sort();
  const sources = [...new Set(recs.map((r) => r.source).filter(Boolean))];
  return `<div class="cv-foot">数据来源：${sources.length
    ? `${sources.length} 个来源（各省市的《国民经济和社会发展统计公报》等）`
    : "尚未标注来源"}；统计年份：${years.length ? years.join("、") + " 年" : "未标注"}。
    缺失的指标显示「未获取」，没有用估算值补齐。排名在 ${m.cityList.length} 个城市之间比较。
    <a href="#" data-pedia>文明属性 ›</a></div>`;
}

// --- render ------------------------------------------------------------------------------------------------------
export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + overview(m) + economy(m) + industry(m) + feature(m) + transport(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelectorAll("[data-pedia]").forEach((b) => (b.onclick = (e) => { e.preventDefault(); h.onPedia(); }));

  // 对比表里的城市：点了就打开它。
  el.querySelector("[data-compare]")?.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // 分区标签：点了滚到那一节；滚动时标签跟着走。
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();
}

export { economy, goToSection, industry, transport };

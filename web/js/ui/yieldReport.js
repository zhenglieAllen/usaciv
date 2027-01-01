// Top-bar reports: click a national stat (population, a yield, unemployment) for a Civ-style dropdown with its
// definition, what makes it up, and state / metro leaderboards.
//
// The first half is pure data (statDefs, buildReport): plain objects from nation.json, states.json, cities.json and
// lenses.json, no DOM, so it is easy to check from the console (`window.__app.reports`). The second half renders.
import { cnValue, esc, int, pct, pctRaw } from "../format.js";
import { icon, glyph } from "./icon.js";

const TOP = 8;
const GDP_ROWS = 8; // industries shown before "Show all"
// A related map lens for some reports (shown only when lenses.json has it). These are related measures, not the
// report's own total, and the button says so. The lens ids are the ones pipeline/config/civ_mapping.json defines.
const LENS_FOR = {
  population: "population",
  gold: "gdp",
  production: "industry",
  science: "science",
  campus: "universities",
  culture: "culture",
  tourism: "tourism",
  food: "agriculture",
  energy: "energy",
  trade: "ports",
  connectivity: "railway",
  ecology: "forest",
  unemployment: "urbanization",
};
// The advisor dashboard (ext/advisors) that explores each report further; `industry` preselects the Economy
// advisor's specialisation ranking. Buttons show only when the advisors extension is installed.
const ADVISOR_FOR = {
  population: [{ id: "people", label: "人口顾问" }],
  gold: [{ id: "economy", label: "经济顾问" }],
  food: [{ id: "agriculture", label: "农业顾问" }, { id: "economy", label: "经济顾问（农业）", industry: "agriculture" }],
  production: [{ id: "industry", label: "工业顾问" }, { id: "energy", label: "能源顾问" }],
  science: [{ id: "science", label: "科技顾问" }],
  culture: [{ id: "economy", label: "经济顾问（文旅）", industry: "arts" }],
  energy: [{ id: "energy", label: "能源顾问" }],
  tourism: [{ id: "culture", label: "文旅顾问" }],
  trade: [{ id: "transport", label: "交通顾问" }],
  connectivity: [{ id: "transport", label: "交通顾问" }],
  campus: [{ id: "science", label: "科技顾问" }],
  unemployment: [{ id: "people", label: "人口顾问" }],
};
const advisorApp = () => (typeof window !== "undefined" && window.__app?.hasMode?.("advisor") ? window.__app : null);

const fin = Number.isFinite;
const ratio = (a, b) => (fin(a) && fin(b) && b > 0 ? a / b : null);

// Counts to three significant figures (leaderboards: 1.12M vs 1.11M rather than 1.1M twice).
export function count3(n) {
  if (!fin(n)) return "–";
  const a = Math.abs(n);
  const sig = (d, unit) => (n / d).toFixed(a / d >= 100 ? 0 : a / d >= 10 ? 1 : 2) + unit;
  if (a >= 1e12) return sig(1e12, "亿亿");
  if (a >= 1e9) return sig(1e9, "亿");
  if (a >= 1e6) return sig(1e6, "万");
  if (a >= 1e4) return sig(1e3, "万");
  return int(n);
}

// Formats a value of a stat. The Chinese figures are already in their canonical unit
// (万人, 亿元, …), so they are only laid out — never abbreviated a second time.
export function fmtStat(def, v) {
  if (!fin(v)) return "–";
  return cnValue(v, def.unitLabel || def.unit);
}

// Every top-bar stat in display order: population, the yields from nation.json, unemployment.
export function statDefs(nation) {
  const n = nation?.nation || {};
  // Only the attributes that exist at the national level (民生, 城市特色 are city
  // attributes), and not the population — it is already the first stat of the bar.
  const yields = (nation?.yields || []).filter((y) => y.national !== false && y.key !== "population").map((y) => ({
    key: y.key,
    label: y.label,
    name: y.key === "gold" ? "地区生产总值（GDP）" : y.label,
    color: y.color,
    yield: y,
    unit: y.unit,
    unitLabel: y.unit_label,
    description: y.description || "",
    // 来源写真实的出处：全国统计公报或部委公报的那一句说明（没有记录时才退回年份）。
    source: n.records?.[y.metric]?.source || nation.vintage || "",
    value: y.key === "gold" ? n.gdp ?? n.yields?.gold ?? null : n.yields?.[y.key] ?? null,
  }));
  return [
    {
      key: "population", label: "人口", name: "人口", color: "#e8dcc0", iconId: "pop", emoji: "👥", unit: "万人",
      unitLabel: "万人",
      description: "常住人口（统计公报）。", source: n.records?.population?.source || nation?.vintage || "", value: n.population ?? null,
    },
    ...yields,
    {
      key: "unemployment", label: "失业率", name: "城镇调查失业率", color: "#e8dcc0", iconId: "unemployment", emoji: "😐",
      unit: "%", unitLabel: "%",
      description: "城镇调查失业率（统计公报）。", source: n.records?.unemployment?.source || nation?.vintage || "", value: n.unemployment ?? null,
    },
  ];
}

const industryLabel = (nation, k, gdp = false) => {
  const full = (gdp ? nation.gdp_industries?.[k] : null) || nation.industries?.[k] || k;
  return { label: full.replace(/\s*\(.*\)\s*$/, ""), full };
};

// Areas the leaderboards rank: the provinces (index into states.json = world.json states) and the cities.
function areas(states, cities) {
  const st = (Array.isArray(states) ? states : [])
    .map((o, i) => (o ? { kind: "state", ref: i, name: o.name || o.abbr || "?", sub: o.abbr || "", o } : null))
    .filter(Boolean);
  const provName = new Map(st.map((r) => [String(r.o.code ?? r.o.fips ?? ""), r.o.name]));
  // 中国的首批城市都是地级及以上的行政区，没有美国「都市区 / 非都市区」之分，
  // 所以每个城市都进入排行榜；副标题是它所属的省级行政区。
  const metros = (Array.isArray(cities) ? cities : [])
    .filter((c) => c && c.id != null)
    .map((c) => ({
      kind: "city",
      ref: c.id,
      name: c.name,
      sub: provName.get(String(c.province ?? "")) || (c.states || []).join("–"),
      o: c,
    }));
  return { st, metros };
}

// Top TOP rows by valueOf(o); null values are skipped. opts: {asc, min (population), fmt, exact (full-precision
// text for the row's tooltip), subOf}
function rank(list, valueOf, { asc = false, min = 0, fmt = count3, exact = int, subOf = null } = {}) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => (asc ? a.v - b.v : b.v - a.v))
    .slice(0, TOP)
    .map(({ r, v }, i) => ({ rank: i + 1, kind: r.kind, ref: r.ref, name: r.name, sub: subOf ? subOf(r.o) : r.sub, value: v, text: fmt(v), exact: exact ? exact(v) : "" }));
}

// What the provincial rankings cover. states.json holds the 31 mainland provinces and municipalities the map
// draws. The national figure comes from the national statistical bulletin, whose caliber is not exactly the sum
// of the 31 (it also counts the active armed forces), so the gap is stated rather than hidden.
function stateScope(n, st) {
  const label = "省级行政区";
  if (!st.length) return { label, note: "", popNote: "" };
  const sum = st.reduce((a, r) => a + (fin(r.o.population) ? r.o.population : 0), 0);
  const gap = fin(n.population) && n.population > 0 ? (n.population - sum) / n.population : 0;
  const scopeNote = `排名覆盖地图上绘制的 ${st.length} 个省级行政区。`;
  if (Math.abs(gap) < 0.0005) return { label, note: scopeNote, popNote: "" };
  const sign = gap > 0 ? "多" : "少";
  return {
    label,
    inMap: "已绘制的省级行政区",
    note: scopeNote,
    popNote: `它们的常住人口合计与全国公报相差 ${pct(Math.abs(gap), 2)}（全国公报口径${sign}了非省级单位）。`,
  };
}

// Sorted [{r, v}] of every area with a value (for extremes and medians).
function sorted(list, valueOf, min = 0) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => b.v - a.v);
}

/**
 * The report for one stat, as plain data:
 * {key, def, total, totalText, context: [str], definition, source,
 *  breakdown: {title, note, groups: [{title, rows: [{label, full, iconId, emoji, value, text, sub, tone, strong}]}],
 *              collapseAfter} | null,
 *  boards: {note, modes: [{id, label, hint, states: [row], metros: [row]}]},   row: {rank, kind, ref, name, sub, value, text}
 *  lens: {id, name} | null}
 */
export function buildReport(key, { nation, states, cities, lenses, lensVintage } = {}) {
  const def = statDefs(nation).find((d) => d.key === key);
  if (!def) return null;
  const n = nation.nation || {};
  const { st, metros } = areas(states, cities);
  const scope = stateScope(n, st);
  const fmt = (v) => fmtStat(def, v);
  const rep = {
    key, def, total: def.value, totalText: fmt(def.value), context: [], definition: def.description, source: def.source,
    breakdown: null, boards: { note: "", statesNote: scope.note, modes: [] }, lens: null, scope,
  };
  const lensId = LENS_FOR[key];
  const lens = lensId && Array.isArray(lenses) ? lenses.find((l) => l.id === lensId) : null;
  if (lens) {
    const vintage = lens.source && /^acs/i.test(lens.source) && typeof lensVintage === "string" ? lensVintage : "";
    rep.lens = { id: lens.id, name: lens.name || lens.id, unit: lens.unit || "", vintage };
  }

  // 来源写真实的出处：全国统计公报或部委公报的出处（nation.json 的 records 里逐条记着）。
  const rec = natRecord(n, key === "population" ? "population" : def.yield?.metric || key);
  if (rec?.source) rep.source = rec.source;

  if (key === "population") reportPopulation(rep, n, st, metros);
  else if (key === "unemployment") reportUnemployment(rep, n, st, metros);
  else if (key === "gold") reportGold(rep, nation, n, st, metros);
  else reportMetric(rep, def, nation, n, st, metros);
  return rep;
}

// ---------------------------------------------------------------------------------------------------------------
// 中国的报告：人口、地区生产总值、城镇调查失业率，以及任何一个 Civilization 属性的通用报告。
//
// 中国的 Civilization 属性是「产量」（亿元、件、万吨、公里…），不是美国的「就业人数」，
// 所以排行榜一律按属性本身排，而不是按从业人口排。

// 属性值的排版。规范单位（亿元、万人…）已经缩放过一次，这里只排版，不再缩写。
function fmtMetric(unit, v) {
  if (!fin(v)) return "–";
  if (unit === "%") return `${Math.round(v * 100) / 100}%`;
  if (unit === "元/人") return `${int(v)} 元/人`;
  return cnValue(v, unit);
}

// 已经是百分数的指标（中国的失业率、城镇化率就是 5.1、67.0 这种写法）不能再乘 100。
// pctRaw 就是干这个的，见 format.js。

// 全国合计里某个统计指标的记录（值、单位、年份、来源）。
const natRecord = (n, key) => (n.records && n.records[key]) || null;

// 省级单位或城市在某项 Civilization 属性上的数值。
const yieldOf = (key) => (o) => o?.yields?.[key] ?? null;

// 三次产业的中文名。
const INDUSTRY_CN = { gdp_primary: "第一产业", gdp_secondary: "第二产业", gdp_tertiary: "第三产业" };

function reportPopulation(rep, n, st, metros) {
  const rec = natRecord(n, "population");
  const unit = rec?.unit || "万人";
  const year = rec?.year ?? null;
  rep.context.push(`全国常住人口 ${fmtMetric(unit, n.population)}${year ? `（${year} 年）` : ""}`);
  const urb = natRecord(n, "urbanization_rate");
  if (urb?.value != null) rep.context.push(`常住人口城镇化率 ${pctRaw(urb.value, 2)}`);
  if (fin(n.employed)) rep.context.push(`全国就业人员 ${fmtMetric("万人", n.employed)}`);
  if (rep.scope.popNote) rep.context.push(rep.scope.popNote);

  const pop = (o) => o.population ?? null;
  const fmt = (v) => fmtMetric(unit, v);
  const rows = sorted(st, pop).slice(0, GDP_ROWS).map((x) => {
    const s = ratio(x.v, n.population);
    return { label: x.r.name, value: x.v, text: fmt(x.v), sub: s != null ? `占全国 ${pct(s)}` : "" };
  });
  if (rows.length) rep.breakdown = { title: "人口最多的省级行政区", note: rep.scope.note, groups: [{ rows }] };

  const share = (o) => ratio(pop(o), n.population);
  rep.boards.modes = [
    { id: "abs", label: "总量最大", states: rank(st, pop, { fmt, exact: fmt }), metros: rank(metros, pop, { fmt, exact: fmt }) },
    {
      id: "rel", label: "占全国比重", hint: "该省级行政区（城市）人口占全国人口的比重。",
      states: rank(st, share, { fmt: (v) => pct(v), exact: (v) => pct(v, 2) }),
      metros: rank(metros, share, { fmt: (v) => pct(v), exact: (v) => pct(v, 2) }),
    },
  ];
}

function reportUnemployment(rep, n, st, metros) {
  const rec = natRecord(n, "unemployment");
  if (rec?.value != null) rep.context.push(`全国城镇调查失业率 ${pctRaw(rec.value, 2)}${rec.year ? `（${rec.year} 年）` : ""}`);
  const u = (o) => o.unemployment;
  const ss = sorted(st, u);
  if (!ss.length) {
    // 没有分省数据就不排：空排行榜比编一个数字诚实。
    rep.context.push("尚未获取分省城镇调查失业率数据，暂无省级排行榜。");
    rep.boards.modes = [];
    return;
  }
  if (ss.length >= 2) rep.context.push(`${rep.scope.inMap || rep.scope.label}的失业率从 ${pctRaw(ss.at(-1).v, 2)} 到 ${pctRaw(ss[0].v, 2)}`);

  const tone = (v) => (!fin(n.unemployment) || Math.abs(v / n.unemployment - 1) < 0.03 ? null : v > n.unemployment ? "bad" : "good");
  const row = (label, x) => ({ label: `${label}：${x.r.name}`, sub: x.r.kind === "city" ? x.r.sub : "", value: x.v, text: pctRaw(x.v, 2), tone: tone(x.v) });
  const spread = (list) => (list.length >= 3 ? [row("最高", list[0]), row("中位数", list[Math.floor(list.length / 2)]), row("最低", list.at(-1))] : []);
  const groups = [];
  if (fin(n.unemployment)) groups.push({ rows: [{ label: "全国", value: n.unemployment, text: pctRaw(n.unemployment, 2), strong: true }] });
  const sRows = spread(ss), mRows = spread(sorted(metros, u));
  if (sRows.length) groups.push({ title: rep.scope.label, rows: sRows });
  if (mRows.length) groups.push({ title: "城市", rows: mRows });
  if (groups.length) rep.breakdown = { title: "分布", note: rep.scope.note, groups };

  const hint = `城市为首批 ${metros.length} 个城市。`;
  const o = { fmt: (v) => pctRaw(v, 2), exact: (v) => pctRaw(v, 2) };
  rep.boards.modes = [
    { id: "abs", label: "最高", hint, states: rank(st, u, o), metros: rank(metros, u, o) },
    { id: "rel", label: "最低", hint, states: rank(st, u, { ...o, asc: true }), metros: rank(metros, u, { ...o, asc: true }) },
  ];
}

function reportGold(rep, nation, n, st, metros) {
  const gdp = (o) => o.gdp ?? o.yields?.gold ?? null;
  // 人均地区生产总值有两把尺子：各省用《中国统计年鉴2026》表3-9 的分省值
  // （2025 年，31 个省同一时点、同一口径——地图上「人均 GDP」图层画的就是
  // 它），各城市用本市公报公布的那个数。没有的一律不列：这里**不**拿「地区
  // 生产总值 ÷ 常住人口」在浏览器里换算——那是年末人口这把尺子，与公报按年
  // 平均人口算的人均不是一回事，混进同一张排名表里是假的。
  const perCap = (o) => {
    const v = o.metrics?.gdp_per_capita_yearbook?.value ?? o.gdp_per_capita;
    return fin(v) ? v : null;
  };
  // 全国那一格用同一把尺子：表3-9 是分地区表、没有全国那一行，全国值取国家
  // 统计局 2024 年公报公布的全国人均地区生产总值。也不在这里用全国 GDP ÷
  // 全国人口换算。
  const natPc = n.records?.gdp_per_capita_yearbook ?? null;
  const pp = fin(natPc?.value) ? natPc.value : fin(n.gdp_per_capita) ? n.gdp_per_capita : null;
  const ppYear = fin(natPc?.value) ? natPc.year : n.gdp_year;
  if (pp != null) {
    rep.context.push(
      `人均地区生产总值 ${int(pp)} 元/人${ppYear ? `（${ppYear} 年，全国口径取国家统计局该年公报）` : ""}`
    );
  }
  rep.context.push("按当年价（现价）计算。");

  const rows = Object.entries(n.gdp_by_industry || {})
    .filter(([, v]) => fin(v))
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => {
      const label = INDUSTRY_CN[k] || industryLabel(nation, k, true).label;
      const s = ratio(v, rep.total);
      return { label, full: label, value: v, text: cnValue(v, "亿元"), sub: s != null ? `占 ${pct(s)}` : "" };
    });
  if (rows.length) {
    rep.breakdown = {
      title: "三次产业增加值",
      note: `单位：亿元；占比按全国地区生产总值 ${cnValue(rep.total, "亿元")} 计算。`,
      groups: [{ rows }],
    };
  }

  const fmtGdp = (v) => cnValue(v, "亿元");
  const fmtCap = (v) => fmtMetric("元/人", v);
  rep.boards.modes = [
    { id: "abs", label: "总量最大", states: rank(st, gdp, { fmt: fmtGdp, exact: fmtGdp }), metros: rank(metros, gdp, { fmt: fmtGdp, exact: fmtGdp }) },
    {
      id: "rel", label: "人均最高",
      hint: "各省用《中国统计年鉴2026》表3-9 的人均地区生产总值（2025 年，31 个省同一把尺子），各城市用本市公报公布的那个数；没有公布的一律不列，不拿「地区生产总值 ÷ 常住人口」换算。",
      states: rank(st, perCap, { fmt: fmtCap, exact: fmtCap }), metros: rank(metros, perCap, { fmt: fmtCap, exact: fmtCap }),
    },
  ];
}

/**
 * 任何一个 Civilization 属性的通用报告：全国合计、各省级行政区与城市的数值和排名。
 *
 * 属性之间的单位不同（亿元、件、万吨、公里、%…），所以每个属性用自己的排版方式，
 * 不共用一套单位；百分数属性（森林覆盖率）没有「占全国比重」可言——一个比例加上另一个
 * 比例没有意义——这种属性只排总量。
 */
function reportMetric(rep, def, nation, n, st, metros) {
  const key = def.key;
  const unit = def.unitLabel || def.unit || "";
  const metric = def.yield?.metric || key;
  const rec = natRecord(n, metric);
  const total = rec?.value ?? rep.total;
  const year = rec?.year ?? null;
  const fmt = (v) => fmtMetric(unit, v);
  if (fin(total)) rep.context.push(`全国合计 ${fmt(total)}${year ? `（${year} 年）` : ""}`);
  else rep.context.push("尚未获取全国合计数据；下面列出的是各省级行政区与城市自身的数值。");

  const y = yieldOf(key);
  const rows = sorted(st, y).slice(0, GDP_ROWS).map((x) => {
    // 百分比指标没有「占全国多少」这回事：一个比例加另一个比例没有意义。
    const s = unit === "%" ? null : ratio(x.v, total);
    return { label: x.r.name, value: x.v, text: fmt(x.v), sub: s != null ? `占全国 ${pct(s)}` : "" };
  });
  if (rows.length) rep.breakdown = { title: `${def.label}最高的省级行政区`, note: rep.scope.note, groups: [{ rows }] };

  const modes = [
    { id: "abs", label: "总量最大", states: rank(st, y, { fmt, exact: fmt }), metros: rank(metros, y, { fmt, exact: fmt }) },
  ];
  if (unit !== "%" && fin(total)) {
    const share = (o) => ratio(y(o), total);
    modes.push({
      id: "rel", label: "占全国比重", hint: "该省级行政区（城市）占全国合计的比重。",
      states: rank(st, share, { fmt: (v) => pct(v), exact: (v) => pct(v, 2) }),
      metros: rank(metros, share, { fmt: (v) => pct(v), exact: (v) => pct(v, 2) }),
    });
  }
  rep.boards.modes = modes;
}

// ---------------------------------------------------------------------------------------------------------------
// DOM

const defIcon = (def, size) => (def.yield ? glyph(def.yield, size) : icon(def.iconId, def.emoji, { size }));

function barsHtml(bd, expanded) {
  const all = bd.groups.flatMap((g) => g.rows);
  const max = Math.max(0, ...all.map((r) => Math.abs(r.value)));
  let shown = 0;
  const limit = bd.collapseAfter && !expanded ? bd.collapseAfter : Infinity;
  const groups = bd.groups
    .map((g) => {
      const rows = g.rows
        .filter(() => shown++ < limit)
        .map((r) => {
          const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
          const ic = r.iconId || r.emoji ? `<span class="yr-bic" aria-hidden="true">${icon(r.iconId, r.emoji, { size: 15 })}</span>` : "";
          const tip = [r.full || r.label, r.sub, r.text].filter(Boolean).join(" · ");
          return `<div class="yr-bar${r.strong ? " strong" : ""}${ic ? "" : " noic"}" title="${esc(tip)}">
            ${ic}<span class="yr-bl">${esc(r.label)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
            <span class="yr-bv${r.tone ? " " + r.tone : ""}">${esc(r.text)}</span>
            <span class="yr-track"><i class="${r.tone || ""}" style="width:${w.toFixed(1)}%"></i></span></div>`;
        })
        .join("");
      if (!rows) return "";
      return `${g.title ? `<h4>${esc(g.title)}</h4>` : ""}${rows}`;
    })
    .join("");
  const more = bd.collapseAfter && all.length > bd.collapseAfter
    ? `<button class="yr-more" data-more aria-expanded="${expanded}">${expanded ? "收起" : `显示全部 ${all.length} 项`}</button>` : "";
  return groups + more;
}

function boardHtml(rows) {
  if (!rows?.length) return `<p class="muted yr-empty">暂无数据。</p>`;
  const max = Math.max(0, ...rows.map((r) => Math.abs(r.value)));
  return `<ol class="yr-list">${rows
    .map((r) => {
      const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
      const tip = `打开 ${r.name}${r.exact && r.exact !== r.text ? `（${r.exact}）` : ""}`;
      return `<li><button class="yr-row" data-kind="${r.kind}" data-ref="${esc(r.ref)}" title="${esc(tip)}">
        <span class="yr-rk">${r.rank}</span>
        <span class="yr-nm">${esc(r.name)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
        <span class="yr-v">${esc(r.text)}</span>
        <span class="yr-track"><i style="width:${w.toFixed(1)}%"></i></span></button></li>`;
    })
    .join("")}</ol>`;
}

/**
 * Wire the top-bar buttons (rendered by topbar.js with data-report="<key>") to the dropdown #yield-report.
 * opts: {nation, states, cities, lenses (array), lensVintage, onState(index), onCity(city), onLens(lensId)}
 */
export function initYieldReports(opts) {
  const bar = document.getElementById("yields");
  const pop = document.getElementById("yield-report");
  const none = { open() {}, close() {}, toggle() {}, get isOpen() { return false; }, build: () => null };
  if (!bar || !pop) return none;
  const data = { nation: opts.nation, states: opts.states, cities: opts.cities, lenses: opts.lenses, lensVintage: opts.lensVintage };
  const cityById = new Map((opts.cities || []).map((c) => [String(c.id), c]));
  const cache = new Map();
  const build = (key) => {
    if (!cache.has(key)) cache.set(key, buildReport(key, data));
    return cache.get(key);
  };
  let current = null; // {key, btn, rep}
  let tab = opts.states?.length ? "states" : "metros"; // remembered across reports
  let mode = "abs";
  let expanded = false;

  const buttons = () => [...bar.querySelectorAll("[data-report]")];
  const isMobile = () => matchMedia("(max-width: 700px)").matches;

  function position() {
    if (!current) return;
    const top = document.getElementById("topbar")?.getBoundingClientRect().bottom ?? 40;
    pop.style.top = Math.round(top) + (isMobile() ? 0 : 6) + "px";
    if (isMobile()) {
      pop.style.left = "";
      return;
    }
    const r = current.btn.getBoundingClientRect();
    const w = pop.offsetWidth || 440;
    const left = Math.max(8, Math.min(innerWidth - w - 8, r.left - 14));
    pop.style.left = Math.round(left) + "px";
  }

  function render() {
    const { rep } = current;
    const def = rep.def;
    const modes = rep.boards.modes;
    if (!modes.some((m) => m.id === mode)) mode = modes[0]?.id || "abs";
    const m = modes.find((x) => x.id === mode);
    const hasStates = modes.some((x) => x.states.length), hasMetros = modes.some((x) => x.metros.length);
    if (tab === "states" && !hasStates && hasMetros) tab = "metros";
    pop.style.setProperty("--yc", def.color || "var(--gold-bright)");
    pop.innerHTML = `
      <div class="yr-head">
        <span class="yr-ic" style="color:${esc(def.color)}">${defIcon(def, 26)}</span>
        <div class="yr-titles"><div class="yr-kind">全国报告</div><h2 id="yr-title">${esc(def.name)}</h2></div>
        <button class="icon-btn yr-close" aria-label="关闭报告（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 12 })}</button>
      </div>
      <div class="yr-total"><b style="color:${esc(def.color)}">${esc(rep.totalText)}</b>
        ${rep.context.length ? `<ul class="yr-ctx">${rep.context.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}</div>
      ${rep.definition ? `<p class="yr-def">${esc(rep.definition)}</p>` : ""}
      ${rep.source ? `<div class="yr-src">来源：${esc(rep.source)}</div>` : ""}
      ${rep.breakdown ? `<section class="yr-sec"><h3>${esc(rep.breakdown.title)}</h3>
        ${rep.breakdown.note ? `<p class="yr-note">${esc(rep.breakdown.note)}</p>` : ""}
        <div class="yr-bars">${barsHtml(rep.breakdown, expanded)}</div></section>` : ""}
      ${modes.length ? `<section class="yr-sec"><h3>排行榜</h3>
        <div class="yr-controls">
          <div class="yr-tabs" role="tablist" aria-label="排名范围">
            <button role="tab" id="yr-tab-states" data-tab="states" aria-controls="yr-board" aria-selected="${tab === "states"}" tabindex="${tab === "states" ? 0 : -1}" ${hasStates ? "" : "disabled"}>省级行政区</button>
            <button role="tab" id="yr-tab-metros" data-tab="metros" aria-controls="yr-board" aria-selected="${tab === "metros"}" tabindex="${tab === "metros" ? 0 : -1}" ${hasMetros ? "" : "disabled"}>城市</button>
          </div>
          ${modes.length > 1 ? `<div class="yr-modes" role="group" aria-label="排名方式">${modes
            .map((x) => `<button data-mode="${x.id}" aria-pressed="${x.id === mode}">${esc(x.label)}</button>`).join("")}</div>` : ""}
        </div>
        <p class="yr-note yr-hint">${esc(hintText(m))}</p>
        <div id="yr-board" role="tabpanel" aria-labelledby="yr-tab-${tab}">${boardHtml(m?.[tab])}</div></section>` : ""}
      ${rep.lens ? `<div class="yr-foot"><p class="yr-note yr-lens-note">在地图上按相关指标着色：${esc(rep.lens.name)}${rep.lens.unit ? `（${esc(rep.lens.unit)}）` : ""}${rep.lens.vintage ? `（${esc(rep.lens.vintage)} 年）` : ""}。</p>
        <button class="btn yr-lens" data-lens="${esc(rep.lens.id)}">${icon("layers", "🗺️", { size: 14 })}相关地图图层：${esc(rep.lens.name)}</button></div>` : ""}
      ${advisorButtons(rep.key)}`;
  }

  // "Open advisor" buttons (ext/advisors): a full dashboard on the report's subject.
  function advisorButtons(key) {
    const list = advisorApp() ? ADVISOR_FOR[key] || [] : [];
    if (!list.length) return "";
    return `<div class="yr-foot yr-adv">${list.map((a) => `<button class="btn yr-advisor" data-advisor="${esc(a.id)}"${a.industry ? ` data-industry="${esc(a.industry)}"` : ""}
      title="打开「${esc(a.label.replace(/ \(.*\)$/, ""))}」顾问：图表、表格与地图联动">${icon("g-people", "👥", { size: 14 })}打开顾问：${esc(a.label)}</button>`).join("")}</div>`;
  }

  // The ranking's hint, plus (on the States tab) which states are ranked.
  function hintText(m) {
    const parts = [m?.hint || ""];
    if (tab === "states" && current.rep.boards.statesNote) parts.push(current.rep.boards.statesNote);
    return parts.filter(Boolean).join(" ");
  }

  // Re-render the leaderboard only (keeps focus on the control that changed it).
  function renderBoard() {
    const m = current.rep.boards.modes.find((x) => x.id === mode);
    pop.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    pop.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    const hint = pop.querySelector(".yr-hint");
    if (hint) hint.textContent = hintText(m);
    const board = pop.querySelector("#yr-board");
    if (board) {
      board.setAttribute("aria-labelledby", `yr-tab-${tab}`);
      board.innerHTML = boardHtml(m?.[tab]);
    }
  }

  function open(key, btn) {
    const rep = build(key);
    if (!rep) return;
    if (current && current.btn !== btn) current.btn.setAttribute("aria-expanded", "false");
    if (!current || current.key !== key) {
      expanded = false;
      mode = "abs"; // each report opens on its main ranking; the States / Metros tab is remembered
    }
    current = { key, btn, rep };
    for (const b of buttons()) b.classList.toggle("open", b === btn);
    btn.setAttribute("aria-expanded", "true");
    pop.setAttribute("aria-labelledby", "yr-title");
    render();
    pop.hidden = false;
    pop.scrollTop = 0;
    position();
    // Keep the anchor visible when the bar has scrolled (narrow screens).
    btn.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    pop.focus({ preventScroll: true });
  }

  function close(restoreFocus = true) {
    if (!current) return;
    const { btn } = current;
    btn.setAttribute("aria-expanded", "false");
    btn.classList.remove("open");
    current = null;
    pop.hidden = true;
    pop.innerHTML = "";
    if (restoreFocus && document.contains(btn)) btn.focus();
  }

  bar.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-report]");
    if (!btn) return;
    if (current?.btn === btn) close();
    else open(btn.dataset.report, btn);
  });

  pop.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t || !current) return;
    if (t.classList.contains("yr-close")) return close();
    if (t.dataset.tab) {
      tab = t.dataset.tab;
      return renderBoard();
    }
    if (t.dataset.mode) {
      mode = t.dataset.mode;
      return renderBoard();
    }
    if (t.hasAttribute("data-more")) {
      expanded = !expanded;
      const bars = pop.querySelector(".yr-bars");
      if (bars) bars.innerHTML = barsHtml(current.rep.breakdown, expanded);
      pop.querySelector("[data-more]")?.focus();
      return;
    }
    if (t.dataset.advisor) {
      const app = advisorApp();
      const params = { id: t.dataset.advisor, ...(t.dataset.industry ? { industry: t.dataset.industry } : {}) };
      close(false);
      return app?.setMode("advisor", params);
    }
    if (t.dataset.lens) {
      const id = t.dataset.lens;
      close();
      return opts.onLens?.(id);
    }
    if (t.dataset.kind === "state") {
      close(false);
      return opts.onState?.(Number(t.dataset.ref));
    }
    if (t.dataset.kind === "city") {
      const city = cityById.get(t.dataset.ref);
      if (!city) return close();
      close(false);
      return opts.onCity?.(city);
    }
  });

  // The report is a non-modal popover that logically follows its stat button: Shift+Tab from its first control
  // goes back to the button, Tab past its last control closes it and moves on to whatever follows the button.
  const FOCUSABLE = "button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
  const visible = (el) => el.getClientRects().length > 0 && !el.closest("[hidden]");
  pop.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey || !current) return;
    const inside = [...pop.querySelectorAll(FOCUSABLE)].filter(visible);
    const first = inside[0], last = inside.at(-1);
    if (e.shiftKey && (e.target === pop || e.target === first)) {
      e.preventDefault();
      current.btn.focus();
    } else if (!e.shiftKey && (e.target === last || !inside.length)) {
      const all = [...document.querySelectorAll(FOCUSABLE)].filter((el) => visible(el) && !pop.contains(el));
      const next = all[all.indexOf(current.btn) + 1];
      e.preventDefault();
      close(!next);
      next?.focus();
    }
  });
  // From the button, Tab goes into the open report rather than to the next stat.
  bar.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || !current || e.target !== current.btn) return;
    const first = [...pop.querySelectorAll(FOCUSABLE)].find(visible);
    if (!first) return;
    e.preventDefault();
    first.focus();
  });
  // Focus moving anywhere else (search via "/" or Cmd+K, the share button, Tab elsewhere) closes the report, so
  // only one popover is ever open.
  document.addEventListener("focusin", (e) => {
    if (current && !pop.contains(e.target) && e.target !== current.btn) close(false);
  });

  // Tabs: arrow keys move between them (WAI-ARIA tabs pattern).
  pop.addEventListener("keydown", (e) => {
    const t = e.target.closest?.("[role=tab]");
    if (!t || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    const tabs = [...pop.querySelectorAll("[role=tab]:not([disabled])")];
    let i = tabs.indexOf(t);
    if (i < 0 || tabs.length < 2) return;
    i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    e.preventDefault();
    tab = tabs[i].dataset.tab;
    renderBoard();
    tabs[i].focus();
  });

  document.addEventListener("pointerdown", (e) => {
    if (current && !pop.contains(e.target) && !e.target.closest?.("[data-report]")) close(false);
  });
  window.addEventListener("resize", position);
  bar.addEventListener("scroll", position, { passive: true });
  document.getElementById("topbar")?.addEventListener("scroll", position, { passive: true });

  return {
    open(key) {
      const btn = buttons().find((b) => b.dataset.report === key);
      if (btn) open(key, btn);
    },
    close,
    toggle(key) {
      if (current?.key === key) close();
      else this.open(key);
    },
    build,
    get isOpen() { return !!current; },
    get key() { return current?.key ?? null; },
  };
}

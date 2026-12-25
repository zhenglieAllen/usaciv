// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, dollars, emph, esc, int, money, pct, pctRaw, plain, yieldCell } from "../format.js";
import { icon, glyph } from "./icon.js";
import { levelBlurb, levelLabel, levelTag, naTag } from "./provenance.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️",
};

const panelEl = () => document.getElementById("city-panel");

// 统计数值：整数不写小数点，小数保留一位；不使用「万/亿」缩写，避免与单位冲突。
const num = (v) => (Number.isInteger(v) ? int(v) : Number(v).toFixed(1));

// 产出属性方块；`ranks`（可选）在下方加上「第 3 / 31 名」。
//
// 排名记录是一个对象 {rank, value, of}：名次在 rank 里，分母 of 是**该指标真正
// 有数据的那些行政区**（没数据的不参与排名），不是行政区总数。原来直接把对象
// 插进模板，页面上就出现了「第 [object Object] / 31」。
export function yieldGrid(nation, yields, ranks = null, rankOf = 0, kind = "省级行政区", notes = null) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const label = y.key === "gold" ? "GDP" : y.label;
      const cell = yieldCell(y, v);
      const unit = cell.unit ? ` <span class="muted">${esc(cell.unit)}</span>` : "";
      const rank = r && typeof r === "object" ? r.rank : r;
      const of = (r && typeof r === "object" ? r.of : null) ?? rankOf;
      // 这一格用的是哪把尺子：构建时算好的句子说了算（城市那一层的发电量
      // 与省那一层不是一把尺子）；没有就退回这个产出自己的说明。
      const title = notes?.[y.key] || `${y.label}${y.key === "gold" ? "（GDP）" : ""}：${y.description || ""}`;
      return `<div class="yield-tile" title="${esc(title)}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${cell.value}${unit}</div>
        <div class="lbl">${esc(label)}</div>
        ${rank != null ? `<div class="rank" title="在 ${of} 个有该数据的${esc(kind)}中的排名（1 为最大）">第 ${rank} / ${of}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ US value" row. higherIsGood: true / false / null (neutral).
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // 与全国值相差 3% 以内视为持平：不显示箭头、不着色（配色用的是同一档）。
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} 全国 ${fmt(nv)}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

// 一个统计指标行：直接读统计记录，带单位与统计年份；未获取的数据显示「未获取」，绝不显示 0。
//
// 数后面挂一枚来源等级的小标记（机器读出 / 人工核对 / 沿用旧值 / 部委口径 /
// 年鉴口径）——标记是构建时算好的，这里只负责显示。这一项没拿到时，把原因
// 写出来：空着不说，读者只能猜。
//
// 空格有两种，分开说：「未获取」是这一项有、我们没拿到数；「不适用」是这一项
// 对这里本来就没有（内陆省份没有主要港口、西藏没有高速铁路）——后者写清楚，
// 免得读者以为是自己没查到数据。
export function metricRow(ic, fallback, label, o, key) {
  const rec = o?.metrics?.[key];
  const v = rec && rec.value != null ? rec.value : null;
  const unit = rec?.unit || "";
  const yr = rec?.year;
  const src = rec?.source || "";
  const gap = o?.gaps?.[key];
  const na = o?.na?.[key];
  const notes = [];
  if (src) notes.push(`来源：${src}`);
  if (rec?.note) notes.push(`原文：${plain(rec.note)}`);
  if (rec?.level) notes.push(`${levelLabel(rec.level)}——${levelBlurb(rec.level)}`);
  if (na) notes.push(plain(na));
  if (gap) notes.push(plain(gap));
  const tip = notes.length ? notes.join("\n") : "尚未获取公开数据";
  let body;
  if (v == null && na) {
    body = `<b class="muted">不适用</b><span class="muted">（${emph(na)}）</span>${naTag()}`;
  } else if (v == null) {
    body = `<b class="muted">未获取</b>${gap ? `<span class="muted">（${emph(gap)}）</span>` : ""}`;
  } else {
    body = `<b>${unit === "%" ? pctRaw(v) : num(v)}${unit && unit !== "%" ? " " + esc(unit) : ""}</b>${
        yr ? ` <span class="muted">（${yr} 年）</span>` : ""}${levelTag(rec?.level)}`;
  }
  const row = `<div class="stat-row" title="${esc(tip)}"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span>${body}</span></div>`;
  // 档案全文（`archive`）：这一格几轮攒下来的完整查证链。
  //
  // ⚠️ **它绝不进 `title`**——`title` 是 DOM 属性，浏览器拿它当悬停提示：
  // 浙江「旅游收入（国内口径）」那一格的档案是 **58,663 字**，进 `title` 就是
  // 五万八千字的悬停提示（2026-12-24 那一轮之八就是为这个拆的栏）。
  // 它进一个折叠区：默认看不见，展开才读得到。
  const archive = rec?.archive;
  if (!archive) return row;
  const chars = String(archive).length;
  return (
    row +
    `<details class="note-archive"><summary>展开完整查证链（${chars.toLocaleString("en-US")} 字）</summary>` +
    `<div class="na-body">${esc(plain(archive))}</div></details>`
  );
}

// 民生与经济：人口、经济总量、人均、收入、公共服务，全部来自统计公报。
export function amenities(o, n) {
  // 医疗床位有两把尺子：各省公报自己报的那个数（口径各省不同），与年鉴表22-6
  // 的分省表（31 个省同一时点、同一口径——地图上「医疗床位」图层画的就是它）。
  // 城市那一层只有前者：那张表只到省级。
  const beds =
    metricRow(null, "🏥", "医疗床位数（公报口径）", o, "hospital_beds") +
    (o?.metrics?.hospital_beds_yearbook
      ? metricRow(null, "🏥", "医疗床位数（年鉴表22-6）", o, "hospital_beds_yearbook")
      : "");
  // 人均地区生产总值也有两把尺子：各省公报自己报的那个数（27 个省有，2025 年；
  // 吉林、黑龙江、上海、山东的公报根本不公布这一项），与《中国统计年鉴2026》
  // 表3-9 的分省值（2025 年，31 个省同一时点、同一口径——地图上「人均 GDP」
  // 图层画的就是它）。城市那一层只有前者：那张表只到省级。
  const perCapita =
    metricRow("l-income", "💵", "人均地区生产总值（公报口径）", o, "gdp_per_capita") +
    (o?.metrics?.gdp_per_capita_yearbook
      ? metricRow("l-income", "💵", "人均地区生产总值（年鉴表3-9）", o, "gdp_per_capita_yearbook")
      : "");
  return [
    metricRow("pop", "👥", "人口", o, "population"),
    metricRow("y-gold", "💰", "地区生产总值", o, "gdp"),
    perCapita,
    metricRow("l-homeownership", "🏠", "居民人均可支配收入", o, "per_capita_income"),
    beds,
    metricRow(null, "📈", "城镇化率", o, "urbanization_rate"),
  ].join("");
}

// Workforce by industry with location quotients vs. the nation ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">暂无行业构成数据。</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const tip = `该行业就业占比是全国占比的 ${lq.toFixed(1)} 倍`;
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${tip}">×${lq.toFixed(1)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${tip}">×${lq.toFixed(1)}</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${compact(v)} · ${pct(share, 0)}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

export const gdpRow = (o) => {
  if (o.gdp == null) return "";
  const unit = o.gdp_unit || "亿元";
  // 人均值只用统计公报公布的那一个数，不在这里换算：公报的人均是按年平均
  // 人口算的，拿年末常住人口除一遍出来的是另一把尺子——与其两把尺子摆在同一行
  // 里（27 个省是公报值、4 个省是算出来的），不如让没公布的那几个省老老实实
  // 写着「未获取」，旁边还附一句为什么。
  const pc = o.gdp_per_capita;
  return `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}地区生产总值${
    o.gdp_year ? `（${o.gdp_year} 年）` : ""}</span><span><b>${int(o.gdp)} ${esc(unit)}</b>${
    pc != null ? `<span class="cmp">人均 ${int(pc)} 元</span>` : ""}</span></div>`;
};

// 人口行：带单位；未获取时写「未获取」，不写 0。
export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} <b>${
    o.population == null ? "未获取" : `${int(o.population)} ${esc(o.population_unit || "万人")}`}</b>${
    o.employed != null ? ` · 就业 ${int(o.employed)} 人` : ""}${extra}</div>`;

/**
 * 县级行政区的方格归属表。
 *
 * 一个方格（边长约 34.6 km）整体记在**它中心所在的县**：所以小县常常一个方格也没有，
 * 大县会把邻县的边缘人口一起算进来。下表的「方格人口」是这些方格的人口合计，
 * **不是统计公报的县人口**——这一点必须写在表里，不能让人误读。
 *
 * counties: [{code, name, parent, cells, pop}]，prefName: (parentCode) => 地级市名
 */
export function countyTable(counties, prefName = () => "", limit = 80) {
  if (!counties || !counties.length) return "";
  const rows = [...counties].sort(
    (a, b) => (b.pop ?? -1) - (a.pop ?? -1) || (b.cells ?? 0) - (a.cells ?? 0) || a.name.localeCompare(b.name, "zh")
  );
  const shown = rows.slice(0, limit);
  const body = shown
    .map((c) => {
      const pref = prefName(c.parent);
      const cells = c.cells ?? 0;
      const pop = c.pop == null ? "—" : `${int(c.pop)} 万人`;
      const title = cells
        ? `方格 ${cells} 个 · 方格人口合计 ${pop}`
        : "没有方格中心落在境内（方格比这个县大）";
      return `<button class="county-row" data-county="${esc(c.code)}" title="${esc(title)}">
        <span class="cr-name">${esc(c.name)}${pref ? `<span class="muted"> · ${esc(pref)}</span>` : ""}</span>
        <span class="cr-pop">${cells ? pop : `<span class="muted">${esc(title)}</span>`}</span>
        <span class="cr-go" aria-hidden="true">${cells ? "›" : ""}</span></button>`;
    })
    .join("");
  const more = rows.length > shown.length ? `<p class="muted">还有 ${rows.length - shown.length} 个县未列出。</p>` : "";
  return `<div class="county-list">${body}</div>${more}
    <p class="muted">方格边长约 34.6 km，一个方格整体记在它中心所在的县，
      所以小县常常一个方格也没有，大县会把邻县的边缘人口算进来。
      「方格人口」是这些方格的人口合计，不是统计公报的县人口。</p>`;
}

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  panel.setAttribute("aria-label", `${spec.kind === "state" ? "省级行政区" : "城市"}：${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="关闭面板（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${spec.kind === "state" ? "省级行政区" : "城市"}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>年鉴 ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}

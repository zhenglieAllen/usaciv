// 中国顾问面板的数据层：把「省级行政区」和「城市」变成统一的行列结构。
//
// 这里没有美国那套 ACS / BEA / QCEW 的字段，只有一张表：中国的 25 个统计指标。
// 每个数字都带着它的单位、统计年份和来源——来源写在 metrics 里，是各省市的
// 《国民经济和社会发展统计公报》原文，不是模型生成的。
//
// row   = {key, name, full, sub, level, ref, v, rec, spec}
//         v   —— {指标: 数值}（没有拿到的指标是 null，不是 0）
//         rec —— {指标: {value, unit, year, source, url, verified}}
//         spec—— 城市/省份特色（由 pipeline/config/specialization.json 的规则算出）
import { fin } from "../core/util.js";

// 指标字典在 web/js/ext/cn/metrics.js：顾问面板和城市详情面板共用一份。
import { INSUFFICIENT, METRICS, METRIC, metricLabel } from "../../cn/metrics.js";

export { INSUFFICIENT, METRICS, METRIC, metricLabel };

export function buildCnData(app) {
  const nation = app.data.nation || {};
  const n = nation.nation || {};
  const provinces = app.data.states || [];
  const cities = app.data.cities || [];
  const w = app.w;
  const owner = w.raw.owner;

  // 全国数字：来自 nation.json 的 records（国家统计局公报口径），不是各省相加。
  const natRecords = n.records || {};

  const rowOf = (raw, extra) => {
    const rec = raw.metrics || {};
    const v = {};
    for (const m of METRICS) v[m.key] = rec[m.key]?.value ?? null;
    return { ...extra, rec, v, spec: raw.specialization || null, raw };
  };

  // --- 省级行政区 -------------------------------------------------------------------------------------------
  const stateCells = new Map();
  for (let i = 0; i < owner.length; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
  }
  const provRows = provinces.map((p, i) =>
    rowOf(p, {
      key: String(p.code ?? p.fips ?? i),
      name: p.short || p.name || String(i),
      full: p.name || p.short || String(i),
      sub: p.name || "",
      level: "provinces",
      ref: i,
    })
  );
  const provLevel = {
    id: "provinces",
    label: "省级行政区",
    noun: "省",
    rows: provRows,
    byKey: new Map(provRows.map((r) => [r.key, r])),
    field: (k) => METRIC.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell) => (cell >= 0 && owner[cell] >= 0 ? provRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  };

  // --- 城市 -----------------------------------------------------------------------------------------------
  const cellCity = new Map();
  const cityRows = cities.map((c) => {
    const row = rowOf(c, {
      key: String(c.id),
      name: c.name || String(c.id),
      full: c.full || c.name || String(c.id),
      sub: (c.states || []).join("–"),
      level: "cities",
      ref: c,
    });
    for (const cell of c.footprint || [c.cell]) if (cell != null) cellCity.set(cell, row);
    if (c.cell != null) cellCity.set(c.cell, row);
    return row;
  });
  const cityLevel = {
    id: "cities",
    label: "城市",
    noun: "城市",
    rows: cityRows,
    byKey: new Map(cityRows.map((r) => [r.key, r])),
    field: (k) => METRIC.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    highlight: (rows) => {
      const cells = new Set();
      for (const r of rows) for (const cell of r.ref.footprint || [r.ref.cell]) cells.add(cell);
      return { cells, cities: new Set(rows.map((r) => r.key)) };
    },
    rowAtCell: (cell) => cellCity.get(cell) || null,
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  };

  const srcTitle = new Map((app.data.sources || []).map((s) => [s.id, s]));

  return {
    app,
    nation,
    nat: n,
    natRecords,
    levels: { provinces: provLevel, cities: cityLevel },
    source: (id) => srcTitle.get(id) || null,
    /** 全国某个指标的数字（带年份和来源）；没有就是 null。 */
    natRecord: (key) => natRecords[key] || null,
  };
}

/** 一行数据的某个指标的完整记录 {value, unit, year, source, url, verified}。 */
export const recordOf = (row, key) => row.rec?.[key] || null;

/** 这个指标在多少行里有数据。 */
export function coverage(rows, key) {
  let n = 0;
  for (const r of rows) if (fin(r.v[key])) n++;
  return { n, of: rows.length };
}

/** 按指标取值排序，取前 n 个（没有数据的不进来）。 */
export function topBy(rows, key, n = 10) {
  return rows
    .filter((r) => fin(r.v[key]))
    .sort((a, b) => b.v[key] - a.v[key])
    .slice(0, n);
}

/**
 * 一句话描述排行榜的头几名，附上数字、年份和来源；没有数据就是 null（调用方决定说什么）。
 * 例：广东（13445 亿元，2024 年，广东省统计局《…统计公报》）
 */
export function describeTop(rows, key, n = 3, { unit } = {}) {
  const list = topBy(rows, key, n);
  if (!list.length) return null;
  const u = unit || METRIC.get(key)?.unit || "";
  return list
    .map((r) => {
      const rec = recordOf(r, key);
      const src = rec?.source ? `，${rec.source}` : "";
      return `${r.full || r.name}（${r.v[key]}${u ? " " + u : ""}${rec?.year ? `，${rec.year} 年` : ""}${src}）`;
    })
    .join("；");
}

/** 地图高亮：把一组行变成 render/overlays.js 认识的 {states|cells, …}。 */
export function cnHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? one.full || one.name : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}

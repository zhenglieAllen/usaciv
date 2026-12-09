// 历年时间轴：同一个指标，这几年各是多少。
//
// 时间轴上的每一个点都是某一份《国民经济和社会发展统计公报》里的某一句话
// （数据是 pipeline/build/history.py 建的，与今年这一批同一套规则读出来）。
// 所以每一个数都带着自己的出处链接——点一下就回到那份公报。
//
// 一个点不叫时间轴：至少两年都有的指标才进这张表。某一年读不出来，那一年
// 就空着，不拿别的年份的数顶上去。

import { cnValue, esc } from "../format.js";

/**
 * 一段时间轴的表格。
 * @param {Record<string, {year: number, value: number, unit?: string, source?: string, url?: string, label?: string}[]>} series
 *        每个指标一个数组，按年份排好。
 * @returns {string} HTML（没有指标时是空串）
 */
export function historyTable(series) {
  const metrics = Object.entries(series || {});
  if (!metrics.length) return "";
  const years = [...new Set(metrics.flatMap(([, pts]) => (pts || []).map((p) => p.year)))]
    .sort((a, b) => a - b);
  const head = years.map((y) => `<th>${y}</th>`).join("");
  const rows = metrics.map(([key, points]) => {
    const pts = points || [];
    const byYear = new Map(pts.map((p) => [p.year, p]));
    const first = pts[0];
    const last = pts[pts.length - 1];
    const lastYear = last?.year;
    // 变化写在最后一年那一格下面——面板窄，另起一列会被挤出屏幕。
    let change = "";
    if (first && last && first.value) {
      const d = (last.value - first.value) / Math.abs(first.value);
      const cls = d > 0.0005 ? "up" : d < -0.0005 ? "down" : "";
      // 比率（城镇化率、失业率）看的是**百分点**的变化：4.5%→4.6% 是
      // 「+0.1 个百分点」，不是「+2.2%」——相对变化会把它讲反。
      const isRate = first.unit === "%" || last.unit === "%";
      const text = isRate
        ? `${last.value - first.value > 0 ? "+" : ""}${(last.value - first.value).toFixed(1)}个百分点`
        : `${d > 0 ? "+" : ""}${(d * 100).toFixed(1)}%`;
      change = `<em class="hist-change ${cls}">${text}</em>`;
    }
    const cells = years.map((y) => {
      const p = byYear.get(y);
      if (!p) return `<td class="muted">—</td>`;
      const text = p.unit === "%" ? `${p.value}%` : cnValue(p.value, p.unit);
      const tip = p.source || p.url || "";
      const inner = p.url
        ? `<a href="${esc(p.url)}" target="_blank" rel="noopener" title="${esc(tip)}">${esc(text)}</a>`
        : esc(text);
      return `<td>${inner}${y === lastYear ? change : ""}</td>`;
    });
    const name = pts[0]?.label || key;
    return `<tr><th scope="row">${esc(name)}</th>${cells.join("")}</tr>`;
  });
  return `<div class="hist"><table class="hist-table"><thead><tr><th>指标</th>${head}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

/**
 * 一个省（或一座城市）的时间轴；没有就返回空串。
 * @param {object|null} history history.json
 * @param {"provinces"|"cities"} scope
 * @param {string} code
 */
export function historyFor(history, scope, code) {
  if (!history) return "";
  const series = history[scope]?.[code];
  return series ? historyTable(series) : "";
}

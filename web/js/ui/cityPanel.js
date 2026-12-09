import { css } from "../color.js";
import { esc } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, amenities, industries, gdpRow, popLine, growthSpan, showPanel, hidePanel } from "./infoPanel.js";
import { historyFor } from "./history.js";

/**
 * ctx: {w, nation, onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The city's states as links to their state panels.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => (i >= 0 && ctx.onState
      ? `<button class="chip" data-state="${i}" title="打开 ${esc(w.raw.states[i].name)}">${esc(abbr)}</button>`
      : `<span class="chip">${esc(abbr)}</span>`))
    .join("");

  const growth = growthSpan(city, n);

  // 历年：这座城市这几年各是多少（history.json 里有两年的数才上）。
  const histHtml = historyFor(ctx.history, "cities", city.id);
  showPanel({
    kind: "city",
    stripe: col,
    title: city.name,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="首都">★</span> ` : ""}${esc(city.name)}`,
    sub: `${esc(city.full || "")}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: popLine(city, growth),
    sections: [
      { title: "文明属性 · 在城市中的排名", html: `<div class="yield-grid">${yieldGrid(nation, city.yields, city.ranks, 0, "城市")}</div>` },
      { title: "民生与经济", html: amenities(city, n) + gdpRow(city) },
      { title: "产业分布 · 就业分布", html: industries(city, nation) },
      histHtml && { title: "历年", html: histHtml },
    ],
    foot: `数据来源：${esc(nation.vintage || "尚未标注统计年份")}${nation.gdp_vintage ? `；GDP：${esc(nation.gdp_vintage)}` : ""}。
      绿色 ×N 表示该行业就业占比是全国占比的 N 倍。`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;

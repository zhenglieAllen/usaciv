// 故事的渲染——纯函数，不碰 DOM（这样能在 node 里直接测）。
//
// 一步说一件事：标题、正文、一张图（可选）、两三个数、涉及哪几个省、这些数
// 出自哪里，以及——点下去地图会做什么。
//
// 最后那一条最要紧：面板不能让人以为地图在干别的事。图层画的不是这一步说的
// 那个指标时（人口图层画的是格子上的人口），必须写出来。

import { esc } from "../../format.js";

/** 一张条形图：名字、条、数。数已经排好序，最大的是第一根。 */
export function figureHtml(figure) {
  if (!figure || !Array.isArray(figure.rows) || !figure.rows.length) return "";
  const max = Math.max(...figure.rows.map((r) => Math.abs(Number(r.value) || 0)));
  const rows = figure.rows
    .map((r) => {
      const v = Number(r.value) || 0;
      const w = max > 0 ? Math.max(2, (Math.abs(v) / max) * 100) : 0;
      return `<div class="st-row${r.highlight ? " on" : ""}">
        <span class="st-row-name">${esc(r.name || "")}</span>
        <span class="st-row-track"><span class="st-row-fill" style="width:${w.toFixed(1)}%"></span></span>
        <span class="st-row-val">${esc(r.text || "")}</span>
      </div>`;
    })
    .join("");
  const note = figure.note ? `<p class="st-fig-note">${esc(figure.note)}</p>` : "";
  return `<figure class="st-fig">
    <figcaption>${esc(figure.title || "")}</figcaption>
    ${rows}${note}
  </figure>`;
}

/** 几个数摆一排。 */
export function statsHtml(stats) {
  if (!Array.isArray(stats) || !stats.length) return "";
  const items = stats
    .filter((s) => s && (s.label || s.name || s.value))
    .map(
      (s) => `<div class="st-stat">
        <span class="st-s-label">${esc(s.label || "")}</span>
        <span class="st-s-name">${esc(s.name || "")}</span>
        <span class="st-s-val">${esc(s.value || "")}${s.unit ? `<i>${esc(s.unit)}</i>` : ""}</span>
      </div>`
    )
    .join("");
  return items ? `<div class="st-stats">${items}</div>` : "";
}

/** 这一步涉及的省。点了就打开那个省的详情。 */
export function focusHtml(step) {
  const codes = step.focus || [];
  const names = step.focus_names || [];
  if (!codes.length) return "";
  const chips = codes
    .map((code, i) => `<button type="button" class="st-chip" data-code="${esc(code)}">${esc(names[i] || code)}</button>`)
    .join("");
  return `<div class="st-focus">${chips}</div>`;
}

/**
 * 面板底部那行字：这一步地图在干什么。
 *
 * 图层画的不是这一步的指标时（比如人口图层画的是格子上的人口），要把这件事
 * 写出来——写「地图按『人口』着色」，读者会以为那就是各省的人口数。
 */
export function actionLine(step) {
  const n = (step.focus || []).length;
  const who = n > 1 ? `点亮 ${n} 个省` : n === 1 ? "点亮这个省" : "";
  if (step.lens) {
    return `地图按「${step.lens_name || step.lens}」着色${who ? "，" + who : ""}`;
  }
  return who ? `只${who}，地图不变` : "地图不变";
}

/** 一步。 */
export function stepHtml(step, { index = 0, total = 1 } = {}) {
  if (!step) return "";
  const stats = statsHtml(step.stats);
  const figure = figureHtml(step.figure);
  const focus = focusHtml(step);
  const note = step.lens_note ? `<p class="st-lens-note">${esc(step.lens_note)}</p>` : "";
  const source = step.source ? `<p class="st-source">${esc(step.source)}</p>` : "";
  return `<article class="st-step" data-id="${esc(step.id || "")}">
    <div class="st-step-head">
      <span class="st-step-no">第 ${index + 1} / ${total} 步</span>
      <h3 class="st-step-title">${esc(step.title || "")}</h3>
    </div>
    <p class="st-text">${esc(step.text || "")}</p>
    ${figure}
    ${stats}
    ${focus}
    ${note}
    <div class="st-act">${esc(actionLine(step))}</div>
    ${source}
  </article>`;
}

/** 顶部：故事标题与导语。 */
export function ledeHtml(story) {
  if (!story) return "";
  return `<div class="st-lede">
    <div class="st-kicker">${esc(story.kicker || "")}</div>
    <h2 class="st-title">${esc(story.title || "")}</h2>
    <p class="st-lede-text">${esc(story.lede || "")}</p>
  </div>`;
}

/** 顶部的故事切换。 */
export function tabsHtml(model, currentId) {
  if (!model.stories.length) return "";
  return model.stories
    .map(
      (s) =>
        `<button type="button" class="st-tab" role="tab" data-story="${esc(s.id)}" aria-selected="${s.id === currentId}">${esc(s.title || s.id)}</button>`
    )
    .join("");
}

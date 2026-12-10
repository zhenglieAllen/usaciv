// 发现卡片的渲染——纯函数，不碰 DOM（这样能在 node 里直接测）。
//
// 一张卡片说一件事：标题、正文、两三个数、涉及哪几个省、点下去会发生什么。
// 最后那一条最要紧：卡片不能让人以为点下去会发生什么它不告诉你的事。

import { esc } from "../../format.js";

/**: 每类发现一个颜色，跟顾问面板那套同一族的暖色。 */
export const KIND_COLORS = {
  extreme: "#e0645e",
  gap: "#d9823b",
  truth: "#4a86d6",
  contrast: "#c25b9a",
};

/**: 一张卡上最多摆几个省的按钮，多的折成「+N」。 */
export const MAX_CHIPS = 6;

/** 卡片底部那行字：点下去会发生什么。 */
export function actionLine(d) {
  const n = (d.focus || []).length;
  const who = n > 1 ? `点亮 ${n} 个省` : n === 1 ? "点亮这个省" : "";
  if (d.lens && !d.borrowed) {
    return `点一下：地图按「${d.lens_name || d.lens}」着色，${who}`;
  }
  if (d.borrowed) {
    // 图层画的不是这个指标——不能让人以为地图上的颜色就是这个数。
    return `该指标没有自己的图层，点一下只${who || "高亮"}`;
  }
  return who ? `点一下：${who}` : "点一下：看详情";
}

function statsHtml(stats) {
  if (!stats || !stats.length) return "";
  const items = stats
    .filter((s) => s.label || s.name || s.value)
    .map(
      (s) => `<div class="dc-stat">
        <span class="dc-s-label">${esc(s.label || "")}</span>
        <span class="dc-s-name">${esc(s.name || "")}</span>
        <span class="dc-s-val">${esc(s.value || "")}${s.unit ? `<i>${esc(s.unit)}</i>` : ""}</span>
      </div>`
    )
    .join("");
  return items ? `<div class="dc-stats">${items}</div>` : "";
}

function focusHtml(d) {
  const codes = d.focus || [];
  const names = d.focus_names || [];
  if (!codes.length) return "";
  const shown = codes.slice(0, MAX_CHIPS);
  const more = codes.length - shown.length;
  const chips = shown
    .map(
      (code, i) =>
        `<button type="button" class="dc-chip" data-code="${esc(code)}" title="看${esc(names[i] || code)}">${esc(names[i] || code)}</button>`
    )
    .join("");
  const rest = more > 0 ? `<span class="dc-more">+${more}</span>` : "";
  return `<div class="dc-focus">${chips}${rest}</div>`;
}

/** 一张卡片。 */
export function cardHtml(d, labelOf = (k) => k) {
  const kind = d.kind || "";
  const color = KIND_COLORS[kind] || "#c9a45c";
  const meta = [];
  if (d.year) meta.push(`<span class="dc-meta">${esc(d.year)} 年</span>`);
  if (typeof d.cover === "number") meta.push(`<span class="dc-meta">${esc(d.cover)} 个省有数据</span>`);
  return `<article class="dc-card" data-id="${esc(d.id || "")}" data-kind="${esc(kind)}" data-code="${esc((d.focus || [])[0] || "")}"
    style="--dk:${esc(color)}" tabindex="0" role="button"
    aria-label="${esc(`${labelOf(kind)}：${d.title || ""}`)}">
    <div class="dc-head">
      <span class="dc-kind">${esc(labelOf(kind))}</span>
      ${meta.join("")}
      <button type="button" class="dc-share" data-share="${esc(d.id || "")}"
        title="复制这张发现的链接（粘给别人，他打开就是这一张）"
        aria-label="复制这张发现的链接">🔗</button>
    </div>
    <h3 class="dc-title">${esc(d.title || "")}</h3>
    <p class="dc-text">${esc(d.text || "")}</p>
    ${statsHtml(d.stats)}
    ${focusHtml(d)}
    <div class="dc-act">${esc(actionLine(d))}</div>
  </article>`;
}

/** 顶部的分类标签。 */
export function tabsHtml(model, current) {
  const out = [
    `<button type="button" class="dc-tab" role="tab" data-kind="all" aria-selected="${current === "all"}">全部<span class="dc-n">${model.total}</span></button>`,
  ];
  for (const k of model.kinds) {
    out.push(
      `<button type="button" class="dc-tab" role="tab" data-kind="${esc(k.id)}" aria-selected="${current === k.id}" title="${esc(k.blurb || k.label || "")}">${esc(k.label || k.id)}<span class="dc-n">${model.counts[k.id] || 0}</span></button>`
    );
  }
  return out.join("");
}

/** 一整个列表。 */
export function listHtml(model, kind) {
  const list = model.list(kind);
  if (!list.length) return `<p class="dc-empty">这一类现在还没有发现。</p>`;
  return list.map((d) => cardHtml(d, model.label)).join("");
}

// Hand-written charts for the advisor dashboards (HTML bars and SVG; no libraries).
//
//   barList(host, opts)        horizontal bars (optionally diverging), one button per row
//   rampLegend / sizeLegend    → HTML strings
// Every chart calls opts.onHover(item | null) and opts.onClick(item) and returns {setHot(key), el, ...}.
//
// 本文件曾有 9 个图表函数（stackedBars / shareBar / donut / histogram / smallMultiples /
// swatchLegend 等），它们只被从 USACiv 继承下来、却从不被加载的美国顾问视图
// （web/js/ext/advisors/views/，已删除）使用。中国的顾问面板（cn/views.js）只用
// 下面这三个，于是其余连同它们的样式一并删掉——留着的只有用得上的。
import { esc, fin, clamp, rampColor } from "./util.js";

/** Delegated hover / focus / click on [data-key] children. */
function wire(root, find, { onHover, onClick }) {
  let cur = null;
  const set = (item) => {
    if (item === cur) return;
    cur = item;
    onHover?.(item);
  };
  root.addEventListener("pointerover", (e) => {
    const t = e.target.closest("[data-key]");
    set(t && root.contains(t) ? find(t) : null);
  });
  root.addEventListener("pointerleave", () => set(null));
  root.addEventListener("focusin", (e) => {
    const t = e.target.closest("[data-key]");
    if (t) set(find(t));
  });
  root.addEventListener("focusout", (e) => {
    if (!root.contains(e.relatedTarget)) set(null);
  });
  root.addEventListener("click", (e) => {
    const t = e.target.closest("[data-key]");
    if (t && root.contains(t)) onClick?.(find(t), e);
  });
}

const markHot = (root, key, cls = "hot") => {
  root.querySelectorAll(`.${cls}`).forEach((n) => n.classList.remove(cls));
  if (key == null) return null;
  const n = root.querySelector(`[data-key="${CSS.escape(String(key))}"]`);
  n?.classList.add(cls);
  return n;
};

// --- bar list --------------------------------------------------------------------------------------------------

/**
 * rows: [{key, label, sub, value, text, color, icon (html), tone: "good"|"bad"}]
 * opts: {diverging, max, onHover(row), onClick(row), selected (key), rank (show 1., 2., …), compact}
 */
export function barList(host, opts) {
  const rows = opts.rows || [];
  const max = opts.max ?? Math.max(1e-12, ...rows.map((r) => Math.abs(r.value) || 0));
  const root = document.createElement("div");
  root.className = `adv-bars${opts.diverging ? " div" : ""}${opts.compact ? " compact" : ""}`;
  root.setAttribute("role", "list");
  if (opts.ariaLabel) root.setAttribute("aria-label", opts.ariaLabel);
  root.innerHTML = rows.length ? rows.map((r, i) => {
    const wv = fin(r.value) ? clamp(Math.abs(r.value) / max, 0, 1) * (opts.diverging ? 50 : 100) : 0;
    const neg = fin(r.value) && r.value < 0;
    const style = opts.diverging ? `${neg ? "right:50%" : "left:50%"};width:${wv.toFixed(2)}%` : `width:${wv.toFixed(2)}%`;
    const color = r.color ? `background:${esc(r.color)}` : "";
    return `<button type="button" role="listitem" class="adv-bar${r.key === opts.selected ? " sel" : ""}" data-key="${esc(r.key)}" title="${esc([r.full || r.label, r.sub, r.text].filter(Boolean).join(" · "))}">
      ${opts.rank ? `<span class="rk">${i + 1}</span>` : ""}${r.icon ? `<span class="ic" aria-hidden="true">${r.icon}</span>` : ""}
      <span class="lb">${esc(r.label)}${r.sub ? ` <span class="sub">${esc(r.sub)}</span>` : ""}</span>
      <span class="vl${r.tone ? " " + r.tone : ""}">${esc(r.text ?? "")}</span>
      <span class="tr"><i class="${neg ? "neg" : ""}${r.tone ? " " + r.tone : ""}" style="${style};${color}"></i></span></button>`;
  }).join("") : `<p class="adv-empty">No data.</p>`;
  host.appendChild(root);
  const byKey = new Map(rows.map((r) => [String(r.key), r]));
  wire(root, (t) => byKey.get(t.dataset.key), opts);
  return {
    el: root,
    setHot: (key) => markHot(root, key),
    setSelected: (key) => markHot(root, key, "sel"),
  };
}

// --- legends ---------------------------------------------------------------------------------------------------

export function rampLegend({ ramp, domain, fmt = String, label = "", log = false, mid = null }) {
  const stops = ramp.map((c, i) => `${c} ${((i / (ramp.length - 1)) * 100).toFixed(1)}%`).join(",");
  const midTxt = mid != null ? `<span class="mid">${esc(fmt(mid))}</span>` : log ? `<span class="mid">${esc(fmt(Math.sqrt(domain[0] * domain[1])))}</span>` : "";
  return `<div class="adv-legend ramp">${label ? `<span class="t">${esc(label)}</span>` : ""}
    <span class="g" style="background:linear-gradient(90deg,${stops})"></span>
    <span class="ends"><span>${esc(fmt(domain[0]))}</span>${midTxt}<span>${esc(fmt(domain[1]))}</span></span></div>`;
}


/** Circles for values (e.g. [100, 1000, 4000]) with radius fn r(v) (px). */
export function sizeLegend(values, r, fmt = String, label = "") {
  const rs = values.map((v) => Math.max(1.5, r(v)));
  const H = Math.ceil(Math.max(...rs) * 2 + 4);
  let x = 4;
  const circles = values.map((v, i) => {
    const cx = x + rs[i];
    x += rs[i] * 2 + 26;
    return `<circle cx="${cx.toFixed(1)}" cy="${(H - rs[i] - 2).toFixed(1)}" r="${rs[i].toFixed(1)}"/><text x="${(cx + rs[i] + 3).toFixed(1)}" y="${H - 3}">${esc(fmt(v))}</text>`;
  }).join("");
  return `<div class="adv-legend size">${label ? `<span class="t">${esc(label)}</span>` : ""}<svg width="${x + 20}" height="${H}" aria-hidden="true">${circles}</svg></div>`;
}

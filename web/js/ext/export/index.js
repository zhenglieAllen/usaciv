// 导出：把地图上的数拿成 CSV。
//
//   顶栏按钮「导出」
//   三件事：
//     · **当前图层**——各省一行：这个图层画的指标、数值、单位、年份、出处；
//     · **全部指标**——长表：省份 × 指标；
//     · **复制 API 地址**——web/api/index.json。
//
// 数从哪来：地图已经加载的省档案（app.data.states）——导出的与画在地图上的
// 是同一批数。单位一律换成规范单位（表里只会看见一个单位）；没拿到的指标不
// 写 0：值那一格空着，状态列写「未获取」。
//
// 菜单是个小面板，不是新的模式：导完就关，地图上什么都不变。

import { ALL_COLUMNS, BOM, LENS_COLUMNS, allRows, lensRows, toCsv } from "./table.js";
import { esc } from "../../format.js";

/** API 索引的地址（相对当前页）。站点部署在子路径下，所以用相对地址算。 */
const API_INDEX = "api/index.json";

function injectCss() {
  if (document.getElementById("export-css")) return;
  const l = document.createElement("link");
  l.id = "export-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/export.css", import.meta.url).href;
  document.head.appendChild(l);
}

/** 触发一次下载。文件名用 ASCII，省得在别人的系统上出怪事。 */
function download(filename, text) {
  const blob = new Blob([BOM + text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/** 菜单里的一行。 */
function rowHtml(act, label, sub, disabled = false) {
  return `<button type="button" class="ex-row" role="menuitem" data-act="${esc(act)}"${disabled ? " disabled" : ""}>
    <span class="ex-lbl">${esc(label)}</span><span class="ex-sub">${esc(sub)}</span>
  </button>`;
}

function menuHtml(app) {
  const lens = app.state.lens;
  const metric = lens && lens.metric;
  const states = app.data.states || [];
  const lensRow = metric
    ? rowHtml("lens", "当前图层（CSV）", `按「${lens.name}」着色，${states.length} 个省`)
    : rowHtml("lens", "当前图层（CSV）", "现在看的是地形，没有数据图层", true);
  return [
    lensRow,
    rowHtml("all", "全部指标（CSV）", `省份 × 指标的长表`),
    rowHtml("api", "复制 API 地址", API_INDEX),
  ].join("");
}

export async function install(app) {
  injectCss();

  let pop = null;

  function close() {
    if (!pop) return;
    pop.remove();
    pop = null;
    document.removeEventListener("pointerdown", onDocDown, true);
  }

  function onDocDown(e) {
    if (pop && !pop.contains(e.target) && !btn?.contains(e.target)) close();
  }

  function open() {
    close();
    const lens = app.state.lens;
    const metric = lens && lens.metric;
    const states = app.data.states || [];
    pop = document.createElement("div");
    pop.className = "panel ex-pop";
    pop.setAttribute("role", "menu");
    pop.setAttribute("aria-label", "导出");
    pop.innerHTML = menuHtml(app);
    document.body.appendChild(pop);

    // 摆在按钮下面，别压住顶栏。
    const r = btn.getBoundingClientRect();
    const w = pop.offsetWidth;
    const left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8));
    pop.style.left = `${left}px`;
    pop.style.top = `${r.bottom + 8}px`;

    pop.addEventListener("click", (e) => {
      const item = e.target.closest(".ex-row");
      if (!item || item.disabled) return;
      const act = item.dataset.act;
      close();
      if (act === "lens") {
        if (!metric) return;
        const rows = lensRows(states, metric);
        download(`chinaciv-lens-${lens.id}.csv`, toCsv(LENS_COLUMNS, rows));
        const missing = rows.filter((r) => r.status).length;
        app.ui.toast(`导出了 ${rows.length} 个省${missing ? `，${missing} 个省这一项没拿到（留空，不是 0）` : ""}`);
      } else if (act === "all") {
        const rows = allRows(states);
        download("chinaciv-regions.csv", toCsv(ALL_COLUMNS, rows));
        app.ui.toast(`导出了 ${rows.length} 个数`);
      } else if (act === "api") {
        const url = new URL(API_INDEX, location.href).href;
        copy(url);
      }
    });
    document.addEventListener("pointerdown", onDocDown, true);
  }

  /** 复制到剪贴板。剪贴板不可用时（没有 https、没有许可）就明说，不假装成功。 */
  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      app.ui.toast(`已复制：${text}`);
    } catch {
      app.ui.toast(`复制不了，手动复制这个地址：${text}`);
    }
  }

  const btn = app.ui.addTopButton({
    id: "btn-export",
    icon: "⬇",
    label: "导出",
    title: "导出：把地图上的数拿成 CSV",
    onClick: () => (pop ? close() : open()),
  });

  // 给控制台与测试用。
  app.export = { open, close, download };
}

// 发现：地图自己看出来的结论。
//
//   app mode "discover"，参数 {kind}（extreme / gap / truth / contrast / all）
//   URL hash: #discover=<kind>
//   顶栏按钮「发现」
// 数据：discoveries.json —— pipeline/build/discoveries.py 从 31 个省的数字里算出来的。
//
// 点一张卡片会做两件事：把地图切到那张卡片对应的图层，把它涉及的省在地图上
// 点亮。卡片上写着点下去会发生什么——不写清楚就等于骗人。
//
// 面板放在右侧（城市详情那一侧）：顾问面板在左侧，两边不抢 dock。

import { createModel } from "./model.js";
import { cardHtml, tabsHtml, listHtml } from "./cards.js";
import { stateIndex } from "../../world.js";
import { icon } from "../../ui/icon.js";

const MODE = "discover";

// 右侧 dock 比顾问面板窄一点：这个面板是读结论的，不是图表仪表盘。
const dockW = () => (innerWidth >= 1200 ? 400 : Math.round(Math.min(400, Math.max(310, innerWidth * 0.34))));

function injectCss() {
  if (document.getElementById("discover-css")) return;
  const l = document.createElement("link");
  l.id = "discover-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/discover.css", import.meta.url).href;
  document.head.appendChild(l);
}

export async function install(app) {
  injectCss();

  // 没有发现数据就不装这个扩展——顶栏不留一个点开是空的按钮。
  let data = null;
  try {
    data = await app.loadData("discoveries");
  } catch (err) {
    console.warn("discover: discoveries.json 没加载上来", err);
  }
  if (!data || !Array.isArray(data.discoveries) || !data.discoveries.length) return;

  const model = createModel(data);
  const kinds = new Set(["all", ...model.kinds.map((k) => k.id)]);
  let kind = "all";
  let savedHighlight = null; // 打开面板时地图上原来的高亮
  let ourHighlight = null; // 我们自己设的那个（关面板时只还原这个）

  const btn = app.ui.addTopButton({
    id: "btn-discover",
    icon: "search",
    label: "发现",
    title: "发现：地图自己从数字里看出来的结论",
    onClick: () => (app.mode === MODE ? app.setMode(null) : app.setMode(MODE, { kind })),
  });
  if (btn) {
    btn.innerHTML = `${icon("search", "🔍", { size: 15 })}<span class="lbl">发现</span>`;
    btn.setAttribute("aria-pressed", "false");
  }
  app.on("mode", ({ name }) => btn?.setAttribute("aria-pressed", String(name === MODE)));

  // --- 点一张卡片 ---------------------------------------------------------------
  /** 切图层 + 点亮涉及的省 + 打开主要那个省的详情。 */
  function activate(d) {
    if (!d) return;
    // 只在那个图层画的确实是这个指标时才切。借了别人图层的（borrowed）不切——
    // 让读者以为地图上的颜色就是这个数，是骗人。
    if (d.lens && !d.borrowed) app.setLens(d.lens);
    const idx = (d.focus || []).map((c) => stateIndex(app.w, c)).filter((i) => i >= 0);
    if (idx.length) {
      ourHighlight = { states: new Set(idx), dimOthers: true };
      app.setHighlight(ourHighlight);
    }
    const first = (d.focus || [])[0];
    if (first) app.selectState(first, { fly: true });
  }

  /** 只看某一个省：打开它的详情，不改地图配色。 */
  function focusProvince(code) {
    if (!code) return;
    const i = stateIndex(app.w, code);
    if (i >= 0) app.selectState(i, { fly: true });
  }

  // --- 面板 ---------------------------------------------------------------------
  let dock = null;
  let root = null;

  function shell() {
    dock = app.ui.dock("right", { width: dockW(), label: "发现" });
    if (root && root.isConnected) return root;
    dock.innerHTML = "";
    dock.classList.add("dc-dock");
    root = document.createElement("div");
    root.className = "dc-root";
    root.innerHTML = `
      <header class="dc-bar">
        <div class="dc-titles">
          <div class="dc-kicker">地图自己看出来的</div>
          <h2>发现</h2>
        </div>
        <button type="button" class="icon-btn dc-close" aria-label="关闭发现面板（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 12 })}</button>
      </header>
      <nav class="dc-tabs" role="tablist" aria-label="发现的分类"></nav>
      <div class="dc-main" tabindex="-1"></div>`;
    dock.appendChild(root);

    root.addEventListener("click", (e) => {
      const tab = e.target.closest(".dc-tab");
      if (tab) {
        kind = tab.dataset.kind;
        render();
        return;
      }
      if (e.target.closest(".dc-close")) {
        app.setMode(null);
        return;
      }
      const chip = e.target.closest(".dc-chip");
      if (chip) {
        focusProvince(chip.dataset.code);
        return;
      }
      const card = e.target.closest(".dc-card");
      if (card) activate(model.byId.get(card.dataset.id));
    });
    root.addEventListener("keydown", (e) => {
      const card = e.target.closest?.(".dc-card");
      if (card && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        activate(model.byId.get(card.dataset.id));
      }
    });
    return root;
  }

  function render() {
    const r = shell();
    r.querySelector(".dc-tabs").innerHTML = tabsHtml(model, kind);
    r.querySelector(".dc-tabs").setAttribute("aria-label", "发现的分类");
    const main = r.querySelector(".dc-main");
    main.innerHTML = listHtml(model, kind);
    main.scrollTop = 0;
  }

  // --- 模式 ---------------------------------------------------------------------
  app.registerMode(MODE, {
    enter(params) {
      const k = params?.kind;
      if (k && kinds.has(k)) kind = k;
      savedHighlight = app.state.highlight;
      render();
    },
    exit() {
      // 把地图上原来的高亮还回去——发现面板关掉不该留下自己的高亮。
      // 但只动「还是我们设的那个」：万一用户在面板开着时自己高亮了别的，
      // 那不是我们该擦掉的。
      if (ourHighlight && app.state.highlight === ourHighlight) {
        app.setHighlight(savedHighlight || null);
      }
      ourHighlight = null;
      savedHighlight = null;
      const d = dock;
      dock = null;
      root = null;
      if (!d) return;
      d.classList.remove("dc-dock");
      d.innerHTML = "";
      if (!d.children.length) app.ui.undock("right");
    },
    onEscape() {
      return false;
    },
  });

  app.hash.register("discover", {
    get: () => (app.mode === MODE ? kind : null),
    set(v) {
      if (!v) {
        if (app.mode === MODE) app.setMode(null);
        return;
      }
      if (!kinds.has(v)) return;
      kind = v;
      if (app.mode !== MODE) app.setMode(MODE, { kind });
      else render();
    },
  });

  // 给控制台与测试用。
  app.discover = { model, activate, get kind() { return kind; } };
}

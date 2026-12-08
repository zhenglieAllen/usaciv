// 精选故事：几条线索，一步一步跟着看。
//
//   app mode "stories"，参数 {story}
//   URL hash: #story=grain:2（故事 id 与第几步）
//   顶栏按钮「故事」
// 数据：stories.json —— pipeline/build/stories.py 从 31 个省的数字里算出来的。
//
// 每走一步，地图跟着这一步走：切到这一步的图层、点亮这一步涉及的省。面板上
// 写着地图在干什么——不写就等于骗人。
//
// 面板放在左侧 dock（顾问面板那一侧）：右侧留给发现与城市详情，点一个省出来
// 看详情时不会把故事挤掉。

import { createModel } from "./model.js";
import { actionLine, ledeHtml, stepHtml, tabsHtml } from "./cards.js";
import { stateIndex } from "../../world.js";
import { icon } from "../../ui/icon.js";

const MODE = "stories";

const dockW = () => (innerWidth >= 1200 ? 460 : Math.round(Math.min(460, Math.max(320, innerWidth * 0.4))));

function injectCss() {
  if (document.getElementById("stories-css")) return;
  const l = document.createElement("link");
  l.id = "stories-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/stories.css", import.meta.url).href;
  document.head.appendChild(l);
}

export async function install(app) {
  injectCss();

  // 没有故事数据就不装这个扩展——顶栏不留一个点开是空的按钮。
  let data = null;
  try {
    data = await app.loadData("stories");
  } catch (err) {
    console.warn("stories: stories.json 没加载上来", err);
  }
  if (!data || !Array.isArray(data.stories) || !data.stories.length) return;

  const model = createModel(data);
  let storyId = model.stories[0].id;
  let stepIdx = 0;
  let savedHighlight = null; // 打开面板时地图上原来的高亮
  let ourHighlight = null; // 我们自己设的那个（关面板时只还原这个）

  const btn = app.ui.addTopButton({
    id: "btn-stories",
    icon: "📖",
    label: "故事",
    title: "精选故事：几条线索，一步一步跟着看",
    onClick: () => (app.mode === MODE ? app.setMode(null) : app.setMode(MODE, { story: storyId })),
  });
  if (btn) {
    btn.innerHTML = `${icon("📖", "📖", { size: 15 })}<span class="lbl">故事</span>`;
    btn.setAttribute("aria-pressed", "false");
  }
  app.on("mode", ({ name }) => btn?.setAttribute("aria-pressed", String(name === MODE)));

  // --- 地图 ---------------------------------------------------------------------
  /** 这一步的图层与焦点：切图层、点亮涉及的省。 */
  function applyStep(step) {
    if (!step) return;
    if (step.lens) app.setLens(step.lens);
    const idx = (step.focus || []).map((c) => stateIndex(app.w, c)).filter((i) => i >= 0);
    if (idx.length) {
      ourHighlight = { states: new Set(idx), dimOthers: true };
      app.setHighlight(ourHighlight);
    }
  }

  // --- 面板 ---------------------------------------------------------------------
  let dock = null;
  let root = null;

  function shell() {
    dock = app.ui.dock("left", { width: dockW(), label: "精选故事" });
    if (root && root.isConnected) return root;
    dock.innerHTML = "";
    dock.classList.add("st-dock");
    root = document.createElement("div");
    root.className = "st-root";
    root.innerHTML = `
      <header class="st-bar">
        <div class="st-titles">
          <div class="st-kicker">精选故事</div>
          <h2>故事</h2>
        </div>
        <button type="button" class="icon-btn st-close" aria-label="关闭故事面板（Esc）" title="关闭（Esc）">${icon("close", "✕", { size: 12 })}</button>
      </header>
      <nav class="st-tabs" role="tablist" aria-label="故事"></nav>
      <div class="st-main" tabindex="-1"></div>
      <footer class="st-foot">
        <button type="button" class="st-nav" data-act="prev">← 上一步</button>
        <span class="st-count"></span>
        <button type="button" class="st-nav" data-act="next">下一步 →</button>
      </footer>`;
    dock.appendChild(root);

    root.addEventListener("click", (e) => {
      if (e.target.closest(".st-close")) {
        app.setMode(null);
        return;
      }
      const chip = e.target.closest(".st-chip");
      if (chip) {
        const i = stateIndex(app.w, chip.dataset.code);
        if (i >= 0) app.selectState(i, { fly: true });
        return;
      }
      const tab = e.target.closest(".st-tab");
      if (tab) {
        storyId = tab.dataset.story;
        stepIdx = 0;
        render();
        applyStep(model.stepAt(storyId, stepIdx));
        app.hash.update();
        return;
      }
      const nav = e.target.closest(".st-nav");
      if (nav) {
        const step = nav.dataset.act === "next" ? stepIdx + 1 : stepIdx - 1;
        const story = model.byId.get(storyId);
        if (!story || step < 0 || step >= story.steps.length) return;
        stepIdx = step;
        render();
        // 地图跟着这一步走：切图层、点亮涉及的省。
        applyStep(model.stepAt(storyId, stepIdx));
        app.hash.update();
      }
    });
    return root;
  }

  function render() {
    const r = shell();
    const story = model.byId.get(storyId);
    if (!story) return;
    const step = story.steps[stepIdx];
    r.querySelector(".st-tabs").innerHTML = tabsHtml(model, storyId);
    const main = r.querySelector(".st-main");
    main.innerHTML = ledeHtml(story) + stepHtml(step, { index: stepIdx, total: story.steps.length });
    r.querySelector(".st-count").textContent = `第 ${stepIdx + 1} / ${story.steps.length} 步`;
    const prev = r.querySelector('.st-nav[data-act="prev"]');
    const next = r.querySelector('.st-nav[data-act="next"]');
    if (prev) prev.disabled = stepIdx <= 0;
    if (next) next.disabled = stepIdx >= story.steps.length - 1;
  }

  // --- 模式 ---------------------------------------------------------------------
  app.registerMode(MODE, {
    enter(params) {
      const want = model.parse(params?.story);
      if (want) {
        storyId = want.storyId;
        stepIdx = want.step;
      }
      savedHighlight = app.state.highlight;
      render();
      applyStep(model.stepAt(storyId, stepIdx));
    },
    exit() {
      // 把地图上原来的高亮还回去——故事面板关掉不该留下自己的高亮。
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
      d.classList.remove("st-dock");
      d.innerHTML = "";
      if (!d.children.length) app.ui.undock("left");
    },
    onEscape() {
      return false;
    },
  });

  app.hash.register("story", {
    get: () => (app.mode === MODE ? model.encode(storyId, stepIdx) : null),
    set(v) {
      const want = model.parse(v);
      if (!want) return;
      storyId = want.storyId;
      stepIdx = want.step;
      if (app.mode !== MODE) app.setMode(MODE, { story: model.encode(storyId, stepIdx) });
      else {
        render();
        applyStep(model.stepAt(storyId, stepIdx));
      }
    },
  });

  // 给控制台与测试用。
  app.stories = {
    model,
    render,
    actionLine,
    get story() {
      return storyId;
    },
    get step() {
      return stepIdx;
    },
  };
}

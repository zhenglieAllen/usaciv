// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["移动", [
    [["拖拽", "←↑→↓", "WASD"], "平移地图"],
    [["滚轮", "+", "–"], "放大与缩小"],
    [["双击"], "放大到该位置"],
    [["双指"], "捏合缩放、拖拽平移（触屏）"],
    [["小地图"], "点击或拖动以跳转"],
  ]],
  ["探索", [
    [["点击城市"], "打开城市面板"],
    [["点击陆地"], "打开该省级行政区"],
    [["/", `${MOD} K`], "搜索城市与省份"],
    [["L", "Shift L"], "下一个 / 上一个图层"],
    [["图例"], "悬停或拖动色阶，只看某个区间"],
  ]],
  ["面板", [
    [["?"], "本帮助"],
    [["Esc"], "依次关闭帮助、搜索、分享、报告、图层选择、年鉴、详情面板"],
  ]],
];

// 一行帮助。键可以是一串（["L", "Shift L"]），也可以只是一个词（扩展的顶栏按钮）。
// 两种都要吃得下：扩展那边传过来的是 [["顾问", "…"]] 这样的**词**，不是键数组——
// 不认这个形状，帮助页一装扩展就抛异常（"keys.map is not a function"），
// 那一版的帮助页再也渲染不出来。
export const helpRow = ([keys, what]) => {
  const ks = Array.isArray(keys) ? keys : [keys];
  return `<div class="help-row"><span class="keys">${ks.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`;
};

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, addExtensions() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  // 扩展装上的那些顶栏按钮：装上了才写进帮助页——没装的不写。
  let extras = [];

  const render = () => {
    card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="关闭帮助">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>操作说明</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(helpRow).join("")}
      </section>`).join("")}${extras.length ? `
      <section><h3>更多</h3>${extras.map(helpRow).join("")}
      </section>` : ""}</div>
    <p class="help-foot">每一个数字都可追溯到公开数据：打开<b>年鉴</b>查看来源。
      地址栏中的链接会精确还原当前视图。
      源代码：<a href="chinaciv-source.zip" download>chinaciv-source.zip</a>（MIT 许可）。</p>`;
  };
  render();

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // the only focusable control is the close button
    card.querySelector("[data-close]").focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    /**
     * 扩展装好了：把顶栏那几个按钮能做什么写进帮助页。
     * rows: [[键, 说明], …]——键就是按钮上写的那个词。
     */
    addExtensions(rows) {
      extras = rows || [];
      render();
    },
    get isOpen() { return !modal.hidden; },
  };
}

// 首屏导语：第一次打开站点的人，得知道这张图能点什么、能点出什么。
//
// 一张小卡片，浮在地图左上角。写着三件事：这图是什么、怎么点、数据的年份与出处。
// 说完就让人走：点地图（那就是开始探索了）、关掉卡片、或者打开任一面板。
//
// 卡上不写死"顶栏有某某按钮"——那些按钮由扩展装上（stories / export），装不上
// 就没有，写上去就是骗人。所以「故事」「导出」那一条等扩展装完再补，装没装上
// 一看便知。

import { esc } from "../format.js";
import { icon } from "./icon.js";

/**
 * 装上首屏导语。
 *
 * @param {object} opts
 * @param {object} opts.nation      nation.json —— 取年份写「数据年份」
 * @param {() => void} opts.onDismiss  卡片被关掉时（扩展补一行时也要重画）
 */
export function initIntro({ nation, onDismiss } = {}) {
  const el = document.getElementById("intro");
  if (!el) return null;

  const year = document.getElementById("intro-year");
  if (year) year.textContent = nation?.year ? `${nation.year} 年` : "";

  const close = el.querySelector(".intro-close");
  if (close) close.onclick = () => hide();

  function hide() {
    if (el.hidden) return;
    el.hidden = true;
    onDismiss?.();
  }

  // 点地图就是开始探索了——那一刻起，导语就该让位。
  const canvas = document.getElementById("map");
  canvas?.addEventListener("pointerdown", hide, { once: true });

  /** 扩展装好了：把真的存在的那些按钮写上去。 */
  function addExtensionHint(names) {
    if (!names?.length || el.hidden) return;
    const list = el.querySelector(".intro-hints");
    if (!list || list.querySelector(".intro-ext")) return;
    const li = document.createElement("li");
    li.className = "intro-ext";
    li.innerHTML = `顶栏的<b>${names.map((n) => esc(n)).join("</b>与<b>")}</b>按钮还能做更多`;
    list.appendChild(li);
  }

  el.hidden = false;
  return { hide, addExtensionHint };
}

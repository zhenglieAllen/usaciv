// 每个数怎么来的：数旁边那一枚标记，与面板底部那一行小结。
//
// 五档与 Python 侧 pipeline/core/provenance.py 的 LEVELS 一一对应——那边是
// 唯一的来源：标记是**构建时算好**的（写进 provinces.json / cities.json 的
// 每条记录），这里只负责显示，不自己判断。
//
// 改了一边就要改另一边：tests/js/provenance.test.js 会逐条核对两边一致。

import { esc } from "../format.js";

export const LEVELS = {
  mined: {
    label: "机器读出",
    blurb: "由程序从这份公报的正文或表格里读出来，附了原文那一句。",
  },
  manual: {
    label: "人工核对",
    blurb: "人对着原文一行行核对出来的——表是图片，机器读不出字。",
  },
  carried: {
    label: "沿用旧值",
    blurb: "本轮没有更新：留着上一轮那份公报里读出来的数（年份在后面写着）。",
  },
  ministry: {
    label: "部委口径",
    blurb: "全国一把尺子：交通运输部、水利部或中国民用航空局的表，不由各省自己报。",
  },
  yearbook: {
    label: "年鉴口径",
    blurb: "《中国统计年鉴》的分省表——各省公报在这两项上与年鉴不同，本项目用年鉴的数。",
  },
};

export const levelLabel = (level) => LEVELS[level]?.label || "";
export const levelBlurb = (level) => LEVELS[level]?.blurb || "";

// 一枚小标记：数后面那行小字。认不出来的标记不显示——不编。
export const levelTag = (level) => {
  if (!level || !LEVELS[level]) return "";
  return `<span class="lv lv-${esc(level)}" title="${esc(LEVELS[level].blurb)}">${esc(LEVELS[level].label)}</span>`;
};

// 面板底部那一行小结。这句话也是构建时算好的（每个省/市的记录里带着
// `ledger.line`），这里只负责显示。
export const ledgerLine = (o) => o?.ledger?.line || "";

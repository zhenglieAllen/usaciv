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
    blurb: "全国一把尺子：交通运输部、水利部、中国民用航空局或国家知识产权局的表，不由各省自己报。",
  },
  yearbook: {
    label: "年鉴口径",
    blurb: "《中国统计年鉴》的分省表——全国一把尺子。表是图片，人工逐行核对；与各省公报自己的口径或年份不同。",
  },
};

export const levelLabel = (level) => LEVELS[level]?.label || "";
export const levelBlurb = (level) => LEVELS[level]?.blurb || "";

// 「不适用」不是等级，是**另一种空**：这一项对这里本来就没有（内陆省份没有
// 主要港口、西藏没有高速铁路），跟「没取到数」不是一回事，因此单独一枚标记。
export const NA = {
  label: "不适用",
  blurb: "这一项对这里本来就没有——不是没取到，是这一项对它不适用。",
};

export const naTag = () => `<span class="lv lv-na" title="${esc(NA.blurb)}">${esc(NA.label)}</span>`;

// 一枚小标记：数后面那行小字。认不出来的标记不显示——不编。
export const levelTag = (level) => {
  if (!level || !LEVELS[level]) return "";
  return `<span class="lv lv-${esc(level)}" title="${esc(LEVELS[level].blurb)}">${esc(LEVELS[level].label)}</span>`;
};

// 面板底部那一行小结。这句话也是构建时算好的（每个省/市的记录里带着
// `ledger.line`），这里只负责显示。
export const ledgerLine = (o) => o?.ledger?.line || "";

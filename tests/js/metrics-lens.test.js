// 指标字典与地图图层的对应关系（web/js/ext/cn/metrics.js + web/data/lenses.json）。
//
// 这里守一条不变式：**按钮上写的指标，必须就是那个图层画的指标。**
//
// 出过事：「公路里程」的按钮写着"在地图上按公路里程着色"，指到的却是
// 「交通网络」图层——那个图层画的是铁路营业里程。读者按公路去读图，读到的是铁路。
// 现在 lenses.json 的每个图层都带 metric 字段，前端据此说准话；这份测试守住
// 「谁借了别人的图层」这件事是明说的，不是悄悄发生的。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { METRICS, METRIC } from "../../web/js/ext/cn/metrics.js";

const LENSES = JSON.parse(readFileSync(new URL("../../web/data/lenses.json", import.meta.url), "utf8"));
const lensById = new Map(LENSES.lenses.map((l) => [l.id, l]));

/**
 * 借图层：这些指标没有自己的图层，只能借一个相近的图层着色。
 * 借用时按钮上写的是那个图层真正的指标（见 web/js/ext/advisors/cn/views.js），
 * 所以这里把它们列出来——不是为了好看，是为了知道谁在借、借给了谁。
 */
const BORROWED = {
  gdp_tertiary: "gdp",        // 第三产业增加值 → 地区生产总值图层
  gdp_primary: "agriculture", // 第一产业增加值 → 粮食产量图层（量纲还不同）
  // 研发经费支出曾经借「科技产出（专利）」图层——那是两件不相干的事：那一层
  // 画的是专利，不是研发经费。2026-12-13 起它不再借用，也就不给「在地图上
  // 按这一项着色」的按钮了（只有 1 个省有这一项，全国没有分地区表）。
};

test("每个指向图层的指标，都能找到那个图层", () => {
  for (const m of METRICS) {
    if (!m.lens) continue;
    assert.ok(lensById.has(m.lens), `${m.key} 指向了不存在的图层 ${m.lens}`);
  }
});

test("图层画的指标与按钮写的指标一致——不一致的必须是明说的借用", () => {
  for (const m of METRICS) {
    if (!m.lens) continue;
    const lens = lensById.get(m.lens);
    if (!lens.metric || lens.metric === m.key) continue;
    assert.equal(
      BORROWED[m.key],
      m.lens,
      `${m.key} 借用了图层 ${m.lens}（那个图层画的是 ${lens.metric}），但没在借用名单里`,
    );
  }
  for (const [key, lensId] of Object.entries(BORROWED)) {
    const m = METRIC.get(key);
    assert.ok(m, `${key} 不在指标字典里`);
    assert.equal(m.lens, lensId, `${key} 的借用名单与实际指向不一致`);
  }
});

test("同一个图层不会同时被画着不同指标的按钮指向", () => {
  // 「公路里程」与「铁路营业里程」曾经共用一个图层。共用不是问题，
  // 问题是共用之后按钮写的和图上画的不是一个东西。
  const shownByLens = new Map();
  for (const m of METRICS) {
    if (!m.lens) continue;
    const lens = lensById.get(m.lens);
    const shown = lens.metric || m.key;
    if (!shownByLens.has(m.lens)) shownByLens.set(m.lens, new Set());
    shownByLens.get(m.lens).add(shown);
  }
  for (const [lensId, shown] of shownByLens) {
    assert.equal(
      shown.size, 1,
      `图层 ${lensId} 同时被画着不同指标的按钮指向：${[...shown].join("、")}`,
    );
  }
});

test("每个图层都说得出自己画的是哪个指标", () => {
  for (const lens of LENSES.lenses) {
    assert.ok("metric" in lens, `图层 ${lens.id} 没有 metric 字段`);
    if (lens.metric !== null) {
      assert.ok(lens.metric, `图层 ${lens.id} 的 metric 是空的字符串`);
    }
  }
});

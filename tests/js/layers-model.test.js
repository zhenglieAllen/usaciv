// 地图图层的模型（web/js/ext/layers/model.js）。
//
// 这里盯住一条规矩：**路网只归 infrastructure.json 所有**。
//
// 中国版把「线要素」（道路、铁路）和「地点」（港口、机场、铁路枢纽）拆成了
// 两个文件：infrastructure.json 与 poi.json。两个文件谁先到不确定，所以
// poi.json 到达时不能把已经装好的路网清掉——否则道路与铁路图层会莫名其妙
// 消失（这个 bug 真实发生过：poi 后到，路网被擦成 null，图上什么都不画）。

import test from "node:test";
import assert from "node:assert/strict";

import { makeGrid } from "../../web/js/hex.js";
import { createModel } from "../../web/js/ext/layers/model.js";

// Node has no canvas: the link pieces are built with Path2D, so a stub is enough here —
// this test is about the data plumbing, not about the drawing.
if (typeof globalThis.Path2D === "undefined") {
  globalThis.Path2D = class {
    moveTo() {}
    lineTo() {}
  };
}

function fakeWorld() {
  const grid = makeGrid({ radius: 20, cols: 6, rows: 6 });
  return {
    grid,
    raw: { owner: new Array(grid.size).fill(0) },
    water: new Array(grid.size).fill(false),
    cityByCell: new Map(),
  };
}

const INFRA = { roads: [[0, 1, 0]], rail: [[0, 1, 0]] };
const POI = { ports: [], airports: [], railhubs: [] };

test("the network is built from infrastructure.json", () => {
  const m = createModel(fakeWorld());
  m.setData("infrastructure", INFRA);
  assert.ok(m.net, "路网在 infrastructure.json 到达后存在");
  assert.equal(m.net.counts.roads, 1);
  assert.equal(m.net.counts.rail, 1);
});

test("poi.json arriving later does not clear the network", () => {
  const m = createModel(fakeWorld());
  m.setData("infrastructure", INFRA);
  m.setData("poi", POI);
  assert.ok(m.net, "poi.json 到达后路网仍在");
  assert.equal(m.net.counts.roads, 1);
});

test("poi.json arriving first does not stop the network", () => {
  const m = createModel(fakeWorld());
  m.setData("poi", POI);
  assert.equal(m.net, null, "还没有 infrastructure.json 时没有路网");
  m.setData("infrastructure", INFRA);
  assert.ok(m.net, "infrastructure.json 到达后路网就位");
  assert.equal(m.net.counts.rail, 1);
});

// 土地覆盖图层（world.json v2 的 cover / pct）与前端的地表配色。
//
// 这一层要守住的是「管线产出的东西前端真的认得」：
//   1. 覆盖类型表 0–11 号都有名字，有颜色的都有颜色（0 号「未知」没有颜色，
//      它按高程着色）；
//   2. 有地表覆盖的方格用覆盖颜色上色，没有的退回高程色；
//   3. 混合比例（pct）会把方格拉向它真实的构成——半个林子半个农田的方格
//      不该是纯绿的。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

import { prepareWorld, terrainColors } from "../../web/js/world.js";
import { COVER, DEFAULT_TABLES, elevColor, resolveTables } from "../../web/js/terrain.js";

const WORLD_JSON = new URL("../../web/data/world.json", import.meta.url);

/** A tiny v2 world: 4×3 hexes, all Chinese land. */
function fakeWorld(overrides = {}) {
  const n = 12;
  const world = {
    version: 2,
    grid: { radius: 20, cols: 4, rows: 3 },
    owner: new Array(n).fill(0),
    states: [{ code: "000000", name: "测试" }],
    elev: new Array(n).fill(0),
    water: new Array(n).fill(0),
    relief: new Array(n).fill(0),
    cover: new Array(n).fill(0),
    pct: {
      forest: new Array(n).fill(0),
      shrub: new Array(n).fill(0),
      grass: new Array(n).fill(0),
      crop: new Array(n).fill(0),
      developed: new Array(n).fill(0),
      wetland: new Array(n).fill(0),
      barren: new Array(n).fill(0),
      ice: new Array(n).fill(0),
      water: new Array(n).fill(0),
    },
    tables: { cover: DEFAULT_TABLES.cover, water: DEFAULT_TABLES.water, relief: DEFAULT_TABLES.relief },
    ...overrides,
  };
  return world;
}

const near = (rgb, want, tol = 14) => {
  for (let k = 0; k < 3; k++) assert.ok(Math.abs(rgb[k] - want[k]) <= tol, `通道 ${k}: ${rgb[k]} 离 ${want[k]} 太远`);
};

test("覆盖类型的编号是数据约定，前端必须都认得", () => {
  assert.equal(COVER.NONE, 0);
  assert.equal(COVER.MIXED, 3);
  assert.equal(COVER.CROP, 7);
  assert.equal(COVER.URBAN, 9);
  assert.equal(COVER.ICE, 11);
  assert.deepEqual(
    DEFAULT_TABLES.cover.map((t) => t.id),
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  );
});

test("有地表覆盖的方格用覆盖颜色上色", () => {
  const world = fakeWorld();
  world.cover[0] = COVER.MIXED;
  world.pct.forest[0] = 100;
  const w = prepareWorld(world, []);
  const rgb = terrainColors(w)[0];
  near(rgb, [0x43, 0x6d, 0x36]);
});

test("没有地表覆盖的方格退回高程颜色", () => {
  const world = fakeWorld();
  world.cover[0] = COVER.NONE;
  world.elev = world.elev.map(() => 1000); // 高程一致，才不会有坡地阴影
  const w = prepareWorld(world, []);
  const rgb = terrainColors(w)[0];
  near(rgb, elevColor(1000));
});

test("混合比例把方格拉向它真实的构成", () => {
  const world = fakeWorld();
  world.cover[0] = COVER.MIXED; // 森林
  world.pct.forest[0] = 100;
  world.cover[2] = COVER.MIXED; // 一半林子一半农田
  world.pct.forest[2] = 50;
  world.pct.crop[2] = 50;
  const rgb = terrainColors(prepareWorld(world, []));
  // 混合的方格应当比纯森林更靠近农田的颜色。
  const crop = [0xc2, 0xb6, 0x5c];
  const dist = (a, b) => a.reduce((s, v, k) => s + (v - b[k]) ** 2, 0);
  assert.ok(dist(rgb[2], crop) < dist(rgb[0], crop), "混合作物与森林的方格应当更靠近农田的颜色");
});

test("真实数据 world.json 能被读进去（构建过才检查）", (t) => {
  if (!existsSync(WORLD_JSON.pathname)) {
    t.skip("还没有构建 web/data/world.json");
    return;
  }
  const world = JSON.parse(readFileSync(WORLD_JSON.pathname, "utf-8"));
  const table = resolveTables(world.tables).cover;
  assert.equal(table.length, 12);
  for (const entry of table) {
    assert.ok(entry.name, `覆盖类型 ${entry.id} 没有名字`);
    if (entry.id > 0) assert.ok(entry.color, `覆盖类型 ${entry.id} 没有颜色`);
  }
  const n = world.grid.cols * world.grid.rows;
  assert.equal(world.cover.length, n);
  for (const [group, arr] of Object.entries(world.pct)) {
    assert.equal(arr.length, n, `${group} 的比例长度不对`);
    for (const v of arr) assert.ok(v >= 0 && v <= 100, `${group} 的比例越界：${v}`);
  }
  const w = prepareWorld(world, []);
  assert.equal(w.cover.length, n);
  assert.ok(w.coverRGB[COVER.MIXED], "森林的颜色没有解析出来");
});

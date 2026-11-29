// 六边形网格的黄金样本回放：web/js/hex.js 必须和 pipeline/core/hexgrid.py 算出同一套格子。
//
// 这是一份 Python 侧生成的黄金样本（tests/fixtures/hex_cases.json）。两边各自算一遍，
// 只要有一边的坐标约定、奇偶行偏移或边界判断改了，这里就会红——地图上的每一个格子
// 都建立在这套约定上。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { makeGrid } from "../../web/js/hex.js";

const fixture = JSON.parse(
  readFileSync(fileURLToPath(new URL("../fixtures/hex_cases.json", import.meta.url)), "utf8")
);

const grid = makeGrid(fixture.grid);

test("格子总数与行列一致", () => {
  assert.equal(grid.size, fixture.grid.cols * fixture.grid.rows);
});

test("cellAt 与黄金样本一致", () => {
  let checked = 0;
  for (const c of fixture.cell_at) {
    assert.equal(grid.cellAt(c.x, c.y), c.cell, `cellAt(${c.x}, ${c.y}) 不一致（样本类型 ${c.kind}）`);
    checked++;
  }
  assert.ok(checked > 500, "黄金样本太少了，等于没测");
});

test("格子中心与黄金样本一致", () => {
  for (const c of fixture.center) {
    assert.equal(grid.cx(c.cell), c.x, `第 ${c.cell} 格的中心 x 不一致`);
    assert.equal(grid.cy(c.cell), c.y, `第 ${c.cell} 格的中心 y 不一致`);
  }
});

test("邻居与黄金样本一致", () => {
  for (const c of fixture.neighbours) {
    const got = [];
    for (let d = 0; d < 6; d++) {
      const n = grid.neighbour(c.cell, d);
      if (n >= 0) got.push(n);
    }
    assert.deepEqual(got, c.neighbours, `第 ${c.cell} 格的邻居不一致`);
  }
});

test("落在网格外的地方返回 -1", () => {
  assert.equal(grid.cellAt(-100000, -100000), -1);
  assert.equal(grid.cellAt(100000, 100000), -1);
});

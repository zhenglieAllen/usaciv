// 顾问面板的数据层（web/js/ext/advisors/cn/data.js）。
//
// 顾问的所有结论都从这些行里算出来，所以这里守住两条：
//   1. 没拿到的指标是 null，不是 0——排行榜不能把没数据的地方排到前面；
//   2. 排行榜的每一句都要带上年份和来源，不能只报一个光秃秃的数字。

import test from "node:test";
import assert from "node:assert/strict";

import {
  coverage,
  topBy,
  describeTop,
  recordOf,
  cnHighlight,
  INSUFFICIENT,
} from "../../web/js/ext/advisors/cn/data.js";

const rows = [
  {
    key: "440000",
    name: "广东",
    full: "广东省",
    level: "provinces",
    v: { gdp: 141633.81, population: 12780, forestry: null },
    rec: {
      gdp: {
        value: 141633.81,
        unit: "亿元",
        year: 2024,
        source: "广东省统计局《2024年广东省国民经济和社会发展统计公报》",
        url: "https://example.invalid/gd",
        verified: true,
      },
      population: { value: 12780, unit: "万人", year: 2024, source: "广东省统计局" },
    },
  },
  {
    key: "320000",
    name: "江苏",
    full: "江苏省",
    level: "provinces",
    v: { gdp: 137008, population: 8526, forestry: null },
    rec: {
      gdp: {
        value: 137008,
        unit: "亿元",
        year: 2024,
        source: "江苏省统计局《2024年江苏省国民经济和社会发展统计公报》",
        url: "https://example.invalid/js",
        verified: true,
      },
    },
  },
  {
    key: "540000",
    name: "西藏",
    full: "西藏自治区",
    level: "provinces",
    v: { gdp: 2765, population: 365, forestry: null },
    rec: { gdp: { value: 2765, unit: "亿元", year: 2024, source: "西藏自治区统计局" } },
  },
];

test("覆盖率只数真的有数据的行", () => {
  const c = coverage(rows, "gdp");
  assert.equal(c.n, 3);
  assert.equal(c.of, 3);

  const none = coverage(rows, "forestry");
  assert.equal(none.n, 0, "全是 null 的指标覆盖率是 0");
});

test("排行榜忽略没有数据的行", () => {
  const top = topBy(rows, "gdp", 2);
  assert.deepEqual(
    top.map((r) => r.name),
    ["广东", "江苏"]
  );
  assert.equal(topBy(rows, "forestry", 3).length, 0);
});

test("描述排行榜时带上数字、年份和来源", () => {
  const text = describeTop(rows, "gdp", 1);
  assert.match(text, /广东省/);
  assert.match(text, /141633\.81/);
  assert.match(text, /2024 年/);
  assert.match(text, /广东省统计局/);
});

test("一个指标都没有时，描述返回 null（由界面决定说什么）", () => {
  assert.equal(describeTop(rows, "forestry", 3), null);
});

test("记录可以按指标取回", () => {
  const rec = recordOf(rows[0], "gdp");
  assert.equal(rec.year, 2024);
  assert.equal(recordOf(rows[0], "no_such_metric"), null);
});

test("地图高亮返回格子集合", () => {
  const level = {
    highlight: (rs) => ({ cells: new Set(rs.map((r) => Number(r.key))) }),
  };
  const h = cnHighlight(level, [rows[0]]);
  assert.ok(h.cells.has(440000));
  assert.equal(h.label, "广东省");
  assert.equal(cnHighlight(level, []), null);
});

test("数据不足时的说法是固定的那一句", () => {
  assert.equal(INSUFFICIENT, "当前数据不足，无法进行可靠判断。");
});

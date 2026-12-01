// 图层数值与图例刻度的排版（web/js/ui/lenses.js）。
//
// 「人口」图层是格级数据：一个方格可能只有 100 人（0.01 万人），也可能有一千多万人。
// 所以这里盯住两条规则：
//
//   1. 整数的图层不显示小数（4.5 万人要写成 5 万人）；
//   2. **但四舍五入后等于 0 的整数不能写成 0**——0.01 万人不是 0 人，
//      写成 "0" 就是在说"这里没有人"，那是假的。
//
// 再加上：图例的五个刻度不能重复（"≤ 0 万人" 和 "0.107 万人" 同时出现就没意义了）。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { formatLensValue, formatLensTick, lensValueAt } from "../../web/js/ui/lenses.js";

const LENSES = JSON.parse(readFileSync(new URL("../../web/data/lenses.json", import.meta.url), "utf8"));
const population = LENSES.lenses.find((l) => l.id === "population");

test("人口图层是格级数据：整数的万人、对数刻度", () => {
  assert.ok(population, "lenses.json 里应当有「人口」图层");
  assert.equal(population.format, "int");
  assert.equal(population.unit, "万人");
  assert.equal(population.scale, "log");
  assert.ok(population.domain[0] > 0, "对数刻度的下限必须为正");
});

test("整数的图层不显示小数", () => {
  assert.equal(formatLensValue(population, 1079.06), "1,079 万人");
  assert.equal(formatLensValue(population, 12.4), "12 万人");
});

test("四舍五入后等于 0 的整数保留原始值，不写成 0", () => {
  // 0.01 万人 = 100 人。写成 "0" 就是谎称这里没有人。
  assert.equal(formatLensValue(population, 0.01), "0.01 万人");
  assert.equal(formatLensValue(population, 0.001), "0.001 万人");
});

test("没有数值的方格显示无数据，不显示 0", () => {
  assert.equal(formatLensValue(population, null), "无数据");
  assert.equal(formatLensValue(population, undefined), "无数据");
  assert.equal(formatLensValue(population, NaN), "无数据");
});

test("百分比图层不再乘 100", () => {
  const pctLens = { format: "pct", unit: "%" };
  // 65.2 本身就是百分数：写成 6520% 就是把 65.2 又乘了一遍 100。
  assert.equal(formatLensValue(pctLens, 65.2), "65%");
  assert.equal(formatLensValue(pctLens, 5.1), "5.1%");
});

test("类别图层读类别名，不读数值", () => {
  const catLens = { format: "category", categories: [{ name: "平原" }, { name: "丘陵" }] };
  assert.equal(formatLensValue(catLens, 1), "丘陵");
  assert.equal(formatLensValue(catLens, 9), "无数据");
});

test("图例刻度：整数图层不出现小数", () => {
  // 一个中间刻度，原始值 4.5 万人 → 5 万人
  const lens = { format: "int", unit: "万人", scale: "linear", domain: [0, 10] };
  assert.equal(formatLensTick(lens, 0.45), "5 万人");
});

test("图例刻度：不会把 0.01 万人写成 0", () => {
  const lens = { format: "int", unit: "万人", scale: "log", domain: [0.01, 1300] };
  const tick = formatLensTick(lens, 0, 0);
  assert.match(tick, /^≤ /, "第一个刻度要带 ≤");
  assert.ok(!/\b0 万人/.test(tick), `刻度不该写成 0 万人：${tick}`);
  assert.ok(tick.includes("0.01"), `刻度应保留 0.01：${tick}`);
});

test("图例刻度：最后一个刻度带 ≥", () => {
  const lens = { format: "int", unit: "万人", scale: "log", domain: [0.01, 1300] };
  const tick = formatLensTick(lens, 1, 4);
  assert.match(tick, /^≥ /);
});

test("图例刻度：五个刻度互不重复", () => {
  const lens = { format: "int", unit: "万人", scale: "log", domain: [0.01, 1300] };
  const ticks = [0, 1, 2, 3, 4].map((k) => formatLensTick(lens, k / 4, k));
  assert.equal(new Set(ticks).size, 5, `刻度重复了：${ticks.join(" / ")}`);
});

test("真实的人口图层：五个刻度不重复，且没有 0 万人", () => {
  const ticks = [0, 1, 2, 3, 4].map((k) => formatLensTick(population, k / 4, k));
  assert.equal(new Set(ticks).size, 5, `刻度重复了：${ticks.join(" / ")}`);
  for (const t of ticks) {
    assert.ok(!/(^|[≤≥ ])0 万人/.test(t), `刻度出现了 0 万人：${t}`);
  }
});

test("lensValueAt 在对数刻度上是几何插值", () => {
  const lens = { scale: "log", domain: [1, 100] };
  assert.equal(lensValueAt(lens, 0), 1);
  assert.ok(Math.abs(lensValueAt(lens, 1) - 100) < 1e-9);
  assert.ok(Math.abs(lensValueAt(lens, 0.5) - 10) < 1e-9);
});

test("lensValueAt 在线性刻度上是算术插值", () => {
  const lens = { scale: "linear", domain: [0, 200] };
  assert.equal(lensValueAt(lens, 0.25), 50);
});

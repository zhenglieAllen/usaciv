// 信息面板（web/js/ui/infoPanel.js）的产出方块。
//
// 这里守两件事：
//   1. 排名是对象 {rank, value, of}，渲染出来必须是「第 7 / 31」这样的数字，
//      不能是「[object Object]」——那是直接把对象插进模板的后果；
//   2. 分母是「有该指标的行政区数」（of），不是行政区总数：
//      没统计到这一项的省不参与排名，写成总数会夸大军间的位置。
//
// 排版细节也在这里守着：百分比要保留一位小数（森林覆盖率 61.36 不是 61），
// 而且不该在 % 前面留一个空格。

import test from "node:test";
import assert from "node:assert/strict";

import { yieldGrid } from "../../web/js/ui/infoPanel.js";
import { yieldCell } from "../../web/js/format.js";

const NATION = {
  yields: [
    { key: "population", label: "人口", unit_label: "万人", color: "#4a90c4", description: "常住人口" },
    { key: "gold", label: "财富", unit_label: "亿元", color: "#f2c94c", description: "地区生产总值" },
    { key: "ecology", label: "生态", unit_label: "%", color: "#5f9e77", description: "森林覆盖率" },
  ],
};

test("排名渲染成数字，不是 [object Object]", () => {
  const html = yieldGrid(
    NATION,
    { population: 6670, gold: 90131 },
    { population: { rank: 7, value: 6670, of: 31 }, gold: { rank: 4, value: 90131, of: 31 } },
    31
  );
  assert.match(html, /第 7 \/ 31/);
  assert.match(html, /第 4 \/ 31/);
  assert.ok(!html.includes("[object Object]"), "排名对象被直接插进了模板");
});

test("排名的分母是有该指标的行政区数，不是总数", () => {
  const html = yieldGrid(
    NATION,
    { ecology: 61.36 },
    { ecology: { rank: 2, value: 61.36, of: 7 } },
    31
  );
  assert.match(html, /第 2 \/ 7/, "森林覆盖率只有 7 个省有数据，分母该是 7");
  assert.ok(!html.includes("/ 31</div>"), "不该拿 31 当分母");
});

test("没有排名就不显示排名行", () => {
  const html = yieldGrid(NATION, { population: 6670 }, {}, 31);
  assert.ok(!html.includes("class=\"rank\""), "缺数据不该显示一个假的排名");
});

test("指标本身缺失时显示未获取，不显示 0", () => {
  const html = yieldGrid(NATION, { population: null }, {}, 31);
  assert.match(html, /未获取/);
  assert.ok(!html.includes(">0<"), "缺数据不能被 0 顶替");
});

test("百分比保留一位小数，且 % 前面不留空格", () => {
  const html = yieldGrid(NATION, { ecology: 61.36 }, {}, 31);
  assert.match(html, /61\.4%/);
  assert.ok(!html.includes("61 %"), "百分比不该被取整成 61");
});

test("yieldCell：普通单位把单位交给调用方", () => {
  assert.deepEqual(yieldCell({ unit_label: "万人" }, 6670), { value: "6,670", unit: "万人" });
  assert.deepEqual(yieldCell({ unit_label: "%" }, 61.36), { value: "61.4%", unit: "" });
  assert.deepEqual(yieldCell({ unit_label: "万吨" }, null), { value: "未获取", unit: "" });
});

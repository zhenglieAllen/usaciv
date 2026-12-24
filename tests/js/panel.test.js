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

// ── 县级下钻（countyTable）─────────────────────────────────────────────
//
// 一个方格（边长约 34.6 km）整体记在它中心所在的县，所以：
//   * 小县常常一个方格也没有——这时不能写「0 万人」，那是谎话；
//   * 表里的「方格人口」是方格人口合计，不是统计公报的县人口，
//     口径必须写在表里。

import { countyTable } from "../../web/js/ui/infoPanel.js";

const PREF = { 330100: "杭州市", 330200: "宁波市" };
const prefName = (code) => PREF[code] || "";

test("县表：每县一行，名字、地级市、人口都在", () => {
  const html = countyTable(
    [
      { code: "330109", name: "萧山区", parent: "330100", cells: 3, pop: 471 },
      { code: "330203", name: "奉化区", parent: "330200", cells: 1, pop: 29 },
    ],
    prefName
  );
  assert.match(html, /萧山区/);
  assert.match(html, /杭州市/);
  assert.match(html, /471 万人/);
  assert.match(html, /奉化区/);
  assert.match(html, /宁波市/);
  assert.equal((html.match(/class="county-row"/g) || []).length, 2);
});

test("县表：没有方格的县写明原因，不写「0 万人」", () => {
  const html = countyTable([{ code: "110101", name: "东城区", parent: "110100", cells: 0, pop: null }], prefName);
  assert.match(html, /没有方格中心落在境内/);
  assert.ok(!html.includes("0 万人"), "没有方格不是「0 万人」");
  assert.ok(!html.includes(">0<"), "没有方格不能被 0 顶替");
});

test("县表：人口未知时写「—」", () => {
  const html = countyTable([{ code: "330109", name: "萧山区", parent: "330100", cells: 2, pop: null }], prefName);
  assert.match(html, /—/);
});

test("县表：口径写清楚——不是统计公报的县人口", () => {
  const html = countyTable([{ code: "330109", name: "萧山区", parent: "330100", cells: 3, pop: 471 }], prefName);
  assert.match(html, /不是统计公报的县人口/);
  assert.match(html, /方格边长约 34\.6 km/);
});

test("县表：按人口从多到少排", () => {
  const html = countyTable(
    [
      { code: "330203", name: "奉化区", parent: "330200", cells: 1, pop: 29 },
      { code: "330109", name: "萧山区", parent: "330100", cells: 3, pop: 471 },
    ],
    prefName
  );
  assert.ok(html.indexOf("萧山区") < html.indexOf("奉化区"), "人口多的县应该排在前面");
});

test("县表：超过上限时说明还有多少个县没列出", () => {
  const counties = Array.from({ length: 12 }, (_, i) => ({
    code: `3301${String(i).padStart(2, "0")}`,
    name: `县${i}`,
    parent: "330100",
    cells: 1,
    pop: i,
  }));
  const html = countyTable(counties, prefName, 10);
  assert.equal((html.match(/class="county-row"/g) || []).length, 10);
  assert.match(html, /还有 2 个县未列出/);
});

test("县表：没有县就返回空字符串", () => {
  assert.equal(countyTable([], prefName), "");
  assert.equal(countyTable(null, prefName), "");
});

// 注记的两栏（2026-12-24 那一轮之八）。
//
// 界面注记（note）进 `title`（悬停提示）；档案全文（archive）**绝不进 `title`**——
// 浙江「旅游收入（国内口径）」那一格的档案是 5.8 万字，进 `title` 就是五万八千字
// 的悬停提示。它进一个折叠区。

import { metricRow } from "../../web/js/ui/infoPanel.js";

const ROW_WITH_ARCHIVE = {
  metrics: {
    tourism_revenue_domestic: {
      value: 12179.5,
      unit: "亿元",
      year: 2025,
      source: "省文化和广电和旅游厅《2025年浙江省旅游经济报告》",
      note: "人工核对：这一格是国内口径。\n\n原文：根据短信抽样调查测算，全省旅游综合收入12179.5亿元",
      archive: "⭐⭐⭐ 这一格是历轮查证链的第一段，历历可查的原文在这里。".repeat(40),
    },
  },
};

test("档案全文进折叠区，不进 title", () => {
  const html = metricRow(null, "💰", "旅游收入（国内口径）", ROW_WITH_ARCHIVE, "tourism_revenue_domestic");
  assert.match(html, /<details class="note-archive">/, "档案全文该有一个折叠区");
  assert.match(html, /展开完整查证链/, "折叠区要点明这是完整查证链");
  const title = (html.match(/title="([^"]*)"/) || [])[1] || "";
  assert.ok(!title.includes("历历可查的原文"), "⭐ 档案全文被塞进 title 属性了——那是 DOM 属性，浏览器拿它当悬停提示");
  assert.ok(!title.includes("完整查证链"), "⭐ 折叠区的标题也不该进 title");
});

test("没有档案全文时不加折叠区", () => {
  const html = metricRow(null, "💰", "人口", { metrics: { population: { value: 2180, unit: "万人", year: 2025, source: "北京市统计局", note: "公报原文：年末全市常住人口2180.0万人。" } } }, "population");
  assert.ok(!html.includes("note-archive"), "没有档案就不该有折叠区");
  assert.match(html, /class="stat-row"/, "指标行照旧要渲染");
});

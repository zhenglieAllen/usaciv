// 数字排版（web/js/format.js）——中国数据的「万 / 亿」习惯。
//
// 关键的一条：规范单位里的值已经缩放过一次（人口是「万人」、GDP 是「亿元」），
// 排版时只能再换算一次，不能二次缩放（140629.52 万人写成「14.06万」就错了）。

import test from "node:test";
import assert from "node:assert/strict";

import { cnValue, yieldValue, yieldCell, pct, pctRaw, esc, compact, emph, plain, popShort } from "../../web/js/format.js";

test("理由里的 ** 变成强调，不露出星号", () => {
  assert.equal(emph("**各省公报自己报的**现行值"), "<strong>各省公报自己报的</strong>现行值");
  assert.equal(plain("**各省公报自己报的**现行值"), "各省公报自己报的现行值");
});

test("强调之前先转义，标签挡不住", () => {
  assert.equal(emph("**<script>alert(1)</script>**"), "<strong>&lt;script&gt;alert(1)&lt;/script&gt;</strong>");
  assert.equal(plain("**<b>x</b>**"), "<b>x</b>", "plain 只去星号，不动别的");
  assert.equal(emph("没有成对的星号 ** 留着"), "没有成对的星号 ** 留着");
});

test("万人换算成亿人，不再二次缩放", () => {
  assert.equal(cnValue(140629.52, "万人"), "14.06 亿人");
  assert.equal(cnValue(2183.2, "万人"), "2,183.2 万人");
  assert.equal(cnValue(6016.3, "万人"), "6,016.3 万人");
});

test("亿元换算成万亿元", () => {
  assert.equal(cnValue(1340312.93, "亿元"), "134.03 万亿元");
  assert.equal(cnValue(49843.1, "亿元"), "4.98 万亿元");
  assert.equal(cnValue(6016.3, "亿元"), "6,016.3 亿元");
});

test("没有万/亿前缀的单位按原样排版", () => {
  assert.equal(cnValue(228000, "元/人"), "22.8 万元/人");
  assert.equal(cnValue(49, "所"), "49 所");
  assert.equal(cnValue(3000, "件"), "3000 件");
  assert.equal(cnValue(88.5, "公里"), "88.5 公里", "公里没有万/亿前缀，不做万倍换算");
});

test("百分比原样显示，不乘 100", () => {
  assert.equal(cnValue(65.2, "%"), "65.2%");
  assert.equal(cnValue(25.09, "%"), "25.09%");
});

test("缺数据显示未获取，不显示 0", () => {
  assert.equal(yieldValue(null, null), "未获取");
  assert.equal(yieldValue(null, 0), "0");
  assert.equal(popShort(null), "未获取");
  assert.equal(compact(null), "–");
});

test("pct 把比例变成百分比", () => {
  assert.equal(pct(0.652, 1), "65.2%");
  assert.equal(pct(null), "–");
});

test("pctRaw 排版已经是百分数的值，不再乘 100", () => {
  // 城镇化率 85.0 就是 85%，乘 100 会变成 8500%。
  assert.equal(pctRaw(85), "85%");
  assert.equal(pctRaw(85.0, 2), "85%");
  assert.equal(pctRaw(5.1, 2), "5.1%");
  assert.equal(pctRaw(65.74, 1), "65.7%");
  assert.equal(pctRaw(null), "–");
});

test("转义会挡住 HTML", () => {
  assert.equal(esc('<a href="x">&</a>'), "&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;");
});

test("yieldCell 把数值和单位分开，百分比自己带 %", () => {
  // 森林覆盖率 61.36 取整成 61 就丢了精度。
  assert.deepEqual(yieldCell({ unit_label: "%" }, 61.36), { value: "61.4%", unit: "" });
  assert.deepEqual(yieldCell({ unit_label: "万吨" }, 210000), { value: "210,000", unit: "万吨" });
  assert.deepEqual(yieldCell({ unit_label: "万吨" }, null), { value: "未获取", unit: "" });
});

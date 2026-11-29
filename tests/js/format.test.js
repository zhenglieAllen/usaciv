// 数字排版（web/js/format.js）——中国数据的「万 / 亿」习惯。
//
// 关键的一条：规范单位里的值已经缩放过一次（人口是「万人」、GDP 是「亿元」），
// 排版时只能再换算一次，不能二次缩放（140629.52 万人写成「14.06万」就错了）。

import test from "node:test";
import assert from "node:assert/strict";

import { cnValue, yieldValue, pct, esc, compact, popShort } from "../../web/js/format.js";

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

test("转义会挡住 HTML", () => {
  assert.equal(esc('<a href="x">&</a>'), "&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;");
});

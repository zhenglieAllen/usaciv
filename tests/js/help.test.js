// 帮助页那一行（web/js/app/help.js）。
//
// 这里守的是**形状**：帮助页的键可以是一串（["L", "Shift L"]），也可以只是
// 一个词（扩展的顶栏按钮：["顾问", "读懂地图"]）。两种都要吃得下——
// 扩展装上时传过来的是后者，不认它，帮助页一装扩展就抛异常
// （"keys.map is not a function"），那一版的帮助页再也渲染不出来。

import test from "node:test";
import assert from "node:assert/strict";

import { helpRow } from "../../web/js/app/help.js";

test("键是一串时，每个键各写一个", () => {
  const html = helpRow([["L", "Shift L"], "下一个 / 上一个图层"]);
  assert.match(html, /<kbd>L<\/kbd><kbd>Shift L<\/kbd>/);
  assert.match(html, /下一个 \/ 上一个图层/);
});

test("键只是一个词时，也写得出来", () => {
  const html = helpRow(["顾问", "九位顾问，读懂地图背后的数据"]);
  assert.match(html, /<kbd>顾问<\/kbd>/);
  assert.match(html, /九位顾问，读懂地图背后的数据/);
});

test("键是一个数组时，键是键、说明是说明", () => {
  const html = helpRow([["点击城市"], "打开城市面板"]);
  assert.match(html, /<kbd>点击城市<\/kbd>/);
  assert.match(html, /打开城市面板/);
});

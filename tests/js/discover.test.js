// 发现模块的前端契约（web/js/ext/discover/）。
//
// 这里守一条不变式：**卡片不能让人以为点下去会发生什么它不告诉你的事。**
//
// 出过事的地方正是「借图层」：某个指标没有自己的图层，若卡片写「点一下：地图
// 按『X』着色」，读者就会以为地图上的颜色就是那个指标——其实那个图层画的是
// 另一个指标。所以借了图层的卡片必须明说「该指标没有自己的图层」。
//
// 另外守两件：卡片里的一切都要转义（数据来自 JSON，不该能塞 HTML 进来）；
// 发现指向的图层必须真的存在，且画的确实是那个指标。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { createModel } from "../../web/js/ext/discover/model.js";
import { actionLine, cardHtml, listHtml, tabsHtml, MAX_CHIPS } from "../../web/js/ext/discover/cards.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const DATA = read("../../web/data/discoveries.json");
const LENSES = read("../../web/data/lenses.json").lenses;
const lensById = new Map(LENSES.map((l) => [l.id, l]));

const model = createModel(DATA);

test("四类发现都在，每一类都至少有一条", () => {
  const ids = model.kinds.map((k) => k.id);
  assert.deepEqual(new Set(ids), new Set(["extreme", "gap", "truth", "contrast"]));
  for (const k of ids) assert.ok(model.counts[k] > 0, `${k} 一条都没有`);
});

test("计数与实际条数一致", () => {
  const n = model.list("all").length;
  assert.equal(model.total, n);
  const sum = Object.values(model.counts).reduce((a, b) => a + b, 0);
  assert.equal(sum, n);
});

test("按类过滤，条数对得上", () => {
  for (const k of model.kinds) {
    assert.equal(model.list(k.id).length, model.counts[k.id]);
  }
  assert.equal(model.list("all").length, model.total);
  assert.equal(model.list("没有这一类").length, 0);
});

test("发现指向的图层真的存在，且画的确实是那个指标", () => {
  for (const d of model.list("all")) {
    if (!d.lens) {
      assert.equal(d.borrowed, false, `${d.id} 没有图层，却标着借用`);
      continue;
    }
    const lens = lensById.get(d.lens);
    assert.ok(lens, `${d.id} 指向了不存在的图层 ${d.lens}`);
    if (!d.borrowed) {
      assert.equal(lens.metric, d.metric, `${d.id} 借了别人的图层（${lens.metric}）却没标出来`);
    }
  }
});

test("借了图层的卡片，明说这个指标没有自己的图层", () => {
  const borrowed = model.list("all").filter((d) => d.borrowed);
  for (const d of borrowed) {
    const line = actionLine(d);
    assert.match(line, /没有自己的图层/, `${d.id} 借了图层却没说实话`);
    assert.doesNotMatch(line, /按「.*」着色/, `${d.id} 借了图层却说地图按它着色`);
  }
});

test("不借图层的卡片，说得出点下去地图按什么着色", () => {
  for (const d of model.list("all")) {
    if (!d.lens || d.borrowed) continue;
    const line = actionLine(d);
    assert.match(line, /着色/, `${d.id} 没说点下去会怎样`);
    assert.ok(line.includes(d.lens_name), `${d.id} 没提到那个图层的名字`);
  }
});

test("卡片里的一切都转义了", () => {
  const nasty = {
    id: "x",
    kind: "extreme",
    title: '<img src=x onerror="alert(1)">',
    text: "<script>bad()</script>",
    lens_name: "<b>名</b>",
    focus: ["<i>110000</i>"],
    focus_names: ["<b>北京</b>"],
    stats: [{ label: "<i>l</i>", name: "<i>n</i>", value: "<i>v</i>", unit: "<i>u</i>" }],
  };
  const html = cardHtml(nasty, () => "极值");
  assert.ok(!html.includes("<img"), "标题里的标签被原样输出了");
  assert.ok(!html.includes("<script"), "正文里的标签被原样输出了");
  assert.ok(!html.includes("<b>北京</b>"), "省名里的标签被原样输出了");
  assert.ok(!html.includes("<i>110000</i>"), "省代码里的标签被原样输出了");
  assert.ok(!html.includes("<i>u</i>"), "单位里的标签被原样输出了");
  assert.match(html, /&lt;img/);
  assert.match(html, /&lt;b&gt;北京/);
});

test("每张卡片的焦点省份都有名字", () => {
  for (const d of model.list("all")) {
    assert.equal(d.focus_names.length, d.focus.length, `${d.id} 的省名对不上`);
    for (const n of d.focus_names) assert.ok(n, `${d.id} 少了省名`);
  }
});

test("省名按钮最多摆 MAX_CHIPS 个，多的折成 +N", () => {
  const many = {
    id: "x",
    kind: "gap",
    title: "t",
    text: "x",
    focus: Array.from({ length: 12 }, (_, i) => `c${i}`),
    focus_names: Array.from({ length: 12 }, (_, i) => `省${i}`),
  };
  const html = cardHtml(many, () => "差距");
  const chips = html.match(/class="dc-chip"/g) || [];
  assert.equal(chips.length, MAX_CHIPS);
  assert.match(html, /\+6/); // 12 个省，摆 6 个，其余 6 个折起来
});

test("标签页列出全部四类，还带条数", () => {
  const html = tabsHtml(model, "all");
  assert.match(html, /data-kind="all"/);
  assert.match(html, /data-kind="extreme"/);
  assert.match(html, /data-kind="gap"/);
  assert.match(html, /data-kind="truth"/);
  assert.match(html, /data-kind="contrast"/);
  assert.match(html, new RegExp(`>${model.total}<`));
});

test("列表 HTML 里的卡片数与条数一致", () => {
  for (const k of ["all", ...model.kinds.map((x) => x.id)]) {
    const html = listHtml(model, k);
    const n = (html.match(/class="dc-card"/g) || []).length;
    assert.equal(n, model.list(k).length, `${k} 这一类渲染出来的卡片数不对`);
  }
});

test("未知指标不猜名字", () => {
  assert.equal(model.label("根本没有这一类"), "根本没有这一类");
});

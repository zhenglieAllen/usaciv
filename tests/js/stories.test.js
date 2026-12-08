// 精选故事（web/js/ext/stories/）的前端契约。
//
// 面板是读者看数字的地方，所以这里守三件：
//
//   · **一切都要转义**（数据来自 JSON，不该能塞 HTML 进来）；
//   · **面板不骗人**：一步说了什么，图层画的是什么、点亮哪几个省，都写出来；
//     图层画的不是这一步的指标时（人口图层画的是格子上的人口），那行说明必须
//     出现在面板上。
//   · **地址能来回走**：`grain:2` 拆得开、也拼得回去；不认识的故事不当成地址。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { createModel } from "../../web/js/ext/stories/model.js";
import { actionLine, figureHtml, focusHtml, ledeHtml, stepHtml, tabsHtml } from "../../web/js/ext/stories/cards.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const DATA = read("../../web/data/stories.json");
const LENSES = read("../../web/data/lenses.json").lenses;
const lensById = new Map(LENSES.map((l) => [l.id, l]));

const model = createModel(DATA);

test("故事都在，每一条都有步骤", () => {
  assert.ok(model.total >= 1);
  for (const s of model.stories) {
    assert.ok(s.id);
    assert.ok(s.title);
    assert.ok(s.steps.length, `${s.id} 没有步骤`);
  }
});

test("步骤指向的图层真的存在", () => {
  for (const s of model.stories) {
    for (const st of s.steps) {
      assert.ok(lensById.has(st.lens), `${st.id} 指向了不存在的图层 ${st.lens}`);
    }
  }
});

test("每一步都说得出地图在干什么", () => {
  for (const s of model.stories) {
    for (const st of s.steps) {
      assert.ok(st.lens_name, `${st.id} 没有图层名`);
      assert.ok(st.focus.length, `${st.id} 没有点亮的省`);
      assert.equal(st.focus.length, st.focus_names.length);
      assert.ok(actionLine(st).includes(st.lens_name), `${st.id} 的动作行没提图层`);
    }
  }
});

test("借了别的图层的步骤要写明", () => {
  for (const s of model.stories) {
    for (const st of s.steps) {
      const lens = lensById.get(st.lens);
      if (lens.metric === st.lens_metric) continue;
      assert.ok(st.lens_note, `${st.id} 借了别人的图层却不说明`);
      assert.match(stepHtml(st), /st-lens-note/);
    }
  }
});

test("地址能来回走", () => {
  const s = model.stories[0];
  const encoded = model.encode(s.id, 1);
  const back = model.parse(encoded);
  assert.equal(back.storyId, s.id);
  assert.equal(back.step, 1);
});

test("不认识的故事不当成地址，越界的步数回到第一步", () => {
  assert.equal(model.parse("没有这个故事:2"), null);
  assert.equal(model.parse(""), null);
  const s = model.stories[0];
  assert.equal(model.parse(`${s.id}:999`).step, 0);
  assert.equal(model.parse(`${s.id}:-1`).step, 0);
});

test("正文里的一切都要转义", () => {
  const step = {
    id: "x",
    title: "<b>标题</b>",
    text: "<script>alert(1)</script>",
    stats: [],
    figure: null,
    focus: [],
    focus_names: [],
    source: "",
  };
  const html = stepHtml(step);
  assert.ok(!html.includes("<script>"));
  assert.ok(html.includes("&lt;script&gt;"));
});

test("图：没有行就不画；有行就按最大值画长度", () => {
  assert.equal(figureHtml({ title: "空", rows: [] }), "");
  assert.equal(figureHtml(null), "");
  const html = figureHtml({
    title: "测试",
    unit: "万吨",
    rows: [
      { name: "甲", value: 100, text: "100" },
      { name: "乙", value: 50, text: "50" },
    ],
  });
  assert.match(html, /width:100\.0%/);
  assert.match(html, /width:50\.0%/);
});

test("省的按钮带着代码，点了能打开那个省", () => {
  const html = focusHtml({ focus: ["110000", "440000"], focus_names: ["北京", "广东"] });
  assert.match(html, /data-code="110000"/);
  assert.match(html, /data-code="440000"/);
  assert.match(html, />北京</);
});

test("数摆在一起，单位跟在小字里", () => {
  const html = stepHtml({
    id: "x",
    title: "第一步",
    text: "正文",
    stats: [{ label: "第一", name: "广东", value: "145,847", unit: "亿元" }],
    figure: null,
    focus: [],
    focus_names: [],
    source: "",
  });
  assert.match(html, /第一/);
  assert.match(html, /145,847/);
  assert.match(html, /<i>亿元<\/i>/);
});

test("导语与故事切换", () => {
  const s = model.stories[0];
  assert.match(ledeHtml(s), new RegExp(s.title));
  const tabs = tabsHtml(model, s.id);
  assert.match(tabs, new RegExp(`data-story="${s.id}"`));
  assert.match(tabs, /aria-selected="true"/);
});

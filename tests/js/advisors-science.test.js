// 科技顾问（science）那一节里**写死的口径说明**。
//
// 这一节讲的 `patents` 是**年末仍在有效的国内发明专利**（国家知识产权局
// 《2025知识产权统计年报》表3-2，全国一把尺子），**不是当年的专利授权量**。
//
// 2026-12-14 那一层换成部委那把尺子之后，这几句写死的「专利授权量」就成了
// 假话——而机器判不出来：数据本身没变，变的只是那句话。这里把它钉住。

import test from "node:test";
import assert from "node:assert/strict";

import { science } from "../../web/js/ext/advisors/cn/views.js";

const beijing = {
  key: "110000",
  name: "北京",
  full: "北京市",
  level: "provinces",
  v: { patents: 748036, population: 2180 },
  rec: {
    patents: {
      value: 748036,
      unit: "件",
      year: 2025,
      source: "国家知识产权局《2025知识产权统计年报》表3-2 分地区国内发明专利有效量",
    },
    population: { value: 2180, unit: "万人", year: 2025, source: "北京市统计局" },
  },
};

const data = {
  natRecord: (k) =>
    k === "patents"
      ? {
          value: 6318000,
          unit: "件",
          year: 2025,
          source: "国家统计局《2025年国民经济和社会发展统计公报》",
        }
      : null,
  levels: { provinces: { rows: [beijing] } },
};

test("说的是「有效发明专利」，不是「专利授权量」", () => {
  const html = science.conclusion(data);
  assert.match(html, /有效发明专利/);
  assert.doesNotMatch(html, /授权量/);
});

test("全国那一句带着年份与来源", () => {
  const html = science.conclusion(data);
  assert.match(html, /2025 年全国有效发明专利/);
  assert.match(html, /国家统计局/);
});

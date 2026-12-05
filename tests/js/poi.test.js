// 中国版 POI 提示框（web/js/ext/layers/cn/tips.js）。
//
// 提示框是这一层唯一会说话的地方，所以这里盯住三条规矩：
//
//   1. 数字必须带单位与年份——「8499 万人次（2025）」，不是「8499」；
//   2. 位置近似时必须说明白——按城市中心近似，就写近似；
//   3. 所有插进来的文字都要转义——地名里出现尖括号不能变成 HTML。

import test from "node:test";
import assert from "node:assert/strict";

import { tips } from "../../web/js/ext/layers/cn/tips.js";

const MODEL = {
  w: { cityByCell: new Map([[12, { name: "上海" }]]) },
  data: { poi: { rules: { ports: "港口分级规则", airports: "机场分级规则", railhub: "铁路枢纽规则" } } },
};

const PORT = {
  id: "大连",
  name: "大连港",
  table_name: "大连",
  type: "coastal",
  rank: 3,
  province: "辽宁省",
  state: "辽",
  location: "wikidata",
  metrics: {
    port_throughput: { value: 31930, unit: "万吨", year: 2024, source: "交通运输部", url: "https://x" },
    port_container: { value: 540, unit: "万TEU", year: 2024, source: "交通运输部", url: "https://x" },
  },
};

const AIRPORT = {
  id: "上海/浦东",
  name: "上海浦东国际机场",
  city: "上海",
  hub: true,
  iata: "PVG",
  province: "上海市",
  state: "沪",
  location: "city_centroid",
  metrics: {
    passengers: { value: 84994548, unit: "人次", year: 2025, source: "民航局", url: "https://x" },
    passengers_prev: { value: 71939417, unit: "人次", year: 2024, source: "民航局", url: "https://x" },
  },
};

test("港口提示框：数字带单位与年份，并写明来源口径", () => {
  const html = tips.port(PORT, MODEL);
  assert.match(html, /大连港/);
  assert.match(html, /万吨/);
  assert.match(html, /2024/);
  assert.match(html, /万TEU/);
  assert.match(html, /沿海港口/);
});

test("港口提示框：写明交通运输部表里的名称", () => {
  const html = tips.port(PORT, MODEL);
  assert.match(html, /交通运输部表格中的名称/);
  assert.match(html, /大连/);
});

test("机场提示框：旅客吞吐量带人次与年份，并给出同比", () => {
  const html = tips.airport(AIRPORT, MODEL);
  assert.match(html, /人次/);
  assert.match(html, /2025/);
  assert.match(html, /增/);
  assert.match(html, /18\.1%/);
});

test("机场提示框：写明民航局是否把它列为枢纽机场", () => {
  assert.match(tips.airport(AIRPORT, MODEL), /民航局公布的枢纽机场/);
  assert.match(tips.airport({ ...AIRPORT, hub: false }, MODEL), /非民航局公布的枢纽机场/);
});

test("枢纽机场的提示框写出航线结构", () => {
  const hub = {
    ...AIRPORT,
    metrics: {
      ...AIRPORT.metrics,
      passengers_domestic: { value: 52127314, unit: "人次", year: 2025, source: "民航局", url: "https://x" },
      passengers_hktw: { value: 5131141, unit: "人次", year: 2025, source: "民航局", url: "https://x" },
      passengers_international: { value: 32867234, unit: "人次", year: 2025, source: "民航局", url: "https://x" },
    },
  };
  const html = tips.airport(hub, MODEL);
  assert.match(html, /航线结构/);
  assert.match(html, /国内/);
  assert.match(html, /港澳台地区/);
  assert.match(html, /国际/);
});

test("位置是近似的时候，提示框必须说明", () => {
  const html = tips.airport(AIRPORT, MODEL);
  assert.match(html, /近似/);
  const exact = tips.port(PORT, MODEL);
  assert.match(exact, /维基数据坐标/);
});

test("没有位置的港口写「未获取」，不编一个位置出来", () => {
  const html = tips.port({ ...PORT, location: null, metrics: {} }, MODEL);
  assert.match(html, /未获取/);
  assert.ok(!/万吨/.test(html), "没有数据就不该出现数字");
});

test("铁路枢纽提示框：写出连接线路数和线路名", () => {
  const html = tips.railhub(
    { id: "Q1", name: "北京站", line_count: 8, lines: ["京沪线", "京广线"], province: "北京市", location: "wikidata" },
    MODEL,
  );
  assert.match(html, /北京站/);
  assert.match(html, /8/);
  assert.match(html, /京沪线/);
});

test("提示框把地名里的尖括号转义掉", () => {
  const html = tips.port({ ...PORT, name: "<script>x</script>" }, MODEL);
  assert.ok(!html.includes("<script>"), "地名不能被当成 HTML 注入");
  assert.match(html, /&lt;script&gt;/);
});

test("符号被挪到相邻方格时补一句中文说明", () => {
  const note = tips.movedNote({ cell: 12 }, MODEL);
  assert.match(note, /相邻方格/);
  assert.match(note, /上海/);
});

// 能源顾问（energy）那一节里**写死的口径说明**。
//
// 这一节讲两件不同的事，读者最容易把它们混起来：
//
//   * 《中国统计年鉴2025》表9-19 的三列——**原煤、天然气、焦炭**。同一张表、
//     同一时点（2024 年）、同一口径，**三列之间可以横向比**（山西的焦炭与河北的
//     焦炭比得）。全国那一行分别是 47.81 亿吨、2464.51 亿立方米、48927.25 万吨。
//   * 各省公报自己报的**那一个矿种**（河北与海南是铁矿石原矿、山西与内蒙古是
//     原煤、辽宁与吉林与黑龙江与广东是原油、贵州是原铝）——单位都是万吨，量的
//     却是四种不同的东西，**不能横向排名**。
//
// 这两件事写在同一节里，所以话必须说准。

import test from "node:test";
import assert from "node:assert/strict";

import { energy } from "../../web/js/ext/advisors/cn/views.js";

const beijing = {
  key: "110000",
  name: "北京",
  full: "北京市",
  level: "provinces",
  v: {
    electricity: 455.64,
    population: 2180,
    coal_output: null,
    natural_gas_output: null,
    coke_output: null,
    mineral_output: 0,
  },
  rec: {
    electricity: { value: 455.64, unit: "亿千瓦时", year: 2024, source: "国家统计局" },
    population: { value: 2180, unit: "万人", year: 2025, source: "北京市统计局" },
    mineral_output: { value: 0, unit: "万吨", year: 2024, source: "北京市统计局" },
  },
};

const nat = {
  electricity: { value: 100868.81, unit: "亿千瓦时", year: 2024, source: "国家统计局《中国统计年鉴2025》表9-19" },
  coal_output: { value: 478100, unit: "万吨", year: 2024, source: "国家统计局《中国统计年鉴2025》表9-19" },
  natural_gas_output: { value: 2464.51, unit: "亿立方米", year: 2024, source: "国家统计局《中国统计年鉴2025》表9-19" },
  coke_output: { value: 48927.25, unit: "万吨", year: 2024, source: "国家统计局《中国统计年鉴2025》表9-19" },
  hydro_output: { value: 14256.82, unit: "亿千瓦时", year: 2024, source: "国家统计局《中国统计年鉴2025》表9-19" },
};

const data = {
  natRecord: (k) => nat[k] ?? null,
  levels: { provinces: { rows: [beijing] } },
};

test("表9-19 的三列都说了，并写明可以横向比", () => {
  const html = energy.conclusion(data);
  assert.match(html, /表9-19/);
  assert.match(html, /原煤产量/);
  assert.match(html, /天然气产量/);
  assert.match(html, /焦炭产量/);
  assert.match(html, /可以横向比/);
});

test("三列各带全国那个数与年份", () => {
  const html = energy.conclusion(data);
  // 排版成中文习惯：天然气 2464.51 → 「2,464.51 亿立方米」，焦炭 48927.25 万吨
  // → 「4.89 亿吨」，原煤 478100 万吨 → 「47.81 亿吨」。
  assert.match(html, /2,464\.51/);
  assert.match(html, /4\.89 亿吨/);
  assert.match(html, /47\.81 亿吨/);
});

test("水电是发电量里的那一部分，那句话要说出来", () => {
  const html = energy.conclusion(data);
  assert.match(html, /水电发电量/);
  assert.match(html, /其中/);
  assert.match(html, /14256\.82|1\.43 万亿千瓦时/);
});

test("各省公报那一格仍然说「不能横向排名」", () => {
  const html = energy.conclusion(data);
  assert.match(html, /不能横向排名/);
});

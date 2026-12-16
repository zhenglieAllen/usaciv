// 城市详情面板「文旅」那一节：旅游收入有两个口径，面板上是两行。
//
// 这一层的数分两格：`tourism_revenue`（全口径，含入境游客的花费）与
// `tourism_revenue_domestic`（只算国内游客那一半）。面板上：
//   * **全口径那一行总摆着**——它是这一项的主要指标，本市没发布过全口径的数时
//     写「未获取」，原因挂在悬停上（与面板里别的指标一个做法）；
//   * **国内口径那一行是「本市报了才摆出来」**——与第二个专利数（`patents_local`）
//     一个做法：它是分项，不是每座城市都有的那一项。
//
// 面板上要守五头：
//   * 两个口径都有数时，两行都在，各带各的数值；
//   * 只报得出国内口径的城市：全口径那一行写「未获取」并带着原因，国内那一行
//     摆着数；
//   * 只报得出全口径的城市：国内那一行**不摆**（否则读者以为每个城市都有两个数）；
//   * 两个数都没有时写「未获取」，不是 0；
//   * 底下那句话说得出「这两个口径不是一回事」，悬停文字是那一格的注记。

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { economy } from "../../web/js/ext/cityView/cn/screen.js";
import { plain } from "../../web/js/format.js";

/** 这一节里的每一行：标签、数值、悬停文字。 */
const statRows = (html) => {
  const titles = [...html.matchAll(/<div class="cv-stat" title="([^"]*)"/g)].map((m) => m[1]);
  const values = [...html.matchAll(/<span class="sv"><b>([^<]*)<\/b>/g)].map((m) => m[1]);
  const labels = [...html.matchAll(/<span class="sl">[\s\S]*?<\/svg>([^<]*)<\/span>/g)].map((m) => m[1]);
  return titles.map((title, i) => ({ title, value: values[i], label: labels[i] }));
};

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
//: 建成的那 37 座城——闸门要守的是**界面上真正出现的东西**，不是几行造出来的例子。
const CITIES = read("../../web/data/cities.json");

//: 全口径那一行的标签（`</span>` 紧跟着，说明它是「旅游收入」这一行的末尾）。
const FULL_ROW = /旅游收入<\/span>/;
//: 国内口径那一行的标签。
const DOMESTIC_ROW = /旅游收入（国内口径）<\/span>/;

const city = (metrics, gaps) => ({
  id: "310000",
  name: "上海",
  full: "上海市",
  metrics,
  gaps,
});

const list = [city({})];

const full = (extra) => ({
  value: 6723.65, unit: "亿元", year: 2025,
  source: "上海市文化和旅游局《上海市都市旅游创新发展“十五五”规划》",
  note: "人工核对原文：主要指标表里写的是「旅游总收入（亿元） 6723.65」",
  ...extra,
});

const domestic = (extra) => ({
  value: 5666.81, unit: "亿元", year: 2025,
  source: "《2025年上海市国民经济和社会发展统计公报》",
  note: "公报原文：国内旅游收入5666.81亿元，增长14.0%",
  ...extra,
});

test("两个口径都有数时，两行都摆出来", () => {
  const html = economy({
    city: city({ tourism_revenue: full(), tourism_revenue_domestic: domestic() }),
    cityList: list,
  });
  assert.match(html, FULL_ROW);
  assert.match(html, DOMESTIC_ROW);
  assert.match(html, /6,723\.65 亿元/);
  assert.match(html, /5,666\.81 亿元/);
  // 两行各带自己的年份
  assert.ok((html.match(/2025 年/g) || []).length >= 2);
});

test("只报得出国内口径的城市：全口径那行写「未获取」并带着原因", () => {
  const html = economy({
    city: city(
      {
        tourism_revenue: { value: null, unit: "亿元", year: null, source: "", note: "" },
        tourism_revenue_domestic: domestic({ value: 2356.7 }),
      },
      { tourism_revenue: "全口径（含入境）的数本市没发布过。" },
    ),
    cityList: list,
  });
  assert.match(html, FULL_ROW);
  assert.match(html, DOMESTIC_ROW);
  assert.match(html, /2,356\.7 亿元/);
  // 全口径那一格空着：写「未获取」，不是 0，悬停上是原因
  assert.match(html, /未获取/);
  assert.doesNotMatch(html, />0</);
  assert.match(html, /全口径（含入境）的数本市没发布过/);
});

test("只报得出全口径的城市：国内那一行不摆", () => {
  const html = economy({
    city: city({ tourism_revenue: full() }),
    cityList: list,
  });
  assert.match(html, FULL_ROW);
  assert.doesNotMatch(html, DOMESTIC_ROW);
});

test("两个口径都没有时写「未获取」，不是 0", () => {
  const html = economy({ city: city({}), cityList: list });
  assert.match(html, /未获取/);
  assert.doesNotMatch(html, />0</);
});

test("底下那句话说得出这两个口径不是一回事", () => {
  const html = economy({ city: city({}), cityList: list });
  assert.match(html, /全口径/);
  assert.match(html, /国内口径/);
});

test("悬停文字是那一格的注记（写着它量的是哪一半）", () => {
  const html = economy({
    city: city({ tourism_revenue_domestic: domestic() }),
    cityList: list,
  });
  // 注记整条进悬停文字——读者把鼠标放上去就知道这一格是「只是国内那一半」
  assert.match(html, /国内旅游收入5666\.81亿元/);
});

test("每一座城：全口径那行总在，国内口径那行「报了才摆」", () => {
  for (const c of CITIES) {
    const rows = statRows(economy({ city: c, cityList: CITIES }));
    const full = rows.find((r) => r.label === "旅游收入");
    assert.ok(full, `${c.name} 的「文旅」一节没有全口径那一行`);
    const domestic = rows.find((r) => r.label === "旅游收入（国内口径）");
    const hasDomestic = (c.metrics?.tourism_revenue_domestic || {}).value != null;
    if (hasDomestic) {
      assert.ok(domestic, `${c.name} 有国内口径的数，却没摆出那一行`);
      assert.notEqual(domestic.value, "未获取", `${c.name} 的国内口径那一行写着「未获取」`);
    } else {
      assert.equal(domestic, undefined, `${c.name} 没有国内口径的数，却摆出了那一行`);
    }
    const hasFull = (c.metrics?.tourism_revenue || {}).value != null;
    if (hasFull) {
      assert.notEqual(full.value, "未获取", `${c.name} 有全口径的数，格子里却写着「未获取」`);
      assert.match(full.title, /./, `${c.name} 的全口径那一行没有悬停说明`);
    } else {
      // 空着的那一行：写「未获取」，不是 0，悬停上是原因
      assert.equal(full.value, "未获取", `${c.name} 没有全口径的数，格子里却没有「未获取」`);
      const reason = (c.gaps || {}).tourism_revenue;
      assert.ok(reason, `${c.name} 的全口径那一格空着，却没有理由`);
      assert.ok(
        full.title.includes(plain(reason)),
        `${c.name} 的全口径那一格空着，悬停上却没有原因：${reason.slice(0, 40)}`,
      );
    }
  }
});

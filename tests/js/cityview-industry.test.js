// 城市详情面板「产业与科技」那一节里的有效发明专利。
//
// 专利这一层有两个官方数：
//   * `patents`——国家知识产权局《2025知识产权统计年报》表3-2，全国一把尺子；
//   * `patents_local`——本市公报自己报的那一份。
//
// 绝大多数城市两个数差得极小（0.00%～0.10%，对账的零头），并排摆两行只会让
// 读者问哪个对；差得看得见时（超过 1%）才并排摆出来——西安差 1.46%。
//
// 面板上要守三头：
//   * 并排的时候两行都在，数字都在；
//   * 不并排的时候**不摆出那一行**（否则读者以为每个城市都有两个数）；
//   * 底下那句话说得出「为什么有的城市有两行」。

import test from "node:test";
import assert from "node:assert/strict";

import { industry } from "../../web/js/ext/cityView/cn/screen.js";

const city = (metrics) => ({
  id: "610100",
  name: "西安",
  full: "西安市",
  metrics,
});

const list = [city({})];

test("两个官方数差得看得见时，两行都摆出来", () => {
  const html = industry({
    city: city({
      patents: { value: 126494, unit: "件", year: 2025, source: "国家知识产权局《2025知识产权统计年报》表3-2" },
      patents_local: { value: 124675, unit: "件", year: 2025, source: "《西安市2025年国民经济和社会发展统计公报》" },
    }),
    cityList: list,
  });
  // 全国一把尺子的那一行（件按惯例排成「万件」：126494 → 12.65 万件）
  assert.match(html, /有效发明专利/);
  assert.match(html, /12\.65 万件/);
  // 本市公报那一行
  assert.match(html, /有效发明专利（本市公报）/);
  assert.match(html, /12\.47 万件/);
});

test("只有一个官方数时，不摆出并排那一行", () => {
  const html = industry({
    city: city({
      patents: { value: 179462, unit: "件", year: 2025, source: "国家知识产权局《2025知识产权统计年报》表3-2" },
    }),
    cityList: list,
  });
  assert.match(html, /17\.95 万件/);
  // 「本市公报」那一行不该出现（否则读者以为每个城市都有两个数）
  assert.doesNotMatch(html, /有效发明专利（本市公报）/);
});

test("两个数都没有时写「未获取」，不是 0", () => {
  const html = industry({ city: city({}), cityList: list });
  assert.match(html, /未获取/);
  assert.doesNotMatch(html, />0</);
});

test("底下那句话说得出两个出处与并排的门槛", () => {
  const html = industry({
    city: city({ patents: { value: 126494, unit: "件", year: 2025, source: "国家知识产权局" } }),
    cityList: list,
  });
  assert.match(html, /国家知识产权局/);
  assert.match(html, /1%/);
});

test("悬停看得见两个官方数差多少", () => {
  // 两个数并排摆着，读者还得知道它们差多少——那句话在记录的注记里，
  // 悬停（title）要把它显示出来。
  const html = industry({
    city: city({
      patents: {
        value: 126494, unit: "件", year: 2025, source: "国家知识产权局",
        note: "两个出处的数对不上——差 1819 件（1.46%），这一格用部委那一份。",
      },
      patents_local: {
        value: 124675, unit: "件", year: 2025, source: "西安市统计局",
        note: "本市自己报的那一份。差 1819 件（1.46%）。",
      },
    }),
    cityList: list,
  });
  assert.match(html, /1\.46%/);
});

// 城市详情面板「交通·能源·生态」那一节里的发电量。
//
// 城市那一层的发电量有两把尺子：
//   * `electricity`——全国一把尺子的全社会发电量（34 座城市里只有呼和浩特有，
//     因为全国只有内蒙古的年鉴给得出分市的这个口径）；
//   * `electricity_local`——本市公报自己报的那个数（多半是规模以上工业）。
//
// 面板上要把两把尺子都摆出来，并写明各自是哪一把：只显示一个数，读者就
// 不知道它是与省那一层可比的，还是另一把尺子。

import test from "node:test";
import assert from "node:assert/strict";

import { transport } from "../../web/js/ext/cityView/cn/screen.js";

const city = (metrics) => ({
  id: "150100",
  name: "呼和浩特",
  full: "呼和浩特市",
  metrics,
});

const list = [city({})];

test("两把尺子都在时，面板把两行都摆出来", () => {
  const html = transport({
    city: city({
      electricity: { value: 764.67, unit: "亿千瓦时", year: 2024, source: "《内蒙古统计年鉴2025》表19-35" },
      electricity_local: { value: 735.7, unit: "亿千瓦时", year: 2025, source: "《2025年呼和浩特市统计公报》" },
    }),
    cityList: list,
  });
  // 全国一把尺子的那一行
  assert.match(html, /发电量/);
  assert.match(html, /764\.67/);
  // 本市公报那一行
  assert.match(html, /公报口径发电量/);
  assert.match(html, /735\.7/);
});

test("只有本市公报那一把时，不摆出全国那一把的空行", () => {
  const html = transport({
    city: city({
      electricity_local: { value: 409.89, unit: "亿千瓦时", year: 2025, source: "《2025年广州市统计公报》" },
    }),
    cityList: list,
  });
  assert.match(html, /公报口径发电量/);
  assert.match(html, /409\.89/);
  // 「发电量」那一行不该出现（否则读者会以为那是全国一把尺子的数）
  assert.doesNotMatch(html, />发电量</);
});

test("两把尺子都没有时写「未获取」，不是 0", () => {
  const html = transport({ city: city({}), cityList: list });
  assert.match(html, /公报口径发电量/);
  assert.match(html, /未获取/);
});

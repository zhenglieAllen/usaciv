// 历年时间轴的表格（web/js/ui/history.js）。
//
// 时间轴上的每一个数都带着自己的出处链接——读者要能一路点回那份公报里的
// 那一句。所以这里守住三件事：
//   1. 没有指标就没有表格（空串，不是空壳）；
//   2. 每个数都是一个链接，链接就是它自己的出处；
//   3. 缺的那一年是「—」，不是 0，也不是拿别的年份顶上来。

import test from "node:test";
import assert from "node:assert/strict";

import { historyTable, historyFor } from "../../web/js/ui/history.js";

const series = {
  gdp: [
    { year: 2024, value: 18500.81, unit: "亿元", source: "南京市统计局《南京市2024年国民经济和社会发展统计公报》", url: "https://example.gov.cn/2024", label: "地区生产总值" },
    { year: 2025, value: 19428.78, unit: "亿元", source: "南京市统计局《南京市2025年国民经济和社会发展统计公报》", url: "https://example.gov.cn/2025", label: "地区生产总值" },
  ],
  urbanization_rate: [
    { year: 2025, value: 87.5, unit: "%", source: "南京市统计局", url: "https://example.gov.cn/2025", label: "城镇化率" },
  ],
};

test("没有指标就没有表格", () => {
  assert.equal(historyTable({}), "");
  assert.equal(historyTable(null), "");
});

test("每个数都是链接，链接是它自己的出处", () => {
  const html = historyTable(series);
  assert.ok(html.includes('href="https://example.gov.cn/2024"'), "2024 年那个数要链到 2024 年那份公报");
  assert.ok(html.includes('href="https://example.gov.cn/2025"'), "2025 年那个数要链到 2025 年那份公报");
  assert.ok(html.includes("南京市统计局《南京市2024年国民经济和社会发展统计公报》"), "链接的提示是那份公报的名");
});

test("缺的那一年是破折号，不是 0", () => {
  const html = historyTable(series);
  assert.ok(html.includes("—"), "缺 2024 年的那个指标要留空");
  assert.ok(!html.includes(">0<"), "不能拿 0 顶上去");
});

test("年份按顺序排，指标名用中文", () => {
  const html = historyTable(series);
  assert.ok(html.indexOf("<th>2024</th>") < html.indexOf("<th>2025</th>"), "年份要从早到晚");
  assert.ok(html.includes("地区生产总值"), "指标名用中文");
  assert.ok(html.includes("城镇化率"));
});

test("变化是最后一个点对第一个点", () => {
  const html = historyTable(series);
  // 19428.78 / 18500.81 - 1 = 5.01%
  assert.ok(html.includes("+5.0%"), `变化算错了：${html}`);
});

test("比率的变化看百分点，不看相对变化", () => {
  // 城镇化率 4.5% → 4.6%：是「+0.1 个百分点」，写成「+2.2%」会把它讲反。
  const html = historyTable({
    rate: [
      { year: 2024, value: 4.5, unit: "%", source: "某统计局", url: "https://example.gov.cn/2024", label: "城镇调查失业率" },
      { year: 2025, value: 4.6, unit: "%", source: "某统计局", url: "https://example.gov.cn/2025", label: "城镇调查失业率" },
    ],
  });
  assert.ok(html.includes("+0.1个百分点"), `比率的变化写错了：${html}`);
  assert.ok(!html.includes("+2.2%"), "比率不该写相对变化");
});

test("historyFor 按范围与代码取", () => {
  const history = { provinces: { "320000": series }, cities: {} };
  assert.ok(historyFor(history, "provinces", "320000").includes("地区生产总值"));
  assert.equal(historyFor(history, "cities", "320000"), "");
  assert.equal(historyFor(history, "provinces", "110000"), "");
  assert.equal(historyFor(null, "provinces", "320000"), "");
});

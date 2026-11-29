// 中国指标字典（web/js/ext/cn/metrics.js）——顾问面板和城市详情面板共用一份。
//
// 这里守三件事：
//   1. 指标名不重复，中文名和单位都写全；
//   2. 缺数据时必须显示「未获取」，数据不足时必须原样说出那句话；
//   3. 规范单位和 Python 侧 pipeline/core/stats.py 的 CANONICAL_UNITS 一致
//      （跨语言一致性由 tests/test_cn_lenses.py 从 Python 侧再查一遍）。

import test from "node:test";
import assert from "node:assert/strict";

import {
  INSUFFICIENT,
  MISSING,
  METRICS,
  METRIC,
  metricLabel,
  metricUnit,
  metricLens,
} from "../../web/js/ext/cn/metrics.js";

test("指标名不重复", () => {
  const keys = METRICS.map((m) => m.key);
  assert.equal(new Set(keys).size, keys.length);
});

test("每个指标都有中文名、单位、分组", () => {
  for (const m of METRICS) {
    assert.ok(m.key, "缺少 key");
    assert.ok(m.label, `${m.key} 缺少中文名`);
    assert.ok(m.unit, `${m.key} 缺少单位`);
    assert.ok(m.group, `${m.key} 缺少分组`);
  }
});

test("百分比指标的写法是 0–100，不是 0–1", () => {
  const percents = METRICS.filter((m) => m.unit === "%").map((m) => m.key);
  assert.ok(percents.includes("urbanization_rate"));
  assert.ok(percents.includes("forest_cover"));
});

test("查不到指标时回退到 key，不编名字", () => {
  assert.equal(metricLabel("population"), "常住人口");
  assert.equal(metricLabel("no_such_metric"), "no_such_metric");
  assert.equal(metricUnit("population"), "万人");
  assert.equal(metricUnit("no_such_metric"), "");
  assert.equal(metricLens("no_such_metric"), null);
});

test("指标查表可用", () => {
  assert.equal(METRIC.get("gdp").label, "地区生产总值");
  assert.equal(METRIC.get("gdp").lens, "gdp");
});

test("缺数据的两种说法是固定的", () => {
  assert.equal(MISSING, "未获取");
  assert.equal(INSUFFICIENT, "当前数据不足，无法进行可靠判断。");
});

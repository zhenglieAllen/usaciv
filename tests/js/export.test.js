// 导出（web/js/ext/export/）的前端契约。
//
// 导出的表是别人拿去用的数，所以这里守四件事：
//
//   · **CSV 合法**：字段里有逗号、引号、换行要加引号，里面的引号写成两个；
//     文件开头有 BOM，中文在 Excel 里才不是乱码。
//   · **公式不执行**：以 = + - @ 开头的字符串会被电子表格当公式跑，前头加单引号。
//   · **单位统一**：原文写「人」的，规范单位是「万人」，导出时换算。
//   · **缺的不是 0**：没拿到的指标值那一格空着，状态列写「未获取」。

import test from "node:test";
import assert from "node:assert/strict";

import {
  ALL_COLUMNS,
  BOM,
  LENS_COLUMNS,
  UNIT_SCALE,
  allRows,
  canonicalValue,
  csvField,
  csvRow,
  lensRows,
  toCsv,
} from "../../web/js/ext/export/table.js";

const states = [
  {
    code: "110000",
    short: "北京",
    name: "北京市",
    metrics: {
      population: { value: 2180, unit: "万人", year: 2025, source: "北京公报", url: "https://a.test" },
      gdp: { value: 52073.4, unit: "亿元", year: 2025, source: "北京公报", url: "https://a.test" },
      university_students: { value: 183376, unit: "人", year: 2024, source: "宁夏公报", url: "https://b.test" },
      university_students_yearbook: { value: 66.5412, unit: "万人", year: 2024, source: "年鉴表21-14", url: "https://d.test" },
    },
  },
  {
    code: "460000",
    short: "海南",
    name: "海南省",
    metrics: {
      population: { value: 1055, unit: "万人", year: 2025, source: "海南公报", url: "https://c.test" },
    },
  },
];

test("BOM 是 Excel 认的那个标记", () => {
  assert.equal(BOM, "﻿");
});

test("带逗号、引号、换行的字段要加引号", () => {
  assert.equal(csvField("北京,天津"), '"北京,天津"');
  assert.equal(csvField('他说"好"'), '"他说""好"""');
  assert.equal(csvField("第一行\n第二行"), '"第一行\n第二行"');
});

test("数字照写，不加引号", () => {
  assert.equal(csvField(2180), "2180");
  assert.equal(csvField(2180.5), "2180.5");
});

test("空值是空格子，不是 0 也不是 null", () => {
  assert.equal(csvField(null), "");
  assert.equal(csvField(undefined), "");
});

test("以 = + - @ 开头的字符串要挡住公式", () => {
  assert.equal(csvField("=1+1"), "'=1+1");
  assert.equal(csvField("-2+3"), "'-2+3");
  assert.equal(csvField("@SUM(A1)"), "'@SUM(A1)");
  assert.equal(csvField("+1"), "'+1");
  // 负数是数，不是字符串，不挡。
  assert.equal(csvField(-12), "-12");
});

test("一行用逗号连起来", () => {
  assert.equal(csvRow(["甲", 1, null, "乙,丙"]), '甲,1,,"乙,丙"');
});

test("整张表：表头用中文名，行尾 CRLF，末尾有换行", () => {
  const csv = toCsv([{ key: "a", label: "省份" }, { key: "b", label: "数值" }], [{ a: "北京", b: 1 }]);
  assert.equal(csv, "省份,数值\r\n北京,1\r\n");
});

test("单位换算：人 → 万人", () => {
  assert.equal(canonicalValue("university_students", 183376, "人"), 18.3376);
  assert.equal(canonicalValue("university_students", 18.3376, "万人"), 18.3376);
});

test("换不成的单位不换——返回 null，不是一个量级不对的数", () => {
  assert.equal(canonicalValue("gdp", 5, "块"), null);
  assert.equal(canonicalValue("gdp", null, "亿元"), null);
});

test("比例表里没有的指标不乱换", () => {
  // forest_cover 没有别的单位写法，% 就是 %.
  assert.equal(canonicalValue("forest_cover", 58.58, "%"), 58.58);
  assert.equal(Object.keys(UNIT_SCALE).length > 0, true);
});

test("当前图层那张表：没拿到的省排在最后，值空着，状态写「未获取」", () => {
  const rows = lensRows(states, "grain_output");
  assert.equal(rows.length, 2);
  for (const r of rows) {
    assert.equal(r.value, null);
    assert.equal(r.status, "未获取");
    assert.equal(r.unit, "万吨");
  }
});

test("当前图层那张表：有数的按数从大到小，单位是规范单位", () => {
  const rows = lensRows(states, "population");
  assert.deepEqual(
    rows.map((r) => r.province),
    ["北京", "海南"]
  );
  assert.equal(rows[0].value, 2180);
  assert.equal(rows[0].unit, "万人");
  assert.equal(rows[0].status, "");
  assert.equal(rows[0].year, 2025);
  assert.equal(rows[0].source, "北京公报");
});

test("当前图层那张表：单位换了，规范单位记在 unit 一列", () => {
  const rows = lensRows(states, "university_students");
  assert.equal(rows.length, 2);
  assert.equal(rows[0].value, 18.3376);
  assert.equal(rows[0].unit, "万人");
});

test("全部指标那张长表：没拿到的指标不写行", () => {
  const rows = allRows(states);
  const keys = rows.map((r) => `${r.province}·${r.metric}`);
  assert.ok(keys.includes("北京·常住人口"));
  assert.ok(keys.includes("海南·常住人口"));
  assert.ok(!keys.some((k) => k.includes("粮食产量")), "没拿到的指标不该有行");
  // 换过的单位也是规范单位。
  const nx = rows.find((r) => r.metric === "在校大学生（公报口径）");
  assert.equal(nx.value, 18.3376);
  assert.equal(nx.unit, "万人");
  // 两把尺子各占一行，谁也不顶掉谁。
  const yb = rows.find((r) => r.metric === "本专科在校生（年鉴表21-14）");
  assert.equal(yb.value, 66.5412);
  assert.equal(yb.unit, "万人");
});

test("两张表的列是一样的那几列", () => {
  const keys = (cols) => cols.map((c) => c.key);
  for (const k of ["province", "metric", "value", "unit", "year", "source", "url"]) {
    assert.ok(keys(LENS_COLUMNS).includes(k));
    assert.ok(keys(ALL_COLUMNS).includes(k));
  }
});

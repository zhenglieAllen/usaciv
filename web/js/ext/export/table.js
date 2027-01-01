// 导出用的表：把省档案摊成 CSV。
//
// 纯函数，不碰 DOM（这样能在 node 里直接测）。
//
// 四件容易出错的事，这里都管了：
//
//   · **单位统一**。各省公报表述不同（有人写「18.3 万人」，有人写「183376 人」），
//     导出的表里同一个指标必须只有一个单位，否则排序、求和都是错的。比例表
//     照抄 pipeline/core/stats.py 的 UNIT_SCALE，两边不一样会被测试逮住。
//   · **没拿到的不写 0**。缺的那一项值那一格留空，状态列写「未获取」。
//   · **CSV 的引号**。字段里有逗号、引号、换行都要加引号，里面的引号写成两个。
//   · **电子表格的公式**。以 = + - @ 开头的字符串会被 Excel 当成公式执行，
//     前面加一个单引号挡掉（数字不受影响，只挡字符串）。

import { metricLabel, metricUnit } from "../cn/metrics.js";

/** Excel 认的 UTF-8 标记：没有它，中文在 Excel 里是乱码。 */
export const BOM = "﻿";

/** 单位 → 换算成规范单位的倍数。镜像 pipeline/core/stats.py 的 UNIT_SCALE。 */
export const UNIT_SCALE = {
  population: { 人: 1e-4, 万人: 1, 亿人: 1e4 },
  gdp: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  gdp_primary: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  gdp_secondary: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  gdp_tertiary: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  gdp_tertiary_culture: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  tourism_revenue: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  tourism_revenue_domestic: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  rnd_spend: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  rnd_spend_industrial: { 元: 1e-8, 万元: 1e-4, 亿元: 1, 万亿元: 1e4 },
  university_students: { 人: 1e-4, 万人: 1, 亿人: 1e4 },
  university_students_yearbook: { 人: 1e-4, 万人: 1, 亿人: 1e4 },
  patents: { 件: 1, 万件: 1e4 },
  patents_local: { 件: 1, 万件: 1e4 },
  natural_gas_output: { 立方米: 1e-8, 万立方米: 1e-4, 亿立方米: 1 },
  coke_output: { 吨: 1e-4, 万吨: 1 },
  coal_output: { 吨: 1e-4, 万吨: 1, 亿吨: 1e4 },
  new_jobs: { 人: 1e-4, 万人: 1 },
  employed: { 人: 1e-4, 万人: 1 },
  green_cover_rate: { "%": 1 },
  green_space_rate: { "%": 1 },
  park_green_per_capita: { 平方米: 1, 公顷: 1e4, "㎡": 1 },
};

const NEEDS_QUOTE = /[",\r\n]/;
const FORMULA = /^[=+\-@\t\r]/;

/**
 * 一个字段写成 CSV 里的样子。
 *
 * null / undefined → 空格子；数字照写；字符串要防公式注入。
 */
export function csvField(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : "";
  let s = String(value);
  if (FORMULA.test(s)) s = `'${s}`;
  if (NEEDS_QUOTE.test(s)) s = `"${s.replace(/"/g, '""')}"`;
  return s;
}

/** 一行。 */
export function csvRow(values) {
  return values.map(csvField).join(",");
}

/**
 * 一张表。
 *
 * columns: [{key, label, get?}] —— 有 get 就用它取，否则用 row[key]。
 * rows: 对象数组。
 * 返回整张表的文本（行尾 CRLF，CSV 的标准行尾）。
 */
export function toCsv(columns, rows) {
  const head = csvRow(columns.map((c) => c.label ?? c.key));
  const body = rows.map((r) => csvRow(columns.map((c) => (c.get ? c.get(r) : r[c.key]))));
  return [head, ...body].join("\r\n") + "\r\n";
}

/**
 * 把一个值换成规范单位下的值。
 *
 * 换不了（单位不认识）时返回 null——**不是**把原值发出去。一个量级不对的数
 * 比没有这个数更坏。
 */
export function canonicalValue(metric, value, unit) {
  if (value === null || value === undefined) return null;
  const canon = metricUnit(metric);
  if (!unit || !canon || unit === canon) return value;
  const scale = (UNIT_SCALE[metric] || {})[unit];
  if (scale === undefined) return null;
  // 六位小数：换算会带上浮点噪声（183376 × 1e-4 = 18.337600000000002），
  // 那是算出来的痕迹，不是数的一部分。
  return Number((value * scale).toFixed(6));
}

const PROVINCE_KEYS = ["short", "name", "code"];

function provinceName(p) {
  for (const k of PROVINCE_KEYS) {
    if (p && p[k]) return p[k];
  }
  return "";
}

/**
 * 当前图层那张表：每个省一行。
 *
 * 这个图层的指标、数值、单位、年份、出处——就是地图上画着的那批数。没拿到的
 * 指标值那一格空着，状态列写「未获取」（不是 0）。
 */
export function lensRows(states, metric) {
  const rows = [];
  for (const p of states || []) {
    const rec = (p.metrics || {})[metric] || null;
    const raw = rec && rec.value !== null && rec.value !== undefined ? rec.value : null;
    const value = raw === null ? null : canonicalValue(metric, raw, rec.unit);
    rows.push({
      province: provinceName(p),
      metric: metricLabel(metric),
      value: value === null ? null : Number(value.toFixed(6)),
      unit: metricUnit(metric),
      year: rec && rec.year ? rec.year : "",
      source: rec && rec.source ? rec.source : "",
      url: rec && rec.url ? rec.url : "",
      status: raw === null ? "未获取" : value === null ? "单位换不成规范单位" : "",
    });
  }
  // 有数的在前，按数从大到小；没数的排在后面（不是 0，是没拿到）。
  rows.sort((a, b) => (b.value === null ? -Infinity : b.value) - (a.value === null ? -Infinity : a.value));
  return rows;
}

/**
 * 全部指标那张长表：省份 × 指标。
 *
 * 没拿到的指标不写行——长表里没有的那一项，就是没拿到。
 */
export function allRows(states) {
  const rows = [];
  for (const p of states || []) {
    const metrics = p.metrics || {};
    for (const metric of Object.keys(metrics)) {
      const rec = metrics[metric] || null;
      const raw = rec && rec.value !== null && rec.value !== undefined ? rec.value : null;
      if (raw === null) continue;
      const value = canonicalValue(metric, raw, rec.unit);
      if (value === null) continue;
      rows.push({
        province: provinceName(p),
        metric: metricLabel(metric),
        value: Number(value.toFixed(6)),
        unit: metricUnit(metric),
        year: rec.year ? rec.year : "",
        source: rec.source || "",
        url: rec.url || "",
      });
    }
  }
  return rows;
}

/** 当前图层那张表的列。 */
export const LENS_COLUMNS = [
  { key: "province", label: "省份" },
  { key: "metric", label: "指标" },
  { key: "value", label: "数值" },
  { key: "unit", label: "单位" },
  { key: "year", label: "年份" },
  { key: "source", label: "来源" },
  { key: "url", label: "链接" },
  { key: "status", label: "状态" },
];

/** 全部指标那张表的列。 */
export const ALL_COLUMNS = [
  { key: "province", label: "省份" },
  { key: "metric", label: "指标" },
  { key: "value", label: "数值" },
  { key: "unit", label: "单位" },
  { key: "year", label: "年份" },
  { key: "source", label: "来源" },
  { key: "url", label: "链接" },
];

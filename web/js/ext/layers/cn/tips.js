// 中国版提示框：港口、机场、铁路枢纽（HTML 字符串；所有数据都转义）。
//
// 每个提示框都写清楚三件事：数字是什么（单位、年份）、数字来自哪里（哪个部门的哪张表）、
// 位置是怎么定的（维基数据坐标，还是按城市中心近似）。
import { esc, int } from "../../../format.js";

const muted = (s) => `<span class="muted">${s}</span>`;

// 港口等级：分级是本项目按货物吞吐量定的展示口径，不是官方等级。
const PORT_TYPE = { coastal: "沿海港口", inland: "内河港口" };

const trim = (x) => String(Math.round(x * 100) / 100);

/**
 * 一个数值按中文习惯排版。
 *
 * 单位里已经带「万」（万吨、万TEU）的，原样写；基本单位（人次、吨、架次）
 * 才折成万/亿——否则「3.19万 万吨」这种话没法读。
 */
function amount(value, unit) {
  if (unit && unit.includes("万")) return int(value);
  const a = Math.abs(value);
  if (a >= 1e8) return trim(value / 1e8) + "亿";
  if (a >= 1e4) return trim(value / 1e4) + "万";
  return int(value);
}

/** 一条指标记录（有值才写出来）。 */
function metric(rec) {
  if (!rec || rec.value == null) return null;
  return `${amount(rec.value, rec.unit || "")} ${esc(rec.unit || "")}（${esc(rec.year ?? "")}）`;
}

/** 位置是怎么定的。 */
function locationNote(rec) {
  if (rec.location === "wikidata") return muted("位置：维基数据坐标（Wikidata，CC0 1.0）。");
  if (rec.location === "city_centroid") {
    const extra = rec.location_note ? ` ${esc(rec.location_note)}` : "";
    return muted(`位置：维基数据未收录该地点的坐标，此处按${esc(rec.province || "所在城市")}的城市中心近似。${extra}`);
  }
  return muted("位置：未获取。");
}

export const tips = {
  port(p, m) {
    const lines = [];
    lines.push(`<b>${esc(p.name)}</b> ${muted(esc([PORT_TYPE[p.type] || "港口", p.province, p.state].filter(Boolean).join(" · ")))}`);
    if (p.table_name && p.table_name !== p.name) {
      lines.push(`交通运输部表格中的名称：${esc(p.table_name)}${p.qualifier ? `（${esc(p.qualifier)}口径）` : ""}`);
    }
    const cargo = metric(p.metrics?.port_throughput);
    if (cargo) lines.push(`货物吞吐量 <b>${cargo}</b>${p.rank ? ` · 在主要港口中排第 ${esc(p.rank)}` : ""}`);
    const foreign = metric(p.metrics?.port_foreign);
    if (foreign) lines.push(`外贸货物吞吐量 ${foreign}`);
    const box = metric(p.metrics?.port_container);
    if (box) lines.push(`集装箱吞吐量 ${box}`);
    lines.push(locationNote(p));
    const rule = m.data.poi?.rules?.ports;
    if (rule) lines.push(muted(esc(rule)));
    return lines.join("<br>");
  },
  airport(a, m) {
    const lines = [];
    lines.push(`<b>${esc(a.name)}</b> ${muted(esc([a.city, a.province, a.state].filter(Boolean).join(" · ")))}`);
    const pax = metric(a.metrics?.passengers);
    const prev = a.metrics?.passengers_prev?.value;
    if (pax) {
      let ch = "";
      if (prev) {
        const r = a.metrics.passengers.value / prev - 1;
        ch = `，比上年${r >= 0 ? "增" : "减"} ${Math.abs(r * 100).toFixed(1)}%`;
      }
      lines.push(`旅客吞吐量 <b>${pax}</b>${ch}${a.passengers_rank ? ` · 全国第 ${esc(a.passengers_rank)}` : ""}`);
    }
    const cargo = metric(a.metrics?.cargo_tons);
    if (cargo) lines.push(`货邮吞吐量 ${cargo}`);
    const mov = metric(a.metrics?.movements);
    if (mov) lines.push(`起降架次 ${mov}`);
    if (a.hub) {
      // 枢纽表给出的航线结构（合计 / 国内 / 港澳台地区 / 国际）。
      const dom = metric(a.metrics?.passengers_domestic);
      const hktw = metric(a.metrics?.passengers_hktw);
      const intl = metric(a.metrics?.passengers_international);
      if (dom || hktw || intl) {
        lines.push(`航线结构：国内 ${dom || "—"}、港澳台地区 ${hktw || "—"}、国际 ${intl || "—"}`);
      }
    }
    lines.push(a.hub ? muted("民航局公布的枢纽机场。") : muted("非民航局公布的枢纽机场。"));
    if (a.iata) lines.push(`IATA 代码 ${esc(a.iata)}`);
    lines.push(locationNote(a));
    const rule = m.data.poi?.rules?.airports;
    if (rule) lines.push(muted(esc(rule)));
    return lines.join("<br>");
  },
  railhub(r, m) {
    const lines = [];
    lines.push(`<b>${esc(r.name)}</b> ${muted(esc([r.province, r.state].filter(Boolean).join(" · ")))}`);
    lines.push(`铁路枢纽 · 连接线路 <b>${esc(r.line_count ?? "—")}</b> 条`);
    if (r.lines?.length) {
      const shown = r.lines.slice(0, 6).map((l) => esc(l)).join("、");
      const more = r.lines.length > 6 ? ` 等 ${r.lines.length} 条` : "";
      lines.push(`线路：${shown}${more}`);
    }
    const rule = m.data.poi?.rules?.railhub;
    if (rule) lines.push(muted(esc(rule)));
    return lines.join("<br>");
  },
  /** 符号被挪到了相邻方格时补一句中文说明。 */
  movedNote(it, m) {
    const city = m.w.cityByCell.get(it.cell);
    const where = city ? `${city.name}所在方格` : "城市方格";
    return `为便于查看，符号画在相邻方格上；其真实位置在${where}内。`;
  },
};

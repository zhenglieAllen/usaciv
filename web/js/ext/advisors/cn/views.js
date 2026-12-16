// 中国的九位顾问 + 数据浏览器。
//
// 每一块数字都来自 web/data 里的真实统计（国家统计局和各省市的《国民经济和社会发展
// 统计公报》），每个数字都带单位、年份和来源。缺数据的地方写「未获取」，
// 判断不出来的地方写「当前数据不足，无法进行可靠判断。」——不猜、不补、
// 不用平均值蒙混过关。
import { esc, cnValue } from "../../../format.js";
import { fin, ratio, el, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { barList, rampLegend, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, selectBox, chips, frameBtn } from "../core/view.js";
import { METRICS, METRIC, INSUFFICIENT, buildCnData, cnHighlight, coverage, describeTop, topBy, recordOf } from "./data.js";

const MISSING = "未获取";
const p = (html) => `<p>${html}</p>`;
const short = (s, n = 22) => (s ? (s.length > n ? s.slice(0, n) + "…" : s) : "");

/** 一个数字，按它自己的单位排版；没有就是「未获取」（不是 0，不是 –）。 */
export function fmtVal(v, key) {
  if (!fin(v)) return MISSING;
  return cnValue(v, METRIC.get(key)?.unit);
}

/** 全国某指标的一句话（年份 + 数字 + 来源）；没有数据返回 null。 */
function natSentence(data, key, label) {
  const rec = data.natRecord(key);
  if (!rec || !fin(rec.value)) return null;
  const name = label || METRIC.get(key)?.label || key;
  return `${rec.year} 年全国${name} ${cnValue(rec.value, rec.unit)}（来源：${rec.source || "未标注"}）`;
}

/** 一句判断：数据齐就说话，不齐就照实说数据不足。 */
function say(ok, text) {
  return ok ? p(text) : p(`<b>${INSUFFICIENT}</b>`);
}

/**
 * 这一节排的是哪一把尺子。
 *
 * 写死「按《统计公报》口径排序」曾经对大多数顾问成立，现在不成立了：森林
 * 那一节排的是《中国统计年鉴2025》表8-21 的第九次清查覆盖率。判据是**这一
 * 节的数实际出自哪里**——所有地区同出一张表就说那张表，否则说各自的出处。
 */
function rulerNote(rows, key, m, tail = "") {
  const srcs = new Set();
  for (const r of rows) {
    const rec = recordOf(r, key);
    if (rec && fin(rec.value) && rec.source) srcs.add(rec.source);
  }
  const what =
    srcs.size === 1
      ? `「${esc([...srcs][0])}」`
      : srcs.size && [...srcs].every((s) => s.includes("统计公报"))
        ? "各自的《统计公报》"
        : "各地各自的出处";
  return `按${what}口径排序，单位 ${m.unit}。${tail}`;
}

/** 排行榜表格的列。 */
function rankColumns(level, key, natValue, maxV) {
  const m = METRIC.get(key);
  const shareOk = fin(natValue) && natValue !== 0 && m.unit !== "%";
  const cols = [
    {
      key: "name", label: level.label, align: "l", value: (r) => r.name,
      html: (r) => `${esc(r.name)}${r.sub && r.sub !== r.full ? ` <span class="sub">${esc(r.sub)}</span>` : ""}`,
      tip: (r) => r.full,
    },
    {
      key: "value", label: m.label, value: (r) => r.v[key], text: (r) => fmtVal(r.v[key], key),
      bar: { max: maxV, color: "rgba(224,181,76,.32)" },
    },
  ];
  if (shareOk) {
    cols.push({
      key: "share", label: "占全国", value: (r) => ratio(r.v[key], natValue) * 100,
      text: (r) => (fin(r.v[key]) ? `${(ratio(r.v[key], natValue) * 100).toFixed(1)}%` : MISSING),
    });
  }
  cols.push({
    key: "year", label: "年份", align: "l", value: (r) => recordOf(r, key)?.year ?? null,
    text: (r) => recordOf(r, key)?.year ?? MISSING,
    tip: (r) => recordOf(r, key)?.source || "",
  });
  return cols;
}

/** 页脚：这个面板用到的指标，每个指标的来源清单（有多少个地区的公报）。 */
function cnFooter(data, keys) {
  const rows = [...data.levels.provinces.rows, ...data.levels.cities.rows];
  const items = keys.map((k) => {
    const m = METRIC.get(k);
    const srcs = new Map();
    let n = 0;
    for (const r of rows) {
      const rec = recordOf(r, k);
      if (!rec || !fin(rec.value)) continue;
      n++;
      if (rec.source) srcs.set(`${rec.source}|${rec.year}`, rec);
    }
    const nat = data.natRecord(k);
    const natSrc = nat?.source ? `<br>全国口径：${esc(nat.source)}（${nat.year} 年）` : "";
    const list = [...srcs.values()];
    const shown = list.slice(0, 3).map((r) => `${esc(short(r.source, 34))}（${r.year} 年）`).join("；");
    const more = list.length > 3 ? `；另有 ${list.length - 3} 个来源（见各地区条目的年份与来源）` : "";
    return `<li><b>${esc(m?.label || k)}</b>：${n}/${rows.length} 个地区有数据。${shown ? `来源：${shown}${more}` : "来源：未标注"}${natSrc}</li>`;
  });
  return `<footer class="adv-sources">
    <h4>数据来源</h4>
    <ul>${items.join("")}</ul>
    <p class="adv-note">所有数字均为公开发布的统计值，未获取的指标显示为「未获取」，不以估计值代替。</p>
  </footer>`;
}

/**
 * 通用顾问面板：全国概览 → 省级排行 → 城市排行 → 地图 → 判断。
 * cfg = {id, title, note, national:[指标], primary:指标, colorKey:指标, color:颜色, conclusion(data)}
 */
function dashboard(ctx, cfg) {
  const { app, data, el: host, link } = ctx;
  const provs = data.levels.provinces;
  const cities = data.levels.cities;
  const key = cfg.primary;
  const m = METRIC.get(key);
  const natRec = data.natRecord(key);
  const natValue = fin(natRec?.value) ? natRec.value : null;

  // --- 全国概览 ---
  const head = section(host, { title: "全国概览", kicker: cfg.title, note: cfg.note || "" });
  const covP = coverage(provs.rows, key);
  const headItems = cfg.national.map((k) => {
    const rec = data.natRecord(k);
    return {
      label: METRIC.get(k)?.label || k,
      value: rec && fin(rec.value) ? cnValue(rec.value, rec.unit) : MISSING,
      sub: rec && fin(rec.value) ? `${rec.year} 年 · ${short(rec.source)}` : "尚未获取全国口径数据",
    };
  });
  head.insertAdjacentHTML("beforeend", tiles(headItems));
  head.insertAdjacentHTML(
    "beforeend",
    `<p class="adv-note">${esc(m.label)}：全国 ${natValue != null ? cnValue(natValue, natRec.unit) : MISSING}；省级行政区有数据 ${covP.n}/${covP.of} 个，城市有数据 ${coverage(cities.rows, key).n}/${cities.rows.length} 个。</p>`
  );

  // --- 省级排行 ---
  const pBody = section(host, {
    title: `${m.label}最高的省级行政区`,
    note: rulerNote(provs.rows, key, m, "鼠标悬停可在地图上定位，点击打开该省级行政区。"),
  });
  const pRows = provs.rows.filter((r) => fin(r.v[key]));
  const pMax = Math.max(1e-12, ...pRows.map((r) => r.v[key]));
  const pTable = createTable(pBody, {
    caption: `省级行政区按${m.label}排序`,
    columns: rankColumns(provs, key, natValue, pMax),
    rows: pRows,
    sort: { key: "value", dir: "desc" },
    rank: true,
    maxHeight: 300,
    search: "搜索省级行政区",
    empty: "还没有拿到这个指标的分省数据。",
    onHover: (r) => link.hover(r ? cnHighlight(provs, [r]) : null),
    onClick: (r) => app.selectState(r.ref, { fly: true }),
  });

  // --- 城市排行 ---
  const cBody = section(host, {
    title: `${m.label}最高的城市`,
    note: `首批 ${cities.rows.length} 座城市。${rulerNote(cities.rows, key, m)}`,
  });
  const cRows = cities.rows.filter((r) => fin(r.v[key]));
  const cMax = Math.max(1e-12, ...cRows.map((r) => r.v[key]));
  const cTable = createTable(cBody, {
    caption: `城市按${m.label}排序`,
    columns: rankColumns(cities, key, natValue, cMax),
    rows: cRows,
    sort: { key: "value", dir: "desc" },
    rank: true,
    maxHeight: 300,
    search: "搜索城市",
    empty: "还没有拿到这个指标的城市数据。",
    onHover: (r) => link.hover(r ? cnHighlight(cities, [r]) : null),
    onClick: (r) => app.selectCity(r.ref, { fly: true }),
  });

  // --- 前十名条形 ---
  const barBody = section(host, { title: `前 ${Math.min(10, pRows.length)} 名`, note: "条形长度按数值线性缩放。" });
  const bars = barList(barBody, {
    ariaLabel: `省级行政区按${m.label}排序`,
    rank: true,
    rows: topBy(provs.rows, key, 10).map((r) => ({
      key: r.key,
      label: r.name,
      sub: recordOf(r, key)?.year ? `${recordOf(r, key).year} 年` : "",
      value: r.v[key],
      text: fmtVal(r.v[key], key),
    })),
    onHover: (r) => link.hover(r ? cnHighlight(provs, [provs.byKey.get(r.key)]) : null),
    onClick: (r) => {
      const row = provs.byKey.get(r.key);
      if (row) app.selectState(row.ref, { fly: true });
    },
  });

  // --- 地图上的圆圈 ---
  const mapBody = section(host, {
    title: "在地图上看",
    note: "圆圈大小 = 该指标的数值，颜色 = 另一个指标。悬停看数字，点击打开城市。",
  });
  const colorKey = cfg.colorKey;
  const colorM = colorKey ? METRIC.get(colorKey) : null;
  const colorRows = colorKey ? cities.rows.filter((r) => fin(r.v[colorKey])) : [];
  const cDomain = colorKey ? robustDomain(colorRows.map((r) => r.v[colorKey]), 0.03, true) : null;
  const colorFn = colorKey && cDomain ? colorScale({ type: "seq", domain: cDomain, ramp: RAMPS.gold }) : () => cfg.color || "#c9a43a";
  const bubbles = ctx.bubbles(`cn-${cfg.id}`, {
    rMax: 26,
    minR: 2,
    alpha: 0.55,
    tip: (b) => {
      const r = b.row;
      const rec = recordOf(r, key);
      return `<b>${esc(r.name)}</b> <span class="sub">${esc(r.sub || "")}</span><br>${esc(m.label)} <b>${fmtVal(r.v[key], key)}</b>${rec?.year ? `<br>${rec.year} 年 · ${esc(short(rec.source, 40))}` : ""}`;
    },
    onHover: (b) => {
      cTable.setHot(b ? b.key : null);
      link.hover(b ? cnHighlight(cities, [b.row]) : null);
    },
    onClick: (b) => app.selectCity(b.row.ref),
  });
  const bubbleItems = cRows.map((r) => ({
    key: r.key,
    x: app.w.grid.cx(r.ref.cell),
    y: app.w.grid.cy(r.ref.cell),
    value: r.v[key],
    color: colorKey ? colorFn(r.v[colorKey]) : cfg.color || "#c9a43a",
    row: r,
  }));
  bubbles.set(bubbleItems, { vMax: cMax });

  // 图例
  const legend = [];
  if (colorKey && cDomain) {
    legend.push(rampLegend({ ramp: RAMPS.gold, domain: cDomain, fmt: (v) => fmtVal(v, colorKey), label: colorM.label }));
  }
  // 尺寸图例只在真的有城市的圆圈时才有意义——城市那一层没有这个指标时，
  // 画出来的是一串「0% 0% 0%」，那是噪音不是信息。
  if (cRows.length) {
    legend.push(sizeLegend([cMax / 100, cMax / 10, cMax].filter((v) => v > 0), (v) => 26 * Math.sqrt(v / cMax), (v) => fmtVal(v, key), `圆圈面积 = ${m.label}`));
  } else {
    legend.push(`<p class="adv-note">这一项在城市那一层没有数据，所以这一节没有城市的圆圈。</p>`);
  }
  mapBody.insertAdjacentHTML("beforeend", legend.join(""));

  // 在地图上按这个指标着色（lenses.json 里没有对应图层的指标就不给这个按钮）
  const lensId = m.lens;
  const lens = lensId ? app.lensById?.get(lensId) : null;
  if (lens) {
    const b = el("button", "adv-lensbtn");
    b.type = "button";
    // 按钮上写的是这个图层真正画的指标，不是这个指标自己的名字。
    // 两者不是一回事时（该指标没有自己的图层，只能借一个相近的图层着色），
    // 说清楚是哪一层，免得读者以为图上画的就是它。
    const same = !lens.metric || lens.metric === m.key;
    const shown = same ? m.label : lens.name;
    const sync = () => {
      const on = app.state.lens?.id === lensId;
      b.setAttribute("aria-pressed", String(on));
      b.innerHTML = `<span>${on ? `地图正按${esc(shown)}着色` : `在地图上按${esc(shown)}着色`}</span>`;
      b.title = same ? "" : `该指标没有自己的图层，这里按「${esc(lens.name)}」着色`;
    };
    b.addEventListener("click", () => {
      ctx.setLens(app.state.lens?.id === lensId ? null : lensId);
      sync();
    });
    ctx.on("lens", sync);
    sync();
    mapBody.appendChild(b);
  }

  // --- 判断 ---
  const vBody = section(host, { title: "判断" });
  vBody.insertAdjacentHTML("beforeend", cfg.conclusion(data));

  host.insertAdjacentHTML("beforeend", cnFooter(data, [...new Set([...cfg.national, key, colorKey].filter(Boolean))]));

  return {
    onMapHover(h) {
      const cell = h?.cell ?? -1;
      const r = cell >= 0 ? provs.rowAtCell(cell) : null;
      pTable.setHot(r ? r.key : null);
    },
    onEscape() {
      link.clear();
      return false;
    },
  };
}

// --- 九位顾问 -----------------------------------------------------------------------------------------------

const economy = {
  id: "economy",
  title: "经济顾问",
  note: "财富从哪里来：总量、人均和三次产业构成。",
  national: ["gdp", "gdp_per_capita_yearbook", "gdp_secondary", "population"],
  primary: "gdp",
  colorKey: "gdp_per_capita",
  conclusion: (data) => {
    const out = [];
    const gdp = data.natRecord("gdp");
    if (!gdp || !fin(gdp.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "gdp", "地区生产总值") + "。"));
    const pri = data.natRecord("gdp_primary");
    const sec = data.natRecord("gdp_secondary");
    const ter = data.natRecord("gdp_tertiary");
    out.push(
      say(
        pri && sec && ter && fin(pri.value) && fin(sec.value) && fin(ter.value),
        `三次产业构成为：第一产业 ${((pri.value / gdp.value) * 100).toFixed(1)}%、第二产业 ${((sec.value / gdp.value) * 100).toFixed(1)}%、第三产业 ${((ter.value / gdp.value) * 100).toFixed(1)}%（${pri.year}／${sec.year}／${ter.year} 年口径，来源同全国统计公报）。`
      )
    );
    const top = describeTop(data.levels.provinces.rows, "gdp", 3);
    out.push(say(!!top, top ? `地区生产总值最高的三省级行政区：${esc(top)}。` : ""));
    const pc = describeTop(data.levels.provinces.rows, "gdp_per_capita_yearbook", 3);
    out.push(say(!!pc, pc ? `人均地区生产总值最高的三省级行政区：${esc(pc)}（2024 年，《中国统计年鉴2025》表3-9，31 个省同一把尺子）。` : ""));
    const cov = coverage(data.levels.provinces.rows, "gdp_per_capita_yearbook");
    if (cov.n < cov.of) out.push(p(`注意：人均地区生产总值只有 ${cov.n}/${cov.of} 个省级行政区有数据，缺少的地区在表里显示为「${MISSING}」，没有用估算值补齐。`));
    // 另一把尺子：各省公报自己报的那个数（2025 年）。它缺 4 个省——那 4 个省的
    // 公报根本不公布人均地区生产总值。地图上画的是年鉴那一把，两把尺子年份
    // 不同，不能互相替代。
    const cov2 = coverage(data.levels.provinces.rows, "gdp_per_capita");
    out.push(p(`另一把尺子：各省公报自己报的人均地区生产总值（2025 年）只有 ${cov2.n}/${cov2.of} 个省级行政区有——吉林、黑龙江、上海、山东的公报不公布这一项。地图上「人均 GDP」图层画的是年鉴那一把（31 个省齐全）。`));
    return out.join("");
  },
};

const people = {
  id: "people",
  title: "人口顾问",
  note: "人住在哪里、城镇化走到哪一步。",
  national: ["population", "urbanization_rate", "employed", "unemployment"],
  primary: "population",
  colorKey: "urbanization_rate",
  conclusion: (data) => {
    const out = [];
    const pop = data.natRecord("population");
    if (!pop || !fin(pop.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "population", "年末全国常住人口") + "。"));
    const urb = data.natRecord("urbanization_rate");
    out.push(say(urb && fin(urb.value), urb ? `全国常住人口城镇化率 ${urb.value}%，来源：${esc(urb.source)}。` : ""));
    const emp = data.natRecord("employed");
    out.push(say(emp && fin(emp.value), emp ? `全国就业人员 ${cnValue(emp.value, emp.unit)}。` : ""));
    const une = data.natRecord("unemployment");
    out.push(say(une && fin(une.value), une ? `全国城镇调查失业率 ${une.value}%。` : ""));
    const top = describeTop(data.levels.provinces.rows, "population", 3);
    out.push(say(!!top, top ? `常住人口最多的三省级行政区：${esc(top)}。` : ""));
    const urbTop = describeTop(data.levels.provinces.rows, "urbanization_rate", 3);
    out.push(say(!!urbTop, urbTop ? `城镇化率最高的三省级行政区：${esc(urbTop)}。` : ""));
    const cov = coverage(data.levels.provinces.rows, "urbanization_rate");
    if (cov.n < cov.of) out.push(p(`分省城镇化率只覆盖 ${cov.n}/${cov.of} 个省级行政区，其余显示为「${MISSING}」。`));
    return out.join("");
  },
};

const science = {
  id: "science",
  title: "科技顾问",
  note: "专利、研发投入和高校——知识的三个刻度。",
  national: ["patents", "rnd_spend", "universities_yearbook", "university_students_yearbook"],
  primary: "patents",
  colorKey: "universities",
  conclusion: (data) => {
    const out = [];
    const pat = data.natRecord("patents");
    if (!pat || !fin(pat.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "patents", "有效发明专利") + "。"));
    const rnd = data.natRecord("rnd_spend");
    out.push(say(rnd && fin(rnd.value), rnd ? `全国研发经费支出 ${cnValue(rnd.value, rnd.unit)}。` : ""));
    // 普通高等学校数用**全国一把尺子的那一格**：年鉴表21-15（2024 年，31 个省
    // 同一时点、同一口径，全国 2870 所）。各省公报自己报的那个数另存一格——
    // 湖南的口径不含独立学院，混在一起排名次会排错，所以那一格不排名。
    const uni = data.natRecord("universities_yearbook");
    out.push(say(uni && fin(uni.value), uni ? `全国普通高等学校 ${cnValue(uni.value, uni.unit)}（${uni.year} 年，年鉴表21-15）。` : ""));
    const top = describeTop(data.levels.provinces.rows, "patents", 3);
    out.push(say(!!top, top ? `有效发明专利最多的三省级行政区：${esc(top)}。` : ""));
    // 每万人专利：只用两个数字都有的地区
    const per10k = data.levels.provinces.rows
      .filter((r) => fin(r.v.patents) && fin(r.v.population) && r.v.population > 0)
      .map((r) => ({ r, v: (r.v.patents / r.v.population) * 10000 }))
      .sort((a, b) => b.v - a.v);
    if (per10k.length) {
      const txt = per10k
        .slice(0, 3)
        .map(({ r, v }) => `${r.name}（每万人 ${v.toFixed(1)} 件）`)
        .join("；");
      out.push(p(`按每万人有效发明专利计算（有效发明专利 ÷ 常住人口 × 10000，只有 ${per10k.length} 个省级行政区两个数字都齐）：${esc(txt)}。`));
    } else {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
    }
    const cov = coverage(data.levels.provinces.rows, "patents");
    out.push(p(`有效发明专利的分省覆盖率为 ${cov.n}/${cov.of}，缺失的地区在表里显示为「${MISSING}」。`));
    return out.join("");
  },
};

const industry = {
  id: "industry",
  title: "工业顾问",
  note: "第二产业是工业化的骨架：它有多大、在哪里。",
  national: ["gdp_secondary", "gdp", "gdp_primary", "gdp_tertiary"],
  primary: "gdp_secondary",
  colorKey: "gdp_per_capita",
  conclusion: (data) => {
    const out = [];
    const sec = data.natRecord("gdp_secondary");
    const gdp = data.natRecord("gdp");
    if (!sec || !fin(sec.value) || !gdp || !fin(gdp.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "gdp_secondary", "第二产业增加值") + "。"));
    out.push(p(`第二产业占全国地区生产总值的 ${((sec.value / gdp.value) * 100).toFixed(1)}%。`));
    const top = describeTop(data.levels.provinces.rows, "gdp_secondary", 3);
    out.push(say(!!top, top ? `第二产业增加值最高的三省级行政区：${esc(top)}。` : ""));
    // 第二产业占比
    const share = data.levels.provinces.rows
      .filter((r) => fin(r.v.gdp_secondary) && fin(r.v.gdp) && r.v.gdp > 0)
      .map((r) => ({ r, v: r.v.gdp_secondary / r.v.gdp }))
      .sort((a, b) => b.v - a.v);
    if (share.length) {
      out.push(
        p(
          `第二产业占比最高的三省级行政区：${esc(share.slice(0, 3).map(({ r, v }) => `${r.name}（${(v * 100).toFixed(1)}%）`).join("；"))}（按公报的增加值相除，${share.length} 个省级行政区两个数字都齐）。`
        )
      );
    } else out.push(p(`<b>${INSUFFICIENT}</b>`));
    const cityShare = data.levels.cities.rows
      .filter((r) => fin(r.v.gdp_secondary) && fin(r.v.gdp) && r.v.gdp > 0)
      .map((r) => ({ r, v: r.v.gdp_secondary / r.v.gdp }))
      .sort((a, b) => b.v - a.v);
    if (cityShare.length) {
      out.push(
        p(`首批城市里工业比重最高的是：${esc(cityShare.slice(0, 3).map(({ r, v }) => `${r.name}（${(v * 100).toFixed(1)}%）`).join("；"))}。`)
      );
    }
    return out.join("");
  },
};

const agriculture = {
  id: "agriculture",
  title: "农业顾问",
  note: "粮食从哪来：第一产业与粮食主产区。",
  national: ["grain_output", "gdp_primary"],
  primary: "grain_output",
  colorKey: "forest_cover",
  conclusion: (data) => {
    const out = [];
    const grain = data.natRecord("grain_output");
    if (!grain || !fin(grain.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "grain_output", "粮食产量") + "。"));
    const pri = data.natRecord("gdp_primary");
    const gdp = data.natRecord("gdp");
    out.push(
      say(
        pri && gdp && fin(pri.value) && fin(gdp.value),
        `第一产业增加值 ${cnValue(pri.value, pri.unit)}，占全国地区生产总值 ${((pri.value / gdp.value) * 100).toFixed(1)}%。`
      )
    );
    const top = describeTop(data.levels.provinces.rows, "grain_output", 3);
    out.push(say(!!top, top ? `粮食产量最高的三省级行政区：${esc(top)}。` : ""));
    const cov = coverage(data.levels.provinces.rows, "grain_output");
    if (cov.n < cov.of) out.push(p(`分省粮食产量覆盖 ${cov.n}/${cov.of} 个省级行政区，缺失的显示为「${MISSING}」。`));
    const cityTop = describeTop(data.levels.cities.rows, "grain_output", 3);
    out.push(say(!!cityTop, cityTop ? `首批城市中粮食产量最高的三座：${esc(cityTop)}。` : ""));
    return out.join("");
  },
};

const energy = {
  id: "energy",
  title: "能源顾问",
  note: "发了多少电、挖了多少矿。",
  // 全国概览里那几块：发电量与表9-19 的三列（同一把尺子、同一时点，能横向比），
  // 再加上各省公报自己报的那一个矿种（各省矿种不同，那一块只说清楚是什么）。
  national: ["electricity", "hydro_output", "coal_output", "natural_gas_output", "coke_output", "mineral_output"],
  primary: "electricity",
  colorKey: "mineral_output",
  conclusion: (data) => {
    const out = [];
    const elec = data.natRecord("electricity");
    if (!elec || !fin(elec.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "electricity", "发电量") + "。"));
    const top = describeTop(data.levels.provinces.rows, "electricity", 3);
    out.push(say(!!top, top ? `发电量最高的三省级行政区：${esc(top)}。` : ""));
    const cov = coverage(data.levels.provinces.rows, "electricity");
    out.push(p(`分省发电量覆盖 ${cov.n}/${cov.of} 个省级行政区；其余显示为「${MISSING}」，不做推算。`));
    // 主要矿产品产量：各省报的矿种不同——河北与海南是铁矿石原矿，山西与内蒙古
    // 是原煤，辽宁、吉林、黑龙江、广东是原油，贵州是原铝。单位都是万吨，量的
    // 却是四种不同的东西，横向排名是假的，所以这里不排名，只说清楚这一格量的
    // 是什么：每个省那一格的注记里也写着同一句话。
    // 《中国统计年鉴2025》表9-19 的三列：同一张表、同一时点（2024 年）、同一
    // 口径——**这三列之间可以横向比**（山西的焦炭与河北的焦炭比得）。而下面
    // 那一格（各省公报自己报的矿种）比不了。
    for (const [key, label, tail] of [
      ["coal_output", "原煤产量", ""],
      ["natural_gas_output", "天然气产量", ""],
      ["coke_output", "焦炭产量", ""],
      ["hydro_output", "水电发电量", "（表头写的是「#水电」，# 是「其中」——水电是发电量里的水电那一部分；上海没有水电，表里那一格是空的）"],
    ]) {
      const rec = data.natRecord(key);
      if (rec && fin(rec.value)) {
        const cov = coverage(data.levels.provinces.rows, key);
        out.push(p(`《中国统计年鉴2025》表9-19 的「${label}」一列（${rec.year} 年）：全国 ${cnValue(rec.value, rec.unit)}，${cov.n}/${cov.of} 个省级行政区有值，同一张表、同一时点、同一口径，<b>可以横向比</b>${tail}。`));
      }
    }
    const minCov = coverage(data.levels.provinces.rows, "mineral_output");
    if (minCov.n) {
      out.push(p(`主要矿产品产量有 ${minCov.n}/${minCov.of} 个省级行政区有值，但各省报的矿种不同（河北与海南是铁矿石原矿，山西与内蒙古是原煤，辽宁、吉林、黑龙江、广东是原油，贵州是原铝）——单位都是万吨，量的是四种不同的东西，<b>不能横向排名</b>。`));
    }
    if (!data.natRecord("mineral_output")?.value) {
      out.push(p(`全国矿产总量也没有官方合计口径（国家统计局只分品种列示，不给合计），所以这一格没有全国那个数。`));
    }
    return out.join("");
  },
};

const transport = {
  id: "transport",
  title: "交通顾问",
  note: "铁路、高铁、公路、港口与机场——中国的连接方式。",
  national: ["railway_km", "hsr_km", "road_km", "port_throughput", "airport_passengers"],
  primary: "railway_km",
  colorKey: "port_throughput",
  conclusion: (data) => {
    const out = [];
    const rail = data.natRecord("railway_km");
    if (!rail || !fin(rail.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "railway_km", "铁路营业里程") + "。"));
    const hsr = data.natRecord("hsr_km");
    out.push(say(hsr && fin(hsr.value), hsr ? `其中高速铁路 ${cnValue(hsr.value, hsr.unit)}。` : ""));
    const road = data.natRecord("road_km");
    out.push(say(road && fin(road.value), road ? `公路里程 ${cnValue(road.value, road.unit)}。` : ""));
    const port = data.natRecord("port_throughput");
    out.push(say(port && fin(port.value), port ? `港口货物吞吐量 ${cnValue(port.value, port.unit)}。` : ""));
    const air = data.natRecord("airport_passengers");
    out.push(say(air && fin(air.value), air ? `机场旅客吞吐量 ${cnValue(air.value, air.unit)}。` : ""));
    const railTop = describeTop(data.levels.provinces.rows, "railway_km", 3);
    out.push(say(!!railTop, railTop ? `铁路里程最长的三省级行政区：${esc(railTop)}。` : ""));
    const railCov = coverage(data.levels.provinces.rows, "railway_km");
    out.push(p(`分省铁路里程覆盖 ${railCov.n}/${railCov.of} 个省级行政区，其余显示为「${MISSING}」。`));
    const portTop = describeTop(data.levels.provinces.rows, "port_throughput", 3);
    out.push(say(!!portTop, portTop ? `港口货物吞吐量最高的三省级行政区：${esc(portTop)}。` : ""));
    return out.join("");
  },
};

const culture = {
  id: "culture",
  title: "文旅顾问",
  note: "旅游收入与文化产业：钱和文化往哪儿走。",
  national: ["tourism_revenue", "tourism_revenue_domestic", "gdp_tertiary_culture"],
  primary: "tourism_revenue",
  colorKey: "gdp_tertiary_culture",
  conclusion: (data) => {
    const out = [];
    // 全国那个数是**国内口径**（国家统计局公报的原话是「国内游客出游总花费」，
    // 只算国内游客的花费）；省份那一层排的是**全口径**（含入境游客的花费）。
    // 两者不是一回事，所以全国数与下面那三个省不放在一句话里比。
    const tur = data.natRecord("tourism_revenue_domestic");
    if (!tur || !fin(tur.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "tourism_revenue_domestic", "国内游客出游总花费") + "。"));
    out.push(p("全国这个数是**国内口径**（只算国内游客的花费）；下面这行是**全口径**（含入境游客的花费）——不是一回事，不能相互比较。"));
    const top = describeTop(data.levels.provinces.rows, "tourism_revenue", 3);
    out.push(say(!!top, top ? `全口径旅游收入最高的三省级行政区：${esc(top)}。` : ""));
    const cov = coverage(data.levels.provinces.rows, "tourism_revenue");
    out.push(p(`全口径旅游收入覆盖 ${cov.n}/${cov.of} 个省级行政区。`));
    // 文化产业：数据太少，说清楚
    const cc = coverage(data.levels.provinces.rows, "gdp_tertiary_culture");
    out.push(
      say(
        cc.n >= 10,
        cc.n ? `文化产业增加值：${esc(describeTop(data.levels.provinces.rows, "gdp_tertiary_culture", 3) || "")}。` : ""
      )
    );
    if (cc.n < 10) {
      out.push(p(`文化产业增加值目前只有 ${cc.n} 个省级行政区、${coverage(data.levels.cities.rows, "gdp_tertiary_culture").n} 座城市有数据，覆盖面不足以判断文化产业的地区格局：<b>${INSUFFICIENT}</b>`));
    }
    return out.join("");
  },
};

const geography = {
  id: "geography",
  title: "地理顾问",
  note: "地形、森林与水：国土的底色。",
  // 全国两块森林的瓷砖：清查那一格是这一节的主线（地图上画的就是它），
  // 现行那一格是另一把尺子，放在旁边说清楚，不混着比。
  national: ["forest_cover_census", "forest_cover", "water_resources"],
  primary: "forest_cover_census",
  colorKey: "water_resources",
  conclusion: (data) => {
    const out = [];
    const forest = data.natRecord("forest_cover_census");
    if (!forest || !fin(forest.value)) {
      out.push(p(`<b>${INSUFFICIENT}</b>`));
      return out.join("");
    }
    out.push(p(natSentence(data, "forest_cover_census", "森林覆盖率（第九次清查）") + "。"));
    const water = data.natRecord("water_resources");
    out.push(say(water && fin(water.value), water ? `全国水资源总量 ${cnValue(water.value, water.unit)}。` : ""));
    const top = describeTop(data.levels.provinces.rows, "forest_cover_census", 3);
    out.push(say(!!top, top ? `森林覆盖率（第九次清查）最高的三省级行政区：${esc(top)}。` : ""));
    const cov = coverage(data.levels.provinces.rows, "forest_cover_census");
    out.push(p(
      `分省森林覆盖率用的是全国一把尺子：《中国统计年鉴2025》表8-21「分地区森林资源情况」` +
      `（第九次全国森林资源清查 2014—2018），31 个省同一时点、同一口径，可以横向比，` +
      `覆盖 ${cov.n}/${cov.of} 个省级行政区。`
    ));
    const cur = coverage(data.levels.provinces.rows, "forest_cover");
    const curNat = data.natRecord("forest_cover");
    out.push(p(
      `各省自己报的现行森林覆盖率是另一把尺子：口径与时点各省不同（有的按年度普查成果、` +
      `有的按本省监测），只有 ${cur.n}/${cur.of} 个省级行政区有，全国现行值 ` +
      `${curNat && fin(curNat.value) ? cnValue(curNat.value, curNat.unit) : MISSING}` +
      `（${curNat?.year || "—"} 年）——它不与上面那一格混着比。`
    ));
    out.push(p(`这张清查表只到省级，没有分市数据，所以这一节的城市一栏是空的——不是没取到，是这张表就没有分市。`));
    const wcov = coverage(data.levels.provinces.rows, "water_resources");
    out.push(p(`分省水资源总量覆盖 ${wcov.n}/${wcov.of} 个省级行政区。`));
    out.push(p(`地形由高程瓦片（terrarium）渲染在地图上，属于地理底图，不参与统计口径。`));
    return out.join("");
  },
};

// --- 数据浏览器 -----------------------------------------------------------------------------------------------

const COMPARE_METRICS = [
  "population", "gdp", "gdp_per_capita", "gdp_secondary", "patents", "universities",
  "grain_output", "electricity", "tourism_revenue", "port_throughput", "railway_km", "forest_cover",
];

function explorer(ctx) {
  const { app, data, el: host, link } = ctx;
  const provs = data.levels.provinces;
  const cities = data.levels.cities;

  // --- 控制 ---
  const ctl = section(host, { title: "选数据", kicker: "数据浏览器", note: "选一个层级和一个指标，下面的表格、散点图和地图联动。" });
  const row = el("div", "adv-row");
  ctl.appendChild(row);
  let levelId = "provinces";
  let metric = "gdp";
  const level = () => (levelId === "provinces" ? provs : cities);

  segmented(row, {
    label: "层级",
    value: levelId,
    options: [{ value: "provinces", label: "省级行政区" }, { value: "cities", label: "城市" }],
    onChange: (v) => { levelId = v; refresh(); },
  });
  selectBox(row, {
    label: "指标",
    value: metric,
    options: METRICS.map((m) => ({ value: m.key, label: `${m.label}（${m.unit}）`, group: m.group })),
    onChange: (v) => { metric = v; refresh(); },
  });

  // --- 表格 ---
  const tBody = section(host, { title: "数据表", note: "点表头排序；点一行在地图上定位它。" });
  const table = createTable(tBody, {
    caption: "所选层级的指标表",
    columns: [
      { key: "name", label: "地区", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)}${r.sub && r.sub !== r.full ? ` <span class="sub">${esc(r.sub)}</span>` : ""}` },
      { key: "value", label: "数值", value: (r) => r.v[metric], text: (r) => fmtVal(r.v[metric], metric) },
      { key: "year", label: "年份", align: "l", value: (r) => recordOf(r, metric)?.year ?? null, text: (r) => recordOf(r, metric)?.year ?? MISSING },
      { key: "source", label: "来源", align: "l", value: (r) => recordOf(r, metric)?.year ?? null, text: (r) => short(recordOf(r, metric)?.source, 18) || MISSING, tip: (r) => recordOf(r, metric)?.source || "" },
    ],
    rows: [],
    sort: { key: "value", dir: "desc" },
    rank: true,
    maxHeight: 300,
    search: "搜索地区",
    onHover: (r) => link.hover(r ? cnHighlight(level(), [r]) : null),
    onClick: (r) => (levelId === "provinces" ? app.selectState(r.ref, { fly: true }) : app.selectCity(r.ref, { fly: true })),
  });

  // --- 散点图 ---
  const sBody = section(host, { title: "散点图", note: "横轴、纵轴各选一个指标；拖一个方框选出若干地区，它们会在地图上被圈出来。" });
  const sCtl = el("div", "adv-row");
  sBody.appendChild(sCtl);
  let xKey = "population";
  let yKey = "gdp";
  const xSel = selectBox(sCtl, { label: "横轴", value: xKey, options: METRICS.map((m) => ({ value: m.key, label: m.label })), onChange: (v) => { xKey = v; draw(); } });
  const ySel = selectBox(sCtl, { label: "纵轴", value: yKey, options: METRICS.map((m) => ({ value: m.key, label: m.label })), onChange: (v) => { yKey = v; draw(); } });
  const brushInfo = el("div", "adv-brushinfo");
  sBody.appendChild(brushInfo);
  const scatter = createScatter(sBody, {
    points: [],
    height: 280,
    x: { label: METRIC.get(xKey).label, fmt: (v) => fmtVal(v, xKey) },
    y: { label: METRIC.get(yKey).label, fmt: (v) => fmtVal(v, yKey) },
    size: { label: "常住人口", fmt: (v) => fmtVal(v, "population"), max: 13, min: 2 },
    onHover: (p) => link.hover(p ? cnHighlight(level(), [p.row]) : null),
    onClick: (p) => (levelId === "provinces" ? app.selectState(p.row.ref, { fly: true }) : app.selectCity(p.row.ref, { fly: true })),
    onBrush: (set) => {
      const sel = set ? level().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? cnHighlight(level(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      brushInfo.innerHTML = sel.length ? `<b>${sel.length}</b> 个地区已选中 ${frameBtn()}<button type="button" class="adv-mini" data-clear>清除</button>` : "";
    },
  });
  brushInfo.addEventListener("click", (e) => {
    if (e.target.closest("[data-clear]")) {
      scatter.setSelected(null);
      link.base(null);
      brushInfo.innerHTML = "";
    }
  });

  // --- 城市对比 ---
  const cmpBody = section(host, { title: "城市对比", note: "选 2–5 座城市，比一比它们的指标。" });
  let picked = new Set(cities.rows.slice(0, 2).map((r) => r.key));
  const cmpInfo = el("p", "adv-note");
  cmpBody.appendChild(cmpInfo);
  chips(cmpBody, {
    label: "选择城市",
    items: cities.rows.map((r) => ({ key: r.key, label: r.name, on: picked.has(r.key) })),
    onChange: (set) => {
      if (set.size > 5) set = new Set([...set].slice(0, 5));
      picked = set;
      refreshCompare();
    },
  });
  const cmpTable = createTable(cmpBody, {
    caption: "城市对比表",
    columns: [
      { key: "name", label: "城市", align: "l", value: (r) => r.name },
      ...COMPARE_METRICS.map((k) => ({
        key: k,
        label: METRIC.get(k).label,
        value: (r) => r.v[k],
        text: (r) => fmtVal(r.v[k], k),
      })),
    ],
    rows: [],
    maxHeight: 240,
    onClick: (r) => app.selectCity(r.ref, { fly: true }),
  });

  function refreshCompare() {
    const rows = cities.rows.filter((r) => picked.has(r.key));
    cmpTable.setRows(rows);
    cmpInfo.textContent = rows.length < 2 ? "至少选 2 座城市才能对比。" : `正在对比 ${rows.length} 座城市。`;
  }

  function draw() {
    const rows = level().rows.filter((r) => fin(r.v[xKey]) && fin(r.v[yKey]));
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v[xKey], y: r.v[yKey], s: r.v.population, label: r.name, sub: r.sub, row: r })),
      x: { label: METRIC.get(xKey).label, fmt: (v) => fmtVal(v, xKey) },
      y: { label: METRIC.get(yKey).label, fmt: (v) => fmtVal(v, yKey) },
      size: { label: "常住人口", fmt: (v) => fmtVal(v, "population"), max: 13, min: 2 },
    });
    xSel.set(xKey);
    ySel.set(yKey);
  }

  function refresh() {
    const lv = level();
    const rows = [...lv.rows].sort((a, b) => (b.v[metric] ?? -Infinity) - (a.v[metric] ?? -Infinity));
    table.setColumns([
      { key: "name", label: lv.label, align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)}${r.sub && r.sub !== r.full ? ` <span class="sub">${esc(r.sub)}</span>` : ""}` },
      { key: "value", label: METRIC.get(metric).label, value: (r) => r.v[metric], text: (r) => fmtVal(r.v[metric], metric) },
      { key: "year", label: "年份", align: "l", value: (r) => recordOf(r, metric)?.year ?? null, text: (r) => recordOf(r, metric)?.year ?? MISSING },
      { key: "source", label: "来源", align: "l", value: (r) => recordOf(r, metric)?.year ?? null, text: (r) => short(recordOf(r, metric)?.source, 16) || MISSING, tip: (r) => recordOf(r, metric)?.source || "" },
    ]);
    table.setRows(rows);
    draw();
  }

  refresh();
  refreshCompare();

  host.insertAdjacentHTML("beforeend", cnFooter(data, [...new Set([metric, xKey, yKey, ...COMPARE_METRICS])]));

  return {
    onMapHover(h) {
      const cell = h?.cell ?? -1;
      const r = cell >= 0 ? level().rowAtCell(cell) : null;
      table.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter.selected) {
        scatter.setSelected(null);
        link.base(null);
        brushInfo.innerHTML = "";
        return true;
      }
      return false;
    },
  };
}

// --- 装配 -----------------------------------------------------------------------------------------------------

const VIEWS = { economy, people, science, industry, agriculture, energy, transport, culture, geography };

/** 每个顾问的 mount：先把中国的数据层建出来，再跑面板。 */
const withData = (run) => (ctx) => run({ ...ctx, data: buildCnData(ctx.app) });

export const MOUNTS = {
  ...Object.fromEntries(Object.entries(VIEWS).map(([id, cfg]) => [id, withData((ctx) => dashboard(ctx, cfg))])),
  explorer: withData(explorer),
};

// 科技顾问与能源顾问那两节单独导出：它们各有几句**写死的口径说明**
// （「有效发明专利」还是「专利授权量」；表9-19 的三列能不能横向比），
// 尺子换过之后那几句话得跟着改——测试要能直接调它们。
export { energy, science };

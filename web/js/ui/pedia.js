// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { emph, esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "能源", mineral: "矿产", agri: "农业" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "关于这张地图": () => `
      ${h2("pedia", "📖", "关于这张地图")}
      <p>这是真实的中国，用策略游戏的方式画出来。这里没有虚构的东西：每一个格子、城市和数字都来自公开数据，
      来源列在<i>数据来源</i>里。</p>
      <h4>它是怎么做出来的</h4>
      <p>中国大陆按 Albers 等积投影展开，切成 ${data.world.grid.cols}×${data.world.grid.rows}
      个六边形，每个六边形对角线长 ${data.world.grid.radius * 2} 公里。六边形按其中心点归属到对应的省级与地级行政区。
      地形来自每个六边形内部的高程采样点。</p>
      <p><b>城市</b>是统计公报中发布的市辖区口径（通常为全市常住人口口径），位置取自城市中心。
      其数字覆盖的是整个市，不是仅中心城区。</p>
      <h4>操作</h4>
      <p>拖拽或方向键 / WASD 平移 · 滚轮、+/– 或双击缩放 · 点击城市或陆地打开详情 ·
      / 或 ⌘K 搜索 · L 切换图层 · ? 查看全部快捷键 · Esc 关闭。</p>
      <p>地址栏始终保存着当前视图的链接（当前图层、选中对象与视角）；用<i>分享</i>复制它，或下载成图片。</p>`,
    "文明属性": () => `
      ${h2("y-production", "⚙️", "文明属性")}
      <p>文明游戏的产出属性对应到真实指标。基于就业人口的产出统计的是<i>常住地</i>的就业人数
      （人住在哪里，而不是工作在哪里）。<b>黄金即 GDP</b>：一年的产出，计入完成工作的地方。</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? "（GDP）" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>民生指标</h4>
      <p>城镇化率 = 城镇常住人口 ÷ 常住人口。人均 GDP = 地区生产总值 ÷ 年平均常住人口。
      人均 GDP 有两把尺子：地图上那层是《中国统计年鉴2026》表3-9 的分省值
      （2025 年，31 个省同一把尺子——吉林、黑龙江、上海、山东的公报根本不公布
      这一项，只有这张表是全的），各省公报自己报的那个数（27 个省有，2025 年）
      另存在省档案的「人均地区生产总值（公报口径）」一格里。
      森林覆盖率有两把尺子：地图上那层是第九次全国森林资源清查（31 个省同一把尺子），
      各省公报自己报的现行值另存在省档案的「森林覆盖率（各省现行口径）」一格里。</p>`,
    "省级行政区": () => `
      ${h2("terrain", "🗺️", "省级行政区")}
      <p>点击任何没有城市的陆地六边形，即可打开它所属的省级行政区。省级数字是该行政区自身的统计口径
      （${esc(data.nation.vintage)}${data.nation.gdp_vintage ? `；GDP 为 ${esc(data.nation.gdp_vintage)} 年` : ""}），
      不是下辖市区的加总，因此农村地区同样计入。</p>
      <p><b>排名</b>（如「第 3 名 / 31」）只在有该指标的省级行政区之间比较，1 为最大。
      香港、澳门与台湾暂未绘制，因此不参与排名。</p>
      ${data.states ? "" : `<p class="muted">本次数据构建中没有 provinces.json，省级面板只能显示名称与城市。</p>`}`,
    "地形": () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const coverNote = data.world?.tables?.notes?.cover;
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "地形")}
      <p>每个六边形取其内部高程采样点的平均值。地貌起伏来自这些采样点的平均高程与粗糙度（标准差）；
      明暗则来自与相邻六边形的高程差，光源在西北方向。</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} 地表覆盖</h4>
      ${hasCover
        ? `<p>六边形的基本颜色取决于其中占比最大的地表覆盖类型。小符号表示混合情况：树木随森林占比缩放，
           田块、芦苇、灌木与草丛分别标记耕地、湿地、灌丛与草地。</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>
           ${coverNote ? `<p class="muted">${esc(coverNote)}</p>` : ""}`
        : `<p class="muted">本次数据构建还没有地表覆盖图层，陆地按高程着色。</p>`}
      <h4>地貌</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} 水体</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>国界之外</h4>
      <p class="muted">境外陆地（蒙古、俄罗斯、朝鲜、越南等）以浅雾绘制，仅作地理参照，不做详细划分。</p>`;
    },
    "数据图层": () => `
      ${h2("layers", "▤", "数据图层")}
      <p>图层用一个指标为地图重新着色，数据来自公开统计（${esc(data.lenses.vintage)}）。
      统计以省级行政区为口径发布，因此同一省份的所有六边形显示同一个数值；没有公布的数值显示为无数据色，
      不会用估计值填充。</p>
      <p><b>有的图层不是一把尺子</b>：发电量这一层已经统一成全国一把尺子——《中国统计年鉴》表9-19
      的全社会发电量，31 个省同一时点，加起来就是全国那一行（差 0.02 是四舍五入），可以直接横向比。
      森林覆盖这一层也统一了：《中国统计年鉴2025》表8-21「分地区森林资源情况」——第九次全国森林资源
      清查（2014—2018）的资料，31 个省同一把尺子、同一时点；而各省公报自己报的那个现行森林覆盖率
      （只有 8 个省有，口径与时点各省不同）另存在省档案的「森林覆盖率（各省现行口径）」一格里，
      与清查那一格并排摆着。这类图层的说明里
      写着这一层的口径究竟是什么——跨省比较之前先看一眼，每个数旁边的标记还写着它是谁读出来的、
      用的是哪把尺子。</p>
      <p><b>城市那一层的发电量多半是另一把尺子</b>：全国几乎没有「分市全社会发电量」这张表——国家统计局的
      分市库里有发电量，但那个站点对非浏览器请求一律 403；《中国城市统计年鉴》的城市篇只有
      「全社会用电量」；省统计年鉴里城市级的电力数据是各市电力消费量（用电量），发电量只到全省
      或单个电厂。所以城市大多只有本市公报自己报的那个数，多半是规模以上工业口径。它与省那一层
      不是一个量，城市面板上写明了它用的是哪一把尺子，排名也只在同一把尺子、同一时点的城市
      之间进行。</p>
      <p><b>有一个例外</b>：内蒙古统计年鉴按盟市列出发电量，表注明说发电量那一列的统计范围是
      「全部工业企业」——12 个盟市相加 8344.01，与《中国统计年鉴2025》表9-19 内蒙古全社会发电量
      8344.00 只差 0.01（四舍五入）。所以呼和浩特那一格用的就是全国一把尺子的数：这是全国
      唯一一座能与省对上的城市。⚠️ 这一格停在 2024 年——省那一层已随《中国统计年鉴2026》
      推进到 2025 年（内蒙古 8756.97），两年之间增长 4.95%。</p>
      <p>图例显示各个数值区间各有多少个六边形。悬停或拖动图例，可以在地图上只看某个区间。</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${emph(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">刻度：${esc(l.scale)}，${l.domain[0].toLocaleString("zh-CN")}–${l.domain[1].toLocaleString("zh-CN")} ${esc(l.unit)}${
            l.higher_is === "good" ? " · 越高越好" : l.higher_is === "bad" ? " · 越高越差" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`,
    "资源": () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "资源")}<p class="muted">本次数据构建没有资源图层。</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "资源")}
      <p>资源标出地图上规模最大的电厂、矿山和油气田，落在它们所在的六边形上。
      只显示有意义的地点：每种类型的门槛写在它的说明里。缩小地图时，一个六边形显示其中排名最高的资源；
      放大可看到更多。按 <b>R</b> 显示或隐藏它们。</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>类型</th><th>统计口径</th><th>数量</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">单位：${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">来源：${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    "数据怎么来的": () => {
      const p = data.provenance;
      if (!p || !p.summary)
        return `${h2("pedia", "📖", "数据怎么来的")}<p class="muted">本次数据构建没有带上这本账。</p>`;
      return `${h2("pedia", "📖", "数据怎么来的")}
      <p>${esc(p.summary_line || "")}</p>
      <p>页面上每个数后面都挂着一枚小标记，写明这个数是谁读出来的、用的是哪把尺子。
      标记是构建时算好的，前端不自己判断：</p>
      <table>${(p.levels || [])
        .map((l) => `<tr><td class="nm"><span class="lv lv-${esc(l.id)}">${esc(l.label)}</span></td>
        <td>${esc(l.blurb || "")}</td></tr>`)
        .join("")}</table>
      <p>没拿到的指标不是 0，也不该是一个让人猜的空格——面板上写着「未获取」和原因
      （为什么这一项没有：公报没给、给的是另一个口径、还是那个数本来就要人工加总）。</p>
      <p>空格有两种，页面上分开标：<b>未获取</b>是这一项有、我们没拿到数；<b>不适用</b>是这一项
      对这里本来就没有——内陆省份没有主要港口，西藏至今没有高速铁路。${p.summary.na ? `这一批数据里有 ${p.summary.na} 项不适用。` : ""}
      分不清的时候，读者会把「本来就没有」当成「没查到数据」。</p>
      <p>逐省逐市的明细在 <code>data/provenance.json</code> 里；每个省自己的那一本，
      在面板底部。</p>`;
    },
    "数据来源": () => `
      ${h2("pedia", "📖", "数据来源")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">主页</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${((f.bytes || 0) / 1e6).toFixed(1)} MB</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "关于这张地图";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">年鉴</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "关于这张地图") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}

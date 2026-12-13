export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  // Chinese scale: 亿 / 万. Below 万 the plain number is the clearest.
  if (a >= 1e8) return trim(n / 1e8) + "亿";
  if (a >= 1e4) return trim(n / 1e4) + "万";
  return String(Math.round(n));
}

const trim = (x) => String(Math.round(x * 100) / 100);

export const money = (n) => (n == null ? "–" : int(n));
export const dollars = (n) => (n == null ? "–" : int(n));
export const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("zh-CN"));
export const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");

// 已经是百分数的值：中国的失业率、城镇化率就是 5.1、67.0 这种写法，
// 再乘 100 会变成 510%、6700%。这类值要用这个排版。
export const pctRaw = (x, d = 1) =>
  Number.isFinite(x) ? `${Number(x.toFixed(d))}%` : "–";

export function yieldValue(y, v) {
  // 未获取 ≠ 0：没有统计到的指标显示「未获取」，不显示一个看起来像 0 的数字。
  // 数值已经是规范单位（万人、亿元…），所以这里只排版，不再做「万/亿」缩写——
  // 缩写会二次缩放：12706 万人会被写成「1.27万」。
  if (v == null) return "未获取";
  return int(v);
}

// 产出方块里的一格：数值 + 单位标签。
//
// 百分比保留一位小数：森林覆盖率 61.36 被四舍五入成 61 就丢了精度，
// 而 % 也不该像「万人」那样前面留一个空格（那是为了读作「6,670 万人」）。
// 其余单位按整数排版，单位单独交给调用方放进 muted 的 span。
export function yieldCell(y, v) {
  if (v == null) return { value: "未获取", unit: "" };
  if (y && y.unit_label === "%") return { value: pctRaw(v, 1), unit: "" };
  return { value: yieldValue(y, v), unit: (y && y.unit_label) || "" };
}

// 人口已经是「万人」，同样只排版不缩写；单位由调用方补上。
export function popShort(n) {
  if (n == null || Number.isNaN(n)) return "未获取";
  return int(n);
}

// 理由文本里用 ** 标出强调（例如「**各省公报自己报的**现行值」）。面板上要显示成
// 强调，不能露出星号；工具提示（title 属性）里放不了标记，星号直接去掉。
//
// 顺序不能反：先转义，再换标记——否则被转义出来的文本里会带出标签。
export const emph = (s) => esc(s).replace(/\*\*(.+?)\*\*/gs, "<strong>$1</strong>");
export const plain = (s) => String(s ?? "").replace(/\*\*/g, "");

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/**
 * 一个已经换算成规范单位的数值，排版成中文习惯的「万 / 亿 + 单位」。
 *
 * 规范单位里的值已经带了一次缩放，再缩写一次就是二次缩放（140629.52 万人写成
 * 「14.06万」会读成 14.06 万万人）。所以这里换算回基数单位，再按中文习惯选一档：
 * 140629.52 万人 → 「14.06 亿人」，1340312.93 亿元 → 「134.03 万亿元」。
 *
 * @param {number|null} v 规范单位下的数值
 * @param {string} unit 单位标签，如「万人」「亿元」「件」「所」「公里」「%」
 */
export function cnValue(v, unit) {
  if (v == null || Number.isNaN(v)) return "–";
  if (!unit) return int(v);
  if (unit === "%") return trim2(v) + "%";
  // 「万人」→ 基数 人、缩放 万；「亿千瓦时」→ 基数 千瓦时、缩放 亿；「元/人」没有前缀。
  const prefix = /^[万亿]/.test(unit) ? unit[0] : "";
  const base = prefix ? unit.slice(1) : unit;
  const factor = prefix === "亿" ? 1e8 : prefix === "万" ? 1e4 : 1;
  const inBase = v * factor;
  const a = Math.abs(inBase);
  if (a >= 1e12) return trim2(inBase / 1e12) + " 万亿" + base;
  if (a >= 1e8) return trim2(inBase / 1e8) + " 亿" + base;
  if (a >= 1e4) return trim2(inBase / 1e4) + " 万" + base;
  return trim2(inBase) + " " + base;
}

const trim2 = (x) => {
  const r = Math.round(x * 100) / 100;
  return Number.isInteger(r) ? String(r) : r.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
};

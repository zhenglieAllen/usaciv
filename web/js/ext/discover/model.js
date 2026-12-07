// 发现数据的小模型：分类、计数、按类过滤。
//
// 纯函数，不碰 DOM —— 卡片怎么排是另一回事，这里只管「有哪些发现、分几类、
// 某一类里有哪些」。

/**
 * createModel(data) → model
 *   data = discoveries.json：{provinces, kinds:[{id,label,blurb}], counts, discoveries:[…]}
 *
 * model.kinds          [{id, label, blurb}]
 * model.counts         {kindId: 条数}
 * model.total          总条数
 * model.label(kindId)  类的中文名（未知类回退到 id，不猜）
 * model.list(kindId)   某一类的发现（"all" 或空 → 全部）
 * model.byId           Map(发现 id → 发现)
 */
export function createModel(data) {
  const kinds = (data?.kinds || []).map((k) => ({ id: k.id, label: k.label || k.id, blurb: k.blurb || "" }));
  const all = data?.discoveries || [];
  const labelById = new Map(kinds.map((k) => [k.id, k.label]));
  const counts = {};
  for (const d of all) counts[d.kind] = (counts[d.kind] || 0) + 1;
  return {
    kinds,
    counts,
    total: all.length,
    label: (kind) => labelById.get(kind) || kind,
    list: (kind) => (!kind || kind === "all" ? all : all.filter((d) => d.kind === kind)),
    byId: new Map(all.map((d) => [d.id, d])),
  };
}

// 精选故事的小模型：有哪些故事、一个故事有几步、走到第几步。
//
// 纯函数，不碰 DOM —— 故事怎么排、怎么走是另一回事，这里只管「有哪些」。
//
// 地址长这样：`grain:2`——故事 id 与第几步。拼错、找不到故事，就当没有地址
// （回到第一个故事的第一步），不报错也不白屏。

export function createModel(data) {
  const stories = (data?.stories || []).map((s) => ({
    ...s,
    steps: Array.isArray(s.steps) ? s.steps : [],
  }));
  const byId = new Map(stories.map((s) => [s.id, s]));

  return {
    stories,
    total: stories.length,
    byId,
    /** 某个故事的第几步（越界就是 null）。 */
    stepAt: (storyId, i) => byId.get(storyId)?.steps?.[i] || null,
    /** "grain:2" → {storyId: "grain", step: 2}；不认识就 null。 */
    parse: (v) => {
      if (v === null || v === undefined || v === "") return null;
      const [id, n] = String(v).split(":");
      const story = byId.get(id);
      if (!story) return null;
      const i = Number(n);
      const step = Number.isInteger(i) && i >= 0 && i < story.steps.length ? i : 0;
      return { storyId: id, step };
    },
    /** 地址怎么拼。 */
    encode: (storyId, step) => `${storyId}:${step}`,
  };
}

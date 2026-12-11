// 来源等级那一枚标记（web/js/ui/provenance.js）。
//
// 这里的五档与 Python 侧 pipeline/core/provenance.py 是同一套词——
// tests/test_provenance.py 那边从 Python 侧再查一遍，两边都过才算数。
// 这里守的是显示：标记怎么写、认不出来的标记不显示、账本那一行怎么读。

import test from "node:test";
import assert from "node:assert/strict";

import { LEVELS, levelBlurb, levelLabel, levelTag, ledgerLine, NA, naTag } from "../../web/js/ui/provenance.js";

test("五档都有中文名与说明", () => {
  assert.deepEqual(Object.keys(LEVELS), ["mined", "manual", "carried", "ministry", "yearbook"]);
  for (const [id, l] of Object.entries(LEVELS)) {
    assert.ok(l.label, `${id} 缺少中文名`);
    assert.ok(l.blurb, `${id} 缺少说明`);
  }
});

test("标记写着中文名，认不出来的标记不显示", () => {
  assert.match(levelTag("mined"), /机器读出/);
  assert.match(levelTag("yearbook"), /年鉴口径/);
  assert.equal(levelTag("nonsense"), "");
  assert.equal(levelTag(undefined), "");
  assert.equal(levelTag(null), "");
});

test("标记带上它的类名与说明", () => {
  const tag = levelTag("carried");
  assert.match(tag, /lv-carried/);
  assert.match(tag, /沿用旧值/);
  assert.match(tag, /title="/);
});

test("说明认得出来就说，认不出来就不说", () => {
  assert.equal(levelLabel("ministry"), "部委口径");
  assert.equal(levelLabel("nonsense"), "");
  assert.equal(levelBlurb("ministry"), LEVELS.ministry.blurb);
  assert.equal(levelBlurb("nonsense"), "");
});

test("面板底部那一行是构建时算好的，前端只负责显示", () => {
  assert.equal(ledgerLine({ ledger: { line: "27 项指标：24 项机器读出" } }), "27 项指标：24 项机器读出");
  assert.equal(ledgerLine({}), "");
  assert.equal(ledgerLine(undefined), "");
});

test("「不适用」是另一种空，单独一枚标记", () => {
  // 它不是等级（LEVELS 里没有它）——这一项对这里本来就没有，跟「没取到」不是一回事。
  assert.ok(!("na" in LEVELS));
  assert.equal(NA.label, "不适用");
  const tag = naTag();
  assert.match(tag, /lv-na/);
  assert.match(tag, /不适用/);
  assert.match(tag, /title="/);
});

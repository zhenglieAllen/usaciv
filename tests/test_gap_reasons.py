"""每一个空着的数，都得说得出为什么没有。

界面上一格「未获取」如果旁边是空的，读者只能猜：是这一项本来就该有却没
拿到，还是压根不该有？两种猜法会引出完全不同的结论——「没查到」是在说数据
不够，「不适用」是在说这件事对这里不存在。所以这两种空格在界面上分开标，
而**两种都要有一句理由**。

2026-12-13 那一轮之前，省与城市的档案里有 588 处空值，其中 267 处是「裸空」
（界面上写着「未获取」，但没有任何原因）。这一道闸门把这种事挡住：

  * **闸门一**：省与城市的每一个空值，都要有一句理由——要么是「为什么没拿到」
    （`gaps`），要么是「对这里本来就不适用」（`na`）。
  * **闸门二**：理由是一句人话，不是占位符。
  * **闸门三**：同一格里「不适用」与「未获取」不能同时出现——那是两回事。
  * **闸门四**：有值的格子不许被标成「不适用」。
  * **闸门五**：理由要经得起回查——写着「公报里没有这一项」的那些格子，用
    挖掘器自己的规则把 2025 年公报原文再搜一遍，确认确实读不出来
    （这一条要 `data/raw`，CI 上没有，就跳过）。

闸门五是这一道闸门的关键：没有它，理由可以写得很好听，却与原文对不上。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipeline.promote import CITY_METRICS, PROVINCE_METRICS

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"
RAW = ROOT / "data" / "raw" / "province_bulletins"

#: 理由不许是这些话——它们是占位符，不是理由。
PLACEHOLDERS = {"", "-", "—", "无", "未获取", "暂无", "null", "None", "n/a", "NA"}


def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


def _code(row: dict) -> str:
    return str(row.get("fips") or row.get("code") or "")


def _value(rec) -> object:
    return rec.get("value") if isinstance(rec, dict) else None


def _rendered_metrics() -> tuple[set[str], set[str]]:
    """面板上真正渲染的指标——从前端代码里取，不手抄一份。

    手抄会漂：面板加了一行指标，闸门却没管到，那个空格就又是裸的。城市面板
    渲染的两个指标（城镇调查失业率、城镇新增就业）就不在档案的指标表里
    （`promote.py` 把它们排除在城市的指标表之外），抄一份表就会漏掉它们。

    这份清单的**唯一出处**是 `pipeline/core/panel.py`——闸门（`pipeline/check.py`
    的「发布前自检」一节）也从那里取，两处各抄一遍必然各漏一遍。
    """
    from pipeline.core.panel import rendered_metrics

    return rendered_metrics(ROOT)


class GapReasonTest(unittest.TestCase):
    """闸门一二三四：结构上的不变量。"""

    @staticmethod
    def _lists() -> dict[str, list[str]]:
        """每个范围要守的指标：档案的指标表 ∪ 面板真正渲染的那几个。"""
        prov_keys, city_keys = _rendered_metrics()
        return {
            "provinces": sorted(set(PROVINCE_METRICS) | prov_keys),
            "cities": sorted(set(CITY_METRICS) | city_keys),
        }

    def _check(self, scope: str, path: Path, metric_list: list[str]) -> None:
        rows = _rows(path)
        self.assertTrue(rows, f"{scope} 的档案是空的")
        for row in rows:
            code = _code(row)
            metrics = row.get("metrics") or {}
            gaps = row.get("gaps") or {}
            na = row.get("na") or {}
            for metric in metric_list:
                rec = metrics.get(metric)
                value = _value(rec)
                reason = gaps.get(metric)
                na_reason = na.get(metric)
                if value is not None:
                    # 闸门四：有值的不许被标成「不适用」。
                    self.assertFalse(
                        na_reason,
                        f"{scope} {code} 的 {metric} 有值，却被标成「不适用」：{na_reason}",
                    )
                    continue
                # 闸门一：空值必须有理由。
                self.assertTrue(
                    reason or na_reason,
                    f"{scope} {code} 的 {metric} 是空的，却没有任何理由"
                    f"（界面上只会写「未获取」，读者只能猜）",
                )
                # 闸门三：两种空格不能同时出现。
                self.assertFalse(
                    reason and na_reason,
                    f"{scope} {code} 的 {metric} 同时被标成「未获取」和「不适用」",
                )
                # 闸门二：理由是一句人话。
                text = (reason or na_reason).strip()
                self.assertNotIn(text, PLACEHOLDERS, f"{scope} {code} 的 {metric} 的理由是占位符")
                self.assertGreaterEqual(
                    len(text), 8, f"{scope} {code} 的 {metric} 的理由太短，说不清：{text!r}"
                )

    def test_provinces(self) -> None:
        self._check("provinces", WEB_DATA / "provinces.json", self._lists()["provinces"])

    def test_cities(self) -> None:
        self._check("cities", WEB_DATA / "cities.json", self._lists()["cities"])

    def test_the_reason_mentions_where_it_was_looked_for(self) -> None:
        """理由要说得出来源，不能只是一句「没有」。

        逐省逐市核对过的理由都写明了几件事之一：查的是哪张表、哪一年的公报、
        公报给的是另一个口径、还是全国就没有这张表。空着的理由等于把
        「读者只能猜」这件事又请回来一次。
        """
        lists = self._lists()
        for scope, path in (
            ("provinces", WEB_DATA / "provinces.json"),
            ("cities", WEB_DATA / "cities.json"),
        ):
            metric_list = lists[scope]
            for row in _rows(path):
                code = _code(row)
                metrics = row.get("metrics") or {}
                gaps = row.get("gaps") or {}
                na = row.get("na") or {}
                for metric in metric_list:
                    if _value(metrics.get(metric)) is not None:
                        continue
                    text = (gaps.get(metric) or na.get(metric) or "").strip()
                    if not text:
                        continue
                    self.assertTrue(
                        any(
                            k in text
                            for k in ("公报", "年鉴", "统计年鉴", "表", "水利部", "民航局",
                                      "知识产权局", "交通运输部", "统计局", "国家", "不适用",
                                      "清查", "官方", "全国", "分市", "分省")
                        ),
                        f"{scope} {code} 的 {metric} 的理由没说出是查了哪里：{text!r}",
                    )


    def test_the_emphasis_in_a_reason_is_well_formed(self) -> None:
        """理由里的 `**` 要成对。

        理由文本用 `**…**` 标出强调，界面上把它显示成强调（`format.js` 的
        `emph()`）。星号不成对的话，界面上会露出一个孤零零的星号——那不是
        强调，是排版事故。
        """
        lists = self._lists()
        for scope, path in (
            ("provinces", WEB_DATA / "provinces.json"),
            ("cities", WEB_DATA / "cities.json"),
        ):
            metric_list = lists[scope]
            for row in _rows(path):
                code = _code(row)
                metrics = row.get("metrics") or {}
                gaps = row.get("gaps") or {}
                na = row.get("na") or {}
                for metric in metric_list:
                    rec = metrics.get(metric)
                    texts = []
                    if isinstance(rec, dict):
                        texts.append(rec.get("note") or "")
                    texts.append(gaps.get(metric) or "")
                    texts.append(na.get(metric) or "")
                    for text in texts:
                        if text.count("**") % 2:
                            self.fail(
                                f"{scope} {code} 的 {metric} 的文本里有落单的星号：{text[:80]!r}"
                            )


class BulletinBackedReasonTest(unittest.TestCase):
    """闸门五：写着「公报里没有」的那些格子，回查原文确认真的没有。

    这一条要 `data/raw/province_bulletins/` 里缓存的 2025 年公报原文（不入库），
    所以 CI 上跳过——本地跑它是实的。
    """

    @classmethod
    def setUpClass(cls) -> None:
        if not RAW.exists():
            raise unittest.SkipTest("没有缓存的公报原文（data/raw 不入库），这一条只在本地跑")
        from pipeline.sources import province_bulletins as pb

        cls.pb = pb
        cls.plan = {}
        for p in pb.plan():
            cls.plan.setdefault((p["scope"], p["code"]), []).append(p)
        cls._found: dict[tuple[str, str], dict] = {}

    @classmethod
    def _mine(cls, scope: str, code: str) -> dict | None:
        """这个省/市的公报里，挖掘器读得出哪些指标。

        一座城可以有几份文件（见 plan() 里的「more」）：主文件先读，它没有的
        指标由后面的文件补上——理由要跟**全部**几份文件对得上，才算数。
        """
        key = (scope, code)
        if key in cls._found:
            return cls._found[key]
        found = None
        for entry in cls.plan.get(key, []):
            path = RAW / entry["path"]
            if not path.exists():
                continue
            text, ok = cls.pb._read_document(path, entry["url"])
            if not (ok and text):
                continue
            grids = cls.pb._read_tables(path, entry["url"])
            got = cls.pb.mine_bulletin(text, grids, entry["year"], code, None, scope=scope)
            if not got:
                continue
            found = found if found is not None else {}
            for metric, cands in got.items():
                found.setdefault(metric, cands)
        cls._found[key] = found
        return found

    def test_a_reason_claiming_the_bulletin_lacks_it_is_true(self) -> None:
        checked = 0
        prov_keys, city_keys = _rendered_metrics()
        for scope, path, metric_list in (
            ("province", WEB_DATA / "provinces.json", sorted(set(PROVINCE_METRICS) | prov_keys)),
            ("city", WEB_DATA / "cities.json", sorted(set(CITY_METRICS) | city_keys)),
        ):
            for row in _rows(path):
                code = _code(row)
                metrics = row.get("metrics") or {}
                gaps = row.get("gaps") or {}
                na = row.get("na") or {}
                for metric in metric_list:
                    if _value(metrics.get(metric)) is not None:
                        continue
                    text = (gaps.get(metric) or na.get(metric) or "").strip()
                    if "公报" not in text:
                        continue  # 这条理由说的不是公报的事，回查它没有意义
                    found = self._mine(scope, code)
                    if found is None:
                        continue  # 这份公报读不出来，回查它没有意义
                    checked += 1
                    if metric in found:
                        self.fail(
                            f"{scope} {code} 的 {metric} 写着「{text[:40]}…」，"
                            f"但挖掘器在 2025 年公报原文里读出了它：{found[metric][:1]}"
                        )
        self.assertGreater(checked, 50, "回查的格子太少，说明这条闸门没在干活")


    def test_the_numbers_the_readme_quotes_are_the_numbers_in_the_ledger(self) -> None:
        """README 里写死的那些数，必须是账本里那个数。

        **文档里的数会自己变旧**，这是这一层最容易被忽略的坏处。2026-12-19
        那一轮发现 README 里「另有 1065 项没拿到」已经比账本的 `gaps`（1060）
        多了 5——那是上一轮的陈数，连着几轮没人重算。**数字在文档里说假话，
        与界面上的数字说假话是一回事**（后者改了会被人看见，前者不会）。

        这道闸门把那几个数钉住：README 里写的「N 项没拿到」「N 项不适用」
        「当前 N 个数」，都要与 `web/data/provenance.json` 的 `summary` 对得上——
        那个 `summary` 是**构建时算出来的**，不是手抄的。

        ⚠️ 比对前先把换行与空格去掉（README 是折行的），免得换个行就误判。
        """
        prov = json.loads((WEB_DATA / "provenance.json").read_text(encoding="utf-8"))
        summary = prov.get("summary") or {}
        flat = re.sub(r"\s+", "", (ROOT / "README.md").read_text(encoding="utf-8"))

        want = {
            "项没拿到": summary.get("gaps"),
            "项**不适用**": summary.get("na"),
            "个数里": summary.get("total"),
        }
        for tail, n in want.items():
            self.assertIsNotNone(n, "账本的 summary 里没有这个数")
            self.assertIn(
                f"{n}{tail}",
                flat,
                f"README 里那个「{n}{tail}」与账本对不上——文档里的数会自己变旧，"
                f"这一条要跟着 `web/data/provenance.json` 的 summary 改",
            )

        levels = summary.get("by_level") or {}
        for key, label in (
            ("mined", "个机器读出"),
            ("manual", "个人工核对"),
            ("carried", "个沿用旧值"),
            ("ministry", "个部委口径"),
            ("yearbook", "个年鉴口径"),
        ):
            n = levels.get(key)
            self.assertIsNotNone(n, f"账本的 summary 里没有 {key} 这一档")
            self.assertIn(f"{n}{label}", flat, f"README 里「{n}{label}」与账本对不上")

        years = summary.get("by_year") or {}
        latest = max(years)
        self.assertIn(
            f"{years[latest]}个是{latest}年的",
            flat,
            f"README 里「{years[latest]} 个是 {latest} 年的」与账本对不上",
        )


if __name__ == "__main__":
    unittest.main()

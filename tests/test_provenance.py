"""这本账：一个数怎么来的 —— 口径、提取方式，与「为什么缺」。

三件事：

  * **判得对**：口径看 `source` 点名的是哪份文件，提取方式看 `note` 与出处
    那一年的文件；判不出来就不判。
  * **说得全**：每个拿到的数都带等级；留着上一轮的数、没拿到的数，都有原因。
  * **两边一样**：Python 侧 `core/provenance.py` 与浏览器侧
    `web/js/ui/provenance.js` 是同一套词——一边改了另一边不改，页面上的
    标记就跟账本对不上了。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipeline.core.gaps import (
    is_manual_document,
    load_known_gaps,
    load_not_applicable,
    metric_reasons,
    missing_gaps,
)
from pipeline.core.provenance import (
    LEVELS,
    LEVEL_ORDER,
    attach,
    caliber_of,
    doc_year,
    level_of,
    method_of,
    summarize,
    vintage,
)
from pipeline.core.stats import load_config

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"


class TestTheClassifier(unittest.TestCase):
    """口径与提取方式：判据只有两条，都得是铁证。"""

    def test_caliber_follows_the_document_named_in_the_source(self):
        self.assertEqual(
            caliber_of({"source": "交通运输部综合规划司《2025年港口货物、集装箱吞吐量》"}), "ministry"
        )
        self.assertEqual(caliber_of({"source": "水利部《中国水资源公报2025》"}), "ministry")
        self.assertEqual(
            caliber_of({"source": "中国民用航空局《2025年全国民用运输机场吞吐量排名》"}), "ministry"
        )
        self.assertEqual(
            caliber_of({"source": "国家统计局《中国统计年鉴2025》表16-3 分地区运输线路长度"}), "yearbook"
        )
        self.assertEqual(
            caliber_of({"source": "北京市统计局《北京市2025年国民经济和社会发展统计公报》"}), "bulletin"
        )
        # source 认不出来时是「该省自己的公报」——那是绝大多数数的情况。
        self.assertEqual(caliber_of({}), "bulletin")
        self.assertEqual(caliber_of({"source": None}), "bulletin")

    def test_doc_year_reads_the_year_out_of_the_document_name(self):
        self.assertEqual(doc_year("北京市统计局《北京市2025年国民经济和社会发展统计公报》"), 2025)
        self.assertEqual(doc_year("国家统计局《中国统计年鉴2025》表16-3"), 2025)
        self.assertEqual(doc_year("《2026年郑州市政府工作报告》"), 2026)
        self.assertIsNone(doc_year("没有年份的来源"))
        self.assertIsNone(doc_year(None))

    def test_method_follows_the_note_and_the_document_year(self):
        # 人一行行核对出来的：note 里明明白白写着「人工」。
        self.assertEqual(
            method_of({"note": "表是图片，机器读不出文字，人工逐行核对。", "year": 2024}, 2025),
            "manual",
        )
        # 出处是本轮那份文件 → 本轮读出来的。
        self.assertEqual(method_of({"source": "《北京市2025年统计公报》", "year": 2025}, 2025), "machine")
        # 出处是更早的那一份 → 上一轮读出来的，本轮没更新。
        self.assertEqual(method_of({"source": "《北京市2024年统计公报》", "year": 2024}, 2025), "carried")
        # 判不出来时不猜：没有 source 也没有年份 → 当作沿用旧值。
        self.assertEqual(method_of({}, 2025), "carried")

    def test_the_document_year_wins_over_the_figures_own_year(self):
        """2025 年的公报里写着「森林覆盖率为 2024 年末数据」。

        那个数是本轮机器读出来的，只是它本身是上一年的数——不能因为记录的
        `year` 写着 2024 就说它是「沿用旧值」。
        """
        rec = {
            "source": "山西省统计局《山西省2025年国民经济和社会发展统计公报》",
            "note": "[14]森林面积、森林覆盖率为2024年末数据",
            "year": 2024,
        }
        self.assertEqual(method_of(rec, 2025), "machine")
        self.assertEqual(level_of(rec, 2025), "mined")

    def test_the_caliber_wins_over_the_method(self):
        """部委口径与年鉴口径先说口径。"""
        rec = {"source": "国家统计局《中国统计年鉴2025》表16-3", "note": "人工逐行核对。", "year": 2024}
        self.assertEqual(level_of(rec, 2025), "yearbook")
        rec = {"source": "交通运输部《2025年港口货物、集装箱吞吐量》", "year": 2025}
        self.assertEqual(level_of(rec, 2025), "ministry")

    def test_attach_does_not_change_the_record(self):
        rec = {"value": 1, "year": 2025}
        out = attach(rec, 2025)
        self.assertEqual(out["level"], "mined")
        self.assertNotIn("level", rec)


class TestEveryNumberSaysWhereItCameFrom(unittest.TestCase):
    """档案里的每一条：等级要有，年份不能标错，缺的要说明为什么。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = {"provinces": load_config("provinces"), "cities": load_config("cities")}

    def _all_records(self):
        for name, rows in self.rows.items():
            for code, row in rows.items():
                if not isinstance(row, dict):
                    continue
                for metric, rec in row.items():
                    if isinstance(rec, dict) and rec.get("value") is not None:
                        yield name, code, metric, rec

    def test_the_statistical_year_appears_in_the_source_or_the_note(self):
        """年份标错是最难发现的一种错：数是对的，年份是错的。

        所以每条记录的统计年份必须能在出处或原文里找到——年鉴的「（2024年底）」、
        公报脚注里的「为 2024 年末数据」都算找到。找不到的，就是年份写错了。

        ⭐ **2026-12-24 那一轮之八起，「原文」分两栏**：界面注记（`note`，
        ≤800 字）与档案全文（`archive`，几轮攒下来的查证链，折叠在面板的
        「展开完整查证链」里）。**两栏都是这一格的正文**，年份出现在哪一栏
        都算数——面板上那个「（2025 年）」本来就是从 `year` 字段印出来的，
        这一道闸门查的是「年份字段与正文对不对得上」，正文有多栏不影响它。
        """
        bad = []
        for _name, code, metric, rec in self._all_records():
            year = rec.get("year")
            if not isinstance(year, int):
                continue
            blob = (
                f"{rec.get('source') or ''} {rec.get('note') or ''} "
                f"{rec.get('archive') or ''}"
            )
            if str(year) not in blob:
                bad.append(f"{code}·{metric}（year={year}）")
        self.assertEqual(bad, [], f"这些记录的年份在出处与原文里都找不到：{', '.join(bad[:6])}")

    def test_every_number_gets_a_level(self):
        for name, code, metric, rec in self._all_records():
            level = level_of(rec, vintage())
            self.assertIn(level, LEVELS, f"{name} {code}·{metric} 算不出等级")
            self.assertIn(level, LEVEL_ORDER)

    def test_a_number_kept_from_an_earlier_year_says_why(self):
        """留着上一轮的数（沿用旧值）必须写明为什么本轮没有更新。"""
        missing = []
        for name, rows in self.rows.items():
            for code, row in rows.items():
                if not isinstance(row, dict):
                    continue
                for metric, rec in row.items():
                    if not isinstance(rec, dict) or rec.get("value") is None:
                        continue
                    if level_of(rec, vintage()) != "carried":
                        continue
                    if metric not in missing_gaps(name, code, row, vintage()):
                        missing.append(f"{name} {code}·{metric}")
        self.assertEqual(missing, [], f"这些数是沿用旧值，却没写明原因：{', '.join(missing[:6])}")

    def test_the_known_gaps_only_list_numbers_that_are_not_fresh(self):
        """表里的每一条，要么是没拿到新数，要么是人抄的。

        广东 2025 年那一份程序读不出来（矢量 PDF，没有文字层），档案里那一
        批数是人抄的——那是本轮的数，却不是「机器读出的」。
        """
        wrong = []
        for scope, rows in self.rows.items():
            for code, metrics in load_known_gaps().get(scope, {}).items():
                row = rows.get(code) or {}
                manual = is_manual_document(scope, code)
                for metric in metrics:
                    rec = row.get(metric)
                    if not isinstance(rec, dict) or rec.get("value") is None:
                        continue
                    year = rec.get("year")
                    if isinstance(year, int) and year >= vintage() and not manual:
                        wrong.append(f"{scope} {code}·{metric}（{year} 年，本轮的新数）")
        self.assertEqual(wrong, [], f"这些是本轮的新数，不该算缺口：{', '.join(wrong[:6])}")

    def test_a_document_the_program_cannot_read_is_not_machine_read(self):
        """广东 2025 年那一份是矢量 PDF——程序读不出一个字，档案里的数是人抄的。"""
        manual_code = "440000"
        self.assertTrue(is_manual_document("provinces", manual_code))
        row = self.rows["provinces"][manual_code]
        rec = row.get("gdp")
        self.assertIsNotNone(rec)
        self.assertEqual(
            level_of(rec, vintage(), manual=True),
            "manual",
            "程序读不出来的文件，档案里的数不能标成「机器读出」",
        )
        # 部委与年鉴那两项不受影响：它们的口径本来就另有出处。
        self.assertEqual(level_of(row["port_throughput"], vintage(), manual=True), "ministry")


class TestTheLedger(unittest.TestCase):
    """web/data/provenance.json：账本与产物必须对得上。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "provenance.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 provenance.json")
        cls.ledger = json.loads(path.read_text(encoding="utf-8"))
        cls.provinces = json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
        cls.cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))

    def test_the_counts_match_the_products(self):
        total = sum(len(r.get("metrics") or {}) for r in self.provinces) + sum(
            len(r.get("metrics") or {}) for r in self.cities
        )
        self.assertEqual(self.ledger["summary"]["total"], total)

        by_level: dict[str, int] = {}
        for rows in (self.provinces, self.cities):
            for r in rows:
                for rec in (r.get("metrics") or {}).values():
                    level = rec.get("level")
                    self.assertIn(level, LEVELS, "产物里有数没有等级")
                    by_level[level] = by_level.get(level, 0) + 1
        self.assertEqual(self.ledger["summary"]["by_level"], by_level)

    def test_every_number_in_the_ledger_is_in_the_products(self):
        for scope, rows in (("provinces", self.provinces), ("cities", self.cities)):
            detail = self.ledger.get(scope) or {}
            for r in rows:
                code = str(r.get("code") or r.get("id"))
                self.assertIn(code, detail, f"{scope} {code} 不在账本里")
                for metric, rec in (r.get("metrics") or {}).items():
                    self.assertEqual(detail[code][metric]["level"], rec["level"])

    def test_the_summary_line_is_written_out(self):
        """那句总览是构建时算好的，前端不自己编。"""
        self.assertTrue(self.ledger.get("summary_line"))
        self.assertIn(str(self.ledger["summary"]["total"]), self.ledger["summary_line"])


class TestTheSummary(unittest.TestCase):
    def test_summarize_counts_and_writes_the_line(self):
        metrics = {
            "a": {"value": 1, "level": "mined"},
            "b": {"value": 2, "level": "mined"},
            "c": {"value": 3, "level": "carried"},
        }
        out = summarize(metrics)
        self.assertEqual(out["total"], 3)
        self.assertEqual(out["by_level"], {"mined": 2, "carried": 1})
        self.assertEqual(out["line"], "3 项指标：2 项机器读出、1 项沿用旧值")

    def test_an_empty_set_says_nothing(self):
        self.assertEqual(summarize({})["line"], "")


class TestTheBrowserAndPythonAgree(unittest.TestCase):
    """Python 侧与浏览器侧必须是同一套词。"""

    @classmethod
    def setUpClass(cls):
        path = ROOT / "web" / "js" / "ui" / "provenance.js"
        cls.source = path.read_text(encoding="utf-8")

    def test_the_same_levels_with_the_same_labels(self):
        pairs = re.findall(r'(\w+):\s*\{\s*label:\s*"([^"]*)",\s*blurb:\s*"([^"]*)"', self.source)
        self.assertTrue(pairs, "没在 JS 里找到等级表")
        self.assertEqual({k for k, _l, _b in pairs}, set(LEVELS))
        for key, label, blurb in pairs:
            self.assertEqual(label, LEVELS[key]["label"], f"{key} 的中文名两边不一样")
            self.assertEqual(blurb, LEVELS[key]["blurb"], f"{key} 的说明两边不一样")


class TestTheTwoKindsOfBlank(unittest.TestCase):
    """空格有两种来由：「没取到数」与「本来就没有」。

    分不清的时候，读者会把「内陆省份没有主要港口」当成「这个省的数据没查到」
    ——那是两回事，所以配置里分两节写，界面上分开标。
    """

    @classmethod
    def setUpClass(cls):
        cls.rows = {"provinces": load_config("provinces"), "cities": load_config("cities")}

    def test_every_not_applicable_entry_has_a_reason(self):
        for scope, rows in load_not_applicable().items():
            for code, metrics in rows.items():
                for metric, reason in metrics.items():
                    self.assertTrue(reason.strip(), f"{scope} {code}·{metric} 没写为什么")

    def test_nothing_is_both_a_number_and_not_applicable(self):
        """有数的项不能说「不适用」——那是自相矛盾。"""
        wrong = []
        for scope, rows in load_not_applicable().items():
            for code, metrics in rows.items():
                row = self.rows[scope].get(code) or {}
                for metric in metrics:
                    rec = row.get(metric)
                    if isinstance(rec, dict) and rec.get("value") is not None:
                        wrong.append(f"{scope} {code}·{metric}")
        self.assertEqual(wrong, [], f"这些项有数，却又标着「不适用」：{wrong}")

    def test_the_metric_wide_reasons_do_not_leak_into_the_miners_list(self):
        """`by_metric` 是界面上用的理由，不能混进逐条写的缺口表里。"""
        for scope in ("provinces", "cities"):
            for metric in metric_reasons(scope):
                self.assertNotIn(metric, load_known_gaps().get(scope, {}))

    def test_the_layers_we_could_not_fill_say_which_table_we_looked_at(self):
        """补不上的格子要写清楚查过哪张表、为什么不用。"""
        forest = metric_reasons("provinces").get("forest_cover", "")
        self.assertIn("表8-21", forest)
        self.assertIn("第九次全国森林资源清查", forest)
        hsr = metric_reasons("provinces").get("hsr_km", "")
        self.assertIn("表16-3", hsr)

    def test_the_landlocked_provinces_say_their_port_figure_does_not_apply(self):
        """内陆省份没有主要港口——那是事实，不是缺口。"""
        na = load_not_applicable()["provinces"]
        for code in ("110000", "140000", "150000", "220000", "540000", "610000", "620000", "630000", "640000", "650000"):
            self.assertIn("port_throughput", na.get(code, {}), f"{code} 没有写港口不适用")
        self.assertIn("hsr_km", na.get("540000", {}), "西藏没有高速铁路")


if __name__ == "__main__":
    unittest.main()

"""精选故事（pipeline/build/stories.py）的契约。

故事是「一条线索」：几步，每一步地图跟着走。守四件事：

  * **故事里的数不许手写**。正文里不许留下没填上的占位符；图上的每个数都要
    与省档案里的数一样；写死的数字（明年数据一更新就是错的）不许出现。
  * **只说有的**。每一步要写清这些数出自哪一年、几个省有、哪几个省没有。
  * **图层说的是它自己的指标**。图层画的与这一步说的不是一回事时，必须写明。
  * **数据不支持就不讲故事**。覆盖不够、名次没有明显错位时，构建要失败——
    宁可没有这一条，也不要一条说不清的。
"""

import json
import unittest

from pipeline.build.stories import Book, render, story_grain, story_per_head
from pipeline.core.paths import WEB_DATA
from pipeline.core.stats import METRICS, canonical
from pipeline.build.discoveries import fmt


def _prov(code, short, **metrics):
    """造一个省。metrics 的每个值是 (值, 单位, 年份)。"""
    return {
        "code": code,
        "name": short,
        "short": short,
        "metrics": {
            m: {"value": v, "unit": u, "year": y, "source": "测试公报", "url": "https://example.test"}
            for m, (v, u, y) in metrics.items()
        },
    }


def _book(n=31):
    """造 n 个省：GDP 与人均收入反向错位，粮食与人口也错位。"""
    out = []
    for i in range(n):
        out.append(
            _prov(
                f"{i:06d}",
                f"省{i}",
                population=(1000 + i * 10, "万人", 2025),
                gdp=(10000 - i * 100, "亿元", 2025),
                per_capita_income=(10000 + i * 500, "元/人", 2025),
                grain_output=(500 - i * 5, "万吨", 2025),
            )
        )
    return Book(out)


class RenderTest(unittest.TestCase):
    """占位符：填不上就报错，绝不留半成品。"""

    def test_it_fills_the_placeholders(self):
        self.assertEqual(render("甲 {a} 乙", {"a": "丙"}), "甲 丙 乙")

    def test_a_missing_placeholder_is_an_error(self):
        with self.assertRaises(KeyError):
            render("甲 {a} 乙", {})

    def test_it_leaves_braces_alone_when_there_are_none(self):
        self.assertEqual(render("没有占位符", {"a": 1}), "没有占位符")


class StoryTest(unittest.TestCase):
    """两条故事各自的形状。"""

    def setUp(self):
        self.book = _book()
        self.lens_of = {
            "gdp": {"id": "gdp", "name": "地区生产总值", "metric": "gdp"},
            "per_capita_income": {"id": "income", "name": "人均可支配收入", "metric": "per_capita_income"},
            "grain_output": {"id": "agriculture", "name": "粮食产量", "metric": "grain_output"},
            "population": {"id": "population", "name": "人口", "metric": None},
        }
        self.lens_by_key = {l["id"]: l for l in self.lens_of.values()}

    def test_the_stories_have_steps_and_no_placeholders(self):
        for story in (
            story_per_head(self.book, self.lens_of, self.lens_by_key),
            story_grain(self.book, self.lens_of, self.lens_by_key),
        ):
            self.assertTrue(story["steps"], f"{story['id']} 没有步骤")
            self.assertNotIn("{", story["lede"], f"{story['id']} 的导语里有没填的占位符")
            for step in story["steps"]:
                self.assertNotIn("{", step["text"], f"{step['id']} 的正文里有没填的占位符")
                self.assertTrue(step["source"], f"{step['id']} 没写出处")

    def test_a_step_says_what_the_map_does(self):
        for story in (
            story_per_head(self.book, self.lens_of, self.lens_by_key),
            story_grain(self.book, self.lens_of, self.lens_by_key),
        ):
            for step in story["steps"]:
                self.assertTrue(step["lens"], f"{step['id']} 没有图层")
                self.assertTrue(step["focus"], f"{step['id']} 没有点亮的省")
                self.assertEqual(len(step["focus"]), len(step["focus_names"]))

    def test_a_borrowed_lens_says_so(self):
        # 人口图层画的是格子上的人口，不是各省的人口数——这一步必须写明。
        story = story_grain(self.book, self.lens_of, self.lens_by_key)
        pop_step = next(s for s in story["steps"] if s["lens"] == "population")
        self.assertIsNone(pop_step["lens_metric"])
        self.assertTrue(pop_step["lens_note"], "借了别的图层却不说明")

    def test_too_few_provinces_is_refused(self):
        book = _book(5)
        with self.assertRaises(ValueError):
            story_per_head(book, self.lens_of, self.lens_by_key)
        with self.assertRaises(ValueError):
            story_grain(book, self.lens_of, self.lens_by_key)

    def test_no_rank_mismatch_is_refused(self):
        # 总量与人均完全同步时，没有「错位」可讲——这条故事就不该存在。
        out = []
        for i in range(31):
            out.append(
                _prov(
                    f"{i:06d}",
                    f"省{i}",
                    population=(1000 + i * 10, "万人", 2025),
                    gdp=(1000 + i * 100, "亿元", 2025),
                    per_capita_income=(10000 + i * 500, "元/人", 2025),
                    grain_output=(500 - i * 5, "万吨", 2025),
                )
            )
        with self.assertRaises(ValueError):
            story_per_head(Book(out), self.lens_of, self.lens_by_key)


class BuiltStoriesTest(unittest.TestCase):
    """构建产物 web/data/stories.json（没构建过就跳过）。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "stories.json"
        if not path.exists():
            raise unittest.SkipTest("还没有构建 web/data/stories.json")
        cls.doc = json.loads(path.read_text(encoding="utf-8"))
        cls.provinces = {
            p["code"]: p for p in json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
        }
        cls.lenses = {
            l["id"]: l
            for l in json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        }

    def test_there_are_stories(self):
        self.assertTrue(self.doc["stories"])

    def test_no_placeholder_survived(self):
        for story in self.doc["stories"]:
            self.assertNotIn("{", story["lede"])
            self.assertNotIn("{", story["title"])
            for step in story["steps"]:
                self.assertNotIn("{", step["text"])
                self.assertNotIn("{", step["title"])

    def test_every_lens_exists(self):
        for story in self.doc["stories"]:
            for step in story["steps"]:
                self.assertIn(step["lens"], self.lenses, f"{step['id']} 指向了不存在的图层")
                if step["lens_metric"] is None:
                    self.assertTrue(step["lens_note"], f"{step['id']} 借了别的图层却不说明")

    def test_the_figures_match_the_province_records(self):
        """图上每个数都要与省档案里的数一样——故事里的数不是手写的。"""
        checked = 0
        for story in self.doc["stories"]:
            for step in story["steps"]:
                fig = step.get("figure")
                if not fig or fig.get("metric") not in METRICS:
                    continue  # 派生指标（图里写明了怎么算）不在这一层核对
                metric = fig["metric"]
                for row in fig["rows"]:
                    rec = (self.provinces[row["code"]].get("metrics") or {}).get(metric)
                    self.assertIsNotNone(rec, f"{row['name']} 没有 {metric}")
                    val, _unit = canonical(self.provinces[row["code"]]["metrics"], metric)
                    self.assertAlmostEqual(row["value"], val, places=4, msg=f"{row['name']}·{metric} 对不上")
                    checked += 1
        self.assertGreater(checked, 10, "核对到的数太少，这一层测试等于没跑")

    def test_the_stats_come_from_the_data(self):
        """第一步的「第一」必须是该指标的最大值。"""
        for story in self.doc["stories"]:
            step = story["steps"][0]
            metric = step["lens_metric"]
            if not metric:
                continue
            values = [
                canonical(p["metrics"], metric)[0]
                for p in self.provinces.values()
                if metric in (p.get("metrics") or {})
            ]
            first = next(s for s in step["stats"] if s["label"] == "第一")
            top = max(values)
            self.assertEqual(
                first["value"],
                fmt(top),
                f"{step['id']} 的「第一」不是该指标的最大值",
            )

    def test_the_source_line_says_the_coverage(self):
        for story in self.doc["stories"]:
            for step in story["steps"]:
                self.assertIn("省有", step["source"], f"{step['id']} 的出处没写覆盖了几个省")


if __name__ == "__main__":
    unittest.main()

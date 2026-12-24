"""门面与文档里写死的那些数，必须与数据对得上。

2026-12-21 那一轮**上线核对**时抓到两处陈数：

* `web/index.html` 的导语与社交卡片写着「31 个省、**21 座城市**、23 个图层」——
  **21 座城市是陈数**：那是门面刚修好、地图上只有 21 座城市时的数（那次提交是
  `9324f74`），现在地图上是 **37 座**（README 一直写的是 37）。**门面比 README
  先旧**——门面上那句话没人读，所以没人发现。
* `README.md` 写着「跑测试：839 项 Python + 152 项 JavaScript」——**Python 那一项
  差着几十项**（每轮加几道闸门就多几项，从来没人回头重算）。

⭐ **门面上的数是给第一次来的人看的**，它说假话，读者就按假的那句理解这张图——
这与界面上某个数说假话是一回事，只是更难被看见。

⭐⭐ **而且这两个数都能静态数出来，不用跑测试**：
* Python 是 `tests/test_*.py` 里 `def test_` 的个数；
* JavaScript 是 `tests/js/*.test.js` 里**行首** `test(` 的个数（⚠️ 正则表达式上的
  `.test(...)` 不算——那是断言的一部分，不是用例）。

实测这两个静态数与 `python -m unittest` / `node --test` 报出来的**分毫不差**
（883 与 152），所以这道闸门可以静态判，不必在测试里再跑一遍测试。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"


def _rows(name: str) -> list[dict]:
    """产物里的行（`cities.json` 包在 `cities` 键下，`provinces.json` 包在 `provinces` 键下）。"""
    doc = json.loads((WEB_DATA / f"{name}.json").read_text(encoding="utf-8"))
    if isinstance(doc, dict):
        doc = doc.get(name, doc)
    return doc if isinstance(doc, list) else list(doc.values())


class FacadeNumbersTest(unittest.TestCase):
    """门面（`web/index.html`）与 README 里写死的那些数。"""

    def test_the_facade_counts_the_places_it_shows(self) -> None:
        """门面上那几个数，要与产物里的条数一样。

        门面的三处文案：社交卡片的 `twitter:description`、导语 `intro-lede`、
        首屏的 `og:description`。**三处都要对**——它们是三份拷贝，改一处忘了
        另两处，是这类陈数最常见的来法。

        ⚠️ 「31 个**省级行政区**」里也含「31 个省」，正则照样抓到 31——那是对的
        （省级行政区就是 31 个），不要因为多一处命中就以为写错了。
        """
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        lenses = json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        world = json.loads((WEB_DATA / "world.json").read_text(encoding="utf-8"))

        want = (
            (r"(\d[\d,]*) 个省", len(_rows("provinces")), "个省"),
            (r"(\d[\d,]*) 座城市", len(_rows("cities")), "座城市"),
            (r"(\d[\d,]*) 个(?:数据)?图层", len(lenses), "个图层"),
            (r"(\d[\d,]*) 个六边形格子", len(world["prefecture"]), "个六边形格子"),
        )
        for pattern, n, label in want:
            hits = re.findall(pattern, html)
            self.assertTrue(hits, f"门面上找不到「{label}」那一句——它被删了或改了写法")
            for got in hits:
                self.assertEqual(
                    int(got.replace(",", "")),
                    n,
                    f"门面上那个「{got} {label}」与数据对不上（{label} 实际是 {n}）",
                )

    def test_the_readme_quotes_how_many_tests_actually_run(self) -> None:
        """README 里「跑测试：N 项 Python + N 项 JavaScript」，要与真的能跑的数一样。

        这两个数**每轮都会变**（这一轮就加了四道闸门），而 README 里的那句只在
        写的时候算过一次——于是它悄悄陈了。⭐ **静态数出来的就是真数**：实测
        `def test_` 的个数与 `unittest` 报的数相同，行首 `test(` 的个数与
        `node --test` 报的数相同。

        ⚠️ JavaScript 那一半只数**行首**的 `test(`：正则上的 `.test(...)`（断言
        里用）是另一回事，会多算 3 个。
        """
        py = sum(
            len(re.findall(r"(?m)^[ \t]*def test_", p.read_text(encoding="utf-8")))
            for p in sorted((ROOT / "tests").glob("test_*.py"))
        )
        js = sum(
            len(re.findall(r"(?m)^[ \t]*test\(", p.read_text(encoding="utf-8")))
            for p in sorted((ROOT / "tests" / "js").glob("*.test.js"))
        )
        flat = re.sub(r"\s+", "", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn(
            f"{py}项Python",
            flat,
            f"README 里「{py} 项 Python」那一处不见了——它写着多少项能跑的测试，"
            f"改了闸门就得跟着改",
        )
        self.assertIn(
            f"{js}项JavaScript",
            flat,
            f"README 里「{js} 项 JavaScript」那一处不见了——它写着多少项能跑的测试，"
            f"改了用例就得跟着改",
        )
        # ⭐⭐ **路线图的「阶段总览」那一张表也是当前状态的声明**（2026-12-24
        # 那一轮之八加的）：它写着「889 项 Python + 152 项 JavaScript 测试」——
        # 那是好几轮前的数了。⚠️ **只查总览，不查逐轮日志**——日志里那些数是
        # **当时的记录**（每一轮写下它那一刻的数），改它们等于篡改历史。
        roadmap = (ROOT / "docs" / "CHINACIV_ROADMAP.md").read_text(encoding="utf-8")
        # ⭐ 取「## 阶段总览」那一节本身（它是第一个二级标题，
        # 所以不能按「第一个 \n## 」切——那样切掉的正是这张表）。
        overview = roadmap.split("## 阶段总览", 1)[1].split("\n## ", 1)[0]
        overview = re.sub(r"\s+", "", overview)
        for needle, what in ((f"{py}项Python", "Python"), (f"{js}项JavaScript", "JavaScript")):
            self.assertIn(
                needle,
                overview,
                f"⭐⭐ **路线图的「阶段总览」表里那个「{what} 测试数」是陈的**——"
                f"它写着 {needle}，可现在真跑的是 {py} 项 Python + {js} 项 JavaScript。"
                f"⚠️ **只改总览那一张表**，逐轮日志里的数是当时的记录，不要动",
            )


if __name__ == "__main__":
    unittest.main()

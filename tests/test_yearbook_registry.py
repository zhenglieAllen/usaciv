"""年鉴表的索引：每一个年鉴口径的数，都要在这张表里找得到。

`pipeline/config/yearbook_tables.json` 记着本项目正在用的那几张《中国统计
年鉴》分地区表：表号、表名、地址、哪一年、哪一列、口径、全国行、验抄的办法、
**以及守它的那几个测试文件**。

**为什么要有这张索引**：年鉴是**图片**（没有文本层），31 行的数是人工逐行抄的
——抄的时候有没有抄对，靠的是每个指标各自的测试（`guarded_by` 指的那些）里
写死的那份 TABLE 与「加法验抄」的断言。

可那些测试是**散在各个文件里**的：谁知道本项目到底用了哪几张年鉴表？2026 版
年鉴出版时，那些表都要照原样重抄一遍——照着什么抄？照着这张索引。

所以这一组测试守四件事：

  * 每一个年鉴口径的指标都能在索引里找到一条（漏了 = 2026 版出版时忘了抄）；
  * 索引里写的测试文件真的存在（索引指向了一个不存在的文件 = 那条记录的数
    没有独立见证）；
  * 索引里的表号与地址，与 config 里那些记录写的是同一张表（两处对不上 = 有
    一处记错了）；
  * 每一项都写明了验抄的办法与全国行（没有验抄办法的抄录 = 没人知道抄对没有）。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.paths import CONFIG

ROOT = Path(__file__).resolve().parents[1]


def _registry() -> dict:
    return json.loads((CONFIG / "yearbook_tables.json").read_text(encoding="utf-8"))


def _provinces() -> dict:
    return json.loads((CONFIG / "provinces.json").read_text(encoding="utf-8"))


def _columns(reg: dict) -> dict[str, dict]:
    """指标 → 它在哪一张表的哪一列。"""
    out: dict[str, dict] = {}
    for table in reg.get("tables") or []:
        for col in table.get("columns") or []:
            out[col["metric"]] = {**col, "table": table}
    return out


class YearbookRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = _registry()
        cls.cols = _columns(cls.reg)
        cls.provinces = _provinces()

    def _yearbook_metrics(self) -> set[str]:
        """config 里出处是年鉴的那些指标。"""
        out: set[str] = set()
        for row in self.provinces.values():
            for metric, rec in (row or {}).items():
                if isinstance(rec, dict) and "统计年鉴" in (rec.get("source") or ""):
                    out.add(metric)
        return out

    def test_every_yearbook_figure_is_in_the_registry(self) -> None:
        """漏了 = 2026 版年鉴出版时忘了抄这张表。"""
        missing = sorted(self._yearbook_metrics() - set(self.cols))
        self.assertEqual(missing, [], f"这些年鉴口径的指标没进索引：{missing}")

    def test_the_registry_has_no_phantom_metrics(self) -> None:
        """索引里不能有 config 里根本没有的指标。"""
        phantom = sorted(set(self.cols) - self._yearbook_metrics())
        self.assertEqual(phantom, [], f"索引里这几个指标在 config 里不存在：{phantom}")

    def test_the_guard_tests_exist(self) -> None:
        """索引指向的测试文件必须真的存在。

        指向一个不存在的文件 = 那条记录的数没有独立见证（抄错了没人抓）。
        """
        for metric, col in self.cols.items():
            for name in [n.strip() for n in (col["table"].get("guarded_by") or "").split(",")]:
                self.assertTrue(name, f"{metric} 没有写是哪个测试守着的")
                self.assertTrue(
                    (ROOT / name).exists(),
                    f"{metric} 指向的测试文件不存在：{name}",
                )

    def test_the_table_and_the_figure_agree(self) -> None:
        """索引里的表号与地址，与 config 里那些记录写的是同一张表。"""
        for metric, col in self.cols.items():
            table = col["table"]
            sources = {
                (row.get(metric) or {}).get("source")
                for row in self.provinces.values()
                if isinstance((row.get(metric) or {}).get("source"), str)
            }
            urls = {
                (row.get(metric) or {}).get("url")
                for row in self.provinces.values()
                if isinstance((row.get(metric) or {}).get("url"), str)
            }
            self.assertTrue(sources, f"{metric} 在 config 里没有出处")
            for src in sources:
                self.assertIn(
                    f"表{table['table']}",
                    src,
                    f"{metric} 的出处写的是「{src}」，索引里写的是表{table['table']}",
                )
            for url in urls:
                self.assertEqual(
                    url,
                    table["url"],
                    f"{metric} 的地址与索引里的对不上",
                )

    def test_every_table_says_how_it_was_checked(self) -> None:
        """每一项都要写明验抄的办法与全国行。"""
        for metric, col in self.cols.items():
            table = col["table"]
            self.assertTrue(
                (table.get("verification") or "").strip(),
                f"{metric} 所在的表没有写验抄的办法",
            )
            self.assertTrue(
                (table.get("national_row") or "").strip(),
                f"{metric} 所在的表没有写全国那一行",
            )
            self.assertTrue(
                (table.get("data_year") or 0) >= 2000,
                f"{metric} 所在的表没有写数据年份",
            )
            self.assertTrue(
                (col.get("unit") or "").strip(),
                f"{metric} 没有写单位",
            )
            self.assertTrue(
                (col.get("provinces") or 0) >= 1,
                f"{metric} 没有写有几个省",
            )

    def test_the_almanac_is_named(self) -> None:
        """索引要写明用的是哪一版年鉴，以及下一版出了没有。"""
        almanac = self.reg.get("almanac") or {}
        self.assertTrue((almanac.get("current") or "").strip())
        self.assertTrue((almanac.get("url") or "").strip())
        self.assertTrue((almanac.get("next") or "").strip())


if __name__ == "__main__":
    unittest.main()

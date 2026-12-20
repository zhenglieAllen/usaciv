"""年鉴表的索引：每一个年鉴口径的数，都要在这张表里找得到。

`pipeline/config/yearbook_tables.json` 记着本项目正在用的那几张年鉴表：表号、
表名、地址、哪一年、哪一列、口径、全国行、验抄的办法、**以及守它的那几个测试
文件**。索引分**两段**，因为年鉴有两种：

  * `tables`——《中国统计年鉴》的**分地区表**：31 个省同出一张表，是**全国
    一把尺子**；
  * `provincial_tables`——**各省自己的年鉴**里那一张只覆盖本省的表：**一省
    一把尺子**（2026-12-18 那一轮起有第一条：《贵州统计年鉴2026》表18-1
    「旅游业」）。

**为什么要有这张索引**：年鉴是**图片**（没有文本层），那些数是人工逐行抄的
——抄的时候有没有抄对，靠的是每个指标各自的测试（`guarded_by` 指的那些）里
写死的那份 TABLE 与「加法验抄」的断言。

可那些测试是**散在各个文件里**的：谁知道本项目到底用了哪几张年鉴表？2026 版
年鉴出版时，那些表都要照原样重抄一遍——照着什么抄？照着这张索引。

所以这一组测试守六件事：

  * 每一个年鉴口径的指标都能在索引里找到一条（漏了 = 2026 版出版时忘了抄）；
  * 索引里写的测试文件真的存在（索引指向了一个不存在的文件 = 那条记录的数
    没有独立见证）；
  * 索引里的表号与地址，与 config 里那些记录写的是同一张表（两处对不上 = 有
    一处记错了）——**全国那一段**要求引用这个指标的**每一个省**都引这张表；
  * **省年鉴那一段**相反：那张表只覆盖本省，**只有它覆盖的那个省引它**，别的
    省引各自的官方文件不算错；
  * 同一个指标不许在两段里都登记（说得清它该按哪一段的规矩守）；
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


def _columns(reg: dict, section: str = "tables") -> dict[str, dict]:
    """指标 → 它在哪一张表的哪一列（全国那一段：一张表，31 个省同一把尺子）。

    `tables` 是《中国统计年鉴》的**分地区表**——一个指标只在一张表里。
    """
    out: dict[str, dict] = {}
    for table in reg.get(section) or []:
        for col in table.get("columns") or []:
            out[col["metric"]] = {**col, "table": table}
    return out


def _provincial_columns(reg: dict) -> dict[str, list[dict]]:
    """指标 → 引用它的那些**省年鉴表**（各省各一张，所以一个指标可以有多张）。

    ⭐ **这一段与全国那一段结构不同**：全国那几张表整层同用（一个指标一张表）；
    省年鉴这一段是**各省各引各省的**——两省都补同一个指标时，这个指标就有
    两张表，**都要登记、都要有抄录见证、都要被闸门逐张核过**。
    """
    out: dict[str, list[dict]] = {}
    for table in reg.get("provincial_tables") or []:
        for col in table.get("columns") or []:
            out.setdefault(col["metric"], []).append({**col, "table": table})
    return out


class YearbookRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reg = _registry()
        cls.cols = _columns(cls.reg)
        cls.prov_cols = _provincial_columns(cls.reg)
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
        missing = sorted(self._yearbook_metrics() - set(self.cols) - set(self.prov_cols))
        self.assertEqual(missing, [], f"这些年鉴口径的指标没进索引：{missing}")

    def test_the_registry_has_no_phantom_metrics(self) -> None:
        """索引里不能有 config 里根本没有的指标。"""
        phantom = sorted(
            set(self.cols) - self._yearbook_metrics()
            | (set(self.prov_cols) - self._yearbook_metrics())
        )
        self.assertEqual(phantom, [], f"索引里这几个指标在 config 里不存在：{phantom}")

    def test_a_metric_is_not_registered_in_both_sections(self) -> None:
        """一个指标不许同时登记在全国段与省年鉴段。

        两段的规矩不同（全国段：所有省同表；省年鉴段：只有它覆盖的那个省引
        它）。同一个指标在两段里都登记，就说不清它该按哪一段的规矩守。
        """
        both = sorted(set(self.cols) & set(self.prov_cols))
        self.assertEqual(both, [], f"这几个指标在两段里都登记了：{both}")

    def test_the_guard_tests_exist(self) -> None:
        """索引指向的测试文件必须真的存在。

        指向一个不存在的文件 = 那条记录的数没有独立见证（抄错了没人抓）。
        """
        for metric, col in self.cols.items():
            self._assert_guard_exists(metric, col)
        for metric, cols in self.prov_cols.items():
            for col in cols:
                self._assert_guard_exists(metric, col)

    def _assert_guard_exists(self, metric: str, col: dict) -> None:
        """这一列写明了是哪个测试文件守着的——那个文件必须真的存在。"""
        for name in [n.strip() for n in (col["table"].get("guarded_by") or "").split(",")]:
            self.assertTrue(name, f"{metric} 没有写是哪个测试守着的")
            self.assertTrue(
                (ROOT / name).exists(),
                f"{metric} 指向的测试文件不存在：{name}",
            )

    def test_the_table_and_the_figure_agree(self) -> None:
        """索引里的表号与地址，与 config 里那些记录写的是同一张表。

        这一条守的是**全国一把尺子**的那一段（《中国统计年鉴》的分地区表）：
        引用这个指标的**每一个省**都得引这张表、给这个地址——一层里混了来源，
        图上一个颜色底下就是两套尺子。
        """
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

    def test_a_provincial_almanac_is_cited_only_by_its_own_province(self) -> None:
        """省年鉴里那一张只覆盖本省的表：**只有它覆盖的那个省引它**。

        2026-12-18 那一轮起有了第一条：《贵州统计年鉴2026》表18-1「旅游业」
        把「国内旅游花费」与「入境旅游花费」分列着——贵州国内口径那一格就是
        它给���（此前全省的公开渠道只给合计或只给增速）。

        ⭐ **规矩为什么不是「所有省同表」**：那张表**只覆盖贵州**。别的省引
        各自的官方文件（省《统计公报》、省文旅厅的发布、省委机关报专栏、人大
        答复……）——这一层本来就是**各省各报各的、不排先后**。要求「22 个省都
        引贵州的省年鉴」是空转；要求「所有省引同一张表」在只有一省有这张表时
        反而把规矩用错了地方。

        所以这一段守的是三件事：
          * 那张表覆盖的那个省，它引这一格时**要点名这张表、给这个地址**；
          * **别的省不许引这张表**（它不覆盖它们）；
          * 那个省引这一格时，出处得是**这张表**，不许是别的文件（否则索引里
            这一条就是假的）。
        """
        for metric, cols in self.prov_cols.items():
            for col in cols:
                table = col["table"]
                code = table.get("scope_province")
                self.assertTrue(code, f"表{table['table']} 没写它覆盖哪个省")
                self.assertIn(
                    code,
                    self.provinces,
                    f"表{table['table']} 说它覆盖 {code}，可省档案里没有这一省",
                )
                rec = (self.provinces.get(code) or {}).get(metric) or {}
                self.assertIsNotNone(
                    rec.get("value"),
                    f"{code} 的 {metric} 是空的，可索引说它引表{table['table']}",
                )
                self.assertIn(
                    f"表{table['table']}",
                    rec.get("source") or "",
                    f"{code} 的 {metric} 的出处没有点名表{table['table']}："
                    f"{(rec.get('source') or '')[:60]}…",
                )
                self.assertEqual(
                    rec.get("url"),
                    table["url"],
                    f"{code} 的 {metric} 的地址与索引里的对不上",
                )
                for other, row in self.provinces.items():
                    if other == code:
                        continue
                    other_rec = (row or {}).get(metric) or {}
                    self.assertNotIn(
                        f"表{table['table']}",
                        other_rec.get("source") or "",
                        f"{other} 也引了表{table['table']}——那张表只覆盖 {code}",
                    )

    def test_every_table_says_how_it_was_checked(self) -> None:
        """每一项都要写明验抄的办法与全国行。

        省年鉴那一段也照这条守：它没有全国行，但要**写明**它没有全国行——
        「这张表只覆盖一省」本身就是读者要知道的事。**每一张**省年鉴表都守。
        """
        for metric, col in self.cols.items():
            self._assert_table_says_how_it_was_checked(metric, col)
        for metric, cols in self.prov_cols.items():
            for col in cols:
                self._assert_table_says_how_it_was_checked(metric, col)

    def _assert_table_says_how_it_was_checked(self, metric: str, col: dict) -> None:
        """这张表写明了验抄的办法、数据年份、单位与覆盖了几个省。"""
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

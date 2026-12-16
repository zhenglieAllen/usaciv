"""城市的名次：只在**同一把尺子、同一时点**的城市之间排。

这一层原先是「有数的城市排一条线」——合肥的高校数停在 2024 年、长沙的粮食
停在 2024 年、天津的旅游停在 2024 年，混着年份的名次是假的。发电量那一条早
就是分组排的（它有两种口径：全社会与本市公报），其余十一条一直不是。

**闸门（`pipeline/check.py` 的 `_check_city_ranks`）本来就是按分组写的**——
它对每一个产出都按 `yield_group` 分组验「每组是 1..N 的排列、单座组不给名
次」。是构建器没跟上：只有发电量那条照做了，其余十一条直接排序。这两个规则
不一致，才让混年份的名次过了闸门。

这一组测试守三件事：名次不跨年；组里只有一座时不给名次；各省各报各的指标
（高校数、森林覆盖率、文化产业增加值）不出名次。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline.core.stats import CITY_NOT_COMPARABLE

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"


def _cities() -> list[dict]:
    return json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))


class CityRanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not (WEB_DATA / "cities.json").exists():
            raise unittest.SkipTest("还没构建 cities.json")
        cls.cities = _cities()

    def _groups(self, key: str) -> dict:
        groups: dict = {}
        for c in self.cities:
            if (c.get("yields") or {}).get(key) is None:
                continue
            g = tuple((c.get("yield_group") or {}).get(key) or ())
            groups.setdefault(g, []).append(c)
        return groups

    def test_a_rank_never_crosses_years(self) -> None:
        """一座城市的名次不能跟别的年份的城市比。"""
        for key in self._all_rank_keys():
            for group, members in self._groups(key).items():
                years = {
                    (m.get("metrics") or {}).get(self._metric_of(key), {}).get("year")
                    for m in members
                    if (m.get("metrics") or {}).get(self._metric_of(key))
                }
                years.discard(None)
                self.assertLessEqual(
                    len(years),
                    1,
                    f"{key} 这一组里混着 {sorted(years)} 年的数（组 {group}）",
                )

    def test_a_lone_city_gets_no_rank(self) -> None:
        """组里只有一座时没有名次——没有可比的对手。"""
        for key in self._all_rank_keys():
            for group, members in self._groups(key).items():
                if len(members) < 2:
                    for m in members:
                        self.assertNotIn(
                            key,
                            m.get("ranks") or {},
                            f"{m.get('name')} 独自一组，却有了名次",
                        )

    def test_the_metrics_that_cannot_be_compared_have_no_ranks(self) -> None:
        """各省各报各的指标不出名次。"""
        for key in CITY_NOT_COMPARABLE:
            for c in self.cities:
                self.assertNotIn(
                    key,
                    c.get("ranks") or {},
                    f"{c.get('name')} 的「{key}」有了名次——各省各报各的，排先后是假的",
                )
                # 值还在，说明写在这里，读者看得见。
                if (c.get("yields") or {}).get(key) is not None:
                    self.assertIn(
                        key,
                        c.get("yield_notes") or {},
                        f"{c.get('name')} 的「{key}」没有说明——读者不知道它为什么不能比",
                    )

    def _all_rank_keys(self) -> set[str]:
        keys: set[str] = set()
        for c in self.cities:
            keys |= set(c.get("ranks") or {})
        return keys

    def _metric_of(self, key: str) -> str:
        """产出键 → 那个产出用的是哪个指标。"""
        from pipeline.build.cities import CITY_YIELDS

        for yield_key, metric in CITY_YIELDS:
            if yield_key == key:
                return metric
        return key


class CityYieldYears(unittest.TestCase):
    """这一格画的是哪一年的数，要说得出。

    省那一层的图层有 year_note（「17 个省有这一项：13 个是 2025 年的，4 个是
    2024 年的」）。城市这一层没有图层对象——那 9 个产出是每座城市一张卡片——
    所以年份不是最新那一年的城市，卡片上得写一句（长沙的粮食是 2024 年的，
    天津与石家庄的旅游收入也是）。

    名次已经按年份分组了（见上面那一组测试），但读者看见的是一个数——
    不写出来，他会把 2024 与 2025 的数当成同一年比。

    **那句话只数同一把尺子、同一口径的那些城市**（分组键去掉年份那一项就是
    「同类」）：旅游收入有两个口径，拿全口径的城市去数「有几座是 2025 年的」，
    数的是另一件事；组里只有自己一座城的时候（呼和浩特的发电量用的是全国一把
    尺子，别的城市用的是本市公报那一把），那句话就不必说——年份本来就写在
    格子里。
    """

    @classmethod
    def setUpClass(cls) -> None:
        if not (WEB_DATA / "cities.json").exists():
            raise unittest.SkipTest("还没构建 cities.json")
        cls.cities = _cities()

    def _year_of(self, city: dict, key: str):
        group = (city.get("yield_group") or {}).get(key)
        return group[1] if group else None

    def _peer(self, city: dict, key: str) -> tuple:
        """同一把尺子、同一口径的那些城市。

        分组键是 `[指标, 年份, 口径]`（旅游收入有两个口径），去掉**年份**那一
        项就是「同类」。年份那句话只对同类数——拿全口径的城市去数「有几座是
        2025 年的」，数的是另一件事。
        """
        group = (city.get("yield_group") or {}).get(key) or ()
        return (group[0], *group[2:]) if len(group) >= 2 else ()

    def _newest(self, key: str, peer: tuple | None = None) -> int | None:
        years = [
            self._year_of(c, key)
            for c in self.cities
            if (c.get("yields") or {}).get(key) is not None
            and (peer is None or self._peer(c, key) == peer)
        ]
        years = [y for y in years if isinstance(y, int)]
        return max(years) if years else None

    def test_the_older_figures_say_which_year_they_are(self) -> None:
        checked = 0
        for c in self.cities:
            for key in (c.get("yield_group") or {}):
                year = self._year_of(c, key)
                newest = self._newest(key, self._peer(c, key))
                if not isinstance(year, int) or not isinstance(newest, int) or year == newest:
                    continue
                note = (c.get("yield_notes") or {}).get(key)
                self.assertTrue(
                    note,
                    f"{c.get('name')} 的「{key}」是 {year} 年的数，却没有写明是哪一年",
                )
                self.assertIn(f"{year} 年", note, f"{c.get('name')} 的「{key}」")
                self.assertIn("年的数", note, f"{c.get('name')} 的「{key}」")
                checked += 1
        self.assertGreater(checked, 0, "没有一格是旧年份的——这一层全都齐了？")

    def test_the_note_never_claims_another_year(self) -> None:
        """注记里写的年份就是这一格自己的年份。"""
        for c in self.cities:
            for key, note in (c.get("yield_notes") or {}).items():
                if "年的数" not in note:
                    continue
                year = self._year_of(c, key)
                self.assertTrue(
                    f"{year} 年" in note,
                    f"{c.get('name')} 的「{key}」注记里说的年份不是它自己的年份（{year}）",
                )


if __name__ == "__main__":
    unittest.main()

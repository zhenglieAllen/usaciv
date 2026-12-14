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


if __name__ == "__main__":
    unittest.main()

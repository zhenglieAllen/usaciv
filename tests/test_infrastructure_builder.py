"""交通线要素图层：pipeline/build/infrastructure.py。

这个图层有四条硬规矩，测试就盯这四条：

* **连线只连相邻的格子** —— 不相邻就用六边形直线补，补出来的每一段也必须相邻；
* **只擦到格角的样点丢掉** —— 否则沿着格子边界走的路会在两排格子之间来回跳；
* **不在中国陆地上不画** —— 一端是他国国土的连线不画，两端都在水上的也不画；
* **同一对格子只出现一次，取最好的等级** —— 高速不会同时又算成一般道路。

另外还有一层是**契约层**：`check()` 得能抓住不合契约的产出（a 不小于 b、
不相邻、重复、落在国外）。
"""

import json
import math
import tempfile
import unittest
from pathlib import Path

from pipeline.build.infrastructure import (
    CORNER_DROP,
    ROAD_CLASSES,
    RAIL_TIERS,
    _axial,
    _collect,
    _hex_line,
    _offset,
    check,
    rail_tier,
    road_class,
)
from pipeline.core.hexgrid import HexGrid


def _grid() -> HexGrid:
    return HexGrid(radius=20.0, cols=10, rows=10)


def _owner(grid: HexGrid, foreign: set[int] | None = None, water: set[int] | None = None) -> list[int]:
    owner = [0] * grid.size
    for c in foreign or ():
        owner[c] = -2
    for c in water or ():
        owner[c] = -1
    return owner


def _center(grid: HexGrid, col: int, row: int) -> tuple[float, float]:
    return grid.center(col, row)


def _vertex(grid: HexGrid, col: int, row: int, k: int = 0) -> tuple[float, float]:
    """格子 (col,row) 的第 k 个顶点（点朝上，y 向下）。"""
    cx, cy = grid.center(col, row)
    ang = math.radians(30 + 60 * k)
    return (cx + grid.radius * math.cos(ang), cy + grid.radius * math.sin(ang))


class TestHexCoordinates(unittest.TestCase):
    def test_axial_and_offset_are_inverses(self):
        grid = _grid()
        for index in (0, 1, 11, 12, 55, 99):
            q, r = _axial(grid, index)
            self.assertEqual(_offset(grid, q, r), index)

    def test_a_hex_line_stays_on_neighbours(self):
        grid = _grid()
        line = _hex_line(grid, grid.index(1, 1), grid.index(7, 4))
        self.assertGreater(len(line), 2)
        for a, b in zip(line, line[1:]):
            self.assertIn(b, grid.neighbours(a))

    def test_a_line_outside_the_grid_has_no_cell(self):
        grid = _grid()
        self.assertEqual(_offset(grid, 99, 99), -1)


class TestClasses(unittest.TestCase):
    def test_an_expressway_is_class_zero(self):
        self.assertEqual(road_class({"expressway": 1, "level": None}), 0)
        self.assertEqual(road_class({"expressway": 0, "level": "Interstate"}), 0)

    def test_every_other_road_is_class_one(self):
        self.assertEqual(road_class({"expressway": 0, "level": None, "type": "Road"}), 1)

    def test_the_rail_tier_follows_the_scale_rank(self):
        self.assertEqual(rail_tier({"scalerank": 4}), 0)
        self.assertEqual(rail_tier({"scalerank": 6}), 0)
        self.assertEqual(rail_tier({"scalerank": 7}), 1)
        self.assertEqual(rail_tier({"scalerank": 10}), 1)

    def test_the_classes_are_the_ones_the_legend_knows(self):
        self.assertEqual(len(ROAD_CLASSES), 2)
        self.assertEqual(len(RAIL_TIERS), 2)


class TestCollect(unittest.TestCase):
    def test_a_line_between_two_neighbours_makes_one_link(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        links = _collect(grid, _owner(grid), [{"lines": [[_center(grid, 2, 2), _center(grid, 3, 2)]]}], road_class)
        self.assertEqual(links, {(a, b): 1})

    def test_a_line_that_only_clips_a_corner_makes_no_link(self):
        grid = _grid()
        vx, vy = _vertex(grid, 4, 4)
        # 沿着一个顶点两侧各 1 公里走：每个样点都离顶点太近，都被当成「只擦到角」
        links = _collect(
            grid,
            _owner(grid),
            [{"lines": [[(vx - 1.0, vy - 1.0), (vx + 1.0, vy + 1.0)]]}],
            road_class,
        )
        self.assertEqual(links, {})

    def test_a_link_on_foreign_ground_is_not_drawn(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        links = _collect(
            grid,
            _owner(grid, foreign={b}),
            [{"lines": [[_center(grid, 2, 2), _center(grid, 3, 2)]]}],
            road_class,
        )
        self.assertEqual(links, {})

    def test_a_link_between_two_water_cells_is_not_drawn(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        links = _collect(
            grid,
            _owner(grid, water={a, b}),
            [{"lines": [[_center(grid, 2, 2), _center(grid, 3, 2)]]}],
            road_class,
        )
        self.assertEqual(links, {})

    def test_a_pair_appears_once_and_keeps_the_best_class(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        links = _collect(
            grid,
            _owner(grid),
            [
                {"expressway": 0, "lines": [[_center(grid, 2, 2), _center(grid, 3, 2)]]},
                {"expressway": 1, "lines": [[_center(grid, 2, 2), _center(grid, 3, 2)]]},
            ],
            road_class,
        )
        self.assertEqual(links, {(a, b): 0})

    def test_a_line_leaving_the_grid_breaks_rather_than_jumping(self):
        grid = _grid()
        links = _collect(
            grid,
            _owner(grid),
            [{"lines": [[_center(grid, 8, 8), (10000.0, 10000.0)]]}],
            road_class,
        )
        # 出了网格就没有连线；不会拉一条横跨半张图的线
        for (u, v) in links:
            self.assertIn(v, grid.neighbours(u))


class TestCheck(unittest.TestCase):
    def _write(self, links, rail=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        grid = _grid()
        (d / "world.json").write_text(
            json.dumps({"grid": {"radius": 20.0, "cols": 10, "rows": 10}, "owner": _owner(grid)}),
            encoding="utf-8",
        )
        (d / "infrastructure.json").write_text(
            json.dumps(
                {
                    "schema": "chinaciv-infrastructure/1",
                    "lang": "zh",
                    "sources": ["natural_earth_roads"],
                    "road_classes": ROAD_CLASSES,
                    "rail_tiers": RAIL_TIERS,
                    "roads": links,
                    "rail": rail or [],
                }
            ),
            encoding="utf-8",
        )
        return d

    def test_a_good_file_has_no_failure(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        report = check(self._write([[a, b, 0]]))
        self.assertEqual([level for level, _ in report if level == "FAIL"], [])

    def test_a_link_that_is_not_between_neighbours_fails(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(7, 7)
        report = check(self._write([[a, b, 0]]))
        self.assertTrue(any(level == "FAIL" and "not neighbours" in msg for level, msg in report))

    def test_a_pair_that_appears_twice_fails(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        report = check(self._write([[a, b, 0], [a, b, 1]]))
        self.assertTrue(any(level == "FAIL" and "twice" in msg for level, msg in report))

    def test_a_link_with_the_wrong_order_fails(self):
        grid = _grid()
        a, b = grid.index(2, 2), grid.index(3, 2)
        report = check(self._write([[b, a, 0]]))
        self.assertTrue(any(level == "FAIL" and "below b" in msg for level, msg in report))


if __name__ == "__main__":
    unittest.main()

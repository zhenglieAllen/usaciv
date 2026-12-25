"""手写统计数据文件（pipeline/config/*.json）的完整性检查。

这一组测试守的是用户提的几条硬规矩：
  * 缺失数据必须是 null，不能是 0，也不能是模型编出来的数；
  * 每个数字都要带单位、统计年份和来源，来源要能点开；
  * 城市与省份的结构必须统一——21 个城市有完全一样的指标字段；
  * 单位必须是规范单位，不能一个城市用「人」另一个用「万人」。
"""

import json
import unittest

from pipeline.core.paths import CONFIG
from pipeline.core.stats import (
    CANONICAL_UNITS,
    METRICS,
    UNIT_SCALE,
    YEARBOOK_CALIBER,
    load_config,
    merge_bulletins,
    merge_ministry,
    merge_newer,
)

THIS_YEAR = 2026


def load(name):
    return json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))


class RecordTest(unittest.TestCase):
    """每个统计记录的形状。"""

    def _check_record(self, where, key, rec):
        self.assertIsInstance(rec, dict, f"{where}.{key} 不是记录")
        for field in ("value", "unit", "year", "source", "url", "verified"):
            self.assertIn(field, rec, f"{where}.{key} 缺少字段 {field}")
        value = rec["value"]
        if value is None:
            return  # 未获取：不是缺陷
        self.assertIsInstance(value, (int, float), f"{where}.{key} 的值不是数字")
        self.assertNotEqual(value, 0, f"{where}.{key} 缺数据时应该记 null，而不是 0")
        # 公报里的原始单位可以不是规范单位（人 / 万元 / 元……），但必须能换算成
        # 规范单位——换算不过去的单位说明写错了。
        canon = CANONICAL_UNITS[key]
        self.assertTrue(rec["unit"], f"{where}.{key} 没有单位")
        if rec["unit"] != canon:
            self.assertIn(rec["unit"], UNIT_SCALE.get(key, {}), f"{where}.{key} 的单位 {rec['unit']} 无法换算成 {canon}")
        self.assertIsInstance(rec["year"], int, f"{where}.{key} 没有统计年份")
        self.assertGreaterEqual(rec["year"], 2000)
        self.assertLessEqual(rec["year"], THIS_YEAR)
        self.assertTrue(rec["source"].strip(), f"{where}.{key} 没有写来源")
        self.assertTrue(rec["url"].startswith("http"), f"{where}.{key} 的来源没有可访问的链接")
        self.assertIsInstance(rec["verified"], bool)

    def test_city_records_are_complete(self):
        for code, row in load("cities").items():
            for key, rec in row.items():
                self.assertIn(key, METRICS, f"{code} 里有未知指标 {key}")
                if rec is None:
                    continue
                self._check_record(f"城市 {code}", key, rec)

    def test_province_records_are_complete(self):
        for code, row in load("provinces").items():
            for key, rec in row.items():
                self.assertIn(key, METRICS, f"{code} 里有未知指标 {key}")
                if rec is None:
                    continue
                self._check_record(f"省份 {code}", key, rec)

    def test_national_records_are_complete(self):
        for key, rec in load("nation").items():
            if rec is None:
                continue
            self._check_record("全国", key, rec)


class StructureTest(unittest.TestCase):
    """城市与省份的结构必须一致。"""

    def test_every_city_has_the_same_metric_fields(self):
        cities = load("cities")
        keysets = {code: tuple(row.keys()) for code, row in cities.items()}
        distinct = set(keysets.values())
        self.assertEqual(len(distinct), 1, f"城市的指标字段不统一：{distinct}")

    def test_every_province_has_the_same_metric_fields(self):
        provinces = load("provinces")
        distinct = {tuple(row.keys()) for row in provinces.values()}
        self.assertEqual(len(distinct), 1, "省份的指标字段不统一")

    def test_a_national_metric_is_not_silently_dropped(self):
        """⚠️ 全国档案带哪些指标是**手写清单**（`pipeline/build/nation.py` 的
        `NATIONAL_METRICS`）⇒ 新加一个全国指标却忘了登记，**页面上就没有这一格**
        ——2026-12-25 那一轮之四就踩过：配置里有 25.09，产物里没有。

        ⇒ 下面这几项是**有意不进全国档案**的（清单是决策表，产物里只有清单上
        的那些）；**除此之外**，配置里每个全国指标都必须在产物里。
        """
        excluded = {
            # 各省报的矿种不同（煤／油／矿石／铝），全国数没有意义。
            "mineral_output",
            # 各省的床位口径不同（新疆是「医院、卫生院实有床位」，窄一层）。
            "hospital_beds",
            # 既有：全国档案里本来就没有这一格（不是本轮引入的）。
            "tourism_revenue_domestic",
        }
        built = json.loads(
            (CONFIG.parent.parent / "web" / "data" / "nation.json").read_text(encoding="utf-8")
        )
        records = (built.get("nation") or {}).get("records") or {}
        for key in load("nation"):
            if key in excluded:
                continue
            self.assertIn(key, records, f"全国那一格 {key} 在配置里有、产物里没有")

    def test_city_codes_are_adcodes(self):
        for code in load("cities"):
            self.assertRegex(code, r"^\d{6}$", f"{code} 不是 GB/T 2260 行政区划代码")

    def test_first_batch_has_the_required_cities(self):
        roster = load("city_roster")["cities"]
        names = {c["name"] for c in roster}
        required = {
            "北京", "上海", "深圳", "广州", "杭州", "成都", "重庆", "武汉", "南京", "苏州",
            "西安", "天津", "郑州", "青岛", "宁波", "厦门", "长沙", "合肥", "济南", "昆明", "哈尔滨",
        }
        self.assertTrue(required.issubset(names), f"首批城市缺：{sorted(required - names)}")
        self.assertGreaterEqual(len(roster), 20)
        self.assertEqual(len(load("cities")), len(roster), "城市数据与名单一一对应")

    def test_there_are_thirty_one_provinces(self):
        self.assertEqual(len(load("provinces")), 31)

    def test_population_and_gdp_are_present_for_every_city(self):
        """每座城市都要有 GDP；常住人口要么有，要么写明为什么没有。

        大连与长春的公报给的是户籍人口/总人口，不是常住人口——那是**另一个
        口径**，不能拿来充数。这两座（以及往后任何一座）必须在
        `pipeline/config/known_gaps.json` 里写明原因：页面上会显示
        「未获取：原因」，读者看得见为什么空着。
        """
        gaps = load_config("known_gaps").get("cities", {})
        for code, row in load("cities").items():
            gdp = row.get("gdp")
            self.assertIsNotNone(gdp, f"{code} 缺少 gdp")
            self.assertIsNotNone(gdp["value"], f"{code} 的 gdp 是未获取")
            pop = row.get("population")
            if pop is None or pop.get("value") is None:
                self.assertIn(
                    "population", gaps.get(code, {}),
                    f"{code} 没有常住人口，也没有写明为什么",
                )

    def test_population_and_gdp_are_present_for_every_province(self):
        for code, row in load("provinces").items():
            for key in ("population", "gdp"):
                rec = row.get(key)
                self.assertIsNotNone(rec, f"{code} 缺少 {key}")
                self.assertIsNotNone(rec["value"], f"{code} 的 {key} 是未获取")

    def test_statistical_years_are_explicit(self):
        """每个城市的统计年份都要写出来，并且落在最近几年里。"""
        for code, row in load("cities").items():
            for key, rec in row.items():
                if rec is None or rec["value"] is None:
                    continue
                self.assertGreaterEqual(rec["year"], 2020, f"{code}.{key} 的统计年份太旧")


class MergeNewerTest(unittest.TestCase):
    """逐年刷新时的合并口径：逐指标，优先新年份。

    2025 年的公报读出来的数要能顶掉 config 里的 2024 年数；同一年的不动
    （config 里的数是人核对过的）；新公报没提到的指标留着旧数，连同旧年份。
    """

    def rec(self, value, year):
        return {"value": value, "unit": "万人", "year": year, "source": "s", "url": "u"}

    def test_a_newer_year_replaces_the_older_one(self):
        row = {"population": self.rec(3445.96, 2024)}
        changed = merge_newer(row, {"population": self.rec(3450.0, 2025)})
        self.assertEqual(row["population"]["value"], 3450.0)
        self.assertEqual(row["population"]["year"], 2025)
        self.assertEqual(changed, ["population"])

    def test_the_same_year_does_not_replace_what_a_person_checked(self):
        row = {"population": self.rec(3445.96, 2024)}
        merge_newer(row, {"population": self.rec(3446.0, 2024)})
        self.assertEqual(row["population"]["value"], 3445.96)

    def test_a_metric_the_new_bulletin_does_not_mention_keeps_the_old_figure(self):
        row = {"gdp": self.rec(25494.69, 2024)}
        merge_newer(row, {"population": self.rec(3450.0, 2025)})
        self.assertEqual(row["gdp"]["value"], 25494.69)
        self.assertEqual(row["gdp"]["year"], 2024)

    def test_a_hole_is_filled_whatever_the_year_is(self):
        row = {}
        merge_newer(row, {"population": self.rec(3445.96, 2023)})
        self.assertEqual(row["population"]["value"], 3445.96)

    def test_a_null_figure_is_a_hole(self):
        row = {"population": self.rec(None, 2024)}
        merge_newer(row, {"population": self.rec(3450.0, 2024)})
        self.assertEqual(row["population"]["value"], 3450.0)

    def test_nothing_is_invented(self):
        row = {}
        merge_newer(row, {"population": self.rec(None, 2024)})
        self.assertNotIn("population", row)


class MergeMinistryTest(unittest.TestCase):
    """部委的表怎么并进省档案：**同年也顶掉**，公报原来那个数接在注记里。

    与 merge_newer 的区别只有一处，但很要紧：merge_newer 遇到同一年不动
    （config 里那个数是人核对过的）。部委的表是一把尺子（31 个省同一个口径、
    同一时点），而公报里那一格各省自己报——同一件事的两个出处混在一层里，
    读者点开一个省看到的出处与另一个省不同，图上一个颜色底下是两套来源。

    所以专利那一层原先是「18 个省用公报的数、13 个省用年鉴表的数」，机场
    那一层是「18 个省用民航局的数、13 个省用公报的数」。这一轮把两处都统一
    到部委那一份，公报原来报的数接在注记里——读者看得见两个出处给的是同一
    个数。
    """

    BULLETIN = "北京市统计局《北京市2025年国民经济和社会发展统计公报》"
    MINISTRY = "国家知识产权局《2025知识产权统计年报》表3-2"

    def rec(self, value, year, source, note=""):
        return {
            "value": value,
            "unit": "件",
            "year": year,
            "source": source,
            "url": "u",
            "note": note,
        }

    def test_the_same_year_is_replaced_too(self):
        """同年也顶掉——这正是与 merge_newer 的区别。"""
        row = {"patents": self.rec(748000, 2025, self.BULLETIN, "公报原文：年末拥有有效发明专利74.8万件")}
        merge_ministry(row, {"patents": self.rec(748036, 2025, self.MINISTRY, "原文：北京 748036 件")})
        self.assertEqual(row["patents"]["value"], 748036)
        self.assertIn("国家知识产权局", row["patents"]["source"])

    def test_the_bulletin_figure_is_kept_in_the_note(self):
        """公报原来那个数不丢——接在注记里，读者看得见两个出处。"""
        row = {"patents": self.rec(748000, 2025, self.BULLETIN, "公报原文：年末拥有有效发明专利74.8万件")}
        merge_ministry(row, {"patents": self.rec(748036, 2025, self.MINISTRY, "原文：北京 748036 件")})
        note = row["patents"]["note"]
        self.assertIn("748000", note, "公报那个数没写进注记")
        self.assertIn("北京市统计局", note, "注记里没写它出自哪一份公报")
        self.assertIn("年末拥有有效发明专利74.8万件", note)
        self.assertEqual(note.count("公报原文："), 1, "「公报原文：」只能出现一次")

    def test_a_ministry_record_is_not_treated_as_a_bulletin_one(self):
        """档案里本来就是部委的数时，不要把它当成公报的数再接一遍。

        中国民用航空局那 18 个省的档案值本来就是民航局的数，与部委记录里的
        `source` 只差一个标题——只比字符串会写出「该省自己的公报报的是民航局
        的数」这种鬼话。判的是**出处是不是部委的表**。
        """
        row = {
            "airport_passengers": self.rec(
                12436.17, 2025, "中国民用航空局《2025年全国民用运输机场吞吐量排名》"
            )
        }
        merge_ministry(
            row,
            {"airport_passengers": self.rec(12436.17, 2025, self.MINISTRY, "原文：某")},
            "民航局那一份",
        )
        self.assertNotIn("该省自己的公报报的是", row["airport_passengers"]["note"])

    def test_a_newer_bulletin_figure_is_not_replaced(self):
        """公报里那个数更新时不顶掉——它更近。"""
        row = {"patents": self.rec(748036, 2026, self.BULLETIN)}
        merge_ministry(row, {"patents": self.rec(748036, 2025, self.MINISTRY, "原文：某")})
        self.assertEqual(row["patents"]["value"], 748036)
        self.assertIn("北京市统计局", row["patents"]["source"])

    def test_a_metric_the_ministry_table_does_not_have_is_left_alone(self):
        """部委的表里没有的那一项，档案里原来的数不动。"""
        row = {"gdp": self.rec(52073.4, 2025, self.BULLETIN)}
        merge_ministry(row, {"patents": self.rec(748036, 2025, self.MINISTRY)})
        self.assertEqual(row["gdp"]["value"], 52073.4)
        self.assertEqual(row["gdp"]["source"], self.BULLETIN)

    def test_nothing_is_invented(self):
        row = {}
        merge_ministry(row, {"patents": self.rec(None, 2025, self.MINISTRY)})
        self.assertNotIn("patents", row)


class MergeBulletinsTest(unittest.TestCase):
    """从公报里读出来的数，怎么并进省档案。
    与 merge_newer 的唯一区别：**公路里程与铁路营业里程不采公报里的数**。
    这两项一律用《中国统计年鉴》的分省口径——各省公报在这两项上与年鉴不同
    （辽宁公报 6405 公里 vs 年鉴 6915 公里）。让公报的数按「新年份顶掉旧年份」
    顶上去，同一个图层里就会两种口径并存。

    所以图与省档案必须走**同一个函数**：merge_bulletins。
    """

    def rec(self, value, year):
        return {"value": value, "unit": "公里", "year": year, "source": "s", "url": "u"}

    def test_the_yearbook_metrics_are_left_alone(self):
        row = {"railway_km": self.rec(6915.0, 2024)}
        merge_bulletins(row, {"railway_km": self.rec(6405.0, 2025)})
        self.assertEqual(row["railway_km"]["value"], 6915.0)
        self.assertEqual(row["railway_km"]["year"], 2024)

    def test_road_km_is_left_alone_too(self):
        row = {"road_km": self.rec(141000.0, 2024)}
        merge_bulletins(row, {"road_km": self.rec(142000.0, 2025)})
        self.assertEqual(row["road_km"]["value"], 141000.0)

    def test_other_metrics_still_take_the_newer_year(self):
        row = {"population": self.rec(3445.96, 2024)}
        merge_bulletins(row, {"population": self.rec(3450.0, 2025)})
        self.assertEqual(row["population"]["value"], 3450.0)
        self.assertEqual(row["population"]["year"], 2025)

    def test_a_hole_in_a_yearbook_metric_is_still_a_hole(self):
        # 没有就不填：宁可空着，也不要一个口径不对的数。
        row = {}
        merge_bulletins(row, {"railway_km": self.rec(6405.0, 2025)})
        self.assertNotIn("railway_km", row)

    def test_the_constant_lives_in_one_place(self):
        # 发电量也在里面：年鉴给的是全社会发电量，各省公报报的多半是规模以
        # 上工业发电量——两把尺子不能混，公报里的数一律不采信。
        # 研发经费也在里面：年鉴表20-7 给的是**规模以上工业企业**的 R&D 经费，
        # 那一格的口径由年鉴说了算，公报里读到的数不采信。
        # 就业人员也在里面：年鉴表4-3 给的是**年末就业人员**（全部就业人员），
        # 各省公报给的多半是**城镇**就业人员——混进来就是换了一个口径。
        self.assertEqual(
            YEARBOOK_CALIBER,
            {"road_km", "railway_km", "electricity", "rnd_spend_industrial", "employed"},
        )

    def test_a_bulletin_never_overwrites_the_yearbook_electricity(self):
        row = {"electricity": self.rec(4629.49, 2024)}
        merge_bulletins(row, {"electricity": self.rec(4704.5, 2025)})
        self.assertEqual(row["electricity"]["value"], 4629.49)
        self.assertEqual(row["electricity"]["year"], 2024)


if __name__ == "__main__":
    unittest.main()

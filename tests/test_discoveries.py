"""发现模块（pipeline/build/discoveries.py）的契约。

发现模块是「让地图自己开口说话」的那部分：它从 31 个省的数字里算出四类结论
——极值、省际差距倍数、数据缺口真相、结构性反差——每条带一张卡片，点一下就
切图层、点亮涉及的省。

这里守三件事：

  * **规则本身对**（用造出来的数据测，不靠真实数据碰运气）；
  * **产物的形状对**（web/data/discoveries.json 每条发现都有该有的字段）；
  * **null 还是 null**（没拿到的指标不参与排名，「未获取」绝不变成 0）。

第三件是硬的：这个模块最爱出的错就是把没拿到的数当 0，然后算出「某省垫底」。
"""

import json
import re
import unittest

from pipeline.build.discoveries import (
    Facts,
    contrasts,
    extremes,
    gaps,
    ratio,
    truths,
)
from pipeline.core.paths import WEB_DATA

#: 四类发现，一个都不能少。
EXPECTED_KINDS = {"extreme", "gap", "truth", "contrast"}


def _prov(code, name, **metrics):
    """造一个省。metrics 的每个值是 (值, 单位, 年份)。"""
    return {
        "code": code,
        "name": name,
        "short": name,
        "metrics": {
            m: {"value": v, "unit": u, "year": y, "source": "测试", "url": "", "verified": True}
            for m, (v, u, y) in metrics.items()
        },
    }


def _many(n=25):
    """造 n 个省，各项指标按序号递增（所以 gdp 差 3.4 倍、城镇化率差 24 个点）。"""
    out = []
    for i in range(n):
        out.append(
            _prov(
                f"{i + 1:06d}",
                f"省{i + 1}",
                population=(1000 + i * 10, "万人", 2025),
                gdp=(1000 + i * 100, "亿元", 2025),
                gdp_tertiary=(500 + i * 60, "亿元", 2025),
                urbanization_rate=(30 + i, "%", 2025),
                grain_output=(100 + i, "万吨", 2025),
            )
        )
    return out


def _clear_lead(provinces, index=-1):
    """让某个省明显领先。

    造出来的省是**等差数列**——第一名与第二名只差一点点（那是「几乎并列」，
    焦点会有两个省）。要测「极值指向那个领先的省」，得先把它拉出差距。
    """
    provinces[index]["metrics"]["gdp"]["value"] *= 10
    return provinces


class RuleTest(unittest.TestCase):
    """规则本身。"""

    def test_the_extreme_is_the_largest_one(self):
        facts = Facts(_clear_lead(_many()))
        cards = extremes(facts, {})
        self.assertTrue(cards)
        gdp = next(c for c in cards if c["metric"] == "gdp")
        self.assertEqual(gdp["focus"], ["000025"])
        self.assertIn("省25", gdp["title"])
        self.assertIn("全国第一", gdp["title"])
        self.assertNotIn("几乎并列", gdp["title"])

    def test_a_near_tie_is_not_a_crown(self):
        """第一与第二差得不多时，「全国第一」那个头衔是空的。

        造出来的省是等差数列——第一名只比第二名多一点点（3400 对 3300，1.03
        倍）。**那是并列不是领先**，卡片改说「几乎并列」，并把两边的省都点亮。
        """
        facts = Facts(_many())
        card = next(c for c in extremes(facts, {}) if c["metric"] == "gdp")
        self.assertIn("几乎并列", card["title"])
        self.assertEqual(card["focus"], ["000025", "000024"])
        self.assertIn("只差 100", card["text"])
        self.assertIn("2.94%", card["text"])   # 100 / 3400

    def test_a_clear_lead_keeps_the_crown(self):
        """拉开差距时还是照旧：「全国第一：X，比第二名 Y 多……」。"""
        facts = Facts(_clear_lead(_many()))
        card = next(c for c in extremes(facts, {}) if c["metric"] == "gdp")
        self.assertIn("全国第一：省25", card["title"])
        self.assertNotIn("几乎并列", card["title"])
        self.assertIn("比第二名 省24 多", card["text"])
        self.assertEqual(card["focus"], ["000025"])

    def test_the_gap_is_the_ratio_between_the_largest_and_the_smallest(self):
        facts = Facts(_many())
        cards = gaps(facts, {})
        gdp = next(c for c in cards if c["metric"] == "gdp")
        # 最大的 3400，最小的 1000，差 3.4 倍——刚好过门槛。
        self.assertIn("3.4 倍", gdp["title"])
        self.assertEqual(len(gdp["focus"]), 2)

    def test_a_huge_ratio_says_the_minimum_is_negligible(self):
        """倍数大到某个程度，那句话其实在说「最低的几乎为零」。

        「是最低的 28896 倍」这种说法，读者第一反应是**数据出错了**（这正是
        2026-12-13 修掉的「41756 倍」那类事故留下的坏印象）。可它是真的——
        差这么远，是因为最低的那个几乎可以忽略。标题改说这件事，占比摆出来。
        """
        provinces = _many()
        # 最低的不到最高的 1%（3400 / 5 = 680 倍）
        provinces[0]["metrics"]["gdp"]["value"] = 5
        facts = Facts(provinces)
        card = next(c for c in gaps(facts, {}) if c["metric"] == "gdp")
        self.assertIn("最低的不到最高的 1%", card["title"])
        self.assertIn("几乎可以忽略", card["text"])
        self.assertIn("0.147%", card["text"])   # 5 / 3400 = 0.147%
        # 倍数仍然写着——它是真的，只是不再当标题
        self.assertIn("680.0 倍", card["text"])

    def test_a_normal_gap_keeps_the_ratio_in_the_title(self):
        """倍数不算巨大时保持原样：「3.4 倍」那种差距是能读懂的。"""
        facts = Facts(_many())
        card = next(c for c in gaps(facts, {}) if c["metric"] == "gdp")
        self.assertIn("3.4 倍", card["title"])
        self.assertNotIn("几乎可以忽略", card["text"])

    def test_a_small_gap_is_not_reported(self):
        """差 1.02 倍不叫差距，不该占一条卡片。"""
        provinces = _many()
        for i, p in enumerate(provinces):
            p["metrics"]["gdp"] = {
                "value": 1000 + i, "unit": "亿元", "year": 2025, "source": "", "url": "", "verified": True
            }
        facts = Facts(provinces)
        self.assertFalse([c for c in gaps(facts, {}) if c["metric"] == "gdp"])

    def test_a_metric_with_too_few_provinces_is_not_ranked(self):
        """只有 3 个省有数字时，「全国第一」多半只是「谁被统计到了」。"""
        provinces = _many()
        for p in provinces[3:]:
            p["metrics"].pop("gdp", None)
        facts = Facts(provinces)
        self.assertFalse([c for c in extremes(facts, {}) if c["metric"] == "gdp"])

    def test_a_missing_metric_is_never_counted_as_zero(self):
        """这是最要紧的一条：没拿到的数不能当 0 参与排名。

        如果把 null 当 0，那么「没拿到 gdp 的省」会变成「gdp 垫底的省」，
        极值与差距卡片就会指向一个根本没报数的地方。
        """
        provinces = _many()
        for p in provinces[22:]:
            p["metrics"].pop("gdp", None)
        # 剩下的第一名（省22）要与第二名拉开差距——否则那是「几乎并列」，
        # 焦点会有两个省（这条测试要的是「只指向有数的那个省」）。
        _clear_lead(provinces, index=21)
        facts = Facts(provinces)
        cards = extremes(facts, {})
        gdp = next(c for c in cards if c["metric"] == "gdp")
        self.assertEqual(gdp["focus"], ["000022"])
        self.assertEqual(gdp["cover"], 22)  # 25 个省里 3 个没报数
        # 差距卡的下限是「有数字的省里最低的那个」，不是没报数的省。
        gap = next(c for c in gaps(facts, {}) if c["metric"] == "gdp")
        self.assertEqual(gap["focus"], ["000022", "000001"])
        for missing in ("000023", "000024", "000025"):
            self.assertNotIn(missing, gdp["focus"])
            self.assertNotIn(missing, gap["focus"])

    def test_the_gap_card_names_both_ends(self):
        facts = Facts(_many())
        gdp = next(c for c in gaps(facts, {}) if c["metric"] == "gdp")
        self.assertEqual(len(gdp["focus"]), 2)
        self.assertEqual(len(gdp["focus_names"]), 2)
        self.assertNotEqual(gdp["focus"][0], gdp["focus"][1])

    def test_the_truth_card_says_a_value_is_missing_not_zero(self):
        provinces = _many()
        for p in provinces[8:]:
            p["metrics"].pop("grain_output", None)
        facts = Facts(provinces)
        cards = truths(facts, {})
        card = next(c for c in cards if c["id"] == "truth:cover:grain_output")
        self.assertIn("未获取", card["text"])
        self.assertIn("不是 0", card["text"])
        self.assertEqual(card["cover"], 8)
        # 点亮的是「有数字」的那些省——地图上能看出这个指标到哪儿才有。
        self.assertEqual(len(card["focus"]), 8)

    def test_a_metric_missing_in_only_one_or_two_provinces_is_not_a_story(self):
        """「30/31 个省有数字」是四舍五入，不是缺口。"""
        provinces = _many()
        for p in provinces[-2:]:
            p["metrics"].pop("grain_output", None)
        facts = Facts(provinces)
        cards = truths(facts, {})
        self.assertFalse([c for c in cards if c["id"] == "truth:cover:grain_output"])

    def test_the_year_card_only_appears_when_a_couple_of_provinces_lag(self):
        """「26 个省停在 2024 年」逐个指标说一遍就是噪声。"""
        provinces = _many()
        for p in provinces[5:]:
            p["metrics"]["gdp"] = dict(p["metrics"]["gdp"], year=2024)
        facts = Facts(provinces)
        cards = truths(facts, {})
        self.assertFalse([c for c in cards if c["id"] == "truth:year:gdp"])
        # 但全局那一张要说清楚这张表混着年份。
        self.assertTrue([c for c in cards if c["id"] == "truth:year:all"])

    def test_the_year_card_appears_when_only_a_couple_lag(self):
        provinces = _many()
        for p in provinces[:2]:
            p["metrics"]["gdp"] = dict(p["metrics"]["gdp"], year=2024)
        facts = Facts(provinces)
        cards = truths(facts, {})
        card = next(c for c in cards if c["id"] == "truth:year:gdp")
        self.assertEqual(len(card["focus"]), 2)

    def test_the_structural_contrast_names_the_two_ends(self):
        facts = Facts(_many())
        cards = contrasts(facts, {})
        card = next(c for c in cards if c["id"] == "contrast:structure")
        self.assertEqual(len(card["focus"]), 2)
        self.assertIn("全国", card["text"])

    def test_the_national_figure_is_the_published_one(self):
        """「全国」那个数取国家统计局公报的全国数，不是 31 个省相加。

        31 个省相加是**省级平均**（本轮 57.6%），全国核算的 57.7%——差的那
        0.14 个百分点是超核算校正。卡片说「全国」，就该是全国那个数。
        """
        card = next(c for c in contrasts(Facts(_many()), {}) if c["id"] == "contrast:structure")
        self.assertIn("国家统计局公报的全国数", card["text"])
        self.assertIn("31 个省相加", card["text"])
        # 「全国」那一格的值就是国家统计局公报那两个数相除
        nat = json.loads((WEB_DATA / "nation.json").read_text(encoding="utf-8"))["nation"]
        want = nat["gdp_by_industry"]["gdp_tertiary"] / nat["gdp"] * 100
        stat = next(s for s in card["stats"] if s["label"] == "全国")
        self.assertAlmostEqual(float(stat["value"]), want, places=1)

    def test_two_numbers_from_different_years_are_not_paired(self):
        """拿 2024 年的第三产业配 2025 年的 GDP，那个占比是假的——不配。"""
        provinces = _many()
        provinces[0]["metrics"]["gdp_tertiary"]["year"] = 2024
        card = next(c for c in contrasts(Facts(provinces), {}) if c["id"] == "contrast:structure")
        self.assertEqual(card["cover"], 24, "那个跨年的省不该被配成一对")
        self.assertEqual(card["year"], 2025)

    def test_the_contrast_cards_say_the_year_and_the_caliber(self):
        """三张卡片都要说得出：哪一年、这个数是谁的、几个省有。"""
        cards = contrasts(Facts(_many()), {})
        for c in cards:
            self.assertEqual(c.get("year"), 2025, f"{c['id']} 没写年份")
        urban = next(c for c in cards if c["id"] == "contrast:urban")
        self.assertIn("个百分点", urban["text"])
        self.assertNotIn("个百分。", urban["text"])   # 「个百分」是漏了字的
        self.assertIn("常住人口城镇化率", urban["text"])
        rank = next(c for c in cards if c["id"] == "contrast:rank")
        self.assertIn("2025 年的", rank["text"])

    def test_the_rank_card_title_says_what_it_measures(self):
        """标题要说清这张卡片量的是什么。

        原来写的是「经济大省不等于人口大省」——但举的例子是北京（第 12）与广西
        （第 19），**都不算通常说的「经济大省」**：标题与内容对不上。别的两张
        对比卡片都是「某件事：省A与省B」，这张也照那个格式。
        """
        provinces = _many()
        provinces[0]["metrics"]["gdp"] = {
            "value": 99999, "unit": "亿元", "year": 2025, "source": "", "url": "", "verified": True
        }
        provinces[0]["metrics"]["population"] = {
            "value": 1, "unit": "万人", "year": 2025, "source": "", "url": "", "verified": True
        }
        card = next(c for c in contrasts(Facts(provinces), {}) if c["id"] == "contrast:rank")
        self.assertIn("GDP", card["title"])
        self.assertIn("人口", card["title"])
        self.assertIn("名次", card["title"])
        self.assertNotIn("大省", card["title"])
        # 标题里点出两端那两省
        for name in card["focus_names"]:
            self.assertIn(name, card["title"])

    def test_the_rank_card_title_does_not_claim_the_two_biggest_gaps(self):
        """标题不能说「差得最远」。

        这张卡片挑的是**名次差的两端**：北京 +14 位（GDP 名次远在人口前面）、
        广西 −8 位（人口名次远在 GDP 前面）。**同一个方向上的第二名上海
        （+13 位）根本没进这张卡片**——所以标题若写「差得最远」，读者会以为
        举的是差距最大的两个省，而事实不是。
        """
        provinces = _many()
        for i, p in enumerate(provinces):
            p["metrics"]["gdp"]["value"] = 100000 - i * 1000
            p["metrics"]["population"]["value"] = 1000 + (24 - i) * 10
        card = next(c for c in contrasts(Facts(provinces), {}) if c["id"] == "contrast:rank")
        self.assertNotIn("差得最远", card["title"])
        self.assertNotIn("最悬殊", card["title"])
        # 正文说清这两省是「两个方向上最极端的两个」
        self.assertIn("两个方向", card["text"])

    def test_the_rank_contrast_finds_the_outlier(self):
        """GDP 排第 1 但人口排最后的那个省——两个名次对不上。"""
        provinces = _many()
        # 让 1 号省的 GDP 最高但人口最低。
        provinces[0]["metrics"]["gdp"] = {
            "value": 99999, "unit": "亿元", "year": 2025, "source": "", "url": "", "verified": True
        }
        provinces[0]["metrics"]["population"] = {
            "value": 1, "unit": "万人", "year": 2025, "source": "", "url": "", "verified": True
        }
        facts = Facts(provinces)
        cards = contrasts(facts, {})
        card = next(c for c in cards if c["id"] == "contrast:rank")
        self.assertIn("省1", card["text"])

    def test_the_cards_only_compare_provinces_of_the_same_year(self):
        """一张卡片里的省必须同一年。

        2024 年的数与 2025 年的数排在一起，比的不是一回事。这一层原先直接按
        值排，只因唯一停在 2024 年的那个省恰好排在中游才没出事——**那是运气，
        不是机制**。

        造出来的数据：20 个省是 2025 年的（值 100..119），5 个省是 2024 年的
        （值大得多，500..504）。那 5 个省自己成一组，人数不够 20，**不出卡**；
        若不分组，第一名会是 2024 年的那个省。
        """
        rows = []
        for i in range(20):
            rows.append(
                _prov(f"{i + 1:06d}", f"省{i + 1}", gdp=(100 + i, "亿元", 2025))
            )
        for i in range(5):
            rows.append(
                _prov(f"9{i + 1:05d}", f"旧{i + 1}", gdp=(500 + i, "亿元", 2024))
            )
        facts = Facts(rows)
        cards = extremes(facts, {})
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["year"], 2025)
        self.assertEqual(cards[0]["cover"], 20)
        self.assertNotIn("旧", cards[0]["title"])

    def test_the_gap_card_also_stays_inside_one_year(self):
        """省际差距那张卡同样只在同一年里比。"""
        rows = []
        for i in range(20):
            # 值差得开一点：省际差距那张卡要求最高与最低差 3 倍以上。
            rows.append(
                _prov(f"{i + 1:06d}", f"省{i + 1}", gdp=(100 + i * 15, "亿元", 2025))
            )
        for i in range(5):
            rows.append(
                _prov(f"9{i + 1:05d}", f"旧{i + 1}", gdp=(500 + i, "亿元", 2024))
            )
        facts = Facts(rows)
        cards = gaps(facts, {})
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["year"], 2025)
        self.assertEqual(cards[0]["cover"], 20)

    def test_ratio_of_zero_has_no_meaning(self):
        self.assertIsNone(ratio(10, 0))
        self.assertAlmostEqual(ratio(10, 4), 2.5)


class BuiltArtifactTest(unittest.TestCase):
    """构建产物 web/data/discoveries.json 的形状。"""

    @classmethod
    def setUpClass(cls):
        path = WEB_DATA / "discoveries.json"
        if not path.exists():
            raise unittest.SkipTest("还没构建 discoveries.json")
        cls.data = json.loads(path.read_text(encoding="utf-8"))

    def test_the_four_kinds_are_there(self):
        ids = {k["id"] for k in self.data["kinds"]}
        self.assertEqual(ids, EXPECTED_KINDS)

    def test_every_discovery_belongs_to_a_declared_kind(self):
        ids = {k["id"] for k in self.data["kinds"]}
        for d in self.data["discoveries"]:
            self.assertIn(d["kind"], ids)

    def test_every_discovery_has_a_title_and_a_body(self):
        for d in self.data["discoveries"]:
            self.assertTrue(d["title"], f"{d['id']} 没有标题")
            self.assertTrue(d["text"], f"{d['id']} 没有正文")
            self.assertTrue(d["id"])

    def test_metrics_that_cannot_be_compared_are_not_ranked(self):
        """各省各报各的指标，不排先后。

        「医疗床位数（公报口径）」各省口径不同（新疆报的是「医院、卫生院实有
        床位」，窄一层），拿它算「省际差距几倍」是假的——所以那一类指标不出
        「全国第一」与「省际差距」卡片。但它们的「覆盖了多少省」那两张实话
        卡片照旧。
        """
        from pipeline.core.stats import NOT_COMPARABLE

        for d in self.data["discoveries"]:
            if d.get("metric") in NOT_COMPARABLE and d.get("kind") in ("extreme", "gap"):
                self.fail(
                    f"{d['id']} 拿一个各省各报各的指标排了先后：{d.get('title', '')}"
                )
        # 它们的实话卡片还在：读者仍然要知道「只有多少个省有」「停在哪一年」。
        for metric in NOT_COMPARABLE:
            kinds = {
                d["kind"]
                for d in self.data["discoveries"]
                if d.get("metric") == metric
            }
            self.assertTrue(
                kinds & {"truth"},
                f"{metric} 的实话卡片没了——「只有多少个省有」是实话，要留着",
            )

    def test_the_ids_are_unique(self):
        ids = [d["id"] for d in self.data["discoveries"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_a_card_never_compares_across_years(self):
        """一张卡片里的省必须同一年。

        2024 年的数与 2025 年的数排在一起，比的不是一回事。这一层原先直接按
        值排——只因唯一停在 2024 年的那个省恰好排在中游才没出事，那是运气。
        """
        provinces = {
            p["code"]: p
            for p in json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))
        }
        for d in self.data["discoveries"]:
            if d.get("kind") not in ("extreme", "gap"):
                continue
            metric, year = d.get("metric"), d.get("year")
            for code in d.get("focus") or []:
                rec = (provinces.get(code, {}).get("metrics") or {}).get(metric)
                if not isinstance(rec, dict) or rec.get("value") is None:
                    continue
                self.assertEqual(
                    rec.get("year"),
                    year,
                    f"{d['id']} 把 {code}（{rec.get('year')} 年的数）与 {year} 年的数排在一起比",
                )

    def test_the_focus_provinces_are_real_provinces(self):
        codes = {p["code"] for p in json.loads((WEB_DATA / "provinces.json").read_text(encoding="utf-8"))}
        for d in self.data["discoveries"]:
            for c in d["focus"]:
                self.assertIn(c, codes, f"{d['id']} 指向了不存在的省 {c}")

    def test_every_focus_province_has_a_name(self):
        for d in self.data["discoveries"]:
            self.assertEqual(len(d["focus_names"]), len(d["focus"]), f"{d['id']} 的省名对不上")

    def test_a_borrowed_layer_is_flagged(self):
        """图层画的不是这个指标时必须标出来——不然读者会把颜色当成这个数。"""
        lenses = {
            l["id"]: l
            for l in json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        }
        for d in self.data["discoveries"]:
            if not d["lens"]:
                self.assertFalse(d["borrowed"])
                continue
            lens = lenses.get(d["lens"])
            self.assertIsNotNone(lens, f"{d['id']} 指向了不存在的图层 {d['lens']}")
            self.assertEqual(d["borrowed"], lens.get("metric") != d["metric"], f"{d['id']} 的借用标记不对")

    def test_the_lens_of_a_discovery_really_draws_that_metric(self):
        """不为 null 的 lens 必须真的以该指标为指标——不能借。"""
        lenses = {
            l["id"]: l
            for l in json.loads((WEB_DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        }
        for d in self.data["discoveries"]:
            if not d["lens"] or d["borrowed"]:
                continue
            self.assertEqual(lenses[d["lens"]].get("metric"), d["metric"], f"{d['id']} 借了别人的图层")

    def test_no_gap_card_leads_with_an_absurd_ratio(self):
        """标题里不再出现三位数以上的倍数。

        倍数仍然写在正文里（它是真的），但标题给的是故事——「最低的几乎可以
        忽略」比「28895.9 倍」像人话，也不让人以为数据出错了。
        """
        for d in self.data["discoveries"]:
            if d["kind"] != "gap":
                continue
            m = re.search(r"([0-9.]+) 倍", d["title"])
            if m:
                self.assertLess(
                    float(m.group(1)), 100,
                    f"{d['title']} —— 倍数大得读起来像数据错了",
                )

    def test_a_near_tie_card_lights_up_both_provinces(self):
        """说「几乎并列」就两个省都点亮——卡片讲的是这两个省的事。"""
        for d in self.data["discoveries"]:
            if d["kind"] != "extreme":
                continue
            if "几乎并列" in (d["title"] or ""):
                self.assertEqual(len(d["focus"]), 2, f"{d['id']} 说是并列，却只点亮一个省")
            else:
                self.assertEqual(len(d["focus"]), 1, f"{d['id']} 说是第一，却点亮了几个省")

    def test_the_contrast_cards_carry_a_year(self):
        """反差卡片也要有年份——界面上会写「2025 年」。"""
        for d in self.data["discoveries"]:
            if d["kind"] == "contrast":
                self.assertTrue(d.get("year"), f"{d['id']} 没有年份")

    def test_the_counts_match_the_list(self):
        counts = {}
        for d in self.data["discoveries"]:
            counts[d["kind"]] = counts.get(d["kind"], 0) + 1
        self.assertEqual(self.data["counts"], counts)

    def test_all_four_kinds_have_at_least_one_discovery(self):
        for k in EXPECTED_KINDS:
            self.assertGreaterEqual(self.data["counts"].get(k, 0), 1, f"{k} 一条都没有")

    def test_no_discovery_claims_a_missing_value_is_zero(self):
        """卡片得说清那是哪一种空：没拿到（未获取）还是本来就没有（不适用）。

        两种空格是两回事——表9-19 里不产天然气的那几个省是**不适用**，写成
        「未获取」是另一件事（那一格真的存在、我们没拿到）。
        """
        for d in self.data["discoveries"]:
            if d["kind"] == "truth" and "cover:" in d["id"]:
                self.assertIn("不是 0", d["text"])
                self.assertTrue(
                    "未获取" in d["text"] or "不适用" in d["text"],
                    f"{d['id']} 没说是哪一种空：{d['text']}",
                )


class BuilderOrderTest(unittest.TestCase):
    """构建顺序：发现模块得排在 provinces 与 lenses 后面。"""

    def test_it_runs_after_its_inputs(self):
        from pipeline.build import BUILDERS

        order = list(BUILDERS)
        self.assertLess(order.index("provinces"), order.index("discoveries"))
        self.assertLess(order.index("lenses"), order.index("discoveries"))

    def test_it_declares_what_it_needs(self):
        from pipeline.build import discoveries

        # nation.json：那张「结构性反差」卡片要**国家统计局公报的全国数**
        # （第三产业占比那张卡片里的「全国」）。
        self.assertEqual(
            set(discoveries.REQUIRES),
            {"provinces.json", "lenses.json", "nation.json"},
        )
        self.assertEqual(discoveries.PRODUCES, ["discoveries.json"])


if __name__ == "__main__":
    unittest.main()

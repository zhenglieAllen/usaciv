"""城市这一层的新数据：分市年鉴的两把尺子。

**甲**《中国统计年鉴2026》表25-2「省会城市和计划单列市主要指标（2025年）」——
**36 城**（31 个省会 ＋ 5 个计划单列市；**苏州不在表内**），11 个数据列。本项目
从它取了「普通、职业本专科在校学生数」一列，填进城市档案里**本来就有的那个
空键** `university_students_yearbook`——**与省那一层是同一把尺**（表21-14 的
市级切片：普通本科＋职业本科＋专科，研究生不计入）。同一张表的「地区生产总值」
与三次产业**与本市公报分毫不差**（36 城全部 ≤0.02%）⇒ 那是**互证**，
**不另起一格**。

**乙**《中国城市建设统计年鉴2025》表1-1-1「2025年全国城市市政公用设施水平
（按城市分列）」——**37 城全在**（含苏州），住建部 .xls 直链免登录、xlrd 直读、
文字层完整。本项目从它取了三个**全新的城市层指标**（省层没有「建成区」这个
概念，故**不设**）：建成区绿化覆盖率、建成区绿地率、人均公园绿地面积。

⭐ **口径不是标签，是定义**——三列的定义是用年鉴**自己同年另两张表**逐城复算
出来的（33 城三项差 0.000%）：覆盖率＝建成区绿化覆盖面积÷**建成区面积**；
绿地率＝建成区绿地面积÷**建成区面积**；人均公园绿地面积＝公园绿地面积÷
（**城区人口＋城区暂住人口**）——**分母是城区人口，不是全市常住人口**
（37 个市逐个反推：隐含人口只有公报常住人口的 0.4～0.9 倍，上海分毫不差）。

这一族的几道闸门在这里。**闸门对着本轮自己的失败模式配**：读错 ⇒ 值写死；
口径错 ⇒ 口径写进注记；抄错年鉴版本 ⇒ 表号钉死；界面漏 ⇒ 槽位闸门；界面陈数
⇒ 陈数闸门；旧理由回来 ⇒ 防回退闸门。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipeline.core.panel import rendered_metrics
from pipeline.core.stats import NOT_SUMMABLE
from pipeline.promote import PROVINCE_METRICS

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "data"
CONFIG = ROOT / "pipeline" / "config"

#: 《中国统计年鉴2026》表25-2「普通、职业本专科在校学生数」（人），逐行抄自那张图。
#: 人工读图与 macOS Vision OCR 两路读法逐格相同（上海一格两路不一致，放大图复核
#: 后取 606077 人）。
STU = {
    "110000": 606150,
    "120000": 608251,
    "130100": 719854,
    "140100": 507490,
    "150100": 251598,
    "210100": 464856,
    "210200": 340015,
    "220100": 544969,
    "230100": 710560,
    "310000": 606077,
    "320100": 868722,
    "330100": 530604,
    "330200": 200015,
    "340100": 835753,
    "350100": 460542,
    "350200": 204379,
    "360100": 829004,
    "370100": 687581,
    "370200": 449215,
    "410100": 1448942,
    "420100": 1218679,
    "430100": 748646,
    "440100": 1586717,
    "440300": 190789,
    "450100": 718655,
    "460100": 189948,
    "500000": 1137289,
    "510100": 1159507,
    "520100": 489022,
    "530100": 733707,
    "540100": 29719,
    "610100": 701773,
    "620100": 454660,
    "630100": 81607,
    "640100": 146161,
    "650100": 295471,
}

#: 《中国城市建设统计年鉴2025》表1-1-1 的三列（**原始精度**，未舍入）与表11-1-1
#: 的面积量（公顷）：绿化覆盖面积（建成区）、绿地面积（建成区）、公园绿地面积。
GREEN = {
    "110000": {'绿化覆盖面积_建成区': 104888.99, '绿地面积_建成区': 99409.15, '公园绿地面积': 37876.74, '建成区绿化覆盖率': 49.97, '建成区绿地率': 47.36, '人均公园绿地面积': 17.35},
    "120000": {'绿化覆盖面积_建成区': 50948.08, '绿地面积_建成区': 47302.21, '公园绿地面积': 11857.52, '建成区绿化覆盖率': 36.9834856524801, '建成区绿地率': 34.3369289846761, '人均公园绿地面积': 10.0914204985489},
    "130100": {'绿化覆盖面积_建成区': 20944.84, '绿地面积_建成区': 19536.58, '公园绿地面积': 6959.86, '建成区绿化覆盖率': 44.798921994310525, '建成区绿地率': 41.78679443030394, '人均公园绿地面积': 12.872181841720762},
    "140100": {'绿化覆盖面积_建成区': 15312.91, '绿地面积_建成区': 14894.16, '公园绿地面积': 6276.34, '建成区绿化覆盖率': 42.41803324099723, '建成区绿地率': 41.258060941828255, '人均公园绿地面积': 15.4209828009828},
    "150100": {'绿化覆盖面积_建成区': 12635.31, '绿地面积_建成区': 11814.92, '公园绿地面积': 4429.15, '建成区绿化覆盖率': 44.089992323260525, '建成区绿地率': 41.227301277130294, '人均公园绿地面积': 15.703421379188086},
    "210100": {'绿化覆盖面积_建成区': 24655.02, '绿地面积_建成区': 23561.17, '公园绿地面积': 8730.18, '建成区绿化覆盖率': 42.87829565217391, '建成区绿地率': 40.97594782608695, '人均公园绿地面积': 14.68021994652676},
    "210200": {'绿化覆盖面积_建成区': 21446.7, '绿地面积_建成区': 20830.61, '公园绿地面积': 5619.22, '建成区绿化覆盖率': 45.949993572438615, '建成区绿地率': 44.630008141577754, '人均公园绿地面积': 13.849995070491964},
    "220100": {'绿化覆盖面积_建成区': 26451.47, '绿地面积_建成区': 24636.41, '公园绿地面积': 7480.59, '建成区绿化覆盖率': 43.719992727513144, '建成区绿地率': 40.719992727513144, '人均公园绿地面积': 14.36999827112588},
    "230100": {'绿化覆盖面积_建成区': 21751.0, '绿地面积_建成区': 20118.0, '公园绿地面积': 6279.0, '建成区绿化覆盖率': 43.46288340493556, '建成区绿地率': 40.19982016185433, '人均公园绿地面积': 12.423331090973843},
    "310000": {'绿化覆盖面积_建成区': 47227.22, '绿地面积_建成区': 45495.87, '公园绿地面积': 24253.45, '建成区绿化覆盖率': 38.0251368760064, '建成区绿地率': 36.6311352657005, '人均公园绿地面积': 9.75832961161338},
    "320100": {'绿化覆盖面积_建成区': 41458.58, '绿地面积_建成区': 37583.87, '公园绿地面积': 11459.36, '建成区绿化覆盖率': 45.20124291321413, '建成区绿地率': 40.97674443959878, '人均公园绿地面积': 16.20842998585573},
    "320500": {'绿化覆盖面积_建成区': 21540.71, '绿地面积_建成区': 19393.83, '公园绿地面积': 7910.93, '建成区绿化覆盖率': 44.75247751023206, '建成区绿地率': 40.29216961336298, '人均公园绿地面积': 15.214497269020693},
    "330100": {'绿化覆盖面积_建成区': 43049.69, '绿地面积_建成区': 38195.71, '公园绿地面积': 15812.16, '建成区绿化覆盖率': 45.295914394840125, '建成区绿地率': 40.18866594417146, '人均公园绿地面积': 15.408758697304565},
    "330200": {'绿化覆盖面积_建成区': 22940.36, '绿地面积_建成区': 20873.29, '公园绿地面积': 5965.1, '建成区绿化覆盖率': 41.911683566273865, '建成区绿地率': 38.13517858774093, '人均公园绿地面积': 15.008806360708535},
    "340100": {'绿化覆盖面积_建成区': 24706.9, '绿地面积_建成区': 21668.74, '公园绿地面积': 8354.43, '建成区绿化覆盖率': 46.04170548991838, '建成区绿地率': 40.38004546979241, '人均公园绿地面积': 14.899999999999999},
    "350100": {'绿化覆盖面积_建成区': 18746.89, '绿地面积_建成区': 17251.75, '公园绿地面积': 5656.66, '建成区绿化覆盖率': 44.1186340958298, '建成区绿地率': 40.599995293231665, '人均公园绿地面积': 16.019994335882185},
    "350200": {'绿化覆盖面积_建成区': 21936.02, '绿地面积_建成区': 19941.84, '公园绿地面积': 6937.3, '建成区绿化覆盖率': 44.38333603107802, '建成区绿地率': 40.34849465846552, '人均公园绿地面积': 14.817275037911958},
    "360100": {'绿化覆盖面积_建成区': 18137.39, '绿地面积_建成区': 16799.0, '公园绿地面积': 5514.52, '建成区绿化覆盖率': 44.95907490952357, '建成区绿地率': 41.641465470229534, '人均公园绿地面积': 16.222993645563662},
    "370100": {'绿化覆盖面积_建成区': 36721.3, '绿地面积_建成区': 33131.29, '公园绿地面积': 10419.74, '建成区绿化覆盖率': 44.75096579207137, '建成区绿地率': 40.37594598876391, '人均公园绿地面积': 14.8161303624497},
    "370200": {'绿化覆盖面积_建成区': 35382.97, '绿地面积_建成区': 31849.35, '公园绿地面积': 10819.35, '建成区绿化覆盖率': 44.81523184679493, '建成区绿地率': 40.339632439552645, '人均公园绿地面积': 17.6934209880783},
    "410100": {'绿化覆盖面积_建成区': 30135.53, '绿地面积_建成区': 26658.65, '公园绿地面积': 11919.9, '建成区绿化覆盖率': 42.04879444103366, '建成区绿地率': 37.197424233967745, '人均公园绿地面积': 14.408195334219752},
    "420100": {'绿化覆盖面积_建成区': 44011.06, '绿地面积_建成区': 40886.01, '公园绿地面积': 17992.44, '建成区绿化覆盖率': 43.187898651698625, '建成区绿地率': 40.12129805899555, '人均公园绿地面积': 15.05819928694575},
    "430100": {'绿化覆盖面积_建成区': 23196.0, '绿地面积_建成区': 21017.37, '公园绿地面积': 7430.27, '建成区绿化覆盖率': 47.92066935233964, '建成区绿地率': 43.41983266191509, '人均公园绿地面积': 13.691807326601314},
    "440100": {'绿化覆盖面积_建成区': 62456.42, '绿地面积_建成区': 57344.79, '公园绿地面积': 31883.48, '建成区绿化覆盖率': 44.28277084515031, '建成区绿地率': 40.65852949517867, '人均公园绿地面积': 18.928237277670917},
    "440300": {'绿化覆盖面积_建成区': 44883.0, '绿地面积_建成区': 41137.41, '公园绿地面积': 26625.16, '建成区绿化覆盖率': 45.45988595274028, '建成区绿地率': 41.66615348775968, '人均公园绿地面积': 14.800389115873148},
    "450100": {'绿化覆盖面积_建成区': 20482.34, '绿地面积_建成区': 18220.37, '公园绿地面积': 3500.63, '建成区绿化覆盖率': 43.02108800672128, '建成区绿地率': 38.27004830917874, '人均公园绿地面积': 7.448941376742207},
    "460100": {'绿化覆盖面积_建成区': 9839.15, '绿地面积_建成区': 9133.05, '公园绿地面积': 2697.49, '建成区绿化覆盖率': 43.372933656601276, '建成区绿地率': 40.26030416574829, '人均公园绿地面积': 11.24235225473035},
    "500000": {'绿化覆盖面积_建成区': 78138.07, '绿地面积_建成区': 71695.28, '公园绿地面积': 29724.95, '建成区绿化覆盖率': 44.06861993119396, '建成区绿地率': 40.434989566296316, '人均公园绿地面积': 21.425858116972048},
    "510100": {'绿化覆盖面积_建成区': 48679.55, '绿地面积_建成区': 41833.43, '公园绿地面积': 14920.69, '建成区绿化覆盖率': 44.333129940621475, '建成区绿地率': 38.09827510837492, '人均公园绿地面积': 11.08076254697224},
    "520100": {'绿化覆盖面积_建成区': 16371.5, '绿地面积_建成区': 15624.98, '公园绿地面积': 4634.5, '建成区绿化覆盖率': 42.07638335603588, '建成区绿地率': 40.15775270502969, '人均公园绿地面积': 15.418011244552382},
    "530100": {'绿化覆盖面积_建成区': 21359.14, '绿地面积_建成区': 19859.3, '公园绿地面积': 7588.31, '建成区绿化覆盖率': 44.190714610832956, '建成区绿地率': 41.087640170480405, '人均公园绿地面积': 13.366525162494936},
    "540100": {'绿化覆盖面积_建成区': 4346.45, '绿地面积_建成区': 4210.66, '公园绿地面积': 957.32, '建成区绿化覆盖率': 49.20695120570588, '建成区绿地率': 47.66964791124193, '人均公园绿地面积': 15.987307949231797},
    "610100": {'绿化覆盖面积_建成区': 36697.72, '绿地面积_建成区': 33054.02, '公园绿地面积': 9781.08, '建成区绿化覆盖率': 43.79202863961814, '建成区绿地率': 39.44393794749403, '人均公园绿地面积': 12.055315215381771},
    "620100": {'绿化覆盖面积_建成区': 15102.24, '绿地面积_建成区': 14179.67, '公园绿地面积': 4388.62, '建成区绿化覆盖率': 38.52612244897959, '建成区绿地率': 36.17262755102041, '人均公园绿地面积': 12.292364573413254},
    "630100": {'绿化覆盖面积_建成区': 4535.59, '绿地面积_建成区': 4378.67, '公园绿地面积': 1927.56, '建成区绿化覆盖率': 41.8489573722089, '建成区绿地率': 40.401088761764164, '人均公园绿地面积': 11.864097987320736},
    "640100": {'绿化覆盖面积_建成区': 8504.11, '绿地面积_建成区': 8426.27, '公园绿地面积': 2986.67, '建成区绿化覆盖率': 42.63780396089246, '建成区绿地率': 42.24753070945099, '人均公园绿地面积': 16.971644505057395},
    "650100": {'绿化覆盖面积_建成区': 22622.87, '绿地面积_建成区': 20841.16, '公园绿地面积': 5253.11, '建成区绿化覆盖率': 41.5022381214456, '建成区绿地率': 38.233645202715095, '人均公园绿地面积': 13.095779423129658},
}

STU_SRC = "国家统计局《中国统计年鉴2026》表25-2「省会城市和计划单列市主要指标（2025年）」"
STU_URL = "https://www.stats.gov.cn/sj/ndsj/2026/html/C25-02.jpg"
GREEN_SRC = "住房和城乡建设部《中国城市建设统计年鉴2025》表1-1-1「2025年全国城市市政公用设施水平（按城市分列）」"
GREEN_URL = "https://www.mohurd.gov.cn/cms_files/filemanager/1150240553/attach/202610/c8f8b7790dff4fd7979eec33b11ba886.xls"

#: 全国那一行（《中国统计年鉴2026》表21-14）＝ 39539607 人。
NATIONAL_STU = 39539607

def _rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc if isinstance(doc, list) else list(doc.values())


def _city_rows() -> dict:
    out = {}
    for row in _rows(WEB_DATA / "cities.json"):
        code = str(row.get("fips") or row.get("id") or row.get("code") or "")
        out[code] = row
    return out


class CityYearbookTest(unittest.TestCase):
    """这一族是本轮新填的数，所以守得紧一点。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cities = _city_rows()
        cls.provinces = {
            str(p.get("fips") or p.get("code")): p for p in _rows(WEB_DATA / "provinces.json")
        }

    # --- 甲：本专科在校生（年鉴表25-2）------------------------------------------------

    def test_the_students_are_the_published_ones(self):
        """抄的值就是发表的值：36 个数逐个写死，抄错一位就露出来。"""
        for code, ren in STU.items():
            rec = (self.cities[code].get("metrics") or {}).get("university_students_yearbook") or {}
            self.assertIsNotNone(rec.get("value"), f"{code} 的这一格是空的")
            self.assertEqual(rec["value"], round(ren / 1e4, 4), f"{code} 的数与表里对不上")

    def test_the_students_come_from_one_table(self):
        for code in STU:
            rec = (self.cities[code].get("metrics") or {})["university_students_yearbook"]
            self.assertEqual(rec.get("year"), 2025, f"{code} 的年份不是 2025 年")
            self.assertEqual(rec.get("unit"), "万人", f"{code} 的单位不是万人")
            self.assertEqual(rec.get("source"), STU_SRC, f"{code} 的来源不是表25-2")
            self.assertEqual(rec.get("url"), STU_URL, f"{code} 的链接不是表25-2 那张图")

    def test_the_36_cities_are_a_share_of_the_national_row(self):
        """36 城相加 ＝ 全国那一行的一半多——这一族没有被抄串的余地。"""
        total = sum(STU.values())
        self.assertEqual(total, 21756927)
        self.assertAlmostEqual(total / NATIONAL_STU, 0.55, places=2)

    def test_no_city_exceeds_its_own_province(self):
        """市那一格是省那一格的切片：市 ≤ 省；三个直辖市分毫不差。"""
        same = []
        for code, ren in STU.items():
            row = self.cities[code]
            pcode = str(row.get("province") or row.get("prov") or "")
            prec = (self.provinces.get(pcode, {}).get("metrics") or {}).get("university_students_yearbook") or {}
            pval = prec.get("value")
            if pval is None:
                continue
            self.assertLessEqual(ren, pval * 1e4 + 1, f"{code} 的市那一格比省那一格还大")
            if abs(ren - pval * 1e4) <= 1:
                same.append(code)
        self.assertEqual(sorted(same), ["120000", "310000", "500000"], "市＝省的那三座不是天津、上海、重庆")

    def test_suzhou_says_which_table_has_no_suzhou(self):
        """苏州不在这张表里（表25-2 只有省会与计划单列市）——理由要说得清。"""
        text = (self.cities["320500"].get("gaps") or {}).get("university_students_yearbook") or ""
        self.assertIn("表25-2", text, "苏州的理由里没有说清是哪张表没有这一市")
        self.assertIn("苏州", text, "苏州的理由里没有点名这座城市")

    def test_the_old_reason_must_not_come_back(self):
        """上一轮给三座城记的理由是错的——**这一族不许再回到「不设这一格」那句话上**。

        上一轮记的是「表21-14 是分省表，没有分市数据——城市这一层不设这一格」
        ——**不准确**：分市数据在表25-2 里。⇒ 这一族的理由只能是「表25-2 里
        没有这座城」那种**点名是哪张表**的理由；整层理由（`by_metric`）也不
        该再有这一族——只有苏州一座缺，由它自己那条理由管。

        ⭐ 这道闸门**量事实**（逐条查这一族的理由说了什么），不是拿一句字样
        去搜整份文件——那句话在 `universities_yearbook`、`hospital_beds_yearbook`
        等**仍然成立**的条目里也出现（那些表确实只到省级）。
        """
        gaps = json.loads((CONFIG / "known_gaps.json").read_text(encoding="utf-8"))
        for scope in ("provinces", "cities"):
            for code, rec in (gaps.get(scope) or {}).items():
                if not isinstance(rec, dict):
                    continue
                text = rec.get("university_students_yearbook") or ""
                self.assertNotIn("不设这一格", text, f"{scope} {code} 的理由又写回「不设这一格」")
        by_metric = (gaps.get("by_metric") or {}).get("cities") or {}
        self.assertNotIn(
            "university_students_yearbook", by_metric,
            "这一族不该再有整层的理由——只有苏州一座缺，由它自己那条理由管")

    # --- 乙：建成区绿化覆盖率／建成区绿地率／人均公园绿地面积 ------------------------

    def test_the_green_three_are_the_published_ones(self):
        """37 城 × 3 列，逐个写死（原始精度对到舍入后的档案值）。"""
        for code, g in GREEN.items():
            metrics = self.cities[code].get("metrics") or {}
            for metric, key in (("green_cover_rate", "建成区绿化覆盖率"),
                                ("green_space_rate", "建成区绿地率"),
                                ("park_green_per_capita", "人均公园绿地面积")):
                rec = metrics.get(metric) or {}
                self.assertIsNotNone(rec.get("value"), f"{code} 的 {metric} 是空的")
                self.assertAlmostEqual(
                    rec["value"], round(g[key], 2), places=2,
                    msg=f"{code} 的 {metric} 与表里对不上（表里 {g[key]}）")

    def test_the_green_three_come_from_one_table(self):
        for code in GREEN:
            for metric, unit in (("green_cover_rate", "%"), ("green_space_rate", "%"),
                                 ("park_green_per_capita", "平方米")):
                rec = (self.cities[code].get("metrics") or {})[metric]
                self.assertEqual(rec.get("year"), 2025, f"{code} 的 {metric} 年份不是 2025")
                self.assertEqual(rec.get("unit"), unit, f"{code} 的 {metric} 单位不是 {unit}")
                self.assertEqual(rec.get("source"), GREEN_SRC, f"{code} 的 {metric} 来源不是表1-1-1")
                self.assertEqual(rec.get("url"), GREEN_URL, f"{code} 的 {metric} 链接不是那张表")

    def test_the_two_ratios_share_one_denominator(self):
        """⭐ 两条比率反推出的「建成区面积」必须一致——这是逐城的加法验抄。

        建成区绿化覆盖率＝建成区绿化覆盖面积÷建成区面积；
        建成区绿地率＝建成区绿地面积÷建成区面积。
        两路反推的分母一致 ⇒ 分子与比率都没抄错（37 城全过）。
        """
        for code, g in GREEN.items():
            d1 = g["绿化覆盖面积_建成区"] / (g["建成区绿化覆盖率"] / 100)
            d2 = g["绿地面积_建成区"] / (g["建成区绿地率"] / 100)
            self.assertLess(abs(d1 - d2) / d1, 0.005, f"{code} 的两路分母对不上：{d1} vs {d2}")

    def test_the_green_cover_rate_is_never_below_the_green_space_rate(self):
        """绿化覆盖面积 ≥ 绿地面积 ⇒ 覆盖率 ≥ 绿地率（面积量意义上的必然关系）。"""
        for code, g in GREEN.items():
            metrics = self.cities[code].get("metrics") or {}
            self.assertGreaterEqual(
                metrics["green_cover_rate"]["value"], metrics["green_space_rate"]["value"],
                f"{code} 的覆盖率比绿地率还低")

    def test_the_caliber_is_written_down_in_the_note(self):
        """**口径要写进读者能看见的地方**：分母是城区人口（含暂住人口）。"""
        for code in GREEN:
            note = (self.cities[code].get("metrics") or {})["green_cover_rate"].get("note") or ""
            self.assertIn("城区人口", note, f"{code} 的注记里没有写清分母是城区人口")
            self.assertIn("暂住人口", note, f"{code} 的注记里没有写清分母含暂住人口")
            self.assertIn("建成区面积", note, f"{code} 的注记里没有写清建成区面积是分母")
        bj = (self.cities["110000"].get("metrics") or {})["green_cover_rate"].get("note") or ""
        self.assertIn("调查面积内数据", bj, "北京那三格的注记里没有写清「该市调查面积内数据」")

    def test_the_green_three_are_city_only(self):
        """省那一层不设这三个指标——省没有「建成区」这个概念。"""
        for metric in ("green_cover_rate", "green_space_rate", "park_green_per_capita"):
            self.assertNotIn(metric, PROVINCE_METRICS, f"{metric} 不该进省层")
            self.assertNotIn(metric, (self.provinces["110000"].get("metrics") or {}),
                             f"{metric} 不该在省档案里")

    def test_the_green_three_cannot_be_summed(self):
        """比率与人均不能相加。"""
        for metric in ("green_cover_rate", "green_space_rate", "park_green_per_capita"):
            self.assertIn(metric, NOT_SUMMABLE, f"{metric} 应当进 NOT_SUMMABLE")

    # --- 界面 ----------------------------------------------------------------------------

    def test_the_panel_really_shows_these_rows(self):
        """闸门要守**界面上真正出现的指标**（从前端代码取，不手抄）。"""
        _, city_keys = rendered_metrics(ROOT)
        for metric in ("university_students_yearbook", "green_cover_rate",
                       "green_space_rate", "park_green_per_capita"):
            self.assertIn(metric, city_keys, f"{metric} 没有出现在城市面板的源码里")

    def test_the_specialization_descriptions_have_no_stale_city_count(self):
        """⭐ 特色描述里那个城市数**必须与数据一致**——它曾经写死「首批 21 个城市」。

        ⚠️ 那一族的数**不在前端源码里**，在 `pipeline/config/specialization.json`
        的手写描述里（8 处）——**手写的会自己变旧**（城市名册早就是 37 座，那 8 处
        还写着 21）⇒ ⇒ 现在描述里写的是 `{n}`，由构建时按「**这个指标有值的城市
        有多少座**」算出来（`specialization.py` 的 `_fill_placeholders`）。
        ⇒ 这道闸门量的是**产物里那个数对不对**。
        """
        cfg = json.loads((CONFIG / "specialization.json").read_text(encoding="utf-8"))
        metric_of_rule = {}
        for rule in cfg.get("rules", []):
            for cond in rule.get("conditions", []):
                if cond.get("metric"):
                    metric_of_rule[rule.get("id")] = cond["metric"]
                    break
        built = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        rows = built["cities"] if isinstance(built, dict) and "cities" in built else built
        if isinstance(rows, dict):
            rows = list(rows.values())
        counts = {}
        for row in rows:
            for metric, rec in (row.get("metrics") or {}).items():
                if isinstance(rec, dict) and rec.get("value") is not None:
                    counts[metric] = counts.get(metric, 0) + 1
        checked = 0
        for row in rows:
            for label in ((row.get("specialization") or {}).get("labels") or []):
                desc = label.get("description") or ""
                m = re.search(r"首批\s*(\d+)\s*个城市", desc)
                if not m:
                    continue
                checked += 1
                metric = metric_of_rule.get(label.get("id"))
                self.assertIsNotNone(metric, f"规则 {label.get('id')} 认不出是哪个指标")
                self.assertEqual(
                    int(m.group(1)), counts.get(metric, 0),
                    f"「{desc}」里的城市数与实际有值的城市数（{counts.get(metric, 0)}）对不上")
        self.assertGreater(checked, 0, "这一族的城市数一个都没核到——判据失效了")

    def test_the_interface_has_no_stale_city_count(self):
        """界面里写死的城市个数必须与数据一致（37）。"""
        n = len(self.cities)
        for path in (ROOT / "web" / "js").rglob("*.js"):
            text = path.read_text(encoding="utf-8")
            for m in re.finditer(r"(\d+)\s*个城[市镇]", text):
                self.assertEqual(
                    int(m.group(1)), n,
                    f"{path.name} 里写死了「{m.group(0)}」，实际是 {n} 个城市")

    def test_the_green_three_are_not_in_the_comparison_table(self):
        """⚠️ 「人均公园绿地面积」的分母是城区人口，不与本项目其它「人均」同族
        ⇒ 不进城市对比表、不出名次。"""
        src = (ROOT / "web" / "js" / "ext" / "cityView" / "cn" / "screen.js").read_text(encoding="utf-8")
        block = src.split("const CMP_COLS = [", 1)[1].split("]", 1)[0]
        for metric in ("green_cover_rate", "green_space_rate", "park_green_per_capita",
                       "university_students_yearbook"):
            self.assertNotIn(metric, block, f"{metric} 不该进城市对比表")


if __name__ == "__main__":
    unittest.main()

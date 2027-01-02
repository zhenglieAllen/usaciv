"""一条「全国都缺」的理由，不许与账本里的数据打架。

`known_gaps.json` 的 `by_metric` 那一节写的是**一整层**的话：读者在界面上
看到的「未获取（原因）」，拿到的却是这一层全体共用的理由。于是这一层的话
一旦过期，错的是整层——每一座城都写着一句假话。

2027-01-02 那一轮就撞上了：城市层的 `by_metric` 里有十条理由写着「地市级
公报不载X」，而账本里恰恰有 X 的值，**而且那些值就是从地市级公报里读的**
（床位 33 座城、城镇化率 33 座城、粮食 36 座城、公路里程 12 座城……）。这类
矛盾本地测试看不见：闸门一（每个空值都要有理由）只查「空格有没有理由」，
理由本身写反了它不管。

所以这一道闸门查三件事：

  * **闸门一（来源断言）**：理由若断言「(地市级)公报不载 X」，那这一层 X 的值
    **不许来自公报**——值在，就说明这句话是反的。
  * **闸门二（计数）**：理由里写的「N 个省有」「N 个市没有」，必须与账本里
    这一项的实际个数一致。
  * **闸门三（整层断言）**：理由若断言「全国都缺」「这一层不设」「全是空的」，
    那这一项在这一层必须真的一个数都没有。

闸门一与闸门三都只认**量词明确的整层断言**：像「多数不载」这种留了余地的
说法不算——「地市级公报多数不载研究与试验发展经费」后面跟着「读到绝对额的
只有济南一座」，那是实话。
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KNOWN_GAPS = ROOT / "pipeline" / "config" / "known_gaps.json"

#: 理由里若出现这些话，就是断言「这个来源不载这一项」。
#:
#: 只收「不载」这种**一口咬定**的说法。「公报里没有国内口径的数时，这一格就
#: 空着」那一类不算——它说的是另一个格子的事。
SOURCE_CLAIMS = ("地市级公报不载", "公报不载")

#: 理由里若出现这些话，就是断言「这一层整层都是空的」。
LAYER_CLAIMS = ("全国都缺", "全国都没有", "这一层不设", "全是空的", "一个数都没有")

#: 「N 个省有」「N 个市没有」——理由里报数的地方。
COUNT_RE = re.compile(r"(\d+)\s*个(省|市)(有|没有)")

#: 报数后面跟着年份时，数的是那几年（「2024–2025 年」是两年）。
YEAR_RE = re.compile(r"20\d\d")

#: 理由里若出现这些词，说明那句话留了余地，不算整层断言。
QUALIFIERS = ("多数", "仅", "只有", "除", "部分", "一些", "另有", "之一")


def _reasons() -> dict[str, dict[str, str]]:
    doc = json.loads(KNOWN_GAPS.read_text(encoding="utf-8"))
    by_metric = doc.get("by_metric") or {}
    out: dict[str, dict[str, str]] = {}
    for scope in ("provinces", "cities"):
        out[scope] = {
            k: v for k, v in (by_metric.get(scope) or {}).items() if k != "_comment"
        }
    return out


def _ledger(scope: str) -> dict[str, dict]:
    name = "provinces.json" if scope == "provinces" else "cities.json"
    return json.loads((ROOT / "pipeline" / "config" / name).read_text(encoding="utf-8"))


def _has_value(rec) -> bool:
    return isinstance(rec, dict) and rec.get("value") is not None


def _from_bulletin(rec) -> bool:
    """这一格的值是不是从统计公报里读的。"""
    source = str((rec or {}).get("source") or "")
    return "统计公报" in source or "调查队" in source


class ByMetricReasonTest(unittest.TestCase):
    """一条 by_metric 的理由，不许与它那一层的账本打架。"""

    def _values(self, scope: str, metric: str) -> list[tuple[str, dict]]:
        """这一层里**这一格有值**的那些格子——返回的是「那一格」的记录。"""
        return [
            (code, (rec or {}).get(metric))
            for code, rec in _ledger(scope).items()
            if _has_value((rec or {}).get(metric))
        ]

    def test_a_reason_saying_the_bulletins_do_not_carry_it_matches_the_sources(self) -> None:
        """闸门一：断言「公报不载」的那一项，值不许来自公报。"""
        for scope, reasons in _reasons().items():
            for metric, reason in reasons.items():
                if not any(claim in reason for claim in SOURCE_CLAIMS):
                    continue
                for code, rec in self._values(scope, metric):
                    self.assertFalse(
                        _from_bulletin(rec),
                        f"{scope} {code} 的 {metric} 是从统计公报里读的，"
                        f"可 by_metric 的理由写着「{reason[:40]}…」——这句话是反的",
                    )

    def test_a_reason_saying_the_whole_layer_is_empty_has_no_values(self) -> None:
        """闸门三：断言「整层都是空的」的那一项，这一层必须真的空。"""
        for scope, reasons in _reasons().items():
            for metric, reason in reasons.items():
                if not any(claim in reason for claim in LAYER_CLAIMS):
                    continue
                found = self._values(scope, metric)
                self.assertEqual(
                    found, [],
                    f"{scope} 的 {metric} 有 {len(found)} 座城有值（{found[:3]}），"
                    f"可它的理由写着「{reason[:40]}…」",
                )

    def test_the_numbers_a_reason_quotes_match_the_ledger(self) -> None:
        """闸门二：理由里报的「N 个有、N 个没有」要与账本一致。

        「N 个省有 2025 年的」这种带年份的说法，数的是**那一年**有几个，
        不是这一层一共有几个——省那一层的普通高等学校数就是这种写法
        （16 个省有 2025 年的，云南与宁夏是 2024 年的，合计 18 个有值）。
        """
        for scope, reasons in _reasons().items():
            total = len(_ledger(scope))
            for metric, reason in reasons.items():
                found = len(self._values(scope, metric))
                for number, unit, word in COUNT_RE.findall(reason):
                    if unit != ("省" if scope == "provinces" else "市"):
                        continue
                    # 「N 个省有 2025 年的」——后半截另有交代时，N 不是全部
                    tail = reason.split(f"{number} 个{unit}{word}", 1)[1][:16]
                    if any(q in tail for q in QUALIFIERS):
                        continue
                    years = set(YEAR_RE.findall(tail))
                    if years:
                        in_years = [
                            rec
                            for _, rec in self._values(scope, metric)
                            if str((rec or {}).get("year")) in years
                        ]
                        want = len(in_years) if word == "有" else total - len(in_years)
                    else:
                        want = found if word == "有" else total - found
                    self.assertEqual(
                        int(number), want,
                        f"{scope} 的 {metric}：理由里写「{number} 个{unit}{word}」，"
                        f"账本里是有 {found} 个、没有 {total - found} 个"
                        f"（{total} 个{unit}）",
                    )


if __name__ == "__main__":
    unittest.main()

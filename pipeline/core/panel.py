"""界面上真正出现的那几个指标。

**指标表要从前端代码里取，不能手抄一份。** 2026-12-13 那一轮因此抓到了两个
「面板渲染了、档案里却没有」的指标（城镇调查失业率、城镇新增就业）——手抄的
清单里没有它们，闸门就守不住。

这个模块是那一份清单的**唯一出处**：闸门（`pipeline/check.py`）与测试
（`tests/test_gap_reasons.py`）都从这里取，免得两处各抄一遍、各漏一遍。
"""

from __future__ import annotations

import re
from pathlib import Path

#: 城市详情面板里渲染指标行的地方。
CITY_PANEL = ("web", "js", "ext", "cityView", "cn", "screen.js")

#: 省档案面板（两处：信息面板与状态面板）。
PROVINCE_PANELS = ("web", "js", "ui", "infoPanel.js"), ("web", "js", "ui", "statePanel.js")


def rendered_metrics(root: Path) -> tuple[set[str], set[str]]:
    """(省面板渲染的指标, 城市面板渲染的指标)。

    从前端源码里正则取：城市面板是 `statRow(对象, "指标名"…)` 与
    `["说明", "指标名"]` 两种写法；省面板是
    `metricRow(…, "说明", "指标名", …)`。
    """
    city_src = (root.joinpath(*CITY_PANEL)).read_text(encoding="utf-8")
    prov_src = "".join(
        (root.joinpath(*parts)).read_text(encoding="utf-8") for parts in PROVINCE_PANELS
    )
    city_keys = set(re.findall(r'statRow\(\s*\w+,\s*"(\w+)"', city_src)) | set(
        re.findall(r'\[\s*"[^"]+",\s*"(\w+)"\s*\]', city_src)
    )
    prov_keys = set(re.findall(r'metricRow\([^,]+,\s*"[^"]+",\s*"[^"]+",\s*\w+,\s*"(\w+)"', prov_src))
    return prov_keys, city_keys

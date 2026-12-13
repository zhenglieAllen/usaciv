"""为什么有些数没有：读不出来的那些，以及原因。

一个指标缺了，页面上要么是空的，要么写着「未获取」——光这样，读者只能猜。
真正有用的答案是**为什么**：是公报里根本没给这个数，还是给的是另一个口径，
还是那个数本来就得人工加总。

这些原因一直记着，但记在 `tests/test_bulletin_metrics.py` 的 `KNOWN_GAPS`
里——也就是说只有测试知道，页面上看不见。现在它们搬到了
`pipeline/config/known_gaps.json`：挖掘器拿它当例外清单（读出来但口径不对的
那些，写在明处），界面拿它说明「未获取」的原因。

一张表，两处用：

  * 挖掘器：读出来的数与人工转录的数对不上时，答案写在这张表里；
  * 界面：某个省那一项是空的，旁边写清楚为什么空。
"""

from __future__ import annotations

from .stats import load_config

#: 两张表：省与市。
SCOPES = ("provinces", "cities")


def load_known_gaps() -> dict[str, dict[str, dict[str, str]]]:
    """{范围: {行政区代码: {指标: 为什么读不出来}}}。文件不在就当没有。"""
    doc = load_config("known_gaps")
    out: dict[str, dict[str, dict[str, str]]] = {}
    for scope in SCOPES:
        rows = doc.get(scope)
        if isinstance(rows, dict):
            out[scope] = {
                code: {m: r for m, r in metrics.items() if isinstance(r, str) and r}
                for code, metrics in rows.items()
                if isinstance(metrics, dict)
            }
    return out


def load_exceptions() -> dict[str, dict[str, dict[str, str]]]:
    """{范围: {代码: {指标: 为什么读出来的与档案里的不是一回事}}}。

    与缺口分开：那一类的数是**有的**，只是不是从这份公报里读的（例如机场
    旅客吞吐量改由民航局的表提供）。它们的等级标记已经说了「部委口径」，
    这里记的是给规则验收用的说明。
    """
    doc = load_config("known_gaps")
    out: dict[str, dict[str, dict[str, str]]] = {}
    rows = doc.get("exceptions")
    if isinstance(rows, dict):
        for scope, scope_rows in rows.items():
            if not isinstance(scope_rows, dict):
                continue
            out[scope] = {
                code: {m: r for m, r in metrics.items() if isinstance(r, str) and r}
                for code, metrics in scope_rows.items()
                if isinstance(metrics, dict)
            }
    return out


def manual_documents() -> dict[str, dict[str, str]]:
    """{范围: {代码: 为什么这份文件程序读不出来}}。

    广东 2025 年那一份是 10 MB 的矢量 PDF，没有文字层——程序一个字也读不
    出来，档案里广东那一批 2025 年的数只能是人抄的。这类地方要写在这里，
    否则账本会以为那些数是机器读出来的（出处文件是本轮的那一份，就够让
    判定「机器读出」了——可程序压根没读过它）。
    """
    doc = load_config("known_gaps")
    rows = doc.get("manual_documents")
    out: dict[str, dict[str, str]] = {}
    if isinstance(rows, dict):
        for scope, scope_rows in rows.items():
            if not isinstance(scope_rows, dict):
                continue
            out[scope] = {
                code: reason
                for code, reason in scope_rows.items()
                if isinstance(reason, str) and reason
            }
    return out


def is_manual_document(scope: str, code: str) -> bool:
    """这一份文件程序读不出来吗？（那么档案里的数就是人抄的。）"""
    return code in manual_documents().get(scope, {})
    doc = load_config("known_gaps")
    out: dict[str, dict[str, dict[str, str]]] = {}
    rows = doc.get("exceptions")
    if isinstance(rows, dict):
        for scope, scope_rows in rows.items():
            if not isinstance(scope_rows, dict):
                continue
            out[scope] = {
                code: {m: r for m, r in metrics.items() if isinstance(r, str) and r}
                for code, metrics in scope_rows.items()
                if isinstance(metrics, dict)
            }
    return out


def gaps_for(scope: str, code: str) -> dict[str, str]:
    """这座省/市缺的那些指标，各是因为什么。"""
    return load_known_gaps().get(scope, {}).get(code, {})


def load_metric_reasons() -> dict[str, dict[str, str]]:
    """{范围: {指标: 这一项整层都缺的理由}}。

    有些指标不是「某个省缺」，而是**全国都缺**：没有可用的官方分省表，或者
    官方的表是另一个口径。这样的理由写一遍，管所有省与市，不必逐条抄一遍。
    逐条写得更细的理由（某个省公报只给了增长率之类）写在 `provinces` /
    `cities` 里，优先于这里的。
    """
    doc = load_config("known_gaps")
    out: dict[str, dict[str, str]] = {}
    rows = doc.get("by_metric")
    if isinstance(rows, dict):
        for scope, scope_rows in rows.items():
            if not isinstance(scope_rows, dict):
                continue
            out[scope] = {
                m: r for m, r in scope_rows.items() if isinstance(r, str) and r
            }
    return out


def metric_reasons(scope: str) -> dict[str, str]:
    """这一层里那些「全国都缺」的指标，各是因为什么。"""
    return load_metric_reasons().get(scope, {})


def load_not_applicable() -> dict[str, dict[str, dict[str, str]]]:
    """{范围: {代码: {指标: 为什么这一项对它不适用}}}。

    空格有两种来由，第二种是**本来就没有**：内陆省份没有主要港口，西藏至今
    没有高速铁路。这跟「没取到数」不是一回事——页面上要分开说，否则读者会
    以为是自己没查到数据。
    """
    doc = load_config("known_gaps")
    out: dict[str, dict[str, dict[str, str]]] = {}
    rows = doc.get("not_applicable")
    if isinstance(rows, dict):
        for scope, scope_rows in rows.items():
            if not isinstance(scope_rows, dict):
                continue
            out[scope] = {
                code: {m: r for m, r in metrics.items() if isinstance(r, str) and r}
                for code, metrics in scope_rows.items()
                if isinstance(metrics, dict)
            }
    return out


def not_applicable_for(scope: str, code: str) -> dict[str, str]:
    """这座省/市有哪几项是「本来就没有」的，各是因为什么。"""
    return load_not_applicable().get(scope, {}).get(code, {})


def missing_gaps(scope: str, code: str, row: dict, vintage: int = 0, na: dict | None = None) -> dict[str, str]:
    """只留**这一项没有本轮新数**的那些。

    表里有三类条目：

    * 值是 null 的（真缺口）——页面上写「未获取：原因」；
    * 值是更早年份的（沿用旧值）——说明为什么本轮没更新（例：2025 年的公报
      只给乡村旅游接待人次，不给旅游总收入）；
    * 值有、而且就是本轮的（口径例外，例如机场旅客吞吐量改由民航局提供）
      ——那不是缺口，页面上那个数就在那儿，不该标「未获取」。

    按档案里的实际值筛一遍，读者看到的就是实话。

    另外两处来由也在这里合流：`by_metric` 里那些「全国都缺」的理由（这一
    项压根没有可用的官方分省表），以及逐条写得更细的理由——后者优先。
    """
    out: dict[str, str] = {}
    reasons = dict(metric_reasons(scope))
    reasons.update(gaps_for(scope, code))
    for metric, reason in reasons.items():
        rec = row.get(metric) if isinstance(row, dict) else None
        if isinstance(rec, dict) and rec.get("value") is not None:
            year = rec.get("year")
            if isinstance(year, int) and vintage and year >= vintage:
                continue  # 本轮的新数，不是缺口
        out[metric] = reason
    # 「本来就没有」的那些格子（`na`）不再挂一句「为什么没拿到」：两种空格是
    # 两种说法——一个是「这一项对它不适用」，一个是「这一项有、我们没拿到」，
    # 同时挂两句话，读者会以为「不适用」也是没查到的结果。
    if na:
        for metric in na:
            out.pop(metric, None)
    return out

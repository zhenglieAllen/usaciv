"""校验（或并入）往年统计公报的地址。

一年的刷新里，往年那批公报的地址是找回来的——找的过程靠人或子代理
（提示词模板在 `tools/find_history_urls.md`）。找回来的地址**不能直接用**：
打不开的、打开后不是那一年那一份公报的，都不能进 `history_urls.json`。
这个脚本做那一步：逐条实抓一次，合格的才留下。

    python3.12 tools/check_history_urls.py                      # 校验 config 里已有的全部地址
    python3.12 tools/check_history_urls.py --merge out_*.json   # 校验子代理交回来的地址再并进 config
    python3.12 tools/check_history_urls.py --merge out.json --dry-run

为什么这么严：时间轴上的每一个点都要能点回那份公报里的那一句。宁可缺一段，
也不放一条打不开、或者打开后是别的年份的地址——那比没有更糟。
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pipeline" / "config" / "history_urls.json"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

#: 公报在纸面上可能叫「统计公报」，也可能叫「经济和社会发展概况」（苏州那样）。
TITLE_WORDS = ("国民经济和社会发展统计公报", "经济和社会发展概况")


def fetch(url: str, timeout: int = 60) -> tuple[int, bytes, str]:
    """(状态码, 正文, Content-Type)。中文地址要先转义，否则 urllib 直接抛。"""
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*~")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), (r.headers.get("Content-Type") or "")
    except urllib.error.HTTPError as exc:
        return exc.code, b"", (exc.headers.get("Content-Type") or "")
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc).encode(), ""


def decode(body: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            continue
    return body.decode("utf-8", "replace")


def check(scope: str, code: str, year: str, entry: dict) -> tuple[bool, str]:
    """这条地址能不能用？返回 (可用, 理由)。"""
    url = (entry or {}).get("url") or ""
    if not url.startswith("http"):
        return False, "地址不对"
    if not (entry.get("source") or "").strip():
        return False, "没有出处"
    status, body, _ctype = fetch(url)
    if status != 200:
        return False, f"状态码 {status}"
    low = url.lower().split("?")[0]
    if low.endswith((".pdf", ".doc", ".docx")) or body[:5] == b"%PDF-":
        # 附件：看大小是否像一份真文件（有些站点 200 返回的是壳页面）。
        if len(body) < 5000:
            return False, f"文件太小（{len(body)} 字节）"
        return True, "附件"
    flat = re.sub(r"<[^>]+>", "", decode(body))
    if not any(w in flat for w in TITLE_WORDS):
        return False, "页面里没有公报标题"
    if year not in flat:
        return False, f"页面里没有 {year} 年"
    return True, "网页"


def entries_from(config: dict) -> list[tuple[str, str, str, dict]]:
    """config 里所有的 (范围, code, 年份, 记录)。"""
    out = []
    for scope in ("province", "city"):
        for code, years in (config.get(scope) or {}).items():
            if not isinstance(years, dict):
                continue
            for year, entry in years.items():
                if isinstance(entry, dict):
                    out.append((scope, code, str(year), entry))
    return out


def entries_from_files(paths: list[str]) -> list[tuple[str, str, str, dict]]:
    """子代理交回来的 JSON 里的所有条目。"""
    out = []
    for raw in paths:
        path = Path(raw)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {path.name} 读不出来：{exc}")
            continue
        if not isinstance(data, dict):
            continue
        for scope in ("province", "city"):
            for code, years in (data.get(scope) or {}).items():
                if not isinstance(years, dict):
                    continue
                for year, entry in years.items():
                    if isinstance(entry, dict):
                        out.append((scope, code, str(year), entry))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--config", default=str(CONFIG), help="history_urls.json 的路径")
    ap.add_argument("--merge", nargs="*", default=[], help="要并进来的 JSON 文件（子代理交回来的那些）")
    ap.add_argument("--dry-run", action="store_true", help="只报不改")
    ap.add_argument("--jobs", type=int, default=8, help="同时抓几个")
    args = ap.parse_args(argv)

    config_path = Path(args.config)
    config = json.loads(config_path.read_text(encoding="utf-8"))

    jobs = entries_from(config)
    if args.merge:
        jobs += entries_from_files(args.merge)

    ok, bad = 0, []
    with cf.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(check, *job): job for job in jobs}
        for fut in cf.as_completed(futures):
            scope, code, year, entry = futures[fut]
            good, why = fut.result()
            if good:
                ok += 1
                config.setdefault(scope, {}).setdefault(code, {})[year] = {
                    "url": entry["url"],
                    "source": entry["source"],
                }
            else:
                bad.append((scope, code, year, why, entry.get("url")))

    print(f"地址 {len(jobs)} 条：抓得到 {ok} 条，抓不到 {len(bad)} 条")
    for scope, code, year, why, url in sorted(bad):
        print(f"  x {scope} {code} {year}：{why} — {url}")

    if args.dry_run:
        print("（dry run：没有写回）")
        return 1 if bad else 0

    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    years = sorted({y for s in ("province", "city") for r in config[s].values() for y in r})
    print(
        f"{config_path.name} 现在有 {len(config.get('province', {}))} 个省、"
        f"{len(config.get('city', {}))} 座城市，年份 {years}"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

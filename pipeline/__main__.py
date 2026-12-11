"""Command line:  uv run python -m pipeline <command> [names...]

  fetch   [source ...]   download raw files (cached; --force to re-download)
  process [source ...]   raw → data/interim/<source>.json
  build   [builder ...]  interim → web/data/*.json, in dependency order. Up-to-date
                         builders are skipped (--force rebuilds); --deps also runs
                         the upstream builders of the named ones
  check                  validate web/data/*.json and print a data-quality report
  verify                 fetch every cited source page and confirm the number is really
                         there (--only metric1,metric2 to check a subset; --no-cache to
                         re-fetch instead of using the cached pages)
  all                    fetch + process + build everything, then check
  refresh                一次刷新：fetch + process + build + check，然后报出哪些数
                         要写回 config（找地址那一步仍要人或子代理，见 docs/REFRESH.md）
  promote                把挖出来的数写回 config：默认只报不改，--apply 才写，
                         --cities 处理城市档案（默认是省档案）
  publish                触发一次自动发布，并等它跑完（手动发布不比自动宽松：
                         本地先跑同样的三道闸门）
  list                   show sources and builders
  serve                  serve web/ on http://127.0.0.1:8765
  package                build chinaciv.zip: the site to upload, with the source code inside
                         as chinaciv-source.zip
  source-zip             build just the source code as web/chinaciv-source.zip — the file the
                         in-app help links to, which the publish step needs in web/

--offline: never touch the network. core.fetch.OFFLINE is set, so download() of a
cached file is a no-op and of a missing one (or any url_exists()) raises OfflineError,
and sources skip their discovery requests ("is there a newer year?") and use their
newest cached release instead. 'fetch' then only checks that every needed raw file
is cached, listing the sources that are incomplete, so 'all --offline' fails
before processing anything when a file is missing. (--force can't be combined.)
"""

from __future__ import annotations

import argparse
import ast
import functools
import http.server
import sys
import time
from pathlib import Path
from types import ModuleType

from .build import BUILDERS
from .core import fetch
from .core.paths import CONFIG, INTERIM, WEB, WEB_DATA
from .core.store import save_interim
from .sources import BY_ID, SOURCES


def _pick(names, registry, kind):
    if not names:
        return list(registry)
    unknown = [n for n in names if n not in registry]
    if unknown:
        sys.exit(f"unknown {kind}: {', '.join(unknown)}  (try: list)")
    return names


def cmd_fetch(names, force=False):
    if fetch.OFFLINE and force:
        sys.exit("--force re-downloads, which --offline forbids")
    missing = []
    for sid in _pick(names, BY_ID, "source"):
        print(f"[fetch] {sid}{' (--offline: checking the cache)' if fetch.OFFLINE else ''}")
        if not fetch.OFFLINE:
            BY_ID[sid].fetch(force=force)
            continue
        try:
            BY_ID[sid].fetch()
        except (fetch.OfflineError, FileNotFoundError) as exc:
            print(f"    ! {exc}")
            missing.append(sid)
    if missing:
        sys.exit(f"--offline: raw files missing for {', '.join(missing)} (run fetch without --offline)")


def cmd_process(names):
    for sid in _pick(names, BY_ID, "source"):
        t = time.time()
        print(f"[process] {sid}")
        data = BY_ID[sid].process()
        # save_interim moves "_files" (raw files used) into the payload for the catalog.
        save_interim(sid, data, vintage=data.pop("vintage", None))
        print(f"    done in {time.time() - t:.1f}s")


# ---------------------------------------------------------------- build planning


def output_path(name: str) -> Path:
    """Where a REQUIRES/PRODUCES name lives: "_x" and sources → data/interim, "x.json" → web/data."""
    if name.startswith("_") or not name.endswith(".json"):
        return INTERIM / f"{name}.json"
    return WEB_DATA / name


def select_builders(names, builders: dict[str, ModuleType], with_deps: bool = False) -> list[str]:
    """Builder names to run, in the registry's dependency order.

    No names → all of them. With `with_deps`, upstream producers of the named
    builders' REQUIRES are added transitively.
    """
    chosen = set(_pick(names, builders, "builder"))
    if with_deps:
        producer = {out: n for n, m in builders.items() for out in m.PRODUCES}
        todo = list(chosen)
        while todo:
            for req in getattr(builders[todo.pop()], "REQUIRES", []):
                up = producer.get(req)
                if up and up not in chosen:
                    chosen.add(up)
                    todo.append(up)
    return [n for n in builders if n in chosen]


def helper_files(module_file: Path, seen: set[Path] | None = None) -> set[Path]:
    """The module file plus sibling modules it imports relatively (e.g. build/yields.py), transitively."""
    module_file = Path(module_file)
    seen = set() if seen is None else seen
    if module_file in seen or not module_file.exists():
        return seen
    seen.add(module_file)
    for node in ast.walk(ast.parse(module_file.read_text())):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            names = [node.module] if node.module else [a.name for a in node.names]
            for n in names:
                helper_files(module_file.parent / f"{n.split('.')[0]}.py", seen)
    return seen


def is_stale(mod: ModuleType) -> bool:
    """True unless every PRODUCES output exists and is newer than all REQUIRES interims and the code."""
    outs = [output_path(p) for p in mod.PRODUCES]
    if not outs or not all(p.exists() for p in outs):
        return True
    inputs = [output_path(r) for r in getattr(mod, "REQUIRES", [])]
    if not all(p.exists() for p in inputs):
        return True  # let build() fail with its own clear message
    inputs += helper_files(Path(mod.__file__))
    # pipeline/config/*.json 也是输入：改了档案里的一个数，构建必须重跑。
    # 少了这一条，`pipeline build` 会说「up to date」，而 web/data 里还是旧数
    # ——那正是「图与档案不是同一批数」那条老毛病的另一副面孔。
    inputs += sorted(CONFIG.glob("*.json"))
    return max((p.stat().st_mtime for p in inputs), default=0) >= min(p.stat().st_mtime for p in outs)


def cmd_build(names, force=False, with_deps=False, builders=None):
    builders = BUILDERS if builders is None else builders
    for name in select_builders(names, builders, with_deps):
        mod = builders[name]
        if not (force or getattr(mod, "RUN_LAST", False) or is_stale(mod)):
            print(f"[build] {name}: up to date (--force to rebuild)")
            continue
        t = time.time()
        print(f"[build] {name}")
        mod.build()
        print(f"    done in {time.time() - t:.1f}s")


def cmd_check() -> int:
    from . import check

    return check.main()


def cmd_verify(only: str = "", jobs: int = 8, use_cache: bool = True, sample: int = 0) -> int:
    """Check that every recorded number really appears in the page it cites."""
    from .core.paths import CONFIG, INTERIM
    from .core.verify import check_all, load_interim_records, load_records

    recs = load_records(CONFIG) + load_interim_records(INTERIM)
    if only:
        wanted = {m.strip() for m in only.split(",") if m.strip()}
        recs = [r for r in recs if r.metric in wanted]
    if sample and len(recs) > sample:
        # 抽样：等距取，取多少条是确定的——同一份数据每次抽到的是同一批。
        step = len(recs) / sample
        recs = [recs[int(i * step)] for i in range(sample)]
    if not recs:
        print("verify: nothing to check")
        return 0

    print(f"verify: fetching {len(recs)} source pages…")
    report = check_all(recs, jobs=jobs, use_cache=use_cache)
    for o in report.mismatch:
        print(f"  MISMATCH  {o.rec.where} {o.rec.metric} = {o.rec.value} {o.rec.unit}")
        print(f"            {o.rec.url}")
        print(f"            {o.detail}")
    for o in report.unreadable:
        print(f"  UNREADABLE {o.rec.where} {o.rec.metric}: {o.detail}")
        print(f"            {o.rec.url}")
    print(report.summary())
    if not report.mismatch:
        return 0
    # 有对不上的数，但**这一回大半的页面根本没读到**（站点挡了、抽风、换了版面）：
    # 这种情况下这个「对不上」不作数——没看到的东西不能拿来否证。退出码 2 表示
    # 「这一回不算数」，CI 拿它当警告而不是失败。
    readable = len(report.ok) + len(report.mismatch)
    if readable * 2 < len(report.outcomes):
        print(
            f"  这一回 {len(report.outcomes)} 条里只有 {readable} 条读到了页面"
            "（其余是站点挡了或抽风）——这一轮的对不上不作数，退出码 2。"
        )
        return 2
    return 1


def cmd_list():
    print("sources:")
    for s in SOURCES:
        print(f"  {s.id:20} {s.info.title}")
    print("builders (in order):")
    for name, mod in BUILDERS.items():
        print(f"  {name:20} needs {', '.join(mod.REQUIRES) or '-'}")


class _NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    """Serves the app with caching off.

    This is a development server: a stale cached module is a bug that looks
    like a bug in the code. Every response says "don't cache", so a reload
    always runs the file on disk.
    """

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()


def cmd_serve(port=8765):
    handler = functools.partial(_NoCacheHandler, directory=str(WEB))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as srv:
        print(f"serving web/ at http://127.0.0.1:{port}")
        srv.serve_forever()


def main(argv=None):
    p = argparse.ArgumentParser(prog="pipeline", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("command", choices=[
        "fetch", "process", "build", "check", "verify", "all", "list", "serve",
        "package", "source-zip", "promote", "publish", "refresh",
    ])
    p.add_argument("names", nargs="*")
    p.add_argument("--force", action="store_true", help="fetch: re-download even if cached; build: rebuild even if up to date")
    p.add_argument("--deps", action="store_true", help="build: also run upstream builders of the named ones")
    p.add_argument("--offline", action="store_true", help="use cached downloads only; never touch the network")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--only", default="", help="verify: check only these metrics (comma separated)")
    p.add_argument("--jobs", type=int, default=8, help="verify: how many pages to fetch at once")
    p.add_argument("--no-cache", action="store_true", help="verify: ignore the cached pages and fetch again")
    p.add_argument("--sample", type=int, default=0, help="verify: 只抽这么多条来查（等距取，取哪些是确定的）")
    p.add_argument("--apply", action="store_true", help="promote: 真的写回 config（默认只报不改）")
    p.add_argument("--cities", action="store_true", help="promote: 处理城市档案（默认是省档案）")
    a = p.parse_args(argv)
    fetch.OFFLINE = a.offline
    if a.command == "fetch":
        cmd_fetch(a.names, a.force)
    elif a.command == "process":
        cmd_process(a.names)
    elif a.command == "build":
        cmd_build(a.names, a.force, a.deps)
    elif a.command == "check":
        sys.exit(cmd_check())
    elif a.command == "verify":
        sys.exit(cmd_verify(a.only, a.jobs, not a.no_cache, a.sample))
    elif a.command == "all":
        cmd_fetch([], a.force)
        cmd_process([])
        cmd_build([], a.force)
        if cmd_check():  # WARNs are reported but don't fail the run; FAILs do
            sys.exit(1)
    elif a.command == "list":
        cmd_list()
    elif a.command == "serve":
        cmd_serve(a.port)
    elif a.command == "package":
        from .package import cmd_package

        cmd_package()
    elif a.command == "source-zip":
        from .package import cmd_source_zip

        cmd_source_zip()
    elif a.command == "promote":
        from .promote import main as promote_main

        argv = []
        if a.apply:
            argv.append("--apply")
        if a.cities:
            argv.append("--cities")
        sys.exit(promote_main(argv))
    elif a.command == "publish":
        from .publish import publish

        publish()
    elif a.command == "refresh":
        # 一年的刷新：下载 → 读数 → 构建 → 检查，然后报出哪些数需要人复核。
        # 找地址那一步仍要人或子代理（见 docs/REFRESH.md）。
        cmd_fetch([], a.force)
        cmd_process([])
        cmd_build([], a.force)
        if cmd_check():  # WARNs are reported but don't fail the run; FAILs do
            sys.exit(1)
        from .promote import main as promote_main

        print("\n接下来是人的活：报出要写回 config 的那些条目（默认只报不改）。")
        sys.exit(promote_main([]))


if __name__ == "__main__":
    main()

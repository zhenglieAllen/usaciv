"""Build the deploy package: one file, chinaciv.zip in the project root. It unzips to a chinaciv/ folder holding the static
site, ready to upload as /chinaciv/. (dist/chinaciv/ is the same folder unzipped, kept for local testing.)

The site gets a copy of the source code as chinaciv-source.zip, linked from the in-app help, so anyone can download,
run and remix it. Both zips are deterministic (sorted entries, fixed timestamps), so rebuilding from unchanged files
gives byte-identical archives.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from .core.paths import ROOT, WEB

NAME = "chinaciv"
DIST = ROOT / "dist"
SITE = DIST / NAME
SOURCE_ZIP = f"{NAME}-source.zip"

# What goes into the source zip (relative to ROOT). Downloads, caches and build output are left out: anyone can
# recreate them with `python3 -m pipeline all`.
SOURCE_ITEMS = ["README.md", "LICENSE", "pyproject.toml", "package.json", ".gitignore", "docs", "pipeline", "tests", "web"]
SKIP_NAMES = {"__pycache__", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".part"}
# Dev-only pages (art gallery) ship in the source zip but not on the public site.
SITE_SKIP_DIRS = {"dev"}

ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def _files(base: Path, rel_items):
    for item in rel_items:
        p = base / item
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not (SKIP_NAMES & set(f.relative_to(base).parts)) and f.suffix not in SKIP_SUFFIXES:
                    yield f


def _zip(path: Path, files, base: Path, prefix: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(set(files), key=lambda f: f.relative_to(base).as_posix()):
            info = zipfile.ZipInfo(f"{prefix}/{f.relative_to(base).as_posix()}", ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, f.read_bytes(), compresslevel=9)
    tmp.replace(path)
    return path.stat().st_size


def cmd_source_zip() -> None:
    """把源代码打成 zip 放进站点目录：web/chinaciv-source.zip。

    帮助页（web/js/app/help.js）链接到 `chinaciv-source.zip`，而发布出去的是
    `web/` 目录本身——源码不在里面，那个链接就 404。发布流程
    （.github/workflows/deploy.yml）在上传前跑这一步。

    zip 里不能有它自己：源码清单里有 `web`，上一次留下的 zip 会被打进下一次
    的包里，越滚越大。所以这里把目标文件本身排除掉。
    """
    dest = WEB / SOURCE_ZIP
    files = [f for f in _files(ROOT, SOURCE_ITEMS) if f.name != dest.name]
    size = _zip(dest, files, ROOT, NAME)
    print(f"{dest.relative_to(ROOT)}  ({size / 1e6:.1f} MB)  ← 帮助页链接到它")


def cmd_package() -> None:
    missing = [p for p in ("data/cities.json", "data/world.json", "index.html") if not (WEB / p).exists()]
    if missing:
        raise SystemExit(f"web/ is incomplete ({', '.join(missing)} missing): run `python3 -m pipeline all` first")
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)

    # 1. The site: web/ without the dev pages.
    n_site = 0
    for f in _files(WEB, ["."]):
        rel = f.relative_to(WEB)
        if rel.parts[0] in SITE_SKIP_DIRS:
            continue
        dst = SITE / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        n_site += 1

    # 2. The source code, served next to the site.
    src_files = list(_files(ROOT, SOURCE_ITEMS))
    src_size = _zip(SITE / SOURCE_ZIP, src_files, ROOT, NAME)

    # 3. The whole site as one zip, for uploading.
    bundle = ROOT / f"{NAME}.zip"
    site_size = _zip(bundle, _files(SITE, ["."]), SITE, NAME)
    (DIST / f"{NAME}-site.zip").unlink(missing_ok=True)  # older layout

    mb = lambda b: f"{b / 1e6:.1f} MB"
    print(f"{bundle.name}  ({mb(site_size)})  ← upload this: it unzips to {NAME}/ ({n_site} site files + {SOURCE_ZIP})")
    print(f"  {SOURCE_ZIP}: {len(src_files)} files, {mb(src_size)}")

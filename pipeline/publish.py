"""把 web/ 发布到 GitHub Pages。

站点是纯静态的：web/ 目录就是成品。发布就是把 web/ 推到 gh-pages 分支，
再让 GitHub 重建一次 Pages。

    python3 -m pipeline.publish

为什么不是一条命令推上去就完事：Pages 有两种来源——GitHub Actions
（`.github/workflows/deploy.yml`，push 到 chinaciv 时自动发布）或 gh-pages
分支（本脚本）。用 Actions 需要给推送的 token 加 workflow 权限；
没有那个权限时，git 推送与 REST API 都建不了 `.github/workflows/` 下的文件
（API 把权限错误报成 404），于是走分支这条路。

发布的是哪个提交会写进 gh-pages 分支的提交信息里——线上跑的是哪一版，
一眼能查。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BRANCH = "gh-pages"
REMOTE = "https://github.com/zhenglieAllen/usaciv.git"
#: 本地美术画廊，不进发布包（与 pipeline/package.py 的 SITE_SKIP_DIRS 一致）
SKIP_DIRS = {"dev"}


def _run(args: list[str], cwd: Path | None = None) -> str:
    out = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"{' '.join(args)}\n{out.stderr.strip()}")
    return out.stdout.strip()


def _head() -> str:
    return _run(["git", "rev-parse", "HEAD"], cwd=ROOT)


def _dirty_web() -> str | None:
    """web/ 里有没提交的东西——有就别发：线上跑的将与仓库对不上。"""
    out = subprocess.run(["git", "status", "--porcelain", "--", "web"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    return out or None


def gates() -> None:
    """发布前的三道闸门：Python 测试、JavaScript 测试、数据闸门。

    与 `.github/workflows/deploy.yml` 里自动发布跑的是同三道——手动发布
    不能比自动发布宽松。任一道不过就不发。
    """
    print("  闸门 1/3：Python 测试")
    out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                         cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("Python 测试没过，不发布：\n" + out.stderr.strip()[-2000:])

    print("  闸门 2/3：JavaScript 测试")
    if shutil.which("node"):
        out = subprocess.run(["node", "--test", "tests/js/*.test.js"], cwd=ROOT,
                             capture_output=True, text=True, shell=True)
        if out.returncode != 0:
            raise SystemExit("JavaScript 测试没过，不发布：\n" + out.stderr.strip()[-2000:])
    else:
        print("    （没装 node，跳过——它只用于测试）")

    print("  闸门 3/3：数据闸门")
    out = subprocess.run([sys.executable, "-m", "pipeline", "check"], cwd=ROOT,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("数据闸门有 FAIL，不发布：\n" + out.stdout.strip()[-2000:])
    for line in out.stdout.splitlines():
        if line.strip().startswith("check:"):
            print("    " + line.strip())


def publish(*, force: bool = False) -> None:
    if not WEB.exists():
        raise SystemExit("没有 web/ 目录，先跑 `python3 -m pipeline build`")
    dirty = _dirty_web()
    if dirty and not force:
        raise SystemExit(
            "web/ 里有未提交的改动，先提交再发布（或加 --force 强发）：\n" + dirty
        )

    commit = _head()
    gates()
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        for item in WEB.iterdir():
            if item.name in SKIP_DIRS:
                continue
            target = site / item.name
            if item.is_dir():
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)
        # 让 GitHub Pages 直接按原样发布，不跑 Jekyll
        (site / ".nojekyll").touch()

        _run(["git", "init", "-q", "-b", BRANCH], cwd=site)
        _run(["git", "config", "user.name", "Allen"], cwd=site)
        _run(["git", "config", "user.email", "139029575+zhenglieAllen@users.noreply.github.com"], cwd=site)
        _run(["git", "remote", "add", "origin", REMOTE], cwd=site)
        _run(["git", "add", "-A"], cwd=site)
        _run(["git", "commit", "-q", "-m", f"ChinaCiv 站点（{commit} 的 web/ 目录）"], cwd=site)
        _run(["git", "push", "--force", "-q", "origin", BRANCH], cwd=site)

    print(f"  已推 {BRANCH} 分支（内容取自 {commit[:10]}）")
    print("  触发 Pages 重建…")
    _run(["gh", "api", "-X", "POST", "repos/zhenglieAllen/usaciv/pages/builds"])
    print("  https://zhenglieallen.github.io/usaciv/")


if __name__ == "__main__":
    publish(force="--force" in sys.argv)

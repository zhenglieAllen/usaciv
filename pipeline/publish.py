"""把 web/ 发布到 GitHub Pages。

站点是纯静态的：web/ 目录就是成品。

发布机制是 GitHub Actions（`.github/workflows/deploy.yml`）：往 chinaciv 推
web/ 的改动 → 工作流跑三道闸门（Python 测试 / JS 测试 / 数据闸门）→ 全过了
才发布到 GitHub Pages。Pages 的发布源已经设成 Actions。

    python3 -m pipeline publish           # 触发一次自动发布，并等它跑完
    python3 -m pipeline.publish           # 同上（模块仍可单独运行）

只有这一条发布路径。早先留过一个「兜底」：绕开 Actions 直接把 web/ 推成
gh-pages 分支。它已经删掉了——Pages 的发布源是 Actions，那个分支当前不被
服务，留着只是让人以为站点还能从那儿更新；真要用它的人也不会去看文档。

注意 git push 用 SSH（ssh.github.com:443）。这台机器到 github.com 的 HTTPS
时通时不通，OAuth token 又没有 workflow 权限推不了工作流文件，SSH 密钥不受
那条限制管。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BRANCH = "chinaciv"
REPO = "zhenglieAllen/usaciv"


def _run(args: list[str], cwd: Path | None = None) -> str:
    out = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"{' '.join(args)}\n{out.stderr.strip()}")
    return out.stdout.strip()


def _head() -> str:
    return _run(["git", "rev-parse", "HEAD"])


def _gh(args: list[str]) -> str:
    """调 gh CLI。gh 打的是 api.github.com，比 github.com 稳。

    注意 GET 的查询参数要写进 URL，不能用 `-f`：`gh api` 的 `-f` 在 GET 上会
    把参数放进请求体，GitHub 对「带请求体的 GET」回 404 —— 看起来像路径
    写错了，其实是查询参数没生效。
    """
    try:
        out = subprocess.run(["gh", "api", *args], capture_output=True, text=True,
                             timeout=90)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"gh api {' '.join(args)}\n请求超时")
    if out.returncode != 0:
        raise SystemExit(f"gh api {' '.join(args)}\n{out.stderr.strip()}")
    return out.stdout.strip()


def _dirty_web() -> str | None:
    """web/ 里有没提交的东西——有就别发：线上跑的将与仓库对不上。"""
    out = subprocess.run(["git", "status", "--porcelain", "--", "web"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    return out or None


def _unpushed() -> str | None:
    """本地提交还没推到远程——Actions 拿到的就不是这个版本。"""
    local = _run(["git", "rev-parse", BRANCH], cwd=ROOT)
    try:
        remote = _run(["git", "rev-parse", f"origin/{BRANCH}"], cwd=ROOT)
    except SystemExit:
        return f"{BRANCH} 分支在远程还没有对应提交"
    if local != remote:
        return f"本地 {BRANCH} 是 {local[:10]}，远程是 {remote[:10]}，本地更新还没推上去"
    return None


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


def publish_via_actions() -> None:
    """触发自动发布，并等它跑完。

    闸门在 CI 里跑——那是同一套三道，不是另一套。手动发布前本地也先跑一遍
    同样的三道：这样不过就不用等 CI 跑完才知道不过。
    """
    if not WEB.exists():
        raise SystemExit("没有 web/ 目录，先跑 `python3 -m pipeline build`")
    dirty = _dirty_web()
    if dirty:
        raise SystemExit(
            "web/ 里有未提交的改动，先提交再发布（Actions 发布的是仓库里的版本）：\n" + dirty
        )
    behind = _unpushed()
    if behind:
        raise SystemExit(behind + "，先 `git push` 再发布")

    gates()

    commit = _head()
    for attempt in (1, 2):
        print(f"  触发自动发布（{commit[:10]}）…")
        _gh(["-X", "POST", f"repos/{REPO}/actions/workflows/deploy.yml/dispatches",
             "-f", f"ref={BRANCH}"])

        run = _wait_for_run(commit)
        if run is None:
            raise SystemExit("没找到对应的运行，去 Actions 页面看看")
        status = run["status"]
        conclusion = run["conclusion"]
        url = run["html_url"]
        if status != "completed":
            raise SystemExit(f"运行还没结束（{status}）：{url}")
        if conclusion == "success":
            print(f"  发布成功：{url}")
            print("  https://zhenglieallen.github.io/usaciv/")
            return
        if attempt == 2:
            raise SystemExit(f"发布失败（{conclusion}）：{url}")
        # GitHub 偶尔会在产物传完之后一时查不到它（deploy-pages 报
        # "Found 0 artifact(s)"）——产物其实在，重跑一次就好。
        print(f"  发布失败（{conclusion}），重试一次：{url}")


def _wait_for_run(commit: str, timeout: float = 900) -> dict | None:
    """等一个 workflow_dispatch 运行跑到终态。

    只认 head_sha 等于本次提交的运行：同一个提交被发布多次时，
    取最新的那个（接口按时间倒序返回）。
    """
    deadline = time.time() + timeout
    run_id: int | None = None
    announced = False
    while time.time() < deadline:
        try:
            runs = json.loads(_gh([
                f"repos/{REPO}/actions/workflows/deploy.yml/runs"
                "?event=workflow_dispatch&per_page=10",
            ]))["workflow_runs"]
        except SystemExit:
            # 工作流刚推上去时，GitHub 建索引要一小会儿，这期间查运行会 404。
            # 一次查询失败不该判发布失败——接着等就是了。
            time.sleep(10)
            continue
        for r in runs:
            if r["head_sha"] != commit:
                continue
            if run_id is None:
                run_id = r["id"]
            if r["id"] != run_id:
                continue
            if not announced:
                print(f"    运行 #{r['run_number']}：{r['status']}…")
                announced = True
            if r["status"] == "completed":
                return r
        time.sleep(10)
    return None


def publish(*, legacy: bool = False) -> None:
    """触发一次自动发布。

    `legacy` 这个形参留着是为了让旧代码不至于炸掉，但它已经不起作用：
    灾备路径（直接推 gh-pages 分支）已经删掉，Pages 的发布源是 Actions。
    """
    if legacy:
        raise SystemExit(
            "--legacy 兜底发布路径已经删除：Pages 的发布源是 GitHub Actions，"
            "那个分支当前不被服务。用 `python3 -m pipeline publish` 走自动发布。"
        )
    publish_via_actions()


if __name__ == "__main__":
    publish()

"""发布路径的契约。

站点有两条发布路径：

  * 自动 —— `.github/workflows/deploy.yml`，往 chinaciv 推 web/ 的改动就触发；
  * 手动 —— `python3 -m pipeline.publish`，临时要发一次时用；`--legacy`
    是绕开 Actions 的灾备路径。

两条路必须跑**同一套三道闸门**。手动发布不比自动发布宽松 —— 这是当初
定下的规矩，也是这里要守住的东西：闸门命令在两处各写了一遍，改一处忘了
另一处，最先出事的正是那条没人盯着的路。

还守两条：发布的是仓库里的版本，所以没提交的 web/ 改动发不出去；
自动发布只在 web/ 有变动时跑。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"
PUBLISH = ROOT / "pipeline" / "publish.py"

#: 三道闸门。工作流里是逐字的 `run:` 命令行；publish.py 里是 subprocess 的
#: 参数列表，且解释器写的是 sys.executable（跑它自己的那个），所以两边不能
#: 按字面串比 —— 按命令的组成比。
GATE_COMMANDS = {
    "Python 测试": ("unittest", "discover", "-s", "tests"),
    "JavaScript 测试": ("--test", "tests/js/*.test.js"),
    "数据闸门": ("pipeline", "check"),
}


def _tokens(text: str) -> set[str]:
    """把文件摊平成一组词，两边好比对命令的组成。"""
    return set(re.findall(r"[A-Za-z0-9_./*-]+", text))


class WorkflowTest(unittest.TestCase):
    """工作流文件本身的契约。"""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_the_workflow_file_is_in_the_repository(self):
        self.assertTrue(WORKFLOW.exists(), "自动发布工作流不见了")
        self.assertTrue((ROOT / ".github" / "README.md").exists())

    def test_the_workflow_runs_the_same_three_gates_as_the_manual_path(self):
        workflow_tokens = _tokens(self.text)
        for name, parts in GATE_COMMANDS.items():
            for part in parts:
                self.assertIn(part, workflow_tokens, f"工作流里少了闸门「{name}」的 {part}")

    def test_the_workflow_pins_python_because_the_project_needs_3_11(self):
        """不钉版本的话，runner 镜像里的 python3 是哪个版本会随 ubuntu-latest 漂移。"""
        self.assertIn("actions/setup-python", self.text)
        self.assertRegex(self.text, r"python-version:\s*[\"']3\.1\d[\"']")

    def test_the_workflow_only_runs_when_web_changed_or_on_demand(self):
        self.assertIn("workflow_dispatch", self.text)
        self.assertRegex(self.text, r"paths:\s*\n\s*-\s*[\"']web/\*\*[\"']")

    def test_the_deploy_job_waits_for_the_gates(self):
        """发布必须在闸门之后——闸门不过就不发。"""
        self.assertRegex(self.text, r"deploy:\s*\n(?:.*\n)*?\s+needs:\s*test\b")

    def test_the_workflow_does_not_publish_the_local_art_gallery(self):
        """web/dev 是本地美术画廊，不进发布包。"""
        self.assertIn("rm -rf web/dev", self.text)


class ManualPathTest(unittest.TestCase):
    """手动发布路径的契约。"""

    def setUp(self):
        self.text = PUBLISH.read_text(encoding="utf-8")

    def test_the_manual_path_runs_the_same_three_gates(self):
        publish_tokens = _tokens(self.text)
        for name, parts in GATE_COMMANDS.items():
            for part in parts:
                self.assertIn(part, publish_tokens, f"手动发布里少了闸门「{name}」的 {part}")

    def test_the_manual_path_has_both_an_actions_route_and_a_legacy_fallback(self):
        self.assertIn("publish_via_actions", self.text)
        self.assertIn("publish_via_branch", self.text)

    def test_it_pushes_over_ssh(self):
        """这台机器到 github.com 的 HTTPS 时通时不通。"""
        self.assertIn("git@github.com:", self.text)

    def test_it_refuses_to_publish_uncommitted_web_changes(self):
        """自动发布发的是仓库里的版本——没提交的改动发不出去，手动路径也一样。"""
        self.assertIn("_dirty_web", self.text)
        self.assertIn("_unpushed", self.text)

    def test_get_queries_put_their_parameters_in_the_url(self):
        """`gh api` 的 -f 在 GET 上会把参数放进请求体，GitHub 对「带请求体的
        GET」回 404 —— 看起来像路径写错了，其实是查询参数根本没生效。"""
        self.assertNotIn('"-f", "event=', self.text)
        self.assertIn("?event=workflow_dispatch", self.text)


class GateCommandTest(unittest.TestCase):
    """闸门命令本身指向的是真东西。"""

    def test_the_gate_commands_name_real_things(self):
        self.assertTrue((ROOT / "tests").is_dir())
        self.assertTrue((ROOT / "pipeline" / "check.py").exists())
        # `python3 -m pipeline check` 的 check 子命令得真的注册着
        main = (ROOT / "pipeline" / "__main__.py").read_text(encoding="utf-8")
        self.assertIn('"check"', main)

    def test_the_js_gate_glob_covers_every_js_test_file(self):
        js_tests = list((ROOT / "tests" / "js").glob("*.test.js"))
        self.assertTrue(js_tests, "tests/js 下没有测试文件")
        self.assertIn("tests/js/*.test.js", WORKFLOW.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

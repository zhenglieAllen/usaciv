"""把 JS 测试纳入 Python 测试套件。

`web/js/**` 是纯 ES 模块，没有框架也没有构建步骤，所以用 Node 自带的
`node --test` 跑（node 不可用时跳过）。这样 `python3 -m unittest discover -s tests`
一条命令就同时覆盖数据管线（Python）和界面逻辑（JavaScript）两边的测试。
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_TESTS = sorted((ROOT / "tests" / "js").glob("*.test.js"))


@unittest.skipIf(shutil.which("node") is None, "这台机器上没有 node，跳过 JavaScript 测试")
@unittest.skipUnless(JS_TESTS, "tests/js 下没有测试文件")
class JavaScriptSuiteTest(unittest.TestCase):
    def test_node_test_suite_passes(self):
        proc = subprocess.run(
            ["node", "--test", *[str(p) for p in JS_TESTS]],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            "JavaScript 测试没有通过：\n"
            + "\n".join(proc.stdout.splitlines()[-40:])
            + "\n"
            + proc.stderr[-2000:],
        )


if __name__ == "__main__":
    unittest.main()

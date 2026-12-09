"""打包与发布物的契约。

站点发布出去的是 `web/` 目录本身。帮助页（web/js/app/help.js）里有一个链接
指向 `chinaciv-source.zip`——「把源代码拿去跑、去改、去复用」。源码不在发布
目录里，那个链接就 404。

所以发布流程必须先把源码包打进 `web/`。这里守两件事：

  * `python3 -m pipeline source-zip` 真的能打出这个包，而且**包里不能有它自己**
    （源码清单里有 web/，上一次留下的 zip 会被打进下一次的包里，越滚越大）；
  * 发布工作流在上传产物之前跑了这一步（否则线上那个链接又是 404）。
"""

import unittest
import zipfile
from pathlib import Path

from pipeline.core.paths import ROOT, WEB
from pipeline.package import SOURCE_ZIP, cmd_source_zip

WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"


class SourceZipTest(unittest.TestCase):
    """web/chinaciv-source.zip。"""

    def test_the_zip_is_built_where_the_help_page_links_to_it(self):
        cmd_source_zip()
        path = WEB / SOURCE_ZIP
        self.assertTrue(path.exists(), "源码包没打出来")
        self.assertTrue(zipfile.is_zipfile(path))

    def test_it_contains_the_source_code(self):
        cmd_source_zip()
        with zipfile.ZipFile(WEB / SOURCE_ZIP) as z:
            names = set(z.namelist())
        for want in ("chinaciv/README.md", "chinaciv/LICENSE", "chinaciv/pyproject.toml"):
            self.assertIn(want, names, f"源码包里少了 {want}")
        self.assertTrue(any(n.startswith("chinaciv/pipeline/") for n in names), "源码包里没有 pipeline/")
        self.assertTrue(any(n.startswith("chinaciv/web/js/") for n in names), "源码包里没有 web/js/")

    def test_it_does_not_contain_itself(self):
        # 源码清单里有 web/：不排除自己，这个包就会把自己打进去，越滚越大。
        cmd_source_zip()
        with zipfile.ZipFile(WEB / SOURCE_ZIP) as z:
            names = z.namelist()
        self.assertEqual([n for n in names if n.endswith(SOURCE_ZIP)], [], "源码包里不该有它自己")

    def test_building_it_twice_gives_the_same_size(self):
        cmd_source_zip()
        first = (WEB / SOURCE_ZIP).stat().st_size
        cmd_source_zip()
        second = (WEB / SOURCE_ZIP).stat().st_size
        self.assertEqual(first, second, "源码包不是确定的——同样两次打包大小不同")


class WorkflowTest(unittest.TestCase):
    """发布工作流要把源码包打进发布目录。"""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_the_source_zip_is_built_before_the_site_is_uploaded(self):
        self.assertIn("pipeline source-zip", self.text, "工作流里没有打包源码这一步")
        self.assertLess(
            self.text.index("pipeline source-zip"),
            self.text.index("upload-pages-artifact"),
            "要先打包源码，再上传发布目录——顺序反了，线上那个链接还是 404",
        )


if __name__ == "__main__":
    unittest.main()

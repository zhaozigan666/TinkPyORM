# -*- coding: utf-8 -*-
"""发行打包相关的不变量。

这些检查在源码目录跑，目的是拦住两类只在发布时才暴露的问题：

1. ``tinkpyorm.__version__`` 与 ``pyproject.toml`` 漂移（历史上曾停在 0.13.2
   而 pyproject 已是 0.14.0，导致 ``pip show`` 与运行时版本对不上）；
2. ``_vendor.load_fastnosql()`` 在缺少/存在 fastnosql 时都要给出可控结果，
   不能抛非 ImportError 的异常把驱动初始化打成"未知错误"。
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tinkpyorm
from tinkpyorm._vendor import load_fastnosql, vendored_available

ROOT = os.path.dirname(os.path.abspath(__file__))


class VersionConsistencyTest(unittest.TestCase):
    """运行时版本号必须与打包元数据一致。"""

    def test_dunder_version_matches_pyproject(self):
        pyproject = os.path.join(ROOT, "pyproject.toml")
        self.assertTrue(os.path.exists(pyproject), "找不到 pyproject.toml")
        with open(pyproject, encoding="utf-8") as handle:
            source = handle.read()
        # 只取 [project] 段里的 version，避免匹配到依赖声明的版本约束
        project = source.split("[project]")[1].split("\n[")[0]
        match = re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE)
        self.assertIsNotNone(match, "pyproject.toml 里没有 version 字段")
        self.assertEqual(tinkpyorm.__version__, match.group(1))


class VendoredLoaderTest(unittest.TestCase):
    """包内副本的加载契约。"""

    def test_loader_returns_module_or_raises_import_error(self):
        try:
            module = load_fastnosql()
        except ImportError as exc:
            # 允许"两者都没有"，但消息必须指出下一步
            self.assertIn("fastnosql", str(exc))
        else:
            self.assertTrue(hasattr(module, "Database"))
            self.assertTrue(hasattr(module, "table") or hasattr(module, "Database"))

    def test_vendored_flag_is_boolean(self):
        self.assertIsInstance(vendored_available(), bool)


if __name__ == "__main__":
    unittest.main()

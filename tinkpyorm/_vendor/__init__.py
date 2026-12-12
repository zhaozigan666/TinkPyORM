"""随包分发的第三方组件。

这里放的是**构建期**从上游 wheel 解包得到的可再分发内容，而不是源码依赖。
目前只有 fastnosql（MIT）：

    tinkpyorm/_vendor/fastnosql/        # 仅 bundle 构建存在
        __init__.py
        _fastnosql.pyd                  # Windows 原生扩展（abi3-py39）
        database.py  queries.py  ...

加载顺序是"显式安装优先"：用户自己 ``pip install fastnosql`` 的版本总会被先用，
只有顶层导入失败时才回退到包里自带的副本。这样既满足"装完即用"，也允许用户
升级到更新版本的 fastnosql。
"""
from __future__ import annotations

import sys
from typing import Any

__all__ = ["load_fastnosql", "vendored_available", "VENDORED_PACKAGE"]

#: 自带的 fastnosql 包名（相对本包）
VENDORED_PACKAGE = "fastnosql"

#: abi3 目标版本；原生扩展在更低版本的解释器上无法加载
VENDORED_MIN_PYTHON = (3, 9)


def vendored_available() -> bool:
    """包里是否真的带了 fastnosql 的二进制副本。"""
    try:
        from importlib.util import find_spec

        return find_spec(f"{__name__}.{VENDORED_PACKAGE}") is not None
    except (ImportError, ValueError):  # pragma: no cover - 取决于环境
        return False


def load_fastnosql() -> Any:
    """返回可用的 fastnosql 模块。

    先尝试顶层 ``fastnosql``（用户自行安装），失败再回退到包内副本。
    两者都没有时抛 :class:`ImportError`，并说明当前环境下可行的装法。
    """
    try:
        import fastnosql  # noqa: WPS433 - 延迟导入是有意为之
        return fastnosql
    except ImportError as top_level_error:
        first_error: BaseException = top_level_error

    if sys.version_info < VENDORED_MIN_PYTHON and vendored_available():
        raise ImportError(
            "TinkPyORM 自带的 fastnosql 是 abi3 扩展，需要 Python "
            f"{VENDORED_MIN_PYTHON[0]}.{VENDORED_MIN_PYTHON[1]}+；"
            f"当前是 {sys.version_info[0]}.{sys.version_info[1]}。"
            "请升级 Python，或改用纯 Python 的 SQLite 路径。"
        ) from first_error

    if vendored_available():
        try:
            from . import fastnosql as bundled  # noqa: WPS433
            return bundled
        except ImportError as bundled_error:
            raise ImportError(
                "包内自带的 fastnosql 无法加载（可能是平台不匹配或缺少 VC 运行库）："
                f"{bundled_error}。可执行 pip install fastnosql 自行安装。"
            ) from bundled_error

    raise ImportError(
        "未找到 fastnosql：当前 TinkPyORM 是纯 Python 发行版（不含自带二进制），"
        "需要先安装本地 wheel —— pip install /path/to/fastnosql-0.1.0-"
        "cp39-abi3-win_amd64.whl；或 pip install \"tinkpyorm[fastnosql]\" --no-deps。"
    ) from first_error

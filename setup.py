"""构建脚本：按需把 fastnosql 的二进制副本打进 wheel。

默认构建（``python -m build``）产出纯 Python wheel（``py3-none-any``），行为与
引入 bundle 之前完全一致。只有设置环境变量时才产出平台 wheel：

    TINKPYORM_BUNDLE_FASTNOSQL=1 python -m build --wheel

此时会先把 ``vendor/fastnosql-*.whl`` 解包到 ``tinkpyorm/_vendor/fastnosql/``，
再以 ``py3-none-<platform>`` 标签出包——含原生扩展的 wheel 不能标成 ``none-any``，
否则 Linux/macOS 用户会装上后 import 失败。

为什么不把解包结果提交进仓库：那是约 950 KB 的二进制，且会随上游版本变动。
仓库里保存上游 wheel 原件（可追溯、校验和可核对），构建时解包。
"""
from __future__ import annotations

import os
import shutil
import sysconfig
import zipfile
from pathlib import Path

from setuptools import find_packages, setup
from setuptools.command.build_py import build_py as _build_py

try:  # setuptools >= 70 内置，旧版本回退到 wheel 包
    from setuptools.command.bdist_wheel import bdist_wheel as _bdist_wheel
except ImportError:  # pragma: no cover - 取决于构建环境
    from wheel.bdist_wheel import bdist_wheel as _bdist_wheel

ROOT = Path(__file__).parent
VENDOR_ARCHIVE_DIR = ROOT / "vendor"
VENDOR_TARGET = ROOT / "tinkpyorm" / "_vendor" / "fastnosql"

#: 只有显式开启才 bundle；默认维持纯 Python any wheel
BUNDLE = os.environ.get("TINKPYORM_BUNDLE_FASTNOSQL") == "1"


def _find_vendor_wheel() -> Path:
    candidates = sorted(VENDOR_ARCHIVE_DIR.glob("fastnosql-*.whl"))
    if not candidates:
        raise SystemExit(
            "TINKPYORM_BUNDLE_FASTNOSQL=1 需要 vendor/ 下存在 fastnosql 的 wheel；"
            f"当前目录 {VENDOR_ARCHIVE_DIR} 里没有匹配 fastnosql-*.whl 的文件。"
        )
    if len(candidates) > 1:
        names = ", ".join(p.name for p in candidates)
        raise SystemExit(
            f"vendor/ 里有多份 fastnosql wheel，无法确定用哪个：{names}。请只保留一份。"
        )
    return candidates[0]


def unpack_vendor() -> None:
    """把上游 wheel 里的 ``fastnosql/`` 解到包内，附带上游 LICENSE。"""
    wheel_path = _find_vendor_wheel()
    if VENDOR_TARGET.exists():
        shutil.rmtree(VENDOR_TARGET)
    VENDOR_TARGET.mkdir(parents=True)

    with zipfile.ZipFile(wheel_path) as archive:
        for name in archive.namelist():
            if not name.startswith("fastnosql/") or name.endswith("/"):
                continue
            relative = name[len("fastnosql/"):]
            if not relative:
                continue
            target = VENDOR_TARGET / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)

        # 上游许可证必须随二进制一起分发
        for name in archive.namelist():
            if name.endswith("dist-info/licenses/LICENSE"):
                (VENDOR_TARGET / "LICENSE").write_bytes(_read(archive, name))
                break


def _read(archive: zipfile.ZipFile, name: str) -> bytes:
    with archive.open(name) as handle:
        return handle.read()


def discard_vendor() -> None:
    shutil.rmtree(VENDOR_TARGET, ignore_errors=True)


class BundleBuildPy(_build_py):
    """bundle 构建时提供解包结果；顺带兜底补一次（见文件末尾的调用顺序说明）。"""

    def run(self) -> None:
        if BUNDLE and not VENDOR_TARGET.exists():
            unpack_vendor()
        super().run()


class BundleWheel(_bdist_wheel):
    """把含原生扩展的 wheel 标成平台轮子，而不是 none-any。"""

    def finalize_options(self) -> None:
        super().finalize_options()
        if BUNDLE:
            self.root_is_pure = False

    def get_tag(self):
        if not BUNDLE:
            return super().get_tag()
        platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
        return ("py3", "none", platform)

    def run(self) -> None:
        try:
            super().run()
        finally:
            # 构建产物已在 build_lib 里，可以清掉工作区内的解包结果
            if BUNDLE:
                discard_vendor()


# 必须在 find_packages() 之前解包：否则 tinkpyorm._vendor.fastnosql 这个包
# 目录还不存在，setuptools 不会收它，.pyd 也就进不了 wheel。
if BUNDLE:
    unpack_vendor()

packages = find_packages(include=["tinkpyorm", "tinkpyorm.*"])

setup(
    packages=packages,
    package_data={
        "tinkpyorm._vendor.fastnosql": ["*.pyd", "*.so", "*.pyi", "py.typed", "LICENSE"],
    },
    cmdclass={"build_py": BundleBuildPy, "bdist_wheel": BundleWheel},
)

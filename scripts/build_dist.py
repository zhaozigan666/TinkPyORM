#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次性产出 TinkPyORM 的完整发行物。

产出物（默认落到 ``dist/``）：

=============================================  ==========================================
文件                                            说明
=============================================  ==========================================
``tinkpyorm-<ver>-py3-none-any.whl``           纯 Python，跨平台；fastnosql 需自行安装
``tinkpyorm-<ver>-py3-none-win_amd64.whl``     自带 fastnosql 二进制（仅 Windows x86-64）
``tinkpyorm-<ver>.tar.gz``                     源码分发包（含 ``vendor/`` 下的上游 wheel）
``fastnosql-<ver>-cp39-abi3-win_amd64.whl``    上游 wheel 原件，方便离线/其他平台自装
=============================================  ==========================================

为什么两个 wheel 同版本号：pip 在同版本多个兼容 wheel 之间优先选**平台标签更具体**的
那个，所以 Windows 用户会自动拿到自带 fastnosql 的包，其他平台回落到 any 版。
已实测（见 ``docs`` 或提交记录）：``pip install --find-links`` 同时存在两者时选
``win_amd64``。

用法::

    python scripts/build_dist.py                  # 全量
    python scripts/build_dist.py --skip-sdist     # 只出 wheel
    python scripts/build_dist.py --outdir out     # 换输出目录
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = ROOT / "vendor"


def run(cmd: list[str], env: dict[str, str] | None = None) -> None:
    merged = dict(os.environ)
    if env:
        merged.update(env)
    print(f"\n$ {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=ROOT, env=merged)
    if result.returncode != 0:
        raise SystemExit(f"命令失败（退出码 {result.returncode}）：{' '.join(cmd)}")


def vendor_wheel() -> Path:
    wheels = sorted(VENDOR_DIR.glob("fastnosql-*.whl"))
    if not wheels:
        raise SystemExit(f"{VENDOR_DIR} 下没有 fastnosql-*.whl，无法产出自带版 wheel")
    if len(wheels) > 1:
        names = ", ".join(w.name for w in wheels)
        raise SystemExit(f"vendor/ 里有多份 fastnosql wheel，请只保留一份：{names}")
    return wheels[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 TinkPyORM 发行物")
    parser.add_argument("--outdir", default="dist", help="输出目录（默认 dist/）")
    parser.add_argument("--skip-sdist", action="store_true", help="跳过源码包")
    parser.add_argument("--skip-bundled", action="store_true",
                        help="跳过自带 fastnosql 的平台 wheel")
    args = parser.parse_args()

    platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    if not platform.startswith("win") and not args.skip_bundled:
        raise SystemExit(
            f"自带 fastnosql 的 wheel 只能在 Windows 上构建（当前平台 {platform}）：\n"
            "vendor/ 里只有 win_amd64 的上游 wheel。其他平台请发布纯 Python 版，"
            "或用 --skip-bundled。")

    python = sys.executable
    outdir = ROOT / args.outdir
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)

    # 1) 纯 Python wheel：先构建，避免 vendored 解包残留影响它
    run([python, "-m", "build", "--wheel", "--outdir", str(outdir)])

    # 2) 平台 wheel：setup.py 在构建时解包 vendor/ 里的上游 wheel
    if not args.skip_bundled:
        bundled_dir = outdir / "_bundled"
        run([python, "-m", "build", "--wheel", "--outdir", str(bundled_dir)],
            env={"TINKPYORM_BUNDLE_FASTNOSQL": "1"})
        for wheel in bundled_dir.glob("*.whl"):
            shutil.move(str(wheel), str(outdir / wheel.name))
        shutil.rmtree(bundled_dir)

    # 3) 源码包
    if not args.skip_sdist:
        run([python, "-m", "build", "--sdist", "--outdir", str(outdir)])

    # 4) 上游 wheel 原件：让使用者能在其他平台/离线环境自装
    upstream = vendor_wheel()
    shutil.copy2(upstream, outdir / upstream.name)

    print("\n=== 发行物 ===")
    for item in sorted(outdir.iterdir()):
        print(f"  {item.name}  ({item.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

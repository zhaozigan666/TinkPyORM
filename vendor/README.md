# vendor/

存放**可再分发**的上游二进制原件，供构建"自带 fastnosql"的 wheel 时解包。

| 文件 | 版本 | 平台 | SHA-256 |
|---|---|---|---|
| `fastnosql-0.1.0-cp39-abi3-win_amd64.whl` | 0.1.0 | Windows x86-64（abi3，Python ≥3.9） | `b983f40c3ab3093f02145de389dc2a3991904dd11712b65929b2d13f20518cd7` |

来源：<https://github.com/zhaozigan666/fastnosql>（MIT）。

## 怎么用

默认构建**不会**打包它，产出仍是纯 Python wheel：

```bash
python -m build --wheel        # tinkpyorm-0.14.1-py3-none-any.whl
```

要产出"装完即带 fastnosql"的平台 wheel：

```bash
TINKPYORM_BUNDLE_FASTNOSQL=1 python -m build --wheel
# → tinkpyorm-0.14.1-py3-none-win_amd64.whl
```

构建时 `setup.py` 会把 wheel 里的 `fastnosql/` 解包到 `tinkpyorm/_vendor/fastnosql/`，
以 `package_data` 收进包内，并在构建结束后清理该目录（不污染工作区）。

## 为什么只放 Windows wheel

fastnosql 目前只构建 Windows x86-64 的 abi3 扩展。Linux/macOS 的包请发布纯 Python
wheel（不含 vendor），这类平台上的 fastnosql 需用户自行从源码构建。

## 更新上游版本

1. 用新 wheel 替换本目录文件（**只保留一份**，多份会让构建报错）
2. 更新上表的版本与 SHA-256
3. 跑 `python -m unittest discover -s . -p "test_*.py"`，确认 vendored 导入正常

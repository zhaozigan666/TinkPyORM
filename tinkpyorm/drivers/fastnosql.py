"""fastnosql 驱动（嵌入式文档数据库）。

fastnosql 不是关系型数据库：它按「表（集合）→ 文档」组织数据，没有 SQL、
也没有跨文档事务。因此本驱动继承 :class:`~tinkpyorm.drivers.base.NoSQLDriver`
——只负责**连接与配置**，数据访问由
:class:`tinkpyorm.fastnosql.FastNoSQLCollection` 承担（用法见该类文档）::

    Db.config({
        "type": "fastnosql",
        "database": "data/app.db",        # 单文件库，必须是文件路径
        "options": {"sync": "batch", "mode": "disk", "max_docs": 500000},
    })

    users = Db.fastnosql("users")
    users.insert({"name": "张三", "age": 25})
    users.where("age", ">=", 18).order("age", "desc").limit(10).select()

``type="fastnosql"`` 之外的入口（``Db.table()`` / ``Db.collection()`` /
``Db.mongo()`` / ``Db.redis()``）会快速失败并说明原因，不会出现"能构造但
语义错误"的假支持。

options 说明
============

=================  ==================================================
键                 含义
=================  ==================================================
``sync``           持久化强度：``always`` / ``batch``（默认） / ``off``
``mode``           存储模式：``memory``（默认，全量驻留） / ``disk``
``max_docs``       文档总数上限；超限写入抛 ``MemoryError``
=================  ==================================================

``disk`` 模式把常驻内存降到约 1/8、冷启动快 7～8 倍，代价是全表扫描变慢；
低配设备、且以索引查询为主时使用。两种模式写出的文件格式完全相同。
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from ..exceptions import (
    ConnectionFailedError,
    DriverNotAvailable,
    InvalidArgumentException,
    OrmError,
    QueryError,
)
from .base import NoSQLDriver

__all__ = [
    "FastNoSQLDriver", "FASTNOSQL_SYNC_MODES", "FASTNOSQL_STORAGE_MODES",
    "FASTNOSQL_OPTIONS", "translate_fastnosql_error",
]

#: 允许的持久化强度
FASTNOSQL_SYNC_MODES = ("always", "batch", "off")

#: 允许的存储模式
FASTNOSQL_STORAGE_MODES = ("memory", "disk")

#: options 白名单：未列出的键在配置阶段就报错（避免拼错后静默忽略）
FASTNOSQL_OPTIONS = frozenset({"sync", "mode", "max_docs"})


def translate_fastnosql_error(exc: BaseException) -> BaseException:
    """把 fastnosql 的异常翻译成项目异常体系。

    ``MemoryError``（容量上限）**原样返回**：它是资源错误而非查询错误，
    调用方常按 ``except MemoryError`` 做降级，改写类型会破坏这个用法。
    其余映射：

    ==========================  ===================================
    fastnosql 异常               项目异常
    ==========================  ===================================
    ``TypeError``               :class:`InvalidArgumentException`
    ``ValueError`` / ``KeyError``  :class:`QueryError`
    ``RuntimeError``            :class:`QueryError`（库已关闭/被锁）
    ``OSError``                 :class:`ConnectionFailedError`
    ==========================  ===================================
    """
    if isinstance(exc, OrmError) or isinstance(exc, MemoryError):
        return exc
    if isinstance(exc, TypeError):
        return InvalidArgumentException(f"fastnosql 参数非法: {exc}")
    if isinstance(exc, OSError):
        return ConnectionFailedError(f"fastnosql 文件访问失败: {exc}")
    if isinstance(exc, (ValueError, KeyError)):
        return QueryError(f"fastnosql 查询失败: {exc}")
    if isinstance(exc, RuntimeError):
        return QueryError(f"fastnosql 操作失败: {exc}")
    return QueryError(f"fastnosql 操作失败: {exc}")


class FastNoSQLDriver(NoSQLDriver):
    """fastnosql 连接管理。

    与 MongoDB / Redis 驱动同构：能力标志除 ``supports_fastnosql`` 外全为
    ``False``，因此 SQL 查询构造器、文档集合、FTS 等入口都会在构造期
    给出明确的不支持提示。
    """

    name = "fastnosql"
    paramstyle = "qmark"
    supports_transactions = False
    supports_json = True
    supports_fastnosql = True

    def __init__(self, config: Any) -> None:
        super().__init__(config)
        self._db: Any = None
        #: 配置在实例化时校验一次，把"拼错的 options"提前暴露
        self._settings = self._resolve_settings()

    # ------------------------------------------------------------------ #
    # 配置
    # ------------------------------------------------------------------ #
    def _resolve_settings(self) -> Dict[str, Any]:
        """解析并校验连接参数（缺什么、错什么都在这里报出来）。"""
        raw_path = getattr(self.config, "database", None)
        path = str(raw_path or "").strip()
        if not path or path == ":memory:":
            raise InvalidArgumentException(
                "fastnosql 需要文件路径作为 database（例如 'data/app.db'）；"
                "它是嵌入式单文件库，没有 SQLite 的 ':memory:' 语义")
        options = dict(getattr(self.config, "options", None) or {})
        unknown = set(options) - FASTNOSQL_OPTIONS
        if unknown:
            raise InvalidArgumentException(
                f"fastnosql 不支持的配置项: {', '.join(sorted(unknown))}。"
                f"可选: {', '.join(sorted(FASTNOSQL_OPTIONS))}")

        sync = str(options.get("sync", "batch")).strip().lower()
        if sync not in FASTNOSQL_SYNC_MODES:
            raise InvalidArgumentException(
                f"fastnosql 的 sync 只能是 {' / '.join(FASTNOSQL_SYNC_MODES)}，"
                f"收到: {options.get('sync')!r}")

        mode = str(options.get("mode", "memory")).strip().lower()
        if mode not in FASTNOSQL_STORAGE_MODES:
            raise InvalidArgumentException(
                f"fastnosql 的 mode 只能是 {' / '.join(FASTNOSQL_STORAGE_MODES)}，"
                f"收到: {options.get('mode')!r}")

        max_docs = options.get("max_docs")
        if max_docs is not None:
            if isinstance(max_docs, bool) or not isinstance(max_docs, int) or max_docs <= 0:
                raise InvalidArgumentException(
                    f"fastnosql 的 max_docs 必须是正整数，收到: {max_docs!r}")

        return {
            "path": os.path.abspath(os.path.expanduser(path)),
            "sync": sync,
            "mode": mode,
            "max_docs": max_docs,
        }

    @property
    def settings(self) -> Dict[str, Any]:
        """最终生效的连接参数（只读副本）。"""
        return dict(self._settings)

    # ------------------------------------------------------------------ #
    # 连接
    # ------------------------------------------------------------------ #
    def connect(self) -> Any:
        """打开（或复用）fastnosql 数据库句柄。"""
        if self._db is not None:
            return self._db
        try:
            import fastnosql
        except ImportError as exc:  # pragma: no cover - 取决于环境
            raise DriverNotAvailable(
                "fastnosql 驱动需要 fastnosql：pip install fastnosql "
                "（或 pip install tinkpyorm[fastnosql]）") from exc

        settings = self._settings
        try:
            self._db = fastnosql.Database(
                settings["path"],
                sync=settings["sync"],
                max_docs=settings["max_docs"],
                mode=settings["mode"],
            )
        except BaseException as exc:  # noqa: BLE001 - 统一翻译后再抛
            self._db = None
            raise translate_fastnosql_error(exc) from exc
        return self._db

    def close(self) -> None:
        if self._db is None:
            return
        try:
            self._db.close()
        finally:
            self._db = None

    def is_connected(self) -> bool:
        return self._db is not None

    def ping(self) -> bool:
        """连接是否可用（首次调用会建立连接）。"""
        try:
            db = self._db if self._db is not None else self.connect()
            db.stats()
            return True
        except Exception:  # noqa: BLE001 - 健康检查只回答"能不能用"
            return False

    @property
    def raw_connection(self) -> Any:
        """原生 ``fastnosql.Database``（逃生舱）。"""
        return self.connect()

    # ------------------------------------------------------------------ #
    # 集合访问（服务层入口，供 tinkpyorm.fastnosql 使用）
    # ------------------------------------------------------------------ #
    def table(self, name: str) -> Any:
        """取用/创建表，返回原生 ``fastnosql.Table``。"""
        return self.connect().table(self._check_name(name))

    def collections(self) -> List[str]:
        """库中已有的表名。"""
        return list(self.connect().tables())

    def drop_collection(self, name: str) -> None:
        self.connect().drop_table(self._check_name(name))

    def stats(self) -> Dict[str, Any]:
        """引擎统计（表数 / 文档数 / 日志字节 / sync）。"""
        return dict(self.connect().stats())

    def flush(self) -> None:
        self.connect().flush()

    def compact(self) -> None:
        self.connect().compact()

    def table_exists(self, table: str) -> bool:
        return self._check_name(table) in self.collections()

    @staticmethod
    def _check_name(name: str) -> str:
        if not isinstance(name, str) or not name.strip():
            raise InvalidArgumentException(f"非法的表名: {name!r}")
        return name.strip()

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<FastNoSQLDriver {self._settings['path']} {self._settings['mode']}>"

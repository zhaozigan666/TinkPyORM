"""fastnosql 集合访问层。

fastnosql 是嵌入式文档库（Rust 实现），本模块把它的原生 API 包装成
TinkPyORM 的链式风格，用法与 :class:`~tinkpyorm.document.DocumentCollection`
保持一致::

    Db.config({"type": "fastnosql", "database": "data/app.db"})
    users = Db.fastnosql("users")

    users.insert({"name": "张三", "age": 25, "tags": ["vip"]})
    users.insert_all([{"name": "李四", "age": 17}])

    users.where("age", ">=", 18).order("age", "desc").limit(10).select()
    users.where("tags", "contains", "vip").count()
    users.where("_id", 1).update({"age": 26})
    users.where("age", "<", 18).delete()

与 SQLite 文档集合的差异
========================

1. **文档 id 由引擎分配**：``insert`` 不接受显式 ``_id``（会抛
   :class:`QueryError`），查询结果里的 ``_id`` 即引擎的 ``doc_id``。
2. **没有服务端排序/分页**：``order`` / ``limit`` / ``page`` 在 Python 侧
   执行，因此带 ``order`` 的查询会先取出全部命中文档。只带 ``limit``
   （不带 ``order``）时走"先切 id 再取文档"，不会整体物化。
3. **没有事务**：单条写入原子，跨多条不保证。
4. **``update`` 是浅合并**（引擎语义），不是整文档替换；要删除字段请
   ``delete`` 后重插，或用引擎原生接口。**注意与 SQLite 文档集合相反**：
   那边 ``update`` 会整体替换（未提到的字段消失），这边会保留。
5. **NULL 语义按 SQL 惯例**：缺失字段只被 ``exists`` / ``not exists`` /
   ``is null`` 命中；``!=`` / ``not in`` / ``not between`` 要求路径存在
   （等价于 SQL 中 NULL 不参与否定比较）。
6. **单文件单写者**：引擎用 ``.lock`` 兄弟文件做跨进程互斥，**同一进程内
   也不能同时打开两个指向同一文件的连接**（第二个会抛
   ``QueryError: database is locked``）。先 ``Db.close()`` 再重开。
7. **``distinct`` 返回原生值**：对象/数组原样返回（``{'k': 1}``），不像
   SQLite 文档集合那样退化成 JSON 字符串；可直接做 ``set`` / dict 键。
8. **``contains`` 更宽**：数组判断成员，字符串判断子串；SQLite 文档集合
   只做数组包含（对字符串恒不命中）。

运算符
======

服务端执行（可用索引，推荐）::

    =  !=  <>  >  <  >=  <=  in  not in  between  not between
    exists  not exists  is null  is not null  null  not null

Python 侧执行（无索引可用，触发全表扫描）::

    like  not like  contains  not contains

一旦查询里出现 Python 侧算子，整条查询回到 Python 求值（``like`` 按
SQL LIKE 规则翻译为正则，ASCII 大小写不敏感；``contains`` 判断数组是否
含该元素、或字符串是否含该子串）。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .collection import Collection
from .drivers.base import UnsupportedOperation
from .drivers.fastnosql import translate_fastnosql_error
from .exceptions import InvalidArgumentException, QueryError
from .utils import UNSET

__all__ = ["FastNoSQLCollection", "FASTNOSQL_SERVER_OPS", "FASTNOSQL_PYTHON_OPS"]

#: 能下推到 fastnosql 引擎的运算符
FASTNOSQL_SERVER_OPS = frozenset({
    "=", "!=", "<>", ">", "<", ">=", "<=",
    "in", "not in", "between", "not between",
    "exists", "not exists", "is null", "is not null", "null", "not null",
})

#: 只能在 Python 侧求值的运算符
FASTNOSQL_PYTHON_OPS = frozenset({"like", "not like", "contains", "not contains"})

_ALL_OPS = FASTNOSQL_SERVER_OPS | FASTNOSQL_PYTHON_OPS

#: 一元运算符（不取值）
_UNARY_OPS = frozenset({"exists", "not exists", "is null", "is not null",
                        "null", "not null"})

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LIKE_CACHE: Dict[str, "re.Pattern[str]"] = {}


def _like_pattern(pattern: str) -> "re.Pattern[str]":
    """SQL LIKE -> 正则（``%`` 任意串、``_`` 单字符；ASCII 大小写不敏感）。"""
    cached = _LIKE_CACHE.get(pattern)
    if cached is not None:
        return cached
    out = ["^"]
    for ch in pattern:
        if ch == "%":
            out.append(".*")
        elif ch == "_":
            out.append(".")
        else:
            out.append(re.escape(ch))
    out.append("$")
    compiled = re.compile("".join(out), re.IGNORECASE | re.DOTALL)
    _LIKE_CACHE[pattern] = compiled
    return compiled


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _values_equal(left: Any, right: Any) -> bool:
    """相等判定：布尔按身份、数值跨 int/float、其余严格相等。"""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if _is_number(left) and _is_number(right):
        return left == right
    return left == right


def _compare(left: Any, right: Any) -> Optional[int]:
    """可比较时返回 -1/0/1，否则 None（类型不同不比较，与引擎一致）。"""
    if _is_number(left) and _is_number(right):
        return (left > right) - (left < right)
    if isinstance(left, str) and isinstance(right, str):
        return (left > right) - (left < right)
    return None


def _set_path(container: Dict[str, Any], segments: Tuple[str, ...], value: Any) -> None:
    """在嵌套字典里就地设置路径值（中间层不存在则创建）。"""
    current = container
    for segment in segments[:-1]:
        nxt = current.get(segment)
        if not isinstance(nxt, dict):
            nxt = {}
            current[segment] = nxt
        current = nxt
    current[segments[-1]] = value


def _sort_key(value: Any) -> Tuple[int, float, str]:
    """稳定排序键：None/缺失最小，其后 布尔 < 数值 < 字符串 < 其它。

    把 None 当作最小值，asc 时排最前、desc 时排最后，与 SQLite 的
    NULL 排序一致（避免"排序方向一反，空值就跑到前面"的意外）。
    """
    if value is None:
        return (-1, 0.0, "")
    if isinstance(value, bool):
        return (0, 1.0 if value else 0.0, "")
    if _is_number(value):
        return (1, float(value), "")
    if isinstance(value, str):
        return (2, 0.0, value)
    return (3, 0.0, json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))


class FastNoSQLCollection:
    """fastnosql 集合（表）的链式读写入口。

    实例由 :meth:`tinkpyorm.db.Db.fastnosql` 创建。链式方法返回自身，
    终端方法执行后自动复位（可复用同一实例发起下一次查询）。
    """

    def __init__(self, conn: Any, name: str, prefix: str = "") -> None:
        if not isinstance(name, str) or not _IDENT_RE.match(name.strip()):
            raise InvalidArgumentException(
                f"非法集合名: {name!r}（须为字母/数字/下划线，且不以数字开头）")
        driver = getattr(conn, "driver", None)
        if not getattr(driver, "supports_fastnosql", False):
            raise UnsupportedOperation(
                f"{getattr(driver, 'name', '当前')} 驱动不支持 fastnosql 集合："
                f"请改用 Db.config(type='fastnosql', database='xxx.db', ...)")
        self.conn = conn
        self.name = name.strip()
        self.prefix = str(prefix or "")
        self.table_name = self.prefix + self.name
        self._conds: List[Tuple[str, Tuple[str, ...], str, Any]] = []
        self._order: Optional[Tuple[Tuple[str, ...], bool]] = None
        self._limit: Optional[int] = None
        self._offset: int = 0
        self._allow_all = False

    # ------------------------------------------------------------------ #
    # 内部：驱动 / 表 / 状态
    # ------------------------------------------------------------------ #
    @property
    def _driver(self) -> Any:
        return self.conn.driver

    def _core(self) -> Any:
        return self._driver.table(self.table_name)

    def _reset(self) -> None:
        self._conds = []
        self._order = None
        self._limit = None
        self._offset = 0
        self._allow_all = False

    def _finish(self, result: Any) -> Any:
        self._reset()
        return result

    @staticmethod
    def _segments(field: Any) -> Tuple[str, ...]:
        """字段名 -> 路径段（``_id`` 单独处理，其余按点分嵌套）。"""
        if not isinstance(field, str) or not field.strip():
            raise InvalidArgumentException(f"非法字段名: {field!r}")
        text = field.strip()
        if text == "_id":
            return ("_id",)
        segments = tuple(text.split("."))
        for segment in segments:
            if not _IDENT_RE.match(segment):
                raise InvalidArgumentException(
                    f"非法字段路径: {field!r}（只支持点分的字母/数字/下划线，"
                    f"数组下标请改用 contains 或自备 Python 谓词）")
        return segments

    # ------------------------------------------------------------------ #
    # 条件
    # ------------------------------------------------------------------ #
    def where(self, field: Any, op: Any = UNSET,
              value: Any = UNSET) -> "FastNoSQLCollection":
        """AND 条件。三种写法::

            users.where("age", ">=", 18)
            users.where("name", "张三")            # 省略运算符 = 等于
            users.where({"age": 18, "city": "北京"})  # 多字段与

        值为 list/tuple/set 且省略运算符时按 ``in`` 处理（与文档集合同名）。
        """
        return self._cond("AND", field, op, value)

    def where_or(self, field: Any, op: Any = UNSET,
                 value: Any = UNSET) -> "FastNoSQLCollection":
        """OR 条件，签名同 :meth:`where`。条件之间按书写顺序左结合。"""
        return self._cond("OR", field, op, value)

    def _cond(self, logic: str, field: Any, op: Any, value: Any
              ) -> "FastNoSQLCollection":
        if isinstance(field, dict):
            for key, val in field.items():
                self._cond(logic, key, UNSET, val)
            return self
        if op is not UNSET and value is UNSET:
            if isinstance(op, str) and op.strip().lower() in _ALL_OPS:
                # 一元算子：where("deleted", "exists")
                pass
            else:
                op, value = UNSET, op
        if op is UNSET and value is UNSET:
            raise QueryError(f"字段 {field!r} 的条件缺少值")

        name = "=" if op is UNSET else str(op).strip().lower()
        if name not in _ALL_OPS:
            raise QueryError(
                f"不支持的条件运算符: {op!r}。可选: " + ", ".join(sorted(_ALL_OPS)))
        if name in _UNARY_OPS and value is not UNSET:
            raise QueryError(f"运算符 {name!r} 不接收值，收到: {value!r}")
        if name not in _UNARY_OPS and value is UNSET:
            raise QueryError(f"运算符 {name!r} 缺少值")

        if name == "=" and isinstance(value, (list, tuple, set)) and not isinstance(
                value, (str, bytes, dict)):
            name, value = "in", list(value)
        if name == "=" and value is None:
            name = "is null"
        if name in ("!=", "<>") and value is None:
            name = "is not null"

        segments = self._segments(field)
        if segments == ("_id",):
            # 提前校验 id 操作数：非法值若先落到 _conds，之后每次查询都会
            # 带着这个脏条件重放，报错信息也会串到别的调用上。
            self._check_id_operand(name, value)
        self._conds.append((logic, segments, name, value))
        return self

    def _check_id_operand(self, op: str, value: Any) -> None:
        """校验 ``_id`` 条件的操作数，不通过即抛（不修改对象状态）。"""
        if op in _UNARY_OPS:
            return
        if op in ("in", "not in"):
            for item in value:
                self._as_id(item)
            return
        if op in ("between", "not between"):
            low, high = self._bounds(value)
            self._as_id(low)
            self._as_id(high)
            return
        self._as_id(value)

    def all(self) -> "FastNoSQLCollection":
        """允许无条件的全表 ``update`` / ``delete``（默认拒绝，防误操作）。"""
        self._allow_all = True
        return self

    # ------------------------------------------------------------------ #
    # 排序 / 分页
    # ------------------------------------------------------------------ #
    def order(self, field: str, direction: Optional[str] = None
              ) -> "FastNoSQLCollection":
        """排序方向 ``asc`` / ``desc``（默认 asc）。

        在 Python 侧执行：命中文档全部取出后排序，结果集很大时请配合
        ``where`` 收窄。``None`` / 缺失值排最后。
        """
        desc = str(direction or "asc").strip().lower() in ("desc", "descending")
        self._order = (self._segments(field), desc)
        return self

    def limit(self, length: int, offset: Optional[int] = None
              ) -> "FastNoSQLCollection":
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            raise InvalidArgumentException(f"limit 需要非负整数，收到: {length!r}")
        if offset is not None:
            if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
                raise InvalidArgumentException(f"offset 需要非负整数，收到: {offset!r}")
            self._offset = offset
        self._limit = length
        return self

    def page(self, page: int, list_rows: int = 20) -> "FastNoSQLCollection":
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            raise InvalidArgumentException(f"page 从 1 开始，收到: {page!r}")
        return self.limit(list_rows, (page - 1) * list_rows)

    # ------------------------------------------------------------------ #
    # 引擎侧条件编译
    # ------------------------------------------------------------------ #
    def _field_ir(self, path: Tuple[str, ...], op: str, value: Any) -> Dict[str, Any]:
        """单个条件 -> 引擎查询 IR（规范化语法，见 fastnosql 文档）。"""
        segments = list(path)

        def field(operator: str, operand: Any) -> Dict[str, Any]:
            return {"$field": {"path": segments, operator: operand}}

        def exists(flag: bool) -> Dict[str, Any]:
            return field("$exists", flag)

        if op == "=":
            return field("$eq", value)
        if op in ("!=", "<>"):
            # SQL 语义：否定比较不命中缺失字段
            return {"$and": [exists(True), field("$ne", value)]}
        if op == ">":
            return field("$gt", value)
        if op == ">=":
            return field("$gte", value)
        if op == "<":
            return field("$lt", value)
        if op == "<=":
            return field("$lte", value)
        if op == "in":
            return field("$in", list(value))
        if op == "not in":
            return {"$and": [exists(True), field("$nin", list(value))]}
        if op in ("between", "not between"):
            low, high = self._bounds(value)
            inside = {"$and": [field("$gte", low), field("$lte", high)]}
            return inside if op == "between" else {
                "$and": [exists(True), {"$not": inside}]}
        if op == "exists":
            return exists(True)
        if op == "not exists":
            return exists(False)
        if op in ("is null", "null"):
            return {"$or": [field("$eq", None), exists(False)]}
        if op in ("is not null", "not null"):
            return {"$and": [exists(True), field("$ne", None)]}
        raise UnsupportedOperation(
            f"运算符 {op!r} 无法下推到 fastnosql 引擎（应走 Python 侧求值）")

    @staticmethod
    def _bounds(value: Any) -> Tuple[Any, Any]:
        if isinstance(value, (list, tuple)) and len(value) == 2:
            return value[0], value[1]
        raise InvalidArgumentException(
            f"between 需要 (下界, 上界) 二元组，收到: {value!r}")

    def _doc_conds(self) -> List[Tuple[str, Tuple[str, ...], str, Any]]:
        return [c for c in self._conds if c[1] != ("_id",)]

    def _id_conds(self) -> List[Tuple[str, Tuple[str, ...], str, Any]]:
        return [c for c in self._conds if c[1] == ("_id",)]

    def _has_python_ops(self) -> bool:
        return any(op in FASTNOSQL_PYTHON_OPS for _, _, op, _ in self._conds)

    def _doc_ir(self) -> Dict[str, Any]:
        """把文档条件按书写顺序左结合成 IR；无条件时为 ``{}``。"""
        node: Optional[Dict[str, Any]] = None
        for logic, path, op, value in self._doc_conds():
            clause = self._field_ir(path, op, value)
            if node is None:
                node = clause
            elif logic == "OR":
                node = {"$or": [node, clause]}
            else:
                node = {"$and": [node, clause]}
        return node or {}

    # ------------------------------------------------------------------ #
    # id 条件（引擎不支持按 id 查询，这里在 Python 侧过滤 id 列表）
    # ------------------------------------------------------------------ #
    def _id_filter(self) -> Optional[List[int]]:
        conditions = self._id_conds()
        if not conditions:
            return None
        for index, (logic, path, _, _) in enumerate(self._conds):
            if path == ("_id",) and logic == "OR" and index > 0:
                raise QueryError(
                    "fastnosql 集合暂不支持 _id 与 OR 组合（_id 条件须为 AND）")

        ids: Optional[List[int]] = None
        for _, _, op, value in conditions:
            if ids is None and op == "=":
                ids = [self._as_id(value)]
                continue
            if ids is None:
                ids = self._core().all_ids()
            ids = [doc_id for doc_id in ids if self._match_id(doc_id, op, value)]
            if not ids:
                return []
        return ids

    @staticmethod
    def _as_id(value: Any) -> int:
        if isinstance(value, bool):
            raise InvalidArgumentException(f"_id 必须是整数，收到: {value!r}")
        if isinstance(value, int):
            return value
        # 与 SQLite 文档集合同宽：整数值的 float 按 id 处理（1.0 -> 1）
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str) and value.strip().lstrip("-").isdigit():
            return int(value.strip())
        raise InvalidArgumentException(f"_id 必须是整数，收到: {value!r}")

    def _match_id(self, doc_id: int, op: str, value: Any) -> bool:
        if op == "=":
            return doc_id == self._as_id(value)
        if op in ("!=", "<>"):
            return doc_id != self._as_id(value)
        if op in (">", ">=", "<", "<="):
            target = self._as_id(value)
            return {">": doc_id > target, ">=": doc_id >= target,
                    "<": doc_id < target, "<=": doc_id <= target}[op]
        if op == "in":
            return doc_id in {self._as_id(v) for v in value}
        if op == "not in":
            return doc_id not in {self._as_id(v) for v in value}
        if op in ("between", "not between"):
            low, high = self._bounds(value)
            inside = self._as_id(low) <= doc_id <= self._as_id(high)
            return inside if op == "between" else not inside
        if op == "exists":
            return True
        if op == "not exists":
            return False
        if op in ("is null", "not null", "null"):
            return op != "not null"
        if op in ("is not null",):
            return True
        if op in ("like", "not like", "contains", "not contains"):
            raise QueryError(f"运算符 {op!r} 不适用于 _id")
        raise QueryError(f"不支持的条件运算符: {op!r}")

    # ------------------------------------------------------------------ #
    # Python 侧求值
    # ------------------------------------------------------------------ #
    @staticmethod
    def _extract(doc: Dict[str, Any], path: Tuple[str, ...]) -> Tuple[bool, Any]:
        """按路径取值，返回 ``(是否命中, 值)``。"""
        current: Any = doc
        for segment in path:
            if not isinstance(current, dict) or segment not in current:
                return False, None
            current = current[segment]
        return True, current

    def _py_cond(self, doc: Dict[str, Any], path: Tuple[str, ...], op: str,
                 value: Any) -> bool:
        if path == ("_id",):
            return self._match_id(doc.get("_id"), op, value)
        found, actual = self._extract(doc, path)

        if op == "exists":
            return found
        if op == "not exists":
            return not found
        if op in ("is null", "null"):
            return (not found) or actual is None
        if op in ("is not null", "not null"):
            return found and actual is not None
        if op in ("like", "not like"):
            text = str(value)
            hit = found and isinstance(actual, str) and bool(
                _like_pattern(text).match(actual))
            return hit if op == "like" else (found and not hit)
        if op in ("contains", "not contains"):
            if isinstance(actual, (list, tuple)):
                hit = any(_values_equal(item, value) for item in actual)
            elif isinstance(actual, str) and isinstance(value, str):
                hit = value in actual
            else:
                hit = found and _values_equal(actual, value)
            return hit if op == "contains" else (found and not hit)
        if not found:
            # SQL 语义：缺失字段不参与否定比较
            return False
        if op == "=":
            return _values_equal(actual, value)
        if op in ("!=", "<>"):
            return not _values_equal(actual, value)
        if op in (">", ">=", "<", "<="):
            order = _compare(actual, value)
            if order is None:
                return False
            return {">": order > 0, ">=": order >= 0,
                    "<": order < 0, "<=": order <= 0}[op]
        if op == "in":
            return any(_values_equal(actual, item) for item in value)
        if op == "not in":
            return not any(_values_equal(actual, item) for item in value)
        if op in ("between", "not between"):
            low, high = self._bounds(value)
            low_order, high_order = _compare(actual, low), _compare(actual, high)
            if low_order is None or high_order is None:
                return False
            inside = low_order >= 0 and high_order <= 0
            return inside if op == "between" else not inside
        raise QueryError(f"不支持的条件运算符: {op!r}")

    def _py_match(self, doc: Dict[str, Any]) -> bool:
        result: Optional[bool] = None
        for logic, path, op, value in self._conds:
            hit = self._py_cond(doc, path, op, value)
            if result is None:
                result = hit
            elif logic == "OR":
                result = result or hit
            else:
                result = result and hit
        return True if result is None else result

    # ------------------------------------------------------------------ #
    # 取数
    # ------------------------------------------------------------------ #
    def _matched_ids(self) -> Optional[List[int]]:
        """引擎可完全求值时返回命中 id；需要 Python 侧求值时返回 None。"""
        if self._has_python_ops():
            return None
        core = self._core()
        ids: Optional[List[int]] = None
        if self._doc_conds():
            ids = core.search_ids(self._doc_ir())
        id_ids = self._id_filter()
        if id_ids is not None:
            allowed = set(id_ids)
            ids = id_ids if ids is None else [i for i in ids if i in allowed]
            if not self._doc_conds():
                # 纯 _id 查询：引擎索引里没有 id，需剔除已被删除的 id
                present = {doc.doc_id for doc in core.get_many(ids)}
                ids = [i for i in ids if i in present]
        return ids

    def _iter_pairs(self, ids: Optional[List[int]]) -> Iterable[Tuple[int, Dict[str, Any]]]:
        for doc in self._core().iter_docs(ids=ids):
            yield doc.doc_id, dict(doc)

    def _fetch_pairs(self) -> List[Tuple[int, Dict[str, Any]]]:
        core = self._core()
        if self._has_python_ops():
            candidates = self._id_filter()
            return [
                (doc_id, payload)
                for doc_id, payload in self._iter_pairs(candidates)
                if self._py_match(self._with_id(doc_id, payload))
            ]

        ids = self._matched_ids()
        if ids is None:  # pragma: no cover - _has_python_ops 已覆盖
            return list(self._iter_pairs(self._id_filter()))
        # 只带 limit/offset（无排序）时先切 id，避免把命中集整体物化
        if self._order is None and (self._limit is not None or self._offset):
            start = self._offset
            stop = None if self._limit is None else start + self._limit
            ids = ids[start:stop]
        return list(self._iter_pairs(ids))

    def _ordered(self, pairs: List[Tuple[int, Dict[str, Any]]]
                 ) -> List[Tuple[int, Dict[str, Any]]]:
        if self._order is not None:
            path, desc = self._order
            pairs = sorted(
                pairs,
                key=lambda item: _sort_key(
                    item[0] if path == ("_id",) else self._extract(item[1], path)[1]),
                reverse=desc)
        if self._offset:
            pairs = pairs[self._offset:]
        if self._limit is not None:
            pairs = pairs[: self._limit]
        return pairs

    @staticmethod
    def _with_id(doc_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = dict(payload)
        data.pop("_id", None)          # 文档内自带的 _id 以引擎 id 为准
        document: Dict[str, Any] = {"_id": doc_id}
        document.update(data)
        return document

    # ------------------------------------------------------------------ #
    # 读取终端
    # ------------------------------------------------------------------ #
    def select(self) -> Collection:
        """执行查询，返回文档列表（每个文档带 ``_id``）。"""
        pairs = self._ordered(self._fetch_pairs())
        return self._finish(Collection([self._with_id(i, d) for i, d in pairs]))

    def find(self, pk: Optional[Any] = None) -> Optional[Dict[str, Any]]:
        """取单条文档：给 ``pk`` 按 ``_id`` 查，否则取当前条件的第一条。"""
        if pk is not None:
            self.where("_id", pk)
        self.limit(1)
        found = self.select()
        return found[0] if found else None

    def value(self, path: str, default: Any = None) -> Any:
        """取第一条文档中 ``path`` 的值。"""
        document = self.find()
        if document is None:
            return default
        found, actual = self._extract(document, self._segments(path))
        return actual if found else default

    def column(self, path: str) -> List[Any]:
        """取所有命中文档中 ``path`` 的值（缺失为 None）。"""
        segments = self._segments(path)
        return [self._extract(doc, segments)[1] for doc in self.select()]

    def count(self) -> int:
        """命中条数（忽略 limit / offset）。"""
        core = self._core()
        if not self._conds:
            return self._finish(core.count())
        if not self._has_python_ops():
            ids = self._matched_ids()
            if ids is not None:
                return self._finish(len(ids))
        total = 0
        for doc_id, payload in self._iter_pairs(self._id_filter()):
            if self._py_match(self._with_id(doc_id, payload)):
                total += 1
        return self._finish(total)

    def distinct(self, path: str) -> List[Any]:
        """``path`` 的去重取值（按首次出现顺序；None 也算一个值）。"""
        segments = self._segments(path)
        seen: List[Any] = []
        for document in self.select():
            found, actual = self._extract(document, segments)
            value = actual if found else None
            if not any(_values_equal(value, item) for item in seen):
                seen.append(value)
        return seen

    def group_counts(self, path: str) -> List[Dict[str, Any]]:
        """按 ``path`` 取值分组计数，按 count 降序返回。"""
        segments = self._segments(path)
        buckets: List[List[Any]] = []      # [[值, 计数], ...]
        for document in self.select():
            found, actual = self._extract(document, segments)
            value = actual if found else None
            for bucket in buckets:
                if _values_equal(bucket[0], value):
                    bucket[1] += 1
                    break
            else:
                buckets.append([value, 1])
        buckets.sort(key=lambda item: item[1], reverse=True)
        return [{"value": value, "count": total} for value, total in buckets]

    # ------------------------------------------------------------------ #
    # 写入终端
    # ------------------------------------------------------------------ #
    @staticmethod
    def _clean(doc: Any) -> Dict[str, Any]:
        if not isinstance(doc, dict):
            raise QueryError(f"文档必须是 dict，收到: {type(doc).__name__}")
        if "_id" in doc:
            raise QueryError(
                "fastnosql 的文档 id 由引擎分配，不接受显式 _id；"
                "如需保留业务主键请放到普通字段（如 'key'）并建索引")
        return dict(doc)

    def _write_targets(self) -> Optional[List[int]]:
        """写操作的目标 id；``None`` 表示"全表"（仅 .all() 允许）。"""
        if not self._conds:
            if not self._allow_all:
                raise QueryError(
                    "update / delete 需要 where 条件；确需全表操作请先调用 .all()")
            return None
        ids = self._matched_ids()
        if ids is not None:
            return ids
        targets: List[int] = []
        for doc_id, payload in self._iter_pairs(self._id_filter()):
            if self._py_match(self._with_id(doc_id, payload)):
                targets.append(doc_id)
        return targets

    def insert(self, doc: Dict[str, Any]) -> int:
        """插入一条文档，返回引擎分配的 ``_id``。"""
        clean = self._clean(doc)
        try:
            doc_id = self._core().insert(clean)
        except Exception as exc:  # noqa: BLE001 - 统一翻译后再抛
            raise translate_fastnosql_error(exc) from exc
        return self._finish(doc_id)

    def insert_all(self, docs: Sequence[Dict[str, Any]]) -> int:
        """批量插入，返回插入条数（一次批量落盘）。"""
        batch = [self._clean(doc) for doc in docs]
        if not batch:
            return self._finish(0)
        try:
            self._core().insert_multiple(batch)
        except Exception as exc:  # noqa: BLE001 - 统一翻译后再抛
            raise translate_fastnosql_error(exc) from exc
        return self._finish(len(batch))

    def update(self, changes: Dict[str, Any]) -> int:
        """顶层浅合并更新，返回改动条数。

        与引擎一致：只覆盖出现的字段，未出现的字段保留；要整文档替换请
        ``delete`` 后重插。
        """
        if not isinstance(changes, dict) or not changes:
            raise QueryError("update 需要非空 dict")
        if "_id" in changes:
            raise QueryError("_id 不可修改")
        targets = self._write_targets()
        core = self._core()
        if targets is None:
            return self._finish(core.update(dict(changes)))
        if not targets:
            return self._finish(0)
        return self._finish(core.update(dict(changes), doc_ids=targets))

    def update_path(self, mapping: Dict[str, Any], ifnull: Any = None) -> int:
        """按路径更新，返回改动条数。

        顶层键走引擎的浅合并（一条批量写）；嵌套路径（``"profile.city"``）
        引擎本身不支持，这里按文档读改写：逐条读取目标文档、改完再用顶层键
        覆盖写回。因此**嵌套路径的代价随命中条数线性增长**，大批量场景请
        先用 ``where`` 收窄，或把常用嵌套字段提升为顶层字段。

        ``ifnull`` 仅为与文档集合签名兼容，此处忽略。
        """
        if not isinstance(mapping, dict) or not mapping:
            raise QueryError("update_path 需要 {路径: 值} 字典且不能为空")
        top: Dict[str, Any] = {}
        nested: List[Tuple[Tuple[str, ...], Any]] = []
        for key, value in mapping.items():
            segments = self._segments(key)
            if len(segments) == 1:
                top[segments[0]] = value
            else:
                nested.append((segments, value))
        if not nested:
            return self.update(top)

        targets = self._write_targets()
        core = self._core()
        if targets is None:
            targets = core.all_ids()
        if not targets:
            return self._finish(0)

        changed = 0
        for doc_id in targets:
            document = core.get(doc_id=doc_id)
            if document is None:
                continue
            patch: Dict[str, Any] = dict(top)
            updated = dict(document)
            for segments, value in nested:
                _set_path(updated, segments, value)
                _set_path(patch, segments, value)
            core.update(patch, doc_ids=[doc_id])
            changed += 1
        return self._finish(changed)

    def patch(self, partial: Dict[str, Any]) -> int:
        """fastnosql 不提供 RFC 7396 合并语义（``null`` 删除键无法表达）。"""
        raise UnsupportedOperation(
            "fastnosql 集合不支持 patch()（null 表示删除键的语义无法下推）；"
            "请用 update() 做浅合并，删除字段请 delete 后重插")

    def delete(self, pk: Optional[Any] = None) -> int:
        """删除文档，返回删除条数；给 ``pk`` 时按 ``_id`` 删。"""
        if pk is not None:
            self.where("_id", pk)
        targets = self._write_targets()
        core = self._core()
        removed = core.remove() if targets is None else core.remove(doc_ids=targets)
        return self._finish(len(removed))

    # ------------------------------------------------------------------ #
    # 索引与维护
    # ------------------------------------------------------------------ #
    def ensure_index(self, path: str, unique: bool = False,
                     name: Optional[str] = None) -> "FastNoSQLCollection":
        """为路径建索引（幂等）。

        fastnosql 的索引是排序索引，等值与范围查询共用同一结构；不支持
        唯一约束（``unique=True`` 会抛 :class:`UnsupportedOperation`）。
        """
        if unique:
            raise UnsupportedOperation(
                "fastnosql 的索引不支持唯一约束；需要唯一性请在应用层用"
                "（先 where(...).count() 再 insert）或改用关系型驱动")
        if name is not None:
            raise UnsupportedOperation(
                "fastnosql 的索引按字段路径命名，不支持自定义索引名")
        segments = self._segments(path)
        if segments == ("_id",):
            return self            # 主键天然唯一且有序，无需索引
        self._core().create_index(".".join(segments))
        return self

    def drop_index(self, path: str) -> "FastNoSQLCollection":
        segments = self._segments(path)
        if segments != ("_id",):
            self._core().drop_index(".".join(segments))
        return self

    def indexes(self) -> List[str]:
        """当前集合的索引路径列表。"""
        return [index.path for index in self._core().indexes()]

    def stats(self) -> Dict[str, Any]:
        """引擎统计（表数 / 文档数 / 日志字节 / sync）。"""
        return self._driver.stats()

    def flush(self) -> None:
        """把缓冲写入落盘（``sync="off"`` 时也不 fsync）。"""
        self._driver.flush()

    def compact(self) -> None:
        """重写日志，只保留存活文档。"""
        self._driver.compact()

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<FastNoSQLCollection {self.table_name!r}>"

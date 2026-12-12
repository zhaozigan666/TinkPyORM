# -*- coding: utf-8 -*-
"""fastnosql 驱动与集合层测试。

覆盖：驱动注册与配置校验、集合 CRUD、服务端/Python 侧算子、排序分页、
索引、两种存储模式、_id 条件、以及与 SQL/文档集合入口的隔离。
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tinkpyorm import Db
from tinkpyorm.drivers import available_drivers, get_driver
from tinkpyorm.drivers.base import UnsupportedOperation
from tinkpyorm.exceptions import InvalidArgumentException, QueryError


def restore_globals(prefix: str) -> None:
    """还原 Db 的全局状态（默认连接 / 表前缀），避免污染后续测试模块。"""
    from tinkpyorm import connection as _connection

    Db.close()
    Db._prefix = prefix
    _connection._default_connection = None


class DriverTestCase(unittest.TestCase):
    """驱动注册、配置校验与连接生命周期。"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tinkpyorm-fns-driver-")
        self.path = os.path.join(self.dir, "app.db")
        self._prefix_before = Db._prefix

    def tearDown(self):
        restore_globals(self._prefix_before)
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_driver_is_registered(self):
        self.assertIn("fastnosql", available_drivers())
        self.assertEqual(get_driver("fastnosql").name, "fastnosql")

    def test_type_is_accepted_by_config(self):
        conn = Db.config({"type": "fastnosql", "database": self.path})
        self.assertEqual(conn.config.type, "fastnosql")
        self.assertFalse(conn.driver.is_connected())

    def test_memory_path_is_rejected(self):
        with self.assertRaises(InvalidArgumentException) as ctx:
            Db.config({"type": "fastnosql", "database": ":memory:"})
        self.assertIn("文件路径", str(ctx.exception))

    def test_missing_path_is_rejected(self):
        with self.assertRaises(InvalidArgumentException):
            Db.config({"type": "fastnosql"})

    def test_invalid_options_are_rejected(self):
        for options in ({"sync": "fast"}, {"mode": "mmap"},
                        {"max_docs": 0}, {"max_docs": "many"}, {"syncc": "batch"}):
            with self.assertRaises(InvalidArgumentException, msg=str(options)):
                Db.config({"type": "fastnosql", "database": self.path,
                           "options": options})

    def test_connection_lifecycle(self):
        conn = Db.config({"type": "fastnosql", "database": self.path})
        driver = conn.driver
        self.assertTrue(driver.ping())
        self.assertTrue(driver.is_connected())
        driver.close()
        self.assertFalse(driver.is_connected())
        self.assertTrue(driver.ping())          # 重新连上

    def test_raw_connection_exposes_engine(self):
        conn = Db.config({"type": "fastnosql", "database": self.path})
        raw = conn.driver.raw_connection
        self.assertTrue(hasattr(raw, "table"))
        raw.table("raw").insert({"n": 1})
        self.assertEqual(raw.table("raw").count(), 1)

    def test_settings_and_repr(self):
        conn = Db.config({"type": "fastnosql", "database": self.path,
                          "options": {"sync": "off", "mode": "disk"}})
        settings = conn.driver.settings
        self.assertEqual(settings["mode"], "disk")
        self.assertEqual(settings["sync"], "off")
        self.assertTrue(settings["path"].endswith("app.db"))
        self.assertIn("fastnosql", repr(conn.driver).lower())

    def test_sql_and_other_entrypoints_fail_fast(self):
        Db.config({"type": "fastnosql", "database": self.path})
        with self.assertRaises(UnsupportedOperation):
            Db.table("users").select()
        with self.assertRaises(UnsupportedOperation):
            Db.collection("users")
        with self.assertRaises(UnsupportedOperation):
            Db.mongo("users")
        with self.assertRaises(UnsupportedOperation):
            Db.redis()

    def test_fastnosql_entrypoint_requires_fastnosql_driver(self):
        Db.config({"database": os.path.join(self.dir, "sqlite.db")})
        with self.assertRaises(UnsupportedOperation):
            Db.fastnosql("users")

    def test_locked_file_surfaces_as_connection_error(self):
        Db.config({"type": "fastnosql", "database": self.path})
        Db.fastnosql("users").insert({"n": 1})
        from fastnosql import Database
        with self.assertRaises(RuntimeError):
            Database(self.path)
        # 走驱动时翻译成项目异常
        Db.config({"type": "fastnosql", "database": self.path}, name="second")
        with self.assertRaises(QueryError):
            Db.get_connection("second").driver.connect()


class CollectionTestCase(unittest.TestCase):
    """集合读写与查询行为。"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tinkpyorm-fns-")
        self.path = os.path.join(self.dir, "app.db")
        self._prefix_before = Db._prefix
        Db.config({"type": "fastnosql", "database": self.path})
        self.users = Db.fastnosql("users")

    def tearDown(self):
        restore_globals(self._prefix_before)
        shutil.rmtree(self.dir, ignore_errors=True)

    def _seed(self):
        self.users.insert({"name": "ada", "age": 36, "tags": ["math", "code"],
                           "profile": {"city": "北京"}})
        self.users.insert({"name": "bob", "age": 17, "tags": ["code"],
                           "profile": {"city": "上海"}})
        self.users.insert({"name": "cy", "age": 55, "tags": []})
        self.users.insert({"name": "dee"})

    # -- 基础写入 -- #
    def test_insert_and_find(self):
        self._seed()
        self.assertEqual(self.users.count(), 4)
        self.assertEqual(self.users.find(1)["name"], "ada")
        self.assertEqual(self.users.find()["_id"], 1)
        self.assertIsNone(self.users.find(99))

    def test_insert_all_returns_count(self):
        self.assertEqual(self.users.insert_all([{"n": 1}, {"n": 2}]), 2)
        self.assertEqual(self.users.insert_all([]), 0)
        self.assertEqual(self.users.count(), 2)

    def test_insert_rejects_explicit_id(self):
        with self.assertRaises(QueryError):
            self.users.insert({"_id": 7, "name": "x"})

    def test_insert_rejects_non_dict(self):
        with self.assertRaises(QueryError):
            self.users.insert(["not", "a", "dict"])

    def test_select_returns_id_first(self):
        self._seed()
        doc = self.users.find(1)
        self.assertEqual(list(doc)[0], "_id")
        self.assertEqual(doc["_id"], 1)

    def test_update_is_shallow_merge(self):
        self._seed()
        self.assertEqual(self.users.where("name", "ada").update({"age": 37}), 1)
        doc = self.users.find(1)
        self.assertEqual(doc["age"], 37)
        self.assertEqual(doc["tags"], ["math", "code"])   # 未提及字段保留

    def test_update_requires_condition(self):
        self._seed()
        with self.assertRaises(QueryError):
            self.users.update({"flag": 1})
        self.assertEqual(self.users.all().update({"flag": 1}), 4)
        self.assertEqual(self.users.where("flag", 1).count(), 4)

    def test_update_path_accepts_dotted_path(self):
        self._seed()
        self.assertEqual(self.users.where("name", "ada")
                         .update_path({"profile.city": "深圳"}), 1)
        self.assertEqual(self.users.find(1)["profile"], {"city": "深圳"})

    def test_delete_by_condition_and_pk(self):
        self._seed()
        self.assertEqual(self.users.where("age", "<", 18).delete(), 1)
        self.assertEqual(self.users.delete(3), 1)
        self.assertEqual(self.users.count(), 2)
        self.assertEqual([d["name"] for d in self.users.select()], ["ada", "dee"])

    def test_delete_requires_condition(self):
        self._seed()
        with self.assertRaises(QueryError):
            self.users.delete()
        self.assertEqual(self.users.all().delete(), 4)

    def test_value_and_column(self):
        self._seed()
        self.assertEqual(self.users.where("name", "ada").value("profile.city"), "北京")
        self.assertEqual(self.users.where("name", "missing").value("x", "?"), "?")
        self.assertEqual(
            self.users.where("age", ">=", 18).column("name"), ["ada", "cy"])

    def test_count_ignores_limit(self):
        self._seed()
        self.assertEqual(self.users.where("age", ">=", 18).limit(1).count(), 2)

    def test_distinct_and_group_counts(self):
        self.users.insert_all([{"k": "a"}, {"k": "a"}, {"k": "b"}, {"k": "c"}])
        self.assertEqual(self.users.distinct("k"), ["a", "b", "c"])
        groups = self.users.group_counts("k")
        self.assertEqual(groups[0], {"value": "a", "count": 2})

    def test_patch_is_unsupported(self):
        with self.assertRaises(UnsupportedOperation):
            self.users.where("name", "ada").patch({"a": None})

    # -- 服务端算子 -- #
    def test_comparison_operators(self):
        self._seed()
        self.assertEqual([d["name"] for d in self.users.where("age", ">", 17).select()],
                         ["ada", "cy"])
        self.assertEqual([d["name"] for d in self.users.where("age", ">=", 17).select()],
                         ["ada", "bob", "cy"])
        self.assertEqual([d["name"] for d in self.users.where("age", "<", 55).select()],
                         ["ada", "bob"])
        self.assertEqual(self.users.where("age", "<=", 36).count(), 2)
        self.assertEqual(self.users.where("name", "=", "ada").count(), 1)
        self.assertEqual(self.users.where("name", "!=", "ada").count(), 3)

    def test_missing_field_is_not_negated_match(self):
        """SQL 语义：缺失字段不命中 != / not in（与引擎原生 $ne 不同）。"""
        self._seed()
        names = [d["name"] for d in self.users.where("age", "!=", 36).select()]
        self.assertEqual(names, ["bob", "cy"])           # dee 无 age，不被命中
        self.assertEqual(self.users.where("age", "not in", [36]).count(), 2)

    def test_in_not_in_between(self):
        self._seed()
        self.assertEqual(self.users.where("name", "in", ["ada", "cy"]).count(), 2)
        self.assertEqual(self.users.where("age", "in", [17]).count(), 1)
        self.assertEqual(self.users.where("age", "between", (18, 40)).count(), 1)
        self.assertEqual(self.users.where("age", "not between", (18, 40)).count(), 2)
        self.assertEqual(self.users.where("age", "in", []).count(), 0)

    def test_exists_and_null(self):
        self._seed()
        self.assertEqual(self.users.where("age", "exists").count(), 3)
        self.assertEqual(self.users.where("age", "not exists").count(), 1)
        self.assertEqual(self.users.where("age", "is null").count(), 1)
        self.assertEqual(self.users.where("age", "not null").count(), 3)
        self.users.insert({"name": "eve", "age": None})
        self.assertEqual(self.users.where("age", "is null").count(), 2)

    def test_where_none_means_is_null(self):
        self._seed()
        self.assertEqual(self.users.where("age", None).count(), 1)
        self.assertEqual(self.users.where("age", "!=", None).count(), 3)

    def test_dotted_path_conditions(self):
        self._seed()
        self.assertEqual(self.users.where("profile.city", "北京").count(), 1)
        self.assertEqual(self.users.where("profile.city", "exists").count(), 2)

    def test_dict_and_list_shortcuts(self):
        self._seed()
        self.assertEqual(self.users.where({"name": "ada", "age": 36}).count(), 1)
        self.assertEqual(self.users.where("tags", []).count(), 0)
        self.assertEqual(self.users.where("name", ["ada", "bob"]).count(), 2)
        self.assertEqual(self.users.where_or("name", "ada")
                         .where_or("name", "bob").count(), 2)

    def test_invalid_operator_and_path(self):
        with self.assertRaises(QueryError):
            self.users.where("age", "~~", 1)
        with self.assertRaises(InvalidArgumentException):
            self.users.where("profile..city", 1)
        with self.assertRaises(InvalidArgumentException):
            self.users.where("a[b]", 1)
        with self.assertRaises(QueryError):
            self.users.where("age")

    # -- Python 侧算子 -- #
    def test_like_is_case_insensitive(self):
        self._seed()
        self.assertEqual([d["name"] for d in self.users.where("name", "like", "A%").select()],
                         ["ada"])
        self.assertEqual(self.users.where("name", "like", "_ob").count(), 1)
        self.assertEqual(self.users.where("name", "not like", "%a").count(), 3)

    def test_contains_on_array_and_string(self):
        self._seed()
        self.assertEqual([d["name"] for d in self.users.where("tags", "contains", "code").select()],
                         ["ada", "bob"])
        self.assertEqual(self.users.where("tags", "not contains", "code").count(), 1)
        self.assertEqual(self.users.where("name", "contains", "d").count(), 2)

    def test_python_ops_combine_with_server_ops(self):
        self._seed()
        self.assertEqual(
            self.users.where("age", ">", 18).where("name", "like", "a%").count(), 1)

    # -- 排序 / 分页 -- #
    def test_order_and_pagination(self):
        self._seed()
        # NULL 按最小值处理（与 SQLite 一致）：asc 在前、desc 在后
        self.assertEqual([d["name"] for d in self.users.order("age").select()],
                         ["dee", "bob", "ada", "cy"])
        self.assertEqual([d["name"] for d in self.users.order("age", "desc").select()],
                         ["cy", "ada", "bob", "dee"])
        self.assertEqual([d["name"] for d in self.users.limit(2).select()], ["ada", "bob"])
        self.assertEqual([d["name"] for d in self.users.limit(2, 1).select()],
                         ["bob", "cy"])
        self.assertEqual([d["name"] for d in self.users.page(2, 2).select()],
                         ["cy", "dee"])
        self.assertEqual([d["_id"] for d in self.users.order("_id", "desc").limit(2).select()],
                         [4, 3])

    def test_order_by_nested_path(self):
        self._seed()
        # 无 profile 的文档按 NULL 最小值排前；"上海"(U+4E0A) < "北京"(U+5317)
        self.assertEqual([d["name"] for d in self.users.order("profile.city").select()],
                         ["cy", "dee", "bob", "ada"])

    def test_limit_validation(self):
        for kwargs in ({"length": -1}, {"length": "2"}):
            with self.assertRaises(InvalidArgumentException):
                self.users.limit(**kwargs)
        with self.assertRaises(InvalidArgumentException):
            self.users.page(0)

    # -- 索引 -- #
    def test_index_keeps_results_and_lists(self):
        self._seed()
        before = [d["_id"] for d in self.users.where("age", ">", 18).select()]
        self.users.ensure_index("age")
        self.assertIn("age", self.users.indexes())
        after = [d["_id"] for d in self.users.where("age", ">", 18).select()]
        self.assertEqual(before, after)
        self.users.drop_index("age")
        self.assertEqual(self.users.indexes(), [])

    def test_nested_path_index(self):
        self._seed()
        self.users.ensure_index("profile.city")
        self.assertIn("profile.city", self.users.indexes())
        self.assertEqual(self.users.where("profile.city", "上海").count(), 1)

    def test_unique_index_is_unsupported(self):
        with self.assertRaises(UnsupportedOperation):
            self.users.ensure_index("age", unique=True)
        with self.assertRaises(UnsupportedOperation):
            self.users.ensure_index("age", name="idx_age")

    # -- _id 条件 -- #
    def test_id_conditions(self):
        self._seed()
        self.assertEqual(self.users.where("_id", 2).count(), 1)
        self.assertEqual(self.users.where("_id", "in", [1, 3]).count(), 2)
        self.assertEqual([d["_id"] for d in self.users.where("_id", ">", 2).select()],
                         [3, 4])
        self.assertEqual(self.users.where("_id", "between", (2, 3)).count(), 2)
        self.assertEqual(self.users.where("_id", 99).count(), 0)

    def test_id_or_combination_is_rejected(self):
        with self.assertRaises(QueryError):
            self.users.where("_id", 1).where_or("_id", 2).count()

    def test_id_condition_combines_with_doc_condition(self):
        self._seed()
        self.assertEqual(self.users.where("_id", "in", [1, 2])
                         .where("age", ">", 18).count(), 1)

    def test_invalid_id_value(self):
        with self.assertRaises(InvalidArgumentException):
            self.users.where("_id", "abc").count()

    def test_id_accepts_integer_float_and_numeric_string(self):
        """与 SQLite 文档集合同宽：1.0 / '1' 都能命中 id 1。"""
        self._seed()
        for value in (1, 1.0, "1", " 1 "):
            with self.subTest(value=value):
                self.assertEqual(self.users.where("_id", value).count(), 1)
        self.assertEqual(self.users.find(2)["name"], "bob")

    def test_id_out_of_range_returns_empty_not_error(self):
        """引擎 id 是无符号整数：0 / 负数只是不存在，不该抛错。"""
        self._seed()
        self.assertEqual(self.users.where("_id", 0).count(), 0)
        self.assertEqual(self.users.where("_id", -1).count(), 0)
        self.assertIsNone(self.users.find(-1))
        self.assertEqual(self.users.where("_id", "in", [-1, 2]).count(), 1)

    def test_invalid_id_does_not_poison_the_collection(self):
        """非法 _id 条件不能留在对象上，否则后续查询会带着它重放。"""
        self._seed()
        with self.assertRaises(InvalidArgumentException):
            self.users.where("_id", 1.5)
        with self.assertRaises(InvalidArgumentException):
            self.users.where("_id", True)
        # 对象应保持干净：全表计数与普通查询都正常
        self.assertEqual(self.users.count(), 4)
        self.assertEqual(self.users.where("age", ">", 18).count(), 2)


class PersistenceTestCase(unittest.TestCase):
    """重开、存储模式与容量上限。"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tinkpyorm-fns-persist-")
        self.path = os.path.join(self.dir, "app.db")
        self._prefix_before = Db._prefix

    def tearDown(self):
        restore_globals(self._prefix_before)
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_reopen_keeps_documents_and_indexes(self):
        Db.config({"type": "fastnosql", "database": self.path})
        users = Db.fastnosql("users")
        users.insert_all([{"n": i} for i in range(10)])
        users.ensure_index("n")
        Db.close()

        Db.config({"type": "fastnosql", "database": self.path})
        users = Db.fastnosql("users")
        self.assertEqual(users.count(), 10)
        self.assertIn("n", users.indexes())
        self.assertEqual(users.where("n", ">=", 8).count(), 2)
        self.assertEqual(users.insert({"n": 10}), 11)

    def test_disk_mode_full_cycle(self):
        Db.config({"type": "fastnosql", "database": self.path,
                   "options": {"mode": "disk"}})
        users = Db.fastnosql("users")
        users.insert_all([{"n": i} for i in range(50)])
        self.assertEqual(users.count(), 50)
        self.assertEqual(users.where("n", "between", (10, 19)).count(), 10)
        self.assertEqual(users.find(1)["n"], 0)
        users.where("n", "<", 10).update({"low": True})
        self.assertEqual(users.where("low", True).count(), 10)
        users.where("n", "<", 10).delete()
        self.assertEqual(users.count(), 40)
        users.ensure_index("n")
        self.assertEqual(users.where("n", ">=", 45).count(), 5)

    def test_max_docs_surfaces_memory_error(self):
        Db.config({"type": "fastnosql", "database": self.path,
                   "options": {"max_docs": 3}})
        users = Db.fastnosql("users")
        users.insert_all([{"n": 1}, {"n": 2}])
        with self.assertRaises(MemoryError):
            users.insert_all([{"n": 3}, {"n": 4}])
        self.assertEqual(users.count(), 2)

    def test_prefix_is_applied_to_table_name(self):
        Db.config({"type": "fastnosql", "database": self.path, "prefix": "app_"})
        users = Db.fastnosql("users")
        users.insert({"n": 1})
        self.assertEqual(users.table_name, "app_users")
        raw = Db.get_connection().driver.raw_connection
        self.assertIn("app_users", raw.tables())


if __name__ == "__main__":
    unittest.main(verbosity=2)

# fastnosql 支持（v0.14.0）

TinkPyORM 的 fastnosql 数据访问层：连接配置 + 集合链式读写 + 算子两路执行
+ 两种存储模式（memory / disk）。

> 与 SQL 侧的关系：fastnosql 是**嵌入式文档库**，不套用 `Query` / `Builder`
> / `Model`（它们绑定 SQL 语义）。fastnosql 侧只有两层：
> 驱动层 `tinkpyorm/drivers/fastnosql.py`（连接 / 配置校验 / 异常归口）+
> 服务层 `tinkpyorm/fastnosql.py`（`FastNoSQLCollection`，集合访问）。

---

## 1. 安装与连接

fastnosql 是**可选依赖**，SQLite 路径仍然零依赖。

**Windows（x86-64）装完即用**：pip 会优先选 `tinkpyorm-0.14.1-py3-none-win_amd64.whl`，
它已经把 fastnosql 的二进制打进包里，无需任何额外安装。

**其他平台**：pip 拿到的是纯 Python 的 `py3-none-any` wheel，需自行安装 fastnosql
（尚未发布 PyPI，只能装本地 wheel）：

```bash
pip install /path/to/fastnosql-0.1.0-cp39-abi3-win_amd64.whl
pip install "tinkpyorm[fastnosql]" --no-deps
```

wheel 是 `abi3`（一条覆盖 Python 3.9–3.15），装它不需要 Rust 工具链；
构建方法见 [fastnosql 仓库](https://github.com/zhaozigan666/fastnosql) 的“安装与构建”。

**加载顺序**：先用你自己装的 `fastnosql`，没有才回退到包内副本（`tinkpyorm._vendor`）。
所以想升级 fastnosql 时直接 `pip install` 新版本即可，不会被包内旧副本盖住。

```python
from tinkpyorm import Db

Db.config({
    "type": "fastnosql",
    "database": "data/app.db",        # 单文件库路径（必须；没有 :memory:）
    "prefix": "app_",                 # 可选：表前缀，与其他驱动一致
    "options": {"sync": "batch", "mode": "memory"},
})
```

`database` 必须是文件路径：fastnosql 没有 SQLite 的 `:memory:` 语义，
传 `":memory:"` 或漏传会在 `Db.config()` 阶段直接报错。

| option | 取值 | 说明 |
|---|---|---|
| `sync` | `always` / `batch`（默认） / `off` | 持久化强度：每条写 fsync / 每 8 MiB 或 flush-close 时 fsync / 不 fsync |
| `mode` | `memory`（默认） / `disk` | 文档驻留内存 / 按需从日志解码 |
| `max_docs` | 正整数 | 文档总数上限，超限写入抛 `MemoryError` |

未列出的 option 一律报错（避免拼错后静默忽略）。

### 两种存储模式怎么选

| | `memory` | `disk` |
|---|---|---|
| 每文档常驻内存 | ≈500 B | ≈60–110 B |
| 打开数据库 | 解析全部文档 | 只做 CRC 校验，**不解码** |
| 全表扫描 | 快（内存遍历） | 慢约 30 倍（逐条解码） |
| 索引查询 | 快 | 略慢（多一次解码） |
| 适用 | 数据装得进内存、要扫描延迟 | 内存受限设备、以索引查询为主 |

两种模式写出的文件格式完全相同，可互开。5 万文档实测：memory 25.1 MB /
全表扫描 11.7 ms / 重开 246 ms；disk 5.0 MB / 368 ms / **35 ms**
（数据来源：fastnosql 仓库 `bench/modes.py`）。

---

## 2. 集合读写

```python
users = Db.fastnosql("users")

users.insert({"name": "张三", "age": 25, "tags": ["vip"]})     # -> _id
users.insert_all([{"name": "李四", "age": 17}, {"name": "王五", "age": 40}])

users.where("age", ">=", 18).order("age", "desc").limit(10).select()
users.where("tags", "contains", "vip").column("name")
users.where("_id", 1).update({"age": 26})
users.where("age", "<", 18).delete()
```

### 链式方法

| 方法 | 说明 |
|---|---|
| `where(field, op, value)` | AND 条件；`where(field, value)` 省略运算符即等于；值为 list 即 `in`；也接受 `{字段: 值}` 字典 |
| `where_or(...)` | OR 条件，条件之间按书写顺序**左结合** |
| `order(field, "asc"/"desc")` | Python 侧排序（None 按最小值：asc 在前、desc 在后，同 SQLite） |
| `limit(length, offset=None)` / `page(page, rows=20)` | 分页；只带 limit 时"先切 id 再取文档"，不整体物化 |
| `all()` | 允许无条件 `update` / `delete`（默认拒绝，防误操作） |

### 终端方法

| 方法 | 返回 |
|---|---|
| `select()` | `Collection`（元素为带 `_id` 的 dict） |
| `find(pk=None)` | 单条 dict 或 `None`（给 `pk` 按 `_id` 查） |
| `value(path, default=None)` / `column(path)` | 单值 / 值列表（支持 `profile.city` 点路径） |
| `count()` | 命中条数（忽略 limit / offset） |
| `distinct(path)` / `group_counts(path)` | 去重值 / 分组计数 |
| `insert(doc)` / `insert_all(docs)` | `_id` / 插入条数 |
| `update(changes)` / `update_path(mapping)` | 改动条数（**浅合并**语义） |
| `delete(pk=None)` | 删除条数 |
| `ensure_index(path)` / `drop_index(path)` / `indexes()` | 索引维护（幂等） |
| `stats()` / `flush()` / `compact()` | 引擎统计 / 落盘 / 压缩重写 |

---

## 3. 算子：两路执行

**服务端下推**（走 Rust 引擎，可命中索引）：

```
=  !=  <>  >  <  >=  <=  in  not in  between  not between
exists  not exists  is null  is not null  null  not null
```

**Python 侧求值**（无索引可用，整条查询回退扫描）：

```
like  not like        # SQL LIKE：% 任意串、_ 单字符；ASCII 大小写不敏感
contains  not contains  # 数组含该元素，或字符串含该子串
```

因此**热路径尽量只用服务端算子**；`like '%关键词%'` 这类查询在 fastnosql 上
是 O(文档数) 的，数据量大时应改为前缀查询 + 索引，或改用关系型驱动。

### NULL 语义

按 SQL / 文档集合惯例，**缺失字段不等于 null**：

```python
users.where("age", None).count()          # 缺失 或 值为 null
users.where("age", "not null").count()    # 路径存在且不为 null
users.where("age", "!=", 36).count()      # 只统计"有 age 且 ≠36"的文档
users.where("age", "not exists").count()  # 只有缺失 age 的文档
```

引擎原生的 `$ne` 会命中缺失字段，本层在外面加了 `exists` 守卫以对齐 SQL
语义——这也是与直接使用 `fastnosql` 的一个明确差异。

---

## 4. 与 SQLite 文档集合（`Db.collection`）的差异

| 维度 | `Db.collection` | `Db.fastnosql` |
|---|---|---|
| 存储 | SQLite 单表两列 + JSON 列 | fastnosql 单文件追加日志 |
| `_id` | 可显式指定 | **由引擎分配**，传 `_id` 直接报错 |
| 排序/分页 | SQL `ORDER BY` / `LIMIT` | Python 侧执行（`order` 会物化命中集） |
| `update` | 整文档替换 | **浅合并**（未提及字段保留） |
| `update_path` | SQL 内 JSON 路径写入（原子） | 顶层键批量合并；嵌套路径逐条读改写 |
| `patch` | 支持 RFC 7396 | **不支持**（`null` 删除键无法下推） |
| 唯一索引 | 支持 | 不支持（应用层保证） |
| 事务 | SQLite 事务 | 无（单条写入原子） |
| 全文检索 | FTS5 | 不支持 |
| 定长 schema | `schema()` 校验 | 不支持（纯 schemaless） |
| 多连接同文件 | 允许 | **不允许**（文件锁互斥，第二个连接报 `database is locked`） |
| `distinct` 复合值 | 退化成 JSON 字符串 | 返回原生 dict / list |
| `contains` 对字符串 | 恒不命中 | 子串匹配 |

### 两处最容易踩的语义反转

**1. `update` 的方向相反。** 同一句 `update({"age": 37})`：

```python
# Db.collection：整文档替换，name / city 被删除
{'_id': 1, 'age': 37}

# Db.fastnosql：浅合并，其余字段保留
{'_id': 1, 'name': 'ada', 'age': 37, 'city': 'SH'}
```

从 SQLite 迁过来时，若代码依赖"替换即清空"，需要显式 `delete` + `insert`。

**2. 链式对象是一次性的（两个驱动都这样）。** 终端方法（`count` / `select` /
`update` / `delete`）执行后会把链式状态复位，所以不要把中间对象存下来复用：

```python
q = users.where("age", ">", 18)
q.count()      # 3
q.count()      # ⚠️ 5 —— 条件已被复位，变成全表
```

需要重复查询就重新写一遍 `users.where(...)`。

---

## 5. 错误与边界

| 场景 | 异常 |
|---|---|
| `:memory:` / 漏传路径 / 未知 option / 非法 `sync`·`mode`·`max_docs` | `InvalidArgumentException`（配置阶段） |
| 文档不是 dict、显式 `_id`、`update` 空字典 | `QueryError` |
| 非法字段路径（`a[b]`）、非法 `_id` 值 | `InvalidArgumentException` |
| 未知运算符 / 缺值 / 一元算子带了值 | `QueryError` |
| `update`/`delete` 未带条件且未 `.all()` | `QueryError` |
| 超过 `max_docs` | `MemoryError`（**原样透出**，便于调用方降级） |
| 文件被其它进程占用 | `QueryError`（驱动把 `RuntimeError` 归口） |
| 文件不可读写 | `ConnectionFailedError` |

`_id` 的取值规则：整数、整数值的 float（`1.0`）、数字字符串（`"1"`）都接受；
`0` 与负数按"不存在"处理（返回空，不报错）；`1.5`、`True` 报
`InvalidArgumentException`。非法值在条件构造期就被拒绝，**不会留在对象上**
影响后续查询。

其它入口在 fastnosql 连接下快速失败：`Db.table()` → `UnsupportedOperation`；
`Db.collection()` / `Db.mongo()` / `Db.redis()` / `Db.fts()` → `UnsupportedOperation`
（构造期即报，不会运行到一半才发现）。

---

## 6. 性能实践

- **给查询字段建索引**：`users.ensure_index("age")`；等值与范围共用排序索引。
- **避免 `like '%x%'`**：它是全表扫描；前缀匹配可改成 `>=`/`<` 的范围查询。
- **`order` + `limit` 有代价**：排序在 Python 侧，命中集越大越慢；先用 `where` 收窄。
- **内存受限用 `mode="disk"`**：常驻内存约 1/8、冷启动快 7–8 倍，代价是全表扫描变慢。
- **大批量写用 `insert_all`**：一次批量落盘，比逐条 `insert` 少很多次系统调用。
- **`sync="off"` + 定期 `flush()`**：SD 卡/慢盘上 fsync 抖动很大（实测单次 6–220 ms）。
- **结果集大用分页**：`select()` 会把命中集变成 Python 对象；`limit` 不带 `order` 时不会整体物化。

---

## 7. 测试

```bash
python test_fastnosql.py                          # 50 项
python -m unittest discover -s . -p "test_*.py"   # 全量 1027 项
```

覆盖：驱动注册与配置校验、连接生命周期、集合 CRUD、两路算子、NULL 语义、
排序分页、索引、两种存储模式、`_id` 条件、容量上限、与其它入口的隔离。

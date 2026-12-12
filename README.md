# TinkPyORM

<div align="center">

**一个用纯 Python 标准库实现的 SQLite ORM，API 设计参考 ThinkPHP 的 think-orm v4.0**

[![Python](https://img.shields.io/badge/Python-3.8%20%7C%203.15-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-0%20(zero)-brightgreen.svg)](#零依赖)
[![Backend](https://img.shields.io/badge/database-SQLite-lightgrey.svg)](https://www.sqlite.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](#许可证)

*链式操作 · 参数绑定 · 关联预载入 · 软删除 · 嵌套事务 —— 零第三方依赖*

</div>

---

## 目录

**本文件**：[简介](#简介) · [特性](#特性) · [零依赖](#零依赖) · [安装](#安装) · [快速开始](#快速开始) · [更新记录](#更新记录) · [致谢与灵感来源](#致谢与灵感来源) · [许可证](#许可证)

**技术文档**：共 32 页 —— 在线版 [GitHub Wiki](https://github.com/zhaozigan666/TinkPyORM/wiki)，或见 [文档导航](#文档导航) / 仓库内 [`wiki/Home.md`](wiki/Home.md)

---

## 简介

`TinkPyORM` 把 **ThinkPHP think-orm v4.0** 那套优雅的链式查询 API 搬到 Python 上来，用 SQLite 作为存储后端。

如果你写过 ThinkPHP，下面这段代码会让你感到熟悉：

```python
# ThinkPHP 写法
Db::name('user')->where('status', 1)->where('age', '>', 18)->order('id', 'desc')->select();

# TinkPyORM 写法
Db.name('user').where('status', 1).where('age', '>', 18).order('id', 'desc').select()
```

**设计目标：**

| 目标 | 说明 |
|---|---|
| **零依赖** | 只用 `sqlite3 / json / datetime / contextlib` 等标准库，`pip install` 都不需要 |
| **API 对齐** | 方法名、链式风格、语义尽量贴近 think-orm，降低跨语言心智负担 |
| **安全第一** | 所有值走 `?` 占位符参数绑定，标识符统一加反引号转义，杜绝 SQL 注入 |
| **Pythonic** | 在对齐 API 的同时保留 Python 习惯：`with_` 而非 `with`（关键字冲突）、列表推导友好、支持上下文管理器 |

> ⚠️ **独立性声明**：本项目是**受 think-orm 设计思想启发的独立实现**，不包含、也不复制任何 ThinkPHP / think-orm 的源代码。所有代码为 Python 原生重写，PHP 与 Python 语言特性差异较大，行为细节以本项目文档为准。

---

## 特性

- **链式查询构造器** —— `table / name / field / where / order / limit / page / join / group / having / union` 全链路
- **丰富的 WHERE 条件** —— 数组条件、闭包、NULL / IN / BETWEEN / LIKE / EXISTS / 字段比较 / 原生 SQL
- **参数绑定与标识符转义** —— 值用 `?` 占位符，表名/字段名用反引号包裹
- **ActiveRecord 模型** —— `create / find / save / delete / destroy`，静态查询 + 实例持久化
- **四种关联** —— `has_one / has_many / belongs_to / belongs_to_many`，支持懒加载、预载入（含嵌套点号）、级联保存
- **软删除** —— 自动过滤，支持 `with_trashed / only_trashed / restore / force_delete`
- **获取器 / 修改器 / 类型转换** —— `get_xxx_attr` / `set_xxx_attr`，JSON / int / float / bool / date / datetime / time 自动互转
- **自动时间戳** —— 可选自动维护 `create_time` / `update_time`
- **查询范围 scope** —— `scope_xxx` 类方法，可像类静态方法一样链式调用
- **模型事件** —— 写入前后 8 个钩子
- **嵌套事务** —— 基于 SAVEPOINT，内层回滚不影响外层
- **结果集与分页** —— `Collection`（`column / where / map / sum / to_json` …）+ `Paginator`
- **camelCase 别名** —— `whereIn` 自动映射到 `where_in`，PHP/JS 开发者上手无阻
- **JSON 字段查询** —— `json()` 结果自动格式化为 Python `dict`；`where_json` 家族支持路径条件（比较 / 存在 / 包含 / 长度 / 类型），`field_json` / `order_json` 提取与排序，写入侧自动序列化；SQL 形态由驱动提供，可扩展至 MySQL / MongoDB / Redis
- **JSON 路径写入** —— `update_json` / `update_json_insert` / `update_json_remove` / `update_json_patch` 在 SQL 内改写嵌套字段，无读改写窗口（并发交错不丢更新），与路径查询对称；`update_json_ops` 在一条语句内按序混合多种操作
- **文档集合（schemaless）** —— `Db.collection(name)` 无需提前建表与声明字段即可存取文档：点路径条件 / 排序、路径级局部更新、RFC 7396 合并补丁、`promote()` 字段提升（VIRTUAL 生成列）、`ensure_index()` 表达式索引、可选 schema 写入校验
- **JSON 自动建表模式** —— `Db.set_config({"json": True})` 后，`Db.table()` / `Db.name()` 遇到不存在的表自动创建（`id` 自增主键），插入 dict 数据缺失字段自动加列（按值推断类型，dict/list 存 JSON 文本），`insert_all` 支持异构行并集补 `None`
- **查询缓存** —— `cache(秒)` TTL 缓存，写操作自动失效；后端可选进程内存或本地文件（落盘持久、多进程共享）
- **全文检索（FTS5）** —— `Db.fts(name)` 建 FTS5 索引：external 模式自动挂增删改触发器，`search()` 支持布尔 / 短语 / 列过滤 / 前缀 / NEAR，`rank()` 按 bm25 加权相关度排序，`highlight()` / `snippet()` 取高亮与摘要；默认 `trigram` 分词中英文兼顾；模型可声明 `__fts__` 后用 `Model.search()` 直接拿模型实例
- **MySQL 5.7 / 8.x / 9.x 方言** —— `Db.config(type="mysql", version="8.0.36", ...)` 指定版本（缺省按 5.7）；按版本启用/禁用 CTE、`SKIP LOCKED`、`JSON_MERGE_PATCH`、upsert 行别名等语法，无等价写法时给出"需要 >= x"的明确报错；JSON 类型词汇跨库归一、`utf8mb4` 显式指定、服务端游标流式读取
- **MongoDB 4.0 – 8.0 数据访问层** —— `Db.mongo("users")` 打开集合：链式 `where` / `order` / `limit` / `field` + 终端 `select` / `insert` / `update` / `delete`，沿用库内既有的操作符词汇（不用 `$` 字典风格）；连接串可来自显式配置、配置中心回调或环境变量；版本能力以服务端实际探测值为准（版本 + 拓扑双门禁）；输入校验与异常归口（重复键 / 连接失败 / 无效 ObjectId 一律转成项目异常）；`ensure_index` / `explain` / `after` 游标分页等性能实践
- **Redis 4.0 – 8.x 键空间** —— `Db.redis("app:")` 打开命名空间：字符串 / 哈希 / 列表 / 集合 / 有序集合全类型 CRUD，键前缀自动补全、`scan_iter` 增量遍历、`pipeline()` 单往返批量执行、`subscribe()` 发布订阅；**可指定 db 序号**（默认 16 个，配置冲突与越界都会明确报错）；`version` 以 `INFO server` 探测值为准并按发布线门禁（6.2 / 7.0 / 7.4 / 8.0 的命令差异），集群形态另做拓扑门禁；`redis.exceptions.*` 全部归口为项目异常；`keys()` 与 `clear()` 有防误删护栏
- **fastnosql 嵌入式文档库** —— `Db.fastnosql("users")` 打开集合：链式 `where` / `order` / `limit` / `page` + 终端 `select` / `find` / `count` / `insert` / `update` / `delete` / `ensure_index`，沿用库内操作符词汇；**算子分两路**——`= != > >= < <= in not in between exists is null` 等下推到 Rust 引擎（可用索引），`like contains` 回退 Python 求值；支持 `mode="memory"` / `mode="disk"` 两种存储模式（后者常驻内存约 1/8、冷启动快 7–8 倍）；单文件、零运行时依赖、`MemoryError` 容量护栏
- **流式读取** —— `chunk()` 分块 / `cursor()` 逐行，大表不爆内存
- **线程安全** —— 连接级可重入锁，多线程共享连接时事务语义正确
- **调试友好** —— SQL 日志、`fetch_sql`、最后一条 SQL 查询

---

## 零依赖

```
Python 3.8–3.15 标准库：sqlite3, json, datetime, contextlib, collections, re, typing, threading
```

**不需要** SQLAlchemy、不需要 Peewee、不需要任何 `pip install`（SQLite 路径）。
MySQL / MongoDB / Redis / fastnosql 驱动是**可选依赖**：`pip install ".[mysql]"` / `pip install ".[mongo]"` / `pip install ".[redis]"` / `pip install ".[fastnosql]"`（或直接 `pip install pymysql` / `pip install pymongo` / `pip install redis` / `pip install fastnosql`）。

> ### fastnosql：Windows 装完即用，其他平台需自装
>
> fastnosql 尚未发布到 PyPI。v0.14.1 起发行物提供两个 wheel，pip 会按平台自动选：
>
> | 你装到的 wheel | fastnosql 状态 |
> |---|---|
> | `tinkpyorm-0.14.1-py3-none-win_amd64.whl`（Windows x86-64） | **已内置**，`type="fastnosql"` 直接可用，不需要任何额外安装 |
> | `tinkpyorm-0.14.1-py3-none-any.whl`（其他平台 / 从源码装） | 未内置，需自装本地 wheel |
>
> 其他平台自装方式：
>
> ```bash
> pip install /path/to/fastnosql-0.1.0-cp39-abi3-win_amd64.whl
> pip install ".[fastnosql]" --no-deps
> ```
>
> 内置的 fastnosql 是 `abi3` 扩展（Python ≥3.9）。**加载顺序是"显式安装优先"**：
> 你自己 `pip install fastnosql` 的版本总会被先用，包内副本只作兜底。
> 构建方法见 [fastnosql 仓库](https://github.com/zhaozigan666/fastnosql)。

**Python 版本支持**（每个版本均跑完整测试套件实测）：

| 版本 | 状态 | 说明 |
|---|---|---|
| 3.8 / 3.9 | ✅ 461 项 + 174 示例通过 | 已 EOL，仅保证兼容、不再跟进修复 |
| 3.10 / 3.11 | ✅ 461 项 + 174 示例通过 | — |
| 3.12 / 3.13 / 3.14 | ✅ 461 项 + 174 示例通过 | — |
| 3.15 | ✅ 3.15.0rc2 全套通过 | 另跑 `-W error::DeprecationWarning` 无告警 |

`pyproject.toml` 声明 `requires-python = ">=3.8"`；新项目建议 3.11 及以上。

**数据库支持**（版本范围即版本门禁，越界直接报错不就近猜测；缺省版本在未配置 `version` 时生效）：

| 数据库 | 支持版本 | 测试覆盖 |
|---|---|---|
| SQLite | Python 内置 `sqlite3`（JSON1 按 3.53 实现） | 全量单测（879 项）+ 174 示例 |
| MySQL | 5.7.x / 8.0.x–8.4.x / 9.x（缺省 5.7） | 47 项离线 + live（需凭据环境变量） |
| MongoDB | 4.0.x / 4.2.x / 4.4.x / 5.0.x / 6.0.x / 7.0.x / 8.x（缺省 4.0） | 118 项离线 + 32 项 live |
| Redis | 4.0.x / 5.0.x / 6.0.x / 6.2.x / 7.0.x / 7.2.x / 7.4.x / 8.x（缺省 7.0） | 136 项离线 + 66 项 live |
| fastnosql | 0.1.x（嵌入式单文件文档库，无服务端；**需本地安装 wheel**） | 53 项离线 |

---

## 安装

无需安装，直接把 `tinkpyorm` 目录复制到你的项目里即可：

```bash
git clone <your-repo-url> TinkPyORM
cp -r TinkPyORM/tinkpyorm /path/to/your/project/
```

或在本目录直接使用：

```python
import sys; sys.path.insert(0, "/path/to/TinkPyORM")
from tinkpyorm import Db, Model
```

v0.9.2 起提供 `pyproject.toml`（零依赖、MIT），也可按标准方式安装：

```bash
pip install .                 # SQLite（零依赖）
pip install ".[mysql]"        # 追加 MySQL 驱动（pymysql）
pip install ".[mongo]"        # 追加 MongoDB 驱动（pymongo）
pip install ".[redis]"        # 追加 Redis 驱动（redis-py）
pip install ".[fastnosql]" --no-deps   # 非 Windows 平台：追加 fastnosql（需先装本地 wheel）
```

从源码构建发行物（会同时产出纯 Python wheel、Windows 自带 fastnosql 的 wheel、
源码包，以及上游 fastnosql 的 wheel 原件）：

```bash
python scripts/build_dist.py
```

---

## 快速开始

```python
from tinkpyorm import Db, Model, Collection

# 1. 配置连接（SQLite 文件路径）
Db.set_config({"database": "app.db"})

# 2. 建表（原生 SQL）
Db.execute("""
    CREATE TABLE IF NOT EXISTS user (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        name    TEXT NOT NULL,
        age     INTEGER DEFAULT 0,
        status  INTEGER DEFAULT 1
    )
""")

# 3. 链式查询
users = Db.name("user").where("status", 1).where("age", ">", 18).order("id", "desc").select()
for u in users:
    print(u["name"], u["age"])

# 4. 定义模型
class User(Model):
    __table__ = "user"
    __timestamps__ = True          # 自动维护 create_time / update_time

# 5. 模型 CRUD
user = User.create({"name": "thinkphp", "age": 20})   # 新增
user.age = 21
user.save()                                            # 更新
found = User.find(user.id)                             # 查询
User.destroy(user.id)                                  # 删除
```

---

## 文档导航

技术细节按主题拆分在 [`wiki/`](wiki/Home.md) 目录下，并同步发布到
[**GitHub Wiki**](https://github.com/zhaozigan666/TinkPyORM/wiki)（带侧边栏导航，在线阅读更方便）：

**入门**

- [01-连接配置](wiki/01-连接配置.md) —— 字典 / 路径 / Connection 三种配置方式、驱动与连接参数
- [26-Collection文档集合](wiki/26-Collection文档集合.md) —— schemaless 文档存储：CRUD、路径条件、字段提升与索引、schema 校验
- [27-JSON自动建表](wiki/27-JSON自动建表.md) —— `json: True` 模式：Db.table/Db.name 自动建表、缺失字段自动加列、类型推断
- [29-MySQL支持](wiki/29-MySQL支持.md) —— MySQL 5.7 / 8.x / 9.x：版本配置、差异矩阵、版本门禁与降级输出
- [30-MongoDB支持](wiki/30-MongoDB支持.md) —— MongoDB 4.0 – 8.0：连接配置、集合增删改查、输入校验、异常归口、索引与分页性能实践
- [31-Redis支持](wiki/31-Redis支持.md) —— Redis 4.0 – 8.x：连接与配置来源、版本/拓扑门禁、五种数据类型、过期与扫描、流水线与发布订阅
- [32-fastnosql支持](wiki/32-fastnosql支持.md) —— 嵌入式文档库：两种存储模式、集合链式 API、服务端/Python 侧算子、与 SQLite 文档集合的差异

**查询**

- [02-查询构造器与条件](wiki/02-查询构造器与条件.md) —— 链式入口、WHERE 条件全景（基础 / 逻辑组合 / 语义化快捷方法）
- [03-聚合分组排序分页](wiki/03-聚合分组排序分页.md) —— count·sum·max、group + having、order、limit 与分页
- [04-JOIN与UNION](wiki/04-JOIN与UNION.md) —— join / inner / left / right、union 与 unionAll
- [05-原生表达式](wiki/05-原生表达式.md) —— raw() 在 WHERE、UPDATE、字段片段中的用法与安全边界
- [28-全文检索](wiki/28-全文检索.md) —— FTS5 全文索引：external/standalone、bm25 相关度、高亮与摘要、中文 trigram 契约
- [16-结果集与分页](wiki/16-结果集与分页.md) —— Collection 行为与 Paginator 分页输出
- [17-camelCase别名](wiki/17-camelCase别名.md) —— 蛇形列名映射为驼峰输出的规则

**写入**

- [06-写入操作](wiki/06-写入操作.md) —— insert / insertAll / save / update / inc / dec / delete 与自动分批
- [07-事务](wiki/07-事务.md) —— 回调模式、上下文模式、嵌套事务与 savepoint
- [11-JSON查询与格式化](wiki/11-JSON查询与格式化.md) —— 对象自动序列化、结果自动解码为 dict、路径条件查询、路径选取与排序
- [12-JSON路径写入](wiki/12-JSON路径写入.md) —— 路径级局部更新、操作列表入口、并发正确性、安全性与多库扩展

**模型**

- [08-模型](wiki/08-模型.md) —— 定义、CRUD、序列化、隐藏字段、批量赋值
- [09-获取器与修改器](wiki/09-获取器与修改器.md) —— 读取时转换与写入时处理
- [10-类型转换](wiki/10-类型转换.md) —— 字段类型自动转换与自定义转换器
- [13-软删除与查询范围](wiki/13-软删除与查询范围.md) —— withTrashed / onlyTrashed、恢复与物理删除、全局 Scope
- [14-模型事件](wiki/14-模型事件.md) —— before / after 各阶段事件的注册与触发
- [15-关联](wiki/15-关联.md) —— 定义关联、懒加载、预载入（解决 N+1）、关联写入、级联保存

**运行与调优**

- [18-调试与SQL日志](wiki/18-调试与SQL日志.md) —— fetchSql、getLastSql、SQL 日志上限与查询分析
- [19-查询缓存](wiki/19-查询缓存.md) —— TTL、自动失效、自定义键与后端替换
- [20-流式读取与多线程](wiki/20-流式读取与多线程.md) —— chunk / cursor 流式读取、连接级 RLock 与多线程要点
- [21-性能实践建议](wiki/21-性能实践建议.md) —— 事务批量写入、索引与实测基准指引

**参考**

- [22-API速查表](wiki/22-API速查表.md) —— Query / Model / Db 方法一览
- [23-与think-orm对照表](wiki/23-与think-orm对照表.md) —— API 与语义迁移对照，标出差异
- [24-注意事项与已知限制](wiki/24-注意事项与已知限制.md) —— 使用前必读的行为约定与限制清单
- [25-开发与测试](wiki/25-开发与测试.md) —— 运行测试、项目结构与开发约定

**设计文档与基准**

- [`docs/json-query.md`](docs/json-query.md) —— JSON 能力的驱动层设计、多库扩展映射与代码骨架
- [`docs/config-and-driver-refactor.md`](docs/config-and-driver-refactor.md) —— 配置层与驱动抽象层的重构设计
- [`PERFORMANCE.md`](PERFORMANCE.md) —— 与原生 sqlite3 的 15 场景实测基准

---

## 更新记录

### v0.14.1

发行物形态：Windows 用户装完 TinkPyORM 即自带 fastnosql。

- 新增 `vendor/` 与 `setup.py` 的 bundle 逻辑：`TINKPYORM_BUNDLE_FASTNOSQL=1` 时把上游 wheel 解包进 `tinkpyorm/_vendor/fastnosql/`，产出 `py3-none-win_amd64` 平台 wheel（含 `_fastnosql.pyd` 与上游 LICENSE）
- 同版本发布两个 wheel，pip 优先选平台标签更具体者：Windows 自动拿到自带版，其他平台回落到 `py3-none-any`
- `tinkpyorm/_vendor/__init__.py`：`load_fastnosql()` 按「显式安装优先」回退到包内副本；纯 Python 版与 Python 3.8 给出可操作的错误提示
- 新增 `scripts/build_dist.py`：一条命令产出 any wheel + 平台 wheel + sdist + 上游 wheel 原件
- 修正 `tinkpyorm.__version__` 长期停留在 `0.13.2`（与 `pyproject.toml` 不一致）
- 新增 `MANIFEST.in`：sdist 携带 `vendor/*.whl`，可从源码复现 bundle 构建

### v0.14.0

fastnosql 嵌入式文档库驱动。

- 新增 `type="fastnosql"` 驱动（`NoSQLDriver` 子类）：只负责连接与配置校验，数据访问由 `tinkpyorm.fastnosql.FastNoSQLCollection` 承担
- `Db.fastnosql(name)` 打开集合：`where / where_or / order / limit / page / all` + `select / find / value / column / count / distinct / group_counts` + `insert / insert_all / update / update_path / delete` + `ensure_index / drop_index / indexes / stats / flush / compact`
- 算子两路执行：比较 / IN / BETWEEN / EXISTS / NULL 下推引擎（可命中索引）；`like` / `contains` 回退 Python 求值并在文档中标注代价
- NULL 语义按 SQL 惯例（缺失字段不命中 `!=` / `not in` / `not between`），与 SQLite 文档集合保持一致
- 配置校验前置：`:memory:`、未知 options、非法 `sync` / `mode` / `max_docs` 在 `Db.config()` 阶段报错；`max_docs` 超限透出 `MemoryError`
- 其它入口（`Db.table` / `Db.collection` / `Db.mongo` / `Db.redis`）在 fastnosql 连接下快速失败并说明原因
- 新增 `test_fastnosql.py`（53 项）与 `wiki/32-fastnosql支持.md`
- `_id` 条件放宽到与 SQLite 文档集合同宽：接受 `1.0`、`"1"`；`0`/负数按不存在处理（原先会让负数 id 一路走到 Rust 侧抛 `OverflowError`）
- `_id` 非法值改为条件构造期拒绝：原先会先落进条件列表，导致后续查询重放脏条件、错误信息串到别的调用上
- 文档补充两处易踩的语义反转：`update` 是浅合并（SQLite 侧是整文档替换）、链式对象一次性

### v0.13.2

导入性能优化、配置凭证脱敏与查询缓存模块拆分。

- `import tinkpyorm` 净导入耗时约 800ms → 436ms：`mongo` / `redis` / `fts` / `document` / `cache` 的公开符号改为 PEP 562 惰性导出；`Config` 移除 `@dataclass`；`tempfile` 导入下沉到文件缓存后端
- `Config.to_dict()` 新增 `mask_secrets` 参数（默认 `True`）：`password` 输出 `"***"`，明文需显式传 `mask_secrets=False`
- 新增 `tinkpyorm/query_cache.py`（`QueryCacheMixin`）：查询缓存的配置解析 / 键生成 / 写入 / 失效自 `Query` 拆出，`Query` 改为混入
- `Driver.quote_identifier` 对合法标识符分支增加实例级备忘录缓存，SQL 生成中的标识符引用成本约 -60%（事务内逐条插入 -9.4%，主键点查 -4.3%）
- 异常捕获收窄：`Model._get_fields` 为 `(OrmError, sqlite3.Error)`；Redis 驱动 db 序号解析为 `(KeyError, TypeError, ValueError)`；MySQL / MongoDB / Redis 驱动的 `parse_version` 探测点为 `InvalidArgumentException`
- 补齐公共方法缺失的类型注解：`Model.fts_index` / `Model.search` / `Model.paginate` / `DocumentCollection.select` / `Relation` 定义方法 / `register_driver`
- 测试：新增 builder / config / versioning / utils 独立单测 67 项（共 **879 项单元测试** + 174 项示例）；`unittest discover` 全量运行 0 失败（98 项 live 测试按凭据跳过）；全局状态卫生约定写入 wiki/25；`test_readme_examples.py` 更名 `check_readme_examples.py`（脚本，discover 不收集）；smoke_test 死代码清理

### v0.13.1

Redis 支持手动指定 db 序号（默认 16 个 db：0–15）。

- `database` 是 **db 序号**，四种写法等价：`database=3` / `options={"db": 3}` / URL 里的 `/3` / 环境变量 `REDIS_DB`
- **配置来源冲突即报错**：`database` 与 `db`（或 URL 的 `/N`）不一致时列出全部来源，不静默取一个——否则改了配置却不生效，排查成本极高
- **越界校验**：连接后由 `CONFIG GET databases` 取服务端真实 db 数，配置序号越界即断开并报出"服务端只配置了 N 个 db（0–N-1）"；握手阶段被服务端拒绝（`DB index is out of range`）也翻译成配置错误而不是泛化的 `QueryError`
- **集群门禁**：集群模式只有 db 0，配置非 0 在连接期即拒绝
- 新增 `driver.db` / `driver.server_databases` / `RedisStore.db()` / `dialect_info()["db"]`，便于确认当前落在哪个 db
- 新增 22 项离线测试（共 136 项）+ 7 项真实服务端测试（共 66 项）；合计 **812 项单元测试 + 174 项示例**

### v0.13.0

Redis 数据访问层。

- 新增 `tinkpyorm/drivers/redis.py`：redis-py 惰性导入、连接串拼装（`redis://` / `rediss://` / `unix://`）、配置来源优先级（**显式 > 配置中心回调 > 环境变量 `REDIS_*` > 默认值**）、超时/连接池/TLS/RESP3 选项
- 新增 `tinkpyorm/redis.py`（`RedisStore`）：命名空间前缀 + 五种数据类型 —— 字符串（含 `set_json`/`get_json`）、哈希（含 7.4 的字段级过期）、列表、集合、有序集合；过期与键管理；`scan_iter` 增量遍历；`pipeline()`（MULTI/EXEC）；`publish`/`subscribe`
- 版本模型与 MongoDB 一致：`INFO server` 探测值为准，显式 `version` 退化为断言；支持 4.0/5.0/6.0/6.2/7.0/7.2/7.4/8.x（缺省 7.0.0），**按发布线精确匹配**；能力矩阵 `REDIS_FEATURES` / `REDIS_REMOVED` + `supports_feature`/`require_feature`
- **版本 + 拓扑双门禁**：集群只有 db 0，`select_db` 与多键无限制能力在 `cluster` 形态下判为不可用（`REDIS_TOPOLOGY_FEATURES`）
- 输入校验：键名/成员名类型、标量值约束（容器明确拒绝并提示 `set_json`）、`nx`/`xx` 互斥、`ex`/`px` 互斥、db 序号必须是整数、流水线未登记命令直接拒绝
- 异常归口：`redis.exceptions.*` 统一翻译（连接/超时/认证 → `ConnectionFailedError`，`DataError` → `InvalidArgumentException`，服务端拒绝 → `QueryError`），**含 `connect()` 里的 PING 与流水线 `execute()`** 两个易漏位置
- 安全护栏：`keys()` 在 db 键数 > 10000 时拒绝执行；`clear()` 拒绝整库模式；未知连接选项不透传
- 新增 `test_redis.py`（136 项离线）+ `test_redis_live.py`（66 项真实服务端集成，凭据仅经 `TINKPYORM_REDIS_TEST_URL` 传入，未设置则整份跳过），在 Redis 8.10.2 上实测通过；合计 **812 项单元测试 + 174 项示例**
- 新增 `wiki/31-Redis支持.md` 与 `docs/redis.md`

### v0.12.0

MongoDB 数据访问层。

- 新增 `tinkpyorm/drivers/mongodb.py`：pymongo 连接、连接串拼装、配置来源优先级（**显式配置 > 配置中心回调 > 环境变量 > 默认值**）、超时与重连选项、写关注（`w` / `j` / `wtimeout`）、`hello` 握手探测服务端版本
- 新增 `tinkpyorm/mongo.py`（`MongoCollection`）：集合级增删改查 —— `insert` / `insert_many` / `insert_many_ordered` / `bulk_write` / `select` / `find_by_id` / `count` / `distinct` / `aggregate` / `update` / `update_many` / `update_raw` / `replace` / `delete` / `delete_many`
- 沿用库内既有的操作符词汇（`where` 用 `>=` / `in` / `between` / `like` / `exists` / `contains` 等，**不用 MongoDB 的 `$` 字典风格**），并提供 `where_raw` / `update_raw` / `aggregate` 三个原生语法逃生舱
- 输入校验：集合名 / 字段名 / 文档结构 / 必填项 / 字段类型 / 运算符 / 分页参数 / 排序方向 / 索引字段描述，违规即抛 `InvalidArgumentException` 或 `QueryError`
- 异常归口：`pymongo` / `bson` 异常统一翻译为项目异常（重复键 → `DuplicateKeyError`、连接失败与认证失败 → `ConnectionFailedError`、无效 ObjectId → `InvalidArgumentException`、其余 → `QueryError`），调用方无需 import 第三方库
- 版本能力：以**实际探测**的服务端版本为准（MongoDB 可廉价探测），显式 `version` 退化为断言（声明高于实际服务端即报错）；新增 `MONGO_FEATURES` / `MONGO_REMOVED` 能力矩阵
- 性能实践：`ensure_index` 复合索引、`explain()` 自查是否命中索引、字段投影、默认 `limit` 上限、`insert_many` 批量写、`$lookup` / `where_in` 避免 N+1、偏移量与游标（keyset）两种分页方案
- 新增 `test_mongo.py`（118 项，离线）+ `test_mongo_live.py`（32 项真实服务端集成测试，凭据经环境变量传入，未设置则整份跳过）；合计 **676 项单元测试 + 174 项示例**通过
- 新增 `wiki/30-MongoDB支持.md`

### v0.11.0

MySQL 5.7 / 8.x / 9.x 方言与版本门禁。

- 新增 `tinkpyorm/drivers/mysql.py`：pymysql 连接、`%s` 占位符、反引号标识符、`information_schema` 元数据、服务端游标流式读取、JSON 方言
- 新增 `version` 一等配置键：`Db.config({"type": "mysql", "version": "8.0.36", ...})` 或 `Db.config(type="mysql", version="8.0", ...)`；缺省按 **5.7** 处理；`Db.config` 为 `Db.set_config` 的别名
- 新增 `tinkpyorm/versioning.py`：版本解析（str/int/float/2~3 元组、忽略 `-` 发行版后缀）与支持范围校验（5.7.x / 8.0–8.4 / 9.x，越界直接报错）
- 新增能力矩阵 `MYSQL_FEATURES` / `MYSQL_REMOVED` 与 `driver.supports_feature()` / `require_feature()` / `features()` / `dialect_info()`；9.0 移除的 `mysql_native_password` 也被建模
- 新增 `Query.cte()`（>= 8.0.1）、`Query.upsert()`（全版本，8.0.19+ 用行别名、更早降级 `VALUES(col)`）；`lock("skip locked"/"nowait")` 增加 >= 8.0.1 门禁
- JSON 方言：`JSON_CONTAINS` 候选值自动 `CAST(%s AS JSON)`；`JSON_TYPE` 用 `CASE` 归一为 SQLite 词汇（`text` / `real` / `true` / `false`）；`JSON_MERGE_PATCH` 门禁 5.7.22
- 修正：Builder 中 13 处硬编码 `?` 占位符改为驱动占位符（MySQL `%s`）；`fetch_sql` 支持渲染 `%s`
- 新增 `test_mysql.py`（47 项，离线 SQL/门禁测试）；合计 **558 项单元测试 + 174 项示例**通过
- 新增 `wiki/29-MySQL支持.md`

### v0.10.0

SQLite FTS5 全文检索。

- 新增 `Db.fts(name)` → `FtsIndex`：建索引、删索引、`rebuild` / `optimize` / `integrity_check` / `info`
- 两种模式：`external`（默认，索引只存词条，原文留主表，自动挂 INSERT/UPDATE/DELETE 三个同步触发器）与 `standalone`（独立 FTS 表）
- 检索链：`search()` 支持布尔 / 短语 / 列过滤 / 前缀 / NEAR；`rank()` 按 `bm25()` 加权排序、`order()` 覆盖排序、`limit()` / `page()` 分页、`where()` 叠加主表条件（编译为 `rowid IN (子查询)`）、`highlight()` / `snippet()` 输出高亮与摘要
- 默认分词器 `trigram`：中英文均可做子串匹配，代价是索引变为原文 3–5 倍、**查询词项少于 3 字符必然 0 命中**（已固化为测试契约）
- 安全：检索串全程绑定参数；列名 / 表名 / tokenize 声明走白名单校验；`highlight` 标记作为 SQL 字面量转义
- 缓存联动：维护「内容表 → FTS 表」依赖注册表，写主表时顺带清理检索结果缓存
- 模型集成：声明 `__fts__` 后可用 `Model.search()` 与 `Model.fts_index()`，结果自动转模型实例
- 新增 `Driver.supports_fts` 能力标志；非 SQLite 驱动在构造期即抛 `UnsupportedOperation`
- 新增 `test_fts.py`（49 项）；合计 **510 项单元测试 + 174 项示例**通过
- 新增 `wiki/28-全文检索.md`

### v0.9.2

模型层热路径与缓存一致性修复，补齐版本支持声明。

- 修复 `Model` 属性访问被元类回退拖慢：获取器/修改器探测（`get_xxx_attr` / `set_xxx_attr`）未命中时会落入 `MetaModel.__getattr__` 并构造整条 Query。改为 MRO 直查后，单次字段读取 **53.4 µs → 8.3 µs**（6.4 倍），5000 行"查 + 读"从 **310 ms 降到 82 ms**（3.8 倍）
- 修复查询缓存与事务不协同导致的**幻影读**：事务内的读取不再写入缓存；事务提交与回滚后按库级前缀清除缓存，未提交数据不会再存活到 TTL 结束
- 新增 `Driver.supports_document` 能力标志；非 SQLite 驱动调用 `Db.collection()` 时快速失败并给出明确提示（文档集合依赖 `table_xinfo` / `sqlite_master` / 生成列）
- 新增 `pyproject.toml`（`requires-python = ">=3.8"`、8 个版本的 classifiers、MIT、零依赖）
- 新增 `cache.prefix_for_database()`；`test_cache.py` 44 → 47 项、`test_drivers.py` 16 → 17 项、`test_collection.py` 59 → 60 项，合计 **461 项单元测试 + 174 项示例**通过
- Python 3.8 / 3.9 / 3.10 / 3.11 / 3.12 / 3.13 / 3.14 / 3.15（rc2）逐版本实测通过

### v0.9.1

查询缓存文件后端（本地文件缓存）。

- 新增一等配置键 `cache_backend`（`memory` 默认 / `file`）与 `cache_dir`
- `cache_backend="file"` 时查询缓存写入指定目录：每条目一个 JSON 文件，进程重启后仍在，多进程共享
- 过期条目自动清理：读取时惰性删除，实例化与 `purge()` 时全量清理
- 写入采用临时文件 + `os.replace` 原子替换；容量超限（默认 500 条）按最久未使用（mtime）淘汰
- `cache_backend="file"` 必须同时提供 `cache_dir`；非法后端名在配置期报错
- 新增 `FileCacheStore` 并导出；`set_config` 传入缓存键时自动切换后端，手动 `cache.set_store()` 注入的后端不受影响
- `test_cache.py` 24 → 44 项；合计 456 项单元测试 + 174 项示例通过

### v0.9.0

JSON 自动建表/建列模式（`Db.table` / `Db.name` 的 schemaless 写入）。

- 新增一等配置键 `json`（`Db.set_config({"json": True})`，默认关闭）
- `Db.table()` / `Db.name()` 遇到不存在的表自动创建（`id` 自增主键）；读路径（select / find / count / chunk）缺表同样自动建表并返回空集
- `insert` / `insert_all` 插入 dict 数据时缺失字段自动 `ALTER TABLE ADD COLUMN`：`bool`/`int` → INTEGER、`float` → REAL、其余 → TEXT（dict/list 自动 JSON 编码，可用 `json()` 解码回读）
- `insert_all` 在该模式下支持异构行：按各行字段并集插入，缺失字段补 `None`
- 边界：仅主表参与（join 关联表不建）；`update` 不补列；`fetch_sql` 不产生 DDL；字段名须为裸标识符；对已有表零侵入（只追加缺失列）
- 新增 `test_autojson.py`（17 项）；合计 436 项单元测试 + 174 项示例通过
- 新增 `wiki/27-JSON自动建表.md`；wiki 同步发布至 GitHub Wiki

### v0.8.0

文档集合（DocumentCollection，schemaless 文档存储）。

- 新增 `tinkpyorm/document.py` 与 `DocumentCollection`，入口 `Db.collection(name)`；无需提前建表与声明字段，首次访问自动建表（`_id` 自增主键 + `data` JSON 文档列）
- 写入：`insert` / `insert_all`（`_id` 可显式指定）/ `update`（整文档替换，`_id` 不可改）/ `update_path`（路径级局部更新）/ `patch`（RFC 7396 合并补丁）/ `delete`
- 查询：`find(pk)` / `select` / `value` / `column` / `count` / `distinct` / `group_counts`；链式 `where` / `where_or` / `where_length` / `order` / `limit` / `page`
- 条件操作符与 `Query.where` 同一套词汇（比较 / `in` / `between` / `like` / `null` / `exists` / `contains`，见 `tinkpyorm.JSON_OPS`）；字段名即 JSON 路径（`"profile.city"`、`"tags[0]"`）
- `promote(path)` 把字段提升为 VIRTUAL 生成列，写路径零改动，提升字段条件自动改走列；`ensure_index(path)` 为提升列建普通索引、其余字段建表达式索引，幂等
- 新增配置项 `collection_schema_mode`（默认关闭）：开启后按 `schema()` 声明在写入期校验已声明路径的值类型（bool / int / float / str / list / dict）
- 新增 `test_collection.py`（59 项）；合计 394 项单元测试 + 174 项示例通过
- 新增设计文档 `docs/collection.md` 与 `wiki/26-Collection文档集合.md`；wiki 同步发布至 GitHub Wiki

### v0.8.0 测试扩展

文档集合全覆盖测试（补盲区，不新增 API）。

- 新增 `test_collection_coverage.py`（25 项）：语义不变性（promote 前后查询等价）/ 缓存失效 / 注入面 / 并发原子自增 / 持久化重启 / 事务回滚 / schema 校验矩阵 / 多表 DDL 脏环境
- 新增 `scripts/perf_collection.py`：字段提升 + 索引的查询收益基准（5000 行实测约 27×）
- 合计 **419 项单元测试 + 174 项示例**全部通过

### v0.7.1

`type` 校验修复；文档重组并发布到 GitHub Wiki。

- `type` 校验改为对照活驱动注册表，`register_driver()` 注册的类型可正常配置
- 新增并导出 `available_type_names()`
- 未注册类型的报错列出全部可配置类型与 `register_driver()` 用法
- 别名解析与保留名行为不变：`mariadb` → `mysql`；`mysql` / `postgresql` / `mssql` / `mongodb` / `redis` 配置放行、连接时报 `DriverNotAvailable`
- `test_drivers.py` 9 → 16 项，新增 `TestCustomDriverConfig`；合计 335 项单元测试 + 174 项示例通过
- README 精简为门面文档，技术章节拆分为 [`wiki/`](wiki/Home.md) 共 25 页
- 新增 `scripts/sync_wiki.py`，技术文档发布至 [GitHub Wiki](https://github.com/zhaozigan666/TinkPyORM/wiki)

### v0.7.0

一条语句内混合多种 JSON 操作。

- 新增 `Query.update_json_ops(field, ops, ifnull=None)` 与 `Model.update_json_ops(...)`
- 支持五种操作元素：`(模式, 路径, 值)`、`(模式, 路径)`、`(模式, 补丁)`、`{路径: 值}`、`JsonUpdate` 实例；模式名大小写不敏感
- 列表顺序即应用顺序；相邻同类操作合并进同一次函数调用
- 全部元素在构造期校验，非法即抛 `InvalidArgumentException`
- 同一条语句内多次写入引用的是原始列值，链式引用需拆成多条语句
- `test_json.py` 176 → 241 项；合计 328 项单元测试 + 174 项示例通过
- 文档新增「一条语句内混合多种操作」小节

### v0.6.0

JSON 路径级局部更新。

- 驱动层新增 `json_set` / `json_insert` / `json_remove` / `json_patch` / `json_bind`
- 新增 `Query.update_json` / `update_json_insert` / `update_json_remove` / `update_json_patch`，及 `Model` 层同名方法
- 多路径写入编译为单次 `json_set` 调用
- 新增 `ifnull={}` / `[]`，列为空时编译为 `COALESCE(col, '{}')`
- 列名、路径、`ifnull` 三重校验；值一律绑定（含容器与布尔）
- 同字段同时出现在普通更新数据与路径写入中抛 `QueryError`
- 删除 `builder.py` 中重复的 `RawWhere` 定义；`_UNSET` 下沉为 `utils.UNSET`；`Driver.json_encode` 支持 `tuple`
- `test_json.py` 78 → 176 项；合计 263 项单元测试 + 169 项示例通过
- 新增 `docs/json-query.md` 写入侧章节；`PERFORMANCE.md` 新增第十二节

### v0.5.0

JSON 字段查询与结果自动格式化。

- 驱动层新增 `supports_json` 与 `json_extract` / `json_exists` / `json_contains` / `json_length` / `json_type` / `json_decode` / `json_encode` 七个扩展点
- `insert` / `insert_all` / `update` 遇 `dict` / `list` 值自动序列化为 JSON
- `json()` 三档：自动嗅探、`json([...])` 指定字段、`json(False)` 关闭；覆盖 `find` / `select` / `value` / `column` / `chunk` / `cursor` / `paginate` 与模型属性
- 模型声明 `__json__` 后查询自动接入
- 新增 `where_json` 家族 10 个条件方法与 `field_json` / `order_json`
- 路径、列名、别名三重白名单校验；`dict` / `list` 直接比较显式报错；不支持的驱动抛 `UnsupportedOperation`
- 新增 `test_json.py`（78 项）；合计 292 项测试通过
- 新增 `docs/json-query.md`；文档新增「JSON 字段查询」章节

### v0.4.0

查询缓存重做、流式读取、连接级线程安全。

- 新增 `tinkpyorm/cache.py`：进程级缓存 + TTL + LRU（默认 500 条）+ `RLock` + 可替换后端
- 查询缓存改为 `cache(秒)` 语义，缓存范围扩展至 `find` / `select` / `value` / `column` / `count` / `sum` / `avg` / `max` / `min` / `paginate`
- 写操作按"库 + 表"前缀清缓存；缓存键改为 MD5 摘要；命中时返回副本
- `Connection` 内置可重入锁，串行化 SQL 执行与事务；`Connection(..., thread_safe=False)` 可关闭
- 新增 `Query.chunk(size)` 与 `Query.cursor(chunk_size)`；驱动层新增 `Driver.select_stream()`，连接层新增 `Connection.query_stream()`
- 新增 `test_cache.py`（24 项）、`test_stream_concurrency.py`（21 项）；合计 87 项单元测试 + 127 项示例通过
- 文档新增「查询缓存」「流式读取」「多线程使用」三节

### v0.3.1

撤销集中式配置，保留驱动抽象层。

- 配置入口收敛回 `Db.set_config`；移除 `Config` / `DatabaseManager` / `manager` / 包级 `configure()` / `connection()`，以及 DSN / 环境变量 / 配置文件四种来源
- 保留 `tinkpyorm.drivers` 驱动抽象层；`config.py` 裁剪为内部值对象（不再导出）；删除 `manager.py`
- 保留未知 `type` 报错、未知键归入驱动 options、SQL 日志上限与开关、`insert_all` 自动分批、`find()` 快路径、`journal_mode` 配置
- 移除的公开 API：`Config`、`DatabaseManager`、`configure()`、`connection()`、`parse_dsn`、`load_file`、`ConfigError`、`ConnectionNotFound`
- `Db.set_config` / `Connection()` 旧写法零改动；33 项既有测试 + 9 项驱动层测试 + 112 项示例通过

### v0.3.0

集中式配置与驱动抽象层。

- 新增 `Config`（dict / DSN / env / file 四种来源）与 `DatabaseManager`（命名注册 + 懒连接）
- 新增包级 `configure()` 与 `connection()`
- 新增 `tinkpyorm.drivers` 驱动抽象层，SQL 方言（占位符、标识符引用、分页）下沉至 `Driver`
- `Query` 延迟解析连接，`Db.table(...)` 不再要求先调用 `configure()`
- 公开 API 零变更；`Db.set_config` 降级为兼容包装
- 33 项既有测试 + 48 项配置层新测 + 9 项驱动层新测 + 112 项示例通过
- 新增 `docs/config-and-driver-refactor.md`

### v0.2.0

健壮性与性能。

- `insert_all` 超过绑定变量上限时自动分批（可用 `batch_size` 控制），同一事务内保证原子性
- SQL 日志默认保留最近 1000 条；新增 `sql_log_enable(max_size=...)` / `sql_log_disable()` 与配置项 `sql_log_max`
- 新增 `journal_mode` 连接配置项，连接建立后自动执行对应 PRAGMA（内存库跳过）
- `find()` 纯表查询走单行快路径，跳过结果集包装

### v0.1.1

行为修正。

- 修改器 `set_xxx_attr` 对 `create()` / `Model(**kwargs)` 构造数据生效
- 查询范围可在链式任意位置、任意多个串联；实例方法与 `@classmethod` 两种定义均支持
- 显式设置 `__table__` 时 `__prefix__` 生效
- `to_json()` 内置 `default=str`，`date` / `datetime` / `time` 序列化为 ISO 字符串
- 新增 `union_all()`（对应 think-orm 的 `unionAll`）

### v0.1.0

首个可用版本：查询构造器、模型、关联、软删除、事务、分页。

---

## 致谢与灵感来源

本项目的 API 设计、命名规范与链式操作风格，**灵感完全来源于 ThinkPHP 官方 ORM 组件 —— think-orm v4.0**。

在此向 **ThinkPHP 官方团队（顶想公司 TOPThink）** 及 **think-orm 的所有贡献者** 致以诚挚感谢。正是 think-orm 清晰优雅的查询构造器设计、完善的关联模型机制，以及对开发者体验的长期打磨，为本项目提供了完整的设计蓝本。本项目是一次跨语言的致敬与实践：**用 Python 标准库，把这套优秀的 API 带到 SQLite 场景**。

> 本项目为社区学习性质的独立实现，与 ThinkPHP 官方及顶想公司无隶属、合作或背书关系。所有实现代码均为 Python 原生编写，未复制 think-orm 的任何源代码。

### 官方资源

| 项目 | 链接 |
|---|---|
| **ThinkPHP 官方网站** | https://www.thinkphp.cn |
| **think-orm 官方文档（本项目主要参考）** | https://doc.thinkphp.cn/@think-orm |
| **think-orm v4.0 开发指南（直接参考来源）** | https://doc.thinkphp.cn/@think-orm/v4_0/default.html |
| **think-orm v4.0 新特性盘点** | https://doc.thinkphp.cn/@think-orm/v4_0/new-features.html |
| **think-orm v4.0 升级指导** | https://doc.thinkphp.cn/@think-orm/v4_0/upgrade.html |
| **think-orm GitHub 仓库（Apache-2.0）** | https://github.com/top-think/think-orm |
| **ThinkPHP 框架仓库** | https://github.com/top-think/framework |
| **TOPThink 官方组织** | https://github.com/top-think |
| **顶想云（TOPThink Cloud）** | https://www.topthink.com |

### 参考要点

设计过程中重点参考了 think-orm 的以下机制：

- **链式查询构造器** —— `Db::name()->where()->order()->select()` 的流式 API 与 `options` 状态累积模型
- **查询范围（scope）** —— `scopeXxx` 把常用条件封装成可复用片段
- **模型获取器 / 修改器** —— `getXxxAttr` / `setXxxAttr` 的读写双向拦截
- **预载入关联** —— `with()` 批量查询消除 N+1 问题
- **软删除** —— 基于 `delete_time` 字段的自动过滤与 `withTrashed/onlyTrashed` 反向查询
- **嵌套事务** —— 基于 SAVEPOINT 的分层回滚语义
- **原生表达式** —— `Db::raw()` 在 SQL 拼接与安全绑定之间取得平衡

### 技术栈致谢

- **Python** —— 标准库 `sqlite3` 模块提供了稳定可靠的嵌入式数据库能力
- **SQLite** —— 世界上部署最广泛的数据库引擎，零配置、单文件、事务完整

---

## 许可证

**TinkPyORM** 采用 [MIT License](LICENSE) 发布 —— 你可以自由使用、复制、修改、合并、出版发行、散布、再授权及销售本软件。

参考设计来源 **think-orm** 采用 [Apache-2.0 License](https://github.com/top-think/think-orm/blob/master/LICENSE)，版权归 ThinkPHP 官方团队所有。本项目仅参考其**设计思想与 API 命名**，不包含其源代码，二者许可证相互独立。

---

<div align="center">

**TinkPyORM** —— 用 Python 标准库，复刻 think-orm 的优雅

*Inspired by [ThinkPHP](https://www.thinkphp.cn) · [think-orm](https://github.com/top-think/think-orm)*

</div>

---

# 员工信息管理系统（MySQL 权威库 + MongoDB 派生库）

> NoSQL 期末实训 · 项目二 · 用 MongoDB 开发员工信息管理系统
> GitHub 仓库：`Hinton-17/emp-system`

采用**多语言持久化（Polyglot Persistence）**架构：MySQL 作为权威写库（事务、约束、薪资流水、Outbox 事件表），MongoDB 作为派生读库（宽表快照、聚合统计、审计日志、弹性档案）。两者通过 **Outbox 事件表 + 幂等投影** 实现最终一致性。

---

## 一、技术栈

| 组件 | 版本 | 角色 |
|---|---|---|
| MySQL | 8.0.46 | 权威库（唯一可写数据源） |
| MongoDB | 9.0.2 | 派生库（只读） |
| Python | 3.13 | 业务逻辑 / Worker / 测试 |
| pymysql / pymongo / python-dotenv | — | 数据库驱动与配置 |
| Flask | 3.1 | Web 展示层（浏览器演示，只读派生库） |
| Trae CN | 3.4 | IDE 与终端 |
| Navicat / MongoDB Compass | — | 数据库可视化 |

---

## 二、目录结构

```
emp-system/
├── sql/
│   ├── 01_mysql.sql           MySQL 5 张表
│   ├── 02_mongo_indexes.js    MongoDB 4 集合与索引
│   └── 03_add_profile.sql     profile 列迁移
├── config.py                  从 .env 读取配置（密码不进源码）
├── db.py                      双库连接封装（MySQL 关自动提交）
├── repository.py              MySQL 写侧：白名单/行锁工号/乐观锁/同事务 Outbox
├── projection.py              唯一写 MongoDB 处：幂等 upsert + 重算统计 + 审计
├── outbox_worker.py           事件消费 Worker（--once / --loop）
├── query.py                   读侧：F1 列表 / F2 详情 / F6 统计
├── reconcile.py               F7 两库对账
├── generate_data.py           测试数据生成
├── app.py                     CLI 演示入口（F1–F7 菜单）
├── web_app.py                 Flask Web 演示入口（浏览器访问，F1–F7 全覆盖）
├── tests/test_all.py          测试与数据采集
├── reports/                   测试结果与原始输出
├── docs/实训报告.md            完整实训报告
├── docs/答辩要点.md            答辩问答准备
├── evidence/                  过程证据截图（见目录内 README）
├── .env.example               配置模板（不含密码）
└── requirements.txt           Python 依赖
```

---

## 三、环境搭建（第一次运行）

### 1. 安装 Python 依赖

```powershell
# 在项目根目录
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
```

> Web 版还需装 Flask：`python -m pip install flask`（已加入 requirements.txt）。

> 若 `python` 不可用，用完整路径：
> `& "C:\Users\Z1o2v\.workbuddy\binaries\python\versions\3.13.12\python.exe" -m venv .venv`

### 2. 配置数据库连接

复制 `.env.example` 为 `.env`，填入自己的密码：

```env
MYSQL_HOST=localhost
MYSQL_USER=root
MYSQL_PASSWORD=你的密码
MYSQL_DB=emp_db
MONGO_URI=mongodb://localhost:27017
```

> `.env` 已被 `.gitignore` 忽略，**不会**上传到 GitHub。

### 3. 建库建表

- **MySQL**：在 Navicat 新建数据库 `emp_db`，然后执行 `sql/01_mysql.sql` 和 `sql/03_add_profile.sql`。
- **MongoDB**：执行 `python init_mongo.py`（无需 mongosh，脚本用 pymongo 创建 4 集合与索引）。

---

## 四、运行与演示

### 方式 0：Web 浏览器演示（⭐ 最直观，推荐答辩首-show）

```powershell
# 在项目根目录
python web_app.py
```

然后用浏览器打开 **http://127.0.0.1:5000** 。页面顶部导航即 F1–F7 的展示：

| 页面 | 地址 | 对应需求 |
|---|---|---|
| 员工列表 | `/` | F1 分页/部门/入职时间/排序/关键字筛选 |
| 员工详情 | `/employee/EMP1010` | F2 主档 + 弹性档案（技能/项目/证书）+ 薪资流水 + 审计日志 |
| 新增员工 | `/add` | F3 白名单校验 + 工号由 MySQL 生成 |
| 修改员工 | 详情页点"修改员工" | F4 乐观锁 + 薪资流水留痕 |
| 删除/恢复 | 详情页按钮 | F5 软删除 |
| 部门统计 | `/stats` | F6 物化视图秒开 |
| 两库对账 | `/reconcile` | F7 差异清单 |
| 审计日志 | `/audit` | op_log 投影留痕 |

> **关键演示点**：在 Web 页新增/修改/删除后，MongoDB 列表**不会立刻变化**——点页面顶部的金色"⟳ 立即同步"按钮（或命令行 `python outbox_worker.py --once`），再刷新列表才能看到。这一步直观展示了 Outbox 最终一致性，务必在答辩时演示。

### 方式 A：一条龙演示（命令行菜单）

```powershell
# 1) 造 30 条测试数据（只写 MySQL + Outbox）
python generate_data.py 30 --seed 7

# 2) 同步到 MongoDB
python outbox_worker.py --once

# 3) 打开交互菜单，按 F1–F7 演示
python app.py
```

菜单选项：
- `1` 新增员工（F3）　`2` 修改员工（F4）　`3` 删除/恢复（F5）
- `4` 员工列表（F1）　`5` 员工详情（F2）　`6` 部门统计（F6）
- `7` 两库对账（F7）　`8` 查看 Outbox 状态　`9` 立即同步　`0` 退出

> **重要**：任何写操作（1/2/3）后，MongoDB 不会立刻变化——必须先按 `9` 或运行 Worker，再查询才能看到同步结果。这正是"最终一致性"的演示点。

### 方式 B：采集报告数据

```powershell
python tests/test_all.py
```

输出并发唯一性、乐观锁冲突、同步延迟 P50/P95、索引执行计划对比、对账结果。原始输出保存到 `reports/raw_output.txt`，整理版见 `reports/测试结果.md`。

### 方式 C：常驻同步（模拟生产）

```powershell
python outbox_worker.py --loop --interval 1
```

---

## 五、架构要点（答辩高频）

**Q：为什么不直接双写 MySQL 和 MongoDB？**
A：双写无法保证原子性——MySQL 成功、MongoDB 失败就会不一致，且没有补偿机制。本项目用 Outbox 模式：业务表与事件表在**同一 MySQL 事务**写入，Worker 异步投影，以最终一致性换取性能与可用性。

**Q：为什么不用跨库事务（2PC）？**
A：2PC 需要协调者与两阶段提交，跨网络持锁性能极低，任一库故障会阻塞整个写请求。MongoDB 4.0+ 虽支持多文档事务，但跨存储引擎事务远超课程复杂度。

**Q：如何防止重复投递和乱序？**
A：投影以 `emp_no` 为过滤条件做 `upsert`（幂等），同一事件重投多次结果一致；Worker 按 `event_id ASC` 顺序消费，避免旧事件覆盖新状态。

**Q：为什么 MongoDB 是只读的？**
A：单一事实来源。写只走 MySQL，读只走 MongoDB，差异由对账脚本报告而不自动修复。若双向同步会产生写冲突与循环，且差异时无法判定权威值。

**Q：Worker 挂了怎么办？**
A：事件积压在 `outbox_event(status=0)`，重启后按 `event_id` 追平。失败事件 `retry_count` 累加，≥5 次标记 `status=2`。对账脚本可随时输出差异清单。

更多问答见 `docs/答辩要点.md` 与 `docs/实训报告.md` 第二节。

---

## 六、实测结果摘要

| 测试项 | 结果 |
|---|---|
| 10 并发工号唯一 | 10/10 PASS |
| 乐观锁并发冲突 | 1 成功 / 1 冲突 PASS |
| 同步延迟 P50 / P95 | 576ms / 945ms |
| MySQL 索引扫描 | 6 行 vs 全表 21 行 |
| MongoDB 索引扫描 | 1 文档 vs 全表 21 文档 |
| 两库对账 | 21 = 21，差异 0 |

---

## 七、Git 提交记录（6 次有效提交）

1. `chore: init project structure` — 项目骨架与配置模板
2. `feat: add database schema and indexes` — MySQL 建表 + MongoDB 集合索引
3. `feat: implement employee system core modules` — 全套 Python 业务代码
4. `test: add test results and fix timezone bug` — 测试数据与时区修复
5. `docs: add internship report` — 完整实训报告
6. `docs: add README and defense guide` — 运行说明与答辩准备（本次）

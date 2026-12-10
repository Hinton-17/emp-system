# 过程证据截图（共 41 张）

> 全部截图来自实训实际操作过程，按实训阶段编号，命名规则：`阶段号-序号_内容.png`。
> 对应 6 次有效提交与 F1–F7 功能验收。

---

## 一、环境搭建（7 张）

| 文件 | 内容 |
|---|---|
| `01-01_启动数据库服务.png` | MongoDB Server 与 MySQL80 服务状态均为「正在运行」 |
| `01-02_Trae打开项目.png` | Trae 打开 enp-system，内置终端路径 `E:\实训\NoSQL\期末实训\enp-system` |
| `01-03_创建虚拟环境.png` | `python -m venv .venv` → 放开执行策略 → 激活 → 验证 python 版本 |
| `01-04_安装依赖包.png` | `pip install pymongo pymysql python-dotenv` 安装成功 |
| `01-05_新建MySQL库.png` | Navicat 新建数据库 `emp_db`，字符集 utf8mb4 |
| `01-06_连通测试脚本.png` | `test_conn.py` 源码（从 config 读取，无明文密码） |
| `01-07_两库连通成功.png` | 输出 MySQL 8.0.46 / MongoDB 9.0.2 |

## 二、GitHub 仓库与第 1 次提交（9 张）

| 文件 | 内容 |
|---|---|
| `02-01_GitHub新建仓库.png` | GitHub 创建 `emp-system` 仓库（Public） |
| `02-02_GitHub仓库首页.png` | 仓库初始状态 |
| `02-03_git初始化.png` | `git init` + `git branch -M main` + 配置用户名/邮箱 |
| `02-04_关联远程仓库.png` | `git remote add origin` + `git pull --rebase` 拉取远程 README/.gitignore |
| `02-05_新建env示例.png` | `.env.example` 内容（占位密码，不含真实密码） |
| `02-06_新建requirements.png` | `requirements.txt`：pymongo / pymysql / python-dotenv |
| `02-07_第一次提交.png` | `chore: init project structure` 提交成功 |
| `02-08_第一次推送.png` | push 成功，`667b4f2 main -> main` |
| `02-09_GitHub确认第一次提交.png` | GitHub 页面显示第 1 次提交 |

## 三、数据库建表与第 2 次提交（4 张）

| 文件 | 内容 |
|---|---|
| `03-01_MySQL五张表.png` | Navicat 显示 `department / employee / salary_log / outbox_event / emp_seq` 五张表 |
| `03-02_MongoDB集合与索引.png` | Compass 显示 4 个集合及索引 |
| `03-03_第二次提交.png` | `feat: add database schema and indexes` 提交 |
| `03-04_GitHub确认第二次提交.png` | GitHub 显示第 2 次提交记录 |

## 四、核心代码与第 3 次提交（6 张）

| 文件 | 内容 |
|---|---|
| `04-01_git状态查看.png` | `git status --short` 显示全部新增 `.py` / `.sql` 文件 |
| `04-02_git_add暂存.png` | `git add .` 后文件变为绿色 A（已暂存） |
| `04-03_暂存确认.png` | 再次确认暂存状态 |
| `04-04_第三次提交.png` | `feat: implement employee system core modules` 提交成功 |
| `04-05_第三次推送.png` | push 成功，`5af460a..aec3b33 main -> main` |
| `04-06_GitHub仓库文件结构.png` | GitHub 显示全部代码文件目录 |

## 五、数据迁移与测试（3 张）

| 文件 | 内容 |
|---|---|
| `05-01_profile列迁移.png` | `ALTER TABLE employee ADD COLUMN profile JSON` + `SHOW COLUMNS` 验证 `profile json YES` |
| `05-02_测试运行.png` | `python tests/test_all.py` 全部输出：10 并发工号 10/10、乐观锁 1 成功 1 冲突、**同步延迟 P50=576ms / P95=945ms PASS**、MySQL EXPLAIN 走索引扫 6 行 vs 全表 21 行、MongoDB FETCH 1 文档 vs COLLSCAN 21 文档、对账 21=21 差异 0 |
| `05-03_测试汇总数据.png` | 汇总 JSON 完整结构（含 `p50:576 / p95:945`、`diff_count:0`、`consistent:true`） |

> 全部测试 PASS（5/5），满足 N1（并发唯一）、N2（走索引）、N3（P95≤1 秒）、N4（对账为 0）。

## 六、第 4–6 次提交（11 张）

| 文件 | 内容 |
|---|---|
| `06-01_第四次add.png` | `git add .` 加入暂存 |
| `06-02_第四次提交.png` | `test: add test results and fix timezone bug` |
| `06-03_第四次推送.png` | push 成功 `0797b79` |
| `06-04_第四次GitHub确认.png` | GitHub 显示第 4 次提交 |
| `06-05_第五次add暂存.png` | 第五次 `git add .` |
| `06-06_第五次提交.png` | `docs: add internship report` |
| `06-07_第五次推送.png` | push 成功 `787309d` |
| `06-08_GitHub确认第五次.png` | GitHub 显示第 5 次提交 |
| `06-09_第六次提交.png` | `docs: add README and defense guide` |
| `06-10_第六次推送.png` | push 成功 `3f288c1` |
| `06-11_六次提交总览.png` | GitHub Commits 页：6 次有效提交全部可见 |

---

## 6 次有效提交对照

| # | Commit Message | 哈希 |
|---|---|---|
| 1 | `chore: init project structure` | `667b4f2` |
| 2 | `feat: add database schema and indexes` | `5af460a` |
| 3 | `feat: implement employee system core modules` | `aec3b33` |
| 4 | `test: add test results and fix timezone bug` | `0797b79` |
| 5 | `docs: add internship report` | `787309d` |
| 6 | `docs: add README and defense guide` | `3f288c1` |

---

## 七、Web 版浏览器演示（07-Web版展示/）

`python web_app.py` 启动后浏览器访问 `http://127.0.0.1:5000`，效果截图：

| 文件 | 说明 |
|---|---|
| `07-01_员工列表首页.png` | F1 列表：卡片（总数/当前页/待同步数）+ 筛选栏 + 分页表格 |
| `07-02_员工详情_弹性档案与薪资流水.png` | F2 详情：主档 + 技能/项目/证书 chips + 薪资流水区 |
| `07-03_部门统计.png` | F6 部门统计物化视图（人数/平均/最高/最低薪资） |
| `07-04_两库对账.png` | F7 对账：MySQL 21 = MongoDB 21，差异 0 |
| `07-05_审计日志.png` | op_log 投影留痕 |
| `07-06_新增员工表单.png` | F3 新增表单（白名单字段 + 弹性档案录入） |

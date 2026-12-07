// ============================================================
// 项目二：员工信息管理系统 —— MongoDB 派生库集合与索引脚本
// 说明：在 MongoDB Compass 的 mongosh 标签页 或 mongosh 命令行执行
// 库：emp_db
// ============================================================

use emp_db

// 1) 员工宽表：工号唯一 + 部门/删除标记复合 + 姓名普通索引
db.createCollection("employee_wide")
db.employee_wide.createIndex({ emp_no: 1 }, { unique: true })
db.employee_wide.createIndex({ dept_name: 1, deleted: 1 })
db.employee_wide.createIndex({ name: 1 })

// 宽表文档结构（由 Outbox Worker 投影写入，不要手工改）：
// {
//   emp_no: "EMP1001", name: "张三", dept_name: "技术部",
//   salary: 12000, hire_date: "2024-03-01", status: 1, deleted: false,
//   profile: { skills: ["Python","MongoDB"], projects: [...], certificates: [...] }
// }

// 2) 部门统计：部门唯一索引，报表秒开
db.createCollection("dept_stats")
db.dept_stats.createIndex({ dept_name: 1 }, { unique: true })

// 3) 操作日志：时间上建 TTL 索引（90 天后自动清理）
db.createCollection("op_log")
db.op_log.createIndex({ ts: 1 }, { expireAfterSeconds: 7776000 })

// 4) 工号计数器：仅用于"工号生成方案对比实验"，不用于生产
db.createCollection("emp_counter")
db.emp_counter.insertOne({ _id: 1, current_max: 1000 })

// 查看集合与索引
db.getCollectionNames()
db.employee_wide.getIndexes()

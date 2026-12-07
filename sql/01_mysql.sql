-- ============================================================
-- 项目二：员工信息管理系统 —— MySQL 权威库建表脚本
-- 说明：在 Navicat 查询窗口 或 mysql 命令行执行
-- 库：emp_db（先建好空库再执行本脚本）
-- ============================================================

-- 1) 部门表：部门名称唯一
CREATE TABLE IF NOT EXISTS department (
  dept_id   INT PRIMARY KEY AUTO_INCREMENT,
  dept_name VARCHAR(50) NOT NULL UNIQUE,
  manager   VARCHAR(50)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2) 员工表：工号主键；部门外键；部门+状态复合索引；version 乐观锁防并发覆盖
CREATE TABLE IF NOT EXISTS employee (
  emp_no     VARCHAR(20) PRIMARY KEY,
  name       VARCHAR(50) NOT NULL,
  dept_id    INT NOT NULL,
  salary     DECIMAL(10,2) NOT NULL,
  hire_date  DATE NOT NULL,
  status     TINYINT NOT NULL DEFAULT 1 COMMENT '1在职 0离职',
  version    INT NOT NULL DEFAULT 0  COMMENT '乐观锁版本',
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (dept_id) REFERENCES department(dept_id),
  INDEX idx_dept_status (dept_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3) 薪资流水表：工号+时间复合索引，记录每次调薪前后值（旧值留痕）
CREATE TABLE IF NOT EXISTS salary_log (
  log_id      BIGINT PRIMARY KEY AUTO_INCREMENT,
  emp_no      VARCHAR(20) NOT NULL,
  old_salary  DECIMAL(10,2) NOT NULL,
  new_salary  DECIMAL(10,2) NOT NULL,
  change_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  operator    VARCHAR(50),
  INDEX idx_emp_time (emp_no, change_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4) 事件表（Outbox 核心）：状态+事件号复合索引
CREATE TABLE IF NOT EXISTS outbox_event (
  event_id     BIGINT PRIMARY KEY AUTO_INCREMENT,
  aggregate_id VARCHAR(20) NOT NULL COMMENT '聚合标识=工号',
  event_type   VARCHAR(30) NOT NULL COMMENT 'CREATED/UPDATED/DELETED/RESTORE',
  payload      JSON NOT NULL,
  status       TINYINT NOT NULL DEFAULT 0 COMMENT '0待投 1已投 2失败',
  retry_count  INT NOT NULL DEFAULT 0,
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_status_event (status, event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 5) 工号序列表：权威库生成工号，行锁保证 10 并发不重号
CREATE TABLE IF NOT EXISTS emp_seq (
  seq_name VARCHAR(20) PRIMARY KEY,
  next_val INT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT IGNORE INTO emp_seq(seq_name, next_val) VALUES ('EMP', 1000);

-- 6) 初始化部门数据
INSERT IGNORE INTO department(dept_name, manager) VALUES
('技术部', '张经理'),
('市场部', '李经理'),
('人事部', '王经理'),
('财务部', '赵经理');

-- 查看建表结果
SHOW TABLES;

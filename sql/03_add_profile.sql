-- ============================================================
-- 增量迁移：给 employee 表补一列 profile（弹性档案）
-- 为什么：为了严格遵守"MongoDB 派生库只读(A3)"，弹性档案的
--         权威副本也必须放在 MySQL，由 Outbox 事件统一投影出去。
-- 在哪里执行：Navicat 查询窗口 / mysql 命令行，选中 emp_db 库后执行。
-- ============================================================

ALTER TABLE employee
  ADD COLUMN profile JSON NULL COMMENT '弹性档案(JSON)：技能/项目/证书'
  AFTER updated_at;

-- 验证
SHOW COLUMNS FROM employee;

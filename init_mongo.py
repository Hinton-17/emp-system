# -*- coding: utf-8 -*-
"""用 pymongo 执行 MongoDB 集合与索引初始化（替代 mongosh）"""
from pymongo import MongoClient, ASCENDING

client = MongoClient('mongodb://localhost:27017', serverSelectionTimeoutMS=3000)
db = client['emp_db']

# 1) 员工宽表
if 'employee_wide' not in db.list_collection_names():
    db.create_collection('employee_wide')
db.employee_wide.create_index([('emp_no', ASCENDING)], unique=True, name='uniq_emp_no')
db.employee_wide.create_index([('dept_name', ASCENDING), ('deleted', ASCENDING)], name='idx_dept_deleted')
db.employee_wide.create_index([('name', ASCENDING)], name='idx_name')

# 2) 部门统计
if 'dept_stats' not in db.list_collection_names():
    db.create_collection('dept_stats')
db.dept_stats.create_index([('dept_name', ASCENDING)], unique=True, name='uniq_dept')

# 3) 操作日志（TTL 90 天）
if 'op_log' not in db.list_collection_names():
    db.create_collection('op_log')
db.op_log.create_index([('ts', ASCENDING)], expireAfterSeconds=7776000, name='ttl_ts')

# 4) 工号计数器
if 'emp_counter' not in db.list_collection_names():
    db.create_collection('emp_counter')
if db.emp_counter.count_documents({'_id': 1}) == 0:
    db.emp_counter.insert_one({'_id': 1, 'current_max': 1000})

print('MongoDB collections:', db.list_collection_names())
print('employee_wide indexes:', [i['name'] for i in db.employee_wide.list_indexes()])

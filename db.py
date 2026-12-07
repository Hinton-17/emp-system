# -*- coding: utf-8 -*-
"""数据库连接封装：MySQL（权威写库）+ MongoDB（派生读库）。

设计要点：
- MySQL 连接 autocommit=False，事务由业务代码显式 commit/rollback，
  这样"业务表 + Outbox 事件表"才能放进同一个事务（A1/A2）。
- MongoDB 客户端做成单例复用，避免每次查询都新建连接池。
"""
import pymysql
from pymongo import MongoClient
from pymysql.cursors import DictCursor
import config


def mysql_conn():
    """返回一个新的 MySQL 连接；调用方用完必须 conn.close()。"""
    return pymysql.connect(
        host=config.MYSQL_HOST,
        user=config.MYSQL_USER,
        password=config.MYSQL_PASSWORD,
        database=config.MYSQL_DB,
        charset='utf8mb4',
        autocommit=False,          # 关键：关闭自动提交，自己控制事务边界
        cursorclass=DictCursor,    # 返回 dict，读起来像 {'emp_no': ...}
    )


_mongo_client = None


def mongo_db():
    """返回 MongoDB 的 emp_db 数据库对象（客户端全局复用）。"""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)
    return _mongo_client[config.MYSQL_DB]

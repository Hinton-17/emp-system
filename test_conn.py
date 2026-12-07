# -*- coding: utf-8 -*-
"""两库连通性测试：确认 MySQL + MongoDB 都能连上。

密码从 .env 读取（config.py 负责），源码里不写明文，可以安全提交 GitHub。
运行：python test_conn.py
"""
import pymysql
from pymongo import MongoClient
import config

c = pymysql.connect(host=config.MYSQL_HOST, user=config.MYSQL_USER,
                    password=config.MYSQL_PASSWORD, database=config.MYSQL_DB)
with c.cursor() as cur:
    cur.execute('SELECT VERSION()')
    print('MySQL:', cur.fetchone()[0])
c.close()

m = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)
print('MongoDB:', m.server_info()['version'])

# -*- coding: utf-8 -*-
"""配置：从 .env 读取数据库连接信息（.env 已被 gitignore，密码不会上传）"""
import os
from dotenv import load_dotenv

load_dotenv()

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "123456")
MYSQL_DB = os.getenv("MYSQL_DB", "emp_db")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")

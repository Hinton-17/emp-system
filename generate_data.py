# -*- coding: utf-8 -*-
"""造测试数据：批量新增员工（只写 MySQL + Outbox，不碰 MongoDB）。

演示"先写权威库 -> Worker 同步 -> 读派生库"的完整链路。
用法：
  python generate_data.py 30        # 生成 30 条
  python generate_data.py 30 --seed 7
"""
import argparse
import random
from datetime import date, timedelta
from repository import create_employee, list_departments, ConflictError

SURNAMES = list('王李张刘陈杨黄赵周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭')
GIVEN = ['伟', '芳', '娜', '敏', '静', '强', '磊', '洋', '艳', '勇',
         '军', '杰', '娟', '涛', '明', '超', '秀英', '霞', '平', '刚']
SKILLS = ['Python', 'MongoDB', 'MySQL', 'Java', 'Go', 'Redis', 'Docker', '数据分析']
PROJECTS = ['考勤系统', '图书检索', '薪资报表', '员工门户', '设备台账']
CERTS = ['计算机二级', '软考初级', '英语四级', 'NoSQL 认证']


def make_one(rnd, depts):
    dept = rnd.choice(depts)
    name = rnd.choice(SURNAMES) + rnd.choice(GIVEN)
    salary = rnd.randrange(6000, 26000, 100)
    hire = date(2022, 1, 1) + timedelta(days=rnd.randrange(0, 1400))
    profile = {
        'skills': rnd.sample(SKILLS, rnd.randrange(2, 5)),
        'projects': rnd.sample(PROJECTS, rnd.randrange(1, 3)),
        'certificates': rnd.sample(CERTS, rnd.randrange(0, 3)),
    }
    return {
        'name': name,
        'dept_id': dept['dept_id'],
        'salary': salary,
        'hire_date': hire.isoformat(),
        'profile': profile,
    }


def main():
    ap = argparse.ArgumentParser(description='批量生成员工测试数据')
    ap.add_argument('count', nargs='?', type=int, default=20)
    ap.add_argument('--seed', type=int, default=None)
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    depts = list_departments()
    if not depts:
        print('没有部门数据，请先执行 sql/01_mysql.sql')
        return

    print('准备生成 %d 条员工数据（只写 MySQL + Outbox）...' % args.count)
    created = []
    for i in range(args.count):
        data = make_one(rnd, depts)
        try:
            emp_no = create_employee(data, operator='generate_data')
            created.append(emp_no)
            print('  [%2d/%d] %s %s %s' % (i + 1, args.count, emp_no, data['name'], data['dept_name']))
        except ConflictError as e:
            print('  并发冲突，跳过: %s' % e)

    print('-' * 50)
    print('已新增 %d 条。下一步运行 Worker 同步到 MongoDB：' % len(created))
    print('  python outbox_worker.py --once')


if __name__ == '__main__':
    main()

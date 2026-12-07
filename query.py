# -*- coding: utf-8 -*-
"""读侧查询：全部只读 MongoDB 派生库（F1/F2/F6）。

为什么读派生库而不是 MySQL？
- 宽表已经把部门名 JOIN 好、profile 内嵌，单集合一次查询搞定；
- 分页/排序/聚合在 MongoDB 上做，不拖累权威写库；
- 满足 A3：MongoDB 派生库只读。
"""
from db import mongo_db

SORTABLE = {'emp_no', 'name', 'salary', 'hire_date', 'version'}


def list_employees(page=1, size=10, dept_name=None, hire_from=None,
                   sort_by='emp_no', sort_dir=1, keyword=None):
    """F1 员工列表：分页 + 部门/入职时间筛选 + 指定字段排序。

    sort_dir: 1 升序, -1 降序。默认只列在册(deleted=False)员工。
    """
    if sort_by not in SORTABLE:
        raise ValueError('排序字段只能是: %s' % sorted(SORTABLE))
    page = max(1, int(page))
    size = max(1, min(100, int(size)))

    flt = {'deleted': False}
    if dept_name:
        flt['dept_name'] = dept_name
    if hire_from:
        flt['hire_date'] = {'$gte': hire_from}
    if keyword:
        flt['name'] = {'$regex': keyword, '$options': 'i'}

    mg = mongo_db()
    total = mg.employee_wide.count_documents(flt)
    cursor = (mg.employee_wide.find(flt, {'_id': 0})
              .sort(sort_by, int(sort_dir))
              .skip((page - 1) * size)
              .limit(size))
    return {'total': total, 'page': page, 'size': size, 'pages': (total + size - 1) // size,
            'items': list(cursor)}


def get_employee(emp_no):
    """F2 员工详情：主档字段 + 内嵌弹性档案 profile。"""
    return mongo_db().employee_wide.find_one({'emp_no': emp_no}, {'_id': 0})


def dept_stats_report():
    """F6 部门统计：直接读 dept_stats 集合（Worker 已算好），毫秒级返回。"""
    return list(mongo_db().dept_stats.find({}, {'_id': 0}).sort('dept_name', 1))


def print_table(items, fields=None):
    """把 dict 列表打印成简易表格，方便终端截图。"""
    if not items:
        print('（无数据）')
        return
    fields = fields or list(items[0].keys())
    widths = {f: max(len(f), max(len(str(it.get(f, ''))) for it in items)) for f in fields}
    print(' | '.join(f.ljust(widths[f]) for f in fields))
    print('-+-'.join('-' * widths[f] for f in fields))
    for it in items:
        print(' | '.join(str(it.get(f, '')).ljust(widths[f]) for f in fields))

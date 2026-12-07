# -*- coding: utf-8 -*-
"""Outbox Worker：扫描 outbox_event 表里 status=0 的事件，投影到 MongoDB。

两种运行方式：
  python outbox_worker.py --once        # 只处理一批就退出（演示/截图最方便）
  python outbox_worker.py --loop        # 常驻循环，每 1 秒扫一次
  python outbox_worker.py --loop --interval 2

可靠性：
- 按 event_id 顺序消费（A2 顺序策略）。
- 投影成功才把 status 置 1；失败 retry_count+1，>=5 次标记为 2（失败）。
- 因为投影是幂等 upsert，Worker 崩溃重启后重复投递也不会产生脏数据。
"""
import argparse
import time
from db import mysql_conn, mongo_db
from projection import apply_event, refresh_all_stats

MAX_RETRY = 5


def process_batch(batch_size=50, verbose=True):
    """处理一批事件，返回 (成功数, 失败数, 延迟列表)。"""
    conn = mysql_conn()
    delays = []
    ok = fail = 0
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT event_id, aggregate_id, event_type, payload, status,
                       retry_count, created_at
                FROM outbox_event WHERE status=0
                ORDER BY event_id ASC LIMIT %s
            """, (batch_size,))
            events = cur.fetchall()

        if verbose:
            print('本批待投事件: %d 条' % len(events))

        mg = mongo_db()
        for ev in events:
            try:
                # 逐条投影时不重算统计，整批结束后统一算一次（性能优化）
                delay_ms, _ = apply_event(mg, ev, refresh_stats=False)
                delays.append(delay_ms)
                with conn.cursor() as cur:
                    cur.execute("UPDATE outbox_event SET status=1 WHERE event_id=%s",
                                (ev['event_id'],))
                conn.commit()
                ok += 1
                if verbose:
                    print('  [OK]   event#%d %-8s %s  延迟=%dms'
                          % (ev['event_id'], ev['event_type'], ev['aggregate_id'], delay_ms))
            except Exception as e:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE outbox_event
                        SET retry_count = retry_count + 1,
                            status = CASE WHEN retry_count + 1 >= %s THEN 2 ELSE 0 END
                        WHERE event_id=%s
                    """, (MAX_RETRY, ev['event_id']))
                conn.commit()
                fail += 1
                if verbose:
                    print('  [FAIL] event#%d %s  原因=%s'
                          % (ev['event_id'], ev['aggregate_id'], e))
        # 整批投影完毕，统一重算部门统计
        if events:
            refresh_all_stats(mg)
        return ok, fail, delays
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description='Outbox Worker：MySQL -> MongoDB 同步')
    ap.add_argument('--once', action='store_true', help='只处理一批就退出')
    ap.add_argument('--loop', action='store_true', help='常驻循环')
    ap.add_argument('--interval', type=float, default=1.0, help='循环间隔秒数')
    ap.add_argument('--batch', type=int, default=50, help='每批最多处理多少条')
    args = ap.parse_args()

    print('=' * 56)
    print('Outbox Worker 启动  |  MySQL(权威) -> MongoDB(派生)')
    print('=' * 56)

    if args.loop:
        try:
            while True:
                ok, fail, _ = process_batch(args.batch)
                print('本轮完成: 成功 %d / 失败 %d，%0.1fs 后再扫\n' % (ok, fail, args.interval))
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print('\nWorker 已停止（Ctrl+C）')
    else:
        ok, fail, delays = process_batch(args.batch)
        print('-' * 56)
        print('完成: 成功 %d / 失败 %d' % (ok, fail))
        if delays:
            ds = sorted(delays)
            p50 = ds[len(ds) // 2]
            p95 = ds[int(len(ds) * 0.95) - 1] if len(ds) > 1 else ds[0]
            print('同步延迟: P50=%dms  P95=%dms  (样本 %d)' % (p50, p95, len(ds)))


if __name__ == '__main__':
    main()

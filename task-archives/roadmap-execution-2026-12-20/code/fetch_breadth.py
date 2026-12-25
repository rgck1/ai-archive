# -*- coding: utf-8 -*-
"""抓取市场宽度数据并落盘（增量、幂等）
数据源：AkShare 东财接口
- stock_market_activity_legu   实时快照：上涨/下跌/涨停/跌停/炸板家数、活跃度
- stock_zt_pool_em(date)       当日涨停池（用于最高连板、晋级率）
- stock_zt_pool_dtgc_em(date)  当日跌停池
- stock_zt_pool_zbgc_em(date)  当日炸板池（炸板率）
- stock_zt_pool_previous_em(date) 昨日涨停池（1进2晋级率分母）

注意：market_activity 为实时快照，只能取"当天"，历史日无法回溯该接口；
      涨停/跌停/炸板池可按 date 回溯。因此：历史日靠池子算家数，实时日靠快照补全。
"""
import sys
import os
import time
import argparse
import pandas as pd
import akshare as ak

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'breadth_daily.csv')


def fetch_snapshot(date_str):
    """抓取单日宽度快照。date_str: 'YYYYMMDD'"""
    rec = {'date': date_str}
    # 1) 涨停/跌停/炸板池（可按历史日回溯）
    for label, fn in [
        ('limit_up', lambda: ak.stock_zt_pool_em(date=date_str)),
        ('limit_down', lambda: ak.stock_zt_pool_dtgc_em(date=date_str)),
        ('broken', lambda: ak.stock_zt_pool_zbgc_em(date=date_str)),
        ('prev_limit_up', lambda: ak.stock_zt_pool_previous_em(date=date_str)),
    ]:
        try:
            df = fn()
            rec[label] = len(df)
            if label == 'limit_up' and '连板数' in df.columns:
                rec['max_board'] = int(pd.to_numeric(df['连板数'], errors='coerce').max())
            # 1进2晋级率：昨日涨停池中"连板数>=2"的占比
            if label == 'prev_limit_up' and '连板数' in df.columns:
                cb = pd.to_numeric(df['连板数'], errors='coerce')
                rec['promo_1to2'] = round(float((cb >= 2).mean() * 100), 2)
        except Exception as e:
            rec[label] = None
        time.sleep(0.4)

    # 2) 上涨/下跌家数：实时快照（仅当天有效）
    try:
        act = ak.stock_market_activity_legu()
        m = dict(zip(act['item'], act['value']))
        rec['up_count'] = m.get('上涨')
        rec['down_count'] = m.get('下跌')
        rec['flat_count'] = m.get('平盘')
        rec['activity'] = m.get('活跃度')
        # 快照里的涨停/跌停更准（含真实涨停），覆盖池子口径
        if m.get('涨停') is not None:
            rec['limit_up'] = int(m['涨停'])
        if m.get('跌停') is not None:
            rec['limit_down'] = int(m['跌停'])
        if rec.get('broken') is not None and rec.get('limit_up'):
            # 炸板率 = 炸板 / (涨停 + 炸板)
            rec['broken_rate'] = round(rec['broken'] / (rec['broken'] + rec['limit_up']) * 100, 2)
        stat = str(m.get('统计日期', ''))
        rec['snapshot_date'] = stat[:10]
    except Exception as e:
        rec['snapshot_note'] = f'实时快照获取失败: {str(e)[:50]}'

    # 上涨占比
    if rec.get('up_count') and rec.get('down_count'):
        tot = rec['up_count'] + rec['down_count'] + (rec.get('flat_count') or 0)
        rec['up_ratio'] = round(rec['up_count'] / tot * 100, 2) if tot else None
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dates', nargs='+', help='要抓的日期 YYYYMMDD，空格分隔')
    ap.add_argument('--today', action='store_true', help='抓当天（date取最近交易日）')
    args = ap.parse_args()

    dates = args.dates or []
    if args.today or not dates:
        dates = [pd.Timestamp.today().strftime('%Y%m%d')]

    # 读已有，幂等去重
    if os.path.exists(OUT):
        old = pd.read_csv(OUT, dtype={'date': str})
        done = set(old['date'].astype(str))
    else:
        old = pd.DataFrame()
        done = set()

    new_rows = []
    for d in dates:
        if d in done:
            print(f'{d} 已存在，跳过')
            continue
        print(f'抓取 {d} ...')
        try:
            rec = fetch_snapshot(d)
            new_rows.append(rec)
            print('  ', {k: v for k, v in rec.items() if k in
                         ('limit_up', 'limit_down', 'broken_rate', 'up_count',
                          'down_count', 'up_ratio', 'max_board', 'promo_1to2')})
        except Exception as e:
            print(f'  失败: {str(e)[:80]}')
        time.sleep(0.6)

    if new_rows:
        df = pd.DataFrame(new_rows)
        out = pd.concat([old, df], ignore_index=True).drop_duplicates('date', keep='last')
        out = out.sort_values('date')
        out.to_csv(OUT, index=False, encoding='utf-8-sig')
        print(f'落盘 {len(new_rows)} 行 → {OUT}（总计 {len(out)} 行）')
    else:
        print('无新增数据')


if __name__ == '__main__':
    main()

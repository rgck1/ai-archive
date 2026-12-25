# -*- coding: utf-8 -*-
"""抓取宽基ETF历史行情（用于动量综合分 + 四象限轮动）
标的：博主周度复盘ETF扫描的8个宽基 + 常用行业ETF
"""
import os
import time
import pandas as pd
import akshare as ak

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'etf_universe')
os.makedirs(OUTDIR, exist_ok=True)

# 宽基+核心行业ETF（代码, 名称）
UNIVERSE = [
    ('510300', '沪深300ETF'), ('510500', '中证500ETF'), ('512100', '中证1000ETF'),
    ('510050', '上证50ETF'), ('588000', '科创50ETF'), ('159915', '创业板ETF'),
    ('510880', '红利ETF'), ('512890', '红利低波ETF'), ('159949', '创业板50ETF'),
    ('512480', '半导体ETF'), ('512690', '酒ETF'), ('515030', '新能源车ETF'),
]


def fetch_one(code, name, start='20250101', end='20261218'):
    p = os.path.join(OUTDIR, f'{code}.csv')
    if os.path.exists(p):
        d = pd.read_csv(p)
        if len(d) > 50:
            return code, name, len(d), 'cached'
    for attempt in range(3):
        try:
            df = ak.fund_etf_hist_em(symbol=code, period='daily',
                                     start_date=start, end_date=end, adjust='qfq')
            if df is None or len(df) == 0:
                return code, name, 0, 'empty'
            df.to_csv(p, index=False, encoding='utf-8-sig')
            return code, name, len(df), 'ok'
        except Exception as e:
            time.sleep(1.5)
            err = str(e)[:50]
    return code, name, 0, err


if __name__ == '__main__':
    print(f'抓取 {len(UNIVERSE)} 个ETF历史行情 → {OUTDIR}')
    for code, name in UNIVERSE:
        c, n, rows, st = fetch_one(code, name)
        print(f'  {code} {n}: {rows}行 [{st}]')
        time.sleep(0.5)
    print('完成')

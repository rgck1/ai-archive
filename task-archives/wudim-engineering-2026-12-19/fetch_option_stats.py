# -*- coding: utf-8 -*-
"""抓取上交所50ETF期权每日统计(PCR/持仓量)历史序列。"""
import akshare as ak, pandas as pd, time, os, sys
start, end = '20240101', '20261219'
dates = pd.bdate_range(start, end).strftime('%Y%m%d').tolist()
out = []
t0 = time.time()
for i, d in enumerate(dates):
    try:
        df = ak.option_daily_stats_sse(date=d)
        r = df[df['合约标的代码'] == '510050']
        if len(r):
            q = r.iloc[0]
            out.append({
                'date': d,
                'vol_pcr': float(q['认沽成交量'])/float(q['认购成交量']) if float(q['认购成交量']) else None,
                'oi_pcr': float(q['未平仓认沽合约数'])/float(q['未平仓认购合约数']) if float(q['未平仓认购合约数']) else None,
                'call_vol': float(q['认购成交量']), 'put_vol': float(q['认沽成交量']),
                'call_oi': float(q['未平仓认购合约数']), 'put_oi': float(q['未平仓认沽合约数']),
                'amount': float(q['总成交额']),
            })
    except Exception as e:
        pass
    if (i+1) % 50 == 0:
        print(f'{i+1}/{len(dates)} got={len(out)} t={time.time()-t0:.0f}s', flush=True)
df = pd.DataFrame(out)
df.to_csv('wudim_data/option_pcr_50etf.csv', index=False, encoding='utf-8')
print(f'DONE {len(df)} rows, {time.time()-t0:.0f}s', flush=True)

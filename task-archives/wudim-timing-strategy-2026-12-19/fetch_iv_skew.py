# -*- coding: utf-8 -*-
"""抓取 50ETF 期权隐波曲面并构造偏度序列（dim2）。
接口 option_risk_indicator_sse(date) -> 当日全部合约 Delta/隐波。
偏度构造：25-delta skew = IV(put, delta≈-0.25) - IV(call, delta≈0.25)。
视频规则：三对行权价各1/3 -> 用三个 delta 档位(0.15/0.25/0.35)各1/3。
反向信号（偏度升高=恐慌=买）。
"""
import akshare as ak
import pandas as pd
import numpy as np
import time
import os

OUT = 'iv_skew_50etf.csv'
START, END = '20180101', '20261219'
# 断点续传
done = set()
if os.path.exists(OUT):
    old = pd.read_csv(OUT)
    done = set(old['date'].astype(str))

dates = pd.bdate_range(START, END).strftime('%Y%m%d').tolist()
out = []
t0 = time.time()
for i, d in enumerate(dates):
    if d in done:
        continue
    try:
        df = ak.option_risk_indicator_sse(date=d)
        if df is None or len(df) == 0:
            continue
        c = df[df['合约交易代码'].astype(str).str.startswith('510050')].copy()
        if len(c) < 10:
            continue
        c['隐含波动率'] = pd.to_numeric(c['隐含波动率'], errors='coerce')
        c['Delta'] = pd.to_numeric(c['Delta'], errors='coerce')
        # 清洗隐波坏值：<=0.02 的占位坏值置 NaN
        c.loc[c['隐含波动率'] <= 0.02, '隐含波动率'] = np.nan
        c = c.dropna(subset=['隐含波动率', 'Delta'])
        if len(c) < 10:
            continue
        is_call = c['合约交易代码'].str.contains('C')
        calls = c[is_call]
        puts = c[~is_call]
        # 25-delta skew：找 delta 最接近目标档的合约 IV
        def iv_at_delta(df, target):
            if len(df) == 0:
                return np.nan
            idx = (df['Delta'] - target).abs().idxmin()
            val = df.loc[idx, '隐含波动率']
            return val if abs(df.loc[idx, 'Delta'] - target) < 0.2 else np.nan
        skews = []
        for dlt in (0.15, 0.25, 0.35):
            iv_c = iv_at_delta(calls, dlt)
            iv_p = iv_at_delta(puts, -dlt)
            if not (np.isnan(iv_c) or np.isnan(iv_p)):
                skews.append(iv_p - iv_c)
        skew = np.mean(skews) if skews else np.nan
        # ATM IV 参考
        atm_iv = iv_at_delta(calls, 0.5)
        out.append({
            'date': d,
            'skew_25d': skew,
            'atm_iv': atm_iv,
            'n_contracts': len(c),
            'n_skew_pairs': len(skews),
        })
    except Exception as e:
        pass
    if (i + 1) % 100 == 0:
        # 增量落盘
        cur = pd.DataFrame(out)
        if len(cur):
            cur.to_csv(OUT, index=False, encoding='utf-8')
        print(f'{i+1}/{len(dates)} got={len(out)} t={time.time()-t0:.0f}s', flush=True)

cur = pd.DataFrame(out)
if len(cur):
    # 合并旧数据
    if done:
        cur = pd.concat([old, cur], ignore_index=True).drop_duplicates('date').sort_values('date', key=lambda x: pd.to_datetime(x))
    cur.to_csv(OUT, index=False, encoding='utf-8')
print(f'DONE {len(cur)} rows {time.time()-t0:.0f}s', flush=True)

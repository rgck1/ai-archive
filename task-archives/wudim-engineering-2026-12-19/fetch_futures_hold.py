# -*- coding: utf-8 -*-
"""抓取中金所 IF/IH/IC 前20会员多空持仓比(主力合约)，增量落盘防超时。"""
import akshare as ak, pandas as pd, time, warnings
warnings.filterwarnings('ignore')
# 用标的行情的真实交易日，避免非交易日空请求
trade_dates = pd.read_csv('wudim_data/small_cap.csv')['date'].tolist()
out=[]; t0=time.time(); done=set()
# 断点续传：读已落盘的
import os
if os.path.exists('wudim_data/futures_hold_ratio.csv'):
    old=pd.read_csv('wudim_data/futures_hold_ratio.csv')
    out=old.to_dict('records'); done=set(old['date'].astype(str))
for i,d in enumerate(trade_dates):
    d=str(d).replace('-','')
    if d in done: continue
    try:
        df=ak.futures_rank_table_cffex(date=d)
        for v in ['IF','IH','IC']:
            sub=df[df['variety']==v]
            if len(sub)==0: continue
            top=sub.groupby('symbol')['long_open_interest'].sum().idxmax()
            s=sub[sub['symbol']==top]
            L=s['long_open_interest'].sum(); S=s['short_open_interest'].sum()
            if S>0: out.append({'date':d,'variety':v,'contract':top,'long_oi':L,'short_oi':S,'ls_ratio':L/S})
    except Exception: pass
    if (i+1)%50==0:
        pd.DataFrame(out).to_csv('wudim_data/futures_hold_ratio.csv',index=False,encoding='utf-8')
        print(f'{i+1}/{len(trade_dates)} got={len(out)} t={time.time()-t0:.0f}s',flush=True)
pd.DataFrame(out).to_csv('wudim_data/futures_hold_ratio.csv',index=False,encoding='utf-8')
print(f'DONE {len(out)} rows {time.time()-t0:.0f}s',flush=True)

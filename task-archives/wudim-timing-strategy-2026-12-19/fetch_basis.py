# -*- coding: utf-8 -*-
"""构造股指期货基差历史序列（dim4）。
基差率 = (期货主力收盘 - 现货指数收盘) / 现货指数收盘
按视频规则：年化 + 持仓量加权，IH/IF/IC 各1/3，反向。
"""
import akshare as ak
import pandas as pd
import numpy as np

OUT = 'wudim_data/basis_series.csv'
pairs = [('IF0', 'sh000300', 'IF'), ('IH0', 'sh000016', 'IH'), ('IC0', 'sh000905', 'IC')]

series = {}
for sym, idx, name in pairs:
    f = ak.futures_main_sina(symbol=sym)
    f['日期'] = pd.to_datetime(f['日期'])
    f = f.set_index('日期')
    s = ak.index_zh_daily_sina(symbol=idx)
    s['date'] = pd.to_datetime(s['date'])
    s = s.set_index('date')
    common = f.index.intersection(s.index)
    fut = pd.to_numeric(f.loc[common, '收盘价'], errors='coerce')
    spot = pd.to_numeric(s.loc[common, 'close'], errors='coerce')
    hold = pd.to_numeric(f.loc[common, '持仓量'], errors='coerce')
    series[name] = pd.DataFrame({
        'basis_' + name: (fut - spot) / spot,
        'hold_' + name: hold,
    })

out = pd.concat([series[n] for n in ('IF', 'IH', 'IC')], axis=1).sort_index()
basis_cols = ['basis_IF', 'basis_IH', 'basis_IC']
hold_cols = ['hold_IF', 'hold_IH', 'hold_IC']
hold_sum = out[hold_cols].sum(axis=1)
w = out[hold_cols].div(hold_sum.where(hold_sum > 0), axis=0)
w.columns = basis_cols  # 对齐列名，否则 pandas 按列名对齐会产生全 NaN
weighted = (out[basis_cols] * w).sum(axis=1)
out['basis_weighted'] = weighted.fillna(out[basis_cols].mean(axis=1))
out['basis_equal'] = out[basis_cols].mean(axis=1)
out['basis_annualized'] = out['basis_weighted'] * 12

out.index.name = 'date'
out = out.reset_index()
out['date'] = out['date'].dt.strftime('%Y%m%d')
out.to_csv(OUT, index=False, encoding='utf-8')
print(f'DONE {OUT} rows={len(out)} range={out["date"].min()}~{out["date"].max()}')
print('basis_weighted 末值:', out['basis_weighted'].iloc[-1])
print('basis_weighted 统计:', out['basis_weighted'].describe().round(4).to_dict())

# -*- coding: utf-8 -*-
"""ETF历史数据补充：新浪接口（东财限流时的备用源）
统一落盘为 日期/收盘 列，与 fund_etf_hist_em 兼容。
"""
import os
import time
import pandas as pd
import akshare as ak

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'etf_universe')
os.makedirs(OUTDIR, exist_ok=True)

CODES = ['510500', '512100', '510050', '588000', '510880',
         '512890', '159949', '512480', '512690', '515030']


def sina_symbol(code):
    # 上交所: 5/6 开头; 深交所: 1 开头
    return ('sh' if code.startswith(('5', '6')) else 'sz') + code


def fetch_one(code):
    p = os.path.join(OUTDIR, f'{code}.csv')
    # 已有且够长则跳过
    if os.path.exists(p):
        d = pd.read_csv(p)
        if len(d) > 50:
            return code, len(d), 'cached'
    for attempt in range(3):
        try:
            df = ak.fund_etf_hist_sina(symbol=sina_symbol(code))
            if df is None or len(df) == 0:
                return code, 0, 'empty'
            # 统一列名：date->日期, close->收盘, 保留OHLCV
            out = df.rename(columns={'date': '日期', 'open': '开盘', 'high': '最高',
                                     'low': '最低', 'close': '收盘', 'volume': '成交量',
                                     'amount': '成交额'})
            out = out[['日期', '开盘', '收盘', '最高', '最低', '成交量', '成交额']]
            out['日期'] = pd.to_datetime(out['日期'])
            # 截取近2年，控制文件大小
            out = out[out['日期'] >= '2024-01-01']
            out.to_csv(p, index=False, encoding='utf-8-sig')
            return code, len(out), 'ok'
        except Exception as e:
            time.sleep(1.5)
            err = str(e)[:60]
    return code, 0, err


if __name__ == '__main__':
    print(f'新浪接口补充 {len(CODES)} 个ETF')
    for code in CODES:
        c, rows, st = fetch_one(code)
        print(f'  {c}: {rows}行 [{st}]')
        time.sleep(0.4)
    print('完成')

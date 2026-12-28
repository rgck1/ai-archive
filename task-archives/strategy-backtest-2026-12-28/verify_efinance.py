#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证 efinance 核心接口：全量行情清单 + 单只股票/ETF历史K线"""
import time
import efinance as ef

print("efinance version check...")

# 1. 全量A股实时行情（含股票）
t0 = time.time()
try:
    df = ef.stock.get_realtime_quotes()
    print(f"[OK] get_realtime_quotes: {len(df)} rows, cols={list(df.columns)[:8]}, {time.time()-t0:.1f}s")
    print(df[['股票代码','股票名称','市场类型']].head(3).to_string())
except Exception as e:
    print(f"[FAIL] get_realtime_quotes: {type(e).__name__}: {e}")

# 2. 股票历史K线
t0 = time.time()
try:
    k = ef.stock.get_quote_history('600519', beg='20240101', end='20241231', klt=101, fqt=1)
    print(f"\n[OK] get_quote_history 600519: {len(k)} rows, {time.time()-t0:.1f}s")
    print("cols:", list(k.columns))
    print(k.head(2).to_string())
except Exception as e:
    print(f"\n[FAIL] get_quote_history 600519: {type(e).__name__}: {e}")

# 3. ETF历史K线
t0 = time.time()
try:
    etfk = ef.stock.get_quote_history('510300', beg='20240101', end='20241231', klt=101, fqt=1)
    print(f"\n[OK] get_quote_history 510300 ETF: {len(etfk)} rows, {time.time()-t0:.1f}s")
    print(etfk.head(2).to_string())
except Exception as e:
    print(f"\n[FAIL] get_quote_history 510300 ETF: {type(e).__name__}: {e}")

# 4. ETF列表接口
t0 = time.time()
for fn in ['get_etf_realtime_quotes', 'get_fund_etf_spot_em']:
    try:
        f = getattr(ef.fund, fn, None)
        if f:
            edf = f()
            print(f"\n[OK] ef.fund.{fn}: {len(edf)} rows, cols={list(edf.columns)[:6]}, {time.time()-t0:.1f}s")
            break
    except Exception as e:
        print(f"\n[info] ef.fund.{fn} failed: {type(e).__name__}: {e}")

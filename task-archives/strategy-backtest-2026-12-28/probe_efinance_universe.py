#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探测 efinance ETF清单接口 + 主板/ETF股票规模统计"""
import efinance as ef
from collections import Counter

# 1. 列出 fund/stock 模块所有可用函数（找ETF清单接口）
print("=== ef.stock 函数 ===")
print([f for f in dir(ef.stock) if not f.startswith('_')])
print("\n=== ef.fund 函数 ===")
print([f for f in dir(ef.fund) if not f.startswith('_')])

# 2. 全量行情清单，按板块统计
df = ef.stock.get_realtime_quotes()
codes = df['股票代码'].astype(str).tolist()
print(f"\n=== 全量行情 {len(codes)} 条 ===")

def board(c):
    if c.startswith(('600','601','603','605')): return '沪市主板'
    if c.startswith(('000','001','002','003')): return '深市主板'
    if c.startswith('688'): return '科创板'
    if c.startswith(('300','301')): return '创业板'
    if c.startswith(('8','4','9')): return '北交所'
    if c.startswith(('51','52','56','58','15','16','50','159')): return 'ETF/基金'
    if c.startswith(('5','1')): return '其他基金/债'
    return '其他'+c[:2]

cnt = Counter(board(c) for c in codes)
for k,v in cnt.most_common():
    print(f"  {k}: {v}")

# 3. 主板股票清单（沪市600/601/603/605 + 深市000/001/002/003）
mainboard = [c for c in codes if c.startswith(('600','601','603','605','000','001','002','003'))]
print(f"\n=== 主板股票合计: {len(mainboard)} ===")
print("沪市主板:", len([c for c in mainboard if c.startswith('6')]))
print("深市主板:", len([c for c in mainboard if c.startswith('0')]))

# 4. ETF候选（用实时行情里的基金类 + 常见ETF前缀）
etf_candidates = [c for c in codes if c.startswith(('51','52','56','58','15','16'))]
print(f"\n=== ETF候选(按前缀): {len(etf_candidates)} ===")

# 5. 尝试 ef.fund 的ETF实时行情接口
for fn in ['get_etf_spot_em','get_etf_realtime_quotes','get_fund_etf_spot_em','get_etf_category']:
    f = getattr(ef.fund, fn, None)
    if f:
        try:
            edf = f()
            print(f"\n[OK] ef.fund.{fn}: {len(edf)} rows, cols={list(edf.columns)[:8]}")
            print(edf.head(3).to_string())
        except Exception as e:
            print(f"\n[info] ef.fund.{fn} err: {type(e).__name__}: {e}")

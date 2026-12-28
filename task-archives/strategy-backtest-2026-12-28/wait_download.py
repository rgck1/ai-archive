#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""等待自适应下载完成，定期报告进度"""
import os
import time
import json

BASE = os.path.dirname(os.path.abspath(__file__))

def done_exists(kind):
    return os.path.exists(os.path.join(BASE, f'adaptive_{kind}_result.json'))

def count(kind):
    d = os.path.join(BASE, 'output', 'wudim_data',
                     'mainboard_stocks' if kind == 'stock' else 'etf_universe')
    return len([f for f in os.listdir(d) if f.endswith('.csv')])

def main():
    t0 = time.time()
    last = 0
    while True:
        s, e = count('stock'), count('etf')
        ds, de = done_exists('stock'), done_exists('etf')
        print(f"[{time.time()-t0:.0f}s] 股票 {s}/3193 {'✓完成' if ds else ''} | "
              f"ETF {e}/1755 {'✓完成' if de else ''}", flush=True)
        if ds and de:
            print("=== 全部下载完成 ===", flush=True)
            break
        if time.time() - t0 > 7200:  # 2小时上限
            print("=== 达到2小时上限，退出等待 ===", flush=True)
            break
        time.sleep(60)

if __name__ == '__main__':
    main()

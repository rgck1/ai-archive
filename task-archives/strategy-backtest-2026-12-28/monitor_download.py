#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""监控全量下载进度，等待所有分片完成并汇总"""
import os
import time
import json
import glob

BASE = os.path.dirname(os.path.abspath(__file__))
STOCK_DIR = os.path.join(BASE, 'output', 'wudim_data', 'mainboard_stocks')
ETF_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe')

SHARDS = 2
STOCK_TARGET = 3193
ETF_TARGET = 1755

def count_done(kind):
    if kind == 'stock':
        f = os.path.join(STOCK_DIR, '*.csv')
    else:
        f = os.path.join(ETF_DIR, '*.csv')
    return len(glob.glob(f))

def shards_finished(kind):
    """检查所有分片的结果json是否都生成"""
    n = 0
    for i in range(SHARDS):
        sf = os.path.join(BASE, f'download_{kind}_result_{i}_{SHARDS}.json')
        if os.path.exists(sf):
            n += 1
    return n

def main():
    last_s, last_e = 0, 0
    stagnant = 0
    t0 = time.time()
    while True:
        s = count_done('stock')
        e = count_done('etf')
        fs = shards_finished('stock')
        fe = shards_finished('etf')
        elapsed = time.time() - t0
        print(f"[{elapsed:.0f}s] 股票 {s}/{STOCK_TARGET} (分片完成{fs}/{SHARDS}) | "
              f"ETF {e}/{ETF_TARGET} (分片完成{fe}/{SHARDS})", flush=True)

        # 所有分片结果文件齐全 => 完成
        if fs == SHARDS and fe == SHARDS:
            print("=== 所有分片下载完成 ===", flush=True)
            break

        # 停滞检测（连续5次数量不变且分片未全完成）
        if s == last_s and e == last_e:
            stagnant += 1
        else:
            stagnant = 0
        last_s, last_e = s, e

        if stagnant >= 30:  # 约10分钟无进展
            print("=== 检测到长时间停滞，退出监控 ===", flush=True)
            break

        time.sleep(20)

    # 汇总各分片结果
    summary = {'stock': [], 'etf': []}
    for kind in ['stock', 'etf']:
        for i in range(SHARDS):
            sf = os.path.join(BASE, f'download_{kind}_result_{i}_{SHARDS}.json')
            if os.path.exists(sf):
                with open(sf, encoding='utf-8') as f:
                    summary[kind].append(json.load(f))

    print("\n=== 分片结果汇总 ===", flush=True)
    for kind in ['stock', 'etf']:
        tot_ok = sum(x['stats'].get('ok', 0) for x in summary[kind])
        tot_skip = sum(x['stats'].get('skip', 0) for x in summary[kind])
        tot_fail = sum(x['stats'].get('fail', 0) for x in summary[kind])
        tot_empty = sum(x['stats'].get('empty', 0) for x in summary[kind])
        tot_rows = sum(x.get('total_rows', 0) for x in summary[kind])
        print(f"{kind}: 成功{tot_ok} 跳过{tot_skip} 空{tot_empty} 失败{tot_fail} "
              f"总行数{tot_rows} 分片数{len(summary[kind])}", flush=True)

    rp = os.path.join(BASE, 'output', 'wudim_data', 'download_summary.json')
    with open(rp, 'w', encoding='utf-8') as f:
        json.dump({'stock': summary['stock'], 'etf': summary['etf'],
                   'final_stock_files': count_done('stock'),
                   'final_etf_files': count_done('etf')}, f, ensure_ascii=False, indent=2)
    print(f"汇总报告: {rp}", flush=True)

if __name__ == '__main__':
    main()

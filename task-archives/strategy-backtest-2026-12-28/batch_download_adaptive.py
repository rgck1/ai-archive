#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自适应限速的全量下载器（应对腾讯反爬）
- 遇到501/失败自动长等待+换域名
- 每50只主动暂停
- 单进程，避免并发触发反爬
- 断点续传

用法: python batch_download_adaptive.py --type stock|etf
"""
import os
import json
import time
import argparse
import warnings
import requests
import pandas as pd

warnings.filterwarnings('ignore')

BASE = os.path.dirname(os.path.abspath(__file__))
UNIVERSE_DIR = os.path.join(BASE, 'output', 'wudim_data', 'universe')
STOCK_DIR = os.path.join(BASE, 'output', 'wudim_data', 'mainboard_stocks')
ETF_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe')
os.makedirs(STOCK_DIR, exist_ok=True)
os.makedirs(ETF_DIR, exist_ok=True)

PROXIES = {'http': 'http://127.0.0.1:61744', 'https': 'http://127.0.0.1:61744'}
TX_HOSTS = [
    'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get',
    'https://ifzq.gtimg.cn/appstock/app/fqkline/get',
    'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',
]
TX_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36',
    'Referer': 'https://gu.qq.com'
}
# 3段覆盖8年（每段约900天）
SEGMENTS = [
    ('2018-01-01', '2020-06-30'),
    ('2020-07-01', '2023-06-30'),
    ('2023-07-01', '2026-12-31'),
]
host_idx = 0  # 当前域名索引


def switch_host():
    global host_idx
    host_idx = (host_idx + 1) % len(TX_HOSTS)
    return TX_HOSTS[host_idx]


def fetch_segment(tx_code, s, e, max_tries=6):
    """拉单段，遇封自动换域名+长等待"""
    global host_idx
    params = {'param': f'{tx_code},day,{s},{e},700,qfq'}
    for attempt in range(max_tries):
        url = TX_HOSTS[host_idx]
        try:
            r = requests.get(url, params=params, proxies=PROXIES, timeout=15,
                             headers=TX_HEADERS)
            if r.status_code == 200:
                dat = r.json().get('data', {})
                if isinstance(dat, dict):
                    node = dat.get(tx_code, {})
                    k = node.get('qfqday') or node.get('day') or []
                    if k:
                        return k, None
                return [], None
            else:
                # 501/403 = 被封，换域名+等待
                switch_host()
                wait = min(30 * (attempt + 1), 120)
                time.sleep(wait)
        except Exception:
            switch_host()
            time.sleep(min(15 * (attempt + 1), 60))
    return None, 'all_hosts_blocked'


def download_one(code, out_dir, filename):
    out_file = os.path.join(out_dir, filename)
    if os.path.exists(out_file) and os.path.getsize(out_file) > 500:
        return 'skip', 0
    tx_code = ('sh' if code.startswith(('6', '5')) else 'sz') + code

    allrows = {}
    blocked = False
    for s, e in SEGMENTS:
        k, err = fetch_segment(tx_code, s, e)
        if k is None:
            blocked = True
            break
        for row in k:
            if len(row) >= 6:
                allrows[row[0]] = row
    if blocked or not allrows:
        return 'fail', 0

    rows = []
    prev = None
    for d in sorted(allrows.keys()):
        it = allrows[d]
        o, c, h, l, v = float(it[1]), float(it[2]), float(it[3]), float(it[4]), float(it[5])
        pct = round((c - prev) / prev * 100, 4) if prev else 0.0
        rows.append({'date': d, 'code': code, 'open': o, 'close': c, 'high': h,
                     'low': l, 'volume': v, 'pctChg': pct,
                     'preclose': prev if prev else '', 'adjustflag': 'qfq'})
        prev = c
    pd.DataFrame(rows).to_csv(out_file, index=False, encoding='utf-8-sig')
    return 'ok', len(rows)


def run(kind):
    fn = 'universe_mainboard.json' if kind == 'stock' else 'universe_etf.json'
    with open(os.path.join(UNIVERSE_DIR, fn), encoding='utf-8') as f:
        items = json.load(f)['stocks' if kind == 'stock' else 'etfs']

    out_dir = STOCK_DIR if kind == 'stock' else ETF_DIR
    suffix = '_daily.csv' if kind == 'stock' else '.csv'
    log_file = os.path.join(BASE, f'adaptive_{kind}.log')
    log = open(log_file, 'a', encoding='utf-8')

    def plog(msg):
        print(msg, flush=True)
        log.write(time.strftime('%H:%M:%S ') + msg + '\n')
        log.flush()

    plog(f"\n===== 自适应下载 {kind}: {len(items)} 只 =====")
    stats = {'ok': 0, 'skip': 0, 'fail': 0}
    t0 = time.time()
    fail_codes = []

    for i, item in enumerate(items, 1):
        code = item['code']
        if i % 100 == 1:
            plog(f"当前域名: {TX_HOSTS[host_idx].split('/')[2]}")
        status, rows = download_one(code, out_dir, f'{code}{suffix}')
        stats[status] = stats.get(status, 0) + 1
        if status == 'fail':
            fail_codes.append(code)
        # 每50只主动暂停15秒（降低触发反爬概率）
        if status == 'ok' and stats['ok'] % 50 == 0:
            plog(f"  已下载{stats['ok']}只，暂停15秒... ({time.time()-t0:.0f}s)")
            time.sleep(15)
        if i % 50 == 0 or i == len(items):
            plog(f"  进度 {i}/{len(items)} | 成功{stats['ok']} 跳过{stats['skip']} "
                 f"失败{stats['fail']} | 耗时{time.time()-t0:.0f}s")

    summary = {'kind': kind, 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
               'total': len(items), 'stats': stats, 'fail_codes': fail_codes,
               'elapsed': round(time.time() - t0, 1)}
    with open(os.path.join(BASE, f'adaptive_{kind}_result.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    plog(f"===== 完成 {kind}: 成功{stats['ok']} 失败{stats['fail']} 耗时{time.time()-t0:.0f}s =====")
    log.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--type', choices=['stock', 'etf'], required=True)
    args = ap.parse_args()
    run(args.type)

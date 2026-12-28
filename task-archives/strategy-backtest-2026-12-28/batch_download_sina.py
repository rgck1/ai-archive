#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新浪K线批量下载器（腾讯全封后的稳定替代）
- 接口: quotes.sina.cn CN_MarketDataService.getKLineData
- datalen=1500 覆盖约6年(2020-10至今)
- 单次请求/只，限流宽松，断点续传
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
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
           'Referer': 'https://finance.sina.com.cn'}
SINA_URL = 'https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData'
DATALEN = 1500


def to_sina(code):
    return ('sh' if code.startswith(('6', '5')) else 'sz') + code


def download_one(code, out_dir, filename, tries=3):
    out_file = os.path.join(out_dir, filename)
    if os.path.exists(out_file) and os.path.getsize(out_file) > 500:
        return 'skip', 0
    sym = to_sina(code)
    for attempt in range(tries):
        try:
            r = requests.get(SINA_URL,
                             params={'symbol': sym, 'scale': 240, 'ma': 'no', 'datalen': DATALEN},
                             proxies=PROXIES, timeout=15, headers=HEADERS)
            data = r.json()
            if not data:
                return 'empty', 0
            rows = []
            prev = None
            for d in data:
                try:
                    o, h, l, c, v = float(d['open']), float(d['high']), float(d['low']), float(d['close']), float(d['volume'])
                except (KeyError, ValueError):
                    continue
                pct = round((c - prev) / prev * 100, 4) if prev else 0.0
                rows.append({'date': d['day'], 'code': code, 'open': o, 'close': c,
                             'high': h, 'low': l, 'volume': v, 'pctChg': pct,
                             'preclose': prev if prev else '', 'adjustflag': 'qfq'})
                prev = c
            if not rows:
                return 'empty', 0
            pd.DataFrame(rows).to_csv(out_file, index=False, encoding='utf-8-sig')
            return 'ok', len(rows)
        except Exception:
            if attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
    return 'fail', 0


def run(kind, shard='', limit=0):
    fn = 'universe_mainboard.json' if kind == 'stock' else 'universe_etf.json'
    with open(os.path.join(UNIVERSE_DIR, fn), encoding='utf-8') as f:
        items = json.load(f)['stocks' if kind == 'stock' else 'etfs']

    # 分片
    if shard:
        idx, total = map(int, shard.split('/'))
        items = [it for i, it in enumerate(items) if i % total == idx]
    if limit:
        items = items[:limit]

    out_dir = STOCK_DIR if kind == 'stock' else ETF_DIR
    suffix = '_daily.csv' if kind == 'stock' else '.csv'
    log_file = os.path.join(BASE, f'sina_{kind}.log')
    log = open(log_file, 'a', encoding='utf-8')

    def plog(msg):
        print(msg, flush=True)
        log.write(time.strftime('%H:%M:%S ') + msg + '\n')
        log.flush()

    plog(f"\n===== 新浪下载 {kind}: {len(items)} 只 (分片{shard or 'all'}) =====")
    stats = {'ok': 0, 'skip': 0, 'empty': 0, 'fail': 0}
    t0 = time.time()
    fails = []

    for i, item in enumerate(items, 1):
        code = item['code']
        status, rows = download_one(code, out_dir, f'{code}{suffix}')
        stats[status] = stats.get(status, 0) + 1
        if status == 'fail':
            fails.append(code)
        time.sleep(0.1)
        if i % 100 == 0 or i == len(items):
            plog(f"  进度 {i}/{len(items)} | 成功{stats['ok']} 跳过{stats['skip']} "
                 f"空{stats['empty']} 失败{stats['fail']} | 耗时{time.time()-t0:.0f}s")

    summary = {'kind': kind, 'shard': shard or 'all', 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
               'total': len(items), 'stats': stats, 'fail_codes': fails,
               'elapsed': round(time.time()-t0, 1), 'datalen': DATALEN}
    tag = shard.replace('/', '_') if shard else 'all'
    with open(os.path.join(BASE, f'sina_{kind}_result_{tag}.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    plog(f"===== 完成 {kind}: 成功{stats['ok']} 失败{stats['fail']} 耗时{time.time()-t0:.0f}s =====")
    log.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--type', choices=['stock', 'etf'], required=True)
    ap.add_argument('--shard', default='')
    ap.add_argument('--limit', type=int, default=0)
    args = ap.parse_args()
    run(args.type, args.shard, args.limit)

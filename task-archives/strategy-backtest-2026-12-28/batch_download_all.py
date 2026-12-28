#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全量主板股票 + ETF 历史行情批量下载器
- 主板股票(3193): baostock 前复权日K（字段丰富，含PE/PB/PS）
- ETF/LOF(1755): 腾讯 fqkline 接口 前复权日K（东财被限流，baostock不支持ETF）

特性：断点续传、失败重试、分片运行、进度日志、汇总报告

用法：
  python batch_download_all.py --type stock             # 下载全部主板股票
  python batch_download_all.py --type etf               # 下载全部ETF
  python batch_download_all.py --type stock --shard 0/4 # 第0片(共4片)
  python batch_download_all.py --type all --shard 0/4   # 股票+ETF第0片
"""
import os
import sys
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

START_DATE = '2007-01-01'  # 20年+完整历史
END_DATE = time.strftime('%Y-%m-%d')
PROXIES = None  # 不使用代理

# 腾讯分段（每段约1.5年，避免700根上限截断早期数据）
TX_SEGMENTS = [
    ('2005-01-01', '2006-12-31'),  # ETF早期数据
    ('2007-01-01', '2008-12-31'),  # 股票起始年
    ('2009-01-01', '2010-12-31'),
    ('2011-01-01', '2012-12-31'),
    ('2013-01-01', '2014-12-31'),
    ('2015-01-01', '2016-12-31'),
    ('2017-01-01', '2018-12-31'),
    ('2019-01-01', '2020-12-31'),
    ('2021-01-01', '2022-12-31'),
    ('2023-01-01', '2024-12-31'),
    ('2025-01-01', END_DATE),
]
# 腾讯K线多域名备份（web.前缀会被反爬封；主域名被封后自动切备用）
TX_HOSTS = [
    'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get',
    'https://ifzq.gtimg.cn/appstock/app/fqkline/get',
]
TX_HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://gu.qq.com'}
REQUEST_INTERVAL = 0.2  # 限速间隔（秒），避免触发反爬

# baostock 股票字段
BS_FIELDS = ('date,code,open,high,low,close,preclose,volume,amount,'
             'adjustflag,turn,tradestatus,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM,isST')

# 注释：baostock实际使用腾讯数据，仅支持2007年后的股票数据


def load_universe(kind):
    fn = 'universe_mainboard.json' if kind == 'stock' else 'universe_etf.json'
    with open(os.path.join(UNIVERSE_DIR, fn), encoding='utf-8') as f:
        d = json.load(f)
    key = 'stocks' if kind == 'stock' else 'etfs'
    return d[key]


def to_bs_code(code):
    """6开头->sh, 0/3开头->sz"""
    return ('sh.' if code.startswith('6') else 'sz.') + code


def to_tx_code(code):
    """6/5开头->sh, 0/3/1开头->sz"""
    return ('sh' if code.startswith(('6', '5')) else 'sz') + code


def fetch_tx_kline(tx_code, s, e, tries=3):
    """腾讯单段K线，多域名自动切换，返回 list of [date,open,close,high,low,volume,...]"""
    params = {'param': f'{tx_code},day,{s},{e},700,qfq'}
    for attempt in range(tries):
        # 轮换域名：主域名失败后自动用备用
        url = TX_HOSTS[attempt % len(TX_HOSTS)]
        try:
            r = requests.get(url, params=params, proxies=PROXIES, timeout=20,
                             headers=TX_HEADERS)
            r.raise_for_status()
            j = r.json()
            dat = j.get('data', {})
            if isinstance(dat, dict):
                node = dat.get(tx_code, {})
                k = node.get('qfqday') or node.get('day') or []
                if k:
                    return k
            return []
        except Exception:
            if attempt < tries - 1:
                time.sleep(0.8 * (attempt + 1))
    return None


def download_stock_tencent(code, retries=2):
    """腾讯分段下载单只股票20年前复权日K"""
    out_file = os.path.join(STOCK_DIR, f'{code}_daily.csv')
    if os.path.exists(out_file) and os.path.getsize(out_file) > 1000:
        return 'skip', 0

    tx_code = to_tx_code(code)
    allrows = {}
    for attempt in range(retries):
        allrows = {}
        ok = True
        for s, e in TX_SEGMENTS:
            k = fetch_tx_kline(tx_code, s, e)
            if k is None:
                ok = False
                break
            for row in k:
                if len(row) >= 6:
                    allrows[row[0]] = row
        if ok and allrows:
            break
        time.sleep(1.0)

    if not allrows:
        return 'fail', 0

    rows = []
    prev_close = None
    for d in sorted(allrows.keys()):
        item = allrows[d]
        o, c, h, l, v = float(item[1]), float(item[2]), float(item[3]), float(item[4]), float(item[5])
        pct = round((c - prev_close) / prev_close * 100, 4) if prev_close else 0.0
        rows.append({'date': d, 'code': code, 'open': o, 'high': h, 'low': l, 'close': c,
                     'preclose': prev_close if prev_close else '', 'volume': v,
                     'pctChg': pct, 'adjustflag': 'qfq'})
        prev_close = c

    df = pd.DataFrame(rows)
    df.to_csv(out_file, index=False, encoding='utf-8-sig')
    return 'ok', len(df)


def download_etf_tencent(code, retries=2):
    """腾讯分段下载单只ETF前复权日K（支持2005年至今）"""
    out_file = os.path.join(ETF_DIR, f'{code}.csv')
    if os.path.exists(out_file) and os.path.getsize(out_file) > 500:
        return 'skip', 0

    tx_code = to_tx_code(code)
    allrows = {}
    for attempt in range(retries):
        allrows = {}
        ok = True
        for s, e in TX_SEGMENTS:
            k = fetch_tx_kline(tx_code, s, e)
            if k is None:
                ok = False
                break
            for row in k:
                if len(row) >= 6:
                    allrows[row[0]] = row
        if ok and allrows:
            break
        time.sleep(1.0)

    if not allrows:
        return 'fail', 0

    rows = []
    prev_close = None
    for d in sorted(allrows.keys()):
        item = allrows[d]
        o, c, h, l, v = float(item[1]), float(item[2]), float(item[3]), float(item[4]), float(item[5])
        pct = round((c - prev_close) / prev_close * 100, 4) if prev_close else 0.0
        rows.append({'date': d, 'code': code, 'open': o, 'close': c, 'high': h, 'low': l,
                     'volume': v, 'pctChg': pct, 'preclose': prev_close if prev_close else '',
                     'adjustflag': 'qfq'})
        prev_close = c

    df = pd.DataFrame(rows)
    df.to_csv(out_file, index=False, encoding='utf-8-sig')
    return 'ok', len(df)


def apply_shard(items, shard):
    """分片: shard='0/4' 表示第0片共4片"""
    if not shard:
        return items
    idx, total = map(int, shard.split('/'))
    return [it for i, it in enumerate(items) if i % total == idx]


def run(kind, shard='', limit=0):
    items = load_universe(kind)
    items = apply_shard(items, shard)
    if limit:
        items = items[:limit]

    is_stock = kind == 'stock'
    name = '主板股票' if is_stock else 'ETF'
    log_file = os.path.join(BASE, f'download_{kind}.log')
    log = open(log_file, 'a', encoding='utf-8')

    def plog(msg):
        print(msg, flush=True)
        log.write(time.strftime('%H:%M:%S ') + msg + '\n')
        log.flush()

    plog(f"\n===== 开始下载 {name}: {len(items)} 只 (分片={shard or '全部'}) =====")

    stats = {'ok': 0, 'skip': 0, 'empty': 0, 'fail': 0}
    total_rows = 0
    t0 = time.time()
    fail_codes = []

    for i, item in enumerate(items, 1):
        code = item['code']
        nm = item.get('name', '')
        if is_stock:
            status, rows = download_stock_tencent(code)
        else:
            status, rows = download_etf_tencent(code)
        stats[status] = stats.get(status, 0) + 1
        total_rows += rows
        if status == 'fail':
            fail_codes.append(code)
        time.sleep(REQUEST_INTERVAL)
        if i % 50 == 0 or i == len(items):
            elapsed = time.time() - t0
            plog(f"  进度 {i}/{len(items)} | 成功{stats['ok']} 跳过{stats['skip']} "
                 f"空{stats['empty']} 失败{stats['fail']} | 耗时{elapsed:.0f}s")

    elapsed = time.time() - t0
    summary = {
        'kind': kind, 'shard': shard or 'all', 'run_time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'total': len(items), 'stats': stats, 'total_rows': total_rows,
        'elapsed_sec': round(elapsed, 1), 'fail_codes': fail_codes,
        'start_date': START_DATE, 'end_date': END_DATE
    }
    # 保存分片结果
    sf = os.path.join(BASE, f'download_{kind}_result_{shard.replace("/", "_") if shard else "all"}.json')
    with open(sf, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    plog(f"===== 完成 {name} | 成功{stats['ok']} 跳过{stats['skip']} 空{stats['empty']} "
         f"失败{stats['fail']} | 总行数{total_rows} | 耗时{elapsed:.0f}s =====")
    plog(f"结果文件: {sf}")
    log.close()
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--type', choices=['stock', 'etf', 'all'], default='all')
    ap.add_argument('--shard', default='', help='分片 如 0/4')
    ap.add_argument('--limit', type=int, default=0, help='限制数量(测试用)')
    args = ap.parse_args()

    if args.type == 'all':
        run('stock', args.shard, args.limit)
        run('etf', args.shard, args.limit)
    else:
        run(args.type, args.shard, args.limit)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
获取全量证券清单（新浪 Market_Center 接口，经本地代理）
- hs_a      : 全量A股 -> 筛选主板(沪600/601/603/605 + 深000/001/002/003)
- etf_hq_fund: 全量ETF/LOF基金
输出 output/wudim_data/universe/universe_mainboard.json / universe_etf.json
"""
import os
import json
import time
import requests

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, 'output', 'wudim_data', 'universe')
os.makedirs(OUT_DIR, exist_ok=True)

PROXIES = {'http': 'http://127.0.0.1:61744', 'https': 'http://127.0.0.1:61744'}
URL = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData'
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'}


def fetch_node_all(node, page_size=100, max_pages=200, tries=5):
    """分页拉取某节点的全部清单"""
    all_rows = []
    for page in range(1, max_pages + 1):
        params = {'page': page, 'num': page_size, 'sort': 'symbol', 'asc': 1,
                  'node': node, 'symbol': ''}
        data = None
        for t in range(tries):
            try:
                r = requests.get(URL, params=params, proxies=PROXIES,
                                 timeout=20, headers=HEADERS)
                r.raise_for_status()
                data = r.json()
                break
            except Exception as e:
                if t == tries - 1:
                    raise RuntimeError(f"node={node} page={page} 连续失败: {e}")
                time.sleep(2 * (t + 1))
        if not data:
            break
        n = len(data)
        if n == 0:
            break
        all_rows.extend(data)
        if page % 10 == 0 or n < page_size:
            print(f"  [{node}] page={page} 本页{n} 累计{len(all_rows)}", flush=True)
        if n < page_size:
            break
        time.sleep(0.15)
    return all_rows


def main():
    # 1. 全量A股
    print("=== 拉取全量A股(hs_a) ===", flush=True)
    hs = fetch_node_all('hs_a')
    print(f"  全量A股: {len(hs)} 只", flush=True)

    # 主板筛选
    def is_mainboard(code):
        return code.startswith(('600', '601', '603', '605', '000', '001', '002', '003'))

    mainboard = []
    for r in hs:
        code = str(r.get('code', '')).zfill(6)
        if is_mainboard(code):
            mainboard.append({'code': code, 'name': r.get('name', ''),
                              'symbol': r.get('symbol', '')})
    mainboard.sort(key=lambda x: x['code'])
    sh = [r for r in mainboard if r['code'].startswith('6')]
    sz = [r for r in mainboard if r['code'].startswith('0')]
    print(f"  主板股票: {len(mainboard)} (沪{len(sh)} + 深{len(sz)})", flush=True)

    mb_out = {
        'source': '新浪 Market_Center.getHQNodeData (hs_a)',
        'fetch_time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'total_a_shares': len(hs),
        'mainboard_count': len(mainboard),
        'sh_main': len(sh), 'sz_main': len(sz),
        'stocks': mainboard
    }
    mb_path = os.path.join(OUT_DIR, 'universe_mainboard.json')
    with open(mb_path, 'w', encoding='utf-8') as f:
        json.dump(mb_out, f, ensure_ascii=False, indent=2)
    print(f"  保存: {mb_path}", flush=True)

    # 2. 全量ETF
    print("\n=== 拉取全量ETF(etf_hq_fund) ===", flush=True)
    etf_rows = fetch_node_all('etf_hq_fund')
    print(f"  全量ETF/LOF: {len(etf_rows)} 只", flush=True)

    etfs = []
    seen = set()
    for r in etf_rows:
        code = str(r.get('code', '')).zfill(6)
        if code.startswith(('5', '1')) and code not in seen:
            seen.add(code)
            etfs.append({'code': code, 'name': r.get('name', ''),
                         'symbol': r.get('symbol', '')})
    etfs.sort(key=lambda x: x['code'])
    print(f"  有效ETF/LOF: {len(etfs)} 只", flush=True)

    etf_out = {
        'source': '新浪 Market_Center.getHQNodeData (etf_hq_fund)',
        'fetch_time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'etf_count': len(etfs),
        'etfs': etfs
    }
    etf_path = os.path.join(OUT_DIR, 'universe_etf.json')
    with open(etf_path, 'w', encoding='utf-8') as f:
        json.dump(etf_out, f, ensure_ascii=False, indent=2)
    print(f"  保存: {etf_path}", flush=True)

    print("\n=== 汇总 ===", flush=True)
    print(f"主板股票: {len(mainboard)} 只 (沪{len(sh)} + 深{len(sz)})", flush=True)
    print(f"ETF/LOF: {len(etfs)} 只", flush=True)


if __name__ == '__main__':
    main()

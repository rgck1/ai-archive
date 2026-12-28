#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
获取全量证券清单：主板股票 + ETF
- 主板股票：通过 efinance get_realtime_quotes（带重试）
- ETF：通过东财 clist 接口直接拉取（efinance不带ETF清单接口）
输出 universe_mainboard.json / universe_etf.json
"""
import os
import json
import time
import warnings
import requests
import efinance as ef

warnings.filterwarnings('ignore')

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, 'output', 'wudim_data', 'universe')
os.makedirs(OUT_DIR, exist_ok=True)


def retry_call(fn, name, tries=5, delay=3):
    """带重试的调用"""
    for i in range(1, tries + 1):
        try:
            return fn()
        except Exception as e:
            print(f"  [{name}] 第{i}/{tries}次失败: {type(e).__name__}: {str(e)[:80]}")
            if i < tries:
                time.sleep(delay)
    raise RuntimeError(f"{name} 连续{tries}次失败")


def fetch_stock_universe():
    """获取全量A股，筛选主板"""
    print("=== 获取全量A股行情清单 ===")
    df = retry_call(lambda: ef.stock.get_realtime_quotes(), "get_realtime_quotes", tries=6, delay=4)
    print(f"  全量行情: {len(df)} 条")

    records = []
    for _, r in df.iterrows():
        code = str(r['股票代码']).zfill(6)
        name = str(r.get('股票名称', ''))
        records.append({'code': code, 'name': name})

    # 主板：沪市 600/601/603/605 + 深市 000/001/002/003
    mainboard = [r for r in records if r['code'].startswith(
        ('600', '601', '603', '605', '000', '001', '002', '003'))]

    sh = [r for r in mainboard if r['code'].startswith('6')]
    sz = [r for r in mainboard if r['code'].startswith('0')]
    print(f"  主板股票: {len(mainboard)} (沪市{len(sh)} + 深市{len(sz)})")

    out = {
        'source': 'efinance get_realtime_quotes',
        'fetch_time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'total_quotes': len(records),
        'mainboard_count': len(mainboard),
        'sh_main': len(sh), 'sz_main': len(sz),
        'stocks': sorted(mainboard, key=lambda x: x['code'])
    }
    path = os.path.join(OUT_DIR, 'universe_mainboard.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"  保存: {path}")
    return out


def fetch_etf_universe():
    """通过东财接口获取全量ETF清单"""
    print("\n=== 获取全量ETF清单(东财clist) ===")
    url = "https://push2.eastmoney.com/api/qt/clist/get"
    # ETF板块: b:MK0021(沪ETF) b:MK0022(深ETF) b:MK0023(沪LOF) b:MK0024(深LOF)
    params = {
        'pn': 1, 'pz': 20000, 'po': 1, 'np': 1, 'fltt': 2, 'invt': 2,
        'fid': 'f12',
        'fs': 'b:MK0021,b:MK0022,b:MK0023,b:MK0024',
        'fields': 'f12,f14'
    }

    def do_fetch():
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data['data']['diff']

    diff = retry_call(do_fetch, "eastmoney ETF clist", tries=6, delay=4)
    print(f"  东财返回: {len(diff)} 条")

    etfs = []
    for item in diff:
        code = str(item.get('f12', '')).zfill(6)
        name = str(item.get('f14', ''))
        # 只保留真正的ETF/LOF基金代码（5/1开头），剔除异常代码
        if code.startswith(('5', '1')):
            etfs.append({'code': code, 'name': name})

    # 去重
    seen = set()
    uniq = []
    for e in etfs:
        if e['code'] not in seen:
            seen.add(e['code'])
            uniq.append(e)
    uniq.sort(key=lambda x: x['code'])
    print(f"  有效ETF/LOF: {len(uniq)} 只")

    out = {
        'source': '东方财富 clist (MK0021-24)',
        'fetch_time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'etf_count': len(uniq),
        'etfs': uniq
    }
    path = os.path.join(OUT_DIR, 'universe_etf.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"  保存: {path}")
    return out


if __name__ == '__main__':
    mb = fetch_stock_universe()
    etf = fetch_etf_universe()
    print("\n=== 汇总 ===")
    print(f"主板股票: {mb['mainboard_count']} 只 (沪{mb['sh_main']} + 深{mb['sz_main']})")
    print(f"ETF/LOF: {etf['etf_count']} 只")

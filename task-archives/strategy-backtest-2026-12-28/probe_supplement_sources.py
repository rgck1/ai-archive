#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探测 baostock 批量财务/日历/成分/分红接口与巨潮公告接口可用性"""
import time, sys, json

def t(name, fn):
    t0 = time.time()
    try:
        res = fn()
        print(f'[OK] {name}: {res} | {time.time()-t0:.1f}s', flush=True)
    except Exception as e:
        print(f'[FAIL] {name}: {type(e).__name__} {str(e)[:100]} | {time.time()-t0:.1f}s', flush=True)

try:
    import baostock as bs
    lg = bs.login()
    print('baostock login:', lg.error_code, lg.error_msg, flush=True)
except Exception as e:
    print('baostock import/login FAIL:', e, flush=True)
    bs = None

def run_rs(rs, limit=5):
    rows = []
    while rs.error_code == '0' and rs.next() and len(rows) < limit:
        rows.append(rs.get_row_data())
    return rs.error_code, rs.fields, rows

def count_rs(rs):
    n = 0
    while rs.error_code == '0' and rs.next():
        n += 1
    return n

if bs:
    t('trade_dates', lambda: run_rs(bs.query_trade_dates(start_date='2026-01-01', end_date='2026-12-31')))
    t('hs300_stocks', lambda: run_rs(bs.query_hs300_stocks(date='2026-12-21')))
    t('zz500_stocks', lambda: run_rs(bs.query_zz500_stocks(date='2026-12-21')))
    t('sz50_stocks', lambda: run_rs(bs.query_sz50_stocks(date='2026-12-21')))
    t('dividend_2025', lambda: run_rs(bs.query_dividend_data(code='sh.600519', year='2025', yearType='report')))
    t('profit_2025Q3', lambda: run_rs(bs.query_profit_data(code='sh.600519', year=2025, quarter=3)))
    t('balance_2025Q3', lambda: run_rs(bs.query_balance_data(code='sh.600519', year=2025, quarter=3)))
    t('cashflow_2025Q3', lambda: run_rs(bs.query_cash_flow_data(code='sh.600519', year=2025, quarter=3)))
    t('growth_2025Q3', lambda: run_rs(bs.query_growth_data(code='sh.600519', year=2025, quarter=3)))
    t('dupont_2025Q3', lambda: run_rs(bs.query_dupont_data(code='sh.600519', year=2025, quarter=3)))
    t('profit_all_2025Q3_count', lambda: count_rs(bs.query_profit_data(code='', year=2025, quarter=3)))
    bs.logout()

# 巨潮公告接口（走环境代理）
import urllib.request, urllib.parse
def cninfo():
    url = 'https://www.cninfo.com.cn/new/hisAnnouncement/query'
    data = urllib.parse.urlencode({
        'pageNum': 1, 'pageSize': 10, 'column': 'szse', 'tabName': 'fulltext',
        'plate': '', 'stock': '', 'searchkey': '', 'secid': '', 'category': '',
        'trade': '', 'seDate': '2026-12-01~2026-12-22', 'sortName': '', 'sortType': '',
        'isHLtitle': 'true'
    }).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={
        'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.cninfo.com.cn/new/disclosure/stock',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'
    })
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.loads(r.read().decode('utf-8'))
        return f"total={j.get('totalAnnouncement')}, sample={str(j.get('announcements', [{}])[0])[:160]}"
t('cninfo_announcement', cninfo)

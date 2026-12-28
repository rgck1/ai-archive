#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""速度探测：baostock估值历史、财务批量、新浪行业/两融、东财解封情况"""
import time, requests, json

def t(name, fn):
    t0=time.time()
    try:
        r=fn(); print(f'[OK] {name}: {str(r)[:180]} | {time.time()-t0:.2f}s', flush=True)
    except Exception as e:
        print(f'[FAIL] {name}: {type(e).__name__} {str(e)[:80]} | {time.time()-t0:.2f}s', flush=True)

import baostock as bs
bs.login()
def val_hist():
    t0=time.time()
    rs=bs.query_history_k_data_plus('sh.600519','date,peTTM,pbMRQ,psTTM',start_date='2020-01-01',end_date='2026-12-22',frequency='d',adjustflag='3')
    n=0
    while rs.error_code=='0' and rs.next(): n+=1
    return f'{n}行'
t('baostock估值历史8年单只', val_hist)

def fin_batch():
    codes=['sh.600000','sh.600011','sh.600015','sh.600016','sh.600018','sh.600019','sh.600020','sh.600022','sh.600023','sh.600025']
    n=0
    for c in codes:
        rs=bs.query_profit_data(code=c,year=2025,quarter=3)
        while rs.error_code=='0' and rs.next(): n+=1
    return f'10只={n}行'
t('baostock财务10只', fin_batch)
bs.logout()

h={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn'}
def sina_ind():
    url='https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData'
    r=requests.get(url,params={'page':1,'num':3,'sort':'symbol','asc':1,'node':'sw2_271001','symbol':''},timeout=12,headers=h)
    return f'{r.status_code} {r.text[:160]}'
t('新浪申万行业节点', sina_ind)

def em():
    r=requests.get('https://push2.eastmoney.com/api/qt/clist/get',params={'pn':1,'pz':3,'fs':'m:0+t:6','fields':'f12,f14'},timeout=10,headers={'User-Agent':'Mozilla/5.0'})
    return f'{r.status_code} {r.text[:120]}'
t('东财是否解封', em)

def cninfo_stock():
    url='https://www.cninfo.com.cn/new/hisAnnouncement/query'
    data={'pageNum':1,'pageSize':5,'column':'sse','tabName':'fulltext','stock':'600519,9900023641','seDate':'2025-01-01~2026-12-22'}
    r=requests.post(url,data=data,timeout=12,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.cninfo.com.cn/'})
    j=r.json()
    return f'total={j.get("totalAnnouncement")}'
t('巨潮按股票公告', cninfo_stock)

def sina_margin():
    url='https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MarginTrading.getRZRQ'
    r=requests.get(url,params={'date':'2026-12-22','page':1,'num':5},timeout=12,headers=h)
    return f'{r.status_code} {r.text[:160]}'
t('新浪两融', sina_margin)

def sina_f10_holder():
    url='https://vip.stock.finance.sina.com.cn/corp/go.php/vCI_StockHolder/stockid/000001.phtml'
    r=requests.get(url,timeout=12,headers=h)
    r.encoding='gbk'
    has = '股东户数' in r.text
    return f'{r.status_code} len={len(r.text)} 股东户数={has}'
t('新浪F10股东户数', sina_f10_holder)

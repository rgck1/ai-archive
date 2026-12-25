#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按代码/名称导出指定股票或ETF的完整日K明细到单个Excel文件。

用法示例：
  python export_to_excel.py --codes 000001,600519,510300
  python export_to_excel.py --codes 000001,600519 --merge
  python export_to_excel.py --names 银行,证券 --limit-name 20

输出：output/wudim_data/excel/自选标的_YYYYMMDD_HHMM.xlsx
"""

import os
import csv
import json
import argparse
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, 'output', 'wudim_data')
STOCK_DIR = os.path.join(DATA_DIR, 'mainboard_stocks')
ETF_DIR = os.path.join(DATA_DIR, 'etf_universe')
UNIV_DIR = os.path.join(DATA_DIR, 'universe')
OUT_DIR = os.path.join(DATA_DIR, 'excel')
os.makedirs(OUT_DIR, exist_ok=True)

import xlsxwriter

HEADERS = ['日期', '代码', '名称', '开盘', '收盘', '最高', '最低', '成交量', '涨跌幅(%)', '昨收', '复权标志']


def fnum(s):
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load_map():
    st = json.load(open(os.path.join(UNIV_DIR, 'universe_mainboard.json'), encoding='utf-8'))['stocks']
    et = json.load(open(os.path.join(UNIV_DIR, 'universe_etf.json'), encoding='utf-8'))['etfs']
    return {x['code']: x['name'] for x in st + et}, st + et


def find_csv(code):
    for d, sfx in [(STOCK_DIR, '_daily.csv'), (ETF_DIR, '.csv')]:
        p = os.path.join(d, f'{code}{sfx}')
        if os.path.exists(p):
            return p
    return None


def write_rows(ws, code, name, fmt_hdr, r0=0):
    for c, h in enumerate(HEADERS):
        ws.write(r0, c, h, fmt_hdr)
    p = find_csv(code)
    r = r0 + 1
    if p:
        with open(p, 'r', encoding='utf-8-sig', newline='') as f:
            rd = csv.reader(f)
            next(rd, None)
            for row in rd:
                if len(row) < 6:
                    continue
                ws.write_string(r, 0, row[0])
                ws.write_string(r, 1, code)
                ws.write_string(r, 2, name)
                for c, idx in [(3, 2), (4, 3), (5, 4), (6, 5), (7, 6), (8, 7), (9, 8)]:
                    v = fnum(row[idx]) if idx < len(row) else None
                    if v is None:
                        ws.write_blank(r, c, None)
                    else:
                        ws.write_number(r, c, v)
                ws.write_string(r, 10, row[9] if len(row) > 9 and row[9] else 'qfq')
                r += 1
    return r - r0 - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--codes', help='逗号分隔的6位代码，如 000001,600519,510300')
    ap.add_argument('--names', help='逗号分隔的名称关键词（模糊匹配）')
    ap.add_argument('--limit-name', type=int, default=20, help='名称匹配最多取几只')
    ap.add_argument('--merge', action='store_true', help='合并到单个sheet，不按标的分sheet')
    ap.add_argument('--out', help='自定义输出文件路径')
    args = ap.parse_args()

    name_map, universe = load_map()
    codes = []
    if args.codes:
        codes += [c.strip() for c in args.codes.split(',') if c.strip()]
    if args.names:
        kws = [k.strip() for k in args.names.split(',') if k.strip()]
        matched = [x['code'] for x in universe if any(k in x['name'] for k in kws)]
        codes += matched[:args.limit_name]
    codes = list(dict.fromkeys(codes))
    if not codes:
        print('未指定任何有效代码，请用 --codes 或 --names')
        return

    out = args.out or os.path.join(OUT_DIR, f'自选标的_{time.strftime("%Y%m%d_%H%M")}.xlsx')
    wb = xlsxwriter.Workbook(out, {'constant_memory': True})
    fmt_hdr = wb.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': '#FFFFFF',
                             'border': 1, 'align': 'center'})
    total = 0
    if args.merge or len(codes) > 250:
        ws = wb.add_worksheet('合并明细')
        for c, w in enumerate([12, 10, 16, 10, 10, 10, 10, 14, 12, 10, 10]):
            ws.set_column(c, c, w)
        ws.freeze_panes(1, 0)
        r = 0
        for code in codes:
            n = write_rows(ws, code, name_map.get(code, ''), fmt_hdr, r)
            if n:
                r += n + 1
                total += n
    else:
        for code in codes[:250]:
            nm = name_map.get(code, '')
            sh = f'{code}_{nm}'[:31].replace(':', '').replace('\\', '').replace('/', '')
            ws = wb.add_worksheet(sh)
            for c, w in enumerate([12, 10, 10, 10, 10, 14, 12, 10, 10]):
                ws.set_column(c + 2, c + 2, w)
            ws.set_column(0, 0, 12)
            ws.set_column(1, 1, 10)
            ws.freeze_panes(1, 0)
            total += write_rows(ws, code, nm, fmt_hdr)
    wb.close()
    print(f'已导出 {len(codes)} 只标的、{total:,} 行 -> {out} ({os.path.getsize(out)/1024/1024:.2f} MB)')


if __name__ == '__main__':
    main()

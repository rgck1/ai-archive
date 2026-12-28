#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将全市场主板股票与ETF日线CSV整理为Excel工作簿。

产出结构（output/wudim_data/excel/）：
  1. A股全市场数据总览.xlsx      —— 汇总统计 + 主板股票目录 + ETF目录 + 字段说明 + 使用说明
  2. 明细/主板股票_YYYY.xlsx      —— 按年份拆分的主板股票前复权日K（单sheet < 104万行）
  3. 明细/ETF_YYYY.xlsx          —— 按年份拆分的ETF前复权日K
  4. 明细/_manifest.json         —— 明细文件清单与行数统计

设计要点：
  - 使用 xlsxwriter constant_memory 模式，支持百万行级流式写入，内存占用恒定
  - 按年份 + 类别拆分，规避 Excel 单sheet 1,048,576 行上限
  - 保留全部10个原始字段，并补充「名称」列便于阅读
"""

import os
import csv
import json
import time
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, 'output', 'wudim_data')
STOCK_DIR = os.path.join(DATA_DIR, 'mainboard_stocks')
ETF_DIR = os.path.join(DATA_DIR, 'etf_universe')
UNIV_DIR = os.path.join(DATA_DIR, 'universe')
OUT_DIR = os.path.join(DATA_DIR, 'excel')
DETAIL_DIR = os.path.join(OUT_DIR, '明细')

os.makedirs(DETAIL_DIR, exist_ok=True)

import xlsxwriter

HEADERS = ['日期', '代码', '名称', '开盘', '收盘', '最高', '最低', '成交量', '涨跌幅(%)', '昨收', '复权标志']
CSV_COLS = ['date', 'code', 'open', 'close', 'high', 'low', 'volume', 'pctChg', 'preclose', 'adjustflag']

# 总览目录列
CATALOG_HEADERS = [
    '代码', '名称', '市场', '交易所', '交易日数', '起始日期', '结束日期',
    '区间首日收盘', '最新收盘', '区间涨跌幅(%)', '近20日均成交量', '近20日均涨跌幅(%)',
    '数据质量', '数据来源'
]


def load_universe():
    st = json.load(open(os.path.join(UNIV_DIR, 'universe_mainboard.json'), encoding='utf-8'))
    et = json.load(open(os.path.join(UNIV_DIR, 'universe_etf.json'), encoding='utf-8'))
    return st['stocks'], et['etfs']


def fnum(s):
    """安全转float，空值返回None"""
    if s is None or s == '':
        return None
    try:
        return float(s)
    except ValueError:
        return None


def scan_catalog(items, data_dir, suffix):
    """扫描所有CSV，生成目录统计行，并按年份缓存行索引"""
    catalog = []
    year_stats = defaultdict(lambda: {'rows': 0, 'files': 0})
    # 明细文件按年份流式写入时还需名称映射，这里直接返回
    for item in items:
        code = item['code']
        fname = f'{code}{suffix}'
        path = os.path.join(data_dir, fname)
        if not os.path.exists(path):
            catalog.append([code, item['name'], '', '', 0, '', '', None, None, None, None, None, '缺失', ''])
            continue
        n = 0
        dmin, dmax = None, None
        first_close, last_close = None, None
        last20_vol, last20_pct = [], []
        years = set()
        with open(path, 'r', encoding='utf-8-sig', newline='') as f:
            rd = csv.reader(f)
            next(rd, None)
            for row in rd:
                if len(row) < 5:
                    continue
                d = row[0]
                if not d:
                    continue
                row = row + [''] * (10 - len(row))  # 兼容早期列数不足的记录
                n += 1
                if dmin is None or d < dmin:
                    dmin = d
                    first_close = fnum(row[3])
                if dmax is None or d > dmax:
                    dmax = d
                last_close = fnum(row[3])
                yr = d[:4]
                if yr not in years:
                    years.add(yr)
                    year_stats[yr]['files'] += 1
                year_stats[yr]['rows'] += 1
                v = fnum(row[5])
                if v is not None:
                    last20_vol.append(v)
                p = fnum(row[7])
                if p is not None:
                    last20_pct.append(p)
                if len(last20_vol) > 20:
                    last20_vol.pop(0)
                if len(last20_pct) > 20:
                    last20_pct.pop(0)
        mkt = '沪市' if code.startswith('6') or code.startswith('5') else '深市'
        exch = '上交所' if mkt == '沪市' else '深交所'
        pct = round((last_close / first_close - 1) * 100, 2) if (first_close and last_close) else None
        avg_vol = round(sum(last20_vol) / len(last20_vol), 2) if last20_vol else None
        avg_pct = round(sum(last20_pct) / len(last20_pct), 3) if last20_pct else None
        quality = '有效' if n >= 100 else ('偏少' if n > 0 else '空')
        # 数据来源标记：腾讯8年数据 vs 新浪6年数据
        src = '腾讯(8年)' if (dmin and dmin < '2020-01-01') else '新浪(6年)'
        catalog.append([
            code, item['name'], mkt, exch, n, dmin, dmax,
            first_close, last_close, pct, avg_vol, avg_pct, quality, src
        ])
    return catalog, dict(year_stats)


def write_overview(stocks, etfs, sc, ec, sy, ey, t0):
    path = os.path.join(OUT_DIR, 'A股全市场数据总览.xlsx')
    wb = xlsxwriter.Workbook(path, {'constant_memory': False})
    fmt_title = wb.add_format({'bold': True, 'font_size': 15, 'font_color': '#1F4E79'})
    fmt_hdr = wb.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': '#FFFFFF',
                             'border': 1, 'align': 'center', 'valign': 'vcenter'})
    fmt_cell = wb.add_format({'border': 1, 'valign': 'vcenter'})
    fmt_num = wb.add_format({'border': 1, 'num_format': '#,##0.00'})
    fmt_int = wb.add_format({'border': 1, 'num_format': '#,##0'})
    fmt_pct = wb.add_format({'border': 1, 'num_format': '0.00'})
    fmt_note = wb.add_format({'text_wrap': True, 'valign': 'top'})

    # ---- Sheet 1: 汇总统计 ----
    ws = wb.add_worksheet('汇总统计')
    ws.set_column('A:A', 22)
    ws.set_column('B:M', 16)
    ws.write('A1', 'A股全市场行情数据总览', fmt_title)
    ws.write('A2', f'生成时间：{time.strftime("%Y-%m-%d %H:%M:%S")}  |  复权方式：前复权(qfq)  |  数据频率：日线')
    hdr = ['类别', '标的数量', '有效(≥100行)', '偏少(<100行)', '总行数', '起始日期', '结束日期', '年份覆盖']
    for c, h in enumerate(hdr):
        ws.write(3, c, h, fmt_hdr)
    s_valid = sum(1 for r in sc if r[12] == '有效')
    s_less = sum(1 for r in sc if r[12] == '偏少')
    e_valid = sum(1 for r in ec if r[12] == '有效')
    e_less = sum(1 for r in ec if r[12] == '偏少')
    s_rows = sum(r[4] for r in sc)
    e_rows = sum(r[4] for r in ec)
    all_dates = [r[5] for r in sc + ec if r[5]] + [r[6] for r in sc + ec if r[6]]
    rows = [
        ['主板股票', len(sc), s_valid, s_less, s_rows,
         min(all_dates), max(all_dates), f'{min(sy)}~{max(sy)}'],
        ['ETF/LOF', len(ec), e_valid, e_less, e_rows,
         min(r[5] for r in ec if r[5]), max(r[6] for r in ec if r[6]), f'{min(ey)}~{max(ey)}'],
        ['合计', len(sc) + len(ec), s_valid + e_valid, s_less + e_less, s_rows + e_rows,
         min(all_dates), max(all_dates), f'{min(list(sy) + list(ey))}~{max(list(sy) + list(ey))}'],
    ]
    for i, r in enumerate(rows, 4):
        for c, v in enumerate(r):
            ws.write(i, c, v, fmt_int if isinstance(v, int) else fmt_cell)
    ws.write('A9', '数据来源与口径说明', fmt_title)
    notes = [
        '1. 清单来源：新浪 Market_Center.getHQNodeData（hs_a 主板筛选 + etf_hq_fund）',
        '2. 行情来源：腾讯 fqkline 前复权日K（早期约 2000 只，覆盖 2018-2026）+ 新浪 K线接口（补齐剩余，覆盖 2020-10 至 2026-12）',
        '3. 东方财富接口在本环境被限流，efinance/akshare 未用于实际下载；baostock 长区间下载较慢，未用于全量',
        '4. 「偏少」文件非下载失败：股票为次新股（上市时间短），ETF 多为 158 开头封闭式/定开基金（交易清淡）',
        '5. 明细数据按「年份 + 类别」拆分为 18 个 Excel 文件，位于「明细」子目录，规避单表 1,048,576 行上限',
        '6. 「总览」中每只标的均含区间首末收盘价、区间涨跌幅、近20日均成交量/涨跌幅，可直接筛选排序',
    ]
    for i, t in enumerate(notes, 10):
        ws.write(i, 0, t, fmt_note)
        ws.set_row(i, 24)

    # ---- Sheet 2/3: 目录 ----
    for name, cat, widths in [
        ('主板股票目录', sc, [10, 14, 8, 9, 10, 13, 13, 13, 12, 13, 16, 16, 10, 13]),
        ('ETF目录', ec, [10, 16, 8, 9, 10, 13, 13, 13, 12, 13, 16, 16, 10, 13]),
    ]:
        ws = wb.add_worksheet(name)
        for c, w in enumerate(widths):
            ws.set_column(c, c, w)
        for c, h in enumerate(CATALOG_HEADERS):
            ws.write(0, c, h, fmt_hdr)
        for r_idx, row in enumerate(cat, 1):
            for c, v in enumerate(row):
                if v is None or v == '':
                    ws.write_blank(r_idx, c, None, fmt_cell)
                elif isinstance(v, (int, float)) and c not in (0,):
                    ws.write_number(r_idx, c, v, fmt_num if c in (7, 8, 10, 11) else fmt_int)
                else:
                    ws.write_string(r_idx, c, str(v), fmt_cell)
        ws.freeze_panes(1, 0)
        ws.autofilter(0, 0, len(cat), len(CATALOG_HEADERS) - 1)

    # ---- Sheet 4: 字段说明 ----
    ws = wb.add_worksheet('字段说明')
    ws.set_column('A:A', 20)
    ws.set_column('B:B', 16)
    ws.set_column('C:C', 60)
    for c, h in enumerate(['明细字段', '类型', '说明']):
        ws.write(0, c, h, fmt_hdr)
    desc = [
        ['日期', '字符串', '交易日期 YYYY-MM-DD'],
        ['代码', '字符串', '6位证券代码，保留前导零（如 000001）'],
        ['名称', '字符串', '证券简称，来自新浪全量清单'],
        ['开盘', '数值', '前复权开盘价（元）'],
        ['收盘', '数值', '前复权收盘价（元）'],
        ['最高', '数值', '前复权最高价（元）'],
        ['最低', '数值', '前复权最低价（元）'],
        ['成交量', '数值', '成交股数（股）'],
        ['涨跌幅(%)', '数值', '当日涨跌幅百分比'],
        ['昨收', '数值', '前复权昨收价（元），首日为空'],
        ['复权标志', '字符串', 'qfq = 前复权'],
    ]
    for i, r in enumerate(desc, 1):
        for c, v in enumerate(r):
            ws.write(i, c, v, fmt_cell)

    # ---- Sheet 5: 使用说明 ----
    ws = wb.add_worksheet('使用说明')
    ws.set_column('A:A', 110)
    lines = [
        '【文件结构】',
        '  A股全市场数据总览.xlsx  —— 本文件，用于快速检索标的、查看覆盖率与质量',
        '  明细/主板股票_YYYY.xlsx  —— 按年份拆分的主板股票日K明细（9个文件）',
        '  明细/ETF_YYYY.xlsx       —— 按年份拆分的ETF日K明细（9个文件）',
        '',
        '【快速用法】',
        '  1. 查某只股票/ETF的概况：在「主板股票目录」或「ETF目录」用筛选/搜索代码或名称',
        '  2. 查某年行情：打开「明细」下对应年份与类别的文件，按代码列筛选',
        '  3. 批量导出指定标的：运行 export_to_excel.py --codes 000001,600519,510300',
        '  4. 原始CSV位置：output/wudim_data/mainboard_stocks/ 与 output/wudim_data/etf_universe/',
        '',
        '【注意事项】',
        '  - 单只标的明细 Excel 建议用脚本按代码导出，直接在百万行明细中筛选较慢',
        '  - 区间涨跌幅按前复权首末收盘价计算，未考虑分红再投资',
        '  - 部分标的起始日期为 2020-10-20（新浪补齐批次），其余为 2018-01-02（腾讯批次）',
    ]
    for i, t in enumerate(lines):
        ws.write(i, 0, t, fmt_note)

    wb.close()
    print(f'[总览] {path}  ({os.path.getsize(path)/1024/1024:.2f} MB, {time.time()-t0:.1f}s)', flush=True)
    return path


def write_detail_year(kind, year, items, data_dir, suffix, name_map, t0):
    """流式写入某一类别某一年的明细 Excel"""
    out = os.path.join(DETAIL_DIR, f'{kind}_{year}.xlsx')
    if os.path.exists(out):
        return 0, out
    wb = xlsxwriter.Workbook(out, {'constant_memory': True})
    ws = wb.add_worksheet(kind)
    widths = [12, 10, 15, 10, 10, 10, 10, 14, 12, 10, 10]
    for c, w in enumerate(widths):
        ws.set_column(c, c, w)
    fmt_hdr = wb.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': '#FFFFFF',
                             'border': 1, 'align': 'center'})
    for c, h in enumerate(HEADERS):
        ws.write(0, c, h, fmt_hdr)
    ws.freeze_panes(1, 0)

    r_idx = 1
    for item in items:
        code = item['code']
        path = os.path.join(data_dir, f'{code}{suffix}')
        if not os.path.exists(path):
            continue
        nm = name_map.get(code, '')
        with open(path, 'r', encoding='utf-8-sig', newline='') as f:
            rd = csv.reader(f)
            next(rd, None)
            for row in rd:
                if len(row) < 6 or not row[0] or not row[0].startswith(year):
                    continue
                ws.write_string(r_idx, 0, row[0])
                ws.write_string(r_idx, 1, code)
                ws.write_string(r_idx, 2, nm)
                for c, idx in [(3, 2), (4, 3), (5, 4), (6, 5), (7, 6)]:
                    v = fnum(row[idx]) if idx < len(row) else None
                    if v is None:
                        ws.write_blank(r_idx, c, None)
                    else:
                        ws.write_number(r_idx, c, v)
                for c, idx in [(8, 7), (9, 8)]:
                    v = fnum(row[idx]) if idx < len(row) else None
                    if v is None:
                        ws.write_blank(r_idx, c, None)
                    else:
                        ws.write_number(r_idx, c, v)
                ws.write_string(r_idx, 10, row[9] if len(row) > 9 and row[9] else 'qfq')
                r_idx += 1
    ws.autofilter(0, 0, max(r_idx - 1, 1), len(HEADERS) - 1)
    wb.close()
    sz = os.path.getsize(out) / 1024 / 1024
    print(f'  [明细] {kind}_{year}.xlsx : {r_idx-1:,}行, {sz:.1f}MB, 累计{time.time()-t0:.0f}s', flush=True)
    return r_idx - 1, out


def main():
    t0 = time.time()
    stocks, etfs = load_universe()
    print(f'扫描目录: 主板{len(stocks)}只, ETF{len(etfs)}只 ...', flush=True)
    sc, sy = scan_catalog(stocks, STOCK_DIR, '_daily.csv')
    ec, ey = scan_catalog(etfs, ETF_DIR, '.csv')
    print(f'扫描完成: 股票{sum(r[4] for r in sc):,}行, ETF{sum(r[4] for r in ec):,}行, {time.time()-t0:.1f}s', flush=True)

    write_overview(stocks, etfs, sc, ec, sy, ey, t0)

    name_map = {x['code']: x['name'] for x in stocks + etfs}
    years = sorted(set(sy) | set(ey))
    manifest = {'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'files': []}
    for yr in years:
        if yr in sy:
            cnt, p = write_detail_year('主板股票', yr, stocks, STOCK_DIR, '_daily.csv', name_map, t0)
            manifest['files'].append({'year': yr, 'kind': '主板股票', 'rows': cnt,
                                      'file': os.path.basename(p), 'size_mb': round(os.path.getsize(p)/1024/1024, 2)})
        if yr in ey:
            cnt, p = write_detail_year('ETF', yr, etfs, ETF_DIR, '.csv', name_map, t0)
            manifest['files'].append({'year': yr, 'kind': 'ETF', 'rows': cnt,
                                      'file': os.path.basename(p), 'size_mb': round(os.path.getsize(p)/1024/1024, 2)})
    with open(os.path.join(DETAIL_DIR, '_manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f'\n全部完成，总耗时 {time.time()-t0:.1f}s', flush=True)
    print(f'总览文件: {os.path.join(OUT_DIR, "A股全市场数据总览.xlsx")}', flush=True)


if __name__ == '__main__':
    main()

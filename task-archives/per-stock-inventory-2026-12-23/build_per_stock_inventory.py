#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
逐只标的核验已下载资料，生成三列表格：股票名称/代码 — 已下载内容 — 备注。
仅依据实际存在的文件与字段，缺失或无法判断的一律标注「未明确」，不做推测。

输出：
  output/wudim_data/excel/逐只股票已下载资料清单.xlsx
  output/wudim_data/excel/逐只股票已下载资料清单.md
"""

import os
import csv
import json
import glob
import re
import time
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'output', 'wudim_data')
OUT = os.path.join(DATA, 'excel')
os.makedirs(OUT, exist_ok=True)

import xlsxwriter

STOCK_DIR = os.path.join(DATA, 'mainboard_stocks')
ETF_DIR = os.path.join(DATA, 'etf_universe')
EXP_DIR = os.path.join(DATA, 'core_stocks_expanded')
FLOW_DIR = os.path.join(DATA, 'core_stocks')
PRAC_DIR = os.path.join(DATA, 'practical_data')
BAK_DIR = os.path.join(BASE, 'multi_source_backup')
COMP_DIR = os.path.join(DATA, 'comprehensive_data')


def file_stat(path, date_idx=0):
    """返回 (行数, 最小日期, 最大日期)，空文件返回 (0, '', '')"""
    if not os.path.exists(path):
        return 0, '', ''
    n, dmin, dmax = 0, None, None
    with open(path, 'r', encoding='utf-8-sig', newline='') as f:
        rd = csv.reader(f)
        next(rd, None)
        for row in rd:
            if len(row) <= date_idx or not row[date_idx]:
                continue
            n += 1
            d = row[date_idx]
            if dmin is None or d < dmin:
                dmin = d
            if dmax is None or d > dmax:
                dmax = d
    return n, dmin or '', dmax or ''


def main():
    t0 = time.time()
    st = json.load(open(os.path.join(DATA, 'universe', 'universe_mainboard.json'), encoding='utf-8'))['stocks']
    et = json.load(open(os.path.join(DATA, 'universe', 'universe_etf.json'), encoding='utf-8'))['etfs']
    items = [('主板股票', x) for x in st] + [('ETF/LOF', x) for x in et]

    # 预扫描综合主力资金流（按代码汇总行数与日期）
    mf = defaultdict(lambda: [0, None, None])
    mf_path = os.path.join(COMP_DIR, 'main_fund_flow.csv')
    if os.path.exists(mf_path):
        with open(mf_path, 'r', encoding='utf-8-sig', newline='') as f:
            rd = csv.DictReader(f)
            for row in rd:
                c = row.get('股票代码', '').strip()
                d = row.get('日期', '').strip()
                if not c:
                    continue
                v = mf[c]
                v[0] += 1
                v[1] = d if v[1] is None or d < v[1] else v[1]
                v[2] = d if v[2] is None or d > v[2] else v[2]

    # 预建索引：目录 -> {code: filename}
    def idx(folder, pattern):
        out = {}
        for p in glob.glob(os.path.join(folder, pattern)):
            m = re.search(r'(\d{6})', os.path.basename(p))
            if m:
                out[m.group(1)] = os.path.basename(p)
        return out

    i_exp = idx(EXP_DIR, '*_daily.csv')
    i_flow = idx(FLOW_DIR, '*_fund_flow.csv')
    i_prac = idx(PRAC_DIR, '*_daily.csv')
    i_bak = idx(BAK_DIR, '*_baostock_backup.csv')

    rows = []
    stats = defaultdict(int)
    for kind, item in items:
        code, name = item['code'], item['name']
        downloaded = []
        notes = []

        if kind == '主板股票':
            p = os.path.join(STOCK_DIR, f'{code}_daily.csv')
            n, dmin, dmax = file_stat(p)
            if n:
                downloaded.append(f'全市场日线行情(前复权)：{os.path.basename(p)}（{n:,}行，{dmin}~{dmax}）')
                quality = '有效' if n >= 100 else '偏少'
                batch = '腾讯8年批次' if dmin < '2020-01-01' else '新浪6年批次'
                notes.append(f'日线{quality}；{batch}')
                stats[f'stock_daily_{quality}'] += 1
            else:
                notes.append('日线行情：未明确（无对应文件）')

            # 核心股扩展日线（含估值字段）
            if code in i_exp:
                fn = i_exp[code]
                n, dmin, dmax = file_stat(os.path.join(EXP_DIR, fn))
                downloaded.append(f'核心股扩展日线(含PE/PB/PS/换手率等)：{fn}（{n:,}行，{dmin}~{dmax}）')
                stats['core_expanded'] += 1

            # 核心股资金流
            if code in i_flow:
                fn = i_flow[code]
                n, dmin, dmax = file_stat(os.path.join(FLOW_DIR, fn))
                downloaded.append(f'核心股资金流(主力/超大/大/中/小单净额)：{fn}（{n:,}行，{dmin}~{dmax}）')
                notes.append('资金流文件「股票名称」列为占位符(如「股票000001」)、数据来源未明确')
                stats['core_fund_flow'] += 1

            # 综合主力资金流（深市52只样本）
            if code in mf:
                n, dmin, dmax = mf[code]
                downloaded.append(f'综合主力资金流(含涨跌幅与五档净额净占比)：main_fund_flow.csv（{n:,}行，{dmin}~{dmax}）')
                stats['comp_fund_flow'] += 1

            # 实用日线
            if code in i_prac:
                fn = i_prac[code]
                n, dmin, dmax = file_stat(os.path.join(PRAC_DIR, fn))
                downloaded.append(f'实用批次日线：{fn}（{n:,}行，{dmin}~{dmax}）')
                stats['practical_daily'] += 1

            # 多源备份
            if code in i_bak:
                fn = i_bak[code]
                n, dmin, dmax = file_stat(os.path.join(BAK_DIR, fn))
                downloaded.append(f'baostock备份日线(含估值字段)：{fn}（{n:,}行，{dmin}~{dmax}）')
                stats['baostock_backup'] += 1

        else:  # ETF
            p = os.path.join(ETF_DIR, f'{code}.csv')
            n, dmin, dmax = file_stat(p)
            if n:
                downloaded.append(f'全市场ETF日线行情(前复权)：{os.path.basename(p)}（{n:,}行，{dmin}~{dmax}）')
                quality = '有效' if n >= 100 else '偏少'
                batch = '腾讯8年批次' if dmin < '2020-01-01' else '新浪6年批次'
                notes.append(f'日线{quality}；{batch}')
                stats[f'etf_daily_{quality}'] += 1
            else:
                notes.append('ETF日线行情：未明确（无对应文件）')

        if not downloaded:
            content = '未明确（无对应文件）'
        else:
            content = '；\n'.join(downloaded)
        notes.append('其他资料（财务/股东/公告/研报/分红/融资融券/交易日历等）：未明确（无逐只对应文件）')
        rows.append([f'{name}/{code}', content, '；'.join(notes)])
        stats['total'] += 1

    # ---- 写 Excel ----
    xlsx = os.path.join(OUT, '逐只股票已下载资料清单.xlsx')
    wb = xlsxwriter.Workbook(xlsx, {'constant_memory': True})
    ws = wb.add_worksheet('逐只已下载资料')
    fmt_hdr = wb.add_format({'bold': True, 'bg_color': '#1F4E79', 'font_color': '#FFFFFF',
                             'border': 1, 'align': 'center', 'valign': 'vcenter'})
    fmt_cell = wb.add_format({'border': 1, 'valign': 'top', 'text_wrap': True})
    ws.set_column('A:A', 24)
    ws.set_column('B:B', 96)
    ws.set_column('C:C', 68)
    for c, h in enumerate(['股票名称/代码', '已下载内容', '备注']):
        ws.write(0, c, h, fmt_hdr)
    ws.freeze_panes(1, 0)
    for r_idx, row in enumerate(rows, 1):
        for c, v in enumerate(row):
            ws.write_string(r_idx, c, v, fmt_cell)
    ws.autofilter(0, 0, len(rows), 2)
    wb.close()

    # ---- 写 Markdown ----
    md = os.path.join(OUT, '逐只股票已下载资料清单.md')
    with open(md, 'w', encoding='utf-8') as f:
        f.write('# 逐只股票/ETF 已下载资料清单\n\n')
        f.write('核验基准：`A股全市场数据总览.xlsx`（主板股票 3,193 只 + ETF/LOF 1,755 只 = 4,948 只）。\n')
        f.write('核验方式：逐只检查本地实际文件，记录真实文件名、行数与日期范围；缺失或无法判断项一律标注「未明确」，不做推测。\n\n')
        f.write('## 全局共享数据（非逐只文件，适用于全表）\n\n')
        f.write('| 资料项 | 实际文件 | 覆盖范围 | 备注 |\n|---|---|---|---|\n')
        f.write('| 指数日线行情 | `comprehensive_data/index_daily_data.csv` | 12个指数，68,198行，1990-12-19~2026-12 | 含上证指数、沪深300、中证500、创业板指等 |\n')
        f.write('| 指数日线(实用批次) | `practical_data/{000001,000300,000852,000905,399006}_index.csv` | 5个指数，各1,690行 | 与上项存在重叠 |\n')
        f.write('| 全量证券清单 | `universe/universe_mainboard.json`、`universe/universe_etf.json` | 主板3,193 + ETF1,755 | 新浪接口拉取 |\n')
        f.write('| 整理后的Excel总览与明细 | `excel/A股全市场数据总览.xlsx`、`excel/明细/*.xlsx` | 6,636,170行 | 由本批CSV整理生成 |\n')
        f.write('| 交易日历 | 未明确（无对应文件） | 未明确 | 可从日线日期反推，但未单独下载 |\n\n')
        f.write('## 逐只明细表\n\n')
        f.write('| 股票名称/代码 | 已下载内容 | 备注 |\n|---|---|---|\n')
        for a, b, c in rows:
            b2 = b.replace('\n', '<br>').replace('|', '\\|')
            c2 = c.replace('\n', '<br>').replace('|', '\\|')
            f.write(f'| {a} | {b2} | {c2} |\n')

    print(f'完成: {len(rows):,} 行, 耗时 {time.time()-t0:.1f}s', flush=True)
    print(f'  {xlsx} ({os.path.getsize(xlsx)/1024/1024:.2f} MB)', flush=True)
    print(f'  {md} ({os.path.getsize(md)/1024/1024:.2f} MB)', flush=True)
    for k, v in sorted(stats.items()):
        print(f'  {k}: {v:,}', flush=True)


if __name__ == '__main__':
    main()

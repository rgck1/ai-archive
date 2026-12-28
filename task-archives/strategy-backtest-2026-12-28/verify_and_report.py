#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载完成后校验数据质量并生成最终报告"""
import os
import json
import glob
import time
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
STOCK_DIR = os.path.join(BASE, 'output', 'wudim_data', 'mainboard_stocks')
ETF_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe')
UNIVERSE_DIR = os.path.join(BASE, 'output', 'wudim_data', 'universe')

def check_files(directory, pattern, min_rows=100):
    """校验目录下CSV文件的数据质量"""
    files = glob.glob(os.path.join(directory, pattern))
    ok = 0
    bad = []
    total_rows = 0
    date_min, date_max = None, None
    for f in files:
        try:
            df = pd.read_csv(f)
            if len(df) < min_rows or 'date' not in df.columns:
                bad.append((os.path.basename(f), f'行数{len(df)}不足'))
                continue
            ok += 1
            total_rows += len(df)
            dmin, dmax = df['date'].min(), df['date'].max()
            date_min = dmin if date_min is None or dmin < date_min else date_min
            date_max = dmax if date_max is None or dmax > date_max else date_max
        except Exception as e:
            bad.append((os.path.basename(f), str(e)[:50]))
    return {
        'file_count': len(files), 'valid': ok, 'invalid': len(bad),
        'total_rows': total_rows, 'date_min': date_min, 'date_max': date_max,
        'bad_samples': bad[:20]
    }

def main():
    print("=== 数据质量校验 ===", flush=True)
    stock = check_files(STOCK_DIR, '*_daily.csv')
    etf = check_files(ETF_DIR, '*.csv')
    print(f"主板股票: 文件{stock['file_count']} 有效{stock['valid']} 无效{stock['invalid']} "
          f"总行数{stock['total_rows']} 区间{stock['date_min']}~{stock['date_max']}", flush=True)
    print(f"ETF/LOF: 文件{etf['file_count']} 有效{etf['valid']} 无效{etf['invalid']} "
          f"总行数{etf['total_rows']} 区间{etf['date_min']}~{etf['date_max']}", flush=True)

    # 清单对比（哪些没下到）
    with open(os.path.join(UNIVERSE_DIR, 'universe_mainboard.json'), encoding='utf-8') as f:
        mb = json.load(f)
    with open(os.path.join(UNIVERSE_DIR, 'universe_etf.json'), encoding='utf-8') as f:
        eu = json.load(f)

    downloaded_stock = set(os.path.basename(f).replace('_daily.csv', '')
                           for f in glob.glob(os.path.join(STOCK_DIR, '*_daily.csv')))
    downloaded_etf = set(os.path.basename(f).replace('.csv', '')
                         for f in glob.glob(os.path.join(ETF_DIR, '*.csv')))

    missing_stock = [s['code'] for s in mb['stocks'] if s['code'] not in downloaded_stock]
    missing_etf = [e['code'] for e in eu['etfs'] if e['code'] not in downloaded_etf]
    print(f"\n未下载股票: {len(missing_stock)} 只", flush=True)
    print(f"未下载ETF: {len(missing_etf)} 只", flush=True)

    report = {
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'data_source': '腾讯 fqkline (前复权日K) + 新浪清单',
        'note': '东财接口(push2.eastmoney.com)被限流，故改用腾讯/新浪接口；efinance已安装但因数据源限流未用于实际下载',
        'mainboard_stocks': stock,
        'etf': etf,
        'coverage': {
            'stock_target': mb['mainboard_count'],
            'stock_downloaded': len(downloaded_stock),
            'stock_missing': len(missing_stock),
            'stock_missing_codes': missing_stock[:100],
            'etf_target': eu['etf_count'],
            'etf_downloaded': len(downloaded_etf),
            'etf_missing': len(missing_etf),
            'etf_missing_codes': missing_etf[:100],
        }
    }
    rp = os.path.join(BASE, 'output', 'wudim_data', 'final_download_report.json')
    with open(rp, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n报告保存: {rp}", flush=True)

if __name__ == '__main__':
    main()

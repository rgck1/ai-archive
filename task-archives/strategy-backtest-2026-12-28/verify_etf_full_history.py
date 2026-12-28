#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量ETF完整历史数据完整性验证"""
import os
import json
import time
from collections import Counter
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
UNIVERSE_FILE = os.path.join(BASE, 'output', 'wudim_data', 'universe', 'universe_etf.json')
ETF_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe')
PROGRESS_FILE = os.path.join(BASE, 'etf_full_history_progress.json')
OUT_FILE = os.path.join(BASE, 'etf_full_history_verification.json')

EXPECTED_COLS = ['date', 'code', 'open', 'close', 'high', 'low', 'volume', 'pctChg', 'preclose', 'adjustflag']
MIN_START = '2007-01-01'


def main():
    codes = [e['code'] for e in json.load(open(UNIVERSE_FILE, encoding='utf-8'))['etfs']]
    prog = json.load(open(PROGRESS_FILE, encoding='utf-8')).get('results', {}) if os.path.exists(PROGRESS_FILE) else {}
    files = {f[:-4] for f in os.listdir(ETF_DIR) if f.endswith('.csv')}

    issues = []
    first_years = Counter()
    last_dates = Counter()
    total_rows = 0
    min_first = '9999'
    max_last = ''
    for c in codes:
        fp = os.path.join(ETF_DIR, f'{c}.csv')
        if not os.path.exists(fp):
            issues.append({'code': c, 'type': 'missing_file'})
            continue
        try:
            with open(fp, encoding='utf-8-sig') as f:
                header = f.readline().strip().split(',')
            if header != EXPECTED_COLS:
                issues.append({'code': c, 'type': 'bad_header', 'header': header})
                continue
            df = pd.read_csv(fp, dtype={'code': str})
        except Exception as e:
            issues.append({'code': c, 'type': 'read_error', 'error': str(e)})
            continue
        if len(df) == 0:
            issues.append({'code': c, 'type': 'empty_file'})
            continue
        dates = df['date'].astype(str).tolist()
        if dates != sorted(dates):
            issues.append({'code': c, 'type': 'unsorted'})
        if len(set(dates)) != len(dates):
            issues.append({'code': c, 'type': 'duplicate_dates'})
        if dates[0] < MIN_START:
            issues.append({'code': c, 'type': 'before_2007', 'first': dates[0]})
        if (df['code'].astype(str) != c).any():
            issues.append({'code': c, 'type': 'code_mismatch'})
        if (df['adjustflag'].dropna().astype(str) != 'qfq').any():
            issues.append({'code': c, 'type': 'bad_adjustflag'})
        if df[['open', 'close', 'high', 'low']].isna().any().any():
            issues.append({'code': c, 'type': 'nan_price'})
        first_years[dates[0][:4]] += 1
        last_dates[dates[-1]] += 1
        total_rows += len(df)
        min_first = min(min_first, dates[0])
        max_last = max(max_last, dates[-1])

    expected_last = last_dates.most_common(1)[0][0] if last_dates else ''

    # 最后日期落后的ETF
    stale = []
    for c in codes:
        fp = os.path.join(ETF_DIR, f'{c}.csv')
        if not os.path.exists(fp):
            continue
        try:
            with open(fp, 'rb') as f:
                f.seek(0, 2)
                sz = f.tell()
                f.seek(max(0, sz - 200))
                lines = f.read().decode('utf-8-sig').strip().splitlines()
                last = lines[-1].split(',')[0]
            if last != expected_last:
                stale.append({'code': c, 'last_date': last})
        except Exception:
            pass

    report = {
        'checked_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'universe_total': len(codes),
        'files_in_dir': len(files),
        'canonical_ok': len(codes) - len({i['code'] for i in issues}),
        'issue_count': len(issues),
        'issues': issues[:100],
        'total_rows': total_rows,
        'earliest_record': min_first,
        'latest_record': max_last,
        'market_last_trading_day': expected_last,
        'first_year_distribution': dict(sorted(first_years.items())),
        'last_date_distribution': dict(last_dates.most_common(10)),
        'stale_last_date_count': len(stale),
        'stale_last_date_sample': stale[:30],
        'progress_status': dict(Counter(v.get('status') for v in prog.values())),
    }
    with open(OUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全量 ETF 完整历史数据下载器（2007-01-01 至今）

- 覆盖范围：universe_etf.json 中全部 ETF（含传统股票ETF、债券ETF、商品ETF、跨境ETF、货币ETF等）
- 起始日：2007-01-01、成立/上市日、最早可用记录日三者中的较晚者（由数据源实际返回记录决定）
- 结束日：当前日期（最后一个可用交易日）
- 统一格式：date,code,open,close,high,low,volume,pctChg,preclose,adjustflag（前复权 qfq）
- 双数据源：腾讯 fqkline（2年分段，默认主源）+ 东方财富 push2his（单次全量，可选/兜底）
- 特性：全局限速、熔断退避、断点续传、原子写盘、失败重试

用法：
  python download_all_etf_full_history.py                    # 全量下载（自动断点续传）
  python download_all_etf_full_history.py --limit 10         # 测试前10只
  python download_all_etf_full_history.py --workers 3        # 指定并发数
  python download_all_etf_full_history.py --retry-failed     # 仅重试失败/空结果
  python download_all_etf_full_history.py --source tencent   # 仅用腾讯接口
"""
import os
import sys
import json
import time
import argparse
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import pandas as pd
import requests

warnings.filterwarnings('ignore')

BASE = os.path.dirname(os.path.abspath(__file__))
UNIVERSE_FILE = os.path.join(BASE, 'output', 'wudim_data', 'universe', 'universe_etf.json')
ETF_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe')
BACKUP_DIR = os.path.join(BASE, 'output', 'wudim_data', 'etf_universe_backup_20261226')
PROGRESS_FILE = os.path.join(BASE, 'etf_full_history_progress.json')
REPORT_FILE = os.path.join(BASE, 'etf_full_history_download_report.json')
LOG_FILE = os.path.join(BASE, 'download_all_etf_full_history.log')

MIN_START = '2007-01-01'
END_DATE = date.today().strftime('%Y-%m-%d')
COLUMNS = ['date', 'code', 'open', 'close', 'high', 'low', 'volume', 'pctChg', 'preclose', 'adjustflag']

EM_URL = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'
EM_HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://quote.eastmoney.com/'}
TX_HOSTS = [
    'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',
    'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get',
    'https://ifzq.gtimg.cn/appstock/app/fqkline/get',
]
TX_HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://gu.qq.com'}

_print_lock = threading.Lock()
_request_lock = threading.Lock()
_progress_lock = threading.Lock()
_progress = {}
_last_request_ts = 0.0
_min_interval = 0.28          # 全局最小请求间隔（秒）
_consec_err = 0               # 连续网络错误计数
_circuit_until = 0.0          # 熔断解除时间戳
_stats = {'ok': 0, 'empty': 0, 'fail': 0}


def plog(msg):
    with _print_lock:
        print(msg, flush=True)
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')


def throttle():
    """全局限速 + 熔断等待"""
    global _last_request_ts, _circuit_until
    while True:
        now = time.time()
        if now < _circuit_until:
            wait = _circuit_until - now
            plog(f'  熔断退避中，等待 {wait:.0f}s ...')
            time.sleep(min(wait, 30))
            continue
        with _request_lock:
            gap = time.time() - _last_request_ts
            if gap < _min_interval:
                time.sleep(_min_interval - gap)
            _last_request_ts = time.time()
        return


def note_error():
    """记录网络错误并在连续失败时触发熔断"""
    global _consec_err, _circuit_until
    with _request_lock:
        _consec_err += 1
        if _consec_err >= 10:
            pause = 120 if _consec_err < 25 else 300
            _circuit_until = time.time() + pause
            plog(f'  连续网络错误 {_consec_err} 次，熔断暂停 {pause}s')
            _consec_err = 0


def note_success():
    global _consec_err
    with _request_lock:
        _consec_err = 0


def build_segments():
    segs = []
    y = 2007
    while y <= int(END_DATE[:4]):
        s = f'{y}-01-01'
        e = min(f'{y + 1}-12-31', END_DATE)
        segs.append((s, e))
        y += 2
    return segs


SEGMENTS = build_segments()


def to_tx_code(code):
    return ('sh' if code.startswith(('6', '5')) else 'sz') + code


def to_em_secid(code):
    return ('1.' if code.startswith(('6', '5')) else '0.') + code


def fetch_eastmoney(code, tries=4):
    """东方财富单次全量前复权K线。返回 ('ok'|'empty'|'error', dict)"""
    params = {
        'secid': to_em_secid(code),
        'fields1': 'f1,f2,f3,f4,f5,f6',
        'fields2': 'f51,f52,f53,f54,f55,f56,f57',
        'klt': '101', 'fqt': '1', 'beg': '20070101', 'end': END_DATE.replace('-', ''), 'lmt': '10000',
    }
    for attempt in range(tries):
        throttle()
        try:
            r = requests.get(EM_URL, params=params, headers=EM_HEADERS, timeout=25)
            r.raise_for_status()
            d = (r.json().get('data') or {})
            kl = d.get('klines') or []
            out = {}
            for line in kl:
                p = line.split(',')
                if len(p) >= 6 and MIN_START <= p[0] <= END_DATE:
                    try:
                        out[p[0]] = (float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5]))
                    except (ValueError, TypeError):
                        continue
            note_success()
            return ('ok' if out else 'empty', out)
        except Exception:
            note_error()
            if attempt < tries - 1:
                time.sleep(1.0 * (attempt + 1))
    return 'error', {}


def fetch_tx_segment(tx_code, s, e, tries=2):
    """腾讯单段K线。返回 ('ok'|'empty'|'error', list)"""
    params = {'param': f'{tx_code},day,{s},{e},700,qfq'}
    for attempt in range(tries):
        throttle()
        url = TX_HOSTS[attempt % len(TX_HOSTS)]
        try:
            r = requests.get(url, params=params, headers=TX_HEADERS, timeout=20)
            r.raise_for_status()
            j = r.json()
            dat = j.get('data', {})
            node = dat.get(tx_code, {}) if isinstance(dat, dict) else {}
            k = node.get('qfqday') or node.get('day') or []
            # 仅保留落在请求区间内的记录（newfqkline 可能返回超出区间的700根）
            k = [row for row in k if len(row) >= 6 and s <= row[0] <= e]
            note_success()
            return ('ok' if k else 'empty', k)
        except Exception:
            note_error()
            if attempt < tries - 1:
                time.sleep(0.8)
    return 'error', None


def fetch_tencent_all(code):
    """腾讯分段兜底（自最新区间回溯至上市前空区间）"""
    tx_code = to_tx_code(code)
    out = {}
    had_error = False
    segs_used = 0
    for s, e in reversed(SEGMENTS):
        status, k = fetch_tx_segment(tx_code, s, e)
        segs_used += 1
        if status == 'error':
            had_error = True
            continue
        if status == 'empty':
            break
        for row in k:
            if len(row) >= 6 and MIN_START <= row[0] <= END_DATE:
                try:
                    out[row[0]] = (float(row[1]), float(row[2]), float(row[3]),
                                   float(row[4]), float(row[5]))
                except (ValueError, TypeError, IndexError):
                    continue
    return ('ok' if out else ('fail' if had_error else 'empty')), out, segs_used


def load_existing_canonical(file_path, code):
    """读取已有的同格式前复权数据（仅补充极少数日期缺口）"""
    if not os.path.exists(file_path):
        return {}
    try:
        df = pd.read_csv(file_path, encoding='utf-8-sig', dtype={'code': str})
        if not {'date', 'open', 'close', 'high', 'low', 'volume'}.issubset(set(df.columns)):
            return {}
        if 'adjustflag' in df.columns and (df['adjustflag'].dropna().astype(str) != 'qfq').any():
            return {}
        out = {}
        for _, r in df.iterrows():
            d = str(r['date'])[:10]
            if d < MIN_START or d > END_DATE:
                continue
            try:
                out[d] = (float(r['open']), float(r['close']), float(r['high']),
                          float(r['low']), float(r['volume']))
            except (ValueError, TypeError):
                continue
        return out
    except Exception:
        return {}


def save_atomic(file_path, rows):
    tmp = file_path + '.tmp'
    pd.DataFrame(rows, columns=COLUMNS).to_csv(tmp, index=False, encoding='utf-8-sig')
    os.replace(tmp, file_path)
    return len(rows)


def download_one_etf(code, source='auto', force=False):
    out_file = os.path.join(ETF_DIR, f'{code}.csv')
    allrows = {}
    segs_used = 0
    src_used = 'none'

    if source in ('auto', 'eastmoney'):
        st, data = fetch_eastmoney(code)
        if st == 'ok':
            allrows = data
            src_used = 'eastmoney'
        if st == 'error' and source == 'auto':
            st2, data2, segs_used = fetch_tencent_all(code)
            if st2 == 'ok':
                allrows = data2
                src_used = 'tencent'
    if not allrows and source in ('auto', 'tencent'):
        st2, data2, segs_used = fetch_tencent_all(code)
        if st2 == 'ok':
            allrows = data2
            src_used = 'tencent'

    if not allrows:
        return {'code': code, 'status': 'fail', 'rows': 0, 'first_date': '',
                'last_date': '', 'source': src_used}

    if not force:
        old = load_existing_canonical(out_file, code)
        for d, vals in old.items():
            if d not in allrows:
                allrows[d] = vals

    rows = []
    prev_close = None
    for d in sorted(allrows.keys()):
        o, c, h, l, v = allrows[d]
        pct = round((c - prev_close) / prev_close * 100, 4) if prev_close else 0.0
        rows.append({'date': d, 'code': code, 'open': o, 'close': c, 'high': h, 'low': l,
                     'volume': v, 'pctChg': pct, 'preclose': prev_close if prev_close else '',
                     'adjustflag': 'qfq'})
        prev_close = c

    n = save_atomic(out_file, rows)
    return {'code': code, 'status': 'ok', 'rows': n, 'first_date': rows[0]['date'],
            'last_date': rows[-1]['date'], 'source': src_used, 'segments': segs_used}


def save_progress():
    with _progress_lock:
        tmp = PROGRESS_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
                       'min_start': MIN_START, 'end_date': END_DATE,
                       'results': _progress}, f, ensure_ascii=False)
        os.replace(tmp, PROGRESS_FILE)


def main():
    global _min_interval
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0, help='仅处理前N只（测试用）')
    ap.add_argument('--workers', type=int, default=3, help='并发线程数')
    ap.add_argument('--interval', type=float, default=0.28, help='全局最小请求间隔(秒)')
    ap.add_argument('--source', choices=['auto', 'eastmoney', 'tencent'], default='tencent')
    ap.add_argument('--retry-failed', action='store_true', help='仅重试上次失败/空结果的ETF')
    ap.add_argument('--force', action='store_true', help='强制重新下载并覆盖，不合并旧数据')
    args = ap.parse_args()
    _min_interval = args.interval

    os.makedirs(ETF_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)

    with open(UNIVERSE_FILE, encoding='utf-8') as f:
        universe = json.load(f)['etfs']
    codes = [e['code'] for e in universe]
    if args.limit:
        codes = codes[:args.limit]

    marker = os.path.join(BACKUP_DIR, '.backup_done')
    if not os.path.exists(marker):
        n_backup = 0
        for fn in os.listdir(ETF_DIR):
            if fn.endswith('.csv'):
                src, dst = os.path.join(ETF_DIR, fn), os.path.join(BACKUP_DIR, fn)
                if not os.path.exists(dst):
                    with open(src, 'rb') as fi, open(dst, 'wb') as fo:
                        while True:
                            buf = fi.read(1 << 20)
                            if not buf:
                                break
                            fo.write(buf)
                    n_backup += 1
        with open(marker, 'w') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S'))
        plog(f'已备份原有ETF文件 {n_backup} 份至 {BACKUP_DIR}')

    if os.path.exists(PROGRESS_FILE):
        try:
            old = json.load(open(PROGRESS_FILE, encoding='utf-8'))
            if old.get('min_start') == MIN_START and old.get('end_date') == END_DATE:
                _progress.update(old.get('results', {}))
        except Exception:
            pass

    todo = []
    for c in codes:
        r = _progress.get(c)
        if args.retry_failed:
            if r and r.get('status') == 'ok':
                continue
        elif r and r.get('status') == 'ok' and os.path.exists(os.path.join(ETF_DIR, f'{c}.csv')):
            continue
        todo.append(c)

    plog(f"===== 开始全量ETF完整历史下载 | 标的池 {len(codes)} 只 | 本次待处理 {len(todo)} 只 | "
         f"区间 {MIN_START} ~ {END_DATE} | 主源 {args.source} | 并发 {args.workers} | 间隔 {args.interval}s =====")
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(download_one_etf, c, args.source, args.force): c for c in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            c = futs[fut]
            try:
                res = fut.result()
            except Exception as e:
                res = {'code': c, 'status': 'fail', 'rows': 0, 'first_date': '', 'last_date': '', 'error': str(e)}
            _progress[c] = res
            _stats[res['status']] = _stats.get(res['status'], 0) + 1
            if i % 25 == 0 or i == len(todo):
                save_progress()
                el = time.time() - t0
                plog(f"  进度 {i}/{len(todo)} | 成功{_stats['ok']} 空{_stats['empty']} 失败{_stats['fail']} | "
                     f"耗时{el:.0f}s | 速率{i/el:.1f}只/s")

    save_progress()
    results = {c: _progress.get(c, {'status': 'missing'}) for c in codes}
    summary = {
        'min_start': MIN_START, 'end_date': END_DATE,
        'universe_total': len(codes), 'processed_this_run': len(todo),
        'stats': {s: sum(1 for r in results.values() if r.get('status') == s)
                  for s in ['ok', 'empty', 'fail', 'missing']},
        'total_rows': sum(r.get('rows', 0) for r in results.values()),
        'source_dist': dict(__import__('collections').Counter(r.get('source') for r in results.values())),
        'elapsed_sec': round(time.time() - t0, 1),
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'fail_codes': [c for c, r in results.items() if r.get('status') == 'fail'],
        'empty_codes': [c for c, r in results.items() if r.get('status') == 'empty'],
        'first_date_dist': {},
    }
    fd = {}
    for r in results.values():
        if r.get('status') == 'ok':
            y = r['first_date'][:4]
            fd[y] = fd.get(y, 0) + 1
    summary['first_date_dist'] = dict(sorted(fd.items()))
    with open(REPORT_FILE, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    plog(f"===== 完成 | 汇总 {json.dumps(summary['stats'], ensure_ascii=False)} | "
         f"总行数 {summary['total_rows']} | 耗时 {summary['elapsed_sec']}s =====")
    plog(f"起始年份分布: {summary['first_date_dist']}")
    if summary['fail_codes']:
        plog(f"失败代码({len(summary['fail_codes'])}): {summary['fail_codes'][:30]}")
    plog(f"报告: {REPORT_FILE}")


if __name__ == '__main__':
    main()

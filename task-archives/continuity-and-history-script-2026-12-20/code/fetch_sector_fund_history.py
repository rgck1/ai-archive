# -*- coding: utf-8 -*-
"""板块资金历史序列补数（东财 hist 接口，限流恢复后运行）

用途：为 CSCV/PBO 审计补 ≥60 交易日历史。同花顺只有当日快照，无法回溯；
      东财 stock_fund_flow_sector_hist_em 可拿日级主力/超大单/大单/中单/小单净额。

设计要点：
- --probe：单次探测限流是否恢复（只发 1 个请求），恢复返回 0，仍限流返回 2。
- 断点续抓：逐行业落盘到 sector_fund_history/<行业>.csv，已存在且行数达标则跳过。
- 限速 + 指数退避：默认请求间隔 1.5s；遇限流退避 300s/600s/1200s（3 次），
  三次仍失败则暂停并保存进度，不反复空转（避免延长限流）。
- panel 聚合：抓完合成 sector_fund_history_panel.csv（date × 行业 的主力净额矩阵，亿元）。

用法：
  python fetch_sector_fund_history.py --probe          # 探测限流
  python fetch_sector_fund_history.py                  # 全量抓（断点续抓）
  python fetch_sector_fund_history.py --sectors 银行,白酒,电力  # 指定行业
  python fetch_sector_fund_history.py --panel-only     # 仅聚合已抓的
"""
import os
import sys
import time
import json
import argparse
from datetime import datetime

import pandas as pd

try:
    import akshare as ak
except ImportError:
    ak = None

HERE = os.path.dirname(os.path.abspath(__file__))
HIST_DIR = os.path.join(HERE, 'sector_fund_history')
PANEL = os.path.join(HERE, 'sector_fund_history_panel.csv')
PROGRESS = os.path.join(HERE, 'sector_fund_history_progress.json')
SNAPSHOT = os.path.join(HERE, 'sector_fund_flow.csv')

MIN_ROWS = 60           # 每行业最少交易日（审计门槛）
DEFAULT_INTERVAL = 1.5  # 请求间隔秒
BACKOFF = [300, 600, 1200]  # 限流退避秒
LIMIT_SIGNALS = ('限流', '断开', '连接', 'timeout', 'too many', '429', 'push2')


def is_rate_limited(err):
    s = str(err).lower()
    return any(k.lower() in s for k in LIMIT_SIGNALS)


def probe():
    """单次探测限流恢复。"""
    print('[probe] 单次探测东财历史接口...')
    try:
        df = ak.stock_fund_flow_sector_hist_em(symbol='银行')
        n = len(df) if df is not None else 0
        print(f'[probe] OK — 返回 {n} 行，最新: {df["日期"].iloc[-1] if n else "?"}')
        return 0
    except Exception as e:
        msg = str(e)
        if is_rate_limited(msg):
            print(f'[probe] 仍限流 — {msg[:100]}')
            print('[probe] 请等待后再运行（首次约5分钟，反复触发可达40分钟）')
            return 2
        print(f'[probe] 其他错误 — {msg[:100]}')
        return 3


def load_sectors(specified=None):
    """确定要抓的行业列表。"""
    if specified:
        return [s.strip() for s in specified.split(',') if s.strip()]
    if os.path.exists(SNAPSHOT):
        snap = pd.read_csv(SNAPSHOT)
        return sorted(snap['name'].dropna().unique().tolist())
    return ['银行', '白酒', '电力']  # 兜底


def load_progress():
    if os.path.exists(PROGRESS):
        try:
            return json.load(open(PROGRESS, encoding='utf-8'))
        except Exception:
            pass
    return {'done': [], 'failed': [], 'updated_at': None}


def save_progress(p):
    p['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    json.dump(p, open(PROGRESS, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)


def fetch_one(symbol, interval):
    """抓一个行业，带限流退避；返回 (df or None, status)。"""
    for attempt in range(len(BACKOFF) + 1):
        try:
            df = ak.stock_fund_flow_sector_hist_em(symbol=symbol)
            if df is None or len(df) == 0:
                return None, 'empty'
            # 统一为 date 索引 + 主力净额(元→亿元) + 各单净额
            out = pd.DataFrame({
                'date': pd.to_datetime(df['日期']).dt.strftime('%Y-%m-%d'),
                'main_net_yi': pd.to_numeric(df['主力净流入-净额'], errors='coerce') / 1e8,
                'super_large_yi': pd.to_numeric(df['超大单净流入-净额'], errors='coerce') / 1e8,
                'large_yi': pd.to_numeric(df['大单净流入-净额'], errors='coerce') / 1e8,
                'medium_yi': pd.to_numeric(df['中单净流入-净额'], errors='coerce') / 1e8,
                'small_yi': pd.to_numeric(df['小单净流入-净额'], errors='coerce') / 1e8,
            })
            out = out.dropna(subset=['date']).sort_values('date')
            time.sleep(interval)
            return out, 'ok'
        except Exception as e:
            msg = str(e)
            if is_rate_limited(msg):
                if attempt < len(BACKOFF):
                    wait = BACKOFF[attempt]
                    print(f'    [限流] {symbol} 退避 {wait}s 后重试 ({attempt+1}/{len(BACKOFF)})...')
                    time.sleep(wait)
                    continue
                return None, 'rate_limited'  # 三次仍限流，保存进度退出
            print(f'    [错误] {symbol}: {msg[:80]}')
            return None, 'error'
    return None, 'error'


def build_panel():
    """把已抓行业合成 date×行业 主力净额矩阵（亿元）。"""
    if not os.path.isdir(HIST_DIR):
        print('[panel] 无历史目录'); return
    frames = {}
    for f in sorted(os.listdir(HIST_DIR)):
        if not f.endswith('.csv'):
            continue
        name = f[:-4]
        d = pd.read_csv(os.path.join(HIST_DIR, f))
        if 'date' not in d.columns or 'main_net_yi' not in d.columns:
            continue
        s = pd.to_numeric(d['main_net_yi'], errors='coerce')
        s.index = pd.to_datetime(d['date'])
        frames[name] = s
    if not frames:
        print('[panel] 无有效行业数据'); return
    panel = pd.DataFrame(frames).sort_index()
    panel.to_csv(PANEL, encoding='utf-8-sig')
    print(f'[panel] 合成 {panel.shape[1]} 行业 × {panel.shape[0]} 交易日 → {os.path.basename(PANEL)}')
    print(f'[panel] 日期范围: {panel.index[0].date()} ~ {panel.index[-1].date()}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--probe', action='store_true', help='单次探测限流是否恢复')
    ap.add_argument('--sectors', help='指定行业（逗号分隔），默认全部')
    ap.add_argument('--interval', type=float, default=DEFAULT_INTERVAL, help='请求间隔秒')
    ap.add_argument('--panel-only', action='store_true', help='仅聚合已有历史')
    ap.add_argument('--force', action='store_true', help='强制重抓已完成的行业')
    args = ap.parse_args()

    if ak is None:
        print('akshare 未安装'); sys.exit(1)

    if args.probe:
        sys.exit(probe())

    if args.panel_only:
        build_panel(); return

    os.makedirs(HIST_DIR, exist_ok=True)
    sectors = load_sectors(args.sectors)
    prog = load_progress()
    done = set(prog['done'])
    print('=' * 64)
    print(f'板块资金历史补数 — {len(sectors)} 行业，目标 ≥{MIN_ROWS} 交易日')
    print('=' * 64)

    stopped = False
    for i, sym in enumerate(sectors, 1):
        path = os.path.join(HIST_DIR, f'{sym}.csv')
        if not args.force and sym in done and os.path.exists(path):
            rows = len(pd.read_csv(path))
            if rows >= MIN_ROWS:
                print(f'[{i}/{len(sectors)}] {sym} 已存在({rows}行) 跳过')
                continue
        print(f'[{i}/{len(sectors)}] 抓 {sym}...')
        df, status = fetch_one(sym, args.interval)
        if status == 'ok' and df is not None:
            df.to_csv(path, index=False, encoding='utf-8-sig')
            done.add(sym)
            if sym in prog['failed']:
                prog['failed'].remove(sym)
            print(f'    OK {len(df)}行 ({df["date"].iloc[0]}~{df["date"].iloc[-1]})')
        else:
            if sym not in prog['failed']:
                prog['failed'].append(sym)
            print(f'    {status} — 跳过')
            if status == 'rate_limited':
                print('    [暂停] 限流未恢复，保存进度退出。稍后重跑本脚本即可断点续抓。')
                stopped = True
        prog['done'] = sorted(done)
        save_progress(prog)
        if stopped:
            break

    build_panel()
    print(f'\n完成: {len(done)}/{len(sectors)} 行业; 失败 {len(prog["failed"])} 个')
    if prog['failed']:
        print('失败列表:', ', '.join(prog['failed'][:20]))
    print('提示: 限流恢复后直接重跑本脚本，已完成的会自动跳过。')


if __name__ == '__main__':
    main()

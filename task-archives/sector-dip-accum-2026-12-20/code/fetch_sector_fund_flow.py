# -*- coding: utf-8 -*-
"""板块资金数据抓取（抗跌吸筹补数）

数据源：同花顺行业资金流（stock_fund_flow_industry_ths），不走东财，避开限流。
- 即时：当日行业涨跌幅 + 流入/流出/净额（亿元）
- 3/5/10/20日排行：阶段涨跌幅 + 阶段净额（亿元）→ 反映资金持续性

落盘：
- sector_fund_flow.csv        即时快照 [date, name, pct_chg, inflow, outflow, main_net, leader]
- sector_fund_flow_periods.csv 多周期   [date, period, name, pct_chg, main_net]

说明：同花顺接口为实时快照，仅能取当日；历史单日序列需东财 hist 接口（当前限流），
      故本脚本落盘当日快照 + 多周期，历史回溯留待限流恢复后补。
"""
import os
import sys
import time
import argparse
from datetime import datetime

import pandas as pd

try:
    import akshare as ak
except ImportError:
    ak = None

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, 'sector_fund_flow.csv')
PERIODS = os.path.join(HERE, 'sector_fund_flow_periods.csv')

PERIOD_MAP = {
    '即时': '即时',
    '3日排行': '3日',
    '5日排行': '5日',
    '10日排行': '10日',
    '20日排行': '20日',
}


def _num(s):
    """把 '3.33%' 或数值转成 float。"""
    return pd.to_numeric(pd.Series(s).astype(str).str.rstrip('%'), errors='coerce')


def fetch_snapshot():
    """即时行业资金流快照。"""
    df = ak.stock_fund_flow_industry_ths(symbol='即时')
    out = pd.DataFrame({
        'date': datetime.now().strftime('%Y-%m-%d'),
        'name': df['行业'],
        'pct_chg': _num(df['行业-涨跌幅']),
        'inflow': pd.to_numeric(df['流入资金'], errors='coerce'),
        'outflow': pd.to_numeric(df['流出资金'], errors='coerce'),
        'main_net': pd.to_numeric(df['净额'], errors='coerce'),  # 亿元
        'leader': df.get('领涨股', ''),
    })
    return out


def fetch_periods():
    """3/5/10/20 日行业资金流排行。"""
    frames = []
    for sym, label in PERIOD_MAP.items():
        if sym == '即时':
            continue
        for attempt in range(3):
            try:
                df = ak.stock_fund_flow_industry_ths(symbol=sym)
                break
            except Exception as e:
                if attempt == 2:
                    print(f'  [跳过] {sym}: {str(e)[:60]}')
                    df = None
                time.sleep(1.5)
        if df is None or len(df) == 0:
            continue
        pct = _num(df['阶段涨跌幅'])
        net = pd.to_numeric(df['净额'], errors='coerce')
        f = pd.DataFrame({
            'date': datetime.now().strftime('%Y-%m-%d'),
            'period': label,
            'name': df['行业'],
            'pct_chg': pct,
            'main_net': net,  # 亿元（阶段累计）
        })
        frames.append(f)
        print(f'  [OK] {sym}: {len(f)} 行')
        time.sleep(0.6)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def upsert_csv(new_df, path, key_cols):
    """按 key_cols 去重合并（新数据覆盖旧数据）。"""
    if os.path.exists(path):
        old = pd.read_csv(path, dtype={'date': str})
        combined = pd.concat([old, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=key_cols, keep='last')
    else:
        combined = new_df
    combined.to_csv(path, index=False, encoding='utf-8-sig')
    return len(combined)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-periods', action='store_true', help='只抓即时快照')
    args = ap.parse_args()

    if ak is None:
        print('akshare 未安装'); sys.exit(1)

    print('=' * 60)
    print('板块资金数据抓取（同花顺）')
    print('=' * 60)

    print('\n[1/2] 即时行业资金流快照...')
    try:
        snap = fetch_snapshot()
        n = upsert_csv(snap, SNAPSHOT, ['date', 'name'])
        print(f'  即时快照 {len(snap)} 行业落盘 → {os.path.basename(SNAPSHOT)}（累计 {n} 行）')
    except Exception as e:
        print(f'  即时快照 FAIL: {str(e)[:100]}')

    if not args.skip_periods:
        print('\n[2/2] 多周期行业资金流排行（3/5/10/20日）...')
        periods = fetch_periods()
        if len(periods):
            n = upsert_csv(periods, PERIODS, ['date', 'period', 'name'])
            print(f'  多周期 {len(periods)} 行落盘 → {os.path.basename(PERIODS)}（累计 {n} 行）')
        else:
            print('  多周期无数据')

    print('\n完成。')


if __name__ == '__main__':
    main()

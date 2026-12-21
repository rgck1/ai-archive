# -*- coding: utf-8 -*-
"""严格持续性统计 —— 基于真实逐日资金序列（接口切换后）。

数据源（见 interface_probe_log.json）：
- 通达信 F10 资金流向（tdx_api_data, fixedTag=zjlx）：板块权重代表股逐日主力净额（元）
  600519 贵州茅台 / 600036 招商银行 / 600900 长江电力，各20个交易日
- 东财 stock_fund_flow_market_em：大盘逐日主力净额（元），120交易日
- 同花顺 sector_fund_flow_periods.csv：板块 3/5/10/20 日累计净额（截面快照，用于对比）

口径提醒：
- 代表股≠板块整体；通达信"主力净额"与同花顺"净额"计算口径不同。
- 结论为"有限样本（20日）+ 代表股代理"，不可直接外推为板块整体结论。
"""
import json
import os
from datetime import datetime

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))

# ===== 通达信 F10 逐日主力净额（元），来自 MCP 返回，按日期升序 =====
TDX = {
    '600519 贵州茅台(白酒)': {
        '2026-11-24': -114216704, '2026-11-25': 223060224, '2026-11-26': 271854720,
        '2026-11-27': -164593920, '2026-11-30': -37842944, '2026-12-01': -208792192,
        '2026-12-02': 572888576, '2026-12-03': 206194304, '2026-12-04': 624425984,
        '2026-12-07': 487229952, '2026-12-08': -261190144, '2026-12-09': -187086336,
        '2026-12-10': 150535680, '2026-12-11': -80127232, '2026-12-14': -328480512,
        '2026-12-15': -86594560, '2026-12-16': -333509888, '2026-12-17': -161734272,
        '2026-12-18': -104520448, '2026-12-21': -322870528,
    },
    '600036 招商银行(银行)': {
        '2026-11-24': -130746880, '2026-11-25': -476597888, '2026-11-26': -549812992,
        '2026-11-27': -770269184, '2026-11-30': -381697536, '2026-12-01': -640642304,
        '2026-12-02': -314956928, '2026-12-03': -114014592, '2026-12-04': 72918528,
        '2026-12-07': -460053760, '2026-12-08': -467456768, '2026-12-09': -520340352,
        '2026-12-10': -525773952, '2026-12-11': -473694720, '2026-12-14': -53065344,
        '2026-12-15': -594415360, '2026-12-16': -331809024, '2026-12-17': -306056448,
        '2026-12-18': 135172352, '2026-12-21': -251702016,
    },
    '600900 长江电力(电力)': {
        '2026-11-24': -276588160, '2026-11-25': 27636736, '2026-11-26': 61837312,
        '2026-11-27': -183251968, '2026-11-30': 128920320, '2026-12-01': -32579584,
        '2026-12-02': 250107072, '2026-12-03': -23319040, '2026-12-04': 107299840,
        '2026-12-07': 217549824, '2026-12-08': -179622400, '2026-12-09': 8944128,
        '2026-12-10': 35228672, '2026-12-11': 17748736, '2026-12-14': -101331840,
        '2026-12-15': -67209600, '2026-12-16': -207310976, '2026-12-17': -295136896,
        '2026-12-18': 42698880, '2026-12-21': -242833344,
    },
}


def max_streak(series, sign):
    """最长连续同号段长度。sign=1 净流入，-1 净流出。"""
    best = cur = 0
    for v in series:
        if (sign > 0 and v > 0) or (sign < 0 and v < 0):
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def analyze(name, d):
    dates = sorted(d.keys())
    vals = [d[k] / 1e8 for k in dates]  # 元 → 亿元
    n = len(vals)
    pos = sum(1 for v in vals if v > 0)
    neg = sum(1 for v in vals if v < 0)
    return {
        'name': name,
        'n_days': n,
        'date_range': f'{dates[0]} ~ {dates[-1]}',
        'positive_days': pos,
        'negative_days': neg,
        'positive_ratio': round(pos / n, 3),
        'cum_net_yi': round(sum(vals), 2),
        'avg_net_yi': round(sum(vals) / n, 3),
        'max_inflow_streak': max_streak(vals, 1),
        'max_outflow_streak': max_streak(vals, -1),
        'last5_cum_yi': round(sum(vals[-5:]), 2),
        'last10_cum_yi': round(sum(vals[-10:]), 2),
        'series': [{'date': k, 'net_yi': round(d[k] / 1e8, 3)} for k in dates],
    }


def classify(r):
    """严格持续性分档（基于逐日序列）。"""
    if r['positive_ratio'] >= 0.6 and r['max_inflow_streak'] >= 3 and r['cum_net_yi'] > 0:
        return '真·持续承接'
    if r['cum_net_yi'] > 0 and r['max_inflow_streak'] >= 3:
        return '间歇承接'
    if r['positive_ratio'] >= 0.45 and r['cum_net_yi'] <= 0:
        return '反复震荡'
    return '单边流出'


def main():
    results = []
    for name, d in TDX.items():
        r = analyze(name, d)
        r['persistence_class'] = classify(r)
        results.append(r)

    # 落盘逐日序列 CSV
    rows = []
    for r in results:
        for p in r['series']:
            rows.append({'name': r['name'], 'date': p['date'], 'main_net_yi': p['net_yi']})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(HERE, 'representative_stock_daily_fund.csv'),
              index=False, encoding='utf-8-sig')

    # 大盘统计
    mkt = pd.read_csv(os.path.join(HERE, 'market_fund_flow_120d.csv'))
    mkt_net = mkt['主力净流入-净额'] / 1e8
    mkt_stat = {
        'n_days': len(mkt),
        'date_range': f"{mkt['日期'].iloc[0]} ~ {mkt['日期'].iloc[-1]}",
        'positive_ratio': round((mkt_net > 0).mean(), 3),
        'cum_net_yi': round(mkt_net.sum(), 1),
        'max_inflow_streak': max_streak(mkt_net.tolist(), 1),
        'max_outflow_streak': max_streak(mkt_net.tolist(), -1),
    }

    out = {
        'ts': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'data_sources': {
            'representative_stocks': '通达信 F10 tdx_api_data(zjlx) 逐日主力净额（元）',
            'market': '东财 stock_fund_flow_market_em 逐日主力净额（元）',
            'sector_snapshot': '同花顺 stock_fund_flow_industry_ths 3/5/10/20日累计（截面）',
        },
        'caveat': '代表股代理+20日有限样本；与同花顺板块整体口径不同，结论冲突处如实并列，不做单一取舍。',
        'representative_stocks': results,
        'market': mkt_stat,
        'audit_readiness': {
            'min_sample_required': 60,
            'actual_sample': 20,
            'status': 'NOT_READY — 20日<60日，无法做CSCV/PBO；仅作方向性观察',
        },
    }
    with open(os.path.join(HERE, 'strict_persistence_result.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print('=== 严格持续性统计（通达信逐日真实序列）===')
    for r in results:
        print(f"{r['name']}: {r['persistence_class']} | 正流向日{r['positive_days']}/{r['n_days']}"
              f"({r['positive_ratio']:.0%}) | 累计{r['cum_net_yi']:+.1f}亿 | "
              f"最长流入{r['max_inflow_streak']}日/流出{r['max_outflow_streak']}日 | "
              f"近5日{r['last5_cum_yi']:+.1f}亿")
    print(f"\n大盘(120日): 正流向日{mkt_stat['positive_ratio']:.0%} | "
          f"累计{mkt_stat['cum_net_yi']:+.0f}亿 | 最长流入{mkt_stat['max_inflow_streak']}日")
    print(f"\n样本量: 20日 < 60日门槛 → {out['audit_readiness']['status']}")
    print('已落盘 representative_stock_daily_fund.csv / strict_persistence_result.json')


if __name__ == '__main__':
    main()

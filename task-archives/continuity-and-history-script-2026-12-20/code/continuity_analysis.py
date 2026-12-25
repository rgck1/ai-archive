# -*- coding: utf-8 -*-
"""10/20 日回流段 · 资金持续性分析

问题：抗跌吸筹三板块（银行/白酒/电力）的"正值集中在10/20日"到底是
      真·中线持续承接，还是单段脉冲？本模块用周期差分还原各时间段增量来回答。

方法（同花顺阶段净额为"截至最新日的累计净额"，单位亿元）：
  近3日段    = P3
  4-5日段    = P5  - P3
  6-10日段   = P10 - P5     ← 用户关注的中线回流段之一
  11-20日段  = P20 - P10    ← 用户关注的中线回流段之二
  当日       = 即时快照 main_net（最新交易日）

口径假设与验证：
  - 假设阶段净额为累计值（非日均）。验证：若 |P20| 显著 > |P10|，符合累计特征；
    若各周期数值接近，则可能是日均，差分失真 → 脚本会输出口径自检提示。
  - 这是"截面回看"的近似还原，非逐日真实序列；严格验证需东财 hist 日序列（另见 fetch_sector_fund_history.py）。

持续性分档（针对中线承接 6-10日段 + 11-20日段）：
  - 持续承接   : 两段均>0，且最大单段占总正流入≤80%（分散、连续）
  - 脉冲式回流 : 两段均>0，但最大单段占比>80%（靠一段撑起）
  - 单点回流   : 仅一段>0
  - 中期无承接 : 两段均≤0（当日回流仅为短线脉冲，非中线吸筹）
"""
import os
import json
from datetime import datetime

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, 'sector_fund_flow.csv')
PERIODS = os.path.join(HERE, 'sector_fund_flow_periods.csv')
RESULT = os.path.join(HERE, 'continuity_analysis_result.json')

CONCENTRATION = 0.80  # 单段占比>80%判为脉冲（常见做法补齐，待审计）
FOCUS = ['银行', '白酒', '电力']


def build_segments(periods_df, snap_df):
    """差分还原各板块时间段增量净额（亿元）。"""
    p = periods_df.copy()
    p['main_net'] = pd.to_numeric(p['main_net'], errors='coerce')
    pivot = p.pivot_table(index='name', columns='period', values='main_net', aggfunc='last')

    snap = snap_df.copy()
    snap['main_net'] = pd.to_numeric(snap['main_net'], errors='coerce')
    snap['pct_chg'] = pd.to_numeric(snap['pct_chg'], errors='coerce')
    today = snap.set_index('name')[['main_net', 'pct_chg']]

    rows = []
    for name in pivot.index:
        P3 = pivot.loc[name].get('3日', float('nan'))
        P5 = pivot.loc[name].get('5日', float('nan'))
        P10 = pivot.loc[name].get('10日', float('nan'))
        P20 = pivot.loc[name].get('20日', float('nan'))
        seg = {
            'name': name,
            'd_1': float(today.loc[name, 'main_net']) if name in today.index else float('nan'),
            'pct_chg': float(today.loc[name, 'pct_chg']) if name in today.index else float('nan'),
            'seg_1_3': P3,                    # 近3日段
            'seg_4_5': P5 - P3,               # 4-5日段
            'seg_6_10': P10 - P5,             # 6-10日段 ★
            'seg_11_20': P20 - P10,           # 11-20日段 ★
            'P3': P3, 'P5': P5, 'P10': P10, 'P20': P20,
        }
        rows.append(seg)
    return pd.DataFrame(rows)


def classify(seg):
    """持续性分档。"""
    a, b = seg['seg_6_10'], seg['seg_11_20']
    if pd.isna(a) or pd.isna(b):
        return '数据不足', 0, 0.0
    pos = [v for v in (a, b) if v > 0]
    both = (a > 0) and (b > 0)
    if both:
        total_pos = sum(pos)
        conc = max(pos) / total_pos if total_pos > 0 else 0.0
        label = '脉冲式回流' if conc > CONCENTRATION else '持续承接'
        return label, 2, conc
    if len(pos) == 1:
        return '单点回流', 1, 1.0
    return '中期无承接', 0, 0.0


def check_caliber(pivot, periods_df):
    """验证阶段净额是否为累计值。

    判据：阶段涨跌幅应随周期单调放大（3日<5日<10日<20日的绝对值），
    这是"累计口径"的可靠标志；净额因正负抵消，其绝对值比值不可靠。
    """
    q = periods_df.copy()
    q['pct'] = pd.to_numeric(q['pct_chg'], errors='coerce')
    pp = q.pivot_table(index='name', columns='period', values='pct', aggfunc='last')
    # 用中位数比较各周期涨跌幅绝对值
    meds = {c: pp[c].abs().median() for c in ['3日', '5日', '10日', '20日'] if c in pp.columns}
    increasing = (meds.get('3日', 0) < meds.get('10日', 0) < meds.get('20日', 0))
    ratio = meds.get('20日', 0) / meds.get('3日', 1) if meds.get('3日', 0) else float('nan')
    if increasing:
        return f'符合累计特征 (涨跌幅绝对值中位 3日{meds.get("3日",0):.1f}%→20日{meds.get("20日",0):.1f}%, ×{ratio:.1f})', ratio
    return f'口径存疑 (阶段涨跌幅未随周期放大: {meds})', ratio


def main():
    print('=' * 70)
    print('10/20 日回流段 · 资金持续性分析')
    print('=' * 70)

    periods = pd.read_csv(PERIODS)
    snap = pd.read_csv(SNAPSHOT)
    seg = build_segments(periods, snap)

    # 口径自检
    p = periods.copy()
    p['main_net'] = pd.to_numeric(p['main_net'], errors='coerce')
    pivot = p.pivot_table(index='name', columns='period', values='main_net', aggfunc='last')
    check, ratio = check_caliber(pivot, periods)
    print(f'\n[口径自检] {check}')

    # 全板块持续性分布
    labels = []
    for _, r in seg.iterrows():
        lab, _, _ = classify(r)
        labels.append(lab)
    seg['continuity'] = labels
    print('\n[全板块持续性分布]')
    print(seg['continuity'].value_counts().to_string())

    # 重点板块详表
    print('\n[重点板块 · 时间段增量还原]（单位：亿元）')
    print(f"{'板块':<8}{'当日':>8}{'近3日':>9}{'4-5日':>9}{'6-10日':>9}{'11-20日':>10}{'分档':>12}{'集中度':>8}")
    focus_detail = []
    for name in FOCUS:
        r = seg[seg['name'] == name]
        if r.empty:
            continue
        r = r.iloc[0]
        lab, cnt, conc = classify(r)
        print(f"{name:<8}{r['d_1']:>8.2f}{r['seg_1_3']:>9.2f}{r['seg_4_5']:>9.2f}"
              f"{r['seg_6_10']:>9.2f}{r['seg_11_20']:>10.2f}{lab:>12}{conc:>8.0%}")
        focus_detail.append({
            'name': name, 'd_1': r['d_1'], 'pct_chg': r['pct_chg'],
            'seg_1_3': r['seg_1_3'], 'seg_4_5': r['seg_4_5'],
            'seg_6_10': r['seg_6_10'], 'seg_11_20': r['seg_11_20'],
            'P3': r['P3'], 'P5': r['P5'], 'P10': r['P10'], 'P20': r['P20'],
            'continuity': lab, 'positive_segments': cnt, 'concentration': conc,
        })

    # 持续性统计：聚焦板块 vs 全市场
    strong = seg[seg['continuity'] == '持续承接']
    print(f'\n[持续承接板块数] {len(strong)} / {len(seg)} '
          f'({len(strong)/len(seg):.0%})')
    if len(strong):
        print('  持续承接板块:', ', '.join(strong['name'].tolist()[:20]))

    result = {
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'method': '阶段净额差分还原：seg6-10=P10-P5, seg11-20=P20-P10（累计口径近似）',
        'caliber_check': check,
        'caliber_ratio': float(ratio) if not pd.isna(ratio) else None,
        'concentration_threshold': CONCENTRATION,
        'distribution': seg['continuity'].value_counts().to_dict(),
        'focus_detail': focus_detail,
        'strong_continuity_count': len(strong),
        'strong_continuity_names': strong['name'].tolist(),
        'caveat': '截面回看近似还原，非逐日真实序列；严格持续性需东财hist日序列（fetch_sector_fund_history.py）',
    }
    with open(RESULT, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f'\n结果已落盘: {os.path.basename(RESULT)}')


if __name__ == '__main__':
    main()

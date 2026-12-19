# -*- coding: utf-8 -*-
"""第3步 · 新增模块审计：CSCV/PBO + 样本外检验

审计对象：
A. 宽度维（breadth_signals.R/TRIN/Vr/晋级率）
B. 情绪状态机（emotion_state_machine 五态）
C. 基线：现有五维择时（用于对照 PBO 判定标准）

原则：历史数据不足的模块 → 如实标 OBSERVE（观察），不伪造审计结果。
"""
import os
import json
import numpy as np
import pandas as pd
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))


def audit_baseline():
    """审计基线：现有五维择时的 PBO + 样本外（从 analysis_result.json 读取）"""
    p = os.path.join(HERE, 'analysis_result.json')
    if not os.path.exists(p):
        return {'status': 'OBSERVE', 'reason': 'analysis_result.json 不存在'}
    r = json.load(open(p, encoding='utf-8'))
    pbo = r.get('pbo', {})
    oos = r.get('out_of_sample', {})
    isr = r.get('in_sample', {})

    pbo_strict = pbo.get('pbo_strict')
    oos_sharpe = oos.get('sharpe')
    is_sharpe = isr.get('sharpe')
    # 判定标准：PBO<0.5 且 OOS夏普>0 且 IS/OOS衰减<50%
    passed = True
    reasons = []
    if pbo_strict is None or pbo_strict >= 0.5:
        passed = False; reasons.append(f'PBO={pbo_strict} (>=0.5 过拟合风险)')
    if oos_sharpe is None or oos_sharpe <= 0:
        passed = False; reasons.append(f'OOS夏普={oos_sharpe} (<=0)')
    if is_sharpe and oos_sharpe and is_sharpe > 0:
        decay = (is_sharpe - oos_sharpe) / is_sharpe
        if decay > 0.5:
            passed = False; reasons.append(f'IS→OOS衰减{decay:.0%}>50%')
    return {
        'status': 'PASS' if passed else 'OBSERVE',
        'pbo_strict': pbo_strict, 'pbo_rank': pbo.get('pbo_rank'),
        'is_sharpe': is_sharpe, 'oos_sharpe': oos_sharpe,
        'decay': round((is_sharpe - oos_sharpe) / is_sharpe, 3) if is_sharpe and oos_sharpe else None,
        'reasons': reasons or ['全部通过'],
    }


def audit_breadth():
    """审计宽度维：检查历史数据是否足够做 CSCV/PBO"""
    p = os.path.join(HERE, 'breadth_daily.csv')
    if not os.path.exists(p):
        return {'status': 'OBSERVE', 'reason': 'breadth_daily.csv 不存在'}
    d = pd.read_csv(p)
    n = len(d)
    # CSCV 至少需要 8 splits × 5 = 40 行；样本外至少需要 60 行
    if n < 40:
        return {
            'status': 'OBSERVE', 'n_days': n,
            'reason': f'宽度历史仅{n}天（实时快照接口无法回溯），<40天无法做CSCV/PBO；'
                      f'需积累≥60交易日后再审计',
            'action': '停留在观察层，不进实盘信号；每日用 fetch_breadth.py 增量落盘',
        }
    # 数据够时的占位审计（当前不会走到，留接口）
    return {'status': 'PASS_PENDING', 'n_days': n, 'reason': '数据充足待执行CSCV'}


def audit_emotion():
    """审计情绪状态机：检查是否有历史状态序列"""
    # 情绪状态机当前为单日快照模式，无历史序列落盘
    p = os.path.join(HERE, 'emotion_state_config.json')
    has_module = os.path.exists(p)
    if not has_module:
        return {'status': 'OBSERVE', 'reason': '情绪状态机模块/配置不存在'}
    return {
        'status': 'OBSERVE',
        'reason': '情绪状态机目前只有4个案例自测，未积累连续历史状态序列；'
                  '需每日记录 update() 输出形成≥60天序列后才能做CSCV/PBO',
        'action': '仅作风险侧门控（仓位乘子），不进实盘信号；待序列积累后审计',
    }


def main():
    print('=' * 70)
    print('第3步 · 新增模块审计（CSCV/PBO + 样本外）')
    print('=' * 70)

    results = {
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'baseline_five_dim': audit_baseline(),
        'breadth_dim': audit_breadth(),
        'emotion_state_machine': audit_emotion(),
        'audit_criteria': {
            'PBO': '<0.5 通过（过拟合概率）',
            'OOS_sharpe': '>0 通过（样本外夏普为正）',
            'IS_OOS_decay': '<50% 通过（样本内外衰减）',
            'min_sample': '≥60交易日（CSCV 8 splits × 5）',
        },
    }

    for k, v in results.items():
        if k in ('timestamp', 'audit_criteria'):
            continue
        print(f'\n[{k}]')
        print(f'  状态: {v["status"]}')
        for kk, vv in v.items():
            if kk not in ('status',):
                print(f'  {kk}: {vv}')

    # 总体判定
    all_pass = all(results[k]['status'] == 'PASS'
                   for k in ('baseline_five_dim', 'breadth_dim', 'emotion_state_machine'))
    results['OVERALL'] = 'PASS' if all_pass else 'OBSERVE'
    print(f'\n总体判定: {results["OVERALL"]}')
    if not all_pass:
        print('→ 宽度维与情绪状态机停留在观察层，不进实盘信号')

    out = os.path.join(HERE, 'audit_new_modules.json')
    json.dump(results, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'\n审计结果已保存: {out}')


if __name__ == '__main__':
    main()

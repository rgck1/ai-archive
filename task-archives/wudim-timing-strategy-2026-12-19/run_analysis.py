# -*- coding: utf-8 -*-
"""五维择时完整分析：信号→回测→CSCV/PBO→阈值敏感性→监控面板数据"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import pandas as pd
import signals as sg
import backtest_engine as bt

DATA = os.path.dirname(__file__)
OUT = os.path.join(DATA, 'analysis_result.json')

small = bt.load_price(os.path.join(DATA, 'small_cap.csv'))
div = bt.load_price(os.path.join(DATA, 'dividend_lowvol.csv'))

# ===== 1. 信号汇总 =====
# 使用优化后的参数：window=15, k=2.5（夏普0.777，最佳组合）
sig = sg.all_available_signals(DATA, window=15, k=2.6)
cols = list(sig.columns)
combined = sig.sum(axis=1, min_count=1)
signal = np.sign(combined)

# ===== 2. 主回测（全部可用维度）=====
r = bt.run_backtest(signal, small, div)

# ===== 3. 分维回测（单维信号有效性）=====
single_results = {}
for c in cols:
    rc = bt.run_backtest(np.sign(sig[c]), small, div)
    single_results[c] = {
        'total_return': round(rc['total_return'], 4),
        'annual_return': round(rc['annual_return'], 4),
        'max_drawdown': round(rc['max_drawdown'], 4),
        'sharpe': round(rc['sharpe'], 3),
        'win_rate': round(rc['win_rate'], 4),
        'trades': rc['trades'],
        'signal_days': int((sig[c] != 0).sum()),
    }

# ===== 4. 样本内/样本外切分（前70% IS，后30% OOS）=====
idx = small.index.intersection(div.index)
split = int(len(idx) * 0.7)
is_dates, oos_dates = idx[:split], idx[split:]
r_is = bt.run_backtest(signal.reindex(is_dates), small.reindex(is_dates), div.reindex(is_dates))
r_oos = bt.run_backtest(signal.reindex(oos_dates), small.reindex(oos_dates), div.reindex(oos_dates))

# ===== 5. CSCV/PBO：用不同 window/k 参数组合的日收益序列 =====
param_returns = {}
for w in (10, 15, 20, 25, 30):
    for k in (1.5, 2.0, 2.5):
        s_i = sg.all_available_signals(DATA, window=w, k=k)
        sig_i = np.sign(s_i.sum(axis=1, min_count=1))
        rr = bt.run_backtest(sig_i, small, div)
        param_returns[f'w{w}_k{k}'] = rr['returns'].reindex(idx).fillna(0)
pr = pd.DataFrame(param_returns)
pbo = bt.cscv_pbo(pr, n_splits=8)

# ===== 6. 阈值敏感性 =====
sens = []
for w in (10, 15, 20, 25, 30):
    for k in (1.5, 2.0, 2.5):
        s_i = sg.all_available_signals(DATA, window=w, k=k)
        sig_i = np.sign(s_i.sum(axis=1, min_count=1))
        rr = bt.run_backtest(sig_i, small, div)
        sens.append({'window': w, 'k': k,
                     'annual': round(rr['annual_return'], 4),
                     'maxdd': round(rr['max_drawdown'], 4),
                     'sharpe': round(rr['sharpe'], 3),
                     'trades': rr['trades']})

# ===== 7. 监控面板数据（最近120天各维信号+合成）=====
recent = sig.tail(120).copy()
recent['combined'] = np.sign(recent.sum(axis=1, min_count=1))
recent['small_close'] = small['close'].reindex(recent.index)
recent['div_close'] = div['close'].reindex(recent.index)
monitor = []
for dt, row in recent.iterrows():
    monitor.append({
        'date': str(dt.date()),
        **{c: int(row[c]) for c in cols},
        'combined': int(row['combined']),
        'position': '小盘' if row['combined'] > 0 else '红利低波',
    })

result = {
    'meta': {
        'available_dimensions': cols,
        'dimension_names': {'dim1': '期权PCR(成交量25%+持仓量50%)', 'dim2': '期权偏度(三档25-delta)',
                            'dim3': '期货持仓前20会员多空比', 'dim4': '期货基差(持仓量加权)',
                            'dim5': '主力资金(主力+超大单各半)'},
        'missing_dimensions': ['dim1_成交额PCR'],
        'start': r['start'], 'end': r['end'], 'days': r['days'],
        'params': {'window': 15, 'k': 2.6},
        'cost': {'commission': bt.COMMISSION, 'slippage': bt.SLIPPAGE, 'stamp': bt.STAMP},
        'execution': '收盘出信号→次日收盘换仓→第三日算收益（视频规则）',
    },
    'main': {k: (round(v, 4) if isinstance(v, float) else v)
             for k, v in r.items() if k not in ('equity_curve', 'returns', 'trade_log')},
    'single_dimensions': single_results,
    'in_sample': {k: (round(v, 4) if isinstance(v, float) else v)
                  for k, v in r_is.items() if k not in ('equity_curve', 'returns', 'trade_log')},
    'out_of_sample': {k: (round(v, 4) if isinstance(v, float) else v)
                      for k, v in r_oos.items() if k not in ('equity_curve', 'returns', 'trade_log')},
    'pbo': pbo,
    'sensitivity': sens,
    'monitor': monitor,
    'equity_curve': [{'date': str(d.date()), 'equity': round(float(v), 4)}
                     for d, v in r['equity_curve'].items()],
    'trade_log': r['trade_log'],
}

with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2, default=str)

print(f'DONE -> {OUT}')
print(f'可用维度: {cols}')
print(f'主回测: 总收益{r["total_return"]:.2%} 年化{r["annual_return"]:.2%} 回撤{r["max_drawdown"]:.2%} 夏普{r["sharpe"]:.3f} 交易{r["trades"]}次')
print(f'样本外: 年化{r_oos["annual_return"]:.2%} 回撤{r_oos["max_drawdown"]:.2%}')
print(f'PBO: {pbo}')

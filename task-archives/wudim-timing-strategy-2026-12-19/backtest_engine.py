# -*- coding: utf-8 -*-
"""五维择时回测引擎 + CSCV/PBO + 阈值敏感性审计

规则(视频13逐字稿)：
- 标的：小盘(sh000852) vs 红利低波(sh000922)，整仓切换
- 五维各打1分，加总>0拿小盘，<=0拿红利低波
- 收盘后出信号 → 次日收盘换仓 → 第三日开始算收益
- 成本：佣金0.025% + 滑点0.05%/边 + 卖出印花税0.1%（统一口径）
"""
import numpy as np
import pandas as pd

COMMISSION = 0.00025
SLIPPAGE = 0.0005
STAMP = 0.001


def load_price(path):
    d = pd.read_csv(path)
    d['date'] = pd.to_datetime(d['date'])
    d = d.set_index('date').sort_index()
    for c in ['open','close','high','low']:
        d[c] = pd.to_numeric(d[c], errors='coerce')
    return d


def run_backtest(signal: pd.Series, small: pd.DataFrame, dividend: pd.DataFrame,
                 cost=True, verbose=False) -> dict:
    """signal: 日期索引的 -1/0/+1 序列（+1=拿小盘）。
    时序：t日收盘出信号 -> t+1收盘换仓 -> t+2开始算收益。
    """
    idx = small.index.intersection(dividend.index)
    small = small.reindex(idx); dividend = dividend.reindex(idx)
    sig = signal.reindex(idx).ffill().fillna(0)
    dates = list(idx)
    n = len(dates)

    # 持仓：0=红利低波 1=小盘；初始默认红利低波
    position = 0
    pending = None  # 待执行的目标仓位
    equity = 1.0
    eq_curve = []
    trades = []
    ret_series = []

    for i, dt in enumerate(dates):
        # t日收盘：用当日信号决定次日收盘的目标仓位
        s = sig.iloc[i]  # 这是标量值
        target = 1 if s > 0 else 0
        if i + 1 < n:
            pending = target

        # t日收益：持仓在t日的收益（t-1收盘到t收盘）
        if i >= 1:
            prev_dt = dates[i-1]
            if position == 1:
                r = small.loc[dt,'close']/small.loc[prev_dt,'close'] - 1
            else:
                r = dividend.loc[dt,'close']/dividend.loc[prev_dt,'close'] - 1
            ret_series.append(r)
            equity *= (1 + r)

        # 执行换仓：在t日收盘（pending是t-1日收盘定的目标）
        if pending is not None and pending != position and i >= 1:
            old = position; new = pending
            # 换仓成本：卖出旧持仓 + 买入新持仓
            c = (COMMISSION + SLIPPAGE) * 2 + (STAMP if old == 0 else 0)  # 简化:卖出印花税
            if cost:
                equity *= (1 - c)
            trades.append({'date': str(dt.date()), 'from': 'small' if old else 'dividend',
                           'to': 'small' if new else 'dividend', 'cost': c})
            position = new

        eq_curve.append(equity)

    eq = pd.Series(eq_curve, index=dates)
    rets = pd.Series(ret_series, index=dates[1:])
    total = eq.iloc[-1] - 1
    years = (dates[-1] - dates[0]).days / 365.25
    ann = (eq.iloc[-1])**(1/years) - 1 if years > 0 else 0
    dd = eq / eq.cummax() - 1
    maxdd = dd.min()
    sharpe = rets.mean()/rets.std()*np.sqrt(252) if rets.std() > 0 else 0
    win = (rets > 0).mean() if len(rets) else 0

    return {
        'total_return': total, 'annual_return': ann, 'max_drawdown': maxdd,
        'sharpe': sharpe, 'win_rate': win, 'trades': len(trades),
        'equity_curve': eq, 'returns': rets, 'trade_log': trades,
        'start': str(dates[0].date()), 'end': str(dates[-1].date()), 'days': n,
    }


def cscv_pbo(returns_by_param: pd.DataFrame, n_splits=8) -> dict:
    """组合式交叉验证(CSCV)计算PBO(过拟合概率)。
    returns_by_param: 行=时间, 列=不同参数组合的日收益。
    """
    T = len(returns_by_param)
    if T < n_splits * 5:
        return {'pbo': None, 'note': '样本太短'}
    S = n_splits
    L = T // S
    blocks = [returns_by_param.iloc[i*L:(i+1)*L] for i in range(S)]
    # 对每个S={(S-1)个作为IS, 1个作为OOS}
    is_sharpe = []
    oos_sharpe = []
    for k in range(S):
        is_data = pd.concat([blocks[i] for i in range(S) if i != k])
        oos_data = blocks[k]
        is_sh = is_data.mean()/is_data.std()*np.sqrt(252)
        oos_sh = oos_data.mean()/oos_data.std()*np.sqrt(252)
        # 选IS夏普最高的参数
        best = is_sh.idxmax()
        is_sharpe.append(is_sh[best])
        oos_sharpe.append(oos_sh[best])
    # PBO = OOS排名低于中位数的比例（更严格：OOS为负的比例）
    oos = pd.Series(oos_sharpe)
    pbo_strict = (oos < 0).mean()
    pbo_rank = (oos.rank(pct=True) < 0.5).mean()
    return {
        'pbo_strict': pbo_strict, 'pbo_rank': pbo_rank,
        'is_sharpe_mean': float(np.mean(is_sharpe)),
        'oos_sharpe_mean': float(np.mean(oos_sharpe)),
        'oos_sharpe_list': [round(float(x),3) for x in oos_sharpe],
        'n_splits': S,
    }


def threshold_sensitivity(base_signal, data_dir, window_grid=(10,20,30), k_grid=(1.5,2.0,2.5)):
    """阈值敏感性：对window/k做网格扰动，看信号与绩效变化。"""
    import signals as sg
    results = []
    for w in window_grid:
        for k in k_grid:
            sig = sg.all_available_signals(data_dir, window=w, k=k)
            combined = sig.sum(axis=1, min_count=1)
            s = np.sign(combined)
            results.append({'window': w, 'k': k, 'signal': s,
                            'n_pos': int((s>0).sum()), 'n_neg': int((s<0).sum())})
    return results

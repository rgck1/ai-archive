#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
四策略回测引擎（XQuant全球轮动 / 红利低波+纳指哑铃 / 四维轮动 / 浙商多资产ETF轮动）
数据：腾讯前复权日线（2013-2026），落地在 backtest_data/*.csv
口径：收盘信号、次日收盘成交；双边按换手收费；无风险利率 2%（夏普另给 0 口径）。
"""
import numpy as np
import pandas as pd
from pathlib import Path

DATA = Path(__file__).parent / "backtest_data"

NAME = {
    "510300": "沪深300ETF", "510500": "中证500ETF", "159915": "创业板ETF",
    "513100": "纳指ETF", "518880": "黄金ETF", "512890": "红利低波ETF",
    "511010": "5年国债ETF", "511260": "十年国债ETF", "511020": "5-10年国债ETF",
    "513180": "恒生科技ETF",
}
# 单边成本：A股ETF 万5，跨境QDII 千1（佣金+买卖价差+溢价波动）
FEE = {"default": 0.0005, "513100": 0.0010, "513180": 0.0010}


def load_prices(codes, start="2019-01-02", end="2026-12-30"):
    out = {}
    for c in codes:
        df = pd.read_csv(DATA / f"{c}.csv", parse_dates=["date"]).set_index("date")
        out[c] = df["close"]
    px = pd.DataFrame(out).sort_index()
    px = px.loc[start:end].ffill().dropna()   # 只保留全部标的均有数据的交易日
    return px


def simulate(px, targets, fee_rules=None, fee_scale=1.0, cash_yield=0.0):
    """
    px: DataFrame 收盘价（列=代码）
    targets: DataFrame（同索引，0/1 或权重），仅在需要调仓的行给出目标权重（列=代码）；其余行为 NaN
    返回 nav(Series), weights(DataFrame), turnover(Series)
    """
    fee_rules = fee_rules or FEE
    dates = px.index
    cols = list(px.columns)
    P = px.values
    T = targets.reindex(columns=cols).values  # NaN where no rebalance

    n, m = P.shape
    nav = np.ones(n)
    w_hist = np.zeros((n, m))
    to_hist = np.zeros(n)

    shares = np.zeros(m)
    cash = 1.0
    value = 1.0
    for i in range(n):
        if i > 0:
            cash *= (1 + cash_yield / 252.0)
            value = cash + float(np.dot(shares, P[i]))
            if i == 1:
                pass
        # 记录当日净值
        if i == 0:
            value = 1.0
        nav[i] = value
        if i > 0:
            w_hist[i] = (shares * P[i]) / value if value > 0 else 0
        else:
            w_hist[i] = 0

        # 是否调仓（收盘价成交，用当日收盘价计算权重->以次日收盘执行，故 targets 已在外部 shift 过）
        if not np.isnan(T[i]).all():
            tgt = T[i].copy()
            tgt = np.nan_to_num(tgt, nan=0.0)
            w_cur = (shares * P[i]) / value if value > 0 else np.zeros(m)
            # 先把现金算进权重差
            turnover = 0.0
            cost = 0.0
            for j, c in enumerate(cols):
                d = abs(tgt[j] - w_cur[j])
                if d > 1e-9:
                    turnover += d
                    cost += d * fee_rules.get(c, fee_rules["default"]) * fee_scale * value
            value -= cost
            cash = max(value * (1 - tgt.sum()), 0.0)
            invest = value - cash
            shares = np.where(P[i] > 0, invest * tgt / P[i], 0.0)
            to_hist[i] = turnover
            # 调仓后当日的 w_hist 用目标权重
            w_hist[i] = tgt
            nav[i] = value
    return pd.Series(nav, index=dates, name="nav"), pd.DataFrame(w_hist, index=dates, columns=cols), pd.Series(to_hist, index=dates)


def metrics(nav, rf=0.02):
    nav = nav.dropna()
    days = (nav.index[-1] - nav.index[0]).days
    yrs = max(days / 365.25, 1e-9)
    ret = nav.pct_change().dropna()
    total = nav.iloc[-1] / nav.iloc[0] - 1
    cagr = (nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1
    vol = ret.std() * np.sqrt(252)
    sharpe = (cagr - rf) / vol if vol > 0 else np.nan
    sharpe0 = cagr / vol if vol > 0 else np.nan
    dd = nav / nav.cummax() - 1
    mdd = dd.min()
    calmar = cagr / abs(mdd) if mdd < 0 else np.nan
    # 年度胜率
    yr = nav.groupby(nav.index.year).last()
    yr_ret = yr.pct_change().dropna()
    win = (yr_ret > 0).mean() if len(yr_ret) else np.nan
    return dict(累计收益=total, 年化收益=cagr, 年化波动=vol, 最大回撤=mdd, 夏普=sharpe,
                夏普_0rf=sharpe0, Calmar=calmar, 年度胜率=win, 年数=yrs)


def annual_table(navs: dict):
    rows = {}
    for k, nav in navs.items():
        s = nav.groupby(nav.index.year).last()
        base = pd.Series({nav.index[0].year - 1: 1.0})
        allv = pd.concat([base, s])
        ret = allv.pct_change().dropna()
        rows[k] = ret
    return pd.DataFrame(rows).T


# ---------------- 策略定义 ----------------

def rebalance_dates(dates, freq="W"):
    """返回每组最后一个交易日（信号日）"""
    s = pd.Series(dates, index=dates)
    if freq == "W":
        key = s.dt.to_period("W")
    elif freq == "M":
        key = s.dt.to_period("M")
    elif freq == "Q":
        key = s.dt.to_period("Q")
    elif freq == "D":
        return pd.Series(dates, index=dates)
    else:
        raise ValueError(freq)
    last = s.groupby(key.values).last()
    return pd.Series(last.values, index=last.values)


def targets_from_weights(px, dates_weights, shift=1):
    """dates_weights: dict/list of (date, {code: w})；apply at next trading day close"""
    idx = list(px.index)
    pos = {d: i for i, d in enumerate(idx)}
    rows = {}
    for d, w in dates_weights:
        if d not in pos:
            continue
        j = min(pos[d] + shift, len(idx) - 1)
        rows[idx[j]] = w
    cols = list(px.columns)
    T = pd.DataFrame(np.nan, index=px.index, columns=cols, dtype=float)
    for d, w in rows.items():
        for c, v in w.items():
            T.loc[d, c] = v
    return T


def strat_xquant(px, lookback=20, rebal="W", neg_to_cash=True, mode="return_vol", topn=1):
    """XQuant 全球轮动：风险调整动量 = 近N日涨幅 ÷ 近N日波动率，周频选第一。"""
    r = px.pct_change()
    if mode == "return_vol":
        mom = px / px.shift(lookback) - 1
        vol = r.rolling(lookback).std() * np.sqrt(lookback)
        score = mom / vol.replace(0, np.nan)
    elif mode == "return":  # 纯动量
        score = px / px.shift(lookback) - 1
    elif mode == "sharpe":  # 年化后的 t 统计等价式
        mom = px / px.shift(lookback) - 1
        vol = r.rolling(lookback).std() * np.sqrt(252)
        score = mom / vol.replace(0, np.nan)
    else:
        raise ValueError(mode)
    universe = ["510300", "513100", "518880"]
    sc = score[universe].dropna()
    dates = sc.index
    sig_dates = list(rebalance_dates(dates, rebal).index)
    rows = []
    for d in sig_dates:
        row = sc.loc[d]
        order = row.sort_values(ascending=False)
        if neg_to_cash and order.iloc[0] <= 0:
            w = {"511010": 1.0}
        else:
            w = {}
            for c in order.index[:topn]:
                w[c] = 1.0 / topn
        rows.append((d, w))
    return targets_from_weights(px, rows)


def strat_dumbbell(px, w_div=0.8, w_nas=0.2, rebal="M", threshold=None):
    """红利低波+纳指哑铃：8:2，月度再平衡；threshold 给定时改为偏离阈值再平衡。"""
    cols = ["512890", "513100"]
    if threshold is None:
        sig = rebalance_dates(px.index, rebal).index
        rows = [(d, {"512890": w_div, "513100": w_nas}) for d in sig]
        return targets_from_weights(px, rows)
    # 阈值再平衡：每日用相对收益漂移权重，偏离阈值则回到目标权重
    cols = ["512890", "513100"]
    rows = []
    P = px[cols].values
    idx = list(px.index)
    w = np.array([w_div, w_nas])
    for i in range(1, len(idx)):
        w = w * (P[i] / P[i - 1])
        w = w / w.sum()
        if np.abs(w[0] - w_div) > threshold:
            rows.append((idx[i], {cols[0]: w_div, cols[1]: w_nas}))
            w = np.array([w_div, w_nas])
    return targets_from_weights(px, rows)


def strat_four_dim(px, w={"511260": 0.55, "512890": 0.15, "513100": 0.15, "518880": 0.15},
                   mode="monthly", rebal="M", threshold=0.05):
    """四维轮动：55债 / 15红利低波 / 15纳指 / 15黄金；月度再平衡 或 偏离5个百分点再平衡。"""
    if mode == "monthly":
        sig = rebalance_dates(px.index, rebal).index
        rows = [(d, dict(w)) for d in sig]
        return targets_from_weights(px, rows)
    # 阈值
    cols = list(w.keys())
    w0 = np.array([w[c] for c in cols])
    P = px[cols].values
    idx = list(px.index)
    rows = []
    wc = w0.copy()
    for i in range(1, len(idx)):
        wc = wc * (P[i] / P[i - 1])
        wc = wc / wc.sum()
        if np.max(np.abs(wc - w0)) > threshold:
            rows.append((idx[i], dict(w)))
            wc = w0.copy()
    return targets_from_weights(px, rows)


def strat_zheshang(px, lookback=20, rebal="M", topn=1, risk_universe=("510300", "510500", "159915", "512890"),
                   w_risk=0.50, w_nas=0.375, w_gold=0.125, defensive="511010"):
    """浙商多资产ETF轮动：风险资产50% + 纳指37.5% + 黄金12.5%，风险资产腿按动量轮动（动量转负则切国债）。"""
    r = px.pct_change()
    mom = px / px.shift(lookback) - 1
    ru = list(risk_universe)
    m = mom[ru].dropna()
    sig = rebalance_dates(px.index, rebal).index
    rows = []
    for d in sig:
        if d not in m.index:
            continue
        row = m.loc[d].sort_values(ascending=False)
        w = {c: 0.0 for c in set(ru) | {defensive, "513100", "518880"}}
        w["513100"] = w_nas
        w["518880"] = w_gold
        # 风险资产腿
        chosen = row.index[:topn]
        if row.iloc[0] <= 0:
            w[defensive] = w_risk
        else:
            for c in chosen:
                w[c] = w.get(c, 0.0) + w_risk / topn
        w = {k: v for k, v in w.items() if v > 0}
        rows.append((d, w))
    return targets_from_weights(px, rows)


def run_all(px, fee_scale=1.0):
    res = {}
    tg = {}
    tg["XQuant全球轮动"] = strat_xquant(px, 20, "W", True, "return_vol", 1)
    tg["红利低波+纳指哑铃8:2"] = strat_dumbbell(px, 0.8, 0.2, "M")
    tg["四维轮动(月度)"] = strat_four_dim(px, mode="monthly")
    tg["四维轮动(5%阈值)"] = strat_four_dim(px, mode="threshold", threshold=0.05)
    tg["浙商多资产轮动"] = strat_zheshang(px, 20, "M", 1, ("510300", "510500", "159915", "512890"), 0.50, 0.375, 0.125)
    # 基准
    tg["沪深300持有"] = targets_from_weights(px, [(px.index[0], {"510300": 1.0})])
    tg["60/40股债"] = strat_four_dim(px, w={"510300": 0.6, "511260": 0.4}, mode="monthly")

    out = {}
    for k, T in tg.items():
        nav, w, to = simulate(px, T, fee_scale=fee_scale)
        out[k] = dict(nav=nav, w=w, turnover=to, targets=T)
    return out


if __name__ == "__main__":
    codes = ["510300", "510500", "159915", "513100", "518880", "512890", "511010", "511260"]
    px = load_prices(codes)
    res = run_all(px)
    rows = []
    for k, v in res.items():
        m = metrics(v["nav"])
        m["策略"] = k
        m["调仓次数"] = int((v["turnover"] > 0).sum())
        m["年化换手"] = v["turnover"].sum() / m["年数"]
        rows.append(m)
    df = pd.DataFrame(rows).set_index("策略")
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print(df.round(4).to_string())

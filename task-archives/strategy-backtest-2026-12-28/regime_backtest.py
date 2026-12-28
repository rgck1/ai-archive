# -*- coding: utf-8 -*-
"""
大盘指数市场阶段分类与多策略统一回测引擎（可配置、无未来函数、可复现）

数据：本地宽基指数日线 output/wudim_data/comprehensive_data/index_daily_data.csv
口径：T日收盘确认信号与阶段 -> T+1开盘成交；单资产多头（指数点位代理宽基ETF）
配置：regime_backtest_results/config.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "regime_backtest_results"
CFG = json.loads((OUT / "config.json").read_text(encoding="utf-8"))
SQRT252 = math.sqrt(252.0)


# --------------------------------------------------------------------------- #
# 1. 数据与指标（全部仅使用 t 及之前数据）
# --------------------------------------------------------------------------- #
def load_index(code: str) -> pd.DataFrame:
    d = pd.read_csv(ROOT / CFG["data"]["index_file"])
    d["code"] = d["指数代码"].astype(str).str.zfill(6)
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["code"] == code].sort_values("date").drop_duplicates("date").set_index("date")
    d = d[["open", "high", "low", "close", "volume"]].astype(float)
    return d[d[["open", "high", "low", "close"]].gt(0).all(axis=1)]


def wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    up = delta.clip(lower=0.0)
    dn = (-delta).clip(lower=0.0)
    au = up.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    ad = dn.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = au / ad.replace(0.0, np.nan)
    return 100.0 - 100.0 / (1.0 + rs)


def compute_indicators(d: pd.DataFrame) -> pd.DataFrame:
    p = d.copy()
    c, h, l = p["close"], p["high"], p["low"]
    r = CFG["regime"]
    r1 = c.pct_change()
    p["ret1"] = r1
    p["ma5"] = c.rolling(5, min_periods=5).mean()
    p["ma20"] = c.rolling(r["R1"]["ma_fast"], min_periods=r["R1"]["ma_fast"]).mean()
    p["ma60"] = c.rolling(r["R1"]["ma_slow"], min_periods=r["R1"]["ma_slow"]).mean()
    p["mom20"] = c / c.shift(20) - 1.0
    p["mom60"] = c / c.shift(60) - 1.0
    p["vol20"] = r1.rolling(20, min_periods=20).std(ddof=1) * SQRT252
    p["dd60"] = c / c.rolling(60, min_periods=60).max() - 1.0
    p["rsi14"] = wilder_rsi(c, 14)
    p["bb_std20"] = c.rolling(20, min_periods=20).std(ddof=0)
    p["bb_low"] = p["ma20"] - 2.0 * p["bb_std20"]
    p["bb_high"] = p["ma20"] + 2.0 * p["bb_std20"]
    p["don_hi20"] = h.rolling(20, min_periods=20).max().shift(1)
    p["don_lo10"] = l.rolling(10, min_periods=10).min().shift(1)
    r3 = r["R3"]
    p["mom60_q"] = p["mom60"].rolling(r3["quantile_lookback"], min_periods=r3["min_periods"]).apply(
        lambda a: float((a <= a[-1]).mean()), raw=True)
    return p


# --------------------------------------------------------------------------- #
# 2. 市场阶段分类（R1 主口径 / R2、R3 对照 / ZigZag 仅事后描述）
# --------------------------------------------------------------------------- #
def apply_min_days(raw: pd.Series, min_days: int) -> pd.Series:
    if min_days <= 1:
        return raw.copy()
    out, cur, cand, cnt = [], None, None, 0
    for v in raw.tolist():
        if cur is None:
            cur = v
        elif v == cur:
            cand, cnt = None, 0
        else:
            if v == cand:
                cnt += 1
            else:
                cand, cnt = v, 1
            if cnt >= min_days:
                cur, cand, cnt = v, None, 0
        out.append(cur)
    return pd.Series(out, index=raw.index)


def classify_regime(p: pd.DataFrame, scheme: str = "R1",
                    overrides: dict | None = None) -> pd.Series:
    """返回 '上升'/'下行'/'震荡'，每个值仅由当日及之前收盘数据决定。"""
    cfg = dict(CFG["regime"][scheme])
    if overrides:
        cfg.update(overrides)
    if scheme == "R1":
        bull = ((p["close"] > p["ma60"]) & (p["ma20"] > p["ma60"]) &
                (p["mom60"] >= cfg["bull_mom"]) & (p["dd60"] > cfg["bull_dd_floor"]))
        bear = ((p["close"] < p["ma60"]) & (p["ma20"] < p["ma60"]) &
                (p["mom60"] <= cfg["bear_mom"]))
    elif scheme == "R2":
        bull = ((p["close"] > p["ma60"]) & (p["ma20"] > p["ma60"]) &
                (p["mom20"] >= cfg["bull_mom"]))
        bear = ((p["close"] < p["ma60"]) & (p["ma20"] < p["ma60"]) &
                (p["mom20"] <= cfg["bear_mom"]))
    elif scheme == "R3":
        bull = p["mom60_q"] >= cfg["bull_q"]
        bear = p["mom60_q"] <= cfg["bear_q"]
    else:
        raise ValueError(scheme)
    raw = pd.Series(np.where(bull.fillna(False), "上升",
                             np.where(bear.fillna(False), "下行", "震荡")),
                    index=p.index)
    return apply_min_days(raw, int(cfg["min_state_days"]))


def zigzag_labels(close: pd.Series, pct: float = 0.20) -> pd.Series:
    """事后波峰波谷划分：仅作描述性参考，含未来信息，严禁用于交易。

    direction=1 表示自 pivot 低点向上寻找峰值；发生 pct 回撤时确认峰值并把
    [pivot, peak] 标为「上升」；direction=-1 反之，把 [pivot, trough] 标为「下行」。
    """
    vals = close.values
    n = len(vals)
    labels = ["震荡"] * n
    direction = 1
    pivot_idx = 0
    ext_idx, ext_val = 0, vals[0]
    for i in range(1, n):
        if direction == 1:
            if vals[i] > ext_val:
                ext_idx, ext_val = i, vals[i]
            elif vals[i] <= ext_val / (1 + pct) - 1e-12:
                labels[pivot_idx:ext_idx + 1] = ["上升"] * (ext_idx - pivot_idx + 1)
                pivot_idx, direction = ext_idx, -1
                ext_idx, ext_val = i, vals[i]
        else:
            if vals[i] < ext_val:
                ext_idx, ext_val = i, vals[i]
            elif vals[i] >= ext_val * (1 + pct) + 1e-12:
                labels[pivot_idx:ext_idx + 1] = ["下行"] * (ext_idx - pivot_idx + 1)
                pivot_idx, direction = ext_idx, 1
                ext_idx, ext_val = i, vals[i]
    labels[pivot_idx:n] = ["上升" if direction == 1 else "下行"] * (n - pivot_idx)
    return pd.Series(labels, index=close.index)


# --------------------------------------------------------------------------- #
# 3. 策略目标仓位（T日收盘生成，不加任何 T+1 数据）
# --------------------------------------------------------------------------- #
def build_targets(p: pd.DataFrame, regime: pd.Series) -> pd.DataFrame:
    s = CFG["strategies"]
    out = {}
    out["B0_买入持有"] = pd.Series(1.0, index=p.index)

    m1, m2 = s["M1"], s["M2"]
    out["M1_双均线择时"] = (p["ma20"] > p["ma60"]).astype(float)
    out["M2_60日动量择时"] = (p["mom60"] > 0).astype(float)

    # 有状态策略：状态由 T 日收盘决定，初始空仓
    def stateful(step_fn):
        vals = []
        st = 0.0
        for i in range(len(p)):
            st = step_fn(i, st)
            vals.append(st)
        return pd.Series(vals, index=p.index)

    m3 = s["M3"]
    out["M3_唐奇安通道突破"] = stateful(
        lambda i, st: 1.0 if p["close"].iat[i] > p["don_hi20"].iat[i]
        else (0.0 if p["close"].iat[i] < p["don_lo10"].iat[i] else st))

    m4 = s["M4"]
    out["M4_RSI均值回归"] = stateful(
        lambda i, st: 1.0 if p["rsi14"].iat[i] < m4["buy"]
        else (0.0 if p["rsi14"].iat[i] > m4["sell"] else st))

    m5 = s["M5"]
    out["M5_布林下轨低吸"] = stateful(
        lambda i, st: 1.0 if p["close"].iat[i] < p["bb_low"].iat[i]
        else (0.0 if p["close"].iat[i] > p["ma20"].iat[i] else st))

    m6 = s["M6"]
    out["M6_波动率目标仓位"] = (m6["target_vol"] / p["vol20"].replace(0, np.nan)).clip(
        m6["min_w"], m6["max_w"]).fillna(0.0)

    m7 = s["M7"]
    out["M7_回撤止损风控"] = stateful(
        lambda i, st: 0.0 if p["dd60"].iat[i] <= m7["dd_exit"]
        else (1.0 if p["close"].iat[i] > p["ma20"].iat[i] else st))

    # 月度低频：仅每月最后一个交易日调整目标，月内持有
    m8 = s["M8"]
    month_end = pd.Series(p.index, index=p.index)
    is_last = month_end.dt.to_period("M") != month_end.shift(-1).dt.to_period("M")
    raw8 = (p["ma20"] > p["ma60"]).astype(float)
    out["M8_月度低频均线择时"] = stateful(
        lambda i, st: float(raw8.iat[i]) if bool(is_last.iat[i]) else st)

    m9 = s["M9"]
    out["M9_阶段自适应三档"] = regime.map(
        {"上升": m9["bull_w"], "下行": m9["bear_w"], "震荡": m9["chop_w"]}).astype(float)

    m10 = s["M10"]
    chop_state = []
    st = 0.0
    for i in range(len(p)):
        r = regime.iat[i]
        if r == "上升":
            st = m10["bull_w"]
        elif r == "下行":
            st = m10["bear_w"]
        else:
            rv = p["rsi14"].iat[i]
            if not np.isnan(rv):
                if rv < m10["rsi_buy"]:
                    st = m10["chop_w"]
                elif rv > m10["rsi_sell"]:
                    st = 0.0
        chop_state.append(st)
    out["M10_阶段自适应+震荡低吸"] = pd.Series(chop_state, index=p.index)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- #
# 4. 统一回测撮合与绩效统计
# --------------------------------------------------------------------------- #
def stats_from_returns(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) == 0:
        return dict(n=0, total_return=np.nan, ann_return=np.nan, max_drawdown=np.nan,
                    ann_vol=np.nan, sharpe=np.nan, daily_win=np.nan, monthly_win=np.nan, t_stat=np.nan)
    eq = (1.0 + r).cumprod()
    dd = eq / eq.cummax() - 1.0
    total = float(eq.iloc[-1] - 1.0)
    ann = float((1.0 + total) ** (252.0 / len(r)) - 1.0) if total > -1 else -1.0
    sd = float(r.std(ddof=1)) if len(r) > 1 else np.nan
    mo = (1.0 + r).groupby(r.index.to_period("M")).prod() - 1.0
    return dict(
        n=len(r), total_return=total, ann_return=ann,
        max_drawdown=float(dd.min()), ann_vol=sd * SQRT252 if sd == sd else np.nan,
        sharpe=float(r.mean() / sd * SQRT252) if sd and sd > 0 else np.nan,
        daily_win=float((r > 0).mean()), monthly_win=float((mo > 0).mean()),
        t_stat=float(r.mean() / (sd / math.sqrt(len(r)))) if sd and sd > 0 else np.nan)


def run_backtest(p: pd.DataFrame, target: pd.Series, reg_exec: pd.Series,
                 slippage: float | None = None, stamp: float | None = None) -> dict:
    b = CFG["backtest"]
    slip = b["slippage_per_side"] if slippage is None else slippage
    stmp = b["stamp_duty"] if stamp is None else stamp
    comm_rate, min_comm, max_w = b["commission_rate"], b["min_commission"], b["max_position"]
    band = b.get("rebalance_band", 0.0)
    cash, shares = float(b["initial_cash"]), 0.0
    s0, s1, s2 = p.index[0], p.index[1], p.index[-1]
    eval_start, eval_end = CFG["data"]["eval_start"], CFG["data"]["eval_end"]
    days = p.index[(p.index >= eval_start) & (p.index <= eval_end)]
    eq_prev = float(b["initial_cash"])
    eq_rows, trades, rts = [], [], []
    open_rt = None
    for day in days:
        pos = p.index.get_loc(day)
        prev_day = p.index[pos - 1]
        # 1) 按前一日收盘目标，在今日开盘成交（带再平衡阈值，避免连续仓位每日噪声调仓）
        tgt = float(min(max(target.loc[prev_day], 0.0), max_w))
        if band > 0 and eq_prev > 0:
            w_now = shares * float(p["close"].iat[pos - 1]) / eq_prev
            if abs(tgt - w_now) < band:
                tgt = w_now
        op = float(p["open"].iat[pos])
        cur_val = shares * op
        base = cash + cur_val
        want_val = base * tgt
        delta_sh = 0.0
        if want_val > cur_val + 1e-8:
            px = op * (1.0 + slip)
            delta_sh = min((want_val - cur_val) / px, cash / (px * (1.0 + comm_rate)))
            notional = delta_sh * px
            fee = max(min_comm, notional * comm_rate)
            cash -= (notional + fee)
            shares += delta_sh
            side = "买"
        elif want_val < cur_val - 1e-8:
            px = op * (1.0 - slip)
            delta_sh = min((cur_val - want_val) / px, shares)
            notional = delta_sh * px
            fee = max(min_comm, notional * comm_rate)
            cash += (notional - fee - notional * stmp)
            shares -= delta_sh
            side = "卖"
        else:
            side = None
        if side and abs(delta_sh) > 1e-8:
            w_before = cur_val / base if base > 0 else 0.0
            w_after = shares * op / (cash + shares * op) if (cash + shares * op) > 0 else 0.0
            trades.append(dict(exec_date=day.strftime("%Y-%m-%d"), sig_date=prev_day.strftime("%Y-%m-%d"),
                               side=side, shares=round(delta_sh, 4), price=round(op, 4),
                               notional=round(delta_sh * op, 2), fee=round(fee, 2),
                               w_prev=round(w_before, 4), w_target=round(tgt, 4),
                               reg=str(reg_exec.loc[day])))
        # 2) 回合追踪（空仓->持仓->空仓）
        if open_rt is None and shares > 1e-8 and eq_prev > 0:
            open_rt = dict(entry_date=day.strftime("%Y-%m-%d"), entry_eq=eq_prev,
                           entry_reg=str(reg_exec.loc[day]))
        elif open_rt is not None and shares <= 1e-8:
            rts.append(dict(entry_date=open_rt["entry_date"], exit_date=day.strftime("%Y-%m-%d"),
                            entry_eq=open_rt["entry_eq"], exit_eq=eq_prev,
                            ret=eq_prev / open_rt["entry_eq"] - 1.0,
                            entry_reg=open_rt["entry_reg"],
                            hold_days=len(pd.bdate_range(open_rt["entry_date"], day.strftime("%Y-%m-%d"))) - 1))
            open_rt = None
        # 3) 收盘估值
        cl = float(p["close"].iat[pos])
        eq = cash + shares * cl
        daily_ret = eq / eq_prev - 1.0 if eq_prev > 0 else 0.0
        eq_rows.append(dict(date=day, equity=eq, daily_ret=daily_ret,
                            weight=shares * cl / eq if eq > 0 else 0.0,
                            cash=cash, reg_exec=str(reg_exec.loc[day]),
                            reg_close=str(p["regime"].iat[pos])))
        eq_prev = eq
    # 期末仍未平仓的回合按最后收盘价估值入账（标记为未实际平仓）
    if open_rt is not None:
        rts.append(dict(entry_date=open_rt["entry_date"], exit_date=days[-1].strftime("%Y-%m-%d"),
                        entry_eq=open_rt["entry_eq"], exit_eq=eq_prev,
                        ret=eq_prev / open_rt["entry_eq"] - 1.0,
                        entry_reg=open_rt["entry_reg"],
                        hold_days=len(pd.bdate_range(open_rt["entry_date"], days[-1].strftime("%Y-%m-%d"))) - 1,
                        open_at_end=True))
    eq_df = pd.DataFrame(eq_rows).set_index("date")
    tr_df = pd.DataFrame(trades)
    rt_df = pd.DataFrame(rts)
    return dict(equity=eq_df, trades=tr_df, roundtrips=rt_df, open_rt=open_rt)


def summarize_strategy(res: dict, name: str, eval_start: str, eval_end: str) -> dict:
    eq = res["equity"]
    tr, rt = res["trades"], res["roundtrips"]
    st = stats_from_returns(eq["daily_ret"])
    is_end = CFG["data"]["is_end"]
    is_r = eq.loc[eq.index <= is_end, "daily_ret"]
    oos_r = eq.loc[eq.index >= CFG["data"]["oos_start"], "daily_ret"]
    st_is, st_oos = stats_from_returns(is_r), stats_from_returns(oos_r)
    years = (pd.Timestamp(eval_end) - pd.Timestamp(eval_start)).days / 365.25
    win = float((rt["ret"] > 0).mean()) if len(rt) else np.nan
    return dict(
        name=name,
        trades=int(len(tr)),
        trades_per_year=round(len(tr) / years, 1),
        avg_weight=round(float(eq["weight"].mean()), 4),
        turnover_per_year=round(float(tr["notional"].sum() / eq["equity"].mean()) / years, 2),
        roundtrips=int(len(rt)),
        rt_win_rate=win,
        rt_avg_ret=float(rt["ret"].mean()) if len(rt) else np.nan,
        rt_median_ret=float(rt["ret"].median()) if len(rt) else np.nan,
        is_total=st_is["total_return"], oos_total=st_oos["total_return"],
        is_ann=st_is["ann_return"], oos_ann=st_oos["ann_return"],
        is_mdd=st_is["max_drawdown"], oos_mdd=st_oos["max_drawdown"],
        **{k: st[k] for k in ("n", "total_return", "ann_return", "max_drawdown",
                              "ann_vol", "sharpe", "daily_win", "monthly_win", "t_stat")})


def summarize_by_regime(res: dict, name: str) -> list[dict]:
    eq, rt = res["equity"], res["roundtrips"]
    rows = []
    for g in ("上升", "下行", "震荡"):
        sub = eq.loc[eq["reg_exec"] == g, "daily_ret"]
        st = stats_from_returns(sub)
        rt_g = rt.loc[rt["entry_reg"] == g] if len(rt) else rt
        # 阶段内月度胜率（仅统计该阶段交易日≥5天的月份）
        mo = (1 + sub).groupby(sub.index.to_period("M")).prod() - 1
        cnt = sub.groupby(sub.index.to_period("M")).size()
        mo = mo[cnt >= 5]
        rows.append(dict(
            name=name, regime=g, n_days=st["n"],
            day_share=round(st["n"] / len(eq), 4),
            total_return=st["total_return"], ann_return=st["ann_return"],
            max_drawdown=st["max_drawdown"], sharpe=st["sharpe"],
            daily_win=st["daily_win"], monthly_win=float((mo > 0).mean()) if len(mo) else np.nan,
            t_stat=st["t_stat"],
            rt_count=int(len(rt_g)),
            rt_win_rate=float((rt_g["ret"] > 0).mean()) if len(rt_g) else np.nan,
            rt_avg_ret=float(rt_g["ret"].mean()) if len(rt_g) else np.nan))
    return rows


def regime_periods(reg: pd.Series, start: str, end: str) -> pd.DataFrame:
    s = reg.loc[(reg.index >= start) & (reg.index <= end)]
    change = s != s.shift(1)
    grp = change.cumsum()
    out = []
    for _, g in s.groupby(grp):
        out.append(dict(regime=g.iloc[0], start=g.index[0].strftime("%Y-%m-%d"),
                        end=g.index[-1].strftime("%Y-%m-%d"), days=len(g)))
    return pd.DataFrame(out)


def lookahead_guard(p: pd.DataFrame, scheme: str, check_dates: list[str]) -> dict:
    """截断未来数据重算指标/阶段/目标，验证与全量计算一致。"""
    ind_full = compute_indicators(p)
    reg_full = classify_regime(ind_full, scheme)
    tgt_full = build_targets(ind_full, reg_full)
    diffs = []
    for ds in check_dates:
        t = pd.Timestamp(ds)
        cut = p.loc[:t].copy()
        ind_cut = compute_indicators(cut)
        reg_cut = classify_regime(ind_cut, scheme)
        tgt_cut = build_targets(ind_cut, reg_cut)
        d_reg = str(reg_full.loc[t]) != str(reg_cut.loc[t])
        d_tgt = float(tgt_full.loc[t].max()) - float(tgt_cut.loc[t].max())
        diffs.append(dict(date=ds, regime_full=str(reg_full.loc[t]),
                          regime_truncated=str(reg_cut.loc[t]),
                          regime_diff=d_reg, target_max_diff=round(abs(d_tgt), 10)))
    return dict(scheme=scheme, checked=len(diffs),
                all_pass=all((not x["regime_diff"]) and x["target_max_diff"] < 1e-9 for x in diffs),
                details=diffs)


# --------------------------------------------------------------------------- #
# 5. 主流程
# --------------------------------------------------------------------------- #
def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="跳过多指数与敏感性，仅主口径")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    scheme = CFG["regime"]["primary_scheme"]
    start, end = CFG["data"]["eval_start"], CFG["data"]["eval_end"]

    p = compute_indicators(load_index(CFG["data"]["primary_code"]))
    p["regime"] = classify_regime(p, scheme)
    p["regime_R2"] = classify_regime(p, "R2")
    p["regime_R3"] = classify_regime(p, "R3")
    p["zigzag_20pct"] = zigzag_labels(p["close"], CFG["regime"]["zigzag"]["pct_threshold"])
    p["reg_exec"] = p["regime"].shift(1).fillna(p["regime"])
    p.to_csv(OUT / "regime_series.csv", encoding="utf-8-sig")

    # 阶段统计
    ev = p.loc[(p.index >= start) & (p.index <= end)]
    periods = regime_periods(p["regime"], start, end)
    periods.to_csv(OUT / "regime_periods.csv", index=False, encoding="utf-8-sig")
    reg_sum = []
    for g in ("上升", "下行", "震荡"):
        s = ev.loc[ev["regime"] == g, "ret1"].fillna(0.0)
        reg_sum.append(dict(regime=g, days=int((ev["regime"] == g).sum()),
                            day_share=round((ev["regime"] == g).mean(), 4),
                            periods=int((periods["regime"] == g).sum()),
                            avg_period_days=round(periods.loc[periods["regime"] == g, "days"].mean(), 1),
                            avg_daily_ret=float(s.mean()), ann_vol=float(s.std(ddof=1) * SQRT252),
                            idx_total_ret=float((1 + s).prod() - 1),
                            idx_max_dd=stats_from_returns(s)["max_drawdown"]))
    pd.DataFrame(reg_sum).to_csv(OUT / "regime_summary.csv", index=False, encoding="utf-8-sig")
    print("[regime]", pd.DataFrame(reg_sum)[["regime", "days", "day_share", "periods", "idx_total_ret"]].to_string(index=False), flush=True)

    # 目标仓位与统一回测
    targets = build_targets(p, p["regime"])
    overall, by_regime, results = [], [], {}
    for name in targets.columns:
        res = run_backtest(p, targets[name], p["reg_exec"])
        results[name] = res
        overall.append(summarize_strategy(res, name, start, end))
        by_regime.extend(summarize_by_regime(res, name))
        res["equity"].to_csv(OUT / f"equity_{name}.csv", encoding="utf-8-sig")
        res["trades"].to_csv(OUT / f"trades_{name}.csv", index=False, encoding="utf-8-sig")
        res["roundtrips"].to_csv(OUT / f"roundtrips_{name}.csv", index=False, encoding="utf-8-sig")
        m = overall[-1]
        print(f"[{name:22s}] ret={m['total_return']:+.2%} mdd={m['max_drawdown']:+.2%} "
              f"sharpe={m['sharpe']:.2f} rt_win={m['rt_win_rate']:.1%} trades={m['trades']}", flush=True)
    ov = pd.DataFrame(overall)
    ov.to_csv(OUT / "strategy_overall.csv", index=False, encoding="utf-8-sig")
    br = pd.DataFrame(by_regime)
    br.to_csv(OUT / "strategy_by_regime.csv", index=False, encoding="utf-8-sig")
    br.pivot(index="name", columns="regime", values="total_return")[
        ["上升", "下行", "震荡"]].to_csv(OUT / "matrix_regime_return.csv", encoding="utf-8-sig")
    br.pivot(index="name", columns="regime", values="rt_win_rate")[
        ["上升", "下行", "震荡"]].to_csv(OUT / "matrix_regime_rtwin.csv", encoding="utf-8-sig")

    # 无未来函数校验
    check_dates = ["2010-06-01", "2015-06-12", "2018-10-18", "2020-03-23", "2021-12-31", "2024-09-30", "2026-06-30"]
    guard = lookahead_guard(p, scheme, check_dates)
    (OUT / "lookahead_check.json").write_text(json.dumps(guard, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[lookahead]", guard["all_pass"], flush=True)
    assert guard["all_pass"], "未来函数校验未通过"

    if not args.quick:
        # 方案对照（R2/R3 阶段分布与 M9/M10 表现）
        sch_rows = []
        for sc in ("R1", "R2", "R3"):
            r = p[f"regime_{sc}"] if sc != "R1" else p["regime"]
            ev_r = r.loc[(r.index >= start) & (r.index <= end)]
            t = build_targets(p, r)
            for nm in ("M9_阶段自适应三档", "M10_阶段自适应+震荡低吸"):
                res = run_backtest(p, t[nm], r.shift(1).fillna(r))
                m = summarize_strategy(res, nm, start, end)
                sch_rows.append(dict(scheme=sc, name=nm,
                                     bull_share=round((ev_r == "上升").mean(), 4),
                                     bear_share=round((ev_r == "下行").mean(), 4),
                                     chop_share=round((ev_r == "震荡").mean(), 4),
                                     **{k: m[k] for k in ("total_return", "max_drawdown", "sharpe", "rt_win_rate", "trades")}))
            # 分阶段上证指数收益
            for g in ("上升", "下行", "震荡"):
                s = ev.loc[ev_r == g, "ret1"].fillna(0.0)
                sch_rows.append(dict(scheme=sc, name=f"指数_{g}",
                                     bull_share=round((ev_r == "上升").mean(), 4),
                                     bear_share=round((ev_r == "下行").mean(), 4),
                                     chop_share=round((ev_r == "震荡").mean(), 4),
                                     total_return=float((1 + s).prod() - 1),
                                     max_drawdown=np.nan, sharpe=np.nan, rt_win_rate=np.nan, trades=np.nan))
        pd.DataFrame(sch_rows).to_csv(OUT / "scheme_comparison.csv", index=False, encoding="utf-8-sig")

        # 滑点 / 印花税敏感性
        sens = []
        focus = ["B0_买入持有", "M1_双均线择时", "M2_60日动量择时", "M6_波动率目标仓位",
                 "M9_阶段自适应三档", "M10_阶段自适应+震荡低吸"]
        for sl in CFG["sensitivity"]["slippage_list"]:
            for stmp in CFG["sensitivity"]["stamp_list"]:
                for nm in focus:
                    res = run_backtest(p, targets[nm], p["reg_exec"], slippage=sl, stamp=stmp)
                    m = summarize_strategy(res, nm, start, end)
                    sens.append(dict(slippage=sl, stamp=stmp, name=nm,
                                     total_return=m["total_return"], max_drawdown=m["max_drawdown"],
                                     sharpe=m["sharpe"], rt_win_rate=m["rt_win_rate"], trades=m["trades"]))
        pd.DataFrame(sens).to_csv(OUT / "sensitivity_cost.csv", index=False, encoding="utf-8-sig")

        # 阶段阈值敏感性（对 M9 / M10）
        ps = []
        for bm in CFG["sensitivity"]["bull_mom_list"]:
            for br_ in CFG["sensitivity"]["bear_mom_list"]:
                for md in CFG["sensitivity"]["min_state_days_list"]:
                    r = classify_regime(p, "R1", {"bull_mom": bm, "bear_mom": br_, "min_state_days": md})
                    ev_r = r.loc[(r.index >= start) & (r.index <= end)]
                    t = build_targets(p, r)
                    for nm in ("M9_阶段自适应三档", "M10_阶段自适应+震荡低吸"):
                        res = run_backtest(p, t[nm], r.shift(1).fillna(r))
                        m = summarize_strategy(res, nm, start, end)
                        ps.append(dict(bull_mom=bm, bear_mom=br_, min_state_days=md, name=nm,
                                       bull_share=round((ev_r == "上升").mean(), 4),
                                       bear_share=round((ev_r == "下行").mean(), 4),
                                       total_return=m["total_return"], max_drawdown=m["max_drawdown"],
                                       sharpe=m["sharpe"], trades=m["trades"]))
        pd.DataFrame(ps).to_csv(OUT / "sensitivity_regime_params.csv", index=False, encoding="utf-8-sig")

        # 多指数稳健性
        rob = []
        for code in CFG["data"]["check_codes"]:
            pc = compute_indicators(load_index(code))
            pc["regime"] = classify_regime(pc, scheme)
            pc["reg_exec"] = pc["regime"].shift(1).fillna(pc["regime"])
            tc = build_targets(pc, pc["regime"])
            for nm in targets.columns:
                res = run_backtest(pc, tc[nm], pc["reg_exec"])
                m = summarize_strategy(res, nm, start, end)
                rob.append(dict(code=code, name=nm, **{k: m[k] for k in
                            ("total_return", "ann_return", "max_drawdown", "sharpe", "rt_win_rate", "trades")}))
                for g in ("上升", "下行", "震荡"):
                    sub = res["equity"].loc[res["equity"]["reg_exec"] == g, "daily_ret"]
                    st = stats_from_returns(sub)
                    rob.append(dict(code=code, name=f"{nm}|{g}", total_return=st["total_return"],
                                    ann_return=st["ann_return"], max_drawdown=st["max_drawdown"],
                                    sharpe=st["sharpe"], rt_win_rate=np.nan, trades=np.nan))
        pd.DataFrame(rob).to_csv(OUT / "index_robustness.csv", index=False, encoding="utf-8-sig")
        print(f"[all done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()

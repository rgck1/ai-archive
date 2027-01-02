# -*- coding: utf-8 -*-
"""横截面槽位组合模拟器：信号日收盘→次日开盘等额买入(K个槽)，支持固定持有/止损/止盈/移动止损/均线离场。"""
import numpy as np
import pandas as pd


def sim_slots(p, sig, K=5, hold_n=20, sl=None, tp=None, trail=None, ma_exit=None,
              cb=0.0013, cs=0.0018, score=None, mask=None, dates=None, tradable=False):
    O = p.O.values; H = p.H.values; L = p.L.values; C = p.C.values
    N = C.shape[1]
    T = C.shape[0]
    dates = p.dates if dates is None else dates
    sv = sig.values.astype(bool) & p.valid.values
    if mask is not None:
        sv = sv & mask.values.astype(bool)
    sc = score.values if score is not None else None
    ma = ma_exit.values if ma_exit is not None else None
    cbuy = p.can_buy.values if tradable else None
    csell = p.can_sell.values if tradable else None
    owdn = p.oneword_dn.values if tradable else None

    cash = 1.0
    units = np.zeros(N); pos = np.zeros(N, bool)
    epx = np.zeros(N); et = np.zeros(N, int); peak = np.zeros(N)
    pend_sell = np.zeros(N, bool)
    eq = np.ones(T)
    trades = []
    for t in range(1, T):
        o = O[t]; h = H[t]; l = L[t]; c = C[t]
        # 1) 开盘按前日信号卖出
        if pend_sell.any():
            for j in np.where(pend_sell & pos)[0]:
                px = o[j]
                if not np.isfinite(px):
                    continue
                if csell is not None and not csell[t, j]:
                    continue  # 开盘跌停卖不出，顺延
                cash += units[j] * px * (1 - cs)
                ret = (px * (1 - cs)) / (epx[j] / (1 - cb)) - 1
                trades.append({"entry_date": dates[et[j]], "exit_date": dates[t], "ret": ret,
                               "days": int(t - et[j]), "code": p.codes[j]})
                units[j] = 0; pos[j] = False; pend_sell[j] = False
        # 2) 开盘买入
        free = K - int(pos.sum())
        if free > 0:
            okb = np.isfinite(o) if cbuy is None else (np.isfinite(o) & cbuy[t])
            cand = np.where(sv[t - 1] & ~pos & ~pend_sell & okb)[0]
            if len(cand) > free:
                if sc is not None:
                    order = cand[np.argsort(-np.nan_to_num(sc[t - 1, cand], nan=-1e18))]
                else:
                    order = cand
                cand = order[:free]
            for j in cand:
                eq_prev = cash + float(np.nansum(units * C[t - 1]))
                alloc = min(max(cash, 0.0), eq_prev / K)
                if alloc <= 1e-9:
                    break
                units[j] = alloc * (1 - cb) / o[j]
                cash -= alloc
                epx[j] = o[j]; et[j] = t; peak[j] = h[j]; pos[j] = True; pend_sell[j] = False
        # 3) 盘中止损/止盈/移动止损
        if pos.any():
            intra = pos if owdn is None else (pos & ~owdn[t])
            if sl is not None:
                trig = epx * (1 - sl)
                hit = intra & np.isfinite(l) & (l <= trig)
                for j in np.where(hit)[0]:
                    px = min(o[j], trig[j]) if np.isfinite(o[j]) else trig[j]
                    cash += units[j] * px * (1 - cs)
                    trades.append({"entry_date": dates[et[j]], "exit_date": dates[t],
                                   "ret": (px * (1 - cs)) / (epx[j] / (1 - cb)) - 1,
                                   "days": int(t - et[j]), "code": p.codes[j]})
                    units[j] = 0; pos[j] = False; pend_sell[j] = False
                if trail is not None:
                    peak = np.where(pos, np.maximum(peak, h), peak)
            elif trail is not None:
                peak = np.where(pos, np.maximum(peak, h), peak)
                trig = peak * (1 - trail)
                hit = intra & np.isfinite(l) & (l <= trig)
                for j in np.where(hit)[0]:
                    px = min(o[j], trig[j]) if np.isfinite(o[j]) else trig[j]
                    cash += units[j] * px * (1 - cs)
                    trades.append({"entry_date": dates[et[j]], "exit_date": dates[t],
                                   "ret": (px * (1 - cs)) / (epx[j] / (1 - cb)) - 1,
                                   "days": int(t - et[j]), "code": p.codes[j]})
                    units[j] = 0; pos[j] = False; pend_sell[j] = False
            if tp is not None:
                trig = epx * (1 + tp)
                hit = intra & np.isfinite(h) & (h >= trig)
                for j in np.where(hit)[0]:
                    px = max(o[j], trig[j]) if np.isfinite(o[j]) else trig[j]
                    cash += units[j] * px * (1 - cs)
                    trades.append({"entry_date": dates[et[j]], "exit_date": dates[t],
                                   "ret": (px * (1 - cs)) / (epx[j] / (1 - cb)) - 1,
                                   "days": int(t - et[j]), "code": p.codes[j]})
                    units[j] = 0; pos[j] = False; pend_sell[j] = False
        # 4) 收盘信号：固定持有到期 / 跌破均线
        if pos.any():
            if hold_n is not None:
                due = pos & ((t - et) >= hold_n)
                pend_sell |= due
            if ma is not None:
                hitm = pos & np.isfinite(ma[t]) & (c < ma[t])
                pend_sell |= hitm
        eq[t] = cash + float(np.nansum(units * np.where(np.isfinite(c), c, 0.0)))
    # 期末平仓
    if pos.any():
        for j in np.where(pos)[0]:
            px = C[T - 1, j]
            cash += units[j] * px * (1 - cs)
            trades.append({"entry_date": dates[et[j]], "exit_date": dates[T - 1],
                           "ret": (px * (1 - cs)) / (epx[j] / (1 - cb)) - 1,
                           "days": int(T - 1 - et[j]), "code": p.codes[j]})
        eq[T - 1] = cash
    return eq, pd.DataFrame(trades)

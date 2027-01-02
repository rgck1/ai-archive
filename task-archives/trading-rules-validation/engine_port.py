# -*- coding: utf-8 -*-
"""组合/仓位管理类规则检验：分散、再平衡、定投、补仓/加仓、杠杆、波动率目标、回撤控制、日度追涨杀跌、月初效应、低估值。"""
import os, glob
import numpy as np
import pandas as pd
from common import ROOT, perf, trade_stats


# ---------- 1. 分散化 ----------
def random_baskets(p, Ns=(1, 3, 5, 10, 20, 50), n_draw=200, seed=7, hold_years=1):
    rng = np.random.default_rng(seed)
    C = p.C; dates = p.dates
    years = sorted(set(dates.year))
    rows = []
    for N in Ns:
        rets = []; dds = []
        for y in years:
            di = np.where(dates.year == y)[0]
            if len(di) < 100:
                continue
            i0, i1 = di[0], di[-1]
            # 年初前至少有 250 个交易日的历史，且当年首末日有价格
            elig = np.where(p.valid.iloc[i0].values & p.valid.iloc[i1].values & (np.arange(C.shape[1]) >= 0))[0]
            # 剔除年初刚上市（前 120 日无价格）
            if i0 >= 120:
                elig = elig[np.isfinite(p.C.values[i0 - 120, elig])]
            if len(elig) < N:
                continue
            for _ in range(n_draw):
                cols = rng.choice(elig, size=N, replace=False)
                px = C.values[i0:i1 + 1, cols]
                w = px / px[0]
                port = w.mean(axis=1)
                ret = port[-1] - 1 - 0.0031
                pk = np.maximum.accumulate(port)
                dd = (port / pk - 1).min()
                rets.append(ret); dds.append(dd)
        rets = np.array(rets); dds = np.array(dds)
        rows.append({"分散只数": N, "样本组合数": len(rets), "平均年收益": rets.mean(), "中位年收益": np.median(rets),
                     "收益5%分位": np.quantile(rets, 0.05), "亏损概率": (rets < 0).mean(),
                     "平均年内最大回撤": dds.mean(), "最差回撤": dds.min(),
                     "收益标准差": rets.std()})
    return pd.DataFrame(rows)


def equal_weight_all(p):
    """全样本等权、每年再平衡 vs 买入持有(不再平衡，按市值漂移)。"""
    C = p.C.values; dates = p.dates
    years = sorted(set(dates.year))
    rets = []
    for y in years:
        di = np.where(dates.year == y)[0]
        i0, i1 = di[0], di[-1]
        cols = np.where(p.valid.iloc[i0].values & p.valid.iloc[i1].values)[0]
        if i0 >= 120:
            cols = cols[np.isfinite(C[i0 - 120, cols])]
        px = C[i0:i1 + 1, cols]
        norm = px / px[0]
        port = norm.mean(axis=1)
        rets.append((y, port[-1] - 1 - 0.0031, (port / np.maximum.accumulate(port) - 1).min(), len(cols)))
    return pd.DataFrame(rets, columns=["年份", "等权年收益", "年内最大回撤", "样本数"])


# ---------- 2. 再平衡 ----------
def _mat(p, codes):
    idx = p.dates
    out = pd.DataFrame(index=idx, columns=codes, dtype=float)
    for c in codes:
        if c in p.C.columns:
            s = p.C[c].reindex(idx).ffill()
            out[c] = s
    return out


def rebalance_study(pe, start="2014-01-02", end="2026-12-31", cost=0.0013):
    """股债 60/40、永久组合、等权 4 资产：不再平衡 vs 年/季/月/阈值再平衡。"""
    px = _mat(pe, ["510300", "511010", "518880", "510500", "510880"]).loc[start:end]
    px = px.dropna(how="any")
    bonds = ["511010"]
    rows = []

    def run(w, freq, thresh=None, cash_w=0.0, cash_r=0.02):
        w = np.array(w, float); w = np.append(w, cash_w)
        vals = px.values
        n = len(vals); k = vals.shape[1] + 1
        cur = w.copy() * 1.0
        val = 1.0
        eq = np.ones(n)
        turnover = 0.0
        last_reb = None
        for i in range(1, n):
            r = np.append(vals[i] / vals[i - 1] - 1, cash_r / 252)
            cur = cur * (1 + r)
            val = val * cur.sum()
            cur = cur / cur.sum()
            do = False
            d = px.index[i]
            if freq == "M" and d.month != px.index[i - 1].month:
                do = True
            if freq == "Q" and d.to_period("Q") != px.index[i - 1].to_period("Q"):
                do = True
            if freq == "Y" and d.year != px.index[i - 1].year:
                do = True
            if thresh is not None and np.abs(cur - w).max() > thresh:
                do = True
            if do:
                t = np.abs(cur - w).sum()
                val *= (1 - cost * t)
                turnover += t
                cur = w.copy()
            eq[i] = val
        m = perf(eq)
        m.update({"年均换手": turnover / (len(eq) / 252), "策略": freq if thresh is None else "阈值%.0f%%" % (thresh * 100)})
        return m

    specs = [
        ("股债60/40", [0.6, 0.4, 0.0, 0.0, 0.0], 0.0),
        ("股债50/50", [0.5, 0.5, 0.0, 0.0, 0.0], 0.0),
        ("永久组合25x4", [0.25, 0.25, 0.25, 0.0, 0.0], 0.25),
        ("等权四资产(300/500/红利/国债)", [0.25, 0.25, 0.0, 0.25, 0.25], 0.0),
    ]
    for name, w, cw in specs:
        for freq, th in [("N", None), ("Y", None), ("Q", None), ("M", None), ("M", 0.05)]:
            r = run(w, freq, th, cash_w=cw)
            r["组合"] = name
            rows.append(r)
    return pd.DataFrame(rows)


# ---------- 3. 定投 vs 一次性 ----------
def _irr(cfs, guess=0.1):
    """cfs: list of (days_from_start, amount) 投入为负、期末价值为正。返回年化IRR。"""
    t = np.array([c[1] for c in cfs], float) / 252.0
    a = np.array([c[0] for c in cfs], float)
    lo, hi = -0.95, 3.0
    f = lambda r: np.sum(a / (1 + r) ** t)
    if f(lo) * f(hi) > 0:
        return np.nan
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def dca_study(p, code="510300", months=36, start="2010-06-01", end="2026-12-31"):
    s = p.raw[code]
    s = s[(s.index >= start) & (s.index <= end)]
    idx = s.index
    o = s["open"].values; c = s["close"].values
    # 每月首个交易日
    mon = pd.Series(idx, index=idx).dt.to_period("M")
    first = ~mon.duplicated(keep="first")
    fidx = np.where(first.values)[0]
    rows = []
    for a in range(len(fidx) - months):
        i0 = fidx[a]; i1 = fidx[a + months] - 1 if a + months < len(fidx) else len(idx) - 1
        if i1 >= len(idx):
            continue
        buys = fidx[a:a + months]
        # 定投: 每次买 1/months 份(按市值份额), 以开盘价成交
        shares = sum((1.0 / months) * (1 - 0.0013) / o[b] for b in buys)
        val = shares * c[i1]
        cfs = [(-(1.0 / months), b - i0) for b in buys] + [(val, i1 - i0)]
        r_dca = _irr(cfs)
        # 一次性
        sh_l = (1 - 0.0013) / o[i0]
        r_ls = (sh_l * c[i1] * (1 - 0.0013)) ** (252 / (i1 - i0)) - 1
        rows.append({"start": idx[i0].date(), "r_dca": r_dca, "r_lump": r_ls,
                     "total_dca": val - 1, "total_lump": sh_l * c[i1] * (1 - 0.0013) - 1})
    d = pd.DataFrame(rows)
    return d


# ---------- 4. 补仓/加仓/分批 ----------
def add_position_study(p, code="510300", months=36, start="2010-06-01", end="2026-12-31", cash_r=0.02):
    s = p.raw[code]
    s = s[(s.index >= start) & (s.index <= end)]
    idx = s.index
    o = s["open"].values; c = s["close"].values; lo = s["low"].values
    mon = pd.Series(idx, index=idx).dt.to_period("M")
    first = ~mon.duplicated(keep="first")
    fidx = np.where(first.values)[0]
    out = []
    for a in range(len(fidx) - months):
        i0 = fidx[a]; i1 = fidx[a + months] - 1 if a + months < len(fidx) else len(idx) - 1
        n = i1 - i0 + 1
        oo = o[i0:i1 + 1]; cc = c[i0:i1 + 1]; ll = lo[i0:i1 + 1]

        def sim(mode):
            # 返回 (期末净值, 最大回撤)，单位本金
            cash = 1.0; shares = 0.0; cost_base = 0.0  # 累计买入成本
            tranches = {"one": [1.0], "third": [1 / 3], "avgdown": [1 / 3, 1 / 3, 1 / 3],
                        "martin": [1 / 7, 2 / 7, 4 / 7], "pyramid": [1 / 3, 1 / 3, 1 / 3],
                        "stagger": [1 / 3, 1 / 3, 1 / 3]}[mode]
            used = 0; avg = 0.0; eq = np.ones(n)
            for k in range(n):
                if mode in ("one", "third", "avgdown", "martin", "pyramid"):
                    if k == 0:
                        amt = min(cash, tranches[0]); shares += amt * (1 - 0.0013) / oo[0]; cash -= amt
                        used = 1; cost_base = amt; avg = oo[0]
                    elif mode == "avgdown" and 1 <= used < 3 and ll[k] <= avg * 0.9:
                        amt = min(cash, tranches[used]); px = min(oo[k], avg * 0.9)
                        shares += amt * (1 - 0.0013) / px; cash -= amt; cost_base += amt; used += 1
                        avg = cost_base / max(shares, 1e-12)
                    elif mode == "martin" and 1 <= used < 3 and ll[k] <= avg * 0.9:
                        amt = min(cash, tranches[used]); px = min(oo[k], avg * 0.9)
                        shares += amt * (1 - 0.0013) / px; cash -= amt; cost_base += amt; used += 1
                        avg = cost_base / max(shares, 1e-12)
                    elif mode == "pyramid" and 1 <= used < 3 and oo[k] >= avg * 1.1:
                        amt = min(cash, tranches[used]); px = max(oo[k], avg * 1.1)
                        shares += amt * (1 - 0.0013) / px; cash -= amt; cost_base += amt; used += 1
                        avg = cost_base / max(shares, 1e-12)
                elif mode == "stagger":
                    if k in (0, 21, 42):
                        amt = min(cash, tranches[0]); shares += amt * (1 - 0.0013) / oo[k]; cash -= amt
                cash *= (1 + cash_r / 252)
                eq[k] = cash + shares * cc[k]
            eq[0] = 1.0
            return eq, eq[-1] - 1, (eq / np.maximum.accumulate(eq) - 1).min()

        for mode in ["one", "third", "avgdown", "martin", "pyramid", "stagger"]:
            eq, r, dd = sim(mode)
            out.append({"start": idx[i0].date(), "mode": mode, "ret": r, "dd": dd})
    return pd.DataFrame(out)


# ---------- 5. 杠杆 / 波动率目标 / 回撤控制 ----------
def daily_path_studies(p, code="510300", start="2013-01-04", end="2026-12-31"):
    s = p.raw[code]
    s = s[(s.index >= start) & (s.index <= end)]
    r = s["close"].pct_change().fillna(0).values
    n = len(r)
    vol20 = pd.Series(r).rolling(20).std().shift(1).values * np.sqrt(252)
    out = {}
    # 1x 基准
    eq1 = np.cumprod(1 + r)
    out["买入持有"] = perf(eq1)
    # 杠杆 2x / 1.5x，融资成本 6%/年
    for lev in (1.5, 2.0):
        rl = lev * r - (lev - 1) * 0.06 / 252
        out["%.1f倍杠杆(融资6%%)" % lev] = perf(np.cumprod(1 + rl))
    # 波动率目标 15%
    w = np.clip(0.15 / np.where(np.isfinite(vol20) & (vol20 > 0), vol20, 0.2), 0, 1)
    w[0] = 1.0
    prev = np.concatenate(([1.0], w[:-1]))
    turn = np.abs(w - prev)
    rv = prev * r - turn * 0.0013
    out["波动率目标15%"] = perf(np.cumprod(1 + rv))
    # 回撤控制：净值从高点回撤>10% 后降至半仓，回到新高再满仓
    eq = 1.0; peak = 1.0; wt = 1.0; curve = np.ones(n); turnover = 0.0
    for i in range(1, n):
        eq *= (1 + wt * r[i])
        curve[i] = eq
        peak = max(peak, eq)
        new_w = 0.5 if eq / peak - 1 <= -0.10 else 1.0
        if new_w != wt:
            turnover += abs(new_w - wt)
            eq *= (1 - 0.0013 * abs(new_w - wt))
            wt = new_w
    out["回撤10%降半仓"] = perf(curve)
    # 简单择时：MA200 / MA60 / MA20 / 缓冲 (在标的自身)
    c = s["close"]
    for w_ in (20, 60, 120, 200):
        ma = c.rolling(w_).mean().values
        sig = np.where(np.isfinite(ma), (c.values > ma).astype(float), 1.0)
        pos = np.concatenate(([0.0], sig[:-1]))
        turn = np.abs(np.diff(np.concatenate(([0.0], pos))))
        ret = pos * r - turn * 0.0013
        m = perf(np.cumprod(1 + ret)); m["平均仓位"] = pos.mean()
        out["MA%d择时" % w_] = m
    ma200 = c.rolling(200).mean().values
    sig = np.where(np.isfinite(ma200), np.where(c.values > ma200 * 1.02, 1.0, np.where(c.values < ma200 * 0.98, 0.0, np.nan)), 1.0)
    sig = pd.Series(sig).ffill().fillna(1.0).values
    pos = np.concatenate(([0.0], sig[:-1])); turn = np.abs(np.diff(np.concatenate(([0.0], pos))))
    m = perf(np.cumprod(1 + pos * r - turn * 0.0013)); m["平均仓位"] = pos.mean()
    out["MA200+2%缓冲"] = m
    return pd.DataFrame(out).T


# ---------- 6. 日度追涨杀跌（横截面） ----------
def chase_daily(p, top_frac=0.1, cb=0.0013, cs=0.0018, start="2010-01-04"):
    """日度横截面：按前一日涨跌幅分组，次日开盘买入、再次日开盘卖出（open-to-open，避免收盘涨停不可买偏差）。
    同时给出毛收益与扣成本后收益。"""
    R = p.RET.values
    O = p.O.values
    valid = p.valid.values
    dates = p.dates
    i0 = max(int(np.where(dates >= pd.Timestamp(start))[0][0]), 1)
    rows = []
    # open-to-open 收益矩阵
    OO = np.full_like(O, np.nan)
    OO[:-1] = O[1:] / O[:-1] - 1
    OO = np.clip(OO, -0.21, 0.21)
    for name, sign in [("追涨(买昨日涨幅前10%)", 1), ("杀跌(买昨日涨幅前10%的反向:买昨日跌幅前10%)", -1)]:
        prev_sel = None
        eq = 1.0; eq_g = 1.0; curve = []
        for t in range(i0, R.shape[0] - 1):
            r_prev = np.where(valid[t - 1], R[t - 1], np.nan)
            ok = np.isfinite(r_prev) & valid[t] & np.isfinite(OO[t])
            k = int(ok.sum() * top_frac)
            if k < 5:
                curve.append(eq); continue
            idx = np.where(ok)[0]
            rank = idx[np.argsort(r_prev[idx] * sign)]
            sel = rank[-k:]
            ret = np.nanmean(OO[t, sel])
            if prev_sel is None:
                turn = 1.0
            else:
                turn = 1 - len(set(sel) & set(prev_sel)) / max(len(sel), 1)
            cost = turn * (cb + cs)
            eq_g *= (1 + ret)
            eq *= (1 + ret - cost)
            curve.append(eq)
            prev_sel = set(sel)
        m = perf(np.array(curve))
        m["策略"] = name
        m["毛年化"] = eq_g ** (252 / len(curve)) - 1
        rows.append(m)
    ep = np.nanmean(np.where(valid, R, np.nan), axis=1)
    ep = np.nan_to_num(ep[i0:], nan=0.0)
    m = perf(np.cumprod(1 + ep)); m["策略"] = "等权全样本(日再平衡)"; m["毛年化"] = m["年化"]
    rows.append(m)
    return pd.DataFrame(rows)


# ---------- 7. 月初效应 ----------
def month_turn(idx, start="2010-01-04"):
    c = idx["close"].loc[start:]
    r = c.pct_change().dropna()
    df = pd.DataFrame({"r": r})
    df["day"] = df.groupby([df.index.year, df.index.month]).cumcount() + 1
    df["m"] = df.index.to_period("M")
    g = df.groupby("day")["r"].agg(["mean", "count"])
    g["mean"] = g["mean"] * 100
    # 月初前3日 vs 其余
    first3 = df[df.day <= 3].groupby("m")["r"].apply(lambda x: (1 + x).prod() - 1)
    rest = df[df.day > 3].groupby("m")["r"].apply(lambda x: (1 + x).prod() - 1)
    res = {"月初前3日_月均收益": first3.mean(), "月初前3日_月胜率": (first3 > 0).mean(), "月初前3日_折年化": (1 + first3.mean()) ** 12 - 1,
           "其余交易日_月均收益": rest.mean(), "其余交易日_月胜率": (rest > 0).mean(),
           "全月_月均收益": df.groupby("m")["r"].apply(lambda x: (1 + x).prod() - 1).mean(),
           "月数": int(first3.shape[0])}
    return res, g


# ---------- 8. 低估值 ----------
def pe_rule(p, val_dir, start="2019-12-31", end="2026-11-30"):
    """月度：按 PE_TTM / PB 分位选最低 10% 与最高 10%，持有下月。"""
    files = {os.path.basename(f)[:-4]: f for f in glob.glob(os.path.join(val_dir, "*.csv"))}
    codes = [c for c in p.codes if c in files]
    val = {}
    for c in codes:
        d = pd.read_csv(files[c], parse_dates=["date"]).set_index("date")
        val[c] = d
    months = pd.date_range(start, end, freq="ME")
    C = p.C
    dates = p.dates
    rows = []
    ret = C.pct_change()
    for metric in ("pe_ttm", "pb"):
        eq_low = []; eq_high = []; eq_all = []; dts = []
        for m in months:
            # 取该月最后一个交易日（<= m）
            pos = dates.searchsorted(m, side="right") - 1
            if pos < 0 or pos + 21 >= len(dates):
                continue
            nx = pos + 21
            rec = {}
            for c in codes:
                d = val[c]
                if m in d.index and metric in d.columns:
                    v = d.loc[m, metric]
                    rec[c] = v if np.isfinite(v) else np.nan
            s = pd.Series(rec).dropna()
            if metric == "pe_ttm":
                s = s[(s > 0) & (s < 300)]
            else:
                s = s[(s > 0) & (s < 30)]
            fwd = C.iloc[nx] / C.iloc[pos] - 1
            fwd = fwd.reindex(s.index)
            if s.shape[0] < 50:
                continue
            n = max(int(s.shape[0] * 0.1), 5)
            low = s.nsmallest(n).index; high = s.nlargest(n).index
            eq_low.append(fwd[low].mean() - 0.0031)
            eq_high.append(fwd[high].mean() - 0.0031)
            eq_all.append(fwd.mean() - 0.0031)
            dts.append(dates[pos])
        for nm, arr in [("低%s_前10%%" % metric, eq_low), ("高%s_前10%%" % metric, eq_high), ("全样本等权" + metric, eq_all)]:
            arr = np.array(arr)
            curve = np.cumprod(1 + arr)
            rows.append({"指标": metric, "策略": nm, "月数": len(arr), "月胜率": (arr > 0).mean(),
                         "月均收益": arr.mean(), "年化": curve[-1] ** (12 / len(arr)) - 1,
                         "最大回撤": (curve / np.maximum.accumulate(curve) - 1).min()})
    return pd.DataFrame(rows)


def pe_timing(p, val_dir, code="510300", start="2020-01-01", end="2026-12-31"):
    """市场估值择时：全样本 PE 中位数处于过去 3 年 70% 分位以下持有 510300，否则空仓。"""
    files = glob.glob(os.path.join(val_dir, "*.csv"))
    months = pd.date_range("2019-12-31", end, freq="ME")
    med = []
    for m in months:
        v = []
        for f in files[::5]:
            try:
                d = pd.read_csv(f, parse_dates=["date"]).set_index("date")
                if m in d.index:
                    x = d.loc[m, "pe_ttm"]
                    if np.isfinite(x) and 0 < x < 300:
                        v.append(x)
            except Exception:
                pass
        med.append((m, np.median(v) if v else np.nan))
    med = pd.Series(dict(med)).dropna()
    pct = med.rolling(36, min_periods=12).apply(lambda x: (x <= x.iloc[-1]).mean())
    sig = (pct < 0.7).astype(float)
    sig.index = med.index
    s = p.raw[code].loc[start:end]
    r = s["close"].pct_change().fillna(0)
    daily_sig = sig.reindex(r.index.union(sig.index)).ffill().reindex(r.index).shift(1).fillna(1.0)
    pos = daily_sig.values
    turn = np.abs(np.diff(np.concatenate(([0.0], pos))))
    ret = pos * r.values - turn * 0.0013
    return perf(np.cumprod(1 + ret)), med, pct

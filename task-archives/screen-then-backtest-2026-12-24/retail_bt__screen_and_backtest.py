#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""先筛选、后回测：按公开资料方法实现滚动ETF/个股筛选器，再在筛后池内跑多策略。
所有筛选与打分仅使用 T 日及之前数据，T+1 开盘成交，无未来函数。
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from stock_data import load_stock_panel
from aggressive import yearly_returns, rolling_1y_stats, tail_stats

OUT = Path(__file__).parent / "results"
ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")
START, END = "2021-01-04", "2026-12-22"
DATA_START = "2020-01-01"  # 仅用于滚动窗口预热，回测评估从 START 开始
CAP = 100000.0


def load_etf_universe(start=START, end=END):
    """加载全市场qfq ETF日线，剔除失真与上市不足250日"""
    panel = {}
    for f in sorted((ROOT / "etf_universe").glob("*.csv")):
        code = f.stem
        df = pd.read_csv(f, encoding="utf-8-sig")
        if "date" not in df.columns or "volume" not in df.columns:
            continue  # 中文表头=raw口径
        df["date"] = pd.to_datetime(df["date"])
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.set_index("date").sort_index()
        df = df[~df.index.duplicated(keep="last")].dropna(subset=["open", "close"])
        # 本地两个下载批次量纲不同：2018批次volume单位为"手"(100份)，2020批次为"份"
        if str(df.index.min().date()) <= "2019-12-31":
            df["volume"] = df["volume"] * 100.0
        if len(df) < 250:
            continue
        c = df["close"]
        jump = float(c.pct_change().abs().max())
        cum = float(c.iloc[-1] / c.iloc[0]) if c.iloc[0] > 0 else 0
        if jump > 0.30 or cum > 10 or c.iloc[0] < 0.1:
            continue
        sub = df.loc[start:end, ["open", "high", "low", "close", "volume"]]
        if len(sub) >= 250:
            panel[code] = sub
    return panel


def build_matrices(panel, cal):
    codes = sorted(panel.keys())
    def mat(col):
        return np.column_stack([panel[c][col].reindex(cal).ffill().values.astype(float) for c in codes])
    return codes, mat("close"), mat("open"), mat("volume"), mat("high"), mat("low")


def month_ends(cal):
    return [d for i, d in enumerate(cal[:-1]) if d[:7] != cal[i + 1][:7]]


def rolling_amt(C, V, i, n=60):
    lo = max(0, i - n + 1)
    return np.nanmedian(C[lo:i + 1] * V[lo:i + 1], axis=0)


def rolling_vol(C, i, n=60):
    lo = max(0, i - n + 1)
    r = C[lo:i + 1]
    return np.nanstd(r, axis=0) / np.where(np.nanmean(r, axis=0) > 0, np.nanmean(r, axis=0), np.nan) * np.sqrt(252)


def rolling_r2(C, i, n=60):
    """近n日收盘价对时间线性回归R²（趋势质量）"""
    lo = max(0, i - n + 1)
    y = C[lo:i + 1]
    x = np.arange(y.shape[0], dtype=float)
    x = (x - x.mean()) / x.std()
    ym = np.nanmean(y, axis=0)
    denom = np.nansum((y - ym) ** 2, axis=0)
    cov = np.nansum((y - ym) * x[:, None], axis=0)
    return np.where(denom > 0, (cov ** 2) / (denom * np.sum(x ** 2)), 0.0)


def low_corr_filter(ret_window, codes, order, thresh=0.97):
    """贪心低相关去重：与已入选日收益相关系数>thresh则跳过（按成交额排序）"""
    keep = []
    for j in order:
        if len(keep) == 0:
            keep.append(j)
            continue
        a = ret_window[:, j]
        ok = True
        for k in keep:
            b = ret_window[:, k]
            m = np.isfinite(a) & np.isfinite(b)
            if m.sum() >= 40:
                aa, bb = a[m], b[m]
                sa, sb = aa.std(), bb.std()
                if sa > 0 and sb > 0 and abs(float(np.corrcoef(aa, bb)[0, 1])) > thresh:
                    ok = False
                    break
        if ok:
            keep.append(j)
    return keep


def etf_screen(code_list, C, V, i, mode):
    """ETF滚动筛选器：阈值来自公开六步框架与次方量化规则"""
    if i < 250:
        return np.array([], dtype=int)
    amt = rolling_amt(C, V, i, 60)
    vol = rolling_vol(C, i, 60)
    valid = (C[i] > 0) & np.isfinite(amt) & np.isfinite(vol) & (vol >= 0.015)
    thr = 1e8 if mode == "E2_1亿" else 3e7
    valid &= amt >= thr
    # 数据完整度：近60日有效成交>=40天
    valid &= (V[i - 59:i + 1] > 0).sum(axis=0) >= 40
    if mode == "E3_3000万_反追高":
        ma60 = np.nanmean(C[i - 59:i + 1], axis=0)
        dev = C[i] / ma60 - 1
        valid &= (dev <= 0.30) & (C[i] / C[i - 60] - 1 <= 0.50)
    idx = np.where(valid)[0]
    corr_thr = 0.50 if mode == "E4_低相关0.5" else (0.70 if mode == "E5_低相关0.7" else 0.97)
    win = C[i - 120:i + 1]
    ret = win[1:] / win[:-1] - 1
    order = sorted(idx.tolist(), key=lambda j: -amt[j])
    idx = np.array(low_corr_filter(ret, code_list, order, corr_thr), dtype=int)
    return idx


def stock_screen(C, O, V, H, i, mode):
    """个股滚动筛选器：公开刚性优化 + 量价柔性因子"""
    if i < 250:
        return np.array([], dtype=int)
    amt = rolling_amt(C, V, i, 60)
    vol = rolling_vol(C, i, 60)
    px = C[i]
    valid = (px >= 2.0) & (px <= 50.0) & np.isfinite(amt) & (amt >= 3e7)
    valid &= (V[i - 59:i + 1] > 0).sum(axis=0) >= 40
    if mode.startswith("S2_低波"):
        pct_drop = int(mode.replace("S2_低波", "").replace("%", "")) / 100
        v = np.where(valid, vol, np.nan)
        cut = np.nanquantile(v, 1 - pct_drop)
        valid &= vol <= cut
    elif mode == "S3_趋势质量":
        r2 = rolling_r2(C, i, 60)
        dd60 = px / np.nanmax(H[i - 59:i + 1], axis=0) - 1
        valid &= (C[i] / C[i - 60] - 1 > 0) & (r2 >= 0.30) & (dd60 >= -0.15)
    elif mode == "S4_反妖股":
        v = np.where(valid, vol, np.nan)
        cut = np.nanquantile(v, 0.80)
        valid &= (C[i] / C[i - 20] - 1 <= 0.30) & (vol <= cut)
    elif mode == "S5_量价确认":
        v20 = np.nanmean(V[i - 19:i + 1], axis=0)
        v60 = np.nanmean(V[i - 59:i + 1], axis=0)
        valid &= (v20 / np.where(v60 > 0, v60, np.nan) > 1.0) & (C[i] / C[i - 20] - 1 > 0)
    return np.where(valid)[0]


def rank01(x):
    """截面百分位排名，NaN置0.5"""
    s = pd.Series(x)
    r = s.rank(pct=True)
    return r.fillna(0.5).values


def make_screened_weights(codes, C, V, H, cal, rb_days, screen_fn, score_fn, topn,
                          abs_filter=False, pool_cap=None):
    """滚动筛选 + 打分选股；返回 T 日目标权重字典"""
    out, cur = {}, None
    pass_size = {}
    for i, d in enumerate(cal):
        if d not in rb_days or i < 250 or d < START:
            out[d] = None
            continue
        idx = np.asarray(screen_fn(i), dtype=int)
        if pool_cap is not None and len(idx) > pool_cap:
            pass
        pass_size[d] = len(idx)
        sc = score_fn(i, idx)
        if sc is None or len(sc) == 0:
            out[d] = {}
            cur = {}
            continue
        order = np.argsort(-sc["values"])
        chosen = []
        for j in order:
            if abs_filter and sc["values"][j] <= 0:
                break
            chosen.append(int(idx[j]))  # 压缩打分位置 j → 原始列索引
            if len(chosen) >= topn:
                break
        target = {codes[j]: 1.0 / len(chosen) for j in chosen} if chosen else {}
        if target != cur:
            out[d] = target
            cur = target
        else:
            out[d] = None
    return out, pass_size


def score_momentum(C, i, idx, w):
    valid = np.isfinite(C[i]) & np.isfinite(C[i - w]) & (C[i - w] > 0)
    vals = np.full(C.shape[1], -1e9)
    vals[valid] = C[i, valid] / C[i - w, valid] - 1
    vals[~np.isfinite(vals)] = -1e9
    return {"values": vals[idx]}


def score_reversal(C, i, idx, w):
    valid = np.isfinite(C[i]) & np.isfinite(C[i - w]) & (C[i - w] > 0)
    vals = np.full(C.shape[1], -1e9)
    vals[valid] = -(C[i, valid] / C[i - w, valid] - 1)
    vals[~np.isfinite(vals)] = -1e9
    return {"values": vals[idx]}


def score_lowvol(C, i, idx, w=60):
    vals = -rolling_vol(C, i, w)
    vals = np.nan_to_num(vals, nan=-1e9)
    return {"values": vals[idx]}


def score_multifactor(C, V, H, i, idx):
    """公开量价多因子等权：20日反转 + 低波 + 流动性 + 量价确认 + 反追高"""
    rev = -(C[i] / C[i - 20] - 1)
    lv = -rolling_vol(C, i, 60)
    liq = rolling_amt(C, V, i, 60)
    v20 = np.nanmean(V[i - 19:i + 1], axis=0)
    v60 = np.nanmean(V[i - 59:i + 1], axis=0)
    vc = np.sign(C[i] / C[i - 20] - 1) * (v20 / np.where(v60 > 0, v60, np.nan) - 1)
    ma60 = np.nanmean(C[i - 59:i + 1], axis=0)
    anti = -(C[i] / ma60 - 1)  # 反追高
    sc = (rank01(rev) + rank01(lv) + rank01(liq) + rank01(vc) + rank01(anti)) / 5
    return {"values": sc[idx]}


def evaluate(bt, weights, name):
    r = bt.run(weights, name)
    m = calc_metrics(r["equity"], r["trades"], CAP)
    m["yearly"] = yearly_returns(r["equity"])
    m["rolling_1y"] = rolling_1y_stats(r["equity"])
    m["tail"] = tail_stats(r["equity"])
    return m, r["equity"]["equity"]


def main():
    # ---------- ETF ----------
    etf_panel = load_etf_universe(DATA_START, END)
    ecal = sorted(set().union(*[set(d.index.astype(str)) for d in etf_panel.values()]))
    eval_ecal = [d for d in ecal if d >= START]
    ecodes, eC, eO, eV, eH, eL = build_matrices(etf_panel, ecal)
    rb = set(month_ends(ecal))
    bt_etf = Backtester(etf_panel, capital=CAP, calendar=eval_ecal, is_etf=True)
    report, curves, pool_sizes = {}, {}, {}

    etf_configs = [
        ("E1_3000万", "M25_T1", lambda i, ix: score_momentum(eC, i, ix, 25), 1, True),
        ("E1_3000万", "M25_T3", lambda i, ix: score_momentum(eC, i, ix, 25), 3, True),
        ("E1_3000万", "M60_T1", lambda i, ix: score_momentum(eC, i, ix, 60), 1, True),
        ("E1_3000万", "M60_T3", lambda i, ix: score_momentum(eC, i, ix, 60), 3, True),
        ("E1_3000万", "R20_T3", lambda i, ix: score_reversal(eC, i, ix, 20), 3, False),
        ("E1_3000万", "LV_T3", lambda i, ix: score_lowvol(eC, i, 60), 3, False),
        ("E2_1亿", "M25_T1", lambda i, ix: score_momentum(eC, i, ix, 25), 1, True),
        ("E2_1亿", "M25_T3", lambda i, ix: score_momentum(eC, i, ix, 25), 3, True),
        ("E2_1亿", "M60_T3", lambda i, ix: score_momentum(eC, i, ix, 60), 3, True),
        ("E3_3000万_反追高", "M25_T1", lambda i, ix: score_momentum(eC, i, ix, 25), 1, True),
        ("E3_3000万_反追高", "M25_T3", lambda i, ix: score_momentum(eC, i, ix, 25), 3, True),
        ("E4_低相关0.5", "M25_T1", lambda i, ix: score_momentum(eC, i, ix, 25), 1, True),
        ("E4_低相关0.5", "M25_T3", lambda i, ix: score_momentum(eC, i, ix, 25), 3, True),
        ("E4_低相关0.5", "M60_T1", lambda i, ix: score_momentum(eC, i, ix, 60), 1, True),
        ("E4_低相关0.5", "M60_T3", lambda i, ix: score_momentum(eC, i, ix, 60), 3, True),
        ("E4_低相关0.5", "LV_T3", lambda i, ix: score_lowvol(eC, i, 60), 3, False),
        ("E5_低相关0.7", "M25_T1", lambda i, ix: score_momentum(eC, i, ix, 25), 1, True),
        ("E5_低相关0.7", "M25_T3", lambda i, ix: score_momentum(eC, i, ix, 25), 3, True),
        ("E5_低相关0.7", "M60_T3", lambda i, ix: score_momentum(eC, i, ix, 60), 3, True),
    ]
    etf_idx = {m: {i: etf_screen(ecodes, eC, eV, i, m)
                   for i in range(250, len(ecal)) if ecal[i] in rb}
               for m in ("E1_3000万", "E2_1亿", "E3_3000万_反追高", "E4_低相关0.5", "E5_低相关0.7")}
    for scr, strat, scfn, topn, af in etf_configs:
        key = f"ETF|{scr}|{strat}"
        w, ps = make_screened_weights(ecodes, eC, eV, eH, ecal, rb,
                                      lambda i, m=scr: etf_idx[m].get(i, np.array([], dtype=int)),
                                      scfn, topn, abs_filter=af)
        m, eq = evaluate(bt_etf, w, key)
        report[key] = m
        curves[key] = eq
        pool_sizes[key] = ps
        print(f"{key:42s} 收益={m['total_return']:8.2%} 年化={m['annual_return']:7.2%} "
              f"回撤={m['max_drawdown']:7.2%} 回合={m['round_trips']:4d} "
              f"池均值={np.mean(list(ps.values())):.0f}")

    # 人工核心池基准（沿用既有B0）
    core = load_panel(CORE_POOL, start=DATA_START, end=END)
    ccal = sorted(set().union(*[set(d.index.astype(str)) for d in core.values()]))
    bt_core = Backtester(core, capital=CAP, calendar=[d for d in ccal if d >= START], is_etf=True)
    from strategies import momentum_rotation, buy_hold
    b0, b0eq = evaluate(bt_core, momentum_rotation(core, window=25, freq="M", topn=1), "B0_人工核心池动量Top1")
    # 在评估日历首日建仓；buy_hold() 用预热日历首日会落在评估区间之前导致空仓
    eval_ccal = [d for d in ccal if d >= START]
    b1w = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(eval_ccal)}
    b1, b1eq = evaluate(bt_core, b1w, "B1_沪深300ETF持有")
    report["BENCH|B0_人工核心池动量Top1"] = b0
    report["BENCH|B1_沪深300ETF持有"] = b1
    curves["BENCH|B0_人工核心池动量Top1"] = b0eq
    curves["BENCH|B1_沪深300ETF持有"] = b1eq
    print(f"{'BENCH|B0_人工核心池动量Top1':42s} 收益={b0['total_return']:8.2%} 年化={b0['annual_return']:7.2%} 回撤={b0['max_drawdown']:7.2%}")

    # ---------- 个股 ----------
    stk_panel, clean_info = load_stock_panel(DATA_START, END)
    scal = sorted(set().union(*[set(d.index.astype(str)) for d in stk_panel.values()]))
    eval_scal = [d for d in scal if d >= START]
    scodes, sC, sO, sV, sH, sL = build_matrices(stk_panel, scal)
    srb = set(month_ends(scal))
    bt_stk = Backtester(stk_panel, capital=CAP, calendar=eval_scal, is_etf=False)

    stk_configs = [
        ("S1_刚性", "R20_T1", lambda i, ix: score_reversal(sC, i, ix, 20), 1, False),
        ("S1_刚性", "R20_T3", lambda i, ix: score_reversal(sC, i, ix, 20), 3, False),
        ("S1_刚性", "R20_T5", lambda i, ix: score_reversal(sC, i, ix, 20), 5, False),
        ("S1_刚性", "M60_T3", lambda i, ix: score_momentum(sC, i, ix, 60), 3, True),
        ("S1_刚性", "M240_T10", lambda i, ix: score_momentum(sC, i, ix, 240), 10, True),
        ("S1_刚性", "MULTI_T5", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 5, False),
        ("S1_刚性", "MULTI_T10", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 10, False),
        ("S2_低波30%", "R20_T3", lambda i, ix: score_reversal(sC, i, ix, 20), 3, False),
        ("S2_低波30%", "R20_T5", lambda i, ix: score_reversal(sC, i, ix, 20), 5, False),
        ("S2_低波30%", "MULTI_T10", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 10, False),
        ("S2_低波30%", "MULTI_T5", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 5, False),
        ("S2_低波30%", "MULTI_T15", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 15, False),
        ("S2_低波30%", "MULTI_T20", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 20, False),
        ("S2_低波20%", "MULTI_T10", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 10, False),
        ("S2_低波40%", "MULTI_T10", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 10, False),
        ("S2_低波30%", "M60_T10", lambda i, ix: score_momentum(sC, i, ix, 60), 10, True),
        ("S3_趋势质量", "M60_T3", lambda i, ix: score_momentum(sC, i, ix, 60), 3, True),
        ("S3_趋势质量", "MULTI_T5", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 5, False),
        ("S4_反妖股", "R20_T1", lambda i, ix: score_reversal(sC, i, ix, 20), 1, False),
        ("S4_反妖股", "R20_T3", lambda i, ix: score_reversal(sC, i, ix, 20), 3, False),
        ("S4_反妖股", "R20_T5", lambda i, ix: score_reversal(sC, i, ix, 20), 5, False),
        ("S4_反妖股", "MULTI_T5", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 5, False),
        ("S4_反妖股", "MULTI_T10", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 10, False),
        ("S5_量价确认", "MULTI_T5", lambda i, ix: score_multifactor(sC, sV, sH, i, ix), 5, False),
        ("S5_量价确认", "M60_T3", lambda i, ix: score_momentum(sC, i, ix, 60), 3, True),
    ]
    stk_idx = {m: {i: stock_screen(sC, sO, sV, sH, i, m)
                   for i in range(250, len(scal)) if scal[i] in srb}
               for m in ("S1_刚性", "S2_低波20%", "S2_低波30%", "S2_低波40%",
                         "S3_趋势质量", "S4_反妖股", "S5_量价确认")}
    for scr, strat, scfn, topn, af in stk_configs:
        key = f"STK|{scr}|{strat}"
        w, ps = make_screened_weights(scodes, sC, sV, sH, scal, srb,
                                      lambda i, m=scr: stk_idx[m].get(i, np.array([], dtype=int)),
                                      scfn, topn, abs_filter=af)
        m, eq = evaluate(bt_stk, w, key)
        report[key] = m
        curves[key] = eq
        pool_sizes[key] = ps
        print(f"{key:42s} 收益={m['total_return']:8.2%} 年化={m['annual_return']:7.2%} "
              f"回撤={m['max_drawdown']:7.2%} 回合={m['round_trips']:4d} "
              f"池均值={np.mean(list(ps.values())):.0f}")

    payload = {
        "meta": {"start": START, "end": END, "capital": CAP,
                 "etf_universe_raw": 1755, "etf_universe_clean": len(etf_panel),
                 "stock_universe_raw": clean_info["stats"]["total_files"],
                 "stock_universe_clean": clean_info["stats"]["clean"],
                 "screening_note": "所有筛选与打分仅用T日及之前行情；规模/费率/跟踪误差/折溢价/财务数据本地无历史面板，实盘需另行核查"},
        "results": report,
        "pool_sizes": {k: {"min": min(v.values()), "mean": round(float(np.mean(list(v.values()))), 1),
                           "max": max(v.values())} for k, v in pool_sizes.items()},
    }
    pd.DataFrame(curves).to_csv(OUT / "screened_equity_curves.csv", encoding="utf-8-sig")
    pd.DataFrame({k: pd.Series(v) for k, v in pool_sizes.items()}).to_csv(
        OUT / "screened_pool_sizes.csv", encoding="utf-8-sig")
    (OUT / "screened_report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存:", OUT / "screened_report.json")


if __name__ == "__main__":
    main()

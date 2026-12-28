#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
「正收益成立条件」受控实验（第2层）：成本 / 参数 / 市场状态 / 标的筛选敏感性

复用 quirky_strategies_backtest(Q) 与 classic_strategies_backtest(C) 的同一数据与撮合，
仅改变成本倍率或明确记录的单一条件，所有结果均可由本脚本一键复现。
输出：profit_conditions_experiments.json
"""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
sys.path.insert(0, str(ROOT))
import quirky_strategies_backtest as Q
import classic_strategies_backtest as C

BASE = dict(COMM_RATE=Q.COMM_RATE, MIN_COMM=Q.MIN_COMM, SLIP=Q.SLIP, STAMP=Q.STAMP)
OUT = ROOT / "profit_conditions_experiments.json"


def set_cost(mult: float):
    for mod in (Q, C):
        mod.COMM_RATE = BASE["COMM_RATE"] * mult
        mod.MIN_COMM = BASE["MIN_COMM"] * mult
        mod.SLIP = BASE["SLIP"] * mult
        mod.STAMP = BASE["STAMP"] * mult


def metrics(eq, tr, label):
    m = Q.calc_metrics(eq, tr, label)
    return dict(ann=m["ann_return"], is_ann=m["is_ann"], oos_ann=m["oos_ann"],
                mdd=m["max_drawdown"], sharpe=m["sharpe"], trades=m["trade_count"])


def main():
    t0 = time.time()
    p, daily = Q.prepare()
    p = C.enrich(p)
    for w in (5, 10, 20, 40, 60):
        col = f"ret{w}"
        if col not in p.columns:
            p[col] = p.groupby("code", sort=False)["close"].pct_change(w).astype("float32")
    names = Q.load_names()
    dates = sorted(d for d in p["date"].unique()
                   if pd.Timestamp(Q.EVAL_START) <= d <= pd.Timestamp(Q.EVAL_END))
    by_date = Q.group_by_date(p)
    ev = Q.eval_slice(p)
    etf300 = C.load_etf("510300")
    etf159915 = C.load_etf("159915")
    b_target = Q.build_liquid_basket(p, dates, n=20)
    print(f"[init] {time.time()-t0:.1f}s | dates={len(dates)}", flush=True)

    # 市场状态闸门（T日收盘判定，T+1执行，无未来函数）
    gate_on = {d: (d in etf300.index and etf300.loc[d, "close"] > etf300.loc[d, "ma250"])
               for d in dates}
    gate_ma20 = {d: (d in etf300.index and etf300.loc[d, "close"] > etf300.loc[d, "ma20"])
                 for d in dates}
    gate_ma60 = {}
    e300_ma60 = etf300["close"].rolling(60, min_periods=60).mean()
    for d in dates:
        gate_ma60[d] = bool(d in etf300.index and pd.notna(e300_ma60.get(d)) and etf300.loc[d, "close"] > e300_ma60.get(d, np.nan))

    stored = {}
    for fn in ("quirky_strategies_results.json", "classic_strategies_results.json"):
        for r in json.loads((ROOT / fn).read_text(encoding="utf-8"))["results"]:
            stored[r["id"]] = r

    results = {"cost_sweep": {}, "condition_grid": []}
    if OUT.exists():
        prev = json.loads(OUT.read_text(encoding="utf-8"))
        results["cost_sweep"] = prev.get("cost_sweep", {})
        results["condition_grid"] = prev.get("condition_grid", [])
    need_cost = [s for s in stored if s not in ("BENCH", "BENCH_EQ") and
                 ("cost_0pct" not in results["cost_sweep"].get(s, {}))]

    # ---------------- 1. 33 条策略的成本敏感性 ---------------- #
    def sig_from_mask(mask, score_col="amt_rank"):
        """按掩码长度自动选择来源表 ev 或 p，避免跨表索引布尔对齐错误"""
        src = ev if len(mask) == len(ev) else p
        sub = src.loc[mask]
        return [(d, c, float(s)) for d, c, s in
                zip(sub["date"], sub["code"], sub[score_col])]

    # 预生成各策略信号/目标（只做一次）
    long_gaps = np.diff(pd.DatetimeIndex(dates).values).astype("timedelta64[D]").astype(int)
    hold_idx = set()
    for i, g in enumerate(long_gaps):
        if g >= 7 and pd.Timestamp(dates[i]).month in (9, 10) and pd.Timestamp(dates[i + 1]).month in (10, 11):
            for k in range(max(0, i - 1), min(len(dates) - 1, i + 5)):
                hold_idx.add(k)
    q03_exp = {d: (i in hold_idx) for i, d in enumerate(dates)}
    q05_t = {m: Q.gen_digit_targets(p, dates, mode=m) for m in ("ending8", "not4")}
    q04_sig = Q.gen_hotword(p, names, hold_days=5)
    q07_mask = (ev["open_gap"] > 0.02) & (ev["open_gap"] < 0.097) & (ev["amount"] >= 3e7) & (ev["close"] > 2.0)
    q08_mask = ((ev["pctChg"].between(3.0, 5.0)) & (ev["vol_ratio5"] > 1.0) & (ev["vol_ratio5"] < 3.0) &
                (ev["close_pos"] > 0.6) & ((ev["high"] - ev["close"]) / ev["high"] <= 0.02) &
                (ev["close"] >= ev["vwap_proxy"]) & (ev["day_idx_ret"].fillna(0) < ev["pctChg"] / 100.0) &
                (ev["amount"] >= 5e7) & (~ev["is_lu"]))
    q09_mask = ev["is_lu"] & (~ev["is_oneword"]) & (~ev["prev_is_lu"].fillna(False)) & (ev["amount"] >= 3e7)
    q10_mask = ev["is_dt"] & (~ev["oneword_dt"]) & (ev["amount"] >= 3e7)
    q11_mask = (ev["ret5"].between(-0.35, -0.20)) & (ev["low"] <= ev["low10"] + 1e-6) & (ev["close"] > ev["open"]) & (ev["amount"] >= 3e7)
    q12_mask = (ev["ret5"] < -0.06) & (ev["vol_ratio5"] < 0.75) & (ev["vol_std5"] / ev["vol_std5_prev"].replace(0, np.nan) < 0.85) & (ev["amount"] >= 3e7)
    q12 = ev[q12_mask].copy()
    q12["score"] = -q12["ret5"] * 0.6 + (1 - q12["vol_ratio5"]) * 0.4
    u01_mask = (ev["open_gap"] < -0.03) & (ev["pctChg"] > 0) & (ev["amount"] >= 3e7)

    def eligible(g, min_amt=3e7):
        return g[(g["amount"] >= min_amt) & (g["close"] > 2.0) & (g["volume"] > 0) & (g["pctChg"].abs() < 9.5)]

    def run_case(sid, label=None, gate=None):
        """按 sid 生成一次模拟；gate 为按日期的布尔持仓开关（仅用于个股策略）"""
        lab = sid  # 固定随机种子标签，保证与既有回测基线逐条一致（label 仅作外部标记）
        if sid == "Q01":
            return Q.sim_basket_timing(p, b_target, dates, {d: d.weekday() != 3 for d in dates}, lab)
        if sid == "Q02":
            return Q.sim_basket_timing(p, b_target, dates, {d: d.weekday() == 1 for d in dates}, lab)
        if sid == "Q03":
            exp = q03_exp if gate is None else {d: q03_exp[d] and gate.get(d, True) for d in dates}
            return Q.sim_basket_timing(p, b_target, dates, exp, lab)
        if sid == "Q04":
            return Q.sim_signals(p, dates, q04_sig, lab, hold_days=5, buy_gap=(None, 0.05))
        if sid in ("Q05", "Q06"):
            t = q05_t["ending8" if sid == "Q05" else "not4"]
            t = t if gate is None else {d: (cs if gate.get(d, True) else []) for d, cs in t.items()}
            return Q.sim_targets(by_date, t, dates, lab)
        if sid == "Q07":
            return Q.sim_signals(p, dates, sig_from_mask(q07_mask), lab, hold_days=1)
        if sid == "Q08":
            return Q.sim_signals(p, dates, sig_from_mask(q08_mask), lab, hold_days=1)
        if sid == "Q09":
            return Q.sim_signals(p, dates, sig_from_mask(q09_mask), lab, hold_days=1)
        if sid == "Q10":
            return Q.sim_signals(p, dates, sig_from_mask(q10_mask), lab, hold_days=10)
        if sid == "Q11":
            return Q.sim_signals(p, dates, sig_from_mask(q11_mask), lab, hold_days=5)
        if sid == "Q12":
            return Q.sim_signals(p, dates, [(d, c, float(s)) for d, c, s in zip(q12["date"], q12["code"], q12["score"])],
                                 lab, hold_days=5, stop_loss=-0.03, take_profit=0.05)
        if sid == "U01":
            return Q.sim_signals(p, dates, sig_from_mask(u01_mask), lab, hold_days=1)

        # ---------- 经典策略族 ----------
        if sid == "T01":
            m = p["cross1020"] & (p["ma20"] > p["ma60"]) & (p["amount"] >= 3e7) & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5)
            sig = sig_from_mask(m & (p["date"] <= Q.EVAL_END))
            return Q.sim_signals(p, dates, sig, lab, hold_days=20, stop_loss=-0.08)
        if sid == "T02":
            t = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=20,
                                   extra_filter=lambda g: (g["close"] > g["ma5"]) & (g["ma5"] > g["ma10"]) &
                                                          (g["ma10"] > g["ma20"]) & (g["ma20"] > g["ma60"]))
            return Q.sim_targets(by_date, t, dates, lab)
        if sid == "T03":
            idx_dates = [d for d in dates if d in etf300.index]
            t = {d: ("510300" if etf300.loc[d, "close"] > etf300.loc[d, "ma250"] else None) for d in idx_dates}
            return C.sim_etf_switch({"510300": etf300}, idx_dates, t, lab)
        if sid in ("B01", "B02"):
            hh, ll = ("hh20_prev", "ll10_prev") if sid == "B01" else ("hh55_prev", "ll20_prev")
            broken = ((p["close"] > p[hh]) & (p["close"] >= p["high"] - 0.001)).values
            below = (p["close"] < p[ll]).values
            codes = p["code"].values
            st = np.zeros(len(p), dtype=bool)
            active, last_code = False, None
            for k in range(len(p)):
                if codes[k] != last_code:
                    active, last_code = False, codes[k]
                if broken[k]:
                    active = True
                elif below[k]:
                    active = False
                st[k] = active
            state_by_date = {}
            for d, g in p.groupby("date", sort=False):
                state_by_date[d] = pd.Series(st[g.index.values], index=g["code"].values)
            raw, cur = {}, []
            for d in dates:
                g = eligible(by_date[d], 3e7)
                s = state_by_date.get(d)
                cs = [c for c in g.index if s is not None and bool(s.get(c, False))] if s is not None else []
                cur = sorted(cs, key=lambda c: g.loc[c, "ret20"], reverse=True)[:10] if cs else []
                raw[d] = cur
            t = {dates[i]: raw[dates[i - 1]] for i in range(1, len(dates))} | {dates[0]: []}
            return Q.sim_targets(by_date, t, dates, lab)
        if sid == "B03":
            m = ((p["close"] > p["hh20_prev"]) & (p["volume"] > 2.0 * p["vol_ma5"].shift(1)) &
                 (p["amount"] >= 3e7) & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5))
            return Q.sim_signals(p, dates, sig_from_mask(m & (p["date"] <= Q.EVAL_END)), lab, hold_days=5, stop_loss=-0.06)
        if sid == "B04":
            m = (p["cross_c25"] & p["cross_v560"] & (p["amount"] >= 5e7) & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5))
            return Q.sim_signals(p, dates, sig_from_mask(m & (p["date"] <= Q.EVAL_END)), lab, hold_days=10)
        if sid == "B05":
            m = ((p["close"] > p["ma25"]) & (p["ma25"] > p["ma25"].groupby(p["code"], sort=False).shift(5)) &
                 ((p["close"] / p["ma25"] - 1.0).abs() <= 0.03) & (p["volume"] < 0.8 * p["vol_ma5"]) &
                 (p["amount"] >= 5e7) & (p["close"] > 2.0))
            return Q.sim_signals(p, dates, sig_from_mask(m & (p["date"] <= Q.EVAL_END)), lab, hold_days=10)
        if sid == "M01":
            m = (p["close"] < p["ma5"] - 2.0 * p["std5"]) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
            bias5 = (p["close"] / p["ma5"] - 1.0).values
            sig = [(d, c, -float(bias5[i])) for i, (d, c, ok) in
                   enumerate(zip(p["date"], p["code"], m & (p["date"] <= Q.EVAL_END))) if ok]
            return Q.sim_signals(p, dates, sig, lab, hold_days=5, stop_loss=-0.08)
        if sid == "M02":
            m = (p["close"] < p["bb_lower"]) & (p["rsi14"] < 35) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
            return Q.sim_signals(p, dates, sig_from_mask(m & (p["date"] <= Q.EVAL_END)), lab, hold_days=5, stop_loss=-0.08)
        if sid == "M03":
            t = C.periodic_targets(by_date, dates, lambda g: -g["ret20"], n=10, rebal=20,
                                   extra_filter=lambda g: g["ret20"] < 0)
            return Q.sim_targets(by_date, t, dates, lab)
        if sid == "M04":
            m = (p["bias20"] < -0.10) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
            sig = [(d, c, -float(by_date[d].loc[c, "bias20"])) for d, c in
                   p.loc[m & (p["date"] <= Q.EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
            return Q.sim_signals(p, dates, sig, lab, hold_days=5, stop_loss=-0.08)
        if sid in ("D01", "D02", "D03"):
            fn = {"D01": lambda g: g["ret20"], "D02": lambda g: g["ret120_ex20"],
                  "D03": lambda g: g["ret20"] / g["vol20"].replace(0, np.nan)}[sid]
            t = C.periodic_targets(by_date, dates, fn, n=10, rebal=20, extra_filter=lambda g: g["ret20"] > 0)
            return Q.sim_targets(by_date, t, dates, lab)
        if sid == "D04":
            etf_s = {"510300": etf300, "159915": etf159915}
            ed = [d for d in dates if d in etf_s["510300"].index and d in etf_s["159915"].index]
            t = {}
            for d in ed:
                r1, r2 = etf_s["510300"].loc[d, "ret20"], etf_s["159915"].loc[d, "ret20"]
                t[d] = None if (pd.isna(r1) or pd.isna(r2) or max(r1, r2) < 0) else ("510300" if r1 >= r2 else "159915")
            return C.sim_etf_switch(etf_s, ed, t, lab)
        if sid == "A01":
            # 与原脚本一致的配对构造（成本实验仅改变成本，信号完全一致）
            ret_wide = p.pivot(index="date", columns="code", values="pctChg") / 100.0
            close_wide = p.pivot(index="date", columns="code", values="close")
            logp_wide = np.log(close_wide.where(close_wide > 0))
            top_by_month = {}
            for d in dates:
                key = (d.year, d.month)
                if key not in top_by_month:
                    top_by_month[key] = list(eligible(by_date[d], 1e8).sort_values("amount", ascending=False).head(120).index)
            pairs, checked = [], set()
            for d in dates:
                key = (d.year, d.month)
                if key in checked or d not in ret_wide.index:
                    continue
                checked.add(key)
                di = ret_wide.index.get_loc(d)
                if di < 60:
                    continue
                cs = top_by_month[key]
                corr = ret_wide.iloc[di - 60:di][cs].corr(min_periods=50)
                cols = list(corr.columns)
                found = 0
                for i in range(len(cols)):
                    for j in range(i + 1, len(cols)):
                        v = corr.iloc[i, j]
                        if pd.notna(v) and v > 0.85:
                            pairs.append((key, cols[i], cols[j]))
                            found += 1
                            if found >= 40:
                                break
                    if found >= 40:
                        break
            sig_pairs, seen = [], set()
            for key, a, b in pairs:
                if (key, a, b) in seen:
                    continue
                seen.add((key, a, b))
                m_days = [d for d in dates if (d.year, d.month) == key]
                if not m_days:
                    continue
                start, end = m_days[0], m_days[-1]
                pair_df = pd.DataFrame({"a": logp_wide[a], "b": logp_wide[b]}).replace([np.inf, -np.inf], np.nan).dropna()
                s = np.log(pair_df.where(pair_df > 0)).dropna()
                s["spread"] = s["a"] - s["b"]
                s["mu"] = s["spread"].rolling(60, min_periods=60).mean()
                s["sd"] = s["spread"].rolling(60, min_periods=60).std()
                s["z"] = (s["spread"] - s["mu"]) / s["sd"].replace(0, np.nan)
                sub = s[(s.index >= start) & (s.index <= end)]
                if start not in s.index or (s.index < start).sum() < 60:
                    continue
                for d, row in sub.iterrows():
                    if pd.isna(row["z"]):
                        continue
                    if row["z"] < -2.0:
                        sig_pairs.append((d, a, -float(row["z"])))
                    elif row["z"] > 2.0:
                        sig_pairs.append((d, b, float(row["z"])))
            return Q.sim_signals(p, dates, sig_pairs, lab, hold_days=20, max_new_per_day=10)
        if sid == "R01":
            t1 = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=1,
                                    extra_filter=lambda g: (g["ma10"] > g["ma20"]) & (g["ma20"] > g["ma60"]))
            tw = {dates[0]: {}}
            for i in range(1, len(dates)):
                d, g = dates[i], by_date[dates[i - 1]]
                tw[d] = {c: float(np.clip(0.0125 / max(g.loc[c, "atr20"] / g.loc[c, "close"], 1e-4), 0.02, 0.10))
                         for c in t1[d] if c in g.index and g.loc[c, "atr20"] > 0}
            return C.sim_weighted(by_date, dates, tw, lab, stop_atr=2.0)
        if sid == "R02":
            t2 = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=5)
            tw2 = {d: {c: 0.10 for c in t2[d]} for d in dates}
            return C.sim_weighted(by_date, dates, tw2, lab, trailing=0.08, market_on=gate_ma20)
        if sid == "R03":
            t3 = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=20)
            tw3 = {d: {c: 0.05 for c in t3[d]} for d in dates}
            return C.sim_weighted(by_date, dates, tw3, lab, kelly=True)
        raise KeyError(sid)

    print(f"[cost-sweep] cached={len(results['cost_sweep'])} todo={len(need_cost)}", flush=True)
    for sid in need_cost:
        if sid == "M01":
            results["cost_sweep"][sid] = dict(note="0次触发，无成本敏感性", base_ann=0.0,
                                              **{f"cost_{int(m*100)}pct": dict(ann=0.0, trades=0, is_ann=0.0, oos_ann=0.0)
                                                 for m in (0.0, 0.5, 1.0, 2.0)})
            continue
        row = {"base_ann": stored[sid]["ann_return"], "name": stored[sid]["name"]}
        s100 = stored[sid]
        row["cost_100pct"] = dict(ann=s100["ann_return"], is_ann=s100["is_ann"],
                                  oos_ann=s100["oos_ann"], mdd=s100["max_drawdown"],
                                  sharpe=s100["sharpe"], trades=s100["trade_count"])
        for mult in (0.0, 0.5, 2.0):
            set_cost(mult)
            eq, tr = run_case(sid, f"{sid}_c{int(mult*100)}")
            row[f"cost_{int(mult*100)}pct"] = metrics(eq, tr, sid)
        results["cost_sweep"][sid] = row
        print(f"[cost] {sid:5s} " + " ".join(f"{int(m*100):3d}%={row[f'cost_{int(m*100)}pct']['ann']*100:+6.1f}%"
                                            for m in (0.0, 0.5, 1.0, 2.0)) +
              f" | {time.time()-t0:.0f}s", flush=True)
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    set_cost(1.0)

    # ---------------- 2. 条件网格：参数 / 市场状态 / 标的筛选 ---------------- #
    def add_grid(sid, variant, desc, dim, eq, tr):
        m = metrics(eq, tr, sid)
        m.update(dict(sid=sid, variant=variant, desc=desc, dim=dim))
        results["condition_grid"].append(m)
        OUT.write_text(json.dumps(dict(generated_at=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                                       base_cost=BASE, cost_levels=[0.0, 0.5, 1.0, 2.0], **results),
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  [grid] {sid:4s} {variant:24s} ann={m['ann']*100:+6.2f}% is={m['is_ann']*100:+6.1f}% "
              f"oos={m['oos_ann']*100:+6.1f}% tr={m['trades']:4d}", flush=True)

    # T03: 均线窗口 + ETF标的
    for w in (60, 100, 150, 200, 250, 300):
        ma = etf300["close"].rolling(w, min_periods=w).mean()
        idx_d = [d for d in dates if d in etf300.index]
        t = {d: ("510300" if pd.notna(ma.get(d)) and etf300.loc[d, "close"] > ma.get(d) else None) for d in idx_d}
        eq, tr = C.sim_etf_switch({"510300": etf300}, idx_d, t, f"T03_MA{w}")
        add_grid("T03", f"MA{w}", f"510300站上{w}日均线择时", "参数(均线窗口)", eq, tr)
    for code in ("159915", "510500", "512880"):
        try:
            etf = C.load_etf(code)
        except Exception:
            continue
        if etf is None or len(etf) < 300:
            continue
        ma = etf["close"].rolling(250, min_periods=250).mean()
        idx_d = [d for d in dates if d in etf.index]
        t = {d: (code if pd.notna(ma.get(d)) and etf.loc[d, "close"] > ma.get(d) else None) for d in idx_d}
        eq, tr = C.sim_etf_switch({code: etf}, idx_d, t, f"T03_{code}")
        add_grid("T03", f"ETF_{code}", f"{code}站上MA250择时", "标的筛选(ETF)", eq, tr)

    # D04: 动量窗口 + 空仓阈值
    etf_s = {"510300": etf300, "159915": etf159915}
    ed = [d for d in dates if d in etf_s["510300"].index and d in etf_s["159915"].index]
    for w in (5, 10, 20, 40, 60, 120):
        r1s = etf300["close"].pct_change(w)
        r2s = etf159915["close"].pct_change(w)
        t = {}
        for d in ed:
            r1, r2 = r1s.get(d, np.nan), r2s.get(d, np.nan)
            t[d] = None if (pd.isna(r1) or pd.isna(r2) or max(r1, r2) < 0) else ("510300" if r1 >= r2 else "159915")
        eq, tr = C.sim_etf_switch(etf_s, ed, t, f"D04_W{w}")
        add_grid("D04", f"W{w}", f"大小盘{w}日动量+空仓", "参数(动量窗口)", eq, tr)
    # 不空仓版本（始终持有强者）
    t = {d: ("510300" if etf300.loc[d, "ret20"] >= etf159915.loc[d, "ret20"] else "159915") for d in ed}
    eq, tr = C.sim_etf_switch(etf_s, ed, t, "D04_NOCASH")
    add_grid("D04", "NO_CASH", "20日动量大小盘轮动(不空仓)", "参数(空仓开关)", eq, tr)

    # M03: 反转窗口 / 调仓周期 / 流动性门槛 / 大盘闸门
    for w in (5, 10, 20, 40, 60):
        for rebal in (10, 20):
            t = C.periodic_targets(by_date, dates, lambda g, w=w: -g[f"ret{w}"], n=10, rebal=rebal,
                                   extra_filter=lambda g, w=w: g[f"ret{w}"] < 0)
            eq, tr = Q.sim_targets(by_date, t, dates, f"M03_W{w}_R{rebal}")
            add_grid("M03", f"W{w}_R{rebal}", f"{w}日跌幅反转/{rebal}日调仓", "参数(窗口+调仓)", eq, tr)
    for min_amt in (3e7, 1e8, 3e8):
        raw = {}
        for i, d in enumerate(dates):
            if i % 20 == 0:
                g = eligible(by_date[d], min_amt)
                raw[d] = list(g.sort_values("ret20").head(10).index) if len(g) else []
        t = {}
        cur = []
        for i, d in enumerate(dates):
            if i % 20 == 0:
                cur = raw.get(d, [])
            t[d] = cur
        t = {dates[i]: t[dates[i - 1]] for i in range(1, len(dates))} | {dates[0]: []}
        eq, tr = Q.sim_targets(by_date, t, dates, f"M03_AMT{int(min_amt/1e6)}")
        add_grid("M03", f"MIN_AMT_{int(min_amt/1e7)}e7", f"20日反转+成交额≥{min_amt/1e7:.0f}千万", "标的筛选(流动性)", eq, tr)
    # M03 + 大盘MA250闸门
    raw = {}
    for i, d in enumerate(dates):
        if i % 20 == 0:
            g = eligible(by_date[d], 3e7)
            raw[d] = list(g.sort_values("ret20").head(10).index) if len(g) else []
    t = {}
    cur = []
    for i, d in enumerate(dates):
        if i % 20 == 0:
            cur = raw.get(d, [])
        t[d] = cur if gate_on.get(d, False) else []
    t = {dates[i]: t[dates[i - 1]] for i in range(1, len(dates))} | {dates[0]: []}
    eq, tr = Q.sim_targets(by_date, t, dates, "M03_GATE250")
    add_grid("M03", "GATE_MA250", "20日反转+沪深300>MA250才持仓", "市场状态", eq, tr)

    # Q03: 持有天数 + 篮子规模
    for h in (3, 5, 7, 10, 15):
        hi = set()
        for i, g in enumerate(long_gaps):
            if g >= 7 and pd.Timestamp(dates[i]).month in (9, 10) and pd.Timestamp(dates[i + 1]).month in (10, 11):
                for k in range(max(0, i - 1), min(len(dates) - 1, i + h)):
                    hi.add(k)
        eq, tr = Q.sim_basket_timing(p, b_target, dates, {d: i in hi for i, d in enumerate(dates)}, f"Q03_H{h}")
        add_grid("Q03", f"HOLD_{h}D", f"国庆窗口持有{h}个交易日", "参数(持有天数)", eq, tr)
    for n in (10, 20, 40):
        bt = Q.build_liquid_basket(p, dates, n=n)
        eq, tr = Q.sim_basket_timing(p, bt, dates, q03_exp, f"Q03_N{n}")
        add_grid("Q03", f"BASKET_{n}", f"国庆窗口+Top{n}流动性篮子", "标的筛选(篮子规模)", eq, tr)

    # Q05 / Q06: 尾号与调仓周期（自写通用尾号选股，与 Q.gen_digit_targets 同口径）
    def digit_targets(mode, rebal=20, n=10):
        out, cur = {}, []
        for i, d in enumerate(dates):
            if i % rebal == 0:
                g = by_date[d]
                codes = [c for c in g.index if g.loc[c, "amount"] >= 5e7 and
                         g.loc[c, "close"] > 2.0 and abs(g.loc[c, "pctChg"]) < 9.5]
                if mode.startswith("ending"):
                    codes = [c for c in codes if c.endswith(mode[-1])]
                elif mode == "not4":
                    codes = [c for c in codes if not c.endswith("4")]
                cur = sorted(codes, key=lambda c: g.loc[c, "amount"], reverse=True)[:n]
            out[d] = list(cur)
        return out

    for mode in ("ending8", "ending6", "ending9", "ending0", "not4"):
        tg = digit_targets(mode)
        eq, tr = Q.sim_targets(by_date, tg, dates, f"DIGIT_{mode}")
        add_grid("Q05" if mode == "ending8" else "Q06", f"MODE_{mode}", f"代码尾号规则 {mode}", "参数(尾号)", eq, tr)
    for rebal in (10, 60):
        tg = digit_targets("ending8", rebal=rebal)
        eq, tr = Q.sim_targets(by_date, tg, dates, f"Q05_R{rebal}")
        add_grid("Q05", f"REBAL_{rebal}D", f"尾号8+{rebal}日调仓", "参数(调仓周期)", eq, tr)

    # R02: 移动止盈 + 大盘过滤窗口
    t2 = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=5)
    tw2 = {d: {c: 0.10 for c in t2[d]} for d in dates}
    for tr_pct in (0.05, 0.08, 0.12, 0.20, None):
        eq, tr = C.sim_weighted(by_date, dates, tw2, f"R02_T{tr_pct}", trailing=tr_pct, market_on=gate_ma20)
        add_grid("R02", f"TRAIL_{int(tr_pct*100) if tr_pct else 'OFF'}", f"大盘MA20过滤+移动止盈{tr_pct}", "参数(止盈)", eq, tr)
    for gname, gmap in (("MA20", gate_ma20), ("MA60", gate_ma60), ("MA250", gate_on), ("OFF", {d: True for d in dates})):
        eq, tr = C.sim_weighted(by_date, dates, tw2, f"R02_G{gname}", trailing=0.08, market_on=gmap)
        add_grid("R02", f"GATE_{gname}", f"移动止盈8%+大盘{gname}过滤", "市场状态", eq, tr)

    # B04: 持有天数 + 流动性门槛 + MA250闸门
    m_b04 = p["cross_c25"] & p["cross_v560"] & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5)
    for h in (5, 10, 20):
        sig = sig_from_mask(m_b04 & (p["amount"] >= 5e7) & (p["date"] <= Q.EVAL_END))
        eq, tr = Q.sim_signals(p, dates, sig, f"B04_H{h}", hold_days=h)
        add_grid("B04", f"HOLD_{h}D", f"2560基础突破持有{h}日", "参数(持有天数)", eq, tr)
    for amt in (5e7, 1e8, 3e8):
        sig = sig_from_mask(m_b04 & (p["amount"] >= amt) & (p["date"] <= Q.EVAL_END))
        eq, tr = Q.sim_signals(p, dates, sig, f"B04_A{int(amt/1e7)}", hold_days=10)
        add_grid("B04", f"MIN_AMT_{int(amt/1e7)}e7", f"2560基础突破+成交额≥{amt/1e7:.0f}千万", "标的筛选(流动性)", eq, tr)

    # 统一大盘MA250闸门测试（各条件策略叠加市场状态过滤）
    for sid in ("T02", "D01", "D02", "D03", "M03", "Q01", "Q06", "B04"):
        eq, tr = run_case(sid, f"{sid}_G250", gate=gate_on)
        add_grid(sid, "GATE_MA250", f"{stored[sid]['name']}+沪深300>MA250才开新仓", "市场状态", eq, tr)

    # 高换手策略在零成本 + MA250闸门下的表现（检验是否仅成本导致亏损）
    set_cost(0.0)
    for sid in ("Q07", "Q08", "Q09", "B01", "B02", "R01"):
        eq, tr = run_case(sid, f"{sid}_ZERO_G250", gate=gate_on)
        add_grid(sid, "ZERO_COST_GATE250", f"{stored[sid]['name']}+零成本+MA250闸门", "成本+市场状态", eq, tr)
    set_cost(1.0)

    payload = dict(generated_at=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                   base_cost=BASE, cost_levels=[0.0, 0.5, 1.0, 2.0],
                   elapsed=round(time.time() - t0, 1),
                   **results)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] cost_sweep={len(results['cost_sweep'])} grid={len(results['condition_grid'])} "
          f"elapsed={payload['elapsed']}s", flush=True)


if __name__ == "__main__":
    main()

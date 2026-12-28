#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
游资 × 经典策略 第二阶段：三种结合方式对照
A) 信号共振（stage1 已完成）
B) 经典趋势/情绪择时闸门过滤游资信号
C) 游资入场 + 经典技术出场规则替换
D) 游资与经典策略的信号等权组合（收益/回撤/相关性）
"""
from __future__ import annotations
import sys, json, time
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, "D:/新建文件夹/2026-12-18-21-58-36")
import hotmoney_style_backtest as H
import hotmoney_x_classic_backtest as X

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
OUT = ROOT / "hotmoney_x_classic_results"
OUT.mkdir(exist_ok=True)


def build_gates(p, daily):
    idx = pd.read_csv(H.IDX_FILE)
    idx = idx[idx["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx["date"] = pd.to_datetime(idx["date"])
    idx = idx.sort_values("date").drop_duplicates("date").set_index("date")
    idx["ma20"] = idx["close"].rolling(20, min_periods=20).mean()
    idx["ma60"] = idx["close"].rolling(60, min_periods=60).mean()
    idx["mom20"] = idx["close"] / idx["close"].shift(20) - 1.0
    g = daily.join(idx[["ma20", "ma60", "mom20"]], how="left")
    gates = {
        "G0_无闸门": pd.Series(True, index=g.index),
        "G1_上证站上MA20": g["close"] > g["ma20"] if "close" in g else g["sh_close"] > g["ma20"],
        "G2_上证站上MA60": g["close"] > g["ma60"] if "close" in g else g["sh_close"] > g["ma60"],
        "G3_上证20日动量>0": g["mom20"] > 0,
        "G4_非冰点情绪": g["emo_state"] != "ice",
        "G5_高热情绪": g["emo_state"] == "hot",
        "G6_MA20上方且高热": (g["sh_close"] > g["ma20"]) & (g["emo_state"] == "hot"),
    }
    return {k: set(v[v.fillna(False)].index) for k, v in gates.items()}


def summarize(name, tr, n_raw):
    if len(tr) < 50:
        return dict(name=name, n=len(tr), raw=n_raw, avg_ret=np.nan, win_rate=np.nan,
                    t_stat=np.nan, is_n=0, is_avg=np.nan, oos_n=0, oos_avg=np.nan)
    r = tr["ret"]
    ir = tr.loc[tr["split"] == "IS", "ret"]
    or_ = tr.loc[tr["split"] == "OOS", "ret"]
    return dict(name=name, n=len(tr), raw=n_raw, avg_ret=r.mean(), win_rate=(r > 0).mean(),
                t_stat=r.mean() / (r.std() / np.sqrt(len(r))) if r.std() > 0 else np.nan,
                is_n=len(ir), is_avg=ir.mean() if len(ir) else np.nan,
                oos_n=len(or_), oos_avg=or_.mean() if len(or_) else np.nan)


def exit_evaluator(p, daily):
    """自定义出场规则评估：T日信号 -> T+1开盘买 -> 按规则卖，统一成本。"""
    groups = {}
    for code, g in p.groupby("code", sort=False):
        g = g.sort_values("date")
        groups[code] = dict(
            dates=g["date"].values, open=g["open"].values, close=g["close"].values,
            ma10=g["ma10"].values, boll_up=(g["boll_mid"] + 2 * g["boll_std"]).values,
            gap=g["open_gap"].values, vol=g["volume"].values,
            pos={d: i for i, d in enumerate(g["date"].values)})
    nom = 10000.0

    def run(name, signals, exit_rule, hold_max=10):
        stp = {"S2": -0.05, "S3": -0.07, "S4": -0.05, "S5": -0.07, "S7": -0.05}.get(name.split("x")[0])
        rows = []
        for sig_date, code in signals:
            gd = groups.get(code)
            if gd is None or sig_date not in gd["pos"]:
                continue
            i = gd["pos"][sig_date]
            b = i + 1
            n = len(gd["dates"])
            if b >= n or gd["vol"][b] <= 0:
                continue
            gap = gd["gap"][b]
            s0 = name.split("x")[0]
            if not H.buy_ok(s0, gap):
                continue
            buy_raw = float(gd["open"][b])
            buy_px = buy_raw * (1 + H.SLIP)
            sell_idx, reason = None, None
            if exit_rule == "E1_固定1日":
                sell_idx, reason = b + 1, "hold1"
            elif exit_rule == "E2_固定3日":
                sell_idx, reason = min(b + 3, n - 1), "hold3"
            elif exit_rule == "E3_MA10趋势跟踪":
                for k in range(b + 1, min(n, b + hold_max + 1)):
                    if not np.isnan(gd["ma10"][k - 1]) and gd["close"][k - 1] < gd["ma10"][k - 1]:
                        sell_idx, reason = k, "break_ma10"
                        break
                    sell_idx, reason = k, "hold_limit"
            elif exit_rule == "E4_固定止盈5止损5":
                for k in range(b + 1, min(n, b + hold_max + 1)):
                    op, pc = float(gd["open"][k]), float(gd["close"][k - 1])
                    if stp is not None and pc / buy_raw - 1 <= stp:
                        sell_idx, reason = k, "stop5"
                        break
                    if op / buy_raw - 1 >= 0.05:
                        sell_idx, reason = k, "tp5"
                        break
                    sell_idx, reason = k, "hold_limit"
            elif exit_rule == "E5_布林上轨止盈止损5":
                for k in range(b + 1, min(n, b + hold_max + 1)):
                    op, pc = float(gd["open"][k]), float(gd["close"][k - 1])
                    if stp is not None and pc / buy_raw - 1 <= stp:
                        sell_idx, reason = k, "stop5"
                        break
                    bu = gd["boll_up"][k - 1]
                    if not np.isnan(bu) and op >= bu:
                        sell_idx, reason = k, "boll_up"
                        break
                    sell_idx, reason = k, "hold_limit"
            if sell_idx is None or sell_idx >= n or gd["vol"][sell_idx] <= 0:
                continue
            sell_px = float(gd["open"][sell_idx]) * (1 - H.SLIP)
            gb = nom * (1 + H.SLIP)
            gs = nom * (sell_px / buy_px) * (1 - H.SLIP)
            fee = (max(H.MIN_COMM, gb * H.COMM_RATE) + gb * H.SLIP
                   + max(H.MIN_COMM, gs * H.COMM_RATE) + gs * H.SLIP + gs * H.STAMP)
            ret = (gs - gb - fee) / gb
            rows.append(dict(code=code, sig_date=sig_date, sell_date=gd["dates"][sell_idx],
                             ret=ret, hold_bars=sell_idx - b, reason=reason,
                             split="IS" if sig_date <= X.IS_END else "OOS",
                             year=sig_date.year))
        return pd.DataFrame(rows)
    return run


def main():
    t0 = time.time()
    panel = H.load_panel()
    p = X.compute_classic_features(H.build_features(panel))
    daily = H.build_market(p)
    hot = H.gen_signals(p)
    cla = X.gen_classic_signals(p)
    hot_set = {k: set(v) for k, v in hot.items()}
    cla_set = {k: set(v) for k, v in cla.items()}
    evaluate = X.make_evaluator(p, daily)

    only_d = "--only-d" in sys.argv
    if not only_d:
        # B) 择时闸门
        gates = build_gates(p, daily)
        b_rows = []
        for s in sorted(hot):
            for gname, gdays in gates.items():
                sigs = [x for x in hot[s] if x[0] in gdays]
                tr = evaluate(s, sigs)
                b_rows.append(dict(hot=s, gate=gname, **summarize(f"{s}|{gname}", tr, len(sigs))))
            print(f"[gate {s} done] {time.time()-t0:.1f}s", flush=True)
        bg = pd.DataFrame(b_rows)
        bg.to_csv(OUT / "stage2_gates.csv", index=False, encoding="utf-8-sig")

        # C) 出场规则替换
        run_exit = exit_evaluator(p, daily)
        c_rows = []
        base_names = ["S1", "S4", "S7", "S8", "S7xC6", "S8xC5"]
        rules = ["E1_固定1日", "E2_固定3日", "E3_MA10趋势跟踪", "E4_固定止盈5止损5", "E5_布林上轨止盈止损5"]
        for name in base_names:
            s0, c0 = (name.split("x") + [""])[:2]
            sigs = hot[s0] if not c0 else sorted(hot_set[s0] & cla_set[c0])
            for rule in rules:
                tr = run_exit(name, sigs, rule)
                _s = summarize(f"{name}|{rule}", tr, len(sigs))
                _s.pop("name", None)
                c_rows.append(dict(name=name, exit_rule=rule, **_s))
            print(f"[exit {name} done] {time.time()-t0:.1f}s", flush=True)
        pd.DataFrame(c_rows).to_csv(OUT / "stage2_exit_rules.csv", index=False, encoding="utf-8-sig")

    # D) 信号级日收益代理组合与相关性
    selected = ["S1", "S4", "S7", "S8", "C1", "C4", "C6", "C10", "S7xC6", "S8xC5"]
    daily_ret = {}
    for name in selected:
        s0, c0 = (name.split("x") + [""])[:2]
        if name in X.CLASSIC_LABEL:
            tr = evaluate(name, cla[name])
        else:
            sigs = hot[s0] if not c0 else sorted(hot_set[s0] & cla_set[c0])
            tr = evaluate(s0, sigs)
        # 按卖出日聚合当日平均单笔收益（无仓位约束的等权信号代理）
        daily_ret[name] = tr.groupby("sell_date")["ret"].mean()
    dr = pd.DataFrame(daily_ret).reindex(daily.index).fillna(0.0)
    dr.to_csv(OUT / "stage2_daily_proxy_returns.csv", encoding="utf-8-sig")
    corr = dr.corr()
    corr.to_csv(OUT / "stage2_correlation.csv", encoding="utf-8-sig")

    def port_stat(series):
        eq = (1 + series).cumprod()
        total = eq.iloc[-1] - 1
        dd = eq / eq.cummax() - 1
        yrs = (series.index[-1] - series.index[0]).days / 365.25
        ann = (1 + total) ** (1 / yrs) - 1 if total > -1 else -1
        shp = series.mean() / series.std() * np.sqrt(252) if series.std() > 0 else 0
        return dict(total_return=total, ann_return=ann, max_drawdown=dd.min(), sharpe=shp)

    idx = pd.read_csv(H.IDX_FILE)
    idx = idx[idx["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx["date"] = pd.to_datetime(idx["date"])
    idx = idx.sort_values("date").set_index("date")
    sh = idx["close"].pct_change().reindex(dr.index).fillna(0.0)

    p_rows = []
    for name in selected:
        p_rows.append(dict(portfolio=f"{name}_单策略", **port_stat(dr[name]),
                           avg_daily=dr[name].mean(), positive_days=(dr[name] > 0).mean()))
    groups_port = {
        "等权_四游资(S1/S4/S7/S8)": ["S1", "S4", "S7", "S8"],
        "等权_四经典(C1/C4/C6/C10)": ["C1", "C4", "C6", "C10"],
        "等权_两共振(S7xC6/S8xC5)": ["S7xC6", "S8xC5"],
        "等权_游资+经典+共振(10策略)": selected,
        "等权_S7+上证指数": ["S7"],
    }
    for pname, members in groups_port.items():
        s = dr[members].mean(axis=1)
        if pname == "等权_S7+上证指数":
            s = 0.5 * s + 0.5 * sh
        p_rows.append(dict(portfolio=pname, **port_stat(s),
                           avg_daily=s.mean(), positive_days=(s > 0).mean()))
    p_rows.append(dict(portfolio="上证指数基准", **port_stat(sh),
                       avg_daily=sh.mean(), positive_days=(sh > 0).mean()))
    pd.DataFrame(p_rows).to_csv(OUT / "stage2_portfolios.csv", index=False, encoding="utf-8-sig")
    print(f"[done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()

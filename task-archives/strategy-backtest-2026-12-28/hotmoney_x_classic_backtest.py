#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
游资战法 × 经典炒股策略 组合回测（可复现）
- 主体：8 类游资风格代理（S1~S8），沿用 hotmoney_style_backtest.py 的买卖/风控规则
- 过滤：10 类经典炒股策略（C1~C10），全部 T 日收盘确认的信号
- 组合：S_i ∩ C_j（同一交易日、同一标的共振），对比纯游资与纯经典基准
- 口径：同一主板 qfq 日线 panel，T+1 开盘成交，统一成本、T+1、100股整手
- 验证：样本内/样本外切分、情绪/趋势分层、滑点敏感性、组合净值模拟
"""
from __future__ import annotations
import os, sys, json, time
from collections import defaultdict
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, "D:/新建文件夹/2026-12-18-21-58-36")
import hotmoney_style_backtest as H

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
OUT = ROOT / "hotmoney_x_classic_results"
OUT.mkdir(exist_ok=True)

IS_END = pd.Timestamp("2023-12-29")
OOS_START = pd.Timestamp("2024-01-02")

# ---------- 经典策略规则 ----------
CLASSIC_LABEL = {
    "C1": "双均线金叉MA5/MA20",
    "C2": "唐奇安20日新高突破",
    "C3": "20日动量强势(ret20>15%且多头)",
    "C4": "5日超跌反转(ret5<=-8%)",
    "C5": "MACD金叉(12/26/9)",
    "C6": "RSI14超卖(<30)",
    "C7": "布林下轨收阳反弹",
    "C8": "放量异动(量比>=2且涨>=3%)",
    "C9": "缩量回踩MA10(趋势中继)",
    "C10": "底部放量启动(近20日高+量比1.5)",
}

HOT_LABEL = {
    "S1": "首板隔日兑现", "S2": "二板接力", "S3": "高位情绪接力",
    "S4": "龙头分歧低吸", "S5": "首阴反包", "S6": "趋势容量中军",
    "S7": "超跌放量反核", "S8": "首板低开弱转强",
}


def compute_classic_features(p: pd.DataFrame) -> pd.DataFrame:
    """在 H.build_features 基础上补齐经典技术指标，全部仅用 T 日及之前数据。"""
    p = p.sort_values(["code", "date"]).copy()
    g = p.groupby("code", sort=False)

    # EMA / MACD(12,26,9)
    e12 = g["close"].transform(lambda s: s.ewm(span=12, adjust=False).mean())
    e26 = g["close"].transform(lambda s: s.ewm(span=26, adjust=False).mean())
    p["dif"] = e12 - e26
    p["dea"] = p.groupby("code", sort=False)["dif"].transform(lambda s: s.ewm(span=9, adjust=False).mean())
    p["dif_prev"] = g["dif"].shift(1)
    p["dea_prev"] = g["dea"].shift(1)

    # RSI14 (Wilder)
    def _rsi(s):
        d = s.diff()
        up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
        dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
        return 100 - 100 / (1 + up / dn.replace(0, np.nan))
    p["rsi14"] = g["close"].transform(_rsi)

    # 布林带(20,2)
    p["boll_mid"] = g["close"].transform(lambda s: s.rolling(20, min_periods=20).mean())
    p["boll_std"] = g["close"].transform(lambda s: s.rolling(20, min_periods=20).std())
    p["boll_low"] = p["boll_mid"] - 2 * p["boll_std"]

    # 唐奇安前20日高（不含当日）
    p["hh20_prev"] = g["high"].transform(lambda s: s.rolling(20, min_periods=20).max().shift(1))
    p["vol_ratio20"] = p["volume"] / p["vol_ma20"].replace(0, np.nan)
    p["ma5_prev"] = g["ma5"].shift(1)
    p["ma20_prev"] = g["ma20"].shift(1)
    return p


def gen_classic_signals(p: pd.DataFrame) -> dict[str, list]:
    m = (p["date"] >= pd.Timestamp(H.EVAL_START)) & (p["date"] < pd.Timestamp(H.EVAL_END)) & (p["amount"] >= 1e7)
    q = p[m]
    sig = {}
    cond = {
        "C1": (q["ma5"] > q["ma20"]) & (q["ma5_prev"] <= q["ma20_prev"]),
        "C2": (q["close"] > q["hh20_prev"]) & (~q["is_lu"]),
        "C3": (q["ret20"] > 0.15) & (q["ma5"] > q["ma20"]) & (~q["is_lu"]),
        "C4": (q["ret5"] <= -0.08) & (q["pctChg"] < 0),
        "C5": (q["dif"] > q["dea"]) & (q["dif_prev"] <= q["dea_prev"]),
        "C6": (q["rsi14"] < 30) & (q["pctChg"] < 0),
        "C7": (q["close"] < q["boll_low"]) & (q["close"] > q["open"]),
        "C8": (q["vol_ratio20"] >= 2.0) & (q["pctChg"] >= 3.0) & (~q["is_lu"]),
        "C9": (q["ma5"] > q["ma20"]) & ((q["close"] / q["ma10"] - 1).abs() <= 0.02)
              & (q["volume"] < q["vol_ma5"]) & (q["pctChg"] < 0),
        "C10": (q["close"] >= q["high20"] * 0.95) & (q["vol_ratio20"] >= 1.5)
               & (q["pctChg"].between(1.0, 9.5)) & (~q["is_lu"]),
    }
    for k, mask in cond.items():
        sig[k] = sorted(set(zip(q.loc[mask, "date"], q.loc[mask, "code"])))
    return sig


# ---------- 统一交易规则评估（游资风格规则 + 任意信号列表） ----------
def make_evaluator(p: pd.DataFrame, daily: pd.DataFrame):
    groups = {}
    for code, g in p.groupby("code", sort=False):
        g = g.sort_values("date")
        groups[code] = dict(
            dates=g["date"].values, open=g["open"].values, close=g["close"].values,
            ma10=g["ma10"].values, is_lu=g["is_lu"].values.astype(bool),
            gap=g["open_gap"].values, vol=g["volume"].values,
            pos={d: i for i, d in enumerate(g["date"].values)})
    stop = {"S1": None, "S2": -0.05, "S3": -0.07, "S4": -0.05,
            "S5": -0.07, "S6": None, "S7": -0.05, "S8": None}
    maxbar = {"S1": 1, "S2": 5, "S3": 3, "S4": 5, "S5": 1,
              "S6": 20, "S7": 2, "S8": 1}
    # 经典策略独立基准统一按“次日开盘买、持有1日 / 持有5日”两档
    for c in CLASSIC_LABEL:
        stop[c] = None
        maxbar[c] = 1

    def evaluate(name: str, signals, slip: float = H.SLIP):
        stp = stop.get(name)
        mb = maxbar.get(name, 1)
        nom = 10000.0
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
            if name in CLASSIC_LABEL:
                if np.isnan(gap) or gap >= 0.097 or gap <= -0.097:
                    continue
            elif not H.buy_ok(name, gap):
                continue
            buy_raw = float(gd["open"][b])
            buy_px = buy_raw * (1 + slip)
            sell_idx, reason = None, None
            if name in ("S1", "S5", "S8") or name in CLASSIC_LABEL:
                sell_idx = b + 1
                reason = "hold_limit"
            else:
                for k in range(b + 1, min(n, b + mb + 1)):
                    prev_close = float(gd["close"][k - 1])
                    prev_ma10 = float(gd["ma10"][k - 1])
                    op = float(gd["open"][k])
                    if stp is not None and prev_close / buy_raw - 1.0 <= stp:
                        sell_idx, reason = k, "stop"
                        break
                    if name == "S7" and op / buy_raw - 1.0 >= 0.06:
                        sell_idx, reason = k, "take_profit6"
                        break
                    if name in ("S4", "S6") and not np.isnan(prev_ma10) and prev_close < prev_ma10:
                        sell_idx, reason = k, "break_ma10"
                        break
                    if name == "S4" and prev_close / buy_raw - 1.0 >= 0.08:
                        sell_idx, reason = k, "take_profit8"
                        break
                    if name == "S6" and op / buy_raw - 1.0 >= 0.20:
                        sell_idx, reason = k, "take_profit20"
                        break
                    if name in ("S2", "S3") and (not gd["is_lu"][k - 1]):
                        sell_idx, reason = k, "break_board"
                        break
                    sell_idx, reason = k, "hold_limit"
            if sell_idx is None or sell_idx >= n or gd["vol"][sell_idx] <= 0:
                continue
            sell_px = float(gd["open"][sell_idx]) * (1 - slip)
            gross_buy = nom * (1 + slip)
            gross_sell = nom * (sell_px / buy_px) * (1 - slip)
            fee = (max(H.MIN_COMM, gross_buy * H.COMM_RATE) + gross_buy * slip
                   + max(H.MIN_COMM, gross_sell * H.COMM_RATE) + gross_sell * slip
                   + gross_sell * H.STAMP)
            ret = (gross_sell - gross_buy - fee) / gross_buy
            mkt = daily.loc[sig_date] if sig_date in daily.index else None
            rows.append(dict(code=code, sig_date=sig_date,
                             buy_date=gd["dates"][b], sell_date=gd["dates"][sell_idx],
                             ret=ret, reason=reason, hold_bars=sell_idx - b,
                             emo=mkt["emo_state"] if mkt is not None else "warm",
                             trend=mkt["trend"] if mkt is not None else "down",
                             year=sig_date.year, split="IS" if sig_date <= IS_END else "OOS"))
        return pd.DataFrame(rows)
    return evaluate


def stat(name: str, tr: pd.DataFrame, n_raw: int) -> dict:
    if len(tr) < 50:
        return dict(name=name, raw_signals=n_raw, qualified=len(tr), avg_ret=np.nan,
                    median_ret=np.nan, win_rate=np.nan, profit_factor=np.nan,
                    t_stat=np.nan, std_ret=np.nan, avg_hold_bars=np.nan,
                    trades_per_year=len(tr) / 5.98, pos_year_ratio=np.nan,
                    is_n=0, is_avg=np.nan, oos_n=0, oos_avg=np.nan)
    r = tr["ret"]
    is_r = tr.loc[tr["split"] == "IS", "ret"]
    oos_r = tr.loc[tr["split"] == "OOS", "ret"]
    return dict(
        name=name, raw_signals=n_raw, qualified=len(tr),
        avg_ret=r.mean(), median_ret=r.median(), win_rate=(r > 0).mean(),
        profit_factor=r.clip(lower=0).sum() / max(1e-9, -r.clip(upper=0).sum()),
        t_stat=r.mean() / (r.std() / np.sqrt(len(r))) if r.std() > 0 else np.nan,
        std_ret=r.std(), avg_hold_bars=tr["hold_bars"].mean(),
        trades_per_year=len(tr) / 5.98,
        pos_year_ratio=(tr.groupby("year")["ret"].mean() > 0).mean(),
        is_n=len(is_r), is_avg=is_r.mean() if len(is_r) else np.nan,
        oos_n=len(oos_r), oos_avg=oos_r.mean() if len(oos_r) else np.nan,
    )


def main():
    t0 = time.time()
    panel = H.load_panel()
    p = compute_classic_features(H.build_features(panel))
    daily = H.build_market(p)
    hot = H.gen_signals(p)
    cla = gen_classic_signals(p)
    print(f"[signals] hot={ {k: len(v) for k, v in hot.items()} }", flush=True)
    print(f"[signals] classic={ {k: len(v) for k, v in cla.items()} }", flush=True)

    evaluate = make_evaluator(p, daily)
    hot_set = {k: set(v) for k, v in hot.items()}
    cla_set = {k: set(v) for k, v in cla.items()}

    rows = []
    trades_map = {}

    # 1) 纯游资基准
    for s in sorted(hot):
        tr = evaluate(s, hot[s])
        trades_map[s] = tr
        rows.append(dict(kind="hot_only", hot=s, classic="", **stat(s, tr, len(hot[s]))))
        print(f"[hot {s}] n={len(tr):6d} avg={tr['ret'].mean():+.3%} win={(tr['ret']>0).mean():.1%}", flush=True)

    # 2) 纯经典策略基准
    for c in sorted(cla):
        tr = evaluate(c, cla[c])
        trades_map[c] = tr
        rows.append(dict(kind="classic_only", hot="", classic=c, **stat(c, tr, len(cla[c]))))
        print(f"[cla {c}] n={len(tr):6d} avg={tr['ret'].mean():+.3%} win={(tr['ret']>0).mean():.1%}", flush=True)

    # 3) 游资 × 经典 交集组合
    for s in sorted(hot):
        for c in sorted(cla):
            inter = sorted(hot_set[s] & cla_set[c])
            key = f"{s}x{c}"
            if len(inter) < 30:
                rows.append(dict(kind="combo", hot=s, classic=c,
                                 **stat(key, pd.DataFrame(), len(inter))))
                continue
            tr = evaluate(s, inter)
            trades_map[key] = tr
            rows.append(dict(kind="combo", hot=s, classic=c, **stat(key, tr, len(inter))))
        print(f"[combo {s} done] elapsed={time.time()-t0:.1f}s", flush=True)

    sm = pd.DataFrame(rows)
    sm.to_csv(OUT / "combo_summary.csv", index=False, encoding="utf-8-sig")

    # 保存合格组合的逐笔
    for key, tr in trades_map.items():
        if key.startswith("S") and "x" in key and len(tr) >= 100:
            tr.to_csv(OUT / f"combo_{key}.csv", index=False, encoding="utf-8-sig")

    # 成本敏感性：对 top 组合与基准按 0.025% / 0.05% / 0.10% / 0.15% 单边滑点重算
    sens_keys = ["S1", "S4", "S7", "S8"]
    combo_valid = sm[(sm["kind"] == "combo") & (sm["qualified"] >= 500) & sm["avg_ret"].notna()]
    top_combo = combo_valid.sort_values("is_avg", ascending=False).head(8)["name"].tolist()
    sens_keys = list(dict.fromkeys(sens_keys + top_combo))
    sens_rows = []
    for key in sens_keys:
        s0, c0 = (key.split("x") + [""])[:2]
        sigs = hot[s0] if not c0 else sorted(hot_set[s0] & cla_set[c0])
        eval_name = s0 if not c0 else s0
        for slip in (0.00025, 0.0005, 0.0010, 0.0015):
            tr = evaluate(eval_name, sigs, slip=slip)
            sens_rows.append(dict(name=key, slip=slip, n=len(tr),
                                  avg_ret=tr["ret"].mean() if len(tr) else np.nan,
                                  win_rate=(tr["ret"] > 0).mean() if len(tr) else np.nan))
    pd.DataFrame(sens_rows).to_csv(OUT / "slippage_sensitivity.csv", index=False, encoding="utf-8-sig")

    # 分层统计（情绪/趋势/年度）——选纯游资基准 + 样本内正期望的top组合
    focus = sens_keys
    lay = []
    for key in focus:
        s0, c0 = (key.split("x") + [""])[:2]
        sigs = hot[s0] if not c0 else sorted(hot_set[s0] & cla_set[c0])
        tr = evaluate(s0, sigs)
        for col in ("emo", "trend", "year", "split"):
            for v, g in tr.groupby(col):
                lay.append(dict(name=key, dim=col, value=str(v), n=len(g),
                                avg_ret=g["ret"].mean(), win_rate=(g["ret"] > 0).mean(),
                                t_stat=g["ret"].mean() / (g["ret"].std() / np.sqrt(len(g)))
                                if len(g) > 2 and g["ret"].std() > 0 else np.nan))
    pd.DataFrame(lay).to_csv(OUT / "layer_analysis.csv", index=False, encoding="utf-8-sig")

    # 样本外组合净值：仅使用样本内筛出的组合（避免样本外偷看）
    oos_cands = combo_valid[(combo_valid["is_n"] >= 150) & (combo_valid["is_avg"] > 0)]
    oos_cands = oos_cands.sort_values("is_avg", ascending=False).head(6)
    oos_rows = []
    for r in oos_cands.itertuples():
        s0, c0 = r.hot, r.classic
        sigs = sorted(hot_set[s0] & cla_set[c0])
        sim = H.Sim(p, daily, s0, sigs)
        eq, tr = sim.run()
        m = H.metrics(eq, tr)
        eq_oos = eq[eq["date"] >= OOS_START].copy()
        if len(eq_oos) > 5:
            oos_ret = eq_oos["equity"].iloc[-1] / eq_oos["equity"].iloc[0] - 1.0
            dd = eq_oos["equity"] / eq_oos["equity"].cummax() - 1.0
            oos_rows.append(dict(name=r.name, full_total=m["total_return"], full_mdd=m["max_drawdown"],
                                 oos_total=oos_ret, oos_mdd=dd.min(), trades=m["trades"],
                                 oos_trades=len(tr[pd.to_datetime(tr["sell_date"]) >= OOS_START]) if len(tr) else 0))
        eq.to_csv(OUT / f"equity_{r.name}.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(oos_rows).to_csv(OUT / "oos_portfolio.csv", index=False, encoding="utf-8-sig")

    daily.to_csv(OUT / "market_sentiment.csv", encoding="utf-8-sig")
    print(f"[done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()

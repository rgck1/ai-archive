#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A股主板个股激进策略对照回测（与ETF同口径：10万元、T+1开盘、100股整手、佣金+滑点+股票卖出印花税0.1%）
所有信号仅用 T 日及之前数据，无未来函数、无杠杆。
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from stock_data import load_stock_panel, load_hs300
from aggressive import yearly_returns, rolling_1y_stats, tail_stats

OUT = Path(__file__).parent / "results"
START, END = "2021-01-04", "2026-12-22"


def build_matrix(panel, cal):
    """闭合面板矩阵：缺失值仅前向填充（绝不后向），成交量为0视为停牌"""
    codes = sorted(panel.keys())
    close = pd.DataFrame({c: panel[c]["close"].reindex(cal).ffill() for c in codes}, index=cal)
    vol = pd.DataFrame({c: panel[c]["volume"].reindex(cal).ffill() for c in codes}, index=cal)
    return close, vol


def rebal_days(cal, freq):
    if freq == "M":
        return {d for i, d in enumerate(cal[:-1]) if d[:7] != cal[i + 1][:7]}
    if freq == "W":
        return {d for i, d in enumerate(cal[:-1])
                if pd.Timestamp(cal[i + 1]).day_of_week <= pd.Timestamp(d).day_of_week}
    return set(cal[:-1])


def make_weights(close, vol, cal, window, freq, topn, abs_filter=True,
                 mode="momentum", pool=None, pullback=False, regime=None):
    """向量化生成目标权重：T日收盘打分，T+1开盘成交"""
    cols = [c for c in close.columns if pool is None or c in pool]
    C = close[cols].values
    V = vol[cols].values
    rb = rebal_days(cal, freq)
    out, cur = {}, None
    for i, d in enumerate(cal):
        if d not in rb or i < window + 1:
            out[d] = None
            continue
        c_now = C[i]
        c_prev = C[i - window]
        valid = np.isfinite(c_now) & np.isfinite(c_prev) & (c_now > 0) & (c_prev > 0) & (V[i] > 0)
        score = np.full(len(cols), np.nan)
        score[valid] = c_now[valid] / c_prev[valid] - 1
        if mode == "reversal":
            score = -score
        if pullback:
            # 强势股回踩：20日涨幅>20%，且近3日自高点回撤>=3%
            c20 = C[i - 20]
            high3 = np.nanmax(C[i - 2:i + 1], axis=0)
            cond = valid & np.isfinite(c20) & (c_now / c20 - 1 > 0.20) & (c_now / high3 - 1 <= -0.03)
            score = np.where(cond, score, np.nan)
        if abs_filter and mode == "momentum":
            score = np.where(score > 0, score, np.nan)
        order = np.argsort(-np.nan_to_num(score, nan=-1e9))
        chosen = [cols[j] for j in order[:topn] if np.isfinite(score[j])]
        target = {c: 1.0 / len(chosen) for c in chosen} if chosen else {}
        if regime is not None and regime.get(d, False) is False:
            target = {}
        if target != cur:
            out[d] = target
            cur = target
        else:
            out[d] = None
    return out


def extra_risk(eq, trades, capital=100000.0):
    r = eq["equity"].pct_change().dropna()
    worst_day = float(r.min()) if len(r) else np.nan
    max_pos = float(eq["n_positions"].mean()) if "n_positions" in eq else np.nan
    # 单笔回合最大亏损（FIFO 配对）
    worst_round = 0.0
    if not trades.empty:
        by_code = {}
        for _, tr in trades.iterrows():
            c = tr["code"]
            by_code.setdefault(c, [])
            if tr["side"] == "BUY":
                by_code[c].append({"price": tr["price"], "shares": tr["shares"], "fee": tr["fee"]})
            else:
                q = tr["shares"]
                cb, fb = 0.0, 0.0
                while q > 0 and by_code[c]:
                    lot = by_code[c][0]
                    tk = min(q, lot["shares"])
                    cb += lot["price"] * tk
                    fb += lot["fee"] * tk / lot["shares"]
                    lot["shares"] -= tk
                    q -= tk
                    if lot["shares"] <= 0:
                        by_code[c].pop(0)
                pnl = tr["price"] * tr["shares"] - cb - fb - tr["fee"]
                worst_round = min(worst_round, float(pnl))
    return {"worst_single_day": round(worst_day, 4),
            "worst_round_pnl": round(worst_round, 2),
            "avg_positions": round(max_pos, 2)}


def main():
    panel, clean_info = load_stock_panel(START, END)
    cal = sorted(set().union(*[set(d.index.astype(str)) for d in panel.values()]))
    close, vol = build_matrix(panel, cal)
    hs300 = load_hs300(START, END)["close"]
    ma120 = hs300.rolling(120).mean()
    regime = {str(d.date()): bool(pd.notna(ma120.loc[d]) and hs300.loc[d] > ma120.loc[d])
              for d in hs300.index}
    # 大盘蓝筹子池：全期成交额前300（按最新250日中位成交额，仅用于分组对照，非未来函数近似）
    amt_med = (close.tail(250) * vol.tail(250)).median().sort_values(ascending=False)
    blue = set(amt_med.head(300).index.tolist())
    cost = CostModel()
    bt_stk = Backtester(panel, capital=100000.0, cost=cost, calendar=cal, is_etf=False)

    variants = {
        "S0_个股动量25日月频Top1": make_weights(close, vol, cal, 25, "M", 1),
        "S1_个股动量25日月频Top3": make_weights(close, vol, cal, 25, "M", 3),
        "S2_个股动量60日月频Top1": make_weights(close, vol, cal, 60, "M", 1),
        "S3_个股动量20日周频Top1": make_weights(close, vol, cal, 20, "W", 1),
        "S4_个股反转5日周频Top1": make_weights(close, vol, cal, 5, "W", 1, abs_filter=False, mode="reversal"),
        "S5_个股反转20日月频Top3": make_weights(close, vol, cal, 20, "M", 3, abs_filter=False, mode="reversal"),
        "S6_强势回踩动量Top1_周频": make_weights(close, vol, cal, 25, "W", 1, pullback=True),
        "S7_个股动量25日月频Top1+沪深300择时": make_weights(close, vol, cal, 25, "M", 1, regime=regime),
        "S8_蓝筹300子池动量25日月频Top1": make_weights(close, vol, cal, 25, "M", 1, pool=blue),
        # 月度反转参数邻域与集中度检验（检验S5是否过拟合）
        "S9_个股反转10日月频Top3": make_weights(close, vol, cal, 10, "M", 3, abs_filter=False, mode="reversal"),
        "S10_个股反转30日月频Top3": make_weights(close, vol, cal, 30, "M", 3, abs_filter=False, mode="reversal"),
        "S11_个股反转20日月频Top1": make_weights(close, vol, cal, 20, "M", 1, abs_filter=False, mode="reversal"),
        "S12_个股反转20日月频Top5": make_weights(close, vol, cal, 20, "M", 5, abs_filter=False, mode="reversal"),
        "S13_个股反转20日月频Top10": make_weights(close, vol, cal, 20, "M", 10, abs_filter=False, mode="reversal"),
        "S14_个股反转20日周频Top3": make_weights(close, vol, cal, 20, "W", 3, abs_filter=False, mode="reversal"),
        "S15_个股反转20日月频Top3+沪深300择时": make_weights(
            close, vol, cal, 20, "M", 3, abs_filter=False, mode="reversal", regime=regime),
    }

    report, curves = {}, {}
    for name, w in variants.items():
        r = bt_stk.run(w, name)
        m = calc_metrics(r["equity"], r["trades"], 100000.0)
        m["yearly"] = yearly_returns(r["equity"])
        m["rolling_1y"] = rolling_1y_stats(r["equity"])
        m["tail"] = tail_stats(r["equity"])
        m.update(extra_risk(r["equity"], r["trades"]))
        report[name] = m
        curves[name] = r["equity"]["equity"]
        print(f"{name:36s} 总收益={m['total_return']:8.2%} 年化={m['annual_return']:8.2%} "
              f"回撤={m['max_drawdown']:8.2%} 胜率={m['win_rate']} 回合={m['round_trips']:4d} "
              f"1Y翻倍={m['rolling_1y']['pct_ge_100']:.2%}")

    # 同区间 ETF 基准（完全相同的引擎、成本与撮合口径）
    etf = load_panel(CORE_POOL, start=START, end=END)
    ecal = sorted(set().union(*[set(d.index.astype(str)) for d in etf.values()]))
    bt_etf = Backtester(etf, capital=100000.0, cost=cost, calendar=ecal, is_etf=True)
    from strategies import momentum_rotation, buy_hold
    for name, w in [("B0_ETF动量25日月频Top1", momentum_rotation(etf, window=25, freq="M", topn=1)),
                    ("B1_沪深300ETF买入持有", buy_hold(etf, main="510300"))]:
        r = bt_etf.run(w, name)
        m = calc_metrics(r["equity"], r["trades"], 100000.0)
        m["yearly"] = yearly_returns(r["equity"])
        m["rolling_1y"] = rolling_1y_stats(r["equity"])
        m["tail"] = tail_stats(r["equity"])
        m.update(extra_risk(r["equity"], r["trades"]))
        report[name] = m
        curves[name] = r["equity"]["equity"]
        print(f"{name:36s} 总收益={m['total_return']:8.2%} 年化={m['annual_return']:8.2%} "
              f"回撤={m['max_drawdown']:8.2%} 胜率={m['win_rate']} 回合={m['round_trips']:4d} "
              f"1Y翻倍={m['rolling_1y']['pct_ge_100']:.2%}")

    payload = {"meta": {"start": START, "end": END, "capital": 100000,
                        "stock_cost": "佣金0.025%(最低5元)+双边滑点0.05%/边+卖出印花税0.1%",
                        "etf_cost": "佣金0.025%(最低5元)+双边滑点0.05%/边(免印花税)",
                        "clean_info": clean_info},
               "strategies": report}
    (OUT / "stock_aggressive_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(curves).to_csv(OUT / "stock_aggressive_equity_curves.csv", encoding="utf-8-sig")
    print("\n清洗统计:", clean_info["stats"])
    print("已保存:", OUT / "stock_aggressive_report.json")


if __name__ == "__main__":
    main()

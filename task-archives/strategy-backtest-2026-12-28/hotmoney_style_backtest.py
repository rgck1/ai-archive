#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A股游资战法风格代理回测（可复现）
- 数据：output/wudim_data/mainboard_stocks/*_daily.csv（3193只主板 qfq 日线）
- 口径：沿用 retail_bt/config.py 与 retail_bt/engine.py（收盘确认信号、次日开盘成交、
  T+1、100股整手、佣金0.025%最低5元+滑点0.05%/边+卖出印花税0.1%）
- 输出：hotmoney_bt_results/ 下的汇总CSV、逐笔明细CSV、绩效JSON、报告片段MD
"""
from __future__ import annotations
import os, sys, json, pickle, time
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
DATA_DIR = ROOT / "output" / "wudim_data" / "mainboard_stocks"
IDX_FILE = ROOT / "output" / "wudim_data" / "comprehensive_data" / "index_daily_data.csv"
OUT = ROOT / "hotmoney_bt_results"
OUT.mkdir(exist_ok=True)
CACHE = ROOT / ("hotmoney_panel_cache_real_amt.pkl"
                if os.environ.get("USE_REAL_AMOUNT") == "1"
                else "hotmoney_panel_cache.pkl")

WARMUP = "2020-01-01"
EVAL_START = "2021-01-04"
EVAL_END = "2026-12-24"
CAPITAL = 100000.0
MAX_POS = 10
LOT = 100
COMM_RATE, MIN_COMM, SLIP, STAMP = 0.00025, 5.0, 0.0005, 0.001

# ---------- 1. 数据加载与清洗 ----------
def load_panel():
    if CACHE.exists():
        print("[cache] loading panel ...", flush=True)
        return pd.read_pickle(CACHE)
    files = sorted(DATA_DIR.glob("*_daily.csv"))
    print(f"[load] {len(files)} files ...", flush=True)
    frames = []
    for i, f in enumerate(files):
        try:
            d = pd.read_csv(f, usecols=["date", "code", "open", "close", "high", "low", "volume", "pctChg"],
                            dtype={"code": str})
        except Exception:
            continue
        d["date"] = pd.to_datetime(d["date"], errors="coerce")
        d = d.dropna(subset=["date"])
        d["code"] = f.stem.split("_")[0]
        frames.append(d)
        if (i + 1) % 800 == 0:
            print(f"  read {i+1}/{len(files)}", flush=True)
    panel = pd.concat(frames, ignore_index=True)
    panel = panel[panel["date"] >= WARMUP].copy()
    for c in ["open", "close", "high", "low", "volume", "pctChg"]:
        panel[c] = pd.to_numeric(panel[c], errors="coerce")
    panel = panel.dropna(subset=["open", "close", "high", "low", "volume", "pctChg"])
    panel = panel[(panel["open"] > 0) & (panel["close"] > 0) & (panel["high"] > 0) & (panel["low"] > 0)]
    # qfq 失真剔除（沿用 config 全历史判定口径）
    bad = []
    for code, g in panel.groupby("code", sort=False):
        g = g.sort_values("date")
        if len(g) < 800 or g["close"].iloc[0] < 1.0 or g["close"].iloc[-1] / g["close"].iloc[0] > 20.0:
            bad.append(code)
            continue
        if g["pctChg"].abs().max() > 30.0:
            bad.append(code)
    print(f"[clean] removed {len(bad)} distorted/qfq-abnormal stocks", flush=True)
    panel = panel[~panel["code"].isin(bad)].copy()
    panel = panel.sort_values(["code", "date"]).reset_index(drop=True)
    panel.to_pickle(CACHE)
    print(f"[panel] {panel['code'].nunique()} stocks, {len(panel)} rows, {panel['date'].min().date()} ~ {panel['date'].max().date()}", flush=True)
    return panel


def build_features(panel: pd.DataFrame):
    print("[features] computing ...", flush=True)
    p = panel.sort_values(["code", "date"]).copy()
    g = p.groupby("code", sort=False)
    p["prev_close"] = g["close"].shift(1)
    p["preclose_eff"] = p["close"] / (1.0 + p["pctChg"] / 100.0)
    p["is_lu"] = (p["pctChg"] >= 9.8) & (p["close"] >= p["high"] - 0.001)
    p["is_oneword"] = p["is_lu"] & (p["open"] >= p["high"] - 0.001) & (p["low"] >= p["high"] - 0.001)
    p["touch_lu"] = p["high"] >= p["prev_close"] * 1.098
    # 连板数：连续收盘涨停天数
    blk = (~p["is_lu"]).groupby(p["code"], sort=False).cumsum()
    p["board"] = p["is_lu"].groupby([p["code"], blk], sort=False).cumsum()
    p["ma5"] = g["close"].transform(lambda s: s.rolling(5, min_periods=5).mean())
    p["ma10"] = g["close"].transform(lambda s: s.rolling(10, min_periods=10).mean())
    p["ma20"] = g["close"].transform(lambda s: s.rolling(20, min_periods=20).mean())
    p["vol_ma5"] = g["volume"].transform(lambda s: s.rolling(5, min_periods=5).mean())
    p["vol_ma20"] = g["volume"].transform(lambda s: s.rolling(20, min_periods=20).mean())
    if "amount" in p.columns:
        p["amount"] = pd.to_numeric(p["amount"], errors="coerce").fillna(p["close"] * p["volume"])
    else:
        p["amount"] = p["close"] * p["volume"]
    p["high20"] = g["high"].transform(lambda s: s.rolling(20, min_periods=20).max())
    p["ret20"] = g["close"].transform(lambda s: s / s.shift(20) - 1.0)
    p["ret5"] = g["close"].transform(lambda s: s / s.shift(5) - 1.0)
    p["open_gap"] = p["open"] / p["prev_close"] - 1.0
    p["prev_vol"] = g["volume"].shift(1)
    p["prev_open"] = g["open"].shift(1)
    p["prev_is_lu"] = g["is_lu"].shift(1).fillna(False)
    p["prev_board"] = g["board"].shift(1).fillna(0)
    # 当日全市场成交额分位
    p["amt_rank"] = p.groupby("date")["amount"].rank(pct=True)
    print("[features] done", flush=True)
    return p


def build_market(p: pd.DataFrame):
    daily = p.groupby("date").agg(
        lu_cnt=("is_lu", "sum"),
        touch_cnt=("touch_lu", "sum"),
    )
    daily["broken_cnt"] = daily["touch_cnt"] - daily["lu_cnt"]
    daily["broken_rate"] = daily["broken_cnt"] / daily["touch_cnt"].replace(0, np.nan)
    daily["emo_pct"] = daily["lu_cnt"].rolling(20, min_periods=10).rank(pct=True)
    # 指数趋势
    idx = pd.read_csv(IDX_FILE)
    idx = idx[idx["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx["date"] = pd.to_datetime(idx["date"])
    idx = idx.sort_values("date").drop_duplicates("date").set_index("date")
    idx["ma20"] = idx["close"].rolling(20, min_periods=20).mean()
    idx["trend"] = np.where(idx["close"] > idx["ma20"], "up", "down")
    daily = daily.join(idx[["close", "trend"]].rename(columns={"close": "sh_close"}), how="left")
    daily["trend"] = daily["trend"].fillna("down")
    daily["emo_state"] = np.where(daily["emo_pct"] < 0.2, "ice",
                          np.where(daily["emo_pct"] > 0.6, "hot", "warm"))
    return daily


# ---------- 2. 信号生成 ----------
def gen_signals(p: pd.DataFrame):
    sig = defaultdict(list)
    base = p[(p["date"] >= EVAL_START) & (p["date"] <= EVAL_END) & (p["amount"] >= 1e7)]
    # S1 首板隔日兑现
    m = (p["board"] == 1) & (~p["is_oneword"]) & (p["amount"] >= 3e7)
    for d, c in p.loc[m & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S1"].append((d, c))
    # S2 二板接力
    m = (p["board"] == 2) & (~p["is_oneword"]) & (p["volume"] > p["prev_vol"])
    for d, c in p.loc[m & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S2"].append((d, c))
    # S3 高位情绪接力
    m = (p["board"] >= 3) & (~p["is_oneword"])
    for d, c in p.loc[m & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S3"].append((d, c))
    # S4 龙头分歧低吸：近10日有≥2连板，近20日高位，回落至MA5±3%，收阴/收跌，缩量
    recent_strong = (p["prev_board"] >= 2) | (p["board"] >= 2)
    # 用过去10日内是否出现≥2连板（按code滚动）
    p = p.copy()
    p["had_2board_10d"] = p.groupby("code", sort=False)["is_lu"].transform(
        lambda s: (s.rolling(10, min_periods=1).sum() >= 2))
    m = (p["had_2board_10d"]) & (p["close"] >= p["high20"] * 0.90) & \
        ((p["close"] / p["ma5"] - 1.0).abs() <= 0.03) & \
        (p["pctChg"] < 0) & (p["volume"] < p["vol_ma5"]) & (~p["is_lu"])
    for d, c in p.loc[m & (p["date"] >= EVAL_START) & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S4"].append((d, c))
    # S5 首阴反包：前一日涨停且前前日涨停(即T-1为≥2连板)，T日收阴/收跌，未涨停
    m = (p["prev_board"] >= 2) & (~p["is_lu"]) & ((p["close"] < p["prev_close"]) | (p["close"] < p["open"]))
    for d, c in p.loc[m & (p["date"] >= EVAL_START) & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S5"].append((d, c))
    # S6 趋势容量中军
    m = (p["ma5"] > p["ma10"]) & (p["ma10"] > p["ma20"]) & (p["close"] > p["ma20"]) & \
        (p["ret20"].between(0.10, 0.60)) & (p["amount"] >= 2e8) & (p["amt_rank"] >= 0.80) & \
        (p["pctChg"].between(3.0, 9.5)) & (~p["is_lu"])
    for d, c in p.loc[m & (p["date"] >= EVAL_START) & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S6"].append((d, c))
    # S7 超跌放量反核
    m = (p["ret5"] <= -0.08) & (p["pctChg"] <= -3.0) & (p["volume"] >= 2.5 * p["vol_ma20"])
    for d, c in p.loc[m & (p["date"] >= EVAL_START) & (p["date"] < EVAL_END), ["date", "code"]].itertuples(index=False, name=None):
        sig["S7"].append((d, c))
    # S8 首板低开弱转强：信号日为首板，买入日在S1过滤中按-5%~-1%低开筛选（见sim）
    sig["S8"] = list(sig["S1"])
    return {k: sorted(set(v)) for k, v in sig.items()}


# ---------- 3. 组合模拟 ----------
class Sim:
    def __init__(self, p, daily, strategy, signals):
        self.p = p
        self.daily = daily
        self.strategy = strategy
        self.signals = signals
        self.rng = np.random.default_rng(20261225 + sum(ord(ch) for ch in strategy))
        # 构建按_date索引的快速查询
        self.by_date = {d: g.set_index("code") for d, g in p.groupby("date", sort=False)}
        self.dates = sorted(self.by_date.keys())
        self.dates = [d for d in self.dates if pd.Timestamp(EVAL_START) <= d <= pd.Timestamp(EVAL_END)]

    def can_buy(self, row, gap):
        if row is None or row["volume"] <= 0 or np.isnan(row["open"]):
            return False, "no_data"
        if gap >= 0.097 or gap <= -0.097:
            return False, "limit_open"
        s = self.strategy
        if s == "S1":
            return (gap <= 0.05), "gap_filter"
        if s == "S2":
            return (0.0 <= gap <= 0.07), "gap_filter"
        if s == "S3":
            return (0.0 <= gap <= 0.05), "gap_filter"
        if s == "S4":
            return (gap <= 0.03), "gap_filter"
        if s == "S5":
            return (gap <= 0.055), "gap_filter"
        if s == "S6":
            return (gap <= 0.04), "gap_filter"
        if s == "S7":
            return (gap <= 0.03), "gap_filter"
        if s == "S8":
            return (-0.05 <= gap <= -0.01), "gap_filter"
        return False, "unknown"

    def hold_days_limit(self):
        return {"S1": 1, "S2": 5, "S3": 3, "S4": 5, "S5": 1, "S6": 20, "S7": 2, "S8": 1}[self.strategy]

    def stop_loss(self):
        return {"S1": None, "S2": -0.05, "S3": -0.07, "S4": -0.05, "S5": -0.07,
                "S6": None, "S7": -0.05, "S8": None}[self.strategy]

    def run(self):
        cash = CAPITAL
        positions = {}   # code -> dict
        equity = []
        trades = []
        daily_signals = defaultdict(list)
        for d, c in self.signals:
            daily_signals[d].append(c)
        pending_buy = {}  # code -> signal_date

        for today in self.dates:
            trow = self.by_date[today]
            mkt = self.daily.loc[today] if today in self.daily.index else None
            emo = mkt["emo_state"] if mkt is not None else "warm"
            trend = mkt["trend"] if mkt is not None else "down"

            # ---- 1) 卖：开盘执行（持仓到期/止损触发/均线破位/止盈） ----
            for code in list(positions.keys()):
                pos = positions[code]
                row = trow.loc[code] if code in trow.index else None
                if row is None or row["volume"] <= 0:
                    # 停牌：顺延持有
                    continue
                op = float(row["open"])
                gap = op / pos["entry_price_raw"] - 1.0
                hold = (today - pos["entry_date"]).days
                bd = (pd.Timestamp(today) - pd.Timestamp(pos["entry_date"])).days
                n_bar = pos["n_bar"]
                reason = None
                # 先判定是否触发卖出（使用昨日收盘信息或持有天数，绝不使用今日收盘）
                if pos["exit_pending"]:
                    reason = pos["exit_reason"]
                elif n_bar >= self.hold_days_limit():
                    reason = "hold_limit"
                elif self.stop_loss() is not None and gap <= self.stop_loss():
                    reason = "open_stop"
                elif self.strategy == "S6" and (gap >= 0.20):
                    reason = "take_profit20"
                elif self.strategy == "S7" and (gap >= 0.06):
                    reason = "take_profit6"
                if reason:
                    sell_px = op * (1 - SLIP)
                    amt = pos["shares"] * sell_px
                    fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
                    cash += amt - fee
                    pnl = (sell_px - pos["entry_price"]) * pos["shares"] - pos["entry_fee"] - fee
                    trades.append(dict(strategy=self.strategy, code=code,
                                       sig_date=pos["sig_date"].strftime("%Y-%m-%d"),
                                       buy_date=pos["entry_date"].strftime("%Y-%m-%d"),
                                       sell_date=today.strftime("%Y-%m-%d"),
                                       buy_px=round(pos["entry_price"], 4),
                                       sell_px=round(sell_px, 4),
                                       shares=pos["shares"], ret=pnl / pos["gross"],
                                       reason=reason, emo=pos["emo"], trend=pos["trend"],
                                       hold_bars=n_bar))
                    del positions[code]

            # ---- 2) 买：今日开盘执行昨日收盘信号；合格候选按固定种子随机抽取，避免方向性选择偏差 ----
            cand_codes = list(pending_buy)
            self.rng.shuffle(cand_codes)
            for code in cand_codes:
                if len(positions) >= MAX_POS:
                    break
                if code in positions:
                    continue
                row = trow.loc[code] if code in trow.index else None
                if row is None:
                    continue
                gap = float(row["open_gap"])
                if np.isnan(gap):
                    continue
                ok, _ = self.can_buy(row, gap)
                if not ok:
                    continue
                buy_px = float(row["open"]) * (1 + SLIP)
                last_eq = equity[-1][1] if equity else CAPITAL
                target = min(last_eq * 0.10, cash * 0.98)
                shares = int(target / (buy_px * LOT)) * LOT
                if shares < LOT and cash > buy_px * LOT * 1.015:
                    shares = LOT
                if shares < LOT:
                    continue
                gross = shares * buy_px
                fee = max(MIN_COMM, gross * COMM_RATE) + gross * SLIP
                if gross + fee > cash:
                    continue
                cash -= gross + fee
                positions[code] = dict(sig_date=pending_buy[code], entry_date=today,
                                       entry_price=buy_px, entry_price_raw=float(row["open"]),
                                       shares=shares, gross=gross, entry_fee=fee, n_bar=0,
                                       exit_pending=False, exit_reason=None,
                                       emo=emo, trend=trend)
            # ---- 3) 收盘后风控检查（仅用当日收盘信息，标记次日开盘卖出，无未来函数） ----
            mv = 0.0
            for code, pos in positions.items():
                row = trow.loc[code] if code in trow.index else None
                px = float(row["close"]) if row is not None else pos["entry_price_raw"]
                mv += pos["shares"] * px
                if row is None or row["volume"] <= 0:
                    continue
                if self.stop_loss() is not None and px / pos["entry_price_raw"] - 1.0 <= self.stop_loss():
                    pos["exit_pending"], pos["exit_reason"] = True, "stop"
                elif self.strategy in ("S4", "S6") and px < float(row["ma10"]):
                    pos["exit_pending"], pos["exit_reason"] = True, "break_ma10"
                elif self.strategy in ("S2", "S3") and (not bool(row["is_lu"])):
                    pos["exit_pending"], pos["exit_reason"] = True, "break_board"
                pos["n_bar"] += 1
            equity.append((today, cash + mv, cash, len(positions)))

            # ---- 4) 生成次日买入候选（T日收盘信号，全部保留，不做事前排序筛选） ----
            new_sig = daily_signals.get(today, [])
            pending_buy = {c: today for c in sorted(set(new_sig)) if c in trow.index}

        eq = pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"])
        tr = pd.DataFrame(trades)
        return eq, tr


def buy_ok(strategy, gap):
    if np.isnan(gap) or gap >= 0.097 or gap <= -0.097:
        return False
    limits = {"S1": (None, 0.05), "S2": (0.0, 0.07), "S3": (0.0, 0.05),
              "S4": (None, 0.03), "S5": (None, 0.055), "S6": (None, 0.04),
              "S7": (None, 0.03), "S8": (-0.05, -0.01)}
    lo, hi = limits[strategy]
    return (lo is None or gap >= lo) and (hi is None or gap <= hi)


def signal_level_eval(p, daily, strategy, signals):
    """全合格信号等权统计（无资金/持仓容量约束），按策略规则撮合，扣统一成本。"""
    groups = {}
    for code, g in p.groupby("code", sort=False):
        g = g.sort_values("date")
        groups[code] = dict(
            dates=g["date"].values, open=g["open"].values, close=g["close"].values,
            ma10=g["ma10"].values, is_lu=g["is_lu"].values.astype(bool),
            gap=g["open_gap"].values, vol=g["volume"].values,
            pos={d: i for i, d in enumerate(g["date"].values)})
    stop = {"S1": None, "S2": -0.05, "S3": -0.07, "S4": -0.05,
            "S5": -0.07, "S6": None, "S7": -0.05, "S8": None}[strategy]
    maxbar = {"S1": 1, "S2": 5, "S3": 3, "S4": 5, "S5": 1,
              "S6": 20, "S7": 2, "S8": 1}[strategy]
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
        if not buy_ok(strategy, gap):
            continue
        buy_raw = float(gd["open"][b])
        buy_px = buy_raw * (1 + SLIP)
        sell_idx, reason = None, None
        if strategy in ("S1", "S5", "S8"):
            sell_idx = b + 1
            reason = "hold_limit"
        else:
            for k in range(b + 1, min(n, b + maxbar + 1)):
                prev_close = float(gd["close"][k - 1])
                prev_ma10 = float(gd["ma10"][k - 1])
                op = float(gd["open"][k])
                if stop is not None and prev_close / buy_raw - 1.0 <= stop:
                    sell_idx, reason = k, "stop"
                    break
                if strategy == "S7" and op / buy_raw - 1.0 >= 0.06:
                    sell_idx, reason = k, "take_profit6"
                    break
                if strategy in ("S4", "S6") and not np.isnan(prev_ma10) and prev_close < prev_ma10:
                    sell_idx, reason = k, "break_ma10"
                    break
                if strategy == "S4" and prev_close / buy_raw - 1.0 >= 0.08:
                    sell_idx, reason = k, "take_profit8"
                    break
                if strategy == "S6" and op / buy_raw - 1.0 >= 0.20:
                    sell_idx, reason = k, "take_profit20"
                    break
                if strategy in ("S2", "S3") and (not gd["is_lu"][k - 1]):
                    sell_idx, reason = k, "break_board"
                    break
                sell_idx, reason = k, "hold_limit"
        if sell_idx is None or sell_idx >= n or gd["vol"][sell_idx] <= 0:
            continue
        sell_px = float(gd["open"][sell_idx]) * (1 - SLIP)
        gross_buy = nom * (1 + SLIP)
        gross_sell = nom * (sell_px / buy_px) * (1 - SLIP)
        fee = max(MIN_COMM, gross_buy * COMM_RATE) + gross_buy * SLIP + \
              max(MIN_COMM, gross_sell * COMM_RATE) + gross_sell * SLIP + gross_sell * STAMP
        ret = (gross_sell - gross_buy - fee) / gross_buy
        mkt = daily.loc[sig_date] if sig_date in daily.index else None
        rows.append(dict(strategy=strategy, code=code, sig_date=sig_date,
                         buy_date=gd["dates"][b], sell_date=gd["dates"][sell_idx],
                         ret=ret, reason=reason, hold_bars=sell_idx - b,
                         emo=mkt["emo_state"] if mkt is not None else "warm",
                         trend=mkt["trend"] if mkt is not None else "down",
                         year=sig_date.year))
    return pd.DataFrame(rows)


def metrics(eq, tr):
    eq["ret"] = eq["equity"].pct_change().fillna(0.0)
    total = eq["equity"].iloc[-1] / CAPITAL - 1.0
    years = (eq["date"].iloc[-1] - eq["date"].iloc[0]).days / 365.25
    ann = (1 + total) ** (1 / years) - 1 if total > -1 else -1.0
    dd = eq["equity"] / eq["equity"].cummax() - 1.0
    mdd = dd.min()
    sharpe = eq["ret"].mean() / eq["ret"].std() * np.sqrt(252) if eq["ret"].std() > 0 else 0.0
    ymean = eq.set_index("date")["ret"].resample("YE").apply(lambda s: (1 + s).prod() - 1)
    mpos = (ymean > 0).mean() if len(ymean) else 0.0
    out = dict(total_return=total, ann_return=ann, max_drawdown=mdd, sharpe=sharpe,
               years=years, positive_year_ratio=mpos, year_returns={k.strftime("%Y"): round(v, 4) for k, v in ymean.items()},
               final_equity=eq["equity"].iloc[-1])
    if len(tr):
        out.update(trades=len(tr), win_rate=(tr["ret"] > 0).mean(),
                   avg_ret=tr["ret"].mean(), median_ret=tr["ret"].median(),
                   profit_factor=tr.loc[tr["ret"] > 0, "ret"].sum() / max(1e-9, -tr.loc[tr["ret"] < 0, "ret"].sum()),
                   avg_hold_bars=tr["hold_bars"].mean(),
                   trades_per_year=len(tr) / years,
                   best_trade=tr["ret"].max(), worst_trade=tr["ret"].min())
    else:
        out.update(trades=0, win_rate=np.nan, avg_ret=np.nan, median_ret=np.nan,
                   profit_factor=np.nan, avg_hold_bars=np.nan, trades_per_year=0)
    return out


def main():
    t0 = time.time()
    panel = load_panel()
    p = build_features(panel)
    daily = build_market(p)
    sigs = gen_signals(p)
    label = {
        "S1": "首板隔日兑现(佛山/成都/北京炒家/上塘路)",
        "S2": "二板接力(赵老哥/小鳄鱼/陈小群/作手新一)",
        "S3": "高位情绪接力(欢乐海岸/孙哥/一瞬流光)",
        "S4": "龙头分歧低吸(乔帮主/炒股养家)",
        "S5": "首阴反包(著名刺客/陈小群/消闲派)",
        "S6": "趋势容量中军(章盟主/方新侠/余哥/长线派)",
        "S7": "超跌放量反核(佛山撬板/成都系)",
        "S8": "首板低开弱转强(安贞门/量化打板)",
    }
    all_summary, all_sig_summary, all_sig_trades = [], [], []
    for s in sorted(sigs.keys()):
        # A) 信号级全样本等权统计（主对比口径）
        st = signal_level_eval(p, daily, s, sigs[s])
        st.to_csv(OUT / f"signal_trades_{s}.csv", index=False, encoding="utf-8-sig")
        all_sig_trades.append(st)
        sm1 = dict(strategy=s, label=label[s], raw_signals=len(sigs[s]),
                   qualified_signals=len(st),
                   avg_ret=st["ret"].mean() if len(st) else np.nan,
                   median_ret=st["ret"].median() if len(st) else np.nan,
                   win_rate=(st["ret"] > 0).mean() if len(st) else np.nan,
                   profit_factor=st.loc[st["ret"] > 0, "ret"].sum() / max(1e-9, -st.loc[st["ret"] < 0, "ret"].sum()) if len(st) else np.nan,
                   avg_hold_bars=st["hold_bars"].mean() if len(st) else np.nan,
                   trades_per_year=len(st) / 5.98,
                   std_ret=st["ret"].std() if len(st) else np.nan,
                   t_stat=st["ret"].mean() / (st["ret"].std() / np.sqrt(len(st))) if len(st) > 1 else np.nan)
        sm1["positive_year_ratio"] = (st.groupby("year")["ret"].mean() > 0).mean() if len(st) else np.nan
        all_sig_summary.append(sm1)
        # B) 组合净值口径（10%仓位，10只持仓）
        sim = Sim(p, daily, s, sigs[s])
        eq, tr = sim.run()
        m = metrics(eq, tr)
        m["strategy"] = s
        m["label"] = label[s]
        m["signals"] = len(sigs[s])
        all_summary.append(m)
        if len(tr):
            tr.to_csv(OUT / f"trades_{s}.csv", index=False, encoding="utf-8-sig")
        eq.to_csv(OUT / f"equity_{s}.csv", index=False, encoding="utf-8-sig")
        print(f"[{s}] sig_n={len(st):6d} avg={sm1['avg_ret']:+.3%} win={sm1['win_rate']:.1%} "
              f"t={sm1['t_stat']:+.2f} | port total={m['total_return']:+.2%} "
              f"mdd={m['max_drawdown']:.2%} trades={m['trades']}", flush=True)
    pd.DataFrame(all_summary).to_csv(OUT / "strategy_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(all_sig_summary).to_csv(OUT / "signal_summary.csv", index=False, encoding="utf-8-sig")
    sig_all = pd.concat(all_sig_trades, ignore_index=True)
    sig_all.to_csv(OUT / "all_signal_trades.csv", index=False, encoding="utf-8-sig")
    for col, fname in [("emo", "layer_emo.csv"), ("trend", "layer_trend.csv"), ("year", "layer_year.csv")]:
        sig_all.groupby(["strategy", col]).agg(
            n=("ret", "size"), avg_ret=("ret", "mean"),
            win_rate=("ret", lambda s: (s > 0).mean())
        ).reset_index().to_csv(OUT / fname, index=False, encoding="utf-8-sig")
    daily.to_csv(OUT / "market_sentiment.csv", encoding="utf-8-sig")
    with open(OUT / "summary.json", "w", encoding="utf-8") as f:
        json.dump(all_summary, f, ensure_ascii=False, indent=2, default=str)
    with open(OUT / "signal_summary.json", "w", encoding="utf-8") as f:
        json.dump(all_sig_summary, f, ensure_ascii=False, indent=2, default=str)
    print(f"[done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()

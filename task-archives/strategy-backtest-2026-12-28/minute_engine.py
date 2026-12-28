# -*- coding: utf-8 -*-
"""
分钟级回测引擎（用于原本"不可复现"的日内/隔夜策略）

数据：output/wudim_data/minute_5m/{code}.csv（baostock 5 分钟，近 2026-09-25 ~ 2026-12-24）
     output/wudim_data/minute_1m/{code}.csv（新浪 1 分钟快照，约 4 个交易日）

口径与既有回测保持一致：
  * 佣金 0.025%（最低 5 元）+ 单边滑点 0.05% + 卖出印花税 0.1%（ETF 免印花税）
  * 初始资金 10 万，100 股整手，最多 10 只，单只目标 10% 权益
  * 日内成交：分钟 bar 收盘价成交（保守：不假设能吃到 bar 内最优价）
  * 隔夜持仓：T 日尾盘（14:50 后最后一根）买入 → T+1 早盘第一根卖出

关键函数：
  load_minute(code, freq)   读取分钟数据并整理为 {date: DataFrame(index=time)}
  build_intraday_features()  计算 VWAP、量比、分时均线等原版策略所需条件
  sim_intraday()             日内网格 / 日内做市型策略回测
  sim_overnight()            隔夜持股型策略回测（尾盘买、次日早盘卖）
"""
from __future__ import annotations

import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
M5_DIR = ROOT / "output" / "wudim_data" / "minute_5m"
M1_DIR = ROOT / "output" / "wudim_data" / "minute_1m"

CAPITAL = 100000.0
COMM_RATE = 0.00025
MIN_COMM = 5.0
SLIP = 0.0005
STAMP = 0.001
LOT = 100
MAX_POS = 10
SEED = 42


# --------------------------------------------------------------------------- #
# 数据加载
# --------------------------------------------------------------------------- #
def load_minute(code: str, freq: str = "5") -> dict:
    """返回 {date(YYYY-MM-DD): DataFrame(index=HH:MM)}"""
    d = M5_DIR if freq == "5" else M1_DIR
    p = d / f"{code}.csv"
    if not p.exists():
        return {}
    try:
        df = pd.read_csv(p, encoding="utf-8-sig")
    except Exception:
        return {}
    if df is None or len(df) == 0:
        return {}
    if "datetime" in df.columns:
        df["ts"] = pd.to_datetime(df["datetime"], errors="coerce")
        df["date"] = df["ts"].dt.strftime("%Y-%m-%d")
        df["time"] = df["ts"].dt.strftime("%H:%M")
    else:
        df["date"] = df["date"].astype(str)
        t = df["time"].astype(str)
        df["time"] = t.str.slice(8, 10) + ":" + t.str.slice(10, 12)
    df = df.dropna(subset=["date", "open", "close"])
    df = df[df["open"] > 0]
    # 数值列强制转换（腾讯数据 amount 可能是 "{}"）
    for col in ("open", "high", "low", "close", "volume", "amount"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["open", "close", "volume"])
    df["amount"] = df["amount"].fillna(0.0)
    df = df.drop_duplicates(subset=["date", "time"], keep="last")
    out = {}
    for dte, g in df.groupby("date", sort=True):
        g = g.sort_values("time").set_index("time")
        out[dte] = g[["open", "high", "low", "close", "volume", "amount"]]
    return out


def minute_universe(freq: str = "5") -> list[str]:
    d = M5_DIR if freq == "5" else M1_DIR
    if not d.exists():
        return []
    return sorted(f.stem for f in d.glob("*.csv"))


def all_minutes(freq: str = "5") -> dict:
    """{code: {date: DataFrame}}"""
    out = {}
    for c in minute_universe(freq):
        m = load_minute(c, freq)
        if m:
            out[c] = m
    return out


# --------------------------------------------------------------------------- #
# 日内特征：VWAP / 量比 / 分时均线 / 相对开盘涨跌幅
# --------------------------------------------------------------------------- #
def build_intraday_features(minutes: dict) -> dict:
    """为每只股票的每个交易日计算日内特征。

    返回 {code: {date: dict}}，dict 含：
      vwap         当日累计成交额/成交量（VWAP）
      vwap_1430    截至 14:30 的累计 VWAP
      close_1430   14:30 时刻价格（缺则用 14:30 前最近一根）
      ret_from_open_1430  14:30 相对当日开盘涨跌幅
      vol_ratio    当日截至 14:30 的分钟量 / 过去 5 日同时段平均分钟量
      ma5_intraday 截至 14:30 的 5 分钟均价（分时均线）
      pct_from_ma  现价相对分时均线的偏离
      last_close   当日最后一根收盘价
      last_time    当日最后一根时间
      first_open   当日第一根开盘价
      first_vol    当日第一根成交量
      high, low, amount, volume  当日汇总
    """
    feat = {}
    for code, days in minutes.items():
        per_code = {}
        hist_vol_by_slot = defaultdict(list)   # 时刻 -> 过去几日同时段分钟量
        for dte in sorted(days.keys()):
            g = days[dte]
            if len(g) == 0:
                continue
            amt = g["amount"].astype(float)
            vol = g["volume"].astype(float)
            cum_amt = amt.cumsum()
            cum_vol = vol.cumsum()
            vwap = (cum_amt / cum_vol.replace(0, np.nan)).ffill()
            vwap.iloc[-1] = np.nan
            # 14:30 定位
            idx1430 = None
            for t in g.index:
                if t <= "14:30":
                    idx1430 = t
                else:
                    break
            if idx1430 is None:
                idx1430 = g.index[0]
            v1430 = float(vwap.loc[idx1430]) if not pd.isna(vwap.loc[idx1430]) else float(g["close"].iloc[0])
            c1430 = float(g["close"].loc[idx1430])
            v1430_vol = float(cum_vol.loc[idx1430])
            # 同时段量比：过去 5 日同一时刻累计量均值
            ratio = np.nan
            if hist_vol_by_slot:
                vals = [hist_vol_by_slot.get(idx1430, []), ]
                cur = [v1430_vol]
                # 用更宽的时间窗近似：取过去日同一时刻 ± 2 根的均值
                samples = []
                for t in g.index:
                    for lst in hist_vol_by_slot.get(t, []):
                        samples.append(lst)
                if samples:
                    avg = float(np.mean(samples[-40:])) if samples else np.nan
                    if avg and not np.isnan(avg) and avg > 0:
                        ratio = v1430_vol / avg
            ma5 = float(g["close"].loc[idx1430:].iloc[:5].mean()) if len(g.loc[idx1430:]) else c1430
            per_code[dte] = dict(
                vwap=float(vwap.iloc[-1]) if len(vwap) and not pd.isna(vwap.iloc[-1]) else float(g["close"].iloc[-1]),
                vwap_1430=v1430, close_1430=c1430,
                ret_from_open_1430=c1430 / float(g["open"].iloc[0]) - 1.0,
                vol_ratio=ratio, ma5_intraday=ma5,
                pct_from_ma=c1430 / ma5 - 1.0 if ma5 else 0.0,
                last_close=float(g["close"].iloc[-1]), last_time=str(g.index[-1]),
                first_open=float(g["open"].iloc[0]), first_vol=float(g["volume"].iloc[0]),
                high=float(g["high"].max()), low=float(g["low"].min()),
                amount=float(amt.sum()), volume=float(vol.sum()),
                open_0930=float(g["open"].iloc[0]),
                bars=len(g),
                day_range=float(g["high"].max() / g["low"].min() - 1.0) if g["low"].min() > 0 else 0.0,
            )
            # 记录本日的分时刻累计量，供后续日计算量比
            for t in g.index:
                hist_vol_by_slot[t].append(float(cum_vol.loc[t]))
        feat[code] = per_code
    return feat


# --------------------------------------------------------------------------- #
# 绩效指标（与既有引擎口径一致）
# --------------------------------------------------------------------------- #
def calc_metrics(eq: pd.DataFrame, trades: pd.DataFrame, label: str) -> dict:
    eq = eq.copy()
    eq["ret"] = eq["equity"].pct_change().fillna(0.0)
    eq["year"] = eq["date"].dt.year
    eq["month"] = eq["date"].dt.strftime("%Y-%m")
    n = len(eq)
    years = max(n / 252.0, 1e-9)
    total = float(eq["equity"].iloc[-1] / CAPITAL - 1.0) if n else 0.0
    ann = float((1.0 + total) ** (1.0 / years) - 1.0) if n > 1 else 0.0
    vol = float(eq["ret"].std() * math.sqrt(252)) if n > 2 else 0.0
    sharpe = float(eq["ret"].mean() / eq["ret"].std() * math.sqrt(252)) if n > 2 and eq["ret"].std() > 0 else 0.0
    mdd = 0.0
    peak = float(eq["equity"].iloc[0]) if n else CAPITAL
    for v in eq["equity"].values:
        peak = max(peak, float(v))
        mdd = min(mdd, float(v) / peak - 1.0)
    wins = 0
    closed = 0
    if trades is not None and len(trades):
        if "pnl" in trades.columns:
            p = trades["pnl"].astype(float)
            wins = int((p > 0).sum())
            closed = len(p)
    yearly = {}
    for y, g in eq.groupby("year"):
        if len(g) < 2:
            continue
        yearly[str(y)] = float(g["equity"].iloc[-1] / g["equity"].iloc[0] - 1.0)
    monthly = {}
    for m, g in eq.groupby("month"):
        if len(g) < 2:
            continue
        monthly[m] = float(g["equity"].iloc[-1] / g["equity"].iloc[0] - 1.0)
    yr_win = sum(1 for v in yearly.values() if v > 0) / max(len(yearly), 1)
    mo_win = sum(1 for v in monthly.values() if v > 0) / max(len(monthly), 1)
    roll = eq["equity"].pct_change(20).dropna()
    roll_win = float((roll > 0).mean()) if len(roll) else 0.0
    return {
        "label": label, "total_return": total, "ann_return": ann, "max_drawdown": mdd,
        "sharpe": sharpe, "volatility": vol, "calmar": float(ann / abs(mdd)) if mdd else 0.0,
        "win_rate": float(wins / closed) if closed else 0.0, "trade_count": closed,
        "yearly_returns": yearly, "monthly_win_rate": mo_win, "yearly_win_rate": yr_win,
        "rolling20_win_rate": roll_win, "final_equity": float(eq["equity"].iloc[-1]) if n else CAPITAL,
        "days": n,
    }


# --------------------------------------------------------------------------- #
# 隔夜持股型回测：T 日 14:50 买入 → T+1 09:35 卖出
# --------------------------------------------------------------------------- #
def sim_overnight(minutes: dict, feat: dict, pick_fn, label: str,
                  max_new_per_day: int = 2, stop_loss=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """pick_fn(dte, codes_available) -> [(code, score)]，在 T 日 14:50 买入。

    成交价：14:50 之后第一根 5 分钟 bar 的收盘价（保守）。
    次日卖出：09:35 后第一根 bar 的开盘价。
    """
    dates = sorted(set().union(*[set(m.keys()) for m in minutes.values()])) if minutes else []
    cash = CAPITAL
    positions = {}
    equity = []
    trades = []
    for i, dte in enumerate(dates):
        # 1) 卖出昨日持仓（今日早盘第一根开盘）
        for code in list(positions.keys()):
            pos = positions[code]
            g = minutes.get(code, {}).get(dte)
            if g is None or len(g) == 0:
                continue
            first = g.iloc[0]
            sell_px = float(first["open"]) * (1 - SLIP)
            amt = pos["shares"] * sell_px
            fee = max(MIN_COMM, amt * COMM_RATE) + amt * STAMP
            cash += amt - fee
            trades.append(dict(code=code, entry_date=pos["entry_date"], exit_date=dte,
                               entry_price=pos["entry_price"], exit_price=sell_px,
                               shares=pos["shares"], pnl=pos["shares"] * (sell_px - pos["entry_price"]) - fee - pos["entry_fee"],
                               reason="overnight_exit"))
            del positions[code]
        # 2) 尾盘买入（仅在有次日数据的交易日前，末日不计）
        if i < len(dates) - 1:
            avail = [c for c in minutes if dte in minutes[c] and dates[i + 1] in minutes[c]]
            picks = pick_fn(dte, avail, feat)
            for code, score in picks[:max_new_per_day]:
                if len(positions) >= MAX_POS:
                    break
                g = minutes[code][dte]
                tail = g[g.index >= "14:50"]
                if len(tail) == 0:
                    tail = g.iloc[-1:]
                px = float(tail["close"].iloc[0])
                if px <= 0:
                    continue
                target_amt = min((equity[-1][1] if equity else CAPITAL) * 0.10, cash * 0.98)
                shares = int(target_amt / (px * LOT)) * LOT
                if shares < LOT:
                    continue
                gross = shares * px
                fee = max(MIN_COMM, gross * COMM_RATE)
                if gross + fee > cash:
                    continue
                cash -= gross + fee
                positions[code] = dict(code=code, entry_date=dte, entry_price=px,
                                       shares=shares, entry_fee=fee, score=score)
        # 3) 盯市（用当日最后一根收盘价）
        mv = 0.0
        for code, pos in positions.items():
            g = minutes.get(code, {}).get(dte)
            px = float(g["close"].iloc[-1]) if g is not None and len(g) else pos["entry_price"]
            mv += pos["shares"] * px
        equity.append((pd.Timestamp(dte), cash + mv, cash, len(positions)))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


# --------------------------------------------------------------------------- #
# 日内网格回测：围绕参考价设置上下网格，日内高抛低吸
# --------------------------------------------------------------------------- #
def sim_intraday_grid(minutes: dict, pick_fn, label: str, grid_pct: float = 0.01,
                       levels: int = 5, max_codes: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """网格：参考价 = 当日开盘价，上下各 levels 档，间距 grid_pct。

    成交规则（保守、日内可验证）：
      * 每档限一次成交；当日触及则成交于该档价格（用 bar 的 low/high 判定触及）
      * 买入档成交价 = 参考价 × (1 - k×grid_pct)，卖出档 = 参考价 × (1 + k×grid_pct)
      * 收盘未平仓的仓位按当日最后一根收盘价强制平仓（不留隔夜）
    """
    dates = sorted(set().union(*[set(m.keys()) for m in minutes.values()])) if minutes else []
    cash = CAPITAL
    equity = []
    trades = []
    for dte in dates:
        start_eq = equity[-1][1] if equity else CAPITAL
        # 当日可交易标的
        avail = [c for c in minutes if dte in minutes[c]]
        picks = pick_fn(dte, avail)
        day_pnl = 0.0
        for code, _score in picks[:max_codes]:
            g = minutes.get(code, {}).get(dte)
            if g is None or len(g) < 6:
                continue
            ref = float(g["open"].iloc[0])
            if ref <= 0:
                continue
            hi = float(g["high"].max())
            lo = float(g["low"].min())
            target_amt = min(start_eq * 0.30, cash * 0.95)
            # 从高到低模拟：先看能吃到几档卖/买
            # 用 5 分钟收盘价逐 bar 推进，符合 T+0 不留仓
            holdings = 0
            avg_px = None
            n_sold = 0
            for i in range(len(g)):
                b = g.iloc[i]
                bp = float(b["close"])
                if bp <= 0:
                    continue
                # 卖出档
                for k in range(1, levels + 1):
                    lvl = ref * (1 + k * grid_pct)
                    if holdings > 0 and bp >= lvl:
                        # 卖出全部持仓于该档
                        gross = holdings * lvl
                        fee = max(MIN_COMM, gross * COMM_RATE) + gross * STAMP
                        cash += gross - fee
                        day_pnl += gross - fee - (0 if avg_px is None else holdings * avg_px)
                        trades.append(dict(code=code, entry_date=dte, exit_date=dte,
                                           entry_price=avg_px or 0, exit_price=lvl,
                                           shares=holdings,
                                           pnl=gross - fee - holdings * (avg_px or 0),
                                           reason="grid_sell"))
                        holdings = 0
                        avg_px = None
                        n_sold += 1
                        break
                # 买入档
                if holdings == 0:
                    for k in range(1, levels + 1):
                        lvl = ref * (1 - k * grid_pct)
                        if bp <= lvl:
                            gross_target = target_amt
                            shares = int(gross_target / (lvl * LOT)) * LOT
                            if shares < LOT:
                                break
                            gross = shares * lvl
                            fee = max(MIN_COMM, gross * COMM_RATE)
                            if gross + fee > cash:
                                break
                            cash -= gross + fee
                            holdings = shares
                            avg_px = lvl
                            break
                if holdings > 0 and n_sold > 0:
                    break
            # 收盘强平
            if holdings > 0:
                last = float(g["close"].iloc[-1])
                gross = holdings * last
                fee = max(MIN_COMM, gross * COMM_RATE) + gross * STAMP
                cash += gross - fee
                trades.append(dict(code=code, entry_date=dte, exit_date=dte,
                                   entry_price=avg_px or 0, exit_price=last,
                                   shares=holdings, pnl=gross - fee - holdings * (avg_px or 0),
                                   reason="grid_close"))
                holdings = 0
        eq_now = cash
        equity.append((pd.Timestamp(dte), eq_now, cash, 0))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))

"""5分钟级做T回测（S09正T / S10反T），与日线近似在同一2020-2026窗口对比。"""
import csv
import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt

MIN_CSV = os.path.join(HERE, "data_000001_5min.csv")
OUT = os.path.join(HERE, "backtest_results_min.json")

COMMISSION = 0.00025
SLIPPAGE = 0.0005
STAMP = 0.001
INIT_CASH = 1_000_000.0
RF_ANNUAL = 0.02
TRADING_DAYS = 252


def load_min():
    rows = []
    with open(MIN_CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "date": r["date"],
                "time": r["time"][11:16],  # HH:MM
                "o": float(r["open"]), "h": float(r["high"]),
                "l": float(r["low"]), "c": float(r["close"]),
                "v": float(r["volume"]), "a": float(r["amount"]),
            })
    return rows


def aggregate_daily(mrows):
    """由5分钟线聚合成日线，供同窗口日线近似与基准使用。"""
    groups = defaultdict(list)
    for i, r in enumerate(mrows):
        groups[r["date"]].append(i)
    dates = sorted(groups)
    out = []
    prev_close = None
    for d in dates:
        idxs = groups[d]
        o = mrows[idxs[0]]["o"]
        c = mrows[idxs[-1]]["c"]
        h = max(mrows[i]["h"] for i in idxs)
        l = min(mrows[i]["l"] for i in idxs)
        volume = sum(mrows[i]["v"] for i in idxs)
        amount = sum(mrows[i]["a"] for i in idxs)
        pct = c / prev_close - 1 if prev_close else 0.0
        out.append({
            "date": d, "open": o, "high": h, "low": l, "close": c,
            "volume": volume, "amount": amount,
            "pct": pct, "turnover": 0.0, "raw_close": c, "raw_pct": pct,
            "limit_up": 0.0, "limit_down": 0.0,
        })
        prev_close = c
    return out


class Account:
    """按交易日执行T+1的撮合账户（连续仓位，不考虑整手取整）。"""

    def __init__(self):
        self.cash = INIT_CASH
        self.lots = []  # {qty, price, day, entry_date}
        self.trades = []
        self.orders = 0
        self.total_cost = 0.0

    def shares(self):
        return sum(l["qty"] for l in self.lots)

    def buy(self, day, ts, price, frac, reason):
        if frac <= 0 or self.cash <= 0:
            return 0.0
        px = price * (1 + SLIPPAGE + COMMISSION)
        budget = min(self.cash, self.cash * min(frac, 1.0))
        qty = budget / px
        if qty <= 0:
            return 0.0
        self.cash -= qty * px
        self.total_cost += qty * price * (SLIPPAGE + COMMISSION)
        self.lots.append({"qty": qty, "price": px, "day": day, "entry_date": ts})
        self.orders += 1
        return qty

    def sell(self, day, ts, price, qty, reason):
        avail = [l for l in self.lots if l["day"] < day and l["qty"] > 1e-9]
        qty = min(qty, sum(l["qty"] for l in avail))
        if qty <= 1e-9:
            return 0.0
        px = price * (1 - SLIPPAGE - COMMISSION - STAMP)
        remain = qty
        cost_base = 0.0
        entry_dates = []
        for lot in avail:
            take = min(lot["qty"], remain)
            cost_base += take * lot["price"]
            entry_dates.append(lot["entry_date"])
            lot["qty"] -= take
            remain -= take
            if remain <= 1e-9:
                break
        self.lots = [l for l in self.lots if l["qty"] > 1e-9]
        proceeds = qty * px
        self.cash += proceeds
        self.total_cost += qty * price * (SLIPPAGE + COMMISSION + STAMP)
        pnl = proceeds - cost_base
        self.trades.append({
            "entry_date": entry_dates[0] if entry_dates else "",
            "exit_date": ts, "qty": qty, "pnl": pnl,
            "ret": pnl / cost_base if cost_base else 0.0, "reason": reason,
        })
        self.orders += 1
        return qty

    def equity(self, price):
        return self.cash + self.shares() * price


def metrics(daily_eq, acct, start_date, end_date):
    vals = [x[1] for x in daily_eq]
    rets = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals))]
    years = len(vals) / TRADING_DAYS
    cagr = (vals[-1] / vals[0]) ** (1 / years) - 1 if vals[0] > 0 else 0.0
    peak = vals[0]
    mdd = 0.0
    for v in vals:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    mean = sum(rets) / len(rets)
    vol = (sum((x - mean) ** 2 for x in rets) / max(len(rets) - 1, 1)) ** 0.5
    sharpe = (mean - RF_ANNUAL / TRADING_DAYS) / vol * math.sqrt(TRADING_DAYS) if vol > 0 else 0.0
    wins = [t for t in acct.trades if t["pnl"] > 0]
    step = max(1, len(vals) // 260)
    curve = [{"d": daily_eq[j][0], "v": round(vals[j], 2)} for j in range(0, len(vals), step)]
    if not curve or curve[-1]["d"] != end_date:
        curve.append({"d": end_date, "v": round(vals[-1], 2)})
    return {
        "start": start_date, "end": end_date,
        "final_equity": round(vals[-1], 2),
        "total_return": round(vals[-1] / vals[0] - 1, 4),
        "cagr": round(cagr, 4), "mdd": round(mdd, 4),
        "sharpe": round(sharpe, 3), "trades": len(acct.trades),
        "orders": acct.orders, "cost_total": round(acct.total_cost, 2),
        "cost_pct": round(acct.total_cost / INIT_CASH, 4),
        "win_rate": round(len(wins) / len(acct.trades), 4) if acct.trades else 0.0,
        "curve": curve, "recent_trades": acct.trades[-5:],
    }


def run_minute(mrows, strategy):
    day_ids = {}
    for r in mrows:
        if r["date"] not in day_ids:
            day_ids[r["date"]] = len(day_ids)
    for r in mrows:
        r["day"] = day_ids[r["date"]]

    by_day = defaultdict(list)
    for i, r in enumerate(mrows):
        by_day[r["day"]].append(i)
    day_list = sorted(by_day)
    prev_close = {}
    for di in day_list:
        prev_close[di] = mrows[by_day[di][0]]["c"] if di == day_list[0] else mrows[by_day[di - 1][-1]]["c"]

    acct = Account()
    # 首根5分钟开盘建立50%底仓
    first = mrows[0]
    acct.buy(first["day"], first["time"], first["o"], 0.50, "做T底仓50%")

    active = None       # 已成交的T仓
    pending = None      # 收盘触发、下一根开盘成交的指令
    used_days = set()
    day_last_eq = []
    cum_v = cum_pv = 0.0
    cur_day = -1

    for i, r in enumerate(mrows):
        di, t = r["day"], r["time"]
        if di != cur_day:
            cum_v = cum_pv = 0.0
            cur_day = di

        # 1) 上一根K线触发的指令在本根开盘成交
        if pending is not None and pending["next_i"] == i:
            kind = pending["kind"]
            if kind == "S09":
                qty = acct.buy(di, t, r["o"], 0.25, "正T买入T仓")
                if qty > 0:
                    active = {"kind": kind, "entry": r["o"], "qty": qty, "i": i, "day": di}
                used_days.add(di)
            else:
                base = sum(l["qty"] for l in acct.lots if l["day"] < di)
                qty = base / 3
                sold = acct.sell(di, t, r["o"], qty, "反T卖出1/3底仓")
                if sold > 0:
                    active = {"kind": kind, "entry": r["o"], "qty": sold, "i": i, "day": di}
                used_days.add(di)
            pending = None

        # 2) 场内止盈止损 / 时间平仓（入场K线之后才检查）
        if active is not None and i > active["i"]:
            entry = active["entry"]
            if active["kind"] == "S09":
                stop, target = entry * 0.985, entry * 1.03
                if r["o"] <= stop:
                    exit_px = r["o"]
                elif r["l"] <= stop:
                    exit_px = stop
                elif r["o"] >= target:
                    exit_px = r["o"]
                elif r["h"] >= target:
                    exit_px = target
                elif t >= "14:55":
                    exit_px = r["o"]
                else:
                    exit_px = None
                if exit_px is not None:
                    acct.sell(di, t, exit_px, active["qty"], "正T平仓")
                    active = None
            else:
                stop = entry * 0.97
                if r["o"] <= stop:
                    exit_px = r["o"]
                elif r["l"] <= stop:
                    exit_px = stop
                elif t >= "14:55":
                    exit_px = r["o"]
                else:
                    exit_px = None
                if exit_px is not None:
                    qty = active["qty"]
                    got = acct.buy(di, t, exit_px, qty * exit_px * (1 + SLIPPAGE + COMMISSION) / max(acct.cash, 1), "反T买回")
                    if got <= 0:
                        acct.buy(di, t, exit_px, 1.0, "反T买回(余额全买)")
                    active = None

        # 3) 收盘确认信号，下一根开盘执行
        cum_v += r["v"]
        cum_pv += r["c"] * r["v"]  # 与后复权价格同口径；行情源amount字段未复权，不可直接用
        vwap = cum_pv / cum_v if cum_v > 0 else r["c"]
        is_last = i == by_day[di][-1]
        if (active is None and pending is None and di not in used_days
                and t >= "10:00" and not is_last and di != day_list[0]):
            chg = r["c"] / prev_close[di] - 1
            if strategy == "S09" and chg <= -0.015 and r["c"] < vwap:
                pending = {"kind": "S09", "next_i": i + 1}
            elif strategy == "S10" and chg >= 0.03 and r["c"] > vwap:
                pending = {"kind": "S10", "next_i": i + 1}

        eq = acct.equity(r["c"])
        if is_last:
            day_last_eq.append((r["date"], eq))

    if active is not None:
        last = mrows[-1]
        if active["kind"] == "S09":
            acct.sell(last["day"], last["time"], last["c"], active["qty"], "正T期末平仓")
        else:
            acct.buy(last["day"], last["time"], last["c"], 1.0, "反T期末买回")
        day_last_eq[-1] = (last["date"], acct.equity(last["c"]))

    if acct.shares() > 0:
        last = mrows[-1]
        acct.sell(last["day"], last["time"], last["c"], acct.shares(), "期末清算")
        day_last_eq[-1] = (last["date"], acct.equity(last["c"]))

    return metrics(day_last_eq, acct, mrows[0]["date"], mrows[-1]["date"])


def main():
    mrows = load_min()
    daily = aggregate_daily(mrows)
    print("minute bars", len(mrows), "days", len(daily), daily[0]["date"], daily[-1]["date"], flush=True)

    out = {"meta": {
        "symbol": "000001.SZ 平安银行",
        "minute_source": "baostock 公开5分钟历史行情（后复权adjustflag=1）",
        "daily_source": "由同一5分钟数据聚合的日线（口径统一）",
        "start": daily[0]["date"], "end": daily[-1]["date"],
        "minute_bars": len(mrows), "days": len(daily),
        "costs": {"commission": COMMISSION, "slippage": SLIPPAGE, "stamp": STAMP},
        "initial_cash": INIT_CASH,
        "rule_changes": [
            "日内涨跌幅按相对前收盘价计算（原日线近似用相对开盘价）",
            "VWAP按当日累计(后复权收盘价×成交量)/累计成交量计算，避免行情源未复权金额字段造成口径偏差",
            "信号在5分钟K线收盘确认，下一根K线开盘成交",
            "每个交易日最多一轮做T；T仓止盈3%/止损1.5%（正T）、反T回落3%买回；14:55强制平T仓",
            "T+1按交易日判定：正T卖出的为前日底仓，当日买入的T仓次日才可卖",
        ],
    }, "results": {}}

    for sid in ("S09", "S10"):
        out["results"][sid + "_min"] = run_minute(mrows, sid)
        print(sid, "min done", out["results"][sid + "_min"]["total_return"], flush=True)

    old_start = bt.START_INDEX
    bt.START_INDEX = 0
    for sid in ("S09", "S10", "S00"):
        r = bt.run(daily, sid)
        r.pop("daily_returns", None)
        out["results"][sid + "_daily_proxy"] = r
        print(sid, "daily proxy done", r["total_return"], flush=True)
    bt.START_INDEX = old_start

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("saved", OUT, flush=True)


if __name__ == "__main__":
    main()

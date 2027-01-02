# -*- coding: utf-8 -*-
"""单标的逐日撮合模拟器（信号日收盘→次日开盘成交；止损/止盈/移动止损盘中触价成交）。"""
import numpy as np


def sim_asset(o, h, l, c, dates, entry_sig, spec=None, cb=0.0, cs=0.0, ma=None, ll=None, atr=None, exit_sig=None,
              cbuy=None, csell=None, owdn=None):
    """返回 (eq, trades)。eq 日净值（起点 1）；trades 列表 dict(entry_date, exit_date, ret, days, reason)。
    spec: dict(kind=...) 支持 none/sl/tp/tpsl/trail/ma/holdn/breakeven/tp_part/tp_half/tp_trail/ll/turtle/sl_be
    """
    n = len(c)
    cash = 1.0; units = 0.0
    eq = np.ones(n)
    in_pos = False; entry_i = 0; entry_px = 0.0; peak = 0.0
    entry_atr = np.nan
    pend_buy = False; pend_sell = False
    armed = False; part1 = False; part2 = False
    trades = []
    spec = spec or {}
    k = spec.get("kind", "none")

    def sell(px, frac, i, reason):
        nonlocal cash, units
        sold = units * frac
        cash += sold * px * (1 - cs)
        units -= sold
        ret = (px * (1 - cs)) / (entry_px / (1 - cb)) - 1
        trades.append({"entry_date": dates[entry_i], "exit_date": dates[i], "ret": ret,
                       "days": int(i - entry_i), "reason": reason, "entry_px": entry_px, "exit_px": px})

    for i in range(1, n):
        # ---- 开盘执行 ----
        if pend_sell and units > 0 and np.isfinite(o[i]) and (csell is None or csell[i]):
            sell(o[i], 1.0, i, "信号卖出")
            pend_sell = False
        if pend_buy and not (np.isfinite(o[i]) and o[i] > 0 and (cbuy is None or cbuy[i])):
            pend_buy = False  # 次日开盘涨停/停牌，买不到则放弃该次信号
        if pend_buy and units == 0 and np.isfinite(o[i]) and o[i] > 0:
            units = cash * (1 - cb) / o[i]
            cash = 0.0; entry_px = o[i]; entry_i = i; peak = h[i] if np.isfinite(h[i]) else o[i]
            entry_atr = atr[i] if (atr is not None and np.isfinite(atr[i])) else np.nan
            armed = False; part1 = False; part2 = False
            pend_buy = False

        # ---- 盘中触价 ----
        if units > 0 and np.isfinite(l[i]) and np.isfinite(h[i]) and np.isfinite(o[i]) and not (owdn is not None and owdn[i]):
            op = o[i]
            sold_today = False
            # 1) 止损类（含海龟 ATR 止损 / 保本止损）
            if k in ("sl", "tpsl", "turtle", "sl_be"):
                if k == "turtle":
                    slp = entry_px - 2.2 * entry_atr if np.isfinite(entry_atr) else -1
                else:
                    slp = entry_px * (1 - spec.get("sl", 1))
                if l[i] <= slp and slp > 0:
                    px = min(op, slp)
                    sell(px, 1.0, i, "止损")
                    sold_today = True
            # 2) 移动止损（可叠加在分批止盈之后）
            if not sold_today and k in ("trail", "tp_trail") and (k == "trail" or part1):
                peak = max(peak, h[i])
                tp_ = peak * (1 - spec.get("x", 0.1))
                if l[i] <= tp_:
                    sell(min(op, tp_), 1.0, i, "移动止损")
                    sold_today = True
            # 3) 固定止盈（tp / tpsl）
            if not sold_today and k in ("tp", "tpsl"):
                tpp = entry_px * (1 + spec.get("tp", 1))
                if h[i] >= tpp:
                    sell(max(op, tpp), 1.0, i, "止盈")
                    sold_today = True
            # 4) 分批止盈 +20%/+40%
            if not sold_today and k == "tp_part":
                if not part1 and h[i] >= entry_px * (1 + spec["tp1"]):
                    sell(max(op, entry_px * (1 + spec["tp1"])), 0.5, i, "止盈1")
                    part1 = True
                if part1 and not part2 and h[i] >= entry_px * (1 + spec["tp2"]):
                    sell(max(op, entry_px * (1 + spec["tp2"])), 1.0, i, "止盈2")
                    part2 = True; sold_today = True
            # 5) 盈利50%卖一半，剩余长持
            if not sold_today and k == "tp_half":
                if not part1 and h[i] >= entry_px * (1 + spec["tp1"]):
                    sell(max(op, entry_px * (1 + spec["tp1"])), 0.5, i, "减半")
                    part1 = True
            # 6) 盈利 x% 卖一半，剩余用移动止损
            if not sold_today and k == "tp_trail":
                if not part1 and h[i] >= entry_px * (1 + spec["tp1"]):
                    sell(max(op, entry_px * (1 + spec["tp1"])), 0.5, i, "减半")
                    part1 = True
            # 7) 回本卖 / 保本止损
            if not sold_today and k in ("breakeven", "sl_be"):
                if k == "breakeven" and not armed and l[i] <= entry_px * (1 - spec.get("x", 0.1)):
                    armed = True
                if armed and h[i] >= entry_px:
                    sell(max(op, entry_px), 1.0, i, "回本卖")
                    sold_today = True

        # ---- 收盘信号（次日开盘执行）----
        if units > 0:
            if k == "ma" and ma is not None and np.isfinite(ma[i]) and c[i] < ma[i]:
                pend_sell = True
            if k == "holdn" and (i - entry_i) >= spec.get("n", 20):
                pend_sell = True
            if spec.get("hz") and (i - entry_i) >= spec["hz"]:
                pend_sell = True
            if k in ("ll", "turtle") and ll is not None and np.isfinite(ll[i]) and c[i] < ll[i]:
                pend_sell = True
            if exit_sig is not None and exit_sig[i]:
                pend_sell = True
        # 入场决策
        if units == 0 and not pend_buy and not pend_sell and entry_sig[i] and i < n - 1:
            pend_buy = True

        eq[i] = cash + units * (c[i] if np.isfinite(c[i]) else 0.0)

    if units > 0:
        sell(c[-1], 1.0, n - 1, "期末平仓")
        eq[n - 1] = cash
    return eq, trades

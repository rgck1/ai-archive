#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小资金散户统一口径回测引擎（无未来函数）
口径：
- 信号：T日收盘确认；成交：T+1日开盘价
- 100份/股整手；T+1；成本：佣金0.025%(最低5元)+滑点0.05%/边+股票卖出印花税0.1%(ETF免)
- 只做多、不加杠杆、不使用任何T日之后的数据
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Dict, List, Optional

@dataclass
class CostModel:
    commission_rate: float = 0.00025
    min_commission: float = 5.0
    slippage_rate: float = 0.0005
    stamp_duty: float = 0.001  # 仅股票卖出；ETF=0

    def buy_cost(self, amount: float, is_etf: bool = True) -> float:
        return max(self.min_commission, amount * self.commission_rate) + amount * self.slippage_rate

    def sell_cost(self, amount: float, is_etf: bool = True) -> float:
        stamp = 0.0 if is_etf else amount * self.stamp_duty
        return max(self.min_commission, amount * self.commission_rate) + amount * self.slippage_rate + stamp


class Backtester:
    """组合级日频回测器：输入当日目标权重字典，次日开盘调仓"""

    def __init__(self, panel: Dict[str, pd.DataFrame], capital: float = 100000.0,
                 cost: CostModel = None, lot: int = 100, calendar: List[str] = None,
                 rebalance_threshold: float = 0.03, is_etf: bool = True):
        self.panel = panel  # {code: DataFrame(index=date, columns=open/high/low/close/volume)}
        self.capital = float(capital)
        self.cost = cost or CostModel()
        self.lot = lot
        self.rebalance_threshold = rebalance_threshold
        self.is_etf = is_etf  # 股票卖出收0.1%印花税，ETF免；股票开盘跌停拒卖
        all_dates = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
        self.calendar = [str(d) for d in (calendar or all_dates)]
        self.prices = {}
        for code, df in panel.items():
            tmp = df.copy()
            tmp.index = tmp.index.strftime("%Y-%m-%d")
            # 停牌/数据缺口用前值填充（仅 ffill，绝不 bfill，避免未来数据）
            self.prices[code] = tmp.reindex(self.calendar).ffill()

    def run(self, target_weights_by_day: Dict[str, Dict[str, float]],
            name: str = "strategy") -> Dict:
        """target_weights_by_day[t日] = {code: 目标权重}，在 t+1 开盘执行"""
        cash = self.capital
        pos = {}  # code -> shares
        equity_curve = []
        trades = []
        cal = self.calendar

        def market_value(date):
            return sum(sh * self.prices[c].loc[date, "close"]
                       for c, sh in pos.items()
                       if date in self.prices[c].index and pd.notna(self.prices[c].loc[date, "close"]))

        for i, t in enumerate(cal[:-1]):
            # 1) 记录当日收盘权益（已含当日持仓）
            mv = market_value(t)
            equity_curve.append({"date": t, "equity": cash + mv, "cash": cash,
                                 "position_value": mv, "n_positions": sum(1 for v in pos.values() if v > 0)})

            # 2) 执行 t 日产生、t+1 开盘成交的目标仓位
            nxt = cal[i + 1]
            targets = target_weights_by_day.get(t, {})
            if targets is None:  # None = 不调仓
                continue

            total_equity = cash + mv
            # 再平衡阈值：仅当目标权重与当前权重偏差超过阈值时调仓，避免每日碎股交易
            if total_equity > 0 and targets:
                cur_w = {c: (sh * self.prices[c].loc[t, "close"] / total_equity)
                         for c, sh in pos.items() if c in self.prices and t in self.prices[c].index
                         and pd.notna(self.prices[c].loc[t, "close"])}
                all_codes = set(cur_w) | set(targets)
                max_diff = max(abs(targets.get(c, 0) - cur_w.get(c, 0)) for c in all_codes)
                if max_diff < self.rebalance_threshold:
                    continue
            # 计算目标股数（按次日开盘价、整手）
            desired = {}
            for code, w in targets.items():
                if w <= 0 or code not in self.prices:
                    continue
                op = self.prices[code].loc[nxt, "open"] if nxt in self.prices[code].index else np.nan
                if not np.isfinite(op) or op <= 0:
                    continue
                # 涨跌停拒单：开盘即涨停无法买入（近似：open >= prev_close*1.095）
                if nxt in self.prices[code].index:
                    prev_c = self.prices[code].loc[t, "close"] if t in self.prices[code].index else np.nan
                    if np.isfinite(prev_c) and op >= prev_c * 1.095:
                        continue
                shares = int(total_equity * w / (op * self.lot)) * self.lot
                if shares > 0:
                    desired[code] = shares

            # 先卖出不在目标或需减仓的持仓（T+1 已满足：上次买入至少在 t-1 或更早）
            for code in list(pos.keys()):
                sh_old = pos[code]
                sh_new = desired.get(code, 0)
                if sh_new < sh_old:
                    op = self.prices[code].loc[nxt, "open"] if nxt in self.prices[code].index else np.nan
                    if not np.isfinite(op):
                        continue
                    # 股票开盘跌停无法卖出（近似 open <= prev_close*0.905）
                    if not self.is_etf and t in self.prices[code].index:
                        prev_c = self.prices[code].loc[t, "close"]
                        if np.isfinite(prev_c) and op <= prev_c * 0.905:
                            continue
                    sell_sh = sh_old - sh_new
                    amount = sell_sh * op
                    fee = self.cost.sell_cost(amount, is_etf=self.is_etf)
                    cash += amount - fee
                    pos[code] = sh_new
                    if sh_new == 0:
                        del pos[code]
                    # 平均成本用简化方式：记录该笔卖出实现的近似盈亏（按持仓加权成本）
                    trades.append({"date": nxt, "code": code, "side": "SELL", "shares": sell_sh,
                                   "price": op, "amount": amount, "fee": fee})

            # 再买入加仓/新开仓，等权按可用现金分配
            buy_list = [(c, s - pos.get(c, 0)) for c, s in desired.items() if s > pos.get(c, 0)]
            if buy_list:
                # 按目标金额比例分配现金，避免超支
                need = sum(sh * self.prices[c].loc[nxt, "open"] for c, sh in buy_list)
                scale = min(1.0, cash * 0.995 / need) if need > 0 else 0
                for code, sh in buy_list:
                    op = self.prices[code].loc[nxt, "open"]
                    sh = int(sh * scale / self.lot) * self.lot
                    if sh <= 0:
                        continue
                    amount = sh * op
                    fee = self.cost.buy_cost(amount, is_etf=self.is_etf)
                    if amount + fee > cash:
                        continue
                    cash -= amount + fee
                    pos[code] = pos.get(code, 0) + sh
                    trades.append({"date": nxt, "code": code, "side": "BUY", "shares": sh,
                                   "price": op, "amount": amount, "fee": fee})

        # 最后一天收盘权益
        last = cal[-1]
        mv = market_value(last)
        equity_curve.append({"date": last, "equity": cash + mv, "cash": cash,
                             "position_value": mv, "n_positions": sum(1 for v in pos.values() if v > 0)})
        eq = pd.DataFrame(equity_curve).set_index("date")
        return {"name": name, "equity": eq, "trades": pd.DataFrame(trades), "final_equity": cash + mv}


def calc_metrics(eq: pd.DataFrame, trades: pd.DataFrame, capital: float = 100000.0) -> Dict:
    """绩效指标：总收益/年化/最大回撤/夏普/胜率/盈亏比/交易次数/卡玛"""
    e = eq["equity"].astype(float)
    ret = e.pct_change().dropna()
    total_return = e.iloc[-1] / capital - 1
    years = max((len(e) - 1) / 252.0, 1e-9)
    annual = (e.iloc[-1] / capital) ** (1 / years) - 1
    dd = e / e.cummax() - 1
    max_dd = dd.min()
    vol = ret.std() * np.sqrt(252)
    sharpe = (ret.mean() * 252 - 0.02) / vol if vol > 0 else 0
    calmar = annual / abs(max_dd) if max_dd < 0 else np.nan

    # 交易胜率/盈亏比：按配对回合（BUY→SELL FIFO 近似，按 code 分开）
    round_pnl = []
    by_code = {}
    if not trades.empty:
        for _, tr in trades.iterrows():
            c = tr["code"]
            by_code.setdefault(c, [])
            if tr["side"] == "BUY":
                by_code[c].append({"price": tr["price"], "shares": tr["shares"], "fee": tr["fee"]})
            else:
                q = tr["shares"]
                cost_basis = 0.0
                fee_buy = 0.0
                while q > 0 and by_code[c]:
                    lot_rec = by_code[c][0]
                    take = min(q, lot_rec["shares"])
                    fee_buy += lot_rec["fee"] * take / lot_rec["shares"]
                    cost_basis += lot_rec["price"] * take
                    lot_rec["shares"] -= take
                    q -= take
                    if lot_rec["shares"] <= 0:
                        by_code[c].pop(0)
                pnl = tr["price"] * tr["shares"] - cost_basis - fee_buy - tr["fee"]
                round_pnl.append(pnl)
    wins = [p for p in round_pnl if p > 0]
    losses = [p for p in round_pnl if p < 0]
    win_rate = len(wins) / len(round_pnl) if round_pnl else np.nan
    pl_ratio = (np.mean(wins) / abs(np.mean(losses))) if wins and losses else np.nan

    return {
        "total_return": round(float(total_return), 4),
        "annual_return": round(float(annual), 4),
        "max_drawdown": round(float(max_dd), 4),
        "volatility": round(float(vol), 4),
        "sharpe": round(float(sharpe), 3),
        "calmar": round(float(calmar), 3) if np.isfinite(calmar) else None,
        "win_rate": round(float(win_rate), 4) if np.isfinite(win_rate) else None,
        "profit_loss_ratio": round(float(pl_ratio), 3) if np.isfinite(pl_ratio) else None,
        "round_trips": len(round_pnl),
        "total_orders": 0 if trades.empty else len(trades),
        "final_equity": round(float(e.iloc[-1]), 2),
        "avg_exposure": round(float((eq["position_value"] / eq["equity"]).mean()), 4),
    }

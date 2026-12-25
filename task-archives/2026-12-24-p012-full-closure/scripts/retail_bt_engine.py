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
from dataclasses import dataclass, field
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


@dataclass
class RiskGuard:
    """账户级停机线（改进6）：-30% 停新开仓，-40% 清仓并锁定冷却期。"""
    warn_dd: float = -0.30
    stop_dd: float = -0.40
    cooldown_days: int = 60
    lock_after_stop: bool = True


def board_limit_pct(code: str, is_etf: bool = True, is_st: bool = False,
                    list_days: Optional[int] = None) -> Optional[float]:
    """按板块返回涨跌停幅度（改进5 / P0-2）。

    - ETF：统一 10%（跨境/债券 ETF 同为 10%，其特殊风险体现在折溢价与申赎停牌，
      不虚构更高涨跌幅阈值）
    - 上市前 5 个交易日：不设涨跌幅限制，返回 None（不做涨跌停拒单）
    - ST：主板 5%；创业板/科创板 ST 仍为 20%
    - 普通：主板 10%、创业板与科创板 20%、北交所 30%
    """
    if is_etf:
        return 0.10
    if list_days is not None and list_days <= 5:
        return None
    c = str(code).zfill(6)
    if c.startswith(("300", "301", "688", "689")):
        return 0.20
    if c.startswith(("8", "4", "920")):
        return 0.30
    if is_st:
        return 0.05
    return 0.10


class Backtester:
    """组合级日频回测器：输入当日目标权重字典，次日开盘调仓。

    默认参数与历史报告完全兼容；传入 risk_guard / strict_matching=True 可启用
    板块涨跌停、一字板拒单、成交额参与率、长停牌复牌拒单与账户级停机线。
    """

    def __init__(self, panel: Dict[str, pd.DataFrame], capital: float = 100000.0,
                 cost: CostModel = None, lot: int = 100, calendar: List[str] = None,
                 rebalance_threshold: float = 0.03, is_etf: bool = True,
                 strict_matching: bool = False, min_amount_ratio: float = 100.0,
                 suspension_reject_days: int = 5, risk_guard: Optional[RiskGuard] = None,
                 current_st_codes: Optional[set] = None,
                 listing_dates: Optional[Dict[str, str]] = None,
                 new_stock_no_limit_days: int = 5,
                 exec_price_mode: str = "open"):
        self.panel = panel  # {code: DataFrame(index=date, columns=open/high/low/close/volume)}
        self.capital = float(capital)
        self.cost = cost or CostModel()
        self.lot = lot
        self.rebalance_threshold = rebalance_threshold
        self.is_etf = is_etf  # 股票卖出收0.1%印花税，ETF免；股票开盘跌停拒卖
        self.strict_matching = strict_matching
        self.min_amount_ratio = min_amount_ratio
        self.suspension_reject_days = suspension_reject_days
        self.risk_guard = risk_guard
        self.current_st_codes = set(current_st_codes or ())
        self.listing_dates = dict(listing_dates or {})
        self.new_stock_no_limit_days = new_stock_no_limit_days
        # 成交价模式：open=可执行口径；ohlc4=日内均价近似，仅作敏感性上界参考
        self.exec_price_mode = exec_price_mode
        all_dates = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
        self.calendar = [str(d) for d in (calendar or all_dates)]
        self._cal_pos = {d: i for i, d in enumerate(self.calendar)}
        self.prices = {}
        self._suspend_run = {}
        self._avg_amount = {}
        for code, df in panel.items():
            tmp = df.copy()
            tmp.index = tmp.index.strftime("%Y-%m-%d")
            tmp = tmp.reindex(self.calendar)
            # 停牌/数据缺口用前值填充（仅 ffill，绝不 bfill，避免未来数据）
            vol_col = tmp["volume"] if "volume" in tmp.columns else pd.Series(np.nan, index=tmp.index)
            zero_vol = (vol_col.fillna(0) <= 0)
            # 连续停牌天数（仅用于严格撮合的复牌首日拒单；T日可得）
            run = zero_vol.groupby((~zero_vol).cumsum()).cumsum()
            self._suspend_run[code] = run.where(~zero_vol, 0).shift(1).fillna(0)
            # P0-1：20日滚动日均成交额，仅使用 <= t 的可观测数据，杜绝引用 T+1 成交额
            if "amount" in tmp.columns:
                daily_amt = pd.to_numeric(tmp["amount"], errors="coerce")
            else:
                daily_amt = pd.to_numeric(vol_col, errors="coerce") * pd.to_numeric(tmp["close"], errors="coerce")
            self._avg_amount[code] = daily_amt.rolling(20, min_periods=5).mean()
            self.prices[code] = tmp.ffill()

    def _exec_px(self, code: str, date: str) -> float:
        df = self.prices[code]
        if date not in df.index:
            return np.nan
        if self.exec_price_mode == "ohlc4":
            cols = [c for c in ("open", "high", "low", "close") if c in df.columns]
            return float(df.loc[date, cols].mean())
        return float(df.loc[date, "open"])

    def _list_days(self, code: str, t: str) -> Optional[int]:
        """估计截至 t 日的已上市交易日数（P0-2，仅用 T 日可见信息）。"""
        if code in self.listing_dates:
            try:
                ld = pd.Timestamp(self.listing_dates[code])
                pos_t = self._cal_pos.get(t)
                pos_l = self._cal_pos.get(ld.strftime("%Y-%m-%d"))
                if pos_t is not None and pos_l is not None:
                    return pos_t - pos_l
                return int((pd.Timestamp(t) - ld).days * 252 / 365)
            except Exception:
                return None
        # 无 PIT 上市日期时，以面板内首个有效成交日起算（真实上市日下界，保守近似）
        df = self.prices.get(code)
        if df is None or "volume" not in df.columns:
            return None
        vol = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
        nz = vol.loc[:t]
        nz = nz[nz > 0]
        if nz.empty:
            return None
        first_pos = self._cal_pos.get(str(nz.index[0]))
        t_pos = self._cal_pos.get(t)
        return None if first_pos is None or t_pos is None else t_pos - first_pos

    def _can_trade(self, code: str, t: str, nxt: str, side: str,
                   order_amount: float = 0.0) -> bool:
        """严格撮合约束（T日收盘及T+1开盘可观测信息，不使用T+1全天量额）。"""
        if not self.strict_matching or code not in self.prices:
            return True
        df = self.prices[code]
        if nxt not in df.index or t not in df.index:
            return False
        op, hi, lo = df.loc[nxt, ["open", "high", "low"]]
        prev_c = df.loc[t, "close"]
        if not all(pd.notna(x) and np.isfinite(x) and x > 0 for x in (op, hi, lo, prev_c)):
            return False
        lim = board_limit_pct(
            code, self.is_etf,
            is_st=(code in self.current_st_codes),
            list_days=self._list_days(code, t),
        )
        if lim is not None:
            if side == "BUY" and op >= prev_c * (1 + lim - 0.005):
                return False  # 开盘涨停/一字板无法买入
            if side == "SELL" and op <= prev_c * (1 - lim + 0.005):
                return False  # 开盘跌停/一字板无法卖出
        # 长停牌复牌首日拒单（_suspend_run 已 shift(1)，nxt 对应 T 日收盘可知状态）
        sr = self._suspend_run.get(code)
        if sr is not None and nxt in sr.index and float(sr.loc[nxt]) > self.suspension_reject_days:
            return False
        # 成交额参与率上限：委托额 <= 过去20日日均成交额 / min_amount_ratio（P0-1 去前视）
        if order_amount > 0 and code in self._avg_amount:
            ref = self._avg_amount[code].loc[t] if t in self._avg_amount[code].index else np.nan
            if pd.notna(ref) and np.isfinite(ref) and ref > 0:
                if order_amount > float(ref) / self.min_amount_ratio:
                    return False
            else:
                return False  # 无足够历史成交额时保守拒单
        return True

    def run(self, target_weights_by_day: Dict[str, Dict[str, float]],
            name: str = "strategy") -> Dict:
        """target_weights_by_day[t日] = {code: 目标权重}，在 t+1 开盘执行"""
        cash = self.capital
        pos = {}  # code -> shares
        equity_curve = []
        trades = []
        risk_events = []
        cal = self.calendar
        peak = self.capital
        cooldown_left = 0
        guard_state = "normal"

        def market_value(date):
            return sum(sh * self.prices[c].loc[date, "close"]
                       for c, sh in pos.items()
                       if date in self.prices[c].index and pd.notna(self.prices[c].loc[date, "close"]))

        for i, t in enumerate(cal[:-1]):
            # 1) 记录当日收盘权益（已含当日持仓）
            mv = market_value(t)
            eq_today = cash + mv
            peak = max(peak, eq_today)
            dd = eq_today / peak - 1 if peak > 0 else 0.0
            equity_curve.append({"date": t, "equity": eq_today, "cash": cash,
                                 "position_value": mv, "drawdown": dd,
                                 "n_positions": sum(1 for v in pos.values() if v > 0)})

            # 账户级停机线（改进6）：仅用 T 日收盘权益判定，T+1 开盘执行
            rg = self.risk_guard
            if rg is not None:
                if cooldown_left > 0:
                    cooldown_left -= 1
                    guard_state = "cooldown"
                elif dd <= rg.stop_dd and guard_state != "stopped":
                    guard_state = "stopped"
                    cooldown_left = rg.cooldown_days
                    risk_events.append({"date": t, "equity": round(eq_today, 2),
                                        "drawdown": round(dd, 4), "action": "STOP_LIQUIDATE"})
                elif dd <= rg.warn_dd and guard_state == "normal":
                    guard_state = "warn"
                    risk_events.append({"date": t, "equity": round(eq_today, 2),
                                        "drawdown": round(dd, 4), "action": "STOP_NEW_ENTRIES"})
                elif guard_state in ("warn", "stopped") and dd > rg.warn_dd * 0.5 and cooldown_left == 0:
                    guard_state = "normal"
                    risk_events.append({"date": t, "equity": round(eq_today, 2),
                                        "drawdown": round(dd, 4), "action": "RESUME"})

            # 2) 执行 t 日产生、t+1 开盘成交的目标仓位
            nxt = cal[i + 1]
            targets = target_weights_by_day.get(t, {})
            if targets is None:  # None = 不调仓
                continue
            if rg is not None and guard_state in ("stopped", "cooldown"):
                targets = {c: 0.0 for c in pos}  # 清仓/锁定期空仓
            elif rg is not None and guard_state == "warn":
                # 只减不加：禁止新开仓与加仓，允许按目标减仓
                targets = {c: min(w, (sh * self.prices[c].loc[t, "close"] / eq_today)
                                  if eq_today > 0 and c in self.prices and t in self.prices[c].index else 0.0)
                           for c, w in targets.items() if c in pos}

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
                order_amt = total_equity * w
                if not self._can_trade(code, t, nxt, "BUY", order_amt):
                    continue
                if not self.strict_matching and nxt in self.prices[code].index:
                    # 兼容旧口径：开盘即涨停无法买入（近似 open >= prev_close*1.095）
                    prev_c = self.prices[code].loc[t, "close"] if t in self.prices[code].index else np.nan
                    if np.isfinite(prev_c) and op >= prev_c * 1.095:
                        continue
                px = self._exec_px(code, nxt)
                if not np.isfinite(px) or px <= 0:
                    continue
                shares = int(order_amt / (px * self.lot)) * self.lot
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
                    px = self._exec_px(code, nxt)
                    if not np.isfinite(px) or px <= 0:
                        continue
                    sell_sh = sh_old - sh_new
                    amount = sell_sh * px
                    if not self._can_trade(code, t, nxt, "SELL", amount):
                        continue
                    if not self.strict_matching and not self.is_etf and t in self.prices[code].index:
                        # 兼容旧口径：股票开盘跌停无法卖出（近似 open <= prev_close*0.905）
                        prev_c = self.prices[code].loc[t, "close"]
                        if np.isfinite(prev_c) and op <= prev_c * 0.905:
                            continue
                    fee = self.cost.sell_cost(amount, is_etf=self.is_etf)
                    cash += amount - fee
                    pos[code] = sh_new
                    if sh_new == 0:
                        del pos[code]
                    # 平均成本用简化方式：记录该笔卖出实现的近似盈亏（按持仓加权成本）
                    trades.append({"date": nxt, "code": code, "side": "SELL", "shares": sell_sh,
                                   "price": px, "amount": amount, "fee": fee})

            # 再买入加仓/新开仓，等权按可用现金分配
            buy_list = [(c, s - pos.get(c, 0)) for c, s in desired.items() if s > pos.get(c, 0)]
            if buy_list:
                # 按目标金额比例分配现金，避免超支
                need = sum(sh * self._exec_px(c, nxt) for c, sh in buy_list)
                scale = min(1.0, cash * 0.995 / need) if need > 0 else 0
                for code, sh in buy_list:
                    px = self._exec_px(code, nxt)
                    if not np.isfinite(px) or px <= 0:
                        continue
                    sh = int(sh * scale / self.lot) * self.lot
                    if sh <= 0:
                        continue
                    amount = sh * px
                    if not self._can_trade(code, t, nxt, "BUY", amount):
                        continue
                    fee = self.cost.buy_cost(amount, is_etf=self.is_etf)
                    if amount + fee > cash:
                        continue
                    cash -= amount + fee
                    pos[code] = pos.get(code, 0) + sh
                    trades.append({"date": nxt, "code": code, "side": "BUY", "shares": sh,
                                   "price": px, "amount": amount, "fee": fee})

        # 最后一天收盘权益
        last = cal[-1]
        mv = market_value(last)
        last_dd = (cash + mv) / peak - 1 if peak > 0 else 0.0
        equity_curve.append({"date": last, "equity": cash + mv, "cash": cash,
                             "position_value": mv, "drawdown": last_dd,
                             "n_positions": sum(1 for v in pos.values() if v > 0)})
        eq = pd.DataFrame(equity_curve).set_index("date")
        return {"name": name, "equity": eq, "trades": pd.DataFrame(trades),
                "final_equity": cash + mv, "risk_events": risk_events}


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

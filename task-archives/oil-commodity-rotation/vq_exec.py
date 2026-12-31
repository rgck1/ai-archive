#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vibe-Quant 执行口径移植（ETF 版）
=================================
来源：https://github.com/simonlin1212/Vibe-Quant  `vibe_quant/execution.py`（V1.4）
按原仓执行层逐条移植，只保留 ETF 组合所需路径，未改动任何判定规则：
  - 信号在 T-1 收盘生成，T 日开盘按「开盘价 ± 不利滑点」成交
  - 组合估值、目标金额、预算均用 T 日开盘价；成交价 = 开盘价 × (1 ± slippage) 取整到 0.001 元
  - ETF 每手 100 份，买单向下取整；资金按 0.001 元整数记账
  - 佣金 = max(commission × 成交额, min_fee)，ETF 无印花税（默认 0）
  - 未给涨跌停价时：开盘 ≥ 前收×1.095 不买；开盘 ≤ 前收×0.905 当日不买不卖（20% 品种同样按 9.5%）
  - 成交量上限 = 当日成交量；缺行情/停牌/不足一手/现金不足/旧持仓未卖且满仓 → 记未成交原因
  - 份额折算与分红：按复权比例调整持有份额，分红视为按除权价再投，不收费
  - 净值锚定在首个执行日前一交易日收盘 = 1；年化按 252 个交易日；换手为单边（成交额一半/权益）
默认参数与 VQ 一致：capital=100000, commission=0.0003, min_fee=5, stamp=0(ETF), slippage=0.0005
"""
import math
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from fractions import Fraction

ETF_BAND = Decimal("0.095")

REASONS = {
    "missing_bar": "执行日缺行情", "no_trade": "没有成交或停牌", "missing_open": "缺有效开盘价",
    "invalid_limits": "限价字段无效", "ipo_limit_unverified": "上市初期限价待核实",
    "adjustment_reference_missing": "复权比例变化且缺除权参考价", "limit_reference_missing": "缺限价参考价",
    "limit_up": "开盘触及涨停，买单未成交", "limit_down": "开盘触及跌停，卖单未成交",
    "etf_open_high": "开盘比前收高 9.5% 以上，买单未成交", "etf_open_low": "开盘比前收低 9.5% 以上，当天不买不卖",
    "open_outside_limits": "开盘价超出限价范围", "slippage_limit": "滑点后价格超出可成交范围",
    "minimum_lot": "不足最低申报股数", "volume_limit": "当日总成交股数不足",
    "insufficient_cash": "可用现金不足", "position_limit": "旧持仓未卖出且已满仓位",
}


def number(value):
    if type(value) not in (int, float):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def positive(value):
    v = number(value)
    return v if v is not None and v > 0 else None


def traded(row):
    return row["volume"] > 0


def cents(value, digits=2):
    return int(Decimal(str(value)).scaleb(digits).to_integral_value(rounding=ROUND_HALF_UP))


def lot_shares(shares, lot):
    minimum, step = lot
    rounded = math.floor(shares / step + 1e-9) * step if shares > 0 else 0
    return rounded if rounded >= minimum else 0


def _half_unit(value, digits=2):
    return 0.5 * 10.0 ** -max(digits, -Decimal(str(value)).as_tuple().exponent)


def share_change(old, new):
    """一股旧 ETF 份额变成几股（含分红再投）；取自复权比例变化。"""
    if old is None:
        return 1.0
    field = "open" if positive(new.get("adj_open")) is not None else "close"
    values = [positive(old.get("close")), positive(old.get("adj_close")),
              positive(new.get(field)), positive(new.get(f"adj_{field}"))]
    if None in values:
        return 1.0
    raw_old, adjusted_old, raw_new, adjusted_new = values
    error_old, error_new = (_half_unit(v, 3) + v * 1e-9 for v in (adjusted_old, adjusted_new))
    low = (adjusted_new - error_new) / raw_new * raw_old / (adjusted_old + error_old)
    high = (adjusted_new + error_new) / raw_new * raw_old / (adjusted_old - error_old)
    change = (adjusted_new / raw_new) / (adjusted_old / raw_old)
    simple = Fraction(change).limit_denominator(10)
    for ratio in (1.0, float(simple)):
        if ratio > 0 and low <= ratio <= high:
            return ratio
    return change


def _etf_limits(current, previous, band=ETF_BAND):
    if band is None:
        return None, "", False
    reference = positive(current.get("preclose"))
    if reference is None and current.get("preclose") is None and previous is not None:
        close = positive(previous.get("close"))
        reference = close / share_change(previous, current) if close is not None else None
    if reference is None:
        return None, "limit_reference_missing", False
    reference = Decimal(str(reference)).scaleb(3)
    return (1, math.inf, reference * (1 - band), reference * (1 + band)), "", True


def _quote(current, previous, side, slippage, band=ETF_BAND):
    if current is None:
        return None, "missing_bar", False
    if not traded(current):
        return None, "no_trade", False
    opening = positive(current.get("open"))
    if opening is None or cents(opening, 3) <= 0:
        return None, "missing_open", False
    limits, reason, estimated = _etf_limits(current, previous, band)
    if reason:
        return None, reason, estimated
    opening = cents(opening, 3)
    if limits is not None:
        lower, upper, sell_floor, buy_ceiling = limits
        # 9.5% 带只用于判断开盘，不做价格限价
        if side == "buy" and opening >= buy_ceiling:
            return None, "etf_open_high", estimated
        if opening <= sell_floor:
            return None, "etf_open_low", estimated
        if not lower <= opening <= upper:
            return None, "open_outside_limits", estimated
    if side == "buy":
        price = int((opening * (1 + slippage)).to_integral_value(rounding=ROUND_CEILING))
    else:
        price = int((opening * (1 - slippage)).to_integral_value(rounding=ROUND_FLOOR))
    if price <= 0:
        return None, "slippage_limit", estimated
    return price, "", estimated


class Portfolio:
    def __init__(self, capital=100_000, slots=10, commission=0.0003, min_fee=5,
                 stamp=0.0, slippage=0.0005, band=ETF_BAND, lot_step=100, volume_cap=True):
        self.digits = 3           # ETF 报价 0.001 元
        self.unit = 1000
        self.band = band                  # None = 不做 9.5% 开盘带判断（理想化对照用）
        self.lot = (lot_step, lot_step)    # 100 = 100 份整手；1 = 理想化连续份额
        self.volume_cap = volume_cap      # False = 忽略当日成交量上限
        self.cash = cents(capital, 3)
        self.slots = slots
        self.commission = Decimal(str(commission))
        self.min_fee = cents(min_fee, 3)
        self.stamp = Decimal(str(stamp))
        self.slippage = Decimal(str(slippage))
        self.positions = {}
        self.marks = {}
        self.pending = {}
        self.trades = []
        self.unfilled = []
        self.fees = 0
        self.warnings = set()

    # ---- 费用/资金 ----
    def _fee(self, amount, side):
        commission = int((amount * self.commission).to_integral_value(rounding=ROUND_HALF_UP))
        tax = int((amount * self.stamp).to_integral_value(rounding=ROUND_HALF_UP)) if side == "sell" else 0
        return max(self.min_fee, commission) + tax

    def _cash_limit(self, shares, price, lot):
        _, step = lot
        low, high = 0, shares // step
        while low < high:
            batches = (low + high + 1) // 2
            amount = batches * step * price
            if amount + self._fee(amount, "buy") <= self.cash:
                low = batches
            else:
                high = batches - 1
        return lot_shares(low * step, lot)

    # ---- 记账 ----
    def _unfilled(self, day, signal, code, side, reason, requested=None, filled=0):
        self.unfilled.append({
            "date": day, "signal_date": signal, "code": code, "side": side, "reason": reason,
            "message": REASONS[reason], "requested_shares": requested, "filled_shares": filled,
        })

    def _trade(self, day, signal, code, side, shares, price):
        amount = price * shares
        fee = self._fee(amount, side)
        self.fees += fee
        held = self.positions.get(code, 0)
        if side == "buy":
            self.cash -= amount + fee
            self.positions[code] = held + shares
        else:
            self.cash += amount - fee
            if shares == held:
                del self.positions[code]
                del self.marks[code]
            else:
                self.positions[code] = held - shares
        self.trades.append({"date": day, "signal_date": signal, "code": code, "side": side,
                            "shares": shares, "price": price / self.unit, "amount": amount / self.unit,
                            "fee": fee / self.unit})

    def _order_price(self, day, signal, code, side, row, previous, shares=None):
        price, reason, estimated = _quote(row, previous, side, self.slippage, self.band)
        if reason:
            self._unfilled(day, signal, code, side, reason, shares)
        return price

    def _sell(self, day, signal, code, requested, current, previous):
        row, prior = current.get(code), previous.get(code)
        price = self._order_price(day, signal, code, "sell", row, prior, requested)
        if price is None:
            return
        shares = requested if (not self.volume_cap or requested <= row["volume"]) else lot_shares(row["volume"], self.lot)
        amount = shares * price
        if shares > 0 and self.cash + amount < self._fee(amount, "sell"):
            self._unfilled(day, signal, code, "sell", "insufficient_cash", requested)
            return
        if shares > 0:
            self._trade(day, signal, code, "sell", shares, price)
        if shares < requested:
            self._unfilled(day, signal, code, "sell", "volume_limit", requested, shares)

    def _buy(self, day, signal, code, requested, row, price):
        liquid = requested if not self.volume_cap else min(requested, lot_shares(row["volume"], self.lot))
        shares = self._cash_limit(liquid, price, (100, 100))
        if shares > 0:
            self._trade(day, signal, code, "buy", shares, price)
            self.marks.setdefault(code, cents(row["open"], 3))
        if liquid < requested:
            self._unfilled(day, signal, code, "buy", "volume_limit", requested, shares)
        if shares < liquid:
            self._unfilled(day, signal, code, "buy", "insufficient_cash", liquid, shares)

    def _opening_marks(self, codes, current):
        marks = {}
        for code in codes:
            row = current.get(code)
            opening = positive(row.get("open")) if row is not None and traded(row) else None
            marks[code] = cents(opening, 3) if opening is not None else self.marks.get(code)
        return marks

    def allocate(self, day, signal, weights, current, previous):
        """把 ETF 账户调到目标权重；费用从总资产扣除后再分配。
        不能成交的仓位留作现金；卖出向上取整手、买入向下取整手，保证买入不需要超过卖出留下的现金。
        """
        weights = {k: float(v) for k, v in weights.items() if v and v > 0}
        codes = list(dict.fromkeys([*weights, *self.positions]))
        opening = self._opening_marks(codes, current)
        values = {c: self.positions.get(c, 0) * (opening[c] or 0) for c in codes}
        total = self.cash + sum(values.values())
        prices, frozen = {}, 0
        for code in codes:
            side = "sell" if weights.get(code, 0) * total < values[code] else "buy"
            requested = self.positions.get(code) if code not in weights else None
            price = self._order_price(day, signal, code, side, current.get(code), previous.get(code), requested)
            if price is None:
                frozen += values[code]
            else:
                prices[code] = price

        cost, goals = 0, {}
        for _ in range(50):
            goals = {code: weights.get(code, 0) * (total - cost) for code in prices}
            room, wanted = total - frozen - cost, sum(goals.values())
            if wanted > max(0, room):
                goals = {code: goal * max(0, room) / wanted for code, goal in goals.items()}
            changes = {code: goal - values[code] for code, goal in goals.items()}
            updated = sum(self._fee(round(abs(ch)), "buy" if ch > 0 else "sell")
                          + round(abs(ch) * float(self.slippage))
                          for ch in changes.values() if round(abs(ch)) > 0)
            if updated == cost:
                break
            cost = updated

        for code in prices:
            held, goal = self.positions.get(code, 0), goals[code]
            if not held or goal >= values[code]:
                continue
            step = self.lot[1]
            lots = math.ceil((values[code] - goal) / opening[code] / step - 1e-9)
            self._sell(day, signal, code, held if goal <= 0 else min(held, lots * step), current, previous)
        self.pending = {code: signal for code in self.positions if code not in weights}
        for code in weights:
            if code not in prices:
                continue
            if code not in self.positions and len(self.positions) >= self.slots:
                self._unfilled(day, signal, code, "buy", "position_limit")
                continue
            if goals[code] <= values[code]:
                continue
            requested = lot_shares((goals[code] - values[code]) / prices[code], self.lot)
            if requested > 0:
                self._buy(day, signal, code, requested, current[code], prices[code])
            elif code not in self.positions:
                self._unfilled(day, signal, code, "buy", "minimum_lot")

    def retry_sells(self, day, current, previous):
        before = len(self.trades)
        for code, signal in list(self.pending.items()):
            self._sell(day, signal, code, self.positions[code], current, previous)
            if code not in self.positions:
                del self.pending[code]
        return len(self.trades) > before

    def adjust_shares(self, current, latest):
        for code, held in list(self.positions.items()):
            row = current.get(code)
            if row is None or not traded(row):
                continue
            change = share_change(latest.get(code), row)
            if change == 1:
                continue
            self.warnings.add("持有 ETF 发生份额折算或分红：按复权比例调整份额，分红视为按除权价再投")
            total, price = held * change, self.marks[code] / change
            whole = math.floor(total + 1e-6)
            self.cash += max(0, round((total - whole) * price))
            if whole > 0:
                self.positions[code], self.marks[code] = whole, max(1, round(price))
            else:
                del self.positions[code], self.marks[code]
                self.pending.pop(code, None)

    def mark(self, current, previous, overnight):
        for code in self.positions:
            row = current.get(code)
            close = positive(row.get("close")) if row is not None and traded(row) else None
            if close is None:
                self.warnings.add("部分持仓当日缺有效收盘价，估值结转最近已知价格。")
            else:
                self.marks[code] = cents(close, 3)
        return self.cash + sum(shares * self.marks[code] for code, shares in self.positions.items())


def signal_dates(calendar, start, end, frequency):
    """返回 (信号日, 执行日) 对；首个执行日总会尝试建仓。frequency: daily/weekly/weekly-xxx/monthly/N"""
    from datetime import date as _date, timedelta
    if isinstance(start, str):
        start = _date.fromisoformat(start)
    if isinstance(end, str):
        end = _date.fromisoformat(end)
    weekdays = {"weekly-mon": 0, "weekly-tue": 1, "weekly-wed": 2, "weekly-thu": 3, "weekly-fri": 4}
    pairs, day_number = [], 0
    for previous, current in zip(calendar, calendar[1:]):
        if current > end:
            break
        if current < start:
            continue
        if frequency == "daily":
            hit = True
        elif frequency == "weekly":
            hit = current.isocalendar()[:2] != previous.isocalendar()[:2]
        elif frequency in weekdays:
            shift = timedelta(days=weekdays[frequency] + 1)
            hit = (current - shift).isocalendar()[:2] != (previous - shift).isocalendar()[:2]
        elif frequency == "monthly":
            hit = (current.year, current.month) != (previous.year, previous.month)
        else:
            hit = day_number % int(frequency) == 0
        if day_number == 0 or hit:
            pairs.append((previous, current))
        day_number += 1
    return pairs

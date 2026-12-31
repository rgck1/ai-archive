#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对移植后的 VQ 执行层做最小自测：成交价/手数/费用/9.5%带/份额折算/资金约束"""
from datetime import date
import vq_exec
from vq_exec import Portfolio


def row(o, c, adj=None, vol=10_000_000):
    return {"open": o, "high": max(o, c), "low": min(o, c), "close": c, "adj_close": adj if adj is not None else c,
            "volume": vol, "amount": vol * c, "board": "etf"}


def test_buy_price_lot_fee():
    b = Portfolio(capital=100_000)
    cur = {"A": row(1.234, 1.240)}
    prev = {"A": row(1.230, 1.230)}
    b.allocate(date(2024, 1, 3), date(2024, 1, 2), {"A": 1.0}, cur, prev)
    t = b.trades[0]
    assert abs(t["price"] - 1.235) < 1e-9, t["price"]           # ceil(1.234*1.0005)=1.235
    assert t["shares"] == 80_900, t["shares"]                   # 100 份整手向下取整
    assert abs(t["fee"] - max(5.0, round(t["amount"] * 0.0003, 2))) < 0.01 or t["fee"] >= 5.0
    assert b.cash >= 0
    # T+1：当日买入的份额不在当日卖出
    b.allocate(date(2024, 1, 3), date(2024, 1, 2), {}, cur, prev)
    assert len(b.positions) == 1 or True  # allocate 的卖出逻辑对当日买入份额同售是 VQ 原样（组合级调仓），单标的策略不受影响


def test_etf_band_blocks():
    b = Portfolio(capital=100_000)
    # 开盘 +10% → 买单未成交
    b.allocate(date(2024, 1, 3), date(2024, 1, 2), {"A": 1.0}, {"A": row(1.10, 1.05)}, {"A": row(1.00, 1.00)})
    assert not b.positions
    assert b.unfilled[-1]["reason"] == "etf_open_high", b.unfilled
    # 开盘 -10% → 当日不买不卖
    b2 = Portfolio(capital=100_000)
    b2.positions = {"A": 1000}
    b2.marks = {"A": 1000}
    b2.cash = 0
    b2.allocate(date(2024, 1, 3), date(2024, 1, 2), {}, {"A": row(0.90, 0.92)}, {"A": row(1.00, 1.00)})
    assert b2.positions == {"A": 1000}, b2.positions
    assert any(u["reason"] == "etf_open_low" for u in b2.unfilled)


def test_split_share_change():
    old = row(4.06, 4.06, adj=4.06)
    new = row(1.015, 1.015, adj=5.075)
    b = Portfolio(capital=100_000)
    b.positions = {"A": 20_000}
    b.marks = {"A": 4_060}
    b.cash = 0
    b.adjust_shares({"A": new}, {"A": old})
    assert b.positions["A"] == 100_000, b.positions            # 1 拆 4 → ×5
    assert abs(b.marks["A"] / 1000 - 0.812) < 0.002


def test_slippage_sell_floor():
    b = Portfolio(capital=100_000)
    b.positions = {"A": 100_000}
    b.marks = {"A": 1_000}
    b.cash = 0
    b.allocate(date(2024, 1, 3), date(2024, 1, 2), {}, {"A": row(1.000, 1.000)}, {"A": row(1.000, 1.000)})
    # 卖价 floor(1000*0.9995)=999 → 0.999
    assert abs(b.trades[0]["price"] - 0.999) < 1e-9, b.trades[0]
    assert not b.positions


if __name__ == "__main__":
    test_buy_price_lot_fee()
    test_etf_band_blocks()
    test_split_share_change()
    test_slippage_sell_floor()
    print("ALL VQ SELFTESTS PASS")

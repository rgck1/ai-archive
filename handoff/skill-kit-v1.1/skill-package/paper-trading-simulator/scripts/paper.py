#!/usr/bin/env python3
"""纸上交易撮合：T+1、100股整手、现金与成本约束。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

COMMISSION = 0.00025
SLIPPAGE = 0.0005
STAMP_TAX = 0.001


def fnum(value: Optional[str]) -> Optional[float]:
    try:
        v = float(str(value).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="纸上交易模拟器")
    ap.add_argument("--signals", required=True, help="信号 CSV：date,code,side,price,shares")
    ap.add_argument("--cash", type=float, default=100000.0, help="初始现金")
    ap.add_argument("--out", help="成交/拒单明细 CSV")
    ap.add_argument("--summary", help="汇总 JSON")
    args = ap.parse_args()

    cash = args.cash
    lots: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    logs: List[Dict[str, Any]] = []

    try:
        with open(args.signals, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            missing_cols = [c for c in ("date", "code", "side", "price", "shares") if c not in header]
            if missing_cols:
                print(f"信号文件缺少必需列: {', '.join(missing_cols)}；当前表头: {header}", file=sys.stderr)
                return 2
            signals = list(reader)
    except Exception as exc:  # noqa: BLE001
        print(f"读取信号失败: {exc}", file=sys.stderr)
        return 1
    if not signals:
        print("信号文件为空（无数据行）", file=sys.stderr)
        return 2

    signals.sort(key=lambda r: ((r.get("date") or "").strip(), (r.get("side") or "").upper() != "SELL"))
    fields = ["date", "code", "side", "status", "price", "shares", "amount", "fee", "reason", "cash_after"]

    for raw in signals:
        date = (raw.get("date") or "").strip()
        code = (raw.get("code") or "").strip()
        side = (raw.get("side") or "").strip().upper()
        price = fnum(raw.get("price"))
        shares = fnum(raw.get("shares"))
        base = {"date": date, "code": code, "side": side, "status": "REJECT",
                "price": price or "", "shares": shares or "", "amount": "", "fee": "",
                "reason": "", "cash_after": cash}

        if price is None or price <= 0 or shares is None or shares <= 0:
            base["reason"] = "价格或数量无效"
            logs.append(base)
            continue
        shares = int(shares // 100 * 100)
        if shares <= 0:
            base["reason"] = "不足100股整手"
            logs.append(base)
            continue

        if side == "BUY":
            exec_price = price * (1 + SLIPPAGE)
            amount = exec_price * shares
            fee = amount * COMMISSION
            if cash < amount + fee:
                base["reason"] = "现金不足"
                logs.append(base)
                continue
            cash -= amount + fee
            lots[code].append({"date": date, "shares": shares, "price": exec_price})
            base.update({"status": "FILL", "price": round(exec_price, 4), "shares": shares,
                         "amount": round(amount, 2), "fee": round(fee, 2), "reason": "成交",
                         "cash_after": round(cash, 2)})
        elif side == "SELL":
            available = sum(l["shares"] for l in lots.get(code, []) if l["date"] < date)
            if available <= 0:
                base["reason"] = "T+1限制或无可用持仓"
                logs.append(base)
                continue
            sell_shares = min(shares, available)
            sell_shares = int(sell_shares // 100 * 100)
            if sell_shares <= 0:
                base["reason"] = "可用持仓不足100股"
                logs.append(base)
                continue
            remaining = sell_shares
            cost_basis = 0.0
            new_lots: List[Dict[str, Any]] = []
            for lot in lots.get(code, []):
                if remaining <= 0:
                    new_lots.append(lot)
                    continue
                if lot["date"] >= date:
                    new_lots.append(lot)
                    continue
                use = min(lot["shares"], remaining)
                cost_basis += use * lot["price"]
                lot["shares"] -= use
                remaining -= use
                if lot["shares"] > 0:
                    new_lots.append(lot)
            lots[code] = new_lots
            exec_price = price * (1 - SLIPPAGE)
            amount = exec_price * sell_shares
            fee = amount * (COMMISSION + STAMP_TAX)
            cash += amount - fee
            pnl = amount - fee - cost_basis
            base.update({"status": "FILL", "price": round(exec_price, 4), "shares": sell_shares,
                         "amount": round(amount, 2), "fee": round(fee, 2),
                         "reason": f"成交，模拟盈亏 {pnl:.2f}", "cash_after": round(cash, 2)})
        else:
            base["reason"] = "side 非 BUY/SELL"
        logs.append(base)

    position_value = sum(sum(l["shares"] * l["price"] for l in v) for v in lots.values())
    summary = {
        "initial_cash": args.cash,
        "ending_cash": round(cash, 2),
        "position_value_approx": round(position_value, 2),
        "equity_approx": round(cash + position_value, 2),
        "filled": sum(1 for r in logs if r["status"] == "FILL"),
        "rejected": sum(1 for r in logs if r["status"] == "REJECT"),
        "assumptions": ["佣金0.025%", "滑点0.05%/边", "卖出印花税0.1%", "T+1", "100股整手", "模拟不代表实盘"],
    }

    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(logs)
        print(f"已写入 {args.out}")
    if args.summary:
        Path(args.summary).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {args.summary}")

    print("\t".join(fields))
    for r in logs:
        print("\t".join(str(r[f]) for f in fields))
    print(f"# 初始现金 {args.cash:.2f}；期末权益约 {summary['equity_approx']:.2f}；成交 {summary['filled']}；拒单 {summary['rejected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

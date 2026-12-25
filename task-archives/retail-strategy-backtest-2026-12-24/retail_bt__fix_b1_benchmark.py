#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仅重算先筛选后回测报告中失效的 B1_沪深300ETF持有基准，并同步更新 JSON/CSV/HTML。
根因：buy_hold() 按预热日历(2020起)首日建仓，而评估日历从 2021-01-04 起，导致从未持仓、全0。
本脚本只修改 B1 一项，其余 45 组已确认结果完全不动。
"""
import json
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from screen_and_backtest import (CAP, START, END, load_panel, Backtester, evaluate, CORE_POOL)

HERE = Path(__file__).parent
ROOT = HERE.parent
REPORT_JSON = HERE / "results" / "screened_report.json"
CURVES_CSV = HERE / "results" / "screened_equity_curves.csv"
HTML = ROOT / "先筛选后回测_个股与ETF筛选方法实证报告.html"
KEY = "BENCH|B1_沪深300ETF持有"


def main():
    panel = load_panel(CORE_POOL, start="2020-01-01", end=END)
    cal = sorted(set().union(*[set(d.index.astype(str)) for d in panel.values()]))
    eval_cal = [d for d in cal if d >= START]
    bt = Backtester(panel, capital=CAP, calendar=eval_cal, is_etf=True)
    # 在评估日历首日建仓并持有至末日
    weights = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(eval_cal)}
    m, eq = evaluate(bt, weights, KEY)

    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    report["results"][KEY] = m
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    curves = pd.read_csv(CURVES_CSV, encoding="utf-8-sig")
    if KEY in curves.columns and len(eq) == len(curves):
        curves[KEY] = eq.values
        curves.to_csv(CURVES_CSV, index=False, encoding="utf-8-sig")
    else:
        print("WARN: curves column or length mismatch, skipped", KEY, len(eq), len(curves))

    t = HTML.read_text(encoding="utf-8")
    old = "<tr><td>BENCH / B1_沪深300ETF持有</td><td class='up'>0.00%</td><td class='up'>0.00%</td><td class='down'>0.00%</td><td>0.000</td><td>-</td><td>0</td><td>-</td></tr>"
    def cls(v):
        return "up" if v > 0 else ("down" if v < 0 else "")
    new = ("<tr><td>BENCH / B1_沪深300ETF持有</td>"
           f"<td class='{cls(m['total_return'])}'>{m['total_return']*100:.2f}%</td>"
           f"<td class='{cls(m['annual_return'])}'>{m['annual_return']*100:.2f}%</td>"
           f"<td class='down'>{m['max_drawdown']*100:.2f}%</td>"
           f"<td>{m['sharpe']:.3f}</td><td>-</td><td>{m['round_trips']}</td><td>-</td></tr>")
    assert old in t, "HTML B1 row not found"
    HTML.write_text(t.replace(old, new), encoding="utf-8")

    print("B1 重算完成:", {k: m[k] for k in ("total_return", "annual_return", "max_drawdown", "sharpe", "round_trips", "final_equity")})
    print("年度:", m["yearly"])


if __name__ == "__main__":
    main()

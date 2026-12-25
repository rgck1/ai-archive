#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""幸存者偏差参数化压力测试（改进2，非真实历史ST面板，明确标注为假设stress）。

方法：对个股高收益策略的成交回合，以概率 p 抽选部分回合施加「ST/退市无法卖出」
stress（该回合收益率替换为 -30%），重新复利合成资金曲线，给出收益分布。
用途：量化「个股结果上界」对未知历史 ST/退市风险的敏感度，不构成真实历史还原。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import CAPITAL, DATA_START, EVAL_START, END, RNG_SEED, make_meta
from engine import Backtester, calc_metrics
from stock_data import load_stock_panel
from stock_aggressive import make_weights

OUT = Path(__file__).parent / "results"


def round_trips(trades: pd.DataFrame) -> pd.DataFrame:
    """FIFO 配对 BUY->SELL，返回每回合买入金额与净盈亏。"""
    by_code: Dict[str, List[Dict]] = {}
    out = []
    if trades.empty:
        return pd.DataFrame(out)
    for _, tr in trades.iterrows():
        c = tr["code"]
        by_code.setdefault(c, [])
        if tr["side"] == "BUY":
            by_code[c].append({"price": tr["price"], "shares": tr["shares"], "fee": tr["fee"],
                               "date": tr["date"]})
        else:
            q = int(tr["shares"])
            cost_basis = fee_buy = 0.0
            buy_date = tr["date"]
            while q > 0 and by_code[c]:
                rec = by_code[c][0]
                take = min(q, rec["shares"])
                fee_buy += rec["fee"] * take / rec["shares"]
                cost_basis += rec["price"] * take
                buy_date = rec["date"]
                rec["shares"] -= take
                q -= take
                if rec["shares"] <= 0:
                    by_code[c].pop(0)
            pnl = tr["price"] * tr["shares"] - cost_basis - fee_buy - tr["fee"]
            out.append({"buy_date": buy_date, "sell_date": tr["date"],
                        "buy_amount": cost_basis, "pnl": pnl})
    return pd.DataFrame(out)


def compound(rt: pd.DataFrame, hit_mask: np.ndarray, loss_rate: float = 0.30) -> Dict:
    eq = CAPITAL
    peak = eq
    mdd = 0.0
    pnls = rt["pnl"].to_numpy()
    bases = rt["buy_amount"].to_numpy()
    for i, (p, b) in enumerate(zip(pnls, bases)):
        p = -b * loss_rate if hit_mask[i] else p
        eq = max(1.0, eq + p)
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    return {"total_return": round(eq / CAPITAL - 1, 4), "max_drawdown": round(mdd, 4)}


def main():
    panel, _ = load_stock_panel(DATA_START, END)
    cal = sorted(set().union(*[set(d.index.strftime("%Y-%m-%d")) for d in panel.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    codes = sorted(panel.keys())
    close = pd.DataFrame({c: panel[c]["close"].reindex(cal).ffill().values.astype(float) for c in codes}, index=cal)
    vol = pd.DataFrame({c: panel[c]["volume"].reindex(cal).ffill().values.astype(float) for c in codes}, index=cal)
    weights = make_weights(close, vol, cal, 20, "M", 1, abs_filter=False, mode="reversal")
    bt = Backtester(panel, capital=CAPITAL, calendar=eval_cal, is_etf=False)
    r = bt.run(weights, "S11_20日反转Top1")
    base_m = calc_metrics(r["equity"], r["trades"], CAPITAL)
    rt = round_trips(r["trades"])
    n = len(rt)
    rng = np.random.default_rng(RNG_SEED)
    stress = {}
    for p in (0.02, 0.05, 0.10):
        sims = []
        for _ in range(100):
            mask = rng.random(n) < p
            sims.append(compound(rt, mask))
        tr = [x["total_return"] for x in sims]
        dd = [x["max_drawdown"] for x in sims]
        f = lambda a, q: round(float(np.percentile(a, q)), 4)
        stress[f"p={p:.0%}"] = {
            "hit_prob_per_round": p, "loss_rate_when_hit": 0.30, "n_rounds": n, "n_sims": 100,
            "total_return_quantiles": {"P5": f(tr, 5), "P25": f(tr, 25), "P50": f(tr, 50),
                                       "P75": f(tr, 75), "P95": f(tr, 95)},
            "max_drawdown_median": f(dd, 50), "max_drawdown_worst": f(dd, 0),
            "prob_return_below_0": round(float(np.mean(np.array(tr) < 0)), 4),
        }
        print(f"stress p={p:.0%}: 中位收益={f(tr,50):.2%} P5={f(tr,5):.2%} "
              f"中位回撤={f(dd,50):.2%} 亏损概率={stress[f'p={p:.0%}']['prob_return_below_0']:.1%}")

    payload = {"meta": make_meta("survivorship_stress.py", {
        "strategy": "S11_个股反转20日月频Top1", "n_rounds": n,
        "nature": "参数化假设压力测试，非真实历史ST/退市面板还原",
        "note": "本地仅持有当前时点名称清单；退市股历史行情缺失，真实幸存者偏差程度无法精确计量",
    }), "base": {k: base_m[k] for k in ("total_return", "max_drawdown", "round_trips")},
        "stress": stress}
    (OUT / "survivorship_stress_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/survivorship_stress_report.json")


if __name__ == "__main__":
    main()

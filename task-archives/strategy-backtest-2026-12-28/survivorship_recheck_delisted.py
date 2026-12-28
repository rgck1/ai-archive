#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用实际补齐的退市股前复权日线，重估小市值轮动策略的幸存者偏差。
退市股无历史总市值（stock_value_em 不提供），无法直接把它们放回按市值排序的选股池；
因此改为事件研究：统计 2021+ 主板退市股在退市前 60/120/250 日的真实跌幅，
据此替换此前 survivorship_bias_estimate.json 中的假设跌幅，给出实测口径的年化拖累区间。
"""
import json, re
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
SUP = ROOT / "output" / "wudim_data" / "supplement"
STOCK_DIR = ROOT / "output" / "wudim_data" / "mainboard_stocks"
OUT = ROOT / "survivorship_bias_measured.json"


def main():
    pit = json.loads((SUP / "pit_status.json").read_text(encoding="utf-8"))
    basic = pit["basic"]
    rows = []
    for code, info in basic.items():
        od = str(info.get("outDate") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", od) or od < "2021-01-01":
            continue
        if not (code.startswith(("60", "00"))):
            continue
        f = STOCK_DIR / f"{code}_daily.csv"
        if not f.exists():
            continue
        df = pd.read_csv(f)
        df = df[df["date"] <= od].sort_values("date")
        if len(df) < 60:
            continue
        c = df["close"].astype(float).values
        row = {"code": code, "name": info.get("name", ""), "outDate": od,
               "last_date": df["date"].iloc[-1], "bars": len(c)}
        for w in (60, 120, 250):
            if len(c) > w:
                row[f"ret_pre{w}"] = float(c[-1] / c[-1 - w] - 1.0)
            else:
                row[f"ret_pre{w}"] = float(c[-1] / c[0] - 1.0)
        rows.append(row)
    r = pd.DataFrame(rows)
    if r.empty:
        print("no delisted samples")
        return
    stats = {}
    for w in (60, 120, 250):
        s = r[f"ret_pre{w}"]
        stats[f"pre{w}d"] = {"n": int(s.notna().sum()), "mean": round(float(s.mean()), 4),
                             "median": round(float(s.median()), 4),
                             "p25": round(float(s.quantile(0.25)), 4),
                             "p75": round(float(s.quantile(0.75)), 4)}
    by_year = {str(y): int(n) for y, n in r["outDate"].str[:4].value_counts().sort_index().items()}
    # 以 2021+ 实际退市股在退市前 60 日真实跌幅替代原参数化假设跌幅
    # 保守情景：组合按 A 股主板年均退市率 2%/年 暴露于退市股，且仅在最后 60 日承受该跌幅
    annual_delist_rate = 0.02
    loss_60 = abs(stats["pre60d"]["mean"])
    drag = annual_delist_rate * loss_60
    base = json.loads((ROOT / "survivorship_bias_estimate.json").read_text(encoding="utf-8"))
    adjusted = {}
    for sid, sc in base["scenarios"].items():
        orig = sc["悲观"]["base_ann"]
        adjusted[sid] = {
            "base_ann_measured": round(orig, 4),
            "measured_annual_drag": round(drag, 4),
            "measured_ann": round(orig - drag, 4),
            "still_positive": bool(orig - drag > 0),
        }
    out = {
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sample": len(r),
        "delist_years": by_year,
        "ret_stats": stats,
        "annual_delist_rate_assumption": annual_delist_rate,
        "measured_loss_proxy": round(loss_60, 4),
        "measured_annual_drag": round(drag, 4),
        "strategy_adjustment": adjusted,
        "note": [
            "退市股历史总市值在 stock_value_em 不可得，无法直接把退市股放回按市值排序的选股池做完整重跑",
            "本表用已补齐的 2021+ 主板退市股真实前复权行情测算退市前跌幅，替换原假设跌幅",
            "年化拖累 = 年均退市率 × 退市前 60 日平均跌幅；仅作量级校验，非精确组合净值重算",
        ],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "ret_stats"}, ensure_ascii=False, indent=2))
    print("ret_stats", stats)


if __name__ == "__main__":
    main()

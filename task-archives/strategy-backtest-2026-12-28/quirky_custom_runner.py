#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
奇葩策略实验室 · 新增策略统一口径复现器

用法： python quirky_custom_runner.py <spec.json>
spec.json 示例：
{
  "id": "U01", "name": "低开>3%次日反抽", "cat": "隔夜开盘",
  "source": "用户自定义", "url": "", "rule": "open_gap<-0.03 且成交额≥3000万，T+1开盘买持3日",
  "template": "gap_lt", "params": {"thresh": -0.03, "min_amount": 3e7},
  "hold_days": 3, "stop_loss": -0.05, "take_profit": 0.06
}
支持 template：gap_gt / gap_lt / pct_range / ret5_lt / ret5_gt /
               code_ending / code_not_ending / calendar_weekday / vol_ratio_lt
"""
import json
import sys
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quirky_strategies_backtest as Q

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "quirky_strategies_results.json"


def build_signal_rows(p, spec):
    ev = Q.eval_slice(p)
    tpl = spec["template"]
    prm = spec.get("params", {})
    min_amt = float(prm.get("min_amount", 3e7))
    m = ev[ev["amount"] >= min_amt]
    if tpl == "gap_gt":
        m = m[m["open_gap"] > float(prm["thresh"])]
    elif tpl == "gap_lt":
        m = m[m["open_gap"] < float(prm["thresh"])]
    elif tpl == "pct_range":
        m = m[m["pctChg"].between(float(prm["lo"]), float(prm["hi"]))]
    elif tpl == "ret5_lt":
        m = m[m["ret5"] < float(prm["thresh"])]
    elif tpl == "ret5_gt":
        m = m[m["ret5"] > float(prm["thresh"])]
    elif tpl == "code_ending":
        m = m[m["code"].str.endswith(str(prm["digit"]))]
    elif tpl == "code_not_ending":
        m = m[~m["code"].str.endswith(str(prm["digit"]))]
    elif tpl == "vol_ratio_lt":
        m = m[m["vol_ratio5"] < float(prm["thresh"])]
    elif tpl == "calendar_weekday":
        days = [int(x) for x in prm["weekdays"]]
        m = m[m["date"].dt.weekday.isin(days)]
    else:
        raise ValueError(f"unsupported template: {tpl}")
    return [(d, c, float(s)) for d, c, s in zip(m["date"], m["code"], m["amt_rank"])]


def run(spec_path: Path):
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    p, _ = Q.prepare()
    dates = sorted(d for d in p["date"].unique()
                   if pd.Timestamp(Q.EVAL_START) <= d <= pd.Timestamp(Q.EVAL_END))
    sig = build_signal_rows(p, spec)
    eq, tr = Q.sim_signals(p, dates, sig, spec["id"],
                           hold_days=int(spec.get("hold_days", 1)),
                           stop_loss=spec.get("stop_loss"),
                           take_profit=spec.get("take_profit"),
                           buy_gap=(spec.get("buy_gap_lo"), spec.get("buy_gap_hi", 0.097)))
    m = Q.calc_metrics(eq, tr, spec["id"])
    m.update({k: spec.get(k, "") for k in ("name", "cat", "source", "url", "rule", "note")})
    m["custom"] = True
    m["template"] = spec["template"]
    m["params"] = spec.get("params", {})

    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    data["results"] = [r for r in data["results"] if r["id"] != spec["id"]]
    data["results"].append(m)
    data["curves"][spec["id"]] = [dict(date=d.strftime("%Y-%m-%d"), equity=round(float(v), 2))
                                  for d, v in zip(eq["date"], eq["equity"])]
    data["custom_specs"] = {k: v for k, v in data.get("custom_specs", {}).items() if k != spec["id"]}
    data["custom_specs"][spec["id"]] = spec

    bench = data["meta"]["benchmark"]
    valid = [r for r in data["results"] if not r["id"].startswith("BENCH")]
    for r in valid:
        sh_s = max(0, min(25, (r["sharpe"] + 1.0) / 2.0 * 25))
        st_s = r["stability_score"] * 0.20
        an_s = max(0, min(20, (r["ann_return"] + 0.3) / 0.6 * 20))
        dd_s = max(0, min(20, (1 + r["max_drawdown"]) * 20))
        ex_s = max(0, min(15, (r["ann_return"] - bench["ann_return"] + 0.3) / 0.6 * 15))
        r["effectiveness_score"] = round(sh_s + st_s + an_s + dd_s + ex_s, 1)
        r["excess_ann_vs_bench"] = round(r["ann_return"] - bench["ann_return"], 4)
        r["beat_bench"] = bool(r["ann_return"] > bench["ann_return"] and r["sharpe"] > bench["sharpe"])
    ranking = sorted(valid, key=lambda x: x["effectiveness_score"], reverse=True)
    for i, r in enumerate(ranking, 1):
        r["rank"] = i
    data["ranking"] = [r["id"] for r in ranking]
    data["meta"]["last_custom_run"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    RESULTS.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "id": spec["id"], "metrics": m}, ensure_ascii=False))
    return m


if __name__ == "__main__":
    run(Path(sys.argv[1]))

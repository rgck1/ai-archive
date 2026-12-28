#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
幸存者偏差影响测算：小市值策略（S04/S05）收益中有多少来自「退市股未被纳入」。

方法：
  1) 统计本地日线库覆盖的股票中，历史上被交易所列为退市的数量
  2) 按 S04 的选股规则回溯「若退市股也在池内会怎样」的量级：
     - 退市股数量 / 池内股票数量 → 缺失比例
     - A 股年化退市率（历史经验区间 1%~3%/年）
     - 退市股平均跌幅（-50%~-90%，含退市整理期）
  3) 在组合年化上做敏感性扣减，输出「悲观/中性/乐观」三档修正后年化
"""
import json
import os
from pathlib import Path

import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
SUP = ROOT / "output" / "wudim_data" / "supplement"
RES = ROOT / "supplemented_strategies_results.json"
OUT = ROOT / "survivorship_bias_estimate.json"

# A 股主板年均退市率与退市股跌幅的经验区间（用于三档情景）
SCENARIOS = {
    "悲观": dict(delist_rate=0.03, avg_drop=-0.70),
    "中性": dict(delist_rate=0.02, avg_drop=-0.60),
    "乐观": dict(delist_rate=0.01, avg_drop=-0.50),
}


def main():
    d = json.loads(RES.read_text(encoding="utf-8"))
    results = {r["id"]: r for r in d["results"]}

    # ---- 1) 退市名单规模 ----
    dl = json.loads((SUP / "delisted.json").read_text(encoding="utf-8"))
    n_sh = len(dl.get("sh", []))
    n_sz = len(dl.get("sz", []))
    n_delisted = n_sh + n_sz

    # ---- 2) 本地日线池覆盖 ----
    base = ROOT / "output" / "wudim_data" / "mainboard_stocks"
    pool_codes = set()
    if base.is_dir():
        for f in os.listdir(base):
            if f.endswith("_daily.csv"):
                pool_codes.add(f.replace("_daily.csv", ""))
    # 退市名单中在本地池里的（说明历史数据保留了这一只）
    delisted_codes = set()
    for mkt, rows in dl.items():
        for r in rows:
            c = str(r.get("公司代码") or r.get("证券代码") or "").strip()
            if c:
                delisted_codes.add(c)
    covered_delisted = delisted_codes & pool_codes
    missing_delisted = delisted_codes - pool_codes

    out = {
        "universe_size": len(pool_codes),
        "delisted_total": n_delisted,
        "delisted_sh": n_sh,
        "delisted_sz": n_sz,
        "delisted_with_local_data": len(covered_delisted),
        "delisted_missing_local_data": len(missing_delisted),
        "missing_ratio_vs_pool": (len(missing_delisted) / max(len(pool_codes), 1)),
        "scenarios": {},
        "notes": [
            "本地日线池不含退市股行情，因此小市值轮动在历史上无法买入已退市股票",
            "退市股的缺失会系统性抬高小市值策略的回测收益（幸存者偏差）",
            "三档情景按 A 股主板历史年均退市率与退市股平均跌幅估算对组合年化的拖累",
        ],
    }

    # ---- 3) 对 S04/S05 的年化做三档扣减 ----
    # 扣减逻辑：每年组合中约 delist_rate 比例的持仓会在当年退市，
    # 其中平均亏损 avg_drop；组合每年因此多损失 delist_rate × |avg_drop| 的收益
    for sid in ("S04", "S05"):
        r = results.get(sid)
        if not r:
            continue
        base_ann = r["ann_return"]
        sc = {}
        for name, p in SCENARIOS.items():
            drag = p["delist_rate"] * abs(p["avg_drop"])
            adj = base_ann - drag
            sc[name] = {
                "base_ann": round(base_ann, 4),
                "annual_drag": round(drag, 4),
                "adjusted_ann": round(adj, 4),
                "still_positive": adj > 0,
            }
        out["scenarios"][sid] = sc

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1)[:1600])


if __name__ == "__main__":
    main()

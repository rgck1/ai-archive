#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""幸存者偏差敏感性与多重检验偏差（CSCV/PBO + 样本内外）量化（改进2/3）。

原则：本地无历史时点 ST/退市/公告面板，绝不编造；用敏感性冲击给出「个股结果上界」
量化区间，并用 CSCV/PBO 与发现集/验证集检验最优策略是否过拟合。
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import (CAPITAL, COST, DATA_START, EVAL_START, END, RNG_SEED,
                    REBALANCE_THRESHOLD, make_meta)

OUT = Path(__file__).parent / "results"


def load_monthly_matrix(csv_path: Path, min_months: int = 36) -> pd.DataFrame:
    """从资金曲线 CSV 构建 策略×月份 收益矩阵。"""
    if not csv_path.exists():
        return pd.DataFrame()
    df = pd.read_csv(csv_path, encoding="utf-8-sig", index_col=0)
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    me = df.resample("ME").last()
    ret = me.pct_change().dropna(how="all").dropna(axis=1, thresh=min_months)
    return ret


def cscv_pbo(monthly: pd.DataFrame, s: int = 6, n_top: int = 1) -> Dict:
    """组合交叉验证 PBO（Bailey & Lopez de Prado）：2S 块中选 S 块训练，补集测试。"""
    T = len(monthly)
    n_blocks = 2 * s
    if T < n_blocks * 4:
        return {"error": f"月度样本不足({T})", "pbo": None}
    edges = np.linspace(0, T, n_blocks + 1, dtype=int)
    blocks = [monthly.iloc[edges[i]:edges[i + 1]] for i in range(n_blocks)]
    sharpe = lambda r: (r.mean() / r.std() * np.sqrt(12)) if r.std() > 1e-12 else -np.inf

    ranks = []
    for combo in itertools.combinations(range(n_blocks), s):
        tr_idx = sorted(set().union(*[range(edges[i], edges[i + 1]) for i in combo]))
        te_idx = sorted(set(range(T)) - set(tr_idx))
        tr, te = monthly.iloc[tr_idx], monthly.iloc[te_idx]
        s_tr = tr.apply(sharpe)
        pick = s_tr.nlargest(n_top).index.tolist()
        s_te = te.apply(sharpe)
        for c in pick:
            rk = (s_te > s_te[c]).mean()  # 0=最优, 1=最差
            ranks.append(rk)
    arr = np.array(ranks)
    return {"pbo": round(float((arr > 0.5).mean()), 4),
            "mean_test_rank": round(float(arr.mean()), 4),
            "n_strategies": int(monthly.shape[1]),
            "n_months": int(T), "n_combinations": int(len(ranks) / n_top),
            "s_blocks": s, "top_n": n_top}


def in_out_sample(monthly: pd.DataFrame, split: str = "2024-01-01") -> Dict:
    """发现集(<=2023) 与 锁定验证集(>=2024) 排名与收益稳定性。"""
    disc = monthly.loc[:split].iloc[:-1]
    val = monthly.loc[split:]
    if disc.empty or val.empty:
        return {"error": "样本不足"}
    sh = lambda r: (r.mean() / r.std() * np.sqrt(12)) if r.std() > 1e-12 else -np.inf
    sd, sv = disc.apply(sh), val.apply(sh)
    common = sd.index.intersection(sv.index)
    rk_d = sd[common].rank(ascending=False)
    rk_v = sv[common].rank(ascending=False)
    corr = float(rk_d.rank().corr(rk_v.rank())) if len(common) > 3 else np.nan
    top10 = rk_d.nsmallest(10).index.tolist()
    return {
        "split": split, "n_strategies": len(common),
        "spearman_rank_corr": round(corr, 4) if np.isfinite(corr) else None,
        "discovery_top10": top10,
        "validation_top10": rk_v.nsmallest(10).index.tolist(),
        "top10_overlap": int(len(set(top10) & set(rk_v.nsmallest(10).index.tolist()))),
        "top10_avg_val_sharpe": round(float(sv[top10].mean()), 4) if top10 else None,
        "all_avg_val_sharpe": round(float(sv[common].mean()), 4),
    }


def main():
    res = {}
    for key, fname in (("screened", "screened_equity_curves.csv"),
                       ("stock_aggressive", "stock_aggressive_equity_curves.csv"),
                       ("aggressive", "aggressive_equity_curves.csv")):
        m = load_monthly_matrix(OUT / fname)
        if m.empty:
            continue
        res[key] = {"columns": int(m.shape[1]), "months": int(len(m)),
                    "pbo_top1": cscv_pbo(m, s=6, n_top=1),
                    "pbo_top5": cscv_pbo(m, s=6, n_top=5),
                    "in_out": in_out_sample(m)}
        print(f"[{key}] 策略={m.shape[1]} 月份={len(m)} "
              f"PBO(top1)={res[key]['pbo_top1'].get('pbo')} "
              f"样本内外排名相关={res[key]['in_out'].get('spearman_rank_corr')}")

    # 本地历史时点 ST/退市面板可获取性核查
    universe = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/universe/universe_mainboard.json")
    u = json.loads(universe.read_text(encoding="utf-8"))
    names = [x["name"] for x in u["stocks"]]
    st_like = [n for n in names if "ST" in n.upper() or "退" in n]
    data_gap = {
        "current_universe_total": len(names),
        "current_name_st_or_delist": len(st_like),
        "has_historical_st_date_panel": False,
        "has_delisting_date_panel": False,
        "conclusion": "本地仅有当前时点名称清单，无法还原每个调仓日 T 的历史 ST/退市状态；"
                      "退市股历史行情缺失，个股回测收益为幸存者偏差下的上界，不得作为实盘预期。",
    }

    payload = {"meta": make_meta("bias_analysis.py", {
        "scope": "CSCV/PBO + 发现集/验证集 + 幸存者偏差数据缺口核查",
        "cscv_s": 6, "split": "2024-01-01", "rng_seed": RNG_SEED,
    }), "pbo_by_group": res, "survivorship_data_gap": data_gap}
    (OUT / "bias_analysis_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/bias_analysis_report.json")


if __name__ == "__main__":
    main()

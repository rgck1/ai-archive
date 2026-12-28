#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基于真实回测净值曲线的「正收益成立条件」扫描（第1层：全量条件归因）

不臆测、不强行归因：所有结论均来自 1449 日真实净值曲线与逐笔交易数。
市场状态由主基准 510300ETF 净值派生（前复权买入持有，净值∝指数）：
  bull     : close_proxy > MA200 且 60日涨幅 > +3%
  bear     : close_proxy < MA200 且 60日涨幅 < -3%
  sideways : 其余
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
W = 120  # 滚动窗口（交易日）
W2 = 250


def load_curves(fn):
    d = json.load(open(fn, encoding="utf-8"))
    res = {r["id"]: r for r in d["results"]}
    curves = {}
    for k, v in d["curves"].items():
        df = pd.DataFrame(v)
        df["date"] = pd.to_datetime(df["date"])
        curves[k] = df.sort_values("date").reset_index(drop=True)
    return d, res, curves


def ann_of(eq, start, end):
    """按交易日数折算年化"""
    seg = eq[(eq["date"] >= start) & (eq["date"] <= end)]
    if len(seg) < 2:
        return 0.0, 0
    r = seg["equity"].iloc[-1] / seg["equity"].iloc[0] - 1.0
    a = (1.0 + r) ** (252.0 / (len(seg) - 1)) - 1.0 if r > -1 else -1.0
    return float(a), len(seg)


def rolling_stats(eq, w):
    e = eq["equity"].to_numpy(dtype=float)
    d = eq["date"].to_numpy()
    if len(e) <= w:
        return dict(n=0, pos=0, pos_rate=0.0, best=None, worst=None, median=0.0)
    vals = (e[w:] / e[:-w]) ** (252.0 / w) - 1.0
    vals = np.where(e[:-w] > 0, vals, -1.0)
    n = len(vals)
    pos = int((vals > 0).sum())
    bi = int(np.argmax(vals))
    wi = int(np.argmin(vals))
    return dict(
        n=n, pos=pos, pos_rate=round(pos / n, 4),
        median=round(float(np.median(vals)), 4),
        best=dict(start=str(pd.Timestamp(d[bi]).date()),
                  end=str(pd.Timestamp(d[bi + w]).date()),
                  ann=round(float(vals[bi]), 4)),
        worst=dict(start=str(pd.Timestamp(d[wi]).date()),
                   end=str(pd.Timestamp(d[wi + w]).date()),
                   ann=round(float(vals[wi]), 4)),
    )


def up_swings(eq, min_days=40):
    """从局部净值低点到其后新高的连续上升段，用于给出具体起止区间"""
    e = eq["equity"].to_numpy(dtype=float)
    d = eq["date"].to_numpy()
    swings = []
    trough = 0
    peak = 0
    for i in range(1, len(e)):
        if e[i] >= e[peak]:
            peak = i
        elif e[i] < e[trough]:
            # 记此前 trough->peak 上升段
            if peak - trough >= min_days:
                a, n = ann_of(eq, d[trough], d[peak])
                swings.append(dict(start=str(pd.Timestamp(d[trough]).date()),
                                   end=str(pd.Timestamp(d[peak]).date()),
                                   days=n, ann=round(a, 4),
                                   total=round(float(e[peak] / e[trough] - 1), 4)))
            trough = i
            peak = i
    if peak - trough >= min_days:
        a, n = ann_of(eq, d[trough], d[peak])
        swings.append(dict(start=str(pd.Timestamp(d[trough]).date()),
                           end=str(pd.Timestamp(d[peak]).date()),
                           days=n, ann=round(a, 4),
                           total=round(float(e[peak] / e[trough] - 1), 4)))
    return sorted(swings, key=lambda x: -x["ann"])[:5]


def main():
    qd, qres, qcur = load_curves(ROOT / "quirky_strategies_results.json")
    cd, cres, ccur = load_curves(ROOT / "classic_strategies_results.json")
    bench = ccur["BENCH"].copy()
    eq0 = bench["equity"].to_numpy(dtype=float)
    bench["close_proxy"] = eq0 / eq0[0]
    bench["ma200"] = bench["close_proxy"].rolling(200, min_periods=200).mean()
    bench["ret60"] = bench["close_proxy"] / bench["close_proxy"].shift(60) - 1.0
    def regime(row):
        if pd.isna(row["ma200"]) or pd.isna(row["ret60"]):
            return "sideways"
        if row["close_proxy"] > row["ma200"] and row["ret60"] > 0.03:
            return "bull"
        if row["close_proxy"] < row["ma200"] and row["ret60"] < -0.03:
            return "bear"
        return "sideways"
    bench["regime"] = bench.apply(regime, axis=1)
    reg_by_date = dict(zip(bench["date"], bench["regime"]))
    bench_daily = dict(zip(bench["date"], bench["equity"].pct_change().fillna(0.0)))
    dates = bench["date"].tolist()
    print("[regime days]", bench["regime"].value_counts().to_dict())

    all_items = []
    for src, d, res, cur in (("quirky", qd, qres, qcur), ("classic", cd, cres, ccur)):
        for r in res.values():
            if r["id"] in ("BENCH", "BENCH_EQ"):
                continue
            all_items.append((src, r, cur.get(r["id"])))

    out = []
    for src, r, eq in all_items:
        if eq is None or len(eq) < 100:
            continue
        eq = eq.copy()
        eq["ret"] = eq["equity"].pct_change().fillna(0.0)
        eq["regime"] = eq["date"].map(reg_by_date)
        # 年度收益
        eq["year"] = eq["date"].dt.year
        yr = eq.groupby("year")["equity"].agg(["first", "last"])
        yr_ret = (yr["last"] / yr["first"] - 1.0).to_dict()
        # 样本内/外
        is_a, is_n = ann_of(eq, pd.Timestamp("2021-01-04"), pd.Timestamp("2023-12-31"))
        oos_a, oos_n = ann_of(eq, pd.Timestamp("2024-01-01"), pd.Timestamp("2026-12-24"))
        # 市场状态分段
        seg = {}
        for st in ("bull", "bear", "sideways"):
            sub = eq[eq["regime"] == st]
            if len(sub) > 10:
                a = float((sub["equity"].iloc[-1] / sub["equity"].iloc[0]) ** (252.0 / (len(sub) - 1)) - 1.0)
                seg[st] = dict(ann=round(a, 4), days=int(len(sub)),
                               share=round(len(sub) / len(eq), 3))
            else:
                seg[st] = dict(ann=None, days=int(len(sub)), share=round(len(sub) / len(eq), 3))
        # 滚动窗口 + 最佳窗口对应的基准同期
        r120 = rolling_stats(eq, W)
        r250 = rolling_stats(eq, W2)
        for rs in (r120, r250):
            if rs["best"]:
                ba, _ = ann_of(bench, rs["best"]["start"], rs["best"]["end"])
                rs["best"]["bench_ann"] = round(ba, 4)
        # 成本拖累近似（单笔往返 0.25% × 单只约10%仓位）
        cost_drag = round(r["trade_count"] * (0.00025 * 2 + 0.0005 * 2 + 0.001) * 0.10, 4)
        out.append(dict(
            src=src, id=r["id"], name=r["name"], cat=r["cat"],
            ann_return=r["ann_return"], total_return=r["total_return"],
            max_drawdown=r["max_drawdown"], sharpe=r["sharpe"],
            trade_count=r["trade_count"], is_ann=round(is_a, 4), is_days=is_n,
            oos_ann=round(oos_a, 4), oos_days=oos_n,
            yearly_returns={str(k): round(float(v), 4) for k, v in yr_ret.items()},
            pos_years=[str(k) for k, v in yr_ret.items() if v > 0],
            regime_segments=seg,
            roll120=r120, roll250=r250,
            up_swings=up_swings(eq),
            cost_drag_approx=cost_drag,
            rule=r["rule"], note=r.get("note", ""),
            verifiability=r.get("verifiability", ""),
        ))

    payload = dict(
        generated_at=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        regime_definition="由510300ETF净值派生：收盘>MA200且60日涨幅>+3%为bull；收盘<MA200且60日涨幅<-3%为bear；其余sideways",
        regime_days=bench["regime"].value_counts().to_dict(),
        is_range="2021-01-04 ~ 2023-12-31", oos_range="2024-01-01 ~ 2026-12-24",
        roll_windows=[W, W2],
        strategies=out,
    )
    (ROOT / "profit_conditions_curve.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"[done] {len(out)} strategies -> profit_conditions_curve.json")
    for x in out:
        p120 = x["roll120"]["pos"]
        p250 = x["roll250"]["pos"]
        print(f"{x['id']:6s} {x['name'][:20]:20s} ann={x['ann_return']*100:+6.1f}% "
              f"IS={x['is_ann']*100:+6.1f}% OOS={x['oos_ann']*100:+6.1f}% "
              f"posYr={','.join(x['pos_years']) or '-':20s} "
              f"roll120+={p120:3d}/{x['roll120']['n']:3d} roll250+={p250:3d}/{x['roll250']['n']:3d} "
              f"cost~{x['cost_drag_approx']*100:5.1f}%")


if __name__ == "__main__":
    main()

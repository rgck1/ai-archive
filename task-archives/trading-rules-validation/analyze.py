# -*- coding: utf-8 -*-
"""规则结果汇总 + 市况分组分析。"""
import os, json
import numpy as np
import pandas as pd
from common import ROOT, OUT, perf, regime_table
from panel import Panel

reg = regime_table()
reg.index = pd.to_datetime(reg.index)
reg["crash"] = reg["ret20"] <= -0.08
reg["rally"] = reg["ret20"] >= 0.08


def ew_cum():
    p = Panel("stock")
    r = p.RET.where(p.valid).mean(axis=1).fillna(0.0)
    return (1 + r).cumprod()


def add_regime_cols(trades, datecol="entry_date"):
    tr = trades.copy()
    tr[datecol] = pd.to_datetime(tr[datecol])
    tr["lab"] = tr[datecol].map(reg["label"])
    tr["hvol"] = tr[datecol].map(reg["highvol"]).map({True: "高波动", False: "低波动"})
    tr["trend"] = tr[datecol].map(reg["trend"]).map({True: "趋势", False: "横盘"})
    tr["rev"] = tr[datecol].map(reg["reversal"]).map({True: "反转", False: "非反转"})
    tr["crash"] = tr[datecol].map(reg["crash"]).map({True: "急跌(20日≤-8%)", False: "非急跌"})
    tr["rally"] = tr[datecol].map(reg["rally"]).map({True: "急涨(20日≥+8%)", False: "非急涨"})
    return tr


def regime_trade_table(trades, rules, dims=("lab", "hvol", "trend", "rev", "crash", "rally"), extra=None):
    rows = []
    t = add_regime_cols(trades)
    if extra is not None:
        t = t.merge(extra, on=["规则"], how="left") if isinstance(extra, pd.DataFrame) else t
    for code in rules:
        g0 = t[t["规则"] == code]
        if len(g0) == 0:
            continue
        for d in dims:
            for k, g in g0.groupby(d):
                ex = g["超额"] if "超额" in g.columns else None
                rows.append({"规则": code, "维度": {"lab": "市况", "hvol": "波动", "trend": "趋势", "rev": "反转", "crash": "急跌", "rally": "急涨"}[d],
                             "分组": k, "次数": len(g), "平均收益": g["ret"].mean(), "胜率": (g["ret"] > 0).mean(),
                             **({"平均超额": ex.mean(),
                                 "超额t": ex.mean() / ex.std(ddof=1) * np.sqrt(len(ex)) if len(ex) > 2 else np.nan} if ex is not None else {})})
    return pd.DataFrame(rows)


def regime_timing(daily, bench="T01"):
    rows = []
    for code in daily.columns:
        r = daily[code].reindex(reg.index).fillna(0.0)
        labcol = reg["label"] if "label" in reg.columns else reg["lab"]
        for d, mp in [("label", {"牛市": "牛市", "熊市": "熊市", "震荡": "震荡"}), ("highvol", {True: "高波动", False: "低波动"}),
                      ("trend", {True: "趋势", False: "横盘"}), ("reversal", {True: "反转", False: "非反转"})]:
            for k in mp:
                mask = (reg[d] if d != "label" else labcol) == k
                x = r[mask.values]
                if len(x) < 20:
                    continue
                rows.append({"规则": code, "维度": ("市况" if d == "label" else {"highvol": "波动", "trend": "趋势", "reversal": "反转"}[d]),
                             "分组": mp[k], "天数": len(x), "年化": (1 + x).prod() ** (252 / len(x)) - 1,
                             "日胜率": (x > 0).mean(), "日均收益": x.mean()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ew = ew_cum()
    ew_ret = ew.pct_change().fillna(0.0)

    # ---------- 入场族 ----------
    te = pd.read_csv(f"{OUT}/trades_entry.csv", parse_dates=["entry_date", "exit_date"])
    te["mkt"] = ew.reindex(te["exit_date"]).values / ew.reindex(te["entry_date"]).values - 1
    te["超额"] = te["ret"] - te["mkt"]
    te.to_csv(f"{OUT}/trades_entry_ex.csv", index=False, encoding="utf-8-sig")
    codes_e = sorted(te["规则"].unique())
    rt_e = regime_trade_table(te, codes_e)
    rt_e.to_csv(f"{OUT}/regime_entry.csv", index=False, encoding="utf-8-sig")

    # ---------- 出场族 ----------
    tx = pd.read_csv(f"{OUT}/trades_exit.csv", parse_dates=["entry_date", "exit_date"])
    tx["超额"] = tx["ret"] - (ew.reindex(tx["exit_date"]).values / ew.reindex(tx["entry_date"]).values - 1)
    tx.to_csv(f"{OUT}/trades_exit_ex.csv", index=False, encoding="utf-8-sig")
    codes_x = sorted(tx["规则"].unique())
    rt_x = regime_trade_table(tx, codes_x)
    rt_x.to_csv(f"{OUT}/regime_exit.csv", index=False, encoding="utf-8-sig")

    # ---------- 择时族 ----------
    td = pd.read_csv(f"{OUT}/timing_daily_ret.csv", parse_dates=["date"]).set_index("date")
    rt_t = regime_timing(td)
    rt_t.to_csv(f"{OUT}/regime_timing.csv", index=False, encoding="utf-8-sig")

    # ---------- 汇总 ----------
    re_ = pd.read_csv(f"{OUT}/res_entry.csv")
    rx_ = pd.read_csv(f"{OUT}/res_exit.csv")
    rt = pd.read_csv(f"{OUT}/res_timing.csv")
    rx2 = pd.read_csv(f"{OUT}/res_extra.csv")

    ex_by_rule = te.groupby("规则")[["超额"]].mean().reset_index().rename(columns={"规则": "编号"})
    ex_t = te.groupby("规则")["超额"].apply(lambda s: s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if len(s) > 2 else np.nan)
    ex_by_rule = ex_by_rule.merge(ex_t.rename("超额t").reset_index().rename(columns={"规则": "编号"}), on="编号", how="left")
    re_ = re_.merge(ex_by_rule, on="编号", how="left")
    ex_x = tx.groupby("规则")["超额"].agg(["mean", "count", "std"]).reset_index()
    ex_x["超额t"] = ex_x["mean"] / (ex_x["std"] / np.sqrt(ex_x["count"]))
    ex_x = ex_x.rename(columns={"规则": "编号", "mean": "超额"})[["编号", "超额", "超额t"]]
    rx_ = rx_.merge(ex_x, on="编号", how="left")

    allr = pd.concat([re_, rx_, rt, rx2], ignore_index=True, sort=False)
    allr.to_csv(f"{OUT}/rule_backtest_results.csv", index=False, encoding="utf-8-sig")
    print(allr.shape)
    print("entry 超额排序:")
    print(re_[["编号", "规则", "年化", "最大回撤", "夏普", "次数", "胜率", "盈亏比", "平均收益", "超额"]].sort_values("超额", ascending=False)
          .assign(年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
                  夏普=lambda d: d.夏普.round(2), 胜率=lambda d: (d.胜率 * 100).round(0),
                  盈亏比=lambda d: d.盈亏比.round(2), 平均收益=lambda d: (d.平均收益 * 100).round(2),
                  超额=lambda d: (d.超额 * 100).round(2)).to_string(index=False))
    print("\n出场族 按市况(平均收益%):")
    print((rt_x[rt_x.维度 == "市况"].pivot_table(index="规则", columns="分组", values="平均收益") * 100).round(2).to_string())
    print("\n入场族 按市况(超额%):")
    if "平均超额" in rt_e.columns:
        print((rt_e[rt_e.维度 == "市况"].pivot_table(index="规则", columns="分组", values="平均超额") * 100).round(2).to_string())
    print("\n择时族 按市况(年化%):")
    print((rt_t[rt_t.维度 == "市况"].pivot_table(index="规则", columns="分组", values="年化") * 100).round(1).to_string())

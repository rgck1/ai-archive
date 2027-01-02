# -*- coding: utf-8 -*-
"""补充单标的测试（以510300/沪深300指数为对象）：恐慌买入、黄金坑、恐慌卖出。"""
import numpy as np, pandas as pd
from common import OUT, perf, trade_stats, load_index, COST_ETF_BUY, COST_ETF_SELL
from panel import Panel
from sim import sim_asset

if __name__ == "__main__":
    pe = Panel("etf")
    C = pe.C["510300"]; O = pe.O["510300"]
    idx = load_index("sh000300")["close"].reindex(pe.dates).ffill()
    r_idx = idx.pct_change()
    hh250 = idx.rolling(250, min_periods=250).max()
    ok = C.notna() & O.notna()
    rows = []
    tests = [
        ("E30", "恐慌买：沪深300单日跌≥3%次日买510300持20日", (r_idx <= -0.03).fillna(False), None, "holdn", 20, "买入·低吸"),
        ("E31", "黄金坑：沪深300距250日高回撤≥15%且当日涨≥2%次日买510300", ((idx <= hh250 * 0.85) & (r_idx >= 0.02)).fillna(False), None, "holdn", 20, "买入·低吸"),
        ("X30", "恐慌卖：沪深300单日跌≥3%次日卖出510300，20日后买回", None, (r_idx <= -0.03).fillna(False), "panic", 20, "卖出·止损"),
    ]
    for code, name, esig, xsig, kind, n, cat in tests:
        es = (esig & ok).values if esig is not None else np.zeros(len(C), bool)
        xs = (xsig & ok).values if xsig is not None else np.zeros(len(C), bool)
        c = C.values; o = O.values
        if kind == "panic":
            # 自定义：持有；触发恐慌卖空仓 N 日后按当日收盘买回(次日开盘)
            cash = 1.0; units = 0.0; eq = np.ones(len(c)); cool = -1; pend_buy = True; trades = []
            for i in range(1, len(c)):
                if np.isfinite(o[i]):
                    if pend_buy and units == 0:
                        units = cash * (1 - COST_ETF_BUY) / o[i]; cash = 0.0; pend_buy = False; trades.append((i, o[i]))
                    elif xs[i - 1] and units > 0:
                        cash = units * o[i] * (1 - COST_ETF_SELL); units = 0.0; cool = i + n
                if cool >= 0 and i >= cool and units == 0:
                    pend_buy = True
                eq[i] = cash + units * (c[i] if np.isfinite(c[i]) else 0)
            m = perf(eq); ts = {"次数": np.nan, "胜率": np.nan, "盈亏比": np.nan, "平均收益": np.nan, "均持": np.nan}
        else:
            eq, td = sim_asset(o, np.nan_to_num(c), np.nan_to_num(c), c, pe.dates, es,
                               {"kind": "holdn", "n": n}, cb=COST_ETF_BUY, cs=COST_ETF_SELL)
            m = perf(eq); ts = trade_stats(td)
        rows.append({"编号": code, "规则": name, "类别": cat, "检验": "510300单标的/沪深300信号", "标的池": "510300",
                     "区间": "2013-2026", "年化": m["年化"], "累计": m["累计"], "最大回撤": m["最大回撤"],
                     "夏普": m["夏普"], "卡玛": m["卡玛"], **ts})
    # 基准：510300 买入持有（与上面同区间）
    from common import load_panel
    d = pe.raw["510300"]
    eq = (d["close"] / d["close"].iloc[0]).values
    m = perf(eq)
    rows.append({"编号": "T01-300", "规则": "基准：510300买入持有", "类别": "持有", "检验": "510300单标的", "标的池": "510300",
                 "区间": "2013-2026", "年化": m["年化"], "累计": m["累计"], "最大回撤": m["最大回撤"], "夏普": m["夏普"], "卡玛": m["卡玛"],
                 "次数": 1, "胜率": np.nan, "盈亏比": np.nan, "平均收益": np.nan, "均持": np.nan})
    # 月度横截面动量/短期反转（2010-2026，356只）
    from common import COST_STOCK_BUY, COST_STOCK_SELL
    p = Panel("stock"); C = p.C; dates = p.dates
    me = pd.Series(dates, index=dates).dt.to_period("M")
    last = ~me.duplicated(keep="last")
    mend = np.where(last.values)[0]
    for code, name, lookback, sign, cat in [
        ("E10", "横截面动量：过去60日涨幅前10%(月度调仓)", 60, 1, "买入·追涨"),
        ("E11", "横截面反转：过去20日跌幅前10%(月度调仓)", 20, -1, "买入·低吸")]:
        ret_l = (C / C.shift(lookback) - 1).values
        valid = p.valid.values & p.seasoned.values
        curve = []; eqv = 1.0; prev = None; tr = []
        for k in range(len(mend) - 1):
            i = mend[k]; j = mend[k + 1]
            r = np.where(valid[i], ret_l[i], np.nan)
            ok = np.isfinite(r) & valid[i] & valid[j]
            if ok.sum() < 60:
                curve.append(eqv); continue
            idx = np.where(ok)[0]; n = max(int(len(idx) * 0.1), 10)
            sel = idx[np.argsort(r[idx] * sign)][-n:]
            fwd = C.values[j, sel] / C.values[i, sel] - 1
            to = 0.0 if prev is None else 1 - len(set(sel) & prev) / n
            eqv *= (1 + fwd.mean() - to * (COST_STOCK_BUY + COST_STOCK_SELL))
            curve.append(eqv); prev = set(sel); tr.append(fwd.mean())
        cv = np.array(curve)
        yrs = len(cv) / 12.0
        m = {"年化": cv[-1] ** (1 / yrs) - 1, "累计": cv[-1] - 1,
             "最大回撤": (cv / np.maximum.accumulate(cv) - 1).min(), "夏普": np.nan, "卡玛": np.nan}
        m["夏普"] = (m["年化"]) / (np.diff(cv) / cv[:-1]).std() / np.sqrt(12) if len(cv) > 2 else np.nan
        m["卡玛"] = m["年化"] / abs(m["最大回撤"]) if m["最大回撤"] < 0 else np.nan
        tr = np.array(tr)
        rows.append({"编号": code, "规则": name, "类别": cat, "检验": "月度横截面十分组(等权,持有下月)", "标的池": "356只主板样本股",
                     "区间": "2010-2026", "年化": m["年化"], "累计": m["累计"], "最大回撤": m["最大回撤"], "夏普": m["夏普"],
                     "卡玛": m["卡玛"], "次数": len(tr), "胜率": (tr > 0).mean(),
                     "盈亏比": tr[tr > 0].mean() / abs(tr[tr < 0].mean()) if (tr < 0).any() else np.nan,
                     "平均收益": tr.mean(), "均持": 21})
    df = pd.DataFrame(rows)
    df.to_csv(f"{OUT}/res_extra.csv", index=False, encoding="utf-8-sig")
    print(df[["编号", "规则", "年化", "最大回撤", "夏普", "次数", "胜率", "盈亏比", "均持"]].assign(
        年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
        夏普=lambda d: d.夏普.round(2), 胜率=lambda d: (d.胜率 * 100).round(0)).to_string(index=False))

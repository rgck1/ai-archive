# -*- coding: utf-8 -*-
"""运行全部可量化规则的回测：入场族(槽位组合)、出场族(逐标的月度再入场)、ETF择时族、组合族。"""
import os, json, time, sys
import numpy as np
import pandas as pd
from common import (ROOT, OUT, perf, trade_stats, regime_table, load_index, COST_STOCK_BUY, COST_STOCK_SELL,
                    COST_ETF_BUY, COST_ETF_SELL)
from panel import Panel
from sim import sim_asset
from engine_slots import sim_slots

START = "2010-01-04"
END = "2026-12-31"


def build_regime():
    reg = regime_table()
    reg.index = pd.to_datetime(reg.index)
    return reg


def month_end_flags(dates):
    s = pd.Series(dates, index=dates)
    per = s.dt.to_period("M")
    last = ~per.duplicated(keep="last")
    return last.values


# ============ 入场族（横截面槽位组合） ============
def entry_signals(p, ind, reg):
    C = p.C; H = p.H; L = p.L; O = p.O; ma = p.ma
    r1 = ind["ret1"]
    S = {}
    S["E00"] = pd.DataFrame(True, index=C.index, columns=C.columns)
    S["E01"] = r1 >= 0.07
    S["E02"] = r1 >= 0.095
    ok3 = (r1 > 0) & (r1.shift(1) > 0) & (r1.shift(2) > 0)
    S["E03"] = ok3 & (C / C.shift(3) - 1 >= 0.06)
    S["E04"] = C > ind["hh20"]
    S["E05"] = C > ind["hh60"]
    S["E06"] = C > ind["hh250"]
    S["E07"] = (ma[5] > ma[20]) & (ma[5].shift(1) <= ma[20].shift(1))
    S["E08"] = (ma[5] > ma[10]) & (ma[10] > ma[20]) & (ma[20] > ma[60]) & (C > ma[20])
    S["E09"] = (C > ind["hh20"]) & (ind["vratio"] > 2.0)
    S["E12"] = r1 <= -0.05
    S["E13"] = (r1 < 0) & (r1.shift(1) < 0) & (r1.shift(2) < 0)
    S["E14"] = ind["rsi14"] < 30
    S["E15"] = C < ind["boll_low"]
    S["E16"] = C <= ind["hh60"] * 0.80
    S["E17"] = C < ma[250]
    S["E18"] = (ma[60] > ma[60].shift(20)) & (C > ma[60]) & (C >= ma[20]) & (C <= ma[20] * 1.02) & (r1 < 0)
    S["E19"] = (C > ma[60]) & (ma[60] > ma[60].shift(20)) & (C < O)
    S["E21"] = ((pd.concat([ma[5], ma[10], ma[20]]).groupby(level=0).max() /
                 pd.concat([ma[5], ma[10], ma[20]]).groupby(level=0).min() - 1) < 0.02) & (C > ind["hh20"]) & (ind["vratio"] > 1.5)
    S["E22"] = (ind["vratio"] > 1.5) & (r1 > 0.02)
    S["E26"] = (O > C.shift(1) * 1.02) & (C > O) & (r1 > 0.02)
    S["E28"] = (C <= ind["hh60"] * 0.80) & (C < O) & (ind["vratio"] < 0.7)
    for k in S:
        S[k] = S[k].fillna(False).astype(bool)
    return S


ENTRY_META = {
    "E00": ("基准：任意日买入持有20日(随机入场)", "基准"),
    "E01": ("追涨：单日涨幅≥7%", "买入·追涨"),
    "E02": ("追涨停：单日涨幅≥9.5%(涨停)", "买入·追涨"),
    "E03": ("三连阳：连涨3日且3日累计涨幅≥6%", "买入·追涨"),
    "E04": ("突破20日新高买入", "买入·追涨"),
    "E05": ("突破60日新高买入", "买入·追涨"),
    "E06": ("突破250日新高买入", "买入·追涨"),
    "E07": ("均线金叉：MA5上穿MA20", "买入·追涨"),
    "E08": ("均线多头排列(5>10>20>60)且价在MA20上", "买入·追涨"),
    "E09": ("放量突破：创20日新高且量>2倍20日均量", "买入·追涨"),
    "E12": ("接飞刀：单日大跌≥5%次日买", "买入·低吸"),
    "E13": ("连跌3日买入", "买入·低吸"),
    "E14": ("RSI14<30超卖买入", "买入·低吸"),
    "E15": ("跌破布林下轨买入", "买入·低吸"),
    "E16": ("距60日高点回撤≥20%买入", "买入·低吸"),
    "E17": ("跌破年线(MA250)买入", "买入·低吸"),
    "E18": ("上升趋势回踩MA20且收阴买入", "买入·低吸"),
    "E19": ("买阴不买阳：上升趋势中收阴线买入", "买入·低吸"),
    "E21": ("均线粘合后放量突破买入", "买入·追涨"),
    "E22": ("量价齐升：放量且涨>2%", "买入·追涨"),
    "E26": ("跳空高开>2%且收阳买入", "买入·追涨"),
    "E28": ("低位缩量阴线买入(回撤≥20%,缩量,收阴)", "买入·低吸"),
}


def run_entry_family(p, ind, reg, K=5, tradable=False):
    S = entry_signals(p, ind, reg)
    rows = []; trades_all = []; curves = {}
    # 槽位填充：在满足信号的候选股中“每日等概率随机”选（逐日独立随机矩阵，各规则共用→配对比较）
    # 原实现按成交额(amount20)从大到小填槽，会长期锁定 20 余只大盘股，使结果混入市值/流动性偏差，故改为随机。
    rng = np.random.default_rng(20270101)
    score = pd.DataFrame(rng.random(p.C.shape), index=p.C.index, columns=p.C.columns)
    mask = p.seasoned
    for code, sig in S.items():
        name, cat = ENTRY_META[code]
        r = {}
        for tag, hold in [("20日", 20), ("60日", 60)]:
            eq, td = sim_slots(p, sig, K=K, hold_n=hold, cb=COST_STOCK_BUY, cs=COST_STOCK_SELL, score=score, mask=mask,
                               tradable=tradable)
            m = perf(eq)
            if tag == "20日":
                curves[code] = eq
                r.update({"年化": m["年化"], "累计": m["累计"], "最大回撤": m["最大回撤"], "夏普": m["夏普"], "卡玛": m["卡玛"]})
                ts = trade_stats(td); r.update(ts)
                td["规则"] = code
                trades_all.append(td)
            else:
                r["年化_60日"] = m["年化"]
            if tag == "20日":
                eq_t, td_t = sim_slots(p, sig, K=K, hold_n=None, trail=0.10, cb=COST_STOCK_BUY, cs=COST_STOCK_SELL, score=score, mask=mask, tradable=tradable)
                r["年化_移动止损10"] = perf(eq_t)["年化"]
                eq20, td20 = sim_slots(p, sig, K=20, hold_n=20, cb=COST_STOCK_BUY, cs=COST_STOCK_SELL, score=score, mask=mask, tradable=tradable)
                r["年化_K20"] = perf(eq20)["年化"]
                r["回撤_K20"] = perf(eq20)["最大回撤"]
                r["夏普_K20"] = perf(eq20)["夏普"]
        rows.append({"编号": code, "规则": name, "类别": cat, "检验": "入场信号(K=5槽,持20日)", "标的池": "356只主板样本股",
                     "区间": "2010-2026", **r})
    return pd.DataFrame(rows), pd.concat(trades_all, ignore_index=True), curves


# ============ 出场族（逐标的，每月末空仓则次日开盘买入） ============
EXIT_SPECS = [
    ("X01", "固定止损 −5%", {"kind": "sl", "sl": 0.05}, "卖出·止损"),
    ("X02", "固定止损 −8%", {"kind": "sl", "sl": 0.08}, "卖出·止损"),
    ("X03", "固定止损 −10%", {"kind": "sl", "sl": 0.10}, "卖出·止损"),
    ("X04", "固定止损 −15%", {"kind": "sl", "sl": 0.15}, "卖出·止损"),
    ("X05", "固定止损 −20%", {"kind": "sl", "sl": 0.20}, "卖出·止损"),
    ("X06", "移动止损 从最高回撤8%", {"kind": "trail", "x": 0.08}, "卖出·止损"),
    ("X07", "移动止损 从最高回撤15%", {"kind": "trail", "x": 0.15}, "卖出·止损"),
    ("X08", "移动止损 从最高回撤20%", {"kind": "trail", "x": 0.20}, "卖出·止损"),
    ("X09", "跌破MA20卖出", {"kind": "ma", "w": 20}, "卖出·止损"),
    ("X10", "跌破MA60卖出", {"kind": "ma", "w": 60}, "卖出·止损"),
    ("X11", "跌破MA120卖出", {"kind": "ma", "w": 120}, "卖出·止损"),
    ("X12", "时间止损：持有20日", {"kind": "holdn", "n": 20}, "卖出·止损"),
    ("X13", "时间止损：持有60日", {"kind": "holdn", "n": 60}, "卖出·止损"),
    ("X14", "时间止损：持有120日", {"kind": "holdn", "n": 120}, "卖出·止损"),
    ("X15", "固定止盈 +10%", {"kind": "tp", "tp": 0.10}, "卖出·止盈"),
    ("X16", "固定止盈 +20%", {"kind": "tp", "tp": 0.20}, "卖出·止盈"),
    ("X17", "固定止盈 +30%", {"kind": "tp", "tp": 0.30}, "卖出·止盈"),
    ("X18", "固定止盈 +50%", {"kind": "tp", "tp": 0.50}, "卖出·止盈"),
    ("X19", "止盈+20%/止损−10%", {"kind": "tpsl", "tp": 0.20, "sl": 0.10}, "卖出·止盈止损"),
    ("X20", "止盈+10%/止损−10%", {"kind": "tpsl", "tp": 0.10, "sl": 0.10}, "卖出·止盈止损"),
    ("X21", "回本卖：亏10%后回到成本价卖", {"kind": "breakeven", "x": 0.10}, "卖出·止损"),
    ("X22", "不止损不止盈(买入后一直持有)", {"kind": "none"}, "持有"),
    ("X23", "跌破10日低点离场(海龟)", {"kind": "ll"}, "卖出·止损"),
    ("X24", "2.2ATR止损+10日低点离场(海龟)", {"kind": "turtle"}, "卖出·止损"),
    ("X25", "分批止盈：+20%卖半、+40%清", {"kind": "tp_part", "tp1": 0.20, "tp2": 0.40}, "卖出·止盈"),
    ("X26", "涨50%卖一半，剩余长持", {"kind": "tp_half", "tp1": 0.50}, "卖出·减仓"),
    ("X27", "涨20%卖一半，剩余移动止损10%", {"kind": "tp_trail", "tp1": 0.20, "x": 0.10}, "卖出·止盈"),
]


def _panel_indicator_dict(p):
    """为逐标的模拟器准备所需矩阵（numpy 加速）。"""
    return {w: p.ma[w].values for w in (20, 60, 120, 250)}


def _exit_job(args):
    spec, code, i0s, O, H, L, C, dates, me, ma_map, ll10, atr, reg_dates = args
    j = args[-1]
    return None


def run_exit_family(p, reg, tradable=False):
    dates = p.dates
    me = month_end_flags(dates)
    O = p.O.values; H = p.H.values; L = p.L.values; C = p.C.values
    ma = {w: p.ma[w].values for w in (20, 60, 120, 250)}
    ll10 = p.L.shift(1).rolling(10, min_periods=10).min().values
    pc = np.vstack([np.full((1, C.shape[1]), np.nan), C[:-1]])
    tr = np.nanmax(np.stack([H - L, np.abs(H - pc), np.abs(L - pc)]), axis=0)
    atr = pd.DataFrame(tr).rolling(14, min_periods=14).mean().values
    valid = p.valid.values
    first_valid = np.where(valid.any(axis=0), valid.argmax(axis=0), 0)
    CB = p.can_buy.values if tradable else None
    CS = p.can_sell.values if tradable else None
    OW = p.oneword_dn.values if tradable else None

    rows = []; trades_all = []; curves = {}
    for code, name, spec, cat in EXIT_SPECS:
        spec = dict(spec)
        if spec.get("kind") != "holdn":
            spec["hz"] = 250
        k = spec.get("kind")
        eq_all = []; tr_list = []
        for j in range(C.shape[1]):
            i0 = first_valid[j]
            if (~valid[i0:, j]).all() or valid[i0:, j].sum() < 300:
                continue
            o = pd.Series(O[i0:, j]).ffill().values
            h = pd.Series(H[i0:, j]).ffill().values
            l = pd.Series(L[i0:, j]).ffill().values
            c = pd.Series(C[i0:, j]).ffill().values
            if not np.isfinite(c).all():
                continue
            entry_sig = me[i0:]
            eq, td = sim_asset(o, h, l, c, dates[i0:], entry_sig, spec,
                               cb=COST_STOCK_BUY, cs=COST_STOCK_SELL,
                               ma=(ma[spec["w"]][i0:, j] if k == "ma" else None),
                               ll=(ll10[i0:, j] if k in ("ll", "turtle") else None),
                               atr=(atr[i0:, j] if k == "turtle" else None),
                               cbuy=(CB[i0:, j] if CB is not None else None),
                               csell=(CS[i0:, j] if CS is not None else None),
                               owdn=(OW[i0:, j] if OW is not None else None))
            s = pd.Series(eq, index=dates[i0:])
            eq_all.append(s)
            if td:
                tdf = pd.DataFrame(td); tdf["规则"] = code
                tr_list.append(tdf)
        mat = pd.concat(eq_all, axis=1).sort_index().ffill().fillna(1.0)
        daily = mat.pct_change().fillna(0.0).mean(axis=1)
        eqp = np.cumprod(1 + daily.values)
        m = perf(eqp)
        curves[code] = pd.Series(eqp, index=mat.index)
        td = pd.concat(tr_list, ignore_index=True) if tr_list else pd.DataFrame()
        ts = trade_stats(td)
        rows.append({"编号": code, "规则": name, "类别": cat, "检验": "出场规则(每月末空仓则买,最长持250日)",
                     "标的池": "356只主板样本股", "区间": "2010-2026", "年化": m["年化"], "累计": m["累计"],
                     "最大回撤": m["最大回撤"], "夏普": m["夏普"], "卡玛": m["卡玛"], **ts,
                     "交易次数": ts.get("次数")})
        trades_all.append(td)
    return pd.DataFrame(rows), pd.concat(trades_all, ignore_index=True), curves


# ============ ETF 择时族 ============
EQUITY_ETFS = ["510300", "510500", "159915", "510880", "515080", "512890", "510050", "512100", "159901"]
TIMING_SPECS = [
    ("T01", "买入持有(基准)", None, None, "持有"),
    ("T02", "MA200择时(线上持有线下空仓)", 200, 0.0, "仓位·择时"),
    ("T03", "MA60择时", 60, 0.0, "仓位·择时"),
    ("T04", "MA20择时", 20, 0.0, "仓位·择时"),
    ("T05", "MA120择时", 120, 0.0, "仓位·择时"),
    ("T06", "MA200+2%缓冲择时", 200, 0.02, "仓位·择时"),
]


def run_timing(pe, reg):
    dates = pe.dates
    rows = []; rets = {}
    C = pe.C; O = pe.O
    for code, name, w, buf, cat in TIMING_SPECS:
        cols = EQUITY_ETFS if code == "T01" else EQUITY_ETFS
        eqs = []; trs = []
        for etf in EQUITY_ETFS:
            c = C[etf].values; o = O[etf].values
            ok = np.isfinite(c) & np.isfinite(o)
            if ok.sum() < 300:
                continue
            if w is None:
                esig = np.ones(len(c), bool); xsig = np.zeros(len(c), bool)
            else:
                ma = pd.Series(c).rolling(w, min_periods=w).mean().values
                if buf > 0:
                    esig = np.isfinite(ma) & (c > ma * (1 + buf))
                    xsig = np.isfinite(ma) & (c < ma * (1 - buf))
                else:
                    esig = np.isfinite(ma) & (c > ma)
                    xsig = np.isfinite(ma) & (c < ma)
            esig = esig & ok; xsig = xsig & ok
            eq, td = sim_asset(o, c, c, c, dates, esig, None, cb=COST_ETF_BUY, cs=COST_ETF_SELL, exit_sig=xsig)
            s = pd.Series(eq, index=dates)
            s = s.where(pd.Series(ok, index=dates), np.nan)
            eqs.append(s)
            if td:
                tdf = pd.DataFrame(td); tdf["code"] = etf; tdf["规则"] = code
                trs.append(tdf)
        mat = pd.concat(eqs, axis=1).sort_index()
        # 每个子账户从自身上市日起计；组合=各标的等资本
        daily = mat.pct_change().fillna(0.0).iloc[1:].mean(axis=1)
        # 以 2013 年起统一（全部 ETF 已上市）
        sub = daily.loc["2013-01-04":]
        eqp = np.cumprod(1 + sub.values)
        m = perf(eqp)
        td = pd.concat(trs, ignore_index=True) if trs else pd.DataFrame()
        rows.append({"编号": code, "规则": name, "类别": cat, "检验": "ETF择时(9只权益ETF等资本)",
                     "标的池": "9只权益ETF", "区间": "2013-2026", "年化": m["年化"], "累计": m["累计"],
                     "最大回撤": m["最大回撤"], "夏普": m["夏普"], "卡玛": m["卡玛"],
                     "次数": len(td), "胜率": np.nan, "盈亏比": np.nan, "平均收益": np.nan, "均持": np.nan,
                     "交易次数": len(td)})
        rets[code] = daily
    return pd.DataFrame(rows), rets


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    t0 = time.time()
    reg = build_regime()
    reg.index = pd.to_datetime(reg.index)
    if what in ("all", "entry", "entry_t"):
        p = Panel("stock")
        ind = p.ind()
        TR = what == "entry_t"
        df_e, tr_e, curves_e = run_entry_family(p, ind, reg, tradable=TR)
        sfx = "_tradable" if TR else ""
        df_e.to_csv(os.path.join(OUT, f"res_entry{sfx}.csv"), index=False, encoding="utf-8-sig")
        tr_e.to_csv(os.path.join(OUT, f"trades_entry{sfx}.csv"), index=False, encoding="utf-8-sig")
        if not TR:
            pd.DataFrame(curves_e, index=p.dates).to_csv(os.path.join(OUT, "curves_entry.csv"), encoding="utf-8-sig")
        print("entry done %.0fs" % (time.time() - t0))
        print(df_e[["编号", "规则", "年化", "最大回撤", "夏普", "次数", "胜率", "盈亏比", "年化_60日"]].assign(
            年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
            夏普=lambda d: d.夏普.round(2), 胜率=lambda d: (d.胜率 * 100).round(0), 盈亏比=lambda d: d.盈亏比.round(2),
            年化_60日=lambda d: (d.年化_60日 * 100).round(1)).to_string(index=False))
    if what in ("all", "exit", "exit_t"):
        p = Panel("stock")
        TR = what == "exit_t"
        df_x, tr_x, curves = run_exit_family(p, reg, tradable=TR)
        sfx = "_tradable" if TR else ""
        df_x.to_csv(os.path.join(OUT, f"res_exit{sfx}.csv"), index=False, encoding="utf-8-sig")
        tr_x.to_csv(os.path.join(OUT, f"trades_exit{sfx}.csv"), index=False, encoding="utf-8-sig")
        pd.DataFrame(curves).to_csv(os.path.join(OUT, f"curves_exit{sfx}.csv"), encoding="utf-8-sig")
        print("exit done %.0fs" % (time.time() - t0))
        print(df_x[["编号", "规则", "年化", "最大回撤", "夏普", "次数", "胜率", "盈亏比", "均持"]].assign(
            年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
            夏普=lambda d: d.夏普.round(2), 胜率=lambda d: (d.胜率 * 100).round(0), 盈亏比=lambda d: d.盈亏比.round(2),
            均持=lambda d: d.均持.round(0)).to_string(index=False))
    if what in ("all", "timing"):
        pe = Panel("etf")
        df_t, rets = run_timing(pe, reg)
        df_t.to_csv(os.path.join(OUT, "res_timing.csv"), index=False, encoding="utf-8-sig")
        pd.DataFrame(rets).to_csv(os.path.join(OUT, "timing_daily_ret.csv"), encoding="utf-8-sig")
        print("timing done %.0fs" % (time.time() - t0))
        print(df_t[["编号", "规则", "年化", "最大回撤", "夏普", "卡玛", "次数"]].assign(
            年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
            夏普=lambda d: d.夏普.round(2), 卡玛=lambda d: d.卡玛.round(2)).to_string(index=False))

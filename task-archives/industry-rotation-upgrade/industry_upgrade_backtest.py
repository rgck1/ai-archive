# -*- coding: utf-8 -*-
"""
行业轮动（高收益）改造回测
A. 事实层：按平台 78 个调仓日重放，只改执行时点/复权/现金计息
B. 选股还原：最低 RSI24 命中率
C. 规则层：超跌反转规则网格（样本内 2022-01~2024-12 选参，2025-01~2026-12 验证）
D. 改造版与敏感性：TOP2 等权 / 止盈 / 最长持有 / 执行时点 / 成本 / 止损
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

START, END = "2021-12-14", "2026-12-30"
IS_END = "2024-12-31"
OOS_START = "2025-01-01"
CASH_CODE, BENCH = "511880", "510300"
COST = 0.0008
RC = 0.015

# ---------- 数据 ----------
def load(col):
    out = {}
    for p in sorted(Path("backtest_data").glob("*.csv")):
        if p.stem.endswith("_raw"):
            continue
        d = pd.read_csv(p, parse_dates=["date"]).set_index("date")
        if col in d.columns:
            out[p.stem] = d[col]
    return pd.DataFrame(out).sort_index().loc[: "2026-12-30"].astype(float)

close_all = load("close")
open_all = load("open").reindex(columns=close_all.columns)
hold = pd.read_csv("行业轮动高收益_持仓区间.csv", parse_dates=["buy_date", "sell_date"], dtype={"code": str})
USED = sorted(set(hold.code) - {CASH_CODE})
SECTORS = sorted(set(USED) | {"512800", "515220", "512660"})   # 21 只行业 ETF（含 5 年 0 次入选的 3 只）
assert len(SECTORS) == 21, SECTORS

C, O = close_all[SECTORS], open_all[SECTORS]
def rsi(df, n):
    d = df.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 * up / (up + dn)

R6, R24, R1 = rsi(C, 6), rsi(C, 24), C.pct_change()
hs = close_all[BENCH]
HS_MA20, HS_MA60 = hs.rolling(20).mean(), hs.rolling(60).mean()
Cv, Ov, R6v, R24v, R1v = C.values, O.values, R6.values, R24.values, R1.values
MA20v, MA60v, HSv = HS_MA20.values, HS_MA60.values, hs.values
D = C.index
IDX = {d: i for i, d in enumerate(D)}
I0, I1 = IDX[pd.Timestamp(START)], IDX[pd.Timestamp(END)]

def metrics(eq):
    r = eq.pct_change().dropna()
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(252)
    mdd = (eq / eq.cummax() - 1).min()
    return dict(cagr=cagr, mdd=mdd, vol=vol, sharpe=(cagr - 0.02) / vol if vol > 0 else np.nan,
                calmar=cagr / abs(mdd) if mdd < 0 else np.nan, total=eq.iloc[-1] / eq.iloc[0] - 1)

# ---------- 引擎 ----------
def backtest(entry=30, market="ma20", exit_rule=("rsi6_gain", 55, 0.03), k=2, max_hold=20,
             cost=COST, rc=RC, delay=0, exec_px="open", stop_loss=None, gap_skip=None, pool=SECTORS,
             detail=False):
    PX = Ov if exec_px == "open" else Cv
    idxs = [SECTORS.index(c) for c in pool]
    cash, pos, trips = 1.0, {}, []
    eq = np.full(I1 - I0 + 1, np.nan)
    for i in range(I0, I1 + 1):
        cash *= 1 + rc / 252
        s = i - 1 - delay
        pxe = PX[i]
        for j in list(pos):
            sh, ep, ei = pos[j]
            last = Cv[i - 1, j] if i > 0 and np.isfinite(Cv[i - 1, j]) else ep
            gain = last / ep - 1
            r6 = R6v[s, j] if s >= 0 else np.nan
            cond = False
            kind = exit_rule[0]
            if kind == "rsi6":
                cond = r6 > exit_rule[1]
            elif kind == "r1":
                cond = R1v[s, j] > exit_rule[1] if s >= 0 else False
            elif kind == "gain":
                cond = gain >= exit_rule[1]
            elif kind == "rsi6_gain":
                cond = (r6 > exit_rule[1]) or (gain >= exit_rule[2])
            if stop_loss is not None and gain <= -stop_loss:
                cond = True
            if i - ei >= max_hold:
                cond = True
            if i - ei >= 1 and cond and np.isfinite(pxe[j]):
                cash += sh * pxe[j] * (1 - cost)
                trips.append(dict(code=SECTORS[j], buy_date=D[ei].date(), sell_date=D[i].date(),
                                  entry=float(ep), exit=float(pxe[j]), days=int(i - ei),
                                  ret=float(pxe[j] * (1 - cost) / (ep * (1 + cost)) - 1)))
                del pos[j]
        slots = k - len(pos)
        if slots > 0 and s >= 0:
            ok = True
            if market == "ma20":
                ok = bool(np.isfinite(MA20v[s]) and HSv[s] < MA20v[s])
            elif market == "ma60":
                ok = bool(np.isfinite(MA60v[s]) and HSv[s] < MA60v[s])
            if ok:
                cond = R24v[s] < entry
                valid = np.isfinite(pxe) & np.isfinite(R24v[s]) & np.isfinite(R6v[s])
                cand = [j for j in idxs if cond[j] and valid[j] and j not in pos]
                cand = sorted(cand, key=lambda j: R24v[s, j])[:slots]
                for j in cand:
                    if gap_skip is not None and i > 0 and np.isfinite(Cv[i - 1, j]):
                        if pxe[j] / Cv[i - 1, j] - 1 > gap_skip:
                            continue
                    if not np.isfinite(pxe[j]):
                        continue
                    alloc = cash / k
                    pos[j] = [alloc * (1 - cost) / pxe[j], pxe[j], i]
                    cash -= alloc
        val = cash
        for j, (sh, ep, ei) in pos.items():
            p = Cv[i, j]
            val += sh * (p if np.isfinite(p) else ep)
        eq[i - I0] = val
    eqs = pd.Series(eq, index=D[I0:I1 + 1])
    info = dict(
        trips=len(trips), trades=len(trips) * 2,
        trades_py=len(trips) * 2 / ((D[I1] - D[I0]).days / 365.25),
        avg_hold=float(np.mean([t["days"] for t in trips])) if trips else np.nan,
        max_hold_days=int(max([t["days"] for t in trips])) if trips else 0,
        win=float(np.mean([t["ret"] > 0 for t in trips])) if trips else np.nan,
        avg_ret=float(np.mean([t["ret"] for t in trips])) if trips else np.nan,
        med_ret=float(np.median([t["ret"] for t in trips])) if trips else np.nan,
    )
    if detail:
        info["trips_detail"] = trips
    return eqs, info

def summary(eqs):
    return metrics(eqs), metrics(eqs.loc[:IS_END]), metrics(eqs.loc[OOS_START:])

# ---------- A. 事实层 ----------
def replay(price_col="open", adj="raw", delay=0, cash_rate=False, cost=0.0):
    rs = []
    for _, r in hold.iterrows():
        d = pd.read_csv(f"backtest_data/{r.code}{'_raw' if adj == 'raw' else ''}.csv",
                        parse_dates=["date"]).set_index("date")
        i = d.index.get_indexer([r.buy_date])[0]
        j = d.index.get_indexer([r.sell_date])[0]
        i2, j2 = i + delay, j + delay
        if i < 0 or j < 0 or i2 >= len(d) or j2 >= len(d):
            rs.append(np.nan); continue
        rr = d[price_col].iloc[j2] / d[price_col].iloc[i2] - 1 - 2 * cost
        if adj == "raw" and cash_rate and r.code == CASH_CODE:
            days = (d.index[j2] - d.index[i2]).days
            rr = (1 + rr) * (1 + RC / 365 * days) - 1
        rs.append(rr)
    rs = pd.Series(rs)
    cum = (1 + rs).prod() - 1
    yrs = (hold.sell_date.max() - hold.buy_date.min()).days / 365.25
    nav = pd.Series((1 + rs).cumprod().values, index=pd.DatetimeIndex(list(hold.sell_date)))
    nav = pd.concat([pd.Series([1.0], index=[hold.buy_date.min()]), nav]).sort_index()
    dd = (nav / nav.cummax() - 1).min()
    return dict(total=cum, cagr=(1 + cum) ** (1 / yrs) - 1, mdd=dd, n=len(rs))

replay_defs = [
    ("平台口径：不复权开盘，现金不计息，无成本", dict(price_col="open", adj="raw", delay=0, cash_rate=False, cost=0.0)),
    ("口径①：现金按货币基金计息(1.5%/年)", dict(price_col="open", adj="raw", delay=0, cash_rate=True, cost=0.0)),
    ("口径②：改前复权价（分红计入）", dict(price_col="open", adj="qfq", delay=0, cash_rate=True, cost=0.0)),
    ("口径③：加单边成本 0.08%", dict(price_col="open", adj="qfq", delay=0, cash_rate=True, cost=0.0008)),
    ("执行改为：当日收盘", dict(price_col="close", adj="qfq", delay=0, cash_rate=True, cost=0.0008)),
    ("执行改为：次日开盘", dict(price_col="open", adj="qfq", delay=1, cash_rate=True, cost=0.0008)),
    ("执行改为：次日收盘", dict(price_col="close", adj="qfq", delay=1, cash_rate=True, cost=0.0008)),
]
replay_rows = []
for nm, kw in replay_defs:
    r = replay(**kw)
    replay_rows.append(dict(情形=nm, 累计=r["total"], 年化=r["cagr"], 段末最大回撤=r["mdd"]))
replay_df = pd.DataFrame(replay_rows)
print("=== A. 事实层：只改口径/执行，不动选股与卖点 ===")
print(replay_df.assign(累计=(replay_df.累计 * 100).round(1), 年化=(replay_df.年化 * 100).round(1),
                       段末最大回撤=(replay_df.段末最大回撤 * 100).round(1)).to_string(index=False))

# ---------- B. 选股还原度 ----------
buy = hold[hold.code != CASH_CODE].reset_index(drop=True)
hit = 0; ranks = []
for _, r in buy.iterrows():
    i = IDX[r.buy_date]
    order = R24.iloc[i - 1][SECTORS].sort_values()
    hit += int(order.index[0] == r.code)
    ranks.append(order.index.get_loc(r.code) + 1)
pri = dict(hit=int(hit), n=len(buy), rate=hit / len(buy), rank_med=float(np.median(ranks)))
print(f"\n=== B. 选股还原：池内 RSI24 最低 = 平台买入标的 {hit}/{len(buy)} ({pri['rate']*100:.1f}%)，中位排名 {pri['rank_med']:.0f} ===")

# ---------- C. 规则层网格 ----------
grid_defs = []
for entry in [28, 30, 32]:
    for market in ["none", "ma20", "ma60"]:
        for ex in [("rsi6", 45), ("rsi6", 55), ("gain", 0.02), ("gain", 0.03), ("gain", 0.04),
                   ("rsi6_gain", 55, 0.03), ("r1", 0.015)]:
            for k in [1, 2]:
                for mh in [20, 999]:
                    grid_defs.append(dict(entry=entry, market=market, exit=ex, k=k, max_hold=mh))

rows = []
for g in grid_defs:
    eqs, info = backtest(entry=g["entry"], market=g["market"], exit_rule=g["exit"], k=g["k"], max_hold=g["max_hold"])
    a, b, c = summary(eqs)
    rows.append(dict(
        entry=g["entry"], market=g["market"],
        exit=("%s>%s" % (g["exit"][0], g["exit"][1])) if len(g["exit"]) == 2 else "%s>%s|gain>=%s" % g["exit"],
        k=g["k"], mh=g["max_hold"],
        IS_cagr=b["cagr"], IS_mdd=b["mdd"], IS_sharpe=b["sharpe"],
        OOS_cagr=c["cagr"], OOS_mdd=c["mdd"], OOS_sharpe=c["sharpe"],
        ALL_cagr=a["cagr"], ALL_mdd=a["mdd"], ALL_sharpe=a["sharpe"],
        trips=info["trips"], trades_py=info["trades_py"], avg_hold=info["avg_hold"],
        win=info["win"], avg_ret=info["avg_ret"],
    ))
gov = pd.DataFrame(rows)
gov.to_csv("改造回测_参数网格.csv", index=False, encoding="utf-8-sig")
print(f"\n=== C. 规则层网格：{len(gov)} 组，全期年化 {gov.ALL_cagr.min()*100:.1f}% ~ {gov.ALL_cagr.max()*100:.1f}% ===")
top = gov.sort_values("IS_sharpe", ascending=False).head(10).copy()
for c in ["IS_cagr", "IS_mdd", "OOS_cagr", "OOS_mdd", "ALL_cagr", "ALL_mdd", "win", "avg_ret"]:
    top[c] = (top[c] * 100).round(1)
print(top.round(2).to_string(index=False))
print("IS夏普 vs OOS夏普 秩相关:", round(gov[["IS_sharpe", "OOS_sharpe"]].corr(method="spearman").iloc[0, 1], 3))

# ---------- D. 改造版与敏感性 ----------
UPG = dict(entry=30, market="ma20", exit_rule=("gain", 0.03), k=2, max_hold=30)
BASE_ALT = dict(entry=32, market="ma20", exit_rule=("gain", 0.02), k=1, max_hold=999)
UPG_LABEL = "★ 改造版：RSI24<30+弱市+止盈3%+K=2+最长30日"
scen = [
    ("平台发布口径（年化31.5%，回撤-9.1%）", None, None),
    ("事实层：记录重放（复权+计息+成本，T开盘）", "replay", None),
    ("规则峰值组（RSI24<32/止盈2%/K=1/不限持有）", "rule", BASE_ALT),
    (UPG_LABEL, "rule", UPG),
    ("改造版 K=1（单押一只）", "rule", dict(UPG, k=1)),
    ("改造版 K=3", "rule", dict(UPG, k=3)),
    ("改造版：去掉弱市过滤", "rule", dict(UPG, market="none")),
    ("改造版：入场放宽 RSI24<32", "rule", dict(UPG, entry=32)),
    ("改造版：入场收紧 RSI24<28", "rule", dict(UPG, entry=28)),
    ("改造版：止盈改2%", "rule", dict(UPG, exit_rule=("gain", 0.02))),
    ("改造版：止盈改4%", "rule", dict(UPG, exit_rule=("gain", 0.04))),
    ("改造版：卖出改 RSI6>55 或止盈3%", "rule", dict(UPG, exit_rule=("rsi6_gain", 55, 0.03))),
    ("改造版：最长持有 10 日", "rule", dict(UPG, max_hold=10)),
    ("改造版：最长持有 60 日", "rule", dict(UPG, max_hold=60)),
    ("改造版：最长持有 999（不设上限）", "rule", dict(UPG, max_hold=999)),
    ("改造版：加止损 -6%", "rule", dict(UPG, stop_loss=0.06)),
    ("改造版：高开>2%不买", "rule", dict(UPG, gap_skip=0.02)),
    ("改造版：现金不计息", "rule", dict(UPG, rc=0.0)),
    ("改造版：成本 0.03%/边", "rule", dict(UPG, cost=0.0003)),
    ("改造版：成本 0.12%/边", "rule", dict(UPG, cost=0.0012)),
    ("改造版：执行改当日收盘", "rule", dict(UPG, exec_px="close")),
    ("改造版：执行滞后1日(次日开盘)", "rule", dict(UPG, delay=1)),
    ("改造版：执行滞后1日(次日收盘)", "rule", dict(UPG, delay=1, exec_px="close")),
]
rule_registry = {}
srows = []
for label, kind, p in scen:
    if kind is None:
        srows.append(dict(情形=label, 年化=0.3148, 回撤=-0.0910, 夏普=1.651, 样本内年化=np.nan, 样本外年化=np.nan,
                          样本内最大回撤=np.nan, 组合笔数=np.nan, 年调仓次数=np.nan, 单笔均值=np.nan, 胜率=np.nan))
    elif kind == "replay":
        r = replay(price_col="open", adj="qfq", delay=0, cash_rate=True, cost=0.0008)
        srows.append(dict(情形=label, 年化=r["cagr"], 回撤=r["mdd"], 夏普=np.nan, 样本内年化=np.nan, 样本外年化=np.nan,
                          样本内最大回撤=np.nan, 组合笔数=r["n"], 年调仓次数=np.nan, 单笔均值=0.0357, 胜率=0.79))
    else:
        eqs, info = backtest(**p, detail=True)
        a, b, c = summary(eqs)
        rule_registry[label] = (eqs, info, a, b, c)
        srows.append(dict(情形=label, 年化=a["cagr"], 回撤=a["mdd"], 夏普=a["sharpe"], 样本内年化=b["cagr"],
                          样本外年化=c["cagr"], 样本内最大回撤=b["mdd"], 组合笔数=info["trips"],
                          年调仓次数=info["trades_py"], 单笔均值=info["avg_ret"], 胜率=info["win"]))
sens = pd.DataFrame(srows)
sens.to_csv("改造回测_敏感性.csv", index=False, encoding="utf-8-sig")
print("\n=== D. 改造版与敏感性 ===")
sv = sens.copy()
for c in ["年化", "回撤", "样本内年化", "样本外年化", "样本内最大回撤", "单笔均值", "胜率"]:
    sv[c] = (sv[c].astype(float) * 100).round(1)
print(sv.round(2).to_string(index=False))

# ---------- E. 组合级统计 ----------
eq_u, info_u, au, bu, cu = rule_registry[UPG_LABEL]
td = pd.DataFrame(info_u["trips_detail"])
td["ret%"] = (td.ret * 100).round(2)
td.to_csv("改造回测_改造版交易明细.csv", index=False, encoding="utf-8-sig")

print("\n=== E. 改造版（全样本 %.1f%%，年化 %.1f%%，回撤 %.1f%%）===" % (au["total"] * 100, au["cagr"] * 100, au["mdd"] * 100))
print("笔数 %d，年调仓 %.1f 次，均持有 %.1f 交易日，最长 %d 日，胜率 %.0f%%，单笔均值 %.2f%%，中位 %.2f%%" % (
    info_u["trips"], info_u["trades_py"], info_u["avg_hold"], info_u["max_hold_days"],
    info_u["win"] * 100, info_u["avg_ret"] * 100, info_u["med_ret"] * 100))
yr_u = eq_u.groupby(eq_u.index.year).last() / eq_u.groupby(eq_u.index.year).first() - 1
print("分年度:", (yr_u * 100).round(1).to_dict())
byc = td.groupby("code").agg(笔数=("ret", "size"), 均值=("ret", "mean"), 合计=("ret", "sum")).sort_values("合计", ascending=False)
print("标的分布 top8:\n", byc.head(8).round(3).to_string())

# 月度
mret = eq_u.resample("ME").last().pct_change().dropna()
print("月度胜率 %.0f%% (%d/%d)，最差月 %.1f%%" % ((mret > 0).mean() * 100, (mret > 0).sum(), len(mret), mret.min() * 100))

# ---- 补充：峰值组 vs 改造版 的持仓停留 / 暴露度 ----
pk_label = "规则峰值组（RSI24<32/止盈2%/K=1/不限持有）"
td_pk = pd.DataFrame(rule_registry[pk_label][1]["trips_detail"])

def exposure_of(info):
    return sum(t["days"] for t in info["trips_detail"]) / (I1 - I0 + 1)

print("[补充] 峰值组: 笔数 %d, 最长单笔 %d 日, 均持有 %.1f 日, 持仓区间合计占比 %.0f%%" % (
    len(td_pk), td_pk.days.max(), td_pk.days.mean(), exposure_of(rule_registry[pk_label][1]) * 100))
print("[补充] 改造版: 最长单笔 %d 日, 持仓区间合计占比 %.0f%%" % (info_u["max_hold_days"], exposure_of(info_u) * 100))
print("[补充] 峰值组最长 5 笔:\n", td_pk.nlargest(5, "days")[["code", "buy_date", "sell_date", "days", "ret"]].to_string(index=False))

# ---------- 导出净值 ----------
rs = []
for _, r in hold.iterrows():
    d = pd.read_csv(f"backtest_data/{r.code}.csv", parse_dates=["date"]).set_index("date")
    i = d.index.get_indexer([r.buy_date])[0]; j = d.index.get_indexer([r.sell_date])[0]
    rs.append((d["open"].iloc[j] / d["open"].iloc[i] - 1) - 2 * COST)
nav_rep = pd.Series((1 + pd.Series(rs, index=pd.DatetimeIndex(list(hold.sell_date)))).cumprod().values,
                    index=pd.DatetimeIndex(list(hold.sell_date)))
nav_rep = pd.concat([pd.Series([1.0], index=[hold.buy_date.min()]), nav_rep]).sort_index()
nav_rep = nav_rep.reindex(D[I0:I1 + 1]).ffill().fillna(1.0)
nav_rep = nav_rep / nav_rep.iloc[0]

nav = pd.DataFrame({
    "记录重放_T开盘": nav_rep,
    "改造版": eq_u,
    "规则峰值组": rule_registry["规则峰值组（RSI24<32/止盈2%/K=1/不限持有）"][0],
    "沪深300": hs.reindex(D[I0:I1 + 1]) / hs.iloc[I0],
})
nav.index.name = "date"
nav.to_csv("改造回测_净值.csv", encoding="utf-8-sig")

yrd = {}
for c in nav.columns:
    s = nav[c].dropna()
    g = s.groupby(s.index.year)
    yrd[c] = (g.last() / g.first() - 1)
yrd = pd.DataFrame(yrd)
yrd.to_csv("改造回测_年度收益.csv", encoding="utf-8-sig")
print("\n年度收益:")
print((yrd * 100).round(1).to_string())

out = dict(
    replay=[dict(name=r.情形, total=round(r.累计 * 100, 1), cagr=round(r.年化 * 100, 1), mdd=round(r.段末最大回撤 * 100, 1)) for _, r in replay_df.iterrows()],
    selection=pri,
    best=dict(ALL_cagr=round(au["cagr"] * 100, 1), ALL_mdd=round(au["mdd"] * 100, 1), ALL_sharpe=round(au["sharpe"], 2),
              total=round(au["total"] * 100, 1), IS_cagr=round(bu["cagr"] * 100, 1), OOS_cagr=round(cu["cagr"] * 100, 1),
              IS_mdd=round(bu["mdd"] * 100, 1), OOS_mdd=round(cu["mdd"] * 100, 1),
              trips=info_u["trips"], trades_py=round(info_u["trades_py"], 1), avg_hold=round(info_u["avg_hold"], 1),
              max_hold_days=info_u["max_hold_days"], win=round(info_u["win"] * 100, 1),
              avg_ret=round(info_u["avg_ret"] * 100, 2), med_ret=round(info_u["med_ret"] * 100, 2)),
    peak=dict(ALL_cagr=None, ALL_mdd=None, IS_cagr=None, OOS_cagr=None, trips=int(len(pd.DataFrame(rule_registry[pk_label][1]["trips_detail"]))),
              max_hold_days=int(pd.DataFrame(rule_registry[pk_label][1]["trips_detail"]).days.max()),
              avg_hold=round(float(pd.DataFrame(rule_registry[pk_label][1]["trips_detail"]).days.mean()), 1),
              exposure=round(float(exposure_of(rule_registry[pk_label][1]) * 100), 1)),
    exposure_u=round(float(exposure_of(info_u) * 100), 1),
    monthly_win=round((mret > 0).mean() * 100, 1),
    yearly={str(k): {c: round(float(v) * 100, 1) for c, v in row.items() if pd.notna(v)} for k, row in yrd.iterrows()},
    sens=[dict(情形=r.情形, 年化=None if pd.isna(r.年化) else round(r.年化 * 100, 1),
               回撤=None if pd.isna(r.回撤) else round(r.回撤 * 100, 1),
               夏普=None if pd.isna(r.夏普) else round(r.夏普, 2),
               样本内年化=None if pd.isna(r.样本内年化) else round(r.样本内年化 * 100, 1),
               样本外年化=None if pd.isna(r.样本外年化) else round(r.样本外年化 * 100, 1),
               笔数=None if pd.isna(r.组合笔数) else int(r.组合笔数),
               年调仓=None if pd.isna(r.年调仓次数) else round(r.年调仓次数, 1),
               单笔均值=None if pd.isna(r.单笔均值) else round(r.单笔均值 * 100, 2),
               胜率=None if pd.isna(r.胜率) else round(r.胜率 * 100, 1)) for _, r in sens.iterrows()],
    by_etf=[dict(code=k, n=int(v.笔数), mean=round(v.均值 * 100, 2), sum=round(v.合计 * 100, 1)) for k, v in byc.iterrows()],
    trades=td[["code", "buy_date", "sell_date", "days", "ret%"]].assign(buy_date=lambda x: x.buy_date.astype(str), sell_date=lambda x: x.sell_date.astype(str)).to_dict("records"),
    nav={c: [round(float(v), 4) for v in nav[c].ffill().fillna(1.0).values] for c in nav.columns},
    dates=[d.strftime("%Y-%m-%d") for d in nav.index],
)
json.dump(out, open("改造回测_结果.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n写出完成")

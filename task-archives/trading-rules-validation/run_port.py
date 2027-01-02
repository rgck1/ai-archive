# -*- coding: utf-8 -*-
"""运行组合/仓位管理类规则检验。"""
import os, json, time
import numpy as np
import pandas as pd
from common import ROOT, OUT, perf, load_index
from panel import Panel
import engine_port as ep

VAL_DIR = os.path.join(ROOT, "..", "王文选股_策略深化验证", "data", "val")

if __name__ == "__main__":
    t0 = time.time()
    p = Panel("stock")
    pe = Panel("etf")
    log = {}

    # 1 分散化
    if os.path.exists(os.path.join(OUT, "port_diversify.csv")):
        b = pd.read_csv(os.path.join(OUT, "port_diversify.csv"))
    else:
        b = ep.random_baskets(p, Ns=(1, 3, 5, 10, 20, 50), n_draw=150)
        b.to_csv(os.path.join(OUT, "port_diversify.csv"), index=False, encoding="utf-8-sig")
    print("diversify done %.0fs" % (time.time() - t0))
    print(b.assign(平均年收益=lambda d: (d.平均年收益 * 100).round(1), 中位年收益=lambda d: (d.中位年收益 * 100).round(1),
                   收益5x=lambda d: (d["收益5%分位"] * 100).round(1), 亏损概率=lambda d: (d.亏损概率 * 100).round(1),
                   平均年内最大回撤=lambda d: (d.平均年内最大回撤 * 100).round(1),
                   最差回撤=lambda d: (d.最差回撤 * 100).round(1), 收益标准差=lambda d: (d.收益标准差 * 100).round(1)
                   )[["分散只数", "样本组合数", "平均年收益", "中位年收益", "收益5%分位", "亏损概率", "平均年内最大回撤", "最差回撤", "收益标准差"]].to_string(index=False))

    ew = ep.equal_weight_all(p)
    ew.to_csv(os.path.join(OUT, "port_equal_all.csv"), index=False, encoding="utf-8-sig")
    print("全样本等权(年再平衡): 年化 %.1f%% 回撤 %.1f%%" % (
        ((1 + ew.等权年收益.mean()) ** 1 - 1) * 100 if False else ((ew.等权年收益 + 1).prod() ** (1 / len(ew)) - 1) * 100,
        ew.年内最大回撤.min() * 100))

    # 2 再平衡
    rb = ep.rebalance_study(pe)
    rb.to_csv(os.path.join(OUT, "port_rebalance.csv"), index=False, encoding="utf-8-sig")
    print(rb[["组合", "策略", "年化", "最大回撤", "夏普", "年化波动", "年均换手"]].assign(
        年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
        夏普=lambda d: d.夏普.round(2), 年化波动=lambda d: (d.年化波动 * 100).round(1),
        年均换手=lambda d: d.年均换手.round(1)).to_string(index=False))
    print("rebalance done %.0fs" % (time.time() - t0))

    # 3 定投
    dca = ep.dca_study(pe, "510300", months=36)
    dca.to_csv(os.path.join(OUT, "port_dca36.csv"), index=False, encoding="utf-8-sig")
    dca60 = ep.dca_study(pe, "510300", months=60)
    dca60.to_csv(os.path.join(OUT, "port_dca60.csv"), index=False, encoding="utf-8-sig")
    for nm, d in [("36个月定投", dca), ("60个月定投", dca60)]:
        print("%s: 样本 %d 个滚动窗口; 定投年化 均值%.1f%% 中位%.1f%%; 一次性 均值%.1f%% 中位%.1f%%; 定投胜率 %.1f%%" % (
            nm, len(d), d.r_dca.mean() * 100, d.r_dca.median() * 100, d.r_lump.mean() * 100,
            d.r_lump.median() * 100, (d.r_dca > d.r_lump).mean() * 100))
    print("dca done %.0fs" % (time.time() - t0))

    # 4 补仓/加仓/分批
    ap = ep.add_position_study(pe, "510300", months=36)
    ap.to_csv(os.path.join(OUT, "port_addpos.csv"), index=False, encoding="utf-8-sig")
    g = ap.groupby("mode").agg(平均收益=("ret", "mean"), 中位收益=("ret", "median"), 平均回撤=("dd", "mean"),
                               正收益概率=("ret", lambda x: (x > 0).mean()), 跑输一次性概率=("ret", "mean"))
    one = ap[ap["mode"] == "one"].set_index("start")["ret"]
    g2 = ap.groupby("mode").apply(lambda d: (d.set_index("start")["ret"] > one).mean())
    print(g.assign(平均收益=lambda d: (d.平均收益 * 100).round(1), 中位收益=lambda d: (d.中位收益 * 100).round(1),
                   平均回撤=lambda d: (d.平均回撤 * 100).round(1), 正收益概率=lambda d: (d.正收益概率 * 100).round(1),
                   跑赢一次性=lambda d: (g2.reindex(d.index) * 100).round(1)).to_string())
    print("addpos done %.0fs" % (time.time() - t0))

    # 5 杠杆/波动率目标/回撤控制/均线择时（510300）
    dp = ep.daily_path_studies(pe, "510300")
    dp.to_csv(os.path.join(OUT, "port_path.csv"), encoding="utf-8-sig")
    print(dp[["年化", "最大回撤", "年化波动", "夏普", "卡玛"]].assign(
        年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
        年化波动=lambda d: (d.年化波动 * 100).round(1), 夏普=lambda d: d.夏普.round(2),
        卡玛=lambda d: d.卡玛.round(2)).to_string())
    print("path done %.0fs" % (time.time() - t0))

    # 6 日度追涨杀跌
    ch = ep.chase_daily(p)
    ch.to_csv(os.path.join(OUT, "port_chase_daily.csv"), index=False, encoding="utf-8-sig")
    print(ch.assign(年化=lambda d: (d.年化 * 100).round(1), 毛年化=lambda d: (d.毛年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1),
                    夏普=lambda d: d.夏普.round(2))[["策略", "年化", "毛年化", "最大回撤", "夏普"]].to_string(index=False))
    print("chase done %.0fs" % (time.time() - t0))

    # 7 月初效应
    idx = load_index("sh000300")
    mt, g = ep.month_turn(idx)
    pd.Series(mt).to_csv(os.path.join(OUT, "port_monthturn.csv"), encoding="utf-8-sig")
    g.to_csv(os.path.join(OUT, "port_monthturn_byday.csv"), encoding="utf-8-sig")
    print("月初效应:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in mt.items()})
    print("monthturn done %.0fs" % (time.time() - t0))

    # 8 低估值
    if os.path.isdir(VAL_DIR):
        pr = ep.pe_rule(p, VAL_DIR)
        pr.to_csv(os.path.join(OUT, "port_pe.csv"), index=False, encoding="utf-8-sig")
        print(pr.assign(月胜率=lambda d: (d.月胜率 * 100).round(1), 月均收益=lambda d: (d.月均收益 * 100).round(2),
                        年化=lambda d: (d.年化 * 100).round(1), 最大回撤=lambda d: (d.最大回撤 * 100).round(1)).to_string(index=False))
        pm, med, pct = ep.pe_timing(pe, VAL_DIR)
        pd.Series(pm).to_csv(os.path.join(OUT, "port_pe_timing.csv"), encoding="utf-8-sig")
        print("估值择时:", {k: round(v, 4) for k, v in pm.items()})
        med.to_csv(os.path.join(OUT, "port_pe_median.csv"), encoding="utf-8-sig")
        print("pe done %.0fs" % (time.time() - t0))
    print("ALL PORT DONE %.0fs" % (time.time() - t0))

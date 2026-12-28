#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
网上多位博主「奇葩 / 非常规」量化股票策略 —— 统一口径可复现回测

口径与现有回测（retail_bt/config.py、hotmoney_style_backtest.py）完全一致：
- 标的池：output/wudim_data/mainboard_stocks/*_daily.csv 清洗后主板股票（2817 只）
- 预热：2020-01-01；评估：2021-01-04 ~ 2026-12-24
- 执行：T 日收盘确认信号 → T+1 开盘成交，T+1 制度，100 股整手
- 成本：佣金 0.025%（最低 5 元）+ 单边滑点 0.05% + 卖出印花税 0.1%
- 资金：初始 10 万元，最多 10 只，单只目标 10% 权益
- 指标：总收益 / 年化 / 最大回撤 / 夏普 / 胜率 / 交易次数 / 稳定性（年度胜率、月度胜率、
        样本内外年化、Calmar、半年滚动正收益占比）

输出：quirky_strategies_results.json / quirky_strategies_report.md
"""
from __future__ import annotations
import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
sys.path.insert(0, str(ROOT))
import hotmoney_style_backtest as H

CAPITAL = H.CAPITAL
COMM_RATE, MIN_COMM, SLIP, STAMP = H.COMM_RATE, H.MIN_COMM, H.SLIP, H.STAMP
LOT, MAX_POS = H.LOT, H.MAX_POS
EVAL_START, EVAL_END = H.EVAL_START, H.EVAL_END
NAMES_FILE = ROOT / "output" / "wudim_data" / "universe" / "universe_mainboard.json"
OUT_JSON = ROOT / "quirky_strategies_results.json"
OUT_MD = ROOT / "quirky_strategies_report.md"
SEED = 42

# --------------------------------------------------------------------------- #
# 策略目录（来源清晰、规则写死、可复现）
# --------------------------------------------------------------------------- #
CATALOG = [
    dict(id="Q01", name="黑周四空仓", cat="日历异象",
         source="华工量化投资QuantSCUT《A股大揭秘：星期几最赚钱》/ 方正证券",
         url="https://caifuhao.eastmoney.com/news/20200420142658293513190",
         rule="每周四空仓，周一/二/三/五持有等权流动性篮子；T日收盘决定次日是否持仓，T+1开盘调仓",
         note="2021–2025 周四平均转正，存在失效期（forum.klang.org.cn/post/820）"),
    dict(id="Q02", name="只持周二", cat="日历异象",
         source="华工量化投资QuantSCUT（2011–2020 周二累计+53.30%，周四−49.55%）",
         url="https://caifuhao.eastmoney.com/news/20200420142658293513190",
         rule="每周仅周二持有等权流动性篮子，其余空仓；T日收盘信号→T+1开盘执行",
         note="作者明确指出星期效应不稳定"),
    dict(id="Q03", name="国庆先抑后扬", cat="日历异象",
         source="东吴证券《国庆节的先抑后扬》（2006–2025，节后T+5胜率>80%）",
         url="https://finance.sina.cn/stock/yjbg/2025-09-28/detail-infrzuim8883785.d.html",
         rule="国庆节前2个交易日收盘信号→T+1开盘买入，节后第5个交易日收盘信号→T+1开盘清仓",
         note="每年仅1次交易，样本量小"),
    dict(id="Q04", name="魔性汉字热词因子", cat="名称玄学",
         source="量化博主 quantide《龙凤呈祥：这种无底限炒作，如何用量化方法发现它？》",
         url="http://blog.quantide.cn/posts/factor-strategy/magic-hot-word-factor",
         rule="取当日涨停股名称，剔除「股份/科技/控股」，两字词优先于单字词统计词频；买名称含最高频词且当日未涨停的个股，持有5日",
         note="用纯 Python 二元/一元词频复刻 jieba 分词；作者提示存在当前名称列表偏差"),
    dict(id="Q05", name="吉利代码尾号8", cat="代码玄学",
         source="北大光华赵龙凯《股市中的8与“发”》（2007–2013 七年六年跑赢）",
         url="https://mba.mbalib.com/news/2735.html",
         rule="每20个交易日从流动性合格池中选代码尾号为8的10只等权持有",
         note="学术统计，非交易策略原文"),
    dict(id="Q06", name="回避尾号4", cat="代码玄学",
         source="盛卫锋等《中国投资者对股票代码的数字偏好》（上交所经验证据）",
         url="https://journal.ctbu.edu.cn/xblt/ch/reader/create_pdf.aspx?file_no=201104011&flag=1&year_id=2011&quarter_id=4",
         rule="每20个交易日从流动性合格池中选代码尾号非4的10只等权持有（对照组）",
         note="论文结论：牛市回避4显著，熊市消失"),
    dict(id="Q07", name="高开>2%隔夜T+1", cat="隔夜开盘",
         source="GitHub AGI-Super-Skills / chip-peak-and-screening-methods（2年36万信号）",
         url="https://github.com/aAAaqwq/AGI-Super-Skills/blob/main/skills/chip-peak-and-screening-methods/SKILL.md",
         rule="T日开盘价>昨收×1.02 且非涨停开盘；T日收盘确认，T+1开盘买入，T+2开盘卖出（持1日）",
         note="原作者披露 2026Q4 超额−0.15% 处于失效期"),
    dict(id="Q08", name="一夜持股法·日线版", cat="隔夜开盘",
         source="网传一夜持股法8条件 / PandaAI Qube 严格复现（2025全年仅14次信号）",
         url="https://www.pandaaiquant.com/community/post/1499",
         rule="日线可算版：涨幅3%–5%、量比(vol/vol_ma5)>1、量能温和放大、收盘距日内高点≤2%、收盘>日内均价代理、强于大盘；T+1开盘买，T+2开盘卖",
         note="分钟级条件无法在日线复现，已按可算口径近似"),
    dict(id="Q09", name="首板次日追", cat="涨跌停情绪",
         source="回测一下 huiceyixia.com（12.4万次信号）/ 头条41,861个首板独立复现",
         url="https://huiceyixia.com/t/T04/T04_first_board-1_hold_days-1",
         rule="T日收盘首板涨停（pctChg≥9.8、非一字、前一日未涨停）、成交额≥3000万；T+1开盘买，T+2开盘卖",
         note="独立复现显示次日开盘追均为负超额"),
    dict(id="Q10", name="跌停次日抄底", cat="涨跌停情绪",
         source="回测一下 huiceyixia.com（7.8万次信号）/ FinLab 台股对照",
         url="https://huiceyixia.com/t/T03/T03_hold_days-10_nonyizi-1",
         rule="T日收盘跌停（pctChg≤−9.8、非一字跌停）；T+1开盘买，持有10个交易日开盘卖",
         note="原文结果跑输「闭眼买」基准"),
    dict(id="Q11", name="急跌5日V字反抽", cat="反转超跌",
         source="博主自建全历史统计 zpyztech.com（甜蜜区间5日跌幅20%–35%）",
         url="https://www.zpyztech.com/v-shape-reversal-signal-market-regime-dependency-ashare-quant-research",
         rule="近5日跌幅∈[−35%,−20%]、当日最低价创10日新低、当日收盘>开盘；T+1开盘买，持有5日",
         note="作者指出大盘同步下跌时有效，逆势暴跌危险"),
    dict(id="Q12", name="缩量超跌反弹", cat="反转超跌",
         source="果仁论坛「韭菜0999」《短线急跌反弹+缩量》（可直接复制公式）",
         url="https://k.guorn.com/forum/post/p.3452276.367687783964334",
         rule="5日跌幅<−6%、缩量系数=vol/MA5(vol)<0.75、波动骤降=std(vol,5)/ref(std(vol,5),5)<0.85；按超跌得分排序，T+1开盘买，止盈+5%/止损−3%/最多持5日",
         note="原文持股5日、止盈5%、止损3%"),
]


# --------------------------------------------------------------------------- #
# 数据与特征
# --------------------------------------------------------------------------- #
def load_names():
    d = json.loads(NAMES_FILE.read_text(encoding="utf-8"))
    return {x["code"]: x["name"] for x in d["stocks"]}


def prepare():
    t0 = time.time()
    p = H.load_panel()
    p = H.build_features(p)
    daily = H.build_market(p)
    p["is_dt"] = (p["pctChg"] <= -9.8) & (p["close"] <= p["low"] + 0.001)
    p["oneword_dt"] = p["is_dt"] & (p["open"] <= p["low"] + 0.001) & (p["high"] <= p["low"] + 0.001)
    p["low10"] = p.groupby("code", sort=False)["low"].transform(lambda s: s.rolling(10, min_periods=10).min())
    p["vol_std5"] = p.groupby("code", sort=False)["volume"].transform(lambda s: s.rolling(5, min_periods=5).std())
    p["vol_std5_prev"] = p["vol_std5"].groupby(p["code"], sort=False).shift(5)
    p["vol_ratio5"] = p["volume"] / p["vol_ma5"].replace(0, np.nan)
    p["close_pos"] = (p["close"] - p["low"]) / (p["high"] - p["low"]).replace(0, np.nan)
    p["vwap_proxy"] = p["amount"] / p["volume"].replace(0, np.nan)
    # 全市场日统计
    m = p.groupby("date").agg(dt_cnt=("is_dt", "sum"))
    m["dt_ma5"] = m["dt_cnt"].rolling(5, min_periods=5).mean()
    m["idx_ret"] = daily["sh_close"].pct_change() if "sh_close" in daily.columns else np.nan
    daily = daily.join(m[["dt_cnt", "dt_ma5", "idx_ret"]], how="left")
    p["day_lu_cnt"] = p["date"].map(daily["lu_cnt"])
    p["day_dt_cnt"] = p["date"].map(daily["dt_cnt"])
    p["day_dt_ma5"] = p["date"].map(daily["dt_ma5"])
    p["day_idx_ret"] = p["date"].map(daily["idx_ret"])
    p["date_str"] = p["date"].dt.strftime("%Y-%m-%d")
    # 435万行×42列 float64 约 1.5GB，按日 groupby 与 by_date 字典会成倍复制触发内存峰值；
    # float32 精度约 1e-7，远小于 5e-4 滑点与 0.01 价格最小变动，不改变任何阈值判定。
    for c in p.columns:
        if c not in ("date", "code", "date_str") and pd.api.types.is_float_dtype(p[c]):
            p[c] = p[c].astype("float32")
    print(f"[prepare] {p.shape}, {p['code'].nunique()} stocks, {time.time()-t0:.1f}s", flush=True)
    return p, daily


# --------------------------------------------------------------------------- #
# 统一绩效指标
# --------------------------------------------------------------------------- #
def calc_metrics(eq: pd.DataFrame, trades: pd.DataFrame, label: str) -> dict:
    eq = eq.copy()
    eq["ret"] = eq["equity"].pct_change().fillna(0.0)
    eq["year"] = eq["date"].dt.year
    eq["month"] = eq["date"].dt.to_period("M")
    n = len(eq)
    years = max(n / 252.0, 1e-9)
    total_ret = float(eq["equity"].iloc[-1] / CAPITAL - 1.0)
    ann_ret = float((1.0 + total_ret) ** (1.0 / years) - 1.0)
    vol = float(eq["ret"].std() * math.sqrt(252)) if n > 2 else 0.0
    sharpe = float(eq["ret"].mean() / eq["ret"].std() * math.sqrt(252)) if (n > 2 and eq["ret"].std() > 1e-12) else 0.0
    cum = (1.0 + eq["ret"]).cumprod()
    mdd = float((cum / cum.cummax() - 1.0).min())
    calmar = float(ann_ret / abs(mdd)) if mdd < -1e-9 else 0.0
    win_rate = float((trades["ret"] > 0).mean()) if len(trades) else 0.0
    # 稳定性
    yr = eq.groupby("year")["equity"].agg(["first", "last"])
    yr_ret = yr["last"] / yr["first"] - 1.0
    yr_win = float((yr_ret > 0).mean()) if len(yr_ret) else 0.0
    mo = eq.groupby("month")["equity"].agg(["first", "last"])
    mo_ret = mo["last"] / mo["first"] - 1.0
    mo_win = float((mo_ret > 0).mean()) if len(mo_ret) else 0.0
    mid = pd.Timestamp("2024-01-01")
    e_is = eq[eq["date"] < mid]
    e_oos = eq[eq["date"] >= mid]
    is_ann = float((e_is["equity"].iloc[-1] / e_is["equity"].iloc[0]) ** (252 / max(len(e_is), 1)) - 1) if len(e_is) > 10 else 0.0
    oos_ann = float((e_oos["equity"].iloc[-1] / e_oos["equity"].iloc[0]) ** (252 / max(len(e_oos), 1)) - 1) if len(e_oos) > 10 else 0.0
    roll20 = eq["equity"] / eq["equity"].shift(20) - 1.0
    roll_pos = float((roll20.dropna() > 0).mean()) if roll20.notna().sum() > 20 else 0.0
    # 稳定性综合分(0~100)：年度胜率30 + 月度胜率25 + 滚动20日胜率20 + IS/OOS同向25
    same_sign = 25.0 if (is_ann > 0 and oos_ann > 0) else (12.0 if (is_ann > 0) != (oos_ann > 0) else 0.0)
    stability = round(yr_win * 30 + mo_win * 25 + roll_pos * 20 + same_sign, 1)
    return dict(
        id=label, total_return=round(total_ret, 4), ann_return=round(ann_ret, 4),
        max_drawdown=round(mdd, 4), sharpe=round(sharpe, 3), win_rate=round(win_rate, 4),
        trade_count=int(len(trades)), calmar=round(calmar, 3), volatility=round(vol, 4),
        year_win_rate=round(yr_win, 4), month_win_rate=round(mo_win, 4),
        is_ann=round(is_ann, 4), oos_ann=round(oos_ann, 4),
        roll20_pos_rate=round(roll_pos, 4), stability_score=stability,
        yearly_returns={str(k): round(float(v), 4) for k, v in yr_ret.items()},
    )


# --------------------------------------------------------------------------- #
# 通用模拟：目标持仓 / 信号驱动，口径严格一致
# --------------------------------------------------------------------------- #
def _sell(row, pos, today, reason):
    op = float(row["open"])
    sell_px = op * (1 - SLIP)
    amt = pos["shares"] * sell_px
    fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
    pnl = (sell_px - pos["entry_price"]) * pos["shares"] - pos["entry_fee"] - fee
    return dict(code=pos["code"], buy_date=pos["entry_date"].strftime("%Y-%m-%d"),
                sell_date=today.strftime("%Y-%m-%d"), shares=pos["shares"],
                ret=pnl / pos["gross"], reason=reason,
                hold_bars=pos["n_bar"])


def sim_targets(by_date: dict, target_by_date: dict, dates: list, label: str,
                stop_loss=None, take_profit=None, score_map=None,
                buy_gap=(None, 0.097)) -> tuple[pd.DataFrame, pd.DataFrame]:
    """按每日目标持仓（T日收盘确定T+1目标）执行，统一成本/整手/T+1。"""
    cash, positions, equity, trades = CAPITAL, {}, [], []
    rng = np.random.default_rng(SEED + sum(ord(c) for c in label))
    for today in dates:
        trow = by_date.get(today)
        if trow is None or len(trow) == 0:
            continue
        # 1) 卖：开盘执行（目标不在持仓 / 止损止盈）
        target = set(target_by_date.get(today, []))
        for code in list(positions.keys()):
            pos = positions[code]
            row = trow.loc[code] if code in trow.index else None
            if row is None or row["volume"] <= 0:
                continue
            gap = float(row["open"]) / pos["entry_raw"] - 1.0
            reason = None
            if pos["exit_pending"]:
                reason = pos["exit_reason"]
            elif code not in target:
                reason = "rebalance"
            elif stop_loss is not None and gap <= stop_loss:
                reason = "open_stop"
            elif take_profit is not None and gap >= take_profit:
                reason = "take_profit"
            if reason:
                sell_px = float(row["open"]) * (1 - SLIP)
                amt = pos["shares"] * sell_px
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
                cash += amt - fee
                t = _sell(row, pos, today, reason)
                t["gross"] = pos["gross"]
                trades.append(t)
                del positions[code]
        # 2) 买：开盘执行目标中新入选标的
        cands = [c for c in target if c not in positions and c in trow.index]
        if score_map:
            cands.sort(key=lambda c: score_map.get((today, c), 0.0), reverse=True)
        else:
            rng.shuffle(cands)
        for code in cands:
            if len(positions) >= MAX_POS:
                break
            row = trow.loc[code]
            if row["volume"] <= 0 or np.isnan(row["open"]):
                continue
            gap = float(row["open"]) / float(row["prev_close"]) - 1.0 if row["prev_close"] > 0 else 0.0
            if (buy_gap[0] is not None and gap < buy_gap[0]) or (buy_gap[1] is not None and gap > buy_gap[1]):
                continue
            buy_px = float(row["open"]) * (1 + SLIP)
            last_eq = equity[-1][1] if equity else CAPITAL
            target_amt = min(last_eq * 0.10, cash * 0.98)
            shares = int(target_amt / (buy_px * LOT)) * LOT
            if shares < LOT:
                continue
            gross = shares * buy_px
            fee = max(MIN_COMM, gross * COMM_RATE) + gross * SLIP
            if gross + fee > cash:
                continue
            cash -= gross + fee
            positions[code] = dict(code=code, entry_date=today, entry_price=buy_px,
                                   entry_raw=float(row["open"]), shares=shares, gross=gross,
                                   entry_fee=fee, n_bar=0, exit_pending=False, exit_reason=None)
        # 3) 收盘盯市 + 收盘风控（仅用当日收盘信息，标记次日开盘卖出）
        mv = 0.0
        for code, pos in positions.items():
            row = trow.loc[code] if code in trow.index else None
            px = float(row["close"]) if row is not None else pos["entry_raw"]
            mv += pos["shares"] * px
            if row is None or row["volume"] <= 0:
                continue
            if stop_loss is not None and px / pos["entry_raw"] - 1.0 <= stop_loss:
                pos["exit_pending"], pos["exit_reason"] = True, "stop"
            elif take_profit is not None and px / pos["entry_raw"] - 1.0 >= take_profit:
                pos["exit_pending"], pos["exit_reason"] = True, "take_profit"
            pos["n_bar"] += 1
        equity.append((today, cash + mv, cash, len(positions)))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


def sim_signals(p: pd.DataFrame, dates: list, signal_rows: list, label: str,
                hold_days: int = 1, stop_loss=None, take_profit=None,
                buy_gap=(None, 0.097), max_new_per_day: int = 10) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T日收盘信号 → T+1开盘买入 → 持有 hold_days 个交易日后开盘卖出。"""
    by_date = group_by_date(p)
    sig_by_date = defaultdict(list)
    for d, c, sc in signal_rows:
        sig_by_date[d].append((c, sc))
    cash, positions, equity, trades = CAPITAL, {}, [], []
    rng = np.random.default_rng(SEED + sum(ord(c) for c in label))
    pending = {}
    for today in dates:
        trow = by_date.get(today)
        if trow is None or len(trow) == 0:
            continue
        # 1) 卖（开盘）
        for code in list(positions.keys()):
            pos = positions[code]
            row = trow.loc[code] if code in trow.index else None
            if row is None or row["volume"] <= 0:
                continue
            gap = float(row["open"]) / pos["entry_raw"] - 1.0
            reason = None
            if pos["exit_pending"]:
                reason = pos["exit_reason"]
            elif pos["n_bar"] >= hold_days:
                reason = "hold_limit"
            elif stop_loss is not None and gap <= stop_loss:
                reason = "open_stop"
            elif take_profit is not None and gap >= take_profit:
                reason = "take_profit"
            if reason:
                sell_px = float(row["open"]) * (1 - SLIP)
                amt = pos["shares"] * sell_px
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
                cash += amt - fee
                t = _sell(row, pos, today, reason)
                t["gross"] = pos["gross"]
                trades.append(t)
                del positions[code]
        # 2) 买（开盘执行昨日收盘信号）
        cands = list(pending.keys())
        rng.shuffle(cands)
        for code in cands:
            if len(positions) >= MAX_POS:
                break
            row = trow.loc[code] if code in trow.index else None
            if row is None or row["volume"] <= 0:
                continue
            gap = float(row["open_gap"])
            if np.isnan(gap) or (buy_gap[0] is not None and gap < buy_gap[0]) or (buy_gap[1] is not None and gap > buy_gap[1]):
                continue
            buy_px = float(row["open"]) * (1 + SLIP)
            last_eq = equity[-1][1] if equity else CAPITAL
            target_amt = min(last_eq * 0.10, cash * 0.98)
            shares = int(target_amt / (buy_px * LOT)) * LOT
            if shares < LOT:
                continue
            gross = shares * buy_px
            fee = max(MIN_COMM, gross * COMM_RATE) + gross * SLIP
            if gross + fee > cash:
                continue
            cash -= gross + fee
            positions[code] = dict(code=code, entry_date=today, entry_price=buy_px,
                                   entry_raw=float(row["open"]), shares=shares, gross=gross,
                                   entry_fee=fee, n_bar=0, exit_pending=False, exit_reason=None)
        # 3) 收盘盯市与风控
        mv = 0.0
        for code, pos in positions.items():
            row = trow.loc[code] if code in trow.index else None
            px = float(row["close"]) if row is not None else pos["entry_raw"]
            mv += pos["shares"] * px
            if row is None or row["volume"] <= 0:
                continue
            if stop_loss is not None and px / pos["entry_raw"] - 1.0 <= stop_loss:
                pos["exit_pending"], pos["exit_reason"] = True, "stop"
            elif take_profit is not None and px / pos["entry_raw"] - 1.0 >= take_profit:
                pos["exit_pending"], pos["exit_reason"] = True, "take_profit"
            pos["n_bar"] += 1
        equity.append((today, cash + mv, cash, len(positions)))
        # 4) 收盘生成次日候选
        new_sig = sig_by_date.get(today, [])
        cand = sorted(set(c for c, _ in new_sig if c in trow.index),
                      key=lambda c: max(s for cc, s in new_sig if cc == c), reverse=True)
        pending = {c: today for c in cand[:max_new_per_day]}
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


def group_by_date(p, cols=None):
    """按日期拆分为 {date: DataFrame(index=code)}。
    使用 groupby.indices 位置切片，避免 pandas groupby._sorted_data 对整表做二次全量复制。"""
    sub = p if cols is None else p[cols]
    return {d: sub.iloc[idx].set_index("code")
            for d, idx in sub.groupby("date", sort=False).indices.items()}


def sim_basket_timing(p, basket_by_date, dates, exposure_by_date, label):
    """日历择时：对等权流动性篮子整体开关仓位（T日收盘决策→T+1开盘调仓）。

    成本与个股口径一致：买入滑点0.05%+佣金0.025%=0.075%；
    卖出滑点0.05%+佣金0.025%+印花税0.1%=0.175%；一次完整进出0.25%。
    持仓收益采用 open-to-open（严格 T+1 开盘成交）。
    """
    sub = p.loc[p["date"].isin(dates), ["date", "code", "open"]].sort_values("date", kind="stable")
    by_date = group_by_date(sub)
    # 以「当日固定篮子」计算等权 open-to-open 收益，避免换仓日篮子价格水平跳变造成虚假收益
    r_oo = np.zeros(len(dates))
    for i in range(len(dates) - 1):
        g0, g1 = by_date[dates[i]], by_date[dates[i + 1]]
        cs = [c for c in basket_by_date[dates[i]] if c in g0.index and c in g1.index]
        if cs:
            r_oo[i] = float(np.mean(g1.loc[cs, "open"].values / g0.loc[cs, "open"].values - 1.0))
    cash = CAPITAL
    equity = []
    trades = []
    prev_exp = 0
    nav = 1.0
    entry_nav = 1.0
    entry_date = None
    for i, d in enumerate(dates):
        exp = 1 if exposure_by_date.get(d, False) else 0
        cost = 0.0
        if exp != prev_exp:
            if exp == 1:
                cost = 0.00075   # 买入：滑点+佣金
                entry_date = d
                entry_nav = nav
            else:
                cost = 0.00175   # 卖出：滑点+佣金+印花税
                if entry_date is not None:
                    trades.append(dict(code="BASKET", buy_date=entry_date.strftime("%Y-%m-%d"),
                                       sell_date=d.strftime("%Y-%m-%d"),
                                       ret=(nav / entry_nav - 1.0) - 0.0025))
                    entry_date = None
            prev_exp = exp
        nav *= (1.0 + exp * r_oo[i] - cost)
        cash = CAPITAL * nav
        equity.append((d, cash, cash if exp == 0 else 0.0, 20 if exp else 0))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


# --------------------------------------------------------------------------- #
# 各策略信号构建（全部 T 日收盘可得，无未来函数）
# --------------------------------------------------------------------------- #
def eval_slice(p):
    return p[(p["date"] >= EVAL_START) & (p["date"] < EVAL_END)]


def build_liquid_basket(p, dates, n=20, rebal=20):
    """每 rebal 交易日按过去20日中位成交额选 n 只流动性最好的股票。"""
    amt20 = p.groupby("code", sort=False)["amount"].transform(lambda s: s.rolling(20, min_periods=20).median())
    p2 = p[["date", "code", "amount", "close", "pctChg"]].copy()
    p2["amt20"] = amt20
    by_date = group_by_date(p2)
    target_by_date = {}
    cur = []
    for i, d in enumerate(dates):
        if i % rebal == 0:
            g = by_date[d]
            g = g[(g["amt20"] > 5e7) & (g["close"] > 2.0) & (g["pctChg"].abs() < 9.5)]
            cur = list(g.sort_values("amt20", ascending=False).head(n).index)
        target_by_date[d] = list(cur)
    return target_by_date


def gen_timing_targets(p, dates, exposure_fn, n=20):
    basket = build_liquid_basket(p, dates, n=n)
    return {d: (basket[d] if exposure_fn(d) else []) for d in dates}


def gen_digit_targets(p, dates, mode="ending8", n=10, rebal=20):
    by_date = group_by_date(p)
    amt20 = p.groupby("code", sort=False)["amount"].transform(lambda s: s.rolling(20, min_periods=20).median())
    amt_by = {}
    for (d, c), v in zip(zip(p["date"], p["code"]), amt20):
        amt_by[(d, c)] = v
    out = {}
    cur = []
    for i, d in enumerate(dates):
        if i % rebal == 0:
            g = by_date[d]
            codes = [c for c in g.index if amt_by.get((d, c), 0) > 5e7
                     and g.loc[c, "close"] > 2.0 and abs(g.loc[c, "pctChg"]) < 9.5]
            if mode == "ending8":
                codes = [c for c in codes if c.endswith("8")]
            elif mode == "not4":
                codes = [c for c in codes if not c.endswith("4")]
            scores = {c: amt_by[(d, c)] for c in codes}
            cur = sorted(codes, key=lambda c: scores[c], reverse=True)[:n]
        out[d] = list(cur)
    return out


def gen_hotword(p, names, hold_days=5):
    """quantide 魔性汉字热词因子：涨停股词频→含热词未涨停股。"""
    stop_chars = set("股份科技控股集团有限")
    out = []
    for d, g in p.groupby("date", sort=False):
        g = g[g["date"] >= EVAL_START]
        if len(g) == 0:
            continue
        lu = g[g["is_lu"]]
        if len(lu) < 3:
            continue
        words = []
        for c in lu["code"]:
            nm = names.get(c, "").replace(" ", "").replace("ST", "").replace("*", "")
            for ch in ("股", "份", "科", "技", "控", "股"):
                nm = nm.replace(ch, "")
            if len(nm) >= 2:
                words.extend(nm[i:i+2] for i in range(len(nm) - 1) if not any(x in stop_chars for x in nm[i:i+2]))
            words.extend(list(nm))
        if not words:
            continue
        top = Counter(words).most_common(1)[0][0]
        cand = g[(~g["is_lu"]) & (g["code"].map(names).fillna("").str.contains(top, regex=False)) &
                 (g["amount"] >= 3e7) & (g["pctChg"].between(-3, 9))]
        for c, sc in zip(cand["code"], cand["amt_rank"]):
            out.append((d, c, float(sc)))
    return out


def main():
    t0 = time.time()
    p, daily = prepare()
    names = load_names()
    dates = sorted(d for d in p["date"].unique() if pd.Timestamp(EVAL_START) <= d <= pd.Timestamp(EVAL_END))
    print(f"[dates] {len(dates)} | {dates[0].date()} ~ {dates[-1].date()}", flush=True)
    ev = eval_slice(p)

    results = []
    curves = {}

    def record(cid, eq, tr):
        m = calc_metrics(eq, tr, cid)
        meta = next(x for x in CATALOG if x["id"] == cid)
        m.update({k: meta[k] for k in ("name", "cat", "source", "url", "rule", "note")})
        results.append(m)
        curves[cid] = [dict(date=d.strftime("%Y-%m-%d"), equity=round(float(v), 2))
                       for d, v in zip(eq["date"], eq["equity"])]
        print(f"  {cid} {meta['name']:14s} | 年化{m['ann_return']*100:+6.2f}% 回撤{m['max_drawdown']*100:6.2f}% "
              f"夏普{m['sharpe']:+5.2f} 胜率{m['win_rate']*100:5.1f}% 交易{m['trade_count']:5d} 稳定{m['stability_score']:4.1f}", flush=True)

    # ---- 基准1：沪深300ETF(510300) 买入持有（前复权，ETF免印花税） ----
    print("[run] 基准 沪深300ETF ...", flush=True)
    etf = pd.read_csv(ROOT / "output" / "wudim_data" / "etf_universe" / "510300.csv", encoding="utf-8-sig")
    etf["date"] = pd.to_datetime(etf["date"])
    etf = etf[(etf["date"] >= EVAL_START) & (etf["date"] <= EVAL_END)].sort_values("date")
    etf = etf.dropna(subset=["open", "close"])
    shares = int((CAPITAL * 0.999) / (float(etf["open"].iloc[0]) * (1 + SLIP)))
    cash = CAPITAL - shares * float(etf["open"].iloc[0]) * (1 + SLIP) - shares * float(etf["open"].iloc[0]) * (COMM_RATE + SLIP)
    eq = pd.DataFrame(dict(date=etf["date"].values,
                           equity=cash + shares * etf["close"].values,
                           cash=cash, n_pos=1))
    bench = calc_metrics(eq, pd.DataFrame(), "BENCH")
    bench.update(dict(name="沪深300ETF基准", cat="基准", source="510300 前复权日线（ETF免印花税）",
                      url="", rule="2021-01-04开盘买入并持有至2026-12-24，买入滑点0.05%+佣金0.025%",
                      note="主基准：宽基指数代理"))
    results.append(bench)
    curves["BENCH"] = [dict(date=d.strftime("%Y-%m-%d"), equity=round(float(v), 2))
                       for d, v in zip(eq["date"], eq["equity"])]

    # ---- 基准2：等权流动性篮子（20只，每20日再平衡， T+1开盘调仓） ----
    print("[run] 基准 等权流动性篮子 ...", flush=True)
    b_target = build_liquid_basket(p, dates, n=20)
    by_date_all = group_by_date(p)
    eq2, tr2 = sim_basket_timing(p, b_target, dates, {d: True for d in dates}, "BENCH_EQ")
    b2 = calc_metrics(eq2, tr2, "BENCH_EQ")
    b2.update(dict(name="等权流动性基准", cat="基准", source="本地主板2817只清洗池 Top20 流动性等权",
                   url="", rule="每20个交易日按过去20日中位成交额选20只等权持有", note="辅助基准：高流动性篮子"))
    results.append(b2)
    curves["BENCH_EQ"] = [dict(date=d.strftime("%Y-%m-%d"), equity=round(float(v), 2))
                          for d, v in zip(eq2["date"], eq2["equity"])]

    # ---- Q01 黑周四空仓 ----
    print("[run] Q01 黑周四空仓 ...", flush=True)
    eq, tr = sim_basket_timing(p, b_target, dates, {d: d.weekday() != 3 for d in dates}, "Q01")
    record("Q01", eq, tr)

    # ---- Q02 只持周二 ----
    print("[run] Q02 只持周二 ...", flush=True)
    eq, tr = sim_basket_timing(p, b_target, dates, {d: d.weekday() == 1 for d in dates}, "Q02")
    record("Q02", eq, tr)

    # ---- Q03 国庆先抑后扬 ----
    print("[run] Q03 国庆先抑后扬 ...", flush=True)
    dser = pd.DatetimeIndex(dates)
    gap_days = np.diff(dser.values).astype("timedelta64[D]").astype(int)
    # 长假（间隔>=7天）且跨10月1日：节前2日买入、节后第5日卖出
    long_gaps = {i for i, g in enumerate(gap_days) if g >= 7 and
                 pd.Timestamp(dser[i]).month in (9, 10) and pd.Timestamp(dser[i+1]).month in (10, 11)}
    hold_idx = set()
    for i in long_gaps:
        for k in range(max(0, i - 1), min(len(dates) - 1, i + 5)):
            hold_idx.add(k)
    eq, tr = sim_basket_timing(p, b_target, dates, {d: dates.index(d) in hold_idx for d in dates}, "Q03")
    record("Q03", eq, tr)

    # ---- Q04 魔性汉字热词因子 ----
    print("[run] Q04 魔性汉字热词 ...", flush=True)
    sig4 = gen_hotword(p, names, hold_days=5)
    eq, tr = sim_signals(p, dates, sig4, "Q04", hold_days=5, buy_gap=(None, 0.05))
    record("Q04", eq, tr)

    # ---- Q05 吉利代码尾号8 / Q06 回避尾号4 ----
    for cid, mode in (("Q05", "ending8"), ("Q06", "not4")):
        print(f"[run] {cid} {mode} ...", flush=True)
        tg = gen_digit_targets(p, dates, mode=mode)
        eq, tr = sim_targets(by_date_all, tg, dates, cid)
        record(cid, eq, tr)

    # ---- Q07 高开>2%隔夜T+1 ----
    print("[run] Q07 高开>2%隔夜 ...", flush=True)
    m7 = ev[(ev["open_gap"] > 0.02) & (ev["open_gap"] < 0.097) & (ev["amount"] >= 3e7) & (ev["close"] > 2.0)]
    sig7 = [(d, c, float(s)) for d, c, s in zip(m7["date"], m7["code"], m7["amt_rank"])]
    eq, tr = sim_signals(p, dates, sig7, "Q07", hold_days=1)
    record("Q07", eq, tr)

    # ---- Q08 一夜持股法·日线版 ----
    print("[run] Q08 一夜持股法 ...", flush=True)
    m8 = ev[(ev["pctChg"].between(3.0, 5.0)) & (ev["vol_ratio5"] > 1.0) &
            (ev["vol_ratio5"] < 3.0) & (ev["close_pos"] > 0.6) &
            ((ev["high"] - ev["close"]) / ev["high"] <= 0.02) &
            (ev["close"] >= ev["vwap_proxy"]) & (ev["day_idx_ret"].fillna(0) < ev["pctChg"] / 100.0) &
            (ev["amount"] >= 5e7) & (~ev["is_lu"])]
    sig8 = [(d, c, float(s)) for d, c, s in zip(m8["date"], m8["code"], m8["amt_rank"])]
    eq, tr = sim_signals(p, dates, sig8, "Q08", hold_days=1)
    record("Q08", eq, tr)

    # ---- Q09 首板次日追 ----
    print("[run] Q09 首板次日追 ...", flush=True)
    m9 = ev[ev["is_lu"] & (~ev["is_oneword"]) & (~ev["prev_is_lu"].fillna(False)) & (ev["amount"] >= 3e7)]
    sig9 = [(d, c, float(s)) for d, c, s in zip(m9["date"], m9["code"], m9["amt_rank"])]
    eq, tr = sim_signals(p, dates, sig9, "Q09", hold_days=1)
    record("Q09", eq, tr)

    # ---- Q10 跌停次日抄底 ----
    print("[run] Q10 跌停次日抄底 ...", flush=True)
    m10 = ev[ev["is_dt"] & (~ev["oneword_dt"]) & (ev["amount"] >= 3e7)]
    sig10 = [(d, c, float(s)) for d, c, s in zip(m10["date"], m10["code"], m10["amt_rank"])]
    eq, tr = sim_signals(p, dates, sig10, "Q10", hold_days=10)
    record("Q10", eq, tr)

    # ---- Q11 急跌5日V字反抽 ----
    print("[run] Q11 急跌5日V字 ...", flush=True)
    m11 = ev[(ev["ret5"].between(-0.35, -0.20)) & (ev["low"] <= ev["low10"] + 1e-6) &
             (ev["close"] > ev["open"]) & (ev["amount"] >= 3e7)]
    sig11 = [(d, c, float(s)) for d, c, s in zip(m11["date"], m11["code"], m11["amt_rank"])]
    eq, tr = sim_signals(p, dates, sig11, "Q11", hold_days=5)
    record("Q11", eq, tr)

    # ---- Q12 缩量超跌反弹 ----
    print("[run] Q12 缩量超跌反弹 ...", flush=True)
    m12 = ev[(ev["ret5"] < -0.06) & (ev["vol_ratio5"] < 0.75) &
             (ev["vol_std5"] / ev["vol_std5_prev"].replace(0, np.nan) < 0.85) &
             (ev["amount"] >= 3e7)].copy()
    m12["score"] = -m12["ret5"] * 0.6 + (1 - m12["vol_ratio5"]) * 0.4
    sig12 = [(d, c, float(s)) for d, c, s in zip(m12["date"], m12["code"], m12["score"])]
    eq, tr = sim_signals(p, dates, sig12, "Q12", hold_days=5, stop_loss=-0.03, take_profit=0.05)
    record("Q12", eq, tr)

    # ---- 有效性排序 ----
    # 综合分：夏普25 + 稳定性20 + 年化20 + 回撤控制20 + 超额收益15（相对基准）
    valid = [r for r in results if not r["id"].startswith("BENCH")]
    b_sh = bench["sharpe"]
    for r in valid:
        sh_s = max(0, min(25, (r["sharpe"] - (-1.0)) / 2.0 * 25))
        st_s = r["stability_score"] * 0.20
        an_s = max(0, min(20, (r["ann_return"] + 0.3) / 0.6 * 20))
        dd_s = max(0, min(20, (1 + r["max_drawdown"]) * 20))
        ex_s = max(0, min(15, (r["ann_return"] - bench["ann_return"] + 0.3) / 0.6 * 15))
        r["effectiveness_score"] = round(sh_s + st_s + an_s + dd_s + ex_s, 1)
        r["excess_ann_vs_bench"] = round(r["ann_return"] - bench["ann_return"], 4)
        r["beat_bench"] = bool(r["ann_return"] > bench["ann_return"] and r["sharpe"] > b_sh)
    ranking = sorted(valid, key=lambda x: x["effectiveness_score"], reverse=True)
    for i, r in enumerate(ranking, 1):
        r["rank"] = i

    out = dict(
        meta=dict(
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            universe="主板清洗池 2817 只 qfq 日线",
            warmup=H.WARMUP, eval_start=EVAL_START, eval_end=EVAL_END,
            trading_days=len(dates),
            capital=CAPITAL, lot=LOT, max_pos=MAX_POS,
            cost=dict(commission_rate=COMM_RATE, min_commission=MIN_COMM,
                      slippage_per_side=SLIP, stamp_duty_sell=STAMP),
            execution="T日收盘确认信号 / T+1开盘成交 / T+1制度 / 无未来函数",
            benchmark=bench,
            total_elapsed=round(time.time() - t0, 1),
        ),
        catalog=CATALOG,
        results=results,
        ranking=[r["id"] for r in ranking],
        curves=curves,
    )
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n[done] {OUT_JSON} | {time.time()-t0:.1f}s", flush=True)
    print("[ranking]", " > ".join(f"{r['rank']}.{r['id']}{r['name']}" for r in ranking), flush=True)
    return out


if __name__ == "__main__":
    main()

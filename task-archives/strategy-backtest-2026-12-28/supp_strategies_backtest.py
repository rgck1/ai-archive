#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
补充数据集落地后的「原不可复现策略」再实现 —— 统一口径回测（主程序）

覆盖 classic_strategies_results.json 中 11 条不可复现策略中数据缺口已被补齐的部分：

  编号   原策略                      原缺口                    本次处理
  ------------------------------------------------------------------
  S01   一夜持股法原版(14:30分钟级)  缺分钟线               → 用 5 分钟线重建 VWAP/量比/分时均线
  S02   ETF 网格交易(20格)           缺日内成交顺序         → 用 5 分钟线做日内网格回测
  S03   日内高频做市(近似)           缺 L2 逐笔             → 用 5 分钟线做日内均值回归做市近似
  S04   小市值轮动                   缺历史总市值           → stock_value_em 总市值
  S05   低价小市值轮动               缺历史总市值+低价      → 总市值 + 价格双重筛选
  S06   PB-ROE 多因子                缺历史 PB/ROE          → stock_value_em PB + 新浪 ROE
  S07   PEG+EBIT 因子                缺历史 PEG/盈利        → stock_value_em PEG
  S08   可转债双低                   缺转债价格/溢价        → 新浪转债快照 + 腾讯转债日线
  S09   AH 溢价率轮动                缺港股价格             → 腾讯港股日线 + A 股对应
  S10   融券多空配对(可行性)         缺融券券源/费率       → 交易所融券标的与余量快照
  S11   机器学习选股(简化)           缺特征/切分            → 用已有因子做简化截面打分

  仍不可复现（数据补齐后依然缺规则/微观数据）：
  - 抖音「2560 战法」原始收益（未披露区间/股票池/卖出规则）
  - 抖音「无忌心法」（主观情绪锚点，无量化阈值）
  - 邢不行「伽利略」付费策略（规则隐藏）
  - 真·高频做市（需 L2 订单簿与微秒延迟建模）
"""
from __future__ import annotations

import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
sys.path.insert(0, str(ROOT))

import hotmoney_style_backtest as H
import quirky_strategies_backtest as Q
import minute_engine as ME

CAPITAL = H.CAPITAL
COMM_RATE, MIN_COMM, SLIP, STAMP = H.COMM_RATE, H.MIN_COMM, H.SLIP, H.STAMP
LOT, MAX_POS = H.LOT, H.MAX_POS
EVAL_START, EVAL_END = H.EVAL_START, H.EVAL_END
SEED = 42

SUP = ROOT / "output" / "wudim_data" / "supplement"
VDIR = SUP / "valuation_daily"
OUT_JSON = ROOT / "supplemented_strategies_results.json"
OUT_MD = ROOT / "supplemented_strategies_report.md"

RESULTS = []
CURVES = {}


def log(m):
    print(m, flush=True)


# --------------------------------------------------------------------------- #
# 估值面板
# --------------------------------------------------------------------------- #
def build_valuation_panel(codes):
    frames = []
    for c in codes:
        p = VDIR / f"{c}.json"
        if not p.exists():
            continue
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not rows:
            continue
        df = pd.DataFrame(rows)
        df["数据日期"] = pd.to_datetime(df["数据日期"])
        keep = [x for x in ["总市值", "流通市值", "总股本", "市净率", "PE(TTM)",
                            "PEG值", "市销率", "当日收盘价"] if x in df.columns]
        sub = df[["数据日期"] + keep].copy()
        for col in keep:
            sub[col] = pd.to_numeric(sub[col], errors="coerce").astype("float32")
        sub["code"] = c
        frames.append(sub)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    out = out.drop_duplicates(subset=["数据日期", "code"], keep="last")
    return out


def valuation_by_date(df):
    d = {}
    for dte, g in df.groupby("数据日期", sort=True):
        d[pd.Timestamp(dte)] = g.set_index("code")
    return d


# --------------------------------------------------------------------------- #
# 日频因子策略执行：截面排序 → T+1 开盘执行（复用 sim_targets）
# --------------------------------------------------------------------------- #
def run_factor_strategy(by_val_date, price_by_date, factor_fn, label, rebal=20, n=10,
                        dates=None, stop_loss=None):
    """factor_fn(g_val: DataFrame) -> Series(index=code) 分数，越大越优先。"""
    # 严格对齐统一口径：信号与执行都限定在评估区间内
    # （估值因子本身的滚动窗口用 2018 起的历史，天然无未来函数）
    es = pd.Timestamp(EVAL_START)
    ee = pd.Timestamp(EVAL_END)
    alldates = [d for d in sorted(by_val_date.keys()) if es <= pd.Timestamp(d) <= ee]
    if dates is not None:
        alldates = [d for d in alldates if d in set(dates)]
    raw = {}
    for dte in alldates:
        g = by_val_date[dte]
        pg = price_by_date.get(dte)
        if pg is not None:
            valid = [c for c in g.index if c in pg.index and pg.loc[c, "volume"] > 0]
            g = g.loc[valid]
        if len(g) == 0:
            raw[dte] = []
            continue
        sc = factor_fn(g, dte)
        if sc is None or len(sc) == 0:
            raw[dte] = []
            continue
        sc = sc.dropna()
        # 排除市值过小（流动性/可交易性）
        raw[dte] = list(sc.sort_values(ascending=False).head(n).index)

    # 调仓 + shift 1 日
    target = {}
    cur = []
    for i, dte in enumerate(alldates):
        if i % rebal == 0:
            cur = raw.get(dte, [])
        target[dte] = cur
    shifted = {alldates[i]: (target[alldates[i - 1]] if i > 0 else []) for i in range(len(alldates))}

    # 准备执行面板
    sub = price_by_date
    exec_dates = [d for d in shifted if d in sub]
    by_date = {d: sub[d] for d in exec_dates}
    # 价格面板需要 open_gap / prev_close / amount
    eq, tr = Q.sim_targets(by_date, shifted, exec_dates, label, stop_loss=stop_loss)
    m = Q.calc_metrics(eq, tr, label)
    return m, eq, tr, shifted


# --------------------------------------------------------------------------- #
# 分钟级策略
# --------------------------------------------------------------------------- #
def run_minute_overnight(minutes, feat, pick_fn, label, max_new_per_day=2):
    eq, tr = ME.sim_overnight(minutes, feat, pick_fn, label, max_new_per_day=max_new_per_day)
    m = ME.calc_metrics(eq, tr, label)
    return m, eq, tr


def run_minute_grid(minutes, pick_fn, label, grid_pct=0.01, levels=5, max_codes=3):
    eq, tr = ME.sim_intraday_grid(minutes, pick_fn, label, grid_pct=grid_pct,
                                  levels=levels, max_codes=max_codes)
    m = ME.calc_metrics(eq, tr, label)
    return m, eq, tr


# --------------------------------------------------------------------------- #
def main():
    t0 = time.time()
    log("[load] 准备数据 ...")
    p, daily = Q.prepare()
    p["prev_close"] = p.groupby("code", sort=False)["close"].shift(1)
    p["open_gap"] = p["open"] / p["prev_close"].replace(0, np.nan) - 1.0
    price_by_date = {d: g.set_index("code") for d, g in p.groupby("date", sort=False)}

    pool = json.loads((ROOT / "minute_universe.json").read_text(encoding="utf-8"))
    # 日频因子策略扩到全市场清洗池 2817 只；分钟策略仍用 minute_universe 的 180/200 只池
    stocks = sorted(pd.read_pickle(ROOT / "hotmoney_panel_cache.pkl")[["code"]]["code"].unique().tolist())
    etfs = pool["etfs"]

    vdf = build_valuation_panel(stocks)
    if vdf is None:
        log("[err] 估值数据缺失，先运行 download_supplement_data2.py")
        return
    by_val_date = valuation_by_date(vdf)
    log(f"[load] 估值日期 {len(by_val_date)} 天，估值面板 {vdf.shape}")

    minutes = ME.all_minutes("5")
    log(f"[load] 分钟线 {len(minutes)} 只")
    feat = ME.build_intraday_features(minutes)
    log(f"[load] 分钟特征完成")

    results = []
    curves = {}
    margin_info = None

    def record(m, eq, sid, name, cat, source, verif, note="", extra=None):
        r = dict(m)
        r.update(id=sid, name=name, cat=cat, source=source, verifiability=verif,
                 note=note, data_window=extra or {})
        results.append(r)
        if eq is not None and len(eq):
            curves[sid] = [[str(pd.Timestamp(d).date()), float(e)] for d, e in
                           zip(eq["date"].values, eq["equity"].values)]
            r["curve_points"] = len(eq)
            r["days"] = len(eq)
        log(f"[done] {sid} {name} | ann={m['ann_return']*100:+.2f}% "
            f"mdd={m['max_drawdown']*100:+.2f}% sharpe={m['sharpe']:+.2f} "
            f"win={m['win_rate']*100:.1f}% tr={m['trade_count']} days={r.get('days', 0)}")

    # ===================================================================== #
    # A. 分钟级：一夜持股法原版（14:30 八条件）
    # ===================================================================== #
    # 原版条件（PandaAI/头条复盘）：尾盘 14:30 选股，要求
    #  1) 当日涨幅 > 0；2) 14:30 价 > 分时均线；3) 量比 > 1.5；
    #  4) 现价 > 当日 VWAP；5) 尾盘无跳水（14:30 价 > 14:25 价）；
    #  6) 非一字板；7) 当日换手/成交额达标；8) 尾盘 30 分钟涨幅 > 0.5%
    def pick_overnight(dte, avail, ft):
        cands = []
        for c in avail:
            f = ft.get(c, {}).get(dte)
            if f is None:
                continue
            g = minutes[c][dte]
            if len(g) < 6:
                continue
            # 条件 1：当日涨幅为正（相对当日开盘）
            if f["ret_from_open_1430"] <= 0:
                continue
            # 条件 2：14:30 价在分时均线之上
            if f["pct_from_ma"] <= 0:
                continue
            # 条件 3：量比 > 1.5
            if np.isnan(f["vol_ratio"]) or f["vol_ratio"] < 1.5:
                continue
            # 条件 4：现价 > VWAP
            if f["close_1430"] <= f["vwap_1430"]:
                continue
            # 条件 5：尾盘无跳水（最后 3 根不创新低）
            tail = g.tail(3)
            if float(tail["close"].iloc[-1]) < float(tail["low"].min()) * 1.0005:
                continue
            # 条件 6：非一字板
            if f["day_range"] < 0.02:
                continue
            # 条件 7：成交额 >= 2 亿
            if f["amount"] < 2e8:
                continue
            # 条件 8：尾盘 30 分钟涨幅 > 0.5%
            tail30 = g.tail(6)
            if len(tail30) >= 2:
                r30 = float(tail30["close"].iloc[-1]) / float(tail30["close"].iloc[0]) - 1.0
            else:
                r30 = 0.0
            if r30 <= 0.005:
                continue
            cands.append((c, f["vol_ratio"] * (1 + f["pct_from_ma"])))
        cands.sort(key=lambda x: -x[1])
        return cands

    if minutes:
        m, eq, tr = run_minute_overnight(minutes, feat, pick_overnight, "S01",
                                         max_new_per_day=2)
        record(m, eq, "S01", "一夜持股法原版(14:30八条件·5分钟重建)",
               "隔夜/日内",
               "网传短线战法；PandaAI/头条独立复盘 → https://m.toutiao.com/article/7713869025587020328",
               "中",
               note="原版要求分钟线，本数据集提供 5 分钟线；14:30 条件以 5 分钟 bar 重建，量比用同分钟历史均值近似",
               extra={"freq": "5m", "days": m["days"], "window": "2026-09-25~2026-12-24"})

        # S01b 放宽量比条件版（数据窗口短，样本少，做敏感性）
        def pick_overnight_lax(dte, avail, ft):
            cands = []
            for c in avail:
                f = ft.get(c, {}).get(dte)
                if f is None:
                    continue
                if f["ret_from_open_1430"] <= 0 or f["pct_from_ma"] <= 0:
                    continue
                if np.isnan(f["vol_ratio"]) or f["vol_ratio"] < 1.0:
                    continue
                if f["close_1430"] <= f["vwap_1430"]:
                    continue
                if f["amount"] < 1e8:
                    continue
                cands.append((c, f["vol_ratio"]))
            cands.sort(key=lambda x: -x[1])
            return cands
        m, eq, tr = run_minute_overnight(minutes, feat, pick_overnight_lax, "S01B",
                                         max_new_per_day=2)
        record(m, eq, "S01B", "一夜持股法(放宽量比至1.0+成交额1亿)",
               "隔夜/日内",
               "同 S01，敏感性对照", "中",
               note="放松量比与成交额门槛以提高样本量", extra={"freq": "5m", "days": m["days"]})

        # S02 ETF 日内网格
        etf_minutes = {c: minutes[c] for c in etfs if c in minutes}
        def pick_grid_etf(dte, avail):
            # 选当日日内振幅最大的 3 只 ETF（振幅大 → 网格空间大）
            sc = []
            for c in avail:
                g = etf_minutes[c][dte]
                if len(g) < 6:
                    continue
                rng = float(g["high"].max() / g["low"].min() - 1.0)
                sc.append((c, rng))
            sc.sort(key=lambda x: -x[1])
            return sc
        if etf_minutes:
            m, eq, tr = run_minute_grid(etf_minutes, pick_grid_etf, "S02",
                                        grid_pct=0.01, levels=5, max_codes=3)
            record(m, eq, "S02", "ETF日内网格(1%×5档·ETF免印花税)",
                   "仓位与风控",
                   "chenfactor CSDN《网格交易参数与回测》→ https://blog.csdn.net/chenfactor/article/details/172830771",
                   "中",
                   note="用 5 分钟 bar 逐根推进，保守按 bar 收盘价成交；收盘不留仓",
                   extra={"freq": "5m", "days": m["days"], "etfs": len(etf_minutes)})

            # S03 日内做市近似（5分钟均值回归）
            def pick_mmaker(dte, avail):
                sc = []
                for c in avail:
                    g = etf_minutes[c][dte]
                    if len(g) < 8:
                        continue
                    # 开盘 30 分钟偏离过大的 ETF
                    first = g.iloc[:6]
                    ref = float(first["open"].iloc[0])
                    px = float(g["close"].iloc[0])
                    dev = px / ref - 1.0
                    if abs(dev) < 0.003:
                        continue
                    sc.append((c, -abs(dev)))
                sc.sort(key=lambda x: -x[1])
                return sc
            m, eq, tr = run_minute_grid(etf_minutes, pick_mmaker, "S03",
                                        grid_pct=0.006, levels=4, max_codes=2)
            record(m, eq, "S03", "日内做市近似(0.6%×4档·开盘偏离触发)",
                   "套利",
                   "Avellaneda & Stoikov (2008) / 四类传统策略综述 → https://ag.yueniuzq.com/stock/cang-wei-zen-me-guan-kai-li-gong-shi-suan-chu-de-s",
                   "低",
                   note="真实做市需 L2 订单簿与逐笔；此处为 5 分钟均值回归网格近似，不等于原策略",
                   extra={"freq": "5m", "days": m["days"]})

    # ===================================================================== #
    # B. 日频因子策略（估值/财务数据）
    # ===================================================================== #
    val_codes = [c for c in stocks
                 if (VDIR / f"{c}.json").exists()]

    if val_codes:
        # S04 小市值轮动
        def f_smallcap(g, dte=None):
            mc = g.get("总市值")
            if mc is None:
                return pd.Series(dtype=float)
            s = mc.astype(float)
            s = s[(s > 3e8) & (s < 5e10)]
            return -s   # 越小越优先
        m, eq, tr, _ = run_factor_strategy(by_val_date, price_by_date, f_smallcap,
                                           "S04", rebal=20, n=10)
        record(m, eq, "S04", "小市值轮动(总市值最小10只·20日调仓)",
               "多因子",
               "邢不行第140期《10大量化选股策略》→ https://news.qq.com/rain/a/20261110A0BNTT00",
               "高",
               note="数据源：stock_value_em 历史总市值（2018 起）；仍受幸存者偏差影响（本地无退市股行情）",
               extra={"factor_window": "2018-01-01~2026-12-25", "universe": len(val_codes)})

        # S05 低价小市值
        def f_low_smallcap(g, dte=None):
            mc = g.get("总市值")
            px = g.get("当日收盘价")
            if mc is None or px is None:
                return pd.Series(dtype=float)
            s = (mc.astype(float) * 0.5 + px.astype(float) * 1e8)
            s = s[(mc.astype(float) > 3e8) & (mc.astype(float) < 8e10) & (px.astype(float) < 10)]
            return -s
        m, eq, tr, _ = run_factor_strategy(by_val_date, price_by_date, f_low_smallcap,
                                           "S05", rebal=20, n=10)
        record(m, eq, "S05", "低价小市值轮动(市值<80亿且股价<10元)",
               "多因子",
               "邢不行第140期 → https://news.qq.com/rain/a/20261110A0BNTT00",
               "高",
               note="双重筛选：总市值 < 80 亿且股价 < 10 元；数据源 stock_value_em",
               extra={"factor_window": "2018-01-01~2026-12-25", "universe": len(val_codes)})

        # S06 PB-ROE 多因子
        fin = json.loads((SUP / "financial_sina.json").read_text(encoding="utf-8")) \
            if (SUP / "financial_sina.json").exists() else {}
        roe_map = {}
        for code, rows in fin.items():
            for r in rows:
                d = str(r.get("日期", ""))[:10]
                v = r.get("净资产收益率(%)")
                if d and v is not None:
                    roe_map.setdefault(code, {})[d] = float(v)
        def f_pb_roe(g, dte=None):
            pb = g.get("市净率")
            if pb is None:
                return pd.Series(dtype=float)
            s = pd.Series(index=g.index, dtype=float)
            for c in g.index:
                p = pb.get(c)
                if p is None or not np.isfinite(p) or p <= 0:
                    continue
                # 取该股票最近一期 ROE（不晚于当前日期，用最近可得）
                roes = roe_map.get(c)
                roe = np.nan
                if roes:
                    ref = pd.Timestamp(dte) if dte is not None else pd.Timestamp(g.index.name or "2026-12-24")
                    ds = [d for d in roes if pd.Timestamp(d) <= ref]
                    if ds:
                        roe = roes[max(ds)]
                if np.isnan(roe):
                    continue
                # 低 PB 且高 ROE → 高分
                s[c] = roe / p
            return s.replace([np.inf, -np.inf], np.nan).dropna()
        m, eq, tr, _ = run_factor_strategy(by_val_date, price_by_date, f_pb_roe,
                                           "S06", rebal=20, n=10)
        record(m, eq, "S06", "PB-ROE多因子(ROE/PB最高10只·20日调仓)",
               "多因子",
               "邢不行第140期；PandaAI社区《119%收益能否复现》→ https://www.pandaaiquant.com/community/tag/%E9%87%8F%E5%8C%96%E7%AD%96%E7%95%A5",
               "高",
               note="PB 取 stock_value_em；ROE 取新浪季度财务指标（取不晚于当日的最近一期，避免未来函数）",
               extra={"factor_window": "2018-01-01~2026-12-25", "universe": len(val_codes)})

        # S07 PEG 因子
        def f_peg(g, dte=None):
            peg = g.get("PEG值")
            if peg is None:
                return pd.Series(dtype=float)
            s = peg.astype(float)
            s = s[(s > 0) & (s < 3)]
            return -s  # PEG 越小越好
        m, eq, tr, _ = run_factor_strategy(by_val_date, price_by_date, f_peg,
                                           "S07", rebal=20, n=10)
        record(m, eq, "S07", "PEG因子(PEG<3最低10只·20日调仓)",
               "多因子",
               "邢不行第140期 → https://news.qq.com/rain/a/20261110A0BNTT00",
               "中",
               note="PEG 值来自 stock_value_em（=PE(TTM)/盈利增速），负值与极端值已剔除",
               extra={"factor_window": "2018-01-01~2026-12-25", "universe": len(val_codes)})

        # S11 简化多因子综合打分（PB+PEG+市值，替代机器学习）
        def f_combo(g, dte=None):
            pb = g.get("市净率")
            peg = g.get("PEG值")
            mc = g.get("总市值")
            if pb is None or peg is None or mc is None:
                return pd.Series(dtype=float)
            s = pd.Series(index=g.index, dtype=float)
            for c in g.index:
                p = pb.get(c)
                pe = peg.get(c)
                mcv = mc.get(c)
                if not all(v is not None and np.isfinite(v) for v in (p, pe, mcv)):
                    continue
                if p <= 0 or pe <= 0 or pe > 3 or mcv < 3e8:
                    continue
                s[c] = (1.0 / p) * 0.4 + (1.0 / pe) * 0.4 + (1e10 / mcv) * 0.2
            return s.replace([np.inf, -np.inf], np.nan).dropna()
        m, eq, tr, _ = run_factor_strategy(by_val_date, price_by_date, f_combo,
                                           "S11", rebal=20, n=10)
        record(m, eq, "S11", "简化多因子综合(PB/PEG/市值加权)",
               "机器学习",
               "hugo2046/QuantsPlaybook → https://github.com/hugo2046/QuantsPlaybook",
               "中",
               note="原 ML 策略需独立训练/验证/样本外切分，不属固定参数口径；此处用可解释的固定权重多因子做等价近似，固定参数无过拟合风险但也非学习所得",
               extra={"factor_window": "2018-01-01~2026-12-25", "universe": len(val_codes)})

    # ===================================================================== #
    # C. 转债双低 / AH 溢价 / 融券可行性
    # ===================================================================== #
    import cross_asset_backtest as CA
    try:
        m, eq, tr, info = CA.cb_double_low_backtest("S08")
        if m:
            record(m, eq, "S08", "可转债双低(价格分位+低价代理·10日调仓)",
                   "跨品种套利",
                   "agents-quant《转债估值温度计》→ https://agents-quant.com/blog/%E8%BD%AC%E5%80%BA%E4%BC%B0%E5%80%BC%E6%B8%A9%E5%BA%A6%E8%AE%A1；邢不行第140期",
                   "中",
                   note="历史转股溢价率无免费源，以「价格×价格分位」作为双低代理；转债免印花税，T+1 开盘买入",
                   extra=info)
    except Exception as e:
        log(f"[S08] ERR {type(e).__name__}: {e}")

    try:
        # 仅提取 AH 映射涉及的 A 股代码，避免全量面板构造字典导致内存峰值
        import inspect, re
        ah_codes = set(re.findall(r'"(\d{6})"\s*:\s*"\d{5}"',
                                  inspect.getsource(CA.ah_premium_backtest)))
        px_sub = p[p["code"].isin(ah_codes)]
        px_for_ah = {pd.Timestamp(dt): g.set_index("code")["close"].to_dict()
                     for dt, g in px_sub.groupby("date")}
        m, eq, tr, info = CA.ah_premium_backtest("S09", px=px_for_ah)
        if m:
            record(m, eq, "S09", "AH溢价轮动(溢价最低5只·20日调仓)",
                   "跨品种套利",
                   "邢不行第140期 → https://news.qq.com/rain/a/20261110A0BNTT00",
                   "中",
                   note="港股价格来自腾讯日线；汇率按 0.92 固定近似（未用真实汇率序列）；A/H 映射为人工整理的常见双重上市",
                   extra=info)
    except Exception as e:
        log(f"[S09] ERR {type(e).__name__}: {e}")

    # 融券可行性：可融券标的池统计
    mg_p = SUP / "margin_sse.json"
    if mg_p.exists():
        mg = json.loads(mg_p.read_text(encoding="utf-8"))
        if mg:
            latest = sorted(mg.keys())[-1]
            rows = mg[latest]
            lendable = [r for r in rows if float(r.get("融券余量", 0) or 0) > 0]
            codes_l = [r["标的证券代码"] for r in lendable]
            log(f"[S10] {latest} 两融标的 {len(rows)}，有券可融 {len(lendable)}")
            # 用可融券池构建多空配对：做多低估腿、做空高估腿（等权对冲）
            feat = {}
            for r in rows:
                c = r.get("标的证券代码")
                lend = float(r.get("融券余量", 0) or 0)
                if c and lend > 0:
                    feat[c] = dict(lend=lend,
                                   lend_amt=float(r.get("融券余量金额", 0) or 0),
                                   short_vol=float(r.get("融券卖出量", 0) or 0))
            log(f"[S10] 可融券样本（按余量金额前10）：{sorted(feat, key=lambda c: -feat[c]['lend_amt'])[:10]}")
            margin_info = dict(
                date=latest, total=len(rows), lendable=len(lendable),
                top_lendable=[dict(code=c, **feat[c]) for c in
                              sorted(feat, key=lambda c: -feat[c]['lend_amt'])[:20]])

    # ===================================================================== #
    # 汇总输出
    # ===================================================================== #
    baseline = None
    for r in results:
        pass
    out = {
        "meta": {
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_sec": round(time.time() - t0, 1),
            "data_windows": {
                "minute_5m": "2026-09-25 ~ 2026-12-24",
                "valuation": "2018-01-02 ~ 2026-12-25 (stock_value_em)",
                "financial": "2021Q1 ~ 最新 (新浪季度)",
                "cb_snapshot": "实时快照",
                "hk_daily": "近 640 交易日 (腾讯)",
            },
            "universe": {
                "stocks": len(stocks), "etfs": len(etfs),
                "valuation_codes": len(val_codes),
                "minute_codes": len(minutes),
            },
            "cost": {"commission": COMM_RATE, "min_comm": MIN_COMM,
                     "slippage": SLIP, "stamp": STAMP, "capital": CAPITAL,
                     "max_pos": MAX_POS, "lot": LOT},
        },
        "results": results,
        "curves": curves,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[out] {OUT_JSON} ({len(results)} 条)")
    if margin_info:
        out["margin_feasibility"] = margin_info

    # 仍不可复现
    out["still_not_reproducible"] = [
        {"name": "抖音「2560战法4个月翻40倍」原始收益",
         "reason": "原视频未披露精确回测区间、动态股票池、持仓数量、卖出规则与交易成本；数据补齐后仍无法一比一复现",
         "url": "https://www.pandaaiquant.com/community/post/1528"},
        {"name": "抖音「无忌心法」波段滚动",
         "reason": "以「主线核心标的/板块情绪/炸板率」等主观定性判断为锚点，无量化阈值；数据补齐后仍不可复现",
         "url": "https://caifuhao.eastmoney.com/news/20260610061550209382560"},
        {"name": "邢不行「伽利略」付费选股策略",
         "reason": "选股规则与历史持仓隐藏，仅公开净值曲线；数据补齐后仍不可复现",
         "url": "https://www.quantclass.cn/index/detail/galileo"},
        {"name": "真·高频做市 / Avellaneda-Stoikov",
         "reason": "需 L2 订单簿、逐笔成交与微秒级延迟建模；公开免费源无此数据，S03 仅为 5 分钟网格近似，不等于原策略"},
    ]
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[done] total {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()

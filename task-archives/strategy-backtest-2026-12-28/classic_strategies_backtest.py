#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公开经典/可验证策略族 —— 与「奇葩策略实验室」完全统一的口径回测

复用 quirky_strategies_backtest.py 的数据准备、绩效指标与成交模拟：
- 标的池：主板清洗池 2817 只 qfq 日线（ETF 轮动/择时类用同项目 etf_universe 全历史 ETF）
- 预热：2020-01-01；评估：2021-01-04 ~ 2026-12-24（1449 交易日）
- 执行：T 日收盘确认信号 → T+1 开盘成交，T+1 制度，100 股整手，最多 10 只
- 成本：佣金 0.025%（最低 5 元）+ 单边滑点 0.05% + 卖出印花税 0.1%
- 资金：初始 10 万元，单只目标 10% 权益（风控类按风险预算缩放）

输出：classic_strategies_results.json / classic_strategies_report.md
"""
from __future__ import annotations
import json
import math
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
sys.path.insert(0, str(ROOT))
import quirky_strategies_backtest as Q

CAPITAL, LOT, MAX_POS = Q.CAPITAL, Q.LOT, Q.MAX_POS
COMM_RATE, MIN_COMM, SLIP, STAMP = Q.COMM_RATE, Q.MIN_COMM, Q.SLIP, Q.STAMP
EVAL_START, EVAL_END = Q.EVAL_START, Q.EVAL_END
OUT_JSON = ROOT / "classic_strategies_results.json"
OUT_MD = ROOT / "classic_strategies_report.md"

# --------------------------------------------------------------------------- #
# 策略目录：来源、可核验性、核心规则
# verifiability: 高=券商研报/公开代码与完整参数；中=社区/自媒体给出核心参数但非逐笔披露；低=仅二手转述/近似复现
# --------------------------------------------------------------------------- #
CATALOG = [
    # 趋势跟踪
    dict(id="T01", name="双均线金叉(MA10/20)+MA60过滤", cat="趋势跟踪",
         source="CSDN《AI智能优化双均线趋势跟踪策略实践》/ intoquant《双均线策略参数怎么设》",
         url="https://quant.csdn.net/69e739390a2f6a37c5a143ff.html",
         verifiability="中",
         rule="T日MA10上穿MA20且MA20>MA60、流动性达标；T+1开盘买入持有20日或止损−8%",
         note="经典入门趋势策略；震荡市假信号多"),
    dict(id="T02", name="均线多头排列(5>10>20>60)", cat="趋势跟踪",
         source="同花顺量化《Python全市场选股：均线多头、放量突破怎么写？》",
         url="https://quant.10jqka.com.cn/view/article/XGVF7XBF3A160772SIYAQG9KL8",
         verifiability="高",
         rule="收盘>MA5>MA10>MA20>MA60，按20日动量取前10只，每20个交易日再平衡",
         note="矩阵化条件与原文一致；原文用后复权，本项目沿用qfq"),
    dict(id="T03", name="沪深300站上250日均线择时", cat="趋势跟踪",
         source="青柠量化 zpyztech《唐奇安通道突破：海龟交易法则在A股》指数层结论",
         url="https://www.zpyztech.com/donchian-channel-turtle-trading-a-share/",
         verifiability="高",
         rule="510300收盘>MA250则T+1开盘满仓持有510300，跌破则T+1开盘清仓（ETF免印花税）",
         note="原作者2016–2026实证：指数层趋势有效、个股层失效"),

    # 通道/突破
    dict(id="B01", name="唐奇安20日通道突破(海龟系统1)", cat="突破",
         source="青柠量化 zpyztech《唐奇安通道突破：海龟交易法则在A股》/ 海龟交易法则",
         url="https://www.zpyztech.com/donchian-channel-turtle-trading-a-share/",
         verifiability="高",
         rule="收盘>前20日最高价入场、收盘<前10日最低价出场；每日维持合格突破持仓前10只",
         note="原作者14.2万笔实证20日超额为负，盈亏比不足以覆盖胜率"),
    dict(id="B02", name="唐奇安55日通道突破(海龟系统2)", cat="突破",
         source="青柠量化 zpyztech《唐奇安通道突破：海龟交易法则在A股》",
         url="https://www.zpyztech.com/donchian-channel-turtle-trading-a-share/",
         verifiability="高",
         rule="收盘>前55日最高价入场、收盘<前20日最低价出场；每日维持合格突破持仓前10只",
         note="原作者结论：周期越长表现越差"),
    dict(id="B03", name="放量突破20日新高(量比2倍)", cat="突破",
         source="同花顺量化《Python全市场选股：均线多头、放量突破怎么写？》",
         url="https://quant.10jqka.com.cn/view/article/XGVF7XBF3A160772SIYAQG9KL8",
         verifiability="高",
         rule="收盘>前20日最高价且成交量>2×前5日均量，排除涨停；T+1开盘买入持有5日/止损−6%",
         note="原文强调shift(1)避免未来函数及涨停买不到的成交约束"),
    dict(id="B04", name="抖音2560战法·基础突破版", cat="突破",
         source="抖音「量化投资邢不行啊」视频《4个月翻40倍…2560战法》→ PandaAI社区独立复现",
         url="https://www.pandaaiquant.com/community/post/1528",
         verifiability="低",
         rule="T日收盘上穿MA25且5日均量上穿60日均量同日成立；T+1开盘买入持有10日（PandaAI最优持有期）",
         note="抖音原视频未披露精确区间/股票池/成本，PandaAI 10年复现总收益−12.86%，属核心信号近似复现"),
    dict(id="B05", name="抖音2560战法·回踩缩量版", cat="突破",
         source="抖音「量化投资邢不行啊」回踩思路 → PandaAI社区规则化近似复现",
         url="https://www.pandaaiquant.com/community/post/1528",
         verifiability="低",
         rule="前期站上MA25后缩量回踩MA25附近(|close/MA25−1|≤3%, vol<0.8×vol_ma5)；T+1开盘买入持有10日",
         note="PandaAI复现：交易由3403笔降至87笔，收益由−22.06%转+7.01%但仍跑输基准"),

    # 均值回归
    dict(id="M01", name="菜场大妈均值回归(MA5±2σ)", cat="均值回归",
         source="CSDN devpress《菜场大妈均值回归》",
         url="https://devpress.csdn.net/v1/article/detail/93149423",
         verifiability="中",
         rule="收盘<MA5−2×Std5买入，触及MA5+2×Std5或持有5日卖出，止损−8%",
         note="标准布林带短周期版本"),
    dict(id="M02", name="布林带下轨+RSI超卖回归", cat="均值回归",
         source="stockbacktest.cn 策略模板库（布林带/RSI超卖回归）",
         url="https://stockbacktest.cn/strategy/templates",
         verifiability="中",
         rule="收盘<MA20−2×Std20 且 RSI14<35；T+1开盘买入持有5日/止损−8%",
         note="模板未公开参数敏感性，此处固定20/2/14/35"),
    dict(id="M03", name="20日跌幅前20%短期反转", cat="均值回归",
         source="stockbacktest.cn模板库 / 海通·开源证券A股反转因子综述",
         url="https://baike.baidu.com/item/反转因子/68718549",
         verifiability="高",
         rule="每20个交易日按过去20日跌幅排序，取流动性合格池中最跌的10只等权持有",
         note="A股经典短期反转；2017/2020-2021/2023曾阶段性失效"),
    dict(id="M04", name="20日负乖离率回归(BIAS<-10%)", cat="均值回归",
         source="移动均线经典战法《30日负乖离率过大是中短线买入时机》",
         url="https://www.baike.com/wikiid/745181887872844258",
         verifiability="中",
         rule="收盘/MA20−1<−10%且流动性达标；T+1开盘买入持有5日/止损−8%",
         note="原文30日参数，本项目按统一20日窗口口径实现"),

    # 动量
    dict(id="D01", name="20日横截面动量前10", cat="动量",
         source="华泰证券 林晓明《动量类单因子》/ 开源证券A股动量因子研究",
         url="https://www.joinquant.com/community/post/detailMobile?page=3&postId=21250",
         verifiability="高",
         rule="每20个交易日按过去20日涨幅排序取前10只等权持有",
         note="A股20日尺度常表现为反转，中期动量需更长窗口"),
    dict(id="D02", name="中期动量(120日剔除近20日)", cat="动量",
         source="华泰证券 林晓明《动量类单因子》exp_wgt_return_6m",
         url="https://www.joinquant.com/community/post/detailMobile?page=3&postId=21250",
         verifiability="高",
         rule="每20个交易日按 t−120 至 t−20 累计涨幅排序取前10只等权持有",
         note="经典12-1动量A股口径（按6个月近似）"),
    dict(id="D03", name="风险调整动量(20日收益/波动)", cat="动量",
         source="聚宽社区《ETF动量轮动》斜率×R²思想在个股的迁移",
         url="https://www.joinquant.com/community/post/detailMobile?postId=60968",
         verifiability="中",
         rule="每20个交易日按 20日收益/20日日收益波动率 排序取前10只等权持有",
         note="用波动率归一替代R²拟合优度"),
    dict(id="D04", name="大小盘二八轮动(20日动量+空仓)", cat="动量",
         source="邢不行第111期《大小盘轮动》/ 奇帝量化《第30篇：二八轮动》",
         url="https://www.qidiquant.com/post/pyq-30",
         verifiability="高",
         rule="每日收盘比较510300与159915过去20日涨幅，持有强者；两者均<0则空仓；T+1开盘切换",
         note="邢不行优化版将最大回撤由51.1%降至26.8%"),

    # 统计套利（可交易近似）
    dict(id="A01", name="配对价差回归(仅多低估腿)", cat="统计套利",
         source="海通证券 吴先兴《统计套利之股票配对交易策略》",
         url="https://bigquant.com/papers/e80ace8d-ca9a-4e9d-bd69-f573e755dab8",
         verifiability="高",
         rule="每月按60日收益相关性>0.85在流动性Top120中筛配对；log价差Z<−2时买入相对低估股，Z≥−0.5或持有20日卖出",
         note="A股融券受限，仅实现可做多的低估腿；非市场中性多空组合"),

    # 仓位与风控
    dict(id="R01", name="双均线+ATR波动率目标仓位", cat="仓位与风控",
         source="海龟ATR仓位法 / AlphaFeed《ATR止损+头寸》/ CSDN波动率目标仓位",
         url="https://blog.alphafeed.org/blog/atr-stop-loss-position-sizing",
         verifiability="高",
         rule="MA10>MA20且MA20>MA60候选按动量取前10；单股权重=min(10%,1.25%/(ATR20/close))；2×ATR跟踪止损",
         note="ATR放大自动降仓，降低组合波动"),
    dict(id="R02", name="大盘过滤+8%移动止盈", cat="仓位与风控",
         source="邢不行第111期《轮动策略优化》/ 腾讯云《量化交易策略有哪些》风控章节",
         url="https://blog.csdn.net/xingbuxing_py/article/details/140796800",
         verifiability="高",
         rule="仅当510300>MA20时开仓；20日动量前10等权；持仓最高收盘回撤≥8%或跌破MA10则次日开盘卖出",
         note="市场状态闸门+移动止盈双风控"),
    dict(id="R03", name="半凯利动态仓位+20日动量", cat="仓位与风控",
         source="格兰投研《凯利公式算出的上限为何要打对折》",
         url="https://ag.yueniuzq.com/stock/cang-wei-zen-me-guan-kai-li-gong-shi-suan-chu-de-s",
         verifiability="中",
         rule="20日动量前10；用最近60笔已平仓交易胜率p与盈亏比b按半凯利f=0.5×(b·p−q)/b动态缩放权重，限[3%,10%]",
         note="参数误差敏感，半凯利抑制回撤；初始权重5%"),
]

# 无法在当前数据/引擎口径下严格复现的策略与原因
NOT_REPRODUCIBLE = [
    dict(name="融券多空配对 / 市场中性统计套利", cat="统计套利",
         source="海通证券吴先兴《统计套利之股票配对交易策略》；公众号经典策略梳理",
         url="https://bigquant.com/papers/e80ace8d-ca9a-4e9d-bd69-f573e755dab8",
         reason="统一引擎为纯多头整股模拟，缺融券券源、融券费率、借券T+1与强平规则；A01仅实现可做多的低估腿"),
    dict(name="一夜持股法原版（14:30分钟级8条件）", cat="隔夜/日内",
         source="网传短线战法；PandaAI/头条独立复盘（2025全年仅14次信号）",
         url="https://m.toutiao.com/article/7713869025587020328",
         reason="本地仅日线OHLCV，缺分钟线与14:30时点VWAP/量比/分时均线，无法复现分钟级条件（Q08为日线近似版）"),
    dict(name="ETF网格交易（20格，间距1%~5%）", cat="仓位与风控",
         source="chenfactor CSDN《网格交易参数与回测》/ 持方量化",
         url="https://blog.csdn.net/chenfactor/article/details/172830771",
         reason="需日内逐笔或分钟价格触发网格挂单与成交顺序，日线无法确定同一天内多格成交与破网时点"),
    dict(name="高频做市 / Avellaneda-Stoikov", cat="套利",
         source="Avellaneda & Stoikov (2008) / 公众号四类传统策略综述",
         url="https://ag.yueniuzq.com/stock/cang-wei-zen-me-guan-kai-li-gong-shi-suan-chu-de-s",
         reason="需L2订单簿、逐笔成交与微秒级延迟建模，日线行情无法支持"),
    dict(name="小市值 / 低价小市值轮动（邢不行）", cat="多因子",
         source="邢不行第140期《10大量化选股策略》",
         url="https://news.qq.com/rain/a/20261110A0BNTT00",
         reason="本地无历史总市值字段，且清洗池仅含存续主板股票，无法还原退市股与历史市值（幸存者偏差）"),
    dict(name="PB-ROE / PEG+EBIT 基本面多因子", cat="多因子",
         source="邢不行第140期；PandaAI社区《119%收益能否复现》",
         url="https://www.pandaaiquant.com/community/tag/%E9%87%8F%E5%8C%96%E7%AD%96%E7%95%A5",
         reason="本地无历史财报、估值与分析师预期数据，无法计算PB/ROE/PEG/EBIT"),
    dict(name="可转债双低+估值温度计 / AH溢价率", cat="跨品种套利",
         source="agents-quant《转债估值温度计》；邢不行第140期",
         url="https://agents-quant.com/blog/%E8%BD%AC%E5%80%BA%E4%BC%B0%E5%80%BC%E6%B8%A9%E5%BA%A6%E8%AE%A1",
         reason="本地仅A股主板与ETF日线，缺可转债转股溢价率与港股价格"),
    dict(name="机器学习/排序学习(LambdaRank、LGBM)选股", cat="机器学习",
         source="公众号《普通人自学A股量化策略大退展》；hugo2046/QuantsPlaybook",
         url="https://github.com/hugo2046/QuantsPlaybook",
         reason="需独立训练/验证/样本外切分与特征工程，不属于固定参数口径；公开实测Rank IC仅约0.05"),
    dict(name="抖音「2560战法4个月翻40倍」原始收益", cat="短视频传播",
         source="抖音「量化投资邢不行啊」原视频（经PandaAI复盘引用）",
         url="https://www.pandaaiquant.com/community/post/1528",
         reason="原视频未披露精确回测区间、动态股票池、持仓数量、卖出规则与交易成本，无法一比一复现；仅以B04/B05复现核心信号"),
    dict(name="抖音「无忌心法」波段滚动（情绪锚点）", cat="短视频传播",
         source="东方财富财富号整理的抖音财经博主「无忌之无忌心法」文字稿",
         url="https://caifuhao.eastmoney.com/news/20260610061550209382560",
         reason="原文以「主线核心标的/板块情绪/炸板率」等主观定性判断为锚点，无明确量化阈值；可核验性低，故不纳入统一回测"),
    dict(name="邢不行「伽利略」等付费选股策略", cat="付费策略",
         source="quantclass.cn 策略展示页",
         url="https://www.quantclass.cn/index/detail/galileo",
         reason="具体选股规则与历史持仓隐藏，仅公开净值曲线，无法独立复现"),
]


# --------------------------------------------------------------------------- #
# 特征扩展（向量化，按股票分组，全部只用 T 日及以前数据）
# --------------------------------------------------------------------------- #
def enrich(p: pd.DataFrame) -> pd.DataFrame:
    t0 = time.time()
    # 435万行×多列：数值统一降为 float32，峰值内存减半且对本策略精度足够
    for col in p.columns:
        if col not in ("date", "code") and pd.api.types.is_float_dtype(p[col]):
            p[col] = p[col].astype("float32")
    g = p.groupby("code", sort=False)
    c = g["close"]
    p["ma25"] = c.transform(lambda s: s.rolling(25, min_periods=25).mean())
    p["ma60"] = c.transform(lambda s: s.rolling(60, min_periods=60).mean())
    p["ma250"] = c.transform(lambda s: s.rolling(250, min_periods=250).mean())
    p["vol_ma60"] = g["volume"].transform(lambda s: s.rolling(60, min_periods=60).mean())
    p["std5"] = c.transform(lambda s: s.rolling(5, min_periods=5).std())
    p["std20"] = c.transform(lambda s: s.rolling(20, min_periods=20).std())
    p["hh20_prev"] = g["high"].transform(lambda s: s.shift(1).rolling(20, min_periods=20).max())
    p["hh55_prev"] = g["high"].transform(lambda s: s.shift(1).rolling(55, min_periods=55).max())
    p["ll10_prev"] = g["low"].transform(lambda s: s.shift(1).rolling(10, min_periods=10).min())
    p["ll20_prev"] = g["low"].transform(lambda s: s.shift(1).rolling(20, min_periods=20).min())
    p["ret120_ex20"] = c.transform(lambda s: s.shift(20) / s.shift(120) - 1.0)
    p["vol20"] = g["pctChg"].transform(lambda s: (s / 100.0).rolling(20, min_periods=20).std())
    p["bias20"] = p["close"] / p["ma20"] - 1.0
    p["bb_lower"] = p["ma20"] - 2.0 * p["std20"]
    # RSI14
    def _rsi(s):
        delta = s.diff()
        up = delta.clip(lower=0).rolling(14, min_periods=14).mean()
        dn = (-delta.clip(upper=0)).rolling(14, min_periods=14).mean()
        return 100.0 - 100.0 / (1.0 + up / dn.replace(0, np.nan))
    p["rsi14"] = c.transform(_rsi)
    # ATR14 / ATR20
    prev_c = c.shift(1)
    tr = pd.concat([p["high"] - p["low"], (p["high"] - prev_c).abs(), (p["low"] - prev_c).abs()], axis=1).max(axis=1)
    p["atr14"] = tr.groupby(p["code"], sort=False).transform(lambda s: s.rolling(14, min_periods=14).mean())
    p["atr20"] = tr.groupby(p["code"], sort=False).transform(lambda s: s.rolling(20, min_periods=20).mean())
    # 上穿判定（T日收盘可得）
    for fast, slow, tag in [("ma10", "ma20", "cross1020"), ("close", "ma25", "cross_c25"),
                            ("vol_ma5", "vol_ma60", "cross_v560")]:
        f = p[fast].groupby(p["code"], sort=False).shift(1)
        s = p[slow].groupby(p["code"], sort=False).shift(1)
        p[tag] = (p[fast] > p[slow]) & (f <= s)
    p["ma10_gt_ma20"] = p["ma10"] > p["ma20"]
    print(f"[enrich] {p.shape} in {time.time()-t0:.1f}s", flush=True)
    return p


def eligible(g: pd.DataFrame, min_amt=3e7) -> pd.DataFrame:
    return g[(g["amount"] >= min_amt) & (g["close"] > 2.0) &
             (g["pctChg"].abs() < 9.5) & (g["ma60"].notna()) &
             (g["volume"] > 0) & (g["std20"].notna())]


def load_etf(code: str) -> pd.DataFrame:
    df = pd.read_csv(ROOT / "output" / "wudim_data" / "etf_universe" / f"{code}.csv", encoding="utf-8-sig")
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").dropna(subset=["open", "close", "high", "low"])
    df["ma20"] = df["close"].rolling(20, min_periods=20).mean()
    df["ma250"] = df["close"].rolling(250, min_periods=250).mean()
    df["ret20"] = df["close"].pct_change(20)
    return df.set_index("date")


# --------------------------------------------------------------------------- #
# 通用模拟：按权重持仓 + ATR止损 / 移动止盈 / 大盘闸门 / 半凯利
# 口径与 Q.sim_targets 完全一致（T日收盘信号→T+1开盘成交，整手、成本、T+1）
# --------------------------------------------------------------------------- #
def sim_weighted(by_date: dict, dates: list, target_w: dict, label: str,
                 trailing: float | None = None, stop_atr: float | None = None,
                 market_on: dict | None = None, kelly: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    cash, positions, equity, trades = CAPITAL, {}, [], []
    peak = {}
    for today in dates:
        trow = by_date.get(today)
        if trow is None or len(trow) == 0:
            continue
        tw = target_w.get(today, {}) if (market_on is None or market_on.get(today, True)) else {}
        # 1) 卖出（开盘）
        for code in list(positions.keys()):
            pos = positions[code]
            row = trow.loc[code] if code in trow.index else None
            if row is None or row["volume"] <= 0:
                continue
            gap = float(row["open"]) / pos["entry_raw"] - 1.0
            reason = None
            if pos["exit_pending"]:
                reason = pos["exit_reason"]
            elif code not in tw:
                reason = "rebalance"
            elif stop_atr is not None:
                atr = pos.get("atr", 0) or 0
                if atr > 0 and gap <= -(stop_atr * atr / pos["entry_raw"]):
                    reason = "atr_stop"
            elif trailing is not None and gap <= -trailing:
                reason = "trailing_stop"
            if reason:
                sell_px = float(row["open"]) * (1 - SLIP)
                amt = pos["shares"] * sell_px
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
                cash += amt - fee
                t = Q._sell(row, pos, today, reason)
                t["gross"] = pos["gross"]
                trades.append(t)
                del positions[code]
                peak.pop(code, None)
        # 2) 买入（开盘）
        cands = [c for c in tw if c not in positions and c in trow.index]
        last_eq = equity[-1][1] if equity else CAPITAL
        w = 0.05
        if kelly and len(trades) >= 20:
            recent = trades[-60:]
            wins = [t["ret"] for t in recent if t["ret"] > 0]
            losses = [t["ret"] for t in recent if t["ret"] <= 0]
            pwin = len(wins) / len(recent) if recent else 0.0
            pw = float(np.mean(wins)) if wins else 0.0
            pl = abs(float(np.mean(losses))) if losses else 0.01
            b = pw / max(pl, 1e-4)
            f = 0.5 * (b * pwin - (1 - pwin)) / max(b, 1e-6)
            w = float(np.clip(f, 0.03, 0.10))
        for code in cands:
            if len(positions) >= MAX_POS:
                break
            row = trow.loc[code]
            if row["volume"] <= 0 or np.isnan(row["open"]):
                continue
            gap = float(row["open"]) / float(row["prev_close"]) - 1.0 if row["prev_close"] > 0 else 0.0
            if gap > 0.097:
                continue
            weight = float(np.clip(tw[code], 0.02, 0.10)) if not kelly else w
            buy_px = float(row["open"]) * (1 + SLIP)
            target_amt = min(last_eq * weight, cash * 0.98)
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
                                   entry_fee=fee, n_bar=0, exit_pending=False, exit_reason=None,
                                   atr=float(row["atr20"]) if "atr20" in row else 0.0)
            peak[code] = float(row["close"])
        # 3) 收盘盯市与风控
        mv = 0.0
        for code, pos in positions.items():
            row = trow.loc[code] if code in trow.index else None
            px = float(row["close"]) if row is not None else pos["entry_raw"]
            mv += pos["shares"] * px
            if row is None or row["volume"] <= 0:
                continue
            peak[code] = max(peak.get(code, px), px)
            if trailing is not None and px / peak[code] - 1.0 <= -trailing:
                pos["exit_pending"], pos["exit_reason"] = True, "trailing"
            elif "ma10" in row and px < row["ma10"] and trailing is not None:
                pos["exit_pending"], pos["exit_reason"] = True, "below_ma10"
            elif stop_atr is not None:
                atr = pos.get("atr", 0) or 0
                if atr > 0 and (pos["entry_raw"] - px) >= stop_atr * atr:
                    pos["exit_pending"], pos["exit_reason"] = True, "atr_stop"
            pos["n_bar"] += 1
        equity.append((today, cash + mv, cash, len(positions)))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


def sim_etf_switch(etf_map: dict, dates: list, target_by_date: dict, label: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """ETF 择时/轮动：d日收盘信号 → d+1开盘切换，ETF免印花税，买入0.075%/卖出0.075%。"""
    cash = CAPITAL
    equity, trades = [], []
    hold = None
    entry_date, entry_px, entry_shares = None, None, 0
    for i, d in enumerate(dates):
        # 当日开盘执行上一交易日收盘信号（严格无未来函数）
        if i > 0:
            exec_tgt = target_by_date.get(dates[i - 1], None)
            if exec_tgt is not None and exec_tgt != hold and exec_tgt in etf_map:
                if hold is not None and d in etf_map[hold].index:
                    px = float(etf_map[hold].loc[d, "open"]) * (1 - SLIP)
                    amt = entry_shares * px
                    fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP
                    cash += amt - fee
                    trades.append(dict(code=hold, buy_date=entry_date.strftime("%Y-%m-%d"),
                                       sell_date=d.strftime("%Y-%m-%d"), shares=entry_shares,
                                       ret=(px - entry_px) / entry_px - 0.0015, gross=entry_shares * entry_px))
                    hold, entry_date, entry_shares = None, None, 0
                if d in etf_map[exec_tgt].index:
                    px = float(etf_map[exec_tgt].loc[d, "open"]) * (1 + SLIP)
                    shares = int((cash * 0.999) / (px * LOT)) * LOT
                    if shares >= LOT:
                        gross = shares * px
                        fee = max(MIN_COMM, gross * COMM_RATE) + gross * SLIP
                        if gross + fee <= cash:
                            cash -= gross + fee
                            hold, entry_px, entry_shares, entry_date = exec_tgt, px, shares, d
            elif exec_tgt is None and hold is not None and d in etf_map[hold].index:
                px = float(etf_map[hold].loc[d, "open"]) * (1 - SLIP)
                amt = entry_shares * px
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP
                cash += amt - fee
                trades.append(dict(code=hold, buy_date=entry_date.strftime("%Y-%m-%d"),
                                   sell_date=d.strftime("%Y-%m-%d"), shares=entry_shares,
                                   ret=(px - entry_px) / entry_px - 0.0015, gross=entry_shares * entry_px))
                hold, entry_date, entry_shares = None, None, 0
        mv = cash
        if hold is not None and d in etf_map[hold].index:
            mv = cash + entry_shares * float(etf_map[hold].loc[d, "close"])
        equity.append((d, mv, cash, 1 if hold else 0))
    return (pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]),
            pd.DataFrame(trades))


# --------------------------------------------------------------------------- #
# 目标持仓 / 信号生成器
# --------------------------------------------------------------------------- #
def periodic_targets(by_date: dict, dates: list, score_fn, n=10, rebal=20,
                     min_amt=3e7, extra_filter=None) -> dict:
    """T日收盘选出目标 → 返回 T+1 开盘应持有的目标（严格 shift 1 日，无未来函数）。"""
    raw, cur = {}, []
    for i, d in enumerate(dates):
        if i % rebal == 0:
            g = eligible(by_date[d], min_amt)
            if extra_filter is not None:
                g = g[extra_filter(g)]
            sc = score_fn(g)
            cur = list(sc.sort_values(ascending=False).head(n).index)
        raw[d] = list(cur)
    return {dates[i]: raw[dates[i - 1]] for i in range(1, len(dates))} | {dates[0]: []}


def main():
    t0 = time.time()
    p, daily = Q.prepare()
    p = enrich(p)
    dates = sorted(d for d in p["date"].unique() if pd.Timestamp(EVAL_START) <= d <= pd.Timestamp(EVAL_END))
    by_date_all = Q.group_by_date(p)
    print(f"[dates] {len(dates)} | {dates[0].date()} ~ {dates[-1].date()}", flush=True)

    results, curves = [], {}

    def record(cid, eq, tr):
        m = Q.calc_metrics(eq, tr, cid)
        meta = next(x for x in CATALOG if x["id"] == cid)
        m.update({k: meta[k] for k in ("name", "cat", "source", "url", "rule", "note", "verifiability")})
        if len(tr) == 0 or float(eq["n_pos"].sum()) == 0:
            m["not_triggered"] = True
            m["note"] = (m["note"] + "；统一口径下 0 次触发，规则不可交易（5日样本 z 值难以达到 ±2σ）")
        else:
            m["not_triggered"] = False
        results.append(m)
        curves[cid] = [dict(date=d.strftime("%Y-%m-%d"), equity=round(float(v), 2))
                       for d, v in zip(eq["date"], eq["equity"])]
        print(f"  {cid} {meta['name']:26s} | 年化{m['ann_return']*100:+6.2f}% 回撤{m['max_drawdown']*100:6.2f}% "
              f"夏普{m['sharpe']:+5.2f} 胜率{m['win_rate']*100:5.1f}% 交易{m['trade_count']:5d} 稳定{m['stability_score']:4.1f}", flush=True)

    # 基准：读取现有奇葩策略结果中的两条基准（同口径，无需重复计算）
    qres = json.loads((ROOT / "quirky_strategies_results.json").read_text(encoding="utf-8"))
    for bid in ("BENCH", "BENCH_EQ"):
        r = next(x for x in qres["results"] if x["id"] == bid)
        results.append(dict(r))
        curves[bid] = qres["curves"][bid]
    b_ann = next(x for x in results if x["id"] == "BENCH")["ann_return"]
    b_sh = next(x for x in results if x["id"] == "BENCH")["sharpe"]

    # ---------- T01 双均线金叉(MA10/20)+MA60过滤 ----------
    print("[run] T01 双均线金叉 ...", flush=True)
    m = (p["cross1020"]) & (p["ma20"] > p["ma60"]) & (p["amount"] >= 3e7) & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5)
    sig = [(d, c, float(by_date_all[d].loc[c, "amt_rank"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "T01", hold_days=20, stop_loss=-0.08)
    record("T01", eq, tr)

    # ---------- T02 均线多头排列 ----------
    print("[run] T02 均线多头排列 ...", flush=True)
    t = periodic_targets(by_date_all, dates, lambda g: g["ret20"], n=10, rebal=20,
                         extra_filter=lambda g: (g["close"] > g["ma5"]) & (g["ma5"] > g["ma10"]) &
                                                (g["ma10"] > g["ma20"]) & (g["ma20"] > g["ma60"]))
    eq, tr = Q.sim_targets(by_date_all, t, dates, "T02")
    record("T02", eq, tr)

    # ---------- T03 沪深300站上250日均线择时 ----------
    print("[run] T03 沪深300 MA250择时 ...", flush=True)
    etf300 = load_etf("510300")
    etf_map = {"510300": etf300}
    idx_dates = [d for d in dates if d in etf300.index]
    t = {d: ("510300" if etf300.loc[d, "close"] > etf300.loc[d, "ma250"] else None) for d in idx_dates}
    eq, tr = sim_etf_switch(etf_map, idx_dates, t, "T03")
    record("T03", eq, tr)

    # ---------- B01/B02 唐奇安通道突破 ----------
    for cid, hh, ll, nm in [("B01", "hh20_prev", "ll10_prev", "唐奇安20日通道突破"),
                            ("B02", "hh55_prev", "ll20_prev", "唐奇安55日通道突破")]:
        print(f"[run] {cid} {nm} ...", flush=True)
        # 状态化：收盘突破上轨后进入候选，直至收盘跌破下轨；逐股顺序状态机，无未来函数
        broken = ((p["close"] > p[hh]) & (p["close"] >= p["high"] - 0.001)).values
        below = (p["close"] < p[ll]).values
        codes = p["code"].values
        st = np.zeros(len(p), dtype=bool)
        active = False
        last_code = None
        for k in range(len(p)):
            if codes[k] != last_code:
                active = False
                last_code = codes[k]
            if broken[k]:
                active = True
            elif below[k]:
                active = False
            st[k] = active
        # 逐日构造轻量状态序列（避免 435 万元组字典占用数百 MB）
        state_by_date = {}
        for d, g in p.groupby("date", sort=False):
            state_by_date[d] = pd.Series(st[g.index.values], index=g["code"].values)
        raw, cur = {}, []
        for d in dates:
            g = eligible(by_date_all[d], 3e7)
            s = state_by_date.get(d)
            cs = [c for c in g.index if s is not None and bool(s.get(c, False))] if s is not None else []
            cur = sorted(cs, key=lambda c: g.loc[c, "ret20"], reverse=True)[:10] if cs else []
            raw[d] = cur
        t = {dates[i]: raw[dates[i - 1]] for i in range(1, len(dates))} | {dates[0]: []}
        eq, tr = Q.sim_targets(by_date_all, t, dates, cid)
        record(cid, eq, tr)
        del state_by_date

    # ---------- B03 放量突破20日新高 ----------
    print("[run] B03 放量突破20日新高 ...", flush=True)
    m = (p["close"] > p["hh20_prev"]) & (p["volume"] > 2.0 * p["vol_ma5"].shift(1)) & \
        (p["amount"] >= 3e7) & (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5)
    sig = [(d, c, float(by_date_all[d].loc[c, "amt_rank"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "B03", hold_days=5, stop_loss=-0.06)
    record("B03", eq, tr)

    # ---------- B04 抖音2560基础突破版 ----------
    print("[run] B04 抖音2560基础突破版 ...", flush=True)
    m = (p["cross_c25"]) & (p["cross_v560"]) & (p["amount"] >= 5e7) & (p["close"] > 2.0) & \
        (p["pctChg"].abs() < 9.5)
    sig = [(d, c, float(by_date_all[d].loc[c, "amt_rank"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "B04", hold_days=10)
    record("B04", eq, tr)

    # ---------- B05 抖音2560回踩缩量版 ----------
    print("[run] B05 抖音2560回踩缩量版 ...", flush=True)
    m = (p["close"] > p["ma25"]) & (p["ma25"] > p["ma25"].groupby(p["code"], sort=False).shift(5)) & \
        ((p["close"] / p["ma25"] - 1.0).abs() <= 0.03) & (p["volume"] < 0.8 * p["vol_ma5"]) & \
        (p["amount"] >= 5e7) & (p["close"] > 2.0)
    sig = [(d, c, float(by_date_all[d].loc[c, "amt_rank"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "B05", hold_days=10)
    record("B05", eq, tr)

    # ---------- M01 菜场大妈均值回归 ----------
    print("[run] M01 菜场大妈均值回归 ...", flush=True)
    m = (p["close"] < p["ma5"] - 2.0 * p["std5"]) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
    bias5 = (p["close"] / p["ma5"] - 1.0).values
    sig = [(d, c, -float(bias5[i])) for i, (d, c, ok) in
           enumerate(zip(p["date"], p["code"], m & (p["date"] <= EVAL_END))) if ok]
    eq, tr = Q.sim_signals(p, dates, sig, "M01", hold_days=5, stop_loss=-0.08)
    record("M01", eq, tr)

    # ---------- M02 布林带下轨+RSI ----------
    print("[run] M02 布林带下轨+RSI ...", flush=True)
    m = (p["close"] < p["bb_lower"]) & (p["rsi14"] < 35) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
    sig = [(d, c, float(by_date_all[d].loc[c, "amt_rank"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "M02", hold_days=5, stop_loss=-0.08)
    record("M02", eq, tr)

    # ---------- M03 20日跌幅前20%反转 ----------
    print("[run] M03 20日跌幅反转 ...", flush=True)
    t = periodic_targets(by_date_all, dates, lambda g: -g["ret20"], n=10, rebal=20,
                         extra_filter=lambda g: g["ret20"] < 0)
    eq, tr = Q.sim_targets(by_date_all, t, dates, "M03")
    record("M03", eq, tr)

    # ---------- M04 20日负乖离率回归 ----------
    print("[run] M04 20日负乖离率回归 ...", flush=True)
    m = (p["bias20"] < -0.10) & (p["amount"] >= 3e7) & (p["close"] > 2.0)
    sig = [(d, c, -float(by_date_all[d].loc[c, "bias20"])) for d, c in p.loc[m & (p["date"] <= EVAL_END), ["date", "code"]].itertuples(index=False, name=None)]
    eq, tr = Q.sim_signals(p, dates, sig, "M04", hold_days=5, stop_loss=-0.08)
    record("M04", eq, tr)

    # ---------- D01 / D02 / D03 动量 ----------
    for cid, fn, nm in [("D01", lambda g: g["ret20"], "20日横截面动量"),
                        ("D02", lambda g: g["ret120_ex20"], "中期动量120-20"),
                        ("D03", lambda g: g["ret20"] / g["vol20"].replace(0, np.nan), "风险调整动量")]:
        print(f"[run] {cid} {nm} ...", flush=True)
        t = periodic_targets(by_date_all, dates, fn, n=10, rebal=20,
                             extra_filter=lambda g: g["ret20"] > 0)
        eq, tr = Q.sim_targets(by_date_all, t, dates, cid)
        record(cid, eq, tr)

    # ---------- D04 大小盘二八轮动 ----------
    print("[run] D04 大小盘二八轮动 ...", flush=True)
    etf_s = {"510300": etf300, "159915": load_etf("159915")}
    edates = [d for d in dates if d in etf_s["510300"].index and d in etf_s["159915"].index]
    t = {}
    for d in edates:
        r1 = etf_s["510300"].loc[d, "ret20"]
        r2 = etf_s["159915"].loc[d, "ret20"]
        if pd.isna(r1) or pd.isna(r2) or max(r1, r2) < 0:
            t[d] = None
        else:
            t[d] = "510300" if r1 >= r2 else "159915"
    eq, tr = sim_etf_switch(etf_s, edates, t, "D04")
    record("D04", eq, tr)

    # ---------- A01 配对价差回归（仅多低估腿） ----------
    print("[run] A01 配对价差回归 ...", flush=True)
    # 每月取流动性Top120，计算过去60日收益相关性>0.85的股票对
    ret_wide = p.pivot(index="date", columns="code", values="pctChg") / 100.0
    close_wide = p.pivot(index="date", columns="code", values="close")
    logp_wide = np.log(close_wide.where(close_wide > 0))
    top_by_month = {}
    for d in dates:
        key = (d.year, d.month)
        if key not in top_by_month:
            g = eligible(by_date_all[d], min_amt=1e8)
            top_by_month[key] = list(g.sort_values("amount", ascending=False).head(120).index)
    pairs = []
    checked = set()
    for d in dates:
        key = (d.year, d.month)
        if key in checked:
            continue
        checked.add(key)
        cs = top_by_month[key]
        if d not in ret_wide.index:
            continue
        di = ret_wide.index.get_loc(d)
        if di < 60:
            continue
        r = ret_wide.iloc[di - 60:di][cs]
        corr = r.corr(min_periods=50)
        cols = list(corr.columns)
        found = 0
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                v = corr.iloc[i, j]
                if pd.notna(v) and v > 0.85:
                    pairs.append((key, cols[i], cols[j]))
                    found += 1
                    if found >= 40:
                        break
            if found >= 40:
                break
    # 按有效配对计算 log 价差 Z-score，Z<-2 买低估腿
    sig_pairs = []
    seen_pairs = set()
    for key, a, b in pairs:
        if (key, a, b) in seen_pairs:
            continue
        seen_pairs.add((key, a, b))
        yr, mo = key
        m_days = [d for d in dates if (d.year, d.month) == (yr, mo)]
        if not m_days:
            continue
        start, end = m_days[0], m_days[-1]
        s = np.log(pd.DataFrame({"a": logp_wide[a], "b": logp_wide[b]}).dropna()).dropna()
        s["spread"] = s["a"] - s["b"]
        s["mu"] = s["spread"].rolling(60, min_periods=60).mean()
        s["sd"] = s["spread"].rolling(60, min_periods=60).std()
        s["z"] = (s["spread"] - s["mu"]) / s["sd"].replace(0, np.nan)
        sub = s[(s.index >= start) & (s.index <= end)]
        if start not in s.index or (s.index < start).sum() < 60:
            continue
        for d, row in sub.iterrows():
            if pd.isna(row["z"]):
                continue
            if row["z"] < -2.0:  # A相对B低估
                sig_pairs.append((d, a, -float(row["z"])))
            elif row["z"] > 2.0:  # B相对A低估
                sig_pairs.append((d, b, float(row["z"])))
    eq, tr = Q.sim_signals(p, dates, sig_pairs, "A01", hold_days=20, max_new_per_day=10)
    record("A01", eq, tr)

    # ---------- R01 双均线+ATR波动率目标仓位 ----------
    print("[run] R01 ATR波动率目标仓位 ...", flush=True)
    t1 = periodic_targets(by_date_all, dates, lambda g: g["ret20"], n=10, rebal=1,
                          extra_filter=lambda g: (g["ma10"] > g["ma20"]) & (g["ma20"] > g["ma60"]))
    tw = {dates[0]: {}}
    for i in range(1, len(dates)):
        d = dates[i]
        g = by_date_all[dates[i - 1]]  # 权重只用 T-1 收盘已得 ATR
        tw[d] = {c: float(np.clip(0.0125 / max(g.loc[c, "atr20"] / g.loc[c, "close"], 1e-4), 0.02, 0.10))
                 for c in t1[d] if c in g.index and g.loc[c, "atr20"] > 0}
    eq, tr = sim_weighted(by_date_all, dates, tw, "R01", stop_atr=2.0)
    record("R01", eq, tr)

    # ---------- R02 大盘过滤+8%移动止盈 ----------
    print("[run] R02 大盘过滤+移动止盈 ...", flush=True)
    t2 = periodic_targets(by_date_all, dates, lambda g: g["ret20"], n=10, rebal=5)
    tw2 = {d: {c: 0.10 for c in t2[d]} for d in dates}
    mon = {d: (d in etf300.index and etf300.loc[d, "close"] > etf300.loc[d, "ma20"]) for d in dates}
    eq, tr = sim_weighted(by_date_all, dates, tw2, "R02", trailing=0.08, market_on=mon)
    record("R02", eq, tr)

    # ---------- R03 半凯利动态仓位 ----------
    print("[run] R03 半凯利动态仓位 ...", flush=True)
    t3 = periodic_targets(by_date_all, dates, lambda g: g["ret20"], n=10, rebal=20)
    tw3 = {d: {c: 0.05 for c in t3[d]} for d in dates}
    eq, tr = sim_weighted(by_date_all, dates, tw3, "R03", kelly=True)
    record("R03", eq, tr)

    # ---------- 排序与评分（与现有口径一致；0 交易策略不参与排名） ----------
    for r in results:
        if r["id"] not in ("BENCH", "BENCH_EQ"):
            r["excess_ann_vs_bench"] = round(r["ann_return"] - b_ann, 4)
            if r.get("not_triggered"):
                r["beat_bench"] = False
                r["effectiveness_score"] = None
                r["rank"] = None
            else:
                r["beat_bench"] = bool(r["ann_return"] > b_ann and r["sharpe"] > b_sh)
                r["effectiveness_score"] = round(
                    25.0 * min(max((r["sharpe"] + 1.0) / 2.0, 0), 1.0) +
                    20.0 * r["stability_score"] / 100.0 +
                    20.0 * min(max((r["ann_return"] + 0.6) / 0.8, 0), 1.0) +
                    20.0 * min(max((r["max_drawdown"] + 1.0) / 0.8, 0), 1.0) +
                    15.0 * min(max(r["excess_ann_vs_bench"] / 0.3, 0), 1.0), 1)
    valid = sorted([r for r in results if r["id"] not in ("BENCH", "BENCH_EQ") and not r.get("not_triggered")],
                   key=lambda x: x["effectiveness_score"], reverse=True)
    for i, r in enumerate(valid, 1):
        r["rank"] = i

    out = dict(
        meta=dict(
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            universe="主板清洗池 2817 只 qfq 日线（ETF轮动/择时类用同项目 etf_universe 全历史ETF）",
            warmup=Q.H.WARMUP, eval_start=EVAL_START, eval_end=EVAL_END, trading_days=len(dates),
            capital=CAPITAL, lot=LOT, max_pos=MAX_POS,
            cost=dict(commission_rate=COMM_RATE, min_commission=MIN_COMM,
                      slippage_per_side=SLIP, stamp_duty_sell=STAMP),
            execution="T日收盘确认信号 / T+1开盘成交 / T+1制度 / 无未来函数",
            benchmark=next(x for x in results if x["id"] == "BENCH"),
            platform_access=dict(douyin_search="不可直接检索（未登录态返回空结果，需登录/反爬限制）",
                                 douyin_alternative="改用公开网页/公众号/PandaAI独立复盘获取抖音策略的二手可核验规则"),
            total_elapsed=round(time.time() - t0, 1),
        ),
        catalog=CATALOG,
        not_reproducible=NOT_REPRODUCIBLE,
        results=results,
        ranking=[r["id"] for r in valid] + [r["id"] for r in results if r.get("not_triggered")],
        curves=curves,
    )
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] {len(valid)} classic strategies | {time.time()-t0:.1f}s", flush=True)
    for r in valid:
        print(f"  #{r['rank']:2d} {r['id']} {r['name']:26s} 年化{r['ann_return']*100:+6.2f}% 回撤{r['max_drawdown']*100:6.2f}% "
              f"夏普{r['sharpe']:+5.2f} 胜率{r['win_rate']*100:5.1f}% 交易{r['trade_count']:5d} 分{r['effectiveness_score']:4.1f} 跑赢{r['beat_bench']}", flush=True)


if __name__ == "__main__":
    main()

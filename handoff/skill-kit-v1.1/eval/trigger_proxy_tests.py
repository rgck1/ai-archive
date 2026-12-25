#!/usr/bin/env python3
"""触发描述可区分性测试（静态代理，不调用大模型）。

用 ID 加权字符 n-gram 重叠模拟"给定用户口语化请求，25 个 Skill 中哪个 description 最匹配"，
从而在无法重开会话实测自动触发的环境下，验证：
  1) 正向口语化请求能否被目标 Skill 的 description 排名第一；
  2) 近似请求（near-miss）是否不会被错误 Skill 抢走。

说明：这是静态代理，不等同于真实 LLM 触发测试；真实触发仍需刷新会话后自然语言验证（见报告限制）。
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "skill-package"

QUERIES = {
    "a-share-backtest-engine": {
        "pos": ["帮我验证一下这个双均线规则历史上胜率怎么样", "跑个7年的策略回测，看看最大回撤和资金曲线", "全市场逐股批量回测一下这套策略"],
        "neg": [("现在510300折溢价多少", "etf-nav-premium"), ("帮我算一下这只票的MACD", "multi-timeframe-technicals")],
    },
    "etf-backtest-suite": {
        "pos": ["这几只ETF定投和网格哪个收益高", "510300 用MACD零轴择时划不划算"],
        "neg": [("把这几只ETF按费率排个序", "etf-comparison-screen"), ("510300最新单位净值是多少", "etf-nav-premium")],
    },
    "intraday-t-backtest": {
        "pos": ["用5分钟数据回测一下正T低吸高抛能不能增厚收益", "日内做T和日线近似差多少"],
        "neg": [("回测一下这个日线策略的胜率", "a-share-backtest-engine"), ("ETF定投IRR怎么算", "etf-backtest-suite")],
    },
    "market-quote-snapshot": {
        "pos": ["现在看一下这组票的现价和涨跌幅", "拉个实时行情速览表，盘中的"],
        "neg": [("帮我算一下日线RSI和布林带", "multi-timeframe-technicals"), ("510300现在折溢价率多少", "etf-nav-premium")],
    },
    "multi-timeframe-technicals": {
        "pos": ["帮这只票算一下日线周线的MACD和RSI", "加上MA20和布林带指标"],
        "neg": [("现在600000现价多少", "market-quote-snapshot"), ("用5分钟数据回测做T", "intraday-t-backtest")],
    },
    "etf-nav-premium": {
        "pos": ["510300现在折溢价多少，净值和价格对得上吗", "查一下这几只ETF的单位净值和场内价"],
        "neg": [("ETF定投和网格回测对比", "etf-backtest-suite"), ("把几只ETF按规模排序", "etf-comparison-screen")],
    },
    "etf-comparison-screen": {
        "pos": ["把这几只宽基ETF按规模和成交额排个序", "同主题ETF横向对比一下费率"],
        "neg": [("510300的折溢价和净值", "etf-nav-premium"), ("用MACD零轴回测ETF收益", "etf-backtest-suite")],
    },
    "nl-stock-screener": {
        "pos": ["筛一下PE小于20且ROE大于15的股票", "把股息率高于3%的挑出来"],
        "neg": [("按PE和ROE多因子加权打分排序", "multi-factor-scoring"), ("回测一下这个选股条件的历史收益", "a-share-backtest-engine")],
    },
    "portfolio-health-check": {
        "pos": ["看看我的持仓集中度高不高，回撤多大", "帮我做个持仓体检"],
        "neg": [("按波动率倒数生成组合权重", "portfolio-optimizer"), ("把收益归因到行业和风格", "strategy-attribution")],
    },
    "announcement-financial-digest": {
        "pos": ["这份半年报里营业收入和归母净利润是多少", "帮我快速提炼这份公告的财务要点"],
        "neg": [("扫一下公告有没有立案调查和减持风险", "announcement-event-risk"), ("把这些公告整理成每日简报", "daily-research-brief")],
    },
    "announcement-event-risk": {
        "pos": ["扫一下这批公告有没有立案减持问询函这些雷", "公告排雷，看看有没有被处罚或预亏"],
        "neg": [("提取公告里的营业收入和归母净利润", "announcement-financial-digest"), ("这只股票今天为什么跌", "event-attribution")],
    },
    "compliance-output-guard": {
        "pos": ["交付前看看这段文案有没有荐股嫌疑", "帮我把这段带倾向性的描述改得中性客观"],
        "neg": [("帮我写一段产品介绍文案", None), ("这只股票能不能买", None)],
    },
    "daily-research-brief": {
        "pos": ["做一份今天盘前的晨会简报", "把行情净值公告汇总成一页HTML日报"],
        "neg": [("只查600000现在的实时行情", "market-quote-snapshot"), ("生成一份完整的投资决策底稿", "investment-data-dossier")],
    },
    "event-attribution": {
        "pos": ["这只票今天为什么大涨", "找一下和今天异动时间接近的公告新闻"],
        "neg": [("排除公告里的风险事件", "announcement-event-risk"), ("提取公告里的财务数据", "announcement-financial-digest")],
    },
    "multi-factor-scoring": {
        "pos": ["按PE和ROE给股票打分排序，做行业中性化", "多因子z-score综合打分"],
        "neg": [("筛选PE小于20且ROE大于15的股票", "nl-stock-screener"), ("回测一下这个多因子策略的收益", "a-share-backtest-engine")],
    },
    "portfolio-optimizer": {
        "pos": ["按波动率倒数给这三只资产分配权重", "目标波动10%模拟一下组合权重"],
        "neg": [("检查我持仓的集中度和回撤", "portfolio-health-check"), ("把策略收益拆解到行业维度", "strategy-attribution")],
    },
    "strategy-attribution": {
        "pos": ["把收益拆解到选股和择时两个维度", "策略归因，看看主要靠什么赚钱"],
        "neg": [("看看我的持仓风险体检", "portfolio-health-check"), ("按波动率倒数算权重", "portfolio-optimizer")],
    },
    "execution-algo-planner": {
        "pos": ["10万股按5%参与率拆成TWAP要几天", "帮我算一下VWAP拆单每档多少股"],
        "neg": [("模拟盘跑一下这些信号", "paper-trading-simulator"), ("回测一下这个策略的滑点和成本", "a-share-backtest-engine")],
    },
    "nl-strategy-to-backtest": {
        "pos": ["把这段策略描述转成能回测的配置草稿", "双均线金叉买入这句话写成策略配置"],
        "neg": [("用这个策略跑一下7年回测", "a-share-backtest-engine"), ("核查一下回测数字准不准", "data-audit-verifier")],
    },
    "paper-trading-simulator": {
        "pos": ["先跑一段纸上交易模拟，看看T+1下信号能不能成交", "模拟盘验证一下持仓和拒单"],
        "neg": [("回测一下双均线策略", "a-share-backtest-engine"), ("用5分钟数据回测做T", "intraday-t-backtest")],
    },
    "data-audit-verifier": {
        "pos": ["这些数字准确吗，有没有确认过来源", "交付前帮我全量核查一遍数据口径"],
        "neg": [("把缺失的估值和股东户数补全", "investment-data-dossier"), ("统计目录占用并清理", "storage-audit-cleanup")],
    },
    "investment-data-dossier": {
        "pos": ["把这批股票的估值分位、股东户数和财务三表补全", "补一下底稿缺的资金流和公告数据"],
        "neg": [("核查这些数字是否准确", "data-audit-verifier"), ("回测一下ETF定投收益", "etf-backtest-suite")],
    },
    "storage-audit-cleanup": {
        "pos": ["统计一下这个目录占用和重复文件，给个瘦身方案", "磁盘占用太大，帮我看看哪些能压缩归档"],
        "neg": [("扫描一下这堆公告有没有风险关键词", "announcement-event-risk")],
    },
    "strategy-consolidator": {
        "pos": ["策略太多互相冲突，帮我整合成新人能照着做的方案", "把方案写成可勾选的执行清单"],
        "neg": [("把这段策略描述转成可回测规则", "strategy-research-extractor"), ("跑一下这套策略7年回测", "a-share-backtest-engine")],
    },
    "strategy-research-extractor": {
        "pos": ["搜一下网上公开的仓位管理方法，整理成可回测规则", "做一份策略综述并抽取规则"],
        "neg": [("回测这个已有的双均线策略", "a-share-backtest-engine"), ("把一堆策略整合成新人的执行清单", "strategy-consolidator")],
    },
}

STOP = re.compile(r"[\s，。；、：？！,.;:?!\"“”‘’()（）/\\\-]+")


def grams(text: str):
    text = STOP.sub(" ", text.lower())
    tokens = []
    for part in text.split():
        if re.fullmatch(r"[a-z0-9_%\.]+", part):
            tokens.append(part)
        else:
            tokens.extend(part[i:i + 2] for i in range(len(part) - 1))
    return tokens


def main() -> int:
    descs = {}
    for d in sorted(p.name for p in BASE.iterdir() if p.is_dir() and (p / "SKILL.md").exists() and p.name != "_shared"):
        s = (BASE / d / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        desc = re.search(r"^description: (.+)$", s, re.M).group(1)
        # 只取正向描述段：不适用于/negative 边界是给模型排除用的，不应贡献正向匹配
        pos_desc = desc.split("不适用于")[0]
        descs[d] = Counter(grams(pos_desc + " " + d))

    df = Counter()
    for c in descs.values():
        df.update(c.keys())
    N = len(descs)

    def score(q: str, skill: str) -> float:
        qg = Counter(grams(q))
        total = 0.0
        for g in qg:
            if g in descs[skill]:
                idf = math.log((N + 1) / (df[g] + 0.5))
                total += idf
        return total

    rows = []
    for target, spec in QUERIES.items():
        for q in spec["pos"]:
            ranked = sorted(descs, key=lambda s: score(q, s), reverse=True)
            rows.append({"skill": target, "query": q, "kind": "should_trigger",
                         "top1": ranked[0], "pass": ranked[0] == target})
        for q, neighbor in spec["neg"]:
            ranked = sorted(descs, key=lambda s: score(q, s), reverse=True)
            rows.append({"skill": target, "query": q, "kind": "near_miss", "expected_not": target,
                         "expected_neighbor": neighbor, "top1": ranked[0],
                         "pass": ranked[0] != target})

    pos = [r for r in rows if r["kind"] == "should_trigger"]
    neg = [r for r in rows if r["kind"] == "near_miss"]
    summary = {
        "mode": "static proxy (IDF n-gram overlap), not live LLM trigger test",
        "pos_total": len(pos), "pos_hit": sum(r["pass"] for r in pos),
        "neg_total": len(neg), "neg_ok": sum(r["pass"] for r in neg),
        "neg_hit_neighbor": sum(1 for r in neg if r["pass"] and r.get("expected_neighbor") == r["top1"]),
    }
    report = {"summary": summary, "rows": rows}
    out = Path(__file__).resolve().parent / "trigger_proxy_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in rows:
        if not r["pass"]:
            print("FAIL", r["kind"], r["skill"], "| top1=", r["top1"], "|", r["query"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

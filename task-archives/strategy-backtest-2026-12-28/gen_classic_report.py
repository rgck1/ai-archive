#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""根据 classic_strategies_results.json 生成经典策略族统一口径回测报告"""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
d = json.loads((ROOT / "classic_strategies_results.json").read_text(encoding="utf-8"))
m, b = d["meta"], d["meta"]["benchmark"]
rows = sorted([r for r in d["results"] if r["id"] not in ("BENCH", "BENCH_EQ") and not r.get("not_triggered")],
              key=lambda x: x["rank"])
untriggered = [r for r in d["results"] if r.get("not_triggered")]
c = m["cost"]
wins = [r for r in rows if r["beat_bench"]]
by_cat = defaultdict(list)
for r in rows:
    by_cat[r["cat"]].append(r)

L = ["# 公开经典/可验证量化策略族 · 统一口径回测与结论", ""]
L += ["## 一、短视频与社交平台检索说明（来源可达性）", "",
      "1. **抖音站内检索受限**：未登录态访问 `https://www.douyin.com/search/量化选股策略` 返回「搜索结果为空 / 没有搜索到相关内容」，"
      "搜索引擎对 `site:douyin.com/video` 的定向检索也未返回可核验视频正文；因此无法直接批量抓取抖音视频文案与完整参数。",
      "2. **可核验的替代路径**：通过公开网页/公众号/第三方独立复现获取抖音策略的二手可核验规则——",
      "   - 抖音博主「量化投资邢不行啊」《4个月翻40倍？2560战法》→ PandaAI 社区《复盘2560战法的真实表现》给出完整买入条件与多持有期对照（本报告 B04/B05）；",
      "   - 抖音财经博主「无忌之无忌心法」→ 东方财富财富号文字稿（定性情绪锚点过多、可核验性低，列入不能复现清单）；",
      "   - 网传「一夜持股法」→ PandaAI/头条分钟级复现（日线不可复现，列入不能复现清单，Q08 为日线近似版）。",
      "3. **其他来源**：券商研报（海通证券、华泰证券、东吴证券、开源证券）、量化社区（聚宽、PandaAI、果仁、青柠量化 zpyztech、邢不行量化小讲堂）、"
      "技术社区（CSDN、同花顺量化、intoquant、stockbacktest.cn、格兰投研、AlphaFeed）与微信公众号整理稿；每条均标注链接与可核验性（高/中/低）。", ""]

L += ["## 二、统一回测设置（与现有回测完全一致）", "",
      "| 项目 | 设定 |", "|---|---|",
      f"| 标的池 | {m['universe']} |",
      f"| 预热 / 评估区间 | {m['warmup']} → {m['eval_start']} ~ {m['eval_end']}（{m['trading_days']} 交易日） |",
      f"| 成交规则 | {m['execution']} |",
      f"| 初始资金 / 整手 / 持仓上限 | ¥{m['capital']:,.0f} / {m['lot']} 股 / {m['max_pos']} 只；单只目标 10% 权益（风控类按风险预算缩放） |",
      f"| 交易成本 | 佣金 {c['commission_rate']*100:.3f}%（最低¥{c['min_commission']}）+ 单边滑点 {c['slippage_per_side']*100:.2f}% + 卖出印花税 {c['stamp_duty_sell']*100:.1f}%（ETF 免印花税） |",
      f"| 主基准 | 沪深300ETF(510300) 买入持有：年化 {b['ann_return']*100:.2f}%、最大回撤 {b['max_drawdown']*100:.2f}%、夏普 {b['sharpe']:.3f} |",
      "| 综合分口径 | 夏普25 + 稳定性20 + 年化20 + 回撤控制20 + 相对基准超额15（满分100） |", ""]

L += ["## 三、策略清单与核心指标对比", "",
      "| 排名 | 编号 | 策略 | 类别 | 可核验性 | 年化收益 | 总收益 | 最大回撤 | 夏普 | 胜率 | 交易次数 | 稳定性 | 综合分 | 跑赢基准 |",
      "|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
for r in rows:
    L.append(f"| {r['rank']} | {r['id']} | {r['name']} | {r['cat']} | {r.get('verifiability','—')} | "
             f"{r['ann_return']*100:+.2f}% | {r['total_return']*100:+.2f}% | {r['max_drawdown']*100:.2f}% | "
             f"{r['sharpe']:+.2f} | {r['win_rate']*100:.1f}% | {r['trade_count']} | {r['stability_score']:.1f} | "
             f"{r['effectiveness_score']:.1f} | {'✅' if r['beat_bench'] else '❌'} |")
L.append("")
L.append(f"| 基准 | BENCH | 沪深300ETF(510300) | 基准 | 高 | {b['ann_return']*100:+.2f}% | {b['total_return']*100:+.2f}% | "
         f"{b['max_drawdown']*100:.2f}% | {b['sharpe']:+.2f} | {b['win_rate']*100:.1f}% | {b['trade_count']} | "
         f"{b['stability_score']:.1f} | — | — |")
L.append("")

L += ["## 四、按类别汇总", "", "| 类别 | 数量 | 最好策略 | 最好年化 | 平均年化 | 平均最大回撤 |",
      "|---|---:|---|---:|---:|---:|"]
for cat, rs in by_cat.items():
    best = max(rs, key=lambda x: x["ann_return"])
    L.append(f"| {cat} | {len(rs)} | {best['id']} {best['name']} | {best['ann_return']*100:+.2f}% | "
             f"{sum(x['ann_return'] for x in rs)/len(rs)*100:+.2f}% | "
             f"{sum(x['max_drawdown'] for x in rs)/len(rs)*100:.2f}% |")
L.append("")

L += ["## 五、策略清单、核心逻辑与来源", ""]
for r in rows:
    L.append(f"### {r['rank']}. {r['id']} {r['name']}（{r['cat']}｜可核验性：{r.get('verifiability','—')}）")
    L.append(f"- 来源：{r['source']}")
    if r.get("url"):
        L.append(f"- 链接：{r['url']}")
    L.append(f"- 核心逻辑：{r['rule']}")
    L.append(f"- 分年收益：" + ", ".join(f"{k}:{v*100:+.1f}%" for k, v in r["yearly_returns"].items()))
    L.append(f"- 样本内/外年化：{r['is_ann']*100:+.2f}% / {r['oos_ann']*100:+.2f}%；备注：{r['note']}")
    L.append("")

if untriggered:
    L += ["### 未触发策略（0 次交易，不参与有效性排名）", ""]
    for r in untriggered:
        L.append(f"- **{r['id']} {r['name']}**：来源 {r['source']}；规则 {r['rule']}；{r['note']}")
    L.append("")

L += ["## 六、不能复现的策略与原因", "",
      "| 策略/思路 | 类别 | 来源 | 不能复现原因 |", "|---|---|---|---|"]
for x in d["not_reproducible"]:
    L.append(f"| {x['name']} | {x['cat']} | {x['source']}" +
             (f"（{x['url']}）" if x.get("url") else "") + f" | {x['reason']} |")
L.append("")

top = rows[0]
L += ["## 七、结论", "",
      f"1. **{len(rows)} 条产生交易的经典策略中，{len(wins)} 条在年化与夏普上同时跑赢沪深300ETF基准**"
      + (f"（{'、'.join(x['id'] + ' ' + x['name'] for x in wins)}）；另有 {len(untriggered)} 条（M01 菜场大妈 MA5±2σ）在统一口径下 0 次触发，不参与排名。"
         if wins else "。"),
      f"2. **综合分最高为 {top['id']} {top['name']}**：年化 {top['ann_return']*100:+.2f}%、最大回撤 {top['max_drawdown']*100:.2f}%、"
      f"夏普 {top['sharpe']:+.2f}、胜率 {top['win_rate']*100:.1f}%、交易 {top['trade_count']} 次、稳定性 {top['stability_score']:.1f}、综合分 {top['effectiveness_score']:.1f}。",
      "3. **指数/ETF 层趋势与轮动显著优于个股层技术指标**：T03（沪深300 MA250 择时）与 D04（大小盘二八轮动）换手低、回撤小，"
      "与青柠量化对 5001 只个股海龟突破「20日超额全为负、指数层有效」的独立实证一致；个股层高换手策略普遍被滑点与印花税吞噬。",
      "4. **抖音短视频「高收益战法」缺乏可核验性**：2560 战法基础版与回踩缩量版在本口径下均未跑赢基准，与 PandaAI 10 年复现结论一致；"
      "原视频未披露精确回测区间/成本/股票池，无法一比一验证「4个月翻40倍」。",
      "5. **风控类（ATR 仓位、大盘过滤、半凯利）的价值主要体现在回撤与稳定性而非绝对收益**；"
      "缺少融券、财务、市值、分钟线与订单簿数据，使市场中性配对、基本面多因子、网格与高频做市等无法在当前口径下严格复现。",
      "6. **实践建议**：本结果是统一参数下的横向基线，不构成实盘建议；如需实盘，应先做参数稳健性/滚动样本外检验，"
      "并把成交冲击、停牌涨跌停不可成交与交易容量纳入评估。",
      "",
      f"---\n生成时间：{m['generated_at']} ｜ 脚本：`classic_strategies_backtest.py` ｜ 结果：`classic_strategies_results.json`"]
(ROOT / "classic_strategies_report.md").write_text("\n".join(L), encoding="utf-8")
print("report written", len("\n".join(L)), "chars |", len(rows), "strategies |", len(wins), "beat bench")

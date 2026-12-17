---
name: etf-backtest-suite
version: "1.1.0"
display_name: ETF回测套件
description: 当用户要对 ETF 做买入持有、定投IRR、网格、移动止盈、MACD 零轴等方法回测，或要求多只 ETF 横向排名、赛道β对比、择时方法对比时使用；用户说“哪只 ETF 最赚钱”“定投、网格、MACD 哪个收益高”“网格划不划算”时也应加载。提供 ETF 专属回测方法与统一口径的横向排名报告，是 a-share-backtest-engine 的 ETF 场景包。不适用于：个股策略回测（用 a-share-backtest-engine）、ETF 净值/折溢价查询（用 etf-nav-premium）、ETF 客观字段排序（用 etf-comparison-screen）。即使未明确说“ETF回测”，只要在比较同一 ETF 不同持有/交易方法的收益就应加载。
agent_created: true
---

# ETF 回测套件

## Purpose

把 ETF 回测的专用方法（买入持有、定投 IRR、网格、移动止盈、MACD 零轴）挂在统一回测引擎的口径之上，做多方法横向对比和排名。是 `a-share-backtest-engine` 的场景包，共享其成本/撮合配置。

## When to use

- 用户要对一只或多只 ETF 做"哪种方法收益最高"的对比
- 买入持有 / 定投 / 网格 / 移动止盈 / MACD 择时的横向排名
- 赛道 β 分析、ETF 配置研究

## When NOT to use

- 个股策略回测（用 `a-share-backtest-engine`）
- 补 ETF 的净值/规模/持有人等数据（用 `investment-data-dossier`）

## 前置

共享口径见 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`。成本模型、成交时点、复权口径与引擎一致。

## 工作流

1. **取行情**：`backtest/download_etf.py` / `download_etf_batch.py`（腾讯 qfq，年度分段；代码清单来自项目 ETF 池）。
2. **选方法**：按需求跑对应脚本——
   - 买入持有/定投/网格/移动止盈：`backtest/run_etf_backtest.py`、`run_etf_batch.py`
   - MACD 零轴：`backtest/run_etf_macd.py`（DIF>0 持仓 / DIF<0 空仓，主口径；另有 DIF>DEA 柱口径对照）
3. **排名报告**：`backtest/make_etf_batch_report.py` / `make_macd_report.py`，输出横向对比 HTML。
4. **交付前核查**：对照 `../_shared/pitfalls.md`——重点复核 IRR 折现方向、移动止盈首次买入、MA/ATR 字段齐全。

## 方法口径要点

- 定投 IRR：现金流符号与折现方向易写反，需复核（历史上出过错）。
- 移动止盈：首次买入须初始化最高价，否则 early exit。
- MACD：更适合降低回撤而非追求最高收益，报告中须如实说明。
- ETF 无股东户数/PE 个股口径，估值看折溢价与指数分位（走 dossier）。

## 环境

用 `D:\Software\venvs\astock-bt\Scripts\python.exe`；脚本在项目的 `backtest/` 目录，纯标准库，无需额外装包。

## 常见陷阱（Gotchas）

- 定投 IRR 的现金流符号与折现方向易写反（历史上出过错），必须复核。
- 移动止盈首次买入要初始化最高价，否则会 early exit。
- MACD 零轴（DIF>0 持仓）主口径与 DIF>DEA 柱口径结果不同，报告必须写明用的哪一个。
- 不同区间或不同复权口径的 ETF 收益不能直接横向排名。

## 失败与降级

- ETF 行情缺失或区间不足：列出缺失/不足的代码与天数，不参与排名，不补 0。
- 脚本在项目 `backtest/` 目录之外运行会缺依赖：先确认运行目录与 Python 环境。
- 定投/网格参数非法（金额≤0、期数≤0）时报错退出，不静默改用默认值。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] IRR 折现方向、移动止盈首买、MA/ATR 字段逐项复核
- [ ] 报告写明 MACD 采用的口径与参数
- [ ] 排名表注明区间、复权、样本数
- [ ] 结论不出现“必赚/稳赢/建议买入”类表述

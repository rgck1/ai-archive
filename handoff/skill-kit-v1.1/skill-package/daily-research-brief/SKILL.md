---
name: daily-research-brief
version: "1.1.0"
display_name: 每日投研简报
description: 当用户要求生成盘前或收盘投研简报、晨会速览、每日行情/净值/公告/持仓异动汇总，或要求把多源数据聚合成一页 HTML 简报时使用；用户说“做一份今天的早报/收盘复盘”“每天给我一页简报”时也应加载。按数据截止时点标注来源，输出客观条目与来源清单；可接自动化任务定时生成，但不输出目标价、仓位或买卖建议。不适用于：只查单组实时行情（用 market-quote-snapshot）、只查 ETF 折溢价（用 etf-nav-premium）、给“今天买什么”的结论（本 Skill 不提供）。 即使未提“简报、晨会”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 每日投研简报

## Purpose

把“盘前/收盘看什么”固化为一页简报：行情快照、ETF 净值对齐、公告要点、持仓异动、财报日程。每条数据带来源与截止时点，无法核实的条目标 `待核实`，不写方向判断。

## When to use

- 用户要求“做一份今日盘前简报/收盘简报/晨会纪要”
- 需要把多个 Skill 的结果聚合成一页 HTML
- 需要定时生成简报（配合自动化任务）
- 需要给简报加邮件草稿正文（仅草稿，不发送）

## When NOT to use

- 只需要单个行情快照 → 用 `market-quote-snapshot`
- 只需要 ETF 折溢价 → 用 `etf-nav-premium`
- 需要完整投资决策底稿 → 用 `investment-data-dossier`
- 需要给出“今日买什么/卖什么” → 本 Skill 不提供，也不得转写

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- 行情、净值、公告必须分别标注来源与截止时点。
- ETF 净值跨日对齐必须标“近似”，不可当实时 IOPV。
- 公告要点只引用原文，不推断利好利空。

## 工作流

1. **确定场景**：盘前 / 午间 / 收盘；写入 `session` 与 `data_cutoff`。
2. **采集条目**：
   - 行情快照 → `market-quote-snapshot`
   - ETF 净值/折溢价 → `etf-nav-premium`
   - 公告/财报要点 → `announcement-financial-digest`
   - 技术指标事实 → `multi-timeframe-technicals`
   - 估值/股东/资金 → `investment-data-dossier`
3. **填 JSON**：按 `references/brief-schema.md` 的字段填写，每条 `source` 必填。
4. **渲染**：运行 `scripts/render_brief.py --input brief.json --out brief.html`。
5. **合规自检**：对 HTML 正文与叙述句运行 `compliance-output-guard`；命中交易指令/目标价/仓位词时改写为客观描述。
6. **交付**：`present_files` 打开 HTML；若用户明确要求定时，用自动化任务设置每日触发，不在本 Skill 内自动创建。
7. **邮件草稿**：仅生成正文文本，不主动发送；发送属外部动作，须用户明确确认。

## 输出结构

- 顶部 KPI：日期、时段、数据截止、条目数
- 分节表格：项目 / 数值 / 说明 / 来源
- 备注区：缺失项、待核实项、口径提示
- 页尾：来源清单 + 免责声明

## 脚本与示例

```bash
python scripts/render_brief.py --input assets/brief.example.json --out brief.html
```

示例输入见 `assets/brief.example.json`，字段定义见 `references/brief-schema.md`。脚本为纯标准库，无外部依赖与外链 JS。

## 表述红线

允许：“510300 场内价 4.0710，净值日期 2026-12-15，跨日近似”。
禁止：“建议今日关注”“突破可加仓”“目标价 4.30”“仓位三成”“后市看涨”。简报只汇总已经发生且可溯源的数据。

## 常见陷阱（Gotchas）

- 每条必须有 `source` 与数据截止时点；缺失项写进 `notes`，不能在表格里填 0 或“-”蒙混。
- ETF 净值跨日必须写“跨日近似”，公告只引原文不判利好利空。
- 简报模板不引入外链 JS/CSS，保证离线可打开。
- 定时生成属于自动化任务，须用户明确要求后才创建，本 Skill 不自动建任务。

## 失败与降级

- `brief.json` 缺 `session`、`data_cutoff` 或 sections 结构不符：报错并指出字段路径。
- 数据源条目缺失：写入 notes 待核实，不编造条目。
- 输入文件不存在或非 JSON：非零退出并提示。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 顶部 KPI 含日期、时段、数据截止、条目数
- [ ] 页尾有来源清单与免责声明
- [ ] 正文过 compliance-output-guard 无 block
- [ ] 邮件仅生成草稿，未主动发送

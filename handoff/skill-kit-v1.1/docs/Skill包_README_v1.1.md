# Skill 包 · A股投研可复用工作流（优化打包版 v1.0）

这是把《Skill体系梳理与一人公司工具栈》报告中的优化建议**直接采纳并落地**后的可交付技能包。与原报告"列清单+给建议"不同，这里每个 Skill 都是符合 agentskills 规范、可被直接加载的真实目录。

## v1.1 全网评估与优化（2026-12-16）

按 Agent Skills 最佳实践（agentskills.io、Claude 平台文档、WorkBuddy Skill 文档）对全部 25 个 Skill 做了一轮优化，并全部回归通过：

- **触发条件**：25 条 description 全部补齐「不适用于：…（改用 X）」边界与「即使未提某某关键词也应加载」的隐性触发句；触发代理测试正向 51/51、近似负向 47/49。
- **指令清晰度 / 输出稳定性**：每个 Skill 新增 `常见陷阱（Gotchas）`、`失败与降级`、`交付前自检` 三节；新增 `_shared/execution-contract.md` 统一退出码、缺失值、输出稳定性约定。
- **边界处理**：8 个脚本修复空文件/缺列/非法参数时"静默返回 0"或 `--help` 崩溃（`optimize.py`）；`scan_storage.py` 内置进 `storage-audit-cleanup/scripts/` 并支持 `--root`。
- **脚本回归**：17 个脚本 × 边界输入 59/59 通过；17 个 happy-path 用例 17/17 通过且重复运行结果一致。
- **版本**：全部 Skill 次版本号 +1（如 1.0.0→1.1.0，2.0.0→2.1.0）。
- 评估与测试脚本：项目根 `eval/`（`run_skill_checks.py`、`run_happy_tests.py`、`trigger_proxy_tests.py`、`apply_skill_optimization.py`）。

## 包结构

```
skill-package/
├── README.md                      本文件：总览 + 安装 + 假设
├── _shared/                       共享口径层（所有 Skill 引用，避免口径漂移）
│   ├── SKILL.md                   共享层说明与调用约定
│   ├── data-contracts.md          字段/单位/报告期字典 + 复权口径红线
│   ├── pitfalls.md                已知陷阱清单（qfq失真、占位值、单位混淆等）
│   └── execution-contract.md      通用执行契约（退出码/缺失值/输出稳定性/五步自检）
├── a-share-backtest-engine/       [P0] 统一口径回测引擎（已并入批量模式 + 多源容错）
│   ├── SKILL.md
│   ├── references/config-schema.md
│   └── scripts/backtest.example.py
├── investment-data-dossier/        [P0] 投资决策数据底稿补全
│   ├── SKILL.md
│   └── references/endpoint-field-map.md
├── data-audit-verifier/            [P0] 数据核查与来源验证（三分法质量门）
│   ├── SKILL.md
│   └── scripts/audit_template.py
├── strategy-research-extractor/    [P0] 全网策略检索与规则提取
│   ├── SKILL.md
│   └── assets/strategy.schema.json
└── reports/                       共用输出层（原 html-research-report 降级为模板库）
    ├── report-templates.md
    └── check-js.sh
```

## 相对原方案的 5 项关键调整

| # | 原方案 | 优化后 | 理由 |
|---|--------|--------|------|
| 1 | 12 个候选 Skill 只是清单 | 落地为 4 个可加载 Skill + 3 个支撑层 | "打包建议"不等于可复用；只有符合加载规范才能触发 |
| 2 | market-batch-backtest、multi-source-data-fetcher 各自独立 P1 | 并入 backtest-engine 的批量模式与容错适配器 | 三者本是一条流水线，拆分导致三套口径各维护 |
| 3 | html-research-report 是独立 P1 Skill | 降级为 `reports/` 共用输出层模板 | 它是"输出层"不是"方法"，独立成 Skill 会被误触发 |
| 4 | 共享口径散落在各 Skill 描述里 | 抽出 `_shared/`，所有 Skill 显式引用 | 避免复权/成本/单位口径漂移（历史上踩过坑） |
| 5 | 无版本/无触发词/无验证 | 统一 frontmatter + When NOT to use + smoke 检查 | 决定 Skill 能否被正确触发与回归验证 |

## 安装方式（✅ 已安装 · 用户级）

已按用户确认安装到**用户级**目录 `C:\Users\Administrator\.workbuddy\skills\`（所有项目可用）。

**核心 P0（4 个）**：`a-share-backtest-engine`、`investment-data-dossier`、`data-audit-verifier`、`strategy-research-extractor`
**新增 P0（6 个）**：`market-quote-snapshot`（实时行情速览）、`multi-timeframe-technicals`（多周期技术指标）、`etf-nav-premium`（ETF净值/折溢价）、`announcement-financial-digest`（公告财报要点抽取）、`daily-research-brief`（每日投研简报）、`compliance-output-guard`（合规红线自检）
**P1/P2 后续新增（4 个）**：`etf-backtest-suite`（ETF回测）、`strategy-consolidator`（策略整合）、`storage-audit-cleanup`（存储清理，含 8 条安全红线）、`intraday-t-backtest`（分钟级做T，S09正T/S10反T + 四条口径红线）
**盘点 P1 新增（5 个）**：`nl-stock-screener`（自然语言条件选股）、`etf-comparison-screen`（ETF横向对比）、`portfolio-health-check`（持仓体检）、`announcement-event-risk`（公告事件风控）、`event-attribution`（事件归因）
**盘点 P2 新增（6 项 / 7 个 Skill）**：`nl-strategy-to-backtest`（自然语言转回测）、`strategy-attribution`（策略归因）、`multi-factor-scoring`（多因子打分）、`portfolio-optimizer`（组合优化）、`paper-trading-simulator`（模拟盘）、`execution-algo-planner`（算法拆单参数）；其中模拟盘/算法拆单按报告表格拆为两个独立 Skill
**支撑层**：`_shared/`、`reports/`（共 28 个目录：26 个 Skill + 2 个支撑层）

另：`decision-data-framework` 已合并进 `investment-data-dossier/references/decision-framework-map.md`。分钟级做T原为暂缓项，应要求已展开为独立 Skill `intraday-t-backtest` 并安装，其口径红线同步写入 `_shared/pitfalls.md`。安装后校验 PASS：frontmatter 规范、脚本语法、相对引用路径均正常。

> **生效说明**：新装 Skill 需刷新会话/重启 WorkBuddy 后才会进入可自动触发的列表。

> `_shared/` 与 `reports/` 不含独立触发词，作为被引用资源，无需单独注册为 Skill。

<details><summary>如需改换安装位置（项目级）或重装</summary>

Skill 加载目录为 `~/.workbuddy/skills/<skill-name>/` 或项目 `.workbuddy/skills/`。
- **项目级（仅本项目）**：把 26 个 Skill 目录与 2 个支撑层目录整体复制到 `<workspace>\.workbuddy\skills\`。
- **重装**：先删除用户级对应目录，再重新复制。

</details>

## 环境约定

使用专用虚拟环境（已按"软件装 D 盘"规则建立并验证）：

| 项 | 值 |
|---|---|
| Python 解释器 | `D:\Software\venvs\astock-bt\Scripts\python.exe`（Python 3.13.14，隔离 venv） |
| pip 缓存 | `D:\Software\pip-cache`（通过 `D:\Software\venvs\astock-bt\pip.ini` 配置，装包不落 C 盘） |
| 第三方依赖 | 无。全部脚本为纯标准库 + urllib，`baostock` 已弃用（改走腾讯/新浪） |

调用方式：把命令里的 `python` 替换为上表解释器绝对路径，或先 `source D:/Software/venvs/astock-bt/Scripts/activate`。
所有下载缓存与临时产物留在项目目录；数据源为东方财富数据中心/基金接口、腾讯/新浪行情（详见 `_shared/data-contracts.md`）。**默认无需 pip 安装**；如确需装包，用该 venv 的 pip，缓存自动落 D 盘。

## 免责声明

本包为数据与流程工具，不构成投资建议。接口可用性与字段以官方页面为准。

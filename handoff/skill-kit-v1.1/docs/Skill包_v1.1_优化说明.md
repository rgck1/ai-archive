# Skill 包 v1.1 全网评估与优化说明

- 日期：2026-12-16
- 对象：`skill-package/` 下 25 个投研 Skill + `_shared/`、`reports/` 两个支撑层
- 环境：Windows，Python 3.13.14（`D:\Software\venvs\astock-bt\Scripts\python.exe`）
- 性质：工程/方法评估记录，不构成投资建议

## 一、结论

| 指标 | 结果 |
|---|---|
| 优化并升版的 Skill | 25 / 25（次版本 +1：1.0.0→1.1.0，2.0.0→2.1.0） |
| 边界输入测试（--help / 缺文件 / 空文件 / 畸形 CSV） | 59 / 59 通过 |
| happy-path 行为测试 | 17 / 17 通过 |
| 重复运行一致性（屏蔽时间戳） | 17 / 17 一致 |
| 触发描述静态代理（正向 / 负向） | 51 / 51，47 / 49 |
| SKILL.md 内部引用可达性 | 108 处检查，0 死链 |
| 包结构校验 + 重新打包 | 25 / 25 通过，dist 下 25 个 zip |

## 二、评估依据（2026-12-16 全网检索）

- agentskills.io：Best practices for skill creators / Optimizing skill descriptions / Evaluating skill output quality
- Claude 平台：《Skill 编写最佳实践》（描述要具体、渐进式披露、Gotchas、输出模板）
- WorkBuddy 官方文档 Skills / Skill 工坊（frontmatter 官方字段、参数写正文、缺参数要停）
- dev.to《How to write evals for agent skills》（触发测试 ≈20 条含 near-miss，on/off 对比）
- 华为云《Agent Skill 工程化指南》（直达/场景/对抗/线上四层验证，显式失败退出）
- SOTA Sync《Claude Skills 完全指南》（五类失效 + 五步测试协议）

采用的 9 条准则：description 祈使句+适度 pushy；写清适用与不适用；给默认值不给菜单；SKILL.md 精简；Gotchas 放正文；输出模板与可检查判据；异常路径与显式失败信号；确定性逻辑脚本化；触发与效果分层评测。

## 三、发现的问题与修复

| 级别 | 问题 | 修复 | 验证 |
|---|---|---|---|
| P0 | `portfolio-optimizer/scripts/optimize.py --help` 崩溃（help 文本 `%` 未转义 ValueError） | 改为“年化百分比口径”，补缺列/空表校验（退出码 2） | 边界测试通过 |
| P0 | 8 个脚本对空文件/缺列静默返回 0（scan.py、extract_financials.py、scan_text.py、compare.py、event-attribution/attribute.py、screen.py、paper.py、optimize.py） | 统一 stderr 说明原因 + 退出码 2；文本为空/全部不可读同样报错 | 原 47/62 → 59/59 |
| P1 | 4 个 Skill 的 `_shared/` 相对路径漏写 `../`（a-share-backtest-engine、etf-backtest-suite、intraday-t-backtest、investment-data-dossier） | 统一改为 `../_shared/...` | 108 引用 0 死链 |
| P1 | `storage-audit-cleanup` 提到的 `scripts/scan_storage.py` 不存在，Skill 不自包含 | 新增内置 `scripts/scan_storage.py`（--root/--out/--no-dup-hash/--quiet，只读），更新 SKILL.md | 临时目录实测：3 文件、1 重复组；缺目录 exit 2 |
| P1 | `data-audit-verifier/scripts/audit_template.py` 无 CLI，固定扫 cwd 并在 cwd 落文件 | 加 argparse（--root/--out），目录不存在/无 CSV 返回 2 | 实跑 2 CSV/1 重复组/exit 0 |
| P2 | 25 条 description 缺负向边界与隐性触发句 | 全部重写：适用 + 口语触发说法 + 不适用于（改用 X）+ 即使未提某关键词也应加载；172–324 字符 | 触发代理 51/51、47/49 |
| P2 | 全部 Skill 缺 Gotchas / 失败降级 / 交付前自检 | 25 个各补 3 节；新增 `_shared/execution-contract.md` | 结构校验 25/25 |
| P2 | storage-audit-cleanup 把“个人目录清理”写成不适用，语义矛盾 | 改为“不适用于未指定范围就清理；个人目录先只读扫描”，8 条红线保留 | 人工复核通过 |
| 未改 | intraday-t-backtest 依赖项目 `backtest/backtest.py` 与分钟 CSV | 保留依赖并在“失败与降级”写明检查；未拆成独立可运行包 | 列为限制 |

## 四、25 个 Skill 优化明细

| Skill | 版本 | 触发/适用场景 | 新增 Gotchas 摘要 | 脚本与测试 |
|---|---|---|---|---|
| a-share-backtest-engine | 2.1.0 | 回测/胜率/单只与批量 | qfq 失真、口径混排、未来函数、占位字段 | backtest.example.py 实跑通过 |
| etf-backtest-suite | 1.1.0 | ETF回测/定投网格哪个收益高 | IRR 方向、移动止盈首买、MACD 口径、区间不可混排 | 无独立脚本；结构/引用通过 |
| intraday-t-backtest | 1.1.0 | 做T/正T反T/5分钟 | 四条红线、每日一轮T、单标的局限、涨跌停未拦截 | 依赖项目 backtest/，本轮未重跑 |
| market-quote-snapshot | 1.1.0 | 行情/现价/一屏速览 | 不复权快照、停牌与失败区分、盘后口径、单位 | fetch_quotes.py 实跑通过 |
| multi-timeframe-technicals | 1.1.0 | 指标/MACD/RSI/多周期 | 窗口不足填 -、周月聚合、口径隔离、qfq 失真 | compute_indicators.py 实跑通过 |
| etf-nav-premium | 1.1.0 | 净值/折溢价/IOPV | 单位/累计净值、规模单位、跨日近似、公式 | fetch_nav.py 实跑通过 |
| etf-comparison-screen | 1.1.0 | ETF对比/排序 | 净资产单位、绝对值保留原值、费率缺失、过滤为空 | compare.py 实跑通过+新校验 |
| nl-stock-screener | 1.1.0 | 选股/中文条件筛选 | 负 PE、缺失不当 0、前导零、AST 白名单 | screen.py 实跑通过+新校验 |
| portfolio-health-check | 1.1.0 | 持仓体检/集中度/回撤 | 净值排序、行业未计算、HHI 公式、估值来源 | check.py 实跑通过 |
| announcement-financial-digest | 1.1.0 | 读财报/公告要点/归母 | 字段不可互换、单位不换算、多候选、扫描 PDF | extract_financials.py 实跑通过 |
| announcement-event-risk | 1.1.0 | 公告排雷/立案减持问询 | 否定句误命中、同义词重复、日期回退、PDF 无文本层 | scan.py 实跑通过+空文件校验 |
| compliance-output-guard | 1.1.0 | 合规/荐股嫌疑/中性改写 | 免责声明只降级、词表局限、矛盾表述、非中文 | scan_text.py 实跑通过+空文本校验 |
| daily-research-brief | 1.1.0 | 简报/晨会/每日汇总 | source 必填、跨日近似、无外链 JS、定时需确认 | render_brief.py 实跑通过 |
| event-attribution | 1.1.0 | 归因/为什么涨跌 | 空 code 弱相关、置信度规则、时间戳、非因果 | attribute.py 实跑通过+新校验 |
| multi-factor-scoring | 1.1.0 | 打分/因子/行业中性化 | 负 PE、缺失中性 0、winsor 顺序、同一时点 | score.py 实跑通过 |
| portfolio-optimizer | 1.1.0 | 权重/目标波动/波动率倒数 | 百分比单位、缺失回退、缩放上限、零相关假设 | optimize.py 修 --help + 新校验 |
| strategy-attribution | 1.1.0 | 归因/选股择时/收益拆解 | pnl 优先、收益率之和≠组合收益、未计算、无未来数据 | attribute.py 实跑通过 |
| execution-algo-planner | 1.1.0 | 拆单/TWAP/VWAP/参与率 | 单位一致、整手取整、跨日向上取整、参考带 | plan.py 实跑通过 |
| nl-strategy-to-backtest | 1.1.0 | 策略描述转配置 | 关键词漏条件、未命中出骨架、不绕过引擎、常见歧义 | translate.py 实跑通过 |
| paper-trading-simulator | 1.1.0 | 模拟盘/纸上交易/T+1 | T+1 可卖量、整手拒单、FIFO 成本、估值近似 | paper.py 实跑通过+新校验 |
| data-audit-verifier | 2.1.0 | 核查/数字准确吗/来源 | 全量不抽样、同尺寸哈希、占位值、双源不一致 | audit_template.py 加 CLI，实跑通过 |
| investment-data-dossier | 2.1.0 | 底稿/补数据/估值分位/股东户数 | 负 PE 分位、ETF 单位、股东户数双源差异、两融覆盖 | 无脚本；结构/引用通过 |
| storage-audit-cleanup | 2.1.0 | 清理/瘦身/重复文件/占用 | 个人目录只读、gzip 哈希核验、不碰结论数据、≤10 文件/批 | 内置 scan_storage.py 实跑通过 |
| strategy-consolidator | 2.1.0 | 策略整合/精简/执行清单 | 两两判断给依据、保留不适用、新人语言、铁律非建议 | 无脚本；模板/引用通过 |
| strategy-research-extractor | 2.1.0 | 策略检索/综述/规则提取 | 指标键存在性、cross_up、不可回测标注、状态机标注 | 无脚本；schema/引用通过 |

## 五、仍需关注的限制

1. 触发测试是静态代理（IDF n-gram 重叠），不是真实大模型触发；剩余 2 条负向误判（“写一段产品介绍文案”→“compliance-output-guard”、“筛选 PE<20 且 ROE>15”→“multi-factor-scoring”）是代理无法区分语义所致。
2. 新装/更新 Skill 需刷新会话或重启 WorkBuddy 后才进入自动触发列表。
3. 行情/净值脚本联网测试依赖腾讯/东财接口可用性，接口改版或限流会退化（已有失败退出与“待核实”）。
4. intraday-t-backtest 依赖项目 `backtest/` 与分钟数据，包内不能独立运行；示例仅 000001 单标的，不可泛化。
5. 4 个流程型 Skill（etf-backtest-suite、investment-data-dossier、strategy-consolidator、strategy-research-extractor）无自带脚本，只做结构/引用/资产校验。
6. 估值分位季度采样近似、两融覆盖率低、股东户数双源约 13% 不一致等数据口径限制仍存在（已在各 Skill 的 Gotchas 披露）。
7. 合规扫描为规则词表，识别不了隐含诱导；免责声明只降级为 review，不构成法律意见。
8. 25 条 description 合计约 6.2k 字符，若宿主技能列表预算紧张仍可能被截断。

## 六、产物与复现

- 优化后包：`skill-package/`；分发包：`skill-package/dist/`（25 个 zip）
- 新增：`skill-package/_shared/execution-contract.md`、`skill-package/storage-audit-cleanup/scripts/scan_storage.py`
- 测试/优化脚本：`eval/run_skill_checks.py`、`eval/run_happy_tests.py`、`eval/trigger_proxy_tests.py`、`eval/apply_skill_optimization.py`、`eval/make_optimization_report.py`
- 测试记录：`eval/skill_eval_report.json`、`eval/skill_happy_report.json`、`eval/trigger_proxy_report.json`
- 报告：`Skill包_全网评估与优化报告.html`；说明：`Skill包_v1.1_优化说明.md`
- 安装位置：`C:\Users\Administrator\.workbuddy\skills\`（25 个 SKILL.md 与包内 MD5 一致）

# A股投研 Skill 包（v1.1）

面向 A 股 / ETF 投研场景的 WorkBuddy Skill 合集：25 个用户级 Skill + 3 份共享契约，
以及配套的自测脚本与评估报告。

## 目录

| 路径 | 说明 |
| --- | --- |
| `skill-package/` | 25 个 Skill 源码、共享层 `_shared/`、打包脚本 `scripts/package_skill.py` |
| `skill-package/dist/` | 25 个可直接解压安装的 `.zip` |
| `eval/` | 触发代理测试、边界回归、happy-path 回归、报告生成脚本与 JSON 结果 |
| `docs/` | 优化说明、全网评估与优化报告、Skill 包 README |

## 内容

- 回测类：`a-share-backtest-engine`、`etf-backtest-suite`、`intraday-t-backtest`、`nl-strategy-to-backtest`
- 选股与打分类：`nl-stock-screener`、`multi-factor-scoring`、`etf-comparison-screen`
- 组合与执行类：`portfolio-health-check`、`portfolio-optimizer`、`execution-algo-planner`、`paper-trading-simulator`
- 行情与技术面：`market-quote-snapshot`、`etf-nav-premium`、`multi-timeframe-technicals`
- 归因与整合：`event-attribution`、`strategy-attribution`、`strategy-consolidator`、`strategy-research-extractor`
- 公告与简报：`announcement-financial-digest`、`announcement-event-risk`、`daily-research-brief`、`investment-data-dossier`
- 质量与合规：`compliance-output-guard`、`data-audit-verifier`、`storage-audit-cleanup`

## 自测

```bash
python eval/run_skill_checks.py      # 边界输入回归
python eval/run_happy_tests.py       # happy-path + 重复运行一致性
python eval/trigger_proxy_tests.py   # 触发描述静态代理测试
python eval/make_optimization_report.py
python eval/package_release.py      # 重建可推送仓库与发布压缩包
python eval/make_manifest.py        # 生成文件清单与 SHA-256 校验记录
python eval/upload_via_api.py --repo <owner>/<repo> --dry-run  # 预览 GitHub API 上传
python eval/upload_via_api.py --repo <owner>/<repo> --dry-run  # 预览 GitHub API 上传
```

所有脚本仅依赖 Python 标准库（3.10+）。

## 安装

1. 解压 `skill-package/dist/<skill>.zip` 到 `~/.workbuddy/skills/<skill>/`；
2. 同时复制 `skill-package/_shared/` 到 `~/.workbuddy/skills/_shared/`；
3. 重启 WorkBuddy 后触发测试。

## 声明

本仓库内容为研究工具与流程模板，不构成投资建议，不含买卖指令、目标价或仓位建议。

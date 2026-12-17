# TASKS — 待办清单

## 用户本人操作

- [ ] 到 GitHub Settings → Developer settings → Personal access tokens 撤销本轮 fine-grained PAT
- [ ] 删除本地令牌文件 `D:/Software/gh_token.txt`
- [ ] 完全重启 WorkBuddy，使新装/更新的 Skill 可被真实触发
- [ ] 核对 `self-growing-kb` 的 9 条种子规则，批准或删除候选
- [ ] 在 GitHub 网页创建 `.github/workflows/` 文件（或给令牌补 `Workflows: write`）
- [ ] 在 GitHub 网页一次性创建 GitHub App（若采用方案 B）

## 可继续验证

- [ ] 刷新后用真实对话复测 2 条负向触发误判
- [ ] 观察 2 个已改 ACTIVE 任务下一次运行的 `self-growing-kb` 与 `wecom-push` 实际效果
- [ ] 若需要，把 `wecom-push` webhook 通过环境变量配置并验证 `cookie_alert` 去重

## 暂不做（按环境/设计）

- 其余 PAUSED 任务挂载 Skill 协作段
- P2 净值探测封装（强依赖雪球 Cookie + 服务器 TAT）
- 重因子检验脚本去硬编码化（依赖 numpy/pandas 环境）

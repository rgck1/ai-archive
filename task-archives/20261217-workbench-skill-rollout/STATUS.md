# STATUS — 当前状态与关键决策

## 已完成

| 项 | 状态 | 说明 |
|---|---|---|
| 7 个新 Skill 封装与安装 | 完成 | 用户级 `~/.workbuddy/skills/`，含脚本与自检 |
| 工作区变更上传 GitHub | 完成 | `handoff/skill-kit-v1.1/docs/` 手册+备份、`eval/push_and_verify.py` |
| 2 个 ACTIVE 自动化任务追加 Skill 协作段 | 完成 | 原文保留，可回退（备份文件含原文） |
| 落地实施手册 | 完成 | 8 个优先项 + 指标 + 风险限制 |
| 令牌安全 | 完成 | 仅从 stdin 读入内存；交付物扫描无泄漏 |

## 关键决策

1. **不直接改 `skills_json`**：当前自动化工具未暴露该字段，改用 prompt 末尾追加协作段作为等效落地。
2. **只改 ACTIVE 任务**：3 个 PAUSED 任务不动，避免无效改动。
3. **不碰实盘/不改定时脚本**：追加段明确「不下单、不部署、不改原命令路径与判定口径」。
4. **规则库坚持人工批准**：`self-growing-kb` 只产出候选，不自行 `apply --approve`。
5. **凭据不落盘**：上传脚本只从 stdin 读取令牌，交付物与归档包均不含令牌。

## 未完成 / 待用户处理

1. 撤销本轮使用的 fine-grained PAT，并删除 `D:/Software/gh_token.txt`。
2. 刷新/重启 WorkBuddy 会话，使新 Skill 按 description 真实触发。
3. `.github/workflows/` 文件本体需网页创建或补 `Workflows: write` 权限。
4. GitHub App 需网页一次性创建（脚本与 JWT 已验证）。
5. 规则库 9 条种子规则需用户首次核对。
6. 2 条负向触发误判需刷新后真实对话复测。

## 已知限制

- 当前环境 5 个自动化任务（2 ACTIVE / 3 PAUSED），与手册中 27 任务快照（`C:\Users\RG` 机器）不同。
- 重因子检验脚本依赖 numpy/pandas 且原路径硬编码，本地仅保证零依赖 `gate_check.py` 可跑。

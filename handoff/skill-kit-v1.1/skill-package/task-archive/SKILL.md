---
name: task-archive
version: "1.0.0"
display_name: 任务归档打包
description: 当用户要求把一次任务的上下文、状态、产出打包成可跨会话/跨机器恢复的归档包，准备推送到 GitHub 交接，或说“归档这次任务”“打包交接给下一台”“生成恢复清单”“把任务存档”时使用；配合 task-resume 在另一台机器恢复。本 Skill 生成四件套（CONTEXT/STATUS/TASKS/RECOVER）+ MANIFEST.json（逐文件 sha256），输出 ALL_MATCH_READY。不适用于：从归档恢复任务（用 task-resume）、推送文件到 GitHub（用 github-token-push）、日常记忆写入（用工作区 memory）。 即使未提“归档”二字，只要用户描述的是把当前任务完整打包以便换机器/换会话续接也应加载。
agent_created: true
---

# 任务归档打包（task-archive）

## Purpose

把一次任务的完整上下文固化为「四件套 + 清单」的标准归档包：换会话、换机器时无需重读全部历史，只需 `task-resume` 拉取后逐文件 SHA-256 校验即可恢复（ALL_MATCH）。

## 适用场景

- 任务告一段落，需要跨会话/跨机器续接
- 要把任务交接给另一台机器或另一个 Agent（A/B 协作）
- 需要生成可校验的任务交接包，避免“重读全部会话”

## 触发条件

- “归档这次任务 / 打包交接 / 生成恢复清单 / 把任务存档”
- “我要换机器继续 / 下一台怎么接手 / 做个 handoff 包”

## 输入参数

- **bundle_dir**（位置参数，必填）：归档包目录
- `--task-id`：任务 ID（默认取目录名）
- `--title`：任务标题
- `--workspace`：源工作区路径
- `--repo`（默认 `rgck1/ai-archive`）、`--branch`（默认 `main`）

## 输出格式

1. 四件套文档：`CONTEXT.md`（背景）、`STATUS.md`（当前状态）、`TASKS.md`（待办）、`RECOVER.md`（恢复命令）——模板在 `assets/`
2. `MANIFEST.json`：schema `workbuddy-task-archive/1`，含逐文件 `path/sha256/bytes`、`file_count`、`total_bytes`、`raw_base`
3. 控制台：`任务ID / 文件数 / 总字节 / raw 基址 / ALL_MATCH_READY = True`
4. 退出码：0 成功；非 0 目录不存在等错误（stderr 说明原因）

## 执行逻辑

1. 按 `assets/` 四个模板填写四件套：CONTEXT 写背景与目标，STATUS 写已完成/未完成与关键决策，TASKS 写可执行的待办清单，RECOVER 写恢复命令（拉取命令 + 校验）。
2. 运行 `scripts/pack_task.py <bundle_dir> --task-id ... --title ... --workspace ...`，生成 MANIFEST.json。
3. 若目录已有 MANIFEST.json，脚本保留任务元信息（task_id/title/created_at/source_workspace），只刷新文件清单。
4. 校验：脚本遍历目录（跳过点目录与 MANIFEST.json 自身），逐文件 sha256；输出 ALL_MATCH_READY=True 表示可推送。
5. 推送到 GitHub 用 `github-token-push`（归档包放 `task-archives/<task-id>/`）；恢复用 `task-resume`。

## 常见陷阱（Gotchas）

1. 四件套必须写“可恢复的信息”：路径、命令、关键决策、未完成项；不要把“我记得上次……”这类隐含上下文留在会话里。
2. MANIFEST 的 sha256 是对打包目录内的文件算的；打包后任何文件变动都要重跑 pack_task.py，否则恢复时校验失败。
3. 凭据、token、手机号等敏感信息不得写入归档包（会推送到 GitHub）；按 `self-growing-kb` 的隐私红线处理。
4. `--repo`/`--branch` 决定 raw 基址，恢复端必须与之一致。
5. 脚本会跳过隐藏目录（`.` 开头），如需归档隐藏配置请显式改名或另存。

## 失败与降级

- 目录不存在 → 退出并打印“ERROR: 归档包目录不存在: <路径>”。
- 已有 MANIFEST 且 JSON 损坏 → 脚本忽略旧内容重建，不静默失败。
- 恢复端 raw.githubusercontent.com 被拦截 → 由 task-resume 自动回退到 Contents API（公开读无需令牌）。

## 交付前自检

1. `python scripts/pack_task.py --help` 正常。
2. 用最小样例目录打包 → MANIFEST file_count/bytes 与实际一致、输出 ALL_MATCH_READY=True。
3. 四件套齐全且 RECOVER 命令可直接复制。
4. 归档包内无 token/凭据（grep 检查）。
5. 二次运行不丢任务元信息。

## 引用

- 恢复 Skill：`../task-resume/SKILL.md`
- 推送 Skill：`../github-token-push/SKILL.md`
- 模板：`assets/CONTEXT_TEMPLATE.md` 等

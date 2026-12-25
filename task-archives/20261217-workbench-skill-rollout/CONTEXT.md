# CONTEXT — 背景与目标

## 任务背景

本任务围绕「投资工作台效率提升」展开，产出了 7 个用户级 Skill 并落地了其中 2 个 ACTIVE 自动化任务的协作段：

- 新建 Skill：`github-token-push`、`task-archive`、`task-resume`、`self-growing-kb`、`ima-research`、`factor-validation`、`wecom-push`
- 落地改动：为当前环境 2 个 ACTIVE 定时任务在 prompt 末尾追加【Skill 协作】段（原命令/路径未动，仅增强规则记录与告警通知）
- 产物上传：`handoff/skill-kit-v1.1/` 下 119 个文件、实施手册、改动备份与校验脚本均已推送至 `rgck1/ai-archive@main`

## 本归档包目标

做一次真实的「task-archive → 上传 → task-resume」交接演练：

1. 用 `task-archive` 把本次任务上下文固化为四件套 + MANIFEST.json
2. 推送到 `rgck1/ai-archive` 的 `task-archives/20261217-workbench-skill-rollout/`
3. 在全新空目录用 `task-resume` 拉取并逐文件校验，期望 `ALL_MATCH = True`

## 关键路径

- 工作区：`D:/新建文件夹/2026-12-02-21-55-42`
- 实施手册：`投资工作台Skill落地实施手册.html`
- 改动备份：`落地改动备份_自动化任务_20261217.md`
- 上传校验脚本：`eval/push_and_verify.py`
- 用户级 Skill 目录：`C:/Users/Administrator/.workbuddy/skills/`

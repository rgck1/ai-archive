---
name: task-resume
version: "1.0.0"
display_name: 任务恢复
description: 当用户要求从 GitHub 任务归档包恢复上下文、换机器/换会话续接任务、说“继续上次的任务”“把归档包拉下来”“校验一下归档文件是否完整”“从交接包恢复”时使用；与 task-archive 配套，按 MANIFEST 逐文件 SHA-256 校验，全部一致才输出 ALL_MATCH。不适用于：打包归档（用 task-archive）、推送文件到 GitHub（用 github-token-push）、读取普通知识库（用 ima/资料库）。 即使未提“恢复”二字，只要用户描述的是从已归档的交接包继续工作或核对归档完整性也应加载。
agent_created: true
---

# 任务恢复（task-resume）

## Purpose

从 GitHub 公开仓库拉取 `task-archive` 生成的归档包，按 MANIFEST 逐文件校验 SHA-256；全部一致才输出 `ALL_MATCH = True`，把“重读全部会话”变成“读四件套 + 校验恢复”。

## 适用场景

- 换机器/换会话接续一个已归档的任务
- 校验归档包在传输中是否损坏
- A/B 协作里 B 端接手 A 端交接的任务

## 触发条件

- “继续上次的任务 / 从归档恢复 / 拉下交接包 / 校验归档完整性”
- “另一台机器怎么接 / ALL_MATCH 是什么意思”

## 输入参数

`python scripts/fetch_task.py <raw_base或URL> <target_dir> [--repo owner/repo] [--bundle path] [--branch main]`

- 位置 1：raw 基址（如 `https://raw.githubusercontent.com/rgck1/ai-archive/main/task-archives/<task-id>`）或仓库文件 URL
- 位置 2：本机目标目录
- `--repo` / `--bundle` / `--branch`：raw 域名被拦截时的 API 回退参数（公开读，无需令牌）

## 输出格式

1. 目标目录写入四件套 + 清单文件（与归档包一致）
2. 逐文件校验：`OK <path>` 或 `MISMATCH <path>`
3. 汇总：`ALL_MATCH = True`（全部一致）/ 否则列出不一致文件
4. 退出：参数不足打印用法；校验失败非 0

## 执行逻辑

1. 下载 `raw_base/MANIFEST.json`（raw 失败自动回退 Contents API）。
2. 按清单逐个下载文件到 target_dir；每个文件计算 sha256 与清单比对。
3. 全部一致输出 ALL_MATCH = True；否则逐项列出 MISMATCH，不静默通过。
4. 校验通过后读四件套：CONTEXT（背景）→ STATUS（状态）→ TASKS（待办）→ RECOVER（恢复命令），据此续接，不重读全部历史。

## 常见陷阱（Gotchas）

1. raw.githubusercontent.com 在某些网络下不可达；脚本已内置 API 回退（公开读无需令牌），不必手动换源。
2. 目标目录若已有同名文件会被覆盖；建议恢复到空目录，避免混入旧文件导致校验误判。
3. ALL_MATCH=False 时不要继续任务——文件已损坏或被篡改，先重新拉取或核对 MANIFEST 来源。
4. 归档包可能含历史敏感信息；恢复后按需脱敏，不要再推送含凭据的版本。
5. `--repo`/`--branch` 必须与归档时一致，否则取到错误版本。

## 失败与降级

- raw 下载失败 → 自动回退 `api.github.com` 公开 Contents API（base64）。
- 单文件校验不一致 → 记录 MISMATCH，汇总 ALL_MATCH=False，退出非 0。
- 网络均不可达 → 打印最后一次错误原因，不使用本地缓存冒充成功。

## 交付前自检

1. 参数不足时打印用法而非静默退出。
2. 用一个真实归档包（如 `task-archives/20261123-task-archive-resume`）恢复到临时目录，应 ALL_MATCH=True。
3. 故意改动一个文件后再校验，应报 MISMATCH。
4. 恢复后四件套齐全、RECOVER 命令可读。

## 引用

- 打包 Skill：`../task-archive/SKILL.md`
- 参考归档：`task-archives/20261123-task-archive-resume`

---
name: github-token-push
version: "1.0.0"
display_name: GitHub 令牌推送
description: 当用户要求把本地文件/目录推送到 GitHub 仓库、配置 GitHub Actions 自动同步、用 GITHUB_TOKEN 或 GitHub App 安装令牌代替个人 PAT、排查 GitHub 推送 403/401、生成 workflow 文件或申请免费合规的 GitHub 写入凭据时使用；用户说“传到 GitHub”“同步到仓库”“建个自动推送 workflow”“GitHub 没权限怎么办”“PAT 额度/过期”时也应加载。本 Skill 自动探测环境选择三种方式之一，凭证只从环境变量读、绝不落盘。不适用于：从 GitHub 读取/检索文件内容（用 GitHub 连接器）、把本地文档传到知识库（用 ima/资料库）、发布为在线应用链接（用发布为应用）、生成投研报告正文（用对应投研 Skill）。 即使未提“令牌、token、PAT、凭证”等关键词，只要用户描述的是把本地产物推送到 GitHub 或配置免密自动同步也应加载。
agent_created: true
---

# GitHub 令牌推送（github-token-push）

## Purpose

把「把本地目录/文件可靠地推送到 GitHub 仓库」固化为一套自动选择合规凭据的可复用流程。统一封装两种官方免费写入方式（Actions 内置 `GITHUB_TOKEN`、GitHub App 安装令牌），并保留 PAT 作为兼容回退；自动探测环境、自动选择方式、结构化输出结果、显式处理失败与条件不明确。

**安全红线**：任何令牌（PAT / App 私钥 / installation token）只从环境变量读取，仅存在于进程内存；**绝不写入脚本、结果 JSON、仓库、知识库或任何交付文件**。结果 JSON 不含任何凭据。

## 适用场景

- 把本地目录（如交付包、报告、Skill 源码）同步到某个 GitHub 仓库指定前缀
- 配置 GitHub Actions 自动同步工作流（无需长期 PAT）
- 用 GitHub App 安装令牌承接自动化写入（独立配额、自动轮换）
- 排查推送失败：`401 Bad credentials`、`403 Resource not accessible`、令牌过期、权限不足
- 生成/校验 workflow 文件模板

## 触发条件（自动调用判定）

满足任一条件即应加载本 Skill，无需用户显式指定方式：

1. 用户要**写入/推送/同步/上传**本地内容到 GitHub 仓库
2. 用户要**配置 GitHub 自动同步 / workflow / Actions**
3. 用户提到 GitHub 认证：`GITHUB_TOKEN`、`PAT`、`GitHub App`、` installation token`、`令牌`、`凭证`、`403/401`
4. 用户问「怎么免密推 GitHub」「token 免费额度」「怎么撤销令牌」

## 输入参数

统一入口：`scripts/github_push.py`

| 参数 | 必填 | 说明 |
|---|---|---|
| `--repo` | 是 | `owner/repo`，如 `rgck1/ai-archive` |
| `--source` | 是 | 本地源目录（若为 git 仓库按 `git ls-files` 枚举，否则递归遍历并忽略 `__pycache__`/`.pyc`） |
| `--prefix` | 否 | 仓库内目标前缀，如 `handoff/skill-kit-v1.1` |
| `--branch` | 否 | 默认 `main` |
| `--mode` | 否 | `auto`（默认）/`token`/`app`/`pat` |
| `--limit` | 否 | 只处理前 N 个文件，冒烟测试用 |
| `--dry-run` | 否 | 只规划不写入 |
| `--force` | 否 | 忽略本地 sha 比较强制 PUT |
| `--out` | 否 | 结果 JSON 路径（**不含令牌**） |

环境变量（自动探测用，按可用性优先级）：
- 方式 A：`GITHUB_ACTIONS=true` + `GITHUB_TOKEN`（Actions 内置，自动注入）
- 方式 B：`GH_APP_ID` + `GH_APP_KEY`（PEM 文件路径）或 `GH_APP_KEY_PEM`（PEM 文本）；可选 `GH_INSTALL_ID` 跳过安装 ID 查询
- 方式 C：`GH_TOKEN`（PAT，需 `Contents: read and write`）

## 输出格式

1. **控制台进度**：`模式=X（原因） 凭据=Y 目标=repo:branch` → 每 20 文件一行进度 → 汇总行
2. **结果 JSON**（`--out`）：
   - `mode` / `token_source` / `mode_reason`：实际采用的方式与原因
   - `files_total` / `created` / `updated` / `unchanged` / `failed` / `bytes_written`
   - `rate_limit_remaining`：`/rate_limit` 响应头读取的剩余额度（不额外计费核心额度）
   - `warnings`：权限提示、令牌过期提醒、多凭证选择说明
   - `files[]`：每个文件 `{path, action, bytes, url}`（url 为 blob 链接）
   - `tree_url`：目录入口链接
3. **退出码**（遵循 `../_shared/execution-contract.md`）：
   - `0` 成功（可含 unchanged）
   - `1` 运行/网络错误、部分或全部文件失败
   - `2` 参数/凭证错误（缺必需参数、凭证缺失、repo 格式错）

## 两种方式的执行逻辑

### 自动选择（mode=auto）

按优先级探测：`token`（在 Actions 内且有内置令牌） > `app`（有 App 凭证） > `pat`（有 `GH_TOKEN`）。
- 多个凭证并存时按优先级选择，并在 `warnings` 打印说明；用户可用 `--mode` 强制指定。
- 无任何凭证时**退出码 2**，stderr 列出三种可行配置与 `--mode` 用法，不静默失败。

### 方式 A：GITHUB_TOKEN 工作流

- 运行位置：GitHub Actions runner（ubuntu-latest）
- 凭据：`secrets.GITHUB_TOKEN`，由 Actions 自动注入，无需注册、无需落盘
- 额度：1,000 请求/小时/仓库；24h 或 job 结束失效
- 前置：仓库 Settings → Actions → Workflow permissions 设为 **Read and write**（否则 `contents: write` 无效，push 403）
- 模板：`references/workflow_github_token.yml`（含校验文件数、生成 SHA256SUMS、bot 身份提交、输出额度）
- 注意：GITHUB_TOKEN 推送**不会触发新的 workflow**，防递归；需串联下一步时用方式 B

### 方式 B：GitHub App 安装令牌

- 本机逻辑：`scripts/github_push.py --mode app` 用 App 私钥经本机 `openssl` 做 RS256 签名（**零新增 Python 依赖**），先签 JWT → 查安装 ID（`GET /repos/{owner}/{repo}/installation`）→ 换 installation token（`POST /app/installations/{id}/access_tokens`）
- Actions 逻辑：`references/workflow_github_app.yml` 用官方 `actions/create-github-app-token@v3`，需仓库 Variables `APP_CLIENT_ID`、Secrets `APP_PRIVATE_KEY`
- 额度：5,000 请求/小时起（可扩至 12,500），1 小时自动轮换，与个人 PAT 完全隔离
- 私钥绝不落盘到交付目录；本机版从 `GH_APP_KEY`/`GH_APP_KEY_PEM` 读取，内联 PEM 用临时文件签名后立即删除

### 通用上传循环（三种方式共用）

每个文件：`GET /contents/<path>` 取远端 sha → 计算本地 git blob SHA-1（`sha1("blob <len>\0"+data)`，与 GitHub 一致，已实测）→ 相同则 `unchanged` 跳过写入 → 不同则 `PUT`（带 sha 覆盖更新，base64 content）→ 记录 blob 链接。429/5xx 退避重试 ≤2 次。

## 工作流

1. **判意图**：确认是「推送/同步到 GitHub」还是「读取 GitHub」；后者不在本 Skill 范围。
2. **探环境**：运行 `github_push.py --dry-run` 看自动探测结果与方式；如需指定加 `--mode`。
3. **先决条件检查**：缺凭证 → 按提示配置环境变量；写 `.github/workflows/` 需确认令牌含 Workflows 权限（见陷阱）。
4. **冒烟**：`--limit 1` 单文件验证，确认输出 `created/unchanged` 与目标路径正确。
5. **全量**：去掉 `--limit` 运行，必要时 `--out` 保存结果 JSON。
6. **核对**：逐文件校验字节数/链接；如用 PAT，完成后提醒用户到 GitHub 撤销令牌。

## 常见陷阱（Gotchas）

1. `.github/workflows/` 路径是 GitHub 特殊保护：即使 PAT 有 admin/Contents 写权限，写入该路径仍返回 `403 Resource not accessible by personal access token`，需要单独授予 **Workflows: write** 权限（fine-grained token 的 Repository permissions → Workflows）。普通路径（如 `handoff/`）可写（已实测 201）。本 Skill 遇到此 403 会给出明确指引，不静默跳过。
2. SHA 必须按 git blob 规则计算，直接用文件内容的 sha256/sha1 会与 GitHub 的 `sha` 不符，导致每次都误判为需更新、写入抖动。
3. `GITHUB_TOKEN` 推送不触发新 workflow，串行自动化需改用 App 令牌。
4. 细粒度 PAT 的 Contents 权限默认为只读，需手动改为 Read and write，否则所有 PUT 403。
5. classic PAT 的 `ghp_` 令牌 scope=repo 权限过大，且易过期；优先 fine-grained 或 App。
6. 令牌一旦进入对话/文件即视为泄露，应立即在 GitHub Settings → Developer settings 撤销。
7. `--dry-run` 仍需有效令牌做仓库可访问性校验（GET /repos），不是完全离线。

## 失败与降级

- `401 Bad credentials`：令牌失效/撤销 → 退出 1，提示重新生成并改 Contents 为 Read and write。
- `403` 普通路径：权限不足 → 退出 1，提示补 Contents: write；`.github/workflows/` 路径单独提示 Workflows 权限。
- `404`：仓库不存在或无访问权 → 退出 1，核对 owner/repo 与令牌归属。
- `429/5xx`：退避重试 ≤2 次，仍失败记入 `failed` 并在 warnings 说明。
- 网络不可达（`api.github.com` 超时）：退出 1，提示检查代理；本机 `github.com` 的 git push 可能不通，但 `api.github.com` 通常可达，优先走 API。
- 条件不明确（多凭证/无凭证）：多凭证按优先级自动选并告警；无凭证退出 2 并列出配置方法，不猜测。
- 缺失值：额度头取不到写 `?`，不填 0；失败文件逐条列出，不用空结果冒充成功。

## 交付前自检

1. `python scripts/github_push.py --help` 正常显示参数。
2. 无凭证运行返回退出码 2，且列出三种配置方法。
3. `--dry-run` 能打印探测方式与规划路径。
4. `--limit 1 --mode pat` 冒烟：输出 created 或 unchanged，目标路径正确。
5. 结果 JSON 无令牌字段（`grep` 确认无 `ghp_`/`github_pat_`）。
6. 重复运行同一目录：第二次应全部 `unchanged`（SHA 判定稳定）。

## 引用

- 执行契约：`../_shared/execution-contract.md`
- workflow 模板：`references/workflow_github_token.yml`、`references/workflow_github_app.yml`
- 申请/撤销令牌手册：`references/PLAYBOOK.md`

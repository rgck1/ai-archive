# GitHub 写入凭据申请与撤销手册

两种官方免费合规方式（推荐顺序：A → B），以及兼容回退 PAT。凭证只从环境变量读取，绝不写入脚本、仓库或知识库。

## 方式 A：Actions 内置 GITHUB_TOKEN（最快，零注册）

适用：仓库内的自动同步。额度 1,000 请求/小时/仓库，24h 失效。

1. 打开 `https://github.com/rgck1/ai-archive/settings/actions`，把 Workflow permissions 设为 **Read and write**（否则 `contents: write` 无效）。
2. 网页进仓库 → Add file → 建 `.github/workflows/sync_skill_kit.yml`，粘贴 `references/workflow_github_token.yml` 全文。
   - 注意：`.github/workflows/` 路径受 GitHub 保护，用 PAT 经 API 写入会 403，需单独授予 Workflows 权限；网页创建不受此限。
3. 到 Actions 页手动 Run workflow；日志应显示文件数与 `剩余 ~999/1000`。
4. 验证：`SHA256SUMS.txt` 出现在目标目录。
5. 限制：GITHUB_TOKEN 推送不触发新 workflow（防递归）；要串联后续步骤用方式 B。

## 方式 B：GitHub App 安装令牌（独立配额，给自动化复用）

适用：多个自动化任务共享写入、需要跨仓库、需独立配额。额度 5,000/小时起，1 小时自动轮换。

1. 打开 `https://github.com/settings/apps/new`：
   - App name：`skill-kit-sync`（唯一即可）
   - Homepage URL：`https://github.com/rgck1/ai-archive`
   - Webhook：**取消 Active**
   - Repository permissions → **Contents: Read and write**（写已含读）；其余保持默认
   - Who can access：**Only this account**
2. 创建后记录 **Client ID**；点 Generate a private key 下载 `.pem`。
   - 私钥保存安全，建议 `D:\Software\secrets\skill-kit-sync.pem`，**不要放进仓库/知识库/交付目录**。
3. Install App → 只勾选 `ai-archive`。
4. 仓库配置：
   - Settings → Secrets and variables → Actions → Variables 新建 `APP_CLIENT_ID` = Client ID
   - Secrets 新建 `APP_PRIVATE_KEY` = PEM 全文（含 `-----BEGIN...END-----` 行）
5. 网页建 `.github/workflows/sync_with_app.yml`，粘贴 `references/workflow_github_app.yml` 全文。
6. 本机换令牌（零新增依赖，用已有 openssl）：
   ```bash
   export GH_APP_ID="你的AppID"
   export GH_APP_KEY="/安全路径/private-key.pem"   # 或 GH_APP_KEY_PEM 放 PEM 文本
   python scripts/github_push.py --repo rgck1/ai-archive --source <目录> --prefix <前缀> --mode app --limit 1
   ```

## 方式 C：PAT 兼容回退（临时/一次性）

适用：一次性推送、本机脚本。优先 fine-grained token。

1. 打开 `https://github.com/settings/personal-access-tokens/new`：
   - Token name：`skill-kit-push`；Expiration：30 天
   - Resource owner：`rgck1`；Repository access：Only select repositories → `ai-archive`
   - Permissions → Contents：**Read and write**
2. 生成后复制明文（刷新后无法再看）。
3. 使用：
   ```bash
   export GH_TOKEN="你的PAT"
   python scripts/github_push.py --repo rgck1/ai-archive --source <目录> --prefix <前缀> --mode pat --limit 1
   # 冒烟通过后去掉 --limit 1 跑全量
   ```
4. 完成后立刻到 `https://github.com/settings/personal-access-tokens` 撤销该 token，并执行 `unset GH_TOKEN`。

## 权限诊断速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `401 Bad credentials` | 令牌过期/撤销 | 重新生成，classic 与 fine-grained 都可能过期 |
| `403` + `Resource not accessible by personal access token`（普通路径） | Contents 权限只读 | PAT 页面把 Contents 改为 Read and write |
| `403`（`.github/workflows/` 路径） | workflow 路径特殊保护 | 网页创建 workflow，或给令牌加 Workflows: write，或改用 App/Actions |
| `PUT` 显示 push 权限但仍 403 | 细粒度令牌权限未设为写 | 核对 Repository permissions，不是 /repos 返回的 push 字段 |
| 额度很快耗尽 | 与个人 PAT/MCP 共享用户池 | 改用方式 A/B 的独立配额 |

## 安全清单

- [ ] 令牌从未写入脚本、JSON、仓库、知识库或对话交付文件
- [ ] 用完的 PAT 已撤销
- [ ] App 私钥存于安全路径且不在交付目录
- [ ] 结果 JSON 经检查无 `ghp_` / `github_pat_` 字样
- [ ] 线上工作台/生产仓库的写入已获明确批准

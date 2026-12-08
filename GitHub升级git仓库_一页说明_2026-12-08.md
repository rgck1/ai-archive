# GitHub 升级为 git 仓库：一页说明（2026-12-08）

## 一句话结论

本机 `ai-archive` 目录确认为唯一真相源，其余三者降级为工具层。GitHub 从逐文件脚本推送升级为真正的 git 仓库，首个提交 `f981ed7` 已上线，本地与远端 216 个文件完全一致，工作区干净。

## 一、升级了什么

| 维度 | 升级前 | 升级后 |
|---|---|---|
| 同步方式 | `sync_ai_archive_auto.py` 逐文件 API SHA 推送 | `git add` 加 `git commit` 加 `git push` |
| 版本历史 | 无，改错无法回滚 | 完整提交历史，任意版本可回退 |
| 删除文件 | 不支持，只增不删，孤儿文件永久堆积 | 删除能同步到远端 |
| 发现分叉 | `--verify` 只查本地到远端，给假绿灯 | `git status` 直接显示双向差异 |
| 真相源 | 四个容器职责重叠，定位模糊 | 本机目录唯一，其余为工具层 |

四层分工：本机是账本，GitHub 是账本的存档，ima 负责检索摄入，WorkBuddy 资料库负责协作展示。

## 二、排查过程：四个坑与根因解法

| 现象 | 根本原因 | 解决动作 |
|---|---|---|
| 接入 git 后 `status` 报 219 个文件全部删除 | `git clone --no-checkout` 生成的 index 为空，git 误把工作区文件判为丢失 | 执行 `git add -A` 重建索引，变更降回预期的 6 项，确认零误删 |
| 首次 push 报 `502 CONNECT tunnel failed` | 环境变量 `HTTPS_PROXY` 干扰 git 隧道；清除代理后直连 `github.com:443` 又超时 | 保留默认代理通道，改用 URL 内嵌凭据推送 |
| Bearer 方式推送报 `invalid credentials` | classic PAT 在 Git HTTPS 通道不认 Bearer 头，只接受 URL 内嵌的基本认证 | 改用 `https://用户名:token@github.com/...` 格式，API 测试仍用 Bearer |
| 推送成功后仍显示 `ahead 1` | 用显式 URL 推送不会更新本地的远端追踪引用 | `git update-ref refs/remotes/origin/main HEAD` 校准 |

## 三、数据核验结果

- 提交号：`f981ed7`，说明为「确立本机为唯一真相源，GitHub 升级为 git 仓库并清理 5 个孤儿文件」。
- 远端 216 个文件，本地 216 个文件，双向差异均为 0。
- 5 个孤儿文件已从远端移除，事前完整备份至 `D:/我的工作台/02.输出区/孤儿文件备份_2026-12-08/`。
- 新增 `.gitignore` 与 `主力库架构决定_2026-12-08.md`，均已推送。
- `git status -sb` 输出 `## main...origin/main`，无待提交、无领先落后。

## 四、安全处理

- 令牌仅通过临时环境变量或一次性 URL 传入，未写入 `.git/config`，推送后已核验配置干净。
- 全库扫描确认没有明文 GitHub 令牌。
- 旧同步脚本已加入 `.git` 检测保护，误运行会直接拦截，原文件备份为 `.bak`。继续用旧脚本会绕过 git 历史造成分叉，因此停用。

## 五、日常命令

提交改动（三条依次执行）：

```bash
cd "D:/我的工作台/02.输出区/ai-archive"
git add -A
git commit -m "本次改动说明"
git push origin main
```

推送若遇代理报错，用完整版：

```bash
TOKEN=$(python -c "import json;print(json.load(open(r'D:/我的工作台/.github_cred.json',encoding='utf-8'))['token'])")
git -C "D:/我的工作台/02.输出区/ai-archive" push "https://rgck1:$TOKEN@github.com/rgck1/ai-archive.git" main:main
```

查看状态与历史：

```bash
git -C "D:/我的工作台/02.输出区/ai-archive" status -sb
git -C "D:/我的工作台/02.输出区/ai-archive" log --oneline -5
```

## 六、两项已拍板（2026-12-08 确认）

1. 仓库维持 public，保留跨工具 raw 链接读取能力。`about-me.md` 与 `新设备令牌配置流程.md` 在升级前已公开，进入 git 历史后清除难度上升。此风险已明确接受。日后若改 private，跨工具读取将需要令牌。
2. 令牌暂不轮换。当前 classic 令牌 scope 为 repo，权限偏大，文件自述到期日 2026-11-23，实测仍有效。权限偏大与到期未撤销两项风险已明确接受。日后轮换步骤见仓库内 `主力库架构决定_2026-12-08.md` 第五节。

两项决定均已记录，无需后续动作。

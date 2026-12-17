#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build a release archive + a ready-to-push GitHub repo staging directory.

Outputs (under <project>/github_upload/):
  skill-kit/                       git repo with one commit, ready for `git push`
  skill-kit_v1.1.bundle            single-file git bundle (git clone / git pull)
  Skill包_v1.1_完整交付.zip         full archive: skills + eval + reports
  Skill包_v1.1_25个可安装Skill.zip   all 25 installable skill zips in one archive
  README_上传说明.md                how to push / install
  push_to_github.sh                helper that pushes using GITHUB_TOKEN from env

Read-only with respect to the project sources; only writes inside github_upload/.
"""

import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.path.join(ROOT, "github_upload")
REPO = os.path.join(STAGE, "skill-kit")
PKG = os.path.join(ROOT, "skill-package")
EVAL = os.path.join(ROOT, "eval")

REPORT_HTML = os.path.join(ROOT, "Skill包_全网评估与优化报告.html")
REPORT_MD = os.path.join(ROOT, "Skill包_v1.1_优化说明.md")
PKG_README = os.path.join(PKG, "README.md")

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git"}
SKIP_EXT = {".pyc", ".pyo"}


def clean(path):
    if os.path.isdir(path):
        shutil.rmtree(path)


def copy_tree(src, dst):
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(base, src)
        out = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(out, exist_ok=True)
        for name in files:
            if os.path.splitext(name)[1] in SKIP_EXT:
                continue
            shutil.copy2(os.path.join(base, name), os.path.join(out, name))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def add_tree(zf, src, arc_root):
    for base, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        rel = os.path.relpath(base, src)
        for name in sorted(files):
            if os.path.splitext(name)[1] in SKIP_EXT:
                continue
            full = os.path.join(base, name)
            arc = name if rel == "." else os.path.join(arc_root, rel, name)
            arc = arc.replace("\\", "/")
            if arc_root and rel == ".":
                arc = os.path.join(arc_root, name).replace("\\", "/")
            zf.write(full, arc)


def build_stage():
    clean(STAGE)
    os.makedirs(REPO)
    copy_tree(PKG, os.path.join(REPO, "skill-package"))
    copy_tree(EVAL, os.path.join(REPO, "eval"))
    os.makedirs(os.path.join(REPO, "docs"), exist_ok=True)
    shutil.copy2(REPORT_HTML, os.path.join(REPO, "docs", "Skill包_全网评估与优化报告.html"))
    shutil.copy2(REPORT_MD, os.path.join(REPO, "docs", "Skill包_v1.1_优化说明.md"))
    shutil.copy2(PKG_README, os.path.join(REPO, "docs", "Skill包_README_v1.1.md"))

    write(os.path.join(REPO, ".gitignore"), "__pycache__/\n*.pyc\n*.pyo\n.DS_Store\nThumbs.db\n")

    write(os.path.join(REPO, "README.md"), """# A股投研 Skill 包（v1.1）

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
""")

    git = ["git", "-C", REPO]
    env = dict(os.environ, GIT_AUTHOR_NAME="skill-kit", GIT_AUTHOR_EMAIL="skill-kit@localhost",
               GIT_COMMITTER_NAME="skill-kit", GIT_COMMITTER_EMAIL="skill-kit@localhost")
    subprocess.run(git + ["init", "-q", "-b", "main"], check=True, env=env)
    subprocess.run(git + ["add", "-A"], check=True, env=env)
    subprocess.run(git + ["commit", "-q", "-m",
                          "feat: A股投研 Skill 包 v1.1（25 个 Skill、自测脚本与评估报告）"],
                   check=True, env=env)
    subprocess.run(git + ["bundle", "create", os.path.join(STAGE, "skill-kit_v1.1.bundle"), "--all"],
                   check=True, env=env)


def build_zips():
    full = os.path.join(STAGE, "Skill包_v1.1_完整交付.zip")
    with zipfile.ZipFile(full, "w", zipfile.ZIP_DEFLATED) as zf:
        add_tree(zf, PKG, "skill-package")
        add_tree(zf, EVAL, "eval")
        zf.write(REPORT_HTML, "docs/" + os.path.basename(REPORT_HTML))
        zf.write(REPORT_MD, "docs/" + os.path.basename(REPORT_MD))
        zf.write(os.path.join(REPO, "README.md"), "README.md")
        zf.write(os.path.join(REPO, ".gitignore"), ".gitignore")

    dist = os.path.join(PKG, "dist")
    zips = sorted(f for f in os.listdir(dist) if f.endswith(".zip"))
    bundle = os.path.join(STAGE, "Skill包_v1.1_25个可安装Skill.zip")
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in zips:
            zf.write(os.path.join(dist, name), name)
    return full, bundle, len(zips)


def write_notes(full, bundle, n_skill):
    write(os.path.join(STAGE, "push_to_github.sh"), """#!/usr/bin/env bash
# 用法：GITHUB_TOKEN=ghp_xxx ./push_to_github.sh <仓库地址>
# 例：  GITHUB_TOKEN=... ./push_to_github.sh https://github.com/<user>/astock-research-skills.git
set -euo pipefail
REPO_URL="${1:-}"
if [ -z "$REPO_URL" ]; then echo "用法: $0 <仓库地址>" >&2; exit 2; fi
if [ -z "${GITHUB_TOKEN:-}" ]; then echo "请先设置环境变量 GITHUB_TOKEN" >&2; exit 2; fi
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/skill-kit"
git remote remove origin 2>/dev/null || true
git remote add origin "https://x-access-token:${GITHUB_TOKEN}@${REPO_URL#https://}"
git push -u origin main
""".replace("${GITHUB_TOKEN}@", "${GITHUB_TOKEN}@"))

    write(os.path.join(STAGE, "README_上传说明.md"), f"""# GitHub 上传说明（本机未能直连推送）

## 现状

- 本机 `github.com` 直连超时，`git ls-remote` 经代理返回 502；
- 无 `gh` CLI、无 `~/.gitconfig`、无任何 GitHub token/凭据；
- 会话未提供 GitHub 连接器（应用市场搜索结果里也没有 GitHub 连接器）。

因此 **无法在本会话内完成 GitHub 推送**，以下是已准备好的全部上传物。

## 已准备好的上传物

| 文件 | 用途 |
| --- | --- |
| `skill-kit/` | 已 `git init` + 首次提交（分支 `main`）的完整仓库，含 {n_skill} 个 Skill、`eval/`、`docs/` |
| `skill-kit_v1.1.bundle` | 单文件 git bundle，可 `git clone` 或 `git pull` |
| `{os.path.basename(full)}` | 全量压缩包（skill-package + eval + docs） |
| `{os.path.basename(bundle)}` | 25 个可安装 Skill 的 zip 合集 |
| `push_to_github.sh` | 用环境变量 token 推送的脚本（不写入明文凭据） |

## 推送方法（任选其一）

1. 网页上传：新建空仓库 → 把 `skill-kit/` 内全部文件（含 `.gitignore`，不含 `.git`）拖入上传；
2. 命令行：
   ```bash
   export GITHUB_TOKEN=你的token
   bash push_to_github.sh https://github.com/<user>/<repo>.git
   ```
3. 把 `skill-kit_v1.1.bundle` 拷到任意能连 GitHub 的机器：
   ```bash
   git clone skill-kit_v1.1.bundle astock-research-skills
   cd astock-research-skills && git remote set-url origin https://github.com/<user>/<repo>.git && git push -u origin main
   ```

推送时请确认 token 具备 `repo` 权限（新建仓库需要 `repo` 或 `public_repo`）；不要把 token 写进仓库文件。
""")


def main():
    build_stage()
    full, bundle, n = build_zips()
    write_notes(full, bundle, n)
    for p in (full, bundle, os.path.join(STAGE, "skill-kit_v1.1.bundle")):
        print(f"{os.path.basename(p)}\t{os.path.getsize(p):,} bytes")
    print("repo files:", sum(len(f) for _, _, f in os.walk(REPO)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

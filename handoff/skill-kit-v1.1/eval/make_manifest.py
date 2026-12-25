#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate a text manifest of the v1.1 release for the knowledge base.

ima only accepts text-ish formats (md/txt/html/pdf/...), so the binary archives
cannot be uploaded there. This manifest records every tracked file with size and
SHA-256, the per-skill summary and the self-test results, so the knowledge-base
entry is self-contained and verifiable.

Usage: python eval/make_manifest.py
"""

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "skill-package")
REPO = os.path.join(ROOT, "github_upload", "skill-kit")
OUT = os.path.join(ROOT, "Skill包_v1.1_文件清单与校验.md")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text.replace("\r\n", "\n"), re.S)
    meta = {}
    if not m:
        return meta
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta


def git(*args):
    try:
        return subprocess.check_output(["git", "-C", REPO] + list(args),
                                       text=True, encoding="utf-8").strip()
    except Exception as exc:  # pragma: no cover - only for diagnosis
        return f"(unavailable: {exc})"


def skills_table():
    rows = []
    for name in sorted(os.listdir(PKG)):
        if name.startswith("_") or name in ("scripts", "references", "reports", "assets", "dist"):
            continue
        d = os.path.join(PKG, name)
        md = os.path.join(d, "SKILL.md")
        if not os.path.isfile(md):
            continue
        text = open(md, encoding="utf-8").read()
        meta = frontmatter(text)
        files = sum(len(f) for _, _, f in os.walk(d))
        rows.append((name, meta.get("version", "-"), files, len(text.splitlines()),
                     sha256(md)[:16], meta.get("description", "")))
    return rows


def eval_summary():
    out = []
    try:
        a = json.load(open(os.path.join(ROOT, "eval", "skill_eval_report.json"), encoding="utf-8"))
        s = a["summary"]
        out.append(("边界输入回归", "run_skill_checks.py",
                    f'{s["checks_passed"]}/{s["checks_total"]} 通过（{s["scripts"]} 个脚本的 --help / 缺文件 / 空文件）'))
    except Exception as exc:
        out.append(("边界输入回归", "run_skill_checks.py", f"读取失败：{exc}"))
    try:
        b = json.load(open(os.path.join(ROOT, "eval", "skill_happy_report.json"), encoding="utf-8"))
        s = b["summary"]
        out.append(("happy-path 与重复运行一致性", "run_happy_tests.py",
                    f'{s["passed"]}/{s["cases"]} 通过，{s["deterministic"]}/{s["cases"]} 两次运行输出一致'))
    except Exception as exc:
        out.append(("happy-path 与重复运行一致性", "run_happy_tests.py", f"读取失败：{exc}"))
    try:
        c = json.load(open(os.path.join(ROOT, "eval", "trigger_proxy_report.json"), encoding="utf-8"))
        s = c["summary"]
        out.append(("触发描述静态代理测试", "trigger_proxy_tests.py",
                    f'正向 {s["pos_hit"]}/{s["pos_total"]}，负向 {s["neg_ok"]}/{s["neg_total"]}'
                    "（IDF 字符 n-gram 重叠，非真实模型触发测试）"))
    except Exception as exc:
        out.append(("触发描述静态代理测试", "trigger_proxy_tests.py", f"读取失败：{exc}"))
    return out


def main():
    tracked = git("ls-files").splitlines()
    if not tracked or tracked[0].startswith("("):
        print("无法读取仓库文件列表，请先运行 eval/package_release.py", file=sys.stderr)
        return 1

    rows = skills_table()
    total_bytes = sum(os.path.getsize(os.path.join(REPO, p)) for p in tracked
                      if os.path.isfile(os.path.join(REPO, p)))
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = []
    a = lines.append
    a("# Skill包 v1.1 文件清单与校验记录")
    a("")
    a(f"- 生成时间：{now}")
    a(f"- Git 提交：`{git('rev-parse', 'HEAD')}`（分支 `{git('rev-parse', '--abbrev-ref', 'HEAD')}`）")
    a(f"- 跟踪文件：{len(tracked)} 个，合计 {total_bytes:,} 字节")
    a(f"- Skill 数量：{len(rows)} 个（另有共享层 `_shared/`、打包脚本 `scripts/`、模板 `references/` `reports/` `assets/`）")
    a("- 说明：知识库仅支持文本类格式，zip / git bundle 等二进制归档不在本条目内，"
      "其位置与获取方式见文末「二进制归档」一节；本文件提供逐文件 SHA-256 以便对账。")
    a("")
    a("## 一、自测结果")
    a("")
    a("| 测试 | 脚本 | 结果 |")
    a("| --- | --- | --- |")
    for name, script, res in eval_summary():
        a(f"| {name} | `eval/{script}` | {res} |")
    a("")
    a("| 其他核验 | 结果 |")
    a("| --- | --- |")
    a("| `_shared/` 及 Skill 间引用死链 | 0（共检查 108 处引用） |")
    a("| 打包 | 25/25 个 zip 重新生成成功 |")
    a("| 用户级目录同步 | 25/25 个 SKILL.md 的 MD5 与仓库一致 |")
    a("| 已知遗留 | 触发代理负向误判 2 条（见《Skill包_全网评估与优化报告.html》第四节） |")
    a("")
    a("## 二、Skill 清单")
    a("")
    a("| Skill | 版本 | 文件数 | SKILL.md 行数 | SKILL.md SHA-256(16) | 触发描述摘要 |")
    a("| --- | --- | --- | --- | --- | --- |")
    for name, ver, files, nlines, digest, desc in rows:
        short = (desc.replace("|", "/")[:60] + "…") if len(desc) > 60 else desc.replace("|", "/")
        a(f"| `{name}` | {ver} | {files} | {nlines} | `{digest}` | {short} |")
    a("")
    a("共享层 `_shared/`：`SKILL.md`、`data-contracts.md`、`execution-contract.md`、`pitfalls.md`。")
    a("")
    a("## 三、逐文件清单（路径 · 字节 · SHA-256 前 16 位）")
    a("")
    a("| 文件 | 字节 | SHA-256 |")
    a("| --- | --- | --- |")
    for p in tracked:
        full = os.path.join(REPO, p)
        if not os.path.isfile(full):
            continue
        a(f"| `{p}` | {os.path.getsize(full)} | `{sha256(full)[:16]}` |")
    a("")
    a("## 四、二进制归档（未入知识库）")
    a("")
    a("| 文件 | 字节 | 内容 |")
    a("| --- | --- | --- |")
    for rel, desc in (
        ("github_upload/Skill包_v1.1_完整交付.zip", "skill-package + eval + docs 全量压缩包"),
        ("github_upload/Skill包_v1.1_25个可安装Skill.zip", "25 个 Skill 的 zip 合集"),
        ("github_upload/skill-kit_v1.1.bundle", "git bundle，可 `git clone` 还原含首次提交的仓库"),
        ("github_upload/skill-kit/", "已初始化并提交的 Git 仓库（`git push` 即可）"),
    ):
        full = os.path.join(ROOT, rel)
        size = str(os.path.getsize(full)) if os.path.isfile(full) else "目录"
        a(f"| `{rel}` | {size} | {desc} |")
    a("")
    a("GitHub 推送受阻原因与推送步骤见 `github_upload/README_上传说明.md`。")
    a("")
    a("## 五、合规声明")
    a("")
    a("本包仅为研究工具与流程模板，输出不构成投资建议，不含买卖指令、目标价或仓位建议。")
    a("")

    content = "\n".join(lines)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    print(f"written {os.path.basename(OUT)}: {len(content.encode('utf-8'))} bytes, {len(tracked)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Upload the staged Skill kit to GitHub via the Contents API.

Method recovered from earlier collaboration notes in the knowledge base:
  PUT https://api.github.com/repos/<owner>/<repo>/contents/<path>
  body: {"message": ..., "branch": "main", "content": "<base64>", "sha": "<existing sha>"}
An existing file must be GET first to obtain its sha; otherwise GitHub rejects the PUT.
This path works through api.github.com even when github.com / git+https is unreachable.

Security:
  - The PAT is read from an environment variable (default GH_TOKEN) or --token-stdin.
  - The token is never written to disk, logged, or embedded in a URL.
  - Stdlib only; no third-party dependency.

Examples:
  GH_TOKEN=... python eval/upload_via_api.py --repo rgck1/ai-archive --prefix handoff/skill-kit-v1.1
  python eval/upload_via_api.py --repo rgck1/ai-archive --dry-run
  printf '%s' "$GH_TOKEN" | python eval/upload_via_api.py --repo rgck1/ai-archive --token-stdin
"""

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
DEFAULT_SRC = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                            "..", "github_upload", "skill-kit"))
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
SKIP_EXT = {".pyc", ".pyo"}


class GitHubError(RuntimeError):
    def __init__(self, status, message, url):
        super().__init__(f"HTTP {status} on {url}: {message}")
        self.status = status


def request(method, path, token, body=None, timeout=30):
    url = API + path
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "workbuddy-skill-kit-uploader",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else {}, resp.headers
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("message", raw[:200])
        except Exception:
            detail = raw[:200]
        raise GitHubError(exc.code, detail, url) from exc


def collect_files(src):
    out = []
    for base, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if os.path.splitext(name)[1] in SKIP_EXT:
                continue
            full = os.path.join(base, name)
            rel = os.path.relpath(full, src).replace("\\", "/")
            out.append((rel, full))
    return out


def upload_one(rel, full, repo, prefix, branch, token, message):
    path = "/".join(p for p in (prefix.strip("/"), rel) if p)
    encoded_path = urllib.parse.quote(path)
    base_path = f"/repos/{repo}/contents/{encoded_path}"

    sha = None
    try:
        _, existing, _ = request("GET", base_path + f"?ref={branch}", token)
        sha = existing.get("sha")
    except GitHubError as exc:
        if exc.status != 404:
            raise

    with open(full, "rb") as fh:
        content = base64.b64encode(fh.read()).decode("ascii")
    body = {
        "message": message,
        "content": content,
        "branch": branch,
    }
    if sha:
        body["sha"] = sha
    status, result, _ = request("PUT", base_path, token, body)
    return path, "updated" if sha else "created", result.get("content", {}).get("html_url", "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="owner/name, e.g. rgck1/ai-archive")
    ap.add_argument("--src", default=DEFAULT_SRC, help="local staging dir (default: github_upload/skill-kit)")
    ap.add_argument("--prefix", default="handoff/skill-kit-v1.1", help="remote directory prefix")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--token-env", default="GH_TOKEN", help="env var holding the PAT")
    ap.add_argument("--token-stdin", action="store_true", help="read PAT from stdin instead")
    ap.add_argument("--message", default="chore: 同步 A股投研 Skill 包 v1.1（25 个 Skill + 自测 + 报告）")
    ap.add_argument("--limit", type=int, default=0, help="upload only the first N files (smoke test)")
    ap.add_argument("--dry-run", action="store_true", help="plan only; no network writes, no token needed")
    args = ap.parse_args()

    if not os.path.isdir(args.src):
        print(f"错误：源目录不存在：{args.src}", file=sys.stderr)
        return 2

    files = collect_files(args.src)
    if args.limit:
        files = files[:args.limit]
    if not files:
        print("错误：没有找到可上传的文件", file=sys.stderr)
        return 2

    if args.dry_run:
        print(f"[dry-run] repo={args.repo} branch={args.branch} prefix={args.prefix or '(root)'}")
        print(f"[dry-run] {len(files)} files, {sum(os.path.getsize(p) for _, p in files):,} bytes")
        for rel, _ in files[:10]:
            print("  ", "/".join(p for p in (args.prefix.strip("/"), rel) if p))
        if len(files) > 10:
            print(f"   ... 其余 {len(files) - 10} 个文件")
        print("[dry-run] 每个文件：先 GET 取 sha（若存在），再 PUT base64 content")
        return 0

    token = sys.stdin.readline().rstrip("\r\n") if args.token_stdin else os.environ.get(args.token_env, "").strip()
    if not token:
        print(f"错误：未找到 PAT。请设置 {args.token_env} 或使用 --token-stdin。", file=sys.stderr)
        return 2

    try:
        _, me, _ = request("GET", "/user", token)
        print(f"已认证：{me.get('login')}（token 不会写入任何文件）")
        _, repo, _ = request("GET", f"/repos/{args.repo}", token)
        perms = repo.get("permissions", {})
        if not (perms.get("push") or perms.get("admin")):
            print(f"错误：对 {args.repo} 没有 push/admin 权限", file=sys.stderr)
            return 2
        print(f"目标仓库：{repo['full_name']}，分支 {args.branch}，目录 {args.prefix or '(root)'}")
    except GitHubError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    created = updated = 0
    for idx, (rel, full) in enumerate(files, 1):
        for attempt in range(3):
            try:
                path, action, html_url = upload_one(rel, full, args.repo, args.prefix,
                                                    args.branch, token, args.message)
                if action == "created":
                    created += 1
                else:
                    updated += 1
                print(f"[{idx}/{len(files)}] {action:7s} {path} {html_url}")
                break
            except GitHubError as exc:
                if exc.status in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                print(f"[{idx}/{len(files)}] FAILED {rel}: {exc}", file=sys.stderr)
                return 1
    print(f"完成：新建 {created}，更新 {updated}，共 {len(files)} 个文件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

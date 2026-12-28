#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上传本地暂存目录到 GitHub Contents API 并逐文件校验。

设计要点：
- 令牌只从 stdin 读入内存；不写入任何文件、日志或结果。
- 上传前 GET 远端 sha 做幂等判断；上传后再次 GET 校验 git blob sha 与字节数。
- 最后列出远端目录，确认目标文件全部存在且无遗漏。
- 退出码：0 全成功；1 网络/写入失败；2 参数或凭据错误。

用法：
    cat D:/Software/gh_token.txt | python eval/push_and_verify.py \
        --repo rgck1/ai-archive --branch main \
        --src github_upload/workbench_docs_staging \
        --prefix handoff/skill-kit-v1.1/docs \
        --message "docs: add workbench rollout handbook and automation change backup"
"""
import argparse
import base64
import hashlib
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"


class GitHubError(Exception):
    def __init__(self, status, message, url):
        self.status = status
        self.message = message
        self.url = url
        super().__init__(f"HTTP {status} {url}: {message}")


def request(method, path, token, body=None, timeout=45):
    url = API + path
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "workbuddy-push-verify/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, json.loads(raw) if raw else None, dict(resp.headers)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            try:
                msg = json.loads(raw).get("message", raw[:200])
            except Exception:
                msg = raw[:200]
            raise GitHubError(exc.code, msg, url)
        except (http.client.IncompleteRead, ConnectionError, TimeoutError, urllib.error.URLError) as exc:
            if attempt == 2:
                raise GitHubError(0, str(exc), url)
            time.sleep(1.5 * (attempt + 1))


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def collect(src):
    out = []
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            if name.endswith((".pyc", ".tmp")):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, src).replace("\\", "/")
            out.append((rel, full))
    return sorted(out)


def remote_path(prefix, rel):
    return "/".join(p for p in (prefix.strip("/"), rel) if p)


def api_contents_path(repo, path):
    """Contents API 路径；中文文件名需按 UTF-8 百分号编码。"""
    return f"/repos/{repo}/contents/" + urllib.parse.quote(path, safe="/")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--branch", default="main")
    ap.add_argument("--src", required=True)
    ap.add_argument("--prefix", default="")
    ap.add_argument("--message", default="docs: sync workbench deliverables")
    args = ap.parse_args()

    token = sys.stdin.readline().rstrip("\r\n")
    if not token:
        print("错误：stdin 未读到令牌", file=sys.stderr)
        return 2

    if not os.path.isdir(args.src):
        print(f"错误：源目录不存在：{args.src}", file=sys.stderr)
        return 2
    files = collect(args.src)
    if not files:
        print("错误：源目录没有可上传文件", file=sys.stderr)
        return 2

    try:
        _, me, _ = request("GET", "/user", token)
        print(f"已认证：{me.get('login')}（令牌不落盘）")
        _, repo, _ = request("GET", f"/repos/{args.repo}", token)
        perms = repo.get("permissions", {})
        if not (perms.get("push") or perms.get("admin")):
            print(f"错误：对 {args.repo} 无 push/admin 权限", file=sys.stderr)
            return 2
        print(f"目标：{repo['full_name']}@{args.branch}  前缀={args.prefix or '(root)'}  文件数={len(files)}")
    except GitHubError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    results = []
    for idx, (rel, full) in enumerate(files, 1):
        data = open(full, "rb").read()
        local_sha = git_blob_sha(data)
        path = remote_path(args.prefix, rel)
        api_path = api_contents_path(args.repo, path)
        action = "unchanged"
        try:
            for attempt in range(3):
                try:
                    _, existing, _ = request("GET", f"{api_path}?ref={args.branch}", token)
                    old_sha = existing.get("sha") if isinstance(existing, dict) else None
                    break
                except GitHubError as e:
                    if e.status == 404:
                        old_sha = None
                        break
                    if e.status in (429, 500, 502, 503, 504) and attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    raise
            if old_sha == local_sha:
                action = "unchanged"
            else:
                body = {
                    "message": args.message,
                    "content": base64.b64encode(data).decode("ascii"),
                    "branch": args.branch,
                }
                if old_sha:
                    body["sha"] = old_sha
                for attempt in range(3):
                    try:
                        request("PUT", api_path, token, body)
                        action = "created" if not old_sha else "updated"
                        break
                    except GitHubError as e:
                        if e.status in (429, 500, 502, 503, 504) and attempt < 2:
                            time.sleep(2 ** attempt)
                            continue
                        raise
            # 回读校验（GitHub Contents API 新写入偶发瞬时 404/不一致，重试确认）
            confirmed = None
            for attempt in range(4):
                try:
                    _, confirmed, _ = request("GET", f"{api_path}?ref={args.branch}", token)
                    break
                except GitHubError as e:
                    if e.status in (404, 429, 500, 502, 503, 504) and attempt < 3:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    raise
            remote_sha = confirmed.get("sha") if isinstance(confirmed, dict) else None
            remote_size = confirmed.get("size")
            sha_ok = remote_sha == local_sha
            size_ok = remote_size == len(data)
            ok = sha_ok and size_ok
            results.append((rel, action, ok, local_sha, remote_sha, len(data), remote_size))
            flag = "OK" if ok else "MISMATCH"
            print(f"[{idx}/{len(files)}] {flag:8s} {action:9s} {path}")
        except GitHubError as exc:
            results.append((rel, "FAILED", False, local_sha, None, len(data), None))
            print(f"[{idx}/{len(files)}] FAILED {path}: {exc}", file=sys.stderr)

    # 列远端目录，确认无遗漏
    try:
        _, listing, _ = request(
            "GET",
            api_contents_path(args.repo, args.prefix.strip("/")) + f"?ref={args.branch}",
            token,
        )
        remote_names = {item["name"] for item in listing} if isinstance(listing, list) else set()
    except GitHubError:
        remote_names = set()

    print("\n=== 汇总 ===")
    all_ok = all(r[2] for r in results)
    for rel, action, ok, lsha, rsha, lsize, rsize in results:
        print(f"  {rel}: {action}, sha={lsha[:12]}, {lsize}B, {'校验通过' if ok else '校验失败'}")
    # 根目录列表只含顶层条目：子目录文件以单文件回读 sha 为准，只需确认其顶层目录存在
    missing = [r[0] for r in results
               if (r[0].split("/", 1)[0] if "/" in r[0] else os.path.basename(r[0])) not in remote_names]
    print(f"远端根目录条目数：{len(remote_names)}；目标文件在远端缺失：{missing if missing else '无'}")
    verdict = all_ok and not missing
    print(f"ALL_MATCH = {verdict}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())

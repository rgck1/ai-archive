#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
github_push.py — 用合规凭据把本地目录同步到 GitHub 仓库。

两种官方免费方式（自动按环境选择）：
  A) GITHUB_TOKEN 工作流：在 GitHub Actions 内运行，用内置 secrets.GITHUB_TOKEN
     （1000 请求/小时/仓库，24h 失效，不落盘）。
  B) GitHub App 安装令牌：用 App 私钥签 RS256 JWT 换取 installation token
     （5000 请求/小时起，1 小时自动轮换，独立配额）。
  C) PAT 直连（兼容回退）：用 GH_TOKEN / GITHUB_TOKEN 调 Contents API。

自动探测优先级：A（在 Actions 内且有 GITHUB_TOKEN） > B（有 App 凭证） > C（有 PAT）。
可用 --mode 强制指定；多凭证并存时按上述优先级并在输出 warnings 说明。
凭证只从环境变量读取，不写盘、不进入输出 JSON、不进入 URL。

用法：
  python github_push.py --repo rgck1/ai-archive --source ./skill-kit \
      --prefix handoff/skill-kit-v1.1 --dry-run
  python github_push.py --repo rgck1/ai-archive --source ./skill-kit \
      --prefix handoff/skill-kit-v1.1 --out result.json

退出码：0 成功；1 运行/网络错误；2 参数/凭证错误（遵循 _shared/execution-contract.md）。
"""
import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
OPENSSL = os.environ.get("OPENSSL_BIN", "openssl")
MAX_RETRY = 2
EXIT_OK, EXIT_RUNTIME, EXIT_INPUT = 0, 1, 2


def die_input(msg):
    print("[INPUT] " + msg, file=sys.stderr)
    sys.exit(EXIT_INPUT)


def die_runtime(msg):
    print("[ERROR] " + msg, file=sys.stderr)
    sys.exit(EXIT_RUNTIME)


def warn(msg, warnings):
    warnings.append(msg)
    print("[WARN] " + msg, file=sys.stderr)


def b64u(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def http_json(method, path, body=None, token=None, timeout=30):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-token-push/1.0",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, dict(r.headers), (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            d = json.loads(raw) if raw else {}
        except Exception:
            d = {"message": raw[:200].decode("utf-8", "replace")}
        return e.code, dict(e.headers), d
    except Exception as e:
        return -1, {}, {"message": f"{type(e).__name__}: {e}"}


def api_call(method, path, body=None, token=None):
    """429/5xx 退避重试，最多 MAX_RETRY 次。"""
    for attempt in range(MAX_RETRY + 1):
        status, headers, data = http_json(method, path, body, token)
        if status == 429 or 500 <= status < 600:
            if attempt < MAX_RETRY:
                time.sleep(2 ** attempt)
                continue
        return status, headers, data


def git_blob_sha(data):
    """与 GitHub contents API 返回的 sha 一致（git blob object 的 SHA-1）。"""
    h = hashlib.sha1()
    h.update(b"blob " + str(len(data)).encode("ascii") + b"\0")
    h.update(data)
    return h.hexdigest()


def detect_mode(args, warnings):
    """返回 (mode, explanation)。自动探测优先级 A > B > C。"""
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    has_actions_token = bool(os.environ.get("GITHUB_TOKEN"))
    has_app = bool(os.environ.get("GH_APP_ID") and
                   (os.environ.get("GH_APP_KEY") or os.environ.get("GH_APP_KEY_PEM")))
    has_pat = bool(os.environ.get("GH_TOKEN"))

    if args.mode != "auto":
        mode = args.mode
        need = {
            "token": ("GITHUB_TOKEN", has_actions_token or bool(os.environ.get("GITHUB_TOKEN"))),
            "app": ("GH_APP_ID + GH_APP_KEY/GH_APP_KEY_PEM", has_app),
            "pat": ("GH_TOKEN", has_pat),
        }
        if mode in need and not need[mode][1]:
            die_input(f"--mode {mode} 缺少凭证：需要 {need[mode][0]}")
        return mode, f"用户显式指定 --mode {mode}"

    available = []
    if in_actions and has_actions_token:
        available.append("token")
    if has_app:
        available.append("app")
    if has_pat:
        available.append("pat")
    if not available:
        die_input(
            "未检测到任何可用凭证。请提供以下之一：\n"
            "  方式A: 在 GitHub Actions 内运行（GITHUB_ACTIONS=true + GITHUB_TOKEN）\n"
            "  方式B: 设置 GH_APP_ID + GH_APP_KEY(或 GH_APP_KEY_PEM)\n"
            "  方式C: 设置 GH_TOKEN（PAT，需 Contents: read and write）\n"
            "或用 --mode 明确指定，避免条件不明确时误判。"
        )
    if len(available) > 1:
        warn(f"检测到多个可用凭证 {available}，按优先级自动选择 '{available[0]}'；"
             f"如需强制指定请用 --mode", warnings)
    why = {
        "token": "处于 GitHub Actions 且存在内置 GITHUB_TOKEN",
        "app": "检测到 GitHub App 凭证（GH_APP_ID + 私钥）",
        "pat": "检测到 GH_TOKEN（PAT）",
    }[available[0]]
    return available[0], why


def mint_app_token(repo, warnings):
    """方式B：App 私钥签 RS256 JWT -> installation token。零新增 Python 依赖。"""
    app_id = os.environ["GH_APP_ID"]
    key_path = os.environ.get("GH_APP_KEY")
    inline = os.environ.get("GH_APP_KEY_PEM")
    if not key_path and not inline:
        die_input("方式B 需要 GH_APP_KEY 或 GH_APP_KEY_PEM")

    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {"iat": now - 60, "exp": now + 540, "iss": app_id}
    signing_input = (b64u(json.dumps(header, separators=(",", ":")).encode()) + "." +
                     b64u(json.dumps(payload, separators=(",", ":")).encode()))

    tmp = None
    try:
        if inline:
            import tempfile
            fd, tmp = tempfile.mkstemp(prefix="ghapp_", suffix=".pem")
            with os.fdopen(fd, "wb") as f:
                f.write(inline.replace("\\n", "\n").encode())
            os.chmod(tmp, 0o600)
            key_source = tmp
        else:
            if not os.path.isfile(key_path):
                die_input(f"GH_APP_KEY 文件不存在：{key_path}")
            key_source = key_path
        p = subprocess.run([OPENSSL, "dgst", "-sha256", "-sign", key_source],
                           input=signing_input.encode(), capture_output=True)
        if p.returncode != 0:
            die_runtime("openssl 签名失败：" + p.stderr.decode("utf-8", "replace")[:200])
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
    jwt = signing_input + "." + b64u(p.stdout)

    install_id = os.environ.get("GH_INSTALL_ID")
    if not install_id:
        owner, name = repo.split("/", 1)
        status, _, data = api_call("GET", f"/repos/{owner}/{name}/installation", token=jwt)
        if status != 200:
            die_runtime(f"查询 App 安装 ID 失败 HTTP {status}: {data.get('message')}")
        install_id = str(data["id"])

    status, _, data = api_call("POST", f"/app/installations/{install_id}/access_tokens", token=jwt)
    if status != 201:
        die_runtime(f"换取安装令牌失败 HTTP {status}: {data.get('message')}")
    warn("App 安装令牌 1 小时后过期；长任务需重新换取", warnings)
    return data["token"]


def resolve_token(mode, repo, warnings):
    if mode == "token":
        return os.environ["GITHUB_TOKEN"], "GITHUB_TOKEN(Actions 内置)"
    if mode == "pat":
        return os.environ["GH_TOKEN"], "PAT(GH_TOKEN)"
    return mint_app_token(repo, warnings), "GitHub App 安装令牌"


def enumerate_files(source):
    source = os.path.abspath(source)
    if not os.path.isdir(source):
        die_input(f"源目录不存在：{source}")
    if os.path.isdir(os.path.join(source, ".git")):
        out = subprocess.run(["git", "-C", source, "ls-files", "-z"], capture_output=True)
        if out.returncode != 0:
            die_input("git ls-files 失败：" + out.stderr.decode("utf-8", "replace")[:200])
        files = [f for f in out.stdout.decode("utf-8", "replace").split("\0") if f]
    else:
        files = []
        for root, dirs, fs in os.walk(source):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".idea", ".vscode")]
            for f in fs:
                if f.endswith((".pyc", ".pyo")):
                    continue
                files.append(os.path.relpath(os.path.join(root, f), source))
    return source, sorted(files)


def explain_403(path, message, warnings):
    if "/.github/workflows/" in path:
        return ("写入 .github/workflows/ 被拒：GitHub 要求单独授予 Workflows: write 权限"
                "（Contents 写不够）。可在 PAT 页面补勾 Workflows，或改用 GitHub App/Actions。")
    return f"权限不足：{message}（需 Contents: read and write）"


def main():
    ap = argparse.ArgumentParser(description="用 GITHUB_TOKEN / GitHub App / PAT 同步本地目录到 GitHub")
    ap.add_argument("--repo", required=True, help="owner/repo")
    ap.add_argument("--source", required=True, help="本地源目录")
    ap.add_argument("--prefix", default="", help="仓库内目标前缀，如 handoff/skill-kit-v1.1")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--mode", choices=("auto", "token", "app", "pat"), default="auto")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 个文件（冒烟测试）")
    ap.add_argument("--dry-run", action="store_true", help="只规划不写入")
    ap.add_argument("--force", action="store_true", help="忽略本地 sha 比较，强制 PUT")
    ap.add_argument("--out", help="结果 JSON 输出路径（不含任何令牌）")
    args = ap.parse_args()
    if "/" not in args.repo:
        die_input("--repo 格式应为 owner/repo")

    warnings = []
    mode, why = detect_mode(args, warnings)
    token, token_source = resolve_token(mode, args.repo, warnings)
    print(f"模式={mode}（{why}）  凭据={token_source}  目标={args.repo}:{args.branch}")

    # 验证仓库可访问（对所有令牌类型通用，读权限即可）
    status, _, data = api_call("GET", f"/repos/{args.repo}", token=token)
    if status == 401:
        die_runtime("401 Bad credentials：令牌已失效或撤销，请重新生成")
    if status == 404:
        die_runtime("404：仓库不存在或该令牌无访问权限")
    if status != 200:
        die_runtime(f"仓库校验失败 HTTP {status}: {data.get('message')}")

    source, files = enumerate_files(args.source)
    if args.limit:
        files = files[:args.limit]
    prefix = args.prefix.strip("/")
    print(f"待处理 {len(files)} 个文件，来自 {source}")

    if args.dry_run:
        for f in files[:10]:
            print("  plan:", "/".join(x for x in (prefix, f) if x))
        if len(files) > 10:
            print(f"  ... 其余 {len(files) - 10} 个")
        print("dry-run 完成，未写入。")
        sys.exit(EXIT_OK)

    created = updated = unchanged = failed = byte_count = 0
    details = []
    for i, rel in enumerate(files, 1):
        repo_path = "/".join(x for x in (prefix, rel) if x)
        enc = urllib.parse.quote(repo_path, safe="/")
        local = open(os.path.join(source, rel), "rb").read()
        local_sha = git_blob_sha(local)
        base = f"/repos/{args.repo}/contents/{enc}"
        st, _, remote = api_call("GET", base + f"?ref={args.branch}", token=token)
        remote_sha = remote.get("sha") if st == 200 else None

        if args.force or remote_sha != local_sha:
            body = {
                "message": f"chore: sync {rel} via {mode} token",
                "content": base64.b64encode(local).decode("ascii"),
                "branch": args.branch,
            }
            if remote_sha:
                body["sha"] = remote_sha
            st, _, res = api_call("PUT", base, body, token)
            if st in (200, 201):
                action = "created" if st == 201 else "updated"
                if st == 201:
                    created += 1
                else:
                    updated += 1
                byte_count += len(local)
                url = res.get("content", {}).get("html_url", "")
            elif st == 403:
                failed += 1
                msg = explain_403(repo_path, res.get("message", ""))
                if msg not in warnings:
                    warn(msg, warnings)
                url = ""
            else:
                failed += 1
                msg = f"HTTP {st}: {res.get('message')}"
                if msg not in warnings:
                    warn(msg, warnings)
                url = ""
        else:
            action = "unchanged"
            unchanged += 1
            url = ""
        details.append({"path": repo_path, "action": action, "bytes": len(local), "url": url})
        if i % 20 == 0 or i == len(files):
            print(f"  进度 {i}/{len(files)}：新建 {created} 更新 {updated} 未变 {unchanged} 失败 {failed}")

    # 额度状态（不计费主要额度，读取 header 即可）
    _, headers, _ = api_call("GET", "/rate_limit", token=token)
    remaining = headers.get("X-RateLimit-Remaining", "?")

    result = {
        "mode": mode,
        "token_source": token_source,
        "mode_reason": why,
        "repo": args.repo,
        "branch": args.branch,
        "prefix": prefix,
        "files_total": len(files),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "failed": failed,
        "bytes_written": byte_count,
        "rate_limit_remaining": remaining,
        "warnings": warnings,
        "files": details,
        "tree_url": f"https://github.com/{args.repo}/tree/{args.branch}/{prefix}".rstrip("/"),
    }
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("结果 JSON：", args.out)
    print(f"完成：新建 {created}，更新 {updated}，未变 {unchanged}，失败 {failed}，"
          f"写入 {byte_count} 字节，额度剩余 {remaining}")
    print("目录：", result["tree_url"])
    sys.exit(EXIT_RUNTIME if failed else EXIT_OK)


if __name__ == "__main__":
    main()

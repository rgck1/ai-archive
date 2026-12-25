#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
方案 B 本机版：用 GitHub App 私钥换取 installation access token。
零新增 Python 依赖：JWT RS256 签名用系统 openssl（本机已验证 /usr/bin/openssl）。
私钥绝不落盘到交付目录；仅在环境变量或指定路径读取。

用法（Git Bash）：
  export GH_APP_ID="你的AppID"
  export GH_INSTALL_ID="安装ID"
  export GH_APP_KEY="/安全路径/private-key.pem"   # 或 GH_APP_KEY_PEM 直接放 PEM 文本
  python app_token_local.py --repo rgck1/ai-archive --show-curl

换到的 token 可直接喂给已备好的上传脚本：
  GH_TOKEN="$(python app_token_local.py)" python eval/upload_via_api.py --repo rgck1/ai-archive
"""
import argparse, base64, json, os, subprocess, sys, time, urllib.error, urllib.request

OPENSSL = os.environ.get("OPENSSL_BIN", "openssl")


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def load_key() -> bytes:
    path = os.environ.get("GH_APP_KEY")
    inline = os.environ.get("GH_APP_KEY_PEM")
    if inline:
        return inline.replace("\\n", "\n").encode()
    if not path or not os.path.isfile(path):
        sys.exit("缺少 GH_APP_KEY 或 GH_APP_KEY_PEM（私钥不得写入仓库/知识库）")
    with open(path, "rb") as f:
        return f.read()


def make_jwt(app_id: str, key_source) -> str:
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {"iat": now - 60, "exp": now + 540, "iss": app_id}
    signing_input = (b64u(json.dumps(header, separators=(",", ":")).encode()) + "." +
                     b64u(json.dumps(payload, separators=(",", ":")).encode()))
    # 用 openssl 做 RS256 签名，避免安装 PyJWT/cryptography
    if key_source == "stdin":
        cmd = [OPENSSL, "dgst", "-sha256", "-sign", "/dev/stdin"]
        p = subprocess.run(cmd, input=load_key() + b"\n" + signing_input.encode(),
                           capture_output=True)
    else:
        cmd = [OPENSSL, "dgst", "-sha256", "-sign", key_source]
        p = subprocess.run(cmd, input=signing_input.encode(), capture_output=True)
    if p.returncode != 0:
        sys.exit(f"openssl 签名失败: {p.stderr.decode(errors='replace')[:200]}")
    return signing_input + "." + b64u(p.stdout)


def get_install_id(jwt: str, repo: str) -> str:
    owner, name = repo.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{name}/installation"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + jwt,
        "User-Agent": "wb-app-token",
        "X-GitHub-Api-Version": "2026-03-10",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return str(json.load(r)["id"])
    except urllib.error.HTTPError as e:
        sys.exit(f"查安装 ID 失败 HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")


def mint_token(jwt: str, install_id: str, repos=None) -> str:
    body = {}
    if repos:
        body["repositories"] = repos.split(",")
    url = f"https://api.github.com/app/installations/{install_id}/access_tokens"
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + jwt,
            "User-Agent": "wb-app-token",
            "X-GitHub-Api-Version": "2026-03-10",
            "Content-Type": "application/json",
        })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["token"]
    except urllib.error.HTTPError as e:
        sys.exit(f"换令牌失败 HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="rgck1/ai-archive", help="owner/repo")
    ap.add_argument("--install-id", default=os.environ.get("GH_INSTALL_ID"))
    ap.add_argument("--show-curl", action="store_true", help="打印 curl 用法示例到 stderr")
    args = ap.parse_args()

    app_id = os.environ.get("GH_APP_ID")
    if not app_id:
        sys.exit("缺少 GH_APP_ID")
    key_path = os.environ.get("GH_APP_KEY")
    if key_path and os.path.isfile(key_path):
        jwt = make_jwt(app_id, key_path)
    elif os.environ.get("GH_APP_KEY_PEM"):
        # 私钥从环境变量来：写临时文件后立即删除，避免长期落盘
        import tempfile
        fd, tmp = tempfile.mkstemp(prefix="ghapp_", suffix=".pem")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(load_key())
            os.chmod(tmp, 0o600)
            jwt = make_jwt(app_id, tmp)
        finally:
            os.remove(tmp)
    else:
        sys.exit("缺少 GH_APP_KEY 或 GH_APP_KEY_PEM")

    install_id = args.install_id or get_install_id(jwt, args.repo)
    token = mint_token(jwt, install_id)
    if args.show_curl:
        print(f"# installation id={install_id}", file=sys.stderr)
        print(f'# curl -H "Authorization: Bearer {token}" https://api.github.com/user', file=sys.stderr)
        print("# 令牌 1 小时后过期；用 `GH_TOKEN=\"$TOKEN\" python eval/upload_via_api.py ...`", file=sys.stderr)
    print(token)  # 只输出到 stdout，便于 $(...) 捕获；不写任何文件


if __name__ == "__main__":
    main()

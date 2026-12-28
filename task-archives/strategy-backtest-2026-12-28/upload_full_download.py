#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上传全量下载产出到GitHub备份（Contents API + sha回读校验）
token 从 stdin 读入（不落盘、不写日志）
"""
import sys
import os
import json
import base64
import urllib.request
import urllib.error
import urllib.parse

REPO = 'rgck1/ai-archive'
BRANCH = 'main'
PREFIX = 'task-archives/full-market-download-2026-12-22/'
BASE = os.path.dirname(os.path.abspath(__file__))

# token 从 stdin 读入
token = sys.stdin.readline().strip()
if not token:
    print('ERROR: 未从stdin读到token')
    sys.exit(1)

# 待上传文件（本地路径 -> 远程路径）
FILES = [
    ('output/wudim_data/全量下载报告.md', '全量下载报告.md'),
    ('output/wudim_data/final_download_report.json', 'final_download_report.json'),
    ('fetch_universe_sina.py', 'fetch_universe_sina.py'),
    ('batch_download_all.py', 'batch_download_all.py'),
    ('batch_download_adaptive.py', 'batch_download_adaptive.py'),
    ('batch_download_sina.py', 'batch_download_sina.py'),
    ('verify_and_report.py', 'verify_and_report.py'),
    ('output/wudim_data/universe/universe_mainboard.json', 'universe/universe_mainboard.json'),
    ('output/wudim_data/universe/universe_etf.json', 'universe/universe_etf.json'),
]

HEADERS = {
    'Authorization': f'Bearer {token}',
    'Accept': 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'workbuddy-archive'
}


def api(method, url, data=None):
    body = json.dumps(data).encode('utf-8') if data else None
    req = urllib.request.Request(url, data=body, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'ignore')


def enc_path(path):
    """URL路径编码（支持中文）"""
    return '/'.join(urllib.parse.quote(seg) for seg in path.split('/'))


def get_sha(path):
    url = f'https://api.github.com/repos/{REPO}/contents/{enc_path(path)}?ref={BRANCH}'
    status, data = api('GET', url)
    if status == 200 and isinstance(data, dict):
        return data.get('sha')
    return None


def upload(local, remote):
    with open(local, 'rb') as f:
        content = base64.b64encode(f.read()).decode('ascii')
    path = PREFIX + remote
    sha = get_sha(path)
    payload = {
        'message': f'archive: full market download 2026-12-22 - {remote}',
        'content': content,
        'branch': BRANCH,
    }
    if sha:
        payload['sha'] = sha
    status, data = api('PUT', f'https://api.github.com/repos/{REPO}/contents/{enc_path(path)}', payload)
    if status in (200, 201):
        return True, data.get('content', {}).get('sha')
    return False, f'{status}: {str(data)[:150]}'


def main():
    print(f'=== 上传到 {REPO}/{PREFIX} ===', flush=True)
    results = []
    for local, remote in FILES:
        lp = os.path.join(BASE, local)
        if not os.path.exists(lp):
            print(f'SKIP (本地缺失): {local}', flush=True)
            continue
        ok, info = upload(lp, remote)
        results.append((remote, ok, info))
        print(f'{"OK" if ok else "FAIL"} {remote}: {str(info)[:60]}', flush=True)

    # sha 回读校验
    print('\n=== sha 回读校验 ===', flush=True)
    all_match = True
    for remote, ok, uploaded_sha in results:
        if not ok:
            all_match = False
            print(f'MISMATCH {remote}: 上传失败', flush=True)
            continue
        remote_sha = get_sha(PREFIX + remote)
        match = (remote_sha == uploaded_sha)
        if not match:
            all_match = False
        print(f'{"MATCH" if match else "MISMATCH"} {remote}', flush=True)

    print(f'\nALL_MATCH={all_match}', flush=True)
    # 统计远程文件数
    url = f'https://api.github.com/repos/{REPO}/contents/{enc_path(PREFIX)}?ref={BRANCH}'
    status, data = api('GET', url)
    if status == 200:
        print(f'远程根目录文件数: {len(data)}', flush=True)


if __name__ == '__main__':
    main()

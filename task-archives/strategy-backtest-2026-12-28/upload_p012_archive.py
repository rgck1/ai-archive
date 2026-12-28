#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0/P1/P2 全量销项归档上传（Contents API + 逐文件 sha 回读 + 凭据扫描）。

用法：python upload_p012_archive.py < D:/Software/gh_token.txt
令牌仅从 stdin 读入进程内存，绝不写入文件、日志或交付物。
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Dict, List

import requests

REPO = "rgck1/ai-archive"
BRANCH = "main"
ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
ARCH = "task-archives/2026-12-24-p012-full-closure"
HANDOFF = "handoff/skill-kit-v1.1/docs"

FILES: List[tuple[str, str]] = [
    # (本地相对路径, 远端路径)
    ("P0_P1_P2_全量销项验收报告.md", f"{ARCH}/reports/P0_P1_P2_全量销项验收报告.md"),
    ("小资金散户策略方案与回测报告.html", f"{ARCH}/reports/小资金散户策略方案与回测报告.html"),
    ("A股个股激进策略回测与稳健性报告.html", f"{ARCH}/reports/A股个股激进策略回测与稳健性报告.html"),
    ("先筛选后回测_个股与ETF筛选方法实证报告.html", f"{ARCH}/reports/先筛选后回测_个股与ETF筛选方法实证报告.html"),
    ("剩余材料补充项与回测改进评估.md", f"{ARCH}/docs/剩余材料补充项与回测改进评估.md"),
    ("回测信息完整性审查与待确认项汇总.md", f"{ARCH}/docs/回测信息完整性审查与待确认项汇总.md"),
    ("local_data_assets_report.md", f"{ARCH}/docs/local_data_assets_report.md"),
    ("项目完成总结.md", f"{ARCH}/docs/项目完成总结.md"),
    ("数据获取改进完成总结报告.md", f"{ARCH}/docs/数据获取改进完成总结报告.md"),
    ("data_processing_summary/data_processing_maintenance_summary.md", f"{ARCH}/docs/data_processing_maintenance_summary.md"),
    ("PIT历史股票池可行性评估.md", f"{ARCH}/docs/PIT历史股票池可行性评估.md"),
    ("output/wudim_data/pit_baostock_basic_probe.csv", f"{ARCH}/data/pit_baostock_basic_probe.csv"),
    ("daily_incremental_merger.py", f"{ARCH}/scripts/daily_incremental_merger.py"),
    ("daily_data_sync.py", f"{ARCH}/scripts/daily_data_sync.py"),
    ("register_daily_sync_task.py", f"{ARCH}/scripts/register_daily_sync_task.py"),
    ("retail_bt/config.py", f"{ARCH}/scripts/retail_bt_config.py"),
    ("retail_bt/engine.py", f"{ARCH}/scripts/retail_bt_engine.py"),
    ("retail_bt/data.py", f"{ARCH}/scripts/retail_bt_data.py"),
    ("retail_bt/screen_and_backtest.py", f"{ARCH}/scripts/retail_bt_screen_and_backtest.py"),
    ("retail_bt/unified_benchmark.py", f"{ARCH}/scripts/unified_benchmark.py"),
    ("retail_bt/unified_11_strategies.py", f"{ARCH}/scripts/unified_11_strategies.py"),
    ("retail_bt/risk_and_target_analysis.py", f"{ARCH}/scripts/risk_and_target_analysis.py"),
    ("retail_bt/bias_analysis.py", f"{ARCH}/scripts/bias_analysis.py"),
    ("retail_bt/survivorship_stress.py", f"{ARCH}/scripts/survivorship_stress.py"),
    ("retail_bt/metadata_and_reproduce.py", f"{ARCH}/scripts/metadata_and_reproduce.py"),
    ("retail_bt/reproduce_all.py", f"{ARCH}/scripts/reproduce_all.py"),
    ("retail_bt/test_p0_fixes.py", f"{ARCH}/scripts/test_p0_fixes.py"),
    ("retail_bt/finalize_docs.py", f"{ARCH}/scripts/finalize_docs.py"),
    ("retail_bt/walk_forward_bootstrap.py", f"{ARCH}/scripts/walk_forward_bootstrap.py"),
    ("retail_bt/vol_target.py", f"{ARCH}/scripts/vol_target.py"),
    ("retail_bt/portfolio_weighting.py", f"{ARCH}/scripts/portfolio_weighting.py"),
    ("retail_bt/execution_sensitivity.py", f"{ARCH}/scripts/execution_sensitivity.py"),
    ("retail_bt/finalize_docs_p1p2.py", f"{ARCH}/scripts/finalize_docs_p1p2.py"),
    ("retail_bt/results/unified_benchmark.json", f"{ARCH}/results/unified_benchmark.json"),
    ("retail_bt/results/unified_benchmark_equity_curves.csv", f"{ARCH}/results/unified_benchmark_equity_curves.csv"),
    ("retail_bt/results/unified_11_strategies.json", f"{ARCH}/results/unified_11_strategies.json"),
    ("retail_bt/results/unified_11_strategies.csv", f"{ARCH}/results/unified_11_strategies.csv"),
    ("retail_bt/results/unified_11_strategies_equity_curves.csv", f"{ARCH}/results/unified_11_strategies_equity_curves.csv"),
    ("retail_bt/results/risk_and_target_report.json", f"{ARCH}/results/risk_and_target_report.json"),
    ("retail_bt/results/risk_and_target_equity_curves.csv", f"{ARCH}/results/risk_and_target_equity_curves.csv"),
    ("retail_bt/results/walk_forward_bootstrap_report.json", f"{ARCH}/results/walk_forward_bootstrap_report.json"),
    ("retail_bt/results/wf_equity_sharpe.csv", f"{ARCH}/results/wf_equity_sharpe.csv"),
    ("retail_bt/results/wf_equity_calmar.csv", f"{ARCH}/results/wf_equity_calmar.csv"),
    ("retail_bt/results/vol_target_report.json", f"{ARCH}/results/vol_target_report.json"),
    ("retail_bt/results/vol_target_equity_curves.csv", f"{ARCH}/results/vol_target_equity_curves.csv"),
    ("retail_bt/results/portfolio_weighting_report.json", f"{ARCH}/results/portfolio_weighting_report.json"),
    ("retail_bt/results/portfolio_weighting_equity_curves.csv", f"{ARCH}/results/portfolio_weighting_equity_curves.csv"),
    ("retail_bt/results/execution_sensitivity_report.json", f"{ARCH}/results/execution_sensitivity_report.json"),
    ("retail_bt/results/execution_sensitivity_equity_curves.csv", f"{ARCH}/results/execution_sensitivity_equity_curves.csv"),
    ("retail_bt/results/target_ladder.json", f"{ARCH}/results/target_ladder.json"),
    ("retail_bt/results/bias_analysis_report.json", f"{ARCH}/results/bias_analysis_report.json"),
    ("retail_bt/results/survivorship_stress_report.json", f"{ARCH}/results/survivorship_stress_report.json"),
    ("retail_bt/results/metadata_audit.json", f"{ARCH}/results/metadata_audit.json"),
    ("retail_bt/results/reproduce_manifest.json", f"{ARCH}/results/reproduce_manifest.json"),
    ("retail_bt/results/finalization_report.json", f"{ARCH}/results/finalization_report.json"),
    ("retail_bt/results/screened_report.json", f"{ARCH}/results/screened_report.json"),
    ("retail_bt/results/stock_aggressive_report.json", f"{ARCH}/results/stock_aggressive_report.json"),
    ("retail_bt/results/stock_robustness_report.json", f"{ARCH}/results/stock_robustness_report.json"),
    ("retail_bt/results/screened_robustness_report.json", f"{ARCH}/results/screened_robustness_report.json"),
    ("retail_bt/results/screened_etf_robustness_report.json", f"{ARCH}/results/screened_etf_robustness_report.json"),
    ("retail_bt/results/final_summary.json", f"{ARCH}/results/final_summary.json"),
    ("retail_bt/results/strategy_metrics.json", f"{ARCH}/results/strategy_metrics.json"),
    ("retail_bt/results/robustness_report.json", f"{ARCH}/results/robustness_report.json"),
    ("retail_bt/results/aggressive_report.json", f"{ARCH}/results/aggressive_report.json"),
    ("retail_bt/results/final_candidates_metrics.json", f"{ARCH}/results/final_candidates_metrics.json"),
    # 同步到 handoff/skill-kit-v1.1/docs/ 便于交接
    ("P0_P1_P2_全量销项验收报告.md", f"{HANDOFF}/P0_P1_P2_全量销项验收报告.md"),
    ("小资金散户策略方案与回测报告.html", f"{HANDOFF}/小资金散户策略方案与回测报告.html"),
    ("A股个股激进策略回测与稳健性报告.html", f"{HANDOFF}/A股个股激进策略回测与稳健性报告.html"),
    ("先筛选后回测_个股与ETF筛选方法实证报告.html", f"{HANDOFF}/先筛选后回测_个股与ETF筛选方法实证报告.html"),
    ("PIT历史股票池可行性评估.md", f"{HANDOFF}/PIT历史股票池可行性评估.md"),
]

SECRET_PATTERNS = ["gh" + "p_", "github" + "_pat_", "gh" + "s_", "gh" + "o_", "gh" + "u_",
                   "gh_" + "token", "Bear" + "er ", "Authori" + "zation:", "Cook" + "ie:",
                   "session" + "id=", "pass" + "word="]


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def scan_secrets(data: bytes) -> List[str]:
    text = data.decode("utf-8", errors="ignore").lower()
    # 排除本脚本自身对模式名的声明
    hits = [p for p in SECRET_PATTERNS if p.lower() in text]
    return hits


def api(method: str, url: str, tok: str, payload: Dict = None, retries: int = 4):
    headers = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "workbuddy-archive"}
    for att in range(retries):
        try:
            r = requests.request(method, url, headers=headers, json=payload, timeout=30)
            if r.status_code in (200, 201, 204):
                return r
            if r.status_code == 404 and method == "GET":
                return r
            if r.status_code >= 500 or r.status_code == 429:
                time.sleep(1.0 * (att + 1))
                continue
            return r
        except Exception:
            time.sleep(1.0 * (att + 1))
    return None


def main():
    tok = sys.stdin.read().strip()
    if not tok:
        print("ERROR: token missing on stdin")
        return 2
    verify_only = "--verify-only" in sys.argv[1:]
    summary = {"repo": REPO, "branch": BRANCH, "verify_only": verify_only,
               "uploaded": [], "skipped": [], "errors": [], "secret_scan": "CLEAN"}
    for local, remote in ([] if verify_only else FILES):
        p = ROOT / local
        if not p.exists():
            summary["skipped"].append({"remote": remote, "reason": "missing_local"})
            continue
        data = p.read_bytes()
        if len(data) > 1_000_000:
            summary["skipped"].append({"remote": remote, "reason": "over_1MB_contents_api"})
            continue
        hits = scan_secrets(data)
        if hits:
            summary["secret_scan"] = "HIT"
            summary["skipped"].append({"remote": remote, "reason": "secret_scan_hit", "patterns": hits})
            continue
        url = f"https://api.github.com/repos/{REPO}/contents/{remote}"
        cur = api("GET", url, tok, {"ref": BRANCH})
        sha = cur.json().get("sha") if cur is not None and cur.status_code == 200 else None
        payload = {"message": f"archive p012 full closure: {remote}",
                   "content": base64.b64encode(data).decode("ascii"),
                   "branch": BRANCH}
        if sha:
            payload["sha"] = sha
        r = api("PUT", url, tok, payload)
        if r is None or r.status_code not in (200, 201):
            summary["errors"].append({"remote": remote, "status": r.status_code if r is not None else None,
                                      "body": (r.text[:200] if r is not None else "network_error")})
            continue
        summary["uploaded"].append(remote)

    # 逐文件 sha 回读校验
    verify = []
    for local, remote in FILES:
        p = ROOT / local
        if not p.exists() or p.stat().st_size > 1_000_000:
            continue
        if any(s.get("remote") == remote and "reason" in s for s in summary["skipped"]):
            continue
        url = f"https://api.github.com/repos/{REPO}/contents/{remote}?ref={BRANCH}"
        r = api("GET", url, tok)
        local_sha = git_blob_sha(p.read_bytes())
        remote_sha = r.json().get("sha") if r is not None and r.status_code == 200 else None
        verify.append((remote, local_sha == remote_sha))
    # 远端 Git Tree 递归枚举确认无遗漏
    remote_paths = set()
    r = api("GET", f"https://api.github.com/repos/{REPO}/git/trees/{BRANCH}?recursive=1", tok)
    if r is not None and r.status_code == 200:
        remote_paths = {x["path"] for x in r.json().get("tree", []) if x.get("type") == "blob"}
    else:
        summary["errors"].append({"remote": "git_tree", "status": r.status_code if r is not None else None})
    expected = {rem for _, rem in FILES if not any(s.get("remote") == rem for s in summary["skipped"])}
    missing_remote = sorted(expected - remote_paths)
    summary["verify"] = {"checked": len(verify), "mismatches": [x[0] for x in verify if not x[1]],
                         "missing_remote": missing_remote,
                         "ALL_MATCH": bool(verify) and all(x[1] for x in verify) and not missing_remote
                                      and not summary["errors"]}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["verify"]["ALL_MATCH"] and summary["secret_scan"] == "CLEAN" else 1


if __name__ == "__main__":
    raise SystemExit(main())

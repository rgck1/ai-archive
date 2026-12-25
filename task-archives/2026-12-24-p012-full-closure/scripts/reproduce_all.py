#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键复现入口（改进9）：按统一 config 顺序重跑核心评估并补齐元数据。

用法：
  python reproduce_all.py            # 统一口径核心脚本（默认，约1-2分钟）
  python reproduce_all.py --full     # 含 46 组筛后回测与个股激进回测（会重写对应报告数据）
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import make_meta, data_fingerprint

BT = Path(__file__).parent
CORE = ["test_p0_fixes.py", "unified_benchmark.py", "unified_11_strategies.py",
        "risk_and_target_analysis.py", "walk_forward_bootstrap.py",
        "vol_target.py", "portfolio_weighting.py", "execution_sensitivity.py",
        "bias_analysis.py", "survivorship_stress.py", "metadata_and_reproduce.py"]
FULL_EXTRA = ["run_backtests.py", "aggressive.py", "stock_aggressive.py",
              "screen_and_backtest.py", "robustness.py", "stock_robustness.py",
              "screened_robustness.py", "screened_etf_robustness.py",
              "final_candidates.py", "final_report_data.py"]


def main():
    ap = argparse.ArgumentParser(description="统一口径一键复现")
    ap.add_argument("--full", action="store_true", help="包含全部历史回测脚本")
    args = ap.parse_args()
    scripts = CORE + (FULL_EXTRA if args.full else [])
    manifest = {"meta": make_meta("reproduce_all.py", {"full": args.full}),
                "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "runs": []}
    for s in scripts:
        t0 = time.time()
        p = subprocess.run([sys.executable, str(BT / s)], cwd=str(BT),
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        elapsed = round(time.time() - t0, 2)
        manifest["runs"].append({"script": s, "exit_code": p.returncode, "seconds": elapsed,
                                 "stdout_tail": p.stdout[-500:], "stderr_tail": p.stderr[-500:]})
        print(f"[{'OK' if p.returncode == 0 else 'FAIL'}] {s} ({elapsed}s)", flush=True)
        if p.returncode != 0:
            print(p.stderr[-1000:])
    manifest["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    manifest["all_ok"] = all(r["exit_code"] == 0 for r in manifest["runs"])
    manifest["data_fingerprint_end"] = data_fingerprint()
    (BT / "results" / "reproduce_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL_OK =", manifest["all_ok"])
    return 0 if manifest["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

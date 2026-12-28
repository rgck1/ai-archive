#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重启全部回测（数据补齐/修复后统一复跑）

按顺序串行执行项目内所有真实回测脚本，逐个记录退出码、耗时与日志，
最终汇总到 backtest_rerun_summary.json。
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "backtest_rerun_logs"
LOG_DIR.mkdir(exist_ok=True)
SUMMARY = ROOT / "backtest_rerun_summary.json"

SCRIPTS = [
    ("ETF替代回测", "etf_replacement_backtest.py"),
    ("ETF完整回测", "complete_etf_backtest.py"),
    ("散户策略批量回测", "retail_bt/run_backtests.py"),
    ("先筛选后回测", "retail_bt/screen_and_backtest.py"),
    ("大盘阶段分类回测", "regime_backtest.py"),
    ("多指数阶段回测", "regime_multi_index_backtest.py"),
    ("游资战法风格回测", "hotmoney_style_backtest.py"),
    ("游资×经典组合回测", "hotmoney_x_classic_backtest.py"),
    ("游资×经典第二阶段", "hotmoney_x_classic_stage2.py"),
    ("游资×经典最终组合", "hotmoney_x_classic_final.py"),
    ("波段操作页回测", "swing_page_backtest.py"),
    ("五维择时完整分析", "output/wudim_data/run_analysis.py"),
]


def main():
    # 清理过期的游资面板缓存，强制基于修复后的股票数据重建
    cache = ROOT / "hotmoney_panel_cache.pkl"
    if cache.exists():
        cache.unlink()
        print("[prep] 已删除过期 hotmoney_panel_cache.pkl，将基于修复后数据重建", flush=True)

    results = []
    t_all = time.time()
    started = datetime.now().isoformat(timespec="seconds")
    print(f"===== 开始重启全部回测 | 共 {len(SCRIPTS)} 项 | {started} =====", flush=True)

    for idx, (label, script) in enumerate(SCRIPTS, 1):
        path = ROOT / script
        log_path = LOG_DIR / f"{idx:02d}_{Path(script).stem}.log"
        if not path.exists():
            results.append({"label": label, "script": script, "status": "missing", "returncode": None, "elapsed": 0})
            print(f"[{idx}/{len(SCRIPTS)}] ⚠️ 缺失 {script}", flush=True)
            continue

        t0 = time.time()
        print(f"[{idx}/{len(SCRIPTS)}] ▶ {label} ({script}) ...", flush=True)
        try:
            with open(log_path, "w", encoding="utf-8") as lf:
                lf.write(f"# {label} | {script}\n# start {datetime.now().isoformat(timespec='seconds')}\n\n")
                lf.flush()
                proc = subprocess.run(
                    [sys.executable, str(path)],
                    cwd=str(ROOT),
                    stdout=lf,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                )
            rc = proc.returncode
        except Exception as e:
            rc = -1
            with open(log_path, "a", encoding="utf-8") as lf:
                lf.write(f"\n[runner error] {type(e).__name__}: {e}\n")
        elapsed = round(time.time() - t0, 1)
        status = "ok" if rc == 0 else "failed"
        results.append({
            "label": label,
            "script": script,
            "status": status,
            "returncode": rc,
            "elapsed": elapsed,
            "log": str(log_path.relative_to(ROOT)),
        })
        print(f"[{idx}/{len(SCRIPTS)}] {'✅' if rc == 0 else '❌'} {label} | rc={rc} | {elapsed}s | 日志 {log_path.name}", flush=True)
        with open(SUMMARY, "w", encoding="utf-8") as sf:
            json.dump({"started": started, "updated": datetime.now().isoformat(timespec="seconds"),
                       "results": results}, sf, ensure_ascii=False, indent=2)

    ok = sum(1 for r in results if r["status"] == "ok")
    fail = sum(1 for r in results if r["status"] == "failed")
    print(f"===== 全部完成 | 成功 {ok} | 失败 {fail} | 总耗时 {round(time.time()-t_all,1)}s =====", flush=True)
    print(f"汇总: {SUMMARY}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""注册/卸载 Windows 每日 09:30 数据同步计划任务。

P0-3：daily_data_sync.py 同步成功后会自动串联 daily_incremental_merger.py，
把前复权日线增量并入回测历史库，并在 logs/data/scheduled_task_alerts.log 记录异常；
注册本任务即同时完成「5源同步 → 回测库合并」全链路（如需跳过合并可加 --no-merge）。

说明：当前 AI 沙箱将 schtasks.exe 列入程序黑名单，无法在沙箱内执行注册；
请在普通 PowerShell / CMD 中以本机 Python 直接运行本脚本完成一次性注册。

用法：
    python register_daily_sync_task.py            # 注册每日 09:30 任务
    python register_daily_sync_task.py --verify   # 查询任务状态
    python register_daily_sync_task.py --uninstall# 卸载任务
"""
import argparse
import subprocess
import sys
from pathlib import Path

TASK_NAME = "WorkBuddy-DailyDataSync"
ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "daily_data_sync.py"
LOG = ROOT / "logs" / "data" / "scheduled_task.log"


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("CMD:", " ".join(cmd))
    if p.stdout.strip():
        print(p.stdout.strip())
    if p.stderr.strip():
        print(p.stderr.strip())
    return p.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--uninstall", action="store_true", help="卸载计划任务")
    ap.add_argument("--verify", action="store_true", help="仅查询计划任务")
    ap.add_argument("--time", default="09:30", help="每日执行时间，默认09:30")
    args = ap.parse_args()

    if args.uninstall:
        return run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
    if args.verify:
        return run(["schtasks", "/Query", "/TN", TASK_NAME, "/V", "/FO", "LIST"])

    LOG.parent.mkdir(parents=True, exist_ok=True)
    # 将计划任务的 stdout/stderr 追加到独立日志，便于留痕
    command = (
        f'"{sys.executable}" "{SCRIPT}" >> "{LOG}" 2>&1'
    )
    return run([
        "schtasks", "/Create", "/TN", TASK_NAME,
        "/SC", "DAILY", "/ST", args.time,
        "/TR", f'cmd /c {command}',
        "/RL", "LIMITED", "/F"
    ])


if __name__ == "__main__":
    sys.exit(main())

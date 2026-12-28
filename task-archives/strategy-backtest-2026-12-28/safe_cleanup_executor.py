#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安全清理执行器
- 基于盘点报告生成待清理清单（删除前必定产出清单）
- 规则：空文件 / 完全重复文件(MD5一致) / 无效文件 / 临时文件
- 保留策略：主副本保留，副本移入隔离区（可恢复），绝不直接 unlink
- 完整记录更新与清理日志（SQLite + 文本日志）
"""

import json
import shutil
import sqlite3
import hashlib
import logging
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
INVENTORY = PROJECT_ROOT / "data_asset_inventory_report.json"
CLEANUP_DIR = PROJECT_ROOT / "data_cleanup"
TRASH_DIR = CLEANUP_DIR / "trash"
LOG_DIR = PROJECT_ROOT / "logs" / "cleanup"
DB_PATH = PROJECT_ROOT / "cleanup_records.db"

for d in (CLEANUP_DIR, TRASH_DIR, LOG_DIR):
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "safe_cleanup.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            h.update(chunk)
    return h.hexdigest()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS cleanup_sessions (
        session_id TEXT PRIMARY KEY, start_time TEXT, end_time TEXT,
        candidates INTEGER, cleaned INTEGER, freed_mb REAL, status TEXT, list_file TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS cleanup_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, file_path TEXT,
        file_size INTEGER, file_hash TEXT, rule_name TEXT, risk_level TEXT,
        action TEXT, destination TEXT, status TEXT, created_at TEXT)""")
    conn.commit()
    conn.close()


def keep_score(path_str: str) -> tuple:
    """分数越高越应保留。优先非备份/暂存目录、非 output.mp4 副本、路径更短。"""
    p = path_str.replace("\\", "/").lower()
    bad_dir = any(k in p for k in ("_stage_upload4", "/backup/", "backup_2026", "trash"))
    is_output_mp4 = p.endswith("/output.mp4")
    depth = p.count("/")
    return (0 if bad_dir else 1, 0 if is_output_mp4 else 1, -depth, p)


def build_cleanup_list():
    inv = json.load(open(INVENTORY, encoding="utf-8"))
    items = []
    seen = set()

    def add(path, size, rule, risk, keep=None, reason=""):
        key = str(path)
        if key in seen:
            return
        if not Path(path).exists():
            return
        seen.add(key)
        items.append({
            "file_path": key,
            "size_bytes": size,
            "size_mb": round(size / 1048576, 4),
            "file_hash": md5_of(Path(path)),
            "rule": rule,
            "risk_level": risk,
            "keep_master": keep,
            "reason": reason
        })

    # 规则1：空文件
    for iss in inv.get("data_quality_issues", []):
        if iss["type"] == "empty_file":
            add(iss["path"], 0, "empty_file", "low", reason="0字节临时测试文件")

    # 规则2：完全重复文件（MD5一致）
    for grp in inv.get("duplicate_files", []):
        files = [f for f in grp["files"] if Path(f["full_path"]).exists()]
        if len(files) < 2:
            continue
        master = max(files, key=lambda f: keep_score(f["full_path"]))
        for f in files:
            if f["full_path"] == master["full_path"]:
                continue
            add(f["full_path"], f["size_bytes"], "duplicate_md5", "low",
                keep=master["full_path"], reason="MD5与主副本完全一致")

    # 规则3：无效/损坏文件与垃圾文件
    invalid_names = {
        "fine_tuning_results.csv": "空CSV（无表头）",
        "_resp_269.json": "无效JSON（空响应）",
        "{})": "异常命名垃圾文件",
    }
    for iss in inv.get("data_quality_issues", []):
        if iss["type"] in ("csv_format_error", "json_format_error", "naming_issue"):
            name = iss["file"]
            add(iss["path"], Path(iss["path"]).stat().st_size,
                "invalid_or_garbage", "low",
                reason=invalid_names.get(name, iss["issue"]))

    # 规则4：临时/缓存文件
    for base in (PROJECT_ROOT / "output", PROJECT_ROOT / "multi_source_backup"):
        for p in base.rglob("*"):
            if p.is_file() and (p.suffix.lower() in (".tmp", ".temp", ".bak") or p.name.startswith("~$")):
                add(p, p.stat().st_size, "temp_file", "low", reason="临时/缓存文件")

    return items


def write_list(items, session_id):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    list_json = CLEANUP_DIR / f"to_cleanup_list_{ts}.json"
    list_md = CLEANUP_DIR / f"to_cleanup_list_{ts}.md"
    payload = {
        "session_id": session_id,
        "generated_time": datetime.now().isoformat(),
        "total_files": len(items),
        "total_size_mb": round(sum(i["size_mb"] for i in items), 2),
        "risk_levels": {r: sum(1 for i in items if i["risk_level"] == r) for r in ("low", "medium", "high")},
        "rules": {r: sum(1 for i in items if i["rule"] == r)
                  for r in sorted({i["rule"] for i in items})},
        "items": items,
    }
    with open(list_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    lines = ["# 待清理清单（删除前确认）", "",
             f"生成时间：{payload['generated_time']}",
             f"候选文件：**{payload['total_files']}**，预计释放：**{payload['total_size_mb']} MB**",
             f"规则分布：{payload['rules']}", "",
             "> 安全机制：所有待清理文件将被移入 `data_cleanup/trash/{session_id}/` 隔离区，不直接删除，随时可恢复。", "",
             "| # | 文件 | 大小(MB) | 命中规则 | 风险 | 保留主文件 |", "|---:|---|---:|---|---|---|"]
    for n, i in enumerate(items, 1):
        rel = str(i["file_path"]).replace(str(PROJECT_ROOT) + "\\", "")
        keep = str(i["keep_master"]).replace(str(PROJECT_ROOT) + "\\", "") if i["keep_master"] else "-"
        lines.append(f"| {n} | {rel} | {i['size_mb']:.3f} | {i['rule']} | {i['risk_level']} | {keep} |")
    with open(list_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return list_json, list_md, payload


def execute(items, session_id):
    """移动至隔离区并记录日志"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    trash_session = TRASH_DIR / session_id
    cleaned, freed = 0, 0
    for i in items:
        src = Path(i["file_path"])
        if not src.exists():
            continue
        rel = src.relative_to(PROJECT_ROOT)
        dst = trash_session / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(src), str(dst))
            cleaned += 1
            freed += i["size_bytes"]
            c.execute("""INSERT INTO cleanup_records
                (session_id, file_path, file_size, file_hash, rule_name, risk_level,
                 action, destination, status, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (session_id, i["file_path"], i["size_bytes"], i["file_hash"],
                 i["rule"], i["risk_level"], "move_to_trash", str(dst), "success",
                 datetime.now().isoformat()))
        except Exception as e:
            logger.error(f"清理失败 {src}: {e}")
            c.execute("""INSERT INTO cleanup_records
                (session_id, file_path, file_size, file_hash, rule_name, risk_level,
                 action, destination, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (session_id, i["file_path"], i["size_bytes"], i["file_hash"],
                 i["rule"], i["risk_level"], "move_to_trash", "", f"failed:{e}",
                 datetime.now().isoformat()))
    conn.commit()
    conn.close()
    return cleaned, freed


def main(confirm=False):
    init_db()
    session_id = f"cleanup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    items = build_cleanup_list()
    list_json, list_md, payload = write_list(items, session_id)
    logger.info(f"待清理清单已生成: {list_json} / {list_md}；共 {len(items)} 个文件，{payload['total_size_mb']} MB")
    if not confirm:
        print(f"DRY-RUN: 待清理 {len(items)} 个文件，{payload['total_size_mb']} MB；清单: {list_md}")
        return payload
    cleaned, freed = execute(items, session_id)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO cleanup_sessions
        (session_id, start_time, end_time, candidates, cleaned, freed_mb, status, list_file)
        VALUES (?,?,?,?,?,?,?,?)""",
        (session_id, payload["generated_time"], datetime.now().isoformat(),
         len(items), cleaned, round(freed / 1048576, 2), "completed", str(list_json)))
    conn.commit()
    conn.close()
    result = {"session_id": session_id, "cleaned": cleaned, "freed_mb": round(freed / 1048576, 2),
              "list_json": str(list_json), "list_md": str(list_md)}
    logger.info(f"清理完成: {cleaned} 个文件移入隔离区，释放 {result['freed_mb']} MB")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == "__main__":
    import sys
    main(confirm="--execute" in sys.argv)

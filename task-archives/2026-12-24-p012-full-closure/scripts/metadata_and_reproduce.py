#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一结果 JSON 元信息补齐与审计（P1-1 / 改进9）。

不改变任何已确认的绩效数值，仅补齐顶层 meta（区间、预热起点、成本模型、
池规模、清洗规则、随机种子、脚本版本、生成时间、数据指纹）。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent))
from config import make_meta

OUT = Path(__file__).parent / "results"
BACKUP = OUT / "_pre_meta_backup"
SKIP = {"chart_data.json", "metadata_audit.json", "reproduce_manifest.json"}


def main():
    BACKUP.mkdir(parents=True, exist_ok=True)
    audit = {}
    for p in sorted(OUT.glob("*.json")):
        if p.name in SKIP:
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            audit[p.name] = {"error": str(e)}
            continue
        if not isinstance(d, dict):
            audit[p.name] = {"skipped": "not_object"}
            continue
        had_meta = "meta" in d and isinstance(d["meta"], dict)
        before = d.get("meta", {}) if had_meta else {}
        unified = make_meta(p.name.replace(".json", ""))
        # 保留原有 meta 的自定义键，补充缺失的统一字段
        merged = dict(unified)
        merged.update(before)
        for k, v in unified.items():
            merged.setdefault(k, v)
        if not had_meta or any(k not in before for k in unified):
            shutil.copy2(p, BACKUP / p.name)
            d["meta"] = merged
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            audit[p.name] = {"status": "patched", "had_meta": had_meta,
                             "added": sorted(set(unified) - set(before))}
        else:
            audit[p.name] = {"status": "already_complete", "had_meta": True}
    (OUT / "metadata_audit.json").write_text(
        json.dumps({"audit": audit, "unified_fields": list(make_meta("audit").keys())},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"元数据审计完成: {len(audit)} 个文件, "
          f"补齐 {sum(1 for v in audit.values() if v.get('status') == 'patched')} 个")
    return audit


if __name__ == "__main__":
    main()

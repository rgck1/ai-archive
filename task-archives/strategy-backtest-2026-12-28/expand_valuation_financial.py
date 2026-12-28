#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0-2：把历史估值/市值与季度财务从 180/114 只扩到主板清洗池 2817 只。
落盘格式与现有 supplement 完全相同：
  output/wudim_data/supplement/valuation_daily/<code>.json  (list[dict])
  output/wudim_data/supplement/financial_sina.json          (dict[code, list[dict]])
支持断点续传；估值与财务分阶段执行，失败重试并记录日志。
"""
import os, json, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
import akshare as ak

ROOT = Path(__file__).resolve().parent
SUP = ROOT / "output" / "wudim_data" / "supplement"
VDIR = SUP / "valuation_daily"
FIN_FILE = SUP / "financial_sina.json"
LOG = ROOT / "logs" / "expand_valuation_financial.log"
LOG.parent.mkdir(exist_ok=True)
VDIR.mkdir(parents=True, exist_ok=True)

LOCK = threading.Lock()
STAT = {"val_ok": 0, "val_skip": 0, "val_fail": 0, "fin_ok": 0, "fin_skip": 0, "fin_fail": 0}


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def codes_pool():
    p = pd.read_pickle(ROOT / "hotmoney_panel_cache.pkl")[["code"]]
    return sorted(p["code"].unique().tolist())


VAL_COLS = ["数据日期", "当日收盘价", "总市值", "流通市值", "总股本",
            "PE(TTM)", "PE(静)", "市净率", "PEG值", "市现率", "市销率"]
FIN_COLS = ["日期", "净资产收益率(%)", "加权净资产收益率(%)", "净利润增长率(%)",
            "主营业务收入增长率(%)", "净资产增长率(%)", "销售毛利率(%)",
            "每股净资产_调整前(元)", "摊薄每股收益(元)", "市盈率(TTM)", "市净率"]


def fetch_value(code, attempt=0):
    out = VDIR / f"{code}.json"
    if out.exists():
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
            if isinstance(old, list) and len(old) >= 2000:
                return "skip"
        except Exception:
            pass
    try:
        df = ak.stock_value_em(symbol=code)
        if df is None or len(df) == 0:
            raise ValueError("empty")
        df = df.copy()
        df["数据日期"] = df["数据日期"].astype(str)
        cols = [c for c in VAL_COLS if c in df.columns]
        recs = df[cols].sort_values("数据日期").to_dict(orient="records")
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, out)
        return "ok"
    except Exception as e:
        if attempt < 2:
            time.sleep(1.0 + attempt * 1.5)
            return fetch_value(code, attempt + 1)
        log(f"  VALUE FAIL {code}: {type(e).__name__}: {str(e)[:100]}")
        return "fail"


def fetch_financial(code, attempt=0):
    try:
        df = ak.stock_financial_analysis_indicator(symbol=code, start_year="2021")
        if df is None or len(df) == 0:
            return code, None
        df = df.copy()
        df["日期"] = df["日期"].astype(str)
        cols = [c for c in FIN_COLS if c in df.columns]
        return code, df[cols].sort_values("日期").to_dict(orient="records")
    except Exception as e:
        if attempt < 2:
            time.sleep(1.0 + attempt * 1.5)
            return fetch_financial(code, attempt + 1)
        log(f"  FIN FAIL {code}: {type(e).__name__}: {str(e)[:100]}")
        return code, None


def main():
    codes = codes_pool()
    log(f"pool={len(codes)}; existing valuation={len(list(VDIR.glob('*.json')))}")
    t0 = time.time()

    # 阶段 1：估值/市值/PE/PB/PEG 全市场
    todo = [c for c in codes if not (VDIR / f"{c}.json").exists() or
            len(json.loads((VDIR / f"{c}.json").read_text(encoding="utf-8"))) < 2000]
    log(f"[VAL] todo={len(todo)}")
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_value, c): c for c in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            with LOCK:
                STAT["val_" + r] += 1
            if i % 200 == 0 or i == len(todo):
                log(f"[VAL] {i}/{len(todo)} ok={STAT['val_ok']} skip={STAT['val_skip']} "
                    f"fail={STAT['val_fail']} elapsed={time.time()-t0:.0f}s")
    log(f"[VAL] DONE ok={STAT['val_ok']} skip={STAT['val_skip']} fail={STAT['val_fail']}")

    # 阶段 2：季度财务指标
    store = json.loads(FIN_FILE.read_text(encoding="utf-8")) if FIN_FILE.exists() else {}
    todo_fin = [c for c in codes if c not in store or not store[c]]
    log(f"[FIN] todo={len(todo_fin)} existing={len(store)}")
    t1 = time.time()
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch_financial, c): c for c in todo_fin}
        for i, fut in enumerate(as_completed(futs), 1):
            code, recs = fut.result()
            with LOCK:
                if recs:
                    store[code] = recs
                    STAT["fin_ok"] += 1
                else:
                    STAT["fin_fail"] += 1
                if i % 100 == 0 or i == len(todo_fin):
                    tmp = FIN_FILE.with_suffix(".tmp")
                    tmp.write_text(json.dumps(store, ensure_ascii=False), encoding="utf-8")
                    os.replace(tmp, FIN_FILE)
                    log(f"[FIN] {i}/{len(todo_fin)} ok={STAT['fin_ok']} fail={STAT['fin_fail']} "
                        f"elapsed={time.time()-t1:.0f}s")
    tmp = FIN_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, FIN_FILE)
    log(f"[FIN] DONE total={len(store)} ok={STAT['fin_ok']} fail={STAT['fin_fail']} "
        f"total_elapsed={time.time()-t0:.0f}s")
    (ROOT / "expand_valuation_financial_result.json").write_text(
        json.dumps({**STAT, "pool": len(codes), "valuation_files": len(list(VDIR.glob("*.json"))),
                    "financial_codes": len(store), "elapsed_sec": round(time.time() - t0, 1)},
                   ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0-1：回补主板日线中全空的 amount / turn / peTTM / pbMRQ / psTTM / pcfNcfTTM。
数据源：
  * 新浪 stock_zh_a_hist_sina : 真实成交额 amount（元）、换手率 turnover（小数→×100 百分比）
  * 本地 supplement/valuation_daily/<code>.json : PE(TTM)、市净率、市销率、市现率
严格保持原有 OHLC / volume / adjustflag / pctChg 与列顺序不变，不改动既有回测口径。
tradestatus / isST 免费源无完整历史逐日值，明确留空并在结果中标注。
"""
import os, json, time, warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
import akshare as ak

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent
STOCK_DIR = ROOT / "output" / "wudim_data" / "mainboard_stocks"
VDIR = ROOT / "output" / "wudim_data" / "supplement" / "valuation_daily"
LOG = ROOT / "logs" / "expand_daily_fields.log"
LOG.parent.mkdir(exist_ok=True)
STAT = {"ok": 0, "skip": 0, "fail": 0}
AMT_ROWS = 0


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def one(code, sym):
    f = STOCK_DIR / f"{code}_daily.csv"
    if not f.exists():
        return "fail", 0
    try:
        df = pd.read_csv(f, dtype={"code": str})
        # 已有真实成交额且覆盖率 > 90% 则跳过（断点续传）
        if "amount" in df.columns and df["amount"].notna().mean() > 0.9:
            return "skip", 0
        sina = ak.stock_zh_a_hist_sina(symbol=sym)
        if sina is None or len(sina) == 0:
            return "fail", 0
        sina = sina.copy()
        sina["date"] = pd.to_datetime(sina["date"]).dt.strftime("%Y-%m-%d")
        sina = sina.drop_duplicates("date").set_index("date")
        idx = df["date"].astype(str)

        amt = idx.map(sina["amount"]) if "amount" in sina.columns else pd.Series(index=df.index, dtype=float)
        if "turnover" in sina.columns:
            turn = idx.map(sina["turnover"]) * 100.0
        else:
            turn = pd.Series(index=df.index, dtype=float)
        df["amount"] = pd.to_numeric(amt, errors="coerce").round(2)
        df["turn"] = pd.to_numeric(turn, errors="coerce").round(4)

        vf = VDIR / f"{code}.json"
        if vf.exists():
            v = json.loads(vf.read_text(encoding="utf-8"))
            vd = pd.DataFrame(v)
            if len(vd) and "数据日期" in vd.columns:
                vd = vd.drop_duplicates("数据日期").set_index("数据日期")
                mapping = {"peTTM": "PE(TTM)", "pbMRQ": "市净率",
                           "psTTM": "市销率", "pcfNcfTTM": "市现率"}
                for col, src in mapping.items():
                    if src in vd.columns:
                        df[col] = pd.to_numeric(idx.map(vd[src]), errors="coerce").round(4)

        tmp = f.with_suffix(".tmp")
        df.to_csv(tmp, index=False, encoding="utf-8")
        os.replace(tmp, f)
        return "ok", int(df["amount"].notna().sum())
    except Exception as e:
        log(f"  FIELD FAIL {code}: {type(e).__name__}: {str(e)[:90]}")
        return "fail", 0


def main():
    global AMT_ROWS
    panel = pd.read_pickle(ROOT / "hotmoney_panel_cache.pkl")[["code"]]
    codes = sorted(panel["code"].unique().tolist())
    # 追加 P0-3 新增的退市股
    existing = {p.stem.replace("_daily", "") for p in STOCK_DIR.glob("*_daily.csv")}
    codes = sorted(set(codes) | (existing - set(codes)))
    log(f"target={len(codes)}; files={len(existing)}; valuation_files={len(list(VDIR.glob('*.json')))}")
    t0 = time.time()
    done = 0
    BATCH = 150
    for b in range(0, len(codes), BATCH):
        chunk = codes[b:b + BATCH]
        try:
            with ProcessPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(one, c, ("sh" if c[0] == "6" else "sz") + c): c for c in chunk}
                for fut in as_completed(futs):
                    try:
                        r, n = fut.result()
                    except Exception as e:
                        r, n = "fail", 0
                        log(f"  WORKER FAIL: {type(e).__name__}: {str(e)[:80]}")
                    STAT[r] += 1
                    AMT_ROWS += n
                    done += 1
        except Exception as e:
            log(f"  BATCH {b} FAIL: {type(e).__name__}: {str(e)[:100]}")
        log(f"[FIELDS] {done}/{len(codes)} {STAT} amt_rows={AMT_ROWS} elapsed={time.time()-t0:.0f}s")
        (ROOT / "expand_daily_fields_progress.json").write_text(
            json.dumps({"done": done, "total": len(codes), **STAT,
                        "elapsed_sec": round(time.time() - t0, 1)}, ensure_ascii=False),
            encoding="utf-8")
    log(f"[FIELDS] DONE {STAT} amt_rows={AMT_ROWS} elapsed={time.time()-t0:.0f}s")
    (ROOT / "expand_daily_fields_result.json").write_text(json.dumps(
        {**STAT, "target": len(codes), "amount_rows_filled": AMT_ROWS,
         "elapsed_sec": round(time.time() - t0, 1),
         "still_empty": ["tradestatus", "isST"],
         "note": "免费源无完整逐日历史 ST 与停牌标记；停牌日可由交易日与持仓日历比对推断"},
        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

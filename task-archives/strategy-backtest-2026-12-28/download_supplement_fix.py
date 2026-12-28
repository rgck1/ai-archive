# -*- coding: utf-8 -*-
"""补跑：可转债快照（数值化）+ 转债日线 + 两融快照（容错）。"""
import os
import json
import time
import datetime as dt
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
SUP = os.path.join(ROOT, "output", "wudim_data", "supplement")
CBD = os.path.join(SUP, "cb_daily")
LOG = os.path.join(ROOT, "logs", "supplement_fix.log")


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url, referer="https://gu.qq.com/", timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
        "Referer": referer})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


import urllib.request


def main():
    import akshare as ak

    # ---- 1. 转债快照（数值化） ----
    log("[cb] snapshot")
    df = ak.bond_cb_realtime_sina()
    for col in ["trade", "settlement", "open", "high", "low", "changepercent"]:
        if col in df.columns:
            df[col] = pd_num(df[col])
    df = df[df["trade"] > 0]
    keep = [c for c in ["symbol", "name", "trade", "settlement", "open", "high",
                        "low", "volume", "amount", "code", "ticktime"] if c in df.columns]
    rows = df[keep].to_dict(orient="records")
    json.dump(rows, open(os.path.join(SUP, "cb_snapshot.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    log(f"[cb] snapshot rows={len(rows)}")

    # ---- 2. 转债日线 ----
    codes = sorted({str(r["code"]).zfill(6) for r in rows})

    def job(c):
        p = os.path.join(CBD, f"{c}.json")
        if os.path.exists(p) and os.path.getsize(p) > 100:
            return 0
        sym = ("sh" if c[0] in "13" else "sz") + c
        url = f"https://ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,320,qfq"
        try:
            d = json.loads(http(url))
            node = d["data"][sym]
            arr = node.get("qfqday") or node.get("day")
            if not arr:
                return 0
            out = [{"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                    "low": r[4], "volume": r[5]} for r in arr]
            json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            return 1
        except Exception as e:
            log(f"  cb {c} ERR {type(e).__name__}: {str(e)[:60]}")
            return 0

    with ThreadPoolExecutor(max_workers=5) as ex:
        k = sum(ex.map(job, codes))
    log(f"[cb] daily saved={k}/{len(codes)}")

    # ---- 3. 两融快照（多日期、容错） ----
    log("[margin]")
    mg = {}
    p = os.path.join(SUP, "margin_sse.json")
    if os.path.exists(p):
        try:
            mg = json.loads(open(p, encoding="utf-8").read())
        except Exception:
            mg = {}
    d = dt.date(2026, 9, 24)
    days = []
    while len(days) < 20:
        if d.weekday() < 5:
            days.append(d.strftime("%Y%m%d"))
        d += dt.timedelta(days=1)
    for ds in days:
        if ds in mg and mg[ds]:
            continue
        for attempt in range(2):
            try:
                dfm = ak.stock_margin_detail_sse(date=ds)
                if dfm is not None and len(dfm) > 0:
                    mg[ds] = dfm.astype(str).to_dict(orient="records")
                    break
            except Exception as e:
                if attempt == 1:
                    log(f"  margin {ds} fail {type(e).__name__}")
                time.sleep(0.4)
    json.dump(mg, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[margin] days={len(mg)}")


def pd_num(s):
    import pandas as pd
    return pd.to_numeric(s, errors="coerce")


if __name__ == "__main__":
    main()

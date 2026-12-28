# -*- coding: utf-8 -*-
"""补齐深市 ETF（159xxx）的 5 分钟线 —— baostock 不支持 sz.159xxx，改用腾讯 mkline。"""
import os
import json
import csv
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output", "wudim_data", "minute_5m")
LOG = os.path.join(ROOT, "logs", "etf_minute_fix.log")


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
        "Referer": "https://gu.qq.com/"})
    return urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")


def job(code):
    p = os.path.join(OUT, f"{code}.csv")
    if os.path.exists(p) and os.path.getsize(p) > 2000:
        return 0
    sym = ("sh" if code[0] in "56" else "sz") + code
    url = f"https://ifzq.gtimg.cn/appstock/app/kline/mkline?param={sym},m5,,320"
    try:
        d = json.loads(http(url))
        node = d["data"][sym]
        arr = node.get("m5") or []
        if not arr:
            return 0
        rows = []
        for r in arr:
            # 腾讯 m5: [datetime, open, close, high, low, volume, ...]
            ts = r[0]              # 202612241345
            dt = f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"
            tm = f"{ts[8:10]}:{ts[10:12]}"
            rows.append([dt, ts + "00000", r[1], r[3], r[4], r[2], r[5], r[6] if len(r) > 6 else "", code])
        if len(rows) < 50:
            return 0
        tmp = p + ".tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "time", "open", "high", "low", "close", "volume", "amount", "code"])
            for r in rows:
                w.writerow(r)
        os.replace(tmp, p)
        return 1
    except Exception as e:
        log(f"  {code} ERR {type(e).__name__}: {str(e)[:70]}")
        return 0


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    etfs = pool["etfs"]
    # 优先补 baostock 失败/缺失的（159/15/16/18 开头）
    todo = []
    for e in etfs:
        p = os.path.join(OUT, f"{e}.csv")
        if not os.path.exists(p) or os.path.getsize(p) < 2000:
            todo.append(e)
    log(f"[etf] 待补 {todo}")
    with ThreadPoolExecutor(max_workers=5) as ex:
        k = sum(ex.map(job, todo))
    log(f"[etf] saved={k}/{len(todo)}")


if __name__ == "__main__":
    main()

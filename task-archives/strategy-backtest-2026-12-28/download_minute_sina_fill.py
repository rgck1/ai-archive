# -*- coding: utf-8 -*-
"""
用新浪源补齐 baostock 失败/黑名单标的的 5 分钟数据。

新浪接口：quotes.sina.cn CN_MarketDataService.getKLineData
  scale=5, datalen=1023 → 约 1023 根 5 分钟 bar ≈ 21 个交易日（近 1 个月）
限制：覆盖期比 baostock 短（baostock 为近 3 个月全量），但足以支撑分钟级策略的
      跨标的一致性验证；文件内标记 source 以便回测时区分。
"""
import os
import json
import csv
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output", "wudim_data", "minute_5m")
LOG = os.path.join(ROOT, "logs", "minute_sina_fill.log")


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def need(code):
    p = os.path.join(OUT, f"{code}.csv")
    if not os.path.exists(p) or os.path.getsize(p) < 2000:
        return True
    try:
        with open(p, encoding="utf-8-sig") as f:
            f.readline()
            last = None
            for line in f:
                last = line
        return last is None or not last.startswith("2026-12")
    except Exception:
        return True


def job(code):
    p = os.path.join(OUT, f"{code}.csv")
    sym = ("sh" if code[0] in ("6", "9", "5") else "sz") + code
    url = (f"https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
           f"?symbol={sym}&scale=5&ma=no&datalen=1023")
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"})
        raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
        arr = json.loads(raw) or []
        if len(arr) < 100:
            return 0
        rows = []
        for r in arr:
            dt, tm = r["day"].split(" ")
            rows.append([dt, dt.replace("-", "") + tm.replace(":", "") + "00000",
                         r["open"], r["high"], r["low"], r["close"], r["volume"],
                         r["amount"], code])
        tmp = p + ".tmp"
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["date", "time", "open", "high", "low", "close",
                        "volume", "amount", "code"])
            for r in rows:
                w.writerow(r)
        os.replace(tmp, p)
        return 1
    except Exception as e:
        log(f"  {code} ERR {type(e).__name__}: {str(e)[:60]}")
        return 0


def main():
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    allc = pool["stocks"] + pool["etfs"]
    todo = [c for c in allc if need(c)]
    log(f"[sina] 待补 {len(todo)}")
    with ThreadPoolExecutor(max_workers=4) as ex:
        k = sum(ex.map(job, todo))
    log(f"[sina] saved={k}/{len(todo)}")
    left = [c for c in allc if need(c)]
    log(f"[sina] 剩余 {len(left)}: {left[:20]}")
    # 统计各标的覆盖交易日数
    import pandas as pd
    cnts = []
    for c in allc:
        p = os.path.join(OUT, f"{c}.csv")
        if os.path.exists(p):
            try:
                df = pd.read_csv(p, encoding="utf-8-sig", usecols=["date"])
                cnts.append((c, df["date"].nunique()))
            except Exception:
                pass
    cnts.sort(key=lambda x: x[1])
    log(f"[sina] 覆盖最少 10 只：{cnts[:10]}")
    log(f"[sina] 覆盖中位数 {cnts[len(cnts)//2][1] if cnts else 0}，最多 {cnts[-1][1] if cnts else 0}")


if __name__ == "__main__":
    main()

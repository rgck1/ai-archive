# -*- coding: utf-8 -*-
"""
ETF 分钟数据补强：
  * 5 分钟：新浪 scale=5  → 近 ~21 个交易日（日内网格、做市近似需要 5 分钟粒度）
  * 15 分钟：新浪 scale=15 → 近 ~68 个交易日（延长样本，用于趋势/择时类验证）
  * 30 分钟：新浪 scale=30 → 近 ~130 个交易日（备用长样本）

输出目录：output/wudim_data/minute_15m/、minute_30m/
已有 baostock 5 分钟的标的不覆盖（其覆盖更完整）。
"""
import os
import json
import csv
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "logs", "minute_multiscale.log")
M5 = os.path.join(ROOT, "output", "wudim_data", "minute_5m")
M15 = os.path.join(ROOT, "output", "wudim_data", "minute_15m")
M30 = os.path.join(ROOT, "output", "wudim_data", "minute_30m")


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sina(code, scale, datalen=1023):
    sym = ("sh" if code[0] in ("6", "9", "5") else "sz") + code
    url = (f"https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
           f"?symbol={sym}&scale={scale}&ma=no&datalen={datalen}")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"})
    raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
    arr = json.loads(raw) or []
    rows = []
    for r in arr:
        dt, tm = r["day"].split(" ")
        rows.append([dt, dt.replace("-", "") + tm.replace(":", "") + "00000",
                     r["open"], r["high"], r["low"], r["close"], r["volume"], r["amount"], code])
    return rows


def job(args):
    code, scale, outdir = args
    p = os.path.join(outdir, f"{code}.csv")
    if os.path.exists(p) and os.path.getsize(p) > 5000:
        return 0
    try:
        rows = sina(code, scale)
        if len(rows) < 50:
            return 0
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
        log(f"  {code} scale{scale} ERR {type(e).__name__}: {str(e)[:50]}")
        return 0


def main():
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    etfs = pool["etfs"]
    stocks = pool["stocks"]
    os.makedirs(M15, exist_ok=True)
    os.makedirs(M30, exist_ok=True)

    # ETF：5/15/30 分钟三档
    for scale, outdir in ((5, M5), (15, M15), (30, M30)):
        with ThreadPoolExecutor(max_workers=4) as ex:
            k = sum(ex.map(job, [(c, scale, outdir) for c in etfs]))
        log(f"[etf] scale{scale} saved={k}/{len(etfs)}")

    # 股票：15 分钟（3 个月）用于延长样本的隔夜/日内策略
    with ThreadPoolExecutor(max_workers=5) as ex:
        k = sum(ex.map(job, [(c, 15, M15) for c in stocks]))
    log(f"[stock] scale15 saved={k}/{len(stocks)}")

    # 统计覆盖
    import pandas as pd
    for d, label in ((M5, "5m"), (M15, "15m"), (M30, "30m")):
        if not os.path.isdir(d):
            continue
        cnts = []
        for f in os.listdir(d):
            if not f.endswith(".csv"):
                continue
            try:
                df = pd.read_csv(os.path.join(d, f), encoding="utf-8-sig", usecols=["date"])
                cnts.append(df["date"].nunique())
            except Exception:
                pass
        if cnts:
            cnts.sort()
            log(f"[{label}] files={len(cnts)} min={cnts[0]} med={cnts[len(cnts)//2]} max={cnts[-1]}")


if __name__ == "__main__":
    main()

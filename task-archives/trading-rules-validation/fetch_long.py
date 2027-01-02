# -*- coding: utf-8 -*-
"""抓取长历史数据：356 只主板样本股(2010-2026, 后复权) + 12 只 ETF(尽量长, 后复权) + 指数(2005-2026)"""
import os, time, json
import pandas as pd
import akshare as ak
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
PX = os.path.join(ROOT, "data", "px")
IDX = os.path.join(ROOT, "data", "idx")
PREV = os.path.join(ROOT, "..", "王文选股_策略深化验证", "data")
os.makedirs(PX, exist_ok=True)
os.makedirs(IDX, exist_ok=True)

ETFS = ["510300", "510500", "159915", "510880", "515080", "512890",
        "510050", "512100", "518880", "511010", "511260", "159901"]
IDXS = ["sh000300", "sh000001", "sh000905", "sz399006", "sh000922", "sh000015"]


def codes():
    a = [f[:-4] for f in os.listdir(os.path.join(PREV, "px")) if f.endswith(".csv") and not f.startswith("_")]
    b = [f[:-4] for f in os.listdir(os.path.join(PREV, "px_ctrl")) if f.endswith(".csv")]
    return sorted(set(a) | set(b))


def fetch_px(sym, start):
    last = None
    for att in range(4):
        try:
            d = ak.stock_zh_a_hist_tx(symbol=sym, start_date=start, end_date="20261231", adjust="hfq")
            d = d[["date", "open", "high", "low", "close", "volume"]].dropna()
            d = d[d.volume > 0].sort_values("date").drop_duplicates("date")
            if len(d) > 50:
                return d
            last = "short %d" % len(d)
        except Exception as e:
            last = str(e)[:80]
        time.sleep(0.6 + 0.7 * att)
    raise RuntimeError(last)


def job(code):
    fp = os.path.join(PX, code + ".csv")
    if os.path.exists(fp) and os.path.getsize(fp) > 500:
        return code, "skip"
    sym = ("sh" if code.startswith("6") else "sz") + code
    try:
        d = fetch_px(sym, "20100101")
        d.to_csv(fp, index=False)
        return code, "ok %d %s" % (len(d), d.date.iloc[0])
    except Exception as e:
        return code, "FAIL " + str(e)[:60]


def job_idx(sym):
    fp = os.path.join(IDX, sym + ".csv")
    if os.path.exists(fp) and os.path.getsize(fp) > 500:
        return sym, "skip"
    for att in range(3):
        try:
            d = ak.index_zh_daily_sina(symbol=sym)
            d = d[["date", "open", "high", "low", "close"]].dropna()
            d.to_csv(fp, index=False)
            return sym, "ok %d %s~%s" % (len(d), d.date.iloc[0], d.date.iloc[-1])
        except Exception as e:
            time.sleep(1 + att)
    return sym, "FAIL"


if __name__ == "__main__":
    t0 = time.time()
    cs = codes()
    tasks = [(c, "20100101") for c in cs] + [(e, "20050101") for e in ETFS]
    fails = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for i, (c, st) in enumerate(ex.map(lambda t: job(t[0]), tasks)):
            r = job.__name__
            if i % 40 == 0:
                print("px %d/%d %.0fs" % (i, len(tasks), time.time() - t0), flush=True)
    # re-run failures once (serial)
    with ThreadPoolExecutor(max_workers=3) as ex:
        res = list(ex.map(job, cs + ETFS))
    fails = [r for r in res if not (r[1].startswith("ok") or r[1] == "skip")]
    print("px done %.0fs, fails=%d" % (time.time() - t0, len(fails)), fails[:10], flush=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        r2 = list(ex.map(job_idx, IDXS))
    print(r2)
    json.dump({"codes": cs, "etfs": ETFS, "fails": [f[0] for f in fails]},
              open(os.path.join(ROOT, "data", "universe.json"), "w"), ensure_ascii=False)
    print("ALL DONE %.0fs" % (time.time() - t0))

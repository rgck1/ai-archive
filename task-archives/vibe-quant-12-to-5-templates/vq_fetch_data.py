#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拉取 VQ 口径所需的全量行情：不复权 OHLCV + 前复权收盘 → vq_data/{code}.csv
列：date, open, high, low, close, volume, amount, adj_close
"""
import time
from pathlib import Path
import pandas as pd
import akshare as ak

OUT = Path(__file__).parent / "vq_data"
OUT.mkdir(exist_ok=True)

INDUSTRY_21 = ["516950","515880","515790","515220","515210","515050","515030","512880","512800",
               "512690","512660","512400","512200","512170","512010","159998","159996","159995",
               "159869","159865","159745"]
GLOBAL_8 = ["159915","160723","513100","162411","159920","515450","515900","161716"]
BANK50 = ["512730","159949","511020","516160"]
DIVMED = ["515100","515080","512890","161126","161716"]
COMMOD = ["160216","161716"]
LD40 = ["515450","515100","515080","513100","512890","159985"]
TRIPLE = ["518880","513100","511090","161119"]
ZH01 = ["515080","161716"]
PENGHUA = ["160613","511260"]
FOURDIM = ["511260","512890","513100","518880"]
ZHESHANG = ["510300","510500","159915","512890","511010","513100","518880"]
BM = ["510300","510500","511010","511260"]
CASH = ["511880"]

ALL = sorted(set(INDUSTRY_21 + GLOBAL_8 + BANK50 + DIVMED + COMMOD + LD40 + TRIPLE + ZH01
                 + PENGHUA + FOURDIM + ZHESHANG + BM + CASH))


def sym(code: str) -> str:
    return ("sh" if code[0] == "5" else "sz") + code


def fetch(code: str, adjust: str, tries: int = 4):
    last = None
    for i in range(tries):
        try:
            df = ak.stock_zh_a_hist_tx(symbol=sym(code), start_date="20050101",
                                       end_date="20261231", adjust=adjust)
            if df is not None and len(df) > 0:
                return df
        except Exception as e:  # noqa
            last = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{code} {adjust} failed: {last}")


def main():
    fails = []
    for i, c in enumerate(ALL, 1):
        dst = OUT / f"{c}.csv"
        if dst.exists() and dst.stat().st_size > 1000:
            print(f"[{i}/{len(ALL)}] {c} skip", flush=True)
            continue
        try:
            raw = fetch(c, "")
            qfq = fetch(c, "qfq")
            raw = raw.rename(columns={"turnover": "turnover"})
            q = qfq[["date", "close"]].rename(columns={"close": "adj_close"})
            m = raw.merge(q, on="date", how="left")
            keep = ["date", "open", "high", "low", "close", "volume", "amount", "adj_close"]
            m = m[keep].copy()
            m["date"] = pd.to_datetime(m["date"]).dt.strftime("%Y-%m-%d")
            m = m.dropna(subset=["open", "close"]).reset_index(drop=True)
            m.to_csv(dst, index=False, encoding="utf-8-sig")
            print(f"[{i}/{len(ALL)}] {c} rows={len(m)} {m.date.iloc[0]}~{m.date.iloc[-1]} "
                  f"adj_na={int(m.adj_close.isna().sum())}", flush=True)
        except Exception as e:  # noqa
            fails.append((c, str(e)))
            print(f"[{i}/{len(ALL)}] {c} FAIL {e}", flush=True)
        time.sleep(0.25)
    print("FAILS:", fails)


if __name__ == "__main__":
    main()

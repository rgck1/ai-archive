# -*- coding: utf-8 -*-
"""
补齐缺失的 5 分钟数据（低并发 + 退避重试，避免 baostock 黑名单）。

同时补：
  * 深市 ETF（sz.159xxx / sz.15xxxx）：baostock 支持则用 baostock，否则用腾讯 m5
  * 沪市 ETF：baostock
"""
import os
import sys
import json
import csv
import time
import random

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "output", "wudim_data", "minute_5m")
LOG = os.path.join(ROOT, "logs", "minute_retry.log")
START, END = "2026-09-25", "2026-12-24"


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def bs_code(code):
    code = str(code).zfill(6)
    if code[0] in ("6", "9") or code.startswith("5"):
        return "sh." + code
    if code[0] in ("0", "3"):
        return "sz." + code
    return "bj." + code


def need(code):
    p = os.path.join(OUT, f"{code}.csv")
    if not os.path.exists(p) or os.path.getsize(p) < 2000:
        return True
    # 检查行数是否足够（覆盖到 12-24）
    try:
        with open(p, encoding="utf-8-sig") as f:
            f.readline()
            last = None
            for line in f:
                last = line
        return last is None or not last.startswith("2026-12")
    except Exception:
        return True


def fetch_baostock(codes):
    import baostock as bs
    lg = bs.login()
    if lg.error_code != "0":
        log(f"[bs] login fail {lg.error_code} {lg.error_msg}")
        return {}
    got = {}
    for code in codes:
        p = os.path.join(OUT, f"{code}.csv")
        for attempt in range(4):
            try:
                rs = bs.query_history_k_data_plus(
                    bs_code(code),
                    "date,time,open,high,low,close,volume,amount",
                    START, END, frequency="5", adjustflag="2")
                rows = []
                while rs.next():
                    rows.append(rs.get_row_data())
                if rs.error_code == "0" and rows:
                    tmp = p + ".tmp"
                    with open(tmp, "w", newline="", encoding="utf-8") as f:
                        w = csv.writer(f)
                        w.writerow(["date", "time", "open", "high", "low", "close",
                                    "volume", "amount", "code"])
                        for r in rows:
                            w.writerow(r + [code])
                    os.replace(tmp, p)
                    got[code] = len(rows)
                    break
                else:
                    log(f"[bs] {code} attempt{attempt} err={rs.error_code} {rs.error_msg[:40]}")
                    time.sleep(3 + attempt * 4)
            except Exception as e:
                log(f"[bs] {code} attempt{attempt} ERR {type(e).__name__}")
                time.sleep(3 + attempt * 4)
        else:
            log(f"[bs] {code} FAILED")
        time.sleep(random.uniform(0.6, 1.4))
    try:
        bs.logout()
    except Exception:
        pass
    return got


def fetch_tencent_m5(code):
    """腾讯 m5：最多 320 根（约 6 个交易日），作为深市 ETF 的替代。"""
    import urllib.request
    sym = ("sh" if code[0] in "56" else "sz") + code
    url = f"https://ifzq.gtimg.cn/appstock/app/kline/mkline?param={sym},m5,,320"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                               "Referer": "https://gu.qq.com/"})
    raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
    d = json.loads(raw)
    arr = d["data"][sym].get("m5") or []
    rows = []
    for r in arr:
        ts = r[0]
        rows.append([f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}", ts + "00000", r[1], r[3], r[4],
                     r[2], r[5], "", code])
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    allc = pool["stocks"] + pool["etfs"]
    todo = [c for c in allc if need(c)]
    log(f"[retry] 待补 {len(todo)}: {todo[:12]} ...")

    # 1) baostock 逐个（串行，避免黑名单），股票 + 沪市 ETF
    bs_list = [c for c in todo if not c.startswith("159")]
    got = fetch_baostock(bs_list)
    log(f"[retry] baostock got {len(got)}/{len(bs_list)}")

    # 2) 深市 ETF 用腾讯
    tx = 0
    for code in [c for c in todo if c.startswith("159")]:
        p = os.path.join(OUT, f"{code}.csv")
        if not need(code):
            continue
        try:
            rows = fetch_tencent_m5(code)
            if len(rows) >= 50:
                tmp = p + ".tmp"
                with open(tmp, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["date", "time", "open", "high", "low", "close",
                                "volume", "amount", "code"])
                    for r in rows:
                        w.writerow(r)
                os.replace(tmp, p)
                tx += 1
        except Exception as e:
            log(f"  tx {code} ERR {type(e).__name__}")
        time.sleep(0.3)
    log(f"[retry] tencent etf saved={tx}")

    # 3) 再检一次
    left = [c for c in allc if need(c)]
    log(f"[retry] 剩余缺失 {len(left)}: {left[:20]}")
    log("[retry] DONE")


if __name__ == "__main__":
    main()

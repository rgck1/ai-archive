# -*- coding: utf-8 -*-
"""
补充分钟级数据集（用于原本不可复现的策略）：
  - 5 分钟线：baostock 主力源，可深挖历史，逐只落盘 CSV
  - 1 分钟线：新浪接口单次上限 1023 根（约 4 个交易日），作为"高频快照"另存

设计要点：
  * 每进程独立 baostock 登录（login/logout 在同进程内串行，避免互相阻塞）
  * 断点续传：已存在的 CSV 跳过
  * 每只写盘后立即 flush，进程异常也不丢已完成数据
"""
import os
import sys
import time
import threading
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT5 = os.path.join(ROOT, "output", "wudim_data", "minute_5m")
OUT1 = os.path.join(ROOT, "output", "wudim_data", "minute_1m")
LOG = os.path.join(ROOT, "logs", "minute_download.log")

START = "2026-09-25"
END = "2026-12-24"


def ensure_dirs():
    for d in (OUT5, OUT1, os.path.dirname(LOG)):
        os.makedirs(d, exist_ok=True)


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def bs_code(code):
    """600519 -> sh.600519 ; 000001 -> sz.000001 ; 688xxx -> sh."""
    code = str(code).zfill(6)
    if code[0] in ("6", "9") or code.startswith("5"):
        return "sh." + code
    if code[0] in ("0", "3"):
        return "sz." + code
    if code[0] == "8":
        return "bj." + code
    return "sh." + code


def fetch_5m(codes):
    import baostock as bs
    lg = bs.login()
    if lg.error_code != "0":
        log(f"[bs] login failed {lg.error_code} {lg.error_msg}")
        return
    ok = 0
    fail = 0
    for code in codes:
        out = os.path.join(OUT5, f"{code}.csv")
        if os.path.exists(out) and os.path.getsize(out) > 2000:
            continue
        try:
            rs = bs.query_history_k_data_plus(
                bs_code(code),
                "date,time,open,high,low,close,volume,amount",
                START, END, frequency="5", adjustflag="2")
            rows = []
            while rs.next():
                rows.append(rs.get_row_data())
            if rs.error_code != "0" or not rows:
                fail += 1
                log(f"[bs] {code} empty err={rs.error_code} {rs.error_msg}")
                continue
            import csv
            tmp = out + ".tmp"
            with open(tmp, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["date", "time", "open", "high", "low", "close", "volume", "amount", "code"])
                for r in rows:
                    w.writerow(r + [code])
            os.replace(tmp, out)
            ok += 1
            if ok % 20 == 0:
                log(f"[bs] ok={ok} fail={fail} last={code}")
        except Exception as e:
            fail += 1
            log(f"[bs] {code} ERR {type(e).__name__}: {e}")
    try:
        bs.logout()
    except Exception:
        pass
    log(f"[bs] shard done ok={ok} fail={fail}")


def fetch_1m_snapshot(codes):
    """新浪 1 分钟：单次上限 1023 根（约 4 个交易日），作为高频快照。"""
    import json
    import urllib.request
    ok = 0
    for code in codes:
        out = os.path.join(OUT1, f"{code}.csv")
        if os.path.exists(out) and os.path.getsize(out) > 500:
            continue
        sym = ("sh" if code[0] in ("6", "9", "5") else "sz") + code
        url = (f"https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
               f"?symbol={sym}&scale=1&ma=no&datalen=1023")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                                       "Referer": "https://finance.sina.com.cn"})
            raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
            arr = json.loads(raw) or []
            if not arr:
                continue
            import csv
            tmp = out + ".tmp"
            with open(tmp, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["datetime", "open", "high", "low", "close", "volume", "amount", "code"])
                for r in arr:
                    w.writerow([r["day"], r["open"], r["high"], r["low"], r["close"],
                                r["volume"], r["amount"], code])
            os.replace(tmp, out)
            ok += 1
            if ok % 20 == 0:
                log(f"[sina1m] ok={ok} last={code}")
        except Exception as e:
            log(f"[sina1m] {code} ERR {type(e).__name__}: {e}")
        time.sleep(0.12)
    log(f"[sina1m] done ok={ok}")


def main():
    ensure_dirs()
    pool_file = os.path.join(ROOT, "minute_universe.json")
    with open(pool_file, encoding="utf-8") as f:
        import json
        pool = json.load(f)
    stocks = pool["stocks"]
    etfs = pool["etfs"]
    allc = stocks + etfs
    log(f"[start] stocks={len(stocks)} etfs={len(etfs)} total={len(allc)}")

    workers = 6
    shards = [[] for _ in range(workers)]
    for i, c in enumerate(allc):
        shards[i % workers].append(c)

    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch_5m, s) for s in shards if s]
        for fu in futs:
            fu.result()
    log(f"[5m] all done in {time.time()-t0:.0f}s")

    # 1 分钟快照（仅对流动性前 120 只，够做高频验证）
    snap = stocks[:120]
    t1 = time.time()
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(fetch_1m_snapshot, snap[i::4]) for i in range(4)]
        for fu in futs:
            fu.result()
    log(f"[1m] snapshot done in {time.time()-t1:.0f}s")

    n5 = len([f for f in os.listdir(OUT5) if f.endswith(".csv")])
    n1 = len([f for f in os.listdir(OUT1) if f.endswith(".csv")])
    log(f"[final] 5m files={n5} 1m files={n1}")


if __name__ == "__main__":
    main()

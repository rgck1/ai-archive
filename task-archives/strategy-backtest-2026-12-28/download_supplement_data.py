# -*- coding: utf-8 -*-
"""
补齐跨品种与基本面数据（覆盖原本不可复现策略的其余数据缺口）：
  1. 历史总市值（百度股市通）→ 小市值 / 低价小市值轮动
  2. 历史 PB / PE（百度股市通）→ PB-ROE / PEG 基本面多因子
  3. 季度财务指标 ROE / 净利增速（新浪）→ PB-ROE / PEG
  4. 可转债实时快照与历史日线（新浪/腾讯）→ 可转债双低
  5. 港股日线（腾讯）→ AH 溢价率
  6. 退市股名单（交易所）→ 缓解幸存者偏差
  7. 两融标的与融券余量快照（交易所）→ 融券多空配对可行性
所有数据落盘到 output/wudim_data/supplement/
"""
import os
import json
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
SUP = os.path.join(ROOT, "output", "wudim_data", "supplement")
LOG = os.path.join(ROOT, "logs", "supplement_download.log")


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url, referer="https://finance.sina.com.cn", timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
        "Referer": referer})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


# --------------------------------------------------------------------------- #
# 1 & 2: 百度股市通历史估值（总市值 / 市净率 / 市盈率）
# --------------------------------------------------------------------------- #
def fetch_baidu_valuation(code, indicators=("总市值", "市净率", "市盈率")):
    import akshare as ak
    out = {}
    for ind in indicators:
        try:
            df = ak.stock_zh_valuation_baidu(symbol=code, indicator=ind, period="近三年")
            if df is None or len(df) == 0:
                continue
            df = df.copy()
            df["date"] = df["date"].astype(str)
            out[ind] = dict(zip(df["date"], df["value"]))
            time.sleep(0.15)
        except Exception as e:
            log(f"  baidu {code} {ind} ERR {type(e).__name__}: {e}")
    return out


# --------------------------------------------------------------------------- #
# 3: 新浪季度财务指标
# --------------------------------------------------------------------------- #
def fetch_sina_financial(code):
    import akshare as ak
    try:
        df = ak.stock_financial_analysis_indicator(symbol=code, start_year="2021")
        if df is None or len(df) == 0:
            return None
        df = df.copy()
        keep = ["日期", "净资产收益率(%)", "加权净资产收益率(%)", "净利润增长率(%)",
                "主营业务收入增长率(%)", "净资产增长率(%)", "销售毛利率(%)",
                "每股净资产_调整前(元)", "每股收益(元)"]
        keep = [c for c in keep if c in df.columns]
        if "日期" in df.columns:
            df["日期"] = df["日期"].astype(str)
            df = df.sort_values("日期")
        return df[keep].to_dict(orient="records")
    except Exception as e:
        log(f"  sina_fin {code} ERR {type(e).__name__}: {e}")
        return None


# --------------------------------------------------------------------------- #
# 5: 港股日线（腾讯）
# --------------------------------------------------------------------------- #
HK_LIST = {
    "00700": "腾讯控股", "00939": "建设银行", "00941": "中国移动", "01299": "友邦保险",
    "02318": "中国平安", "02628": "中国人寿", "00386": "中国石油化工", "00883": "中国海洋石油",
    "01088": "中国神华", "01398": "工商银行", "01810": "小米集团", "02020": "安踏体育",
    "02331": "李宁", "09618": "京东集团", "09988": "阿里巴巴", "03690": "美团",
    "00981": "中芯国际", "01211": "比亚迪股份", "02382": "舜宇光学", "00267": "中信股份",
    "06862": "海底捞", "06060": "众安在线", "06098": " country's", "02269": "药明生物",
}


def fetch_hk(code):
    sym = "hk" + code
    url = (f"https://ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={sym},day,,,640,qfq")
    try:
        d = json.loads(http(url, referer="https://gu.qq.com/"))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day")
        if not arr:
            return []
        rows = []
        for r in arr:
            rows.append({"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                         "low": r[4], "volume": r[5]})
        return rows
    except Exception as e:
        log(f"  hk {code} ERR {type(e).__name__}: {e}")
        return []


# --------------------------------------------------------------------------- #
# 4: 可转债实时快照 + 历史日线
# --------------------------------------------------------------------------- #
def fetch_cb_snapshot():
    import akshare as ak
    try:
        df = ak.bond_cb_realtime_sina()
        df = df[["symbol", "name", "trade", "changepercent", "open", "high", "low",
                 "volume", "amount", "code", "settlement"]].copy()
        df = df[df["trade"] > 0]
        return df.to_dict(orient="records")
    except Exception as e:
        log(f"  cb snapshot ERR {type(e).__name__}: {e}")
        return []


def fetch_cb_history(code):
    """腾讯可转债日线（sh 前缀 110/113/111 等）。"""
    sym = ("sh" if code[0] in "13" else "sz") + code
    url = f"https://ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,320,qfq"
    try:
        d = json.loads(http(url, referer="https://gu.qq.com/"))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day")
        if not arr:
            return []
        return [{"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                 "low": r[4], "volume": r[5]} for r in arr]
    except Exception as e:
        log(f"  cb hist {code} ERR {type(e).__name__}: {e}")
        return []


def main():
    os.makedirs(SUP, exist_ok=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)

    # ---- 标的池 ----
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    stocks = pool["stocks"]
    # 估值与财务只对主池（分钟线 180 只是最高流动性，足够做因子截面）
    val_codes = stocks[:120]

    # 1&2 估值
    log(f"[valuation] start {len(val_codes)} codes")
    val_path = os.path.join(SUP, "valuation_baidu.json")
    val = {}
    if os.path.exists(val_path):
        val = json.load(open(val_path, encoding="utf-8"))
    for i, c in enumerate(val_codes):
        if c in val and len(val[c].get("总市值", {})) > 100:
            continue
        d = fetch_baidu_valuation(c)
        if d:
            val[c] = d
        if (i + 1) % 20 == 0:
            log(f"[valuation] {i+1}/{len(val_codes)} saved={len(val)}")
            json.dump(val, open(val_path, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(val, open(val_path, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[valuation] done codes={len(val)}")

    # 3 财务
    log(f"[financial] start {len(val_codes)} codes")
    fin_path = os.path.join(SUP, "financial_sina.json")
    fin = {}
    if os.path.exists(fin_path):
        fin = json.load(open(fin_path, encoding="utf-8"))
    for i, c in enumerate(val_codes):
        if c in fin and fin[c]:
            continue
        r = fetch_sina_financial(c)
        if r:
            fin[c] = r
        if (i + 1) % 20 == 0:
            log(f"[financial] {i+1}/{len(val_codes)} saved={len(fin)}")
            json.dump(fin, open(fin_path, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(fin, open(fin_path, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[financial] done codes={len(fin)}")

    # 4 转债
    log("[cb] snapshot")
    snap = fetch_cb_snapshot()
    json.dump(snap, open(os.path.join(SUP, "cb_snapshot.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    log(f"[cb] snapshot rows={len(snap)}")
    cb_codes = [str(r["code"]).zfill(6) for r in snap[:120]]
    cb_dir = os.path.join(SUP, "cb_daily")
    os.makedirs(cb_dir, exist_ok=True)
    for i, c in enumerate(cb_codes):
        p = os.path.join(cb_dir, f"{c}.json")
        if os.path.exists(p) and os.path.getsize(p) > 100:
            continue
        rows = fetch_cb_history(c)
        if rows:
            json.dump(rows, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        if (i + 1) % 30 == 0:
            log(f"[cb] hist {i+1}/{len(cb_codes)}")
    log("[cb] hist done")

    # 5 港股
    log(f"[hk] start {len(HK_LIST)}")
    hk = {}
    hk_path = os.path.join(SUP, "hk_daily.json")
    if os.path.exists(hk_path):
        hk = json.load(open(hk_path, encoding="utf-8"))
    for c, name in HK_LIST.items():
        if c in hk and len(hk[c]) > 50:
            continue
        rows = fetch_hk(c)
        if rows:
            hk[c] = {"name": name, "rows": rows}
        time.sleep(0.1)
    json.dump(hk, open(hk_path, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[hk] done codes={len(hk)}")

    # 6 退市名单
    log("[delist]")
    import akshare as ak
    dl = {}
    try:
        sh = ak.stock_info_sh_delist(symbol="全部")
        dl["sh"] = sh.astype(str).to_dict(orient="records")
    except Exception as e:
        log(f"  delist sh ERR {e}")
    try:
        sz = ak.stock_info_sz_delist(symbol="终止上市公司")
        dl["sz"] = sz.astype(str).to_dict(orient="records")
    except Exception as e:
        log(f"  delist sz ERR {e}")
    json.dump(dl, open(os.path.join(SUP, "delisted.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    log(f"[delist] sh={len(dl.get('sh', []))} sz={len(dl.get('sz', []))}")

    # 7 两融融券标的快照（近 10 个交易日）
    log("[margin]")
    mg = {}
    d0 = "20260924"
    for i in range(10):
        d = f"2026{9 + (24 + i - 30) // 30:02d}{(24 + i - 30) % 30 + 1:02d}"
        try:
            df = ak.stock_margin_detail_sse(date=d)
            if df is not None and len(df) > 0:
                mg[d] = df.astype(str).to_dict(orient="records")
        except Exception as e:
            log(f"  margin {d} ERR {type(e).__name__}: {e}")
    json.dump(mg, open(os.path.join(SUP, "margin_sse.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    log(f"[margin] days={len(mg)}")
    log("[supplement] ALL DONE")


if __name__ == "__main__":
    main()

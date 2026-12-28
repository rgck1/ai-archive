# -*- coding: utf-8 -*-
"""扩充港股日线（用于 AH 溢价）：补齐 A/H 双重上市对应的 H 股。"""
import os
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output", "wudim_data", "supplement", "hk_daily")
LOG = os.path.join(ROOT, "logs", "hk_expand.log")

# A/H 双重上市对应的 H 股代码 → 名称
HK_EXTRA = {
    "00939": "建设银行", "02318": "中国平安", "02628": "中国人寿", "03988": "中国银行",
    "00941": "中国移动", "01919": "中远海控", "00857": "中国石油", "00386": "中国石油化工",
    "02883": "中海油服", "01766": "中国中车", "00762": "中国联通", "00728": "中国电信",
    "00914": "海螺水泥", "03990": "中国中铁", "01800": "中国交建", "03311": "中国建筑",
    "01113": "格力电器", "00300": "美的集团", "00723": "京东方", "00694": "上海机场",
    "00753": "中国国航", "01044": "恒安国际", "00267": "中信股份", "00696": "中国民航信息",
    "01772": "赣锋锂业", "00990": "荣民", "00522": "ASMPT", "06188": "中国不动产",
    "03033": "华夏沪港深", "01024": "快手", "09961": "携程", "09868": "小鹏汽车",
    "02015": "理想汽车", "09866": "蔚来", "01810": "小米集团",
    "09988": "阿里巴巴", "09618": "京东集团", "03690": "美团", "00981": "中芯国际",
    "01211": "比亚迪股份", "06862": "海底捞", "02269": "药明生物", "09992": "泡泡玛特",
    "01093": "石药集团", "01919": "中远海控", "00386": "中国石油化工", "00857": "中国石油",
    "06808": "高伟电子", "02238": "广汽", "00175": "吉利汽车", "01293": "华润啤酒",
    "00322": "康师傅", "00151": "中国旺旺", "01787": "泸州老窖", "02331": "李宁",
    "02020": "安踏体育", "00992": "联想集团", "02382": "舜宇光学", "01029": "理想",
    "00144": "招商局港口", "01398": "工商银行", "02628": "中国人寿", "01458": "周黑鸭",
}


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
    p = os.path.join(OUT, f"{code}.json")
    if os.path.exists(p) and os.path.getsize(p) > 200:
        return 0
    sym = "hk" + code
    url = f"https://ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={sym},day,,,640,qfq"
    try:
        d = json.loads(http(url))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day")
        if not arr:
            return 0
        rows = [{"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                 "low": r[4], "volume": r[5]} for r in arr]
        json.dump({"name": HK_EXTRA.get(code, code), "rows": rows},
                  open(p, "w", encoding="utf-8"), ensure_ascii=False)
        return 1
    except Exception as e:
        log(f"  {code} ERR {type(e).__name__}: {str(e)[:60]}")
        return 0


def main():
    os.makedirs(OUT, exist_ok=True)
    codes = sorted({c for c in HK_EXTRA if len(c) == 5 and c.isdigit()})
    log(f"[hk] 待查 {len(codes)}")
    with ThreadPoolExecutor(max_workers=5) as ex:
        k = sum(ex.map(job, codes))
    log(f"[hk] 新增 {k}")
    total = len([f for f in os.listdir(OUT) if f.endswith(".json")])
    log(f"[hk] 目录共 {total} 只")


if __name__ == "__main__":
    main()

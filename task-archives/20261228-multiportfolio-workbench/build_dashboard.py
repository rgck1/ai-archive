# -*- coding: utf-8 -*-
"""把实测快照与雪球池配置注入看板模板，生成独立可打开的 HTML。"""
import datetime as dt
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
POOL_FILE = r"D:\我的工作台\投资工作台_full\src\pool_config_local.json"

with open(os.path.join(HERE, "external_portfolios.json"), "r", encoding="utf-8") as fh:
    snap = json.load(fh)
with open(POOL_FILE, "r", encoding="utf-8") as fh:
    pool = json.load(fh)
pool["total"] = sum(len(pool.get(k) or []) for k in ("core", "watch", "other_watch"))
with open(os.path.join(HERE, "dashboard_template.html"), "r", encoding="utf-8") as fh:
    tpl = fh.read()
with open(os.path.join(HERE, "echarts.min.js"), "r", encoding="utf-8") as fh:
    echarts_js = fh.read()

out = (tpl
       .replace('<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>',
                "<script>" + echarts_js + "</script>")
       .replace("__SNAPSHOT_JSON__", json.dumps(snap, ensure_ascii=False))
       .replace("__POOL_JSON__", json.dumps(pool, ensure_ascii=False))
       .replace("__XQ_READ_AT__", dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

target = os.path.join(HERE, "多平台组合看板.html")
with open(target, "w", encoding="utf-8") as fh:
    fh.write(out)
print("生成:", target, len(out), "bytes")

# -*- coding: utf-8 -*-
"""对 3 张调仓历史长图做 OCR（切片），结果落盘 _oil_ocr.json"""
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

SRC = Path(r"C:\Users\Administrator\.workbuddy\clipboard-images")
FILES = [
    ("r2", "clipboard-2026-12-31T04-29-00-771Z-2f7f2311.jpg"),
    ("r3", "clipboard-2026-12-31T04-29-00-788Z-5c5cd352.jpg"),
    ("r1", "clipboard-2026-12-31T04-29-00-757Z-481ac90e.jpg"),
]
OUT = Path(r"D:\新建文件夹\2026-12-28-00-35-15\_oil_ocr.json")

ocr = RapidOCR()
result = {}
t0 = time.time()
for tag, fn in FILES:
    im = Image.open(SRC / fn).convert("RGB")
    arr = np.array(im.convert("L"))
    nz = np.where(arr.min(axis=1) < 200)[0]
    y_end = int(nz.max()) + 10
    H, W = arr.shape
    y_end = min(y_end, H)
    items = []
    step = 1300
    ov = 80
    y = 0
    while y < y_end:
        y2 = min(y + step + ov, y_end)
        crop = im.crop((0, y, W, y2))
        res, _ = ocr(np.array(crop))
        if res:
            for box, txt, sc in res:
                ys = [p[1] + y for p in box]
                xs = [p[0] for p in box]
                items.append(dict(y=float(min(ys)), x=float(min(xs)), x2=float(max(xs)),
                                  ymid=float(sum(ys) / 4), txt=str(txt), sc=float(sc)))
        y += step
    result[tag] = items
    print(tag, "items", len(items), "y_end", y_end, "sec", round(time.time() - t0, 1), flush=True)

OUT.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
print("saved", OUT)

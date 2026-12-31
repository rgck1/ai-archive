# -*- coding: utf-8 -*-
import json, sys
from PIL import Image
import numpy as np
from rapidocr_onnxruntime import RapidOCR

base = r"D:/Documents/xwechat_files/wxid_ay7e5ao1osod22_61e6/temp/RWTemp/2026-12/5cb264f8b2de8ba406802234cbd8889c/"
names = sys.argv[1].split(",")
ocr = RapidOCR()
out = {}
for i, n in enumerate(names, 1):
    p = base + n
    im = Image.open(p).convert("RGB")
    w, h = im.size
    top = im.crop((0, 0, w, min(h, 1500)))
    res, _ = ocr(np.array(top))
    lines = [r[1] for r in (res or [])]
    out[f"{i:02d}"] = dict(file=n, size=[w, h], top=" | ".join(lines)[:400])
    print(f"{i:02d}", n[:12], f"{w}x{h}", "|", " / ".join(lines)[:160], flush=True)
json.dump(out, open("_oil2/_scan.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

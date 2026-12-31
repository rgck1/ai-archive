# -*- coding: utf-8 -*-
"""批量 OCR：详情页 + 调仓历史长图，逐张缓存到 _oil2/ocr_<tag>.json（可续跑）"""
import json, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

BASE = Path(r"D:/Documents/xwechat_files/wxid_ay7e5ao1osod22_61e6/temp/RWTemp/2026-12/5cb264f8b2de8ba406802234cbd8889c")
OUT = Path("_oil2"); OUT.mkdir(exist_ok=True)
MAP = {
 "h01":"d0053e97c3513fd4e90c41f94591bc54.jpg","h02":"22073275df766b8cf66bcb94f6e5ec13.jpg",
 "h03":"ab4928d697d222d2c01ffee48c423261.jpg","d04":"a6cb16b4297697a4e671e8558efdc1db.png",
 "h05":"eb839a4ceeb33fad73e24d26e8e551e6.jpg","d06":"2efa5e7ab1b3528b28fb75aebca61f57.png",
 "h07":"37e3b31f4d028a9585877318e12d9126.jpg","h08":"956650422195a3decb9cb858fa5d1456.jpg",
 "h09":"b3679a6399e77f43268f7e203aa2796e.jpg","d10":"d273b5f1c9e2e2f2cdda1a07fd7e35dc.png",
 "h11":"14b4fb3c811218667e05ae84f90836f4.jpg","h12":"f732efcbd8ef0aa2d78d870f4ba948ff.jpg",
 "h13":"83d6f045475a1fb0430605b39d2e0122.jpg","d14":"25fcae7b5e934be243d1d688a57ece25.png",
 "h15":"4ab1abd583b8848c6f657ef91ecf7f3c.jpg","h16":"da5f89d1fbdf46c9055b0ab278eea111.jpg",
 "d18":"79ad364882c6d2e0930e165f8de9e2f8.png","h19":"b94c31efe687165c42753e150ba64a11.jpg",
 "h20":"6861f4ab3d81565ecf416454e5667097.jpg","d22":"2c5e9e0e368449279ceaa2706c23cd49.png",
 "h23":"081eaccc8768db53599331477564165a.jpg","h24":"61e68ae9faac395b22b5bf5bd0dad27e.jpg",
 "d26":"d0cea15a2da11643ed5fef3f80c3ceb7.png","h27":"08d818db482c0316166714c8ba6b14f1.jpg",
 "h28":"a014832d0ba291ff906f70d8851b99c9.jpg","d30":"461adda2fe870cbdfc3825b00d7ab8f8.png",
 "h31":"9717f92a0b53d265a4412539d41997dc.jpg","h32":"0a6ed2a33ba27d595e66e409b78a4429.jpg",
 "h33":"03752616f9fc5ed0be9df02e926c930c.jpg","h34":"8823d1c274104cd674284fc98654108e.jpg",
 "h35":"538580303c47a068234cd989d2c94634.jpg","d36":"8d3ccd08cb08bc377cdbf0eb7e5535ec.png",
 "d39":"91bf30a4256cba06c3989e9c9442b9f1.png","h40":"0a055743f600ff24d673bd719f3e4156.jpg",
 "h41":"9f32362a82cc2436422ec6cc071e07b7.jpg","d43":"f65d8b2fab87dd5ae9d4f70e8208d134.png",
 "h44":"9a00703d656f711a139a5153a533d8a1.jpg","h45":"2e366d1ff2647763fdbfcb11d54d23f5.jpg",
 "d47":"10759f0bad6fe687e5e76de4a96a7d24.png",
 "h48":"cf3a8051222f5f3139645fb090507d4b.jpg","h49":"3cc6406ccfb62c7634774b8e5aed65f9.jpg",
 "d50":"c4ae571ceaa7712f469eb1bdecf1fc8f.png","h51":"d08e4ffb440d4b75acd4021a661f0a49.jpg",
 "h52":"661212f30b8236d82cc4e072494b2bff.jpg","h53":"1d1d678a73b895154df17c53cd291ed5.jpg",
 "d54":"e2c50786f0aadd61564225c6bc6338ae.png","h55":"7652d0c8e9a39972e3f3169558baf35b.jpg",
 "h56":"56f7b7f40a695d24ee032ba5e2e530f3.jpg",
}
tags = sys.argv[1].split(",") if len(sys.argv) > 1 else list(MAP)
ocr = RapidOCR()
for tag in tags:
    fp = OUT / f"ocr_{tag}.json"
    if fp.exists():
        print("skip", tag, flush=True); continue
    im = Image.open(BASE / MAP[tag]).convert("RGB")
    arr = np.array(im.convert("L"))
    nz = np.where(arr.min(axis=1) < 200)[0]
    y_end = min(int(nz.max()) + 10 if len(nz) else arr.shape[0], arr.shape[0])
    H, W = arr.shape
    items, y, t0 = [], 0, time.time()
    step, ov = 1300, 80
    while y < y_end:
        y2 = min(y + step + ov, y_end)
        res, _ = ocr(np.array(im.crop((0, y, W, y2))))
        for box, txt, sc in (res or []):
            ys = [p[1] + y for p in box]; xs = [p[0] for p in box]
            items.append(dict(y=float(min(ys)), x=float(min(xs)), x2=float(max(xs)),
                              ymid=float(sum(ys) / 4), txt=str(txt), sc=float(sc)))
        y += step
    json.dump(items, open(fp, "w", encoding="utf-8"), ensure_ascii=False)
    print(tag, f"{W}x{H}", "items", len(items), "y_end", y_end, "sec", round(time.time() - t0), flush=True)
print("DONE", flush=True)

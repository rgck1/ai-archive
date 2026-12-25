#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 faster-whisper 批量转写抖音音频，输出带时间戳的逐字稿。

用法:
  python batch_transcribe.py --src <batch_out目录> --out <输出目录> \
      --model small --device cpu --compute-type int8
"""
import argparse
import glob
import json
import os
import sys
import time
import wave

import numpy as np
from faster_whisper import WhisperModel

# 绕过 av 解码层：直接把 16k 单声道 wav 读成 float32 numpy 数组。
# faster-whisper 对 ndarray 输入不再走 av.open，规避 av 19 的 metadata_errors 兼容问题。
def read_wav_pcm(path: str):
    with wave.open(path, "rb") as wf:
        sr = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sampwidth == 2:
        arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 4:
        arr = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    if channels > 1:
        arr = arr.reshape(-1, channels).mean(axis=1)
    return arr, sr


def fmt_ts(sec: float) -> str:
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="包含 01_*/ 等子目录的 batch_out 目录")
    ap.add_argument("--out", required=True, help="逐字稿输出目录")
    ap.add_argument("--model", default="small", help="tiny/base/small/medium/large-v3")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--compute-type", default="int8")
    ap.add_argument("--language", default="zh")
    ap.add_argument("--beam-size", type=int, default=5)
    args = ap.parse_args()

    # 缓存全部落在 D 盘；国内走 HF 镜像
    for k in ("HF_HOME", "HUGGINGFACE_HUB_CACHE", "XDG_CACHE_HOME"):
        os.environ.setdefault(k, r"D:/Software/hf-cache")
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

    os.makedirs(args.out, exist_ok=True)
    print(f"[{time.strftime('%H:%M:%S')}] 加载模型 {args.model} "
          f"({args.device}/{args.compute_type}) ...", flush=True)
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)
    print(f"[{time.strftime('%H:%M:%S')}] 模型就绪", flush=True)

    dirs = sorted(d for d in glob.glob(os.path.join(args.src, "[0-1][0-9]_*"))
                  if os.path.isdir(d))
    summary = []

    for d in dirs:
        wav = os.path.join(d, "audio16k.wav")
        if not os.path.exists(wav):
            wav = os.path.join(d, "audio.m4a")
        if not os.path.exists(wav):
            print(f"SKIP {os.path.basename(d)}: 无音频", flush=True)
            continue

        name = os.path.basename(d)
        meta_path = os.path.join(d, "meta.json")
        meta = {}
        if os.path.exists(meta_path):
            try:
                meta = json.load(open(meta_path, encoding="utf-8"))
            except Exception:
                pass

        print(f"[{time.strftime('%H:%M:%S')}] 转写 {name} ...", flush=True)
        t0 = time.time()
        try:
            audio_array, sr = read_wav_pcm(wav)
            assert sr == 16000, f"期望 16k wav，实际 {sr}Hz: {wav}"
            segments, info = model.transcribe(
                audio_array,
                language=args.language,
                beam_size=args.beam_size,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )
            segs = []
            lines = []
            for s in segments:
                text = s.text.strip()
                if not text:
                    continue
                segs.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": text})
                lines.append(f"[{fmt_ts(s.start)} --> {fmt_ts(s.end)}] {text}")

            duration = time.time() - t0
            md = [f"# {name} 逐字稿", ""]
            md.append(f"- 作者：{meta.get('author', '')}")
            md.append(f"- 标题：{meta.get('title', '')}")
            md.append(f"- 视频时长：{meta.get('duration_sec', '')} 秒")
            md.append(f"- 识别语言：{info.language}（置信度 {info.language_probability:.3f}）")
            md.append(f"- 转写模型：{args.model} / {args.device} / {args.compute_type}")
            md.append(f"- 转写耗时：{duration:.1f} 秒")
            md.append(f"- 段落数：{len(segs)}")
            md.append("")
            md.append("## 逐字内容")
            md.append("")
            md.extend(lines)
            md.append("")
            md.append("## 纯文本")
            md.append("")
            md.append("".join(s["text"] for s in segs))

            out_md = os.path.join(args.out, f"{name}.txt")
            out_json = os.path.join(args.out, f"{name}.json")
            with open(out_md, "w", encoding="utf-8") as f:
                f.write("\n".join(md))
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump({"dir": name, "author": meta.get("author"),
                           "title": meta.get("title"), "duration_sec": meta.get("duration_sec"),
                           "duration": round(duration, 2), "segments": segs},
                          f, ensure_ascii=False, indent=2)

            print(f"  OK {name}: {len(segs)} 段, {duration:.1f}s", flush=True)
            summary.append({"dir": name, "author": meta.get("author"),
                            "title": meta.get("title"), "segments": len(segs),
                            "duration": round(duration, 2), "status": "ok"})
        except Exception as e:
            print(f"  FAIL {name}: {type(e).__name__}: {e}", flush=True)
            summary.append({"dir": name, "status": "fail", "error": str(e)[:300]})

    with open(os.path.join(args.out, "transcribe_summary.json"), "w", encoding="utf-8") as f:
        json.dump({"model": args.model, "total": len(summary), "results": summary},
                  f, ensure_ascii=False, indent=2)
    print(f"[{time.strftime('%H:%M:%S')}] 完成: {sum(1 for s in summary if s['status']=='ok')}/{len(summary)}",
          flush=True)


if __name__ == "__main__":
    main()

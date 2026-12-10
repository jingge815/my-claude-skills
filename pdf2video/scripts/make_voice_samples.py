#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从当前 TTS 音频自动切出人耳验收样本，不代替人作通过判定。

    python make_voice_samples.py --work <视频工作目录>

覆盖 opening/number/term/polyphone/fastest/slowest/timbre。首次生成
listen_review.json（全部 pending）；人耳听后逐项改 pass，并填写全片一致性结论。
源音频改变会改变文件 sha256，旧签收因此失效。
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import audio_polish  # noqa: E402
import config as cfgmod  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _valid_sentence(page, index):
    return 0 <= index < len(page.get("sent_span") or []) and \
        index < len(page.get("sent_texts") or [])


def _longest_sentence(page):
    spans = page.get("sent_span") or []
    return max(range(len(spans)), key=lambda i: spans[i][1] - spans[i][0]) if spans else None


def _find_number(pages):
    for no, page in sorted(pages.items(), key=lambda kv: int(kv[0])):
        for i, spoken in enumerate(page.get("sent_texts") or []):
            if any(re.search(r"\d", str(o)) and str(r) in spoken
                   for o, r in (page.get("num_map") or [])):
                return int(no), i
    return None


def _find_term(pages):
    for no, page in sorted(pages.items(), key=lambda kv: int(kv[0])):
        for i, spoken in enumerate(page.get("sent_texts") or []):
            if any(re.search(r"[A-Za-z]", str(o)) and str(r) in spoken and str(o) != str(r)
                   for o, r in (page.get("num_map") or [])):
                return int(no), i
    return None


def _find_polyphone(work, pages):
    path = os.path.join(work, "pron_review.json")
    if not os.path.exists(path):
        return None
    review = json.load(open(path))
    for row in review.get("occurrences") or []:
        if row.get("action") != "replace":
            continue
        no, i = int(row["page"]), int(row["sentence_index"])
        if str(no) in pages and _valid_sentence(pages[str(no)], i):
            return no, i
    return None


def _timbre_sentence(pages):
    import numpy as np
    rows = [(int(no), p["mfcc"]) for no, p in pages.items() if int(no) >= 1 and p.get("mfcc")]
    if not rows:
        for no, page in sorted(pages.items(), key=lambda kv: int(kv[0])):
            if int(no) >= 1 and _longest_sentence(page) is not None:
                return int(no), _longest_sentence(page)
        return None
    mat = np.array([v for _, v in rows])
    center = np.median(mat, axis=0)

    def cos(v):
        den = np.linalg.norm(v) * np.linalg.norm(center)
        return float(np.dot(v, center) / den) if den else 0.0

    no, _ = min(rows, key=lambda kv: cos(kv[1]))
    idx = _longest_sentence(pages[str(no)])
    return (no, idx) if idx is not None else None


def main():
    ap = argparse.ArgumentParser(description="生成人耳试听样本与待签收清单")
    ap.add_argument("--work", required=True)
    args = ap.parse_args()
    work = os.path.abspath(args.work)
    tts = json.load(open(os.path.join(work, "tts.json")))
    pages = {k: p for k, p in (tts.get("pages") or {}).items() if p.get("audio")}
    if not pages:
        raise SystemExit("tts.json 没有音频")

    rates = audio_polish.sentence_rates(
        {k: p for k, p in pages.items() if int(k) >= 1})
    if not rates:
        raise SystemExit("没有可切片的句级时间戳")
    fastest = max(rates, key=lambda r: r["rate"])
    slowest = min(rates, key=lambda r: r["rate"])
    selections = {
        "opening": (0, 0) if "0" in pages and _valid_sentence(pages["0"], 0) else None,
        "number": _find_number(pages),
        "term": _find_term(pages),
        "polyphone": _find_polyphone(work, pages),
        "fastest": (fastest["page"], fastest["sentence"]),
        "slowest": (slowest["page"], slowest["sentence"]),
        "timbre": _timbre_sentence(pages),
    }
    missing = [k for k, v in selections.items() if v is None]
    if missing:
        raise SystemExit("无法生成完整试听覆盖：%s；先完成开场/正音/对齐" % missing)

    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    review = {"version": 1, "human_confirmed": False,
              "voice_consistency": "pending", "rate_consistency": "pending",
              "audio_sha256": {no: sha256(os.path.join(work, "audio", p["audio"]))
                               for no, p in pages.items()},
              "samples": [], "timbre_overrides": {}}
    lines = ["# 人耳试听清单", "",
             "逐项听完后修改 listen_review.json；ASR 通过不等于声调、音色和语速通过。", ""]
    for i, (kind, choice) in enumerate(selections.items(), 1):
        no, si = choice
        page = pages[str(no)]
        t0, t1 = page["sent_span"][si]
        t0, t1 = max(0.0, t0 - 0.3), min(float(page["dur"]), t1 + 0.3)
        src = os.path.join(work, "audio", page["audio"])
        name = "voice_sample_%02d_%s.wav" % (i, kind)
        dst = os.path.join(work, name)
        r = subprocess.run([ff, "-y", "-i", src, "-ss", "%.3f" % t0,
                            "-to", "%.3f" % t1, "-ar", "22050", "-ac", "1", dst],
                           capture_output=True)
        if r.returncode != 0:
            raise SystemExit("切样本失败 %s：%s" % (kind, r.stderr[-300:]))
        text = page["sent_texts"][si]
        review["samples"].append({
            "file": name, "sha256": sha256(dst), "page": no, "sentence": si,
            "covers": [kind], "verdict": "pending", "note": "", "text": text,
        })
        lines.append("- `%s`（第 %d 页，%.1fs，%s）" % (name, no, t1 - t0, kind))
        lines.append("  > %s" % text)
        print("写出 %s（第%d页，%.1fs）" % (name, no, t1 - t0))

    lr_path = os.path.join(work, "listen_review.json")
    if os.path.exists(lr_path):
        print("保留已有 listen_review.json；任一源音频或样本哈希变化都会使旧签收失效")
    else:
        cfgmod.atomic_dump(review, lr_path, ensure_ascii=False, indent=1)
    with open(os.path.join(work, "voice_samples_LISTEN.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("试听清单已生成；所有 pending 必须经人耳改为 pass，全片 voice/rate_consistency 也要判定")


if __name__ == "__main__":
    main()

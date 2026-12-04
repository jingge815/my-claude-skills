#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词级强制对齐：合成音频 + 读法文本 → 真实词级时间戳（写回 tts.json）。

**必须在 CosyVoice venv 里跑**（torch/torchaudio/torchaudio.pipelines.MMS_FA）；
tts_narration.py 合成完会自动用该 venv 的 python 子进程调用本脚本，也可手动：
    <CosyVoice>/.venv/bin/python align_words.py --work <视频工作目录> [--only 3,7]

为什么必须：字幕/光标/放大窗的时间基准是词级时间戳。CosyVoice 路径旧实现
只有句级时长是真的、句内按字数比例**估算**——长句误差秒级，是「字幕和播报
不同步」「鼠标对不上解说」的根因。edge 路径的 WordBoundary 也因数字读法
展开对不上原文而整页退回估算。

机制：
  1. torchaudio MMS_FA（多语言强制对齐）+ uroman 罗马化：对每页 wav 按
     读法 token（CJK 单字 + ASCII 连串）对齐出 [起,止] 秒——真实测量，非估算；
  2. textmap 把读法侧时间映射回**原文** token（342 的三百四十二、softmax 的
     搜夫特麦克斯都能对上）——build_timeline.align_words 从此精确命中；
  3. 顺带写进 tts.json 每页（后续脚本消费）：
       sent_texts/sent_span  读法句子的真实时间窗（check_pron ASR 回验的基准）
       speech_span/rate      有效语音区间与语速 字/秒（audio_polish 语速均衡）
       mfcc                  谱统计向量（check_video 音色一致性门禁）
"""

import argparse
import config as cfgmod
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import textmap  # noqa: E402

SENT_END = "。！？；"
# MMS_FA 的 tokenizer 只认拉丁字母与撇号（数字/空格直接 KeyError）——
# 罗马化后剥到只剩 [a-z']；剥空的 token（如「40%」「3.91×」）用占位词，
# 相邻 token 的对齐链条仍能约束它的时间
_ROMAN_KEEP = re.compile(r"[^a-z']")


def _uroman_fn():
    try:
        from uroman import Uroman
        u = Uroman()
        return lambda s: u.romanize_string(s) or ""
    except ImportError:
        raise SystemExit(
            "缺 uroman（MMS_FA 罗马化依赖）：在 CosyVoice venv 里装——\n"
            "  uv pip install --python <CosyVoice>/.venv/bin/python uroman\n"
            "（纯 Python 包，无依赖，不会动 torch）")


def roman_words(tokens, uroman):
    """token → 罗马化小写串；空串用占位（aligner 不接受空词）。"""
    out = []
    for t in tokens:
        r = _ROMAN_KEEP.sub("", (uroman(t) or "").lower())
        out.append(r or "uh")
    return out


def sentence_times(spoken, stok_spans, unit_times):
    """读法句子切分与真实时间窗。返回 (["句文本", ...], [[t0, t1], ...])。

    句末判定：token 与下一 token 之间出现句末标点（。！？；）即收句；
    扫描必须限定在下一 token 起点**之前**，否则会把后续句子的句号误配
    给当前 token。"""
    texts, spans = [], []
    cur_start, t0, t1 = None, None, None
    for i, ((tok, s, e), (off, dur)) in enumerate(zip(stok_spans, unit_times)):
        if cur_start is None:
            cur_start = s
        if t0 is None or off < t0:
            t0 = off
        t1 = max(t1 or 0.0, off + dur)
        nxt = stok_spans[i + 1][1] if i + 1 < len(stok_spans) else len(spoken)
        q = e
        while q < nxt and spoken[q] not in SENT_END:
            q += 1
        if q < nxt or i + 1 == len(stok_spans):
            end = q + 1 if q < nxt else len(spoken)
            texts.append(spoken[cur_start:end])
            spans.append([round(t0, 3), round(t1, 3)])
            cur_start, t0, t1 = None, None, None
    if cur_start is not None:
        texts.append(spoken[cur_start:])
        spans.append([round(t0, 3), round(t1, 3)])
    return texts, spans


def make_aligner(blank=0):
    """CTC 强制对齐 + 按词分组时间跨度。

    不用 bundle.get_aligner()：它按旧版 forced_align 返回 2 值写死解包，
    torchaudio 2.8 起返回 3 值（alignments, ratios, scores）会直接崩——
    这里复刻同一逻辑并兼容两个版本。
    """
    import torch
    from torchaudio.functional import forced_align, merge_tokens

    def align(emission, tokens):
        flat = [t for ts in tokens for t in ts]
        targets = torch.tensor([flat], dtype=torch.int32)
        res = forced_align(emission.unsqueeze(0), targets, blank=blank)
        aligned_tokens, scores = res[0], res[-1]
        spans = merge_tokens(aligned_tokens[0], scores[0].exp())
        out, i = [], 0
        for ts in tokens:
            out.append(spans[i:i + len(ts)])
            i += len(ts)
        return out

    return align


def align_page(waveform, sr, spoken, model_bundle, uroman):
    """对齐一页。返回 (unit_times, stok_spans)。"""
    import torch
    bundle, model, tokenizer, aligner = model_bundle
    if sr != bundle.sample_rate:
        import torchaudio
        waveform = torchaudio.functional.resample(waveform, sr, bundle.sample_rate)
    stok_spans = textmap.tokenize_spans(spoken)
    tokens = [t for t, _, _ in stok_spans]
    words = roman_words(tokens, uroman)
    with torch.no_grad():
        emission, _ = model(waveform)
    token_spans = aligner(emission[0], tokenizer(words))
    wav_dur = waveform.size(1) / bundle.sample_rate
    sec_per_frame = wav_dur / emission.size(1)
    unit_times = []
    for spans_w in token_spans:          # 每词一个 span 列表（bundled 语义）
        if not spans_w:
            unit_times.append((0.0, 0.02))
            continue
        t0 = min(s.start for s in spans_w) * sec_per_frame
        t1 = max(s.end for s in spans_w) * sec_per_frame
        unit_times.append((round(t0, 3), round(max(0.02, t1 - t0), 3)))
    return unit_times, stok_spans


def mfcc_stats(waveform, sr):
    """谱统计向量（均值+标准差拼接）：音色一致性的机械代理指标。"""
    import torch
    import torchaudio
    if sr != 16000:
        waveform = torchaudio.functional.resample(waveform, sr, 16000)
    tf = torchaudio.transforms.MFCC(sample_rate=16000, n_mfcc=20)
    m = tf(waveform)          # (1, n_mfcc, T)
    v = torch.cat([m.mean(dim=2).flatten(), m.std(dim=2).flatten()]).tolist()
    return [round(x, 4) for x in v]


def main():
    ap = argparse.ArgumentParser(description="词级强制对齐（写回 tts.json）")
    ap.add_argument("--work", required=True, help="视频工作目录")
    ap.add_argument("--only", help="只对齐这些页，如 0,3,7")
    ap.add_argument("--check-env", action="store_true", help="只验证依赖可用")
    args = ap.parse_args()

    uroman = _uroman_fn()
    try:
        import torch
        import torchaudio
        bundle = getattr(torchaudio.pipelines, "MMS_FA")
        model = bundle.get_model()
        model.eval()
        tokenizer = bundle.get_tokenizer()
        aligner = make_aligner()
    except Exception as e:
        raise SystemExit("MMS_FA 装载失败（应在 CosyVoice venv 里跑）：%s" % e)
    if args.check_env:
        print("OK torch %s / torchaudio %s / MMS_FA / uroman"
              % (torch.__version__, torchaudio.__version__))
        return
    model_bundle = (bundle, model, tokenizer, aligner)

    work = os.path.abspath(args.work)
    tts_path = os.path.join(work, "tts.json")
    tts = json.load(open(tts_path))
    only = None
    if args.only:
        only = {int(x) for x in re.split(r"[,\s]+", args.only) if x.strip().isdigit()}

    n_done, n_fail = 0, 0
    for key in sorted(tts["pages"], key=lambda k: int(k)):
        if only is not None and int(key) not in only:
            continue
        p = tts["pages"][key]
        if not p.get("audio") or not p.get("spoken"):
            continue
        wav = os.path.join(work, "audio", p["audio"])
        try:
            import torchaudio
            waveform, sr = torchaudio.load(wav)
            if waveform.size(0) > 1:
                waveform = waveform.mean(dim=0, keepdim=True)
            unit_times, stok_spans, *_ = align_page(
                waveform, sr, p["spoken"], model_bundle, uroman)
            words = textmap.word_times(p["text"], p["spoken"], unit_times)
            if not words:
                raise RuntimeError("映射回原文失败")
            sent_texts, sent_span = sentence_times(p["spoken"], stok_spans, unit_times)
            speech0 = min(off for off, _ in unit_times)
            speech1 = max(off + dur for off, dur in unit_times)
            dur = waveform.size(1) / sr
            p.update({
                "words": words, "aligner": "mms_fa",
                "sent_texts": sent_texts, "sent_span": sent_span,
                "speech_span": [round(speech0, 3), round(speech1, 3)],
                "rate": round(sum(len(t) for t, _, _ in stok_spans)
                              / max(0.1, speech1 - speech0), 3),
                "mfcc": mfcc_stats(waveform, sr),
                "wav_dur": round(dur, 3),
            })
            lead_sil = speech0
            tail_sil = dur - speech1
            note = ""
            if lead_sil > 1.2 or tail_sil > 1.5:
                note = "（首/尾静音 %.1f/%.1fs 偏长）" % (lead_sil, tail_sil)
            print("第%2s页：%d token，语音 %.2f–%.2f / %.2fs，语速 %.2f 字/s%s"
                  % (key, len(words), speech0, speech1, dur, p["rate"], note))
            n_done += 1
        except Exception as e:
            import traceback
            p["aligner"] = "failed"
            p["align_error"] = str(e)
            print("第%2s页：对齐失败——%s\n%s" % (key, e, traceback.format_exc()))
            n_fail += 1

    tts["align"] = {"backend": "mms_fa", "pages_done": n_done, "pages_failed": n_fail}
    cfgmod.atomic_dump(tts, tts_path, ensure_ascii=False, indent=1)
    print("对齐完成：%d 页成功，%d 页失败 → %s" % (n_done, n_fail, tts_path))
    if n_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

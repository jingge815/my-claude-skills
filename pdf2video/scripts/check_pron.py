#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读音回验：把合成音频用 whisper 转写回来，与预期读法比对（ASR 闭环）。

**在 CosyVoice venv 里跑**（openai-whisper 已装）：
    <CosyVoice>/.venv/bin/python check_pron.py --work <视频工作目录> [--all]

回验对象（默认只验有风险的句子，--all 全量）：
  - 含英文术语的句子（softmax/Transformer 这类读法风险最高）；
  - 原文与读法有差异的句子（数字读法归一化/正音替换发生处）。

比对：whisper 转写 vs 预期读法的字符相似度（difflib），英文 token 单独查
在场（允许近似）。低于阈值 → 打印「预期 vs 实际」，exit 1；人工判断后：
补 pron.json 条目 → tts --only <页> 重合成 → 重跑本脚本清零。

门禁语义：读音校对从「人耳抽查」变成「逐句机器回验」——softmax 念错、
342 没念三百四十二，都会被抓住，不再依赖运气。ASR 自身会错报，结论以
打印的对照为准人工确认。
"""

import argparse
import difflib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import textmap  # noqa: E402

SENT_SPLIT = re.compile(r"(?<=[。！？；])")
ASCII_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9\-]{1,}")
_STRIP = re.compile(r"[\s，。！？；：、,.!?;:（）()《》\"\"''—…·'\"]+")


def norm(s):
    return _STRIP.sub("", s or "").lower()


def token_heard(tok, heard):
    """英文 token 是否在转写里（精确在场或滑窗近似 ≥0.72）。"""
    t = tok.lower()
    if t in heard:
        return True
    n = len(t)
    for i in range(0, max(1, len(heard) - n + 1)):
        w = heard[i:i + n + 2]
        if abs(len(w) - n) <= 2 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.72:
            return True
    return False


def phrase_heard(phrase, heard):
    """中文读法短语在场（数字读法/正音替换的读后文本，如「三百四十二」）。"""
    p_ = norm(phrase)
    if not p_:
        return True
    if p_ in heard:
        return True
    n = len(p_)
    for i in range(0, max(1, len(heard) - n + 1)):
        w = heard[i:i + n]
        if difflib.SequenceMatcher(None, p_, w).ratio() >= 0.8:
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description="读音 ASR 回验")
    ap.add_argument("--work", required=True)
    ap.add_argument("--model", default="small", help="whisper 模型（tiny/small/medium）")
    ap.add_argument("--sim", type=float, default=0.65,
                    help="句子相似度警戒线（低于它只警告）")
    ap.add_argument("--hard-sim", type=float, default=0.45,
                    help="句子相似度硬线（低于它报错——念的内容都不对）")
    ap.add_argument("--all", action="store_true", help="全量句子都回验")
    args = ap.parse_args()

    work = os.path.abspath(args.work)
    tts_path = os.path.join(work, "tts.json")
    tts = json.load(open(tts_path))

    import whisper
    model = whisper.load_model(args.model)
    import torch
    import torchaudio

    n_check, n_bad = 0, 0
    report = []
    for key in sorted(tts["pages"], key=lambda k: int(k)):
        p = tts["pages"][key]
        if not p.get("audio") or not p.get("sent_texts"):
            continue
        wav = os.path.join(work, "audio", p["audio"])
        if not os.path.exists(wav):
            continue
        wave, sr = torchaudio.load(wav)
        if wave.size(0) > 1:
            wave = wave.mean(dim=0, keepdim=True)
        orig_sents = [s for s in SENT_SPLIT.split(textmap.base_clean(p["text"]))
                      if s.strip()]
        for i, (sp, span) in enumerate(zip(p["sent_texts"], p["sent_span"])):
            orig = orig_sents[i] if i < len(orig_sents) else ""
            orig_join = "".join(textmap.tokenize(orig))
            risky = bool(ASCII_TOKEN.search(sp)) \
                or "".join(textmap.tokenize(sp)) != orig_join \
                or re.search(r"\d", sp)            # P3：含数字句强制回验
            if not (args.all or risky):
                continue
            t0 = max(0.0, span[0] - 0.25)
            t1 = min(wave.size(1) / sr, span[1] + 0.25)
            seg = torchaudio.functional.resample(
                wave[:, int(t0 * sr):int(t1 * sr)], sr, 16000)
            heard = model.transcribe(
                seg[0].numpy(), language="zh", fp16=False,
                initial_prompt="以下是普通话讲解，请用简体中文转写。")["text"]
            h, e = norm(heard), norm(sp)
            sim = difflib.SequenceMatcher(None, e, h).ratio()
            toks = sorted({m.group(0) for m in ASCII_TOKEN.finditer(sp)})
            missing = [t for t in toks if not token_heard(t, h)]
            # 数字读法/正音替换的读后文本（三百四十二/搜夫特麦克斯）单独查在场
            readings = [str(r) for o, r in (p.get("num_map") or [])
                        if str(r) and str(r) in sp]
            readings += [str(r) for o, r in (p.get("pron_map") or [])
                         if str(r) and str(r) in sp]
            miss_rd = [r for r in readings if not phrase_heard(r, h)]
            # P3：句长自适应——预期 n 字里错 1 字的相似度 ≈ 1-2/n，
            # 固定 hard_sim 会让 40 字句吞掉单字错。按「错≥2 字」折算：
            n_e = max(4, len(e))
            hard_ad = max(args.hard_sim, 1 - 2.2 / n_e)
            # 双向 diff：转写有而预期没有的连续插入段（幻觉添词，如多念「会后」）
            inserts = []
            sm = difflib.SequenceMatcher(None, e, h)
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag in ("insert", "replace") and j2 - j1 >= 2:
                    frag = h[j1:j2]
                    if re.search(r"[\u4e00-\u9fff\d]", frag) and frag not in e:
                        inserts.append(frag)
            bad = bool(missing) or bool(miss_rd) or bool(inserts) or sim < hard_ad
            warn = not bad and sim < args.sim
            n_check += 1
            item = {"page": int(key), "i": i, "sim": round(sim, 3),
                    "terms": toks, "missing": missing, "missing_readings": miss_rd,
                    "inserts": inserts[:4], "hard_sim_used": round(hard_ad, 3),
                    "expected": sp, "heard": heard.strip()}
            report.append(item)
            if bad:
                n_bad += 1
                item["verdict"] = "bad"
                print("第%2s页 句%02d ✗ 相似度 %.2f 缺术语 %s 缺读法 %s 多念 %s"
                      % (key, i, sim, missing, miss_rd, inserts[:2]))
                print("    预期：%s" % sp[:60])
                print("    实际：%s" % heard.strip()[:60])
            elif warn:
                item["verdict"] = "warn"
                print("第%2s页 句%02d ⚠ 相似度 %.2f（术语与读法都在场，"
                      "多为 ASR 笔误；不放心可人耳抽听）" % (key, i, sim))
    # P3b：人工放行写独立 pron_overrides.json——重跑本脚本不覆盖判定。
    # override 键 "页:i"，值 {"verdict":"ok","note":...}；命中即改为 ok。
    ov_p = os.path.join(work, "pron_overrides.json")
    ovr = json.load(open(ov_p)) if os.path.exists(ov_p) else {}
    n_ov = 0
    for it in report:
        k = "%d:%d" % (it["page"], it["i"])
        if k in ovr and it.get("verdict") == "bad":
            it["verdict"] = "ok"
            it["override_note"] = ovr[k].get("note", "")
            n_ov += 1
    report2 = report
    json.dump(report2, open(os.path.join(work, "pron_check.json"), "w"),
              ensure_ascii=False, indent=1)
    n_bad = sum(1 for x in report2 if x.get("verdict") == "bad")
    n_warn = sum(1 for x in report2 if x.get("verdict") in ("warn", "bad"))
    print("读音回验：%d 句检查，%d 句硬错（缺术语/缺读法/内容不对），%d 句警告；"
          "硬错对照上面「预期 vs 实际」：真读错→补 pron.json 后 tts --only 重合成，"
          "ASR 误报→写 pron_overrides.json（{\"页:i\":{\"verdict\":\"ok\",\"note\":\"\"}}）放行（%d 条已放行）→ pron_check.json"
          % (n_check, n_bad, n_warn - n_bad, n_ov))
    if n_bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

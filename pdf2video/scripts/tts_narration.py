#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐页旁白 TTS：合成每页解说音频 + 词级时间戳（字幕与动画的时间基准）。

- 主播音走模板配置（config [voice]：cosyvoice 本地 / edge 兜底）；
- CosyVoice：**整页一次合成 + 固定 seed + 固定声音配置**（减少漂移，不代替
  人耳验收），词级时间戳由 align_words.py 强制对齐提供——合成完自动跑；
- 多音字先经 pron_review.json 逐处语境审核；冷开场由 opening.json 提供；
- 定向重合成禁止跨后端/声音配置，避免一页变成另一个人的声音；
- edge：WordBoundary 词级时间戳经 textmap 映射回**原文** token；
- 两条路径的 words 都以原文 token 为键：build_timeline.align_words 精确命中，
  不再退回字数比例估算（旧版音字不同步的根因）；
- 顺带做 TTS 文本清洗（强调标记/数字读法归一化/正音表）与英文术语盘点
  （terms.json：每个术语出现的页，供逐词定读法）。

用法：
    python3 tts_narration.py --content content.json --out <视频工作目录>
    python3 tts_narration.py --content c.json --out . --only 3,7   # 只重合成这几页
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as cfgmod  # noqa: E402
import num_norm  # noqa: E402
import pron_norm  # noqa: E402
import textmap  # noqa: E402

TERM_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{1,}")

# clean_for_tts 的工作目录（正音表 <work>/pron.json 在 main 里注入）
_WORK_DIR = [None]


def clean_for_tts(text):
    """TTS 输入清洗：强调标记、引用标记、数字读法归一化、正音、空白。

    返回 (读法文本, [(原文, 读法), ...])——数字映射进 tts.json 的 num_map、
    正音映射进 pron_map，各自溯源核对。
    """
    text = textmap.base_clean(text)
    # 正音表必须先于数字归一化：num_norm 把 80ms→八十ms 后，'80ms' 键永不命中
    spoken, pron_map = pron_norm.clean_for_tts(text, _WORK_DIR[0])
    spoken, num_map = num_norm.clean_for_tts(spoken)
    return spoken, num_map + pron_map


def _wb_to_unit_times(spoken, wb_words):
    """edge WordBoundary 词时间 → textmap 单位时间（CJK 单字 + ASCII 连串）。

    WordBoundary 的事件词不含标点空白、时间连续，按各自字符数铺到同一条
    累计字符轴上分段线性插值。"""
    stoks = textmap.tokenize(spoken)
    if not stoks or not wb_words:
        return None
    axis_t, axis_c = [0.0], [0]
    for w in wb_words:
        axis_c.append(axis_c[-1] + max(1, len(w["t"])))
        axis_t.append(w["off"] + w["dur"])
    total = sum(len(t) for t in stoks)
    axis_c[-1] = max(axis_c[-1], total)

    def at(c):
        import bisect
        i = bisect.bisect_right(axis_c, min(c, axis_c[-1])) - 1
        i = max(0, min(i, len(axis_c) - 2))
        c0, c1 = axis_c[i], axis_c[i + 1]
        u = (min(c, axis_c[-1]) - c0) / max(1e-6, c1 - c0)
        return axis_t[i] + (axis_t[i + 1] - axis_t[i]) * u

    c0 = 0
    times = []
    for t in stoks:
        t0, t1 = at(c0), at(c0 + len(t))
        times.append((round(t0, 3), round(max(0.02, t1 - t0), 3)))
        c0 += len(t)
    return times


async def synth_page(text, voice, out_mp3, page_no, attempts=3):
    import edge_tts
    last_err = None
    for i in range(attempts):
        try:
            comm = edge_tts.Communicate(
                text, voice["name"], rate=voice["rate"],
                pitch=voice["pitch"], volume=voice["volume"],
                boundary="WordBoundary")
            audio, words = [], []
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    audio.append(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({"t": chunk["text"],
                                  "off": round(chunk["offset"] / 1e7, 3),
                                  "dur": round(chunk["duration"] / 1e7, 3)})
            if not audio:
                raise RuntimeError("合成返回空音频")
            with open(out_mp3, "wb") as f:
                f.write(b"".join(audio))
            return words
        except Exception as e:  # 网络抖动重试
            last_err = e
            await asyncio.sleep(2 * (i + 1))
    raise SystemExit("TTS 合成失败（第%d页）：%s" % (page_no, last_err))


def probe_dur(ff, path):
    import subprocess
    r = subprocess.run([ff, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise SystemExit("读不到音频时长：%s" % path)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def _edge_profile(voice):
    return {"backend": "edge", "name": voice.get("name"), "rate": voice.get("rate"),
            "pitch": voice.get("pitch"), "volume": voice.get("volume")}


def _check_voice_profiles(tts):
    pages = [p for p in (tts.get("pages") or {}).values() if p.get("audio")]
    missing = [k for k, p in (tts.get("pages") or {}).items()
               if p.get("audio") and not p.get("voice_profile")]
    if missing:
        raise SystemExit("第 %s 页缺 voice_profile，无法证明全片同一声音配置；"
                         "旧产物需全量重合成" % ",".join(missing))
    profiles = {json.dumps(p["voice_profile"], ensure_ascii=False, sort_keys=True)
                for p in pages}
    if len(profiles) > 1:
        raise SystemExit("检测到混用音色/后端/克隆参考音：逐页 voice_profile 不一致；"
                         "统一配置后全量重合成，不要只保留部分旧页")
    if profiles:
        tts["voice_profile"] = json.loads(next(iter(profiles)))


def main():
    ap = argparse.ArgumentParser(description="逐页旁白 TTS（含词级时间戳）")
    ap.add_argument("--content", required=True)
    ap.add_argument("--out", required=True, help="视频工作目录")
    ap.add_argument("--config", help="覆盖模板配置的 toml")
    ap.add_argument("--voice-name", help="临时换主播音（如 zh-CN-XiaoyiNeural）")
    ap.add_argument("--only", help="只重合成这些页，如 3,7")
    args = ap.parse_args()

    cfg = cfgmod.load(args.config)
    voice = dict(cfg["voice"])
    if args.voice_name:
        voice["name"] = args.voice_name

    content = json.load(open(args.content))
    narration = content["narration"]
    if isinstance(narration, list):
        narration = {str(i + 1): t for i, t in enumerate(narration)}
    n_pages = len(content["pages"])

    out_dir = os.path.abspath(args.out)
    audio_dir = os.path.join(out_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    _WORK_DIR[0] = out_dir

    import opening_review
    import pron_review
    opening = opening_review.load_opening(out_dir, cfg, content)
    pron_errors = pron_review.validate_review(content, opening, out_dir, check_table=True)
    if pron_errors:
        raise SystemExit("多音字合成前审核未通过：\n- " + "\n- ".join(pron_errors[:20])
                         + "\n先运行 pron_review.py 生成/刷新并逐处确认读音")

    # 正音表（<work>/pron.json，制作 agent 维护）+ 疑似多音字扫描报告
    pron_table = pron_norm.load_table(out_dir)
    if pron_table:
        shown = "、".join("%s→%s" % kv for kv in list(pron_table.items())[:8])
        print("[正音] pron.json 生效 %d 条：%s%s"
              % (len(pron_table), shown, "…" if len(pron_table) > 8 else ""))
    poly_hits = []
    for t in list(narration.values()) + [opening]:
        for h in pron_norm.scan_polyphones(t or ""):
            if h not in poly_hits:
                poly_hits.append(h)
    if poly_hits:
        print("[正音] 疑似多音字上下文 %d 处（读错就往 pron.json 补一条后 --only 重合成）："
              % len(poly_hits))
        for h in poly_hits[:15]:
            print("    …%s…" % h)
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()

    only = None
    if args.only:
        tokens = [x for x in re.split(r"[,\s]+", args.only.strip()) if x]
        if not tokens or any(not re.fullmatch(r"\d+", x) for x in tokens):
            raise SystemExit("--only 只能是逗号分隔的页码，如 0,3,7")
        only = {int(x) for x in tokens}
        invalid = only - set(range(n_pages + 1))
        if invalid:
            raise SystemExit("--only 含越界页码：%s" % sorted(invalid))
    tts_path = os.path.join(out_dir, "tts.json")
    tts = json.load(open(tts_path)) if os.path.exists(tts_path) else {"voice": voice, "pages": {}}
    previous_backend = tts.get("backend")

    backend = cfg.get("voice", {}).get("backend", cfg.get("backend", "cosyvoice"))
    if only and previous_backend and backend != previous_backend:
        raise SystemExit("定向重合成不能从 %s 换到 %s；换后端必须全片统一重合成"
                         % (previous_backend, backend))
    cosy_result = None
    repo_py = None
    if backend == "cosyvoice":
        from cosyvoice_backend import find_repo_python
        repo_py = cfg.get("voice", {}).get("cosy", {}).get("python") or find_repo_python()
        if not repo_py or not os.path.exists(repo_py):
            if only and previous_backend == "cosyvoice":
                raise SystemExit("定向重合成找不到 CosyVoice；禁止退回 edge 造成单页音色突变")
            print("[TTS] 找不到 CosyVoice 环境，全片统一退回 edge-tts")
            backend = "edge"
        else:
            # 整批走子进程作业（CosyVoice 独立 venv，一次装载整批合成）。
            # --only 时只把目标页发给批量后端：全量发页会让"定向重合成"
            # 变成暗藏的全量重合成（数小时），且未列入页的 wav 被新录音覆盖
            # 而 tts.json 时间戳仍旧——音画错位
            _scope = only or set(range(1, n_pages + 1))
            pages = []
            cosy = cfg.get("voice", {}).get("cosy", {})
            page_speed = cosy.get("page_speed", {}) or {}
            page_seed = cosy.get("page_seed", {}) or {}

            def _job_page(no, text):
                item = {"no": no, "text": clean_for_tts(text)[0]}
                override = page_speed.get(str(no), page_speed.get(no))
                if override is not None:
                    item["speed"] = float(override)
                seed_override = page_seed.get(str(no), page_seed.get(no))
                if seed_override is not None:
                    item["seed"] = int(seed_override)
                return item

            if opening and (only is None or 0 in only):
                pages.append(_job_page(0, opening))
            pages += [_job_page(n, narration.get(str(n), ""))
                      for n in sorted(_scope) if n > 0]
            job = {"pages": pages,
                   "out_dir": out_dir,
                   "speaker": cosy.get("speaker", "中文女"),
                   "threads": int(cosy.get("threads", 96)),
                   "speed": float(cosy.get("speed", 1.0)),
                   "model_dir": cosy.get("model_dir") or None,
                   "prompt_voice": cosy.get("prompt_voice", "zh-CN-XiaoyiNeural"),
                   "prompt_wav": cosy.get("prompt_wav") or None,
                   "seed": int(cosy.get("seed", 20261201) or 0),
                   "seed_strategy": cosy.get("seed_strategy", "unified")}
            job_path = os.path.join(out_dir, "tts_job.json")
            cfgmod.atomic_dump(job, job_path, ensure_ascii=False)
            print("CosyVoice 批量合成启动（整页合成 + 固定声音配置，约 %d-%d 分钟，"
                  "见 tts_cosy.json 进度）" % (max(1, len(pages)) * 2,
                                               max(1, len(pages)) * 5))
            r = subprocess.run([repo_py, os.path.join(HERE, "cosyvoice_backend.py"),
                                "--job", job_path])
            if r.returncode != 0:
                if only and previous_backend == "cosyvoice":
                    raise SystemExit("CosyVoice 定向重合成失败；禁止退回 edge 混用音色")
                print("[TTS] CosyVoice 作业失败（rc=%d），全片统一退回 edge-tts" % r.returncode)
                backend = "edge"
            else:
                cosy_result = json.load(open(os.path.join(out_dir, "tts_cosy.json")))
                print("CosyVoice 批量合成完成：%d 页" % len(cosy_result["pages"]))

    tts["voice"] = voice
    tts["backend"] = backend
    if pron_table:
        tts["pron_table"] = pron_table

    total_chars = 0
    _cosy_pages = list(range(0, n_pages + 1)) if (cosy_result is not None or opening) \
        else list(range(1, n_pages + 1))
    for no in _cosy_pages:
        text = opening if no == 0 else narration.get(str(no), "")
        if cosy_result is not None:
            if only and no not in only:
                continue
            res = cosy_result["pages"].get(str(no)) or {}
            if not res:
                raise SystemExit("CosyVoice 结果缺第 %d 页，不能沿用旧音频" % no)
            if not res.get("audio"):
                if text.strip():
                    raise SystemExit("CosyVoice 第 %d 页有旁白但没有音频" % no)
                tts["pages"][str(no)] = {"text": "", "audio": None, "dur": 0.0, "words": []}
                continue
            spoken, maps = clean_for_tts(text)
            tts["pages"][str(no)] = {
                "text": text, "spoken": spoken, "num_map": maps,
                "audio": res["audio"], "dur": res["dur"], "words": [],
                "aligner": "pending", "backend": "cosyvoice", "seed": res.get("seed"),
                "speed": res.get("speed", cosy.get("speed", 1.0)),
                "voice_profile": (cosy_result.get("voice_profile") or {}),
            }
            total_chars += len(text)
            print("第%2d页：%d 字，音频 %.1fs（时间戳待对齐）"
                  % (no, len(text), float(res["dur"])))
        else:
            if only and no not in only:
                total_chars += len(tts["pages"].get(str(no), {}).get("text", ""))
                continue
            if not text:
                tts["pages"][str(no)] = {"text": "", "audio": None, "dur": 0.0, "words": []}
                print("第%2d页：旁白为空（跳过）" % no)
                continue
            spoken, num_map = clean_for_tts(text)
            mp3 = os.path.join(audio_dir, "page%02d.mp3" % no)
            wb = asyncio.run(synth_page(spoken, voice, mp3, no))
            dur = probe_dur(ff, mp3)
            # WordBoundary 是读法文本上的时间——映射回原文 token 后才可用
            unit_times = _wb_to_unit_times(spoken, wb)
            words = textmap.word_times(text, spoken, unit_times) if unit_times else []
            page_data = {
                "text": text, "spoken": spoken,
                "audio": os.path.basename(mp3),
                "dur": round(dur, 3), "words": words or [],
                "aligner": "edge-wb" if words else "est",
                "num_map": num_map, "backend": "edge",
                "voice_profile": _edge_profile(voice),
            }
            if unit_times:
                from align_words import sentence_times
                stok_spans = textmap.tokenize_spans(spoken)
                sent_texts, sent_span = sentence_times(spoken, stok_spans, unit_times)
                speech0 = min(off for off, _ in unit_times)
                speech1 = max(off + dur for off, dur in unit_times)
                page_data.update({
                    "sent_texts": sent_texts, "sent_span": sent_span,
                    "speech_span": [round(speech0, 3), round(speech1, 3)],
                    "rate": round(sum(len(t) for t, _, _ in stok_spans)
                                  / max(0.1, speech1 - speech0), 3),
                })
            tts["pages"][str(no)] = page_data
            total_chars += len(text)
            print("第%2d页：%d 字，音频 %.1fs，%d 个词单元（edge-wb 映射回原文）"
                  % (no, len(text), dur, len(words)))

    valid_keys = {str(i) for i in range(n_pages + 1)}
    for key in list(tts["pages"]):
        if key not in valid_keys or (key == "0" and not opening):
            tts["pages"].pop(key)
    _check_voice_profiles(tts)
    cfgmod.atomic_dump(tts, tts_path, ensure_ascii=False, indent=1)

    # ---- 强制对齐（CosyVoice 路径）：真实词级时间戳写回 tts.json ----
    if cosy_result is not None:
        cmd = [repo_py, os.path.join(HERE, "align_words.py"), "--work", out_dir]
        if only:
            cmd += ["--only", ",".join(str(n) for n in sorted(only))]
        r = subprocess.run(cmd)
        if r.returncode != 0:
            print("[TTS][警告] 强制对齐有失败页——check_video 音字同步门禁会拦截，"
                  "先解决再进时间轴")
        else:
            tts = json.load(open(tts_path))
            rates = [p.get("rate") for p in tts["pages"].values() if p.get("rate")]
            if rates:
                print("[对齐] %d 页词级时间戳就绪；语速 %.2f-%.2f 字/s"
                      % (len(rates), min(rates), max(rates)))

    # ---- 英文术语盘点：逐词定读法（写 pron.json）的依据 ----
    terms = {}
    for no, t in list(narration.items()) + [("0", opening)]:
        for m in TERM_RE.findall(t or ""):
            terms.setdefault(m, set()).add(str(no))
    if terms:
        covered = lambda k: any(k in pk for pk in pron_table)
        inv = {k: {"pages": sorted(v), "in_pron": covered(k)}
               for k, v in sorted(terms.items(), key=lambda kv: -len(kv[1]))}
        json.dump(inv, open(os.path.join(out_dir, "terms.json"), "w"),
                  ensure_ascii=False, indent=1)
        n_np = sum(1 for v in inv.values() if not v["in_pron"])
        print("[术语] %d 个英文术语（%d 个已有正音条目）→ terms.json；"
              "未覆盖的逐词定读法（读得准可跳过），再跑 check_pron.py 回验"
              % (len(inv), len(inv) - n_np))

    print("TTS 完成：%d 字，输出 %s" % (total_chars, tts_path))


if __name__ == "__main__":
    main()

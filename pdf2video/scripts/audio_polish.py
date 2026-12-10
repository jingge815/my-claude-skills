#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音频后处理：语速均衡 + 逐页响度对齐（TTS+对齐之后、build_timeline 之前）。

用法（主 venv，align_words 之后跑）：
    python3 audio_polish.py --work <视频工作目录> [--only 3,7] [--dry-run]

语速：以配置的目标字/秒为基准（0 才退回全片中位数），离群页用 ffmpeg
atempo 时间缩放拉回（限幅内保持音高；超限页重合成，不硬拉）。另输出句级
语速报告，防止页均值掩盖句内忽快忽慢。
时间戳（words/sent_span/speech_span/dur/rate）等比缩放写回 tts.json，
原始 wav 备份到 audio_raw/。

响度：ffmpeg loudnorm 测每页积分响度，静态增益对齐到统一 LUFS
（gain_db 写入 tts.json，render_video 混音时逐页应用，不改写 wav）。
页间响度差是「每页音色语调不一样」听感的主要来源之一。

跑完必须重跑 build_timeline（音频时长变了）；本脚本会检测并提醒。
"""

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as cfgmod  # noqa: E402


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def speech_units(text):
    return sum(1 for ch in str(text or "") if ch.isalnum())


def sentence_rates(pages, min_duration=1.5, min_units=6):
    rows = []
    for key, page in pages.items():
        for i, (text, span) in enumerate(zip(page.get("sent_texts") or [],
                                             page.get("sent_span") or [])):
            duration = float(span[1]) - float(span[0])
            units = speech_units(text)
            if duration < min_duration or units < min_units:
                continue
            rows.append({"page": int(key), "sentence": i, "units": units,
                         "duration": round(duration, 3),
                         "rate": round(units / duration, 3),
                         "text": text})
    return rows


def measure_lufs(ff, wav):
    """单遍 loudnorm 测量积分响度。"""
    r = subprocess.run(
        [ff, "-i", wav, "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        return None
    try:
        return float(json.loads(m.group(0))["input_i"])
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description="语速均衡 + 逐页响度对齐")
    ap.add_argument("--work", required=True)
    ap.add_argument("--only", help="只处理这些页，如 0,3,7")
    ap.add_argument("--config")
    ap.add_argument("--dry-run", action="store_true", help="只报告不改文件")
    args = ap.parse_args()

    cfg = cfgmod.load(args.config)
    q = cfg.get("quality", {})
    trigger = float(q.get("rate_fix_trigger", 0.06))
    atempo_max = float(q.get("rate_atempo_max", 0.15))
    lufs_target = float(q.get("lufs_target", -19.0))
    gain_max = float(q.get("lufs_gain_max", 6.0))
    min_speech = float(q.get("rate_min_speech_sec", 8.0))

    work = os.path.abspath(args.work)
    tts_path = os.path.join(work, "tts.json")
    tts = json.load(open(tts_path))
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()

    only = None
    if args.only:
        only = {int(x) for x in re.split(r"[,\s]+", args.only) if x.strip().isdigit()}

    pages = {int(k): p for k, p in tts["pages"].items()
             if p.get("audio") and p.get("rate")}
    if not pages:
        raise SystemExit("tts.json 没有语速数据（先跑 align_words.py）")

    # ---- 语速均衡（时间缩放） ----
    # 双口径：rate=页级（含句间停顿），srate=句级（去停顿的吐字速度）。
    # 页级口径会被停顿量拉平——快页停顿多、慢页停顿少时偏差互相抵消，
    # 实测吐字快 10-15% 的页在页级口径下漏检；均衡以句级为准。
    def _srate(p):
        st, ss = p.get("sent_texts") or [], p.get("sent_span") or []
        if not st or not ss:
            return p["rate"]
        n = sum(speech_units(t) for t in st)
        d = sum(b - a for _, (a, b) in zip(st, ss) if b > a)
        return n / d if d > 0.5 else p["rate"]

    for p in pages.values():
        p["srate"] = round(_srate(p), 3)
    measured_med = median([p["srate"] for p in pages.values()
                           if (p.get("speech_span") or [0, 0])[1]
                           - (p.get("speech_span") or [0, 0])[0] >= min_speech] or
                          [p["srate"] for p in pages.values()])
    configured_target = float(q.get("rate_target_chars_per_sec", 0))
    locked_target = float(tts.get("rate_target_chars_per_sec") or 0)
    med = configured_target if configured_target > 0 else (
        locked_target if locked_target > 0 else measured_med)
    tts["rate_target_chars_per_sec"] = round(med, 3)
    print("[语速] 目标 %.2f 字/s（实测中位 %.2f；阈值 ±%.0f%%，atempo 限 ±%.0f%%）"
          % (med, measured_med, trigger * 100, atempo_max * 100))
    raw_dir = os.path.join(work, "audio_raw")
    fixed = 0
    for no in sorted(pages):
        if only is not None and no not in only:
            continue
        p = pages[no]
        sp = p.get("speech_span") or [0, 0]
        p.pop("rate_note", None)
        p["atempo"] = 1.0                     # 先清零：防上一轮残留的脏 atempo
        if sp[1] - sp[0] < min_speech:
            p["rate_note"] = "短页不均衡"
            continue
        dev = p["srate"] / med - 1.0
        if abs(dev) <= trigger:
            continue
        if abs(dev) > atempo_max:
            p["rate_note"] = "偏差%+.1f%%超atempo上限，需按目标语速重合成" % (dev * 100)
            if (p.get("voice_profile") or {}).get("backend") == "edge":
                print("第%2d页 语速 %.2f（%+.0f%%）超限：不硬拉；"
                      "edge 调 voice.rate 后全片统一重合成" % (no, p["srate"], dev * 100))
            else:
                print("第%2d页 语速 %.2f（%+.0f%%）超限：不硬拉，"
                      "在 [voice.cosy].page_speed 设置 %.3f 后重合成"
                      % (no, p["srate"], dev * 100,
                         float(p.get("speed") or 1.0) * med / p["srate"]))
            continue
        # 偏快(dev>0)要放慢：输出时长×(1+dev) → ffmpeg atempo=输出速率因子
        atempo = round(1.0 / (1.0 + dev), 4)
        print("第%2d页 语速 %.2f（%+.0f%%）→ atempo %.3f"
              % (no, p["srate"], dev * 100, atempo))
        if args.dry_run:
            continue
        wav = os.path.join(work, "audio", p["audio"])
        os.makedirs(raw_dir, exist_ok=True)
        raw = os.path.join(raw_dir, os.path.basename(wav))
        # 无条件刷新：raw 是「本次待缩放源」。若沿用旧备份，--only 重合成的
        # 新录音会被上一轮的旧 take 悄悄换回（音画错位且无告警）。
        subprocess.run(["cp", "-f", wav, raw], check=True)
        r = subprocess.run([ff, "-y", "-i", raw, "-filter:a",
                            "atempo=%.4f" % atempo, "-ar", "22050", wav],
                           capture_output=True)
        if r.returncode != 0:
            print(r.stderr[-500:], file=sys.stderr)
            raise SystemExit("atempo 失败（第%d页）" % no)
        # 时间戳等比缩放（atempo>1 时长÷atempo）
        k = 1.0 / atempo
        for w in p.get("words") or []:
            w["off"] = round(w["off"] * k, 3)
            w["dur"] = round(w["dur"] * k, 3)
        p["sent_span"] = [[round(a * k, 3), round(b * k, 3)]
                          for a, b in (p.get("sent_span") or [])]
        if p.get("speech_span"):
            p["speech_span"] = [round(p["speech_span"][0] * k, 3),
                                round(p["speech_span"][1] * k, 3)]
        p["dur"] = round(p["dur"] * k, 3)
        p["rate"] = round(p["rate"] * atempo, 3)
        if p.get("srate"):
            p["srate"] = round(p["srate"] * atempo, 3)   # 句级口径同步缩放
        p["atempo"] = atempo
        fixed += 1
    print("[语速] %d 页做了时间缩放%s" % (fixed, "（dry-run 未落盘）" if args.dry_run else ""))

    # ---- 逐页响度对齐（测量 + 增益记录，混音时应用） ----
    print("[响度] 目标 %.1f LUFS（增益限 ±%.0f dB）" % (lufs_target, gain_max))
    gains = {}
    for no in sorted(pages):
        if only is not None and no not in only:
            continue
        p = pages[no]
        if only is None and p.get("gain_db") is not None and not args.dry_run \
                and p.get("atempo", 1.0) == 1.0:
            gains[no] = p["gain_db"]        # 未变动页沿用已测值
            continue
        wav = os.path.join(work, "audio", p["audio"])
        lufs = measure_lufs(ff, wav)
        if lufs is None:
            print("第%2d页 响度测量失败（跳过）" % no)
            continue
        g = max(-gain_max, min(gain_max, lufs_target - lufs))
        p["gain_db"] = round(g, 1)
        gains[no] = round(g, 1)
        print("第%2d页 %.1f LUFS → %+.1f dB" % (no, lufs, g))

    if not args.dry_run:
        srows = sentence_rates(
            pages, float(q.get("sentence_min_sec", 1.5)),
            int(q.get("sentence_min_chars", 6)))
        smed = median([r["rate"] for r in srows]) if srows else 0.0
        warn_band = float(q.get("sentence_rate_warn_band", 0.25))
        hard_band = float(q.get("sentence_rate_hard_band", 0.35))
        for row in srows:
            dev = row["rate"] / smed - 1 if smed else 0.0
            row["deviation"] = round(dev, 3)
            row["verdict"] = "hard" if abs(dev) > hard_band else (
                "warn" if abs(dev) > warn_band else "ok")
        report = {"target_rate": med, "measured_page_median": measured_med,
                  "sentence_median": smed, "sentence_warn_band": warn_band,
                  "sentence_hard_band": hard_band,
                  "pages": {str(no): {"rate": p.get("rate"), "srate": p.get("srate"),
                                      "atempo": p.get("atempo", 1.0),
                                      "gain_db": p.get("gain_db"),
                                      "note": p.get("rate_note", "")}
                            for no, p in sorted(pages.items())},
                  "sentences": srows}
        cfgmod.atomic_dump(report, os.path.join(work, "audio_report.json"),
                           ensure_ascii=False, indent=1)
        print("[语速] 句级报告：%d 句，%d 句警告，%d 句硬错 → audio_report.json"
              % (len(srows), sum(r["verdict"] == "warn" for r in srows),
                 sum(r["verdict"] == "hard" for r in srows)))
        cfgmod.atomic_dump(tts, tts_path, ensure_ascii=False, indent=1)
        tl = os.path.join(work, "timeline.json")
        if os.path.exists(tl):
            print("[提醒] 音频已后处理：必须重跑 build_timeline（时长/时间戳已变）")
    print("完成：%s" % tts_path)


if __name__ == "__main__":
    main()

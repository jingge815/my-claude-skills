#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视频门禁：把「迭代校对」的验证标准变成可机械执行的检查。

对应关系（标准 → 检查）：
  1. 生成视频清晰        → 分辨率/帧率/码率探针 + 抽帧拉普拉斯方差（清晰度下限）
  2. 旁白文字/声音/画面对应 → 字幕文本逐页还原旁白；抽帧与该页底图比对（页序正确）；
                             字幕时间落在该页音频区间；词级时间戳驱动（见 tts.json）
  3. 女声、清楚、读音正确 → 主播音 ∈ 女声白名单；人声窗口响度达标；无削波；
                             数字句/多音字句/术语句试听验收（读音回验见 check_pron.py）
  4. 背景音（默认禁用）   → 纯人声：间隙近数字底噪（无音乐能量）；enabled 时验闪避电平
  5. 封面图文不重叠       → 封面文件存在；重放 make_cover 的包围盒两两相交检测
  6. 指图一致性          → 说图 N 的段：高亮/放大框与图 N 的 bbox IoU ≥0.45
                           + **时间耦合**：光标/放大事件必须落在所讲分句/段的时间窗内
  7. 全片匿名            → 字幕/页面文本/封面文案无 汇报人/单位/机构 身份字样
  8. 音字同步            → 词级时间戳为真实对齐产物（aligner=mms_fa/edge-wb，非估算）；
                           字幕行时间与词级时间戳重算一致；成片字幕窗口内有语音能量
  9. 语速一致            → 固定目标 + 页级去停顿速度 + 句级离群；缺数据不得跳过
 10. 响度/音色/语调一致   → 响度极差、voice_profile、MFCC/F0 离群 + 人耳一致性签收

冷开场：opening.json 事实回链 + 五节拍的真实词级时刻；多音字：逐处拼音、语境与
verified 人耳确认；试听：七类样本、SHA256、human_confirmed 与全片一致性结论。

外加：时间轴核对表（timeline_review.json）覆盖率必须 100%——视频制作 agent
逐段核对（说的图=指的图、放大=解说对象）的强制产物；字幕无网址残留、动画
生效抽帧、字幕可读性探针。输出 [门禁] 行，错误必须清零；--frames-out 导出
抽帧 PNG 供人复核。

用法：
    python3 check_video.py --work <视频工作目录> --content content.json
    python3 check_video.py --work . --content c.json --frames-out frames/
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as cfgmod  # noqa: E402

FAILS, WARNS = [], []


def fail(msg):
    FAILS.append(msg)
    print("[门禁][错误] %s" % msg)


def warn(msg):
    WARNS.append(msg)
    print("[门禁][警告] %s" % msg)


def ok(msg):
    print("[门禁][通过] %s" % msg)


def probe_video(ff, path):
    r = subprocess.run([ff, "-i", path], capture_output=True, text=True)
    err = r.stderr
    out = {}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if m:
        out["dur"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"(\d{3,5})x(\d{3,5})", err)
    if m:
        out["w"], out["h"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?) fps", err)
    out["fps"] = float(m.group(1)) if m else None
    out["has_audio"] = bool(re.search(r"Audio: (aac|mp3)", err))
    out["v_codec"] = "h264" if "h264" in err else "?"
    return out


def grab_frame(ff, video, t, dst):
    subprocess.run([ff, "-y", "-ss", str(max(0.05, t)), "-i", video,
                    "-frames:v", "1", dst], capture_output=True, check=True)


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sharpness(im):
    """灰度拉普拉斯方差（清晰度代理指标）。"""
    g = np.asarray(im.convert("L"), dtype=np.float32)
    lap = (4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1]
           - g[1:-1, :-2] - g[1:-1, 2:])
    return float(lap.var())


def mean_volume(ff, media, t0, t1):
    r = subprocess.run([ff, "-ss", str(t0), "-to", str(t1), "-i", media,
                        "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
    mx = re.search(r"max_volume: (-?[\d.]+) dB", r.stderr)
    return (float(m.group(1)) if m else None,
            float(mx.group(1)) if mx else None)


def frame_diff_rate(a, b, tol=40):
    """两帧小于容差的像素占比（页序比对用，抗压暗/高亮小改动）。"""
    if a.size != b.size:
        return 1.0
    d = np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16)).max(axis=2)
    return float((d < tol).mean())


def main():
    ap = argparse.ArgumentParser(description="视频迭代校对门禁")
    ap.add_argument("--work", required=True)
    ap.add_argument("--content", required=True)
    ap.add_argument("--config")
    ap.add_argument("--frames-out", help="导出抽帧 PNG 的目录")
    args = ap.parse_args()

    cfg = cfgmod.load(args.config)
    work = os.path.abspath(args.work)
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()

    timeline = json.load(open(os.path.join(work, "timeline.json")))
    content = json.load(open(args.content))
    report_p = os.path.join(work, "render_report.json")
    if not os.path.exists(report_p):
        raise SystemExit("没有 render_report.json，先跑 render_video.py")
    report = json.load(open(report_p))
    video = report["video"]
    total = report["total_dur"]

    frames_dir = args.frames_out and os.path.abspath(args.frames_out)
    if frames_dir:
        os.makedirs(frames_dir, exist_ok=True)

    # ---- 标准1：视频清晰 ----
    pv = probe_video(ff, video)
    if pv.get("w") != 1920 or pv.get("h") != 1080:
        fail("分辨率 %sx%s 不是 1080p" % (pv.get("w"), pv.get("h")))
    else:
        try:
            fps_v = float(pv.get("fps") or 0)
        except (TypeError, ValueError):
            fps_v = 0.0
        _fps_exp = float((cfg.get("quality", {}) or {}).get("fps_expected", 30))
        if not (abs(fps_v - _fps_exp) <= 1.0):
            fail("帧率 %s 偏离预期 %.0ffps——渲染参数错" % (pv.get("fps"), _fps_exp))
        else:
            ok("分辨率 1920x1080，fps=%s" % pv.get("fps"))
    if not pv.get("has_audio"):
        fail("成片没有音轨")
    if abs((pv.get("dur") or 0) - total) > 3:
        fail("成片时长 %.1fs 与时间轴 %.1fs 偏差超 3s" % (pv.get("dur") or 0, total))
    else:
        ok("成片时长 %.1fs（时间轴 %.1fs）" % (pv.get("dur") or 0, total))
    # P10：时长预算门禁——硬上限 60 分钟，目标带 45-60 分钟
    _q0 = cfg.get("quality", {}) or {}
    dur_hard = float(_q0.get("duration_hard_max_s", 3600))
    dur_min = float(_q0.get("duration_target_min_s", 2700))
    if total > dur_hard:
        fail("成片 %.1fs 超 60 分钟硬上限——压 lead/开场卡，不为凑时长注水" % total)
    elif total < dur_min:
        warn("成片 %.1fs 低于 %.0f 分钟目标带——讲清优先可不注水，人工确认"
             % (total, dur_min / 60))

    sharp_samples = []
    for pg in timeline["pages"]:
        if pg.get("audio_dur") and pg["audio_dur"] > 2:
            t = pg["t0"] + pg["lead_in"] + pg["audio_dur"] * 0.5
            sharp_samples.append((pg["idx"], t))
    # P11：清晰度全页覆盖（不再只抽前 8 页）且 fail——后半本糊了必须拦
    sharp_fail = 0
    for idx, t in sharp_samples:
        fdst = os.path.join(frames_dir or "/tmp", "sharp-%02d.png" % idx)
        grab_frame(ff, video, t, fdst)
        s = sharpness(Image.open(fdst))
        if s < 60:
            sharp_fail += 1
            fail("第%d页抽帧清晰度 %.0f 低于 60（模糊/糊码）——查底图源与 crf"
                 % (idx, s))
    if sharp_fail == 0 and sharp_samples:
        ok("清晰度抽检 %d 帧全部达标（拉普拉斯方差 ≥60，全页覆盖）"
           % len(sharp_samples))

    # ---- 标准2：旁白文字、声音、画面对应 ----
    # 2a. 字幕还原旁白（逐页）
    srt_path = os.path.join(work, timeline.get("srt", "subtitles.srt"))
    srt = []
    if os.path.exists(srt_path):
        raw = open(srt_path).read().strip().split("\n\n")
        for blk in raw:
            ls = blk.strip().split("\n")
            if len(ls) >= 3:
                m = re.match(r"(\S+) --> (\S+)", ls[1])
                srt.append({"start": _sec(m.group(1)), "end": _sec(m.group(2)),
                            "text": "".join(ls[2:])})
    tlines = [l for pg in timeline["pages"] for l in (pg.get("lines") or [])]
    if len(srt) != len(tlines):
        fail("字幕条数 %d ≠ 时间轴字幕 %d" % (len(srt), len(tlines)))
    else:
        ok("字幕 %d 条，与时间轴一致" % len(srt))
    narr = content["narration"]
    narr = {str(i + 1): t for i, t in enumerate(narr)} if isinstance(narr, list) else narr
    strip = lambda s: re.sub(r"[，。！？；：、\s（）()\"\"''—…·\{\}\*]+", "", s)
    n_narr_pages = 0
    for pg in timeline["pages"]:
        no = pg["page_no"]
        if no == 0:
            continue
        n_narr_pages += 1
        got = strip("".join(l["text"] for l in (pg.get("lines") or [])))
        want = strip(narr.get(str(no), ""))
        if got != want:
            fail("第%d页字幕文本与旁白对不上（字幕 %d 字 vs 旁白 %d 字）"
                 % (no, len(got), len(want)))
    ok("字幕文本逐页还原旁白：%d 页核对" % n_narr_pages)

    # ---- P5：页面↔旁白横向对账（数字一致 + 错位配对 sanity） ----
    def _nums(s):
        out = set()
        for mmm in re.findall(r"\d[\d,\.]*", s or ""):
            v = mmm.replace(",", "")
            try:
                out.add(round(float(v.rstrip(".")), 6))
            except ValueError:
                pass
        return out

    xbad = 0
    for pg in timeline["pages"][1:]:
        no = pg.get("page_no")
        if no is None or no < 1:
            continue
        idx = no - 1
        page = content["pages"][idx] if idx < len(content["pages"]) else {}
        # 封面/文献/结尾页天然无数字体系，豁免（开场白会念 2.81 等结论数字）
        if page.get("kind") in ("cover", "refs", "closing"):
            continue
        page_blob = json.dumps(page, ensure_ascii=False)
        pn, nn = _nums(page_blob), _nums(narr.get(str(no), ""))
        # P5 分级：小数（倍率/百分比类关键数）页面缺失 → 错误；
        # 整数缺失（多为讲图内细节：头数/档位/序列长）→ 警告（设计自由面）
        orphan_e = [v for v in nn - pn if v != int(v)]          # 真小数
        orphan_w = [v for v in nn - pn if v == int(v) and v >= 100]
        if orphan_e:
            fail("第%d页旁白关键数字 %s 页面上没有——页面↔旁白口径不一致"
                 % (no, sorted(orphan_e)[:3]))
            xbad += 1
        elif orphan_w:
            warn("第%d页旁白整数 %s 页面无落点（图内细节/设计自由，确认即可）"
                 % (no, sorted(orphan_w)[:3]))
        # 错位 sanity：页标题与旁白首句至少共享一个 2-gram
        title = str(page.get("title", ""))
        if len(title) >= 4:
            grams = {title[i:i + 2] for i in range(len(title) - 1)}
            head = narr.get(str(no), "")[:60]
            if not any(g in head for g in grams):
                warn("第%d页标题「%s」与旁白首句无词面重叠——疑似错位配对"
                     % (no, title[:20]))
                xbad += 1
    if xbad == 0:
        ok("横向对账：逐页旁白数字与页面文本一致、无错位配对")

    # 2b. 字幕时间落在对应页音频窗口
    bad_t = 0
    for pg in timeline["pages"]:
        if not pg.get("audio_dur"):
            continue
        win0 = pg["t0"] + pg["lead_in"] - 0.6
        win1 = pg["t0"] + pg["lead_in"] + pg["audio_dur"] + 0.8
        for l in (pg.get("lines") or []):
            if not (win0 <= l["t"][0] and l["t"][1] <= win1):
                bad_t += 1
    if bad_t:
        fail("%d 行字幕时间越出所在页音频窗口" % bad_t)
    else:
        ok("字幕时间全部落在对应页音频窗口内")

    # 2c. 画面页序：抽帧与该页底图比对（容差 60：聚焦压暗 0.84 对纯白差 40.8，
    #     必须被容差吸收，否则正在讲图的页全会误报）
    page_match_ok = 0
    for pg in timeline["pages"][1:]:
        t = pg["t0"] + pg["lead_in"] + min(1.2, (pg.get("audio_dur") or 2) * 0.4)
        zoom_hit = any(z["t"][0] - 0.6 <= t <= z["t"][1] + 0.6 for z in (pg.get("zooms") or []))
        if zoom_hit:
            t = pg["t0"] + 0.65
        fdst = os.path.join(frames_dir or "/tmp", "page-%02d.png" % pg["idx"])
        grab_frame(ff, video, t, fdst)
        f = Image.open(fdst).resize((480, 270))
        base = Image.open(os.path.join(work, pg["slide"])).resize((480, 270))
        rate = frame_diff_rate(f, base, tol=60)
        if rate < 0.55:
            fail("第%d页画面与底图不匹配（相似度 %.2f）——页序或渲染错位" % (pg["page_no"], rate))
        else:
            page_match_ok += 1
    ok("画面页序抽检：%d/%d 页与底图对应" % (page_match_ok, len(timeline["pages"]) - 1))

    # ---- 标准3：声音身份、女声、清楚 ----
    _tts = json.load(open(os.path.join(work, "tts.json")))
    tts_pages_all = _tts.get("pages") or {}
    voice = _tts.get("voice") or {}
    lr_p = os.path.join(work, "listen_review.json")
    try:
        lr = json.load(open(lr_p)) if os.path.exists(lr_p) else {}
    except Exception as e:
        lr = {}
        fail("listen_review.json 解析失败：%s" % e)
    voiced = [(int(k), p) for k, p in tts_pages_all.items() if p.get("audio")]
    missing_profile = [no for no, p in voiced if not p.get("voice_profile")]
    if missing_profile:
        fail("第 %s 页缺 voice_profile——不能证明声音配置一致，旧产物需全量重合成"
             % ",".join(map(str, missing_profile)))
    profiles = {json.dumps(p["voice_profile"], ensure_ascii=False, sort_keys=True)
                for _, p in voiced if p.get("voice_profile")}
    if len(profiles) > 1:
        fail("全片混用了不同后端/说话人/参考音（voice_profile 不一致）——统一后全量重合成")
    elif len(profiles) == 1 and not missing_profile:
        ok("声音配置锁定：%d 段音频共用同一 voice_profile" % len(voiced))
    if _tts.get("backend") == "edge" and voice.get("name") not in cfgmod.FEMALE_VOICES:
        fail("edge 主播音 %s 不在女声白名单" % voice.get("name"))

    import opening_review
    op_path = opening_review.opening_path(work)
    opening_data = {}
    if not os.path.exists(op_path):
        fail("缺 opening.json——冷开场与前三分钟未设计")
    else:
        opening_data = json.load(open(op_path))
        opening_errors = opening_review.validate_opening(opening_data, content, cfg)
        if opening_errors:
            for msg in opening_errors:
                fail("开场：%s" % msg)
        else:
            _, opening_errors = opening_review.final_check(work, content, cfg)
            for msg in opening_errors:
                fail("开场：%s" % msg)
            if not opening_errors:
                ok("冷开场有证据，hook/problem/answer/evidence/roadmap 的真实出现时刻均达标")
    narr_mean = None
    narr_pages = [p for p in timeline["pages"] if p.get("audio_dur") and p["page_no"]]
    if not narr_pages:
        fail("没有任何带旁白的页（tts_narration 没跑或全空）")
    # P11b：响度/削波全旁白页抽测（每页取 8s 窗；只测首页会漏后段削波）
    vol_ok = clip_bad = 0
    for ap in narr_pages:
        t0 = ap["t0"] + ap["lead_in"] + 0.2
        t1 = t0 + min(ap["audio_dur"] - 0.4, 8)
        if t1 <= t0:
            continue
        m, mx = mean_volume(ff, video, t0, t1)
        if m is None:
            continue
        vol_ok += 1
        if narr_mean is None or m > narr_mean:
            narr_mean, narr_max = m, mx
        if mx is not None and mx > -0.5:
            fail("第%s页音频削波（max %.1f dB）" % (ap["page_no"], mx))
            clip_bad += 1
    if vol_ok:
        if narr_mean < -32:
            fail("人声响度 %.1f dB 过低（听不清解说）" % narr_mean)
        elif narr_mean > -10:
            warn("人声响度 %.1f dB 偏高，可能刺耳" % narr_mean)
        else:
            ok("人声响度 %.1f dB（max %.1f dB，无削波，%d 页抽测）"
               % (narr_mean, narr_max, vol_ok))

    # ---- 标准4：背景音（默认禁用：纯人声；启用时才验闪避电平） ----
    bgm_enabled = bool(cfg.get("bgm", {}).get("enabled"))
    gap_mean = None
    gaps_found = 0
    for pg in timeline["pages"]:
        # P11c：不再只测前 5 个间隙——全部可测间隙
        # +0.5 起探（跳过侧链释放期），窗口降到 0.5s——页尾间隙本来只有 ~1.3s
        gap0 = pg["t0"] + pg["lead_in"] + (pg.get("audio_dur") or 0) + 0.5
        gap1 = pg["t0"] + pg.get("seg_dur", pg["t0"] + 4) - 0.15
        if gap1 - gap0 >= 0.5:
            m, _ = mean_volume(ff, video, gap0, gap1)
            if m is not None and (gap_mean is None or m > gap_mean):
                gap_mean = m          # 取最响间隙=最接近稳态背景音电平
            gaps_found += 1
    if gaps_found == 0:
        fail("找不到可测的页尾间隙——背景音电平门禁无法执行，检查 lead_out 配置")
    if narr_mean is not None and gap_mean is not None:
        if not bgm_enabled:
            if gap_mean > -45:
                fail("配置已禁用背景音乐，但间隙电平 %.1f dB 仍有音乐能量——"
                     "旧混音产物？用 --assemble-only 重新合成" % gap_mean)
            else:
                ok("纯人声解说：无背景音乐（最响间隙 %.1f dB，近数字底噪）" % gap_mean)
        elif gap_mean > narr_mean - 10:
            fail("纯音乐间隙 %.1f dB 距人声 %.1f dB 不足 10dB（背景音抢解说）"
                 % (gap_mean, narr_mean))
        elif gap_mean < -38:
            fail("纯音乐间隙只有 %.1f dB——背景音乐没铺上或电平过低（阈值 -38）" % gap_mean)
        else:
            ok("背景音电平 %.1f dB，比人声低 %.1f dB（存在且不喧宾）"
               % (gap_mean, narr_mean - gap_mean))

    # ---- 字幕可读性：行激活时刻字幕带必须有强对比（白字+底框）----
    sub_ok = 0
    line_times_probe = [l for l in srt if l["end"] - l["start"] > 0.8][:200]
    for l in (line_times_probe[10:110:25] if len(line_times_probe) > 35 else line_times_probe[:3]):
        t = l["start"] + 0.4
        fdst = os.path.join(frames_dir or "/tmp", "sub-%.1f.png" % t)
        grab_frame(ff, video, t, fdst)
        band = np.asarray(Image.open(fdst).convert("L"), dtype=np.float32)[990:1055, :]
        if band.std(axis=1).max() < 15:
            fail("%.0fs 处字幕带无对比——字幕被浅色背景洗掉或没烧上" % t)
        else:
            sub_ok += 1
    if sub_ok:
        ok("字幕可读性抽检 %d 帧达标（底框描边清晰）" % sub_ok)

    # ---- 标准5：封面 ----
    cover_png = os.path.join(work, "cover", "cover_meta.json")
    meta = json.load(open(cover_png)) if os.path.exists(cover_png) else None
    if not meta or not os.path.exists(meta.get("out", "")):
        fail("视频封面缺失（make_cover.py 未跑或产物丢失）")
    else:
        ok("封面存在：%s" % os.path.basename(meta["out"]))
        boxes = meta.get("boxes") or []
        bad = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if (a[0] - 8 < b[2] and b[0] - 8 < a[2]
                        and a[1] - 8 < b[3] and b[1] - 8 < a[3]):
                    bad.append((i, j))
        if bad:
            fail("封面图文重叠：%s（改 cover.json 文案后重跑 make_cover）" % bad)
        else:
            ok("封面 %d 个块两两不相交" % len(boxes))
    cover_src_p = os.path.join(work, "cover.json")
    if os.path.exists(cover_src_p):
        cover_errors = opening_review.validate_cover(json.load(open(cover_src_p)), opening_data)
        for msg in cover_errors:
            fail("封面：%s" % msg)
    elif opening_data:
        fail("缺 cover.json——封面数字结论无法回链证据")

    # ---- 指图一致性：说图 N 的段，高亮框/放大框必须落在图 N 上（用户三次强调） ----
    import numpy as _np
    accent_boxes = []

    def accent_bbox(im):
        """检测画面里的黄色高亮框像素（#FFD54A 及其混色）的外接框。"""
        a = _np.asarray(im.convert("RGB"), dtype=_np.int16)
        r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        mask = (r > 170) & (g > 135) & (b < 175) & ((r - b) > 60) & ((g - b) > 45)
        ys, xs = _np.where(mask)
        if len(xs) < 40:
            return None
        return [int(xs.min()), int(ys.min()), int(xs.max() - xs.min()),
                int(ys.max() - ys.min())]

    def iou(a, b):
        ax0, ay0, aw, ah = a
        bx0, by0, bw, bh = b
        ix0, iy0 = max(ax0, bx0), max(ay0, by0)
        ix1, iy1 = min(ax0 + aw, bx0 + bw), min(ay0 + ah, by0 + bh)
        inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
        uni = aw * ah + bw * bh - inter
        return inter / uni if uni else 0.0

    fig_gate_ok, fig_gate_bad = 0, 0
    for pg in timeline["pages"][1:]:
        figs = (pg.get("regions") or {}).get("figures") or []
        if not figs:
            continue
        for seg in (pg.get("segments") or []):
            if seg.get("region") != "figure" or seg.get("fig") is None:
                continue
            fi = seg["fig"]
            if fi >= len(figs) or not figs[fi]:
                continue
            tgt = figs[fi]
            mid_local = (seg["t"][0] + seg["t"][1]) / 2
            zoom_hit = [z for z in (pg.get("zooms") or [])
                        if z["t"][0] <= mid_local <= z["t"][1]]
            if zoom_hit:
                score = iou(zoom_hit[0]["box"], tgt)
                way = "放大框"
            else:
                t = pg["t0"] + mid_local          # 讲解段时间是页内时间（已含 lead_in）
                fdst = os.path.join(frames_dir or "/tmp", "fig-%02d-%d.png"
                                    % (pg["page_no"], int(mid_local * 10)))
                grab_frame(ff, video, t, fdst)
                box = accent_bbox(Image.open(fdst))
                if box is None:
                    fail("第%d页说「%s…」时画面没有高亮框——指图缺失"
                         % (pg["page_no"], seg["text"][:16]))
                    fig_gate_bad += 1
                    continue
                score = iou(box, tgt)
                way = "高亮框"
            if score < 0.45:
                fail("第%d页说「%s…」（图%s）但%s落在别处（IoU %.2f）——说的图≠指的图"
                     % (pg["page_no"], seg["text"][:16],
                        str(seg.get("fig")), way, score))
                fig_gate_bad += 1
            else:
                fig_gate_ok += 1
    if fig_gate_ok + fig_gate_bad:
        ok("指图一致性：%d/%d 段高亮/放大落在所讲的图上"
           % (fig_gate_ok, fig_gate_ok + fig_gate_bad))

    # ---- 指图时间耦合：光标/放大事件必须落在所讲分句/段的时间窗内 ----
    # （IoU 只查"指的对不对"，不查"指的时间对不对"——旧缺口：光标先跑到
    #   下一张图、旁白还在讲上一张，IoU 门禁抓不到）
    q = cfg.get("quality", {})
    couple_tol = float(q.get("couple_tol_s", 0.7))
    tc_bad, tc_nobind = 0, 0
    for pg in timeline["pages"][1:]:
        segs = pg.get("segments") or []
        for z in (pg.get("zooms") or []):
            if z.get("seg") is None:
                tc_nobind += 1
                continue
            si = z["seg"]
            if si >= len(segs):
                fail("第%d页放大段绑定段号 %d 越界（手工改过 segments？）"
                     % (pg["page_no"], si))
                tc_bad += 1
                continue
            seg = segs[si]
            z0, z1 = z["t"]
            # 合并放大的耦合按「同图 figure 段窗口并集」算：build_timeline 会把
            # 相邻同框放大并成一条长 zoom（绑定首段），与单一首段的重叠必然
            # 不足窗长一半——按并集算仍要求 zoom 至少一半时间在讲这张图，
            # 提前/滞后放大的错位依旧会被抓。
            figwins = [s["t"] for s in segs
                       if s.get("region") == "figure" and s.get("fig") == z.get("fig")]
            merged = []
            for w in sorted(figwins):
                if merged and w[0] <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], w[1])
                else:
                    merged.append(list(w))
            ov = sum(min(z1, b) - max(z0, a) for a, b in merged
                     if min(z1, b) > max(z0, a))
            if seg.get("region") != "figure" or seg.get("fig") != z.get("fig") \
                    or ov < 0.5 * (z1 - z0):
                fail("第%d页放大段 [%s] 与绑定段（图%s，%s）时间不耦合——"
                     "放大窗口必须落在讲这张图的时间窗内"
                     % (pg["page_no"], z["t"], z.get("fig"), seg["t"]))
                tc_bad += 1
        for k in (pg.get("cursor") or []):
            if not k.get("click"):
                continue
            cl = k.get("cl")
            if not cl or not cl.get("t"):
                tc_nobind += 1
                continue
            # cursor t 为页内基准（含 lead_in），cl 为音频内——换算后比对
            k_audio = k["t"] - pg.get("lead_in", 0.8)
            if not (cl["t"][0] - couple_tol <= k_audio <= cl["t"][1] + couple_tol):
                fail("第%d页 %.2fs 光标到位超离所讲分句窗 %s（%s…）——"
                     "鼠标动作与解说不同步"
                     % (pg["page_no"], k["t"], cl["t"], cl.get("text", "")[:12]))
                tc_bad += 1
    if tc_nobind:
        warn("光标/放大 %d 处缺绑定信息（旧时间轴或纯手工新增）——"
             "依赖时间轴核对表覆盖，建议重建时间轴拿绑定" % tc_nobind)
    if tc_bad == 0:
        ok("指图时间耦合：光标/放大事件均落在所讲分句/段窗口内（±%.1fs）"
           % couple_tol)

    # ---- P6b：反向门禁——长讲图段缺放大（该放大未放大） ----
    zoom_min_ck = float(q.get("zoom_min_s", 4.0))
    nozoom_warn = []
    for pg in timeline["pages"][1:]:
        figs = (pg.get("regions") or {}).get("figures") or []
        segs = pg.get("segments") or []
        zooms = pg.get("zooms") or []
        skips = pg.get("zoom_skips") or []
        fig_time = {}
        for s in segs:
            if s.get("region") == "figure" and s.get("fig") is not None:
                fig_time[s["fig"]] = fig_time.get(s["fig"], 0) + (s["t"][1] - s["t"][0])
        for fi, tot_t in fig_time.items():
            if tot_t < zoom_min_ck or fi >= len(figs) or not figs[fi]:
                continue
            covered = any(z.get("fig") == fi for z in zooms)
            if not covered:
                why = next((k.get("why") for k in skips if k.get("fig") == fi), None)
                nozoom_warn.append((pg["page_no"], fi, round(tot_t, 1), why))
    if nozoom_warn:
        for pno, fi, tt, why in nozoom_warn[:6]:
            warn("第%d页图%s 讲解 %.1fs 无放大段（%s）——小字图长时间无 zoom 影响可读性"
                 % (pno, fi, tt, why or "未生成也无 skip 记录，查 build_timeline"))
    else:
        ok("放大覆盖：所有长讲图段（≥%.0fs）均有 zoom 或显式 skip 记录" % zoom_min_ck)

    # ---- 时间轴核对表：逐段核对的强制产物，覆盖率 100% ----
    review_p = os.path.join(work, "timeline_review.json")
    review = json.load(open(review_p)) if os.path.exists(review_p) else None
    if not review:
        fail("缺 timeline_review.json——视频制作 agent 必须逐段核对并留下判定"
             "（segments/zooms 全覆盖：{页: {segments: {段号: ok/fixed}, zooms: {...}}}）")
    else:
        rp = review.get("pages") or {}
        # P12：核对表过期检测（时间轴重建后段号漂移，旧表失效）+ verdict 枚举
        tl_p = os.path.join(work, "timeline.json")
        if os.path.exists(tl_p) and os.path.exists(review_p) \
                and os.path.getmtime(tl_p) > os.path.getmtime(review_p) + 1:
            warn("timeline_review.json 早于 timeline.json——时间轴重建后核对表"
                 "可能过期，建议重核并重放校准")
        VALID = {"ok", "fixed"}
        bad_v = [v for ent in rp.values()
                 for field in ("segments", "zooms")
                 for v in (ent.get(field) or {}).values()
                 if isinstance(v, str) and v not in VALID]
        if bad_v:
            fail("timeline_review verdict 非法（%s…）——只允许 ok/fixed"
                 % bad_v[:3])
        miss_seg = miss_zoom = 0
        for pg in timeline["pages"][1:]:
            no = str(pg["page_no"])
            ent = rp.get(no) or {}
            segs = pg.get("segments") or []
            miss_seg += sum(1 for i in range(len(segs))
                            if str(i) not in (ent.get("segments") or {}))
            zs = pg.get("zooms") or []
            miss_zoom += sum(1 for i in range(len(zs))
                             if str(i) not in (ent.get("zooms") or {}))
        if miss_seg or miss_zoom:
            fail("时间轴核对表缺覆盖：segments %d 段、zooms %d 段未核对——"
                 "逐段核对（说的图=指的图、放大=解说对象）不可跳过"
                 % (miss_seg, miss_zoom))
        else:
            n_s = sum(len(p.get("segments") or []) for p in timeline["pages"][1:])
            n_z = sum(len(p.get("zooms") or []) for p in timeline["pages"][1:])
            ok("时间轴核对表：segments %d/%d、zooms %d/%d 全覆盖"
               % (n_s - miss_seg, n_s, n_z - miss_zoom, n_z))

    # ---- 音字同步：词级时间戳必须是对齐产物且与字幕一致 ----
    sync_tol = float(q.get("sync_tol_s", 0.15))
    from build_timeline import align_words as _aw, line_times as _lt, hold_subtitle_gaps as _hold
    bad_aligner, bad_line, n_lines_ck = 0, 0, 0
    for pg in timeline["pages"]:
        no = pg.get("page_no")
        tp = tts_pages_all.get(str(no)) or {}
        if (pg.get("audio_dur") or 0) < 0.5:
            continue
        if no == 0 and not tp.get("audio"):
            # edge 兜底路径：封面开场白由 build_timeline 现场合成，不在 tts.json
            continue
        words = tp.get("words") or []
        if not words or tp.get("aligner") not in ("mms_fa", "edge-wb"):
            fail("第%s页词级时间戳缺失或为估算（aligner=%s）——音字同步没保证，"
                 "重跑 align_words.py 后重建时间轴" % (no, tp.get("aligner")))
            bad_aligner += 1
            continue
        text = tp.get("text") or ""
        aligned = _aw(text, words)
        if aligned is None:
            fail("第%s页词级时间戳与旁白原文对不上——align_words 产物过期，"
                 "重跑 TTS+对齐" % no)
            bad_aligner += 1
            continue
        plines = pg.get("lines") or []
        times = _lt([l["text"] for l in plines], text, aligned, words,
                    float(tp.get("dur") or 0))
        times = _hold(times, float((cfg.get("subtitle", {}) or {}).get("hold_gap_s", 1.5)),
                      float((cfg.get("subtitle", {}) or {}).get("tail_hold_s", 0.3)))
        base = pg["t0"] + pg.get("lead_in", 0.8)   # 词时间为页内相对，行时间为全局
        for l, tt2 in zip(plines, times):
            n_lines_ck += 1
            if abs(l["t"][0] - (base + tt2[0])) > sync_tol \
                    or abs(l["t"][1] - (base + tt2[1])) > sync_tol:
                fail("第%s页字幕「%s…」时间与词级时间戳偏差 >%.2fs——"
                     "时间轴与 tts.json 不同步（改过音频没重建时间轴？）"
                     % (no, l["text"][:12], sync_tol))
                bad_line += 1
                break
    if bad_aligner == 0 and bad_line == 0:
        ok("音字同步：词级时间戳为真实对齐产物，%d 行字幕与其一致（±%.2fs）"
           % (n_lines_ck, sync_tol))

    # P1：独立第二意见——8b 是用生成器自己的 line_times 重算（同源自检），
    # 这里直接「听」成片：抽样行的字幕结束后 0.6s 内若仍有接近行内均值的
    # 语音能量，说明词还没念完字幕就切走了（提前切行检不出于 8b）。
    step = max(1, len(tlines) // 60)
    early_bad = early_ck = 0
    tl_sorted = sorted(tlines, key=lambda x: x["t"][0])
    for li, l in enumerate(tl_sorted[::step][:60]):
        # 只在真间隙处检测：下一行开始距本行结束 ≥0.5s（连续语流下行尾后
        # 0.6s 必然是下一行的语音，恒真误报）。间隙内应静音——仍有能量
        # 说明本行词还没念完字幕就切走了（真·切早）。
        nxt = tl_sorted[li * step + 1] if li * step + 1 < len(tl_sorted) else None
        if nxt and nxt["t"][0] - l["t"][1] < 0.5:
            continue
        e0, e1 = l["t"][1], min(l["t"][1] + 0.6,
                                (nxt["t"][0] - 0.1) if nxt else total - 0.2)
        if e1 - e0 < 0.3 or e1 >= total - 0.2:
            continue
        in_m, _ = mean_volume(ff, video, l["t"][0], min(e0, l["t"][0] + 1.5))
        post_m, _ = mean_volume(ff, video, e0, e1)
        if in_m is None or post_m is None or in_m < -45:
            continue                      # 行内本来就近静音（纯停顿行）
        early_ck += 1
        if post_m > in_m - 6:             # 行尾后 0.6s 仍有近行内能量
            early_bad += 1
            warn("字幕「%s…」结束于 %.2fs，其后 0.6s 仍有语音（%+.0f dB）——"
                 "字幕切早于语音" % (l["text"][:8], e0, post_m - in_m))
    if early_ck and early_bad == 0:
        ok("音字独立校验：%d 抽样行结尾后无残留语音（成片能量实测）" % early_ck)

    # 成片抽查：字幕行窗口内必须有语音能量（字随声走的最直接证据）
    sub_probe = [l for l in srt if l["end"] - l["start"] > 1.2]
    step = max(1, len(sub_probe) // 20)
    silent = 0
    for l in sub_probe[::step][:20]:
        m, _ = mean_volume(ff, video, l["start"] + 0.1, l["end"] - 0.1)
        if m is None or m < -40:
            silent += 1
            fail("%.0fs-%.0fs 字幕「%s…」窗口内无语音能量——字幕与播报不同步"
                 % (l["start"], l["end"], l["text"][:12]))
    if silent == 0 and sub_probe:
        ok("字幕窗口语音能量抽查：%d 行全部有声" % min(20, len(sub_probe)))

    # ---- 语速一致：固定目标 + 页级去停顿速度 + 句级离群检测 ----
    import audio_polish
    rate_band = float(q.get("rate_band", 0.08))
    min_sp = float(q.get("rate_min_speech_sec", 8.0))
    rates = {}
    missing_rate = [int(k) for k, tp in tts_pages_all.items()
                    if int(k) >= 1 and tp.get("audio") and not tp.get("rate")]
    if missing_rate:
        fail("第 %s 页缺真实语速数据，不得从门禁剔除" % ",".join(map(str, missing_rate)))
    for k, tp in tts_pages_all.items():
        sp = tp.get("speech_span") or [0, 0]
        if sp[1] - sp[0] < min_sp or int(k) < 1:
            continue
        st, ss = tp.get("sent_texts") or [], tp.get("sent_span") or []
        if st and ss:
            n = sum(audio_polish.speech_units(x) for x in st)
            d = sum(b - a for _, (a, b) in zip(st, ss) if b > a)
            rates[int(k)] = round(n / d, 3) if d > 0.5 else tp.get("rate")
        elif tp.get("rate"):
            rates[int(k)] = tp["rate"]
    if len(rates) >= 3:
        measured = sorted(rates.values())[len(rates) // 2]
        configured = float(q.get("rate_target_chars_per_sec", 0))
        locked = float(_tts.get("rate_target_chars_per_sec") or 0)
        target = configured if configured > 0 else (locked if locked > 0 else measured)
        out = [no for no, r in rates.items() if abs(r / target - 1) > rate_band]
        if out:
            fail("语速不均衡：第 %s 页偏离目标 %.2f 字/s 超 ±%.0f%%（%s）——"
                 "跑 audio_polish.py；超限页按 page_speed 重合成，再重建时间轴"
                 % (",".join(map(str, out)), target, rate_band * 100,
                    "、".join("%.2f" % rates[n] for n in out)))
        else:
            ok("页级语速一致：%d 页对目标 %.2f 字/s 偏差 ≤±%.0f%%"
               % (len(rates), target, rate_band * 100))
    else:
        fail("有语速数据的页不足 3 页，语速门禁不得跳过")

    srows = audio_polish.sentence_rates(
        {k: p for k, p in tts_pages_all.items() if int(k) >= 1},
        float(q.get("sentence_min_sec", 1.5)), int(q.get("sentence_min_chars", 6)))
    if srows:
        smed = audio_polish.median([r["rate"] for r in srows])
        warn_band = float(q.get("sentence_rate_warn_band", 0.25))
        hard_band = float(q.get("sentence_rate_hard_band", 0.35))
        deviations = [(r, r["rate"] / smed - 1) for r in srows]
        hard = [(r, d) for r, d in deviations if abs(d) > hard_band]
        soft = [(r, d) for r, d in deviations if warn_band < abs(d) <= hard_band]
        if hard:
            fail("句级语速突变：%s 偏离句速中位 %.2f 超 ±%.0f%%——重合成该页或改断句，"
                 "不能用页均值掩盖" % (
                     "、".join("p%d-s%d:%+.0f%%" % (r["page"], r["sentence"], d * 100)
                               for r, d in hard[:8]), smed, hard_band * 100))
        if soft:
            warn("句级语速离群 %d 句（±%.0f%%–%.0f%%）：最快/最慢句必须进入试听（%s）"
                 % (len(soft), warn_band * 100, hard_band * 100,
                    "、".join("p%d-s%d:%+.0f%%" % (r["page"], r["sentence"], d * 100)
                              for r, d in soft[:8])))
        if not hard and not soft:
            ok("句级语速：%d 句对中位 %.2f 字/s 偏差均 ≤±%.0f%%"
               % (len(srows), smed, warn_band * 100))

    # ---- 响度/音色一致：逐页人声窗口响度极差 + 页间谱相似度 ----
    loud_band = float(q.get("loudness_band_db", 3.5))
    page_means = []
    for pg in timeline["pages"][1:]:
        if (pg.get("audio_dur") or 0) < 5:
            continue
        a0 = pg["t0"] + pg["lead_in"] + 0.3
        a1 = pg["t0"] + pg["lead_in"] + pg["audio_dur"] - 0.3
        m, _ = mean_volume(ff, video, a0, a1)
        if m is not None:
            page_means.append((pg["page_no"], m))
    if len(page_means) >= 3:
        spread = max(m for _, m in page_means) - min(m for _, m in page_means)
        if spread > loud_band:
            fail("逐页人声响度极差 %.1f dB 超 %.1f dB（%s）——跑 audio_polish.py "
                 "响度对齐后 --assemble-only 重混"
                 % (spread, loud_band,
                    "、".join("p%d:%.1f" % x for x in page_means[:6])))
        else:
            ok("响度一致：%d 页人声窗口极差 %.1f dB ≤ %.1f dB"
               % (len(page_means), spread, loud_band))

    mfccs = {int(k): tp.get("mfcc") for k, tp in tts_pages_all.items()
             if tp.get("mfcc") and int(k) >= 1}
    if _tts.get("backend") == "cosyvoice" and len(mfccs) < 3:
        fail("音色一致：MFCC 可分析页不足 3 页（%d）——CosyVoice 对齐产物不完整" % len(mfccs))
    if len(mfccs) >= 3:
        def _cos(a, b):
            na, nb = np.linalg.norm(a), np.linalg.norm(b)
            return float(np.dot(a, b) / (na * nb)) if na and nb else 0.0
        mat = np.array(list(mfccs.values()))
        med_vec = np.median(mat, axis=0)
        sims = {no: _cos(np.array(v), med_vec) for no, v in mfccs.items()}
        low = {no: s for no, s in sims.items()
               if s < float(q.get("timbre_min_cos", 0.965))}
        if low:
            overrides = lr.get("timbre_overrides") or {}
            unresolved = []
            for no, score in low.items():
                ent = overrides.get(str(no)) or {}
                if ent.get("human_confirmed") is True and str(ent.get("note") or "").strip():
                    continue
                unresolved.append((no, score))
            if unresolved:
                fail("音色相似度低：第 %s 页谱向量偏离中位（%s）——整页重合成；"
                     "仅确认是内容差异且听感稳定时，才在 listen_review.json 的 "
                     "timbre_overrides 人工放行"
                     % (",".join(str(n) for n, _ in unresolved),
                        "、".join("%.3f" % low[n] for n, _ in unresolved)))
            else:
                ok("音色低相似页均有人耳放行依据：%s" % sorted(low))
        else:
            ok("音色一致：%d 页谱向量与中位相似度 ≥%.3f"
               % (len(mfccs), float(q.get("timbre_min_cos", 0.965))))

    # ---- 语调（韵律）一致：逐页 F0 中位/起伏对全片中位 ----
    # MFCC 是频谱包络（对音色敏感、对语调 contour 不敏感）；F0 才能量化
    # 「这页听起来低沉/平淡、那页高亢/起伏」的页间语调漂移。
    def _f0_stats(path):
        import wave as _w
        try:
            if path.lower().endswith((".mp3", ".m4a", ".ogg")):
                # edge 兜底路径的压缩音频：wave 读不了，转 PCM 再分析
                import tempfile, subprocess as _sp
                import imageio_ffmpeg as _iff
                fd, tmp = tempfile.mkstemp(suffix=".wav"); os.close(fd)
                _sp.run([_iff.get_ffmpeg_exe(), "-y", "-i", path, "-c:a",
                         "pcm_s16le", tmp], capture_output=True)
                path = tmp
            w = _w.open(path); sr = w.getframerate(); n = w.getnframes()
            x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32)
            w.close()
        except Exception:
            return None
        hop_n, win_n = int(sr * 0.16), int(sr * 0.04)
        f0s = []
        for i in range(0, len(x) - win_n, hop_n):
            seg = x[i:i + win_n] * np.hanning(win_n)
            if float(np.sqrt((seg ** 2).mean())) < 300:
                continue
            ac = np.correlate(seg, seg, 'full')[win_n - 1:]
            lo, hi = int(sr / 400), int(sr / 70)
            if hi >= len(ac):
                continue
            pk = lo + int(np.argmax(ac[lo:hi]))
            if ac[pk] > 0.35 * ac[0]:
                f0s.append(sr / pk)
        if len(f0s) < 12:
            return None
        a = np.array(f0s)
        return float(np.median(a)), float(np.percentile(a, 90) - np.percentile(a, 10))

    f0_rows = {}
    for k, tp in tts_pages_all.items():
        no = int(k)
        if no < 1 or not tp.get("audio"):
            continue
        ap = os.path.join(work, "audio", os.path.basename(tp["audio"]))
        if os.path.exists(ap):
            st = _f0_stats(ap)
            if st:
                f0_rows[no] = st
    if len(f0_rows) < 5 and tts_pages_all:
        fail("语调一致：可分析页不足 5 页（%d 页）——F0 门禁不得静默失效" % len(f0_rows))
    if len(f0_rows) >= 5:
        f0_dev_max = float(q.get("f0_dev_max", 0.08))
        rng_dev_max = float(q.get("f0_range_dev_max", 0.25))
        med_f0 = float(np.median([v[0] for v in f0_rows.values()]))
        med_rng = float(np.median([v[1] for v in f0_rows.values()]))
        f0_bad = {}
        for no, (f0, rng) in sorted(f0_rows.items()):
            d = f0 / med_f0 - 1.0
            dr = rng / med_rng - 1.0 if med_rng else 0.0
            if abs(d) > f0_dev_max or abs(dr) > rng_dev_max:
                f0_bad[no] = (d, dr)
        if f0_bad:
            fail("语调一致：第 %s 页 F0/起伏偏离全片中位（%s）——atempo "
                 "治不了语调；固定声音配置，用 page_seed 生成候选并人耳 A/B"
                 % (",".join(map(str, sorted(f0_bad))),
                    "、".join("p%d F0%+.0f%% 起伏%+.0f%%" % (n, d * 100, dr * 100)
                              for n, (d, dr) in sorted(f0_bad.items()))))
        else:
            ok("语调一致：%d 页 F0 中位 %.0fHz、起伏对中位偏差 ≤%.0f%%/%.0f%%"
               % (len(f0_rows), med_f0, f0_dev_max * 100, rng_dev_max * 100))


    def _norm_anon(s):
        import unicodedata
        s = unicodedata.normalize("NFKC", s or "")
        s = re.sub(r"\s+", "", s)
        # 繁体高频：繁转简映射（覆盖机构相关字）
        _T2S = str.maketrans("中國科學院大學研究所員匯報師範交通航空航天郵電", "中国科学院大学研究所员汇报师范交通航空航天邮电")
        return s.translate(_T2S)

    # ---- P2：人工环节产物化——A/B 定稿与试听判定是门禁不是建议 ----
    pron_p = os.path.join(work, "pron.json")
    if os.path.exists(pron_p):
        ptable = json.load(open(pron_p))
        # 拼读类条目：替换值为 ≥4 字纯汉字（含间隔号）——等重拼读丢重音风险
        spelled = {k: v for k, v in ptable.items()
                   if re.fullmatch(r"[\u4e00-\u9fff·]{4,}", str(v))}
        dec_p = os.path.join(work, "pron_ab", "decisions.json")
        decs = json.load(open(dec_p)) if os.path.exists(dec_p) else {}
        missing = [k for k in spelled if k not in decs]
        if missing:
            fail("拼读类正音条目 %s 缺 A/B 定稿记录（pron_ab/decisions.json）——"
                 "汉字等重拼读必须人耳 A/B 定稿后使用" % missing[:5])
        else:
            ok("正音 A/B 定稿：%d 条拼读条目均有 decisions.json 记录" % len(spelled))
    import pron_review
    opening_text = (tts_pages_all.get("0") or {}).get("text") or ""
    pron_errors = pron_review.validate_review(content, opening_text, work,
                                               final=True, check_table=True)
    if pron_errors:
        fail("多音字最终人耳审核未完成：共 %d 条（%s%s）"
             % (len(pron_errors), "；".join(pron_errors[:3]),
                "…" if len(pron_errors) > 3 else ""))
    elif (pron_review.expected_occurrences(content, opening_text)):
        ok("多音字逐处审核：拼音、语境决策与人耳确认全部完成")

    pc_p = os.path.join(work, "pron_check.json")
    if not os.path.exists(pc_p):
        fail("缺 pron_check.json——ASR 读音回验未运行")
    else:
        pc = json.load(open(pc_p))
        bad_pc = [x for x in pc if x.get("verdict") == "bad"]
        if bad_pc:
            fail("读音回验仍有 %d 条硬错" % len(bad_pc))
        elif os.path.getmtime(pc_p) + 1 < os.path.getmtime(os.path.join(work, "tts.json")):
            fail("pron_check.json 早于 tts.json——重合成后必须重新回验")
        else:
            ok("读音 ASR 回验无硬错（多音字声调仍以人耳确认为准）")

    samples = [f for f in os.listdir(work)
               if f.startswith("voice_sample") and f.lower().endswith(".wav")]
    if not samples:
        fail("缺 voice_sample*.wav——无法做人耳听感验收")
    if not lr:
        fail("缺有效 listen_review.json——音色/语速/读音人耳验收是硬门")
    else:
        lr_samples = lr.get("samples") or []
        bad_l = [s for s in lr_samples if s.get("verdict") not in ("pass", "ok")]
        if bad_l:
            fail("人耳试听存在未通过项（%s）" % bad_l[:3])
        if lr.get("human_confirmed") is not True:
            fail("listen_review.json 必须 human_confirmed=true；模型不能代替人耳签收")
        for field in ("voice_consistency", "rate_consistency"):
            if lr.get(field) not in ("pass", "ok"):
                fail("listen_review.json 的 %s 未通过" % field)
        current_audio_hash = {}
        for no, p in voiced:
            path = os.path.join(work, "audio", os.path.basename(p["audio"]))
            if os.path.exists(path):
                current_audio_hash[str(no)] = file_sha256(path)
        if lr.get("audio_sha256") != current_audio_hash:
            fail("listen_review.json 的全片音频指纹不匹配——任一源音频变化后必须重新试听签收")
        covered = {c for s in lr_samples for c in (s.get("covers") or [])}
        required = {"opening", "number", "polyphone", "term", "fastest", "slowest", "timbre"}
        if required - covered:
            fail("试听覆盖不全：缺 %s" % sorted(required - covered))
        missing_files = [s.get("file") for s in lr_samples
                         if not s.get("file") or not os.path.exists(
                             os.path.join(work, os.path.basename(s["file"])))]
        if missing_files:
            fail("试听记录缺音频文件：%s" % missing_files[:5])
        bad_hashes = []
        for s in lr_samples:
            if not s.get("file"):
                continue
            path = os.path.join(work, os.path.basename(s["file"]))
            if os.path.exists(path) and (not s.get("sha256")
                                         or file_sha256(path) != s["sha256"]):
                bad_hashes.append(s["file"])
        if bad_hashes:
            fail("试听样本已变化或缺 sha256：%s——重新试听，不能沿用旧签收" % bad_hashes[:5])
        if lr_samples and not bad_l and lr.get("human_confirmed") is True \
                and all(lr.get(f) in ("pass", "ok")
                        for f in ("voice_consistency", "rate_consistency")) \
                and lr.get("audio_sha256") == current_audio_hash \
                and not (required - covered) and not missing_files and not bad_hashes:
            ok("人耳试听：%d 个样本覆盖读音/开场/最快/最慢/音色，音色与语速一致性通过"
               % len(lr_samples))

    # ---- 全片身份清零：字幕 + 页面文本 + 封面文案都不得出现单位/汇报人字样 ----
    IDENTITY_HARD = re.compile(
        r"汇报人|Presenter[:：]|中国科学院|中科院|ISCAS|软件研究所", re.IGNORECASE)
    IDENTITY_SOFT = re.compile(
        r"[一-鿿]{0,6}(大学|研究所|学院|实验室)|Institute|University|Laboratory",
        re.IGNORECASE)
    id_bad = 0
    for s in srt:
        if re.search(r"https?://|arxiv\.org|doi\.org|www\.", s["text"]):
            fail("字幕念了网址：「%s」——网址只放页面" % s["text"])
        m = IDENTITY_HARD.search(_norm_anon(s["text"]))
        if m:
            fail("字幕出现身份字样「%s」——全片匿名，改旁白后重跑该页" % m.group(0))
            id_bad += 1
    for pi, p in enumerate(content["pages"], 1):
        m = IDENTITY_HARD.search(_norm_anon(json.dumps(p, ensure_ascii=False)))
        if m:
            fail("第%d页页面文本残留身份字样「%s」（含封面汇报人/单位槽）"
                 % (pi, m.group(0)))
            id_bad += 1
        blob = json.dumps(p, ensure_ascii=False)
        if p.get("kind") != "refs" and IDENTITY_SOFT.search(_norm_anon(blob)):
            warn("第%d页疑似单位字样——审核确认是讲他人工作还是身份信息" % pi)
    cover_json_p = os.path.join(work, "cover", "cover_meta.json")
    if os.path.exists(cover_json_p):
        blob = open(cover_json_p, encoding="utf-8").read()
        m = IDENTITY_HARD.search(_norm_anon(blob))
        if m:
            fail("封面文案出现身份字样「%s」——source 只写会议/期刊+年份" % m.group(0))
            id_bad += 1
    if not id_bad and not any(re.search(r"https?://|arxiv", s["text"]) for s in srt):
        ok("字幕无网址残留；全片无汇报人/单位身份字样")

    # ---- 间隙试听样本导出（人工听感用；bgm 启用时验轻松不抢，禁用时验干净无乐）----
    if gap_mean is not None:
        try:
            g0 = None
            for pg in timeline["pages"]:
                a0 = pg["t0"] + pg["lead_in"] + (pg.get("audio_dur") or 0) + 0.15
                a1 = pg["t0"] + pg.get("seg_dur", 4) - 0.15
                if a1 - a0 >= 0.9:
                    g0 = (a0, a1)
                    break
            if g0:
                sample = os.path.join(work, "bgm_sample.wav")
                subprocess.run([ff, "-y", "-ss", str(g0[0]), "-to", str(g0[1]),
                                "-i", video, "-vn", sample],
                               capture_output=True)
                print("[门禁][样本] 背景音试听片段 → %s（请人耳确认轻松愉快、不抢人声）" % sample)
        except Exception:
            pass

    # ---- 动画生效：讲解时刻帧 ≠ 纯底图（refs/closing 无图区，不参与） ----
    anim_checked = 0
    for pg in timeline["pages"][1:]:
        if pg.get("kind") in ("refs", "closing"):
            continue
        segs = pg.get("segments") or []
        if not segs:
            continue
        seg = segs[0]
        t = pg["t0"] + (seg["t"][0] + seg["t"][1]) / 2
        fdst = os.path.join(frames_dir or "/tmp", "anim-%02d.png" % pg["idx"])
        grab_frame(ff, video, t, fdst)
        f = Image.open(fdst).resize((480, 270))
        base = Image.open(os.path.join(work, pg["slide"])).resize((480, 270))
        if frame_diff_rate(f, base, tol=12) > 0.985:
            warn("第%d页讲解时刻画面与底图几乎相同——光标/高亮没画上？"
                 % pg["page_no"])
        else:
            anim_checked += 1
    if anim_checked:
        ok("动画生效抽检：%d 页讲解时刻有光标/高亮/放大痕迹" % anim_checked)

    n_zoom = sum(len(p.get("zooms") or []) for p in timeline["pages"])
    print("\n—— 汇总 ——")
    print("错误 %d 条，警告 %d 条；放大段 %d 个；光标关键帧 %d 个"
          % (len(FAILS), len(WARNS), n_zoom,
             sum(len(p.get("cursor") or []) for p in timeline["pages"])))
    if FAILS:
        raise SystemExit(1)


def _sec(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))


if __name__ == "__main__":
    main()

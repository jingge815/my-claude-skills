#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B 站冷开场与前三分钟节奏审核。

opening.json 示例：
{
  "narration": "只是给数据换个摆法，对比最先进的 PIM 方案，平均吞吐提升 62%。问题不在算力，而在 KV cache 被绑在一个通道里。接下来用一张布局图和一组实验，看懂 BlockPIM 怎么解开这个上限。",
  "claims": [{"quote": "对比最先进的 PIM 方案，平均吞吐提升 62%",
              "source_page": 1, "source_excerpt": "对比最先进的 PIM 方案，平均吞吐提升 62%",
              "scope": "对比最先进的 PIM 方案"}],
  "beats": [
    {"name": "hook", "page": 0, "quote": "平均吞吐提升 62%", "by": 12},
    {"name": "problem", "page": 0, "quote": "问题不在算力", "by": 45},
    {"name": "answer", "page": 1, "quote": "跨通道块布局", "by": 90},
    {"name": "evidence", "page": 1, "quote": "归一化吞吐达到 12.27 倍", "by": 150},
    {"name": "roadmap", "page": 2, "quote": "先从大模型推理为什么慢讲起", "by": 180}
  ]
}

quote 必须逐字存在于该页旁白。最终检查用真实词级时间戳计算每句何时出现，
不是只检查计划里写了 0–180 秒。
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as cfgmod  # noqa: E402


BEATS = ("hook", "problem", "answer", "evidence", "roadmap")
GENERIC_START = re.compile(
    r"^(大家好|哈喽|嗨|欢迎|今天用几分钟|今天我们读|今天来讲|本篇视频|这期视频)")
URL_RE = re.compile(r"https?://|arxiv\.org|doi\.org|www\.", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")


def opening_path(work):
    return os.path.join(os.path.abspath(work), "opening.json")


def load_opening(work, cfg, content=None):
    path = opening_path(work)
    required = bool(cfg.get("cover", {}).get("require_opening_plan", True))
    if os.path.exists(path):
        try:
            data = json.load(open(path))
        except Exception as e:
            raise SystemExit("opening.json 解析失败：%s" % e)
        if content is not None:
            errors = validate_opening(data, content, cfg)
            if errors:
                raise SystemExit("opening.json 未通过：\n- " + "\n- ".join(errors[:20]))
        return str(data.get("narration") or "").strip()
    if required:
        raise SystemExit("缺 opening.json：先写内容型冷开场与前三分钟 beats，不能用通用开场白代替")
    return str(cfg.get("cover", {}).get("opening_line") or "").strip()


def _page_text(content, page):
    narr = content.get("narration") or {}
    if isinstance(narr, list):
        narr = {str(i + 1): t for i, t in enumerate(narr)}
    return str(narr.get(str(page)) or "")


def _limits(cfg):
    oc = cfg.get("opening", {}) or {}
    return {
        "hook": float(oc.get("hook_by", 12)),
        "problem": float(oc.get("problem_by", 45)),
        "answer": float(oc.get("answer_by", 90)),
        "evidence": float(oc.get("evidence_by", 150)),
        "roadmap": float(oc.get("roadmap_by", 180)),
    }


def validate_opening(data, content, cfg):
    errors = []
    narr = str(data.get("narration") or "").strip()
    oc = cfg.get("opening", {}) or {}
    n_chars = len(re.sub(r"\s+", "", narr))
    lo, hi = int(oc.get("min_chars", 60)), int(oc.get("max_chars", 190))
    if not lo <= n_chars <= hi:
        errors.append("冷开场正文 %d 字，应在 %d–%d 字（约 15–45 秒）" % (n_chars, lo, hi))
    if GENERIC_START.search(narr):
        errors.append("冷开场不能以问候/‘今天讲一篇论文’开头；第一句直接给冲突、痛点或结果")
    if URL_RE.search(narr):
        errors.append("冷开场不得念网址")
    if len(content.get("pages") or []) < 1:
        errors.append("content 没有页面")

    claims = data.get("claims") or []
    if not claims:
        errors.append("claims 至少一条：开场的关键结论必须回链到底稿")
    for i, claim in enumerate(claims):
        quote = str(claim.get("quote") or "").strip()
        excerpt = str(claim.get("source_excerpt") or "").strip()
        scope = str(claim.get("scope") or "").strip()
        try:
            page = int(claim.get("source_page"))
        except (TypeError, ValueError):
            errors.append("claims[%d] source_page 不是页码" % i)
            continue
        if quote not in narr:
            errors.append("claims[%d] quote 不在冷开场原文中" % i)
        source = _page_text(content, page) + "\n" + json.dumps(
            (content.get("pages") or [])[page - 1] if 0 < page <= len(content.get("pages") or []) else {},
            ensure_ascii=False)
        if not excerpt or excerpt not in source:
            errors.append("claims[%d] source_excerpt 在第 %s 页底稿中找不到" % (i, page))
        if NUM_RE.search(quote) and (not scope or scope not in quote):
            errors.append("claims[%d] 数字结论必须把 scope 比较对象/场景写进 quote，不能只写‘快 62%%’" % i)
    for num in set(NUM_RE.findall(narr)):
        if not any(num in str(c.get("quote") or "") for c in claims):
            errors.append("冷开场数字 %s 没有对应 claims 证据" % num)

    limits = _limits(cfg)
    beats = data.get("beats") or []
    by_name = {}
    for i, beat in enumerate(beats):
        name = str(beat.get("name") or "")
        if name not in BEATS:
            errors.append("beats[%d] 未知节拍 %s" % (i, name))
            continue
        if name in by_name:
            errors.append("节拍 %s 重复" % name)
        by_name[name] = beat
        try:
            page = int(beat.get("page"))
            deadline = float(beat.get("by"))
        except (TypeError, ValueError):
            errors.append("节拍 %s 的 page/by 非法" % name)
            continue
        text = narr if page == 0 else _page_text(content, page)
        quote = str(beat.get("quote") or "").strip()
        if not quote or quote not in text:
            errors.append("节拍 %s 的 quote 不在第 %d 页旁白中" % (name, page))
        if deadline > limits[name] + 1e-6:
            errors.append("节拍 %s 计划截止 %.0fs，晚于要求 %.0fs" % (name, deadline, limits[name]))
    for name in BEATS:
        if name not in by_name:
            errors.append("缺 %s 节拍" % name)
    if "hook" in by_name and by_name["hook"].get("page") != 0:
        errors.append("hook 必须落在 page 0 冷开场")
    for name in ("answer", "evidence"):
        if name in by_name and not (isinstance(by_name[name].get("page"), int)
                                    and by_name[name].get("page") >= 1):
            errors.append("%s 必须在正文页展开，不能只在封面口里预告" % name)
    return errors


def validate_cover(cover, opening):
    errors = []
    title = str(cover.get("main_title") or "")
    nums = set(NUM_RE.findall(title))
    if not nums:
        return errors
    quote = str(cover.get("claim_quote") or "")
    claims = opening.get("claims") or []
    if not any(quote and quote == str(c.get("quote") or "") for c in claims):
        errors.append("封面含数字时必须设置 claim_quote，逐字引用 opening.json 已核证的一条 claims.quote")
    for num in nums:
        if num not in quote:
            errors.append("封面数字 %s 不在 claim_quote 的证据句中" % num)
    if "快" in title and not re.search(r"速度|时延|延迟|加速", quote):
        errors.append("封面不能把吞吐提升简写成‘快’：只有证据句明确是速度/时延/加速时才可用")
    return errors


def _quote_time(page, tts_page, quote):
    from build_timeline import align_words
    text = str(tts_page.get("text") or "")
    pos = text.find(quote)
    if pos < 0:
        return None
    aligned = align_words(text, tts_page.get("words") or [])
    if not aligned:
        return None
    hits = [w for start, end, w in aligned if start < pos + len(quote) and end > pos]
    if not hits:
        return None
    return float(page.get("t0") or 0) + float(page.get("lead_in") or 0) + hits[0]["off"]


def final_check(work, content, cfg):
    data = json.load(open(opening_path(work)))
    errors = validate_opening(data, content, cfg)
    if errors:
        return [], errors
    timeline = json.load(open(os.path.join(work, "timeline.json")))
    tts = json.load(open(os.path.join(work, "tts.json")))
    pages = {int(p["page_no"]): p for p in timeline.get("pages") or []}
    report = []
    for beat in data.get("beats") or []:
        no, name = int(beat["page"]), beat["name"]
        tp = (tts.get("pages") or {}).get(str(no)) or {}
        actual = _quote_time(pages.get(no) or {}, tp, beat["quote"])
        item = {"name": name, "page": no, "quote": beat["quote"],
                "by": beat["by"], "actual_start": actual}
        if actual is None:
            errors.append("节拍 %s 无法从真实词级时间戳定位" % name)
        elif actual > float(beat["by"]) + 0.15:
            errors.append("节拍 %s 实际 %.1fs 才出现，超过承诺 %.1fs"
                          % (name, actual, float(beat["by"])))
            item["verdict"] = "late"
        else:
            item["verdict"] = "ok"
        report.append(item)
    p0 = pages.get(0) or {}
    max_audio = float((cfg.get("opening", {}) or {}).get("max_audio_sec", 45))
    if float(p0.get("audio_dur") or 0) > max_audio:
        errors.append("冷开场音频 %.1fs，超过 %.0fs" % (p0["audio_dur"], max_audio))
    cfgmod.atomic_dump({"beats": report, "errors": errors},
                       os.path.join(work, "opening_check.json"), ensure_ascii=False, indent=1)
    return report, errors


def main():
    ap = argparse.ArgumentParser(description="冷开场与前三分钟节奏门禁")
    ap.add_argument("--work", required=True)
    ap.add_argument("--content", required=True)
    ap.add_argument("--config")
    ap.add_argument("--final", action="store_true", help="结合 timeline/tts 检查实际出现时刻")
    args = ap.parse_args()
    work = os.path.abspath(args.work)
    cfg = cfgmod.load(args.config)
    content = json.load(open(args.content))
    data = json.load(open(opening_path(work)))
    errors = validate_opening(data, content, cfg)
    if args.final and not errors:
        _, errors = final_check(work, content, cfg)
    for msg in errors:
        print("[开场][错误] " + msg)
    if errors:
        raise SystemExit(1)
    print("开场审核通过：关键结论有出处，hook/problem/answer/evidence/roadmap 五节拍齐全"
          + ("，实际时刻均在截止时间内" if args.final else ""))


if __name__ == "__main__":
    main()

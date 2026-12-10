#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐处确认多音字读音，并把确认后的替换写入 pron.json。

合成前：
    python pron_review.py --content content_video.json --work .
    # 编辑 pron_review.json：每处填写 pinyin、action、reason；replace 再填 match/spoken
    python pron_review.py --content content_video.json --work . --check --write-table

合成后：
    python pron_review.py --content content_video.json --work . --final

keep 表示按原字合成，replace 表示只在 TTS 输入中用 spoken 替换 match。
verified 必须在合成后人耳确认，ASR 不能区分「行 háng/xíng」这类同字异调。
"""

import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as cfgmod  # noqa: E402


POLYPHONE_READINGS = {
    "行": "háng xíng hàng héng".split(),
    "重": "chóng zhòng".split(),
    "参": "cān shēn cēn".split(),
    "差": "chā chà chāi cī".split(),
    "长": "cháng zhǎng".split(),
    "载": "zǎi zài".split(),
    "弹": "dàn tán".split(),
    "泊": "bó pō".split(),
    "度": "dù duó".split(),
    "调": "diào tiáo".split(),
    "处": "chǔ chù".split(),
    "模": "mó mú".split(),
    "率": "lǜ shuài".split(),
}

_TONE = {}
for _base, _marks in {
    "a": "āáǎà", "o": "ōóǒò", "e": "ēéěè", "i": "īíǐì",
    "u": "ūúǔù", "ü": "ǖǘǚǜ",
}.items():
    for _tone, _mark in enumerate(_marks, 1):
        _TONE[_mark] = (_base, _tone)


def pinyin_key(value):
    base, tone = "", 0
    for ch in str(value or "").strip().lower():
        if ch in _TONE:
            b, tone = _TONE[ch]
            base += b
        elif ch.isdigit():
            tone = int(ch)
        elif ch in "abcdefghijklmnopqrstuvwxyzüv":
            base += "ü" if ch == "v" else ch
        else:
            return ""
    return base + str(tone) if base and 0 <= tone <= 5 else ""


def normalize_narration(content):
    narr = content.get("narration") or {}
    if isinstance(narr, list):
        narr = {str(i + 1): t for i, t in enumerate(narr)}
    return {str(k): str(v or "") for k, v in narr.items()}


def iter_occurrences(page, text):
    sent_no = 0
    for sm in re.finditer(r"[^。！？；]+[。！？；]?", text or ""):
        sentence = sm.group(0)
        if not sentence.strip():
            continue
        for m in re.finditer("[%s]" % "".join(POLYPHONE_READINGS), sentence):
            ch = m.group(0)
            pos = m.start()
            context = sentence[max(0, pos - 12):pos + 13].replace("\n", " ")
            yield {
                "id": "p%s-s%d-c%d-%s" % (page, sent_no, pos, ch),
                "page": int(page), "sentence_index": sent_no,
                "char_index": pos, "char": ch, "context": context,
                "sentence": sentence.strip(), "pinyin": "", "action": "pending",
                "match": "", "spoken": "", "reason": "", "verified": False,
            }
        sent_no += 1


def expected_occurrences(content, opening=""):
    narr = normalize_narration(content)
    out = []
    if opening:
        out.extend(iter_occurrences(0, opening))
    for page in sorted(narr, key=lambda x: int(x)):
        out.extend(iter_occurrences(page, narr[page]))
    return out


def _fingerprint(content, opening):
    blob = json.dumps(normalize_narration(content), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((blob + "\n" + (opening or "")).encode("utf-8")).hexdigest()


def generate_review(content, opening, work):
    expected = expected_occurrences(content, opening)
    path = os.path.join(work, "pron_review.json")
    old = {}
    if os.path.exists(path):
        try:
            old = {x.get("id"): x for x in json.load(open(path)).get("occurrences", [])}
        except Exception as e:
            raise SystemExit("pron_review.json 解析失败：%s" % e)
    kept_fields = ("pinyin", "action", "match", "spoken", "reason", "verified")
    rows = []
    for item in expected:
        prev = old.get(item["id"]) or {}
        if prev.get("sentence") == item["sentence"] and prev.get("char") == item["char"]:
            for field in kept_fields:
                if field in prev:
                    item[field] = prev[field]
        if prev and prev.get("sentence") != item["sentence"]:
            item["verified"] = False
        rows.append(item)
    data = {"version": 1, "content_sha256": _fingerprint(content, opening),
            "occurrences": rows}
    cfgmod.atomic_dump(data, path, ensure_ascii=False, indent=1)
    return data


def validate_review(content, opening, work, final=False, check_table=False):
    expected = expected_occurrences(content, opening)
    if not expected:
        return []
    path = os.path.join(work, "pron_review.json")
    if not os.path.exists(path):
        return ["缺 pron_review.json：先运行 pron_review.py 生成逐处多音字审核表"]
    try:
        review = json.load(open(path))
    except Exception as e:
        return ["pron_review.json 解析失败：%s" % e]
    rows = review.get("occurrences") or []
    actual = {x.get("id"): x for x in rows}
    table_path = os.path.join(work, "pron.json")
    try:
        table = json.load(open(table_path)) if os.path.exists(table_path) else {}
    except Exception as e:
        return ["pron.json 解析失败：%s" % e]
    errors = []
    for exp in expected:
        row = actual.get(exp["id"])
        if not row:
            errors.append("%s 缺审核记录（%s）" % (exp["id"], exp["context"]))
            continue
        if row.get("sentence") != exp["sentence"]:
            errors.append("%s 的句子已变化：重新运行 pron_review.py 刷新审核表" % exp["id"])
            continue
        ch = row.get("char")
        key = pinyin_key(row.get("pinyin"))
        allowed = {pinyin_key(x) for x in POLYPHONE_READINGS.get(ch, [])}
        if not key or key not in allowed:
            errors.append("%s 的 pinyin 应为 %s 之一（可写声调符号或数字）"
                          % (exp["id"], "/".join(POLYPHONE_READINGS.get(ch, []))))
        action = row.get("action")
        if action not in ("keep", "replace"):
            errors.append("%s 的 action 必须是 keep 或 replace" % exp["id"])
        if not str(row.get("reason") or "").strip():
            errors.append("%s 缺 reason：写明上下文为什么是这个读音" % exp["id"])
        if action == "replace":
            match, spoken = str(row.get("match") or ""), str(row.get("spoken") or "")
            if not match or ch not in match or match not in exp["sentence"]:
                errors.append("%s 的 match 必须是原句中包含 %s 的连续片段" % (exp["id"], ch))
            if not spoken or spoken == match:
                errors.append("%s 选择 replace 时必须填写不同的 spoken" % exp["id"])
            if check_table and match and spoken and table.get(match) != spoken:
                errors.append("%s 的 replace 尚未写入 pron.json：运行 --check --write-table" % exp["id"])
        if final and row.get("verified") is not True:
            errors.append("%s 尚未人耳确认 verified=true（%s %s）"
                          % (exp["id"], ch, row.get("pinyin") or "?"))
    stale = set(actual) - {x["id"] for x in expected}
    if stale:
        errors.append("审核表有 %d 条过期记录：重新运行 pron_review.py 刷新" % len(stale))
    return errors


def write_table(review, work):
    path = os.path.join(work, "pron.json")
    table = json.load(open(path)) if os.path.exists(path) else {}
    additions, conflicts = {}, []
    for row in review.get("occurrences") or []:
        if row.get("action") != "replace":
            continue
        match, spoken = row["match"], row["spoken"]
        if match in table and table[match] != spoken:
            conflicts.append("%s：%s ≠ %s" % (match, table[match], spoken))
        additions[match] = spoken
    if conflicts:
        raise SystemExit("pron.json 与审核表冲突：\n" + "\n".join(conflicts[:10]))
    table.update(additions)
    cfgmod.atomic_dump(table, path, ensure_ascii=False, indent=1)
    return len(additions)


def main():
    ap = argparse.ArgumentParser(description="多音字逐处语境审核")
    ap.add_argument("--content", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--opening", help="opening.json 路径，默认 <work>/opening.json")
    ap.add_argument("--check", action="store_true", help="只检查合成前决策是否完整")
    ap.add_argument("--final", action="store_true", help="额外要求所有读音已人耳确认")
    ap.add_argument("--write-table", action="store_true", help="把 replace 决策写入 pron.json")
    args = ap.parse_args()

    work = os.path.abspath(args.work)
    content = json.load(open(args.content))
    op = args.opening or os.path.join(work, "opening.json")
    opening = ""
    if os.path.exists(op):
        opening = str(json.load(open(op)).get("narration") or "").strip()

    active = args.check or args.final or args.write_table
    if not active:
        review = generate_review(content, opening, work)
        rows = review["occurrences"]
        pending = sum(x["action"] not in ("keep", "replace") for x in rows)
        print("多音字审核表：%d 处，待决定 %d 处 → %s"
              % (len(rows), pending, os.path.join(work, "pron_review.json")))
        print("逐处按上下文填 pinyin/action/reason；replace 另填 match/spoken，再跑 --check --write-table")
        return

    errors = validate_review(content, opening, work, final=args.final,
                             check_table=not args.write_table)
    if errors:
        for msg in errors[:40]:
            print("[读音][错误] " + msg)
        if len(errors) > 40:
            print("[读音] 另有 %d 条错误未显示" % (len(errors) - 40))
        raise SystemExit(1)
    review = json.load(open(os.path.join(work, "pron_review.json")))
    if args.write_table:
        n = write_table(review, work)
        print("已把 %d 个 replace 决策合并进 pron.json" % n)
        errors = validate_review(content, opening, work, final=args.final, check_table=True)
        if errors:
            raise SystemExit("写表后核对失败：\n" + "\n".join(errors[:20]))
    n_verified = sum(x.get("verified") is True for x in review.get("occurrences") or [])
    print("多音字审核通过：%d 处均有语境拼音与决策；人耳确认 %d 处"
          % (len(review.get("occurrences") or []), n_verified))


if __name__ == "__main__":
    main()

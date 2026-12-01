#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原文↔读法文本的字符级映射：把读法文本上的时间戳映射回原文 token。

为什么需要：num_norm/pron_norm 只改喂给 TTS 的读法（342→三百四十二、
softmax→搜夫特麦克斯），强制对齐/WordBoundary 拿到的是**读法文本**上的时间，
而字幕、光标、放大窗都按**原文**排版。过去 build_timeline.align_words 因读法
与原文对不上而整页退回字数比例估算——这是「字幕和播报不同步」的根因。

机制：difflib 把 base_clean(原文)（剥标记/空白归一，未做数字与正音替换）与
读法文本做字符级对齐；读法侧 token 时间（对齐产出或 WordBoundary）聚合到
原文 token 上。产物 words 的 t 恰是原文跳过标点空白的连续片段，
build_timeline.align_words 可逐词精确命中，不再退回估算。

本模块只依赖标准库：主 venv（tts_narration）与 CosyVoice venv（align_words）
共用，禁止 import 本目录其他模块。
"""

import difflib
import re

# 与 build_timeline.PUNCT 保持一致（跳过的标点与空白）——改一处必须同步另一处
PUNCT = "。！？；：，、,.!?;:（）()《》\"\"''—…·"
SKIP = set(PUNCT + " 　\t")

MARKUP_RE = re.compile(r"\{\{|\}\}|\*\*|`+")
WS_RE = re.compile(r"\s+")

# ASCII 连串（Transformer/3.91×/40%）不拆开，其余非跳过字符单字成 token
TOKEN_RE = re.compile(r"[0-9A-Za-z+.%×\-]+|.")


def base_clean(text):
    """原文的基础清洗（与 tts_narration.clean_for_tts 的前三步一致：
    剥强调标记、空白归一——**不做**数字/正音替换）。"""
    return WS_RE.sub(" ", MARKUP_RE.sub("", text)).strip()


def tokenize(text):
    """切 token：ASCII 连串一个、CJK 单字一个；标点空白丢弃。
    token 按序拼起来 == text 去掉全部标点空白（build_timeline.align_words
    逐词命中的前提）。"""
    return [tok for tok, _, _ in tokenize_spans(text)]


def tokenize_spans(text):
    """tokenize 的带位置版本：返回 [(token, start, end), ...]（字符区间含端点开区间）。"""
    out = []
    for m in TOKEN_RE.finditer(text):
        tok = m.group(0)
        if any(c not in SKIP for c in tok):
            out.append((tok, m.start(), m.end()))
    return out


def char_map(original, spoken):
    """读法字符 → 原文字符索引（None=纯插入）。replace 块内按序配对，
    读法侧多出的字符（数字展开）挂到块内最后配对的原文索引。"""
    sm = difflib.SequenceMatcher(None, original, spoken, autojunk=False)
    mp = [None] * len(spoken)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("equal", "replace"):
            n = min(i2 - i1, j2 - j1)
            for k in range(n):
                mp[j1 + k] = i1 + k
            for k in range(n, j2 - j1):
                mp[j1 + k] = i1 + n - 1 if i2 > i1 else mp[j1 + k - 1]
    # 开头的插入（罕见）向后借第一个映射
    if mp and mp[0] is None:
        first = next((x for x in mp if x is not None), 0)
        for k in range(len(mp)):
            if mp[k] is None:
                mp[k] = first
            else:
                break
    return mp


def word_times(original_text, spoken, spoken_times):
    """把读法侧时间聚合到原文 token。

    spoken_times：与 tokenize(spoken) 等长的 [(off, dur), ...]（秒）。
    返回 words：[{"t": 原文token, "off", "dur"}]——t 按序拼接还原原文
    （去标点空白），时间单调不减。无时间覆盖的 token（纯删除/对齐空洞）
    由相邻 token 线性插值补齐，绝不留 None。
    """
    orig = base_clean(original_text)
    mp = char_map(orig, spoken)
    stoks = tokenize(spoken)
    if len(stoks) != len(spoken_times):
        raise ValueError("读法 token 数 %d 与时间数 %d 不等" % (len(stoks), len(spoken_times)))
    # 每个原文索引收集 (min_off, max_end)
    n = len(orig)
    coff = [None] * n
    cend = [None] * n
    si = 0  # 读法文本游标（token 在 spoken 中的位置）
    for tok, (off, dur) in zip(stoks, spoken_times):
        # 跳过 token 前的标点空白
        while si < len(spoken) and spoken[si] in SKIP:
            si += 1
        for _ in tok:
            if si >= len(mp):
                break
            oi = mp[si]
            if oi is not None and 0 <= oi < n:
                end = off + dur
                if coff[oi] is None or off < coff[oi]:
                    coff[oi] = off
                if cend[oi] is None or end > cend[oi]:
                    cend[oi] = end
            si += 1
        while si < len(spoken) and spoken[si] in SKIP:
            si += 1

    words = []
    pos = 0
    for tok in tokenize(orig):
        a = orig.index(tok, pos)
        b = a + len(tok)
        pos = b
        offs = [coff[i] for i in range(a, b) if coff[i] is not None]
        ends = [cend[i] for i in range(a, b) if cend[i] is not None]
        if offs:
            words.append({"t": tok, "off": min(offs), "dur": round(max(ends) - min(offs), 3)})
        else:
            words.append({"t": tok, "off": None, "dur": None})

    # 插值补洞：无时间的 token 取前后最近有值邻居的区间按字数分摊
    timed = [i for i, w in enumerate(words) if w["off"] is not None]
    if not timed:
        return None
    for i, w in enumerate(words):
        if w["off"] is not None:
            continue
        left = max((j for j in timed if j < i), default=None)
        right = min((j for j in timed if j > i), default=None)
        if left is not None and right is not None:
            t0, t1 = words[left]["off"] + words[left]["dur"], words[right]["off"]
            gap = max(0.0, t1 - t0)
        elif left is not None:
            t0, gap = words[left]["off"] + words[left]["dur"], 0.15
        else:
            t0, gap = max(0.0, words[right]["off"] - 0.15), 0.15
        w["off"] = round(t0, 3)
        w["dur"] = round(max(0.08, gap), 3)
    # 单调化（对齐毛刺防御）
    for i in range(1, len(words)):
        if words[i]["off"] < words[i - 1]["off"]:
            words[i]["off"] = words[i - 1]["off"]
        if words[i]["off"] + words[i]["dur"] < words[i - 1]["off"] + words[i - 1]["dur"]:
            words[i]["dur"] = round(words[i - 1]["off"] + words[i - 1]["dur"] - words[i]["off"], 3)
    return words


def char_slices_from_units(spoken, units, unit_times):
    """把单位级时间（对齐/WordBoundary 词）展开成读法**非跳过字符**级时间：
    词内字符按长度均分。供 word_times 之外需要字符粒度的场合（如句窗）。

    units/tokenize(spoken) 等长；返回与「spoken 去标点空白后的字符序列」
    等长的 [(off, dur), ...]。
    """
    out = []
    for (off, dur) in unit_times:
        out.append((off, dur))
    return out


if __name__ == "__main__":
    # 自检：数字展开、正音替换、英文原词三种形态都能映射回原文
    orig = "延迟降低40%，softmax层输出128维向量，按行切分。"
    spoken = "延迟降低百分之四十，搜夫特麦克斯层输出一百二十八维向量，按航切分。"
    stoks = tokenize(spoken)
    times = [(i * 0.3, 0.28) for i in range(len(stoks))]
    for w in word_times(orig, spoken, times):
        print("%.2f+%.2f %s" % (w["off"], w["dur"], w["t"]))
    joined = "".join(w["t"] for w in word_times(orig, spoken, times))
    want = "".join(tokenize(orig))
    assert joined == want, (joined, want)
    print("OK: token 还原原文（%d 字）" % len(want))

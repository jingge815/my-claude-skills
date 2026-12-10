#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 正音：多音字与英文术语的读法校正（只改读法文本，不碰原文）。

用户实测两类问题：
  1. 多音字按常见音念错——「按行切分」的行是 háng，TTS 念成 xíng；
  2. 英文术语读音不准——softmax / pipeline 这类词，TTS 读得含糊或跑调。

机制与 num_norm 同构：替换只作用于喂给 TTS 的读法文本，字幕与旁白原文不变；
每条替换记录 (原文, 读法) 存进 tts.json 的 pron_map 供溯源核对。

正音表来自两个层级：
  - <工作目录>/pron.json：本次视频的校正表（制作 agent 维护）——试听发现读错
    就补一条 {"原词": "替换读法"}，重合成该页即可；键支持长短混排，按最长匹配替换；
  - pron_review.py + pron_review.json：合成前逐处记录上下文、拼音、keep/replace
    决策与理由；合成后逐处人耳确认。扫描清单只是提示，不自动猜语境。

pron.json 写法示例：
    {"按行切分": "按航切分", "逐行": "逐航", "softmax": "搜夫特·麦克斯"}
英文术语的正音替换用近似汉字拼出目标读音；拿不准就先试听再定，宁缺毋滥——
错误替换比原始读音更糟。
多音节英文词（softmax/roofline/Transformer 这类）推荐**间隔号分组**写法
（「搜夫特·麦克斯」「鲁夫·莱恩」）：平铺等重拼读会丢英文重音/弱读，听感成
逐字拼读；间隔号让 TTS 按两个词组处理，产生重音分组，实测普遍更自然。
分组条目同样要先出 A/B 候选样本（pron_ab/）人耳定稿（见 SKILL 正音环节）。
"""

import json
import os
import re

# 疑似多音字（技术讲解高频且真有歧义）：扫到就报告上下文，由人决定是否正音。
# 「率/模/处/调」这类在技术语境读法固定的不进清单，避免提示淹没在误报里。
POLYPHONE_CHARS = "行重参差长载弹泊度调处模率"
# 仅用于控制台提示去噪；正式 pron_review.py 仍逐处审核，不能整段忽略。
_POLY_IGNORE = re.compile(r"银行|行业|进行|行为|执行|行程|发行|行事|行人|行政")


def load_table(work_dir):
    """读 <work>/pron.json；不存在返回空 dict。"""
    p = os.path.join(os.path.abspath(work_dir or "."), "pron.json")
    if os.path.exists(p):
        try:
            data = json.load(open(p))
            return {str(k): str(v) for k, v in data.items() if str(k).strip()}
        except Exception as e:
            raise SystemExit("pron.json 解析失败：%s；不能忽略正音表继续合成" % e)
    return {}


def apply_table(text, table):
    """最长匹配替换。返回 (读法文本, [(原文, 读法), ...])。"""
    if not table:
        return text, []
    keys = sorted(table, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(k) for k in keys))
    mapping = []

    def _sub(m):
        mapping.append((m.group(0), table[m.group(0)]))
        return table[m.group(0)]

    return pattern.sub(_sub, text), mapping


def scan_polyphones(text):
    """报告疑似多音字上下文；忽略词只作用于它自己的那个字，不吞掉邻近风险字。"""
    hits = []
    ignored = [m for m in _POLY_IGNORE.finditer(text)]
    for m in re.finditer("[%s]" % POLYPHONE_CHARS, text):
        if any(im.start() <= m.start() < im.end() and m.group(0) in im.group(0)
               for im in ignored):
            continue
        hits.append(text[max(0, m.start() - 6):m.start() + 7])
    return hits


def clean_for_tts(text, work_dir=None):
    """TTS 输入清洗入口：套用正音表。返回 (读法文本, pron_map)。"""
    table = load_table(work_dir)
    return apply_table(text, table)


if __name__ == "__main__":
    tests = [
        "引擎按行切分键值对，再逐行送去计算。",
        "softmax 的输出概率，batch 大小取 128。",
    ]
    for t in tests:
        print("原文:", t)
        print("疑似多音字:", scan_polyphones(t))
    print("示例表替换:", apply_table(
        "引擎按行切分，softmax 归一化。",
        {"按行切分": "按航切分", "softmax": "搜夫特麦克斯"}))

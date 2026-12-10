#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdf2video 模板配置加载。

固化项（背景音乐配方、主播音、音量、字幕字体、封面模板）写在 config.example.toml；
想长期改默认就复制成 config.toml（已被 .gitignore 忽略，不进仓库）。
所有脚本共享这里的读取逻辑：--config 显式指定 > 技能目录 config.toml >
config.example.toml > 代码内置默认。
"""

import copy
import os
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)

DEFAULTS = {
    "voice": {  # 主播音：女声。backend=cosyvoice 走本地 CosyVoice2（更自然），
                # backend=edge 走 edge-tts 兜底；下面 name/rate/pitch 是 edge 参数
        "backend": "cosyvoice",
        "name": "zh-CN-XiaoxiaoNeural",
        "rate": "-8%",
        "pitch": "+2Hz",
        "volume": "+0%",
        "cosy": {   # CosyVoice2；只有全片统一重合成才可退回 edge，定向修复禁止换后端
            "model_dir": "",      # 留空按常见路径自动发现（~/models/CosyVoice2-0.5B 等）
            "speaker": "中文女",   # sft 模式内置说话人；cross 模式留空走克隆
            "prompt_voice": "zh-CN-XiaoyiNeural",  # 用户选定的默认音色：晓伊克隆（cosy2_xiaoyi）
            "prompt_wav": "",     # 换真人录音克隆源：填 wav 路径（质量上限由提示音决定）
            "speed": 1.0,
            "page_speed": {},    # 定向校准：{"页码": 绝对 speed}，只重合成离群页
            "seed": 20261201,     # 固定采样用于复现，不替代音色/语速验收
            "seed_strategy": "unified",
            "page_seed": {},      # 离群页候选采样；改 seed 后必须重新人耳 A/B
            "threads": 96,
        },
    },
    "bgm": {    # 背景音乐：默认关闭（用户定稿：纯人声解说，不加背景音乐）；
                # 想启用设 enabled=true（固定配方确定性生成或 path 自备）
        "enabled": False,
        "path": "",
        "seed": 20260914,
        "bpm": 72,
        "loop_minutes": 1.0,
        "gain_db": -10.0,   # 相对人声的混音电平（明显可闻，闪避保证不抢）
        "duck_db": -9.0,    # 有人声时侧链压低量
    },
    "mix": {
        "narration_gain_db": 0.0,
        "limiter": 0.95,
    },
    "quality": {    # 三致性门禁（check_video）+ 音频后处理（audio_polish）参数
        "rate_target_chars_per_sec": 0,    # >0 为试听定稿目标；0=首次实测中位并锁定
        "rate_band": 0.08,          # 逐页语速对目标的最大偏差（8%）
        "rate_fix_trigger": 0.045,  # audio_polish 时间缩放触发阈值（4.5%）
        "rate_atempo_max": 0.08,    # 超限不硬拉，按 page_speed 重合成
        "rate_min_speech_sec": 8.0, # 有效语音短于它的页不参与语速均衡/门禁
        "sentence_min_sec": 1.5,
        "sentence_min_chars": 6,
        "sentence_rate_warn_band": 0.25,
        "sentence_rate_hard_band": 0.35,
        "f0_dev_max": 0.08,
        "f0_range_dev_max": 0.25,
        "lufs_target": -19.0,       # 逐页响度对齐目标（积分 LUFS）
        "lufs_gain_max": 6.0,       # 单页静态增益限幅（dB）
        "loudness_band_db": 3.5,    # 成片逐页人声窗口响度极差上限
        "sync_tol_s": 0.15,         # 字幕行时间与词级时间戳重算的允许偏差
        "couple_tol_s": 0.7,        # 光标到位时刻偏离绑定分句窗的容差
        "timbre_min_cos": 0.965,    # 页间谱向量（MFCC）与中位的相似度预警线
    },
    "subtitle": {  # 解说旁白字幕
        "font": "Noto Sans CJK SC",
        "size": 15,             # ASS PlayRes 相对字号
        "primary": "&H00FFFFFF&",
        "outline": "&H00202020&",
        "margin_v": 30,
        "max_chars": 18,        # 每条字幕字数上限
        "hold_gap_s": 1.5,      # 短停顿字幕保持到下行，不改变讲解段时间
        "tail_hold_s": 0.3,     # 长停顿在词尾后多留 0.3 秒
    },
    "video": {
        "fps": 30,
        "crf": 18,
        "preset": "veryfast",
        "lead_in": 0.8,         # 每页旁白前留白（光标入场+呼吸）
        "lead_out": 1.3,        # 每页旁白后留白（收尾）
        "fade": 0.5,            # 页间黑场淡入淡出单边时长
        "zoom_min_sec": 4.0,    # 讲图时长超过它才做局部放大
    },
    "cover": {  # 视频封面模板（B 站风格，脚本按模板绘制）
        "badge": "论文解读",
        "bg": "deep",           # deep=深蓝科技 / light=浅色清新
        "accent": "#FFD54A",    # 高亮标记色
        "duration_sec": 4.5,    # 无开场白音频时的停留时长
        "require_opening_plan": True,
        "opening_line": "",     # 仅兼容显式关闭 opening plan 的旧项目
    },
    "opening": {
        "min_chars": 60, "max_chars": 190, "max_audio_sec": 45,
        "hook_by": 12, "problem_by": 45, "answer_by": 90,
        "evidence_by": 150, "roadmap_by": 180,
    },
}

# 女声白名单：check_video 按它核对「主播音必须是女声且自然」
FEMALE_VOICES = {
    "zh-CN-XiaoxiaoNeural", "zh-CN-XiaoyiNeural",
    "zh-CN-liaoning-XiaobeiNeural", "zh-CN-shaanxi-XiaoniNeural",
    "zh-HK-HiuGaaiNeural", "zh-HK-HiuMaanNeural",
    "zh-TW-HsiaoChenNeural", "zh-TW-HsiaoYuNeural",
}


def _deep_merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def load(path=None):
    """返回合并后的配置 dict；找不到 TOML 就用内置默认。"""
    cfg = copy.deepcopy(DEFAULTS)
    candidates = []
    if path:
        candidates.append(path)
    candidates.append(os.path.join(SKILL_DIR, "config.toml"))
    candidates.append(os.path.join(SKILL_DIR, "config.example.toml"))
    for c in candidates:
        if c and os.path.exists(c):
            with open(c, "rb") as f:
                data = tomllib.load(f)
            _deep_merge(cfg, data)
            break
    return cfg


def font_path():
    """字幕/封面可用的中文字体（优先黑体，封面标题用 Black 重字重）。"""
    cands = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return None


def black_font_path():
    cands = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return font_path()


_FONT_INDEX_CACHE = {}


def load_font(path, size):
    """加载 .ttc 里的简体中文字面（Noto CJK ttc 第 0 面是 JP，字形有日式写法）。"""
    from PIL import ImageFont
    if path not in _FONT_INDEX_CACHE:
        idx = 0
        for i in range(8):
            try:
                f = ImageFont.truetype(path, 16, index=i)
                if "SC" in (f.getname()[1] or ""):
                    idx = i
                    break
            except Exception:
                break
        _FONT_INDEX_CACHE[path] = idx
    return ImageFont.truetype(path, size, index=_FONT_INDEX_CACHE[path])


def atomic_dump(obj, path, **kw):
    """json 原子写：tmp + os.replace。kill 在 dump 中途不会留下损坏文件。"""
    import json as _j, os as _o
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        _j.dump(obj, f, **kw)
    _o.replace(tmp, path)

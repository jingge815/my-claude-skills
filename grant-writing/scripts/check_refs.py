#!/usr/bin/env python3
"""check_refs.py — 文献质量与引用结构机械校验（阶段 2 收尾 / 阶段 6b 文献审计）。

用法：
    check_refs.py <grant目录> [--index 02-资料库/index.md] [--extra-index 02-资料库/index-docs.md]
                  [--proposal 05-申请书.md] [--ccf-list scripts/ccf_venues.txt | --no-ccf]
                  [--top-min 0.60] [--ccf-min 0.80] [--preprint-max 0.20] [--nonacademic-max 0.30]
                  [--library-only] [--json <report.json>] [--quiet]

检查项：
    R01 来源分级统计     读 index.md（与 index-docs.md）卡片：CCF 目录或中文权威期刊 → L1–L3，预印本 → L4，
                         非学术资料 → L5，其余取卡片自报级别；卡片自报级别与 CCF 目录不符记 E（分级不靠自报）
    R02 质量配额         以正文参考文献表为准（评审看的是这张表）：顶级（CCF-A/B + 中文权威期刊）占学术引用
                         ≥ top-min、预印本 ≤ preprint-max，不达标 E；CCF-A/B/C + 中文权威期刊合计 ≥ ccf-min、
                         非学术 ≤ nonacademic-max、未识别出处 ≤ 30%，不达标 W；--library-only 时资料库口径配额不达标 E（阶段 2b 收集门禁）
    R03 卡片字段         六项字段（来源等级 / 相关性 / 支撑论断 / 原文证据 / 匹配判定 / 正式版）加引用条目；
                         被引卡片缺字段或引用条目 → E（阶段 2b 起就阻断，不等交付）
    R04 正式版优先       卡片注明有正式版、正文仍引 arXiv 编号或引用条目仍是 arXiv → E
    R05 参考文献表       条数与类型分布、预印本未标注、每条能否回指卡片（回指不了 E）
    R06 待补全文清单     核心数字 / 核心创新对比 / 直接竞争方法条目未关闭 → E（规则写的是阻断项）
    R07 检索记录         参考文献表中文权威期刊 0 条且 证据覆盖.md 无“中文权威期刊检索记录” → E；
                         --library-only 时要求同时有中文权威期刊与顶会顶刊/CCF 检索记录
    R08 引用条目         被引卡片缺 GB/T 7714 引用条目，或条目无文献类型标识 → E

退出码：0（仅 W/I）或 1（E）。W 级项由评审员逐条处置；E 必须清零才能进入下一阶段。
本脚本只做可脚本化的部分；引用句与论断是否真的匹配（相关度、条件是否相同）由内容评审员按
references/review-matrix.md 与 literature-quality.md 执行。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 中文权威期刊（国内外顶级期刊同等优先；用户点名的期刊都在其中）
CN_TOP = ("软件学报", "计算机学报", "自动化学报", "中国科学：信息科学", "中国科学:信息科学", "中国科学（信息科学）",
          "中国科学(信息科学)", "中国科学：技术科学", "中国科学:技术科学", "通信学报", "电子学报", "计算机研究与发展",
          "Science China Information Sciences")
CARD_FIELDS = ("来源等级", "相关性", "支撑论断", "原文证据", "匹配判定", "正式版")
LEVELS = ("L1", "L2", "L3", "L4", "L5", "未分级")
TYPE_MARK_RE = re.compile(r"\[(C|J|M|D|S|N|R|EB|Z)(?:/OL)?\]")
ACADEMIC_KINDS = ("C", "J", "M", "D", "S")
NONACADEMIC_WORDS = ("白皮书", "新闻", "政策", "官网", "博客", "新闻稿")
CCF_LEVEL = {"A": "L1", "B": "L2", "C": "L3"}
UNKNOWN_MAX = 0.30          # 参考文献表里“未识别出处”占学术引用的上限（W）
DEFAULT_CCF_LIST = Path(__file__).resolve().parent / "ccf_venues.txt"


def clip(s: str, n: int = 40) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def pct(a: int, b: int) -> str:
    return f"{a / b * 100:.1f}%" if b else "—"


# ---------------------------------------------------------------- 卡片
def parse_cards(text: str) -> list[dict[str, str]]:
    """按 ### 分块，取每块的『- 字段：值』。保留含『编号：P…/D…』的学术与非学术卡片。"""
    cards: list[dict[str, str]] = []
    for block in re.split(r"(?m)^###\s+", text)[1:]:
        card: dict[str, str] = {}
        for line in block.splitlines():
            m = re.match(r"^-\s*([^：:]+?)\s*[：:]\s*(.*)$", line)
            if m:
                card[m.group(1).strip()] = m.group(2).strip()
        if re.match(r"[PD]\d+", card.get("编号", "")):
            cards.append(card)
    return cards


# ---------------------------------------------------------------- CCF 目录
def compile_alias(alias: str) -> re.Pattern:
    if alias.isascii():       # 短别名与英文全名：整词、区分大小写（www. 不会命中 WWW）
        return re.compile(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])")
    return re.compile(re.escape(alias), re.I)   # 含非 ASCII：不区分大小写子串


def load_ccf_list(path: Path | None) -> list[tuple[str, str, list[tuple[str, re.Pattern]], str]]:
    """[(级别 A/B/C, 类型 C/J, [(别名, 正则)…], 规范名)]；文件不存在时返回空表（只信自报，不报不符）。"""
    out: list[tuple[str, str, list[tuple[str, re.Pattern]], str]] = []
    if not path or not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) < 3:
            continue
        m = re.match(r"([ABC])(?:\[([CJ])\])?", parts[0].strip().upper())
        if not m:
            continue
        level, kind, name = m.group(1), m.group(2) or "", parts[1].strip()
        pats = [(a.strip(), compile_alias(a.strip())) for a in parts[2].split(";") if a.strip()]
        out.append((level, kind, pats, name))
    return out


def classify_venue(text: str, ccf: list, kind: str | None = None) -> tuple[str, str, str] | None:
    """返回 (级别 A/B/C, 规范名, 命中别名)；多个命中取最长别名（防 ‘Artificial Intelligence’ 抢 ‘…Conference on Artificial Intelligence’）。"""
    best: tuple[int, str, str, str] | None = None
    for level, kkind, pats, name in ccf:
        if kind and kkind and kind != kkind:
            continue
        for alias, rx in pats:
            if rx.search(text):
                key = len(re.sub(r"\s+", "", alias))
                if best is None or key > best[0]:
                    best = (key, level, name, alias)
    return (best[1], best[2], best[3]) if best else None


def is_preprint(text: str) -> bool:
    low = text.lower()
    return "arxiv.org" in low or "arxiv:" in low or "预印本" in text


def is_nonacademic(text: str) -> bool:
    kind, _ = split_ref(text)
    if kind in ("EB", "N", "R", "Z"):
        return True
    return any(w in text for w in NONACADEMIC_WORDS) and not is_preprint(text)


def split_ref(entry: str) -> tuple[str | None, str]:
    """GB/T 7714 条目：返回 (文献类型标识, 标识之后的出处部分)。"""
    m = TYPE_MARK_RE.search(entry)
    if not m:
        return None, ""
    return m.group(1), entry[m.end():]


def card_level(card: dict[str, str], ccf: list) -> tuple[str, str, tuple[str, str, str] | None]:
    """卡片定级：中文权威期刊 > CCF 目录命中 > 预印本 > 非学术 > 自报。返回 (级别, 自报级别, CCF 命中)。"""
    m = re.search(r"L([1-5])", card.get("来源等级", ""))
    explicit = f"L{m.group(1)}" if m else ""
    venue = card.get("引用条目", "") + " " + card.get("出处与年份", "")
    kind, tail = split_ref(card.get("引用条目", ""))
    if kind in ("C", "J") and tail:
        hit = classify_venue(tail, ccf, kind)           # 引用条目是正式版：按出处部分定级
    else:
        # 无引用条目或条目是预印本：用“出处与年份”里最后一个逗号段找正式版出处（有正式版按正式版定级，R04 另报仍引 arXiv）
        free = card.get("出处与年份", "").rsplit("，", 1)[-1]
        hit = classify_venue(free, ccf)
    if any(j in venue for j in CN_TOP):
        return "L1", explicit, hit
    if hit:
        return CCF_LEVEL[hit[0]], explicit, hit      # 目录命中：以目录为准，自报不符由调用方报 E
    if explicit:
        return explicit, explicit, hit               # 目录未收录（ICLR、COLM、中文核心等）：信自报
    if is_preprint(venue):
        return "L4", explicit, hit
    if is_nonacademic(venue):
        return "L5", explicit, hit
    return "未分级", explicit, hit


# ---------------------------------------------------------------- 参考文献表
def parse_reference_section(text: str) -> tuple[str, list[str]]:
    m = re.search(r"(?m)^##\s*参考文献\s*$", text)
    if not m:
        return "", []
    section = text[m.end():]
    return section, re.findall(r"(?m)^\[\d+\].*$", section)


def classify_ref(entry: str, ccf: list) -> str:
    if is_preprint(entry):
        return "L4"
    kind, tail = split_ref(entry)
    if kind is None:
        return "L5" if "http" in entry.lower() else "未分级"
    if kind not in ACADEMIC_KINDS:
        return "L5"
    if kind == "J" and any(j in tail for j in CN_TOP):
        return "L1"
    hit = classify_venue(tail, ccf, kind) or classify_venue(tail, ccf)
    if hit:
        return CCF_LEVEL[hit[0]]
    return "未识别"


def title_key(entry: str) -> str:
    """取题名前 12 个有效字符作回指卡片的键：去掉 [n] 与作者段（首个 ‘. ’ 之前），截到文献类型标识前。"""
    s = re.sub(r"^\[\d+\]\s*", "", entry).strip()
    body = s.split(". ", 1)[1] if ". " in s else s
    m = TYPE_MARK_RE.search(body)
    title = body[:m.start()] if m else body
    return re.sub(r"[^0-9A-Za-z一-鿿]", "", title).lower()[:12]


def card_key_text(card: dict[str, str]) -> str:
    return re.sub(r"[^0-9A-Za-z一-鿿]", "", card.get("引用条目", "") + card.get("出处与年份", "")).lower()


# ---------------------------------------------------------------- 待补清单与中文检索记录
def check_pending(grant_dir: Path) -> list[tuple[str, str, str]]:
    """R06：待补全文清单是否存在、表头字段是否齐、核心/阻断条目是否关闭（未关闭 E）。"""
    path = grant_dir / "02-资料库" / "待补全文.md"
    if not path.is_file():
        return [("R06", "I", "无待补全文清单（02-资料库/待补全文.md 不存在）")]
    text = path.read_text(encoding="utf-8", errors="replace")
    rows = [line.strip() for line in text.splitlines() if line.strip().startswith("|") and line.count("|") >= 5]
    if not rows:
        return [("R06", "W", "待补全文.md 存在但未检测到表格行；请用 stage-2-research.md 的清单模板")]
    header = rows[0]
    required = ("题名", "作者", "出处", "DOI", "重要性", "访问状态", "需用户")
    missing = [k for k in required if k not in header]
    data = [r for r in rows[1:] if not re.match(r"^\|[\s:|-]+\|$", r) and "题名" not in r]
    out: list[tuple[str, str, str]] = []
    if missing:
        out.append(("R06", "W", f"待补清单表头缺字段：{'、'.join(missing)}"))
    if not data:
        out.append(("R06", "I", "待补清单无数据行"))
        return out
    out.append(("R06", "I", f"待补清单 {len(data)} 条"))
    open_core = [r for r in data if ("核心" in r or "阻断" in r)
                 and not any(k in r for k in ("已获取", "已下载", "关闭", "已关闭"))]
    if open_core:
        out.append(("R06", "E", f"{len(open_core)} 条核心/阻断待补条目未关闭：{clip(open_core[0], 60)}；"
                                  f"核心数字、核心创新对比、直接竞争方法的全文是阻断项，未关闭不得进入下一阶段"))
    return out


def cn_search_record(grant_dir: Path) -> bool:
    """证据覆盖.md 是否有“中文权威期刊检索记录”小节（含检索式与命中）。"""
    path = grant_dir / "02-资料库" / "证据覆盖.md"
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"(?m)^#{1,4}\s*.*中文(?:权威|顶刊|核心)?期刊检索记录.*$", text)
    if not m:
        return False
    rest = text[m.end():]
    nxt = re.search(r"(?m)^#{1,4}\s", rest)
    section = rest[:nxt.start()] if nxt else rest
    return "检索式" in section and ("命中" in section or "入库" in section)


def top_search_record(grant_dir: Path) -> bool:
    """证据覆盖.md 是否有“顶会顶刊/CCF 检索记录”小节（含检索式与命中）。"""
    path = grant_dir / "02-资料库" / "证据覆盖.md"
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"(?m)^#{1,4}\s*.*(?:顶会|顶刊|CCF).*检索记录.*$", text)
    if not m:
        return False
    rest = text[m.end():]
    nxt = re.search(r"(?m)^#{1,4}\s", rest)
    section = rest[:nxt.start()] if nxt else rest
    return "检索式" in section and ("命中" in section or "未命中" in section or "入库" in section)



# ---------------------------------------------------------------- 主检查
def check(grant_dir: Path, index: Path, extra: Path | None, proposal: Path, ccf: list,
          top_min: float, ccf_min: float, preprint_max: float, nonacademic_max: float,
          library_only: bool = False
          ) -> tuple[list[tuple[str, str, str]], int]:
    findings: list[tuple[str, str, str]] = []
    errors = 0

    if not index.is_file():
        return [("R01", "E", f"index 不存在：{index}")], 1
    text = index.read_text(encoding="utf-8", errors="replace")
    if extra and extra.is_file():
        text += "\n" + extra.read_text(encoding="utf-8", errors="replace")
    cards = parse_cards(text)
    if not cards:
        return [("R01", "E", f"index 未解析到卡片（须有『### P…/D…』与『- 编号：P…』）：{index}")], 1

    # R01 分级（目录优先，自报只作兜底）+ 自报与目录不符
    levels = {lv: 0 for lv in LEVELS}
    mismatches: list[str] = []
    unreported: list[str] = []
    for card in cards:
        lv, explicit, hit = card_level(card, ccf)
        levels[lv] += 1
        if hit and explicit and explicit != lv:
            mismatches.append(f"{card.get('编号', '?')} 自报 {explicit}，『{hit[2]}』在目录为 {hit[0]} 类（应为 {lv}）")
        elif hit and not explicit:
            unreported.append(f"{card.get('编号', '?')}按目录『{hit[2]}』计 {lv}")
    academic = sum(levels[lv] for lv in ("L1", "L2", "L3", "L4", "未分级"))
    top = levels["L1"] + levels["L2"]
    findings.append(("R01", "I", "资料库来源分级：" + " / ".join(f"{lv} {levels[lv]}" for lv in LEVELS)
                     + f"（学术 {academic}；L1+L2 {top}，{pct(top, academic)}；L4 {levels['L4']}，{pct(levels['L4'], academic)}）"))
    if mismatches:
        findings.append(("R01", "E", f"卡片级别与目录不符 {len(mismatches)} 处（分级不靠自报，按 scripts/ccf_venues.txt 与中文权威期刊名单）："
                                     + "；".join(mismatches[:4]) + ("…" if len(mismatches) > 4 else "")))
    if unreported:
        findings.append(("R01", "W", f"{len(unreported)} 张卡片未自报级别、已按目录定级（卡片仍须填来源等级）：{'、'.join(unreported[:6])}"))

    # R02 资料库口径配额（library-only 时 E：阶段 2b 的收集门禁；正文口径在下面按 E 判）
    lib_level = "E" if library_only else "W"
    if academic and top / academic < top_min:
        findings.append(("R02", lib_level, f"资料库 L1+L2 占学术卡片 {pct(top, academic)} < {top_min:.0%}（{top}/{academic}）"))
    if academic and levels["L4"] / academic > preprint_max:
        findings.append(("R02", lib_level, f"资料库预印本占学术卡片 {pct(levels['L4'], academic)} > {preprint_max:.0%}（{levels['L4']}/{academic}）"))

    # R03 卡片字段
    missing = {field: sum(1 for c in cards if not c.get(field)) for field in CARD_FIELDS}
    no_entry = [c.get("编号", "?") for c in cards if not c.get("引用条目")]
    if any(missing.values()):
        desc = " / ".join(f"{k} {v}" for k, v in missing.items() if v)
        findings.append(("R03", "E", f"卡片字段缺失：{desc}（共 {len(cards)} 张；字段模板见 literature-quality.md 第 4 节）"))
    else:
        findings.append(("R03", "I", f"卡片六项字段齐全（{len(cards)} 张）"))
    if no_entry:
        findings.append(("R03", "E", f"{len(no_entry)} 张卡片缺『引用条目』（GB/T 7714，正式版）：{clip('、'.join(no_entry[:8]), 60)}"))

    if library_only:
        if not cn_search_record(grant_dir):
            findings.append(("R07", "E", "证据覆盖.md 无“中文权威期刊检索记录”（小节须含检索式与命中）；"
                                        "软件学报、计算机学报、自动化学报、中国科学：信息科学、通信学报等至少优先检索并有记录"))
        if not top_search_record(grant_dir):
            findings.append(("R07", "E", "证据覆盖.md 无“顶会顶刊/CCF 检索记录”（小节须含检索式与命中/未命中）；"
                                        "先按 CCF-A/B/C 与领域公认顶会逐类检索并记录，再降级到 L3/L4"))
        if cn_search_record(grant_dir) and top_search_record(grant_dir):
            findings.append(("R07", "I", "中文权威期刊与顶会顶刊检索记录齐全"))
        errors = sum(1 for _, lv, _ in findings if lv == "E")
        return findings, errors

    if not proposal.is_file():
        findings.append(("R05", "E", f"正文不存在：{proposal}"))
        return findings, errors + 1
    ptext = proposal.read_text(encoding="utf-8", errors="replace")
    section, refs = parse_reference_section(ptext)
    if not refs:
        findings.append(("R05", "E", f"正文未找到『## 参考文献』或该节无 [n] 条目：{proposal}"))
        return findings, errors + 1

    # R05 参考文献表：逐条定级
    def is_pre(r: str) -> bool:
        return is_preprint(r)

    ref_lv = [classify_ref(r, ccf) for r in refs]
    cnt = {lv: ref_lv.count(lv) for lv in ("L1", "L2", "L3", "L4", "L5", "未识别", "未分级")}
    ref_nonacademic = cnt["L5"]
    ref_academic = len(refs) - ref_nonacademic
    ref_preprint = cnt["L4"]
    ref_top = cnt["L1"] + cnt["L2"]
    ref_ccf_all = cnt["L1"] + cnt["L2"] + cnt["L3"]
    unknown = cnt["未识别"] + cnt["未分级"]
    cn_refs = sum(1 for r, lv in zip(refs, ref_lv) if lv != "L4" and any(j in r for j in CN_TOP))
    findings.append(("R05", "I", f"参考文献表 {len(refs)} 条：顶级 {ref_top} / CCF-C {cnt['L3']} / 预印本 {ref_preprint}"
                                 f"（{pct(ref_preprint, ref_academic)}）/ 非学术 {ref_nonacademic}（{pct(ref_nonacademic, len(refs))}）"
                                 f"/ 未识别 {unknown}；中文权威期刊 {cn_refs} 条"))

    # R02 参考文献表口径（E 级：评审看的是这张表）
    if ref_academic:
        if ref_top / ref_academic < top_min:
            findings.append(("R02", "E", f"参考文献表顶级来源（CCF-A/B + 中文权威期刊）占学术引用 {pct(ref_top, ref_academic)} < {top_min:.0%}"
                                         f"（{ref_top}/{ref_academic}）；优先下载权威高水平文献，换源或补检索"))
        if ref_preprint / ref_academic > preprint_max:
            findings.append(("R02", "E", f"参考文献表预印本占学术引用 {pct(ref_preprint, ref_academic)} > {preprint_max:.0%}"
                                         f"（{ref_preprint}/{ref_academic}）；查正式版改引，查不到正式版的换 L1/L2 同对象工作"))
        if ref_ccf_all / ref_academic < ccf_min:
            findings.append(("R02", "W", f"参考文献表 CCF-A/B/C + 中文权威期刊合计占学术引用 {pct(ref_ccf_all, ref_academic)} < {ccf_min:.0%}"
                                         f"（{ref_ccf_all}/{ref_academic}）"))
        if unknown / ref_academic > UNKNOWN_MAX:
            findings.append(("R02", "W", f"参考文献表未识别出处占学术引用 {pct(unknown, ref_academic)} > {UNKNOWN_MAX:.0%}"
                                         f"（{unknown}/{ref_academic}）；出处写法按 GB/T 7714 带会议/期刊全称与缩写"))
    if len(refs) and ref_nonacademic / len(refs) > nonacademic_max:
        findings.append(("R02", "W", f"参考文献表非学术资料占全部引用 {pct(ref_nonacademic, len(refs))} > {nonacademic_max:.0%}（{ref_nonacademic}/{len(refs)}）"))

    # R07 中文权威期刊
    if cn_refs == 0 and not cn_search_record(grant_dir):
        findings.append(("R07", "E", "参考文献表中文权威期刊 0 条，且 证据覆盖.md 无“中文权威期刊检索记录”（小节须含检索式与命中）；"
                                    "软件学报、计算机学报、自动化学报、中国科学：信息科学、通信学报等至少优先检索并有记录"))
    elif cn_refs == 0:
        findings.append(("R07", "I", "参考文献表中文权威期刊 0 条，已有检索记录说明"))
    else:
        findings.append(("R07", "I", f"参考文献表中文权威期刊 {cn_refs} 条"))

    unlabeled = [r for r in refs if re.search(r"arxiv\.org|arXiv:", r) and "预印本" not in r]
    if unlabeled:
        findings.append(("R05", "W", f"{len(unlabeled)} 条 arXiv 引用未标『预印本』：{clip(unlabeled[0], 80)}"))

    # R04 正式版优先：卡片有正式版、引用条目或参考文献表仍是 arXiv → E
    formal_hits: list[str] = []
    for card in cards:
        src = " ".join((card.get("出处与年份", ""), card.get("来源链接", ""), card.get("正式版", "")))
        if "正式版" not in src or "仍为预印本" in src or "无正式" in src:
            continue
        if not re.search(r"正式版(?:改题|：有|:有| DOI|全文|发表于|出版)", src):
            continue
        ids = set(re.findall(r"\b(\d{4}\.\d{4,5})\b", src))
        entry_arxiv = is_preprint(card.get("引用条目", ""))
        cited = [aid for aid in ids if aid in section]
        if entry_arxiv or cited:
            formal_hits.append(f"{card.get('编号', '?')}" + ("（引用条目仍是 arXiv）" if entry_arxiv else f"（arXiv:{cited[0]}）"))
    if formal_hits:
        findings.append(("R04", "E", f"有正式版却仍引 arXiv：{'、'.join(formal_hits[:5])}；参考文献引正式版并更新页码，正式版全文列入待补清单"))
    else:
        findings.append(("R04", "I", "未发现『有正式版仍引 arXiv』的条目"))

    # R05 回指卡片 + R08 引用条目
    card_texts = [(c, card_key_text(c)) for c in cards]
    unmatched: list[str] = []
    cited_cards: list[dict[str, str]] = []
    for r in refs:
        key = title_key(r)
        if len(key) < 6:
            continue
        hit = next((c for c, t in card_texts if key in t), None)
        if hit is None:
            unmatched.append(clip(r, 50))
        else:
            cited_cards.append(hit)
    if unmatched:
        findings.append(("R05", "E", f"参考文献表 {len(unmatched)} 条在 index.md 找不到对应卡片：{'；'.join(unmatched[:3])}"
                                     f"；每条引用都要有卡片、全文与精读记录"))
    else:
        findings.append(("R05", "I", "参考文献表每条都能回指 index.md 卡片"))
    bad_entry = []
    for c in cited_cards:
        entry = c.get("引用条目", "")
        if not entry or not TYPE_MARK_RE.search(entry):
            bad_entry.append(c.get("编号", "?"))
    if bad_entry:
        findings.append(("R08", "E", f"被引卡片缺 GB/T 7714『引用条目』或条目无文献类型标识 [C]/[J]/[EB/OL]：{clip('、'.join(bad_entry[:8]), 80)}"
                                     f"（拼装脚本 assemble_md.py 从引用条目生成参考文献表）"))
    else:
        findings.append(("R08", "I", f"被引卡片引用条目齐全（{len(cited_cards)} 张）"))

    findings.extend(check_pending(grant_dir))
    for _, lv, _ in findings:
        if lv == "E":
            errors += 1
            break
    return findings, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_refs.py", description="文献质量与引用结构机械校验 R01–R08")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--index", default=None, help="资料库 index.md（默认 <grant_dir>/02-资料库/index.md）")
    ap.add_argument("--extra-index", default=None,
                    help="非论文资料索引（默认 <grant_dir>/02-资料库/index-docs.md，存在才读）")
    ap.add_argument("--proposal", default=None, help="申请书 md（默认 <grant_dir>/05-申请书.md）")
    ap.add_argument("--library-only", action="store_true",
                    help="只查资料库卡片质量与检索记录（阶段 2b 用；不要求正文与参考文献表已存在）")
    ap.add_argument("--ccf-list", default=str(DEFAULT_CCF_LIST), help="CCF 目录名单文件（格式见 scripts/ccf_venues.txt 头部）")
    ap.add_argument("--no-ccf", action="store_true", help="不使用内置 CCF 目录，只按卡片自报级别统计")
    ap.add_argument("--top-min", type=float, default=0.60, help="参考文献表顶级来源（CCF-A/B + 中文权威期刊）占学术引用下限")
    ap.add_argument("--ccf-min", type=float, default=0.80, help="CCF-A/B/C + 中文权威期刊合计占学术引用下限（W）")
    ap.add_argument("--preprint-max", type=float, default=0.20, help="预印本占学术引用上限")
    ap.add_argument("--nonacademic-max", type=float, default=0.30, help="非学术资料占全部引用上限（W）")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant_dir = Path(args.grant_dir)
    index = Path(args.index) if args.index else grant_dir / "02-资料库" / "index.md"
    extra = Path(args.extra_index) if args.extra_index else grant_dir / "02-资料库" / "index-docs.md"
    proposal = Path(args.proposal) if args.proposal else grant_dir / "05-申请书.md"
    ccf = [] if args.no_ccf else load_ccf_list(Path(args.ccf_list))
    findings, errors = check(grant_dir, index, extra, proposal, ccf, args.top_min, args.ccf_min,
                             args.preprint_max, args.nonacademic_max, args.library_only)

    warnings = sum(1 for _, lv, _ in findings if lv == "W")
    for code, level, msg in findings:
        if args.quiet and level == "I":
            continue
        print(f"[refs] {code} {level}: {msg}")
    print(f"[refs] 结果: 错误 {errors} / 警告 {warnings} / 检查项 8")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

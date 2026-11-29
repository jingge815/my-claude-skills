#!/usr/bin/env python3
"""check_paper_md.py — 研究小论文（方法类）markdown 机械校验（autoresearch 阶段 8/10 的机械半场，先机械后人工）。

用法：
    check_paper_md.py <论文.md> [--figs-dir <dir>] [--json <report.json>] [--quiet]
                      [--allow P03,P07]
    --figs-dir   图片相对路径备选根目录（默认：md 所在目录；先按 md 目录解析再按 figs-dir）
    --json       全部发现（check/level/line/message/evidence）与汇总计数写到该文件
    --quiet      不打印通过项与 I 级提示
    --allow      列出的检查项照常打印但不计入退出码（阶段 8 图未画完时：--allow P03,P07）

输出：每条发现一行 ``[check] E<nn> L<line>: <message>``（E 错误 / W 警告 / I 提示），
末行 ``[check] 结果: 错误 N / 警告 M / 检查项 17``；退出码 1 当且仅当存在错误（--allow 除外）。

检查项（对应 references/writing-rules.md 条目与 references/stage-10-review.md 评审标准）：
    P01 自评断言禁词      规则 27（首次/最全面/填补空白/意义重大/完美/革命性…）
    P02 ASCII 图/代码图   规则 8（代码块内出现框线字符或大量箭头即视为冒充图）
    P03 图片存在与编号    规则 6/7（![]() 目标存在；图编号从 1 连续；文件名 figN.png 约定）
    P04 表格编号连续      规则 6/7（表N 从 1 连续；题名在表格上方；先文后表——前文须有"表N"提及）
    P05 先文后图与图题    规则 6/7（前文须有"图N"提及，任意句式均认可；图后紧跟"图N 〈题名〉"行）
    P06 段首缩进          规则 1（正文段首两个全角空格；标题/图题/表格/列表/图片行豁免）
    P07 图片分辨率        规则 12（PNG 像素宽 ≥1400）
    P08 标题层级体例      规则 2（数字制 1 / 1.1 / 1.1.1；层级不跳级、同级连续）
    P09 中英文混排        规则 13（正文英文词应在首现处有中文括注或在术语集内；否则警告）
    P10 引用编号合法      规则 19（[n] 不超文献总数、编号覆盖不断档；首现顺序提示）
    P11 引用-文献对应     规则 19（正文引用编号都有文献条目；无挂空文献）
    P12 摘要与关键词      结构（中文摘要 + Abstract + 中英文关键词）
    P13 章节完整性        结构（引言 / 方法章 / 实验章 / 结论 / 参考文献；相关工作缺失降为警告）
    P14 段落长度          规则 3（单段 >400 汉字警告）
    P15 口径计数一致      规则 23（"N 类方法 / N 个模块 / N 条贡献"同名词计数不一致）
    P16 图表引称格式      规则 6（"图 N"与"图N"、"表 N"与"表N"混用）
    P17 公式编号          规则 11（\\tag{N} 连续；每个公式在正文有"式(N)"引称；引称不指向不存在的公式）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

FULLWIDTH_INDENT = "　　"
SELF_PRAISE = ["首次", "最全面", "最权威", "填补空白", "填补了空白", "意义重大", "极具价值",
               "极大地", "完美地", "革命性", "开创性", "国际领先", "国内领先", "顶级水平",
               "首次提出", "全新突破", "颠覆性"]
BOX_CHARS = "─━│┃┌┐└┘├┤┬┴┼╔╗╚╝╠╣╦╩╬║═"
ARROW_CHARS = "→←↑↓⇒⇐"


class Findings:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, check: str, level: str, line: int, message: str, evidence: str = "") -> None:
        self.items.append({"check": check, "level": level, "line": line,
                           "message": message, "evidence": evidence[:120]})

    def errors(self, allow: set[str]) -> int:
        return sum(1 for i in self.items if i["level"] == "E" and i["check"] not in allow)

    def warns(self) -> int:
        return sum(1 for i in self.items if i["level"] == "W")


def strip_inline_code(line: str) -> str:
    return re.sub(r"`[^`]*`", "", line)


def is_heading(line: str) -> bool:
    return bool(re.match(r"^#{1,6}\s", line))


def heading_num(title: str) -> str | None:
    m = re.match(r"^(\d+(?:\.\d+)*)\s*[、.．]?\s*\S", title)
    return m.group(1) if m else None


def check(md_path: str, figs_dir: str | None, quiet: bool) -> Findings:
    f = Findings()
    with open(md_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    base = os.path.dirname(os.path.abspath(md_path))
    roots = [base] + ([figs_dir] if figs_dir else [])

    in_fence = False
    body: list[tuple[int, str]] = []          # (lineno, text) 不含代码块
    fence_blocks: list[tuple[int, str]] = []  # (起始行, 内容)
    cur_fence_start = 0
    cur_fence_buf: list[str] = []

    ref_start = None
    for idx, raw in enumerate(lines, 1):
        line = raw.rstrip("\n")
        if in_fence:
            cur_fence_buf.append(line)
            if line.strip().startswith("```"):
                fence_blocks.append((cur_fence_start, "\n".join(cur_fence_buf)))
                in_fence = False
            continue
        if line.strip().startswith("```"):
            in_fence, cur_fence_start, cur_fence_buf = True, idx, [line]
            continue
        if re.match(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", line, re.I):
            ref_start = idx
            continue
        if ref_start is None:
            body.append((idx, line))

    # ---- P01 自评断言
    for ln, line in body:
        text = strip_inline_code(line)
        for w in SELF_PRAISE:
            if w in text:
                f.add("P01", "E", ln, f"自评断言禁词「{w}」：意义须用数字/事实/原理论述", text)

    # ---- P02 ASCII 图
    for start, content in fence_blocks:
        boxes = sum(1 for c in content if c in BOX_CHARS)
        arrows = sum(1 for c in content if c in ARROW_CHARS)
        if boxes >= 6 or (boxes >= 3 and arrows >= 4):
            f.add("P02", "E", start, "代码块疑似 ASCII 框图冒充图（框线/箭头密集）——图必须由画图员生成 PNG",
                  content.splitlines()[0] if content else "")

    # ---- 图片、图题、先文后图、分辨率
    img_re = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
    fig_ids: list[tuple[int, int]] = []          # (行号, 图号)
    caption_re = re.compile(r"^图\s*(\d+)\s+\S")
    captions: dict[int, int] = {}                # 图号 -> 行号
    for ln, line in body:
        for m in img_re.finditer(line):
            target = m.group(1)
            n = re.search(r"fig(\d+)\.png", target, re.I)
            fig_ids.append((ln, int(n.group(1)) if n else -1))
            if not n:
                f.add("P03", "W", ln, f"图片文件名不合 figN.png 约定：{target}")
            path = None
            for root in roots:
                cand = os.path.join(root, target) if os.path.isabs(target) else \
                    os.path.join(root, os.path.normpath(target))
                if os.path.exists(cand):
                    path = cand
                    break
            if path is None:
                f.add("P03", "E", ln, f"图片文件不存在：{target}", target)
            elif path.lower().endswith(".png"):
                try:
                    header = open(path, "rb").read(33)
                    if header[:8] == b"\x89PNG\r\n\x1a\n" and header[16:20] == b"\x00\x00\x00\x0d":
                        w = int.from_bytes(header[16:20], "big")
                        if w < 1400:
                            f.add("P07", "E", ln, f"图片像素宽 {w} < 1400：{target}")
                except OSError:
                    pass
        cm = caption_re.match(line.strip())
        if cm:
            captions[int(cm.group(1))] = ln
    nums = sorted({n for _, n in fig_ids if n > 0})
    if nums and nums != list(range(1, len(nums) + 1)):
        f.add("P03", "E", fig_ids[0][0], f"图编号不连续：{nums}")
    for ln, n in fig_ids:
        if n <= 0:
            continue
        before = "\n".join(t for l, t in body if l < ln)
        # 引称认可任意形式的前文提及：如图N所示 / 图N中展示了 / 图N给出了 / 见图N …
        if not re.search(rf"图\s*{n}(?!\d)", before):
            f.add("P05", "E", ln, f"图{n} 出现前正文无「图{n}」引称（先文后图）")
        cap = captions.get(n)
        if cap is None:
            f.add("P05", "E", ln, f"图{n} 缺少紧随图后的「图{n} 〈题名〉」题名行")
        elif cap < ln or cap > ln + 2:
            f.add("P05", "W", cap, f"图{n} 的题名行未紧随图片行（应紧跟其下一行）")

    # ---- P04 表格编号
    table_rows = [(ln, line) for ln, line in body if re.match(r"^\s*\|.*\|\s*$", line)]
    table_starts: list[int] = []
    for i, (ln, line) in enumerate(table_rows):
        prev_is_table = i > 0 and table_rows[i - 1][0] == ln - 1
        if not prev_is_table:
            table_starts.append(ln)
    cap_above = {ln for ln, _ in body if re.match(r"^表\s*\d+\s+\S", _.strip())}
    for ln in table_starts:
        if ln - 1 not in cap_above:
            f.add("P04", "W", ln, "表格上方缺「表N 〈题名〉」题名行")
    tab_nums = sorted({int(m.group(1)) for _, line in body
                       for m in [re.match(r"^表\s*(\d+)\s+\S", line.strip())] if m})
    if tab_nums and tab_nums != list(range(1, len(tab_nums) + 1)):
        f.add("P04", "E", tab_nums[0], f"表编号不连续：{tab_nums}")
    # 先文后表：表N 题名之前，正文须出现过"表N"引称（任意形式提及均认可）
    for ln, line in body:
        m = re.match(r"^表\s*(\d+)\s+\S", line.strip())
        if not m:
            continue
        n = m.group(1)
        before = "\n".join(t for l, t in body if l < ln)
        if not re.search(rf"表\s*{n}(?!\d)", before):
            f.add("P04", "W", ln, f"表{n} 之前正文无「表{n}」引称（先文后表）")

    # ---- P06 段首缩进 / P14 段落长度
    para_start, para_buf = None, []
    for ln, line in body:
        s = line.strip()
        exempt = (not s or is_heading(line)
                  or s.startswith(("!", ">", "**", "【", "|", "- ", "* ", "$$"))
                  or re.match(r"^图\s*\d+\s", s) or re.match(r"^表\s*\d+\s", s)
                  or re.match(r"^\*+\s*[Kk]ey\s*words?", s) or re.match(r"^\*+\s*关键词", s))
        if exempt or re.match(r"^表\s*\d+\s", s):
            if para_buf:
                _finish_para(f, para_start, para_buf)
                para_start, para_buf = None, []
            continue
        if para_start is None:
            para_start, para_buf = ln, [s]
            # 缩进看原始行：str.strip() 会剥掉全角空格，必须用未 strip 的行判断；
            # 英文段落（如 Abstract）按英文排版，不查全角缩进
            ascii_n = sum(1 for ch in s if ord(ch) < 128 and ch.isalnum())
            if not line.startswith(FULLWIDTH_INDENT) and not (s and ascii_n > len(s) * 0.6):
                f.add("P06", "E", ln, "正文段首未空两个全角空格", s)
        else:
            para_buf.append(s)
    if para_buf:
        _finish_para(f, para_start, para_buf)

    # ---- P08 标题层级
    prev_num = ""
    for ln, line in body:
        if not is_heading(line):
            continue
        depth = len(line) - len(line.lstrip("#"))
        title = line.lstrip("#").strip()
        num = heading_num(title)
        if num:
            parts = num.count(".") + 1
            if depth > 2 and parts != depth - 1:
                f.add("P08", "W", ln, f"标题层级与编号不匹配：{title[:30]}")
            if prev_num and parts == prev_num.count(".") + 1 and \
                    num.rsplit(".", 1)[0] == prev_num.rsplit(".", 1)[0]:
                try:
                    if int(num.rsplit(".", 1)[-1]) != int(prev_num.rsplit(".", 1)[-1]) + 1:
                        f.add("P08", "W", ln, f"同级标题编号不连续：{num}")
                except ValueError:
                    pass
            prev_num = num

    # ---- P09 中英文混排（术语集来自括注与参考文献区）
    full_text = "\n".join(t for _, t in body)
    allowed: set[str] = set()
    for m in re.finditer(r"[（(]([A-Za-z][A-Za-z0-9 .,\-/&+']{1,60})[)）]", full_text):
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]*", m.group(1)):
            allowed.add(tok)
    ref_text = "\n".join(lines[ref_start - 1:]) if ref_start else ""
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]{1,}", ref_text):
        allowed.add(tok)
    en_hits: dict[str, int] = {}
    for ln, line in body:
        if is_heading(line) or line.strip().startswith(("图", "表", "|", "!")):
            continue
        if "$" in line:      # 公式行（LaTeX 记号）不做中英混排检查
            continue
        text = strip_inline_code(line)
        ascii_n = sum(1 for ch in text if ord(ch) < 128 and ch.isalnum())
        if ascii_n > len(text.replace(" ", "")) * 0.6:
            continue
        if re.search(r"[（(][A-Za-z]", text):
            continue  # 该行有括注，粗粒度放过
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]*", text):
            if tok in allowed or len(tok) <= 1 or (len(tok) <= 2 and tok.isupper()):
                continue  # 单字母=数学变量/单位成分；≤2 位全大写=缩写
            if tok.istitle() or tok.isupper():
                continue
            en_hits.setdefault(tok, ln)
    for tok, ln in list(en_hits.items())[:15]:
        f.add("P09", "W", ln, f"英文词「{tok}」未见首现中文括注（若为专有名词请在首现处括注）")

    # ---- P10/P11 引用与参考文献
    cite_pat = re.compile(r"\[(\d+(?:\s*[,，\-–]\s*\d+)*)\]")
    cited: set[int] = set()
    first_pos: dict[int, int] = {}
    for ln, line in body:
        if line.strip().startswith(("图", "表")) or is_heading(line):
            continue
        for m in cite_pat.finditer(strip_inline_code(line)):
            for part in re.split(r"[,，]", m.group(1)):
                part = part.strip()
                if re.match(r"^\d+\s*[\-–]\s*\d+$", part):
                    a, b = (int(x) for x in re.split(r"[\-–]", part))
                    rng = range(min(a, b), max(a, b) + 1)
                else:
                    rng = [int(part)]
                for n in rng:
                    cited.add(n)
                    first_pos.setdefault(n, ln)
    refs_lines = lines[ref_start - 1:] if ref_start else []
    ref_nums = set()
    for raw in refs_lines:
        m = re.match(r"^\s*\[(\d+)\]", raw.strip())
        if m:
            ref_nums.add(int(m.group(1)))
    if ref_start is None:
        f.add("P13", "E", 1, "未找到「参考文献」章节")
    else:
        if cited and ref_nums and max(cited) > max(ref_nums):
            f.add("P10", "E", first_pos[max(cited)],
                  f"引用编号 [{max(cited)}] 超出文献总数 {max(ref_nums)}")
        missing = sorted(cited - ref_nums)
        if missing:
            f.add("P11", "E", first_pos[missing[0]],
                  f"正文引用了文献表不存在的编号：{missing[:8]}")
        orphan = sorted(ref_nums - cited)
        if orphan:
            f.add("P11", "E", ref_start, f"挂空文献（列表有但正文未引用）：{orphan[:8]}")
        ordered = [n for n, _ in sorted(first_pos.items(), key=lambda kv: kv[1])]
        if ordered != sorted(ordered) and len(ordered) > 3:
            f.add("P10", "W", first_pos[ordered[0]],
                  "引用编号未按正文首现顺序排列（统稿时需重排）")
        gaps = sorted(set(range(1, max(ref_nums) + 1)) - ref_nums) if ref_nums else []
        if gaps:
            f.add("P10", "W", ref_start, f"文献编号断档：{gaps[:8]}")

    # ---- P12 摘要与关键词 / P13 章节完整性（方法类小论文结构）
    headings_all = [line.lstrip("#").strip() for line in lines if is_heading(line)]
    if not any(re.search(r"摘\s*要", h) for h in headings_all):
        f.add("P12", "E", 1, "缺少中文摘要章节")
    if not any(re.search(r"abstract", h, re.I) for h in headings_all):
        f.add("P12", "E", 1, "缺少英文摘要（Abstract）章节")
    if not re.search(r"^[*＊\s]*关键词[*＊\s]*[：:]", full_text, re.M):
        f.add("P12", "E", 1, "缺少中文关键词行（「关键词：…」，可并入摘要章节）")
    if not re.search(r"^[*＊\s]*[Kk]ey\s*words?[*＊\s]*[：:]", full_text, re.M):
        f.add("P12", "W", 1, "未见英文关键词（Key words：…）行")
    if not any(re.search(r"引\s*言|绪\s*论", h) for h in headings_all):
        f.add("P13", "E", 1, "缺少引言章节")
    if not any(re.search(r"方\s*法|模\s*型|算\s*法|框\s*架|机\s*制|设\s*计|方\s*案", h)
               for h in headings_all):
        f.add("P13", "E", 1, "缺少方法类章节（方法/模型/算法/框架/机制/设计）")
    if not any(re.search(r"实\s*验|评\s*估|评\s*价|结\s*果", h) for h in headings_all):
        f.add("P13", "E", 1, "缺少实验/评估章节——方法类小论文必须有实验章")
    if not any(re.search(r"总\s*结|结\s*论", h) for h in headings_all):
        f.add("P13", "E", 1, "缺少总结/结论章节")
    if not any(re.search(r"相关\s*工\s*作|相关\s*研\s*究|国\s*内\s*外", h) for h in headings_all):
        f.add("P13", "W", 1, "未见独立的相关工作章节（若并入引言请在引言内显式分段论述）")
    if len([h for h in headings_all if heading_num(h) and "." not in heading_num(h)]) < 4:
        f.add("P13", "W", 1, "一级章节过少（引言+相关工作+方法+实验+结论 应 ≥5）")


    # ---- P15 口径计数一致
    counts: dict[str, set[str]] = {}
    for ln, line in body:
        for m in re.finditer(r"(一|二|两|三|四|五|六|七|八|九|十|\d+)\s*(类方法|种方法|个模块|个组件|"
                             r"条贡献|个创新点|个数据集|种指标|个阶段|个部分)", line):
            counts.setdefault(m.group(2), set()).add(m.group(1))
    for unit, vals in counts.items():
        if len(vals) > 1:
            f.add("P15", "W", 1, f"「{unit}」计数口径不一致：{sorted(vals)}（对照口径表统一）")

    # ---- P16 图表引称格式统一
    spaced = len(re.findall(r"图\s+\d", full_text)) + len(re.findall(r"表\s+\d", full_text))
    unspaced = len(re.findall(r"图\d", full_text)) + len(re.findall(r"表\d", full_text))
    if spaced and unspaced:
        f.add("P16", "W", 1, f"「图 N/表 N」带空格 {spaced} 处与不带空格 {unspaced} 处混用，请统一")

    # ---- P17 公式编号（\\tag{N} 连续 + 每式有引称 + 引称不悬空）
    eq_nums: list[tuple[int, int]] = []           # (行号, 公式号)
    for ln, line in body:
        for m in re.finditer(r"\\tag\{(\d+)\}", line):
            eq_nums.append((ln, int(m.group(1))))
    eq_set = {n for _, n in eq_nums}
    if eq_set and eq_set != set(range(1, max(eq_set) + 1)):
        f.add("P17", "E", eq_nums[0][0],
              f"公式编号不连续：{sorted(eq_set)}（应从 1 连续编号）")
    eq_ref_pat = re.compile(r"式\s*[（(]\s*(\d+)\s*[)）]")
    eq_refs: dict[int, int] = {}
    for ln, line in body:
        if "$$" in line:      # 公式行自身的引用不算
            continue
        for m in eq_ref_pat.finditer(strip_inline_code(line)):
            eq_refs.setdefault(int(m.group(1)), ln)
    eq_line = {n: ln for ln, n in eq_nums}   # 公式号 -> 行号（同号取最后一处）
    dangling = sorted(set(eq_refs) - eq_set)
    if dangling:
        f.add("P17", "E", eq_refs[dangling[0]],
              f"「式({dangling[0]})」引称指向不存在的公式编号")
    unreferenced = sorted(eq_set - set(eq_refs))
    for n in unreferenced[:5]:
        f.add("P17", "W", eq_line.get(n, 0),
              f"式({n}) 未在正文出现「式({n})」引称（每个公式应有文字引出或回指）")

    return f


def _finish_para(f: Findings, start: int, buf: list[str]) -> None:
    text = "".join(buf)
    han = len(re.findall(r"[一-鿿]", text))
    if han > 400:
        f.add("P14", "W", start, f"段落 {han} 汉字超过 400 上限，建议拆为总说+分说")


def main() -> int:
    ap = argparse.ArgumentParser(description="研究小论文 md 机械校验")
    ap.add_argument("md")
    ap.add_argument("--figs-dir")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--allow", default="")
    args = ap.parse_args()
    allow = {a.strip().upper() for a in args.allow.split(",") if a.strip()}

    f = check(args.md, args.figs_dir, args.quiet)
    for item in f.items:
        if args.quiet and item["level"] == "I":
            continue
        print(f"[check] {item['level'][:1]}{item['check'][1:]} L{item['line']}: {item['message']}"
              + (f" | {item['evidence']}" if item["evidence"] and not args.quiet else ""))
    err, warn = f.errors(allow), f.warns()
    print(f"[check] 结果: 错误 {err} / 警告 {warn} / 检查项 17"
          + (f"（豁免：{','.join(sorted(allow))}）" if allow else ""))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"items": f.items, "errors": err, "warnings": warn,
                       "allow": sorted(allow)}, fh, ensure_ascii=False, indent=1)
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())

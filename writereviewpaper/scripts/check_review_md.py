#!/usr/bin/env python3
"""check_review_md.py — 综述论文 markdown 机械校验（阶段 5/7/8 的机械半场，先机械后人工）。

用法：
    check_review_md.py <综述.md> [--figs-dir <dir>] [--json <report.json>] [--quiet]
                        [--allow F03,F07] [--citemap <out.json>]
    --figs-dir   图片相对路径备选根目录（默认：md 所在目录；先按 md 目录解析再按 figs-dir）
    --json       全部发现（check/level/line/message/evidence）与汇总计数写到该文件
    --quiet      不打印通过项与 I 级提示
    --allow      列出的检查项照常打印但不计入退出码（阶段 5 图未画完时：--allow F03,F07）
    --citemap    引用句-文献映射导出：每条文献的正文引用行号 + 文献表条目（供投稿前
                 人工抽查"引用句支持性"；与正常校验叠加执行）

输出：每条发现一行 ``[check] E<nn> L<line>: <message>``（E 错误 / W 警告 / I 提示），
末行 ``[check] 结果: 错误 N / 警告 M / 检查项 K``；退出码 1 当且仅当存在错误（--allow 除外）。

检查项（对应 references/writing-rules.md 条目与 references/review-standards.md 评审标准）：
    F01 自评断言禁词      规则 24（首次/最全面/填补空白/意义重大/完美/革命性…）
    F02 ASCII 图/代码图   规则 7（代码块内出现框线字符或大量箭头即视为冒充图）
    F03 图片存在与编号    规则 5/6（![]() 目标存在；图编号从 1 连续）
    F04 表格编号连续      规则 6（表N 从 1 连续；有表格而无"表N"题名行）
    F05 先文后图与图题    规则 5（"图N"引称先于图出现；图后紧跟"图N 〈题名〉"行；引称不指向不存在的图）
    F06 段首缩进          规则 1（正文段首两个全角空格；标题/图题/表格/列表/图片行豁免）
    F07 图片分辨率        规则 7（PNG 像素宽 ≥1400）
    F08 标题层级体例      规则 2（数字制 1 / 1.1 / 1.1.1；层级不跳级）
    F09 中英文混排        规则 10（正文英文词应在首现处有中文括注或在术语集内；否则警告）
    F10 引用编号合法      规则 15（[n] 不超文献总数、编号覆盖不断档；首现顺序提示）
    F11 引用-文献对应     规则 15（正文引用编号都有文献条目；无挂空文献）
    F12 摘要与关键词      结构（中文摘要 + Abstract + 中英文关键词）
    F13 章节完整性        结构（引言 / 主体方法章 / 总结或结论 / 参考文献）
    F14 段落长度          规则 3（单段 >400 汉字警告）
    F15 分类计数口径      规则 20（"N 类方法/N 个层次"同名词计数不一致）
    F16 图表引称格式      规则 5（"图 N"与"图N"、"表 N"与"表N"混用）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

FULLWIDTH_INDENT = "　　"
SELF_PRAISE = ["首次", "最全面", "最权威", "填补空白", "填补了空白", "意义重大", "极具价值",
               "极大地", "完美地", "革命性", "开创性", "国际领先", "国内领先", "顶级水平"]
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
    fence_lang = ""
    body: list[tuple[int, str]] = []          # (lineno, text) 不含代码块
    fence_blocks: list[tuple[int, str]] = []  # (起始行, 内容)
    cur_fence_start = 0
    cur_fence_buf: list[str] = []

    ref_start = None
    refs_lines: list[tuple[int, str]] = []
    in_abstract = False
    abstract_lines: list[tuple[int, str]] = []
    for idx, raw in enumerate(lines, 1):
        line = raw.rstrip("\n")
        if in_fence:
            cur_fence_buf.append(line)
            if line.strip().startswith("```"):
                fence_blocks.append((cur_fence_start, "\n".join(cur_fence_buf)))
                in_fence = False
            continue
        if line.strip().startswith("```"):
            in_fence, fence_lang, cur_fence_start, cur_fence_buf = True, line.strip()[3:], idx, [line]
            continue
        if re.match(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", line, re.I):
            ref_start = idx
            continue
        if re.match(r"^#{1,6}\s*摘要\s*$", line):
            in_abstract = True
            continue
        if in_abstract and re.match(r"^#{1,6}\s", line):
            in_abstract = False
        if in_abstract:
            abstract_lines.append((idx, line))
        if ref_start is None:
            body.append((idx, line))

    # ---- F01 自评断言
    for ln, line in body:
        text = strip_inline_code(line)
        for w in SELF_PRAISE:
            if w in text:
                f.add("F01", "E", ln, f"自评断言禁词「{w}」：意义须用数字/事实/原理论述", text)

    # ---- F02 ASCII 图
    for start, content in fence_blocks:
        boxes = sum(1 for c in content if c in BOX_CHARS)
        arrows = sum(1 for c in content if c in ARROW_CHARS)
        if boxes >= 6 or (boxes >= 3 and arrows >= 4):
            f.add("F02", "E", start, "代码块疑似 ASCII 框图冒充图（框线/箭头密集）——图必须由画图员生成 PNG",
                  content.splitlines()[0] if content else "")

    # ---- 图片、图题、先文后图、分辨率
    img_re = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
    fig_ids: list[tuple[int, int]] = []          # (行号, 图号)
    caption_re = re.compile(r"^(?:图|Fig\.?)\s*(\d+)\s+\S", re.I)
    captions: dict[int, int] = {}                # 图号 -> 行号
    for ln, line in body:
        for m in img_re.finditer(line):
            target = m.group(1)
            n = re.search(r"fig(\d+)\.png", target, re.I)
            fig_ids.append((ln, int(n.group(1)) if n else -1))
            if not n:
                f.add("F03", "W", ln, f"图片文件名不合 figN.png 约定：{target}")
            path = None
            for root in roots:
                cand = os.path.join(root, target) if os.path.isabs(target) else \
                    os.path.join(root, os.path.normpath(target))
                if os.path.exists(cand):
                    path = cand
                    break
            if path is None:
                f.add("F03", "E", ln, f"图片文件不存在：{target}", target)
            elif path.lower().endswith(".png"):
                try:
                    header = open(path, "rb").read(33)
                    if header[:8] == b"\x89PNG\r\n\x1a\n" and header[16:20] == b"\x00\x00\x00\x0d":
                        w = int.from_bytes(header[16:20], "big")
                        if w < 1400:
                            f.add("F07", "E", ln, f"图片像素宽 {w} < 1400：{target}")
                except OSError:
                    pass
        cm = caption_re.match(line.strip())
        if cm:
            captions[int(cm.group(1))] = ln
    nums = sorted({n for _, n in fig_ids if n > 0})
    if nums and nums != list(range(1, len(nums) + 1)):
        f.add("F03", "E", fig_ids[0][0], f"图编号不连续：{nums}")
    full_text = "\n".join(t for _, t in body)
    for ln, n in fig_ids:
        if n <= 0:
            continue
        before = "\n".join(t for l, t in body if l < ln)
        if not re.search(rf"图\s*{n}\s*所示|如\s*图\s*{n}|（见图\s*{n}|见图\s*{n}", before):
            f.add("F05", "E", ln, f"图{n} 出现前正文无「如图{n}所示」引称（先文后图）")
        cap = captions.get(n)
        if cap is None:
            f.add("F05", "E", ln, f"图{n} 缺少紧随图后的「图{n} 〈题名〉」题名行")
        elif cap < ln or cap > ln + 2:
            f.add("F05", "W", cap, f"图{n} 的题名行未紧随图片行（应紧跟其下一行）")

    # ---- F04 表格编号
    table_rows = [(ln, line) for ln, line in body if re.match(r"^\s*\|.*\|\s*$", line)]
    table_starts: list[int] = []
    for i, (ln, line) in enumerate(table_rows):
        prev_is_table = i > 0 and table_rows[i - 1][0] == ln - 1
        if not prev_is_table:
            table_starts.append(ln)
    cap_above = {ln for ln, _ in body if re.match(r"^表\s*\d+\s+\S", _.strip())}
    for ln in table_starts:
        if ln - 1 not in cap_above:
            f.add("F04", "W", ln, "表格上方缺「表N 〈题名〉」题名行")
    tab_nums = sorted({int(m.group(1)) for _, line in body
                       for m in [re.match(r"^表\s*(\d+)\s+\S", line.strip())] if m})
    if tab_nums and tab_nums != list(range(1, len(tab_nums) + 1)):
        f.add("F04", "E", tab_nums[0], f"表编号不连续：{tab_nums}")
    # 先文后表：每个表N 题名之前，正文须出现过"表N"引称（如表N所示/见表N）
    for ln, line in body:
        m = re.match(r"^表\s*(\d+)\s+\S", line.strip())
        if not m:
            continue
        n = m.group(1)
        before = "\n".join(t for l, t in body if l < ln)
        if not re.search(rf"(如|见|参见|同)\s*表\s*{n}|表\s*{n}\s*(所示|中|给出|总结|列出|对比)",
                         before):
            f.add("F04", "W", ln, f"表{n} 之前正文无「如表{n}所示」类引称（先文后表）")

    # ---- F06 段首缩进 / F14 段落长度
    para_start, para_buf = None, []
    for ln, line in body:
        s = line.strip()
        exempt = (not s or is_heading(line)
                  or s.startswith(("!", ">", "**", "【", "|", "- ", "* "))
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
                f.add("F06", "E", ln, "正文段首未空两个全角空格", s)
        else:
            para_buf.append(s)
    if para_buf:
        _finish_para(f, para_start, para_buf)

    # ---- F08 标题层级
    prev_depth, prev_num = 0, ""
    for ln, line in body:
        if not is_heading(line):
            continue
        depth = len(line) - len(line.lstrip("#"))
        title = line.lstrip("#").strip()
        num = heading_num(title)
        if num:
            parts = num.count(".") + 1
            if depth > 2 and parts != depth - 1:
                f.add("F08", "W", ln, f"标题层级与编号不匹配：{title[:30]}")
            if prev_num and parts == prev_num.count(".") + 1 and \
                    num.rsplit(".", 1)[0] == prev_num.rsplit(".", 1)[0]:
                try:
                    if int(num.rsplit(".", 1)[-1]) != int(prev_num.rsplit(".", 1)[-1]) + 1:
                        f.add("F08", "W", ln, f"同级标题编号不连续：{num}")
                except ValueError:
                    pass
            prev_num = num
        prev_depth = depth

    # ---- F09 中英文混排（术语集来自括注与参考文献区）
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
        text = strip_inline_code(line)
        # 英文摘要/英文段落（ASCII 占比高）不做中英混排检查
        ascii_n = sum(1 for ch in text if ord(ch) < 128 and ch.isalnum())
        if ascii_n > len(text.replace(" ", "")) * 0.6:
            continue
        if re.search(r"[（(][A-Za-z]", text):
            continue  # 该行有括注，粗粒度放过
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9'\-]*", text):
            if tok in allowed or len(tok) <= 2 and tok.isupper():
                continue
            if tok.istitle() or tok.isupper():
                continue
            en_hits.setdefault(tok, ln)
    for tok, ln in list(en_hits.items())[:15]:
        f.add("F09", "W", ln, f"英文词「{tok}」未见首现中文括注（若为专有名词请在首现处括注）")

    # ---- F10/F11 引用与参考文献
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
        f.add("F13", "E", 1, "未找到「参考文献」章节")
    else:
        if cited and ref_nums and max(cited) > max(ref_nums):
            f.add("F10", "E", first_pos[max(cited)],
                  f"引用编号 [{max(cited)}] 超出文献总数 {max(ref_nums)}")
        missing = sorted(cited - ref_nums)
        if missing:
            f.add("F11", "E", first_pos[missing[0]],
                  f"正文引用了文献表不存在的编号：{missing[:8]}")
        orphan = sorted(ref_nums - cited)
        if orphan:
            f.add("F11", "E", ref_start, f"挂空文献（列表有但正文未引用）：{orphan[:8]}")
        ordered = [n for n, _ in sorted(first_pos.items(), key=lambda kv: kv[1])]
        if ordered != sorted(ordered) and len(ordered) > 3:
            f.add("F10", "W", first_pos[ordered[0]],
                  "引用编号未按正文首现顺序排列（统稿时需重排）")
        gaps = sorted(set(range(1, max(ref_nums) + 1)) - ref_nums) if ref_nums else []
        if gaps:
            f.add("F10", "W", ref_start, f"文献编号断档：{gaps[:8]}")

    # ---- F12 摘要与关键词 / F13 章节完整性
    headings_all = [line.lstrip("#").strip() for line in lines if is_heading(line)]
    if not any(re.search(r"摘\s*要", h) for h in headings_all):
        f.add("F12", "E", 1, "缺少中文摘要章节")
    if not any(re.search(r"abstract", h, re.I) for h in headings_all):
        f.add("F12", "E", 1, "缺少英文摘要（Abstract）章节")
    kw_line = re.search(r"^[*＊\s]*关键词[*＊\s]*[：:]", full_text, re.M)
    if not kw_line:
        f.add("F12", "E", 1, "缺少中文关键词行（「关键词：…」，可并入摘要章节）")
    if not re.search(r"^[*＊\s]*[Kk]ey\s*words?[*＊\s]*[：:]", full_text, re.M):
        f.add("F12", "W", 1, "未见英文关键词（Key words：…）行")
    if not any(re.search(r"引\s*言|绪\s*论", h) for h in headings_all):
        f.add("F13", "E", 1, "缺少引言章节")
    if not any(re.search(r"总\s*结|结\s*论", h) for h in headings_all):
        f.add("F13", "E", 1, "缺少总结/结论章节")
    body_secs = [h for h in headings_all if heading_num(h) and re.search(r"引\s*言", h) is None]
    if len([h for h in headings_all if heading_num(h) and "." not in heading_num(h)]) < 4:
        f.add("F13", "W", 1, "一级章节过少（引言+主体若干+总结+参考文献 应 ≥5）")

    # ---- F15 分类计数口径
    counts: dict[str, set[str]] = {}
    for ln, line in body:
        for m in re.finditer(r"(一|二|两|三|四|五|六|七|八|九|十|\d+)\s*(类方法|种方法|类技术路线|"
                             r"条技术路线|个层次|个方面|类研究|个环节|个阶段)", line):
            counts.setdefault(m.group(2), set()).add(m.group(1))
    for unit, vals in counts.items():
        if len(vals) > 1:
            f.add("F15", "W", 1, f"「{unit}」计数口径不一致：{sorted(vals)}（对照口径表统一）")

    # ---- F16 图表引称格式统一
    spaced = len(re.findall(r"图\s+\d", full_text)) + len(re.findall(r"表\s+\d", full_text))
    unspaced = len(re.findall(r"图\d", full_text)) + len(re.findall(r"表\d", full_text))
    if spaced and unspaced:
        f.add("F16", "W", 1, f"「图 N/表 N」带空格 {spaced} 处与不带空格 {unspaced} 处混用，请统一")

    # ---- F17 标题样式（名词短语化：禁冒号/括号/箭头/数字词/直角引号）
    heading_bad = re.compile(r"[：:（()）「」→↔←]")
    num_word = re.compile(r"(一|二|两|三|四|五|六|七|八|九|十|\d+)\s*(类|种|条|个|方面|步)")
    hcount = 0
    titles: list[str] = []
    for ln, line in body:
        if not line.startswith("#"):
            continue
        title = line.lstrip("#").strip()
        titles.append(title)
        if re.match(r"^#{1,2}\s*\d+", line) and not re.match(r"^#{3,}", line):
            hcount += 1
        if heading_bad.search(title):
            f.add("F17", "E", ln, "标题禁用冒号/括号/箭头/直角引号（应为名词短语）", title[:36])
        elif num_word.search(title):
            f.add("F17", "E", ln, "标题禁出现数字词（如两条/5 种）", title[:36])
    chap_titles = [t for t in titles if re.match(r"^\d+\s", t)]
    if len(chap_titles) > 7:
        f.add("F26", "W", 1, f"一级章 {len(chap_titles)} 个超过 7 章上限，需合并")
    outlook = [t for t in chap_titles if "展望" in t]
    concl = [t for t in chap_titles if ("结论" in t or "总结" in t)]
    merged = [t for t in chap_titles if "展望" in t and ("结论" in t or "总结" in t)]
    if merged:
        f.add("F27", "E", 1, f"「{merged[0][:20]}」展望与结论须分立两章（展望单独成章）")
    elif not outlook:
        f.add("F27", "W", 1, "未见独立的展望章（倒数第 2 章应为展望、末章为结论）")

    # ---- F18 参考文献条目间空行（两个回车）
    miss_blank = first_ref_ln = 0
    if ref_start:
        item_re = re.compile(r"^\s*[\[［]\d+[\]］]")
        prev_item_ln = None
        for idx in range(ref_start + 1, len(lines) + 1):
            if item_re.match(lines[idx - 1]):
                if not first_ref_ln:
                    first_ref_ln = idx
                if prev_item_ln == idx - 1:
                    miss_blank += 1
                prev_item_ln = idx
    if miss_blank:
        f.add("F18", "E", first_ref_ln, f"参考文献 {miss_blank} 处条目间缺空行（每条之间须空一行）")

    # ---- F19 注释/图规格残留（嵌入后须删；中期跑用 --allow F19）
    residue = [ln for ln, line in body
               if ("<!--" in line and "-->" not in line)
               or re.search(r"画什么|术语来源|引出句|类型：", line)]
    if residue:
        f.add("F19", "E", residue[0], f"正文残留 HTML 注释/图规格文字 {len(residue)} 行（图嵌入后须删除，spec 存 figs/）")

    # ---- F20 摘要禁词（库级统计与附录宣称不入摘要）
    for ln, line in abstract_lines:
        if re.search(r"入库|附录|条开放争议|整理.*篇", line):
            f.add("F20", "E", ln, "摘要禁入库级统计/附录/争议条数宣称（移引言综述方法段）", line[:36])

    # ---- F21 直角引号与破折号
    corner = sum(1 for _, line in body if "「" in line or "」" in line)
    if corner:
        f.add("F21", "E", 1, f"正文出现直角引号「」{corner} 行（改用引号或书名号）")
    dash = full_text.count("——")
    if dash:
        f.add("F21", "W", 1, f"破折号——×{dash}（AI 味重灾区，改逗号或冒号后说明；全文宜 ≤3）")

    # ---- F22 AI 味词扫描
    ai_words = ("口径", "画像", "不如追问", "值得一提", "缺口", "通常在")  # 一侧/X 侧 由下方正则覆盖，避免双报
    ai_patterns = (re.compile(r"([一-鿿])侧(?!面|重|点|翼)"),  # 泛化「X 侧」：编译器侧/交叉侧/硬件侧…
                   re.compile(r"面[①②③④⑤⑥⑦⑧⑨⑩]"))        # 「失效面②」式自造编号
    hits: list[tuple[int, str, str]] = []
    for ln, line in body:
        stripped = strip_inline_code(line)
        for w in ai_words:
            if w in stripped:
                hits.append((ln, w, line[:30]))
        for pat in ai_patterns:
            for m in pat.finditer(stripped):
                if m.groups() and m.group(1) in ("单", "双"):
                    continue        # 单侧/双侧 为统计学术语，放行
                hits.append((ln, m.group(0), line[:30]))
                break
    if hits:
        shown = "、".join(f"L{ln}「{w}」" for ln, w, _ in hits[:8])
        f.add("F22", "W", 1, f"AI 味词 {len(hits)} 处（改学术表述：在 X 方面/判据/视角等）：{shown}")

    # ---- F23 括号与冒号密度
    han_total = len(re.findall(r"[一-鿿]", full_text))
    if han_total > 2000:
        paren = full_text.count("（")
        colon = full_text.count("：")
        if paren / han_total * 1000 > 6:
            f.add("F23", "W", 1, f"全角括号 {paren} 处（{paren / han_total * 1000:.1f}/千字）超 6/千字——解释性内容改逗号后置")
        if colon / han_total * 1000 > 4:
            f.add("F23", "W", 1, f"冒号 {colon} 处（{colon / han_total * 1000:.1f}/千字）超 4/千字——列举定义外少用")

    # ---- F24 引用句式占比（默认句末 [n]，文献[n] 仅里程碑强调）
    total_cites = len(re.findall(r"\[\d+", full_text))
    wenxian = len(re.findall(r"文献\[\d+\]", full_text))
    if total_cites > 20 and wenxian / total_cites > 0.10:
        f.add("F24", "W", 1, f"「文献[n]」句式 {wenxian}/{total_cites} 占比 {wenxian / total_cites:.0%} 超 10%——论据织入句子、句末标 [n]")
    if "转引自" in full_text:
        f.add("F25", "E", 1, "禁用「转引自[n]」——直接引库内原文并标 [n]")

    # ---- F28 摘要字数硬上限（用户口径 350）
    abstract_han = sum(len(re.findall(r"[一-鿿]", t)) for _, t in abstract_lines)
    if abstract_han > 350:
        f.add("F28", "E", 1, f"摘要 {abstract_han} 汉字超过 350 上限（范文基线 285~596，本规范取 350）")

    # ---- F29 全文字数硬上限
    if han_total > 25000:
        f.add("F29", "E", 1, f"全文 {han_total} 汉字超过 25000 上限（docx 约 30 页对应约束）")

    # ---- F30 倒数第 2 章固定题目「未来与展望」
    if len(chap_titles) >= 2:
        sec_last = re.sub(r"^\d+\s*", "", chap_titles[-2]).strip()
        if "展望" in sec_last and sec_last != "未来与展望":
            f.add("F30", "E", 1, f"倒数第 2 章题目须为「未来与展望」（现为「{chap_titles[-2][:20]}」）")

    # ---- F31 结论章段数 ≤2
    if chap_titles:
        concl_han = 0
        concl_paras = 0
        in_concl = False
        for ln, line in body:
            if line.startswith("#"):
                t = line.lstrip("#").strip()
                in_concl = bool(re.match(r"^\d+\s*", t)) and ("结论" in t or "总结" in t or "结束语" in t) \
                    and t == chap_titles[-1]
                continue
            if in_concl:
                st = line.strip()
                if st and not st.startswith(("!", "|", "图", "表", "Fig", "Table")):
                    concl_paras += 1
                    concl_han += len(re.findall(r"[一-鿿]", st))
        if concl_paras > 2:
            f.add("F31", "E", 1, f"结论章 {concl_paras} 段超过 2 段上限（固定 1~2 段，纯回顾型 385~600 字）")

    # ---- W28 标题慎用与/和
    conj = [(ln, line.lstrip("#").strip()) for ln, line in body
            if line.startswith("#") and ("与" in line or "和" in line)]
    if conj:
        shown = "、".join(t[:16] for _, t in conj[:5])
        f.add("W28", "W", 1,
              f"标题含「与/和」{len(conj)} 处（并列两侧须同类同级，否则拆分或改写）：{shown}")

    return f


def _finish_para(f: Findings, start: int, buf: list[str]) -> None:
    text = "".join(buf)
    han = len(re.findall(r"[一-鿿]", text))
    if han > 400:
        f.add("F14", "W", start, f"段落 {han} 汉字超过 400 上限，建议拆为总说+分说")


def export_citemap(md_path: str, out_path: str) -> int:
    """引用句-文献映射：每条文献的正文引用行号 + 文献表条目，供投稿前人工抽查支持性。"""
    lines = open(md_path, encoding="utf-8").read().splitlines()
    ref_start = None
    for idx, line in enumerate(lines, 1):
        if re.match(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", line, re.I):
            ref_start = idx
            break
    cite_pat = re.compile(r"\[(\d+(?:\s*[,，\-–]\s*\d+)*)\]")
    cites: dict[int, list[int]] = {}
    body_limit = ref_start or len(lines) + 1
    for idx, line in enumerate(lines, 1):
        if idx >= body_limit:
            break
        for m in cite_pat.finditer(strip_inline_code(line)):
            for part in re.split(r"[,，]", m.group(1)):
                part = part.strip()
                if re.match(r"^\d+\s*[\-–]\s*\d+$", part):
                    a, b = (int(x) for x in re.split(r"[\-–]", part))
                    rng = range(min(a, b), max(a, b) + 1)
                elif part.isdigit():
                    rng = [int(part)]
                else:
                    continue
                for n in rng:
                    lst = cites.setdefault(n, [])
                    if not lst or lst[-1] != idx:   # 同行多写法只记一次
                        lst.append(idx)
    ref_entries: dict[int, str] = {}
    if ref_start:
        for line in lines[ref_start:]:
            m = re.match(r"^\s*[\[［](\d+)[\]］]\s*(.*)", line.strip())
            if m:
                ref_entries[int(m.group(1))] = m.group(2).strip()
    result = {
        "说明": "引用句-文献映射：refs.<n>.lines 为正文引用行号（人工抽查打开这些行核对支持性），entry 为文献表条目",
        "refs": {
            str(n): {"lines": cites.get(n, []), "count": len(cites.get(n, [])),
                     "entry": ref_entries.get(n, "")}
            for n in sorted(set(cites) | set(ref_entries))
        },
        "未在正文引用的文献编号": [str(n) for n in sorted(set(ref_entries) - set(cites))],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    print(f"[check] 引用映射导出：{len(result['refs'])} 条文献 → {out_path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="综述论文 md 机械校验")
    ap.add_argument("md")
    ap.add_argument("--figs-dir")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--allow", default="")
    ap.add_argument("--citemap")
    args = ap.parse_args()
    allow = {a.strip().upper() for a in args.allow.split(",") if a.strip()}

    if args.citemap:
        try:
            export_citemap(args.md, args.citemap)
        except Exception as e:  # noqa: BLE001
            print(f"[check] 引用映射导出失败：{e}", file=sys.stderr)
            return 2

    f = check(args.md, args.figs_dir, args.quiet)
    for item in f.items:
        if args.quiet and item["level"] == "I":
            continue
        print(f"[check] {item['level'][:1]}{item['check'][1:]} L{item['line']}: {item['message']}"
              + (f" | {item['evidence']}" if item["evidence"] and not args.quiet else ""))
    err, warn = f.errors(allow), f.warns()
    print(f"[check] 结果: 错误 {err} / 警告 {warn} / 检查项 30"
          + (f"（豁免：{','.join(sorted(allow))}）" if allow else ""))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"items": f.items, "errors": err, "warnings": warn,
                       "allow": sorted(allow)}, fh, ensure_ascii=False, indent=1)
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())

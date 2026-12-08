#!/usr/bin/env python3
"""check_review_md.py — 综述论文 markdown 机械校验（阶段 5/7/8 的机械半场，先机械后人工）。

用法：
    check_review_md.py <综述.md> [--figs-dir <dir>] [--json <report.json>] [--quiet]
                        [--allow F03,F19] [--citemap <out.json>]
                        [--backbone <out.md>] [--verify <核对记录.md>] [--only verify|backbone]
    --figs-dir   图片相对路径备选根目录（默认：md 所在目录；先按 md 目录解析再按 figs-dir）
    --json       全部发现（check/level/line/message/evidence）与汇总计数写到该文件
    --quiet      不打印通过项与 I 级提示
    --allow      列出的检查项照常打印但不计入退出码（阶段 5 图未画完时：--allow F03,F19）
    --citemap    引用句-文献映射导出：每条文献的正文引用行号 + 文献表条目（供投稿前
                 人工抽查"引用句支持性"；与正常校验叠加执行）
    --backbone   段首句连读稿导出：按章节列出每段首句；同时给出罗列段（连续 ≥3 句带引用且句间无承接，
                 F35；段首总起、段尾评价收束的合规排比段不计）与连词堆叠（同段句首同一连词 ≥3 次，
                 F36）的 I 级提示（与正常校验叠加执行）
    --verify     R4 核对覆盖：正文每个数字断言句须能在核对记录里按「照录片段」找到，未覆盖逐句报 F37
                 （E 级，最多列前 50 句）。
                 数字断言句 = 带引用且引用外有数字的分句（图表/章节/公式/Figure 编号、句首列表序号、
                 专名里的数字不计）；分句边界 = 句号、分号、全角句点、半角句点加空白（et al. / Fig. 等
                 缩写后的句点不算）；句末引用归属同句全部分句。照录片段不少于 6 字，比对时两侧都去掉
                 引用编号与首尾标点（统稿重排后仍可匹配），数字两侧不能紧贴别的数字。核对记录可以是
                 文件，也可以是分章记录目录；有表头按表头定位片段列与结论列
    --only       只跑指定模式（verify 或 backbone）、跳过全文结构类检查：分章草稿上做 R4 核对或
                 导连读稿时用（整稿上分章跑会因为缺摘要、缺参考文献而必然退出码 1）

输出：每条发现一行 ``[check] E<nn> L<line>: <message>``（E 错误 / W 警告 / I 提示），
末行 ``[check] 结果: 错误 N / 警告 M / 检查项 K``；退出码：0 无错误，1 存在错误（--allow 豁免的除外），
2 核对记录打不开或引用映射/连读稿导出失败。

检查项（对应 references/writing-rules.md 条目与 references/review-standards.md 评审标准）：
    F01 自评断言禁词      规则 24（首次/最全面/填补空白/意义重大/完美/革命性…）
    F02 ASCII 图/代码图   规则 7（代码块内出现框线字符或大量箭头即视为冒充图）
    F03 图片存在与编号    规则 5/6（![]() 目标存在；图编号从 1 连续且不重复；「如图N」引称与图题、图片互相对得上）
    F04 表格编号连续      规则 6（表N 从 1 连续；有表格而无"表N"题名行）
    F05 先文后图与图题    规则 5（"图N"引称先于图出现；图后紧跟"图N 〈题名〉"行）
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
    F17 标题样式          标题制度（名词短语：禁冒号/括号/箭头/数字词/直角引号）
    F18 文献条目空行      参考文献条目之间空一行
    F19 注释残留          图嵌入后须删规格注释
    F20 摘要禁词          摘要不写库级统计/附录/争议条数
    F21 直角引号与破折号  文风红线（「」禁用；——宜 ≤3）
    F22 AI 味词           文风红线（口径/画像/缺口/通常在/X 侧/面②）
    F23 括号与冒号密度    全角括号 ≤6/千字、冒号 ≤4/千字
    F24 文献[n] 句式占比  ≤10%（默认论据织入句子、句末标 [n]）
    F25 转引自            禁用
    F26 一级章数          ≤7
    F27 展望与结论分立    倒数第 2 章展望、末章结论
    F28 摘要字数          ≤350 汉字
    F29 全文字数          ≤25000 汉字
    F30 展望章题目        固定「未来与展望」
    F31 结论章段数        ≤2 段
    F33 引言背景事实      前三段带出处的事实句 ≥3，否则 W（背景事实先行）
    F34 正文加粗          正文段内不出现加粗标记，否则 W（期刊综述正文不用加粗与彩色）
    W28 标题与/和         慎用（并列两侧须同类同级）
    F35 疑似罗列段        仅 --backbone：连续 ≥3 句带引用且句间无承接（I 级；合规排比段不计）
    F36 连词堆叠          仅 --backbone：同段句首同一连词出现 ≥3 次（I 级提示）
    F37 核对覆盖          仅 --verify：数字断言句未进核对记录，逐句报（E 级）；正文有未闭合注释块报 E；
                          照录片段不足 6 字、结论列非 一致/收紧/删除、片段过泛、正文无数字断言句各报 W；
                          记录表无表头时片段取第 2 列、结论取最后一列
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


CITE_RE = re.compile(r"\[\d+(?:\s*[,，\-–−~～]\s*\d+)*\]")
BOLD_KW_RE = re.compile(r"^[*＊\s]*(关键词|[Kk]ey\s*words?)[*＊\s]*[：:]")
# 句首承接词：有承接的句子不算罗列；同一词段首出现 ≥3 次提示堆叠
CONN_RE = re.compile(
    r"^(由此可见|总体来看|总体而言|总的来看|整体来看|在此基础上|在[^，。；！？]{1,14}基础上|从而|进而|"
    r"正因如此|因此|为此|此外|另外|与此同时|同时|一方面|另一方面|除了|相较于|相比之下|"
    r"与[^，。；！？]{1,18}(?:不同|类似|截然不同|一样)|然而|尽管如此|有别于|针对|为了|从深层次看|"
    r"归根结底|不过|但|随后|近期|此后|类似地|同样|进一步|其次|首先|最后|具体而言|例如|比如|不仅|"
    r"而且|并且|换言之|也就是说|综上|总体上|再者|更重要的是|尤为|特别地|其中|"
    r"随着|相比于|不同于|由于|基于|鉴于|不仅如此)")
LEAD_NOISE = "　 \t*＊“\"‘'「『（《([【"
LIST_MARK_RE = re.compile(r"^\s*(?:[（(]\d+[)）]|[①-⑳]|\d+[.、)）])\s*")       # 句首列表序号：（1） 2) 3.
NUM_NOISE_RE = re.compile(                                                    # 不算"数字断言"的编号
    r"(?:图|表)\s*\d+(?:[-–.]\d+)*|\d+(?:\.\d+)*\s*(?:小节|[节章])|第\s*\d+(?:\.\d+)*\s*[节章]"
    r"|式\s*[（(]\d+[)）]|Figs?\.?\s*\d+(?:\s*(?:和|与|、|,)\s*\d+)*|Figure\s*\d+|Table\s*\d+"
    r"|(?:公式|算法|定理|引理|附录|协议|定义)\s*\d+(?!\s*(?:种|个|类|条|项|名|位|家|步|层|组|块|点|年|小时|天))",
    re.I)
NAME_DIGIT_RE = re.compile(                                                   # 专名里的数字：GPT-3、YOLOv5、H2O、3D（带单位的 7nm、24GB 不算）
    r"[A-Za-z][A-Za-z0-9\-]*\d[A-Za-z0-9\-]*|(?<![A-Za-z\d])\d+D(?![A-Za-z\d])")
MIN_QUOTE = 6         # 照录片段归一化后的最少字数：只写"40%"证明不了核过整句
REF_HEADING_RE = re.compile(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", re.I)
SKIP_SECTION_RE = re.compile(r"^((?:中文\s*)?摘\s*要|abstract|关键词|[Kk]ey\s*words?)\s*$", re.I)
INTRO_HEADING_RE = re.compile(r"引\s*言|绪\s*论")
N_DEFAULT_CHECKS = 34          # 默认运行的检查项编号数：F01–F31、F33、F34、W28（F35–F37 随 --backbone/--verify 计入）


def _norm(s: str) -> str:
    """核对记录匹配用：去掉引用编号（统稿会重排）、空白、全角空格、加粗与行内代码标记、首尾标点。"""
    return re.sub(r"[\s　*`]", "", strip_cites(s)).strip("。．！？；，、:：,.;")


def _is_excluded_line(s: str) -> bool:
    """非正文段落的行：图片、表格、题注、引用块、注释、代码围栏、关键词行、分隔线。"""
    return (not s or s.startswith(("![", "|", ">", "<!--", "```"))
            or re.match(r"^(图|表)\s*\d+\s", s) or re.match(r"^(Fig\.?|Table)\s*\d+", s, re.I)
            or re.match(r"^\*+\s*([Kk]ey\s*words?|关键词)", s) or re.fullmatch(r"[*_\-\s]{3,}", s))


def _strip_comment(line: str, in_comment: bool) -> tuple[str, bool]:
    """去掉 HTML 注释：行内注释只去注释部分；未闭合的注释块从注释起点截断并保持 in_comment。"""
    if in_comment:
        if "-->" not in line:
            return "", True
        line, in_comment = line.split("-->", 1)[1], False
    while "<!--" in line:
        before, _, rest = line.partition("<!--")
        if "-->" in rest:
            line = before + rest.split("-->", 1)[1]
        else:
            return before, True
    return line, in_comment


def strip_comments_in_body(body):
    """把正文行里的 HTML 注释文字去掉（保留行号）；F19 用未去注释的原 body 另行判定。"""
    out, in_comment = [], False
    for ln, line in body:
        text, in_comment = _strip_comment(line, in_comment)
        out.append((ln, text))
    return out


def iter_paragraphs(md_path: str):
    """逐段产出 (起始行号, 段落文本, 所属标题, 标题行号, 标题层级)；跳过代码块、注释、摘要区、参考文献区。"""
    lines = open(md_path, encoding="utf-8").read().splitlines()
    ref_start = next((i for i, l in enumerate(lines, 1) if REF_HEADING_RE.match(l)), None)
    in_fence, in_comment, skip_section = False, False, False
    heading, heading_ln, depth = "", 0, 0
    buf: list[str] = []
    buf_ln = 0
    for idx, line in enumerate(lines, 1):
        if ref_start and idx >= ref_start:
            break
        if in_fence:
            if line.strip().startswith("```"):
                in_fence = False
            continue
        if line.strip().startswith("```"):
            in_fence = True
            continue
        line, in_comment = _strip_comment(line, in_comment)
        if is_heading(line):
            if buf:
                yield buf_ln, "".join(buf), heading, heading_ln, depth
                buf = []
            heading, heading_ln = line.lstrip("#").strip(), idx
            depth = len(line) - len(line.lstrip("#"))
            skip_section = bool(SKIP_SECTION_RE.match(heading))
            continue
        s = strip_inline_code(line).strip()
        if skip_section or _is_excluded_line(s):
            if buf:
                yield buf_ln, "".join(buf), heading, heading_ln, depth
                buf = []
            continue
        if not buf:
            buf_ln = idx
            buf.append(s)
        elif buf[-1].endswith("."):
            buf.append(" " + s)              # 硬换行稿：上一行以半角句点收尾时补回空格，分句规则才认得出句末
        else:
            buf.append(s)
    if buf:
        yield buf_ln, "".join(buf), heading, heading_ln, depth


def has_unclosed_comment(md_path: str) -> bool:
    """正文里是否有未闭合的 HTML 注释块（其后的内容不会进入任何段落级检查）；代码围栏内不算。"""
    in_fence = False
    for line in open(md_path, encoding="utf-8"):
        if REF_HEADING_RE.match(line):
            return False
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        while "<!--" in line:
            _before, _, line = line.partition("<!--")
            if "-->" not in line:
                return True
            line = line.split("-->", 1)[1]
    return False


SENT_END = re.compile(r"(?<=[。！？．])|(?<=\.)\s+")      # 句末标点（含全角句点）；半角句点后跟空白
_ABBR_END = re.compile(                                   # 英文缩写后的句点不是句末（et al. / Fig. / e.g. …）；
    r"(?i)(?<!\d )\b(?:et\s+al|e\.g|i\.e|vs|cf|etc|figs?|tabs?|eqs?|refs?|approx|resp"   # 数字后的同形单位（5 ms.）是句末
    r"|dr|prof|ph\.d|mr|mrs|jr|sr|st|u\.s|u\.k|e\.u|pp|vol|inc|ltd|co|mt|ft"
    r"|nos?|secs?|w\.r\.t|i\.i\.d)[.．]$")


def _split(text: str, end: re.Pattern) -> list[str]:
    out: list[str] = []
    for part in re.split(end, text):
        if out and _ABBR_END.search(out[-1]):
            out[-1] = out[-1] + " " + part       # 缩写后的句点：并回去
        else:
            out.append(part)
    return [x.strip() for x in out if x.strip()]


def split_sentences(text: str) -> list[str]:
    """按句末标点切句；核对用的分句切分见 iter_numeric_clauses（另按分号切）。"""
    return _split(text, SENT_END)


def strip_cites(s: str) -> str:
    return CITE_RE.sub("", s)


def _digits_outside_cites(fragment: str) -> bool:
    """引用与编号之外是否还有需要核对的数字（专名里的数字如 GPT-3、3D 不算）。"""
    body = NAME_DIGIT_RE.sub("", NUM_NOISE_RE.sub("", strip_cites(LIST_MARK_RE.sub("", fragment))))
    return bool(re.search(r"\d", body))


def is_fact_sentence(sentence: str) -> bool:
    """带出处的事实句：带引用，且引用之外有数字或英文专名（图表/章节/公式编号、句首列表序号不计）。"""
    if not CITE_RE.search(sentence):
        return False
    body = NUM_NOISE_RE.sub("", strip_cites(LIST_MARK_RE.sub("", sentence)))
    return bool(re.search(r"\d|[A-Za-z]{2,}", body))


def is_numeric_claim(sentence: str) -> bool:
    """数字断言句：带引用，且引用之外还有数字（图表/章节/公式编号、句首列表序号、专名里的数字不计）。"""
    return bool(CITE_RE.search(sentence)) and _digits_outside_cites(sentence)


def iter_numeric_clauses(text: str):
    """逐分句产出数字断言句原文。句末引用归属同句全部分句：数字所在分句自己没有引用、
    而同一句里别的分句有引用时，也算数字断言句。"""
    for sent in split_sentences(text):
        if not CITE_RE.search(sent):
            continue
        for c in re.split(r"(?<=[；;])", sent):
            if c.strip() and _digits_outside_cites(c):
                yield c.strip()


def sentence_connective(sentence: str) -> str:
    """句首承接词（"在…基础上"这类可变短语归一）。"""
    m = CONN_RE.match(sentence.lstrip(LEAD_NOISE))
    if not m:
        return ""
    w = m.group(1)
    return "在…基础上" if w.startswith("在") and w.endswith("基础上") and w != "在此基础上" else w


def export_backbone(md_path: str, out_path: str, f: Findings) -> int:
    """段首句连读稿：按章节列出每段首句；罗列段与连词堆叠给 I 级提示（F35/F36）。"""
    paras = list(iter_paragraphs(md_path))
    listing: list[tuple[int, int, str]] = []      # (行号, 连续句数, 首句片段)
    stacking: list[tuple[int, str, int]] = []     # (行号, 连词, 次数)
    n_sent = n_conn = n_paibi = 0
    out = ["# 论证主干（段首句连读稿）",
           f"> 由 check_review_md.py --backbone 导出 | 源文件: {os.path.basename(md_path)} | 段落 {len(paras)}"]
    cur_head = None
    for ln, text, heading, hln, _depth in paras:
        sents = split_sentences(text)
        if not sents:
            continue
        if (heading, hln) != cur_head:
            out.append(f"\n## {heading or '（无标题）'}（L{hln}）")
            cur_head = (heading, hln)
        out.append(f"- L{ln} {sents[0][:120]}")
        run = best = best_start = run_start = 0
        counts: dict[str, int] = {}
        for i, s in enumerate(sents):
            if not CITE_RE.search(s):
                run = 0
            else:
                conn = sentence_connective(s)
                if run == 0 or conn:
                    run, run_start = 1, i
                else:
                    run += 1
                if run > best:
                    best, best_start = run, run_start
            c = sentence_connective(s)          # 堆叠按段内全部句子的句首计（含首句）
            if c:
                counts[c] = counts.get(c, 0) + 1
            if i:                                # 密度只看段首句之后的句子
                n_sent += 1
                n_conn += bool(c)
        # 合规排比段：段首是无引用的总起句、段尾是无引用的评价收束句，中间一句一工作的排比不计罗列
        if best >= 3 and not CITE_RE.search(sents[0]) and not CITE_RE.search(sents[-1]):
            n_paibi += 1
        elif best >= 3:
            listing.append((ln, best, sents[best_start][:24]))
        for c, v in counts.items():
            if v >= 3:
                stacking.append((ln, c, v))
    out.append("\n## 提示")
    if n_sent:
        out.append(f"- 连接词密度：段首句之后的句子 {n_sent} 句，其中 {n_conn} 句以承接词起句"
                   f"（{n_conn / n_sent:.0%}）")
    else:
        out.append("- 连接词密度：无")
    out.append(f"- 疑似罗列段 {len(listing)} 处（连续 ≥3 句带引用且句间无承接）")
    for ln, k, t in listing:
        out.append(f"  - L{ln} 连续 {k} 句：{t}…")
        f.add("F35", "I", ln, f"疑似罗列段：连续 {k} 句带引用且句间无承接——{t}…")
    out.append(f"- 合规排比段 {n_paibi} 处（总起 + 排比 + 评价收束，未计罗列；分号连写的排比不切句、不检测）")
    out.append(f"- 连词堆叠 {len(stacking)} 处（同段同一连词句首 ≥3 次）")
    for ln, c, v in stacking:
        out.append(f"  - L{ln} 「{c}」×{v}")
        f.add("F36", "I", ln, f"连词堆叠：同段句首「{c}」出现 {v} 次，换写法")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"[check] 连读稿导出：{len(paras)} 段 → {out_path}（罗列段 {len(listing)} / 连词堆叠 {len(stacking)}）")
    return 0


def _q_in(needle: str, hay: str) -> bool:
    """子串匹配；片段首、尾字符本身是数字时，那一侧不能紧贴别的数字（"0.5"不覆盖"10.5%"），
    纯文字片段紧贴数字不算冲突（"提高了"能匹配"提高了3倍"）。"""
    first_digit, last_digit = needle[0].isdigit(), needle[-1].isdigit()
    start = 0
    while True:
        k = hay.find(needle, start)
        if k < 0:
            return False
        end = k + len(needle)
        head_ok = not first_digit or k == 0 or (
            not hay[k - 1].isdigit() and not (k >= 2 and hay[k - 1] == "." and hay[k - 2].isdigit()))
        tail_ok = not last_digit or end == len(hay) or (
            not hay[end].isdigit() and not (end + 1 < len(hay) and hay[end] == "." and hay[end + 1].isdigit()))
        if head_ok and tail_ok:
            return True
        start = k + 1


def verify_records(md_path: str, records_path: str, f: Findings) -> int:
    """R4 核对覆盖：正文每个数字断言句须在核对记录里按照样录片段找到。
    records_path 可以是文件，也可以是目录（取其中全部 .md，分章记录合并前也能跑）。
    返回 0=通过，1=有未登记句或表格无法解析，2=记录文件打不开。"""
    import glob
    paths = sorted(glob.glob(os.path.join(records_path, "*.md"))) if os.path.isdir(records_path) else [records_path]
    rec_lines: list[tuple[str, int, str]] = []        # (文件名, 行号, 行文本)
    try:
        for p in paths:
            with open(p, encoding="utf-8") as fh:
                rec_lines.extend((os.path.basename(p), i, line)
                                 for i, line in enumerate(fh.read().splitlines(), 1))
    except (OSError, UnicodeDecodeError) as e:
        print(f"[check] 核对记录打不开：{records_path}（{e}）", file=sys.stderr)
        return 2
    quotes: list[str] = []
    short: list[str] = []
    bad_concl: list[str] = []
    in_table, has_header = False, False     # 每张表只在首个非分隔行判表头，之后的数据行不再改列位置
    qcol: int | None = None                 # 照录片段列：有表头按表头定位，无表头取第 2 列
    ccol: int | None = None                 # 结论列：有表头按表头定位，无表头取最后一列（4 列以上）
    prev_fname = None
    for fname, lineno, line in rec_lines:
        if fname != prev_fname:              # 换文件即换了一张表，表头要重新判
            in_table, prev_fname = False, fname
        s = line.strip()
        if not (s.startswith("|") and s.endswith("|")):
            in_table = False
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3 or set("".join(cells)) <= set("-: "):
            continue
        if not in_table:
            in_table = True
            first = cells[0]
            if ("正文位置" in first or "位置" in first) and any(("正文数字" in c or "片段" in c) for c in cells):
                qcol = next((i for i, c in enumerate(cells) if "正文数字" in c or "片段" in c), 1)
                ccol = next((i for i, c in enumerate(cells) if "结论" in c), None)
                has_header = True
                continue
            has_header = False
        qi = qcol if has_header and qcol is not None else 1
        q = _norm(cells[qi]) if qi < len(cells) else ""
        if len(q) >= MIN_QUOTE:
            quotes.append(q)
        elif len(q) >= 2:
            short.append(f"{fname}:{lineno}")
        ci = ccol if has_header and ccol is not None else (
            len(cells) - 1 if not has_header and len(cells) >= 4 else None)
        if ci is not None and ci < len(cells):
            concl = re.sub(r"\s+", "", cells[ci])
            if not any(concl.startswith(v) for v in ("一致", "收紧", "删除")):
                bad_concl.append(f"{fname}:{lineno}")
    if not quotes:
        if short:
            f.add("F37", "E", 1,
                  f"核对记录有 {len(short)} 条照录片段不足 {MIN_QUOTE} 字，无有效片段"
                  f"（只写一个数或三两个字证明不了核过整句）")
        else:
            f.add("F37", "E", 1, f"核对记录表格无法解析：需要至少 3 列的 Markdown 表格、照录片段列、片段不少于 {MIN_QUOTE} 字")
        return 1
    if short:
        f.add("F37", "W", 1, f"核对记录有 {len(short)} 条照录片段不足 {MIN_QUOTE} 字已忽略"
                             f"（{', '.join(short[:5])}）：只写一个数或三两个字证明不了核过整句")
    if bad_concl:
        f.add("F37", "W", 1, f"核对记录有 {len(bad_concl)} 行的结论不是一致、收紧、删除三值"
                             f"（{', '.join(bad_concl[:5])}），核对员须先处置这些行")
    if has_unclosed_comment(md_path):
        f.add("F37", "E", 1, "正文有未闭合的注释块，注释之后的内容没有进入核对：闭合注释后重跑")
    total = 0
    uncovered: list[tuple[int, str]] = []
    hits: dict[int, int] = {}                     # 每条片段命中了几个分句（过短又过泛的片段给提示）
    for ln, text, _heading, _hln, _depth in iter_paragraphs(md_path):
        for s in iter_numeric_clauses(text):
            total += 1
            ns = _norm(s)
            matched = False
            for qi, q in enumerate(quotes):
                if _q_in(q, ns) or (len(ns) >= 4 and _q_in(ns, q)):
                    matched = True
                    hits[qi] = hits.get(qi, 0) + 1
            if not matched:
                uncovered.append((ln, s[:30]))
    vague = [(qi, k) for qi, k in hits.items() if k >= 3 and len(quotes[qi]) < 12]
    if vague:
        shown = "、".join(f"「{quotes[qi][:10]}」×{k}" for qi, k in vague[:3])
        f.add("F37", "W", 1, f"有 {len(vague)} 条照录片段不足 12 字却各命中 3 个以上分句（{shown}），请改用更长的照录片段")
    if not total:
        f.add("F37", "W", 1, "正文没有识别到数字断言句：确认不是分句或编号剔除造成的漏判")
    elif uncovered:
        more = f"（仅列前 50，其余 {len(uncovered) - 50} 句修后重跑）" if len(uncovered) > 50 else "（逐句见下）"
        f.add("F37", "E", uncovered[0][0],
              f"数字断言句未进核对记录 {len(uncovered)}/{total} 句{more}——R4 核对员须按「照录片段」登记")
        for ln, t in uncovered[:50]:
            f.add("F37", "E", ln, f"未登记的数字断言句：{t}…")
        return 1
    else:
        f.add("F37", "I", 1, f"核对记录覆盖全部数字断言句（{total} 句）")
    return 0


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
            in_fence, _, cur_fence_start, cur_fence_buf = True, line.strip()[3:], idx, [line]
            continue
        if re.match(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", line, re.I):
            ref_start = idx
            continue
        if re.match(r"^#{1,6}\s*(?:(?:中文\s*)?摘\s*要|abstract)\s*$", line, re.I):
            in_abstract = True
            continue
        if in_abstract and re.match(r"^#{1,6}\s", line):
            in_abstract = False
        if in_abstract:
            abstract_lines.append((idx, line))
        if ref_start is None:
            body.append((idx, line))

    body_raw = list(body)                 # F19 用原文（注释要单独判定）
    body = strip_comments_in_body(body)   # 其余检查不看注释内容，避免规格注释误杀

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
                    if header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR":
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
    fig_count: dict[int, int] = {}
    for _, n in fig_ids:
        fig_count[n] = fig_count.get(n, 0) + 1
    dup_figs = sorted(n for n, c in fig_count.items() if n > 0 and c > 1)
    if dup_figs:
        f.add("F03", "E", fig_ids[0][0], f"图编号重复：{dup_figs}")
    full_text = "\n".join(t for _, t in body)
    cited_figs = {int(m.group(1)) for _, t in body
                  for m in re.finditer(r"(?:如|见|参见|同)\s*图\s*(\d+)", t)}
    missing_figs = sorted(n for n in cited_figs if n not in captions)
    if missing_figs:
        f.add("F03", "E", 1, f"正文引称指向不存在的图：{missing_figs}（先文后图的编号须有对应图片与题名）")
    img_nums = {n for _, n in fig_ids if n > 0}
    cap_no_img = sorted(n for n in captions if n not in img_nums)
    if cap_no_img:
        f.add("F03", "E", captions[cap_no_img[0]], f"图题存在但缺图片：{cap_no_img}")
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
    tab_all = [int(m.group(1)) for _, line in body
               for m in [re.match(r"^表\s*(\d+)\s+\S", line.strip())] if m]
    tab_nums = sorted(set(tab_all))
    if tab_nums and tab_nums != list(range(1, len(tab_nums) + 1)):
        f.add("F04", "E", tab_nums[0], f"表编号不连续：{tab_nums}")
    tab_dup = sorted(n for n in tab_nums if tab_all.count(n) > 1)
    if tab_dup:
        f.add("F04", "E", tab_nums[0], f"表编号重复：{tab_dup}")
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
    in_comment = False
    for ln, line in body:
        s = line.strip()
        if in_comment:                       # 图规格注释块整块豁免（块内行常顶格书写）
            if "-->" in line:
                in_comment = False
            s = ""
        elif "<!--" in line:
            in_comment = "-->" not in line
            s = ""
        exempt = (not s or is_heading(line)
                  or s.startswith(("!", ">", "**", "【", "|", "- ", "* "))
                  or LIST_MARK_RE.match(s)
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
        if prev_depth and depth > prev_depth + 1:
            f.add("F08", "W", ln, f"标题层级跳级：从 {prev_depth} 级跳到 {depth} 级（{title[:30]}）")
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
    cite_pat = re.compile(r"\[(\d+(?:\s*[,，\-–−~～]\s*\d+)*)\]")
    cited: set[int] = set()
    first_pos: dict[int, int] = {}
    for ln, line in body:
        if line.strip().startswith(("图", "表")) or is_heading(line):
            continue
        for m in cite_pat.finditer(strip_inline_code(line)):
            for part in re.split(r"[,，]", m.group(1)):
                part = part.strip()
                if re.match(r"^\d+\s*[\-–−~～]\s*\d+$", part):
                    a, b = (int(x) for x in re.split(r"[\-–−~～]", part))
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
    merged = [t for t in chap_titles if "展望" in t and ("结论" in t or "总结" in t)]
    if merged:
        f.add("F27", "E", 1, f"「{merged[0][:20]}」展望与结论须分立两章（展望单独成章）")
    elif not outlook:
        f.add("F27", "W", 1, "未见独立的展望章（倒数第 2 章应为展望、末章为结论）")
    elif len(chap_titles) >= 2 and "展望" not in chap_titles[-2]:
        f.add("F27", "E", 1, f"展望章位置不对：倒数第 2 章应为展望（现为「{chap_titles[-2][:20]}」）")
    if len(chap_titles) >= 2 and not re.search(r"结论|总结|结束语", chap_titles[-1]):
        f.add("F27", "E", 1, f"末章应为结论（现为「{chap_titles[-1][:20]}」）")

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
    residue = [ln for ln, line in body_raw
               if "<!--" in line
               or re.search(r"画什么|术语来源|引出句|图规格|spec", line)
               or re.match(r"^\s*(?:类型|布局|主题|要点)\s*[:：]", line)]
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
    if dash > 3:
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
        para_open = False
        for ln, line in body:
            if line.startswith("#"):
                t = line.lstrip("#").strip()
                in_concl = bool(re.match(r"^\d+\s*", t)) and ("结论" in t or "总结" in t or "结束语" in t) \
                    and t == chap_titles[-1]
                para_open = False
                continue
            if in_concl:
                st = line.strip()
                if not st:                    # 空行结束当前段
                    para_open = False
                    continue
                if st.startswith(("!", "|", "图", "表", "Fig", "Table")):
                    continue
                if not para_open:             # 连续非空行属于同一段（硬换行不另计段）
                    concl_paras += 1
                    para_open = True
                concl_han += len(re.findall(r"[一-鿿]", st))
        if concl_paras > 2:
            f.add("F31", "E", 1, f"结论章 {concl_paras} 段超过 2 段上限（固定 1~2 段，纯回顾型 385~600 字）")

    # ---- W28 标题慎用与/和（F30 强制的章名「未来与展望」豁免）
    conj = [(ln, t) for ln, line in body if line.startswith("#")
            for t in [line.lstrip("#").strip()]
            if ("与" in t or "和" in t) and re.sub(r"^\d+\s*", "", t) != "未来与展望"]
    if conj:
        shown = "、".join(t[:16] for _, t in conj[:5])
        f.add("W28", "W", 1,
              f"标题含「与/和」{len(conj)} 处（并列两侧须同类同级，否则拆分或改写）：{shown}")

    # ---- F33 引言前三段带出处的事实句（背景事实先行；引言章下的子节段落也算引言，按标题层级判断）
    intro_ln, intro_depth = 0, 0
    for i, l in enumerate(lines, 1):
        if is_heading(l) and INTRO_HEADING_RE.search(l.lstrip("#").strip()):
            intro_ln, intro_depth = i, len(l) - len(l.lstrip("#"))
            break
    intro_paras: list[tuple[int, str]] = []
    if intro_ln:
        for ln, text, _heading, hln, depth in iter_paragraphs(md_path):
            if hln < intro_ln:
                continue
            if hln > intro_ln and depth <= intro_depth:
                break                      # 离开引言章
            intro_paras.append((ln, text))
    if intro_paras:
        fact_n = sum(1 for _, t in intro_paras[:3] for s in split_sentences(t) if is_fact_sentence(s))
        if fact_n < 3:
            f.add("F33", "W", intro_paras[0][0],
                  f"引言前三段带出处的事实句（含数字或专名且带引用）仅 {fact_n} 句，少于 3——背景事实先行，"
                  "数字、年份、专名须带出处（02-资料库/背景素材.md）")

    # ---- F34 正文段内加粗标记（期刊综述正文不用加粗与彩色；摘要区、注释块、表格、题注、分隔线不计）
    bold_lines = [(ln, t[:30]) for ln, t, _h, _hl, _d in iter_paragraphs(md_path)
                  if "**" in t and not BOLD_KW_RE.match(t)]
    if bold_lines:
        f.add("F34", "W", bold_lines[0][0],
              f"正文段内出现加粗标记 {len(bold_lines)} 段——期刊综述正文不用加粗与彩色强调，论点靠首句承载")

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
    cite_pat = re.compile(r"\[(\d+(?:\s*[,，\-–−~～]\s*\d+)*)\]")
    cites: dict[int, list[int]] = {}
    body_limit = ref_start or len(lines) + 1
    for idx, line in enumerate(lines, 1):
        if idx >= body_limit:
            break
        for m in cite_pat.finditer(strip_inline_code(line)):
            for part in re.split(r"[,，]", m.group(1)):
                part = part.strip()
                if re.match(r"^\d+\s*[\-–−~～]\s*\d+$", part):
                    a, b = (int(x) for x in re.split(r"[\-–−~～]", part))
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
    ap.add_argument("--backbone")
    ap.add_argument("--verify")
    ap.add_argument("--only", choices=("verify", "backbone"),
                    help="只跑该模式、跳过全文结构类检查（分章草稿上做 R4 核对或导连读稿时用）")
    args = ap.parse_args()
    if args.only == "verify" and not args.verify:
        ap.error("--only verify 须同时给 --verify <核对记录>")
    if args.only == "backbone" and not args.backbone:
        ap.error("--only backbone 须同时给 --backbone <out.md>")
    allow = {a.strip().upper() for a in args.allow.split(",") if a.strip()}

    if args.citemap:
        try:
            export_citemap(args.md, args.citemap)
        except Exception as e:  # noqa: BLE001
            print(f"[check] 引用映射导出失败：{e}", file=sys.stderr)
            return 2

    try:
        f = Findings() if args.only else check(args.md, args.figs_dir, args.quiet)
    except (OSError, UnicodeDecodeError) as e:
        print(f"[check] 输入文件打不开：{args.md}（{e}）", file=sys.stderr)
        return 2
    rc = 0
    ran_backbone = bool(args.backbone) and args.only != "verify"
    ran_verify = bool(args.verify) and args.only != "backbone"
    if args.backbone and not ran_backbone:
        print("[check] --only verify：已跳过 --backbone")
    if args.verify and not ran_verify:
        print("[check] --only backbone：已跳过 --verify")
    if ran_backbone:
        try:
            export_backbone(args.md, args.backbone, f)
        except Exception as e:  # noqa: BLE001
            print(f"[check] 连读稿导出失败：{e}", file=sys.stderr)
            rc = 2
    if ran_verify:
        rc_v = verify_records(args.md, args.verify, f)
        rc = rc_v if rc_v == 2 else rc
    for item in f.items:
        if args.quiet and item["level"] == "I":
            continue
        print(f"[check] {item['level'][:1]}{item['check'][1:]} L{item['line']}: {item['message']}"
              + (f" | {item['evidence']}" if item["evidence"] and not args.quiet else ""))
    err, warn = f.errors(allow), f.warns()
    n_checks = ((0 if args.only else N_DEFAULT_CHECKS) + (2 if ran_backbone else 0)
                + (1 if ran_verify else 0))
    print(f"[check] 结果: 错误 {err} / 警告 {warn} / 检查项 {n_checks}"
          + (f"（豁免：{','.join(sorted(allow))}）" if allow else ""))
    if args.json:
        try:
            with open(args.json, "w", encoding="utf-8") as fh:
                json.dump({"items": f.items, "errors": err, "warnings": warn, "n_checks": n_checks,
                           "allow": sorted(allow)}, fh, ensure_ascii=False, indent=1)
        except OSError as e:
            print(f"[check] JSON 报告写不出：{args.json}（{e}）", file=sys.stderr)
            return 2
    return 2 if rc == 2 else (1 if err else 0)


if __name__ == "__main__":
    sys.exit(main())

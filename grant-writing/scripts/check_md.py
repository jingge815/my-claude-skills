#!/usr/bin/env python3
"""check_md.py — 申请书 markdown 机械校验（阶段 6「先机械后人工」的机械半场）。

用法：
    check_md.py <申请书.md> [--figs-dir <dir>] [--json <report.json>] [--quiet]
                [--max-body <n>] [--allow C03,C04,C18] [--chain <csv>] [--structure legacy|nsfc2026]
                [--style formula] [--spine <主线脉络.md>]
    --figs-dir   图片相对路径的备选根目录（默认：md 所在目录；先按 md 目录解析，再按 figs-dir）
    --json       把全部发现（check/level/line/message/evidence）与汇总计数写到该文件
    --quiet      不打印「通过」的检查项与 I 级提示行
    --max-body   论证正文汉字上限（C09），超出记 W
    --allow      列出的检查项内的错误照常打印，但不计入退出码（阶段 5b 门禁用：C03,C04,C18；C22 豁免时用）
    --chain      对应链 CSV 路径（默认：md 同目录的 03-对应链.csv）
    --structure  legacy（默认，兜底旧结构）| nsfc2026（三大块：风险/周期/研究目标节缺席时 C14/C15/C16 降为 I 级提示，
                 C16 改查「研究内容」块内的总目标句；NSFC 无模板默认走 nsfc2026，见 references/stage-4-format.md）
    --abstract-limit  摘要汉字上限（C19，默认 400 = NSFC 2026；模板另有规定时按格式说明传参）
    --style      formula：启用 C12/C14/C15/C16 四项可选句式检查（默认不开，四项各只给一条 I 级提示）
    --spine      主线脉络文件路径（如 02-主线脉络.md）：取『主线一句话：…』行为主线短语，统计其在正文非标题行的复现次数（记在 C17）；
                 文件不存在或未找到该行时只给 I 级『未提供主线一句话，跳过』；不传则不检查

输出：每条发现一行 ``[check] E<nn> L<line>: <message>``（E 错误 / W 警告 / I 提示），
按检查项分组；末行 ``[check] 结果: 错误 N / 警告 M / 检查项 K``；退出码 1 当且仅当存在错误。

检查项与规范对应（「T1 清单第 N 条」= references/stage-6-verify.md 的 T1 硬门禁清单；「通则 N」= references/writing-rules.md 全文通则；「原则 N」= references/principles.md；「T3」= references/writing-formulas.md 可选句式）：
    C01 禁词                T1 清单第 1 条真实性；通则 5（无出处起句）
    C02 政策直引计数         原则 6（政策原文引文全篇不超过一处）
    C03 ASCII 框图           原则 12 图是画出来的；T1 清单第 3 条
    C04 图片存在与编号       T1 清单第 3 条（每张图有编号与名称，全文连续编号）
    C05 表格编号             T1 清单第 3 条
    C06 先文后图             T1 清单第 3 条（正文先引称「如图N所示」再出现图表；引称不得指向不存在的编号）
    C07 段首缩进             通则 2；<!-- … --> 注释块不计
    C08 标题层级体例         通则 1（## 一、 → ### （一） → #### 1． → ##### 1.1；报告正文等固定栏目不编号）
    C09 字数双口径           通则 17（汉字按字符计，不含标题与图注；论证正文 / 全文双口径）；nsfc2026 另报三块字数占比（范本约 24 / 30 / 43，通则 18）
    C10 引用首现顺序         writing-sections.md 参考文献（T1）；阶段 7「每轮重跑机械校验」的引用首现顺序与参考文献一致性
    C11 口径一致             原则 7 口径唯一（论文篇数 / 原型套数 / 报告份数；专利 / 软著 / 标准 / 学生四类只在年度计划块外比；
                            摘要不列成果数量，不参与对账，误列由 C28 报 E）
    C12 分类命名一致         T3 方法分类版现状（分类维度与量词一致）；可选句式检查，--style formula 启用
    C13 研究内容时态         原则 1 研究性重构；阶段 5 写作规范的时态要求（研究内容写拟开展）
    C14 风险措辞             原则 10 风险写成可控可克服的；可选句式检查，--style formula 启用
    C15 周期段结构           T3 研究周期四阶段版；可选句式检查，--style formula 启用
    C16 研究目标结构         T3 研究目标总目标四句版；可选句式检查，--style formula 启用
    C17 术语一致             阶段 7 术语审查（同一概念全文用词唯一）；--spine 时统计轴短语的复现：
                            整句逐字 >1 处或轴短语 >20 字且无递进连接记 W，轴的内容词不足 3 次记 I
    C18 图片分辨率           T1 清单第 3 条；figures.md（版心 16cm，宽 ≥1400px）
    C19 段落长度             通则 3（单段 ≤400 字，450 为硬上限；摘要 ≤400 字，NSFC 2026 默认，超限 E）；通则 10（单句 ≤100 字）
    C20 摘要位置             默认章节顺序（摘要单列，放在正文之前）；通则 1
    C21 AI 味措辞            原则 15 去 AI 味；通则 16（堆砌词 W 级、破折号上限、冒号+括号小标题句法）
    C22 对应链               原则 2 同名同序；阶段 3 落盘 03-对应链.csv、5a/5b 回填；CSV 缺失为 E（豁免时 --allow C22 并在质量自检说明）；
                            旧九列与新十一列表头均可用：各列非空、承诺类别合法、新表头左端类型 T/L、术语在正文可找到；
                            新十一列另查同名（研究内容条目在“研究方案”块同名出现）同序（各列术语在各自块内按行序出现），不符 W
    C23 年度产出求和         原则 7 口径唯一；年度计划块内论文/专利/标准/学生各段之和须等于预期结果块的范围
    C24 研究基础四小节       nsfc2026：研究基础块须含 可行性 / 工作条件 / 正在承担 / 完成国家自然科学基金 四小节（豁免 --allow C24）
    C25 强调标记             只允许 {{b}}{{/b}}（蓝色加粗）与 {{u}}{{/u}}（下划线）；逐行配对，正文内汉字占比 蓝 >10% / 线 >8% 记 W
    C26 官方提纲逐字保留     nsfc2026：（一）～（四）一级标题齐全，（一）（二）后括号提示逐字一致，报告正文说明句在位
    C27 预算明细求和         预算块内科目行与『（n）…= N 万元』明细行之和、直接费用合计 ≈ 设备费+业务费+劳务费（W 级）
    C28 摘要三段式           用户规定的固定写法，交付硬条件（writing-sections 摘要）：1 句背景与严重问题 → 聚焦/利用/结合/构建＋在此基础上
                             → 1 到 2 句“不仅…还能为…”。E：研究对象或主线总述句、逐条列研究内容、罗列成果数量、句链要素缺失；
                             用户另有要求时在格式说明记录并 --allow C28
    C29 数字与归纳           writing-rules 6/16/19、writing-sections 研究意义与归纳句：
                             E：研究意义单段数字 >4 或全节 >6；结构预告句（本项目设/分为/按/围绕 N 个…、N 类…机制、
                                句首“N 条研究内容…”）；研究意义里的“N 类成果/N 个方面”式纯结构计数；
                             W：数字脚手架密度超过范本 2 倍（范本约 0.2 次/千字）；研究意义里“N 个因素”式对象计数；
                             --style formula 时 T3 公式的“分为 N 类：”句不报
    C30 元话语与括号         writing-rules 20（原则 21）：E：“对应/一一对应/据此承接/（对应研究内容X）”元话语、“见 X 节/相应研究面/如前所述”
                             交叉引用、内部编号泄漏（RC1/KSQ1/难点 N/P07 p3）；
                             W：解释性括号（白名单之外）密度 >1 次/千字、单段 >2 处、单处 ≥30 字
    C31 冒号与形状基线       E：槽位标签冒号（本质是：/现状是：/参照对象：/验证或证伪：…）、“围绕…这一主线”包装句；
                             W：冒号密度 >3 次/千字（范本约 1.4）、段首冒号总起 >3 段；I：冒号/括号/数字脚手架密度对照范本基线
    C32 科学问题与研究体例   argument-logic.md：研究思路与关键科学问题不得用问句；目标逐条动词开头；方案主题句动词开头；
                             政策/指南不得写国家任务级目标、不作体量承诺等管理话语；W：连续多重修饰与未经论证的自采补齐句

本脚本只做可脚本化的「机械校验」；T1 与 T2 两张清单的内容级审查与文字校对由审查员 / 校对员子 agent 按
references/stage-6-verify.md 执行，主 agent 只看本脚本的退出码与子 agent 的落盘记录。
<!-- 图规格 … --> 注释块（写手留给画图员的规格，见 stage-5-writing.md 图位约定）整体视为非正文，不参与任何文本检查。
行号均为 md 文件的 1-based 行号。纯标准库；C18 在有 Pillow 时才检查像素宽度。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

CHECKS: list[tuple[str, str]] = [
    ("C01", "禁词"), ("C02", "政策直引计数"), ("C03", "ASCII 框图"), ("C04", "图片存在与编号"),
    ("C05", "表格编号"), ("C06", "先文后图"), ("C07", "段首缩进"), ("C08", "标题层级体例"),
    ("C09", "字数双口径"), ("C10", "引用首现顺序"), ("C11", "口径一致"), ("C12", "分类命名一致"),
    ("C13", "研究内容时态"), ("C14", "风险措辞"), ("C15", "周期段结构"), ("C16", "研究目标结构"),
    ("C17", "术语一致"), ("C18", "图片分辨率"), ("C19", "段落长度"), ("C20", "摘要位置"),
    ("C21", "AI 味措辞"), ("C22", "对应链"), ("C23", "年度产出求和"), ("C24", "研究基础四小节"),
    ("C25", "强调标记"), ("C26", "官方提纲逐字保留"), ("C27", "预算明细求和"),
    ("C28", "摘要三段式"), ("C29", "数字与归纳"),
    ("C30", "元话语与括号"), ("C31", "冒号与形状基线"),
    ("C32", "科学问题与研究体例"),
]
CHECK_TITLE = dict(CHECKS)
STYLE_CHECKS = ("C12", "C14", "C15", "C16")   # 可选句式检查：--style formula 未开时各只给一条 I 级提示
STYLE_HINT = "可选句式检查未启用，加 --style formula 启用"

INDENT = "　　"
CJK_RE = re.compile(r"[一-鿿]")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
FIG_CAP_RE = re.compile(r"^图\s*(\d+)\s+(\S.*)$")
TAB_CAP_RE = re.compile(r"^表\s*(\d+)\s+(\S.*)$")
REF_LINE_RE = re.compile(r"^\[(\d+)\]\s+\S")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.．、)])\s+")
QUOTE_RE = re.compile(r"^\s*>")
MAX_SHOW = 10


def clip(text: str, n: int = 30) -> str:
    """截取片段用于报错引用。"""
    text = text.strip().replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"


def cjk_count(text: str) -> int:
    return len(CJK_RE.findall(text))


@dataclass
class Finding:
    check: str
    level: str  # 'E' | 'W' | 'I'
    line: int | None
    message: str
    evidence: str = ""


@dataclass
class Image:
    path: str
    line: int          # 1-based 行号
    col: int           # 0-based 列
    resolved: Path | None
    caption_line: int | None = None
    number: int | None = None


@dataclass
class Ctx:
    lines: list[str]
    md_dir: Path
    figs_dir: Path
    kinds: list[str]                      # 每行的类别（见 classify）
    in_code: list[bool]                   # 代码围栏内部（含围栏行）
    in_ref: list[bool]                    # 参考文献节内部（不含节标题行）
    ref_heading: int | None = None        # 参考文献节标题行索引（0-based）
    abs_heading: int | None = None        # 摘要节标题行索引
    headings: list[tuple[int, int, str]] = field(default_factory=list)  # (idx, level, text)
    images: list[Image] = field(default_factory=list)
    body_indices: list[int] = field(default_factory=list)       # 正文文本行（含标题/列表，不含代码/引言/参考文献）
    para_indices: list[int] = field(default_factory=list)       # 正文段落行
    fig_caption_indices: list[int] = field(default_factory=list)  # 未挂在图片后的图注行
    tab_caption_indices: list[int] = field(default_factory=list)  # 表题行
    pil: bool = False
    max_body: int | None = None
    word_count: dict[str, int] | None = None
    chain_path: Path | None = None        # 03-对应链.csv（C22；None 时用 md 同目录默认名）
    structure: str = "legacy"             # legacy 兜底旧结构 | nsfc2026 三大块（C14/C15/C16 缺节降级）
    abstract_limit: int = 400             # 摘要汉字上限（NSFC 2026 默认）
    style: str = ""                       # "" 默认（C12/C14/C15/C16 只给 I 级提示）| formula 启用四项句式检查
    spine_path: Path | None = None        # 主线脉络文件（C17；None = 未传 --spine，不检查）

    def section(self, keyword: str) -> tuple[int, int] | None:
        """`## ` 标题含 keyword 的节：返回 (首个正文行索引, 结束索引(不含))，0-based。"""
        for idx, lvl, text in self.headings:
            if lvl == 2 and keyword in text:
                end = next((j for j, l2, _ in self.headings if j > idx and l2 == 2), len(self.lines))
                return idx + 1, end
        return None

    def block(self, keywords: tuple[str, ...]) -> tuple[int, int] | None:
        """标题文本含 keywords 任一者（任意层级）的块：到下一个同级或更高级标题前；多个命中取层级最浅、最早者。
        返回 (首个正文行索引, 结束索引(不含))，0-based。"""
        cands = [(lvl, idx) for idx, lvl, text in self.headings if any(k in text for k in keywords)]
        if not cands:
            return None
        lvl, idx = min(cands)
        end = next((j for j, l2, _ in self.headings if j > idx and l2 <= lvl), len(self.lines))
        return idx + 1, end

    def paras_in(self, start: int, end: int) -> list[int]:
        return [i for i in self.para_indices if start <= i < end]

    def subheading_after(self, start: int, end: int, keyword: str) -> int | None:
        """节内第一个标题文本含 keyword 的子标题索引。"""
        for idx, lvl, text in self.headings:
            if start <= idx < end and keyword in text:
                return idx
        return None


def classify(line: str) -> str:
    """代码围栏之外的行类别；围栏/代码行由 build_ctx 直接标为 fence/code。"""
    if not line.strip():
        return "blank"
    if HEADING_RE.match(line):
        return "heading"
    s = line.lstrip()
    if s.startswith("!["):
        return "image"
    if FIG_CAP_RE.match(line):
        return "figcap"
    if TAB_CAP_RE.match(line):
        return "tabcap"
    if TABLE_ROW_RE.match(line):
        return "table"
    if QUOTE_RE.match(line):
        return "quote"
    if REF_LINE_RE.match(s):
        return "ref"
    if LIST_RE.match(line):
        return "list"
    return "para"


def build_ctx(lines: list[str], md_dir: Path, figs_dir: Path, pil: bool, max_body: int | None) -> Ctx:
    kinds: list[str] = []
    in_code_flags: list[bool] = []
    in_code = False
    in_comment = False
    fence_char = ""
    for line in lines:
        m = FENCE_RE.match(line)
        if not in_code and m:
            in_code, fence_char = True, m.group(1)[0]
            kinds.append("fence")
            in_code_flags.append(True)
            continue
        if in_code:
            in_code_flags.append(True)
            if m and m.group(1)[0] == fence_char:
                in_code = False
                kinds.append("fence")
            else:
                kinds.append("code")
            continue
        in_code_flags.append(False)
        if in_comment:                                   # <!-- 图规格 … --> 块：非正文，不参与任何文本检查
            kinds.append("comment")
            if "-->" in line:
                in_comment = False
            continue
        if line.lstrip().startswith("<!--"):
            kinds.append("comment")
            if "-->" not in line:
                in_comment = True
            continue
        kinds.append(classify(line))
    ctx = Ctx(lines=lines, md_dir=md_dir, figs_dir=figs_dir, kinds=kinds, in_code=in_code_flags,
              in_ref=[False] * len(lines), pil=pil, max_body=max_body)
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m and not in_code_flags[i]:
            ctx.headings.append((i, len(m.group(1)), m.group(2).strip()))
    for idx, lvl, text in ctx.headings:
        if lvl == 2 and text.startswith("参考文献") and ctx.ref_heading is None:
            ctx.ref_heading = idx
        if lvl == 2 and text.startswith("摘要") and ctx.abs_heading is None:
            ctx.abs_heading = idx
    if ctx.ref_heading is not None:
        for i in range(ctx.ref_heading + 1, len(lines)):
            ctx.in_ref[i] = True
    # 图片：非代码行内所有 ![]()
    for i, line in enumerate(lines):
        if in_code_flags[i]:
            continue
        for m in IMAGE_RE.finditer(line):
            rel = m.group(1)
            candidates = [md_dir / rel, figs_dir / rel, figs_dir / Path(rel).name]
            if Path(rel).is_absolute():
                candidates = [Path(rel)]
            resolved = next((c for c in candidates if c.is_file()), None)
            ctx.images.append(Image(path=rel, line=i + 1, col=m.start(), resolved=resolved))
    # 图注：图片后的下一个非空行
    occupied_caps: set[int] = set()
    for img in ctx.images:
        j = img.line  # 0-based 下一行
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and kinds[j] == "figcap":
            img.caption_line = j + 1
            img.number = int(FIG_CAP_RE.match(lines[j]).group(1))
            occupied_caps.add(j)
    ctx.body_indices = [i for i, k in enumerate(kinds) if k not in ("blank", "code", "fence", "quote", "ref", "comment") and not ctx.in_ref[i]]
    ctx.para_indices = [i for i, k in enumerate(kinds) if k == "para"]
    ctx.fig_caption_indices = [i for i, k in enumerate(kinds) if k == "figcap" and i not in occupied_caps]
    ctx.tab_caption_indices = [i for i, k in enumerate(kinds) if k == "tabcap"]
    return ctx


def snippets(text: str, start: int, width: int = 30) -> str:
    """以 start 为中心截取上下文片段。"""
    s = text[max(0, start - 8): start + width]
    return clip(s, width)


def collapse(check: str, hits: list[Finding]) -> list[Finding]:
    """最多展示 MAX_SHOW 条，其余合并成一条『…另有 N 处』。"""
    if len(hits) <= MAX_SHOW:
        return hits
    hidden = hits[MAX_SHOW:]
    level = "E" if any(f.level == "E" for f in hidden) else "W"
    return hits[:MAX_SHOW] + [Finding(check, level, None, f"…另有 {len(hidden)} 处同类问题")]


def split_sentences(text: str) -> list[str]:
    """按 。；！？ 与换行切句，丢弃空句。"""
    return [s for s in re.split(r"[。；！？\n]", text) if s.strip()]


def quant_ranges(sent: str, unit: str, with_or: bool = False) -> list[tuple[tuple[int, int], int]]:
    """句内量词为 unit 的数字短语 → ([lo,hi], 数字起始位置)：『a-b〈unit〉』取 [a,b]，『n〈unit〉』取 [n,n]；
    with_or 时另认『n 或 n-m〈unit〉』『n 或 m〈unit〉』（专利口径），整个短语取 [最小, 最大]。"""
    alt = r"(?:或\s*(\d+)(?:\s*[-–~～至]\s*(\d+))?)?" if with_or else ""
    out: list[tuple[tuple[int, int], int]] = []
    for m in re.finditer(rf"(\d+)\s*{alt}(?:[-–~～至]\s*(\d+))?\s*{unit}", sent):
        nums = [int(g) for g in m.groups() if g]
        out.append(((min(nums), max(nums)), m.start()))
    return out


def rng_str(v: tuple[int, int]) -> str:
    """[a,b] 写成 a–b；[n,n] 写成 n。"""
    return f"{v[0]}–{v[1]}" if v[0] != v[1] else str(v[0])


def add_ranges(vals: list[tuple[int, int]]) -> tuple[int, int]:
    return sum(v[0] for v in vals), sum(v[1] for v in vals)


# ---------------------------------------------------------------- C01 禁词
BANNED_WORDS = ["非常重要", "十分重要", "极其重要", "意义重大", "具有重要价值", "具有重要意义",
                "具有重大意义", "众所周知", "随着技术的发展"]
BANNED_RE = re.compile("|".join(map(re.escape, BANNED_WORDS)) + r"|随着[^，。；！？\n]{0,12}的发展")
_QUOTE_PAIRS = {"「": "」", "『": "』", "《": "》", "“": "”", "‘": "’"}


def quoted_spans(line: str) -> list[tuple[int, int]]:
    """行内成对引号（「」『』《》“” 与 ASCII "）覆盖的区间。"""
    spans: list[tuple[int, int]] = []
    stack: list[tuple[str, int]] = []
    dq: int | None = None
    for i, ch in enumerate(line):
        if ch in _QUOTE_PAIRS:
            stack.append((ch, i))
        elif stack and ch == _QUOTE_PAIRS[stack[-1][0]]:
            spans.append((stack.pop()[1], i + 1))
        elif ch == '"':
            if dq is None:
                dq = i
            else:
                spans.append((dq, i + 1))
                dq = None
    return spans


def check_c01(ctx: Ctx) -> list[Finding]:
    hits: list[Finding] = []
    for i in ctx.body_indices:
        line = ctx.lines[i]
        spans = quoted_spans(line)
        for m in BANNED_RE.finditer(line):
            word = clip(m.group(0))
            quoted = any(s <= m.start() < e for s, e in spans)
            if quoted:
                hits.append(Finding("C01", "W", i + 1, f"禁词『{word}』位于引号内，若为政策原文引用可放行；否则改为数字与因果句或删",
                                    snippets(line, m.start())))
            else:
                hits.append(Finding("C01", "E", i + 1, f"禁词『{word}』属自评断言或无出处起句，改为数字与因果句或删（验证点 2）",
                                    snippets(line, m.start())))
    return collapse("C01", hits)


# ---------------------------------------------------------------- C02 政策直引计数
POLICY_RE = re.compile(r"《[^》]{2,40}》[^。；]{0,30}?(要求|提出|强调|指出|明确)")


def check_c02(ctx: Ctx) -> list[Finding]:
    hits: list[tuple[int, str]] = []
    for i in ctx.body_indices:
        for m in POLICY_RE.finditer(ctx.lines[i]):
            hits.append((i + 1, m.group(0)))
    out = [Finding("C02", "I", None, f"政策直接引用 {len(hits)} 处（上限 1 处）")]
    if len(hits) > 1:
        locs = "、".join(f"L{l}" for l, _ in hits)
        out.append(Finding("C02", "W", hits[1][0], f"政策直接引用 {len(hits)} 处超过一处上限（{locs}）；政策只在研究意义第 1 段末作一句佐证（原则 6）",
                           clip(hits[1][1])))
    return out


# ---------------------------------------------------------------- C03 ASCII 框图
BOX_CHARS = set("┌┐└┘├┤│─┬┴┼╔╗╚╝╠╣╦╩╬║═→←↑↓▼▲►◄")


def code_blocks(ctx: Ctx) -> list[tuple[int, int]]:
    """成对的代码围栏 (起始行, 结束行)，0-based 含两端；未闭合的围栏延伸到文末。"""
    fences = [i for i, k in enumerate(ctx.kinds) if k == "fence"]
    return [(fences[a], fences[a + 1] if a + 1 < len(fences) else len(ctx.lines) - 1)
            for a in range(0, len(fences), 2)]


def check_c03(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for s, e in code_blocks(ctx):
        bad = next((i for i in range(s + 1, e) if any(ch in BOX_CHARS for ch in ctx.lines[i])), None)
        if bad is not None:
            out.append(Finding("C03", "E", s + 1, "代码块内含 ASCII 框图，最终稿必须改为 ![](figs/figN.png) 插图（原则 12）",
                               f"L{bad + 1}: {clip(ctx.lines[bad])}"))
    return out


# ---------------------------------------------------------------- C04 图片存在与编号
def check_c04(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    if not ctx.images:
        return [Finding("C04", "I", None, "未发现 ![]() 插图；验证点 7 要求至少 1 张总体研究框架图（ASCII 框图见 C03）")]
    numbered: list[Image] = []
    for img in ctx.images:
        if img.resolved is None:
            out.append(Finding("C04", "E", img.line, f"图文件不存在：{img.path}（按 md 目录与 --figs-dir 均未找到）"))
        if img.caption_line is None:
            out.append(Finding("C04", "E", img.line, "图后缺图注行『图N 〈题名〉』（图片的下一个非空行须以『图N 』起头，不缩进）"))
        else:
            numbered.append(img)
            m = re.search(r"fig(\d+)", Path(img.path).stem, re.I)
            if m and int(m.group(1)) != img.number:
                out.append(Finding("C04", "W", img.caption_line,
                                   f"图注编号 {img.number} 与文件名 {Path(img.path).name} 不一致"))
    nums = [img.number for img in numbered]
    if nums != list(range(1, len(nums) + 1)):
        out.append(Finding("C04", "E", None, f"图编号不连续、重复或乱序：实际 {nums}，应为 {list(range(1, len(nums) + 1))}（验证点 8）"))
    for i in ctx.fig_caption_indices:
        out.append(Finding("C04", "E", i + 1, f"图注行『{clip(ctx.lines[i])}』前无 ![]() 图片行"))
    return out


# ---------------------------------------------------------------- C05 表格编号
def check_c05(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    caps: dict[int, list[int]] = {}
    for i in ctx.tab_caption_indices:
        n = int(TAB_CAP_RE.match(ctx.lines[i]).group(1))
        j = i + 1
        while j < len(ctx.lines) and not ctx.lines[j].strip():
            j += 1
        if not (j < len(ctx.lines) and ctx.kinds[j] == "table"):
            out.append(Finding("C05", "E", i + 1, f"表题行『{clip(ctx.lines[i])}』后未紧跟表格（下一非空行须以 | 起头）"))
        else:
            caps.setdefault(n, []).append(i + 1)
    has_table = False
    for i, k in enumerate(ctx.kinds):
        if k == "table" and (i == 0 or ctx.kinds[i - 1] != "table"):
            has_table = True
            j = i - 1
            while j >= 0 and ctx.kinds[j] == "blank":
                j -= 1
            if not (j >= 0 and ctx.kinds[j] == "tabcap"):
                out.append(Finding("C05", "E", i + 1, "表格前无表题行『表N 〈题名〉』"))
    for n, ls in sorted(caps.items()):
        if len(ls) > 1:
            out.append(Finding("C05", "E", ls[1], f"表编号 {n} 重复定义（L{ls[0]} 与 L{ls[1]}）"))
    nums = sorted(caps)
    if nums and nums != list(range(1, len(nums) + 1)):
        out.append(Finding("C05", "E", None, f"表编号不连续、重复或乱序：实际 {nums}，应为 {list(range(1, len(nums) + 1))}"))
    if not caps and not has_table:
        out.append(Finding("C05", "I", None, "无表格"))
    return out


# ---------------------------------------------------------------- C06 先文后图
FIG_REF_RE = re.compile(r"如图\s*(\d+)\s*所示|见图\s*(\d+)|图\s*(\d+)\s*所示")
TAB_REF_RE = re.compile(r"如表\s*(\d+)\s*所示|见表\s*(\d+)|表\s*(\d+)\s*(?:给出|列出|所示)")


def _collect_refs(ctx: Ctx, regex: re.Pattern) -> list[tuple[int, int, int]]:
    refs: list[tuple[int, int, int]] = []
    for i in ctx.body_indices:
        if ctx.kinds[i] in ("figcap", "tabcap"):
            continue
        for m in regex.finditer(ctx.lines[i]):
            n = next(int(g) for g in m.groups() if g is not None)
            refs.append((n, i + 1, m.start()))
    return refs


def check_c06(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    fig_defs: dict[int, tuple[int, int]] = {img.number: (img.line, img.col) for img in ctx.images if img.number is not None}
    for i in ctx.fig_caption_indices:
        fig_defs.setdefault(int(FIG_CAP_RE.match(ctx.lines[i]).group(1)), (i + 1, 0))
    tab_defs: dict[int, tuple[int, int]] = {}
    for i in ctx.tab_caption_indices:
        tab_defs.setdefault(int(TAB_CAP_RE.match(ctx.lines[i]).group(1)), (i + 1, 0))
    for kind, defs, regex in (("图", fig_defs, FIG_REF_RE), ("表", tab_defs, TAB_REF_RE)):
        refs = _collect_refs(ctx, regex)
        for n, (dl, dc) in sorted(defs.items()):
            if not any(rn == n and (rl, rc) < (dl, dc) for rn, rl, rc in refs):
                out.append(Finding("C06", "E", dl, f"{kind}{n} 之前无正文引称（先文后图：正文须先出现『如{kind}{n}所示』或『见{kind}{n}』）"))
        reported: set[int] = set()
        for n, rl, rc in refs:
            if n not in defs and n not in reported:
                reported.add(n)
                ascii_at = next((s + 1 for s, e in code_blocks(ctx)
                                 if any(re.search(rf"{kind}\s*{n}(?!\d)", ctx.lines[i]) for i in range(s + 1, e))), None)
                hint = f"；{kind} {n} 目前是代码块 L{ascii_at} 内的 ASCII 图，改为 ![](figs/fig{n}.png) 插图并补图注后即可通过" if ascii_at else ""
                out.append(Finding("C06", "E", rl, f"引称了不存在的{kind}{n}（验证点 8）{hint}", snippets(ctx.lines[rl - 1], rc)))
    return out


# ---------------------------------------------------------------- C07 段首缩进
def check_c07(ctx: Ctx) -> list[Finding]:
    hits = [Finding("C07", "E", i + 1, "正文段落段首须为两个全角空格『　　』（标题、图注、表格、列表、引言不缩进）",
                    clip(ctx.lines[i], 24))
            for i in ctx.para_indices
            if not (ctx.lines[i].startswith(INDENT) and not ctx.lines[i][2:].startswith("　"))]
    return collapse("C07", hits)


# ---------------------------------------------------------------- C08 标题层级体例
HEAD_STYLE = [
    ("一、", re.compile(r"^[一二三四五六七八九十]+、")),
    ("（一）", re.compile(r"^（[一二三四五六七八九十]+）")),
    ("(一)", re.compile(r"^\([一二三四五六七八九十]+\)")),
    ("1.1.1", re.compile(r"^\d+\.\d+\.\d+")),
    ("1.1", re.compile(r"^\d+\.\d+(?![.\d])")),
    ("1．", re.compile(r"^\d+．")),
    ("1.", re.compile(r"^\d+\.(?![\d．])")),
]
EXPECTED_STYLE = {2: "一、", 3: "（一）", 4: "1．", 5: "1.1"}
EXPECTED_MD = {2: "## 一、", 3: "### （一）", 4: "#### 1．", 5: "##### 1.1"}
UNNUMBERED_OK = ("摘要", "参考文献", "附录", "报告正文")


def head_style(text: str) -> str | None:
    for name, rx in HEAD_STYLE:
        if rx.match(text):
            return name
    return None


def check_c08(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for idx, lvl, text in ctx.headings:
        if lvl == 1:
            continue
        style = head_style(text)
        if style is None:
            if lvl == 2 and text.startswith(UNNUMBERED_OK):
                continue
            out.append(Finding("C08", "W", idx + 1, f"{lvl} 级标题『{clip(text)}』未带层级编号，默认体例为 {EXPECTED_MD.get(lvl, '不超过 5 级')}；模板固定栏目可忽略"))
            continue
        if lvl > 5:
            out.append(Finding("C08", "W", idx + 1, f"标题『{clip(text)}』层级过深（{lvl} 级），体例只到 ##### 1.1"))
            continue
        if style == EXPECTED_STYLE[lvl]:
            continue
        if style == "1.1" and lvl == 4:
            msg = f"四级标题『{clip(text)}』用了『1.1』式编号，应为五级标题 {EXPECTED_MD[5]}"
        elif style == "1." and lvl == 4:
            msg = f"四级标题『{clip(text)}』用了半角句点，体例为全角『1．』（#### 1．）"
        elif style == "(一)" and lvl == 3:
            msg = f"三级标题『{clip(text)}』用了半角括号，体例为全角『（一）』（### （一））"
        elif style == "1.1.1":
            msg = f"标题『{clip(text)}』用了三级小数编号，体例只到 1.1"
        else:
            msg = f"{lvl} 级标题『{clip(text)}』的编号体例为『{style}』，应为 {EXPECTED_MD[lvl]}"
        out.append(Finding("C08", "W", idx + 1, msg))
    return out


# ---------------------------------------------------------------- C09 字数双口径
NON_BODY_KINDS = ("heading", "figcap", "tabcap", "table", "image", "quote", "code", "fence", "blank")
RATIO_NAMES = ("立项依据", "研究内容", "研究基础")   # nsfc2026 三块字数占比（范本约 24 / 30 / 43）


def check_c09(ctx: Ctx) -> list[Finding]:
    start = ctx.abs_heading + 1 if ctx.abs_heading is not None else 0
    end = ctx.ref_heading if ctx.ref_heading is not None else len(ctx.lines)
    body_chars = sum(cjk_count(ctx.lines[i]) for i in range(start, end) if ctx.kinds[i] not in NON_BODY_KINDS)
    full_chars = cjk_count("\n".join(ctx.lines))
    ctx.word_count = {"body": body_chars, "full": full_chars}
    out = [Finding("C09", "I", None, f"字数：论证正文 {body_chars} 字 / 全文 {full_chars} 字（汉字按字符计；论证正文 = 摘要至参考文献前，不含标题、图注、表格、图片行、引言、代码块）")]
    if ctx.max_body is not None and body_chars > ctx.max_body:
        out.append(Finding("C09", "W", None, f"论证正文 {body_chars} 字超过上限 {ctx.max_body} 字，须删 {body_chars - ctx.max_body} 字（不另起一段消化）"))
    if ctx.structure == "nsfc2026":
        counts = [ctx.block((name,)) for name in RATIO_NAMES]
        if any(c is None for c in counts):
            missing = "、".join(name for name, c in zip(RATIO_NAMES, counts) if c is None)
            out.append(Finding("C09", "I", None, f"三块字数占比：缺『{missing}』块，跳过"))
        else:
            nums = [cjk_count("\n".join(ctx.lines[i] for i in range(*c))) for c in counts]
            total = sum(nums)
            pct = [round(n * 100 / total) if total else 0 for n in nums]
            out.append(Finding("C09", "I", None, f"立项依据 {pct[0]}% / 研究内容 {pct[1]}% / 研究基础 {pct[2]}%（范本约 24 / 30 / 43；汉字 {nums[0]} / {nums[1]} / {nums[2]}）"))
    return out


# ---------------------------------------------------------------- C10 引用首现顺序
CITE_RE = re.compile(r"\[(\d+)(?:\s*[-–—,，]\s*(\d+))?\]")


def check_c10(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    first: dict[int, tuple[int, int]] = {}
    order_errors: list[Finding] = []
    expected = 1
    for i in ctx.body_indices:
        if ctx.kinds[i] == "heading":
            continue
        line = ctx.lines[i]
        for m in CITE_RE.finditer(line):
            n = int(m.group(1))
            if m.group(2):
                out.append(Finding("C10", "E", i + 1, f"引用区间 {m.group(0)} 不允许，须逐个列出（如 [{n}][{m.group(2)}]）", snippets(line, m.start())))
            if n in first:
                continue
            first[n] = (i + 1, m.start())
            if n != expected:
                order_errors.append(Finding("C10", "E", i + 1, f"引用 [{n}] 首现早于 [{expected}]（引用编号须按正文首现顺序 1,2,3,… 连续）", snippets(line, m.start())))
            else:
                expected += 1
    out.extend(collapse("C10", order_errors))
    if ctx.ref_heading is None:
        out.append(Finding("C10", "E", None, "缺『## 参考文献』节"))
        return out
    ref_ids: dict[int, int] = {}
    for i in range(ctx.ref_heading + 1, len(ctx.lines)):
        if ctx.in_ref[i] and not ctx.in_code[i]:
            m = REF_LINE_RE.match(ctx.lines[i])
            if m:
                ref_ids[int(m.group(1))] = i + 1
    missing = sorted(set(first) - set(ref_ids))
    if missing:
        out.append(Finding("C10", "E", None, f"正文引用了但参考文献缺条目：{missing}"))
    unused = sorted(set(ref_ids) - set(first))
    if unused:
        out.append(Finding("C10", "W", None, f"参考文献有条目但正文未引用：{unused}（删除条目或在正文补引）"))
    nums = sorted(ref_ids)
    if nums and nums != list(range(1, len(nums) + 1)):
        shown = "、".join(map(str, nums[:12])) + ("…" if len(nums) > 12 else "")
        out.append(Finding("C10", "W", None, f"参考文献编号不连续：{shown}（共 {len(nums)} 条，按首现顺序应为 1..{len(nums)}）"))
    out.append(Finding("C10", "I", None, f"正文引用 {len(first)} 个编号，参考文献 {len(ref_ids)} 条"))
    return out


# ---------------------------------------------------------------- C11 口径一致
TOTAL_MARK = re.compile(r"合计|总计|累计|共计|总数|共\s*\d")
PLAN_KEYS = ("年度研究计划", "研究计划", "进度安排", "年度计划")      # 年度计划块标题关键词（C11 新增四类、C23 共用）
EXPECT_KEYS = ("预期研究结果", "预期成果", "研究成果", "预期结果")     # 预期结果块标题关键词（C23）
# 新增四类口径 (名称, 数字前 8 字内须含的关键词, 量词, 是否认『N 或 N-M』形态)；分项数字在年度计划块内，块外才比一致性
EXTRA_QUANTS = (("专利", ("专利",), "项", True), ("软著", ("软件著作权", "软著"), "项", False),
                ("标准", ("标准",), "项", False), ("学生", ("研究生", "学生", "博士生", "硕士生"), "名", False))


def _quant_hits(ctx: Ctx, unit: str) -> list[tuple[int, int, str]]:
    """正文中所有『N〈unit〉』：返回 (数值, 行号, 行文本)。"""
    rx = re.compile(r"(\d+)\s*" + unit)
    hits: list[tuple[int, int, str]] = []
    for i in ctx.body_indices:
        if ctx.kinds[i] == "heading":
            continue
        for m in rx.finditer(ctx.lines[i]):
            hits.append((int(m.group(1)), i + 1, ctx.lines[i]))
    return hits


def _lines_text(ls: list[int]) -> str:
    return "L" + " L".join(map(str, ls[:6])) + ("…" if len(ls) > 6 else "")


def _scoped_hits(ctx: Ctx, exclude: tuple[int, int], keywords: tuple[str, ...], unit: str, with_or: bool) -> list[tuple[tuple[int, int], int]]:
    """exclude=[start,end) 之外的正文行里，数字前 8 字内含 keywords 任一者的『数字+unit』：返回 ([lo,hi], 行号)。"""
    hits: list[tuple[tuple[int, int], int]] = []
    for i in ctx.body_indices:
        if ctx.kinds[i] == "heading" or exclude[0] <= i < exclude[1]:
            continue
        for sent in split_sentences(ctx.lines[i]):
            for v, pos in quant_ranges(sent, unit, with_or):
                if any(k in sent[max(0, pos - 8):pos] for k in keywords):
                    hits.append((v, i + 1))
    return hits


def check_c11(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for unit, name in (("套", "原型套数"), ("份", "报告份数")):
        hits = _quant_hits(ctx, unit)
        if not hits:
            out.append(Finding("C11", "I", None, f"{name}：正文未出现『N {unit}』"))
            continue
        by_val: dict[int, list[int]] = {}
        for v, l, _ in hits:
            by_val.setdefault(v, []).append(l)
        if len(by_val) > 1:
            desc = "、".join(f"{v} {unit}×{len(ls)}（{_lines_text(ls)}）" for v, ls in sorted(by_val.items()))
            out.append(Finding("C11", "W", None, f"{name}出现 {len(by_val)} 种取值：{desc}；若为『合计 N {unit} / 每项 1 {unit}』属正当，否则统一口径（原则 7）"))
        else:
            out.append(Finding("C11", "I", None, f"{name}：{next(iter(by_val))} {unit}（{len(hits)} 处）"))

    hits = _quant_hits(ctx, "篇")
    sections: list[tuple[str, str, int, list[tuple[int, int, str]]]] = []
    heads: dict[str, int] = {}
    # 摘要不列成果数量（原则 7），不参与对账；误列由 C28 报 E
    for name in ("研究目标", "成果", "周期"):      # 年度计划与预期结果的产出求和由 C23 负责（带区间处理），这里不重复
        rng = ctx.section(name)
        if rng is None:
            continue
        sec = [(v, l, t) for v, l, t in hits if rng[0] <= l - 1 < rng[1]]
        if not sec:
            continue
        total_vals = [v for v, _, t in sec if TOTAL_MARK.search(t)]
        if total_vals:
            head, mode = total_vals[0], "合计行"
        elif len({v for v, _, _ in sec}) == 1:
            head, mode = sec[0][0], "单一取值"
        else:
            head, mode = sum(v for v, _, _ in sec), "分项之和"
        heads[name] = head
        sections.append((name, mode, head, sec))
    if not sections:
        out.append(Finding("C11", "I", None, "论文篇数：正文未出现『N 篇』"))
    else:
        desc = "；".join(f"{name} {head} 篇（{mode}，{_lines_text([l for _, l, _ in sec])}）" for name, mode, head, sec in sections)
        out.append(Finding("C11", "I", None, f"论文篇数：{desc}"))
        if len(set(heads.values())) > 1:
            out.append(Finding("C11", "E", None, f"论文篇数口径不一致（原则 7 口径唯一）：{desc}"))
    for name, mode, head, sec in sections:
        if name == "成果" and mode == "合计行":
            items = [v for v, _, t in sec if not TOTAL_MARK.search(t) and v != head]
            if len(items) >= 2 and sum(items) != head:
                out.append(Finding("C11", "W", None, f"成果节分项论文篇数之和 {'+'.join(map(str, items))}={sum(items)}，与合计 {head} 篇不一致"))
    # 新增四类：年度计划块内的分项数字由 C23 求和核对，这里只比块外口径
    plan = ctx.block(PLAN_KEYS)
    for name, keys, unit, with_or in EXTRA_QUANTS:
        hits = _scoped_hits(ctx, plan or (0, 0), keys, unit, with_or)
        if not hits:
            out.append(Finding("C11", "I", None, f"{name}：年度计划块外正文未出现『N {unit}』"))
            continue
        by_val: dict[tuple[int, int], list[int]] = {}
        for v, l in hits:
            by_val.setdefault(v, []).append(l)
        if len(by_val) > 1:
            desc = "、".join(f"{rng_str(v)} {unit}×{len(ls)}（{_lines_text(ls)}）" for v, ls in sorted(by_val.items()))
            out.append(Finding("C11", "W", None, f"{name}出现 {len(by_val)} 种取值：{desc}；若为『合计 N / 分项』属正当，否则统一口径（原则 7）"))
        else:
            out.append(Finding("C11", "I", None, f"{name}：{rng_str(next(iter(by_val)))} {unit}（{len(hits)} 处）"))
    return out


# ---------------------------------------------------------------- C12 分类命名一致
CLASS_RE = re.compile(
    r"按(?P<dim>[^，。：,]{2,60})[，,]?\s*(?P<mid>[^，。：,]{0,20}?)"
    r"(?P<verb>分为|划分为|分成|形成)(?P<n>[一二三四五六七八九十0-9]{1,3})(?P<cls>类|条|个|种|项)")
LAYER_WORDS = ("层", "模块", "环节", "方面", "阶段", "层级")
METHOD_WORDS = ("方法", "机制", "路线", "策略")
# 排除『分类方法/子类方法』这类词内误报
LAYER_BAD = re.compile(r"(?<![分小子])类方法|(?<!分)种方法|(?<!分)条技术路线|(?<!分)类技术路线|(?<!分)类路线|(?<!分)条路线")
METHOD_BAD = re.compile(r"个层次|个层级|个层(?!次|级)|个模块")


def check_c12(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    sents: list[tuple[int, re.Match]] = []
    for i in ctx.body_indices:
        if ctx.in_code[i]:
            continue
        for m in CLASS_RE.finditer(ctx.lines[i]):
            sents.append((i + 1, m))
    if not sents:
        return [Finding("C12", "W", None, "未检出显式分类句『按〈分类维度〉分为 N 类：〈A〉、〈B〉…』（验证点 3：分类标准必须显式成句）")]
    for line_no, m in sents:
        dim = m.group("dim")
        layer_hits = [w for w in LAYER_WORDS if w in dim]
        method_hits = [w for w in METHOD_WORDS if w in dim]
        if layer_hits:
            kind, bad_rx, fix = "按模块/层次分类", LAYER_BAD, "N 个层次/N 个方面/N 类研究"
        elif method_hits:
            kind, bad_rx, fix = "按方法/路线分类", METHOD_BAD, "N 类方法/N 条技术路线"
        else:
            kind, bad_rx, fix = "未识别分类性质", None, ""
        out.append(Finding("C12", "I", line_no,
                           f"分类句：维度『{clip(dim, 40)}』→ {kind}（命中：{'、'.join(layer_hits + method_hits) or '无'}）；"
                           f"量词『{m.group('cls')}』，数量『{m.group('n')}』"))
        if bad_rx is None:
            continue
        for i in ctx.body_indices:
            if i + 1 == line_no or ctx.kinds[i] == "heading":
                continue
            seen: set[str] = set()
            for h in bad_rx.finditer(ctx.lines[i]):
                if h.group(0) in seen:
                    continue
                seen.add(h.group(0))
                out.append(Finding("C12", "W", i + 1,
                                   f"{kind}时不得称『{h.group(0)}』，应改为『{fix}』（分类维度与量词一致，验证点 3）",
                                   snippets(ctx.lines[i], h.start())))
    return out


# ---------------------------------------------------------------- C13 研究内容时态
DONE_RE = re.compile(r"已实现|已完成|已搭建|已开发|已建成|已支持")
SENT_END = "。；！？"


def check_c13(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    rng = ctx.block(("研究内容",))   # 任意层级标题含“研究内容”的块（nsfc2026 下为 ### （二）研究内容）
    if rng is None:
        return [Finding("C13", "W", None, "未检出研究内容块")]
    for i in ctx.paras_in(*rng):
        line = ctx.lines[i]
        for m in DONE_RE.finditer(line):
            start = max([line.rfind(p, 0, m.start()) for p in SENT_END] + [-1]) + 1
            ends = [x for x in (line.find(p, m.end()) for p in SENT_END) if x != -1]
            sent = line[start: min(ends) if ends else len(line)]
            if re.search(r"研究基础|前期|已有", sent):
                out.append(Finding("C13", "W", i + 1, f"研究内容节出现完成时『{m.group(0)}』（句含『前期/已有/研究基础』，若为交代前期基础可放行，否则改为拟开展）", clip(sent)))
            else:
                out.append(Finding("C13", "E", i + 1, f"研究内容节用了完成时『{m.group(0)}』，时态须为拟开展（研究/建立/提出/揭示）；完成时只属于团队研究基础节", clip(sent)))
    return out


# ---------------------------------------------------------------- C14 风险措辞
NEG_RE = re.compile(r"失败|不收敛|失真|崩溃|不可用|无法达成|流产")
CONTROL_RE = re.compile(r"控制|化解|兜底|保底|降级|替代")
RISK_STMT_RE = re.compile(r"风险[：:]|风险在于|风险为")


def check_c14(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    rng = ctx.section("风险")
    if rng is None:
        if ctx.structure == "nsfc2026":
            return [Finding("C14", "I", None, "未检出『## 风险』节：NSFC 2026 三大块默认风险进系统表单（模板/指南含此栏目时必须写齐并改按内容检查）")]
        return [Finding("C14", "W", None, "未检出『## 风险』节（模板含此栏目时适用）")]
    paras = ctx.paras_in(*rng)
    text = "\n".join(ctx.lines[i] for i in paras)
    for i in paras:
        seen: set[str] = set()
        for m in NEG_RE.finditer(ctx.lines[i]):
            if m.group(0) in seen:
                continue
            seen.add(m.group(0))
            out.append(Finding("C14", "W", i + 1, f"风险后果措辞过于绝对『{m.group(0)}』，改为可识别可控制的过程描述并紧跟控制/兜底句（原则 10）",
                               snippets(ctx.lines[i], m.start())))
    if not re.search(r"总体可控|风险可控", text):
        out.append(Finding("C14", "W", None, "缺风险可控收束句（末句应收『…总体风险可控』）"))
    n_stmt = 0
    for i in paras:
        line = ctx.lines[i]
        for m in RISK_STMT_RE.finditer(line):
            n_stmt += 1
            if not CONTROL_RE.search(line[m.end():]):
                out.append(Finding("C14", "E", i + 1, f"风险无控制手段：『{clip(line[max(0, m.start() - 12):m.end() + 20])}』之后同段须紧跟控制手段（控制/化解/兜底/保底/降级/替代）"))
    if n_stmt == 0:
        out.append(Finding("C14", "W", None, "未检出『〈风险名〉风险：…』成对句；每类风险写成「风险：控制手段 + 兜底方案」"))
    return out


# ---------------------------------------------------------------- C15 周期段结构
CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def cn2int(s: str) -> int | None:
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "十" in s:
        a, b = s.split("十", 1)
        return (CN_DIGITS.get(a, 1) if a else 1) * 10 + (CN_DIGITS.get(b, 0) if b else 0)
    return CN_DIGITS.get(s)


STAGE_RE = re.compile(r"^(?:第[一二三四五六七八九十0-9]+阶段|阶段[一二三四五六七八九十0-9]+)")
DECL_RE = re.compile(r"(?:分为|划分(?:为)?)\s*([0-9一二三四五六七八九十]+)\s*个阶段")


def check_c15(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    rng = ctx.section("周期")
    if rng is None:
        if ctx.structure == "nsfc2026":
            return [Finding("C15", "I", None, "未检出『## 研究周期』节：NSFC 2026 三大块默认进度进系统表单（正文含此栏目时写法照旧检查）")]
        return [Finding("C15", "W", None, "未检出『## 研究周期』节")]
    paras = ctx.paras_in(*rng)
    if not paras:
        return [Finding("C15", "W", None, "研究周期节无正文段落")]
    first = ctx.lines[paras[0]]
    if "思路" not in first:
        out.append(Finding("C15", "W", paras[0] + 1, "研究周期缺总体研发思路总起段（要先讲整体思路，再『根据…分为以下 N 个阶段，其中第 1 阶段完成…，第 2 阶段完成…』）", clip(first)))
    if not re.search(r"分为|划分", first):
        out.append(Finding("C15", "W", paras[0] + 1, "研究周期总起段未写『划分为 N 个阶段』", clip(first)))
    if "阶段" not in first:
        out.append(Finding("C15", "W", paras[0] + 1, "研究周期总起段未提『阶段』", clip(first)))
    m = DECL_RE.search(first)
    declared = cn2int(m.group(1)) if m else None
    stage_paras = [i for i in paras if STAGE_RE.match(ctx.lines[i].lstrip(INDENT + " "))]
    out.append(Finding("C15", "I", None, f"阶段段落数 {len(stage_paras)}" + (f"（总起段声明 {declared} 个）" if declared is not None else "")))
    if not stage_paras:
        out.append(Finding("C15", "W", None, "无以『阶段X（N 个月）：』起句的阶段段落"))
    if declared is not None and declared != len(stage_paras):
        out.append(Finding("C15", "W", paras[0] + 1, f"总起段声明 {declared} 个阶段，实际阶段段落 {len(stage_paras)} 段"))
    return out


# ---------------------------------------------------------------- C16 研究目标结构
SPLIT_RE = re.compile(r"分为|包括|可分解为|划分为")
REL_RE = re.compile(r"衔接|支撑|基础|闭环|递进|依赖|贯穿|协同")


def check_c16(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    rng = ctx.section("研究目标")
    if rng is None:
        if ctx.structure != "nsfc2026":
            return [Finding("C16", "W", None, "未检出『## 研究目标』节")]
        # NSFC 2026 三大块：研究目标并入「研究内容」块，改查该块内的总目标句
        rng2 = ctx.section("研究内容")
        if rng2 is None:
            return [Finding("C16", "I", None, "未检出『## 研究目标』与『## 研究内容』节（nsfc2026 模式：目标句应在研究内容块内）")]
        paras2 = ctx.paras_in(*rng2)
        goal_idx = next((i for i in paras2 if SPLIT_RE.search(ctx.lines[i])), None)
        if goal_idx is None:
            return [Finding("C16", "W", paras2[0] + 1 if paras2 else None,
                            "研究内容块内未检出含『分为/划分为』的总目标句（三大块下总目标仍在研究内容块开头交代并拆分）",
                            clip(ctx.lines[paras2[0]]) if paras2 else "")]
        if not REL_RE.search(ctx.lines[goal_idx]):
            out.append(Finding("C16", "W", goal_idx + 1, "总目标未说明各方面之间的关系（衔接/支撑/基础/闭环/递进/依赖/贯穿/协同）", clip(ctx.lines[goal_idx])))
        out.append(Finding("C16", "I", None, "nsfc2026 模式：已在研究内容块检出总目标句（分目标逐条平行由人工核对）"))
        return out
    paras = ctx.paras_in(*rng)
    if not paras:
        return [Finding("C16", "W", None, "研究目标节无正文段落")]
    h_goal = ctx.subheading_after(*rng, "总目标")
    goal_idx = next((i for i in paras if h_goal is None or i > h_goal), paras[0])
    goal = ctx.lines[goal_idx]
    sm = SPLIT_RE.search(goal)
    if not sm:
        out.append(Finding("C16", "W", goal_idx + 1, "总目标未按分类写出『可分为 N 个方面』（通则 6 先总后分）", clip(goal)))
    if not REL_RE.search(goal):
        out.append(Finding("C16", "W", goal_idx + 1, "总目标未说明各分目标之间的关系（衔接/支撑/基础/闭环/递进/依赖/贯穿/协同）", clip(goal)))
    h_sub = ctx.subheading_after(*rng, "分目标")
    subs = [i for i in paras if i != goal_idx and ctx.lines[i].lstrip(INDENT + " ").startswith("针对")
            and (h_sub is None or i > h_sub)]
    n_items = 0
    if sm:
        # 枚举段：从『分为』起到第一个句读（。；，,）止，按『、』切分；『分为以下 N 个…』直接取 N
        tail = re.split(r"[。；，,]", goal[sm.end():])[0]
        tail = re.sub(r"^[\s：:为成]+", "", tail)
        nm = re.search(r"(?:以下|下列)?\s*([0-9一二三四五六七八九十]+)\s*个", tail)
        if nm and "、" not in tail:
            n_items = cn2int(nm.group(1)) or 0
        else:
            tail = re.sub(r"(?:[一二三四五六七八九十0-9]+个)?(?:分目标|子目标|方面|项|类|部分|目标)$", "", tail.strip())
            n_items = len([s for s in tail.split("、") if s.strip()])
    out.append(Finding("C16", "I", None, f"分目标段落数 {len(subs)}；总目标列项 {n_items}"))
    if not subs:
        out.append(Finding("C16", "W", None, "无以『　　针对…』起句的分目标段落（每条：针对〈不足 i〉，研究〈机制〉，建立〈可检查的产出〉）"))
    if sm and n_items != len(subs):
        out.append(Finding("C16", "W", goal_idx + 1, f"分目标段落数 {len(subs)} 与总目标列出的 {n_items} 项不一致（总说枚举须与分说逐条平行）"))
    return out


# ---------------------------------------------------------------- C17 术语一致
TERM_GROUPS = [("软件栈", "系统栈", "系统", "平台"), ("原型", "原型系统", "样机"),
               ("语义等价", "等价性", "等价"), ("论文", "文章")]
SPINE_LINE_RE = re.compile(r"^\s*[-*]?\s*主线一句话[：:]\s*(.+)$", re.M)   # 02-主线脉络.md 头部元信息行
MD_MARK_RE = re.compile(r"[*_`]+")
SPINE_MAX = 20                # 主线一句话（轴短语）字数上限：轴的压缩，不是题目复述
SPINE_SPLIT_RE = re.compile(r"\s*(?:→|->|—>|➔|⇒|到|、|，|,|；|;)\s*")
SPINE_WORD_MIN = 3            # 轴的每个内容词在正文非标题行的最少出现次数（现状导语、研究思路、技术路线、创新、可行性）
SPINE_VERBATIM_MAX = 1        # 整句逐字出现次数上限（整句最多在题目出现 1 次）


def spine_findings(ctx: Ctx) -> list[Finding]:
    """--spine：读主线一句话（轴短语），统计整句逐字复现与各内容词在正文的复现次数。"""
    path = ctx.spine_path
    phrase: str | None = None
    reason = f"{path} 不存在"
    if path.is_file():
        m = SPINE_LINE_RE.search(path.read_text(encoding="utf-8", errors="replace"))
        reason = f"{path.name} 无『主线一句话：』行"
        if m:
            phrase = re.sub(r"\s+", "", MD_MARK_RE.sub("", m.group(1)))
            if not phrase or phrase == "待定":   # spine.md：阶段 3 定轴前写「待定」
                phrase, reason = None, f"{path.name} 的主线一句话仍为『待定』"
    if phrase is None:
        return [Finding("C17", "I", None, f"未提供主线一句话，跳过（{reason}）")]
    body = [re.sub(r"\s+", "", ctx.lines[i]) for i in ctx.body_indices if ctx.kinds[i] != "heading"]
    n = sum(line.count(phrase) for line in body)
    words = [w for w in SPINE_SPLIT_RE.split(phrase) if len(w) >= 2 and w != "待定"]
    counts = {w: sum(line.count(w) for line in body) for w in words}
    out = [Finding("C17", "I", None, "主线（轴）内容词复现：" + "、".join(f"{w}×{c}" for w, c in counts.items())
                   + f"；整句逐字 {n} 处")]
    if len(phrase) > SPINE_MAX:
        out.append(Finding("C17", "W", None, f"主线一句话 {len(phrase)} 字且无递进连接，像是题目复述；改为轴短语（≤{SPINE_MAX} 字，"
                                             f"〈内容词1〉→〈内容词2〉→〈内容词3〉），同口径复现指轴的内容词在位，不是整句照抄"))
    if n > SPINE_VERBATIM_MAX:
        out.append(Finding("C17", "W", None, f"主线一句话整句逐字出现 {n} 处，超过 {SPINE_VERBATIM_MAX} 处；逐字粘贴是 AI 味，换语法形式让轴的内容词自然复现"))
    low = [w for w, c in counts.items() if c < SPINE_WORD_MIN]
    if low:
        out.append(Finding("C17", "I", None, f"轴内容词复现不足 {SPINE_WORD_MIN} 处：{'、'.join(low)}（现状导语、研究思路、技术路线、创新首条、可行性首条至少各一次）"))
    return out


def check_c17(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    text = "\n".join(ctx.lines[i] for i in ctx.body_indices if ctx.kinds[i] != "heading")
    for group in TERM_GROUPS:
        # 互斥计数：长词优先匹配，避免「等价」⊂「语义等价」这类子串重叠误报
        rx = re.compile("|".join(re.escape(t) for t in sorted(group, key=len, reverse=True)))
        counts: dict[str, int] = {}
        for m in rx.finditer(text):
            counts[m.group(0)] = counts.get(m.group(0), 0) + 1
        if len(counts) >= 2:
            desc = "、".join(f"{t}×{c}" for t, c in sorted(counts.items(), key=lambda kv: -kv[1]))
            out.append(Finding("C17", "W", None, f"术语组『{'/'.join(group)}』出现 {len(counts)} 个词并用：{desc} — 请校对员确认是否指同一概念（同一概念全文用词唯一，由人裁定）"))
    if ctx.spine_path is not None:
        out.extend(spine_findings(ctx))
    return out


# ---------------------------------------------------------------- C18 图片分辨率
def check_c18(ctx: Ctx) -> list[Finding]:
    pngs = [img for img in ctx.images if img.resolved is not None and img.resolved.suffix.lower() == ".png"]
    if not pngs:
        return []
    if not ctx.pil:
        return [Finding("C18", "I", None, "Pillow 不可用，跳过像素宽度检查")]
    from PIL import Image as PILImage

    out: list[Finding] = []
    for img in pngs:
        label = f"图 {img.number}" if img.number is not None else Path(img.path).name
        try:
            with PILImage.open(img.resolved) as im:
                w, h = im.size
        except Exception as exc:  # 图片损坏等
            out.append(Finding("C18", "E", img.line, f"无法打开图片 {img.path}：{type(exc).__name__}: {exc}"))
            continue
        if w < 1400:
            out.append(Finding("C18", "W", img.line, f"{label} 像素宽 {w}<1400，按版心 16cm 放置时有效 DPI 偏低（{w}×{h}）"))
        else:
            out.append(Finding("C18", "I", img.line, f"{label} 像素 {w}×{h}，版心 16cm 下约 {w / 16 * 2.54:.0f} DPI"))
    return out


# ---------------------------------------------------------------- C19 段落长度
PARA_LIMIT = 450
ABSTRACT_LIMIT = 400          # NSFC 2026 默认；--abstract-limit / ctx.abstract_limit 可覆盖（模板另有规定时）
SENT_LIMIT = 100              # 单句汉字上限（通则 9 长句）


def check_c19(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    abs_rng = ctx.section("摘要")
    for i in ctx.para_indices:
        n = cjk_count(ctx.lines[i])
        if abs_rng and abs_rng[0] <= i < abs_rng[1]:
            if n > ctx.abstract_limit:
                out.append(Finding("C19", "E", i + 1, f"摘要 {n} 字，超过 {ctx.abstract_limit} 字上限（T1 硬门禁，不能交付）", clip(ctx.lines[i])))
            continue
        if n > PARA_LIMIT:
            out.append(Finding("C19", "W", i + 1, f"段落 {n} 字，超过 {PARA_LIMIT} 字上限（写作规范单段 ≤400 字），拆分或压缩", clip(ctx.lines[i])))
    hits = [Finding("C19", "W", i + 1, f"单句 {n} 字，超过 {SENT_LIMIT} 字上限（通则 9 长句：单句不超过 {SENT_LIMIT} 字或 3 个分句），拆句", clip(s, 40))
            for i in ctx.body_indices if ctx.kinds[i] in ("para", "list")
            for s in split_sentences(ctx.lines[i]) if (n := cjk_count(s)) > SENT_LIMIT]
    out.extend(collapse("C19", hits))
    return out


# ---------------------------------------------------------------- C20 摘要位置
def check_c20(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    h2 = next(((idx, text) for idx, lvl, text in ctx.headings if lvl == 2), None)
    if h2 is None:
        out.append(Finding("C20", "E", None, "无二级标题；首个 ## 须为『## 摘要』（摘要单列，放在正文之前）"))
    elif not h2[1].startswith("摘要"):
        out.append(Finding("C20", "E", h2[0] + 1, f"首个二级标题须为『## 摘要』，实为『{clip(h2[1])}』（摘要单列，放在正文之前）"))
    first_idx = next((i for i, k in enumerate(ctx.kinds) if k not in ("blank", "quote")), None)
    if first_idx is None:
        out.append(Finding("C20", "E", None, "文件为空"))
    else:
        m = HEADING_RE.match(ctx.lines[first_idx])
        if not (m and len(m.group(1)) == 1 and m.group(2).strip()):
            out.append(Finding("C20", "E", first_idx + 1, "首行须为一级标题『# 〈项目名称〉』（第一个非空、非引言行）", clip(ctx.lines[first_idx])))
    titles = [idx for idx, lvl, _ in ctx.headings if lvl == 1]
    if len(titles) > 1:
        out.append(Finding("C20", "W", titles[1] + 1, f"出现 {len(titles)} 个一级标题，只保留文首项目名"))
    return out


# ---------------------------------------------------------------- C21 AI 味措辞
AI_FLAVOR_WORDS = ["多维度", "全方位", "全链条", "赋能", "新范式", "全新范式",
                   "颠覆性", "跨越式", "一站式", "深度融合", "引领性", "开创性",
                   "画像", "通常在", "值得一提"]  # 一侧/X 侧 由 AI_FLAVOR_PATTERNS 覆盖
# 「X 侧」（编译器侧/交叉侧/硬件侧…，排除侧面/侧重/侧翼）与「失效面②」式自造编号
AI_FLAVOR_PATTERNS = [re.compile(r"([一-鿿])侧(?!面|重|点|翼)"),
                      re.compile(r"面[①②③④⑤⑥⑦⑧⑨⑩]")]
AI_FLAVOR_RE = re.compile("|".join(map(re.escape, AI_FLAVOR_WORDS)))
# 「标题：冒号＋括号/引号」式小标题句法（AI 味排比特征），只统计标题与段首冒号句
COLON_TITLE_RE = re.compile(r"^(?:#{1,6}\s*)?[^：:，。；]{2,16}[：:]\s*[（(「『“]")


def check_c21(ctx: Ctx) -> list[Finding]:
    hits: list[Finding] = []
    dashes = 0
    colon_style = 0
    for i in ctx.body_indices:
        line = ctx.lines[i]
        spans = quoted_spans(line)
        for m in AI_FLAVOR_RE.finditer(line):
            if any(s <= m.start() < e for s, e in spans):
                continue  # 引号内（如政策原文/术语引用）放行
            hits.append(Finding("C21", "W", i + 1,
                                f"AI 味堆砌词『{clip(m.group(0))}』：确认非必要后删除，或换成具体机制/对象/数字表述（原则 15）",
                                snippets(line, m.start())))
        for pat in AI_FLAVOR_PATTERNS:
            for m in pat.finditer(line):
                if m.groups() and m.group(1) in ("单", "双"):
                    continue        # 单侧/双侧 为统计学术语，放行
                if any(s <= m.start() < e for s, e in spans):
                    continue
                hits.append(Finding("C21", "W", i + 1,
                                    f"AI 味词『{clip(m.group(0))}』：『X 侧』改『在 X 方面』，自造编号改直接说事实（原则 15）",
                                    snippets(line, m.start())))
                break
        dashes += line.count("——")
        if COLON_TITLE_RE.match(line.strip()):
            colon_style += 1
    out = collapse("C21", hits)
    if dashes > 3:
        out.append(Finding("C21", "W", None, f"破折号（——）全篇 {dashes} 处超过 3 处上限；技术陈述用具体机制收束，不靠破折号补语气"))
    if colon_style >= 2:
        out.append(Finding("C21", "W", None, f"『名词短语：冒号＋括号/引号』式小标题句法出现 {colon_style} 处：排比小标题句法是 AI 味特征，改写为连贯段落"))
    if not out:
        out = [Finding("C21", "I", None, "AI 味措辞：未命中")]
    return out


# ---------------------------------------------------------------- C22 对应链
CHAIN_HEADER = ["不足ID", "传统方法原理", "不足表述", "科学问题成分", "本文方法机制",
                "研究内容条目", "技术路线支撑", "成果条目", "承诺类别"]
CHAIN_HEADER_V2 = ["行ID", "左端类型", "线索或不足表述", "难点", "科学问题成分", "本文方法机制",
                   "研究内容条目", "方案或路线支撑", "目标或成果条目", "承诺类别", "前期基础支撑"]
LEFT_TYPES = {"T": "线索", "L": "不足"}
COMMIT_CATS = {"必交付主线", "审慎探索", "边界确认"}
# 「术语在正文可找到」检查的列（按表头选）：旧九列查后三列，新十一列查科学问题成分与新表头的对应三列
TERM_COLS = {tuple(CHAIN_HEADER): ("研究内容条目", "技术路线支撑", "成果条目"),
             tuple(CHAIN_HEADER_V2): ("科学问题成分", "研究内容条目", "方案或路线支撑", "目标或成果条目")}
TERM_RUN_RE = re.compile(r"[一-鿿A-Za-z0-9]+")


def longest_term(cell: str) -> str:
    """取单元格内最长的连续术语串（剥掉『1.1 』这类编号前缀后的机制名）。"""
    runs = TERM_RUN_RE.findall(cell)
    return max(runs, key=len) if runs else ""


def check_c22(ctx: Ctx) -> list[Finding]:
    csv_path = ctx.chain_path or (ctx.md_dir / "03-对应链.csv")
    if not csv_path.is_file():
        return [Finding("C22", "E", None,
                        f"未找到对应链 {csv_path}：阶段 3 应落盘 03-对应链.csv、5b 回填后四列（--chain 可指定路径）；确属豁免（如纯横向模板）用 --allow C22 放行并在质量自检说明")]
    try:
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    except OSError as exc:
        return [Finding("C22", "E", None, f"对应链读取失败：{exc}")]
    data = [r for r in rows if any(c.strip() for c in r)]
    if len(data) <= 1:
        return [Finding("C22", "E", None, "03-对应链.csv 只有表头（或为空）：应有不足条数那么多的行")]
    header = [c.strip() for c in data[0]]
    if header not in (CHAIN_HEADER, CHAIN_HEADER_V2):
        return [Finding("C22", "E", None,
                        f"对应链表头应为旧九列『{','.join(CHAIN_HEADER)}』或新十一列『{','.join(CHAIN_HEADER_V2)}』，实际为『{','.join(header)}』")]
    is_v2 = header == CHAIN_HEADER_V2
    compact = re.sub(r"\s+", "", "".join(ctx.lines[i] for i in ctx.body_indices))
    out: list[Finding] = []
    seen: set[str] = set()
    for k, raw in enumerate(data[1:], start=2):  # CSV 行号（含表头计）
        row = [c.strip() for c in raw]
        row += [""] * (len(header) - len(row))
        rid = row[0]
        id_label = f"『{header[0]}』" if is_v2 else header[0]   # 新表头首列名为『行ID』，加引号避免与『第 k 行』连读
        if not rid:
            out.append(Finding("C22", "E", None, f"对应链第 {k} 行{id_label}为空"))
            continue
        if rid in seen:
            dup = f"对应链『{rid}』重复（一行一条线索或不足）" if is_v2 else f"对应链{header[0]}『{rid}』重复（一行一条不足）"
            out.append(Finding("C22", "E", None, dup))
        seen.add(rid)
        for col, name in zip(row[1:], header[1:]):
            if not col:
                hint = "十一列均须填写，难点可填『无』" if is_v2 else "前五列阶段 3 填，后四列 5b 回填"
                out.append(Finding("C22", "E", None, f"对应链『{rid}』的「{name}」为空（{hint}）"))
        if is_v2 and row[1] and row[1] not in LEFT_TYPES:
            out.append(Finding("C22", "E", None, f"对应链『{rid}』左端类型『{row[1]}』不合法，应为 T（线索）或 L（不足）"))
        commit = row[header.index("承诺类别")]
        if commit and commit not in COMMIT_CATS:
            out.append(Finding("C22", "E", None, f"对应链『{rid}』承诺类别『{commit}』不合法，应为 必交付主线/审慎探索/边界确认"))
        for name in TERM_COLS[tuple(header)]:
            term = longest_term(row[header.index(name)])
            if term and term not in compact:
                out.append(Finding("C22", "E", None, f"对应链『{rid}』的「{name}」术语『{term}』未在正文出现，须与正文逐字一致"))
    # 同名同序（原则 2 的正文呈现方式，正文不写“对应”）：研究内容条目在“研究方案”块同名出现；
    # 各列术语在自己的块内按对应链行序先后出现。对应靠名称与顺序看出来，不靠标签。
    if is_v2:
        rows_norm = [[c.strip() for c in raw] for raw in data[1:]]
        row_ids = [r[0] for r in rows_norm]
        plan_rng = ctx.block(("研究方案",))
        plan_compact = re.sub(r"\s+", "", "\n".join(ctx.lines[i] for i in range(*plan_rng))) if plan_rng else ""
        for rid, row in zip(row_ids, rows_norm):
            term = longest_term(row[header.index("研究内容条目")])
            if len(term) >= 2 and term != "无" and plan_compact and term not in plan_compact:
                out.append(Finding("C22", "W", None, f"对应链『{rid}』的研究内容『{clip(term, 24)}』未在“研究方案”块以同名出现；方案小节标题直接用研究内容名称（同名同序）"))
        for col, keys in (("科学问题成分", ("关键科学问题",)), ("研究内容条目", ("主要研究内容",)),
                          ("方案或路线支撑", ("研究方案",)), ("目标或成果条目", ("预期研究结果",))):
            rng = ctx.block(keys)
            if not rng:
                continue
            seq: list[tuple[str, str, int]] = []
            seen_terms: set[str] = set()
            for rid, row in zip(row_ids, rows_norm):
                term = longest_term(row[header.index(col)])
                if len(term) < 2 or term == "无" or term in seen_terms:
                    continue          # 多条线索指向同一条内容时只看该术语第一次出现的位置
                seen_terms.add(term)
                pos = next((i for i in range(rng[0], rng[1]) if term in ctx.lines[i]), None)
                if pos is not None:
                    seq.append((rid, term, pos))
            flipped = [(seq[k][1], seq[k + 1][1]) for k in range(len(seq) - 1) if seq[k + 1][2] < seq[k][2]]
            if flipped:
                out.append(Finding("C22", "W", None, f"对应链「{col}」列的行序与正文出现顺序不一致（同名同序）："
                                                     f"{'；'.join(f'「{clip(a, 14)}」排在「{clip(b, 14)}」之后' for a, b in flipped[:3])}；调整正文顺序或对应链行序"))
    if not out:
        out = [Finding("C22", "I", None, f"对应链 {len(data) - 1} 行（不含表头），{'十一' if is_v2 else '九'}列校验全部通过"
                                          + ("，同名同序一致" if is_v2 else ""))]
    return out


# ---------------------------------------------------------------- C23 年度产出求和
# 产出类别：(名称, 定位关键词, 句内须全部含有的关键词, 句内须含任一的关键词, 量词)
OUTPUT_CATS = (("论文", ("论文",), ("论文", "篇"), (), "篇"),
               ("专利", ("专利",), ("专利", "项"), ("申请", "授权"), "项"),
               ("标准", ("标准",), ("标准", "项"), (), "项"),
               ("学生", ("研究生", "学生"), ("名",), ("研究生", "学生"), "名"))


def output_sentences(ctx: Ctx, rng: tuple[int, int] | None) -> dict[str, list[tuple[tuple[int, int], int, str]]]:
    """块内各类别的产出句 → ([lo,hi], 行号, 句文本)。每句每类只取一个数字短语：定位关键词之后的第一个（一句并列多项产出时
    『论文 6-8 篇，专利 2-3 项』各取各的），关键词之后没有则取全句第一个。"""
    found: dict[str, list[tuple[tuple[int, int], int, str]]] = {name: [] for name, *_ in OUTPUT_CATS}
    if rng is None:
        return found
    for i in range(*rng):
        if ctx.kinds[i] in ("heading", "code", "fence"):
            continue
        for sent in split_sentences(ctx.lines[i]):
            for name, anchors, all_of, any_of, unit in OUTPUT_CATS:
                phrases = quant_ranges(sent, unit)
                if not phrases or not all(k in sent for k in all_of) or (any_of and not any(k in sent for k in any_of)):
                    continue
                anchor = min((sent.find(k) for k in anchors if k in sent), default=-1)
                v = next((v for v, pos in phrases if pos > anchor), phrases[0][0])
                found[name].append((v, i + 1, sent.strip()))
    return found


def check_c23(ctx: Ctx) -> list[Finding]:
    plan = ctx.block(PLAN_KEYS)
    if plan is None:
        return [Finding("C23", "I", None, f"未检出年度计划块（标题含 {'/'.join(PLAN_KEYS)} 任一），跳过")]
    plan_sents = output_sentences(ctx, plan)
    if not any(plan_sents.values()):
        return [Finding("C23", "I", None, "年度计划块未检出分项产出，跳过")]
    exp_sents = output_sentences(ctx, ctx.block(EXPECT_KEYS))
    out: list[Finding] = []
    for name, _, _, _, unit in OUTPUT_CATS:
        if not plan_sents[name]:
            continue
        total = add_ranges([v for v, _, _ in plan_sents[name]])
        plan_loc = _lines_text([l for _, l, _ in plan_sents[name]])
        if not exp_sents[name]:
            out.append(Finding("C23", "I", None, f"{name}：年度计划各段之和 {rng_str(total)} {unit}，预期结果块未检出该类别，跳过（{plan_loc}）"))
            continue
        exp = exp_sents[name][0][0]
        note = ""
        if len({v for v, _, _ in exp_sents[name]}) > 1:
            note = f"；预期结果块出现多个取值（{'、'.join(rng_str(v) for v, _, _ in exp_sents[name])}），取第一个"
        where = f"（年度计划 {plan_loc}；预期结果 L{exp_sents[name][0][1]}）{note}"
        if total != exp:
            out.append(Finding("C23", "E", None, f"{name}口径不一致（原则 7）：年度计划各段之和为 {rng_str(total)}，预期结果为 {rng_str(exp)}{where}"))
        else:
            out.append(Finding("C23", "I", None, f"{name}：年度计划各段之和 {rng_str(total)} {unit}，与预期结果 {rng_str(exp)} {unit} 一致{where}"))
    return out


# ---------------------------------------------------------------- C24 研究基础块四小节
# nsfc2026 研究基础块须在位的小节：名称 → 满足任一元组即算在位（元组内关键词须全部出现）
BASIS_SUBS = (("可行性", (("可行性",),)), ("工作条件", (("工作条件",),)), ("正在承担", (("正在承担",),)),
              ("完成国家自然科学基金", (("完成国家自然科学基金",), ("完成", "基金"))))


def check_c24(ctx: Ctx) -> list[Finding]:
    if ctx.structure != "nsfc2026":
        return [Finding("C24", "I", None, "非 nsfc2026，跳过")]
    rng = ctx.block(("研究基础",))
    if rng is None:
        return [Finding("C24", "E", None, "未检出研究基础块（标题含『研究基础』）；nsfc2026 须含 可行性 / 工作条件 / 正在承担 / 完成国家自然科学基金 四小节")]
    compact = re.sub(r"\s+", "", "\n".join(ctx.lines[i] for i in range(*rng)))
    missing = [name for name, alts in BASIS_SUBS if not any(all(k in compact for k in alt) for alt in alts)]
    if missing:
        return [Finding("C24", "E", None, f"研究基础块缺小节：{'、'.join(missing)}（块内去空白后须出现该小节标题或其关键词）；"
                                          f"如确属豁免（例如模板模式下官方小节在模板 docx 内）用 --allow C24 并在质量自检说明")]
    return [Finding("C24", "I", None, "研究基础块四小节齐全：可行性 / 工作条件 / 正在承担 / 完成国家自然科学基金")]


# ---------------------------------------------------------------- C25 强调标记
MARK_RE = re.compile(r"\{\{[^{}]*\}\}")
LEGAL_MARKS = {"{{b}}": "b", "{{/b}}": "b", "{{u}}": "u", "{{/u}}": "u"}   # b=蓝色加粗 u=下划线
MARK_NAMES = {"b": "蓝色加粗", "u": "下划线"}
MARK_LIMITS = {"b": 0.10, "u": 0.08}       # 标记内汉字占正文汉字的比例上限
C25_BODY_KINDS = ("para", "list", "image")  # 正文口径：不含标题、图注、表格、代码块


def check_c25(ctx: Ctx) -> list[Finding]:
    errors: list[Finding] = []
    pairs = {"b": 0, "u": 0}
    inner_cjk = {"b": 0, "u": 0}
    body_cjk = 0
    seen_any = False
    for i, line in enumerate(ctx.lines):
        if ctx.in_code[i]:
            continue
        in_body = ctx.kinds[i] in C25_BODY_KINDS and not ctx.in_ref[i]
        if in_body:
            body_cjk += cjk_count(line)
        open_end = {"b": None, "u": None}   # 已开启标记的结束列；行首一律视为未开启
        for m in MARK_RE.finditer(line):
            seen_any = True
            mark = m.group(0)
            if mark not in LEGAL_MARKS:
                errors.append(Finding("C25", "E", i + 1, f"未知强调标记『{mark}』，合法标记只有 {{{{b}}}} {{{{/b}}}}（蓝色加粗）与 {{{{u}}}} {{{{/u}}}}（下划线）", clip(line)))
                continue
            kind = LEGAL_MARKS[mark]
            if mark.startswith("{{/"):
                if open_end[kind] is None:
                    errors.append(Finding("C25", "E", i + 1, f"强调标记 {mark} 未开启就关闭（每行从闭合状态起，先 {{{{{kind}}}}} 再 {{{{/{kind}}}}}）", clip(line)))
                    continue
                pairs[kind] += 1
                if in_body:
                    inner_cjk[kind] += cjk_count(line[open_end[kind]:m.start()])
                open_end[kind] = None
            elif open_end[kind] is not None:
                errors.append(Finding("C25", "E", i + 1, f"强调标记 {mark} 重复开启（上一个 {{{{{kind}}}}} 尚未闭合）", clip(line)))
            else:
                open_end[kind] = m.end()
        for kind in ("b", "u"):
            if open_end[kind] is not None:
                errors.append(Finding("C25", "E", i + 1, f"行末有未闭合的强调标记：{{{{{kind}}}}} 之后没有 {{{{/{kind}}}}}（标记不得跨行）", clip(line)))
    if not seen_any:
        return [Finding("C25", "I", None, "未使用强调标记")]
    out: list[Finding] = list(errors)
    for kind in ("b", "u"):
        if body_cjk and inner_cjk[kind] / body_cjk > MARK_LIMITS[kind]:
            out.append(Finding("C25", "W", None, f"{MARK_NAMES[kind]}内汉字 {inner_cjk[kind]} 字，占正文 {inner_cjk[kind] / body_cjk:.1%}，超过 {MARK_LIMITS[kind]:.0%} 上限；强调只留给关键结论"))
    out.append(Finding("C25", "I", None, f"蓝色加粗 {pairs['b']} 处，下划线 {pairs['u']} 处"))
    return out


# ---------------------------------------------------------------- C26 官方提纲标题与提示逐字保留
OUTLINE_HEADS = ("（一）立项依据", "（二）研究内容", "（三）研究基础", "（四）其他需要说明")
OUTLINE_HINTS = {"（一）立项依据": "（为什么要开展此项研究，研究的科学技术价值如何）",
                 "（二）研究内容": "（提纲不做限制，请按照研究工作的自身逻辑撰写。应提炼出特色与创新点、年度研究计划）"}
OUTLINE_NOTICE = "请勿删除或改动下述提纲标题及括号中的文字"
HALF2FULL = str.maketrans({"(": "（", ")": "）", ":": "：", ",": "，", ";": "；"})


def norm_outline(text: str) -> str:
    """提纲规范比较前的归一化：去全部空白，半角 ( ) : , ; 换全角。"""
    return re.sub(r"\s+", "", text).translate(HALF2FULL)


def check_c26(ctx: Ctx) -> list[Finding]:
    if ctx.structure != "nsfc2026":
        return [Finding("C26", "I", None, "非 nsfc2026，跳过")]
    out: list[Finding] = []
    for head in OUTLINE_HEADS:
        idx = next((idx for idx, _, text in ctx.headings if norm_outline(text).startswith(norm_outline(head))), None)
        if idx is None:
            out.append(Finding("C26", "E", None, f"缺官方一级标题『{head}』（标题去空白后须等于或以之为开头；官方提纲标题一个字不改）"))
            continue
        if head not in OUTLINE_HINTS:
            continue
        expect = OUTLINE_HINTS[head]
        j = idx + 1
        while j < len(ctx.lines) and not ctx.lines[j].strip():
            j += 1
        actual = norm_outline(ctx.lines[j]) if j < len(ctx.lines) else ""
        if not actual.startswith("（"):
            out.append(Finding("C26", "E", idx + 1, f"『{head}』标题后缺官方括号提示行，应为『{expect}』", clip(ctx.lines[j]) if j < len(ctx.lines) else ""))
        elif actual != norm_outline(expect):
            out.append(Finding("C26", "W", j + 1, f"『{head}』后的括号提示与官方不一致：期望『{expect}』，实际『{clip(ctx.lines[j].strip(), 70)}』", ctx.lines[j].strip()))
    if norm_outline(OUTLINE_NOTICE) not in norm_outline("\n".join(ctx.lines)):
        out.append(Finding("C26", "W", None, f"正文说明句缺失，模板模式下可忽略：全文未找到『{OUTLINE_NOTICE}』"))
    if not out:
        out = [Finding("C26", "I", None, "官方提纲四个一级标题、（一）（二）括号提示与正文说明句均逐字在位")]
    return out


# ---------------------------------------------------------------- C27 预算明细求和
BUDGET_KEYS = ("预算", "经费")
SUBJECT_RE = re.compile(r"^\s*(\d+(?:\.\d+)+)\s*[^\n]*?[：:]\s*(\d+(?:\.\d+)?)\s*万元")
# 规格原文为 ^[（(]…；段首缩进（C07）是体例，放行前导空白
DETAIL_RE = re.compile(r"^\s*[（(]\d+[)）].*=\s*(\d+(?:\.\d+)?)\s*万元")
BUDGET_TOTALS = ("直接费用合计", "设备费", "业务费", "劳务费")
DETAIL_TOL = 0.02     # 明细之和与科目值的容差（万元）
TOTAL_TOL = 0.005     # 合计与三项之和的容差（万元）


def check_c27(ctx: Ctx) -> list[Finding]:
    rng = ctx.block(BUDGET_KEYS)
    if rng is None:
        return [Finding("C27", "I", None, "未检出预算说明，跳过")]
    lines = [(i, ctx.lines[i]) for i in range(*rng)]
    out: list[Finding] = []
    # 明细求和：科目行之后、下一个科目行或标题之前的『（n）…= N 万元』行求和
    subjects = [(i, m) for i, line in lines if "=" not in line for m in [SUBJECT_RE.match(line)] if m]
    n_checked = 0
    for n, (i, m) in enumerate(subjects):
        stop = subjects[n + 1][0] if n + 1 < len(subjects) else rng[1]
        details = []
        for j in range(i + 1, stop):
            if ctx.kinds[j] == "heading":
                break
            d = DETAIL_RE.match(ctx.lines[j])
            if d:
                details.append(float(d.group(1)))
        if not details:
            continue
        n_checked += 1
        amount = float(m.group(2))
        detail_sum = round(sum(details), 4)
        if abs(detail_sum - amount) > DETAIL_TOL:
            out.append(Finding("C27", "W", i + 1, f"科目『{clip(ctx.lines[i].strip(), 30)}』的 {len(details)} 条明细之和为 {detail_sum:.2f} 万元，与科目值 {amount:.2f} 万元 相差 {abs(detail_sum - amount):.2f} 万元（> {DETAIL_TOL}）",
                               " + ".join(f"{d:g}" for d in details) + f" = {detail_sum:.2f}"))
    # 总表求和：关键词后紧跟的小数取值；四者齐全时校验 合计 ≈ 设备费 + 业务费 + 劳务费
    vals: dict[str, float] = {}
    for key in BUDGET_TOTALS:
        m = next((m for _, line in lines for m in [re.search(re.escape(key) + r"[^\d一-鿿]{0,12}?(\d+\.\d+)", line)] if m), None)
        if m:
            vals[key] = float(m.group(1))
    if len(vals) == len(BUDGET_TOTALS):
        part = round(vals["设备费"] + vals["业务费"] + vals["劳务费"], 4)
        if abs(part - vals["直接费用合计"]) > TOTAL_TOL:
            out.append(Finding("C27", "W", None, f"直接费用合计 {vals['直接费用合计']:.2f} 万元 ≠ 设备费 {vals['设备费']:.2f} + 业务费 {vals['业务费']:.2f} + 劳务费 {vals['劳务费']:.2f} = {part:.2f} 万元（容差 {TOTAL_TOL}）"))
    if not out:
        total_note = "；直接费用合计 = 设备费 + 业务费 + 劳务费，一致" if len(vals) == len(BUDGET_TOTALS) else ""
        out = [Finding("C27", "I", None, f"预算明细求和：{n_checked} 个带明细的科目全部一致{total_note}")]
    return out


# ---------------------------------------------------------------- C28 摘要三段式
ABS_OBJECT_RE = re.compile(r"(?:以.{0,80}为(?:研究)?对象|围绕.{0,120}主线|主线开展研究|研究对象是)")
ABS_LAYER_RE = re.compile(r"(?:机理层|方法层|规律层|研究内容\s*[123一二三]|第[一二三]个?研究内容|首先[^。；]{8,}；\s*然后|一是[^。；]{4,}[；。]\s*二是)")
ABS_RESULT_RE = re.compile(r"(?:预期发表|发表.{0,12}论文\s*[0-9一二三四五六七八九十]+\s*篇|论文\s*[0-9一二三四五六七八九十]+\s*篇"
                           r"|专利\s*[0-9一二三四五六七八九十]+\s*项|(?:硕士|博士|研究生)\s*[0-9一二三四五六七八九十]+\s*名"
                           r"|工具集\s*[0-9一二三四五六七八九十]+\s*套|报告\s*[0-9一二三四五六七八九十]+\s*份)")
ABS_CHAIN = (("聚焦", "聚焦"), ("利用", "利用"), ("结合", "结合"), ("构建|建立", "构建或建立"), ("在此基础上", "在此基础上"))
ABS_MEANING_RE = re.compile(r"(?:不仅|还将为|还会为|还能为|将为|还将)")


def check_c28(ctx: Ctx) -> list[Finding]:
    """摘要三段式（用户规定的固定写法，交付硬条件）：1 句背景与严重问题 → 聚焦/利用/结合/构建＋在此基础上
    → 1 到 2 句“不仅…还能为…”。E：研究对象或主线总述句、逐条列研究内容、罗列成果数量、句链要素缺失。"""
    rng = ctx.section("摘要")
    if rng is None:
        return [Finding("C28", "I", None, "无摘要节，跳过（C20 报位置）")]
    start, end = rng
    idxs = [i for i in range(start, end)
            if ctx.kinds[i] in ("para", "list") and not ctx.lines[i].lstrip().startswith("关键词")]
    if not idxs:
        return [Finding("C28", "I", None, "摘要节无正文行，跳过")]
    text = "\n".join(ctx.lines[i] for i in idxs)
    text = re.sub(r"\{\{/?[bu]\}\}", "", text)          # 强调标记
    text = re.sub(r"[*_`]", "", text)                    # markdown 行内标记
    out: list[Finding] = []
    m = ABS_OBJECT_RE.search(text)
    if m:
        out.append(Finding("C28", "E", idxs[0] + 1,
                           f"摘要出现研究对象或主线总述句『{clip(m.group(0), 30)}』；摘要不写“以…为研究对象”“围绕…主线”，第 2 部分直接从聚焦/利用/结合/构建写起"))
    m = ABS_LAYER_RE.search(text)
    if m:
        out.append(Finding("C28", "E", idxs[0] + 1,
                           f"摘要逐条列研究内容『{clip(m.group(0), 20)}』；压缩为“聚焦/利用/结合/构建”句链加“在此基础上”一句"))
    m = ABS_RESULT_RE.search(text)
    if m:
        out.append(Finding("C28", "E", idxs[0] + 1,
                           f"摘要罗列成果数量『{clip(m.group(0), 24)}』；成果数量只在预期研究结果、年度计划、研究基础对账"))
    missing = [label for pat, label in ABS_CHAIN if not re.search(pat, text)]
    if missing:
        out.append(Finding("C28", "E", idxs[0] + 1,
                           f"摘要句链缺要素：{'、'.join(missing)}；固定写法是“聚焦 xxx，利用 xxx，结合 xxx，构建 xxx。在此基础上，xxx。”"))
    sentences = [s.strip() for s in re.split(r"(?<=[。！？])", text) if s.strip()]
    last = sentences[-1] if sentences else ""
    if not ABS_MEANING_RE.search(text):
        out.append(Finding("C28", "E", idxs[0] + 1, "摘要未检出意义句（“研究成果不仅 xxx，还能为 xxx”），用 1 到 2 句收尾"))
    elif not ABS_MEANING_RE.search(last) or not re.search(r"意义|价值|为|有助于|支撑|服务|指导", last):
        out.append(Finding("C28", "E", idxs[-1] + 1,
                           f"摘要最后一句必须独立说明本研究的作用意义，当前末句为『{clip(last, 40)}』；不要在末尾再引入方法、实验或成果数量"))
    if not out:
        out = [Finding("C28", "I", None, "摘要三段式要素在位（无研究对象总述、无逐条研究内容、无成果数量；聚焦/利用/结合/构建/在此基础上/意义句齐）；句子功能由评审员复核")]
    return out


# ---------------------------------------------------------------- C29 数字与归纳
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|倍|EFLOPS|万吨|吨|亿个|亿|万个|万|项|台|个|名|份|小时|机时|篇|套|次|张|卡|节点)")
NUMERAL = r"(?:\d+|[二两三四五六七八九十]+|一[二三四五六七八九十]+)"   # 不收单独的“一”（一种/一个是不定冠词，不是计数）
CLASSIFIER = r"(?:类|个|条|项|种|级|重|方面|部分|大|组|层)"
PURE_STRUCT = r"(?:成果|方面|研究面|难点|层次|层级|目标|内容|结果|环节|维度|思路|阶段|风险|步骤|模块|部分)"
OBJECT_NOUN = r"(?:方法|工作|机制|方案|方向|因素|条件|情形|问题|基元|做法|技术|路线)"
GAP = r"[^，。；：、（）\n]"
# 结构预告句（范本 0 处，一律改写）：(a) 主语 + 动词 + 数量词；(b) 提示动词 + 数量词 + 结构名词；(c) 数量词 + 结构名词 + 组织类动词
ANNOUNCE_SUBJ_RE = re.compile(
    rf"(?:本项目|本课题|本申请|本研究|总目标|研究目标|研究内容|研究方案|预期结果|研究思路|技术路线|难点|风险)"
    rf"[^。；\n]{{0,16}}?(?:设|分为|分成|划分为|分解为|按|围绕|形成|提出|包括|包含|涵盖|组织|展开|归入|分述|推进)"
    rf"\s*{NUMERAL}\s*{CLASSIFIER}(?={GAP}{{0,8}}?{PURE_STRUCT}|[，。；：、（）\n]|$)")
ANNOUNCE_CUE_RE = re.compile(
    rf"(?:设|分为|分成|划分为|分解为|归入|分述|沿|给出|出现|包括|包含|涵盖)\s*{NUMERAL}\s*{CLASSIFIER}{GAP}{{0,14}}?(?:{PURE_STRUCT}|{OBJECT_NOUN})")
ANNOUNCE_POST_RE = re.compile(rf"{NUMERAL}\s*{CLASSIFIER}{GAP}{{0,8}}?{PURE_STRUCT}(?:组织|展开|推进|分述|开展|进行|形成|递进|如下)")
ANNOUNCE_INIT_RE = re.compile(rf"^\s*{NUMERAL}\s*{CLASSIFIER}{GAP}{{0,10}}?{PURE_STRUCT}")
SCAFFOLD_RE = re.compile(rf"{NUMERAL}\s*{CLASSIFIER}{GAP}{{0,6}}?(?:{PURE_STRUCT}|{OBJECT_NOUN})")
FORMULA_CUES = ("分为", "分成", "划分为")     # T3 旧公式的分类句（--style formula 启用时不报）
SCAFFOLD_DENSITY_MAX = 0.6   # 次/千字；范本人工计数约 0.2（exemplar-profile.md 措辞形状基线），超过范本 2 倍提示


def _text_lines(ctx: Ctx) -> list[int]:
    """正文文本行（段落与列表；不含标题、图表题、表格、官方提示行）。"""
    out = []
    for i in ctx.body_indices:
        if ctx.kinds[i] not in ("para", "list"):
            continue
        s = ctx.lines[i].strip()
        if s.startswith("（") and s.endswith("）"):
            continue
        out.append(i)
    return out


def _plain(line: str) -> str:
    """去掉强调与 markdown 行内标记、段首缩进。"""
    return re.sub(r"[*_`]", "", re.sub(r"\{\{/?[bu]\}\}", "", line)).strip()


def check_c29(ctx: Ctx) -> list[Finding]:
    """数字与归纳：研究意义数字上限（E）、结构预告句（E）、数字脚手架密度（W）。"""
    out: list[Finding] = []
    formula = ctx.style == "formula"
    rng = ctx.block(("研究意义",))
    if rng:
        idxs = [i for i in range(*rng) if ctx.kinds[i] in ("para", "list")]
        nums: list[str] = []
        for i in idxs:
            found = NUM_RE.findall(ctx.lines[i])
            nums.extend(found)
            if len(found) > 4:
                out.append(Finding("C29", "E", i + 1,
                                   f"研究意义单段数字 {len(found)} 个，超过 4 个上限；单段不超过 4 个、全节不超过 6 个，删掉不改变判断的数字",
                                   "、".join(found[:8])))
        if len(nums) > 6:
            out.append(Finding("C29", "E", idxs[0] + 1 if idxs else None,
                               f"研究意义数字 {len(nums)} 个，超过 6 个上限；第 1 段强数字 ≤4、全节 ≤6，只留成对或带后果的强数字",
                               "、".join(nums[:12])))
        # 研究意义里不用数字给论述搭架子：纯结构计数（N 类成果/N 个方面）E，对象计数（N 个因素）W
        pure, obj = [], []
        for i in idxs:
            line = _plain(ctx.lines[i])
            for m in SCAFFOLD_RE.finditer(line):
                head = re.match(rf"\s*{NUMERAL}\s*{CLASSIFIER}", m.group(0)).group(0)
                rest = m.group(0)[len(head):]
                (pure if re.fullmatch(rf"{GAP}{{0,6}}{PURE_STRUCT}", rest) else obj).append((i + 1, m.group(0)))
        if pure:
            out.append(Finding("C29", "E", pure[0][0], f"研究意义出现纯结构计数 {len(pure)} 处：{'、'.join(clip(t, 16) for _, t in pure[:5])}；范本 0 处，用内容名词叙述，不用数字搭架子"))
        if obj:
            out.append(Finding("C29", "W", obj[0][0], f"研究意义出现对象计数 {len(obj)} 处：{'、'.join(clip(t, 16) for _, t in obj[:5])}；数字只作名称后的同位语，不当主语"))

    lines = _text_lines(ctx)
    announce: list[Finding] = []
    for i in lines:
        raw = ctx.lines[i]
        line = _plain(raw)
        for m in ANNOUNCE_SUBJ_RE.finditer(line):
            if formula and any(c in m.group(0) for c in FORMULA_CUES):
                continue
            announce.append(Finding("C29", "E", i + 1, f"结构预告句『{clip(m.group(0), 30)}』；不写“设/分为/按/围绕 N 个…”，名称并列或直接分述", snippets(line, m.start())))
        for m in ANNOUNCE_CUE_RE.finditer(line):
            if formula and any(c in m.group(0) for c in FORMULA_CUES):
                continue
            announce.append(Finding("C29", "E", i + 1, f"结构预告句『{clip(m.group(0), 30)}』；用内容名词逐项描述，不先报数", snippets(line, m.start())))
        for m in ANNOUNCE_POST_RE.finditer(line):
            announce.append(Finding("C29", "E", i + 1, f"结构预告句『{clip(m.group(0), 30)}』；去掉计数，直接说各部分怎么衔接", snippets(line, m.start())))
        for sent in split_sentences(line):
            if ANNOUNCE_INIT_RE.match(sent) and not (formula and any(c in sent[:12] for c in FORMULA_CUES)):
                announce.append(Finding("C29", "E", i + 1, f"句首计数作主语『{clip(sent, 30)}』；改成以内容名称为主语的句子", clip(sent, 40)))
    if announce:
        out.append(Finding("C29", "E", None, f"结构预告句共 {len(announce)} 处（逐处列出）；范本 0 处，一律改写"))
        out.extend(announce)

    body_cjk = sum(cjk_count(ctx.lines[i]) for i in lines)
    scaffolds = sum(len(SCAFFOLD_RE.findall(_plain(ctx.lines[i]))) for i in lines)
    density = scaffolds / body_cjk * 1000 if body_cjk else 0.0
    if density > SCAFFOLD_DENSITY_MAX:
        out.append(Finding("C29", "W", None, f"数字脚手架密度 {density:.1f} 次/千字（{scaffolds} 处），超过 {SCAFFOLD_DENSITY_MAX}（范本约 0.2）；归纳句用名称并列，数字至多作名称后的同位语"))
    if not out:
        out = [Finding("C29", "I", None, f"数字与归纳：未命中（数字脚手架密度 {density:.1f} 次/千字）")]
    return out


# ---------------------------------------------------------------- C30 元话语与括号
META_CORR_RE = re.compile(r"对应(?:于)?\s*(?:研究内容|科学问题|研究难点|研究目标|研究成果|研究方案|章节)"
                          r"|与\s*(?:研究内容|科学问题|研究难点|研究目标|研究成果|研究方案).{0,8}对应"
                          r"|一一对应|一一映射|映射(?:到)?\s*(?:研究内容|科学问题|研究难点|研究目标|研究成果|章节)"
                          r"|据此承接|该问题对应|逐条对应|依次对应|（\s*对应[^）]*）")
META_XREF_RE = re.compile(r"见\s*\d\.\d\s*节|节相应研究面|相应研究面|如前所述|详见|下文将|见上文|见前文|前文所述|后文将|见\s*上文")
INTERNAL_ID_RE = re.compile(r"(?<![A-Za-z0-9])(?:RC|KSQ|KS)\s*\d{1,2}(?![0-9A-Za-z])"
                            r"|难点\s*[0-9一二三四五六七八九十]+\s*(?:的|：|:|与|和|，|。|；)"
                            r"|(?<![A-Za-z0-9])P\d{2}\s*p\d")
PAREN_UNITS = set("年月日万倍个次台套项篇名张卡时点秒米吨升版页条种类级档维层节点度分人次轮")
PAREN_DENSITY_MAX = 1.0     # 解释性括号 次/千字（范本人工计数约 0.5）
PAREN_PARA_MAX = 2
PAREN_LONG = 30
META_ADVICE = {
    "“对应/映射/承接”元话语": "对应关系只放 03-对应链.csv/方案对照表，正文靠同名同序的对象、机理、产出衔接",
    "交叉引用元话语": "正文不写“见 X 节/相应研究面/如前所述”，把要说的内容直接写在该写的地方",
    "内部编号泄漏": "资料库编号、线索编号、难点编号只用于内部文件，正文用研究内容与科学问题的名称",
}


def paren_kind(inner: str) -> str:
    """括号内容归类：引称 / 简称 / 缩写首现 / 编号 / 数值单位 为合法括号，其余为“解释”。"""
    s = inner.strip()
    if not s:
        return "空括号"
    if re.match(r"^(?:图|表|见|第|附录|注)", s) and len(s) <= 16:
        return "引称"
    if re.match(r"^(?:以下简称|简称|下称|又称|即)", s):
        return "简称"
    if re.fullmatch(r"[A-Z][A-Za-z0-9\-]{1,9}", s) or re.fullmatch(r"[A-Za-z][A-Za-z0-9\-]+ [一-鿿]{2,10}", s):
        return "缩写首现"
    if re.match(r"^(?:发明专利|实用新型|专利|软件著作权|软著|著作权|授权专利|标准号|DOI)", s):
        return "编号"
    if not re.search(r"[，。；：,;:]", s):
        if re.search(r"\d", s) and cjk_count(s) <= 8:
            return "数值单位"
        cjk = "".join(re.findall(r"[一-鿿]", s))
        if cjk and all(ch in PAREN_UNITS for ch in cjk):
            return "数值单位"
    return "解释"


def check_c30(ctx: Ctx) -> list[Finding]:
    """元话语与括号（原则 21）：元话语、交叉引用、内部编号逐处 E；解释性括号密度与段内数量 W。"""
    hits: dict[str, list[tuple[int, str]]] = {k: [] for k in META_ADVICE}
    explain: list[tuple[int, str]] = []
    for i in _text_lines(ctx):
        line = ctx.lines[i]
        for m in META_CORR_RE.finditer(line):
            hits["“对应/映射/承接”元话语"].append((i + 1, m.group(0)))
        for m in META_XREF_RE.finditer(line):
            hits["交叉引用元话语"].append((i + 1, m.group(0)))
        for m in INTERNAL_ID_RE.finditer(line):
            hits["内部编号泄漏"].append((i + 1, m.group(0)))
        for m in re.finditer(r"（([^（）]*)）", line):
            if paren_kind(m.group(1)) in ("解释", "空括号"):
                explain.append((i + 1, m.group(0)))
    out: list[Finding] = []
    for title, advice in META_ADVICE.items():
        if hits[title]:
            out.append(Finding("C30", "E", None, f"正文{title}共 {len(hits[title])} 处（逐处列出）；{advice}"))
            out.extend(Finding("C30", "E", l, f"{title}『{clip(t, 30)}』", snippets(ctx.lines[l - 1], 0, 40)) for l, t in hits[title])
    if explain:
        body_cjk = sum(cjk_count(ctx.lines[i]) for i in _text_lines(ctx))
        density = len(explain) / body_cjk * 1000 if body_cjk else 0.0
        out.append(Finding("C30", "W", explain[0][0],
                           f"解释性括号 {len(explain)} 处（{density:.1f} 次/千字，范本约 0.5）：{'、'.join(f'L{l}「{clip(t, 28)}」' for l, t in explain[:6])}；"
                           f"解释改成“其中…是…”“这里，xxx 是 xxx”或逗号分句，括号只留单位、缩写首现、图表引称、简短数值"))
        by_line: dict[int, int] = {}
        for l, _ in explain:
            by_line[l] = by_line.get(l, 0) + 1
        dense = [(l, n) for l, n in by_line.items() if n > PAREN_PARA_MAX]
        if dense:
            out.append(Finding("C30", "W", dense[0][0], f"{len(dense)} 段的解释性括号超过 {PAREN_PARA_MAX} 处：{'、'.join(f'L{l}×{n}' for l, n in dense[:6])}"))
        long_ones = [(l, t) for l, t in explain if len(t) - 2 >= PAREN_LONG]
        if long_ones:
            out.append(Finding("C30", "W", long_ones[0][0], f"单处 ≥{PAREN_LONG} 字的解释性长括号 {len(long_ones)} 处：L{long_ones[0][0]}「{clip(long_ones[0][1], 40)}」；改写成句子"))
    if not out:
        out = [Finding("C30", "I", None, "元话语与括号：未命中元话语、交叉引用、内部编号与解释性括号")]
    return out


# ---------------------------------------------------------------- C31 冒号与形状基线
LABEL_COLON_RE = re.compile(r"(?:本质是|本质在于|现状是|现状为|现状未明|意义在于|意义是|原因在于|关键在于|核心在于|重点在于"
                            r"|参照对象|相对谁|不同在哪|为什么重要|怎么验证|如何验证|验证或证伪|重要性|差异|对象与数据|基线与重复"
                            r"|参数梯度|手段与平台|平台为|输出为|偏离常规处|风险与应对|对应关系|对应为|关系如下|总目标是"
                            r"|研究思路|研究内容|研究方案|预期成果|创新点|可行性|难点)[：:]")
# 论断句或“按…组织”后接冒号引出展开：冒号总起（范本 0 处）
ASSERT_COLON_RE = re.compile(r"(?:是|在于|系)[^，。；：、]{4,}[：:]|(?:按|从|围绕|针对|沿)[^：:。；]{0,30}(?:组织|展开|分述|归纳|总结|推进)[：:]")
WRAPPER_RE = re.compile(r"围绕[^。；\n]{0,80}?这一?主线|围绕[^。；\n]{0,60}?主线开展")
BOLD_LABEL_RE = re.compile(r"\*\*[^*]{2,40}[：:]\*\*")
BOLD_LABEL_B_RE = re.compile(r"\{\{b\}\}[^{}]{2,40}[：:]\{\{/b\}\}")
LIST_INTRO_RE = re.compile(r"(?:如下所示|如下|下列|以下[^：:\n]{0,8}|开展相关研究)\s*[：:]\s*$")
PARA_COLON_RE = re.compile(r"^[^：:。；]{2,30}[：:]")
# 措辞形状基线（范本人工计数，次/千字，见 exemplar-profile.md）与提示线
BASELINE = {"冒号": 1.4, "解释性括号": 0.5, "数字脚手架": 0.2}
LIMITS = {"冒号": 3.0, "解释性括号": PAREN_DENSITY_MAX, "数字脚手架": SCAFFOLD_DENSITY_MAX}
PARA_COLON_MAX = 3


def check_c31(ctx: Ctx) -> list[Finding]:
    """冒号与形状基线：槽位标签冒号、论断句冒号、“围绕…这一主线”包装句逐处 E；冒号密度与段首冒号总起 W；输出与范本的密度对照。"""
    out: list[Finding] = []
    label_hits: list[tuple[int, str]] = []
    wrap_hits: list[tuple[int, str]] = []
    colons = 0
    para_colon: list[tuple[int, str]] = []
    explain_n = 0
    scaffold_n = 0
    lines = _text_lines(ctx)
    form_rng = ctx.block(("其他需要说明",))        # 表单式填写块：官方项名后带冒号，不计
    for i in lines:
        raw = ctx.lines[i]
        line = _plain(raw)
        if line.startswith("关键词") or line.startswith("【") or (form_rng and form_rng[0] <= i < form_rng[1]):
            continue
        if ctx.style != "formula":
            for m in LABEL_COLON_RE.finditer(line):
                label_hits.append((i + 1, m.group(0)))
        for m in ASSERT_COLON_RE.finditer(line):
            label_hits.append((i + 1, clip(m.group(0)[-12:], 12)))
        for m in WRAPPER_RE.finditer(line):
            wrap_hits.append((i + 1, m.group(0)))
        stripped = _plain(BOLD_LABEL_RE.sub("", BOLD_LABEL_B_RE.sub("", raw.strip())))
        if not LIST_INTRO_RE.search(stripped):
            colons += stripped.count("：") + len(re.findall(r"(?<![a-zA-Z]):", stripped))
        if PARA_COLON_RE.match(stripped) and not LIST_INTRO_RE.search(stripped):
            para_colon.append((i + 1, clip(stripped, 24)))
        explain_n += sum(1 for m in re.finditer(r"（([^（）]*)）", line) if paren_kind(m.group(1)) in ("解释", "空括号"))
        scaffold_n += len(SCAFFOLD_RE.findall(line))
    if label_hits:
        out.append(Finding("C31", "E", None, f"槽位标签与冒号总起共 {len(label_hits)} 处（逐处列出）；这些是规范里的槽位名或“论断句：”式总起，不是项目书的话。"
                                             f"把标签改成行文（“该问题的本质是：…”→“问题的核心在于…”；“参照对象：/差异：/重要性：/验证或证伪：”→一段连贯陈述；"
                                             "“研究思路按证据链组织：”→直接写首先做什么、然后做什么）"))
        out.extend(Finding("C31", "E", l, f"标签冒号/冒号总起『{t}』") for l, t in label_hits)
    if wrap_hits:
        out.append(Finding("C31", "E", None, f"“围绕…这一主线”包装句共 {len(wrap_hits)} 处；直接说研究什么，轴的内容词自然出现即可"))
        out.extend(Finding("C31", "E", l, f"包装句『{clip(t, 30)}』") for l, t in wrap_hits)
    body_cjk = sum(cjk_count(ctx.lines[i]) for i in lines)
    per_k = (lambda n: n / body_cjk * 1000 if body_cjk else 0.0)
    if per_k(colons) > LIMITS["冒号"]:
        out.append(Finding("C31", "W", None, f"冒号 {colons} 个（{per_k(colons):.1f} 次/千字），超过提示线 {LIMITS['冒号']}（范本约 {BASELINE['冒号']}）；冒号只用于加粗方案小标签后、引出表和问题清单、定义三处"))
    if len(para_colon) > PARA_COLON_MAX:
        out.append(Finding("C31", "W", para_colon[0][0], f"段首冒号总起 {len(para_colon)} 段，超过 {PARA_COLON_MAX}：{'、'.join(f'L{l}「{t}」' for l, t in para_colon[:4])}；总起句用句号收住，再展开"))
    out.append(Finding("C31", "I", None,
                       f"形状基线对照（次/千字，括号内为范本）：冒号 {per_k(colons):.1f}（{BASELINE['冒号']}）｜解释性括号 {per_k(explain_n):.1f}（{BASELINE['解释性括号']}）｜"
                       f"数字脚手架 {per_k(scaffold_n):.1f}（{BASELINE['数字脚手架']}）"))
    return out


# ---------------------------------------------------------------- C32 科学问题与研究体例
RESEARCH_VERBS = ("研究", "揭示", "阐明", "构建", "提出", "建立", "明确", "验证", "探索", "探究", "设计", "评估", "解析", "表征", "量化", "识别", "获取")
SCIENCE_QUESTION_WORDS = ("如何", "为何", "什么", "是否")
POLICY_META_RE = re.compile(r"国家任务级目标|指南任务\s*\d|不作.{0,10}(?:体量|规模|指标).{0,6}承诺|本项目提炼其背后")
SELF_COLLECT_RE = re.compile(r"(?:开源|公开).{0,20}(?:自采|自行采集)|自采.{0,20}补齐|补齐.{0,12}(?:节律|字段|变量|数据)")
LONG_MODIFIER_RE = re.compile(r"关键在于由[^。；]{6,}、可在[^。；]{10,}的[^。；]{0,8}(?:模型|方法|机制)")
ABSTRACT_AWAKWARD_RE = re.compile(r"亦有实测|根源是[^。；]{0,40}使[^。；]{0,30}前提失效")


def _strip_item_prefix(text: str) -> str:
    s = _plain(text)
    return re.sub(r"^(?:[-*+]\s+|(?:\d+(?:\.\d+)?|[一二三四五六七八九十]+)[.．、)]\s*|（(?:\d+|[一二三四五六七八九十]+)）\s*)", "", s).strip()


def _science_title(line: str) -> bool:
    s = line.strip()
    if re.fullmatch(r"(?:\*\*|\{\{b\}\}).+(?:\*\*|\{\{/b\}\})", s):
        return True
    plain = _strip_item_prefix(s)
    return bool(re.match(r"^(?:\d+(?:\.\d+)?|[一二三四五六七八九十]+)[.．、)]", plain)) and len(plain) <= 100 and "。" not in plain


def check_c32(ctx: Ctx) -> list[Finding]:
    out: list[Finding] = []
    for label, keys in (("研究思路", ("本项目的研究思路", "研究思路")),
                        ("关键科学问题", ("拟解决的关键科学问题", "关键科学问题"))):
        rng = ctx.block(keys)
        if not rng:
            continue
        idxs = [i for i in range(*rng) if ctx.kinds[i] in ("para", "list", "heading")]
        question_lines = [i for i in idxs if "？" in ctx.lines[i] or "?" in ctx.lines[i]]
        for i in question_lines:
            out.append(Finding("C32", "E", i + 1,
                               f"{label}出现问句；把“如何/什么/为何”改为“〈条件〉下〈对象〉的〈机制、联系或方法〉”陈述句",
                               clip(ctx.lines[i], 60)))
        if label == "关键科学问题":
            titles = [i for i in idxs if _science_title(ctx.lines[i])]
            for i in titles:
                title = _strip_item_prefix(ctx.lines[i])
                if any(w in title for w in SCIENCE_QUESTION_WORDS):
                    out.append(Finding("C32", "E", i + 1,
                                       f"科学问题名称含疑问词『{clip(title, 40)}』；统一改成名词性陈述，不与研究思路混用问句"))
            if not titles:
                out.append(Finding("C32", "W", None, "未识别出科学问题名称行；形式评审须核对 2–3 个名称均为同形陈述句"))

    goal_rng = ctx.block(("研究目标",))
    if goal_rng:
        for i in range(*goal_rng):
            if ctx.kinds[i] not in ("para", "list"):
                continue
            text = _strip_item_prefix(ctx.lines[i])
            if text and not text.startswith(RESEARCH_VERBS):
                out.append(Finding("C32", "E", i + 1,
                                   f"研究目标须去掉编号后以动词开头（研究/揭示/阐明/构建/提出/验证等），当前为『{clip(text, 36)}』"))

    scheme_rng = ctx.block(("研究方案",))
    if scheme_rng:
        for i in range(*scheme_rng):
            if ctx.kinds[i] not in ("para", "list"):
                continue
            raw = ctx.lines[i].strip()
            labels = re.findall(r"\*\*([^*]{2,50}?[：:])\*\*|\{\{b\}\}([^{}]{2,50}?[：:])\{\{/b\}\}", raw)
            for pair in labels:
                label = next((x for x in pair if x), "")
                text = _strip_item_prefix(label.rstrip("：:"))
                if text and not text.startswith(RESEARCH_VERBS):
                    out.append(Finding("C32", "E", i + 1,
                                       f"研究方案主题句/小标签须以动词开头，当前为『{clip(text, 30)}』；改为“研究…/设计…/验证…”"))

    for i in _text_lines(ctx):
        line = _plain(ctx.lines[i])
        m = POLICY_META_RE.search(line)
        if m:
            out.append(Finding("C32", "E", i + 1,
                               f"政策材料混入项目管理或自我辩解话语『{clip(m.group(0), 30)}』；删除“国家任务级目标/不作体量承诺”等表述，只保留与科学问题直接相关的事实证据"))
        if SELF_COLLECT_RE.search(line):
            out.append(Finding("C32", "W", i + 1,
                               "出现自采/补齐数据的通用句式；须有 03-论证底账.json 的字段缺口、采集必要性、对照校验和规模可行性记录"))
        if LONG_MODIFIER_RE.search(line):
            out.append(Finding("C32", "W", i + 1,
                               "“关键在于由…、可在…的模型/方法”多重修饰难读；先写需要建立什么，再分句解释输入、预测对象与使用时机"))
    abs_rng = ctx.section("摘要")
    if abs_rng:
        for i in range(*abs_rng):
            if ctx.kinds[i] in ("para", "list") and ABSTRACT_AWAKWARD_RE.search(_plain(ctx.lines[i])):
                out.append(Finding("C32", "W", i + 1,
                                   "摘要出现倒装或“根源—前提失效”行话连堆；改成可观察现象→发生原因→现有方法边界的自解释句，并做相邻领域读者复述测试"))
    if not out:
        out.append(Finding("C32", "I", None, "科学问题陈述式、目标动词开头、方案主题句与政策材料体例未命中异常"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_md.py", description="申请书 markdown 机械校验 C01–C32")
    ap.add_argument("md", help="申请书 markdown 文件")
    ap.add_argument("--figs-dir", default=None, help="图片相对路径的备选根目录（默认 md 所在目录）")
    ap.add_argument("--json", dest="json_out", default=None, help="把全部发现写到该 JSON 文件")
    ap.add_argument("--quiet", action="store_true", help="不打印通过的检查项与 I 级提示")
    ap.add_argument("--max-body", type=int, default=None, help="论证正文汉字上限，超出记 W")
    ap.add_argument("--allow", default="", help="逗号分隔的检查项，其错误不计入退出码（如 C03,C04,C18）")
    ap.add_argument("--chain", default=None, help="对应链 CSV 路径（默认 md 同目录的 03-对应链.csv）")
    ap.add_argument("--structure", choices=["legacy", "nsfc2026"], default="legacy",
                    help="legacy=兜底旧结构（默认）；nsfc2026=三大块（风险/周期/研究目标节缺席时 C14/C15/C16 降为提示，C16 改查研究内容块）")
    ap.add_argument("--abstract-limit", type=int, default=400, help="摘要汉字上限（默认 400 = NSFC 2026）")
    ap.add_argument("--style", choices=["formula"], default=None,
                    help="formula=启用 C12/C14/C15/C16 四项可选句式检查（默认不开：四项各只给一条 I 级提示，不跑原逻辑）")
    ap.add_argument("--spine", dest="spine", default=None,
                    help="主线脉络文件路径（如 02-主线脉络.md）：取『主线一句话：…』行（轴短语，如 A→B→C），统计整句逐字复现与各内容词在正文非标题行的出现次数（记在 C17）")
    args = ap.parse_args(argv)

    md_path = Path(args.md)
    if not md_path.is_file():
        print(f"[check] 结果: 无法读取 {md_path}", file=sys.stderr)
        return 2
    text = md_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    md_dir = md_path.resolve().parent
    figs_dir = Path(args.figs_dir).resolve() if args.figs_dir else md_dir
    try:
        import PIL  # noqa: F401
        pil = True
    except Exception:
        pil = False
    ctx = build_ctx(lines, md_dir, figs_dir, pil, args.max_body)
    ctx.chain_path = Path(args.chain).resolve() if args.chain else None
    ctx.structure = args.structure
    ctx.abstract_limit = args.abstract_limit
    ctx.style = args.style or ""
    ctx.spine_path = Path(args.spine).resolve() if args.spine else None

    findings: list[Finding] = []
    for code, _ in CHECKS:
        if code in STYLE_CHECKS and ctx.style != "formula":
            findings.append(Finding(code, "I", None, STYLE_HINT))
            continue
        func = globals()[f"check_{code.lower()}"]
        try:
            findings.extend(func(ctx))
        except Exception as exc:  # 单项异常不拖垮整轮校验
            findings.append(Finding(code, "E", None, f"检查项内部异常：{type(exc).__name__}: {exc}"))
    findings.sort(key=lambda f: (f.check, (f.line is None), f.line or 0))  # 无行号的汇总行排在组内末尾

    allowed = {a.strip().upper() for a in args.allow.split(",") if a.strip()}
    errors = [f for f in findings if f.level == "E"]
    blocking = [f for f in errors if f.check not in allowed]
    warnings = [f for f in findings if f.level == "W"]

    out = sys.stdout
    for code, title in CHECKS:
        items = [f for f in findings if f.check == code and not (args.quiet and f.level == "I")]
        if not items:
            if not args.quiet:
                out.write(f"[check] -- {code} {title}: 通过\n")
            continue
        out.write(f"[check] == {code} {title}\n")
        for f in items:
            if args.quiet and f.level == "I":
                continue
            loc = f"L{f.line}" if f.line is not None else "L-"
            out.write(f"[check] {f.level}{code[1:]} {loc}: {f.message}\n")
    out.write(f"[check] 结果: 错误 {len(errors)} / 警告 {len(warnings)} / 检查项 {len(CHECKS)}\n")
    if allowed and any(f.check in allowed for f in errors):
        out.write(f"[check] 注: {'/'.join(sorted(allowed))} 的错误按 --allow 不计入退出码\n")

    if args.json_out:
        report = {
            "file": str(md_path),
            "summary": {"errors": len(errors), "warnings": len(warnings), "info": len(findings) - len(errors) - len(warnings),
                        "checks": len(CHECKS), "blocking_errors": len(blocking), "allowed": sorted(allowed)},
            "word_count": ctx.word_count,
            "findings": [asdict(f) for f in findings],
        }
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())

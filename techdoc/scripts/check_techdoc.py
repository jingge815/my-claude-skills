#!/usr/bin/env python3
"""techdoc Markdown 确定性校验。

用法：
    python3 scripts/check_techdoc.py <文档绝对路径> [--project-root <项目根目录>]
                                     [--chinese-style] [--mermaid]

默认检查占位符、代码围栏、图表编号与引用、本地链接、文件路径与行号、空转套话、
文风红线（直角引号「」、破折号超 3 处、AI 味词、标题含括号冒号、正文冒号与全角括号密度）。
--chinese-style 增加两个全角空格缩进和条目行硬换行检查。
--mermaid 在系统存在 mmdc 时逐块渲染到临时 SVG；没有 mmdc 时警告并跳过。

退出码：0 表示无错误，1 表示存在错误，2 表示参数或输入无效。
脚本不判断目标对齐、事实充分性、证据适用性、示例是否真实执行或文字是否易懂。
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote


FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.．、)])\s+")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|(?:\s*:?-+:?\s*\|)+\s*$")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[^)]*)?\)")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[^)]*)?\)")
LINK_DEF_RE = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)")
REF_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\[([^\]]*)\]")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
CAPTION_RE = re.compile(r"^(图|表)\s*(\d+)[\s　]+(.+)$")
ALIGN_RE = re.compile(r"^<p\s+align=[\"']?center[\"']?>\s*(.*?)\s*</p>$", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"【[^】\n]+】")
REF_RE = re.compile(r"(图|表)\s*(\d+)")
PATH_REF_RE = re.compile(
    r"^(?P<path>(?:/|~/|\.{1,2}/)?(?:[\w.@+\-]+/)*[\w.@+\-]+/?)"
    r"(?::(?P<loc>.+))?$"
)
BANNED_PHRASES = ("下面我们来看", "下面我们来", "值得一提的是", "不难发现")
# 文风红线（T10）：AI 味词与标点纪律，与 SKILL.md「文风红线」对应
AI_FLAVOR_WORDS = ("口径", "画像", "缺口", "通常在")  # 一侧/X 侧 由 AI_SIDE_RE 覆盖，避免双报
AI_SIDE_RE = re.compile(r"([一-鿿])侧(?!面|重|点|翼)")      # 泛化「X 侧」（单侧/双侧放行）
AI_NUM_FACE_RE = re.compile(r"面[①②③④⑤⑥⑦⑧⑨⑩]")        # 「失效面②」式自造编号
HEADING_BAD_RE = re.compile(r"[（()）：:]")
KNOWN_FILENAMES = {"Makefile", "Dockerfile", "Jenkinsfile", "LICENSE", "CONTRIBUTING"}
CHECKABLE_SUFFIXES = {
    ".c", ".cc", ".cfg", ".conf", ".cpp", ".cs", ".css", ".csv", ".go", ".graphql",
    ".h", ".hpp", ".html", ".ini", ".java", ".js", ".json", ".jsx", ".kt", ".kts",
    ".lock", ".md", ".php", ".proto", ".py", ".rb", ".rs", ".scala", ".sh", ".sql",
    ".swift", ".toml", ".ts", ".tsx", ".txt", ".vue", ".xml", ".yaml", ".yml",
}


@dataclass(frozen=True)
class Finding:
    level: str
    check: str
    line: int | None
    message: str


@dataclass
class FenceBlock:
    start: int
    end: int | None
    language: str


@dataclass(frozen=True)
class Caption:
    kind: str
    number: int
    line: int
    title: str


class Report:
    def __init__(self) -> None:
        self.items: list[Finding] = []

    def error(self, check: str, line: int | None, message: str) -> None:
        self.items.append(Finding("E", check, line, message))

    def warning(self, check: str, line: int | None, message: str) -> None:
        self.items.append(Finding("W", check, line, message))

    @property
    def errors(self) -> int:
        return sum(item.level == "E" for item in self.items)

    @property
    def warnings(self) -> int:
        return sum(item.level == "W" for item in self.items)


class Document:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lines = path.read_text(encoding="utf-8").splitlines()
        self.in_code = [False] * len(self.lines)
        self.blocks: list[FenceBlock] = []
        self._parse_fences()

    def _parse_fences(self) -> None:
        start: int | None = None
        fence_char = ""
        fence_length = 0
        language = ""
        for i, line in enumerate(self.lines):
            if start is None:
                match = FENCE_OPEN_RE.match(line)
                if match:
                    fence = match.group(1)
                    start = i
                    fence_char = fence[0]
                    fence_length = len(fence)
                    info = match.group(2).strip()
                    language = info.split(maxsplit=1)[0].lower() if info else ""
                    self.in_code[i] = True
                continue
            self.in_code[i] = True
            if re.match(rf"^\s{{0,3}}{re.escape(fence_char)}{{{fence_length},}}\s*$", line):
                self.blocks.append(FenceBlock(start, i, language))
                start = None
        if start is not None:
            self.blocks.append(FenceBlock(start, None, language))

    def outside_code(self) -> list[int]:
        return [i for i, coded in enumerate(self.in_code) if not coded]



def clip(text: str, limit: int = 100) -> str:
    text = text.strip().replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def strip_inline_code(text: str) -> str:
    return INLINE_CODE_RE.sub("", text)


def caption_at(line: str) -> Caption | None:
    stripped = line.strip()
    aligned = ALIGN_RE.match(stripped)
    if aligned:
        stripped = aligned.group(1).strip()
    match = CAPTION_RE.match(stripped)
    if not match:
        return None
    return Caption(match.group(1), int(match.group(2)), 0, match.group(3).strip())


def check_placeholders_and_fences(doc: Document, report: Report) -> None:
    for i, line in enumerate(doc.lines):
        placeholders = PLACEHOLDER_RE.findall(line)
        if placeholders:
            report.error("T01", i + 1, f"存在未替换占位符：{clip('、'.join(placeholders))}")
    for block in doc.blocks:
        if block.end is None:
            report.error("T02", block.start + 1, "代码围栏未闭合")


def adjacent_caption(doc: Document, start: int, step: int, kind: str) -> Caption | None:
    i = start
    while 0 <= i < len(doc.lines) and not doc.lines[i].strip():
        i += step
    if not 0 <= i < len(doc.lines) or doc.in_code[i]:
        return None
    caption = caption_at(doc.lines[i])
    if caption and caption.kind == kind:
        return Caption(caption.kind, caption.number, i, caption.title)
    return None


def check_figures_and_tables(doc: Document, report: Report) -> None:
    definitions: list[Caption] = []
    used_caption_lines: set[int] = set()
    image_lines: set[int] = set()

    figure_starts: list[int] = []
    for block in doc.blocks:
        if block.end is not None and block.language == "mermaid":
            figure_starts.append(block.end)
    for i in doc.outside_code():
        if IMAGE_RE.search(doc.lines[i]):
            figure_starts.append(i)
            image_lines.add(i)

    for start in sorted(set(figure_starts)):
        caption = adjacent_caption(doc, start + 1, 1, "图")
        if caption is None:
            report.error("T03", start + 1, "图后缺少『图 N　题目』图题")
            continue
        definitions.append(caption)
        used_caption_lines.add(caption.line)

    table_starts: list[int] = []
    outside = set(doc.outside_code())
    for i in sorted(outside):
        if not TABLE_ROW_RE.match(doc.lines[i]):
            continue
        if i + 1 not in outside or not TABLE_SEPARATOR_RE.match(doc.lines[i + 1]):
            continue
        if i > 0 and TABLE_ROW_RE.match(doc.lines[i - 1]):
            continue
        table_starts.append(i)

    for start in table_starts:
        caption = adjacent_caption(doc, start - 1, -1, "表")
        if caption is None:
            report.error("T03", start + 1, "表格上方缺少『表 N　题目』表题")
            continue
        definitions.append(caption)
        used_caption_lines.add(caption.line)

    for i in doc.outside_code():
        caption = caption_at(doc.lines[i])
        if caption and i not in used_caption_lines:
            report.error("T03", i + 1, f"『{caption.kind} {caption.number}』题注未关联到对应图表")

    for kind in ("图", "表"):
        ordered = sorted((item for item in definitions if item.kind == kind), key=lambda item: item.line)
        numbers = [item.number for item in ordered]
        expected = list(range(1, len(numbers) + 1))
        if numbers != expected:
            report.error("T03", None, f"{kind}编号应按出现顺序连续编号：实际 {numbers}，应为 {expected}")

    references: list[tuple[str, int, int]] = []
    caption_lines = {i for i in doc.outside_code() if caption_at(doc.lines[i])}
    for i in doc.outside_code():
        if i in caption_lines or i in image_lines or HEADING_RE.match(doc.lines[i]):
            continue
        text = strip_inline_code(doc.lines[i])
        for match in REF_RE.finditer(text):
            references.append((match.group(1), int(match.group(2)), i))

    for definition in definitions:
        if not any(kind == definition.kind and number == definition.number and line < definition.line
                   for kind, number, line in references):
            report.error("T03", definition.line + 1,
                         f"{definition.kind} {definition.number} 之前没有正文引用，属于孤儿图表")

    defined = {(item.kind, item.number) for item in definitions}
    reported: set[tuple[str, int, int]] = set()
    for kind, number, line in references:
        key = (kind, number, line)
        if (kind, number) not in defined and key not in reported:
            report.error("T03", line + 1, f"正文引用了不存在的{kind} {number}")
            reported.add(key)


def local_target(raw_target: str) -> str | None:
    target = raw_target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    if not target or target.startswith(("#", "//")):
        return None
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
        return None
    target = unquote(target.split("#", 1)[0].split("?", 1)[0])
    return target or None


def normalize_link_label(text: str) -> str:
    return " ".join(text.split()).casefold()


def check_local_links(doc: Document, report: Report) -> None:
    definitions: dict[str, str] = {}
    for i in doc.outside_code():
        definition = LINK_DEF_RE.match(doc.lines[i])
        if definition:
            definitions[normalize_link_label(definition.group(1))] = definition.group(2)

    for i in doc.outside_code():
        targets = [match.group(1) for match in LINK_RE.finditer(doc.lines[i])]
        definition = LINK_DEF_RE.match(doc.lines[i])
        if definition:
            targets.append(definition.group(2))
        for raw_target in targets:
            target = local_target(raw_target)
            if target is None:
                continue
            path = Path(target).expanduser()
            resolved = path if path.is_absolute() else doc.path.parent / path
            if not resolved.exists():
                report.error("T04", i + 1, f"本地链接目标不存在：{target}")
        for match in REF_LINK_RE.finditer(doc.lines[i]):
            label = match.group(2) or match.group(1)
            if normalize_link_label(label) not in definitions:
                report.error("T04", i + 1, f"引用式链接未定义：[{label}]")


def source_candidate(text: str) -> tuple[str, str | None] | None:
    candidate = text.strip()
    if not candidate or "【" in candidate or "://" in candidate or any(ch.isspace() for ch in candidate):
        return None
    match = PATH_REF_RE.fullmatch(candidate)
    if not match:
        return None
    path = match.group("path")
    basename = Path(path).name
    if ("/" not in path and basename not in KNOWN_FILENAMES
            and Path(basename).suffix.lower() not in CHECKABLE_SUFFIXES):
        return None
    return path, match.group("loc")


def check_source_paths(doc: Document, project_root: Path, report: Report) -> None:
    for i in doc.outside_code():
        for match in INLINE_CODE_RE.finditer(doc.lines[i]):
            candidate = source_candidate(match.group(1))
            if candidate is None:
                continue
            raw_path, location = candidate
            path = Path(raw_path).expanduser()
            resolved = path if path.is_absolute() else project_root / path
            if not resolved.exists() and not path.is_absolute():
                alternate = doc.path.parent / path
                if alternate.exists():
                    resolved = alternate
            if not resolved.exists():
                report.error("T05", i + 1, f"文件路径不存在：{raw_path}")
                continue
            if location is None or not location[0].isdigit():
                continue
            if not resolved.is_file():
                report.error("T05", i + 1, f"行号引用目标不是文件：{raw_path}")
                continue
            if resolved.name.startswith(".env") or resolved.name in {"id_rsa", "id_ed25519"}:
                report.warning("T05", i + 1, f"敏感文件行号未自动读取，请人工核对：{raw_path}")
                continue
            if not re.fullmatch(r"\d+(?:-\d+)?", location):
                report.error("T05", i + 1, f"行号格式无效：{raw_path}:{location}")
                continue
            bounds = [int(value) for value in location.split("-", 1)]
            if any(value < 1 for value in bounds) or len(bounds) == 2 and bounds[0] > bounds[1]:
                report.error("T05", i + 1, f"行号范围无效：{raw_path}:{location}")
                continue
            try:
                count = len(resolved.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError as exc:
                report.warning("T05", i + 1, f"无法读取行号目标，请人工核对：{raw_path}（{exc}）")
                continue
            if bounds[-1] > count:
                report.error("T05", i + 1, f"行号超出文件范围：{raw_path}:{location}（共 {count} 行）")


def check_filler(doc: Document, report: Report) -> None:
    for i in doc.outside_code():
        text = strip_inline_code(doc.lines[i])
        for phrase in BANNED_PHRASES:
            if phrase in text:
                report.error("T06", i + 1, f"存在空转套话『{phrase}』")
                break


def is_record_line(line: str) -> bool:
    if line.startswith("　"):
        return False
    return bool(re.match(r"^(?:\*\*)?[\w .．_-]{1,20}(?:\*\*)?[：:]", line.strip()))


def check_chinese_style(doc: Document, report: Report) -> None:
    for i in doc.outside_code():
        line = doc.lines[i]
        stripped = line.strip()
        if not stripped:
            continue
        caption = caption_at(line)
        exempt = (
            HEADING_RE.match(line)
            or LIST_RE.match(line)
            or TABLE_ROW_RE.match(line)
            or stripped.startswith((">", "!", "<", "["))
            or caption
            or is_record_line(line)
        )
        if not exempt and not line.startswith("　　"):
            report.error("T07", i + 1, f"正文段落未以两个全角空格开头：{clip(stripped, 40)}")

        hard_break = (
            stripped.startswith(">") and bool(re.match(r"^>\s*[^：:\n]{1,20}[：:]", stripped))
        ) or bool(caption) or bool(LIST_RE.match(line)) or is_record_line(line)
        if hard_break and not line.endswith("  "):
            report.error("T08", i + 1, "条目或属性行末尾缺少两个空格的 Markdown 硬换行")


def check_style(doc: Document, report: Report) -> None:
    """T10 文风红线：直角引号、破折号上限、AI 味词、标题括号冒号、冒号与括号密度。"""
    dashes = 0
    prose = []
    for i in doc.outside_code():
        line = doc.lines[i]
        text = strip_inline_code(line)
        if "「" in text or "」" in text:
            report.error("T10", i + 1, "出现直角引号『「』/『」』，改用双引号或书名号")
        dashes += text.count("——")
        if HEADING_RE.match(line):
            marks = re.match(r"\s*(#+)", line)
            level = len(marks.group(1)) if marks else 0
            title = line.strip().lstrip("#").strip()
            if level >= 2 and HEADING_BAD_RE.search(title):
                report.error("T10", i + 1, f"标题含括号或冒号：{clip(title, 30)}")
            elif level == 1:
                if re.search(r"[（()）]", title):
                    report.error("T10", i + 1, f"文档主标题含括号：{clip(title, 30)}")
                elif title.count("：") > 1 or ("：" in title and title.index("：") > 7):
                    report.error("T10", i + 1, f"文档主标题冒号仅允许一个前置标签（如『技术文档：主题』）：{clip(title, 30)}")
        else:
            for word in AI_FLAVOR_WORDS:
                if word in text:
                    report.warning("T10", i + 1, f"AI 味词『{word}』：改用具体表述（在 X 方面/判据/特征等）")
                    break
            else:
                for side in AI_SIDE_RE.finditer(text):
                    if side.group(1) not in ("单", "双"):    # 单侧/双侧 为统计学术语，放行
                        report.warning("T10", i + 1, f"AI 味词『{side.group(0)}』：『X 侧』改『在 X 方面』")
                        break
                else:
                    face = AI_NUM_FACE_RE.search(text)
                    if face:
                        report.warning("T10", i + 1, f"AI 味词『{face.group(0)}』：自造编号改直接说事实")
            if line.startswith("　　"):
                prose.append(text)
    if dashes > 3:
        report.warning("T10", None, f"破折号——共 {dashes} 处超过 3 处上限，解释性内容改逗号后置")
    full = "".join(prose)
    han = len(re.findall(r"[一-鿿]", full))
    if han > 2000:
        colon = full.count("：")
        paren = full.count("（")
        if colon / han * 1000 > 4:
            report.warning("T10", None, f"正文冒号 {colon} 处（{colon / han * 1000:.1f}/千字）超过 4/千字，定义与列举之外少用")
        if paren / han * 1000 > 6:
            report.warning("T10", None, f"全角括号 {paren} 处（{paren / han * 1000:.1f}/千字）超过 6/千字，解释性内容改逗号后置")


def check_mermaid(doc: Document, report: Report) -> None:
    blocks = [block for block in doc.blocks if block.end is not None and block.language == "mermaid"]
    if not blocks:
        return
    executable = shutil.which("mmdc")
    if executable is None:
        report.warning("T09", None, f"有 {len(blocks)} 个 Mermaid 图，但未找到 mmdc，已跳过实际渲染检查")
        return
    with tempfile.TemporaryDirectory(prefix="techdoc-mermaid-") as temp_dir:
        temp = Path(temp_dir)
        for index, block in enumerate(blocks, 1):
            source = temp / f"diagram-{index}.mmd"
            output = temp / f"diagram-{index}.svg"
            source.write_text("\n".join(doc.lines[block.start + 1:block.end]) + "\n", encoding="utf-8")
            try:
                result = subprocess.run(
                    [executable, "-i", str(source), "-o", str(output)],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                report.error("T09", block.start + 1, f"Mermaid 渲染无法完成：{exc}")
                continue
            if result.returncode != 0:
                detail = clip(result.stderr or result.stdout or f"退出码 {result.returncode}", 240)
                report.error("T09", block.start + 1, f"Mermaid 渲染失败：{detail}")
            elif not output.is_file() or output.stat().st_size == 0:
                report.error("T09", block.start + 1, "Mermaid 渲染未生成有效 SVG")


def main() -> int:
    parser = argparse.ArgumentParser(description="techdoc Markdown 确定性校验")
    parser.add_argument("md", help="待检查的 Markdown 文档")
    parser.add_argument("--project-root", default=".", help="代码引用相对路径的根目录，默认当前目录")
    parser.add_argument("--chinese-style", action="store_true", help="检查全角缩进和条目行硬换行")
    parser.add_argument("--mermaid", action="store_true", help="使用可用的 mmdc 做实际 Mermaid 渲染检查")
    args = parser.parse_args()

    path = Path(args.md).expanduser().resolve()
    project_root = Path(args.project_root).expanduser().resolve()
    if not path.is_file():
        print(f"[check] 输入错误：文档不存在或不是文件：{path}", file=sys.stderr)
        return 2
    if not project_root.is_dir():
        print(f"[check] 输入错误：项目根目录不存在：{project_root}", file=sys.stderr)
        return 2

    try:
        doc = Document(path)
    except (OSError, UnicodeError) as exc:
        print(f"[check] 输入错误：无法读取文档：{exc}", file=sys.stderr)
        return 2

    report = Report()
    check_placeholders_and_fences(doc, report)
    check_figures_and_tables(doc, report)
    check_local_links(doc, report)
    check_source_paths(doc, project_root, report)
    check_filler(doc, report)
    check_style(doc, report)
    if args.chinese_style:
        check_chinese_style(doc, report)
    if args.mermaid:
        check_mermaid(doc, report)

    for item in report.items:
        location = f" L{item.line}" if item.line is not None else ""
        print(f"[check] {item.level}{item.check[1:]}{location}: {item.message}")
    print(f"[check] 结果：错误 {report.errors} / 警告 {report.warnings}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())

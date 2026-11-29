#!/usr/bin/env python3
"""build_docx.py — 把综述 md 终稿构建为投稿版式的 docx（writereviewpaper 阶段 8 用）。

用法：
  python3 build_docx.py <综述.md> --out <综述.docx>          # 构建
  python3 build_docx.py <综述.docx> --src <综述.md> --check  # 结构自检（构建后必跑）

依赖 python-docx（系统 python3 已装 1.2.0；无则 pip install python-docx）。
md 是单一事实源，docx 由本脚本从 md 生成，禁止两边各改一半。

md → docx 映射：
  首个 `# ` 行            文档主标题（黑体 16pt 加粗居中）
  `## `/`### `/`#### `    一/二/三级标题（黑体 14/12/10.5pt 加粗；编号原样保留）
  `![](path)`             居中插图（宽按版心 ≤16cm 等比缩放；行距自动，防止图被压成缝）
  紧随图的 `图N …` 行     图题（宋体 9pt 加粗居中）
  表格前 `表N …` 行       表题（宋体 9pt 加粗居中，表题在表上）
  `| … |` 行块            三线风格表格（首行加粗表头，Table Grid）
  参考文献区的 `[N] …`    无首行缩进、悬挂缩进、9pt
  其余正文段              宋体五号（中文）/Times New Roman（西文），首行缩进 2 字符，1.5 倍行距；
                          段首全角空格由缩进呈现（构建时剥除，不重复缩进）
  `**…**`                 加粗；行内 `…` 去标记

--check 自检项（任一失败退出 1）：主标题存在；内嵌图片数 = md 图片数；表格数 = md 表格数；
  段落数 ≥ md 非空行数的 90%；正文段首行缩进 > 0（抽查前 5 段）；图题/表题段居中；图片宽 ≤16cm。
退出码：0 成功；1 自检失败；2 构建/IO 错误；3 参数错误。
"""

from __future__ import annotations

import argparse
import os
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

CN_BODY, CN_HEAD, EN_FONT = "宋体", "黑体", "Times New Roman"
CAPTION_RE = re.compile(r"^(图|表)\s*\d+\s+\S")
IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
REF_HEAD_RE = re.compile(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", re.I)
REF_ITEM_RE = re.compile(r"^\s*[\[［]\d+[\]］]")


def set_run_font(run, cn=CN_BODY, size=10.5, bold=False, en=EN_FONT):
    run.font.name = en
    run.font.size = Pt(size)
    run.font.bold = bold
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = rPr.makeelement(qn("w:rFonts"), {})
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), cn)


def add_rich_text(p, text, cn=CN_BODY, size=10.5, base_bold=False):
    """处理 **加粗** 行内标记。"""
    for seg in re.split(r"(\*\*[^*]+\*\*)", text):
        if not seg:
            continue
        bold = base_bold
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            seg, bold = seg[2:-2], True
        run = p.add_run(seg)
        set_run_font(run, cn=cn, size=size, bold=bold)


def add_body_para(doc, text, indent=True, size=10.5, align=None, line15=True,
                  hang=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    if indent:
        pf.first_line_indent = Pt(size * 2)          # 首行缩进两字符
    if hang:
        pf.left_indent, pf.first_line_indent = Cm(0.74), Pt(-size * 2)  # 悬挂缩进
    if line15:
        pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    if align is not None:
        pf.alignment = align
    add_rich_text(p, text, size=size)
    return p


def add_caption(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_before, pf.space_after = Pt(3), Pt(6)
    add_rich_text(p, text, cn=CN_BODY, size=9, base_bold=True)
    return p


def add_heading(doc, text, level):
    size = {1: 14, 2: 12, 3: 10.5}.get(level, 10.5)
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before, pf.space_after = Pt(10 if level == 1 else 6), Pt(6 if level == 1 else 4)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    if level == 1:
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_rich_text(p, text, cn=CN_HEAD, size=size, base_bold=True)
    return p


def add_image(doc, path, base_dir):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE     # 自动行距，防图压成缝
    run = p.add_run()
    full = path if os.path.isabs(path) else os.path.join(base_dir, path)
    if not os.path.exists(full):
        print(f"[docx] WARN 图片不存在，跳过：{full}", file=sys.stderr)
        return p
    from PIL import Image as PILImage
    with PILImage.open(full) as im:
        w_px, h_px = im.size
    run.add_picture(full, width=Cm(15))               # 版心内，等比
    return p


def add_table(doc, rows):
    header = [c.strip() for c in rows[0].strip("|").split("|")]
    body = [[c.strip() for c in r.strip("|").split("|")] for r in rows[2:]]
    t = doc.add_table(rows=1 + len(body), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, cell_text in enumerate(header):
        cell = t.rows[0].cells[j]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_rich_text(cell.paragraphs[0], cell_text, size=9, base_bold=True)
    for i, row in enumerate(body, 1):
        for j in range(len(header)):
            txt = row[j] if j < len(row) else ""
            cell = t.rows[i].cells[j]
            add_rich_text(cell.paragraphs[0], txt, size=9)
    return t


def build(md_path: str, out_path: str) -> None:
    lines = open(md_path, encoding="utf-8").read().splitlines()
    base = os.path.dirname(os.path.abspath(md_path))
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = Cm(3.0)
        s.top_margin, s.bottom_margin = Cm(2.54), Cm(2.54)

    in_refs, i, n = False, 0, len(lines)
    main_title_done = False
    while i < n:
        line = lines[i].rstrip()
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                i += 1
            i += 1
            continue
        if REF_HEAD_RE.match(s):
            in_refs = True
            add_heading(doc, s.lstrip("#").strip(), 1)
            i += 1
            continue
        if s.startswith("#"):
            level = min(3, len(s) - len(s.lstrip("#")))
            text = s.lstrip("#").strip()
            if level == 1 and not main_title_done and i < 10:
                p = doc.add_paragraph()
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(12)
                add_rich_text(p, text, cn=CN_HEAD, size=16, base_bold=True)
                main_title_done = True
            else:
                add_heading(doc, text, level)
            i += 1
            continue
        if IMG_RE.search(s):
            for m in IMG_RE.finditer(s):
                add_image(doc, m.group(1), base)
            i += 1
            if i < n and CAPTION_RE.match(lines[i].strip()):
                add_caption(doc, lines[i].strip())
                i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            if len(rows) >= 2:
                add_table(doc, rows)
                doc.add_paragraph().paragraph_format.space_after = Pt(0)
            continue
        if in_refs and REF_ITEM_RE.match(s):
            add_body_para(doc, s, indent=False, size=9, line15=False, hang=True)
            i += 1
            continue
        if CAPTION_RE.match(s):                        # 孤立表题（表格前一行）
            add_caption(doc, s)
            i += 1
            continue
        if s.startswith(">"):
            add_body_para(doc, s.lstrip("> ").strip(), size=9, line15=False)
            i += 1
            continue
        ascii_n = sum(1 for ch in s if ord(ch) < 128 and ch.isalnum())
        is_en = ascii_n > len(s) * 0.6
        text = s.lstrip("　 ")                          # 剥全角缩进，由 docx 缩进呈现
        if is_en:
            p = add_body_para(doc, text)
            for r in p.runs:
                r.font.name = EN_FONT
        else:
            add_body_para(doc, text)
        i += 1

    doc.save(out_path)
    print(f"[docx] 构建完成：{out_path}")


def check(docx_path: str, md_path: str) -> int:
    fails = []
    doc = Document(docx_path)
    lines = [ln.strip() for ln in open(md_path, encoding="utf-8").read().splitlines()]
    md_imgs = sum(1 for ln in lines if IMG_RE.search(ln))
    md_tables = 0
    prev_pipe = False
    for ln in lines:
        cur = ln.startswith("|")
        if cur and not prev_pipe:
            md_tables += 1
        prev_pipe = cur
    md_nonempty = sum(1 for ln in lines if ln and not ln.startswith("|"))  # 表格行入表格不计段落

    if len(doc.inline_shapes) != md_imgs:
        fails.append(f"内嵌图片 {len(doc.inline_shapes)} != md 图片 {md_imgs}")
    if len(doc.tables) != md_tables:
        fails.append(f"表格 {len(doc.tables)} != md 表格 {md_tables}")
    if len(doc.paragraphs) < md_nonempty * 0.9:
        fails.append(f"段落数 {len(doc.paragraphs)} 过少（md 非空行 {md_nonempty}）")
    if not any(p.runs and p.runs[0].font.size and p.runs[0].font.size >= Pt(15)
               for p in doc.paragraphs[:5]):
        fails.append("未找到主标题（前 5 段内无大号字）")
    body = [p for p in doc.paragraphs
            if p.text and not p.text.startswith(("图", "表")) and p.runs
            and p.runs[0].font.size and p.runs[0].font.size <= Pt(11)]
    indented = sum(1 for p in body[:8]
                   if p.paragraph_format.first_line_indent
                   and p.paragraph_format.first_line_indent > Pt(0))
    if body and indented == 0:
        fails.append("正文段未见首行缩进")
    for p in doc.paragraphs:
        if CAPTION_RE.match(p.text.strip()) and p.paragraph_format.alignment \
                not in (WD_ALIGN_PARAGRAPH.CENTER, None):
            fails.append(f"图/表题未居中：{p.text[:20]}")
            break
    for shp in doc.inline_shapes:
        if shp.width > Cm(16):
            fails.append(f"图片超出版心：{shp.width.cm:.1f}cm")
            break
    if fails:
        for f in fails:
            print(f"[docx] CHECK FAIL: {f}", file=sys.stderr)
        return 1
    print(f"[docx] 自检通过：段落 {len(doc.paragraphs)} / 图 {len(doc.inline_shapes)} / "
          f"表 {len(doc.tables)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="综述 md → docx 构建/自检")
    ap.add_argument("path", help="构建模式给 md；--check 模式给 docx")
    ap.add_argument("--out", help="输出 docx 路径（构建模式）")
    ap.add_argument("--src", help="源 md 路径（--check 模式）")
    ap.add_argument("--check", action="store_true", help="自检模式")
    args = ap.parse_args()
    if args.check:
        if not args.src:
            ap.error("--check 需要 --src <md>")
            return 3
        return check(args.path, args.src)
    if not args.out:
        ap.error("构建模式需要 --out <docx>")
        return 3
    if not os.path.exists(args.path):
        print(f"[docx] 输入不存在：{args.path}", file=sys.stderr)
        return 2
    try:
        build(args.path, args.out)
    except Exception as e:  # noqa: BLE001
        print(f"[docx] 构建失败：{e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""build_docx.py — 把综述 md 终稿构建为投稿版式的 docx（writereviewpaper 阶段 8 用）。

用法：
  python3 build_docx.py <综述.md> --out <综述.docx>          # 构建
  python3 build_docx.py <综述.docx> --src <综述.md> --check  # 结构自检（构建后必跑）
  python3 build_docx.py <综述.md> --bib <综述.bib>            # 文献表导出 BibTeX（可单独用）

依赖 python-docx（系统 python3 已装 1.2.0；无则 pip install python-docx）。
md 是单一事实源，docx 由本脚本从 md 生成，禁止两边各改一半。

md → docx 映射：
  首个 `# ` 行            文档主标题（黑体 16pt 加粗居中）
  `## `/`### `/`#### `    一/二/三级标题（黑体 14/12/10.5pt 加粗；编号原样保留）
  `![](path)`             居中插图（宽按版心 ≤16cm 等比缩放；行距自动，防止图被压成缝）；
                          缺图、非 png/jpg、解析失败一律构建失败（退出 2），不降级跳过——
                          跳过会让 docx 静默少图，问题拖到交付后才暴露
  紧随图的 `图N …` 行     图题（宋体 9pt 加粗居中）
  表格前 `表N …` 行       表题（宋体 9pt 加粗居中，表题在表上）
  `| … |` 行块            三线风格表格（首行加粗表头，Table Grid）
  参考文献区的 `[N] …`    无首行缩进、悬挂缩进、9pt
  其余正文段              宋体五号（中文）/Times New Roman（西文），首行缩进 2 字符，1.5 倍行距；
                          段首全角空格由缩进呈现（构建时剥除，不重复缩进）
  `**…**`                 加粗；行内 `…` 去标记
  全部文本                构建时剥离「汉字/中文标点 ↔ 英文字母」边界的空格（英文单词间空格与
                          数字相关空格不动），docx 中不出现中英文字粘连空格

--check 自检项（任一失败退出 1）：主标题存在；内嵌图片数 = md 图片数；表格数 = md 表格数；
  段落数 ≥ md 非空行数的 90%；正文段首行缩进 > 0（抽查前 5 段）；图题/表题段居中；图片宽 ≤16cm；
  无零宽/零高图片；无中英文字间空格残留。
--bib 导出（启发式 GB/T 7714 → BibTeX，key 为 refN）：每条前附原文注释行，投稿前人工核对；
  题名/作者按 ". " 切分，[J]/[C]/[M]/[D]/[EB/OL] 映射 article/inproceedings/book/phdthesis/misc，
  卷(期):页码与年份尽力识别，识别不了的字段留空不编造。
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
CAPTION_RE = re.compile(r"^(图|表|Fig\.?|Table)\s*\d+\s+\S", re.I)
IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
REF_HEAD_RE = re.compile(r"^#{1,6}\s*(参考文献|references|bibliography)\s*$", re.I)
REF_ITEM_RE = re.compile(r"^\s*[\[［]\d+[\]］]")

# 中文与英文单词之间的空格剥离（用户要求）：只删「汉字/中文标点 ↔ 英文字母」边界的空格，
# 英文单词之间的空格、数字相关空格（图 1、3 张量、80 万）一律不动，结构性间隔不受影响。
_CJK_CLS = (r"一-鿿㐀-䶿、。，；：！？"
             r"“”‘’（）《》【】")
_CJK_SP_EN = re.compile(rf"(?<=[{_CJK_CLS}])[ \t]+(?=[A-Za-z(\[])")
_EN_SP_CJK = re.compile(rf"(?<=[A-Za-z)\]%])[ \t]+(?=[{_CJK_CLS}])")
IMG_EXT_OK = {".png", ".jpg", ".jpeg"}

# 行内标记（**加粗**、`代码`）夹在中英边界之间时，标记两侧的空格同样剥离；
# 英文之间的空格（word **bold**）不受影响。
_MD_EDGE = re.compile(
    rf"(?<=[{_CJK_CLS}])[ \t]+(?=[*_`]+\S)"          # 中文 空格 行内标记
    rf"|(?<=[*_`])[ \t]+(?=[{_CJK_CLS}])"               # 标记 空格 中文
    rf"|(?<=[A-Za-z)\]%])[ \t]+(?=[*_`]+[{_CJK_CLS}])"  # 英文 空格 标记+中文
)


def tight_ws(text: str) -> str:
    return _MD_EDGE.sub("", _EN_SP_CJK.sub("", _CJK_SP_EN.sub("", text)))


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
    """处理 **加粗** 行内标记；进入分段前先整体剥离中英文字间空格（防止标记切断边界漏剥）。"""
    text = tight_ws(text)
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
    # 缺图/坏图一律构建失败（不降级跳过）：跳过会让 docx 静默少图，问题拖到交付后才暴露
    if not os.path.exists(full):
        raise RuntimeError(f"图片不存在，docx 会缺图，请先修复 md 图片路径或补图：{full}")
    ext = os.path.splitext(full)[1].lower()
    if ext not in IMG_EXT_OK:
        raise RuntimeError(f"图片格式 {ext} 不受支持（仅 {'/'.join(sorted(IMG_EXT_OK))}），"
                           f"请转换后重试：{full}")
    from PIL import Image as PILImage
    try:
        with PILImage.open(full) as im:
            w_px, h_px = im.size
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"图片无法解析（怀疑损坏或 SVG/位图变体），请重导出 PNG：{full}（{e}）")
    run.add_picture(full, width=Cm(15))               # 版心内，等比
    try:                                              # 补 wp:inline 必需属性（缺 dist* 部分 Word/WPS 不渲染图）
        el = doc.inline_shapes[-1]._inline
        for k in ("distT", "distB", "distL", "distR"):
            el.set(k, "0")
    except Exception:
        pass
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
    raw = open(md_path, encoding="utf-8").read()
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)   # 剥离 HTML 注释（图规格等），防泄漏进正文
    lines = raw.splitlines()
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
            p = add_body_para(doc, s, indent=False, size=9, line15=False, hang=True)
            p.paragraph_format.space_after = Pt(4)    # 条目间空一行效果（对应 md 两回车规范）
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
    for shp in doc.inline_shapes:                      # 零尺寸图在 Word 里不可见
        if not shp.width or not shp.height or shp.width <= 0 or shp.height <= 0:
            fails.append("存在零宽/零高图片（Word 中不可见），请检查图片文件")
            break
    for p in doc.paragraphs:                           # 中英文字间空格残留（构建时应已剥离）
        if _CJK_SP_EN.search(p.text) or _EN_SP_CJK.search(p.text):
            fails.append(f"中英文字间空格未剥离：{p.text[:24]}")
            break
    for p in doc.paragraphs:                          # 注释/规格文字泄漏检测
        if any(k in p.text for k in ("<!--", "-->", "画什么", "术语来源", "引出句")):
            fails.append(f"正文泄漏注释/规格文字：{p.text[:24]}")
            break
    if fails:
        for f in fails:
            print(f"[docx] CHECK FAIL: {f}", file=sys.stderr)
        return 1
    print(f"[docx] 自检通过：段落 {len(doc.paragraphs)} / 图 {len(doc.inline_shapes)} / "
          f"表 {len(doc.tables)}")
    return 0


BIB_TYPE_RE = re.compile(r"\[(J|C|M|D|G|N|R|A|P|S|Z|EB|DB|CP)(?:/OL)?\]")
BIB_TYPE_MAP = {"J": "article", "C": "inproceedings", "M": "book", "D": "phdthesis"}
VENUE_KEY = {"article": "journal", "inproceedings": "booktitle", "book": "publisher"}


def collect_refs(lines: list[str]) -> list[tuple[int, str]]:
    """参考文献区条目收集：[N] 起始，续行并入，直到下一条目；遇后续标题（如附录）即止。"""
    refs, in_refs, cur = [], False, None
    for raw in lines:
        s = raw.strip()
        if not in_refs:
            if REF_HEAD_RE.match(s):
                in_refs = True
            continue
        if in_refs and s.startswith("#"):
            break                                    # 参考文献区结束（后随附录等，不吞进末条）
        m = re.match(r"^[\[［](\d+)[\]］]\s*(.*)", s)
        if m:
            if cur:
                refs.append(cur)
            cur = [int(m.group(1)), [m.group(2)]]
        elif cur is not None and s:
            cur[1].append(s)
    if cur:
        refs.append(cur)
    return [(n, " ".join(buf)) for n, buf in refs]


def _bib_authors(a: str) -> str:
    a = a.strip().rstrip(".").strip()
    has_others = bool(re.search(r"[,，]?\s*(等|et\s+al\.?)\s*\.?$", a))
    a = re.sub(r"[,，]?\s*(等|et\s+al\.?)\s*\.?$", "", a).strip()
    names = [n.strip() for n in re.split(r"[,，;；]", a) if n.strip()]
    out = " and ".join(names)
    if has_others:
        out += (" and " if out else "") + "others"
    return out


def export_bib(md_path: str, bib_path: str) -> int:
    refs = collect_refs(open(md_path, encoding="utf-8").read().splitlines())
    out = ["% 由 build_docx.py 从 md 文献表启发式转换（GB/T 7714 → BibTeX）；每条上方注释为原文，投稿前请人工核对。",
           "% key 为 refN，与正文 [N] 编号一致。"]
    for num, text in refs:
        m = BIB_TYPE_RE.search(text)
        if m:
            head, tail = text[:m.start()].strip(), text[m.end():].strip()
            etype = BIB_TYPE_MAP.get(m.group(1), "misc")
        else:
            parts = text.split(". ", 2)
            head = ". ".join(parts[:2])
            tail = parts[2] if len(parts) > 2 else ""
            etype = "misc"
        # GB/T 格式为「题名[C]. 出处, 年…」，摘掉类型标记后出处串以 ". " 开头，剥净
        tail = re.sub(r"^[\s.,，．:：]+", "", tail).strip()
        authors, _, title = head.partition(". ")
        year_m = re.search(r"(?:19|20)\d{2}", tail)
        year = year_m.group(0) if year_m else ""
        venue = tail[:year_m.start()].strip().rstrip(",，").strip() if year_m else \
            tail.split(":")[0].rstrip(".").strip()
        fields = []
        if authors:
            fields.append(f"author = {{{_bib_authors(authors).strip()}}}")
        if title:
            fields.append(f"title = {{{title.strip().rstrip('.')}}}")
        if venue:
            fields.append(f"{VENUE_KEY.get(etype, 'note')} = {{{venue}}}")
        if year:
            fields.append(f"year = {{{year}}}")
        vn = re.search(r"(\d+)\s*[\(（]\s*(\d+)?\s*[\)）]", tail)
        if vn:
            if vn.group(1):
                fields.append(f"volume = {{{vn.group(1)}}}")
            if vn.group(2):
                fields.append(f"number = {{{vn.group(2)}}}")
        pg = re.search(r"(\d+)\s*[-–—]\s*(\d+)\s*\.?$", tail)
        if pg:
            fields.append(f"pages = {{{pg.group(1)}--{pg.group(2)}}}")
        out.append(f"% 原文: [{num}] {text}")
        out.append(f"@{etype}{{ref{num},")
        out.extend(f"  {f}," for f in fields)
        out.append("}")
        out.append("")
    with open(bib_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    if not refs:
        print(f"[docx] WARN BibTeX 导出 0 条：{os.path.basename(md_path)} 未找到「参考文献」区或区下无 [N] 条目",
              file=sys.stderr)
    print(f"[docx] BibTeX 导出完成：{len(refs)} 条 → {bib_path}")
    return len(refs)


def main() -> int:
    ap = argparse.ArgumentParser(description="综述 md → docx 构建/自检")
    ap.add_argument("path", help="构建模式给 md；--check 模式给 docx")
    ap.add_argument("--out", help="输出 docx 路径（构建模式）")
    ap.add_argument("--src", help="源 md 路径（--check 模式）")
    ap.add_argument("--check", action="store_true", help="自检模式")
    ap.add_argument("--bib", help="文献表导出 BibTeX 路径（可与 --out 同用，也可单独用）")
    args = ap.parse_args()
    if args.check:
        if not args.src:
            ap.error("--check 需要 --src <md>")
            return 3
        return check(args.path, args.src)
    if not args.out and not args.bib:
        ap.error("构建模式需要 --out <docx>（或只做 --bib 导出）")
        return 3
    if not os.path.exists(args.path):
        print(f"[docx] 输入不存在：{args.path}", file=sys.stderr)
        return 2
    rc = 0
    if args.bib:
        try:
            export_bib(args.path, args.bib)
        except Exception as e:  # noqa: BLE001
            print(f"[docx] BibTeX 导出失败：{e}", file=sys.stderr)
            rc = 2
    if args.out and rc == 0:
        try:
            build(args.path, args.out)
        except Exception as e:  # noqa: BLE001
            print(f"[docx] 构建失败：{e}", file=sys.stderr)
            rc = 2
    return rc


if __name__ == "__main__":
    sys.exit(main())

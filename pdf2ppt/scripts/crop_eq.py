#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公式裁剪：把论文 PDF 里的独立行公式按 bbox 裁成高分辨率 PNG（方法页关键公式用）。

两步用法：
  1) 列块定位：python3 crop_eq.py 论文.pdf --page 5 --list
     打印该页每个文本块的 bbox（PDF 点，页面左上为原点）与文字预览；
     公式块常含 = ∑ ∏ 希腊字母或指数下标，行尾右侧多为编号 (N)。
  2) 按框裁剪：python3 crop_eq.py 论文.pdf --page 5 --bbox 72,495,520,528 \
                --out figs/eq3.png [--dpi 300] [--pad 3]
     bbox 右界尽量收到编号左侧——编号不进图，编号信息写进页面要点与旁白；
     裁完自动去掉近白边缘，并按图槽宽 7.15 in 折算有效 DPI 供选图参考。

产物在 PPT 里的用法见 references/figure-spec.md「公式图」一节：
作为 figure 对象嵌入（caption 写「摘自原文式(N)：一句话说它表达什么关系」，
ref 字段写 "Equation N"）；旁白按 references/narration-spec.md 的公式讲解模板讲。
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

import pymupdf

SLOT_W_IN = 7.15  # 模板图槽宽（英寸），与 figure-spec 第 2 节一致
EQ_HINT = re.compile(r"[=≈≤≥∑∏∫√±×]|\\frac|[α-ωΑ-Ω]")


def list_blocks(pdf: str, page_no: int) -> None:
    doc = pymupdf.open(pdf)
    if not 1 <= page_no <= doc.page_count:
        sys.exit(f"[crop_eq] 页码 {page_no} 超出范围（共 {doc.page_count} 页）")
    page = doc[page_no - 1]
    blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
    if not blocks:
        print(f"[crop_eq] 第 {page_no} 页没有可提取的文本块（扫描版？看 extract/pages/ 预览图）")
        return
    print(f"[crop_eq] 第 {page_no} 页共 {len(blocks)} 个文本块（bbox 单位: PDF 点，左上原点）")
    for b in sorted(blocks, key=lambda x: (round(x[1]), x[0])):
        x0, y0, x1, y1, text = b[0], b[1], b[2], b[3], b[4]
        preview = " ".join(text.split())[:64]
        mark = "  <-- 疑似公式" if EQ_HINT.search(text) else ""
        print(f"  {x0:6.1f},{y0:6.1f},{x1:6.1f},{y1:6.1f}  {preview}{mark}")
    print("\n选公式块的 bbox 裁剪；右界收到行尾编号 (N) 左侧，编号不进图。")


def crop(pdf: str, page_no: int, bbox, out: str, dpi: int, pad: float) -> None:
    try:
        from PIL import Image
    except ImportError:
        sys.exit("[crop_eq] 缺 Pillow，无法去白边（.venv 里已装，确认用对解释器）")
    doc = pymupdf.open(pdf)
    if not 1 <= page_no <= doc.page_count:
        sys.exit(f"[crop_eq] 页码 {page_no} 超出范围（共 {doc.page_count} 页）")
    page = doc[page_no - 1]
    rect = pymupdf.Rect(bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad) & page.rect
    pix = page.get_pixmap(dpi=dpi, clip=rect)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    # 去近白边：留 3 px 余量，别贴着笔画裁
    gray = img.convert("L").point(lambda v: 0 if v > 245 else 255)
    ink = gray.getbbox()
    if ink:
        img = img.crop((max(0, ink[0] - 3), max(0, ink[1] - 3),
                        min(img.width, ink[2] + 3), min(img.height, ink[3] + 3)))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    w_in = img.width / dpi
    dpi_eff = img.width / SLOT_W_IN
    print(f"[crop_eq] 已存 {out}：{img.width}x{img.height} px（{w_in:.2f} in @ {dpi} dpi）")
    print(f"          按图槽宽 {SLOT_W_IN} in 折算有效 DPI ≈ {dpi_eff:.0f}"
          f"（≥110 达标；嵌入时脚本还会按比例自适应并去白边）")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--page", type=int, required=True, help="页码，从 1 起")
    ap.add_argument("--list", action="store_true", help="列出该页文本块与 bbox")
    ap.add_argument("--bbox", help="裁剪框 x0,y0,x1,y1（PDF 点，配合 --out 使用）")
    ap.add_argument("--out", help="输出 PNG 路径，如 figs/eq3.png")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--pad", type=float, default=3.0, help="bbox 四周外扩（点）")
    args = ap.parse_args()
    if not Path(args.pdf).exists():
        sys.exit(f"[crop_eq] 找不到 {args.pdf}")
    if args.list:
        list_blocks(args.pdf, args.page)
        return
    if not (args.bbox and args.out):
        sys.exit("[crop_eq] 要么 --list，要么给 --bbox x0,y0,x1,y1 --out 输出路径")
    try:
        bbox = [float(v) for v in args.bbox.split(",")]
        if len(bbox) != 4 or bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
            raise ValueError
    except ValueError:
        sys.exit("[crop_eq] --bbox 格式：x0,y0,x1,y1（右>左、下>上）")
    crop(args.pdf, args.page, bbox, args.out, args.dpi, args.pad)


if __name__ == "__main__":
    main()

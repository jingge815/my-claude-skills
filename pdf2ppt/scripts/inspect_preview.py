"""预览图程序化版面检测（门禁3）：逐页量标题/正文/图/总结区的覆盖率。

用法: .venv/bin/python scripts/inspect_preview.py <preview目录> --content content.json

背景说明：预览是渲染结果，肉眼逐页看最可靠。本脚本只把「应有内容却几乎未渲染」
列为错误；墨迹少、单图偏小或有意留白只提醒核对可读性，不自动要求补图或增加要点。
错误(E)必须修复（改 content.json / figs 后重新生成再重跑）；警告(W)按
quality-gates.md 分中/低级处理。

依赖 preview_slides.py 先产出 preview/slide-NN.png。LibreOffice 渲染与 PowerPoint
有字体差异，只看覆盖与布局，不看字形。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image

SLIDE_W, SLIDE_H = 33.87, 19.05  # cm（16:9）
# 与区域背景中位亮度差超过该值算墨。标定依据：模板标题是深蓝横幅（亮度≈71）上的
# 更深色文字（≈39），对比度只有 Δ32——阈值取 30 才能检到标题；预览为 PNG 无压缩噪声，
# 30 不会误报（正文/图区对比度普遍 >60）。
INK_DELTA = 30
EMPTY_COVERAGE = 0.0001  # 仅拦截近乎无像素；单条短要点也是合法内容，不按密度扣分
W_FIG = 0.015            # 图区覆盖偏低，只提醒核对可读性（W）
FIG_BBOX_MIN = 0.30      # 单图实际占高偏低，只提醒核对可读性（W）

# 模板几何（cm），与 references/template-spec.md 第二节一致
REGIONS = {
    "text-left":  {"title": (1.13, 0.32, 26.9, 1.75), "body": (1.13, 4.6, 14.2, 16.8),
                   "fig": (14.58, 4.89, 32.74, 14.16), "summary": (2.78, 17.0, 33.3, 18.2)},
    "figure-left": {"title": (1.13, 0.32, 26.9, 1.75), "body": (20.2, 4.6, 32.5, 16.8),
                    "fig": (1.13, 4.89, 19.29, 14.16), "summary": (2.78, 17.0, 33.3, 18.2)},
    "status":     {"title": (1.13, 0.32, 26.9, 1.75), "body": (1.45, 2.31, 12.73, 18.60),
                   "fig_top": (13.13, 2.31, 32.5, 10.50), "fig_bottom": (13.13, 10.80, 32.5, 18.60)},
    "refs":       {"title": (1.13, 0.32, 26.9, 1.75), "body": (1.13, 4.13, 32.7, 16.5)},
    "cover":      {"title": (1.7, 3.1, 32.2, 9.8)},   # 封面无汇报人/单位三槽（已无条件移除），不再验 meta 区
    "closing":    {"takeaway": (4.7, 4.2, 29.1, 6.5), "thanks": (1.17, 11.1, 32.7, 13.1)},
}

errors: list[str] = []
warns: list[str] = []


def err(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def region_stats(im, box):
    """区域墨覆盖 = 与区域背景中位亮度差 > INK_DELTA 的像素占比；返回 (覆盖率, 墨行集合)。"""
    W, H = im.size
    sx, sy = W / SLIDE_W, H / SLIDE_H
    r = im.crop((int(box[0] * sx), int(box[1] * sy), int(box[2] * sx), int(box[3] * sy))).convert("L")
    w, h = r.size
    if w <= 0 or h <= 0:
        return 0.0, []
    px = list(r.get_flattened_data() if hasattr(r, "get_flattened_data") else r.getdata())
    px_sorted = sorted(px)
    bg = px_sorted[len(px) // 2]
    mask = [v for v in px if abs(v - bg) > INK_DELTA]
    ink_rows = set()
    for y in range(h):
        row = px[y * w:(y + 1) * w]
        if any(abs(v - bg) > INK_DELTA for v in row[::max(1, w // 64)]):
            ink_rows.add(y)
    return len(mask) / len(px), sorted(ink_rows)


def bbox_span(rows, h):
    """墨行集合的纵向跨度占比（图实际占了图槽多高）。"""
    if not rows:
        return 0.0
    return (rows[-1] - rows[0] + 1) / max(h, 1)


def page_figures(page):
    fig = page.get("figure")
    if fig is None or fig == "" or fig == "图/表":
        return 0
    return len(fig) if isinstance(fig, list) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("preview_dir")
    ap.add_argument("--content", required=True, help="content.json 路径")
    args = ap.parse_args()
    pdir = Path(args.preview_dir)
    content = json.loads(Path(args.content).read_text(encoding="utf-8"))
    pages = content.get("pages") or []

    pngs = sorted(pdir.glob("slide-*.png"), key=lambda p: int(re.search(r"(\d+)", p.stem).group(1)))
    if not pngs:
        print(f"[inspect] 错误: {pdir} 下没有 slide-NN.png，先跑 preview_slides.py", file=sys.stderr)
        sys.exit(2)
    if len(pngs) != len(pages):
        err(f"预览 {len(pngs)} 页与 content.json {len(pages)} 页不一致，先重新生成预览")

    for idx, png in enumerate(pngs):
        i = idx + 1
        if i > len(pages):
            break
        kind = pages[idx].get("kind") or ""
        regs = REGIONS.get(kind)
        if regs is None:
            warn(f"第{i}页 kind「{kind}」没有对应的检测区域，跳过")
            continue
        im = Image.open(png)
        line = f"p{i:<2} {kind:<11}"
        n_fig = page_figures(pages[idx])
        for name, box in regs.items():
            if name.startswith("fig") and n_fig == 0:
                continue
            if name == "fig_bottom" and n_fig < 2:
                continue  # 第二图槽是可选项，有意留空不算缺陷
            if name == "summary" and not (pages[idx].get("summary") or "").strip():
                continue
            cov, rows = region_stats(im, box)
            h_px = int((box[3] - box[1]) / SLIDE_H * im.size[1])
            line += f" {name}={cov*100:4.1f}%"
            if cov < EMPTY_COVERAGE:
                err(f"第{i}页 {name} 区覆盖仅 {cov*100:.2f}%——应有内容几乎未渲染，检查生成或预览")
            elif name.startswith("fig") and cov < W_FIG:
                warn(f"第{i}页 {name} 区覆盖 {cov*100:.1f}% 偏低，核对投影可读性；有意留白可说明放行")
            if name == "fig" and n_fig == 1:
                span = bbox_span(rows, h_px)
                line += f"(span {span*100:.0f}%)"
                if span < FIG_BBOX_MIN:
                    warn(f"第{i}页单图实际占图槽高度 {span*100:.0f}%，核对关键内容是否可读；"
                         f"不要仅为填满版面补图")
        print(line)

    # ---------- 跨页检测：单页检查看不出节奏问题 ----------
    # 逐页合格不等于全片节奏合格：连续无图页、旁白密度骤降，连起来读/听才暴露。
    content_kinds = ("text-left", "status", "figure-left")
    narr = content.get("narration") or {}
    seq = []  # (页码, 图数, 旁白字数)
    for idx, page in enumerate(pages):
        kind = page.get("kind") or ""
        if kind not in content_kinds:
            continue
        n = narr[idx] if isinstance(narr, list) else narr.get(str(idx + 1))
        seq.append((idx + 1, page_figures(page), len(str(n or ""))))
    nofig_run = []
    for i, nf, _nl in seq + [(-1, 1, 0)]:  # 哨兵收尾
        if nf == 0:
            nofig_run.append(i)
            continue
        if len(nofig_run) >= 2:
            err(f"第{nofig_run[0]}–{nofig_run[-1]}页连续 {len(nofig_run)} 个内容页无图——"
                f"每个内容页必须图文都有（与门禁1交叉验证）")
        nofig_run = []
    for a, b in zip(seq, seq[1:]):
        if a[2] >= 400 and b[2] < a[2] * 0.45 and b[2] < 280:
            warn(f"第{b[0]}页旁白 {b[2]} 字，比前一页（第{a[0]}页 {a[2]} 字）骤降——"
                 f"连读节奏忽重忽轻，检查该页是否内容太薄、该并页或该充实")

    for w in warns:
        print(f"W  {w}")
    for e in errors:
        print(f"E  {e}")
    print(f"\n[inspect] 错误 {len(errors)} 项，警告 {len(warns)} 项")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

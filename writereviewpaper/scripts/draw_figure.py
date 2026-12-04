#!/usr/bin/env python3
"""draw_figure.py — 用 PIL 绘制综述论文常用图（分类树/框架图/流程图/时间线/对比图/文献计量图），
内置重叠审计，任一项 FAIL 即退出 1。零第三方依赖（仅需 Pillow）。

用法: python3 draw_figure.py <spec.json> <out.png>
      写入 <out.png> 与 <out.png>.audit.txt（逐项审计 PASS/FAIL，末尾可追加视觉自检记录）。

spec.json 六种类型（综述图型谱，详见 references/figures.md）：

1) type = "taxonomy" —— 分类总览图（综述的招牌图1，左根右叶横排树；
   加 "columns": 2 与 "canvas_w": 2000 可切换为根节点顶置、分支两列排布的竖排版式）
{
  "type": "taxonomy",
  "root": "〈核心问题/领域名，≤12字〉",
  "children": [                       // 一级分支 = 分类名词（与正文分类句逐字一致）
    {"name": "数据流类方法", "tag": "按X维度",   // tag 可选，画在分支框右上角
     "children": ["方法组A1", "方法组A2"]},      // 二级分支；到此为止，不超过两层
    {"name": "控制流类方法", "children": ["…", "…", "…"]}
  ]
}

2) type = "framework" —— 总体框架图（分组容器 = 类别/模块，条目 = 代表机制）
{
  "type": "framework",
  "layout": "column",                // column（默认，组竖排 per_row 列）| row（≤4 组横排）
  "per_row": 2,
  "bands": [ {"name": "输入/核心问题", "items": ["…", "…"]} ],   // 顶带，可省
  "groups": [
    {"id": "g1", "title": "类别A  〈名称〉", "tag": "编译期",     // 标题 ≤15 字
     "items": ["A1 〈机制〉", "A2 〈机制〉"], "output": "产出…"}   // output 画容器底条，可省
  ],
  "edges": [["g1", "g2", "边上标签"]],                             // 可省
  "footer": {"name": "验证/应用载体", "items": ["…", "…"]}         // 底带，可省；item 亦可写
                    // {"text": "…", "color": N}：按调色板第 N 色描边（同 taxonomy 分支框样式），
                    // 用于跨图统一同一概念（如横切带）的样式
}

3) type = "pipeline" —— 流程图 / 演进路径（level 分层，同级横排）
{
  "type": "pipeline",
  "nodes": [ {"id": "a", "text": "步骤…", "level": 0},
             {"id": "b", "text": "步骤…", "level": 1} ],
  "edges": [["a", "b"], ["a", "c", "标签"]]
}

4) type = "timeline" —— 发展脉络（横向时间轴 + 里程碑）
{
  "type": "timeline",
  "events": [ {"year": "2017", "text": "〈里程碑工作〉", "ref": "P012"} ]   // ref 可选
}

5) type = "contrast" —— 两类方法原理对比（左右分栏）
{
  "type": "contrast",
  "left":  {"title": "类A：〈原理一句话〉", "items": ["原理…", "优点…", "局限…"]},
  "right": {"title": "类B：〈原理一句话〉", "items": ["…", "…", "…"]},
  "center": "对比维度"                 // 可选：中缝标题
}

6) type = "biblio" —— 文献计量图（年发文量/档次分布柱状图；柱值须可溯源 index.md 统计段）
{
  "type": "biblio",
  "ylabel": "年发文量/篇",              // 可选：绘图区左上角轴标题
  "categories": ["2018", "2019", "2020"],
  "series": [ {"name": "入库论文", "values": [8, 14, 31]} ],  // 多系列=分组柱+图例
  "label_values": true,                // 可选：柱顶数值标签（默认开；密集时关掉）
  "note": "数据源：02-资料库/index.md 统计段"   // 可选：图底注
}

审计项（任一 FAIL 退出 1，PNG 仍写出供查看）：
  text-in-box       每个框内文字实际渲染宽高都在框内（留白 ≥6px）
  node×node         任意两个框不相交且间距 ≥6px
  group-containment 条目完全在容器内；容器之间不相交
  label×node/label×label 边标签不压框、不压其他标签
  text-in-canvas    全部元素（含游离标签）在画布内且留边（框 ≥8px、标签 ≥4px）
  font-size         节点文字 ≥20px、标签 ≥16px（逻辑像素）
  edge-through-node 边的每一段不穿过非源非目标的框

通用字段：forbidden_variants（出现在任何文字里即 FAIL）、show_title（默认 false，图注在文档里）。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

SCALE = 2          # 2 倍超采样
CANVAS_W = 1600    # 逻辑宽
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/arphic/uming.ttc",
]
PALETTE = {
    "ink": (31, 41, 51), "sub": (74, 88, 100),
    "frame": (91, 122, 157), "frame_fill": (245, 247, 250),
    "branch": [(47, 105, 155), (86, 137, 81), (164, 108, 45), (122, 88, 160),
               (170, 72, 99), (62, 132, 140)],
    "band_fill": (233, 238, 244), "leaf_fill": (252, 253, 254),
    "accent": (200, 83, 60), "grid": (203, 211, 219),
}


# ------------------------------------------------------------------ 基础 --

def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    paths = FONT_CANDIDATES[:]
    if bold:
        paths.sort(key=lambda p: 0 if "Bold" in p else 1)
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size * SCALE)
            except OSError:
                continue
    print(f"[font] WARN 未找到中文字体，中文可能显示为方块；安装 fonts-noto-cjk 后重跑", file=sys.stderr)
    return ImageFont.load_default()


def text_size(font, text: str) -> tuple[int, int]:
    box = font.getbbox(text)
    return box[2] - box[0], box[3] - box[1]


def wrap_text(font, text: str, max_w: int) -> list[str]:
    """CJK 按字断行，拉丁按词断行。"""
    lines, cur = [], ""
    tokens = re_cjk_tokens(text)
    for tok in tokens:
        trial = cur + tok
        if text_size(font, trial)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = tok
    if cur:
        lines.append(cur)
    return lines or [""]


def re_cjk_tokens(text: str) -> list[str]:
    toks, buf = [], ""
    for ch in text:
        if ord(ch) > 0x2E7F:            # CJK 逐字
            if buf:
                toks.append(buf)
                buf = ""
            toks.append(ch)
        elif ch == " ":
            if buf:
                toks.append(buf)
                buf = ""
            toks.append(" ")
        else:
            buf += ch
    if buf:
        toks.append(buf)
    return toks


class Box:
    def __init__(self, x, y, w, h, text_lines, font_size, kind="node", meta=None):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.text_lines, self.font_size, self.kind = text_lines, font_size, kind
        self.meta = meta or {}
        self.text_h = 0  # 渲染后回填

    @property
    def rect(self):
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    def inflate(self, pad):
        return (self.x - pad, self.y - pad, self.x + self.w + pad, self.y + self.h + pad)


class Edge:
    def __init__(self, src, dst, label="", route=None):
        self.src, self.dst, self.label = src, dst, label
        self.route = route                      # 显式折线点列（如竖排树的分支→叶左侧括线）


class Fig:
    """布局结果：boxes / containers / edges / labels，渲染与审计共用。"""

    def __init__(self):
        self.boxes: list[Box] = []
        self.containers: list[Box] = []
        self.edges: list[Edge] = []
        self.labels: list[tuple] = []          # (x, y, w, h, text, font_size)
        self.w, self.h = CANVAS_W, 900
        self.all_text: list[str] = []

    def add_box(self, box: Box):
        self.boxes.append(box)
        self.all_text.extend(box.text_lines)

    def find(self, ref) -> Box:
        if isinstance(ref, Box):
            return ref
        for b in self.boxes + self.containers:
            if b.meta.get("id") == ref:
                return b
        raise KeyError(f"edge 引用了不存在的节点: {ref}")


# ------------------------------------------------------------- 各类型布局 --

def layout_taxonomy(spec: dict, fonts: dict) -> Fig:
    if int(spec.get("columns", 1)) > 1:
        return layout_taxonomy_grid(spec, fonts, int(spec["columns"]))
    fig = Fig()
    root_text = spec.get("root", "综述主题")
    children = spec.get("children", [])
    fs_node, fs_leaf = 26, 22
    col_gap, row_gap, box_pad = 90, 26, 14
    root_box_w, branch_w, leaf_w = 210, 260, 430

    leaf_texts = [[c2 if isinstance(c2, str) else c2.get("name", "") for c2 in ch.get("children", [])]
                  for ch in children]

    def leaf_box(lines):
        return max(1, len(lines)) * (fs_leaf + 8) + 2 * box_pad + 10

    # 先量文字再定高度
    leaf_layout = []          # 每个一级分支: [(lines, h)]
    for lst in leaf_texts:
        rows = [wrap_text(fonts[fs_leaf], t, leaf_w - 2 * box_pad - 8)[:2] for t in lst]
        leaf_layout.append([(t, leaf_box(t)) for t in rows])

    branch_hs = [sum(h for _, h in rows) + row_gap * (len(rows) - 1) + 66 for rows in leaf_layout]
    y0 = 60
    branch_y = []
    cur = y0
    for bh in branch_hs:
        branch_y.append(cur)
        cur += bh + row_gap * 2 + 18

    root_h = max(120, (cur - y0) * 0.5)
    fig.h = max(cur + 60, 560)

    root_lines = wrap_text(fonts[fs_node], root_text, root_box_w - 24)[:3]
    rb = Box(56, y0 + (fig.h - 2 * y0) / 2 - root_h / 2, root_box_w, root_h,
             root_lines, fs_node, kind="root")
    rb.meta["id"] = "__root__"
    fig.add_box(rb)

    bx = 56 + root_box_w + col_gap
    branch_boxes = []
    for i, ch in enumerate(children):
        lines = wrap_text(fonts[fs_node], ch.get("name", ""), branch_w - 2 * box_pad - 8)[:2]
        bh = branch_hs[i]
        bb = Box(bx, branch_y[i], branch_w, bh, lines, fs_node, kind="branch",
                 meta={"id": f"b{i}", "color": i})
        fig.add_box(bb)
        branch_boxes.append(bb)
        ly = branch_y[i] + 50
        for j, (llines, lh) in enumerate(leaf_layout[i]):
            lb = Box(bx + branch_w + col_gap, ly, leaf_w, lh, llines, fs_leaf, kind="leaf",
                     meta={"id": f"b{i}l{j}"})
            fig.add_box(lb)
            fig.edges.append(Edge(bb, lb))
            ly += lh + row_gap
        fig.edges.append(Edge(rb, bb))
    fig.w = bx + branch_w + col_gap + leaf_w + 56
    return fig


def layout_taxonomy_grid(spec: dict, fonts: dict, cols: int) -> Fig:
    """taxonomy 双列版式：根节点顶置，一级分支按列排布（每分支叶竖列挂其下，左侧括线相连）。
    画布宽由 spec "canvas_w" 指定；分支配色按 children 原始序号，与横排版逐支一致。"""
    fig = Fig()
    fig.w = int(spec.get("canvas_w", CANVAS_W))
    children = spec.get("children", [])
    fs_root, fs_node, fs_leaf = 48, 44, 42
    margin, col_gap, row_gap, group_gap, indent, box_pad = 56, 96, 18, 56, 40, 14
    col_w = (fig.w - 2 * margin - col_gap * (cols - 1)) // cols

    def wrap2(fs, text, logical_w):                 # wrap_text 以超采样墨宽对逻辑宽比较，此处按 SCALE 补偿
        return wrap_text(load_font(fs), text, logical_w * SCALE)[:2]

    root_lines = wrap2(fs_root, spec.get("root", ""), 332)
    root_w, root_h = 360, 92
    rb = Box((fig.w - root_w) // 2, 56, root_w, root_h, root_lines, fs_root, kind="root")
    rb.meta["id"] = "__root__"
    fig.add_box(rb)

    trunk_x = fig.w // 2                            # 中央间隙走干线：根→各分支，不穿任何框
    per = math.ceil(len(children) / cols)
    y_top = 56 + root_h + 100                       # 根→分支连接带
    col_bottom = y_top
    for ci in range(cols):
        cx = margin + ci * (col_w + col_gap)
        gy = y_top
        for k, ch in enumerate(children[ci * per:(ci + 1) * per]):
            idx = ci * per + k                      # 原始序号：配色与横排版一致（横切线支同色）
            bh = 80
            bb = Box(cx, gy, col_w, bh,
                     wrap2(fs_node, ch.get("name", ""), col_w - 2 * box_pad - 8),
                     fs_node, kind="branch", meta={"id": f"b{idx}", "color": idx})
            fig.add_box(bb)
            arm_x = bb.x + bb.w if cx < trunk_x else bb.x   # 左列从右缘入枝，右列从左缘入枝
            fig.edges.append(Edge(rb, bb, route=[(trunk_x, 56 + root_h), (trunk_x, gy + bh / 2),
                                                 (arm_x, gy + bh / 2)]))
            spine_x = cx + 16
            ly = gy + bh + row_gap
            for j, c2 in enumerate(ch.get("children", [])):
                t = c2 if isinstance(c2, str) else c2.get("name", "")
                lines = wrap2(fs_leaf, t, col_w - indent - 2 * box_pad - 8)
                lh = len(lines) * (fs_leaf + 8) + 2 * box_pad + 10
                lb = Box(cx + indent, ly, col_w - indent, lh, lines, fs_leaf, kind="leaf",
                         meta={"id": f"b{idx}l{j}"})
                fig.add_box(lb)
                fig.edges.append(Edge(bb, lb, route=[(spine_x, gy + bh), (spine_x, ly + lh / 2),
                                                     (lb.x, ly + lh / 2)]))
                ly += lh + row_gap
            gy = ly - row_gap + group_gap
        col_bottom = max(col_bottom, gy - group_gap)
    fig.h = col_bottom + 56
    return fig


def layout_framework(spec: dict, fonts: dict) -> Fig:
    fig = Fig()
    fs_title, fs_item, fs_label = 26, 22, 18
    groups = spec.get("groups", [])
    per_row = spec.get("per_row", 1 if spec.get("layout", "column") == "column" else 2)
    per_row = max(1, min(per_row, 2))
    gap, item_gap, pad = 70, 16, 14
    usable = CANVAS_W - 112
    col_w = (usable - gap * (per_row - 1)) // per_row

    y = 56
    bands = spec.get("bands") or []
    band_boxes = []
    for b in bands:
        items = b.get("items", [])
        iw = (col_w - 12 * (len(items) - 1)) // max(1, len(items)) if items else col_w
        maxh = 64
        row = []
        for k, it in enumerate(items):
            lines = wrap_text(fonts[fs_item], it, iw - 16)[:2]
            h = len(lines) * (fs_item + 6) + 2 * 8 + 8
            maxh = max(maxh, h)
            row.append((k, lines))
        for k, lines in row:
            bx = 56 + k * (iw + 12)
            bxx = Box(bx, y, iw, maxh, lines, fs_item, kind="banditem", meta={"id": f"band{len(band_boxes)}"})
            fig.add_box(bxx)
            band_boxes.append(bxx)
        y += maxh + 14
    if bands:
        y += 26

    n_rows = math.ceil(len(groups) / per_row)
    group_hs = []
    for g in groups:
        n_items = len(g.get("items", [])) + (1 if g.get("output") else 0)
        group_hs.append(52 + n_items * (fs_item + item_gap + 8) + pad)
    row_h = []
    for r in range(n_rows):
        row_h.append(max(group_hs[r * per_row:(r + 1) * per_row], default=80))

    group_boxes = []
    for i, g in enumerate(groups):
        r, c = divmod(i, per_row)
        gx = 56 + c * (col_w + gap)
        gy = y + sum(row_h[:r]) + r * gap
        gh = row_h[r]
        gb = Box(gx, gy, col_w, gh, [], fs_title, kind="group",
                 meta={"id": g.get("id", f"g{i}"), "title": g.get("title", ""),
                       "tag": g.get("tag", ""), "output": g.get("output", "")})
        fig.containers.append(gb)
        group_boxes.append(gb)
        iy = gy + 48
        for j, it in enumerate(g.get("items", [])):
            lines = wrap_text(fonts[fs_item], it, col_w - 2 * pad - 16)[:2]
            ih = len(lines) * (fs_item + 6) + 14
            ib = Box(gx + pad, iy, col_w - 2 * pad, ih, lines, fs_item, kind="item",
                     meta={"id": f"{g.get('id', f'g{i}')}i{j}"})
            fig.add_box(ib)
            iy += ih + item_gap
    y += sum(row_h) + (n_rows - 1) * gap + 30

    footer = spec.get("footer")
    if footer:
        items = footer.get("items", [])
        iw = (usable - 12 * (len(items) - 1)) // max(1, len(items))
        for k, it in enumerate(items):
            text, color = (it.get("text", ""), it.get("color")) if isinstance(it, dict) else (it, None)
            lines = wrap_text(fonts[fs_item], text, iw - 16)[:1]
            bx = 56 + k * (iw + 12)
            meta = {"id": f"footer{k}"}
            if color is not None:
                meta["color"] = color
            fig.add_box(Box(bx, y, iw, 56, lines, fs_item, kind="banditem", meta=meta))
        y += 70
    fig.h = y + 40

    for e in spec.get("edges", []):
        fig.edges.append(Edge(e[0], e[1], e[2] if len(e) > 2 else ""))
    fig.w = CANVAS_W
    return fig


def layout_pipeline(spec: dict, fonts: dict) -> Fig:
    fig = Fig()
    fs = 24
    nodes = spec.get("nodes", [])
    levels: dict[int, list[dict]] = {}
    for n in nodes:
        levels.setdefault(int(n.get("level", 0)), []).append(n)
    lv = sorted(levels)
    gap_x, gap_y, pad = 60, 90, 14
    usable = CANVAS_W - 112
    nw = (usable - gap_x * (max(len(v) for v in levels.values()) - 1)) // max(1, max(map(len, levels.values())))
    nw = max(180, min(nw, 400))
    by_id = {}
    y = 56
    for li in lv:
        items = levels[li]
        maxh = 70
        for k, n in enumerate(items):
            lines = wrap_text(fonts[fs], n["text"], nw - 2 * pad - 8)[:3]
            maxh = max(maxh, len(lines) * (fs + 6) + 2 * pad)
        x0 = 56 + (usable - (len(items) * nw + (len(items) - 1) * gap_x)) // 2
        for k, n in enumerate(items):
            lines = wrap_text(fonts[fs], n["text"], nw - 2 * pad - 8)[:3]
            b = Box(x0 + k * (nw + gap_x), y, nw, maxh, lines, fs, meta={"id": n["id"]})
            fig.add_box(b)
            by_id[n["id"]] = b
        y += maxh + gap_y
    fig.h = y - gap_y + 50
    for e in spec.get("edges", []):
        fig.edges.append(Edge(by_id[e[0]], by_id[e[1]], e[2] if len(e) > 2 else ""))
    fig.w = CANVAS_W
    return fig


def layout_timeline(spec: dict, fonts: dict) -> Fig:
    fig = Fig()
    fs, fs_ref = 22, 18
    events = spec.get("events", [])
    n = max(1, len(events))
    axis_y = 330
    x0, x1 = 90, CANVAS_W - 90
    step = (x1 - x0) / max(1, n - 1) if n > 1 else (x1 - x0)
    card_w = min(300, step - 24) if n > 1 else 360
    fig.h = 620
    for i, ev in enumerate(events):
        cx = x0 + i * step if n > 1 else (x0 + x1) / 2
        up = i % 2 == 0
        lines = wrap_text(fonts[fs], ev.get("text", ""), card_w - 20)[:3]
        h = len(lines) * (fs + 6) + 46
        by = axis_y - 46 - h if up else axis_y + 46
        bx = max(20, min(cx - card_w / 2, CANVAS_W - card_w - 20))   # 首尾卡片夹回画布内
        b = Box(bx, by, card_w, h, lines, fs, kind="event",
                meta={"id": f"e{i}", "year": ev.get("year", ""), "ref": ev.get("ref", ""),
                      "up": up, "cx": bx + card_w / 2})
        fig.add_box(b)
    fig.w = CANVAS_W
    return fig


def layout_contrast(spec: dict, fonts: dict) -> Fig:
    fig = Fig()
    fs_title, fs_item = 26, 22
    col_w = (CANVAS_W - 112 - 80) // 2
    pad, gap = 16, 18
    sides = []
    for key in ("left", "right"):
        side = spec.get(key, {})
        sides.append(side)
    y = 56
    boxes = []
    for i, side in enumerate(sides):
        gx = 56 + i * (col_w + 80)
        items = side.get("items", [])
        gh = 52 + len(items) * (fs_item + gap + 8) + pad
        gb = Box(gx, y, col_w, gh, [], fs_title, kind="group",
                 meta={"id": f"side{i}", "title": side.get("title", ""), "contrast": True})
        fig.containers.append(gb)
        boxes.append(gb)
        iy = y + 48
        for j, it in enumerate(items):
            lines = wrap_text(fonts[fs_item], it, col_w - 2 * pad - 16)[:2]
            ih = len(lines) * (fs_item + 6) + 14
            fig.add_box(Box(gx + pad, iy, col_w - 2 * pad, ih, lines, fs_item,
                            meta={"id": f"s{i}i{j}"}))
            iy += ih + gap
    fig.h = y + max(b.h for b in boxes) + 60
    center = spec.get("center")
    if center:
        lines = wrap_text(fonts[fs_item], center, 64)[:4]
        h = len(lines) * (fs_item + 8) + 20
        fig.labels.append((56 + col_w + 8, y + 40, 64, h, "\n".join(lines), fs_item))
    fig.w = CANVAS_W
    return fig


def _fval(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _fmt_val(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(round(v, 6))


def _nice_ceil(v: float) -> float:
    """向上取整到 1/1.5/2/2.5/3/4/5/6/8×10^k 的"好看"上限（尽量贴住最大值）。"""
    if v <= 0:
        return 1.0
    e = 10 ** int(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= m * e + 1e-9:
            return m * e
    return 10 * e


def _nice_step(max_v: float) -> float:
    """经典 1/2/5 步长，基准量级取自 max/5，尽量落在 4–6 格。"""
    e = 10 ** int(math.log10(max_v / 5)) if max_v > 0 else 1
    for m in (1, 2, 5, 10):
        s = m * e
        if max_v / s <= 6:
            return s
    return 10 * e


def layout_biblio(spec: dict, fonts: dict) -> Fig:
    fig = Fig()
    fs_cat, fs_val, fs_tick, fs_note = 20, 18, 16, 16
    cats = [str(c) for c in spec.get("categories", [])]
    series = spec.get("series", [])
    if not cats or not series:
        raise ValueError("biblio 需要非空 categories 与 series")

    vmax = max(_fval(v) for s in series for v in s.get("values", [])) or 1.0
    nice_max = _nice_ceil(vmax)
    left, right, top, bottom = 200, 56, 96, 140
    plot_h = 520
    axis_y = top + plot_h
    fig.h = axis_y + bottom
    ns = len(series)
    n = len(cats)
    slot_w = (CANVAS_W - left - right) / n
    bar_w = min(140 if ns == 1 else 88, max(24, (slot_w - 20 - 10 * (ns - 1)) / ns))
    inner_gap = 10

    # y 轴刻度标签与网格线位置
    step = _nice_step(nice_max)
    tick_ys = []
    y = 0.0
    while y <= nice_max + step * 0.01:
        py = axis_y - plot_h * y / nice_max
        tick_ys.append(py)
        fig.labels.append((left - 74, py - 9, 60, 20,
                           _fmt_val(y), fs_tick))
        y += step
    # 轴标题（绘图区左上；记真实文字尺寸，审计可查重叠）
    yl = spec.get("ylabel", "")
    if yl:
        tw, th = text_size(load_font(fs_tick), yl)
        fig.labels.append((40, 44, tw // SCALE, th // SCALE, yl, fs_tick))
    # 图例（多系列；色块位置记入 fig.biblio 由渲染层画）
    legend = []
    if ns > 1:
        lx = left
        for i, s in enumerate(series):
            name = s.get("name", f"系列{i + 1}")
            f = load_font(fs_tick)
            tw, th = text_size(f, name)
            legend.append((lx, 38, i))
            fig.labels.append((lx + 34, 38, tw // SCALE, th // SCALE, name, fs_tick))
            lx += 34 + tw // SCALE + 40
    # 柱 + 柱顶数值标签 + 类目标签
    label_values = spec.get("label_values", True)
    f_val, f_cat = load_font(fs_val), load_font(fs_cat)
    for ci, cat in enumerate(cats):
        x0 = left + ci * slot_w + (slot_w - (ns * bar_w + (ns - 1) * inner_gap)) / 2
        for si, s in enumerate(series):
            v = _fval(s.get("values", [])[ci]) if ci < len(s.get("values", [])) else 0.0
            v = max(0.0, v)                   # 计数不为负，防脏数据把柱画到轴下
            h = min(plot_h, plot_h * v / nice_max)
            bx = x0 + si * (bar_w + inner_gap)
            fig.add_box(Box(bx, axis_y - h, bar_w, max(h, 2), [], fs_cat, kind="bar",
                            meta={"id": f"c{ci}s{si}", "value": v, "color": si}))
            if label_values:
                txt = _fmt_val(v)
                tw, th = text_size(f_val, txt)
                fig.labels.append((bx + bar_w / 2 - tw / SCALE / 2,
                                   axis_y - h - th / SCALE - 8,
                                   tw // SCALE, th // SCALE, txt, fs_val))
        lines = wrap_text(f_cat, cat, int(slot_w) - 8)[:2]
        for li, ln in enumerate(lines):
            tw, th = text_size(f_cat, ln)
            fig.labels.append((left + ci * slot_w + slot_w / 2 - tw / SCALE / 2,
                               axis_y + 14 + li * (fs_cat + 6),
                               tw // SCALE, th // SCALE, ln, fs_cat))
    # 图底注
    note = spec.get("note", "")
    if note:
        f = load_font(fs_note)
        lines = wrap_text(f, note, CANVAS_W - left - 40)[:2]
        for li, ln in enumerate(lines):
            tw, th = text_size(f, ln)
            fig.labels.append((left, fig.h - 46 + li * (fs_note + 8),
                               tw // SCALE, th // SCALE, ln, fs_note))
    fig.biblio = {"axis_y": axis_y, "left": left, "right": CANVAS_W - right,
                  "tick_ys": tick_ys, "legend": legend}
    fig.w = CANVAS_W
    return fig


# ----------------------------------------------------------------- 渲染 --

def edge_points(fig: Fig, e: Edge) -> list[tuple[int, int]]:
    if getattr(e, "route", None):
        return e.route
    a, b = fig.find(e.src), fig.find(e.dst)
    ax, ay = a.x + a.w, a.y + a.h / 2
    bx, by = b.x, b.y + b.h / 2
    if ax <= b.x:                       # 左→右
        mid = (ax + bx) / 2
        return [(ax, ay), (mid, ay), (mid, by), (bx, by)]
    if b.x + b.w <= a.x:                # 右→左
        ax, ay = a.x, a.y + a.h / 2
        bx, by = b.x + b.w, b.y + b.h / 2
        mid = (bx + ax) / 2
        return [(ax, ay), (mid, ay), (mid, by), (bx, by)]
    if a.y + a.h <= b.y:                # 上→下
        ax, ay = a.x + a.w / 2, a.y + a.h
        bx, by = b.x + b.w / 2, b.y
        mid = (ay + by) / 2
        return [(ax, ay), (ax, mid), (bx, mid), (bx, by)]
    ax, ay = a.x + a.w / 2, a.y
    bx, by = b.x + b.w / 2, b.y + b.h
    mid = (ay + by) / 2
    return [(ax, ay), (ax, mid), (bx, mid), (bx, by)]


def render(fig: Fig, out_png: str, spec: dict) -> None:
    W, H = int(fig.w * SCALE), int(fig.h * SCALE)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    def S(v): return int(v * SCALE)

    fonts = {}
    sizes = sorted({b.font_size for b in fig.boxes} | {l[5] for l in fig.labels})
    for s in sizes:
        fonts[s] = load_font(s)

    # 容器
    for gb in fig.containers:
        x0, y0, x1, y1 = gb.rect
        d.rounded_rectangle([S(x0), S(y0), S(x1), S(y1)], radius=S(10),
                            fill=PALETTE["frame_fill"], outline=PALETTE["frame"], width=S(2))
        title = gb.meta.get("title", "")
        if title:
            f = load_font(26, bold=True)
            lines = wrap_text(f, title, gb.w - 2 * 14)[:1]
            d.rectangle([S(x0), S(y0), S(x1), S(y0 + 40)], fill=PALETTE["frame"])
            tw, th = text_size(f, lines[0])
            d.text((S(x0 + 14), S(y0 + 20 - th / 2 / SCALE * SCALE / 2 - 4)),
                   lines[0], font=f, fill="white")
            tag = gb.meta.get("tag", "")
            if tag:
                ft = load_font(18)
                tw2, _ = text_size(ft, tag)
                d.text((S(x1 - tw2 / SCALE - 12), S(y0 + 20 - 6)), tag, font=ft, fill=(235, 240, 246))
        outp = gb.meta.get("output", "")
        if outp:
            fo = load_font(19)
            lines = wrap_text(fo, outp, gb.w - 2 * 14)[:1]
            d.rectangle([S(x0), S(y1 - 34), S(x1), S(y1)], fill=PALETTE["band_fill"])
            d.text((S(x0 + 14), S(y1 - 29)), lines[0], font=fo, fill=PALETTE["accent"])

    # 文献计量图（biblio）：网格线/横轴/图例色块（画在柱子下层）
    biblio = getattr(fig, "biblio", None)
    if biblio:
        for ty in biblio["tick_ys"]:
            if ty < biblio["axis_y"] - 1:
                d.line([S(biblio["left"]), S(ty), S(biblio["right"]), S(ty)],
                       fill=PALETTE["grid"], width=S(1))
        d.line([S(biblio["left"]), S(biblio["axis_y"]),
                S(biblio["right"]), S(biblio["axis_y"])], fill=PALETTE["ink"], width=S(3))
        for (sx, sy, si) in biblio["legend"]:
            c = PALETTE["branch"][si % len(PALETTE["branch"])]
            d.rectangle([S(sx), S(sy), S(sx + 24), S(sy + 24)], fill=c)

    # 节点框
    for b in fig.boxes:
        x0, y0, x1, y1 = b.rect
        kind = b.kind
        if kind == "root":
            fill, outline, wd = PALETTE["frame_fill"], PALETTE["branch"][0], 3
        elif kind == "branch":
            c = PALETTE["branch"][b.meta.get("color", 0) % len(PALETTE["branch"])]
            fill, outline, wd = (248, 250, 252), c, 3
        elif kind == "bar":
            c = PALETTE["branch"][b.meta.get("color", 0) % len(PALETTE["branch"])]
            fill, outline, wd = c, c, 0
        elif kind in ("banditem", "event"):
            if b.meta.get("color") is not None:      # 显式指定调色板色：同 taxonomy 分支描边
                c = PALETTE["branch"][b.meta["color"] % len(PALETTE["branch"])]
                fill, outline, wd = (248, 250, 252), c, 3
            else:
                fill, outline, wd = PALETTE["band_fill"], PALETTE["frame"], 2
        else:
            fill, outline, wd = "white", PALETTE["frame"], 2
        d.rounded_rectangle([S(x0), S(y0), S(x1), S(y1)], radius=S(8), fill=fill,
                            outline=outline, width=S(wd))
        if kind == "root":
            d.rounded_rectangle([S(x0), S(y0), S(x1), S(y1)], radius=S(8),
                                outline=PALETTE["branch"][0], width=S(1))
        f = fonts.get(b.font_size) or load_font(b.font_size)
        th = sum(text_size(f, ln)[1] + 8 for ln in b.text_lines)
        ty = y0 + max(8, (b.h - len(b.text_lines) * (b.font_size + 8)) / 2)
        for ln in b.text_lines:
            tw, lh = text_size(f, ln)
            color = PALETTE["ink"] if kind not in ("root",) else PALETTE["ink"]
            d.text((S(x0 + b.w / 2 - tw / 2 / SCALE), S(ty)), ln, font=f, fill=color)
            ty += lh / SCALE + 8
        b.text_h = th / SCALE
        if kind == "branch" and b.meta.get("tag"):
            ft = load_font(17)
            d.text((S(x0 + 10), S(y1 - 24)), b.meta["tag"], font=ft, fill=PALETTE["sub"])

    # 时间轴
    evs = [b for b in fig.boxes if b.kind == "event"]
    if evs:
        axis_y = 330
        d.line([S(60), S(axis_y), S(fig.w - 60), S(axis_y)], fill=PALETTE["frame"], width=S(3))
        for b in evs:
            cx = b.meta["cx"]
            up = b.meta["up"]
            y_tip = b.y + b.h if up else b.y
            d.line([S(cx), S(y_tip), S(cx), S(axis_y)], fill=PALETTE["grid"], width=S(2))
            d.ellipse([S(cx - 5), S(axis_y - 5), S(cx + 5), S(axis_y + 5)],
                      fill=PALETTE["branch"][0])
            fy = load_font(20, bold=True)
            d.text((S(cx - 20), S(axis_y + (12 if not up else -34))), b.meta.get("year", ""),
                   font=fy, fill=PALETTE["ink"])
            if b.meta.get("ref"):
                fr = load_font(16)
                d.text((S(b.x + 10), S(b.y + b.h - 22)), b.meta["ref"], font=fr, fill=PALETTE["sub"])

    # 边与箭头
    for e in fig.edges:
        pts = edge_points(fig, e)
        for (px, py), (qx, qy) in zip(pts, pts[1:]):
            d.line([S(px), S(py), S(qx), S(qy)], fill=PALETTE["frame"], width=S(2))
        (lx, ly) = pts[-2]
        (ex, ey) = pts[-1]
        ang = math.atan2(ey - ly, ex - lx)
        L, Wd = 12, 5
        p1 = (ex - L * math.cos(ang) + Wd * math.sin(ang), ey - L * math.sin(ang) - Wd * math.cos(ang))
        p2 = (ex - L * math.cos(ang) - Wd * math.sin(ang), ey - L * math.sin(ang) + Wd * math.cos(ang))
        d.polygon([S(ex), S(ey), S(p1[0]), S(p1[1]), S(p2[0]), S(p2[1])], fill=PALETTE["frame"])
        if e.label:
            fl = load_font(17)
            tw, thh = text_size(fl, e.label)
            mx = sum(p[0] for p in pts) / len(pts)
            my = sum(p[1] for p in pts) / len(pts)
            lx0, ly0 = mx - tw / SCALE / 2, my - thh / SCALE - 12
            d.rectangle([S(lx0 - 4), S(ly0 - 3), S(lx0 + tw / SCALE + 4), S(ly0 + thh / SCALE + 3)],
                        fill="white")
            d.text((S(lx0), S(ly0)), e.label, font=fl, fill=PALETTE["sub"])
            fig.labels.append((lx0, ly0, tw / SCALE, thh / SCALE, e.label, 17))

    for (lx, ly, lw, lh, text, fsz) in fig.labels:
        if (lx, ly, text) not in [(b.x, b.y, "\n".join(b.text_lines)) for b in fig.boxes]:
            f = fonts.get(fsz) or load_font(fsz)
            d.text((S(lx), S(ly)), text, font=f, fill=PALETTE["ink"])

    img = img.resize((int(W / SCALE * 1), int(H / SCALE * 1)), Image.LANCZOS)
    img.save(out_png, dpi=(222, 222))


# ----------------------------------------------------------------- 审计 --

def rects_overlap(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def seg_hits_rect(p, q, r, pad=2):
    """线段 p-q 与矩形 r（外扩 pad）是否相交（含端点在内侧）。"""
    x0, y0, x1, y1 = r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad
    xmin, xmax = max(x0, min(p[0], q[0])), min(x1, max(p[0], q[0]))
    ymin, ymax = max(y0, min(p[1], q[1])), min(y1, max(p[1], q[1]))
    if xmin > xmax or ymin > ymax:
        return False
    if p[0] == q[0]:
        return x0 <= p[0] <= x1 and not (ymax < ymin)
    if p[1] == q[1]:
        return y0 <= p[1] <= y1 and not (xmax < xmin)
    # 一般情况：检查包围盒内的采样点
    steps = max(2, int(max(abs(q[0] - p[0]), abs(q[1] - p[1])) / 6))
    for i in range(steps + 1):
        t = i / steps
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


def audit(fig: Fig, spec: dict, out_png: str) -> list[tuple[str, str, str]]:
    fails: list[tuple[str, str, str]] = []

    def rec(name, ok, detail=""):
        if not ok:
            fails.append((name, detail or "", ""))
        return ok

    # text-in-box（重算文字尺寸）
    for b in fig.boxes + fig.containers:
        f = load_font(b.font_size)
        for ln in b.text_lines:
            tw, th = text_size(f, ln)
            if tw / SCALE > b.w - 10:
                rec("text-in-box", False, f"框「{b.text_lines[0][:18]}」文字超宽 {tw/SCALE:.0f}>{b.w-10}")
            if th / SCALE > b.h - 6:
                rec("text-in-box", False, f"框「{b.text_lines[0][:18]}」文字超高")
    # node×node
    allb = fig.boxes
    for i in range(len(allb)):
        for j in range(i + 1, len(allb)):
            if rects_overlap(allb[i].rect, allb[j].rect, pad=4):
                rec("node×node", False,
                    f"「{allb[i].text_lines[0][:12]}」与「{allb[j].text_lines[0][:12]}」重叠")
    # group-containment
    for gb in fig.containers:
        inner = [b for b in fig.boxes
                 if gb.x - 1 <= b.x and gb.y - 1 <= b.y
                 and b.x + b.w <= gb.x + gb.w + 1 and b.y + b.h <= gb.y + gb.h + 1]
        for b in fig.boxes:
            near = (gb.x - 2 <= b.x <= gb.x + gb.w and gb.y - 2 <= b.y <= gb.y + gb.h)
            if near and b not in inner:
                rec("group-containment", False, f"条目「{b.text_lines[0][:12]}」跨出容器")
    for i in range(len(fig.containers)):
        for j in range(i + 1, len(fig.containers)):
            if rects_overlap(fig.containers[i].rect, fig.containers[j].rect):
                rec("group-containment", False, "容器相交")
    # label×node / label×label
    for (lx, ly, lw, lh, text, _) in fig.labels:
        lr = (lx - 2, ly - 2, lx + lw + 2, ly + lh + 2)
        for b in fig.boxes:
            if rects_overlap(lr, b.rect):
                rec("label×node", False, f"标签「{text[:10]}」压框「{b.text_lines[0][:10]}」")
        for (lx2, ly2, lw2, lh2, t2, _) in fig.labels:
            if (lx2, ly2, t2) != (lx, ly, text) and rects_overlap(lr, (lx2, ly2, lx2 + lw2, ly2 + lh2)):
                rec("label×label", False, f"标签「{text[:10]}」与「{t2[:10]}」重叠")
    # text-in-canvas
    for b in fig.boxes + fig.containers:
        if b.x < 8 or b.y < 8 or b.x + b.w > fig.w - 8 or b.y + b.h > fig.h - 8:
            rec("text-in-canvas", False, f"「{(b.text_lines[0] if b.text_lines else b.meta.get('title',''))[:12]}」贴画布边")
    for (lx, ly, lw, lh, ltext, _) in fig.labels:
        if lx < 4 or ly < 4 or lx + lw > fig.w - 4 or ly + lh > fig.h - 4:
            rec("text-in-canvas", False, f"标签「{ltext[:12]}」贴画布边")
    # font-size
    for b in fig.boxes:
        if b.kind not in ("root", "branch", "group") and b.font_size < 20:
            rec("font-size", False, f"节点字号 {b.font_size} < 20")
    for (_, _, _, _, _, fsz) in fig.labels:
        if fsz < 16:
            rec("font-size", False, f"标签字号 {fsz} < 16")
    # edge-through-node
    for e in fig.edges:
        pts = edge_points(fig, e)
        a, bnd = fig.find(e.src), fig.find(e.dst)
        for cand in fig.boxes + fig.containers:
            if cand in (a, bnd):
                continue
            for p, q in zip(pts, pts[1:]):
                if seg_hits_rect(p, q, cand.rect):
                    rec("edge-through-node", False,
                        f"边「{e.label or e.src}→{e.dst}」穿过「{(cand.text_lines[0] if cand.text_lines else cand.meta.get('title',''))[:12]}」")
                    break
    # forbidden variants（框文字与游离标签都要扫——biblio 的文字全在标签里）
    for w in spec.get("forbidden_variants", []):
        for t in fig.all_text + [l[4] for l in fig.labels]:
            if w in t:
                rec("term-consistency", False, f"禁用变体词「{w}」出现在图中")
    return fails


def stretch_width(fig: Fig, min_w: int = CANVAS_W) -> None:
    """布局结果过窄时按比例展宽到 min_w（F07 要求成品 ≥1400px）。只拉伸 x 维，y 不动。"""
    if fig.w >= min_w:
        return
    k = min_w / fig.w
    for b in fig.boxes + fig.containers:
        b.x, b.w = b.x * k, b.w * k
    fig.labels = [(lx * k, ly, lw * k, lh, t, fs) for (lx, ly, lw, lh, t, fs) in fig.labels]
    for b in fig.boxes:
        if "cx" in b.meta:
            b.meta["cx"] *= k
    fig.w = min_w


def main() -> int:
    ap = argparse.ArgumentParser(description="综述论文配图绘制 + 审计")
    ap.add_argument("spec")
    ap.add_argument("out")
    args = ap.parse_args()
    spec = json.load(open(args.spec, encoding="utf-8"))
    fonts = {}
    for s in (26, 24, 22, 20, 18, 17):
        fonts[s] = load_font(s)
    t = spec.get("type")
    if t == "taxonomy":
        fig = layout_taxonomy(spec, fonts)
    elif t == "framework":
        fig = layout_framework(spec, fonts)
    elif t == "pipeline":
        fig = layout_pipeline(spec, fonts)
    elif t == "timeline":
        fig = layout_timeline(spec, fonts)
    elif t == "contrast":
        fig = layout_contrast(spec, fonts)
    elif t == "biblio":
        fig = layout_biblio(spec, fonts)
    else:
        print(f"未知 type: {t}", file=sys.stderr)
        return 3
    stretch_width(fig)
    render(fig, args.out, spec)
    fails = audit(fig, spec, args.out)
    report = []
    seen = set()
    for name, detail, _ in fails:
        key = (name, detail)
        if key in seen:
            continue
        seen.add(key)
        report.append(f"{name}: FAIL — {detail}")
    all_checks = ["text-in-box", "node×node", "group-containment", "label×node",
                  "label×label", "text-in-canvas", "font-size", "edge-through-node",
                  "term-consistency"]
    failed_names = {name for name, _, _ in fails}
    header = [f"{c}: {'FAIL' if c in failed_names else 'PASS'}" for c in all_checks]
    with open(args.out + ".audit.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(header + [""] + report))
        fh.write(f"\n画布 {int(fig.w)}x{int(fig.h)} 逻辑px；输出 {args.out}\n")
    print("\n".join(header))
    for r in report:
        print("  " + r)
    if fails:
        print(f"[draw] 审计未通过（{len(report)} 项 FAIL），请改 spec 后重跑；不得嵌入正文", file=sys.stderr)
        return 1
    print(f"[draw] 审计全 PASS：{args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

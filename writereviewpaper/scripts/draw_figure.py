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
  "layout": "column",                // column（默认，组竖排 per_row 列）| row（≤2 组横排）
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

4) type = "timeline" —— 发展脉络（横向时间轴 + 里程碑；可选阶段底色分段）
{
  "type": "timeline",
  "events": [ {"year": "2017", "text": "〈里程碑工作〉", "ref": "〈文献编号〉"} ],  // ref 可选
  "phases": [ {"name": "计算模型确立", "from": 1990, "to": 2013},              // 可选：阶段底色，按年份比例定位；
               {"name": "学习算法发展", "from": 2013, "to": 2024} ],            //   每段 from < to，各段递增且不重叠
  "scale": "year"                                                            // year：事件按年份比例定位（给 phases 时默认）；
}                                                                            // index：等距定位（不给 phases 时的默认）
   年份范围取事件年份与阶段起止的并集，触及两端的事件或阶段铺到轴两端；
   同侧卡片横向相撞时自动错行（离轴更远一行），画布随之加高，卡宽不随事件密度变窄；
   事件文字最多 4 行、阶段名最多 2 行，超出审计 FAIL（记在 text-in-box 下）；
   scale=year 而有事件年份缺失或非数值、给了 phases 又写 scale: index、phases 起止不合法、events 为空、
   events/phases 不是数组、阶段在轴上不足 24 像素宽，都是 spec 错误（退出码 3）；
   index 刻度下年份缺失、year 刻度下全部年份相同且无 phases，只打 WARN 后等距定位；
   年份标签先放引线右侧，同侧相邻时换左侧、再挪远一层，同年同位的重复标签只留一个；标签垫白底并参与审计

5) type = "contrast" —— 两类方法原理对比（左右分栏）
{
  "type": "contrast",
  "left":  {"title": "类A：〈原理一句话〉", "items": ["原理…", "优点…", "局限…"]},
  "right": {"title": "类B：〈原理一句话〉", "items": ["…", "…", "…"]},
  "center": "对比维度"                 // 可选：中缝标题
}

6) type = "biblio" —— 文献计量图（年发文量/档次分布柱状图，或逐年趋势折线；数值须可溯源 index.md 统计段）
{
  "type": "biblio",
  "chart": "bar",                      // bar（默认：分组柱）| line（折线：逐类别趋势，多系列多色折线带标记；
                                       //   值可写 null 断开折线，孤立点只画标记；数值标签在点的上、下、右、左
                                       //   四个候选位里自动避开标记点、已有标签、类目标签与轴线，标签带白底）
  "ylabel": "年发文量/篇",              // 可选：绘图区左上角轴标题
  "categories": ["2018", "2019", "2020"],
  "series": [ {"name": "入库论文", "values": [8, 14, 31]} ],  // 多系列=分组柱+图例
  "label_values": true,                // 可选：柱顶数值标签（默认开；密集时关掉）
  "note": "数据源：02-资料库/index.md 统计段"   // 可选：图底注
}

审计项（任一 FAIL 退出 1，PNG 仍写出供查看）：
  text-in-box       每个框内文字实际渲染宽高都在框内（宽留白 ≥5px、高留白 ≥3px；容器标题/底注同审）
  node×node         任意两个框不相交且间距 ≥4px
  group-containment 条目完全在容器内；容器之间不相交
  label×node/label×label 标签不压框（含容器）、不压其他标签（timeline 的年份标签、biblio 的数值与类目标签都是游离标签，同样受审）
  label×marker      折线图的数值标签不压任何系列的标记点
  text-in-canvas    全部元素（含游离标签）在画布内且留边（框 ≥8px、标签 ≥4px）
  font-size         节点文字 ≥20px、标签 ≥16px（逻辑像素）
  edge-through-node 边的每一段不穿过非源非目标的框
  term-consistency  forbidden_variants 里的词不出现在任何图内文字
  （timeline 事件文字超 4 行、阶段名超 2 行的截断，记在 text-in-box 下）

通用字段：forbidden_variants（出现在任何文字里即 FAIL）。图题由图外的文档提供，脚本不画图题。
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
PHASE_FILLS = [(247, 233, 229), (233, 238, 246), (235, 243, 236)]   # 时间线阶段底色（浅红/浅蓝/浅绿轮换）
SPEC_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError)   # spec 形态错误：统一成一行报错、退出码 3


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
    print("[font] WARN 未找到中文字体，中文可能显示为方块；安装 fonts-noto-cjk 后重跑", file=sys.stderr)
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
        self.phases: list = []           # 时间线阶段底色分段：(x0, x1, 色序号, 名称)
        self.label_bgs: list = []        # 需要垫白底的游离标签（折线数值标签、时间线年份标签）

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
        rows = [wrap_text(fonts[fs_leaf], t, (leaf_w - 2 * box_pad - 8) * SCALE)[:2] for t in lst]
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

    root_lines = wrap_text(fonts[fs_node], root_text, (root_box_w - 24) * SCALE)[:3]
    rb = Box(56, y0 + (fig.h - 2 * y0) / 2 - root_h / 2, root_box_w, root_h,
             root_lines, fs_node, kind="root")
    rb.meta["id"] = "__root__"
    fig.add_box(rb)

    bx = 56 + root_box_w + col_gap
    branch_boxes = []
    for i, ch in enumerate(children):
        lines = wrap_text(fonts[fs_node], ch.get("name", ""), (branch_w - 2 * box_pad - 8) * SCALE)[:2]
        bh = branch_hs[i]
        bb = Box(bx, branch_y[i], branch_w, bh, lines, fs_node, kind="branch",
                 meta={"id": f"b{i}", "color": i,
                       "tag": ch.get("tag", "") if isinstance(ch, dict) else ""})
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
                     fs_node, kind="branch", meta={"id": f"b{idx}", "color": idx,
                                                   "tag": ch.get("tag", "") if isinstance(ch, dict) else ""})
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
    fs_title, fs_item = 26, 22
    groups = spec.get("groups", [])
    per_row = spec.get("per_row", 1 if spec.get("layout", "column") == "column" else 2)
    per_row = max(1, min(per_row, 2))   # 横排最多 2 组，保证每组有足够列宽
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
            lines = wrap_text(fonts[fs_item], it, (iw - 16) * SCALE)[:2]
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
        wrapped = [wrap_text(fonts[fs_item], it, (col_w - 2 * pad - 16) * SCALE)[:2]
                   for it in g.get("items", [])]
        ihs = [len(lines) * (fs_item + 6) + 14 for lines in wrapped]
        gh = 48 + sum(ihs) + item_gap * max(0, len(ihs) - 1) + pad
        if g.get("output"):
            gh += fs_item + item_gap + 8
        group_hs.append(max(gh, 80))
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
            lines = wrap_text(fonts[fs_item], it, (col_w - 2 * pad - 16) * SCALE)[:2]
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
            lines = wrap_text(fonts[fs_item], text, (iw - 16) * SCALE)[:1]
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
            lines = wrap_text(fonts[fs], n["text"], (nw - 2 * pad - 8) * SCALE)[:3]
            maxh = max(maxh, len(lines) * (fs + 6) + 2 * pad)
        x0 = 56 + (usable - (len(items) * nw + (len(items) - 1) * gap_x)) // 2
        for k, n in enumerate(items):
            lines = wrap_text(fonts[fs], n["text"], (nw - 2 * pad - 8) * SCALE)[:3]
            b = Box(x0 + k * (nw + gap_x), y, nw, maxh, lines, fs, meta={"id": n["id"]})
            fig.add_box(b)
            by_id[n["id"]] = b
        y += maxh + gap_y
    fig.h = y - gap_y + 50
    for e in spec.get("edges", []):
        fig.edges.append(Edge(by_id[e[0]], by_id[e[1]], e[2] if len(e) > 2 else ""))
    fig.w = CANVAS_W
    return fig


def _year_of(ev: dict):
    try:
        y = float(str(ev.get("year", "")).strip())
    except ValueError:
        return None
    return y if math.isfinite(y) else None


def layout_timeline(spec: dict, fonts: dict) -> Fig:
    """横向时间轴 + 里程碑。默认等距；给 phases 或 scale=year 时事件按年份比例定位（年份范围取
    事件年份与阶段起止的并集），同侧卡片相撞时自动错行，卡宽在 140–300px 之间（密集时靠错行，
    不压到 140px 以下）。"""
    fig = Fig()
    fs = 22
    events = spec.get("events", [])
    phases = spec.get("phases")
    if phases is None:
        phases = []
    if not isinstance(events, list) or not isinstance(phases, list):
        raise ValueError("timeline 的 events 与 phases 须为数组")
    if not events:
        raise ValueError("timeline 至少需要一个事件（events 为空）")
    n = max(1, len(events))
    years = [_year_of(e) for e in events]
    scale = spec.get("scale", "year" if phases else "index")
    if scale not in ("year", "index"):
        raise ValueError("timeline 的 scale 只能是 year 或 index")
    if phases and scale != "year":
        raise ValueError("timeline 给了 phases 就要按年份比例定位：请去掉 scale: index")
    bad = [i + 1 for i, y in enumerate(years) if y is None]
    if bad and scale == "year":
        raise ValueError(f"timeline 第 {bad[:3]} 个事件的 year 不是数值，无法按年份定位")
    if bad:
        print(f"[draw] WARN timeline 第 {bad[:3]} 个事件的 year 缺失或非数值，按等距定位", file=sys.stderr)
    spans = []
    for p in phases:
        try:
            a, b = float(p.get("from")), float(p.get("to"))
        except (TypeError, ValueError):
            raise ValueError("timeline 的 phases 每段都须给出数值型 from 与 to 年份") from None
        if not (math.isfinite(a) and math.isfinite(b) and b > a):
            raise ValueError("timeline 的 phases 每段须满足 from < to")
        spans.append((a, b))
    for (a1, b1), (a2, _b2) in zip(spans, spans[1:]):
        if a2 < b1:
            raise ValueError("timeline 的 phases 须按时间递增且互不重叠")

    all_y = [y for y in years if y is not None] + [v for ab in spans for v in ab]
    proportional = scale == "year" and len(all_y) > 0 and max(all_y) > min(all_y)
    if scale == "year" and not proportional and not bad:
        print("[draw] WARN timeline 全部事件年份相同且无 phases，无法按年份比例定位，改用等距定位", file=sys.stderr)
    x0, x1 = 90, CANVAS_W - 90
    step = (x1 - x0) / max(1, n - 1) if n > 1 else (x1 - x0)
    lo, hi = (min(all_y), max(all_y)) if proportional else (0.0, 1.0)

    def year_to_x(y: float) -> float:
        return x0 + (x1 - x0) * (y - lo) / (hi - lo)

    if proportional:
        cxs = [year_to_x(y) if y is not None else x0 for y in years]
        card_w = min(300, max(140, (x1 - x0) / n - 24))
    else:
        cxs = [x0 + i * step if n > 1 else (x0 + x1) / 2 for i in range(n)]
        card_w = min(300, max(140, step - 24)) if n > 1 else 360   # 密集时靠错行而不靠压窄卡片

    stub, row_h, top = 70, 176, 80        # 轴到首行卡片的距离（留出两层年份标签）；每行卡位高度；阶段名区高度
    fig.timeline_truncated, fig.phase_truncated = [], []
    prep = []
    for i, ev in enumerate(events):
        all_lines = wrap_text(fonts[fs], ev.get("text", ""), (card_w - 20) * SCALE)   # 字体为超采样，宽度同步放大
        lines = all_lines[:4]               # 最多 4 行；超出即审计 FAIL，不静默截断
        if len(all_lines) > 4:
            fig.timeline_truncated.append(ev.get("text", ""))
        bx = max(20, min(cxs[i] - card_w / 2, CANVAS_W - card_w - 20))   # 首尾卡片夹回画布内
        prep.append([i, ev, cxs[i], bx, lines, len(lines) * (fs + 6) + 46, i % 2 == 0, 0])
    # 同侧卡片横向相撞时错行：从左到右，放进该侧第一个放得下的行（行号越大离轴越远）
    last_right: dict = {True: [], False: []}
    n_rows: dict = {True: 0, False: 0}
    for it in sorted(prep, key=lambda t: t[3]):
        lane, bx, up = last_right[it[6]], it[3], it[6]
        row = 0
        while row < len(lane) and bx < lane[row] + 12:
            row += 1
        if row == len(lane):
            lane.append(bx + card_w)
        else:
            lane[row] = bx + card_w
        it[7] = row
        n_rows[up] = max(n_rows[up], row + 1)
    axis_y = max(330, top + stub + n_rows[True] * row_h)
    fig.h = max(620, axis_y + stub + n_rows[False] * row_h + 20)
    fig.timeline_axis = axis_y
    f_year = load_font(20)
    year_rects: list = []                    # 已放下的年份标签，供后来的避让
    year_pos: dict = {}                      # 已标过的年份及其横坐标：同年同位的重复标签只留一个
    for (i, ev, cx, bx, lines, h, up, row) in prep:
        by = axis_y - stub - row * row_h - h if up else axis_y + stub + row * row_h
        fig.add_box(Box(bx, by, card_w, h, lines, fs, kind="event",
                        meta={"id": f"e{i}", "year": ev.get("year", ""), "ref": ev.get("ref", ""),
                              "up": up, "cx": cx}))          # cx 取真实时间位置，引线与圆点按它画
        raw_year = ev.get("year")
        ytxt = "" if raw_year is None else str(raw_year)
        tw, th = text_size(f_year, ytxt)
        lw, lh = tw / SCALE, th / SCALE
        if ytxt in year_pos and abs(year_pos[ytxt] - cx) < 24:
            continue                          # 同一年同一位置的第二个事件：只留圆点，不叠字
        base = axis_y - 32 if up else axis_y + 10
        far = base - 22 if up else base + 22  # 同侧相邻年份错不开时再挪远一层
        item = None
        for (lx, ly) in ((cx + 8, base), (cx - 8 - lw, base), (cx + 8, far), (cx - 8 - lw, far)):
            if lx < 4 or lx + lw > CANVAS_W - 4:
                continue
            rect = (lx - 2, ly - 2, lx + lw + 2, ly + lh + 2)
            if any(rects_overlap(rect, r) for r in year_rects):
                continue
            item = (lx, ly, lw, lh, ytxt, 20)
            year_rects.append(rect)
            break
        if item is None:
            item = (cx + 8, base, lw, lh, ytxt, 20)   # 四个位置都被占：照放，由审计报 label×label
        year_pos[ytxt] = cx
        fig.labels.append(item)
        fig.label_bgs.append(item)           # 年份标签垫白底：相邻引线从它后面穿过时不压字

    # 阶段底色：按起止年份比例定位；触及年份范围两端的阶段铺到轴的两端
    if phases:
        ax_l, ax_r = x0 - 60, CANVAS_W - 20
        f_phase = load_font(18)
        for i, (a, b) in enumerate(spans):
            name = str(phases[i].get("name", ""))
            bx0 = ax_l if a <= lo else max(ax_l, year_to_x(a))
            bx1 = ax_r if b >= hi else min(ax_r, year_to_x(b))
            if bx1 - bx0 < 24:
                raise ValueError(f"timeline 的阶段「{name}」在轴上不足 24 像素宽，请合并阶段或调整起止年份")
            fig.phases.append((bx0, bx1, i, name))
            all_lines = wrap_text(f_phase, name, (int(bx1 - bx0) - 16) * SCALE)
            lines = all_lines[:2]             # 阶段名最多 2 行；超出即审计 FAIL
            if len(all_lines) > 2:
                fig.phase_truncated.append(name)
            for li, ln in enumerate(lines):
                tw, th = text_size(f_phase, ln)
                fig.labels.append((bx0 + (bx1 - bx0) / 2 - tw / SCALE / 2, 14 + li * (18 + 6),
                                   tw / SCALE, th / SCALE, ln, 18))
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
    side_wrapped = [[wrap_text(fonts[fs_item], it, (col_w - 2 * pad - 16) * SCALE)[:2]
                     for it in side.get("items", [])] for side in sides]
    for i, side in enumerate(sides):
        gx = 56 + i * (col_w + 80)
        wrapped = side_wrapped[i]
        ihs = [len(lines) * (fs_item + 6) + 14 for lines in wrapped]
        gh = 48 + sum(ihs) + gap * max(0, len(ihs) - 1) + pad
        gb = Box(gx, y, col_w, max(gh, 80), [], fs_title, kind="group",
                 meta={"id": f"side{i}", "title": side.get("title", ""), "contrast": True})
        fig.containers.append(gb)
        boxes.append(gb)
        iy = y + 48
        for j, lines in enumerate(wrapped):
            ih = ihs[j]
            fig.add_box(Box(gx + pad, iy, col_w - 2 * pad, ih, lines, fs_item,
                            meta={"id": f"s{i}i{j}"}))
            iy += ih + gap
    fig.h = y + max(b.h for b in boxes) + 60
    center = spec.get("center")
    if center:
        lines = wrap_text(fonts[fs_item], center, 64 * SCALE)[:4]
        h = len(lines) * (fs_item + 8) + 20
        fig.labels.append((56 + col_w + 8, y + 40, 64, h, "\n".join(lines), fs_item))
        fig.h = max(fig.h, y + 40 + h + 12)   # 中缝标题也算进画布高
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
    raw_cats = spec.get("categories", [])
    if not isinstance(raw_cats, list) or not all(isinstance(c, str) for c in raw_cats):
        raise ValueError("biblio 的 categories 须为字符串数组")
    cats = list(raw_cats)
    series = spec.get("series", [])
    if not cats or not series:
        raise ValueError("biblio 需要非空 categories 与 series")
    if not isinstance(series, list):
        raise ValueError("biblio 的 series 须为数组")
    for s in series:
        if not isinstance(s, dict) or not isinstance(s.get("values"), list):
            raise ValueError("biblio 的 series 每项须含 values 数组")
        for v in s["values"]:
            if v is None:          # 折线图允许 None 表示缺失点
                continue
            try:
                float(v)
            except (TypeError, ValueError):
                raise ValueError(f"biblio 的 series 值须为数值或 null：{v!r}") from None

    vmax = max(_fval(v) for s in series for v in s.get("values", [])) or 1.0
    nice_max = _nice_ceil(vmax)
    left, right, top, bottom = 200, 56, 96, 140
    plot_h = 520
    axis_y = top + plot_h
    fig.h = axis_y + bottom
    ns = len(series)
    n = len(cats)
    slot_w = (CANVAS_W - left - right) / n
    crowded = (slot_w - 20 - 10 * (ns - 1)) / ns < 24
    inner_gap = 6 if crowded else 10          # 类目太密时缩组内间距，保证柱不越出槽位
    bar_w = min(140 if ns == 1 else 88,
                max(6, (slot_w - 20 - inner_gap * (ns - 1)) / ns))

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
    # 柱或折线 + 数值标签 + 类目标签
    chart = spec.get("chart", "bar")
    if chart not in ("bar", "line"):
        raise ValueError("biblio 的 chart 只能是 bar 或 line")
    label_values = spec.get("label_values", True)
    val_labels: list = []                   # 折线数值标签的位置，渲染时垫白底
    markers: list = []                      # 折线标记点 (x, y, 系列号)：标签避让与 label×marker 审计用
    f_val, f_cat = load_font(fs_val), load_font(fs_cat)
    cat_items: list = []                    # 类目标签先算位置，作为数值标签的避让障碍，循环后再登记
    for ci, cat in enumerate(cats):
        lines = wrap_text(f_cat, cat, (int(slot_w) - 8) * SCALE)[:2]
        for li, ln in enumerate(lines):
            tw, th = text_size(f_cat, ln)
            cat_items.append((left + ci * slot_w + slot_w / 2 - tw / SCALE / 2,
                              axis_y + 14 + li * (fs_cat + 6), tw // SCALE, th // SCALE, ln, fs_cat))
    placed: list = [(lx - 2, ly - 2, lx + lw + 2, ly + lh + 2)      # 障碍：已有游离标签（刻度、轴题、图例）与类目标签
                    for (lx, ly, lw, lh, _t, _fs) in fig.labels + cat_items]
    placed.append((left - 10, axis_y - 3, CANVAS_W - right + 10, axis_y + 3))   # 轴线也是障碍：标签不骑线
    if chart == "line":
        for si, s in enumerate(series):
            vals = s.get("values", [])
            for ci in range(n):
                if ci < len(vals) and vals[ci] is not None:
                    markers.append((left + ci * slot_w + slot_w / 2,
                                    axis_y - min(plot_h, plot_h * max(0.0, _fval(vals[ci])) / nice_max), si))

    def _place_label(cx, cy, tw, th, prefer_below):
        """数值标签四个候选位置（上、下、右、左），取第一个不压任何标记点、不压已放标签的。"""
        lw, lh = tw / SCALE, th / SCALE
        cands = [(cx - lw / 2, cy - lh - 12), (cx - lw / 2, cy + 12),
                 (cx + 12, cy - lh / 2), (cx - 12 - lw, cy - lh / 2)]
        order = (1, 0, 2, 3) if prefer_below else (0, 1, 2, 3)
        for k in order:
            lx, ly = cands[k]
            rect = (lx - 2, ly - 2, lx + lw + 2, ly + lh + 2)
            if any(rects_overlap(rect, (mx - 9, my - 9, mx + 9, my + 9))
                   for (mx, my, _ms) in markers if (mx, my) != (cx, cy)):
                continue
            if any(rects_overlap(rect, r) for r in placed):
                continue
            placed.append(rect)
            return lx, ly
        lx, ly = cands[order[0]]
        placed.append((lx - 2, ly - 2, lx + lw + 2, ly + lh + 2))
        return lx, ly

    for ci, cat in enumerate(cats):
        x0 = left + ci * slot_w + (slot_w - (ns * bar_w + (ns - 1) * inner_gap)) / 2
        for si, s in enumerate(series):
            vals = s.get("values", [])
            if chart == "line" and (ci >= len(vals) or vals[ci] is None):
                continue                      # 折线缺值：留空断开
            v = _fval(vals[ci]) if ci < len(vals) else 0.0
            v = max(0.0, v)                   # 计数不为负，防脏数据把柱画到轴下
            h = min(plot_h, plot_h * v / nice_max)
            if chart == "bar":
                bx = x0 + si * (bar_w + inner_gap)
                fig.add_box(Box(bx, axis_y - h, bar_w, max(h, 2), [], fs_cat, kind="bar",
                                meta={"id": f"c{ci}s{si}", "value": v, "color": si}))
            if label_values:
                txt = _fmt_val(v)
                tw, th = text_size(f_val, txt)
                if chart == "bar":
                    lx, ly = x0 + si * (bar_w + inner_gap) + bar_w / 2 - tw / SCALE / 2, axis_y - h - th / SCALE - 8
                else:
                    # 上、下、右、左四个候选位置里挑不压标记点的；奇数系列优先放下方
                    lx, ly = _place_label(left + ci * slot_w + slot_w / 2, axis_y - h, tw, th, si % 2 == 1)
                    val_labels.append((lx, ly, txt))
                fig.labels.append((lx, ly, tw // SCALE, th // SCALE, txt, fs_val))
    fig.labels.extend(cat_items)
    # 折线点列：每系列一段连续点，缺值处断开
    points: list[tuple[int, list]] = []
    if chart == "line":
        for si, s in enumerate(series):
            run: list = []
            vals = s.get("values", [])
            for ci in range(n):
                if ci < len(vals) and vals[ci] is not None:
                    run.append((left + ci * slot_w + slot_w / 2,
                                axis_y - min(plot_h, plot_h * max(0.0, _fval(vals[ci])) / nice_max)))
                else:
                    if run:
                        points.append((si, run))
                    run = []
            if run:
                points.append((si, run))
    # 图底注
    note = spec.get("note", "")
    if note:
        f = load_font(fs_note)
        lines = wrap_text(f, note, (CANVAS_W - left - 40) * SCALE)[:2]
        for li, ln in enumerate(lines):
            tw, th = text_size(f, ln)
            fig.labels.append((left, fig.h - 46 + li * (fs_note + 8),
                               tw // SCALE, th // SCALE, ln, fs_note))
    fig.biblio = {"axis_y": axis_y, "left": left, "right": CANVAS_W - right,
                  "tick_ys": tick_ys, "legend": legend, "chart": chart, "points": points,
                  "value_labels": val_labels, "markers": markers}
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

    # 时间线阶段底色（画在最下层；阶段名是游离标签，布局时已记入 fig.labels 供审计）
    for (px0, px1, ci, _name) in getattr(fig, "phases", []):
        d.rectangle([S(px0), S(8), S(px1), S(fig.h - 16)], fill=PHASE_FILLS[ci % len(PHASE_FILLS)])
        if ci > 0:
            d.line([S(px0), S(8), S(px0), S(fig.h - 16)], fill="white", width=S(3))

    # 容器
    for gb in fig.containers:
        x0, y0, x1, y1 = gb.rect
        d.rounded_rectangle([S(x0), S(y0), S(x1), S(y1)], radius=S(10),
                            fill=PALETTE["frame_fill"], outline=PALETTE["frame"], width=S(2))
        title = gb.meta.get("title", "")
        if title:
            f = load_font(26, bold=True)
            lines = wrap_text(f, title, (gb.w - 2 * 14) * SCALE)[:1]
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
            lines = wrap_text(fo, outp, (gb.w - 2 * 14) * SCALE)[:1]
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
        line_chart = biblio.get("chart") == "line"
        for (sx, sy, si) in biblio["legend"]:
            c = PALETTE["branch"][si % len(PALETTE["branch"])]
            if line_chart:      # 折线图例：短线加圆点
                d.line([S(sx), S(sy + 12), S(sx + 24), S(sy + 12)], fill=c, width=S(3))
                d.ellipse([S(sx + 12 - 5), S(sy + 12 - 5), S(sx + 12 + 5), S(sy + 12 + 5)], fill=c)
            else:
                d.rectangle([S(sx), S(sy), S(sx + 24), S(sy + 24)], fill=c)
        if line_chart:          # 折线与标记点（缺值处已断开）
            for si, pts in biblio["points"]:
                c = PALETTE["branch"][si % len(PALETTE["branch"])]
                if len(pts) > 1:              # 孤立点只画标记
                    d.line([(S(x), S(y)) for x, y in pts], fill=c, width=S(3))
                for (x, y) in pts:
                    d.ellipse([S(x - 6), S(y - 6), S(x + 6), S(y + 6)], fill=c, outline="white", width=S(2))

    # 时间线引线（画在卡片下层：多行错位时引线从后排卡片后面穿过，不压字）
    evs = [b for b in fig.boxes if b.kind == "event"]
    if evs:
        t_axis = getattr(fig, "timeline_axis", 330)
        for b in evs:
            y_tip = b.y + b.h if b.meta["up"] else b.y
            d.line([S(b.meta["cx"]), S(y_tip), S(b.meta["cx"]), S(t_axis)], fill=PALETTE["grid"], width=S(2))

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

    # 时间轴（引线已在卡片下层画过）
    evs = [b for b in fig.boxes if b.kind == "event"]
    if evs:
        axis_y = getattr(fig, "timeline_axis", 330)
        d.line([S(60), S(axis_y), S(fig.w - 60), S(axis_y)], fill=PALETTE["frame"], width=S(3))
        for b in evs:
            cx = b.meta["cx"]
            d.ellipse([S(cx - 5), S(axis_y - 5), S(cx + 5), S(axis_y + 5)],
                      fill=PALETTE["branch"][0])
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

    vl = set((biblio or {}).get("value_labels", [])) | {(l[0], l[1], l[4]) for l in getattr(fig, "label_bgs", [])}
    for (lx, ly, lw, lh, text, fsz) in fig.labels:
        if (lx, ly, text) not in [(b.x, b.y, "\n".join(b.text_lines)) for b in fig.boxes]:
            if (lx, ly, text) in vl:      # 折线数值标签垫白底，不被折线穿过
                d.rectangle([S(lx - 3), S(ly - 2), S(lx + lw + 3), S(ly + lh + 2)], fill="white")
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

    def lab(b, n=12) -> str:
        if b.text_lines:
            return b.text_lines[0][:n]
        return (b.meta.get("title") or b.meta.get("tag") or b.kind)[:n]

    # text-in-box（重算文字尺寸：单行宽不越界、总高不溢出；容器标题/底注同审）
    for b in fig.boxes + fig.containers:
        f = load_font(b.font_size)
        total_h = sum(text_size(f, ln)[1] for ln in b.text_lines) / SCALE \
            + 8 * max(0, len(b.text_lines) - 1)
        for ln in b.text_lines:
            tw, th = text_size(f, ln)
            if tw / SCALE > b.w - 10:
                rec("text-in-box", False, f"框「{lab(b, 18)}」文字超宽 {tw/SCALE:.0f}>{b.w-10}")
        if b.text_lines and total_h > b.h - 6:
            rec("text-in-box", False, f"框「{lab(b, 18)}」文字总高 {total_h:.0f} > 框高 {b.h-6:.0f}")
        title = b.meta.get("title", "")
        if title:
            ft = load_font(26, bold=True)
            tw, _ = text_size(ft, title)
            if tw / SCALE > b.w - 28:
                rec("text-in-box", False, f"容器标题「{title[:18]}」超出容器宽")
        outp = b.meta.get("output", "")
        if outp:
            fo = load_font(19)
            tw, _ = text_size(fo, outp)
            if tw / SCALE > b.w - 28:
                rec("text-in-box", False, f"容器底注「{outp[:18]}」超出容器宽")
    # node×node
    allb = fig.boxes
    for i in range(len(allb)):
        for j in range(i + 1, len(allb)):
            if rects_overlap(allb[i].rect, allb[j].rect, pad=4):
                rec("node×node", False, f"「{lab(allb[i])}」与「{lab(allb[j])}」重叠")
    # group-containment
    for gb in fig.containers:
        inner = [b for b in fig.boxes
                 if gb.x - 1 <= b.x and gb.y - 1 <= b.y
                 and b.x + b.w <= gb.x + gb.w + 1 and b.y + b.h <= gb.y + gb.h + 1]
        for b in fig.boxes:
            near = (gb.x - 2 <= b.x <= gb.x + gb.w and gb.y - 2 <= b.y <= gb.y + gb.h)
            if near and b not in inner:
                rec("group-containment", False, f"条目「{lab(b)}」跨出容器")
    for i in range(len(fig.containers)):
        for j in range(i + 1, len(fig.containers)):
            if rects_overlap(fig.containers[i].rect, fig.containers[j].rect):
                rec("group-containment", False, "容器相交")
    # label×node / label×label
    for (lx, ly, lw, lh, text, _) in fig.labels:
        lr = (lx - 2, ly - 2, lx + lw + 2, ly + lh + 2)
        for b in fig.boxes + fig.containers:
            if rects_overlap(lr, b.rect):
                rec("label×node", False, f"标签「{text[:10]}」压框「{lab(b, 10)}」")
        for (lx2, ly2, lw2, lh2, t2, _) in fig.labels:
            if (lx2, ly2, t2) != (lx, ly, text) and rects_overlap(lr, (lx2, ly2, lx2 + lw2, ly2 + lh2)):
                rec("label×label", False, f"标签「{text[:10]}」与「{t2[:10]}」重叠")
    # label×marker（折线图数值标签不得盖住任何系列的标记点）
    bib = getattr(fig, "biblio", None)
    if bib:
        for (mx, my, _si) in bib.get("markers", []):
            mr = (mx - 9, my - 9, mx + 9, my + 9)
            for (lx, ly, lw, lh, text, _) in fig.labels:
                if rects_overlap((lx, ly, lx + lw, ly + lh), mr):
                    rec("label×marker", False, f"标签「{text[:10]}」压住折线标记点")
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
    # forbidden variants（框文字、游离标签、容器标题/底注、阶段名与边标注都要扫）
    drawn = list(fig.all_text) + [l[4] for l in fig.labels]
    drawn.extend(str(b.meta.get("tag", "")) for b in fig.boxes if b.meta.get("tag"))
    for gb in fig.containers:
        drawn.extend(str(gb.meta.get(k, "")) for k in ("title", "tag", "output"))
    drawn.extend(p[3] for p in getattr(fig, "phases", []) if len(p) > 3)
    drawn.extend(e.label for e in fig.edges if e.label)
    for w in spec.get("forbidden_variants", []):
        for t in drawn:
            if w in t:
                rec("term-consistency", False, f"禁用变体词「{w}」出现在图中")
    # timeline 文字截断：静默丢字比排版溢出更糟，直接 FAIL（事件超 4 行、阶段名超 2 行）
    for t in getattr(fig, "timeline_truncated", []):
        rec("text-in-box", False, f"时间线事件「{t[:16]}」文字超出 4 行被截断，请缩短文字")
    for t in getattr(fig, "phase_truncated", []):
        rec("text-in-box", False, f"时间线阶段名「{t[:16]}」超出 2 行被截断，请缩短阶段名或加宽阶段")
    return fails


def stretch_width(fig: Fig, min_w: int = CANVAS_W) -> None:
    """布局结果过窄时按比例展宽到 min_w（F07 要求成品 ≥1400px）。只拉伸 x 维，y 不动。"""
    if fig.w >= min_w:
        return
    if fig.w <= 0:
        raise ValueError("canvas_w 必须为正数")
    k = min_w / fig.w
    for b in fig.boxes + fig.containers:
        b.x, b.w = b.x * k, b.w * k
    for e in fig.edges:
        if e.route:
            e.route = [(x * k, y) for (x, y) in e.route]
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
    try:
        with open(args.spec, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"[draw] spec 读不了：{e}", file=sys.stderr)
        return 3
    if not isinstance(spec, dict):
        print("[draw] spec 读不了：顶层须是 JSON 对象", file=sys.stderr)
        return 3
    fonts = {}
    for s in (26, 24, 22, 20, 18, 17):
        fonts[s] = load_font(s)
    t = spec.get("type")
    try:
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
    except SPEC_ERRORS as e:                   # spec 不合法：一行报错代替 traceback（与"未知 type"同处置）
        print(f"[draw] spec 错误：{type(e).__name__}: {e}", file=sys.stderr)
        return 3
    try:
        stretch_width(fig)
    except OSError as e:
        print(f"[draw] 输出写不了：{e}", file=sys.stderr)
        return 4
    except SPEC_ERRORS as e:
        print(f"[draw] spec 错误：{type(e).__name__}: {e}", file=sys.stderr)
        return 3
    try:
        render(fig, args.out, spec)
    except (OSError, ValueError) as e:        # 保存失败（含扩展名不认识）是输出问题，不是 spec 的错
        print(f"[draw] 输出写不了：{e}", file=sys.stderr)
        return 4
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
                  "label×label", "label×marker", "text-in-canvas", "font-size", "edge-through-node",
                  "term-consistency"]
    failed_names = {name for name, _, _ in fails}
    header = [f"{c}: {'FAIL' if c in failed_names else 'PASS'}" for c in all_checks]
    try:
        with open(args.out + ".audit.txt", "w", encoding="utf-8") as fh:
            fh.write("\n".join(header + [""] + report))
            fh.write(f"\n画布 {int(fig.w)}x{int(fig.h)} 逻辑px；输出 {args.out}\n")
    except OSError as e:
        print(f"[draw] 审计文件写不了：{e}", file=sys.stderr)
        return 4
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

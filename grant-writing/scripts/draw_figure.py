"""用 PIL 绘制科研项目申请书的中文框架图 / 流程图 / 技术路线图，内置重叠审计，任一项失败即退出 1。

用法: .venv/bin/python scripts/draw_figure.py <spec.json> <out.png>
      写入 <out.png> 与 <out.png>.audit.txt>（逐项审计 PASS/FAIL，末尾可追加视觉自检记录）。

spec.json 四种类型（画法与字段以本 docstring 为准，详见 references/figures.md）：

1) type = "framework"  —— 研究框架图 / 总体架构图（分组容器 = 研究内容，条目 = 模块）
{
  "type": "framework",
  "title": "异构融合智能系统总体研究框架",        // 可选；仅 show_title=true 时画在顶部
  "show_title": false,                           // 默认 false：图注在文档里，图内不重复
  "layout": "row",                              // row（分组横排，≤4 组自动 2×2，"per_row" 可改）| column（5–6 组竖排）
  "bands": {"name": "科学问题与需求输入", "items": ["多厂商异构算力", "集群动态负载"]},
  "groups": [
    {"id": "g1", "title": "研究内容1  统一中间表示与符号成本", "tag": "编译期",
     "items": ["1.1 统一IR与语义契约", "1.2 两层编译与等价锚点"],
     "output": "统一IR + 符号成本系数"}          // tag 画在标题条右侧；output 画在容器底部小条
  ],
  "edges": [["g1", "g2", "成本系数"], ["g2", "g3"], ["g1", "g4", "内存预算"]],
  "footer": {"name": "验证载体", "items": ["软件栈原型", "集群调度原型"]},
  "forbidden_variants": ["系统栈", "平台"]        // 可选：出现在任何文字里即 FAIL
}
   边路由：column 下相邻分组走中轴；非相邻分组走左侧专用 lane（标签竖排）；非末组→footer 走右侧 lane。
           row 下相邻分组走组间空隙；非相邻走顶部专用 arc lane；标签横排在水平段上。
   lane/arc 只在需要时预留，预留区域无任何框，因此不会穿框。

2) type = "flow"  —— 技术路线图 / 流程图（沿用 paper-reader 的两种布局，画布宽固定 1400）
{
  "type": "flow", "title": "…", "lanes": ["内存管理路径", "执行路径"],   // 有 lanes 即泳道布局
  "nodes": [ {"id": "a", "text": "…", "level": 0, "span": true},
             {"id": "b", "text": "…", "level": 1, "lane": 0} ],      // 无 lanes 时用 level/col
  "edges": [["a", "b"], ["a", "c", "边上标签"]]
}

3) type = "gantt"  —— 研究周期甘特图（月份横轴 + 阶段条 + 里程碑，画布逻辑宽 1400，与 framework 一致）
{
  "type": "gantt",
  "title": "研究周期与进度安排",                 // 可选；仅 show_title=true 时画顶部
  "show_title": false,
  "total_months": 36,
  "rows": [
    {"label": "第1阶段 方案与中间表示", "start": 1, "end": 8,
     "tag": "研究内容1", "outputs": ["统一IR原型", "语义契约"]},   // tag 可省；outputs 可省
    {"label": "第2阶段 初版原型与功能验证", "start": 9, "end": 18, "outputs": ["原型v1"]}
  ],
  "milestones": [{"month": 18, "label": "中期检查"}]   // 可省
}
   顶部月份横轴每 6 个月一个刻度+数字（数字即「第 N 月」含义，不另加文字解释），轴标题「月份」；
   每 row 一条水平阶段条：label 画在左侧固定宽标签列，tag 画在条内左端小字，outputs 画在条内
   （放不下单行则条内折行），均不溢出；里程碑画在轴下方专用窄道（菱形 + 短标签）。
   相邻阶段条深/浅填充交替（#4477AA / #B0C4DE 量级，灰度亮度差明显），条带描边 ≥2px，
   条内文字深条用白、浅条用深色。参数校验违反（rows >8、outputs >3、label >16 字、
   不满足 1 ≤ start < end ≤ total_months）直接报错退出，属参数错误而非审计 FAIL。

4) type = "route"  —— 项目研究技术路线图 / 总体框图（自上而下：总目标 → 科学问题 → 研究内容模块 → 预期产出）
{
  "type": "route", "title": "…", "show_title": false,
  "objective": "揭示高温高湿环境下涂层的损伤机制并建立寿命预测方法",      // 必填，≤40 字，顶部通栏（深蓝底白字）
  "questions": [                                                        // 2–3 条，橙色条带，画在模块上方
    {"id": "q1", "text": "科学问题1  涂层损伤演化机制", "spans": ["m1", "m2"]},   // 陈述句，text ≤20 字；spans = 条带横跨的模块 id
    {"id": "q2", "text": "科学问题2  环境因素耦合机制", "spans": ["m2"]}
  ],
  "modules": [                                                          // ≥2 个（≤8）：≤4 个一行，5–8 个两行，"per_row" 可改
    {"id": "m1", "title": "研究内容1  损伤环境调研",                      // title ≤15 字
     "items": ["典型工况调研", "失效件形貌分析", "微区缺陷表征"],           // 2–4 条，每条 ≤20 字，自动加 ①②③④ 步骤编号
     "output": "损伤图谱与失效数据集"}                                    // 必填的可交付物，≤24 字，蓝底白字
  ],
  "steps": [["m1", "m2", "损伤谱"], ["m2", "m3", "演化机理"]],            // 模块间箭头，label 必填 ≤12 字
  "footer": {"name": "预期产出", "items": ["机理模型一套", "预测软件原型"]},
  "forbidden_variants": ["系统栈", "平台"]
}
   条带宽度 = 所 spans 模块容器的 x 范围：spans 相同的上下叠放，不同的按区间着色分层（宽的在上、窄的贴近模块），
   同层互不相交。steps：同行相邻走容器间空隙（标签在线上方）；第 0 行内非相邻走顶部 arc lane；跨行、非首行内非相邻
   走行间隙（标签压在水平段上，沿线滑动避让其他边）。标签超过 6 字、条目/产出超过一行宽时匀称折成两行。
   模块越多每行字数越少（4 个模块时条目约 7 字/行，宜 ≤12 字）；两行布局时条带仍在顶部、按模块 x 范围对齐。

审计项（任一 FAIL 退出 1，PNG 仍写出供查看）：
  text-in-box      每个框内文字实际渲染宽高都在框内（留白 ≥ 8px）
  node×node        任意两个框不相交且间距 ≥ 6px（边标签压框、标签互压也并入本项报告）
  group-containment 条目完全在容器内；容器之间、容器与 band 不相交
  label×edge  边标签不压其他边
  edge-through-node 边的每一段不穿过非源非目标的框
  text-in-canvas   全部元素在画布内且留边 ≥ 8px
  font-size        节点文字 ≥ 18px、标签 ≥ 14px（逻辑像素）
  term-consistency forbidden_variants 中的词不出现
  route-objective / route-questions / route-modules / route-steps   （仅 route）spec 形状与数量上限，越界即 FAIL：
                  objective 1–40 字；questions 2–3 条、text ≤20 字、spans 至少 1 个且全为存在的模块 id；
                  modules ≥2（≤8）、title ≤15 字、items 2–4 条（每条 ≤20 字）、output 必填且 ≤24 字；
                  科学问题只写陈述式名称；output 与 footer.items 只写方法/模型/平台/程序等可交付物；
                  footer 必填，items 与 modules 等数、同名同序；
                  steps 的 label 非空且 ≤12 字、两端为不同模块 id。端点不合法的 step 不画、spans 全无效的条带
                  横跨整行，照常渲染后由本项报错；modules 缺失/缺 id/id 重复属参数错误，直接退出 1。
  grayscale-safe  灰度打印安全：每个填充色与画布底色相对亮度差 ≥ 40/255，填充色与其上文字色
                  ≥ 60/255，gantt 的阶段条与里程碑、route 的 objective/科学问题条带/output 框有可分辨描边。
                  gantt / route 为硬性 FAIL 项（计入退出码）；
                  framework/flow 仅在 audit.txt 打一行「grayscale-safe: PASS/提示」
                  （提示 = 列出亮度差不足的颜色对），不影响退出码与渲染。
                  亮度用标准相对亮度公式（sRGB→线性→0.2126R+0.7152G+0.0722B），差值按 0–255 报告。

调试钩子（仅用于测试审计器）："__debug_shift": {"id": "x", "dx": 0, "dy": 0} 在布局后、审计前平移某元素。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SCALE = 2                      # 2x 超采样，缩小后文字更清晰
# 画布逻辑宽固定 1400：按 16cm 版心放置时 3.09 px/pt，于是 28px ≈ 9.1pt、22px ≈ 7.1pt，
# 是正文可读的下限；再小的字号印出来看不清，再大的画布同样字号就更小。
W_LOGICAL = 1400
PAD = 40
FS_NODE, FS_LABEL, FS_TITLE, FS_HEAD, FS_TAG = 28, 22, 36, 32, 22
INNER_PAD = 12                 # 文字距框边
LINE_GAP = 8
SIDE_W = 130                   # 侧 lane 宽（非相邻边走这里，竖排标签）
LABEL_PAD = 4
C_GROUP_FILL, C_GROUP_LINE = "#F5F8FC", "#3A5F8A"
C_TITLEBAR = "#DCE8F5"
C_BAND_FILL, C_BAND_LINE = "#FFF7E6", "#C8A24A"
C_FOOT_FILL, C_FOOT_LINE = "#EFF5EC", "#5B8C5A"
C_ITEM_FILL, C_ITEM_LINE = "#FFFFFF", "#6C8EBF"
C_EDGE, C_TEXT, C_LABEL_BG = "#555555", "#1A1A1A", "#FFFFFF"
C_OUTPUT_FILL, C_OUTPUT_LINE = "#F3EEF9", "#8E6BB5"
C_GANTT_DARK, C_GANTT_LIGHT = "#4477AA", "#B0C4DE"   # gantt 相邻阶段条交替填充（灰度亮度差明显）
C_GANTT_LINE = "#2B3A4A"                              # 阶段条深色描边
C_GMS_FILL, C_GMS_LINE = "#555555", "#1A1A1A"         # 里程碑菱形
# route 专用：所有填充与白底亮度差 ≥ 40/255、与其上文字 ≥ 60/255（route 的 grayscale-safe 为硬性 FAIL）
C_ROUTE_OBJ_FILL, C_ROUTE_OBJ_LINE = "#3A5F8A", "#2B3A4A"    # objective 通栏：深蓝底白字
C_ROUTE_Q_FILL, C_ROUTE_Q_LINE = "#F6D5A8", "#C8A24A"        # 科学问题条带：橙色系
C_ROUTE_MOD_FILL = "#DEE8F4"                                 # 模块容器
C_ROUTE_OUT_FILL, C_ROUTE_OUT_LINE = "#4A78B5", "#2B3A4A"    # 模块 output：蓝底白字
C_ROUTE_FOOT_FILL = "#D9E8D4"                                # footer 容器
ROUTE_LABEL_MAX_W = 140                                      # 边标签单行最大宽，更长的折成两行，免得组间空隙过宽
CIRCLED = "①②③④"                                           # 模块内工作项的步骤编号
FONT_REGULAR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def die(msg: str):
    print(f"[draw] 错误: {msg}", file=sys.stderr)
    sys.exit(1)


@dataclass
class El:
    """一个可审计的矩形元素。坐标为逻辑像素。"""
    id: str
    rect: list                      # [x0, y0, x1, y1]
    kind: str                       # band / band_item / group / item / node / label / title / output / lane_head
    text: str = ""
    lines: list = field(default_factory=list)
    font: object = None
    fill: str = "#FFFFFF"
    outline: str = "#999999"
    parent: str | None = None
    rotated: bool = False           # 竖排标签
    pad: int = 0                    # 文字距框边（审计用）
    text_color: str = C_TEXT        # 文字颜色（gantt 深条上用白字，其余默认深色）
    align_left: bool = False        # 强制左对齐（route 模块标题条；默认沿用工整居中/band 左对齐规则）


@dataclass
class Edge:
    src: str
    dst: str
    label: str
    pts: list = field(default_factory=list)     # 折线顶点
    label_el: El | None = None
    route: str = ""                              # center / side / arc / straight


class Audit:
    def __init__(self):
        self.items: list[tuple[str, bool, str]] = []

    def add(self, name: str, ok: bool, msg: str = ""):
        self.items.append((name, ok, msg))

    def failures(self):
        return [(n, m) for n, ok, m in self.items if not ok]

    def write(self, path: Path):
        lines = [f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {msg}" if msg else "") for name, ok, msg in self.items]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 几何工具
def inter(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def gap_lt(a, b, g):
    """两矩形间距（任一方向分离时的最近距离）小于 g。"""
    dx = max(0, max(a[0] - b[2], b[0] - a[2]))
    dy = max(0, max(a[1] - b[3], b[1] - a[3]))
    return (dx * dx + dy * dy) ** 0.5 < g


def contains(outer, inner, tol=0):
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def seg_hits_rect(p, q, r):
    """线段 p-q 与矩形 r（含边界）是否相交。"""
    x0, y0 = p
    x1, y1 = q
    if max(x0, x1) < r[0] or min(x0, x1) > r[2] or max(y0, y1) < r[1] or min(y0, y1) > r[3]:
        return False
    # 端点在矩形内
    for (x, y) in (p, q):
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return True
    # 与四条边相交
    def cross(a, b, c, d):
        def ccw(A, B, C):
            return (C[1] - A[1]) * (B[0] - A[0]) > (B[1] - A[1]) * (C[0] - A[0])
        return ccw(a, b, c) != ccw(a, b, d) and ccw(a, c, d) != ccw(b, c, d)
    corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
    for i in range(4):
        if cross(p, q, corners[i], corners[(i + 1) % 4]):
            return True
    return False


# ---------------------------------------------------------------- 字体与文字
def load_font(size: int, bold=False):
    for p, idx in ((FONT_BOLD if bold else FONT_REGULAR, 2),):
        if Path(p).exists():
            return ImageFont.truetype(p, size * SCALE, index=idx)
    try:
        import subprocess
        out = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans CJK SC"],
                             capture_output=True, text=True, check=True).stdout
        return ImageFont.truetype(out.strip(), size * SCALE)
    except Exception:
        die("找不到中文字体（Noto Sans CJK）")


def text_w(font, s: str) -> float:
    return font.getlength(s) / SCALE


def wrap(text: str, font, max_w: float) -> list[str]:
    """按逻辑像素宽折行：中文逐字、英文整词，超宽的英文长词硬切。"""
    lines, cur, cur_w = [], "", 0.0
    tokens, buf = [], ""
    for ch in text:
        if ord(ch) < 128 and not ch.isspace():
            buf += ch
        else:
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
    if buf:
        tokens.append(buf)
    for tk in tokens:
        w = text_w(font, tk)
        if tk == " ":
            if cur:
                cur += " "
                cur_w += w
            continue
        if w > max_w:                                  # 单个 token 比框还宽：逐字硬切
            for ch in tk:
                cw = text_w(font, ch)
                if cur_w + cw > max_w and cur:
                    lines.append(cur)
                    cur, cur_w = ch, cw
                else:
                    cur, cur_w = cur + ch, cur_w + cw
            continue
        if cur_w + w > max_w and cur:
            lines.append(cur)
            cur, cur_w = tk, w
        else:
            cur, cur_w = cur + tk, cur_w + w
    if cur or not lines:
        lines.append(cur)
    return lines


def block(text: str, font, fs: int, inner_w: float):
    """返回 (lines, line_h, total_h, max_line_w)。"""
    lines = wrap(text, font, inner_w) if text else [""]
    line_h = fs + LINE_GAP
    return lines, line_h, len(lines) * line_h, max(text_w(font, ln) for ln in lines)


def title_lines(text: str, font, max_w: float) -> list[str]:
    """分组标题折行：放不下时优先在「研究内容N」与名称之间的空格处断开，不在词中间断。"""
    if text_w(font, text) <= max_w:
        return [text]
    parts = re.split(r"\s+", text, maxsplit=1)
    if len(parts) == 2:
        return wrap(parts[0], font, max_w) + wrap(parts[1], font, max_w)
    return wrap(text, font, max_w)


def split_balanced(text: str, font, max_w: float) -> list[str]:
    """超宽时折成两行并取最匀称的断点（避免折出孤字）；一行放得下或两行放不下则退回 wrap。"""
    if text_w(font, text) <= max_w or len(text) < 2:
        return wrap(text, font, max_w)
    best = None
    for i in range(1, len(text)):
        a, b = text[:i].rstrip(), text[i:].lstrip()
        wa, wb = text_w(font, a), text_w(font, b)
        if wa <= max_w and wb <= max_w and a and b:
            key = (abs(len(a) - len(b)), -min(len(a), len(b)))
            if best is None or key < best[0]:
                best = (key, [a, b])
    return best[1] if best else wrap(text, font, max_w)


# ---------------------------------------------------------------- 主类
class Figure:
    def __init__(self, spec: dict):
        self.spec = spec
        self.type = spec.get("type", "framework")
        self.f_node = load_font(FS_NODE)
        self.f_node_b = load_font(FS_NODE, bold=True)
        self.f_label = load_font(FS_LABEL)
        self.f_title = load_font(FS_TITLE, bold=True)
        self.f_head = load_font(FS_HEAD, bold=True)
        self.f_tag = load_font(FS_TAG)
        self.els: dict[str, El] = {}
        self.edges: list[Edge] = []
        self.H = 0
        self.audit = Audit()
        self._layout()
        self._debug_shift()
        self._run_audit()

    # ------------------------------------------------------------ 元素登记
    def _add(self, id_, rect, kind, text="", font=None, fill="#FFFFFF", outline="#999999",
             parent=None, inner_pad=INNER_PAD, rotated=False) -> El:
        el = El(id_, [round(v) for v in rect], kind, text, font=font, fill=fill, outline=outline,
                parent=parent, rotated=rotated, pad=inner_pad)
        if text:
            if rotated:
                el.lines = list(text)
            else:
                el.lines = wrap(text, font, (el.rect[2] - el.rect[0]) - 2 * inner_pad)
        if id_ in self.els:
            die(f"元素 id 重复: {id_}")
        self.els[id_] = el
        return el

    def _debug_shift(self):
        dbg = self.spec.get("__debug_shift")
        if not dbg:
            return
        el = self.els.get(dbg["id"])
        if el:
            dx, dy = dbg.get("dx", 0), dbg.get("dy", 0)
            el.rect = [el.rect[0] + dx, el.rect[1] + dy, el.rect[2] + dx, el.rect[3] + dy]

    # ------------------------------------------------------------ framework 布局
    def _layout(self):
        self.W = W_LOGICAL
        if self.type == "framework":
            self._layout_framework()
        elif self.type == "flow":
            self._layout_flow()
        elif self.type == "gantt":
            self._layout_gantt()
        elif self.type == "route":
            self._layout_route()
        else:
            die(f"未知 type: {self.type}")

    def _strip(self, key, y, name_fill, name_line, item_fill, item_line, kind, extra_top=0):
        """band / footer：名称在左上，items 横排。返回 (新 y, 高度)。"""
        data = self.spec.get(key)
        if not data:
            return y, 0
        items = data.get("items", [])
        x0, x1 = PAD, W_LOGICAL - PAD
        head_h = FS_HEAD + 16
        n = max(1, len(items))
        gap = 16
        iw = (x1 - x0 - 2 * INNER_PAD - (n - 1) * gap) // n      # 与绘制宽度严格一致
        tmp = [block(t, self.f_node, FS_NODE, iw - 2 * INNER_PAD) for t in items] if items else []
        ih = max([b[2] for b in tmp], default=0) + 2 * INNER_PAD
        y_top = y + extra_top
        self._add(f"{key}", [x0, y_top, x1, y_top + head_h + ih + 10], kind, fill=name_fill, outline=name_line)
        nw = text_w(self.f_head, data["name"])
        self._add(f"{key}_name", [x0 + INNER_PAD, y_top + 4, x0 + INNER_PAD + nw + 4, y_top + 4 + FS_HEAD + LINE_GAP],
                  "head", data["name"], font=self.f_head, fill=name_fill, outline=name_fill, parent=f"{key}", inner_pad=0)
        iy = y_top + head_h
        x = x0 + INNER_PAD
        for i, t in enumerate(items):
            self._add(f"{key}_item{i}", [x, iy, x + iw, iy + ih], "band_item", t, font=self.f_node,
                      fill=item_fill, outline=item_line, parent=f"{key}")
            x += iw + gap
        return y_top + head_h + ih + 10, head_h + ih + 10

    def _layout_framework(self):
        sp = self.spec
        groups = sp.get("groups", [])
        if not 0 < len(groups) <= 6:
            die("framework 需要 1–6 个 groups")
        layout = sp.get("layout", "column")
        edges = sp.get("edges", [])
        gids = [g["id"] for g in groups]
        idx = {g: i for i, g in enumerate(gids)}
        has_footer = bool(sp.get("footer"))
        # 判断是否需要侧 lane
        side_needed = any(idx[e[0]] < idx[e[1]] - 1 for e in edges if e[0] in idx and e[1] in idx)
        right_needed = has_footer and any(e[1] == "footer" and idx.get(e[0], -1) < len(groups) - 1 for e in edges)
        side_w = SIDE_W if side_needed else 0
        right_w = SIDE_W if right_needed else 0

        y = PAD
        if sp.get("show_title") and sp.get("title"):
            tw = text_w(self.f_title, sp["title"])
            self._add("title", [(W_LOGICAL - tw) / 2 - 8, y, (W_LOGICAL + tw) / 2 + 8, y + FS_TITLE + 12], "title",
                      sp["title"], font=self.f_title, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
            y += FS_TITLE + 28
        y, _ = self._strip("bands", y, C_BAND_FILL, C_BAND_LINE, "#FFFFFF", C_BAND_LINE, "band")
        if y > PAD:
            y += 24

        if layout == "column":
            self._layout_column(y, side_w, right_w)
        else:
            self._layout_row(y, side_w, right_w)
        self._route_framework()

    def _group_box(self, g, x0, y, gw, bar_h, ih, out_h, title_lines):
        """画一个分组容器（标题条 + 条目 + 产出条），返回容器高度。column/row 共用。"""
        gid = g["id"]
        tag = g.get("tag", "")
        items = g.get("items", [])
        x1 = x0 + gw
        gh = bar_h + INNER_PAD + len(items) * ih + max(0, len(items) - 1) * 10 + INNER_PAD
        if out_h:
            gh += INNER_PAD + out_h
        self._add(gid, [x0, y, x1, y + gh], "group", fill=C_GROUP_FILL, outline=C_GROUP_LINE)
        self._add(f"{gid}_bar", [x0, y, x1, y + bar_h], "bar", fill=C_TITLEBAR, outline=C_GROUP_LINE, parent=gid)
        tl = title_lines
        tlh = len(tl) * (FS_HEAD + LINE_GAP)
        tw_max = max(text_w(self.f_head, ln) for ln in tl)
        self._add(f"{gid}_title", [x0 + INNER_PAD, y + (bar_h - tlh) // 2, x0 + INNER_PAD + tw_max + 4,
                                   y + (bar_h - tlh) // 2 + tlh], "head", font=self.f_head, fill=C_TITLEBAR,
                  outline=C_TITLEBAR, parent=gid, inner_pad=0)
        self.els[f"{gid}_title"].lines = tl
        if tag:
            tgw = text_w(self.f_tag, tag)
            self._add(f"{gid}_tag", [x1 - INNER_PAD - tgw - 16, y + (bar_h - FS_TAG - LINE_GAP) // 2 - 4, x1 - INNER_PAD,
                                     y + (bar_h - FS_TAG - LINE_GAP) // 2 + FS_TAG + LINE_GAP + 4], "head", tag,
                      font=self.f_tag, fill="#FFFFFF", outline=C_GROUP_LINE, parent=gid, inner_pad=4)
        iy = y + bar_h + INNER_PAD
        for k, t in enumerate(items):
            self._add(f"{gid}_item{k}", [x0 + INNER_PAD, iy, x1 - INNER_PAD, iy + ih], "item", t, font=self.f_node,
                      fill=C_ITEM_FILL, outline=C_ITEM_LINE, parent=gid)
            iy += ih + 10
        if out_h:
            oy = y + gh - INNER_PAD - out_h
            self._add(f"{gid}_output", [x0 + INNER_PAD, oy, x1 - INNER_PAD, oy + out_h], "output",
                      f"产出：{g['output']}", font=self.f_tag, fill=C_OUTPUT_FILL, outline=C_OUTPUT_LINE, parent=gid,
                      inner_pad=LABEL_PAD)
        return gh

    def _layout_column(self, y, side_w, right_w):
        groups = self.spec["groups"]
        gx0 = PAD + side_w
        gx1 = W_LOGICAL - PAD - right_w
        GAP_GROUP = 72
        inner_w = (gx1 - gx0) - 2 * INNER_PAD
        for g in groups:
            items = g.get("items", [])
            tmp = [block(t, self.f_node, FS_NODE, inner_w - 2 * INNER_PAD) for t in items]
            ih = max([b[2] for b in tmp], default=0) + 2 * INNER_PAD
            room = inner_w - 2 * INNER_PAD - (text_w(self.f_tag, g["tag"]) + 32 if g.get("tag") else 0)
            tl = title_lines(g.get("title", g["id"]), self.f_head, room)
            bar_h = max(FS_HEAD + 20, len(tl) * (FS_HEAD + LINE_GAP) + 12)
            out_h = FS_TAG + LINE_GAP + 2 * LABEL_PAD if g.get("output") else 0
            gh = self._group_box(g, gx0, y, gx1 - gx0, bar_h, ih, out_h, tl)
            self.els[g["id"]].rect[1] = y
            y += gh + GAP_GROUP
        y -= GAP_GROUP
        self.y_after_groups = y
        y2, _ = self._strip("footer", y + 60, C_FOOT_FILL, C_FOOT_LINE, "#FFFFFF", C_FOOT_LINE, "footer")
        self.H = int(max(y, y2) + PAD)

    def _layout_row(self, y, side_w, right_w):
        """分组横排，超过 per_row 自动换行（≤3 组一行，4 组两行，5–6 组三列两行）。"""
        sp = self.spec
        groups = sp["groups"]
        edges = sp.get("edges", [])
        gids = [g["id"] for g in groups]
        idx = {g: i for i, g in enumerate(gids)}
        n = len(groups)
        per_row = int(sp.get("per_row") or (n if n <= 3 else 2 if n == 4 else 3))
        self.per_row = per_row
        self.row_of = {g: i // per_row for i, g in enumerate(gids)}
        rows = (n + per_row - 1) // per_row
        # 侧 lane：只在「非末行分组 → footer」时需要；按该分组所在列决定左/右
        side_w = right_w = 0
        for e in edges:
            if e[1] == "footer" and e[0] in idx and self.row_of[e[0]] < rows - 1:
                c = idx[e[0]] % per_row
                if c <= (per_row - 1) / 2:
                    side_w = SIDE_W
                if c == per_row - 1 or c > (per_row - 1) / 2:
                    right_w = SIDE_W
        # arc lane：只在「第 0 行内非相邻」时需要
        arc_needed = any(idx[e[0]] < idx[e[1]] - 1 and self.row_of[e[0]] == 0 and self.row_of[e[1]] == 0
                         for e in edges if e[0] in idx and e[1] in idx)
        gx0 = PAD + side_w
        gx1 = W_LOGICAL - PAD - right_w
        # 组间空隙要容得下同行相邻边的标签；行间隙要容得下多条水平段与标签
        GAP_X, GAP_Y = 84, 140
        for e in edges:
            if len(e) > 2 and e[2] and e[0] in idx and e[1] in idx and idx[e[1]] == idx[e[0]] + 1 \
                    and self.row_of[e[0]] == self.row_of[e[1]]:
                GAP_X = max(GAP_X, int(text_w(self.f_label, e[2])) + 2 * INNER_PAD + 8)
        gw = (gx1 - gx0 - (min(n, per_row) - 1) * GAP_X) // min(n, per_row)
        inner_w = gw - 2 * INNER_PAD
        titles = []
        for g in groups:
            room = inner_w - 2 * INNER_PAD - (text_w(self.f_tag, g["tag"]) + 32 if g.get("tag") else 0)
            titles.append(title_lines(g.get("title", g["id"]), self.f_head, room))
        bar_h = max(FS_HEAD + 20, max(len(t) for t in titles) * (FS_HEAD + LINE_GAP) + 12)
        heights = []
        for g in groups:
            tmp = [block(t, self.f_node, FS_NODE, inner_w - 2 * INNER_PAD) for t in g.get("items", [])]
            ih = max([b[2] for b in tmp], default=0) + 2 * INNER_PAD
            out_h = FS_TAG + LINE_GAP + 2 * LABEL_PAD if g.get("output") else 0
            heights.append(bar_h + INNER_PAD + len(g["items"]) * ih + max(0, len(g["items"]) - 1) * 10 + INNER_PAD
                           + (INNER_PAD + out_h if out_h else 0))
        gh = max(heights)
        self.arc_y = y
        y0 = y + (72 if arc_needed else 0)
        self.row_top = [y0 + r * (gh + GAP_Y) for r in range(rows)]
        for i, g in enumerate(groups):
            r, c = i // per_row, i % per_row
            in_row = min(n - r * per_row, per_row)
            total = in_row * gw + (in_row - 1) * GAP_X
            x = gx0 + (gx1 - gx0 - total) // 2 + c * (gw + GAP_X)
            self._group_box(g, x, y0 + r * (gh + GAP_Y), gw, bar_h, heights[i] and
                            (max([block(t, self.f_node, FS_NODE, inner_w - 2 * INNER_PAD)[2] for t in g["items"]]) + 2 * INNER_PAD),
                            FS_TAG + LINE_GAP + 2 * LABEL_PAD if g.get("output") else 0, titles[i])
        last_bottom = y0 + (rows - 1) * (gh + GAP_Y) + gh
        self.y_after_groups = last_bottom
        y2, _ = self._strip("footer", last_bottom + 60, C_FOOT_FILL, C_FOOT_LINE, "#FFFFFF", C_FOOT_LINE, "footer")
        self.H = int(max(last_bottom, y2) + PAD)

    def _center(self, el: El, side: str):
        x0, y0, x1, y1 = el.rect
        return {"top": ((x0 + x1) / 2, y0), "bottom": ((x0 + x1) / 2, y1),
                "left": (x0, (y0 + y1) / 2), "right": (x1, (y0 + y1) / 2)}[side]

    def _route_framework(self):
        sp = self.spec
        groups = sp["groups"]
        gids = [g["id"] for g in groups]
        idx = {g: i for i, g in enumerate(gids)}
        layout = sp.get("layout", "column")
        n = len(groups)
        rows = getattr(self, "row_of", None) and (max(self.row_of.values()) + 1)
        side_k = right_k = arc_k = gap_k = 0
        LH = FS_LABEL + LINE_GAP + 2 * LABEL_PAD          # 标签框高
        for e in sp.get("edges", []):
            src, dst = e[0], e[1]
            label = e[2] if len(e) > 2 and e[2] else ""
            if src not in self.els or dst not in self.els:
                die(f"边 {src}→{dst} 引用了不存在的元素")
            E = Edge(src, dst, label)
            s_in, d_in = src in idx, dst in idx
            C = self._center
            if layout == "column":
                if s_in and d_in and idx[dst] == idx[src] + 1:
                    a, b = C(self.els[src], "bottom"), C(self.els[dst], "top")
                    E.pts, E.route = [a, (a[0], b[1])], "center"
                elif s_in and d_in and idx[dst] > idx[src] + 1:
                    lm = 30 + 40 * side_k
                    side_k += 1
                    a, b = C(self.els[src], "left"), C(self.els[dst], "left")
                    E.pts, E.route = [a, (lm, a[1]), (lm, b[1]), b], "side"
                elif dst == "footer":
                    a = C(self.els[src], "bottom" if idx.get(src, -1) == n - 1 else "right")
                    if idx.get(src, -1) == n - 1:
                        E.pts, E.route = [a, C(self.els[dst], "top")], "center"
                    else:
                        rm = W_LOGICAL - 30 - 40 * right_k
                        right_k += 1
                        b = C(self.els[dst], "right")
                        E.pts, E.route = [a, (rm, a[1]), (rm, b[1]), b], "side"
                else:
                    E.pts, E.route = [C(self.els[src], "bottom"), C(self.els[dst], "top")], "straight"
            else:
                rs, rd = self.row_of.get(src, 0), self.row_of.get(dst, 0)
                cs, cd = idx.get(src, 0) % self.per_row, idx.get(dst, 0) % self.per_row
                last_row = rows - 1
                if s_in and d_in and idx[dst] == idx[src] + 1 and rs == rd:
                    E.pts, E.route = [C(self.els[src], "right"), C(self.els[dst], "left")], "row"
                elif s_in and d_in and idx[dst] == idx[src] + 1:
                    # 跨行相邻：下→行间隙→上
                    a, b = C(self.els[src], "bottom"), C(self.els[dst], "top")
                    gy = self.row_top[rd] - 64
                    E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
                elif s_in and d_in and abs(idx[dst] - idx[src]) > 1 and rs == rd and rs == 0:
                    ay = self.arc_y + 14 + 20 * arc_k
                    arc_k += 1
                    a, b = C(self.els[src], "top"), C(self.els[dst], "top")
                    E.pts, E.route = [a, (a[0], ay), (b[0], ay), b], "arc"
                elif s_in and d_in and rd > rs and abs(idx[dst] - idx[src]) > 1:
                    # 跨行向前跳过：下→目标行上方的间隙→上；与相邻边的水平段错开
                    a, b = C(self.els[src], "bottom"), C(self.els[dst], "top")
                    gy = self.row_top[rd] - 64 - 44 * (gap_k + 1)
                    gap_k += 1
                    E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
                elif s_in and d_in and rd < rs:
                    # 跨行向后：上→源行上方的间隙→下
                    a, b = C(self.els[src], "top"), C(self.els[dst], "bottom")
                    gy = self.row_top[rs] - 64 - 44 * (gap_k + 1)
                    gap_k += 1
                    E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
                elif s_in and d_in:
                    # 同行非相邻且不在第 0 行：上→本行上方的间隙→下
                    a, b = C(self.els[src], "top"), C(self.els[dst], "top")
                    gy = self.row_top[rs] - 64 - 44 * (gap_k + 1)
                    gap_k += 1
                    E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
                elif dst == "footer":
                    if rs == last_row:
                        E.pts, E.route = [C(self.els[src], "bottom"), C(self.els[dst], "top")], "center"
                    else:
                        # 非末行 → footer：按所在列选侧 lane；中间列先下行到本行下方间隙再进 lane
                        to_left = cs <= (self.per_row - 1) / 2
                        if cs == 0:
                            lm, side_k = 30 + 40 * side_k, side_k + 1
                            a, b = C(self.els[src], "left"), C(self.els[dst], "left")
                            E.pts, E.route = [a, (lm, a[1]), (lm, b[1]), b], "side"
                        elif cs == self.per_row - 1:
                            rm, right_k = W_LOGICAL - 30 - 40 * right_k, right_k + 1
                            a, b = C(self.els[src], "right"), C(self.els[dst], "right")
                            E.pts, E.route = [a, (rm, a[1]), (rm, b[1]), b], "side"
                        else:
                            if to_left:
                                lm, side_k = 30 + 40 * side_k, side_k + 1
                            else:
                                lm, right_k = W_LOGICAL - 30 - 40 * right_k, right_k + 1
                            a = C(self.els[src], "bottom")
                            gy = self.row_top[rs + 1] - 24
                            b = C(self.els[dst], "left" if to_left else "right")
                            E.pts, E.route = [a, (a[0], gy), (lm, gy), (lm, b[1]), b], "side"
                else:
                    E.pts, E.route = [C(self.els[src], "bottom"), C(self.els[dst], "top")], "straight"
            self.edges.append(E)
        self._place_edge_labels()

    def _label_rect_h(self, xc, yc, text):
        tw = text_w(self.f_label, text)
        return [xc - tw / 2 - LABEL_PAD, yc - (FS_LABEL + LINE_GAP) / 2 - LABEL_PAD,
                xc + tw / 2 + LABEL_PAD, yc + (FS_LABEL + LINE_GAP) / 2 + LABEL_PAD]

    def _place_edge_labels(self):
        LH = FS_LABEL + LINE_GAP + 2 * LABEL_PAD
        n = 0
        for E in self.edges:
            if not E.label:
                continue
            n += 1
            lid = f"label{n}"
            r = None
            if E.route == "center":
                # 竖直段右侧，垂直居中于段中点
                (x0, y0), (x1, y1) = E.pts[0], E.pts[-1]
                tw = text_w(self.f_label, E.label)
                ym = (y0 + y1) / 2
                r = [x0 + 10, ym - LH / 2, x0 + 10 + tw + 2 * LABEL_PAD, ym + LH / 2]
            elif E.route == "side":
                xm = E.pts[1][0]
                ya, yb = E.pts[1][1], E.pts[2][1]
                ym = (ya + yb) / 2
                th = len(E.label) * (FS_LABEL + 2)
                r = [xm - FS_LABEL / 2 - 6, ym - th / 2, xm + FS_LABEL / 2 + 6, ym + th / 2]
                E.label_el = self._add(lid, r, "label", E.label, font=self.f_label, fill=C_LABEL_BG, outline=C_LABEL_BG,
                                       inner_pad=0, rotated=True)
                continue
            elif E.route == "row":
                (xa, ya), (xb, yb) = E.pts[0], E.pts[-1]
                xm = (xa + xb) / 2
                r = self._label_rect_h(xm, ya - LH / 2 - 2, E.label)
            elif E.route == "arc":
                (xa, ya), (xb, yb) = E.pts[1], E.pts[2]
                r = self._label_rect_h((xa + xb) / 2, ya, E.label)
            elif E.route == "elbow":
                (xa, ya), (xb, yb) = E.pts[1], E.pts[2]
                r = self._label_rect_h((xa + xb) / 2, ya, E.label)
            else:
                (xa, ya), (xb, yb) = E.pts[0], E.pts[-1]
                if abs(xa - xb) < 1:
                    r = self._label_rect_h(xa + text_w(self.f_label, E.label) / 2 + LABEL_PAD + 10, (ya + yb) / 2, E.label)
                else:
                    r = self._label_rect_h((xa + xb) / 2, ya - LH / 2 - 2, E.label)
            E.label_el = self._add(lid, r, "label", E.label, font=self.f_label, fill=C_LABEL_BG, outline=C_LABEL_BG,
                                   inner_pad=LABEL_PAD)

    # ------------------------------------------------------------ flow 布局
    def _layout_flow(self):
        sp = self.spec
        nodes = sp.get("nodes", [])
        if not nodes:
            die("flow 需要 nodes")
        self.lanes = sp.get("lanes")
        lane_mode = self.lanes is not None
        ids = {n["id"] for n in nodes}
        for n in nodes:
            if lane_mode and "span" not in n and "lane" not in n:
                die(f"节点 {n['id']} 缺少 lane 或 span 字段")
            if not lane_mode and "level" not in n:
                die(f"节点 {n['id']} 缺少 level 字段")
        GAP_X, GAP_Y = 46, 64          # 行间隙要容得下跨层边的标签（标签框高 38）
        gap_x = GAP_X
        by_id = {n["id"]: n for n in nodes}
        for e in sp.get("edges", []):
            if len(e) > 2 and e[2] and e[0] in by_id and e[1] in by_id:
                if by_id[e[0]].get("level") == by_id[e[1]].get("level"):
                    gap_x = max(gap_x, int(text_w(self.f_label, e[2])) + 26)

        def node_box(nid, x, y, w, text):
            lines, lh, th, _ = block(text, self.f_node, FS_NODE, w - 2 * INNER_PAD)
            h = max(46, th + 2 * INNER_PAD)
            el = self._add(nid, [x, y, x + w, y + h], "node", text, font=self.f_node,
                           fill="#F5F8FC" if not by_id[nid].get("span") else "#EFF5EC",
                           outline="#3A5F8A" if not by_id[nid].get("plain") else "#999999")
            return el

        lane_heads = []
        if lane_mode:
            n_lane = max(1, len(self.lanes))
            lane_w = (W_LOGICAL - 2 * PAD - (n_lane - 1) * gap_x) // n_lane
            span_w = n_lane * lane_w + (n_lane - 1) * gap_x
            head_h = 40
            y = PAD + head_h + 14
            if sp.get("show_title") and sp.get("title"):
                y += 44
            for i, name in enumerate(self.lanes):
                x0 = PAD + i * (lane_w + gap_x)
                lane_heads.append(self._add(f"lane{i}", [x0, y - head_h - 14, x0 + lane_w, y - 14], "lane_head", name,
                                            font=self.f_tag, fill="#E8F0F8", outline="#3A5F8A", inner_pad=0))
            levels = sorted({n["level"] for n in nodes})
            ys = {}
            for lv in levels:
                hs = []
                for n in nodes:
                    if n["level"] != lv:
                        continue
                    w = span_w if n.get("span") else lane_w
                    lines, lh, th, _ = block(n["text"], self.f_node, FS_NODE, w - 2 * INNER_PAD)
                    hs.append(max(46, th + 2 * INNER_PAD))
                ys[lv] = y
                y += max(hs) + GAP_Y
            for n in nodes:
                w = span_w if n.get("span") else lane_w
                x0 = PAD if n.get("span") else PAD + n["lane"] * (lane_w + gap_x)
                node_box(n["id"], x0, ys[n["level"]], w, n["text"])
            W = span_w + 2 * PAD
            H = y - GAP_Y + PAD
        else:
            levels = {}
            for n in nodes:
                levels.setdefault(n["level"], []).append(n)
            for lv in levels:
                levels[lv].sort(key=lambda n: n.get("col", 0))
            max_in_row = max(len(v) for v in levels.values())
            box_w = 420 if max_in_row == 1 else min(560, (W_LOGICAL - 2 * PAD - (max_in_row - 1) * gap_x) // max_in_row)
            y = PAD + (44 if sp.get("show_title") and sp.get("title") else 0)
            for lv in sorted(levels):
                ns = levels[lv]
                total = len(ns) * box_w + (len(ns) - 1) * gap_x
                x = (W_LOGICAL - total) / 2
                hs = [max(46, block(n["text"], self.f_node, FS_NODE, box_w - 2 * INNER_PAD)[2] + 2 * INNER_PAD) for n in ns]
                h = max(hs)
                for n in ns:
                    node_box(n["id"], x, y, box_w, n["text"])
                    x += box_w + gap_x
                y += h + GAP_Y
            H = y - GAP_Y + PAD
        self.W, self.H = W_LOGICAL, int(H)
        self.lane_heads = lane_heads

        # 边
        n_lab = 0
        for e in sp.get("edges", []):
            if e[0] not in self.els or e[1] not in self.els:
                die(f"边 {e[0]}→{e[1]} 引用了不存在的节点")
            E = Edge(e[0], e[1], e[2] if len(e) > 2 and e[2] else "")
            a, b = self.els[e[0]], self.els[e[1]]
            same_row = a.rect[1] == b.rect[1]
            if same_row and a.rect != b.rect:
                ax, bx = (a.rect[2], b.rect[0]) if a.rect[0] <= b.rect[0] else (a.rect[0], b.rect[2])
                ay = by = (a.rect[1] + a.rect[3]) / 2
                E.pts = [(ax, ay), (bx, by)]
                E.route = "straight"
                if E.label:
                    n_lab += 1
                    tw = text_w(self.f_label, E.label)
                    LH = FS_LABEL + LINE_GAP + 2 * LABEL_PAD
                    lx = (ax + bx) / 2 - tw / 2
                    ly = ay - LH - 6
                    E.label_el = self._add(f"label{n_lab}", [lx - LABEL_PAD, ly, lx + tw + LABEL_PAD, ly + LH], "label",
                                           E.label, font=self.f_label, fill=C_LABEL_BG, outline=C_LABEL_BG,
                                           inner_pad=LABEL_PAD)
            else:
                ax, ay = (a.rect[0] + a.rect[2]) / 2, a.rect[3]
                bx, by = (b.rect[0] + b.rect[2]) / 2, b.rect[1]
                if by < ay:                                      # 目标在上方：从源顶到目标底
                    ax, ay = (a.rect[0] + a.rect[2]) / 2, a.rect[1]
                    bx, by = (b.rect[0] + b.rect[2]) / 2, b.rect[3]
                midy = ay + (by - ay) * 0.5
                E.pts = [(ax, ay), (ax, midy), (bx, midy), (bx, by)]
                E.route = "elbow"
                if E.label:
                    n_lab += 1
                    tw = text_w(self.f_label, E.label)
                    LH = FS_LABEL + LINE_GAP + 2 * LABEL_PAD
                    lx = (ax + bx) / 2 - tw / 2
                    E.label_el = self._add(f"label{n_lab}", [lx - LABEL_PAD, midy - LH / 2, lx + tw + LABEL_PAD,
                                                             midy + LH / 2], "label",
                                           E.label, font=self.f_label, fill=C_LABEL_BG, outline=C_LABEL_BG,
                                           inner_pad=LABEL_PAD)
            self.edges.append(E)
        if sp.get("show_title") and sp.get("title"):
            tw = text_w(self.f_title, sp["title"])
            y_t = PAD - 10
            self._add("title", [(W_LOGICAL - tw) / 2 - 8, y_t, (W_LOGICAL + tw) / 2 + 8, y_t + FS_TITLE + 12], "title",
                      sp["title"], font=self.f_title, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)

    # ------------------------------------------------------------ gantt 布局
    def _layout_gantt(self):
        """研究周期甘特图：顶部月份横轴 + 左侧标签列 + 水平阶段条 + 里程碑窄道。"""
        sp = self.spec
        total = sp.get("total_months")
        if not isinstance(total, int) or isinstance(total, bool) or total < 1:
            die("gantt 需要正整数 total_months")
        rows = sp.get("rows", [])
        if not 0 < len(rows) <= 8:
            die("gantt 需要 1–8 个 rows")
        for i, r in enumerate(rows):
            if len(r.get("label", "")) > 16:
                die(f"rows[{i}] label 超过 16 字")
            if len(r.get("outputs", [])) > 3:
                die(f"rows[{i}] outputs 超过 3 项")
            try:
                s, e = int(r["start"]), int(r["end"])
            except Exception:
                die(f"rows[{i}] 缺少 start/end 或不是整数")
            if not (1 <= s < e <= total):
                die(f"rows[{i}] 需满足 1 ≤ start < end ≤ total_months（start={s}, end={e}, total={total}）")
        for i, m in enumerate(sp.get("milestones", [])):
            try:
                mo = int(m["month"])
            except Exception:
                die(f"milestones[{i}] 缺少 month 或不是整数")
            if not (1 <= mo <= total):
                die(f"milestones[{i}] month 需在 1–{total} 内（{mo}）")

        self.g_total = total
        lw = max(text_w(self.f_tag, r.get("label", "")) for r in rows)
        self.g_lbl_w = min(380, max(160, int(lw) + 2 * INNER_PAD))   # 左侧固定宽标签列
        self.g_x0 = PAD + self.g_lbl_w + 16                          # 月份数值区左界
        self.g_x1 = W_LOGICAL - PAD

        def xm(m):                                                   # 月 → 逻辑 x
            return self.g_x0 + (self.g_x1 - self.g_x0) * m / total
        self.g_xm = xm

        y = PAD
        if sp.get("show_title") and sp.get("title"):
            tw = text_w(self.f_title, sp["title"])
            self._add("title", [(W_LOGICAL - tw) / 2 - 8, y, (W_LOGICAL + tw) / 2 + 8, y + FS_TITLE + 12], "title",
                      sp["title"], font=self.f_title, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
            y += FS_TITLE + 28
        y = self._gantt_axis(y)
        y = self._gantt_rows(y)
        self.H = int(y + PAD)

    def _gantt_axis(self, y):
        """顶部月份横轴（轴标题「月份」+ 每 6 个月刻度数字）与轴下里程碑窄道。返回行区起始 y。"""
        xm, ticks = self.g_xm, sorted(set(list(range(0, self.g_total + 1, 6)) + [self.g_total]))
        self.g_ticks = ticks
        ah, nh = FS_TAG + 8, FS_TAG + 8                              # 轴标题带 / 刻度数字带高
        tw = text_w(self.f_tag, "月份")
        self._add("axis_title", [(self.g_x0 + self.g_x1) / 2 - tw / 2 - 4, y,
                                 (self.g_x0 + self.g_x1) / 2 + tw / 2 + 4, y + ah],
                  "head", "月份", font=self.f_tag, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
        ny = y + ah + 4
        for m in ticks:
            tx = xm(m)
            self._add(f"tick{m}", [tx - 24, ny, tx + 24, ny + nh], "head", str(m),
                      font=self.f_tag, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
        self.g_axis_y = ny + nh + 8                                  # 轴线 y（渲染时画线与刻度）
        y = self.g_axis_y + 4
        ms = self.spec.get("milestones", [])
        if ms:
            lane_h = 46
            cy = y + lane_h // 2
            LH = FS_TAG + LINE_GAP + 2 * LABEL_PAD
            for i, m in enumerate(ms):
                mx = xm(int(m["month"]))
                self._add(f"ms{i}", [mx - 9, cy - 9, mx + 9, cy + 9], "gms",
                          fill=C_GMS_FILL, outline=C_GMS_LINE)
                lab = m.get("label", "")
                lw = text_w(self.f_tag, lab) + 2 * LABEL_PAD
                lx0 = mx + 16 if mx + 16 + lw <= W_LOGICAL - 12 else mx - 16 - lw   # 靠右缘时标签放到菱形左侧
                el = self._add(f"ms{i}_label", [lx0, cy - LH / 2, lx0 + lw, cy + LH / 2], "label",
                               "", font=self.f_tag, fill=C_LABEL_BG, outline=C_LABEL_BG, inner_pad=LABEL_PAD)
                el.lines, el.text = [lab], lab   # 紧贴文字的矩形不再二次折行
            y += lane_h + 12
        else:
            y += 12
        return y

    def _gantt_rows(self, y):
        """每 row 一条水平阶段条：label 在左标签列，tag/outputs 在条内（放不下则折行），不溢出。"""
        f = self.f_tag
        for i, r in enumerate(self.spec["rows"]):
            dark = i % 2 == 0
            fill = C_GANTT_DARK if dark else C_GANTT_LIGHT
            tcol = "#FFFFFF" if dark else C_TEXT                     # 深条白字、浅条深字
            s, e = int(r["start"]), int(r["end"])
            bx0, bx1 = self.g_xm(s), self.g_xm(e)
            bar_w = bx1 - bx0
            tag = r.get("tag", "")
            outs = r.get("outputs", [])
            out_text = "产出：" + "、".join(outs) if outs else ""
            tag_w = text_w(f, tag) if tag else 0
            line_h = FS_TAG + LINE_GAP
            lab_lines = wrap(r["label"], f, self.g_lbl_w)
            one_line = bool(out_text) and tag_w + (18 if tag else 0) + text_w(f, out_text) <= bar_w - 2 * INNER_PAD
            out_lines = [] if (not out_text or one_line) else wrap(out_text, f, bar_w - 2 * INNER_PAD)
            stack_h = (line_h if tag else 0) + len(out_lines) * line_h
            bar_h = max(40, stack_h + 14)
            row_h = max(48, len(lab_lines) * line_h, bar_h + 10)
            ry = y + (row_h - bar_h) / 2
            self._add(f"row{i}", [bx0, ry, bx1, ry + bar_h], "gbar", fill=fill, outline=C_GANTT_LINE)
            self._add(f"row{i}_label", [PAD, y, PAD + self.g_lbl_w, y + row_h], "head",
                      r["label"], font=f, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
            sy = ry + (bar_h - stack_h) / 2                          # 条内文字栈顶
            if tag:
                el = self._add(f"row{i}_tag", [bx0 + INNER_PAD, sy, bx0 + INNER_PAD + tag_w, sy + line_h],
                               "head", "", font=f, fill=fill, outline=fill, inner_pad=0)
                el.lines, el.text, el.text_color = [tag], tag, tcol   # 单行紧排，不再折行
            if one_line:
                ow = text_w(f, out_text)
                ox = bx0 + INNER_PAD + (tag_w + 18 if tag else 0)
                el = self._add(f"row{i}_out", [ox, sy, ox + ow, sy + line_h],
                               "head", "", font=f, fill=fill, outline=fill, inner_pad=0)
                el.lines, el.text, el.text_color = [out_text], out_text, tcol
            elif out_lines:
                oy = sy + (line_h if tag else 0)
                ow = max(text_w(f, ln) for ln in out_lines)
                el = self._add(f"row{i}_out", [bx0 + INNER_PAD, oy, bx0 + INNER_PAD + ow, oy + len(out_lines) * line_h],
                               "head", "", font=f, fill=fill, outline=fill, inner_pad=0)
                el.lines, el.text, el.text_color = out_lines, out_text, tcol   # 条内折行结果直接登记
            y += row_h + 10
        return y

    # ------------------------------------------------------------ route 布局
    def _route_spec_check(self):
        """route 专属审计（只看 spec）：返回 [(name, ok, msg), …]，布局与 _run_audit 共用。"""
        sp = self.spec
        out = []

        def chk(name, bad):
            out.append((name, not bad, "；".join(bad)))

        obj = sp.get("objective")
        chk("route-objective", [] if isinstance(obj, str) and 0 < len(obj) <= 40
            else ["objective 需要 1–40 字" + (f"（现为 {len(obj)} 字）" if isinstance(obj, str) else "（缺失）")])
        modules = sp.get("modules", [])
        modules = modules if isinstance(modules, list) else []
        mids = [m.get("id") for m in modules if isinstance(m, dict)]
        bad = []
        if len(modules) < 2:
            bad.append("modules 需要 ≥2 个")
        if len(modules) > 8:
            bad.append(f"modules 超过 8 个（{len(modules)}）")
        if len(set(mids)) != len(mids):
            bad.append("模块 id 重复")
        for i, m in enumerate(modules):
            if not isinstance(m, dict):
                bad.append(f"modules[{i}] 不是对象")
                continue
            mid = m.get("id", f"[{i}]")
            if len(str(m.get("title", ""))) > 15:
                bad.append(f"模块 {mid} title 超过 15 字")
            items = m.get("items", [])
            if not isinstance(items, list) or not 2 <= len(items) <= 4:
                bad.append(f"模块 {mid} items 需要 2–4 条")
            else:
                bad += [f"模块 {mid} 第 {k + 1} 条 item 超过 20 字" for k, t in enumerate(items) if len(str(t)) > 20]
            output = str(m.get("output", "")).strip()
            if not output:
                bad.append(f"模块 {mid} output 必填")
            elif len(output) > 24:
                bad.append(f"模块 {mid} output 超过 24 字")
        chk("route-modules", bad)
        qs = sp.get("questions", [])
        qs = qs if isinstance(qs, list) else []
        bad = []
        if not 2 <= len(qs) <= 3:
            bad.append(f"questions 需要 2–3 个（现为 {len(qs)} 个）")
        for i, q in enumerate(qs):
            if not isinstance(q, dict):
                bad.append(f"questions[{i}] 不是对象")
                continue
            qid = q.get("id", f"[{i}]")
            qtext = str(q.get("text", ""))
            if len(qtext) > 20:
                bad.append(f"科学问题 {qid} text 超过 20 字")
            if any(x in qtext for x in ("？", "?", "如何", "为何", "什么", "是否")):
                bad.append(f"科学问题 {qid} 必须用陈述式名称，不得使用问号或疑问词")
            spans = q.get("spans", [])
            spans = spans if isinstance(spans, list) else []
            if not spans:
                bad.append(f"科学问题 {qid} 缺少 spans")
            bad += [f"科学问题 {qid} 的 spans 引用了不存在的模块 {s}" for s in spans if s not in mids]
        chk("route-questions", bad)
        steps = sp.get("steps", [])
        steps = steps if isinstance(steps, list) else []
        bad = []
        for i, s in enumerate(steps):
            if not isinstance(s, list) or len(s) < 2:
                bad.append(f"steps[{i}] 需为 [from, to, label]")
                continue
            label = s[2] if len(s) > 2 else ""
            if not isinstance(label, str) or not label.strip():
                bad.append(f"steps[{i}] 缺少 label")
            elif len(label) > 12:
                bad.append(f"steps[{i}] label 超过 12 字")
            bad += [f"steps[{i}] 引用了不存在的模块 {e}" for e in s[:2] if e not in mids]
            if s[0] == s[1]:
                bad.append(f"steps[{i}] 两端相同")
        chk("route-steps", bad)
        footer = sp.get("footer")
        items = footer.get("items", []) if isinstance(footer, dict) else []
        bad = []
        if not isinstance(footer, dict) or not isinstance(items, list) or not items:
            bad.append("footer 必填，items 必须是非空数组")
            items = []
        if len(items) != len(modules):
            bad.append(f"footer.items 与 modules 须等数、同名同序（{len(items)} vs {len(modules)}）")
        allowed = ("方法", "模型", "算法", "平台", "系统", "原型", "程序", "软件", "工具", "图谱", "数据集", "判据", "标准", "装置", "规范")
        abstract = ("规律", "机制", "认识", "实验刻画", "实验结果", "科学意义", "工程价值")
        for i, text in enumerate([str(m.get("output", "")).strip() for m in modules] + [str(x).strip() for x in items]):
            text = re.sub(r"^(?:形成|建立|提出|构建|揭示|研发|研制|开发)", "", text)
            if not any(x in text for x in allowed) or any(text.endswith(x) for x in abstract):
                bad.append(f"产出须为方法/模型/平台/程序等可交付物，不能是规律/机制/实验刻画：{text or '空'}")
        for i, m in enumerate(modules):
            if i < len(items) and str(m.get("output", "")).strip() != str(items[i]).strip():
                bad.append(f"模块 {m.get('id', i)} 的 output 与 footer.items[{i}] 不同名")
        chk("route-output-form", bad)
        return out

    def _layout_route(self):
        """研究技术路线图：objective 通栏 → 科学问题条带层 → 模块容器行（≤4 一行，5–8 两行）→ footer。"""
        sp = self.spec
        modules = sp.get("modules")
        if not isinstance(modules, list) or not modules:
            die("route 需要 modules 列表")
        for m in modules:
            if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not m["id"]:
                die("route 每个模块需要非空字符串 id")
        if len(set(m["id"] for m in modules)) != len(modules):
            die("route 模块 id 重复")
        questions = sp.get("questions", [])
        questions = questions if isinstance(questions, list) else []
        for q in questions:
            if not isinstance(q, dict) or not isinstance(q.get("id"), str) or not q["id"]:
                die("route 每个科学问题需要非空字符串 id")
        self.f_label_b = load_font(FS_LABEL, bold=True)
        n = len(modules)
        idx = {m["id"]: i for i, m in enumerate(modules)}
        raw_steps = sp.get("steps", [])
        steps = [s for s in (raw_steps if isinstance(raw_steps, list) else [])      # 端点不合法的 step 不画，由 route-steps 审计报错
                 if isinstance(s, list) and len(s) >= 2 and s[0] in idx and s[1] in idx and s[0] != s[1]]
        per_row = int(sp.get("per_row") or (n if n <= 4 else (n + 1) // 2))
        per_row = max(min(4, max(1, per_row), n), (n + 1) // 2)                   # 每行 ≤4、至多两行
        rows = (n + per_row - 1) // per_row
        row_of = {mid: i // per_row for mid, i in idx.items()}

        def is_arc(s):
            return abs(idx[s[1]] - idx[s[0]]) > 1 and row_of[s[0]] == 0 and row_of[s[1]] == 0

        self.r_labs = [split_balanced(s[2].strip(), self.f_label, ROUTE_LABEL_MAX_W)
                       if len(s) > 2 and isinstance(s[2], str) and s[2].strip() else [] for s in steps]
        lh_max = max((len(ls) for ls in self.r_labs), default=1) * (FS_LABEL + LINE_GAP) + 2 * LABEL_PAD
        pitch = max(44, lh_max + 6)                                              # lane 层距：容得下最高的标签
        self.r_pitch = pitch
        n_arc = sum(1 for s in steps if is_arc(s))
        n_gap = sum(1 for s in steps if not is_arc(s) and not (abs(idx[s[1]] - idx[s[0]]) == 1 and row_of[s[0]] == row_of[s[1]]))
        GAP_X, GAP_Y = 84, max(140, 76 + pitch * n_gap)                          # 行间隙容得下 n_gap 条水平段与标签
        for s, ls in zip(steps, self.r_labs):
            if ls and abs(idx[s[1]] - idx[s[0]]) == 1 and row_of[s[0]] == row_of[s[1]]:
                GAP_X = max(GAP_X, int(max(text_w(self.f_label, ln) for ln in ls)) + 2 * INNER_PAD + 8)
        gx0, gx1 = PAD, W_LOGICAL - PAD
        gw = (gx1 - gx0 - (min(n, per_row) - 1) * GAP_X) // min(n, per_row)
        inner_w = gw - 2 * INNER_PAD
        titles = [title_lines(str(m["title"]) if m.get("title") else m["id"], self.f_head, inner_w - 2 * INNER_PAD)
                  for m in modules]
        bar_h = max(FS_HEAD + 20, max(len(t) for t in titles) * (FS_HEAD + LINE_GAP) + 12)

        def items_of(m):
            return [str(t) for t in m["items"]] if isinstance(m.get("items"), list) else []

        def out_lines(m):
            return split_balanced(str(m["output"]), self.f_label, inner_w - 2 * LABEL_PAD) if m.get("output") else []

        self.r_items = {m["id"]: [(f"{CIRCLED[k] if k < len(CIRCLED) else str(k + 1)} {t}",
                                   split_balanced(f"{CIRCLED[k] if k < len(CIRCLED) else str(k + 1)} {t}", self.f_node,
                                                  inner_w - 2 * INNER_PAD))                    # 超宽匀称折两行，不出孤字
                                  for k, t in enumerate(items_of(m))] for m in modules}
        ih = max((len(ls) * (FS_NODE + LINE_GAP) for v in self.r_items.values() for _, ls in v), default=0) + 2 * INNER_PAD
        ohs = [len(ls) * (FS_LABEL + LINE_GAP) + 2 * LABEL_PAD for ls in (out_lines(m) for m in modules)]
        gh = max(bar_h + INNER_PAD + len(items_of(m)) * ih + max(0, len(items_of(m)) - 1) * 10 + INNER_PAD
                 + (INNER_PAD + ohs[i] if ohs[i] else 0) for i, m in enumerate(modules))       # 全行容器等高，条目框横向对齐
        xpos = []
        for i in range(n):                                                        # 每行居中
            r, c = i // per_row, i % per_row
            total = min(n - r * per_row, per_row) * gw + (min(n - r * per_row, per_row) - 1) * GAP_X
            xpos.append(gx0 + (gx1 - gx0 - total) // 2 + c * (gw + GAP_X))

        y = PAD
        if sp.get("show_title") and sp.get("title"):
            tw = text_w(self.f_title, sp["title"])
            self._add("title", [(W_LOGICAL - tw) / 2 - 8, y, (W_LOGICAL + tw) / 2 + 8, y + FS_TITLE + 12], "title",
                      sp["title"], font=self.f_title, fill="#FFFFFF", outline="#FFFFFF", inner_pad=0)
            y += FS_TITLE + 28
        obj = sp.get("objective")
        if isinstance(obj, str) and obj:                                          # objective 通栏（缺失由 route-objective 审计报错）
            lines = wrap(obj, self.f_head, gx1 - gx0 - 2 * INNER_PAD)
            tlh = len(lines) * (FS_HEAD + LINE_GAP)
            oh = tlh + 2 * INNER_PAD
            self._add("objective", [gx0, y, gx1, y + oh], "band", fill=C_ROUTE_OBJ_FILL, outline=C_ROUTE_OBJ_LINE)
            mw = max(text_w(self.f_head, ln) for ln in lines)
            tx = gx0 + ((gx1 - gx0) - mw) / 2                                    # band 内文字按渲染器约定左对齐，故手动居中
            el = self._add("objective_text", [tx - 2, y + INNER_PAD, tx + mw + 2, y + INNER_PAD + tlh],
                           "head", obj, font=self.f_head, fill=C_ROUTE_OBJ_FILL, outline=C_ROUTE_OBJ_FILL,
                           parent="objective", inner_pad=0)
            el.lines, el.text_color = lines, "#FFFFFF"
            y += oh + 28
        levels = self._route_q_levels(questions, idx, xpos, gw)                   # 科学问题条带层
        Q_PAD, Q_GAP = 10, 12
        for lv in levels:
            wrapped = [wrap(str(questions[qi].get("text", "")), self.f_label_b, x1 - x0 - 2 * INNER_PAD) for x0, x1, qi in lv]
            lh = max(len(w) for w in wrapped) * (FS_LABEL + LINE_GAP)
            bh = lh + 2 * Q_PAD
            for (x0, x1, qi), w in zip(lv, wrapped):
                qid = questions[qi]["id"]
                self._add(qid, [x0, y, x1, y + bh], "band", fill=C_ROUTE_Q_FILL, outline=C_ROUTE_Q_LINE)
                mw = max(text_w(self.f_label_b, ln) for ln in w)
                el = self._add(f"{qid}_text", [x0 + INNER_PAD, y + (bh - lh) // 2, x0 + INNER_PAD + mw + 4, y + (bh - lh) // 2 + lh],
                               "head", str(questions[qi].get("text", "")), font=self.f_label_b, fill=C_ROUTE_Q_FILL,
                               outline=C_ROUTE_Q_FILL, parent=qid, inner_pad=0)
                el.lines = w
            y += bh + Q_GAP
        if levels:
            y += (36 if n_arc and lh_max > 38 else 24) - Q_GAP                    # 两行标签时条带与 arc lane 多留空
        self.r_arc_y = y
        lane_h = max(72, 22 + pitch * (n_arc - 1) + lh_max / 2) if n_arc else 0   # 顶部 arc lane：只在需要时预留
        self.r_top = [y + lane_h + r * (gh + GAP_Y) for r in range(rows)]
        for i, m in enumerate(modules):
            self._route_module(m, xpos[i], self.r_top[i // per_row], gw, bar_h, ih, ohs[i], titles[i], gh, out_lines(m))
        last_bottom = self.r_top[-1] + gh
        self.y_after_groups = last_bottom
        y2, _ = self._strip("footer", last_bottom + 60, C_ROUTE_FOOT_FILL, C_FOOT_LINE, "#FFFFFF", C_FOOT_LINE, "footer")
        self.H = int(max(last_bottom, y2) + PAD)
        self.r_idx, self.r_per_row, self.r_row_of, self.r_steps = idx, per_row, row_of, steps
        self._route_steps()

    def _route_q_levels(self, questions, idx, xpos, gw):
        """科学问题条带分层：x 范围 = 所 spans 模块容器的范围；按区间着色分层，同层互不相交，
        宽条带排上层、窄条带贴近模块（spans 相同的条带自然上下叠放）。返回 [[(x0, x1, 问题下标), …], …]。"""
        spans = []
        for qi, q in enumerate(questions):
            ids = [s for s in q["spans"] if s in idx] if isinstance(q.get("spans"), list) else []
            if not ids:
                ids = list(idx)                                    # 兜底横跨整行（route-questions 审计会 FAIL）
            spans.append((min(xpos[idx[s]] for s in ids), max(xpos[idx[s]] + gw for s in ids), qi))
        spans.sort(key=lambda t: (t[0], -(t[1] - t[0])))
        levels = []
        for x0, x1, qi in spans:
            for lv in levels:
                if x0 >= lv["x1"] + 12:
                    lv["q"].append((x0, x1, qi))
                    lv["x1"] = x1
                    break
            else:
                levels.append({"x1": x1, "q": [(x0, x1, qi)]})
        return [lv["q"] for lv in levels]

    def _route_module(self, m, x0, y, gw, bar_h, ih, out_h, tl, gh, olines):
        """一个模块容器：标题条 + 带 ①②③ 步骤编号的工作项小框 + 底部蓝底白字 output 框（无 output 不画）。"""
        mid = m["id"]
        x1 = x0 + gw
        self._add(mid, [x0, y, x1, y + gh], "group", fill=C_ROUTE_MOD_FILL, outline=C_GROUP_LINE)
        self._add(f"{mid}_bar", [x0, y, x1, y + bar_h], "bar", fill=C_TITLEBAR, outline=C_GROUP_LINE, parent=mid)
        tlh = len(tl) * (FS_HEAD + LINE_GAP)
        tw = max(text_w(self.f_head, ln) for ln in tl)
        el = self._add(f"{mid}_title", [x0 + INNER_PAD, y + (bar_h - tlh) // 2, x0 + INNER_PAD + tw + 4,
                                        y + (bar_h - tlh) // 2 + tlh], "head", str(m.get("title", "")), font=self.f_head,
                       fill=C_TITLEBAR, outline=C_TITLEBAR, parent=mid, inner_pad=0)
        el.lines, el.align_left = tl, True
        iy = y + bar_h + INNER_PAD
        for k, (t, lines) in enumerate(self.r_items.get(mid, [])):
            el = self._add(f"{mid}_item{k}", [x0 + INNER_PAD, iy, x1 - INNER_PAD, iy + ih], "item", t, font=self.f_node,
                           fill=C_ITEM_FILL, outline=C_ITEM_LINE, parent=mid)
            el.lines = lines
            iy += ih + 10
        if out_h:
            oy = y + gh - INNER_PAD - out_h
            el = self._add(f"{mid}_output", [x0 + INNER_PAD, oy, x1 - INNER_PAD, oy + out_h], "output", str(m["output"]),
                           font=self.f_label, fill=C_ROUTE_OUT_FILL, outline=C_ROUTE_OUT_LINE, parent=mid, inner_pad=LABEL_PAD)
            el.lines, el.text_color = olines, "#FFFFFF"

    def _route_steps(self):
        """模块间箭头：同行相邻走容器间空隙（标签在线上方）；第 0 行内非相邻走顶部 arc lane；
        其余（跨行、非首行内非相邻）走行间隙，标签压在水平段上，多条自动分层错开。"""
        idx, row_of, top, pitch = self.r_idx, self.r_row_of, self.r_top, self.r_pitch
        arc_k = gap_k = 0
        for s in self.r_steps:
            src, dst = s[0], s[1]
            E = Edge(src, dst, s[2].strip() if len(s) > 2 and isinstance(s[2], str) else "")
            i, j = idx[src], idx[dst]
            rs, rd = row_of[src], row_of[dst]
            C = self._center
            if abs(j - i) == 1 and rs == rd:
                fwd = j > i
                E.pts, E.route = [C(self.els[src], "right" if fwd else "left"), C(self.els[dst], "left" if fwd else "right")], "row"
            elif rs == rd == 0:
                ay = self.r_arc_y + 14 + pitch * arc_k
                arc_k += 1
                a, b = C(self.els[src], "top"), C(self.els[dst], "top")
                E.pts, E.route = [a, (a[0], ay), (b[0], ay), b], "arc"
            elif rd > rs:                                    # 向后跨行：下 → 目标行上方的间隙 → 上
                gy = top[rd] - 64 - pitch * gap_k
                gap_k += 1
                a, b = C(self.els[src], "bottom"), C(self.els[dst], "top")
                E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
            else:                                            # 同行非相邻（非首行）或向前跨行：上 → 源行上方的间隙 → 下
                gy = top[rs] - 64 - pitch * gap_k
                gap_k += 1
                a, b = C(self.els[src], "top"), C(self.els[dst], "top" if rs == rd else "bottom")
                E.pts, E.route = [a, (a[0], gy), (b[0], gy), b], "elbow"
            self.edges.append(E)
        self._route_labels()

    def _route_labels(self):
        """先定全部折线再放标签：单行宽 ≤ ROUTE_LABEL_MAX_W，更长的匀称折成两行；row 路由的标签在线上方，
        其余压在水平段上（白底盖线）。标签沿自己的水平段滑动（优先中点），避开其他边的线段与已放标签。"""
        f, todo = self.f_label, []
        for k, E in enumerate(self.edges):
            if not E.label:
                continue
            lines = self.r_labs[k]
            lw = max(text_w(f, ln) for ln in lines) + 2 * LABEL_PAD
            lh = len(lines) * (FS_LABEL + LINE_GAP) + 2 * LABEL_PAD
            (xa, ya), (xb, _) = (E.pts[0], E.pts[-1]) if E.route == "row" else (E.pts[1], E.pts[2])
            todo.append((abs(xb - xa), k, E, lines, lw, lh, xa, xb, ya))
        todo.sort(key=lambda t: t[0])                         # 短线段先放：可挪余地小
        for _, k, E, lines, lw, lh, xa, xb, ya in todo:
            yc = ya - 2 - lh / 2 if E.route == "row" else ya
            lo, hi = min(xa, xb) + lw / 2, max(xa, xb) - lw / 2        # 标签留在自己的线段范围内
            mid = max(lo, min(hi, (xa + xb) / 2))
            cands = [mid] + [mid + s * d for d in range(8, int(abs(hi - lo)) + 9, 8) for s in (1, -1) if lo <= mid + s * d <= hi]
            xc = next((c for c in cands if not self._route_label_hits(E, [c - lw / 2, yc - lh / 2, c + lw / 2, yc + lh / 2])), mid)
            el = self._add(f"label{k + 1}", [xc - lw / 2, yc - lh / 2, xc + lw / 2, yc + lh / 2], "label", E.label,
                           font=f, fill=C_LABEL_BG, outline=C_LABEL_BG, inner_pad=LABEL_PAD)
            el.lines = lines
            E.label_el = el

    def _route_label_hits(self, E, r) -> bool:
        """候选标签框 r 是否压在别的边上，或与已放标签相交/间距不足 6px（自己的水平段不算）。"""
        for F in self.edges:
            if F is not E and any(seg_hits_rect(p, q, r) for p, q in zip(F.pts, F.pts[1:])):
                return True
            L = F.label_el
            if F is not E and L is not None and (inter(L.rect, r) or gap_lt(L.rect, r, 6)):
                return True
        return False

    # ------------------------------------------------------------ 审计
    LAYER = {"group": "c", "band": "c", "footer": "c",
             "item": "x", "band_item": "x", "output": "x", "node": "x", "gbar": "x",
             "label": "l", "bar": "d", "head": "d", "lane_head": "d", "title": "d", "gms": "d"}

    def _run_audit(self):
        A = self.audit
        W, H = self.W, self.H
        els = list(self.els.values())

        # 1 text-in-box
        bad = []
        for el in els:
            if not el.lines or el.font is None:
                continue
            fs = el.font.size / SCALE
            if el.rotated:
                th = len(el.lines) * (fs + 2)
                mw = max(text_w(el.font, c) for c in el.lines)
            else:
                th = len(el.lines) * (fs + LINE_GAP)
                mw = max(text_w(el.font, ln) for ln in el.lines)
            pad = getattr(el, "pad", INNER_PAD) if el.kind in ("item", "band_item", "node", "output", "label") else 0
            x0, y0, x1, y1 = el.rect
            if mw + 2 * pad > (x1 - x0) + 1 or th + 2 * pad > (y1 - y0) + 1:
                bad.append(f"{el.id}（需 {mw + 2 * pad:.0f}×{th + 2 * pad:.0f}，框 {x1 - x0:.0f}×{y1 - y0:.0f}）")
        A.add("text-in-box", not bad, "；".join(bad))

        # 2 node×node + 8 min-gap + 3 containment
        bad, badc = [], []
        for i in range(len(els)):
            for j in range(i + 1, len(els)):
                a, b = els[i], els[j]
                la, lb = self.LAYER.get(a.kind), self.LAYER.get(b.kind)
                if la == "d" and lb == "d":
                    # 标题/角标本来就画在标题条上，bar 与同容器的 head 不算相交
                    if "bar" in (a.kind, b.kind):
                        continue
                    if a.parent and a.parent == b.parent and inter(a.rect, b.rect):
                        bad.append(f"{a.id} 与 {b.id} 相交")
                    continue
                if la == "d" or lb == "d":
                    d, o = (a, b) if la == "d" else (b, a)
                    if o.kind == "label" and (inter(d.rect, o.rect) or gap_lt(d.rect, o.rect, 6)):
                        bad.append(f"标签 {o.id} 与 {d.id} 相交或间距不足")
                    continue
                if (a.parent and a.parent == b.id) or (b.parent and b.parent == a.id):
                    continue
                if inter(a.rect, b.rect):
                    bad.append(f"{a.id} 与 {b.id} 相交")
                elif gap_lt(a.rect, b.rect, 6):
                    bad.append(f"{a.id} 与 {b.id} 间距不足 6px")
        for el in els:
            if el.parent and el.parent in self.els and not contains(self.els[el.parent].rect, el.rect, 0):
                badc.append(f"{el.id} 超出容器 {el.parent}")
        A.add("node×node", not bad, "；".join(bad))
        A.add("min-gap", not [m for m in bad if "间距" in m], "")
        A.add("group-containment", not badc, "；".join(badc))

        # 4 label×edge（非自身边）
        bad = []
        for E in self.edges:
            L = E.label_el
            if L is None:
                continue
            for F in self.edges:
                if F is E:
                    continue
                for (p, q) in zip(F.pts, F.pts[1:]):
                    if seg_hits_rect(p, q, L.rect):
                        bad.append(f"标签「{L.text}」压在边 {F.src}→{F.dst} 上")
        A.add("label×edge", not bad, "；".join(bad))

        # 6 edge-through-node（只豁免源与目标本身；它们内部的条目仍有 INNER_PAD 余量，正常布局不会被端点碰到）
        bad = []
        for E in self.edges:
            skip = {E.src, E.dst}
            for (p, q) in zip(E.pts, E.pts[1:]):
                for el in els:
                    if el.id in skip or el.kind in ("label", "bar", "head", "lane_head", "title"):
                        continue
                    if seg_hits_rect(p, q, el.rect):
                        bad.append(f"边 {E.src}→{E.dst} 穿过 {el.id}")
        A.add("edge-through-node", not bad, "；".join(bad))

        # 5 text-in-canvas
        bad = [el.id for el in els if not contains([8, 8, W - 8, H - 8], el.rect, 0)]
        for E in self.edges:
            for (x, y) in E.pts:
                if not (8 <= x <= W - 8 and 8 <= y <= H - 8):
                    bad.append(f"边 {E.src}→{E.dst} 出界")
        A.add("text-in-canvas", not bad, "；".join(bad))

        # 7 font-size
        A.add("font-size", FS_NODE >= 18 and FS_LABEL >= 14 and FS_TAG >= 14, "")
        ar = W / H
        if not 0.9 <= ar <= 2.2:
            print(f"[draw] 警告: 长宽比 {ar:.2f} 超出 [0.9, 2.2]，图过长或过扁，建议减少分组或改布局", file=sys.stderr)

        # 9 term-consistency
        bad = []
        for v in self.spec.get("forbidden_variants", []):
            for el in els:
                if v in el.text:
                    bad.append(f"「{v}」出现在 {el.id}")
        A.add("term-consistency", not bad, "；".join(bad))

        # route 专属：spec 形状与数量上限（与布局共用同一检查）
        if self.type == "route":
            for name, ok, msg in self._route_spec_check():
                A.add(name, ok, msg)

        # 10 grayscale-safe（gantt / route 硬性 FAIL；framework/flow 仅提示）
        self._audit_grayscale()

    PAINTED = {"band", "footer", "group", "lane_head", "bar", "item", "band_item", "output", "node", "label",
               "gbar", "gms"}          # 实际会画出填充的元素种类

    def _audit_grayscale(self):
        """灰度打印安全：填充与底色亮度差 ≥40/255、填充与文字 ≥60/255、条带/容器有描边。
        gantt / route 为硬性 FAIL 项（route 的 objective、科学问题条带与 output 框也要有可分辨描边）；
        framework/flow 只在 audit.txt 打 PASS/提示行，不影响退出码。"""
        A = self.audit

        def lum(hexcol):                 # 标准相对亮度：sRGB → 线性 → 加权求和，返回 0–1
            c = hexcol.lstrip("#")
            if len(c) == 3:
                c = "".join(ch * 2 for ch in c)
            v = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

        WHITE = "#FFFFFF"
        bad, seen = [], set()
        for el in self.els.values():
            if el.kind in self.PAINTED and el.fill.upper() != WHITE:
                d0 = abs(lum(el.fill) - 1.0) * 255
                if d0 < 40 and (el.fill, WHITE) not in seen:
                    seen.add((el.fill, WHITE))
                    bad.append(f"填充 {el.fill} 与底色亮度差 {d0:.0f} < 40")
            if el.lines and el.font:
                d1 = abs(lum(el.fill) - lum(el.text_color)) * 255
                if d1 < 60 and (el.fill, el.text_color) not in seen:
                    seen.add((el.fill, el.text_color))
                    bad.append(f"文字 {el.text_color} 与底 {el.fill} 亮度差 {d1:.0f} < 60")
            if el.kind in ("gbar", "gms") or (self.type == "route" and el.kind in ("band", "output")):
                d2 = abs(lum(el.fill) - lum(el.outline)) * 255 if el.outline else 0   # 条带/容器必须有可分辨的深色描边
                if not el.outline or el.outline.upper() == el.fill.upper() or d2 < 8:
                    bad.append(f"{el.id} 缺少有效描边")
        if self.type in ("gantt", "route"):
            A.add("grayscale-safe", not bad, "；".join(bad))
        else:
            A.add("grayscale-safe", True, "PASS" if not bad else "提示：" + "；".join(bad))

    # ------------------------------------------------------------ 渲染
    def render(self, out: Path):
        W, H = self.W, self.H
        img = Image.new("RGB", (W * SCALE, H * SCALE), "white")
        d = ImageDraw.Draw(img)

        def R(r):
            return [v * SCALE for v in r]

        def draw_text(el: El):
            if not el.lines or el.font is None:
                return
            x0, y0, x1, y1 = [v * SCALE for v in el.rect]
            fs = el.font.size
            if el.rotated:
                lh = fs + 2 * SCALE
                total = lh * len(el.lines)
                ty = (y0 + y1) / 2 - total / 2
                for c in el.lines:
                    tw = d.textlength(c, font=el.font)
                    d.text(((x0 + x1) / 2 - tw / 2, ty), c, font=el.font, fill=C_TEXT)
                    ty += lh
                return
            lh = fs + LINE_GAP * SCALE
            total = lh * len(el.lines)
            pad = getattr(el, "pad", INNER_PAD) * SCALE if el.kind in ("item", "band_item", "node", "output", "label") else 0
            ty = (y0 + y1) / 2 - total / 2
            align_left = el.align_left or (el.kind in ("head",) and el.parent in self.els and self.els[el.parent].kind in ("band", "footer"))
            for ln in el.lines:
                tw = d.textlength(ln, font=el.font)
                tx = x0 + pad if align_left else ((x0 + x1) / 2 - tw / 2)
                d.text((tx, ty + fs * 0.1), ln, font=el.font, fill=el.text_color)
                ty += lh

        # 边（先画线，再白底标签，最后画框覆盖线端）
        for E in self.edges:
            pts = [(x * SCALE, y * SCALE) for (x, y) in E.pts]
            if len(pts) >= 2:
                d.line(pts, fill=C_EDGE, width=2 * SCALE, joint="curve")
            if E.label_el is not None:
                d.rectangle(R(E.label_el.rect), fill=C_LABEL_BG)
        # 箭头
        for E in self.edges:
            (px, py), (qx, qy) = E.pts[-2], E.pts[-1]
            ah = 7
            dx, dy = qx - px, qy - py
            if abs(dy) >= abs(dx):
                sgn = 1 if dy > 0 else -1
                tri = [(qx, qy), (qx - ah, qy - sgn * ah * 1.6), (qx + ah, qy - sgn * ah * 1.6)]
            else:
                sgn = 1 if dx > 0 else -1
                tri = [(qx, qy), (qx - sgn * ah * 1.6, qy - ah), (qx - sgn * ah * 1.6, qy + ah)]
            d.polygon([(x * SCALE, y * SCALE) for x, y in tri], fill=C_EDGE)

        # gantt 月份横轴：轴线与刻度短线（轴标题/刻度数字/里程碑走元素绘制）
        if self.type == "gantt":
            ay = self.g_axis_y * SCALE
            x0, x1 = self.g_x0 * SCALE, self.g_x1 * SCALE
            d.line([(x0, ay), (x1, ay)], fill=C_EDGE, width=2 * SCALE)
            for m in self.g_ticks:
                tx = self.g_xm(m) * SCALE
                d.line([(tx, ay - 5 * SCALE), (tx, ay + 5 * SCALE)], fill=C_EDGE, width=SCALE + 1)

        # 元素：容器与框
        order = {"band": 0, "footer": 0, "group": 0, "lane_head": 0, "bar": 1, "gms": 1, "gbar": 2, "output": 2,
                 "item": 2, "band_item": 2, "node": 2, "head": 3, "label": 4, "title": 3}
        for el in sorted(self.els.values(), key=lambda e: order.get(e.kind, 3)):
            r = R(el.rect)
            if el.kind in ("band", "footer", "group", "lane_head"):
                d.rounded_rectangle(r, radius=8 * SCALE, fill=el.fill, outline=el.outline, width=SCALE + 1)
            elif el.kind == "bar":
                d.rounded_rectangle([r[0] + (SCALE + 1), r[1] + (SCALE + 1), r[2] - (SCALE + 1), r[3]],
                                    radius=7 * SCALE, fill=el.fill, outline=el.outline, width=SCALE + 1)
            elif el.kind in ("item", "band_item", "output", "node"):
                d.rounded_rectangle(r, radius=6 * SCALE, fill=el.fill, outline=el.outline, width=SCALE + 1)
            elif el.kind == "gbar":                      # 阶段条：描边 2 逻辑像素（≥2px）
                d.rounded_rectangle(r, radius=4 * SCALE, fill=el.fill, outline=el.outline, width=2 * SCALE)
            elif el.kind == "gms":                       # 里程碑菱形
                x0, y0, x1, y1 = r
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                d.polygon([(cx, y0), (x1, cy), (cx, y1), (x0, cy)], fill=el.fill)
                d.line([(cx, y0), (x1, cy), (cx, y1), (x0, cy), (cx, y0)], fill=el.outline, width=SCALE)
            elif el.kind == "label":
                d.rectangle(r, fill=el.fill)
            draw_text(el)

        img.resize((W, H), Image.LANCZOS).save(out)

    def write_audit(self, path: Path):
        self.audit.write(path)
        for name, msg in self.audit.failures():
            print(f"[draw] 错误: 审计失败 {name}" + (f" — {msg}" if msg else ""), file=sys.stderr)
        n_ok = sum(1 for _, ok, _ in self.audit.items if ok)
        n = len(self.audit.items)
        if self.audit.failures():
            print(f"[draw] 完成(未通过): {path} ({self.W}x{self.H})，审计 {n_ok}/{n} 通过，见 {path.name}.audit.txt",
                  file=sys.stderr)
            sys.exit(1)
        print(f"[draw] 完成: {path} ({self.W}x{self.H}, 审计 {n} 项全部通过)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("out")
    args = ap.parse_args()
    sp = Path(args.spec)
    if not sp.exists():
        die(f"找不到 spec: {sp}")
    spec = json.loads(sp.read_text(encoding="utf-8"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig = Figure(spec)
    fig.W = W_LOGICAL
    fig.render(out)
    fig.write_audit(Path(str(out) + ".audit.txt"))


if __name__ == "__main__":
    main()

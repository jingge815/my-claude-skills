#!/usr/bin/env python3
"""fig_template.py — autoresearch 数据图统一模板（阶段 9 画图员用）。

用法：复制本文件为 figs/figN.py，改 draw() 内的数据来源与绘图语句后运行：
    python3 figs/figN.py          # 生成 figs/figN.png（退出码非 0 即 FAIL，不得嵌入）

硬约束（stage-9-figures.md）：
  1. 数据必须从实验结果文件（csv/json/log）直接读取，禁止手工键入数字；
  2. rcParams 与调色板保持本模板默认（全套图一个风格），除白底黑字外不改配色体系；
  3. 输出 dpi=300、图宽 ≥4.7 英寸（≈1410px，满足 check_paper_md.py P07 的 ≥1400px 审计）；
     单栏图 4.7–5.0 英寸宽、双栏对比图 7.1 英寸宽；图内术语与正文逐字一致；
  4. 生成后自检：数字与 06-实验总结.md 逐字一致，否则主动 sys.exit(1)。
"""

from __future__ import annotations

import csv
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# ---- 全套图统一风格（所有 figN.py 保持一致，勿改）----
matplotlib.rcParams.update({
    "font.family": "sans-serif",
    # 中文字体回退链：按机器可用性自动命中一个
    "font.sans-serif": ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
                        "SimHei", "Microsoft YaHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 9,
    "axes.titlesize": 9,
    "axes.labelsize": 9,
    "legend.fontsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.linewidth": 0.8,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
})

# 统一调色板（本文方法始终用 C0 强调色，baseline 用灰，对比方法用 C2..）
PALETTE = ["#1f4e79", "#999999", "#c0504d", "#4f81bd", "#9bbb59", "#8064a2"]
C_THIS, C_BASE = PALETTE[0], PALETTE[1]


def load_rows(path: str) -> list[dict]:
    """从实验导出的 csv 读数据（示例：轮次,方法,指标）。"""
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def draw() -> plt.Figure:
    """改这里：数据来源 + 绘图语句。示例为折线图，柱状/消融同理换 plotting 调用。"""
    rows = load_rows("06-实验/logs/example_results.csv")  # ← 改成真实结果文件
    x = sorted({int(r["轮次"]) for r in rows})
    series: dict[str, list[float]] = {}
    for r in rows:
        series.setdefault(r["方法"], []).append(float(r["指标"]))

    fig, ax = plt.subplots(figsize=(4.7, 3.0))  # 单栏宽（1410px@300dpi）；双栏对比图用 (7.1, 2.8)
    for name, ys in series.items():
        color = C_THIS if "本文" in name or "AY" in name else (C_BASE if "base" in name else None)
        ax.plot(x, ys, marker="o", markersize=3, linewidth=1.2, label=name,
                color=color or PALETTE[2 + len(name) % 4])
    ax.set_xlabel("训练轮次")            # ← 轴标签与正文/表格术语逐字一致
    ax.set_ylabel("准确率（%）")
    ax.legend(frameon=False)
    ax.grid(True, linewidth=0.3, alpha=0.4)
    return fig


def main() -> int:
    fig = draw()
    out = sys.argv[1] if len(sys.argv) > 1 else "figs/figN.png"
    fig.savefig(out)
    print(f"[fig] saved {out}")
    # 自检钩子：与 06-实验总结.md 的数字核对后，不一致时 return 1（不得静默通过）
    return 0


if __name__ == "__main__":
    sys.exit(main())

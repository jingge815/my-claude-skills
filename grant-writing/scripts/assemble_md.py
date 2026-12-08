#!/usr/bin/env python3
"""assemble_md.py — 把 05-分块/M1–M8.md 拼成 05-申请书.md（md 单一事实源），并把资料库引用占位 [Pxx]/[Dxx]
按首现顺序改写成 [n]、从卡片“引用条目”生成参考文献节。

用法：
    assemble_md.py <grant目录> [--structure nsfc2026|legacy] [--parts 05-分块] [--out 05-申请书.md]
                   [--index 02-资料库/index.md] [--extra-index 02-资料库/index-docs.md] [--json <report.json>]

分块与模块（见 references/stage-5-writing.md）：
    M1 题目、摘要、关键词             M2 1.1 研究意义            M3 1.2 研究现状
    M4 1.3 研究思路                   M5 2.1–2.3 研究内容、目标、科学问题
    M6 2.4–2.5 研究方案、技术路线      M7 2.6–2.9 特色创新、年度计划、国际合作、预期结果
    M8 （三）研究基础四小节与（四）其他需要说明
nsfc2026 结构下，官方“报告正文”说明句与（一）至（三）一级标题、括号提示由本脚本生成（保证逐字）；（四）其他需要说明由 M8 自带，M8 须含该一级标题与五项提示。
legacy 结构按 M1–M8 顺序直接拼接（标题由各分块自带）。

引用写法：分块里用资料库编号占位，如 [P07]、[P07][P16]、[D03]；本脚本按首现顺序改为 [1]、[2]…，
并从 index.md / index-docs.md 卡片的“引用条目”（GB/T 7714，正式版）生成“## 参考文献”。
分块里不得出现数字引用 [n]（避免与拼装后的编号混淆）。

退出码：0 成功；1 有错误（缺分块、占位编号无卡片、被引卡片缺引用条目、分块含数字引用）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PARTS = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8")
CITE_RE = re.compile(r"\[((?:P|D)\d{1,3})\]")
NUM_CITE_RE = re.compile(r"\[(\d{1,3})\]")
TYPE_MARK_RE = re.compile(r"\[(C|J|M|D|S|N|R|EB|Z)(?:/OL)?\]")
IND = "　　"
NOTICE = ("参照以下提纲撰写，要求内容翔实、清晰，层次分明，标题突出。申请书正文原则上不超过 30 页，鼓励简洁表达。"
          "请勿删除或改动下述提纲标题及括号中的文字。")


def parse_cards(text: str) -> dict[str, str]:
    cards: dict[str, str] = {}
    for block in re.split(r"(?m)^###\s+", text)[1:]:
        fields: dict[str, str] = {}
        for line in block.splitlines():
            m = re.match(r"^-\s*([^：:]+?)\s*[：:]\s*(.*)$", line)
            if m:
                fields[m.group(1).strip()] = m.group(2).strip()
        if re.match(r"[PD]\d+", fields.get("编号", "")):
            cards[fields["编号"]] = fields.get("引用条目", "")
    return cards


def load_parts(parts_dir: Path) -> tuple[dict[str, str], list[str]]:
    parts: dict[str, str] = {}
    errors: list[str] = []
    for name in PARTS:
        path = parts_dir / f"{name}.md"
        if not path.is_file():
            errors.append(f"缺分块 {path}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace").strip("\n")
        if not text.strip():
            errors.append(f"分块 {path} 为空")
        bad = NUM_CITE_RE.findall(text)
        if bad:
            errors.append(f"分块 {name} 含数字引用 {bad[:3]}：分块里只用资料库编号占位 [Pxx]/[Dxx]，编号由拼装脚本统一分配")
        parts[name] = text
    return parts, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="assemble_md.py", description="拼装 05-申请书.md 并生成参考文献节")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--structure", choices=["nsfc2026", "legacy"], default="nsfc2026")
    ap.add_argument("--parts", default=None, help="分块目录（默认 <grant_dir>/05-分块）")
    ap.add_argument("--out", default=None, help="输出文件（默认 <grant_dir>/05-申请书.md）")
    ap.add_argument("--index", default=None, help="资料库 index.md（默认 <grant_dir>/02-资料库/index.md）")
    ap.add_argument("--extra-index", default=None, help="非论文资料索引（默认 <grant_dir>/02-资料库/index-docs.md）")
    ap.add_argument("--json", dest="json_out", default=None, help="把拼装报告写到 JSON")
    args = ap.parse_args(argv)

    grant_dir = Path(args.grant_dir)
    parts_dir = Path(args.parts) if args.parts else grant_dir / "05-分块"
    out_path = Path(args.out) if args.out else grant_dir / "05-申请书.md"
    index = Path(args.index) if args.index else grant_dir / "02-资料库" / "index.md"
    extra = Path(args.extra_index) if args.extra_index else grant_dir / "02-资料库" / "index-docs.md"

    parts, errors = load_parts(parts_dir)
    cards: dict[str, str] = {}
    for p in (index, extra):
        if p.is_file():
            cards.update(parse_cards(p.read_text(encoding="utf-8", errors="replace")))
    if not cards:
        errors.append(f"资料库索引无卡片：{index}")

    p = parts
    if args.structure == "nsfc2026":
        body = "\n\n".join(x for x in (
            p.get("M1", ""),
            "## 报告正文（2026 版）", IND + NOTICE,
            "### （一）立项依据：", IND + "（为什么要开展此项研究，研究的科学技术价值如何）",
            p.get("M2", ""), p.get("M3", ""), p.get("M4", ""),
            "### （二）研究内容：", IND + "（提纲不做限制，请按照研究工作的自身逻辑撰写。应提炼出特色与创新点、年度研究计划）",
            p.get("M5", ""), p.get("M6", ""), p.get("M7", ""),
            "### （三）研究基础：", p.get("M8", ""),
        ) if x)
    else:
        body = "\n\n".join(p.get(name, "") for name in PARTS if p.get(name))

    # 引用占位 → 首现顺序编号
    order: list[str] = []
    for m in CITE_RE.finditer(body):
        pid = m.group(1)
        if pid not in order:
            order.append(pid)
    for pid in order:
        if pid not in cards:
            errors.append(f"占位编号 [{pid}] 在资料库索引里没有卡片")
        elif not cards[pid].strip():
            errors.append(f"卡片 {pid} 缺『引用条目』（GB/T 7714，正式版），无法生成参考文献")
        elif not TYPE_MARK_RE.search(cards[pid]):
            errors.append(f"卡片 {pid} 的引用条目缺文献类型标识 [C]/[J]/[EB/OL] 等：{cards[pid][:40]}")
    if errors:
        for e in errors:
            print(f"[assemble] E: {e}", file=sys.stderr)
        print(f"[assemble] 结果: 错误 {len(errors)}；未写出 {out_path}", file=sys.stderr)
        if args.json_out:
            Path(args.json_out).write_text(json.dumps({"errors": errors, "cited": order}, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1

    num = {pid: i + 1 for i, pid in enumerate(order)}
    body = CITE_RE.sub(lambda m: f"[{num[m.group(1)]}]", body)
    refs = "\n".join(f"[{num[pid]}] {cards[pid]}" for pid in order)
    doc = body + ("\n\n## 参考文献\n\n" + refs + "\n" if refs else "\n")
    out_path.write_text(doc, encoding="utf-8")
    print(f"[assemble] 已写出 {out_path}：分块 {'/'.join(name for name in PARTS if name in parts)}；引用 {len(order)} 条（{', '.join(f'{k}→{v}' for k, v in list(num.items())[:6])}{'…' if len(num) > 6 else ''}）")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps({"out": str(out_path), "cited": num, "errors": []}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""check_domain.py — 领域理解底稿与考核的机械校验（阶段 2b 末 / 阶段 3 前）。

用法：
    check_domain.py <grant目录> [--bids] [--json <report.json>] [--quiet]

检查项：
    D01 底稿六节       02-领域理解.md 存在，含对象与系统机制、实测失效、公认开放问题、
                       最接近工作、术语与口径、共识与争议六节
    D02 F/O/C 清单     实测失效 F≥3、公认开放问题 O≥3、最接近工作 C≥1；每条带资料库编号
                       （Pxx/Dxx）与页码；O 条带“已解/未解/部分解”判定；C 条带差异与来源等级
    D03 领域理解考核   02-领域理解考核.md 存在，机制题 ≥10，每题有答案且答案带页码
    D04 竞标应答       --bids 时检查每个 03-竞标-案*.md 含“领域理解应答”且至少 5 条作答
    D05 熔断状态       02-可行性熔断.md 若存在且状态为“触发”，本阶段不得通过

退出码：0（仅 W/I）或 1（E）。本脚本只查结构与字段；机制题判卷由领域考官人工执行。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

F_RE = re.compile(r"(?m)^\s*(?:\|\s*)?(F\d+)\b")
O_RE = re.compile(r"(?m)^\s*(?:\|\s*)?(O\d+)\b")
C_RE = re.compile(r"(?m)^\s*(?:\|\s*)?(C\d+)\b")
Q_RE = re.compile(r"(?m)^\s*(?:\|\s*)?(Q\d+)\b")
SRC_RE = re.compile(r"\b[PD]\d{1,3}\b")
PAGE_RE = re.compile(r"(?:p|第)\s*\d{1,3}\s*页?|页码\s*[:：]?\s*\d")
LEVEL_RE = re.compile(r"\bL[1-5]\b")


def clip(s: str, n: int = 40) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def line_has_src_page(line: str) -> bool:
    return bool(SRC_RE.search(line) and PAGE_RE.search(line))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_domain.py", description="领域理解底稿与考核校验 D01–D05")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--bids", action="store_true", help="同时检查 03-竞标-案*.md 的“领域理解应答”")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir)
    draft = grant / "02-领域理解.md"
    exam = grant / "02-领域理解考核.md"
    findings: list[tuple[str, str, str]] = []
    errors = 0

    def add(code: str, level: str, msg: str) -> None:
        nonlocal errors
        findings.append((code, level, msg))
        if level == "E":
            errors += 1

    if not draft.is_file():
        add("D01", "E", f"领域理解底稿不存在：{draft}")
    else:
        text = draft.read_text(encoding="utf-8", errors="replace")
        sections = ("对象与系统机制", "实测失效", "公认开放问题", "最接近工作", "术语与口径", "共识与争议")
        missing = [s for s in sections if s not in text]
        if missing:
            add("D01", "E", f"底稿缺节：{'、'.join(missing)}；六节固定，缺一节不进入阶段 3")
        else:
            add("D01", "I", "底稿六节齐全")

        for code, regex, minimum, label in (
            ("D02-F", F_RE, 3, "实测失效 F"),
            ("D02-O", O_RE, 3, "公认开放问题 O"),
            ("D02-C", C_RE, 1, "最接近工作 C"),
        ):
            lines = text.splitlines()
            rows: list[tuple[str, str]] = []
            for line in lines:
                m = regex.match(line)
                if m:
                    rows.append((m.group(1), line))
            if len(rows) < minimum:
                add(code, "E", f"{label} 仅 {len(rows)} 条，至少 {minimum} 条；没有就如实写“未检出”并记检索式")
                continue
            bad_src = [(k, line) for k, line in rows if not line_has_src_page(line)]
            if bad_src:
                add(code, "E", f"{label} {len(bad_src)} 条缺资料库编号或页码："
                                + "；".join(f"{k}『{clip(line, 32)}』" for k, line in bad_src[:3]))
            if code == "D02-O":
                bad_state = [(k, line) for k, line in rows if not re.search(r"已解|未解|部分解", line)]
                if bad_state:
                    add(code, "E", f"O 清单 {len(bad_state)} 条缺“已解/未解/部分解”判定："
                                    + "、".join(k for k, _ in bad_state[:5]))
            if code == "D02-C":
                bad_diff = [(k, line) for k, line in rows if "差异" not in line or not LEVEL_RE.search(line)]
                if bad_diff:
                    add(code, "E", f"C 表 {len(bad_diff)} 条缺“差异”或来源等级（L1–L5）："
                                    + "、".join(k for k, _ in bad_diff[:5]))
            if not any(f[0] == code and f[1] == "E" for f in findings):
                add(code, "I", f"{label} {len(rows)} 条，编号/页码/字段齐全")

    if not exam.is_file():
        add("D03", "E", f"领域理解考核不存在：{exam}")
    else:
        text = exam.read_text(encoding="utf-8", errors="replace")
        qs = sorted(set(Q_RE.findall(text)), key=lambda x: int(x[1:]))
        if len(qs) < 10:
            add("D03", "E", f"机制题仅 {len(qs)} 道，至少 10 道；领域考官按底稿与原文出题")
        else:
            no_answer = []
            for q in qs:
                block = text.split(q, 1)[-1][:600]
                if not re.search(r"答\s*[:：]|答案", block):
                    no_answer.append(q)
            if no_answer:
                add("D03", "E", f"{len(no_answer)} 道题缺答案：{'、'.join(no_answer[:6])}")
            else:
                add("D03", "I", f"机制题 {len(qs)} 道，均有答案")
        no_page = []
        for q in qs:
            block = text.split(q, 1)[-1][:600]
            if not PAGE_RE.search(block):
                no_page.append(q)
        if no_page:
            add("D03", "E", f"{len(no_page)} 道题答案缺页码：{'、'.join(no_page[:6])}；答案必须带原文页码")

    if args.bids:
        bids = sorted(grant.glob("03-竞标-案*.md"))
        if not bids:
            add("D04", "E", "未找到 03-竞标-案*.md；三案竞标缺交接物")
        for bid in bids:
            text = bid.read_text(encoding="utf-8", errors="replace")
            if "领域理解应答" not in text:
                add("D04", "E", f"{bid.name} 缺“领域理解应答”槽位")
                continue
            answers = re.findall(r"(?m)^\s*(?:[-*]|\d+[.、])\s*(?:答|A)\d*\s*[:：]", text)
            if len(answers) < 10:
                add("D04", "E", f"{bid.name} 领域理解应答仅 {len(answers)} 条，至少 10 条；逐题作答")
            else:
                add("D04", "I", f"{bid.name} 领域理解应答 {len(answers)} 条")

    fuse = grant / "02-可行性熔断.md"
    if fuse.is_file():
        text = fuse.read_text(encoding="utf-8", errors="replace")
        if re.search(r"状态\s*[:：]\s*已决定|用户已决定", text):
            add("D05", "I", "熔断已有用户决定（换轴/补文献资产/降级），按决定继续")
        elif re.search(r"状态\s*[:：]\s*触发|触发熔断|不得进入阶段 3", text):
            add("D05", "E", "双低熔断已触发：核心缺口缺 L1/L2 直接支撑，或团队资产为零；"
                            "先由用户选择换轴、补文献/资产或降级，不得进入阶段 3")
        else:
            add("D05", "I", "存在熔断记录但未标“触发”，按用户决定继续")
    else:
        add("D05", "I", "未触发双低熔断")

    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[domain] {code} {level}: {msg}")
    print(f"[domain] 结果: 错误 {errors} / 检查项 5")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""check_ledger.py — 模块内容底稿与分块文件的机械校验（阶段 5b 收尾）。

用法：
    check_ledger.py <grant目录> [--json <report.json>] [--quiet]

检查项：
    L01 分块齐全       05-分块/M1.md … M8.md 八个分块存在且非空
    L02 底稿结构       05-模块内容底稿.md 存在，含 M1–M8 八节，每节至少一行
    L03 底稿字段       每行含 正文位置 / 陈述 / 类型 / 依据 / 自证；类型在白名单；
                       依据带资料库编号（Pxx/Dxx）或领域理解编号（F/O/C）与页码
    L04 正文与底稿     05-申请书.md 存在；底稿中的“难点/创新/意义/问题/可行”类型至少各有 1 条
                       （确有项目没有该类陈述时，在底稿头部写“未设”并说明）

退出码：0（仅 W/I）或 1（E）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MODULES = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8")
TYPES = ("问题", "原因", "难点", "科学问题", "创新", "特色", "意义", "可行", "归纳")
SRC_RE = re.compile(r"\b(?:[PD]\d{1,3}|[FOC]\d{1,2})\b")
PAGE_RE = re.compile(r"(?:p|第)\s*\d{1,3}\s*页?|页码\s*[:：]?\s*\d")
SECTION_RE = re.compile(r"(?m)^#{2,4}\s*(M[1-8])\b")


def clip(s: str, n: int = 40) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_ledger.py", description="模块内容底稿校验 L01–L04")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir)
    parts_dir = grant / "05-分块"
    ledger = grant / "05-模块内容底稿.md"
    proposal = grant / "05-申请书.md"
    findings: list[tuple[str, str, str]] = []
    errors = 0

    def add(code: str, level: str, msg: str) -> None:
        nonlocal errors
        findings.append((code, level, msg))
        if level == "E":
            errors += 1

    missing_parts = [m for m in MODULES if not (parts_dir / f"{m}.md").is_file() or not (parts_dir / f"{m}.md").read_text(encoding="utf-8", errors="replace").strip()]
    if missing_parts:
        add("L01", "E", f"缺分块或分块为空：{'、'.join(missing_parts)}；M1–M8 八个分块必须齐全")
    else:
        add("L01", "I", "M1–M8 八个分块齐全且非空")

    if not proposal.is_file():
        add("L04", "E", f"正文不存在：{proposal}")
    if not ledger.is_file():
        add("L02", "E", f"模块内容底稿不存在：{ledger}")
    else:
        text = ledger.read_text(encoding="utf-8", errors="replace")
        sections = SECTION_RE.findall(text)
        missing_sec = [m for m in MODULES if m not in sections]
        if missing_sec:
            add("L02", "E", f"底稿缺模块节：{'、'.join(missing_sec)}；每模块一节，写清本模块的每条核心陈述")
        rows: list[tuple[str, list[str], str]] = []
        current = ""
        for line in text.splitlines():
            m = SECTION_RE.match(line)
            if m:
                current = m.group(1)
                continue
            if line.strip().startswith("|") and current:
                cells = split_row(line)
                if len(cells) >= 5 and not all(set(c) <= set("-: ") for c in cells):
                    if cells[0] in ("正文位置", "位置") or cells[1] in ("陈述", "陈述（论断、难点、创新、意义）"):
                        continue
                    rows.append((current, cells, line))
        empty_sec = [m for m in MODULES if m in sections and not any(r[0] == m for r in rows)]
        if empty_sec:
            add("L02", "E", f"底稿模块节无表格行：{'、'.join(empty_sec)}；每节至少登记一条陈述")
        bad = []
        for module, cells, line in rows:
            # 正文位置 | 陈述 | 类型 | 依据 | 自证
            pos, stmt, typ, basis, self = cells[0], cells[1], cells[2], cells[3], cells[4]
            if not (pos and stmt and self):
                bad.append((module, "有空字段", line))
                continue
            if typ not in TYPES:
                bad.append((module, f"类型『{typ}』不在白名单", line))
            if not (SRC_RE.search(basis) and PAGE_RE.search(basis)):
                bad.append((module, f"依据『{clip(basis, 24)}』缺编号或页码", line))
        if bad:
            add("L03", "E", f"底稿 {len(bad)} 行字段不合格：" + "；".join(f"{m} {why}『{clip(line, 28)}』" for m, why, line in bad[:4]))
        else:
            add("L03", "I", f"底稿 {len(rows)} 行字段齐全（位置/陈述/类型/依据/自证）")
        present_types = {r[1][2] for r in rows}
        required = {"问题", "难点", "创新", "意义"}
        if not required <= present_types:
            miss = required - present_types
            add("L04", "W", f"底稿缺陈述类型：{'、'.join(sorted(miss))}；确有未设的，在底稿头部写“未设 + 理由”")

    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[ledger] {code} {level}: {msg}")
    print(f"[ledger] 结果: 错误 {errors} / 检查项 4")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

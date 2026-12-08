#!/usr/bin/env python3
"""check_proof.py — 6c-2 校对状态机械校验（阶段 6c 收尾）。

用法：
    check_proof.py <grant目录> [--json <report.json>] [--quiet]

输入：`06-校对状态.json`

    {
      "rounds": 2,
      "open_severe": 0,
      "open_pending": 0,
      "files": ["06-校对问题单_第1路.md", "06-校对问题单_第2路.md", "06-校对问题单_第3路.md"],
      "recheck": "已复核，无新必改"
    }

检查：
    P01 状态文件存在且合法
    P02 必改（open_severe）为 0
    P03 待核实（open_pending）为 0
    P04 轮数 ≤20；至少 2 路问题单存在（fast 档至少 1 路）
    P05 复核结论非空

退出码：0（仅 W/I）或 1（E）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_proof.py", description="6c-2 校对状态校验")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir)
    path = grant / "06-校对状态.json"
    findings: list[tuple[str, str, str]] = []
    errors = 0

    def add(code: str, level: str, msg: str) -> None:
        nonlocal errors
        findings.append((code, level, msg))
        if level == "E":
            errors += 1

    if not path.is_file():
        add("P01", "E", f"校对状态不存在：{path}；6c-2 结束时由主 agent 写 rounds/open_severe/open_pending/files/recheck")
        data = {}
    else:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            data = {}
            add("P01", "E", f"校对状态不是合法 JSON：{exc}")
    if isinstance(data, dict) and data:
        if data.get("open_severe", 1) != 0:
            add("P02", "E", f"仍有必改未清零：open_severe={data.get('open_severe')}")
        if data.get("open_pending", 1) != 0:
            add("P03", "E", f"仍有待核实未清零：open_pending={data.get('open_pending')}")
        rounds = int(data.get("rounds", 0) or 0)
        if rounds > 20:
            add("P04", "E", f"校对轮数 {rounds} 超过 20 轮上限")
        files = [f for f in data.get("files", []) if isinstance(f, str)]
        depth = data.get("depth")
        if not depth:
            state_path = grant / "00-状态.json"
            if state_path.is_file():
                try:
                    depth = json.loads(state_path.read_text(encoding="utf-8")).get("depth")
                except Exception:
                    depth = None
        min_files = 1 if depth == "fast" else 2
        exist = [f for f in files if (grant / f).is_file()]
        if len(exist) < min_files:
            add("P04", "E", f"校对问题单不足：需要至少 {min_files} 路，实际存在 {len(exist)} 路")
        if not str(data.get("recheck", "")).strip():
            add("P05", "E", "缺复核结论（recheck）")
        if not any(f[0] in ("P02", "P03", "P04", "P05") and f[1] == "E" for f in findings):
            add("P05", "I", f"校对 {rounds} 轮，必改/待核实清零，问题单 {len(exist)} 路，复核结论在位")

    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[proof] {code} {level}: {msg}")
    print(f"[proof] 结果: 错误 {errors} / 检查项 5")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

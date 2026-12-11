#!/usr/bin/env python3
"""check_review.py — 矩阵审核与返工单的机械校验（阶段 6c 收尾）。

用法：
    check_review.py <grant目录> [--json <report.json>] [--quiet]

输入：
    06-审核矩阵.json    8 模块 × 6 侧重面的格子状态；由主 agent 维护，评审员只改自己格子的
                        问题单，不直接改矩阵
    06-返工单.json      每条问题一行；字段 id/module/lens/severity/owner/status/recheck_by/verdict

检查项：
    V01 矩阵结构     8 模块 × 6 侧重面共 48 格，每格 status ∈ 通过 / 遗留-用户签 / 返工中 / 待审
    V02 格子闭合     全部通过；遗留-用户签 须有 06-用户签.md 的对应条目
    V03 返工单字段   id 唯一，module/lens/severity/owner/status 齐全
    V04 复审独立     必改与待核实必须 status=fixed、verdict=pass，且 recheck_by ≠ owner
    V05 无开放项     不得存在 status=open / rechecking / verdict 空 的必改项

退出码：0（仅 W/I）或 1（E）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MODULES = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8")
LENSES = ("L1", "L2", "L3", "L4", "L5", "L6")
SEVERE = ("必改", "待核实")
STATUS_OK = ("通过", "遗留-用户签")


def clip(s: str, n: int = 40) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_review.py", description="矩阵审核与返工单校验 V01–V05")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir)
    matrix_path = grant / "06-审核矩阵.json"
    rework_path = grant / "06-返工单.json"
    sign_path = grant / "06-用户签.md"
    lenses = LENSES
    state_path = grant / "00-状态.json"
    if state_path.is_file():
        try:
            depth = json.loads(state_path.read_text(encoding="utf-8")).get("depth", "standard")
            if depth == "fast":
                lenses = ("L1", "L3", "L4", "L6")
        except Exception:
            pass
    findings: list[tuple[str, str, str]] = []
    errors = 0

    def add(code: str, level: str, msg: str) -> None:
        nonlocal errors
        findings.append((code, level, msg))
        if level == "E":
            errors += 1

    if not matrix_path.is_file():
        add("V01", "E", f"审核矩阵不存在：{matrix_path}")
    else:
        try:
            data = json.loads(matrix_path.read_text(encoding="utf-8"))
        except Exception as exc:
            data = None
            add("V01", "E", f"审核矩阵不是合法 JSON：{exc}")
        if isinstance(data, dict):
            cells = data.get("cells", [])
            got = {(c.get("module"), c.get("lens")) for c in cells if isinstance(c, dict)}
            missing = [(m, l) for m in MODULES for l in lenses if (m, l) not in got]
            if missing:
                add("V01", "E", f"矩阵缺 {len(missing)} 格：{'、'.join(f'{m}-{l}' for m, l in missing[:8])}")
            open_cells = []
            for c in cells:
                if not isinstance(c, dict):
                    continue
                status = c.get("status", "")
                if status not in STATUS_OK + ("返工中", "待审"):
                    add("V01", "E", f"{c.get('module')}-{c.get('lens')} 状态非法『{status}』")
                if status in ("返工中", "待审") or (c.get("open") or 0) > 0:
                    open_cells.append(f"{c.get('module')}-{c.get('lens')}({status},open={c.get('open', 0)})")
                if status == "遗留-用户签" and not sign_path.is_file():
                    add("V02", "E", f"{c.get('module')}-{c.get('lens')} 标遗留-用户签，但缺 06-用户签.md")
            if open_cells:
                add("V02", "E", f"{len(open_cells)} 格未闭合：{'、'.join(open_cells[:10])}")
            else:
                add("V02", "I", f"矩阵 {len(cells)} 格全部闭合")

    if not rework_path.is_file():
        add("V03", "E", f"返工单不存在：{rework_path}")
    else:
        try:
            issues = json.loads(rework_path.read_text(encoding="utf-8"))
        except Exception as exc:
            issues = None
            add("V03", "E", f"返工单不是合法 JSON：{exc}")
        if isinstance(issues, list):
            ids = [str(i.get("id", "")) for i in issues if isinstance(i, dict)]
            dup = sorted({x for x in ids if ids.count(x) > 1 and x})
            if dup:
                add("V03", "E", f"返工单 id 重复：{'、'.join(dup[:6])}")
            bad_field = []
            for i in issues:
                if not isinstance(i, dict):
                    continue
                for key in ("id", "module", "lens", "severity", "owner", "status"):
                    if not i.get(key):
                        bad_field.append(f"{i.get('id', '?')} 缺 {key}")
            if bad_field:
                add("V03", "E", f"返工单字段缺失：{'；'.join(bad_field[:6])}")
            open_severe = []
            for i in issues:
                if not isinstance(i, dict):
                    continue
                if i.get("severity") not in SEVERE:
                    continue
                if i.get("status") != "fixed" or i.get("verdict") != "pass":
                    open_severe.append(f"{i.get('id')}({i.get('status')}/{i.get('verdict')})")
                    continue
                if not i.get("recheck_by") or i.get("recheck_by") == i.get("owner"):
                    open_severe.append(f"{i.get('id')} 复审人缺失或与修复人相同")
            if open_severe:
                add("V04", "E", f"必改/待核实未闭合或复审不独立：{'；'.join(open_severe[:8])}")
            else:
                severe_n = sum(1 for i in issues if isinstance(i, dict) and i.get("severity") in SEVERE)
                add("V04", "I", f"必改/待核实 {severe_n} 条均已独立复审通过")
            open_any = [str(i.get("id")) for i in issues if isinstance(i, dict) and i.get("status") in ("open", "rechecking")]
            if open_any:
                add("V05", "E", f"仍有开放项：{'、'.join(open_any[:8])}")
            else:
                add("V05", "I", "无开放项")

    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[review] {code} {level}: {msg}")
    print(f"[review] 结果: 错误 {errors} / 检查项 5")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

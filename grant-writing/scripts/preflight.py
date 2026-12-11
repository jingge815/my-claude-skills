#!/usr/bin/env python3
"""preflight.py — 交付前总校验：门禁、哈希、矩阵、返工单、状态机（唯一交付入口）。

用法：
    preflight.py <grant目录> [--allow-legacy] [--json <report.json>] [--quiet]

检查：
    P01 状态机        00-状态.json 的阶段按顺序全部 passed，后序阶段不得先于前序通过
    P02 门禁记录      gates/2b|3|5b|6b|6c|6d.json 存在，所有检查 exit=0，报告文件存在
    P03 产物哈希      门禁记录里的产物 sha256 与当前文件一致（门禁后改一个字即失效）
    P04 审核矩阵      06-审核矩阵.json 全部格子通过；遗留-用户签须有 06-用户签.md（--allow-legacy）
    P05 返工单        必改/待核实 fixed + verdict=pass + recheck_by≠owner
    P06 交付物        05-申请书.md、05-申请书.docx、07-AI使用声明.md 存在

退出码：0 可交付；1 有阻断项。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

MODULES = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8")
LENSES = ("L1", "L2", "L3", "L4", "L5", "L6")
STAGE_ORDER = ("1", "2a", "2b", "3", "2c", "4", "5a", "5b", "5c", "6a", "6b", "6c", "6d")
GATES = ("1", "2a", "2b", "3", "2c", "4", "5a", "5b", "5c", "6a", "6b", "6c", "6d")
SEVERE = ("必改", "待核实")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="preflight.py", description="交付前总校验")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--allow-legacy", action="store_true", help="允许矩阵中的“遗留-用户签”，须有 06-用户签.md")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir).resolve()
    findings: list[tuple[str, str, str]] = []
    errors = 0

    def add(code: str, level: str, msg: str) -> None:
        nonlocal errors
        findings.append((code, level, msg))
        if level == "E":
            errors += 1

    # P01 状态机
    state_path = grant / "00-状态.json"
    if not state_path.is_file():
        add("P01", "E", f"状态文件不存在：{state_path}")
        state = {}
    else:
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception as exc:
            state = {}
            add("P01", "E", f"状态文件不是合法 JSON：{exc}")
    stages = state.get("stages", {}) if isinstance(state, dict) else {}
    depth = state.get("depth", "standard") if isinstance(state, dict) else "standard"
    lenses = ("L1", "L3", "L4", "L6") if depth == "fast" else LENSES
    seen_unpassed = None
    for stage in STAGE_ORDER:
        item = stages.get(stage, {})
        status = item.get("status", "missing")
        if status != "passed":
            if seen_unpassed is None:
                seen_unpassed = stage
            # 后序 passed 而前序未 passed，是明确违规
            if any(stages.get(s, {}).get("status") == "passed" for s in STAGE_ORDER[STAGE_ORDER.index(stage) + 1:]):
                add("P01", "E", f"阶段 {stage} 未 passed（{status}），其后却有 passed 阶段；状态机顺序违规")
        elif seen_unpassed:
            add("P01", "E", f"阶段 {stage} passed，但前序 {seen_unpassed} 未 passed")
    if not any(f[0] == "P01" and f[1] == "E" for f in findings):
        add("P01", "I", "阶段状态按序全部 passed")

    # P02 门禁记录
    gate_data: dict[str, dict] = {}
    for stage in GATES:
        gp = grant / "gates" / f"{stage}.json"
        if not gp.is_file():
            add("P02", "E", f"缺门禁记录：{gp}（用 record_gate.py {grant} {stage} 生成）")
            continue
        try:
            gate = json.loads(gp.read_text(encoding="utf-8"))
        except Exception as exc:
            add("P02", "E", f"门禁记录不是合法 JSON：{gp}（{exc}）")
            continue
        gate_data[stage] = gate
        if not gate.get("passed"):
            add("P02", "E", f"门禁 {stage} 未通过：{gate.get('checks')}")
        for name, info in (gate.get("checks") or {}).items():
            if info.get("exit") != 0:
                add("P02", "E", f"门禁 {stage} 的 {name} 退出码 {info.get('exit')}")
            report = info.get("report")
            if report and not (grant / report).is_file():
                add("P02", "E", f"门禁 {stage} 的 {name} 报告不存在：{report}")

    # P03 哈希
    for stage, gate in gate_data.items():
        for rel, digest in (gate.get("artifacts") or {}).items():
            p = grant / rel
            if not p.is_file():
                add("P03", "E", f"门禁 {stage} 的产物缺失：{rel}")
            elif sha256(p) != digest:
                add("P03", "E", f"门禁 {stage} 后产物被修改：{rel}（重跑 record_gate.py {grant} {stage}）")
    if gate_data and not any(f[0] == "P03" and f[1] == "E" for f in findings):
        add("P03", "I", f"门禁 {len(gate_data)} 个，产物哈希一致")

    # P04 审核矩阵
    matrix_path = grant / "06-审核矩阵.json"
    if not matrix_path.is_file():
        add("P04", "E", f"审核矩阵不存在：{matrix_path}")
    else:
        try:
            matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
            cells = matrix.get("cells", [])
        except Exception as exc:
            cells = []
            add("P04", "E", f"审核矩阵不是合法 JSON：{exc}")
        got = {(c.get("module"), c.get("lens")) for c in cells if isinstance(c, dict)}
        missing = [(m, l) for m in MODULES for l in lenses if (m, l) not in got]
        if missing:
            add("P04", "E", f"矩阵缺 {len(missing)} 格：{'、'.join(f'{m}-{l}' for m, l in missing[:8])}")
        sign = grant / "06-用户签.md"
        for c in cells:
            if not isinstance(c, dict):
                continue
            status = c.get("status", "")
            if status == "通过":
                continue
            if status == "遗留-用户签" and args.allow_legacy and sign.is_file() and str(c.get("module")) in sign.read_text(encoding="utf-8", errors="replace"):
                continue
            add("P04", "E", f"矩阵 {c.get('module')}-{c.get('lens')} 未闭合：{status}(open={c.get('open', 0)})")
        if cells and not any(f[0] == "P04" and f[1] == "E" for f in findings):
            add("P04", "I", f"审核矩阵 {len(cells)} 格全部通过")

    # P05 返工单
    rework_path = grant / "06-返工单.json"
    if not rework_path.is_file():
        add("P05", "E", f"返工单不存在：{rework_path}")
    else:
        try:
            issues = json.loads(rework_path.read_text(encoding="utf-8"))
        except Exception as exc:
            issues = []
            add("P05", "E", f"返工单不是合法 JSON：{exc}")
        open_severe = []
        for i in issues:
            if not isinstance(i, dict) or i.get("severity") not in SEVERE:
                continue
            if i.get("status") != "fixed" or i.get("verdict") != "pass":
                open_severe.append(str(i.get("id", "?")))
            elif not i.get("recheck_by") or i.get("recheck_by") == i.get("owner"):
                open_severe.append(f"{i.get('id', '?')}(复审不独立)")
        if open_severe:
            add("P05", "E", f"必改/待核实未闭合或复审不独立：{'、'.join(open_severe[:10])}")
        else:
            add("P05", "I", f"返工单 {len(issues)} 条，必改/待核实均已独立复审")

    # P06 交付物
    for rel in ("05-申请书.md", "05-申请书.docx", "07-AI使用声明.md"):
        if not (grant / rel).is_file():
            add("P06", "E", f"交付物缺失：{rel}")

    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[preflight] {code} {level}: {msg}")
    print(f"[preflight] 结果: 错误 {errors} / 检查项 6 —— {'可交付' if errors == 0 else '不可交付'}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors, "deliverable": errors == 0}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

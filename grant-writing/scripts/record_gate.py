#!/usr/bin/env python3
"""record_gate.py — 跑阶段检查、写门禁记录、更新状态（主 agent 唯一可用的“通过”入口）。

用法：
    record_gate.py <grant目录> <阶段> [--allow-fail] [--dry-run] [--json <report.json>]

阶段与检查：
    2b   领域理解底稿/考核 + 资料库文献质量（check_domain --bids 否；check_refs --library-only）
    3    领域理解底账/考核 + 三案应答 + 四段卡/摘要卡 + 论证底账（check_domain/check_cards/check_argument --scheme-only）
    5b   assemble_md + check_md(--allow C03,C04,C18) + check_refs + check_cards + check_ledger + check_argument
    6b   check_md + check_refs + check_cards + check_argument（含分节双审哈希）
    6c   check_review（矩阵与返工单）
    6d   build_docx + verify_docx

行为：
    - 逐项运行检查，记录退出码与报告路径；任一非 0 则该阶段不写 passed；
    - 写 gates/<阶段>.json，含每个检查的退出码、报告路径、产物的 sha256；
    - 只有全部检查通过才把 00-状态.json 的该阶段置 passed；否则置 failed；
    - 主 agent 不得手改 gates/<阶段>.json 或 00-状态.json 的 gate 字段。

退出码：0 全过；1 有检查失败（或 --allow-fail 时仍记录但不阻断，由 preflight 复核）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

S = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def stage_spec(grant: Path) -> dict[str, dict]:
    py = sys.executable
    proposal = grant / "05-申请书.md"
    spine = grant / "02-主线脉络.md"
    scripts = grant / "scripts"
    return {
        "1": {
            "name": "选题与锚定",
            "artifacts": ["01-选题锚定.md", "02-主线脉络.md"],
            "checks": [],
        },
        "2a": {
            "name": "选题轮调研 R1",
            "artifacts": ["02-资料库/index.md", "02-撞题核查.md", "02-资料库/背景数字核验.md"],
            "checks": [],
        },
        "2b": {
            "name": "主线轮调研与领域理解",
            "artifacts": ["02-领域理解.md", "02-领域理解考核.md", "02-资料库/index.md", "02-资料库/证据覆盖.md"],
            "checks": [
                ("check_domain", [py, str(S / "check_domain.py"), str(grant), "--json", str(scripts / "check_domain.json")]),
                ("check_refs", [py, str(S / "check_refs.py"), str(grant), "--library-only", "--json", str(scripts / "check_refs.json")]),
            ],
        },
        "3": {
            "name": "三案竞标与思路方案",
            "artifacts": ["03-竞标-案A.md", "03-竞标-案B.md", "03-竞标-案C.md", "03-方案竞标.md",
                          "03-思路方案.md", "03-对应链.csv", "03-定向补查清单.md", "03-论证底账.json"],
            "checks": [
                ("check_domain", [py, str(S / "check_domain.py"), str(grant), "--bids", "--json", str(scripts / "check_domain.json")]),
                ("check_cards", [py, str(S / "check_cards.py"), str(grant), "--scheme-only", "--json", str(scripts / "check_cards.json")]),
                ("check_argument", [py, str(S / "check_argument.py"), str(grant), "--scheme-only", "--json", str(scripts / "check_argument.json")]),
            ],
        },
        "5b": {
            "name": "分块撰写与拼装",
            "artifacts": ["05-申请书.md", "03-思路方案.md", "03-论证底账.json", "05-模块内容底稿.md", "06-分节双审.json",
                          "05-分块/M1.md", "05-分块/M2.md", "05-分块/M3.md", "05-分块/M4.md",
                          "05-分块/M5.md", "05-分块/M6.md", "05-分块/M7.md", "05-分块/M8.md"],
            "checks": [
                ("assemble_md", [py, str(S / "assemble_md.py"), str(grant), "--json", str(scripts / "assemble_md.json")]),
                ("check_md", [py, str(S / "check_md.py"), str(proposal), "--structure", "nsfc2026",
                              "--spine", str(spine), "--allow", "C03,C04,C18",
                              "--json", str(scripts / "check_md.json")]),
                ("check_refs", [py, str(S / "check_refs.py"), str(grant), "--json", str(scripts / "check_refs.json")]),
                ("check_cards", [py, str(S / "check_cards.py"), str(grant), "--json", str(scripts / "check_cards.json")]),
                ("check_ledger", [py, str(S / "check_ledger.py"), str(grant), "--json", str(scripts / "check_ledger.json")]),
                ("check_argument", [py, str(S / "check_argument.py"), str(grant), "--json", str(scripts / "check_argument.json")]),
            ],
        },
        "6b": {
            "name": "机械校验与两张清单",
            "artifacts": ["05-申请书.md", "06-质量自检.md", "06-文献审计.md", "03-论证底账.json", "06-分节双审.json", "figs/fig1.spec.json"],
            "checks": [
                ("check_md", [py, str(S / "check_md.py"), str(proposal), "--structure", "nsfc2026",
                              "--spine", str(spine), "--json", str(scripts / "check_md.json")]),
                ("check_refs", [py, str(S / "check_refs.py"), str(grant), "--json", str(scripts / "check_refs.json")]),
                ("check_cards", [py, str(S / "check_cards.py"), str(grant), "--json", str(scripts / "check_cards.json")]),
                ("check_argument", [py, str(S / "check_argument.py"), str(grant), "--json", str(scripts / "check_argument.json")]),
            ],
        },
        "6c": {
            "name": "矩阵审核与复审",
            "artifacts": ["05-申请书.md", "06-审核矩阵.json", "06-返工单.json", "06-校对状态.json"],
            "checks": [
                ("check_review", [py, str(S / "check_review.py"), str(grant), "--json", str(scripts / "check_review.json")]),
                ("check_proof", [py, str(S / "check_proof.py"), str(grant), "--json", str(scripts / "check_proof.json")]),
            ],
        },
        "6d": {
            "name": "构建 docx",
            "artifacts": ["05-申请书.md", "05-申请书.docx"],
            "checks": [
                ("build_docx", [py, str(S / "build_docx.py"), str(proposal), "--out", str(grant / "05-申请书.docx")]),
                ("verify_docx", [py, str(S / "verify_docx.py"), str(grant / "05-申请书.docx"), str(proposal),
                                 "--json", str(scripts / "verify_docx.json")]),
            ],
        },
        "2c": {
            "name": "定向轮补查 R3",
            "artifacts": ["03-定向补查清单.md"],
            "checks": [],
        },
        "4": {
            "name": "格式与版面",
            "artifacts": ["04-格式说明.md"],
            "checks": [],
        },
        "5a": {
            "name": "前期基础盘点",
            "artifacts": ["05-前期基础盘点.md"],
            "checks": [],
        },
        "5c": {
            "name": "专职绘图",
            "artifacts": ["figs/fig1.spec.json", "figs/fig1.png", "figs/fig1.png.audit.txt"],
            "checks": [],
        },
        "6a": {
            "name": "独立模拟函评",
            "artifacts": ["06-模拟函评_第1轮.md"],
            "checks": [],
        },
    }


def run_check(name: str, cmd: list[str], log_dir: Path) -> dict:
    log_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (log_dir / f"{name}.log").write_text(
        f"$ {' '.join(cmd)}\n\n[stdout]\n{proc.stdout}\n[stderr]\n{proc.stderr}", encoding="utf-8")
    return {"exit": proc.returncode, "cmd": cmd, "stdout_tail": proc.stdout.strip().splitlines()[-6:]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="record_gate.py", description="跑阶段检查并写门禁记录")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("stage", choices=["1", "2a", "2b", "3", "2c", "4", "5a", "5b", "5c", "6a", "6b", "6c", "6d"], help="要记录的阶段")
    ap.add_argument("--allow-fail", action="store_true", help="有检查失败时仍写记录，但不置 passed")
    ap.add_argument("--dry-run", action="store_true", help="只跑检查，不写 gate/状态")
    ap.add_argument("--json", dest="json_out", default=None, help="把门禁记录另存一份到该路径")
    args = ap.parse_args(argv)

    grant = Path(args.grant_dir).resolve()
    spec = stage_spec(grant)[args.stage]
    gates_dir = grant / "gates"
    scripts_dir = grant / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)

    missing = [a for a in spec["artifacts"] if not (grant / a).is_file()]
    if missing:
        print(f"[gate] E: 阶段 {args.stage} 缺产物：{'、'.join(missing)}", file=sys.stderr)
        if args.dry_run:
            return 1
        record = {
            "stage": args.stage,
            "name": spec["name"],
            "created": datetime.now().astimezone().isoformat(timespec="seconds"),
            "passed": False,
            "missing": missing,
            "checks": {},
            "artifacts": {},
        }
        gates_dir.mkdir(parents=True, exist_ok=True)
        gate_path = gates_dir / f"{args.stage}.json"
        gate_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        status_path = grant / "00-状态.json"
        state = {}
        if status_path.is_file():
            try:
                state = json.loads(status_path.read_text(encoding="utf-8"))
            except Exception:
                state = {}
        state.setdefault("stages", {})[args.stage] = {
            "name": spec["name"], "status": "failed",
            "gate": f"缺产物：{'、'.join(missing)}", "date": datetime.now().date().isoformat(),
            "gate_file": str(gate_path.relative_to(grant)),
        }
        status_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1

    checks: dict[str, dict] = {}
    for name, cmd in spec["checks"]:
        print(f"[gate] 跑 {name} ...")
        checks[name] = run_check(name, cmd, gates_dir)
        print(f"[gate] {name}: exit={checks[name]['exit']}")
        if checks[name]["exit"] != 0:
            for line in checks[name]["stdout_tail"]:
                print(f"    {line}")

    if args.dry_run:
        print("[gate] dry-run，不写记录")
        return 0 if all(c["exit"] == 0 for c in checks.values()) else 1

    artifacts = {a: sha256(grant / a) for a in spec["artifacts"] if (grant / a).is_file()}
    ok = all(c["exit"] == 0 for c in checks.values()) and not missing
    record = {
        "stage": args.stage,
        "name": spec["name"],
        "created": datetime.now().astimezone().isoformat(timespec="seconds"),
        "passed": ok,
        "checks": {k: {"exit": v["exit"], "cmd": v["cmd"],
                       "report": str(scripts_dir / f"{k}.json") if (scripts_dir / f"{k}.json").is_file() else None}
                   for k, v in checks.items()},
        "artifacts": artifacts,
    }
    gates_dir.mkdir(parents=True, exist_ok=True)
    gate_path = gates_dir / f"{args.stage}.json"
    gate_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    status_path = grant / "00-状态.json"
    state = {}
    if status_path.is_file():
        try:
            state = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    stages = state.setdefault("stages", {})
    stages[args.stage] = {
        "name": spec["name"],
        "status": "passed" if ok else "failed",
        "gate": "；".join(f"{k}={v['exit']}" for k, v in checks.items()),
        "date": datetime.now().date().isoformat(),
        "gate_file": str(gate_path.relative_to(grant)),
    }
    if ok:
        state["current_stage"] = args.stage
    status_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[gate] {'通过' if ok else '未通过'}；记录写入 {gate_path}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

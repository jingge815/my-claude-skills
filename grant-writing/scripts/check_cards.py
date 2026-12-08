#!/usr/bin/env python3
"""check_cards.py — 阶段 3 四段卡/摘要卡与正文的机械对账（5b 收尾 / 6b 卡对账）。

用法：
    check_cards.py <grant目录> [--scheme 03-思路方案.md] [--proposal 05-申请书.md]
                   [--scheme-only] [--json <report.json>] [--quiet]

检查项：
    K01 卡结构       研究意义四段卡（P1–P4）与摘要三段卡（P1–P3）存在，行与证据列齐全；
                     P2–P4 的承接词、四段的论断列为空记 E（缺列等于链条无法检查）
    K02 数字对账     正文 1.1/摘要出现的数字必须在对应卡的数字列；卡内数字应在正文出现（W，回阶段 3 改卡或删）
    K03 政策对账     正文 1.1 的政策引用与四段卡 P1 政策列一致（默认都应为“无”）（W）
    K04 承接链       四段卡 P2–P4 的承接词须同时出现在正文 1.1 第 1 段的末两句（P1 末句列出的需要就是后三段的主题）
                     与本段首句里；对不上 E（P2 另起一个 P1 没提出的问题，正是“供需矛盾”式跑题的形状）。
                     缺承接词同样 E；没有任何可检查的承接词时不得输出“通过”
    K05 段数         正文 1.1 段数须等于 4（研究意义四段漏斗）；不等 W

    --scheme-only    只查阶段 3 的思路方案卡片结构（K01）；不要求正文存在，不跑 K02–K05

退出码：0（仅 W/I）或 1（E）。W 级项由评审员逐条处置。
卡片表头（stage-3-bid-argument.md 固定表）：
    研究意义四段卡：| 段 | 一句话 | 承接词 | 数字（逐个，含支撑判断） | 论断（各带编号） | 证据（编号/等级） | 政策 |
    摘要三段卡：    | 段 | 一句话 | 数字 | 证据（编号/等级） |
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|倍|EFLOPS|万吨|吨|亿个|亿|万个|万|项|台|个|名|份|小时|机时|篇|套|次)")
NUMERAL = r"(?:\d+|[二两三四五六七八九十]+)"
SCAFFOLD_RE = re.compile(NUMERAL + r"\s*(?:类方法|类工作|类机制|类方案|类成果|个方面|个研究面|个研究难点|个层次|个条件|个关键科学问题|个研究内容|个方向)")
CLASS_METHOD_RE = re.compile(NUMERAL + r"\s*类.{0,12}(?:方法|机制|方案|工作|成果|解|基元|做法|思路|技术|路线|系统|框架|模型)")
POLICY_RE = re.compile(r"国务院|工业和信息化部|工信部|国发|〔20\d{2}〕|国家发展改革委|科技部|财政部")
MARK_RE = re.compile(r"\{\{/?[bu]\}\}|\*\*")


def clip(s: str, n: int = 30) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def extract_section(text: str, heading_re: str, next_re: str) -> str:
    m = re.search(heading_re, text, re.M)
    if not m:
        return ""
    n = re.search(next_re, text[m.end():], re.M)
    return text[m.end(): m.end() + n.start()] if n else text[m.end():]


def parse_card_table(text: str, title: str, levels: tuple[str, ...]) -> dict[str, dict[str, str]]:
    m = re.search(rf"(?m)^\s*#*\s*\**{re.escape(title)}(?:（[^）]*）|\([^)]*\))?\**\s*$", text)
    if not m:
        return {}
    lines = text[m.end():].splitlines()
    rows: list[str] = []
    for line in lines:
        if line.strip().startswith("|"):
            rows.append(line.strip())
        elif rows:
            break
    if len(rows) < 2:
        return {}
    header = [c.strip() for c in rows[0].strip("|").split("|")]

    def norm(h: str) -> str:
        for key in ("段", "一句话", "承接词", "数字", "论断", "证据", "政策"):
            if h.startswith(key):
                return key
        return h

    cards: dict[str, dict[str, str]] = {}
    for row in rows[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if not cells:
            continue
        key = cells[0].upper()
        if key in levels:
            cards[key] = {norm(header[i]) if i < len(header) else f"col{i}": cells[i] for i in range(len(cells))}
    return cards


def bare_numbers(text: str) -> set[str]:
    text = SCAFFOLD_RE.sub(" ", text)
    text = CLASS_METHOD_RE.sub(" ", text)
    return {re.sub(r"\s+", "", n) for n in NUM_RE.findall(text)}


def split_kw(cell: str) -> list[str]:
    return [k for k in re.split(r"[、，,；;/\s]+", MARK_RE.sub("", cell)) if len(k) >= 2 and k not in ("—", "-", "无", "不适用")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_cards.py", description="四段卡/摘要卡与正文机械对账 K01–K05")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--scheme", default=None, help="思路方案 md（默认 <grant_dir>/03-思路方案.md）")
    ap.add_argument("--proposal", default=None, help="申请书 md（默认 <grant_dir>/05-申请书.md）")
    ap.add_argument("--scheme-only", action="store_true", help="只查阶段 3 的思路方案卡片结构（K01）")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)

    grant_dir = Path(args.grant_dir)
    scheme = Path(args.scheme) if args.scheme else grant_dir / "03-思路方案.md"
    proposal = Path(args.proposal) if args.proposal else grant_dir / "05-申请书.md"
    findings: list[tuple[str, str, str]] = []
    errors = 0

    for p, name in (((scheme, "思路方案"),) if args.scheme_only else ((scheme, "思路方案"), (proposal, "申请书"))):
        if not p.is_file():
            findings.append(("K01", "E", f"{name}不存在：{p}"))
            errors += 1
    if errors:
        for code, level, msg in findings:
            if not args.quiet or level != "I":
                print(f"[cards] {code} {level}: {msg}")
        print(f"[cards] 结果: 错误 {errors} / 警告 0 / 检查项 5")
        return 1

    stext = scheme.read_text(encoding="utf-8", errors="replace")
    ptext = "" if args.scheme_only else proposal.read_text(encoding="utf-8", errors="replace")
    sig = parse_card_table(stext, "研究意义四段卡", ("P1", "P2", "P3", "P4"))
    abs_card = parse_card_table(stext, "摘要三段卡", ("P1", "P2", "P3"))

    # ---- K01 卡结构
    if len(sig) != 4:
        findings.append(("K01", "E", f"研究意义四段卡缺行：已有 {sorted(sig)}，需 P1–P4（按 stage-3 固定表）"))
        errors += 1
    if len(abs_card) != 3:
        findings.append(("K01", "E", f"摘要三段卡缺行：已有 {sorted(abs_card)}，需 P1–P3（按 stage-3 固定表）"))
        errors += 1
    for key, card in sig.items():
        for col, val in card.items():
            if any(x in val for x in ("〈", "〉", "待定", "TODO", "待填")):
                findings.append(("K01", "E", f"四段卡 {key} 的 {col} 列仍是占位『{clip(val, 24)}』；卡片必须写实"))
                errors += 1
        if not card.get("证据"):
            findings.append(("K01", "E", f"四段卡 {key} 的证据列为空"))
            errors += 1
        if not card.get("论断"):
            findings.append(("K01", "E", f"四段卡 {key} 的论断列为空（本段每条论断各带证据编号，卡外论断不得进正文）"))
            errors += 1
        if key != "P1" and not card.get("承接词"):
            findings.append(("K01", "E", f"四段卡 {key} 的承接词为空（本段首句里须出现、且在 P1 末句出现过的对象词）"))
            errors += 1
    for key, card in abs_card.items():
        for col, val in card.items():
            if any(x in val for x in ("〈", "〉", "待定", "TODO", "待填")):
                findings.append(("K01", "E", f"摘要卡 {key} 的 {col} 列仍是占位『{clip(val, 24)}』；卡片必须写实"))
                errors += 1
        if not card.get("证据"):
            findings.append(("K01", "E", f"摘要卡 {key} 的证据列为空"))
            errors += 1

    if args.scheme_only:
        warnings = sum(1 for _, lv, _ in findings if lv == "W")
        for code, level, msg in findings:
            if args.quiet and level == "I":
                continue
            print(f"[cards] {code} {level}: {msg}")
        print(f"[cards] 结果: 错误 {errors} / 警告 {warnings} / 检查项 1（scheme-only）")
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(
                {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
                 "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1 if errors else 0

    sig_text = extract_section(ptext, r"(?m)^#{3,5}\s*1\.1\s+研究意义.*$", r"(?m)^#{3,5}\s+")
    abs_text = extract_section(ptext, r"(?m)^##\s*摘要.*$", r"(?m)^##\s+")
    abs_text = "\n".join(l for l in abs_text.splitlines() if not l.strip().startswith("关键词"))
    if not sig_text:
        findings.append(("K02", "E", "正文未找到 1.1 研究意义节"))
        errors += 1
    if not abs_text:
        findings.append(("K02", "E", "正文未找到 ## 摘要 节"))
        errors += 1

    # ---- K02 数字对账
    sig_card_text = " ".join(c.get("数字", "") for c in sig.values())
    abs_card_text = " ".join(c.get("数字", "") for c in abs_card.values())
    sig_nums = bare_numbers(sig_text)
    abs_nums = bare_numbers(abs_text)
    sig_card_nums = bare_numbers(sig_card_text)
    abs_card_nums = bare_numbers(abs_card_text)
    if sig_text:
        extra = sorted(sig_nums - sig_card_nums)
        missing = sorted(sig_card_nums - sig_nums)
        if extra:
            findings.append(("K02", "W", f"正文 1.1 出现卡外数字：{'、'.join(extra)}；回阶段 3 改四段卡或删数字"))
        if missing:
            findings.append(("K02", "W", f"四段卡内数字未在 1.1 出现：{'、'.join(missing)}；卡与正文同步"))
        if not extra and not missing:
            findings.append(("K02", "I", f"1.1 数字与四段卡一致（{len(sig_nums)} 个）"))
    if abs_text:
        extra = sorted(abs_nums - abs_card_nums)
        missing = sorted(abs_card_nums - abs_nums)
        if extra:
            findings.append(("K02", "W", f"摘要出现卡外数字：{'、'.join(extra)}；回阶段 3 改摘要卡或删数字"))
        if missing:
            findings.append(("K02", "W", f"摘要卡内数字未在正文出现：{'、'.join(missing)}；卡与正文同步"))
        if not extra and not missing:
            findings.append(("K02", "I", f"摘要数字与摘要卡一致（{len(abs_nums)} 个）"))
    abs_p1 = bare_numbers(abs_card.get("P1", {}).get("数字", ""))
    sig_p1 = bare_numbers(sig.get("P1", {}).get("数字", ""))
    extra_p1 = sorted(abs_p1 - sig_p1)
    if extra_p1:
        findings.append(("K02", "W", f"摘要卡 P1 数字不在四段卡 P1：{'、'.join(extra_p1)}；摘要数字应取自四段卡"))

    # ---- K03 政策对账
    sig_policy = sorted(set(POLICY_RE.findall(sig_text)))
    card_policy = sorted(set(POLICY_RE.findall(sig.get("P1", {}).get("政策", ""))))
    if sig_policy and not card_policy:
        findings.append(("K03", "W", f"正文 1.1 引政策（{'、'.join(sig_policy)}），四段卡 P1 政策列为空/无；回阶段 3 补对应或删除"))
    elif card_policy and not sig_policy:
        findings.append(("K03", "W", f"四段卡 P1 写了政策（{'、'.join(card_policy)}），正文 1.1 未引；卡与正文同步"))
    elif sig_policy:
        findings.append(("K03", "I", f"政策对账：正文与卡均引（{'、'.join(sig_policy)}）"))
    else:
        findings.append(("K03", "I", "政策对账：正文与卡均为 0 处"))

    # ---- K05 段数 + K04 承接链
    paras = [MARK_RE.sub("", l).strip() for l in sig_text.splitlines() if l.strip()]
    if sig_text and len(paras) != 4:
        findings.append(("K05", "W", f"正文 1.1 共 {len(paras)} 段，研究意义默认 4 段漏斗（问题 → 原因 → 破局关键 → 意义）"))
    checked = 0
    if sig_text and "P1" in sig and paras:
        p1_sents = [s for s in re.split(r"[。；！？]", paras[0]) if s.strip()]
        p1_tail = "".join(p1_sents[-2:])
        for n, key in enumerate(("P2", "P3", "P4"), start=1):
            kws = split_kw(sig.get(key, {}).get("承接词", ""))
            if not kws:
                findings.append(("K04", "E", f"四段卡 {key} 缺承接词，承接链无法检查；先回阶段 3 补承接词"))
                errors += 1
                continue
            if n >= len(paras):
                findings.append(("K04", "E", f"正文缺第 {n + 1} 段（对应四段卡 {key}），承接链无法检查"))
                errors += 1
                continue
            checked += 1
            first = next((s for s in re.split(r"[。；！？]", paras[n]) if s.strip()), "")
            miss_tail = [k for k in kws if k not in p1_tail]
            miss_first = [k for k in kws if k not in first]
            if miss_tail or miss_first:
                findings.append(("K04", "E", f"四段卡 {key} 承接链断裂：承接词『{'、'.join(kws[:3])}』"
                                             + (f"未出现在 1.1 第 1 段末两句（P1 末句列出的需要就是后三段的主题）" if miss_tail else "")
                                             + ("；" if miss_tail and miss_first else "")
                                             + (f"未出现在本段首句『{clip(first, 24)}』" if miss_first else "")))
                errors += 1
        if checked == 0:
            findings.append(("K04", "E", "没有可检查的承接词；K04 不得判通过"))
            errors += 1
        elif not any(code == "K04" and level == "E" for code, level, _ in findings):
            findings.append(("K04", "I", "承接链：P2–P4 承接词均出现在 P1 末两句与本段首句"))

    warnings = sum(1 for _, lv, _ in findings if lv == "W")
    for code, level, msg in findings:
        if args.quiet and level == "I":
            continue
        print(f"[cards] {code} {level}: {msg}")
    print(f"[cards] 结果: 错误 {errors} / 警告 {warnings} / 检查项 5")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

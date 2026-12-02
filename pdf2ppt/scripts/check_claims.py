"""校验 claims.json 与 content.json 的论点级证据绑定。

用法: .venv/bin/python scripts/check_claims.py claims.json --content content.json --extract extract

机械检查只验证结构、双向绑定、来源页和原文摘录；论断语义仍须独立审核。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PAGE_MARK_RE = re.compile(r"<!--\s*page\s+(\d+)\s*-->")
CONTENT_KINDS = {"text-left", "status", "figure-left"}
CLAIM_TYPES = {"context", "method", "result", "validation", "limitation", "implication", "example"}
SUPPORT_TYPES = {"direct", "author-interpretation", "inference", "example"}
SOURCE_SUFFICIENCY = {"full-paper", "partial-paper", "notes-only"}
INFERENCE_LABEL_RE = re.compile(r"自析|推断|推测|我的判断|我认为|在我看来")
EXAMPLE_LABEL = "示例取值"


def norm_text(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def read_source_pages(extract: Path | None) -> dict[int, str]:
    if not extract:
        return {}
    path = extract / "text.md"
    if not path.exists():
        return {}
    parts = PAGE_MARK_RE.split(path.read_text(encoding="utf-8"))
    return {int(parts[i]): norm_text(parts[i + 1]) for i in range(1, len(parts) - 1, 2)}


def claims_index(data: dict) -> dict[str, dict]:
    claims = data.get("claims", []) if isinstance(data, dict) else []
    if not isinstance(claims, list):
        return {}
    return {c["id"]: c for c in claims
            if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"].strip()}


def page_claim_ids(content: dict, page_no: int) -> list[str]:
    pages = content.get("pages") or []
    if not 1 <= page_no <= len(pages) or not isinstance(pages[page_no - 1], dict):
        return []
    ids = pages[page_no - 1].get("claim_ids") or []
    return [v for v in ids if isinstance(v, str)] if isinstance(ids, list) else []


def page_output_text(content: dict, page_no: int) -> str:
    def strings(obj):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, dict):
            for value in obj.values():
                yield from strings(value)
        elif isinstance(obj, list):
            for value in obj:
                yield from strings(value)

    pages = content.get("pages") or []
    if not 1 <= page_no <= len(pages) or not isinstance(pages[page_no - 1], dict):
        return ""
    page = pages[page_no - 1]
    visible = [page.get(key) for key in ("title", "subtitle", "points", "refs", "info", "thanks")]
    if page.get("kind") != "status":
        visible.append(page.get("summary"))

    def figure_text(obj):
        if isinstance(obj, dict):
            return {key: figure_text(value) for key, value in obj.items()
                    if key not in {"type", "path", "ref", "brief", "axes"}}
        if isinstance(obj, list):
            return [figure_text(value) for value in obj]
        return obj

    figures = page.get("figure")
    if isinstance(figures, dict):
        visible.append(figure_text(figures))
    elif isinstance(figures, list):
        visible.extend(figure_text(fig) for fig in figures if isinstance(fig, dict))
    narration = content.get("narration") or {}
    if isinstance(narration, list):
        narr = narration[page_no - 1] if page_no <= len(narration) else ""
    elif isinstance(narration, dict):
        narr = narration.get(str(page_no), narration.get(page_no, ""))
    else:
        narr = ""
    return norm_text(" ".join(strings(visible)) + " " + str(narr or ""))


def evidence_for_page(data: dict, content: dict, page_no: int) -> tuple[str, list[dict]]:
    """返回当前页绑定证据中的可核验文本，以及对应 claims。

    数字只认当前页 claims 的原文 quote；推断/自构示例另认 derivation。
    evidence 释义不参与数字放行，避免用二手转述循环证明自身。
    """
    index = claims_index(data)
    claims = [index[cid] for cid in page_claim_ids(content, page_no) if cid in index]
    evidence = []
    for claim in claims:
        sources = claim.get("sources", [])
        if isinstance(sources, list):
            evidence.extend(norm_text(s.get("quote")) for s in sources
                            if isinstance(s, dict) and s.get("quote"))
        if claim.get("support") in {"inference", "example"}:
            evidence.append(norm_text(claim.get("derivation")))
    return norm_text(" ".join(v for v in evidence if v)), claims


def _required_text(claim: dict, key: str, cid: str, errors: list[str]):
    if not norm_text(claim.get(key)):
        errors.append(f"{cid} 缺少非空 `{key}`")


def validate(data: dict, content: dict, extract: Path | None, base_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warns: list[str] = []
    if not isinstance(data, dict) or not isinstance(content, dict):
        return ["claims.json 与 content.json 的顶层都必须是对象"], warns
    pages = content.get("pages") or []
    if not isinstance(pages, list):
        return ["content.json 的 pages 必须是数组"], warns
    source_pages = read_source_pages(extract)
    narration = content.get("narration") or {}
    if not isinstance(narration, (dict, list)):
        errors.append("content.json 的 narration 必须是对象或数组")
        narration = {}
    narration_values = narration.values() if isinstance(narration, dict) else narration
    if any(not isinstance(value, str) for value in narration_values):
        errors.append("content.json 的每页 narration 必须是字符串")

    if data.get("schema_version") != 1:
        errors.append("claims.json 的 schema_version 必须为 1")
    if data.get("source_sufficiency") not in SOURCE_SUFFICIENCY:
        errors.append("source_sufficiency 必须为 full-paper / partial-paper / notes-only")
    raw_claims = data.get("claims")
    if not isinstance(raw_claims, list) or not raw_claims:
        errors.append("claims.json 必须包含非空 claims 数组")
        return errors, warns

    index: dict[str, dict] = {}
    for pos, claim in enumerate(raw_claims):
        if not isinstance(claim, dict):
            errors.append(f"claims[{pos}] 必须是对象")
            continue
        raw_id = claim.get("id")
        cid = raw_id if isinstance(raw_id, str) and raw_id.strip() else f"claims[{pos}]"
        if not isinstance(raw_id, str) or not raw_id.strip():
            errors.append(f"claims[{pos}] 的 id 必须是非空字符串")
        elif cid in index:
            errors.append(f"claim id {cid} 重复")
        index[cid] = claim

    for page_no, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            errors.append(f"content.json 第{page_no}页必须是对象")
            continue
        ids = page.get("claim_ids")
        if page.get("kind") in CONTENT_KINDS and (not isinstance(ids, list) or not ids):
            errors.append(f"第{page_no}页内容页缺少非空 claim_ids")
            continue
        if ids is None:
            continue
        if not isinstance(ids, list):
            errors.append(f"第{page_no}页 claim_ids 必须是数组")
            continue
        if any(not isinstance(cid, str) or not cid.strip() for cid in ids):
            errors.append(f"第{page_no}页 claim_ids 的每一项必须是非空字符串")
        string_ids = [cid for cid in ids if isinstance(cid, str)]
        if len(set(string_ids)) != len(string_ids):
            errors.append(f"第{page_no}页 claim_ids 有重复项")
        for cid in ids:
            if not isinstance(cid, str):
                continue
            claim = index.get(cid)
            if claim is None:
                errors.append(f"第{page_no}页引用了不存在的 claim {cid}")
            else:
                destinations = claim.get("pages") if isinstance(claim.get("pages"), list) else []
                if page_no not in destinations:
                    errors.append(f"第{page_no}页与 {cid}.pages 的绑定不一致")

    for claim in raw_claims:
        if not isinstance(claim, dict):
            continue
        raw_id = claim.get("id")
        cid = raw_id if isinstance(raw_id, str) and raw_id.strip() else "<无ID>"
        for key in ("statement", "evidence", "caveat"):
            _required_text(claim, key, cid, errors)
        if claim.get("type") not in CLAIM_TYPES:
            errors.append(f"{cid} 的 type 非法：{claim.get('type')}")
        support = claim.get("support")
        if support not in SUPPORT_TYPES:
            errors.append(f"{cid} 的 support 非法：{support}")
        if claim.get("type") in {"result", "validation"}:
            for key in ("unit", "comparison", "conditions"):
                _required_text(claim, key, cid, errors)

        destinations = claim.get("pages")
        if not isinstance(destinations, list):
            errors.append(f"{cid}.pages 必须是数组")
            destinations = []
        if not destinations and not norm_text(claim.get("excluded_reason")):
            errors.append(f"{cid} 没有去路页码，且未写 excluded_reason")
        if destinations and claim.get("excluded_reason"):
            errors.append(f"{cid} 同时使用 pages 与 excluded_reason，去向矛盾")
        valid_destinations = [page_no for page_no in destinations if type(page_no) is int]
        if len(set(valid_destinations)) != len(valid_destinations):
            errors.append(f"{cid}.pages 含重复页码")
        for page_no in destinations:
            if type(page_no) is not int or not 1 <= page_no <= len(pages):
                errors.append(f"{cid}.pages 含非法页码 {page_no}")
                continue
            if not isinstance(pages[page_no - 1], dict):
                continue
            bound_ids = pages[page_no - 1].get("claim_ids", [])
            if not isinstance(bound_ids, list):
                bound_ids = []
            if cid not in [str(v) for v in bound_ids]:
                errors.append(f"{cid} 登记到第{page_no}页，但该页 claim_ids 未包含它")
            output = page_output_text(content, page_no)
            if support == "inference" and not INFERENCE_LABEL_RE.search(output):
                errors.append(f"{cid} 是 inference，第{page_no}页要点或旁白未明确标「自析/推断」")
            if support == "example" and EXAMPLE_LABEL not in output:
                errors.append(f"{cid} 是自构示例，第{page_no}页要点或旁白未标「示例取值」")

        if support in {"inference", "example"}:
            _required_text(claim, "derivation", cid, errors)
        if not destinations:
            continue
        sources = claim.get("sources")
        if not isinstance(sources, list) or not sources:
            errors.append(f"{cid} 没有 sources，无法定位证据")
            continue
        for source_no, source in enumerate(sources, 1):
            label = f"{cid}.sources[{source_no}]"
            if not isinstance(source, dict):
                errors.append(f"{label} 必须是对象")
                continue
            page_no = source.get("page")
            if type(page_no) is not int or page_no < 1:
                errors.append(f"{label}.page 必须是从 1 开始的整数")
                continue
            quote = norm_text(source.get("quote"))
            image = norm_text(source.get("image"))
            if not quote and not image:
                errors.append(f"{label} 必须提供 quote；扫描/纯图证据可提供 image")
            if quote:
                if source_pages:
                    if page_no not in source_pages:
                        errors.append(f"{label} 指向原文第 {page_no} 页，但 extract/text.md 没有该页")
                    elif quote not in source_pages[page_no]:
                        errors.append(f"{label}.quote 未在原文第 {page_no} 页找到；请复制连续原文，不要跨页或改写")
                elif extract:
                    errors.append(f"{label} 无法核对 quote：{extract}/text.md 缺失或没有页码标记")
                else:
                    errors.append(f"{label} 无法核对 quote：请提供 --extract，不能用未核验摘录通过证据门禁")
            if image:
                image_path = Path(image)
                if not image_path.is_absolute():
                    image_path = base_dir / image_path
                if not image_path.exists():
                    errors.append(f"{label}.image 不存在：{image}")
            if not quote and image:
                warns.append(f"{label} 只有图像证据，数字与语义须由审核 agent 对照原图确认")
    return errors, warns


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("claims", help="claims.json 路径")
    ap.add_argument("--content", required=True, help="content.json 路径")
    ap.add_argument("--extract", default=None,
                    help="extract 目录，用于逐页核对 quote；含文字摘录时必须提供")
    args = ap.parse_args()
    claims_path = Path(args.claims)
    content_path = Path(args.content)
    for path in (claims_path, content_path):
        if not path.exists():
            print(f"[claims] 错误: 找不到 {path}", file=sys.stderr)
            sys.exit(2)
    try:
        data = json.loads(claims_path.read_text(encoding="utf-8"))
        content = json.loads(content_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[claims] 错误: JSON 读取失败：{exc}", file=sys.stderr)
        sys.exit(2)
    extract = Path(args.extract) if args.extract else None
    if extract and not (extract / "text.md").exists():
        print(f"[claims] 警告: {extract}/text.md 不存在，只校验结构与图像证据路径", file=sys.stderr)
    errors, warns = validate(data, content, extract, claims_path.resolve().parent)
    for warning in warns:
        print(f"W  {warning}")
    for error in errors:
        print(f"E  {error}")
    raw_claims = data.get("claims", []) if isinstance(data, dict) else []
    if not isinstance(raw_claims, list):
        raw_claims = []
    used = sum(isinstance(c, dict) and bool(c.get("pages")) for c in raw_claims)
    print(f"[claims] 已登记 {len(raw_claims)} 条，采用 {used} 条；错误 {len(errors)} 项，警告 {len(warns)} 项")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

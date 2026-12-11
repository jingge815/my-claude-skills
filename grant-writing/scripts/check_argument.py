#!/usr/bin/env python3
"""check_argument.py — 论证底账、分节双审与路线图产出的机械门禁。

用法：
    check_argument.py <grant目录> [--scheme-only] [--reviews-only]
                      [--json <report.json>] [--quiet]

检查：
    A01 底账结构       problems / related_work / research_contents / science_questions 等字段齐全
    A02 跨节关联       背景问题、相关研究、科学问题、研究内容、目标、方案和验证可回指
    A03 内容与问题数量 研究内容默认 3–4 项；2 项须记录例外；科学问题 2–3 个
    A04 科学问题体例   名称全部为陈述式，不用问号或如何/什么/为何/是否
    A05 研究依赖与产出 内容/科学问题依赖无环且连通；目标与方案动词开头；产出为可交付物
    A06 数字与数据材料 强数字字段齐全；出现自采/补齐时须有数据可得性记录
    A07 验证载体决策   单列或嵌入均有理由、位置和指标；单列须指定研究内容
    A08 路线图一致性   fig1 的模块、output、footer 与底账产出同名同序（图存在时检查）

    D01 双审结构       默认 13 个小节均有内容评审与形式评审
    D02 评审独立性     内容、形式、写手三者不同；复审人不同于修复人
    D03 评审证据       每个检查项有状态与具体证据；verdict=pass 不得带 fail
    D04 评审时效       source_sha256 必须与当前分块一致
    D05 问题闭合       必改/待核实均 fixed + pass，且独立复审；报告文件存在

退出码：0（仅 W/I）或 1（E）。本脚本不判断语义结论是否正确；语义判断由独立评审负责。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ALLOWED_OUTPUTS = ("方法", "模型", "算法", "平台", "系统", "原型", "程序", "软件", "工具", "图谱", "数据集", "判据", "标准", "装置", "规范")
ABSTRACT_OUTPUTS = ("规律", "机制", "认识", "实验刻画", "实验结果", "科学意义", "工程价值")
VERBS = ("研究", "揭示", "阐明", "构建", "提出", "建立", "明确", "验证", "探索", "探究", "设计", "评估", "解析", "表征", "量化", "识别", "获取")
QUESTION_WORDS = ("如何", "为何", "什么", "是否")
CONTENT_CHECKS = ("purpose", "claims_evidence", "paragraph_logic", "sentence_logic", "alignment", "readability")
FORM_CHECKS = ("structure", "terminology", "grammar", "length")
REQUIRED_SECTIONS = ("M1", "M2", "M3", "M4", "M5.1", "M5.2", "M5.3", "M6.4", "M6.5", "M7.6", "M7.7", "M7.9", "M8")
SEVERE = ("必改", "待核实")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def load_json(path: Path) -> tuple[object, str | None]:
    if not path.is_file():
        return None, f"文件不存在：{path}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return None, f"不是合法 JSON：{path}（{exc}）"


def clean_prefix(text: object) -> str:
    s = re.sub(r"\{\{/?[bu]\}\}|[*_`]", "", str(text or "")).strip()
    s = re.sub(r"^(?:[-*+]\s+|(?:\d+(?:\.\d+)?|[一二三四五六七八九十]+)[.．、)]\s*|（(?:\d+|[一二三四五六七八九十]+)）\s*)", "", s)
    return s.strip()


def concrete_output(text: object) -> bool:
    s = clean_prefix(text)
    s = re.sub(r"^(?:形成|建立|提出|构建|揭示|研发|研制|开发)", "", s)
    return any(x in s for x in ALLOWED_OUTPUTS) and not any(s.endswith(x) for x in ABSTRACT_OUTPUTS)


def dependency_finding(nodes: list[dict], edges: list[tuple[str, str]], label: str) -> list[str]:
    ids = [str(n.get("id", "")) for n in nodes]
    bad = []
    if len(set(ids)) != len(ids) or any(not x for x in ids):
        bad.append(f"{label} id 为空或重复")
    known = set(ids)
    for a, b in edges:
        if a not in known or b not in known:
            bad.append(f"{label} 依赖引用未知 id：{a} → {b}")
        if a == b:
            bad.append(f"{label} 存在自依赖：{a}")
    if not known:
        return bad
    graph = {x: set() for x in known}
    undirected = {x: set() for x in known}
    for a, b in edges:
        if a in known and b in known:
            graph[a].add(b)
            undirected[a].add(b)
            undirected[b].add(a)
    state = {x: 0 for x in known}

    def visit(x: str) -> bool:
        if state[x] == 1:
            return False
        if state[x] == 2:
            return True
        state[x] = 1
        for y in graph[x]:
            if not visit(y):
                return False
        state[x] = 2
        return True

    if any(not visit(x) for x in known):
        bad.append(f"{label} 依赖存在环")
    seen = set()
    stack = [next(iter(known))]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        stack.extend(undirected[x] - seen)
    if seen != known:
        bad.append(f"{label} 关系不连通：{'、'.join(sorted(known - seen))} 未接入主线")
    if len(nodes) > 1 and len(edges) < len(nodes) - 1:
        bad.append(f"{label} 至少需 {len(nodes) - 1} 条真实依赖，当前 {len(edges)} 条")
    return bad


def check_ledger(grant: Path, add) -> None:
    path = grant / "03-论证底账.json"
    data, err = load_json(path)
    if err:
        add("A01", "E", err)
        return
    if not isinstance(data, dict):
        add("A01", "E", "03-论证底账.json 顶层必须是对象")
        return

    lists = {}
    for key in ("problems", "related_work", "research_contents", "science_questions", "strong_numbers", "data_sources"):
        value = data.get(key)
        if not isinstance(value, list):
            add("A01", "E", f"底账 {key} 必须是数组")
            value = []
        lists[key] = value
    problems = lists["problems"]
    works = lists["related_work"]
    contents = lists["research_contents"]
    questions = lists["science_questions"]
    if not problems or not works or not contents or not questions:
        add("A01", "E", "问题、相关研究、研究内容与科学问题均不得为空")

    pids = {str(x.get("id", "")) for x in problems if isinstance(x, dict)}
    wids = {str(x.get("id", "")) for x in works if isinstance(x, dict)}
    cids = {str(x.get("id", "")) for x in contents if isinstance(x, dict)}
    qids = {str(x.get("id", "")) for x in questions if isinstance(x, dict)}
    content_by_id = {str(x.get("id", "")): x for x in contents if isinstance(x, dict)}
    question_by_id = {str(x.get("id", "")): x for x in questions if isinstance(x, dict)}
    work_by_id = {str(x.get("id", "")): x for x in works if isinstance(x, dict)}
    for label, nodes, fields in (
        ("问题", problems, ("background", "research_question", "evidence")),
        ("相关研究", works, ("known", "boundary", "evidence")),
        ("科学问题", questions, ("title", "unknown")),
    ):
        for node in nodes:
            if not isinstance(node, dict):
                add("A01", "E", f"{label} 含非对象条目")
                continue
            for field in fields:
                if not node.get(field):
                    add("A01", "E", f"{label} {node.get('id', '?')} 缺 {field}")

    for p in problems:
        if not isinstance(p, dict):
            continue
        pid = p.get("id", "?")
        for field in ("related_work_ids", "science_question_ids", "research_content_ids"):
            ids = p.get(field)
            if not isinstance(ids, list) or not ids:
                add("A02", "E", f"问题 {pid} 缺 {field}，跨节链断裂")
        for wid in p.get("related_work_ids", []) if isinstance(p.get("related_work_ids"), list) else []:
            if wid not in wids:
                add("A02", "E", f"问题 {pid} 引用未知相关研究 {wid}")
        for qid in p.get("science_question_ids", []) if isinstance(p.get("science_question_ids"), list) else []:
            if qid not in qids:
                add("A02", "E", f"问题 {pid} 引用未知科学问题 {qid}")
        for cid in p.get("research_content_ids", []) if isinstance(p.get("research_content_ids"), list) else []:
            if cid not in cids:
                add("A02", "E", f"问题 {pid} 引用未知研究内容 {cid}")
            elif pid not in content_by_id[cid].get("problem_ids", []):
                add("A02", "E", f"问题 {pid} 与研究内容 {cid} 的关联不是双向一致")
        linked_contents = set(p.get("research_content_ids", []) if isinstance(p.get("research_content_ids"), list) else [])
        for qid in p.get("science_question_ids", []) if isinstance(p.get("science_question_ids"), list) else []:
            q = question_by_id.get(qid)
            if q and not linked_contents.intersection(q.get("research_content_ids", [])):
                add("A02", "E", f"问题 {pid} 的科学问题 {qid} 与研究内容没有交集，无法形成回答链")
        for wid in p.get("related_work_ids", []) if isinstance(p.get("related_work_ids"), list) else []:
            w = work_by_id.get(wid)
            if w and w.get("problem_id") != pid:
                add("A02", "E", f"问题 {pid} 与相关研究 {wid} 的 problem_id 不一致")
    for w in works:
        if isinstance(w, dict) and w.get("problem_id") not in pids:
            add("A02", "E", f"相关研究 {w.get('id', '?')} 的 problem_id 无效")

    n_contents = len(contents)
    if not 3 <= n_contents <= 4:
        if n_contents == 2 and str(data.get("content_count_exception", "")).strip() not in ("", "无", "不适用"):
            add("A03", "W", "研究内容为 2 项；已登记例外，须由用户确认且与申报范围一致")
        else:
            add("A03", "E", f"研究内容应默认 3–4 项，当前 {n_contents} 项；2 项须在 content_count_exception 写明用户确认与范围理由")
    if not 2 <= len(questions) <= 3:
        add("A03", "E", f"关键科学问题应为 2–3 个，当前 {len(questions)} 个")

    for q in questions:
        if not isinstance(q, dict):
            continue
        title = clean_prefix(q.get("title"))
        if any(x in title for x in ("？", "?")) or any(x in title for x in QUESTION_WORDS):
            add("A04", "E", f"科学问题 {q.get('id', '?')} 不是陈述式名称：{title}")
        linked = q.get("research_content_ids")
        if not isinstance(linked, list) or not linked or any(x not in cids for x in linked):
            add("A02", "E", f"科学问题 {q.get('id', '?')} 未有效关联研究内容")
    qedges = []
    for q in questions:
        if isinstance(q, dict):
            deps = q.get("depends_on", [])
            if not isinstance(deps, list):
                add("A01", "E", f"科学问题 {q.get('id', '?')} 的 depends_on 必须是数组")
                deps = []
            qedges.extend((str(dep), str(q.get("id", ""))) for dep in deps)
            if deps and len(str(q.get("dependency_note", "")).strip()) < 8:
                add("A05", "E", f"科学问题 {q.get('id', '?')} 缺 dependency_note：须写明消费前一问题的哪个答案")
    for msg in dependency_finding([q for q in questions if isinstance(q, dict)], qedges, "科学问题"):
        add("A05", "E", msg)

    cedges = []
    for c in contents:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id", ""))
        for field in ("name", "inputs", "existing", "difference", "importance", "goal", "scheme", "validation"):
            if not c.get(field):
                add("A01", "E", f"研究内容 {cid or '?'} 缺 {field}")
        for field, known in (("problem_ids", pids), ("science_question_ids", qids)):
            ids = c.get(field)
            if not isinstance(ids, list) or not ids or any(x not in known for x in ids):
                add("A02", "E", f"研究内容 {cid} 的 {field} 未有效回指")
        for qid in c.get("science_question_ids", []) if isinstance(c.get("science_question_ids"), list) else []:
            q = question_by_id.get(qid)
            if q and cid not in q.get("research_content_ids", []):
                add("A02", "E", f"研究内容 {cid} 声明回答 {qid}，但科学问题侧未回指该内容")
        goal = clean_prefix(c.get("goal"))
        if goal and not goal.startswith(VERBS):
            add("A05", "E", f"研究内容 {cid} 的目标未以研究性动词开头：{goal[:30]}")
        scheme = c.get("scheme", [])
        if not isinstance(scheme, list) or not scheme:
            add("A01", "E", f"研究内容 {cid} 的 scheme 必须是非空数组")
            scheme = []
        for step in scheme:
            if not clean_prefix(step).startswith(VERBS):
                add("A05", "E", f"研究内容 {cid} 的方案主题句未以动词开头：{clean_prefix(step)[:30]}")
        output = c.get("output")
        if not isinstance(output, dict) or not output.get("name") or not output.get("kind"):
            add("A01", "E", f"研究内容 {cid} 缺 output.name/output.kind")
        elif not concrete_output(output.get("name")) or output.get("kind") not in ALLOWED_OUTPUTS:
            add("A05", "E", f"研究内容 {cid} 的产出不是方法/模型/平台/程序等可交付物：{output}")
        consumers = c.get("consumers", [])
        if not isinstance(consumers, list):
            add("A01", "E", f"研究内容 {cid} 的 consumers 必须是数组")
            consumers = []
        for target in consumers:
            if target != "VALIDATION" and target not in cids:
                add("A02", "E", f"研究内容 {cid} 的产出消费方未知：{target}")
            if target in cids:
                cedges.append((cid, str(target)))
        tasks = c.get("tasks")
        if not isinstance(tasks, list) or len(tasks) < 2:
            add("A01", "E", f"研究内容 {cid} 至少需 2 个有依赖的研究任务")
            tasks = []
        local_ids = {str(t.get("id", "")) for t in tasks if isinstance(t, dict)}
        local_edges = []
        for t in tasks:
            if not isinstance(t, dict):
                continue
            tid = str(t.get("id", ""))
            if not clean_prefix(t.get("text")).startswith(VERBS):
                add("A05", "E", f"研究任务 {tid or '?'} 未以动词开头")
            deps = t.get("depends_on", [])
            if not isinstance(deps, list):
                add("A01", "E", f"研究任务 {tid} 的 depends_on 必须是数组")
                deps = []
            for dep in deps:
                if dep not in local_ids:
                    add("A02", "E", f"研究任务 {tid} 依赖同一内容内的未知任务 {dep}")
                local_edges.append((str(dep), tid))
        for msg in dependency_finding([t for t in tasks if isinstance(t, dict)], local_edges, f"研究内容 {cid} 内部任务"):
            add("A05", "E", msg)
    for c in contents:
        if not isinstance(c, dict):
            continue
        output_name = str(c.get("output", {}).get("name", "")) if isinstance(c.get("output"), dict) else ""
        consumers = c.get("consumers", []) if isinstance(c.get("consumers"), list) else []
        for target in consumers:
            if target not in content_by_id:
                continue
            inputs = content_by_id[target].get("inputs", [])
            input_text = "\n".join(str(x) for x in inputs) if isinstance(inputs, list) else str(inputs)
            if output_name and output_name not in input_text:
                add("A02", "E", f"研究内容 {target} 的 inputs 未点名上游 {c.get('id')} 的具体产出『{output_name}』；箭头不能代替输入输出关系")
    for msg in dependency_finding([c for c in contents if isinstance(c, dict)], cedges, "研究内容"):
        add("A05", "E", msg)

    if not lists["strong_numbers"]:
        add("A06", "E", "strong_numbers 为空；研究意义至少需要同对象、可改变严重性判断的数字证据")
    for n in lists["strong_numbers"]:
        if not isinstance(n, dict):
            add("A06", "E", "强数字含非对象条目")
            continue
        for field in ("text", "problem_id", "object", "condition", "source", "role", "previous", "next"):
            if not n.get(field):
                add("A06", "E", f"强数字 {n.get('text', '?')} 缺 {field}，无法判断与前后句及问题的关系")
        if n.get("problem_id") not in pids:
            add("A06", "E", f"强数字 {n.get('text', '?')} 未挂接有效问题")
    source_text = ""
    for rel in ("03-思路方案.md", "05-申请书.md"):
        p = grant / rel
        if p.is_file():
            source_text += p.read_text(encoding="utf-8", errors="replace")
    if re.search(r"自采|自行采集|补齐.{0,12}(?:节律|字段|变量|数据)", source_text) and not lists["data_sources"]:
        add("A06", "E", "正文或思路出现自采/补齐数据，但 data_sources 为空；先证明已有数据缺什么以及自采为何必要、可校验")
    for ds in lists["data_sources"]:
        if not isinstance(ds, dict):
            add("A06", "E", "数据源含非对象条目")
            continue
        for field in ("source", "fields", "missing_fields", "collection_reason", "validation"):
            if not ds.get(field):
                add("A06", "E", f"数据源 {ds.get('id', '?')} 缺 {field}")

    decision = data.get("validation_decision")
    if not isinstance(decision, dict) or not isinstance(decision.get("independent_content"), bool):
        add("A07", "E", "缺 validation_decision.independent_content 布尔值")
    else:
        for field in ("reason", "location", "metrics"):
            if not decision.get(field):
                add("A07", "E", f"验证载体决策缺 {field}")
        if decision["independent_content"] and decision.get("content_id") not in cids:
            add("A07", "E", "验证系统单列时必须用 content_id 指定承载独立科学问题的研究内容")

    fig = grant / "figs" / "fig1.spec.json"
    if fig.is_file():
        spec, fig_err = load_json(fig)
        if fig_err:
            add("A08", "E", fig_err)
        elif isinstance(spec, dict) and spec.get("type") == "route":
            modules = spec.get("modules", [])
            for q in spec.get("questions", []) if isinstance(spec.get("questions"), list) else []:
                text = str(q.get("text", "")) if isinstance(q, dict) else str(q)
                if any(x in text for x in ("？", "?", *QUESTION_WORDS)):
                    add("A08", "E", f"路线图科学问题不是陈述式名称：{text}")
            footer = spec.get("footer", {})
            items = footer.get("items", []) if isinstance(footer, dict) else []
            expected = [str(c.get("output", {}).get("name", "")) for c in contents if isinstance(c, dict)]
            got = [str(m.get("output", "")) for m in modules if isinstance(m, dict)] if isinstance(modules, list) else []
            if len(modules) != len(contents) or len(items) != len(contents):
                add("A08", "E", f"路线图模块/footer 数与研究内容数不一致：{len(modules) if isinstance(modules, list) else 0}/{len(items)} vs {len(contents)}")
            for i, name in enumerate(expected):
                if i >= len(got) or clean_prefix(got[i]) != clean_prefix(name):
                    add("A08", "E", f"路线图模块 {i + 1} 的 output 与底账产出不同名同序：{got[i] if i < len(got) else '缺失'} vs {name}")
                if i >= len(items) or clean_prefix(items[i]) != clean_prefix(name):
                    add("A08", "E", f"路线图 footer 第 {i + 1} 项与底账产出不同名同序：{items[i] if i < len(items) else '缺失'} vs {name}")


def check_reviews(grant: Path, add) -> None:
    path = grant / "06-分节双审.json"
    data, err = load_json(path)
    if err:
        add("D01", "E", err)
        return
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        add("D01", "E", "06-分节双审.json 须含 sections 数组")
        return
    sections = data["sections"]
    section_ids = [str(s.get("id", "")) for s in sections if isinstance(s, dict)]
    if len(section_ids) != len(set(section_ids)) or any(not x for x in section_ids):
        add("D01", "E", "双审小节 id 为空或重复")
    by_id = {str(s.get("id", "")): s for s in sections if isinstance(s, dict)}
    for sid in REQUIRED_SECTIONS:
        if sid not in by_id:
            add("D01", "E", f"缺小节双审记录：{sid}")
    for s in sections:
        if not isinstance(s, dict):
            add("D01", "E", "双审 sections 含非对象条目")
            continue
        sid = str(s.get("id", "?"))
        source = grant / str(s.get("source", ""))
        owner = str(s.get("owner", ""))
        if not source.is_file():
            add("D04", "E", f"{sid} 的评审源文件不存在：{source}")
        elif s.get("source_sha256") != sha256(source):
            add("D04", "E", f"{sid} 评审后源文件已改动或哈希缺失：{source.name}，须重新双审")
        reviewers = []
        for role, required in (("content", CONTENT_CHECKS), ("form", FORM_CHECKS)):
            review = s.get(role)
            if not isinstance(review, dict):
                add("D01", "E", f"{sid} 缺 {role} 评审")
                continue
            reviewer = str(review.get("reviewer", ""))
            reviewers.append(reviewer)
            if not reviewer or reviewer == owner or not owner:
                add("D02", "E", f"{sid} 的 {role} 评审员为空、与写手相同或 owner 缺失")
            if review.get("verdict") != "pass":
                add("D03", "E", f"{sid} 的 {role} 评审未通过：{review.get('verdict')}")
            checks = review.get("checks")
            if not isinstance(checks, dict):
                add("D01", "E", f"{sid} 的 {role} 评审缺 checks")
                checks = {}
            for key in required:
                item = checks.get(key)
                if not isinstance(item, dict) or item.get("status") not in ("pass", "not_applicable"):
                    add("D03", "E", f"{sid}/{role}/{key} 未通过或缺少记录")
                    continue
                evidence = str(item.get("evidence", "")).strip()
                if len(evidence) < 8 or evidence in ("通过", "无问题", "符合要求", "形式合规"):
                    add("D03", "E", f"{sid}/{role}/{key} 缺具体证据或not_applicable理由")
                if item.get("status") == "fail":
                    add("D03", "E", f"{sid}/{role}/{key} 为 fail，不得判 pass")
            report = grant / str(review.get("report", ""))
            if not report.is_file() or not report.read_text(encoding="utf-8", errors="replace").strip():
                add("D05", "E", f"{sid} 的 {role} 评审报告不存在或为空：{report}")
        if len(reviewers) == 2 and reviewers[0] == reviewers[1]:
            add("D02", "E", f"{sid} 的内容评审与形式评审由同一人兼任")
        issues = s.get("issues", [])
        if not isinstance(issues, list):
            add("D01", "E", f"{sid} 的 issues 必须是数组")
            issues = []
        for issue in issues:
            if not isinstance(issue, dict) or issue.get("severity") not in SEVERE:
                continue
            if issue.get("status") != "fixed" or issue.get("verdict") != "pass":
                add("D05", "E", f"{sid} 问题 {issue.get('id', '?')} 未闭合")
            elif not issue.get("recheck_by") or issue.get("recheck_by") == owner:
                add("D02", "E", f"{sid} 问题 {issue.get('id', '?')} 未由非修复人复审")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_argument.py", description="论证底账与逐节双审门禁")
    ap.add_argument("grant_dir", help="grant-<简称> 工作目录")
    ap.add_argument("--scheme-only", action="store_true", help="只检查阶段 3 的论证底账")
    ap.add_argument("--reviews-only", action="store_true", help="只检查分节双审")
    ap.add_argument("--json", dest="json_out", default=None, help="把结果写到 JSON")
    ap.add_argument("--quiet", action="store_true", help="不打印 I 级提示")
    args = ap.parse_args(argv)
    grant = Path(args.grant_dir).resolve()
    findings: list[tuple[str, str, str]] = []

    def add(code: str, level: str, msg: str) -> None:
        findings.append((code, level, msg))

    if not args.reviews_only:
        check_ledger(grant, add)
    if not args.scheme_only:
        check_reviews(grant, add)
    errors = sum(1 for _, level, _ in findings if level == "E")
    warnings = sum(1 for _, level, _ in findings if level == "W")
    if not findings:
        findings.append(("A01" if args.scheme_only else "D01", "I", "论证底账与分节双审记录完整" if not args.scheme_only else "论证底账结构与关联完整"))
    if args.quiet:
        findings = [f for f in findings if f[1] != "I"]
    for code, level, msg in findings:
        print(f"[argument] {code} {level}: {msg}")
    print(f"[argument] 结果: 错误 {errors} / 警告 {warnings}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(
            {"findings": [{"check": c, "level": l, "message": m} for c, l, m in findings],
             "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

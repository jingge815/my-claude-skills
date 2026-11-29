#!/usr/bin/env python3
"""search_papers.py — 综述论文检索脚本（writereviewpaper 技能阶段 2 用）。

面向任意主题的论文检索：arXiv + Semantic Scholar 关键词检索、S2 引文追踪
（前向引用 --citations-of / 后向参考文献 --references-of）、开放获取 PDF 批量下载。
只用标准库，无第三方依赖。

用法：
  关键词检索（两个源都查）：
    python3 search_papers.py --query "spiking neural network training" --max 30 --out /tmp/cand.jsonl
  批量检索（文件一行一条查询）：
    python3 search_papers.py --queries-file 检索大纲式.txt --max 30 --out /tmp/cand.jsonl
  只查一个源：
    python3 search_papers.py --query "..." --source s2 --venue-filter "OSDI|SOSP|FAST"
  引文交叉追踪（种子可为 S2 paperId、arXiv id（如 arXiv:2401.00001）、DOI:10.xxxx/…、或标题模糊串）：
    python3 search_papers.py --citations-of "arXiv:2306.15595" --max 100 --out /tmp/fwd.jsonl
    python3 search_papers.py --references-of "S2:abc123" --max 100 --out /tmp/back.jsonl
  下载候选里的开放获取 PDF：
    python3 search_papers.py --download /tmp/cand.jsonl --pdf-dir 02-资料库/pdfs
  年份过滤：
    python3 search_papers.py --query "..." --since-year 2020

输出 JSON Lines，每行字段：
  id / source(arxiv|s2) / title / authors / venue / year / citation_count /
  abstract / pdf_url / url / query(命中的查询；引文追踪时为 citations-of:<seed>)

礼仪与限流：arXiv 请求间隔 ≥3s；S2 无 key 时限流严重，内置短退避 + 连续失败熔断
（--max-seconds 默认 300s），超时带已有结果收束，保证有界运行。
退出码：0 成功（可能 0 条）；2 网络失败；3 参数错误。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ARXIV_API = "http://export.arxiv.org/api/query"
S2_SEARCH = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_BULK = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"
S2_LOOKUP = "https://api.semanticscholar.org/graph/v1/paper"
S2_FIELDS = "title,authors,venue,year,citationCount,abstract,externalIds,openAccessPdf,url"
UA = "Mozilla/5.0 (writereviewpaper skill; academic survey research use)"


def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------- arXiv ----

def build_arxiv_query(query: str) -> str:
    """检索词 → arXiv query。用户显式给短语/字段/布尔式时原样透传；普通词串分词 AND。"""
    q = query.strip()
    if any(k in q for k in ('"', " AND ", " OR ", " ANDNOT ")) or q.startswith(("cat:", "all:", "ti:", "abs:", "au:")):
        return q
    terms = [f'all:{w}' for w in q.split() if w]
    return " AND ".join(terms) if terms else f"all:{q}"


def search_arxiv(query: str, max_results: int, since_year: int | None, state: dict) -> list[dict]:
    q = build_arxiv_query(query)
    if since_year:
        q = f"({q}) AND submittedDate:[{since_year}01010000 TO 209912312359]"
    url = (f"{ARXIV_API}?search_query={urllib.parse.quote(q)}"
           f"&start=0&max_results={min(max_results, 100)}&sortBy=relevance")
    for attempt in range(3):
        try:
            state["last_req"] = time.time()
            data = http_get(url)
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                print(f"[arxiv] query={query!r} failed: {e}", file=sys.stderr)
                return []
            time.sleep(5 * (attempt + 1))
    import xml.etree.ElementTree as ET
    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        print(f"[arxiv] XML parse failed: {e}", file=sys.stderr)
        return []
    out = []
    for entry in root.findall("atom:entry", ns):
        arxiv_id = (entry.findtext("atom:id", default="", namespaces=ns) or "").rsplit("/", 1)[-1]
        title = re.sub(r"\s+", " ", entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        published = entry.findtext("atom:published", default="", namespaces=ns) or ""
        year = int(published[:4]) if published[:4].isdigit() else None
        if since_year and year and year < since_year:
            continue
        authors = [a.findtext("atom:name", default="", namespaces=ns) or ""
                   for a in entry.findall("atom:author", ns)]
        summary = re.sub(r"\s+", " ", entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
        pdf_url = ""
        for link in entry.findall("atom:link", ns):
            if link.get("title") == "pdf":
                pdf_url = link.get("href") or ""
        out.append({
            "id": arxiv_id, "source": "arxiv", "title": title, "authors": authors,
            "venue": "arXiv preprint", "year": year, "citation_count": None,
            "abstract": summary,
            "pdf_url": pdf_url or f"https://arxiv.org/pdf/{arxiv_id}",
            "url": f"https://arxiv.org/abs/{arxiv_id}", "query": query,
        })
    return out


# ------------------------------------------------------------------- S2 ----

def _s2_get(url: str, state: dict) -> dict | None:
    """S2 GET with backoff + circuit breaker. Returns parsed JSON or None.

    无 API key 时 S2 限流严重（持续 429）；设置环境变量 S2_API_KEY 可显著缓解
    （key 申请：https://www.semanticscholar.org/product/api）。
    """
    deadline = state["deadline"]
    key = os.environ.get("S2_API_KEY", "")
    for attempt in range(4):
        if time.time() > deadline:
            print("[s2] global time budget exhausted, stopping S2 requests", file=sys.stderr)
            return None
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **({"x-api-key": key} if key else {})})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            return json.loads(data)
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503):
                wait = min(2 ** attempt * 2, 30)
                time.sleep(wait)
                continue
            print(f"[s2] HTTP {e.code} for {url[:120]}", file=sys.stderr)
            return None
        except Exception as e:  # noqa: BLE001
            if attempt == 3:
                print(f"[s2] request failed: {e}", file=sys.stderr)
                return None
            time.sleep(3)
    return None


def _s2_row(p: dict, query: str) -> dict:
    ext = p.get("externalIds") or {}
    arxiv_id = ext.get("ArXiv") or ""
    doi = ext.get("DOI") or ""
    pid = p.get("paperId") or ""
    if arxiv_id:
        url, pdf = f"https://arxiv.org/abs/{arxiv_id}", f"https://arxiv.org/pdf/{arxiv_id}"
    elif doi:
        url, pdf = f"https://doi.org/{doi}", ""
    else:
        url, pdf = (p.get("url") or ""), ""
    oa = (p.get("openAccessPdf") or {}).get("url") or ""
    return {
        "id": pid or arxiv_id or doi, "source": "s2", "title": (p.get("title") or "").strip(),
        "authors": [a.get("name") or "" for a in (p.get("authors") or [])[:30]],
        "venue": p.get("venue") or "", "year": p.get("year"),
        "citation_count": p.get("citationCount"),
        "abstract": (p.get("abstract") or "").strip(),
        "pdf_url": pdf or oa, "url": url, "query": query,
    }


def search_s2(query: str, max_results: int, since_year: int | None,
              venue_filter: str | None, state: dict) -> list[dict]:
    out: list[dict] = []
    offset, page = 0, min(max_results, 100)
    while offset < max_results:
        url = (f"{S2_SEARCH}?query={urllib.parse.quote(query)}"
               f"&fields={S2_FIELDS}&limit={page}&offset={offset}")
        state["last_req"] = time.time()
        data = _s2_get(url, state)
        if data is None:
            break
        papers = data.get("data") or []
        if not papers:
            break
        for p in papers:
            row = _s2_row(p, query)
            if since_year and row["year"] and row["year"] < since_year:
                continue
            if venue_filter and not re.search(venue_filter, row["venue"] or "", re.I):
                continue
            out.append(row)
        offset += page
        if data.get("next") is None:
            break
    return out


def _s2_seed_id(seed: str, state: dict) -> str | None:
    """Resolve a seed (S2 id / arXiv:… / DOI:… / title fuzzy) to an S2 paperId."""
    seed = seed.strip()
    if re.fullmatch(r"[0-9a-f]{40}", seed):
        return seed
    url = f"{S2_LOOKUP}?query={urllib.parse.quote(seed)}&fields=paperId,title,year&limit=5"
    state["last_req"] = time.time()
    data = _s2_get(url, state)
    if not data or not data.get("data"):
        return None
    return data["data"][0].get("paperId")


def s2_chase(seed: str, direction: str, max_results: int, since_year: int | None,
             state: dict) -> list[dict]:
    pid = _s2_seed_id(seed, state)
    if not pid:
        print(f"[s2] cannot resolve seed: {seed!r}", file=sys.stderr)
        return []
    edge = "citations" if direction == "citations" else "references"
    endpoint = f"{S2_LOOKUP}/{pid}/{edge}"
    fields = f"{edge}.paperId,{edge}.title,{edge}.authors,{edge}.venue,{edge}.year," \
             f"{edge}.citationCount,{edge}.abstract,{edge}.externalIds,{edge}.openAccessPdf,{edge}.url"
    out, offset, page = [], 0, min(max_results, 100)
    while offset < max_results:
        state["last_req"] = time.time()
        data = _s2_get(f"{endpoint}?fields={fields}&limit={page}&offset={offset}", state)
        if data is None:
            break
        entries = [e.get("citingPaper" if direction == "citations" else "citedPaper") or {}
                   for e in (data.get("data") or [])]
        if not entries:
            break
        for p in entries:
            if not p.get("title"):
                continue
            row = _s2_row(p, f"{direction}-of:{seed}")
            if since_year and row["year"] and row["year"] < since_year:
                continue
            out.append(row)
        offset += page
        if data.get("next") is None:
            break
    return out


# -------------------------------------------------------------- download ----

def sanitize(name: str, limit: int = 80) -> str:
    name = re.sub(r"[^\w一-鿿.,;:()\[\]-]+", "_", name).strip("_")
    return name[:limit] or "paper"


def download_pdfs(rows: list[dict], pdf_dir: str, state: dict) -> None:
    import os
    os.makedirs(pdf_dir, exist_ok=True)
    ok = fail = 0
    for i, r in enumerate(rows, 1):
        if not r.get("pdf_url"):
            continue
        fname = f"{sanitize(r['title'])}.pdf"
        dest = os.path.join(pdf_dir, fname)
        if os.path.exists(dest) and os.path.getsize(dest) > 10240:
            ok += 1
            continue
        try:
            state["last_req"] = time.time()
            data = http_get(r["pdf_url"], timeout=60)
            if not data.startswith(b"%PDF"):
                raise ValueError("not a PDF (probably a landing page)")
            with open(dest, "wb") as f:
                f.write(data)
            ok += 1
            print(f"[dl] ok  {fname}")
        except Exception as e:  # noqa: BLE001
            fail += 1
            print(f"[dl] FAIL {r['title'][:60]} — {e}（进待下载清单）", file=sys.stderr)
        time.sleep(2)
    print(f"[dl] done: {ok} ok / {fail} failed（失败项需人工获取）")


# ------------------------------------------------------------------ main ----

def main() -> int:
    ap = argparse.ArgumentParser(description="arXiv + Semantic Scholar 论文检索/引文追踪/下载")
    ap.add_argument("--query", help="单条检索词")
    ap.add_argument("--queries-file", help="批量检索：文件一行一条查询")
    ap.add_argument("--source", choices=["arxiv", "s2", "both"], default="both")
    ap.add_argument("--max", type=int, default=30, help="每源每查询最多取几条（默认 30）")
    ap.add_argument("--since-year", type=int, default=None, help="只要该年份及之后")
    ap.add_argument("--venue-filter", default=None, help="S2 结果 venue 正则过滤（如 'OSDI|SOSP'）")
    ap.add_argument("--citations-of", help="前向引文追踪：引用该种子的论文")
    ap.add_argument("--references-of", help="后向引文追踪：该种子的参考文献")
    ap.add_argument("--out", default=None, help="输出 JSONL 路径（默认 stdout）")
    ap.add_argument("--download", default=None, help="改模式下给 JSONL 文件：下载其中开放获取 PDF")
    ap.add_argument("--pdf-dir", default="pdfs", help="PDF 下载目录（配合 --download）")
    ap.add_argument("--max-seconds", type=int, default=300, help="S2 全局时限（默认 300s）")
    args = ap.parse_args()

    state = {"last_req": 0.0, "deadline": time.time() + args.max_seconds}

    if args.download:
        rows = [json.loads(line) for line in open(args.download, encoding="utf-8") if line.strip()]
        download_pdfs(rows, args.pdf_dir, state)
        return 0

    if not any([args.query, args.queries_file, args.citations_of, args.references_of]):
        ap.error("需要 --query / --queries-file / --citations-of / --references-of 之一（或 --download）")
        return 3

    queries: list[str] = []
    if args.queries_file:
        queries += [ln.strip() for ln in open(args.queries_file, encoding="utf-8") if ln.strip()]
    if args.query:
        queries.append(args.query)

    results: list[dict] = []
    seen: set[str] = set()

    def add_rows(rows: list[dict]) -> None:
        for r in rows:
            key = (r.get("title") or "").lower().strip()
            if not key or key in seen:
                continue
            seen.add(key)
            results.append(r)

    for direction, seed in (("citations", args.citations_of), ("references", args.references_of)):
        if seed:
            print(f"[s2] {direction} chase from {seed!r} …", file=sys.stderr)
            add_rows(s2_chase(seed, direction, args.max, args.since_year, state))

    for q in queries:
        if args.source in ("arxiv", "both"):
            print(f"[arxiv] {q!r} …", file=sys.stderr)
            add_rows(search_arxiv(q, args.max, args.since_year, state))
            time.sleep(3)  # arXiv 礼仪
        if args.source in ("s2", "both"):
            print(f"[s2] {q!r} …", file=sys.stderr)
            add_rows(search_s2(q, args.max, args.since_year, args.venue_filter, state))

    results.sort(key=lambda r: (-(r.get("citation_count") or 0), r.get("year") or 0))
    payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in results)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(payload + ("\n" if payload else ""))
    else:
        print(payload)
    print(f"[done] {len(results)} unique papers"
          f"（arxiv={sum(1 for r in results if r['source']=='arxiv')}, "
          f"s2={sum(1 for r in results if r['source']=='s2')}）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

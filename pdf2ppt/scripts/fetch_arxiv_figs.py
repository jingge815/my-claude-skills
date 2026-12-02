#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arXiv 源码矢量图获取：下载论文 e-print 源码包，抽出原始图源并转高分辨率 PNG。

用途：PDF 裁剪图落在 95–110 DPI 偏软档、或 <95 不够清时，优先从 arXiv 源码取
原始矢量图（pdf/eps）按 300 DPI 导出，消掉偏软档（figure-spec 第 2 节清晰度判据）。

用法：
  python3 fetch_arxiv_figs.py 2412.00223 --out <工作目录>/arxiv_src_figs [--dpi 300]
  python3 fetch_arxiv_figs.py "https://arxiv.org/abs/2501.00912v2" --out arxiv_src_figs

产物：PNG 图 + arxiv_figs.json 清单（arxiv_id/source/type/file/width_px/aspect），
字段口径与 extract/figures.json 一致，直接按同一有效 DPI 公式选图。

边界：只抽源码包里的独立图文件（\\includegraphics 的原始素材）；主 tex 里直接
绘制的图（tikz/pgfplots）抽不到——那种图仍走 PDF 裁剪。.eps 转换依赖
ghostscript（gs），缺 gs 时跳过并在清单标注 skipped。arXiv 有访问频率限制，
一次任务下载一篇即可，不要批量抓。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image

ARXIV_EPRINT = "https://arxiv.org/e-print/"
RASTER_EXT = {".png", ".jpg", ".jpeg"}
VECTOR_EXT = {".pdf", ".eps"}
MIN_BYTES = 4096  # 小于 4KB 的图多为 icon/logo，不抽


def norm_id(raw: str) -> str:
    m = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", raw)
    if not m:
        sys.exit(f"[arxiv] 无法从「{raw}」解析 arXiv 编号（形如 2412.00223）")
    return m.group(0)


def download(arxiv_id: str, dest: Path) -> None:
    url = ARXIV_EPRINT + arxiv_id
    req = urllib.request.Request(url, headers={
        "User-Agent": "pdf2ppt-skill figure-fetch/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    except Exception as e:
        sys.exit(f"[arxiv] 下载失败（{url}）：{e}")
    if dest.stat().st_size < 2000:
        sys.exit(f"[arxiv] 下载内容仅 {dest.stat().st_size} 字节，疑似错误页")


def unpack(blob: Path, dest: Path) -> list[str]:
    dest.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(blob):
        with zipfile.ZipFile(blob) as z:
            z.extractall(dest)
    elif tarfile.is_tarfile(blob):
        try:
            with tarfile.open(blob) as t:
                t.extractall(dest, filter="data")
        except tarfile.TarError:
            # 个别成员过不了 data 过滤器（权限/路径怪），退到 tar 档再试一次
            with tarfile.open(blob) as t:
                t.extractall(dest, filter="tar")
    else:
        # 单独 gzip 的 tex（无图）或其他格式
        sys.exit("[arxiv] 源码包既不是 zip 也不是 tar——多为无图源文件，本脚本用不上")
    out = []
    for root, dirs, names in os.walk(dest):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        out += [os.path.join(root, n) for n in names]
    return out


def png_size(path: Path) -> tuple[int, float]:
    with Image.open(path) as im:
        w, h = im.size
    return w, (w / h if h else 0.0)


def convert_all(files: list[str], out_dir: Path, dpi: int, max_pdf_pages: int) -> tuple:
    out_dir.mkdir(parents=True, exist_ok=True)
    entries, skipped = [], []
    has_gs = shutil.which("gs") is not None
    used_names: set[str] = set()

    def uniq_name(name: str) -> str:
        """不同子目录的同名图（figs/a.pdf 与 plots/a.pdf）加 -2/-3 后缀防覆盖。"""
        if name not in used_names:
            used_names.add(name)
            return name
        stem, dot, ext = name.rpartition(".")
        k = 2
        while f"{stem}-{k}.{ext}" in used_names:
            k += 1
        out = f"{stem}-{k}.{ext}"
        used_names.add(out)
        return out

    for f in sorted(files):
        p = Path(f)
        if p.suffix.lower() not in (VECTOR_EXT | RASTER_EXT) or p.stat().st_size < MIN_BYTES:
            continue
        base = re.sub(r"[^\w.-]", "_", p.stem)[:40]
        if p.suffix.lower() == ".pdf":
            import pymupdf
            try:
                doc = pymupdf.open(f)
            except Exception:
                skipped.append((str(p), "pdf 打不开")); continue
            if doc.page_count > max_pdf_pages:
                skipped.append((str(p), f"{doc.page_count} 页，疑似整篇编译稿而非独立图，跳过"))
                doc.close(); continue
            for i, page in enumerate(doc, 1):
                png = out_dir / uniq_name(f"arxiv-{base}-p{i}.png")
                pix = page.get_pixmap(dpi=dpi)
                pix.save(png)
                w, h = pix.width, pix.height
                entries.append({"source": p.name, "type": "pdf",
                                "file": png.name, "width_px": w,
                                "aspect": round(w / h, 3) if h else 0.0})
            doc.close()
        elif p.suffix.lower() == ".eps":
            if not has_gs:
                skipped.append((str(p), "缺 ghostscript，eps 跳过")); continue
            png = out_dir / uniq_name(f"arxiv-{base}.png")
            try:
                r = subprocess.run(["gs", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dEPSCrop",
                                    "-sDEVICE=png16m", "-r", str(dpi),
                                    "-sOutputFile", str(png), str(p)],
                                   capture_output=True, timeout=120)
            except subprocess.TimeoutExpired:
                skipped.append((str(p), "gs 转换超时")); continue
            if r.returncode != 0 or not png.exists():
                skipped.append((str(p), "gs 转换失败")); continue
            w, asp = png_size(png)
            entries.append({"source": p.name, "type": "eps", "file": png.name,
                            "width_px": w, "aspect": round(asp, 3)})
        else:
            png = out_dir / uniq_name(f"arxiv-{base}{p.suffix.lower()}")
            shutil.copy2(p, png)
            try:
                w, asp = png_size(png)
            except Exception:
                png.unlink(missing_ok=True)
                skipped.append((str(p), "图片损坏")); continue
            entries.append({"source": p.name, "type": "raster", "file": png.name,
                            "width_px": w, "aspect": round(asp, 3)})
    return entries, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arxiv", help="arXiv 编号或 abs/e-print 链接")
    ap.add_argument("--out", required=True, help="输出目录（建议 <工作目录>/arxiv_src_figs）")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--min-kb", type=float, default=4.0, help="小于该 KB 的图文件跳过")
    ap.add_argument("--max-pdf-pages", type=int, default=6,
                    help="源码内单张 pdf 超过该页数视为整篇编译稿，跳过（独立图 pdf 通常 1–3 页）")
    args = ap.parse_args()

    global MIN_BYTES
    MIN_BYTES = int(args.min_kb * 1024)
    arxiv_id = norm_id(args.arxiv)
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="arxiv_src_") as td:
        blob = Path(td) / "eprint.bin"
        print(f"[arxiv] 下载 {ARXIV_EPRINT}{arxiv_id} …")
        download(arxiv_id, blob)
        print(f"[arxiv] 已下载 {blob.stat().st_size // 1024} KB，解包 …")
        files = unpack(blob, Path(td) / "src")
        entries, skipped = convert_all(files, out_dir, args.dpi, args.max_pdf_pages)
        manifest = {"arxiv_id": arxiv_id, "dpi": args.dpi,
                    "figures": entries,
                    "skipped": [{"source": s, "reason": r} for s, r in skipped]}
        (out_dir / "arxiv_figs.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"[arxiv] 抽出 {len(entries)} 张图 → {out_dir}")
    for e in entries:
        print(f"  {e['file']:<44} {e['width_px']}px  aspect {e['aspect']}")
    for s in skipped:
        print(f"  [跳过] {s[0]}: {s[1]}")
    if not entries and not skipped:
        print("  源码包里没有独立图文件（图可能画在 tikz 里）——仍走 PDF 裁剪路线")
    print(f"\n清单：{out_dir / 'arxiv_figs.json'}；选图时按有效 DPI = width_px ÷ 放置宽(in) 折算，"
          f"\n与 extract/figures.json 同一公式（figure-spec 第 2 节）。")


if __name__ == "__main__":
    main()

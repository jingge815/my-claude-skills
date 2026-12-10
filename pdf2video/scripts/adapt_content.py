#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视频版内容适配：pdf2ppt 的 content.json → 视频版 content_video.json。

为什么要有这一步（用户定稿的四条规则）：
  1. 视频开场已有封面卡（标题+亮点+出处），PPT 的「一.论文概述」页与它内容重复
     ——视频版删除该页，其旁白要点由适配 agent 并入封面开场白与背景页开场；
  2. PPT 封面页的 汇报人/日期/单位 槽位全部清空，且**连「汇报人/单位」字样都不出现**
     （视频里不自我介绍、不报单位）；顶层加 no_identity 标志，build_ppt 据此
     连封面信息框、结束页机构 logo 一起移除；
  3. 旁白禁止念网址/DOI（信息留在页面要点上）——URL 句机械删除；
  4. 全片匿名：旁白与页面文本不出现单位/机构身份字样（中国科学院/中科院/ISCAS/
     ××大学/××研究所……），出现即报错，由适配 agent 改写掉。

本脚本只做机械部分（删页/清字段/删 URL 句/重编号）+ 残留校验；
删除概述页后的旁白衔接由适配 agent 细微调整——底稿旁白已过 pdf2ppt 审核
（演讲稿底本），只做视频必需的改动、不重写（调整提示写进 adapt_notes.json）。

用法：
    python3 adapt_content.py --content <PDF名>_ppt/content.json --out <视频工作目录>
    python3 adapt_content.py --content c.json --out . --check     # 只做残留校验
"""

import argparse
import json
import os
import re

URL_RE = re.compile(r"https?://|arxiv\.org|doi\.org|www\.|arXiv:\d{4}\.\d{4,5}")
HOST_RE = re.compile(r"汇报人|本次汇报由|我是.{0,6}来自")
UNIT_HINT = re.compile(r"作者来自|作者单位|来自.{0,12}(大学|研究所|学院|实验室)")
# 身份字样（硬错）：出现即报错，改写后重跑 --check
IDENTITY_HARD = re.compile(
    r"中国科学院|中科院|ISCAS|软件研究所|汇报人|Presenter[:：]", re.IGNORECASE)
# 身份提示（软警）：可能是引用他人工作，人工确认是否保留
IDENTITY_SOFT = re.compile(
    r"[一-鿿]{0,8}(大学|研究所|学院|实验室|Institute|University|Laboratory)", re.IGNORECASE)
# 色词省略（与 pdf2ppt check_narration 同规）：适配改写不得引入「橙是X」式电报句
COLOR_BARE_RE = re.compile(r"[红橙黄绿蓝紫青灰粉白黑](?=[是代表即即为])")


def strip_url_sentences(text):
    """删除含网址/DOI 的整句（信息保留在页面要点上）。返回 (新文本, 删了几句)。"""
    sents = re.split(r"(?<=[。！？；])", text)
    kept, dropped = [], 0
    for s in sents:
        if not s.strip():
            continue
        if URL_RE.search(s):
            dropped += 1
            continue
        kept.append(s)
    out = "".join(kept)
    return (out if re.search(r"[。！？]$", out.strip()) else out.rstrip("，、； ") + "。"), dropped


def adapt(content):
    pages = [dict(p) for p in content["pages"]]
    narr = dict(content["narration"])
    notes = []

    # 1) 删概述页（标题以「一.」开头的第一个 text-left 页）
    drop = None
    for i, p in enumerate(pages):
        if p.get("kind") == "text-left" and str(p.get("title", "")).startswith("一."):
            drop = i
            break
    if drop is not None:
        notes.append("已删除概述页「%s」——只挑痛点/方法/结果证据写入 opening.json，"
                     "下一页直接进入问题；会议信息与长题目不得占用冷开场" % pages[drop].get("title"))
        old_n = narr.get(str(drop + 1), "")
        notes.append("概述页原旁白（供并入时取材）：%.120s…" % old_n)
        pages.pop(drop)
        # 旁白重编号
        new_narr = {}
        for no in range(1, len(content["pages"]) + 1):
            src_no = no if no <= drop else no + 1
            if no == drop + 1:
                continue
            t = narr.get(str(src_no))
            if t is not None:
                new_narr[str(no - (1 if no > drop + 1 else 0))] = t
        # 上面按位映射易错，直接重算：删除第 drop+1 页后，原第 k 页变成第 k-1 页（k>drop+1）
        new_narr = {}
        for k in range(1, len(content["pages"]) + 1):
            if k == drop + 1:
                continue
            t = narr.get(str(k))
            if t is not None:
                new_narr[str(k - 1 if k > drop + 1 else k)] = t
        narr = new_narr

    # 2) 封面页清汇报人/日期/单位（连字样都不出现：build_ppt 对 no_identity
    #    直接移除封面信息框与结束页 logo，不画空的「汇报人：」「单位：」）
    if pages and pages[0].get("kind") == "cover":
        for f in ("presenter", "date", "org"):
            if pages[0].get(f):
                pages[0][f] = ""
        notes.append("封面页 presenter/date/org 已清空（no_identity）——封面不画"
                     "「汇报人/单位」信息框，旁白与页面都不做汇报人/单位介绍")

    # 3) 旁白删 URL 句
    url_dropped = {}
    for k in list(narr):
        t, n = strip_url_sentences(narr[k])
        if n:
            url_dropped[k] = n
            narr[k] = t
    if url_dropped:
        notes.append("旁白删除网址句 %s——网址信息保留在页面要点上，解说词不念" % url_dropped)

    new_content = {"title": content.get("title", ""),
                   "no_identity": True,
                   "pages": pages, "narration": narr}
    return new_content, notes


def check_residue(content):
    """适配后残留校验：URL / 汇报人 / 身份字样 / 色词省略。返回 (错误, 警告)。"""
    bad, warn = [], []
    for k, t in content["narration"].items():
        if URL_RE.search(t):
            bad.append("第%s页旁白残留网址" % k)
        if HOST_RE.search(t):
            bad.append("第%s页旁白残留汇报人自我介绍" % k)
        m = IDENTITY_HARD.search(t)
        if m:
            bad.append("第%s页旁白出现身份字样「%s」——全片匿名，改写掉再过" % (k, m.group(0)))
        elif IDENTITY_SOFT.search(t):
            warn.append("第%s页旁白疑似单位字样「%s」——确认是讲他人工作还是自我介绍，"
                        "自我介绍必须去掉" % (k, IDENTITY_SOFT.search(t).group(0)))
        m = COLOR_BARE_RE.search(t)
        if m:
            bad.append("第%s页旁白色词省略「%s是…」——必须「橙色区域是…」式完整说法" % (k, m.group(0)))
    for i, p in enumerate(content["pages"]):
        blob = json.dumps(p, ensure_ascii=False)
        m = IDENTITY_HARD.search(blob)
        if m:
            bad.append("第%d页页面文本出现身份字样「%s」" % (i + 1, m.group(0)))
    cv = content["pages"][0] if content["pages"] else {}
    if any(cv.get(f) for f in ("presenter", "org")):
        bad.append("封面页 presenter/org 未清空")
    # P7：校验「删除」而不只「残留」——概述页必须已删（宽正则，不依赖
    # 生成侧 kind 硬编码；确要保留须在 adapt_notes.json 记录显式决策）
    overview = [str(p.get("title", "")) for p in content.get("pages", [])
                if re.search(r"^一[.、]\s*概述|论文概述", str(p.get("title", "")))]
    if overview:
        bad.append("概述页未删除（%s）——删页判定未命中 kind 变体，手工删除"
                   "或在 adapt_notes.json 记录保留决策" % overview[:2])
    return bad, warn


def main():
    ap = argparse.ArgumentParser(description="生成视频版 content_video.json")
    ap.add_argument("--content", required=True, help="pdf2ppt 的 content.json")
    ap.add_argument("--out", required=True, help="视频工作目录")
    ap.add_argument("--check", action="store_true", help="只做残留校验")
    args = ap.parse_args()

    src = json.load(open(args.content))
    if args.check:
        vc_path = os.path.join(os.path.abspath(args.out), "content_video.json")
        vc = json.load(open(vc_path))
        bad, warn = check_residue(vc)
        for b in bad:
            print("[适配][错误] %s" % b)
        for w in warn:
            print("[适配][警告] %s" % w)
        raise SystemExit(1 if bad else 0)

    vc, notes = adapt(src)
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "content_video.json")
    json.dump(vc, open(out_path, "w"), ensure_ascii=False, indent=1)
    json.dump(notes, open(os.path.join(out_dir, "adapt_notes.json"), "w"),
              ensure_ascii=False, indent=1)
    bad, warn = check_residue(vc)
    print("适配完成：%s（%d 页）" % (out_path, len(vc["pages"])))
    for n in notes:
        print("  [适配] %s" % n)
    for b in bad:
        print("  [适配][错误] %s" % b)
    for w in warn:
        print("  [适配][警告] %s" % w)
    if bad:
        raise SystemExit(1)
    print("下一步：微调衔接/匿名；封面 agent 写 opening.json 与 cover.json；"
          "运行 opening_review.py、pron_review.py 后再合成。前三分钟可以重排已有事实，不得新增数字或机制")


if __name__ == "__main__":
    main()

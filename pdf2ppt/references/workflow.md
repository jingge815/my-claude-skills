# pdf2ppt 工作流

七阶段顺序执行：0–4 备稿，5 生成与机械门禁，6 独立审核与修复。编写与审核使用不同 agent；
每轮修改都回到源产物重新生成，不手改 PPTX、旁白 Markdown 或 Docx。

## 阶段 0：环境、目录与断点

```bash
PY=<skill目录>/.venv/bin/python
S=<skill目录>/scripts
```

`.venv` 缺失时按 `requirements.txt` 用 uv 重建。工作目录位于 PDF 所在目录，命名为
`<PDF文件名去后缀>_ppt/`：

```text
<PDF名>_ppt/
├── extract/          # text.md、pages/、figures/、figures.json、meta.json、cover.png
├── coverage.md       # 论文小节 → 页码/去向
├── claims.json       # 页面重要论断 → 原文证据
├── figs/             # 实际入选图、标注图、公式图
├── arxiv_src_figs/   # 可选：arXiv 原始矢量图
├── content.json      # 页面要点、旁白、claim_ids
├── <论文题目>-slide.pptx
├── <论文题目>-旁白.md / .docx
├── preview/          # 逐页图与 contact_sheet.png
├── qa_report.md      # 验收状态、问题计数、放行理由和未执行检查
└── review-log.md     # 每轮问题与修复记录
```

文件名清理：空格换 `_`，`/\:*?"<>|` 换 `-`，去首尾标点，超过 60 字符在词边界截断。

断点续跑按校验结果而不是只看文件存在：

- 总结底稿与 `extract/` 已有且 paper-reader 校验通过，跳过阶段 1；
- `coverage.md`、候选 `claims.json` 和 `figs/` 可复用时，只补缺失或失效部分；
- 已有 `content.json` 但没有 `claims.json` / `claim_ids`，属于旧版产物，先回阶段 2/4
  补建证据链，不得直接当现行门禁通过；
- `content.json` 与 `claims.json` 齐全，先跑证据门禁；通过后进入阶段 5，审核未完成则进阶段 6；
- 修改了 PDF、页面内容、图或页序时，同步更新受影响的 coverage、claims 和预览。

不修改原 PDF 与 `extract/` 原始产物，昂贵深读不得无故从头重跑。

## 阶段 1：深读底稿

优先调用 `paper-reader`，把总结底稿与 `extract/` 写到本工作目录；其 Markdown/Docx 校验
必须先通过。复用其中的白话解释、示例推演、已选图和 `meta.json`，但进入 PPT 的每张图仍须
重新校对。

paper-reader 不可用时：

```bash
$PY $S/extract_pdf.py <论文.pdf> --out <工作目录>
```

产物包括带 `<!-- page N -->` 标记的全文、逐页图、按图注裁剪的 200 dpi 图表、封面和元数据。
扫描版用文字提取警告后，逐页查看 `extract/pages/`；`crop: null` 的图必须人工确认范围。
只有图像证据的 claims 用 `sources[].image` 登记，不能声称已自动核验文字摘录。

## 阶段 2：核对、覆盖矩阵与候选证据

先读 `references/claims-spec.md`。以总结稿为底稿并回原文关键页核对，至少确认：

1. 背景逻辑链、核心问题与动机示例；
2. 已有研究分类、各类原理、由原理产生的不足及引用；
3. 本文关键洞察、方法模块、前置概念和设计因果；
4. 实验目标、平台、负载、基线、指标方向、结果数字、统计信息与适用条件；
5. 原文结论、局限、未来工作，以及哪些评论属于编写者推断；
6. 论文示例是否足以贯穿方法，自构示例哪些数值需要标「示例取值」；
7. 发表信息和公开链接是否核实。

`coverage.md` 每行记录「论文小节 → PPT 页/所属节」；并入其他页或不进正片都写理由，
不允许静默跳过。附录可整体登记。

同步建立候选 `claims.json`：一个重要论断一条记录，登记来源页、连续原文摘录、Figure/Table
及 panel（适用时）、支持级别和限制。`result` / `validation` 还必须写单位、比较对象和实验条件。
证据不足的论断缩窄或排除，并写 `excluded_reason`。记录 `source_sufficiency` 为
`full-paper` / `partial-paper` / `notes-only`，部分材料不得伪装成通读全文。

## 阶段 3：选图与备图

先读 `references/figure-spec.md`。原图优先，原图不能支持本页核心信息时才重排或自绘。
逐张检查裁剪完整性、内容正确性、清晰度、图文一致性和投影可读性。

- 概述页使用 `cover.png`；研究问题用原文动机图；方法总体用原文框架图；实验用原文主结果图；
- 现状总览第一图槽放分类框架图，第二槽只在表格有增量证据时使用，允许留空；
- 多面板图按 claim 选择必要 panel，保留轴、图例、单位、颜色条、统计标记和限制条件；
- 关键公式用 `crop_eq.py` 高清裁剪，或按原式重渲并逐符号核对；
- DPI 偏软时优先用 `fetch_arxiv_figs.py` 获取 arXiv 原始矢量图；
- 中文标注不得遮盖数据，不改变原图含义；
- 第二组图只在能提供增量证据时加入，不为填满图槽补图。

每张图登记 `ref`、`brief`、`axes`；方法图的 `axes` 写结构与视觉编码，不虚构坐标轴。

## 阶段 4：内容、旁白与证据绑定

先读 `references/content-spec.md`、`references/narration-spec.md` 和
`references/claims-spec.md`。页面采用固定八节长讲结构，页数 28–40；完整因果与解释放旁白，
页面保留标题式短语。

每个内容页：

- 只承担一个核心信息，要点数量由论证需要决定，通常 2–5 个、最多 6 个且不能为空；
- 至少一组服务核心信息的图，不用装饰图凑数；
- 有真正重点时才用 `{{红粗}}`，不设每页数量门槛；
- 写非空 `claim_ids`，与 `claims.json` 的 `pages` 双向一致；
- 数据图、方法图、表格、公式分别使用对应讲解模板；
- 编写者评论不强制第一人称或「开拓道路」，属于推断时标 `inference` 并在页面或旁白标
  「自析/推断」；自构示例标「示例取值」；
- 有意留白允许存在，以证据是否清楚、投影是否可读判断版面，不以墨迹覆盖率为目标。

页序稳定后运行证据门禁：

```bash
$PY $S/check_claims.py claims.json --content content.json --extract extract
```

错误清零后再生成。机械通过不代表语义正确，阶段 6 仍须核对每个重要论断是否漏绑、
摘录是否真正支持页面表述。

## 阶段 5：生成与三道成品门禁

在工作目录执行：

```bash
$PY $S/build_ppt.py --content content.json --out <论文题目>-slide.pptx \
        --narration-out <论文题目>-旁白.md

$PY $S/check_ppt.py <论文题目>-slide.pptx --content content.json

$PY $S/check_narration.py <论文题目>-旁白.md --extract extract \
        --claims claims.json --content content.json

$PY $S/preview_slides.py --pptx <论文题目>-slide.pptx --out-dir preview
$PY $S/inspect_preview.py preview --content content.json

$PY $S/build_docx.py <论文题目>-旁白.md
```

被 pdf2video 调用时，build/check 脚本可追加 `--video`，预算不变；preview/inspect 不接受该参数。

三道成品门禁分别是：

1. `check_ppt.py`：结构、参考文献、图文关系、字号、重叠、有效 DPI、备注页等；
2. `check_narration.py`：结构、预算、口语、图表要素、当前页 claims 证据中的数字溯源等；
3. `inspect_preview.py`：应有内容是否几乎未渲染、图可读性提醒和跨页节奏。低墨迹覆盖、
   单图未铺满和有意留白不再自动算错误。

门禁错误必须修复；警告按 `references/quality-gates.md` 分级，不能不加区分地全部放行或
为了清零反复改写。Docx 生成后核对段落数与 Markdown 一致。

## 阶段 6：独立审核与修复

先读 `references/quality-gates.md`。每轮执行：

1. 审核 agent 对照论文、claims、coverage、content、逐页预览和 contact_sheet；
2. 问题按高/中/低分级，记录页码、证据、责任产物和修复状态；
3. 高级问题清零，中级问题修复或由用户/任务所有者明确接受，低级问题记录；
4. 修改 claims/content/figs/spec 后重新运行证据门禁、生成和三道成品门禁；
5. 全片复验并更新 `review-log.md` 与 `qa_report.md`。

上限 5 轮。第 5 轮仍有高级问题或可靠渲染下的视觉失败时，状态为 `blocked`，列出剩余问题
交用户裁决；不得通过降低严重度或删检查项伪装完成。

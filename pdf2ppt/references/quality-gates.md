# 分级审核与可信 QA

阶段 6 使用本规范。生成成功、脚本能重新打开 PPTX、审核 agent 自述「看起来没问题」都不是
完整验收。证据、内容、结构和视觉分别检查，最终状态如实记录到 `qa_report.md`。

## 1. 独立审核方式

内容+旁白 agent、作图 agent 与审核 agent 必须分离。审核 agent 使用独立上下文，只接收：
原文/提取产物、coverage、claims、content、实际图片、逐页预览和本规范，不接收编写者的
自我结论。修复由编写或作图 agent 完成，审核 agent 复验。

每轮问题写入 `review-log.md`：

```text
问题 ID | 轮次 | 页码/图 | 门类 | 严重度 | 症状与证据 | 修复动作 | 状态 | 接受理由（如有）
```

状态用 `open` / `fixed` / `accepted` / `verified`。同一问题沿用 ID，避免每轮换措辞重复计数。

## 2. 严重度分级

### 高级：必须清零

会误导听众、破坏证据链或让页面明显不可用的问题，包括：

- 错误事实、数字、单位、比较对象、实验条件，或无证据的机制/因果表述；
- 缺失核心证据、重要论断未绑 claim、quote 不支持 statement、页码与 claim 双向绑定失败；
- 图文不符、说图与放图不一致、关键 panel 用错；
- 裁掉坐标轴、图例、单位、颜色条、统计标记或理解结果所需的限制条件；
- 文字溢出、严重重叠、内容越界、关键图或文字无法阅读；
- PPTX 无法重新打开、备注缺失、引用关系错误、核心章节或必要交付物缺失。

高级问题不能由审核 agent 自行降级或放行。第五轮仍未解决时状态为 `blocked`，交用户裁决。

### 中级：修复或明确接受

影响专业度或理解，但不直接造成事实误导的问题，包括：

- 页面过密、重复版式过多、核心信息不突出；
- 讲解不清、过渡突兀、术语不一致、讲图没有落到本页结论；
- 图偏小、可读性偏弱、来源标注含糊；
- 非关键文字接近边界、局部留白失衡、警告级 DPI 或数字溯源提醒。

能修复则修复；确有理由保留时，必须在 `qa_report.md` 写明影响与理由，并由用户或任务所有者
明确接受，状态记为 `accepted`。不能默默忽略，也不能把中级全部当成必须无限打磨的错误。

### 低级：记录即可

不影响理解与事实的轻微装饰问题，例如少量对齐差异、非关键留白、可选配色或字体微调。
记录后可在本次交付保留；若修改会引入新风险，不为「全部问题清零」反复震荡。

机械门禁的错误默认按高级处理；警告由审核 agent 按实际影响分中/低级。内容错误不能
因为脚本只报 Warning 就降为低级。

## 3. 四层检查

### A. 证据与内容 QA

先运行：

```bash
$PY $S/check_claims.py claims.json --content content.json --extract extract
$PY $S/check_narration.py <论文题目>-旁白.md --extract extract \
    --claims claims.json --content content.json
```

审核 agent 再逐页核对：

1. 本页每个重要论断是否都有 claim，是否只拿一条弱证据给整页背书；
2. quote 是否真正支持 statement，数字、单位、分母、比较对象、实验条件是否一致；
3. 相关与因果、原文事实与作者解释、作者解释与编写者推断是否区分；
4. `inference` 是否有推导并标「自析/推断」，`example` 是否有推导并标「示例取值」；
5. coverage 是否覆盖所有小节或有明确去向；
6. 每页是否只有一个核心信息，要点、图和旁白是否共同讲清它；
7. 方法总体评论是否有证据，不强制第一人称、「开拓道路」或「第一次」等措辞；
8. 扫描页和 `sources[].image` 证据是否由审核 agent 实际打开原图核对。

### B. 结构 QA

运行 `check_ppt.py` 并核对生成日志：PPTX 能重新打开，页数与页序正确，模板占位清除，
媒体和备注存在，参考文献对应，要点非空，字号与图 DPI 合格，正文与图不重叠。

该检查是基于 `python-pptx` 与生成规则的交叉验证，不宣称覆盖所有 OOXML 规范或 PowerPoint
兼容性问题；发现额外兼容性问题必须如实记录。

### C. 视觉 QA

运行 `preview_slides.py` 和 `inspect_preview.py`，先看 contact_sheet，再逐页打开真实渲染图。
检查溢出、重叠、缺字、对比度、图轴/图例/panel、关键标签、跨页密度与版式节奏。

- 图小、墨迹少、未铺满图槽和有意留白不是自动错误；判断标准是核心证据是否可读、页面是否失衡；
- 第二图槽无增量证据时允许留空，不要求补表或补图；
- 红粗只用于真正重点，不把每页是否有红粗作为质量指标；
- 数据图、方法图、表格、公式分别检查对应讲解要素，不统一强套坐标轴模板。

`preview_slides.py` 输出为 LibreOffice 时仍需注意字体替代差异；输出为 Pillow 近似预览时，
只能辅助看布局，不能据此声称可靠视觉 QA 完成。没有可靠渲染器时，状态必须披露。

### D. 逐图与全片复核

每张实际嵌入的图逐张检查：裁剪完整、内容正确、清晰度、图文一致、比例与可读性。
原 PDF 裁剪图、paper-reader 已备图、自绘图和公式图都不能免检。

逐页 rubric 可继续按内容正确、版面表达、连贯衔接各 1–5 分使用，但它是发现问题的辅助工具：
任一维低于 4 时必须登记具体问题并分级；不要为了抬分数反复改写，也不要用总分抵消高级问题。
最终还要检查本轮修复是否引入新的高级或中级问题。

## 4. 迭代与复验

每轮按「审核 → 分级 → 修源产物 → 证据门禁 → 重新生成 → 三道成品门禁 → 全片复验」执行，
最多 5 轮。只改 `claims.json`、`content.json`、`figs/` 或自绘图 spec，不手改 PPTX/MD/Docx。

每轮在 `review-log.md` 记录新增、修复、接受和复验结果。第五轮仍有高级问题时停止，
给出问题、影响和建议，交用户决定继续修复或接受特定遗留项；不能无限循环或降低标准。

## 5. 最终状态与 qa_report.md

- `pass`：证据门禁与三道成品门禁错误清零；高级问题清零；中级问题均 `verified` 或有理由的
  `accepted`；所有图和可靠渲染的逐页预览审核完成；没有未处理的新问题。
- `structurally-verified-with-disclosure`：证据、内容和结构检查通过，高/中级问题按上述规则
  处理，但唯一缺失项是没有可靠渲染器。必须明确写出未完成的视觉检查和残余风险。
- `blocked`：仍有高级问题、证据或结构失败，或可靠渲染器下存在未解决视觉失败；也包括
  第五轮后仍未达到交付条件的任务。

最小报告格式：

```markdown
# QA report
- Source sufficiency: full-paper | partial-paper | notes-only
- Renderer: LibreOffice / Pillow approximate / unavailable
- Slides / figures reviewed: ...

## Gates
- Evidence and content: pass | fail
- Structural: pass | fail
- Visual: pass | unavailable | fail
- Mechanical errors / warnings: ...

## Issues
- High: open 0, fixed ..., verified ...
- Medium: open ..., accepted ...（逐项理由）
- Low: recorded ...

## Unperformed checks and residual risk
- ...

## Completion state
- pass | structurally-verified-with-disclosure | blocked
```

交付说明中的状态必须与 `qa_report.md` 一致。`blocked` 不能表述为「已完成且全部通过」。

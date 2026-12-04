# skills 仓库总览

个人 Claude Code 技能仓库：开发流水线技能链 + pstack 借用技能 + 性能优化技能 + 论文/写作类技能。维护规则见 [CLAUDE.md](CLAUDE.md)：**任何技能的新增/修改/删除，必须同步更新本 README 对应条目。**

## 开发流水线总图

```text
用户原始 prompt + 任务配置 tasks/<需求标识>.toml（一个输入）
    │
    ▼
dev-flow/flow.py 一键确定性执行器（门禁+心跳+状态+决策日志+worktree，每阶段独立进程）
    │
    ├─ W0 worktree   每仓一个任务 worktree（use_worktree=false 可直连原仓）
    ├─ S0 锐化        pstack/sharpen（内联提示词）
    ├─ S1 需求        requirement-doc
    ├─ S2 设计        tech-design-doc：single=单模型+3 轮自评审修复（默认）；
    │                 arena=多候选并行+裁判选一+移植合成（全局 panel.arena ≥2 自动启用）
    ├─ S3 实施        tdd-implement（核心目标/仓库/验证命令注入提示词；DAG 单元可并行）
    ├─ S4 质量闭环    生成任务级配置调 review-fix-loop = code-review-doc（合规闸）↔ tdd-implement
    │                 阶段五，默认 20 轮直到阻塞级清零；高风险追加 pstack/interrogate（对抗闸）
    ├─ S5 交付        techdoc（评审通过后 loop run_techdoc 自动生成；--stage S5 可单独补跑；
    │                 按内容类型表达+语义选图，check_techdoc.py 机械校验+语义自检）
    │
    └─ P 性能支路     perf-optimize（单点）/ hill-climb（持续）→ 回 S4 双闸

全程：任务 worktree + flow-state 快照 + progress 工作进展日志（每步+证据）
      + decisions.tsv 决策日志 + 心跳/看门狗（watchdog.py：停滞/死亡/超限 → 事故报告+改进建议）
外部模型：flow.py / agents.py 复用 loop.py 引擎层（角色配置 dev-flow/config.toml：
      leader 主决策 + worker 干活 + panel 多候选；任务参数在 tasks/*.toml，多任务真并行）
```

## 科研小论文流水线总图（autoresearch）

```text
用户研究方向 prompt（或 + 种子论文 / 已有实验素材）（一个输入）
    │
    ▼
autoresearch 总编排器（主 agent 只调度：brief/派发/机械校验/判定/日志；并发 ≤5；断点续跑）
    │
    ├─ 阶段0 锐化      研究命题锐化四问（固化于技能内）+ 三项确认（主题边界/目标档次/实验资源约束）
    ├─ 阶段1 检索大纲  关键字员 2–3 路竞标 → 主 agent 遴选 → 大纲员（含开源代码排查维度）
    ├─ 阶段2 建库      检索员并行：arXiv/S2/引文追踪下载 ≥60 篇 + 开源代码盘点；
    │                  无权限 → 待下载清单交用户
    ├─ 阶段3 阅读      遴选员 A/B/C 分档 → 阅读员分片 ≤15 篇 ×十字段总结（含各论文实验设置）
    ├─ 阶段4 idea 竞标 思路员 ×3 互不通气（七切入法挖缺口：假设突破/盲区适用范围/手动变
    │                  自动/纳入新信息/跨领域迁移/方法融合/新问题；四步链+查新+基座候选+实验方案）
    │                  → 主 agent 五条标准判定（创新性/影响力/可行性/基座契合/实验可判定）
    │                  → 方案员出研究方案（保留 2–3 个基座候选）→ 用户确认
    ├─ 阶段5 开发+复现 开发方案员 ×3 互不通气（base 终选/环境方案/实现路线/复现策略）
    │                  → 五条标准判定（契合成熟度/环境可重搭/成本风险/复现可行/资源核账）→ 用户确认
    │                  → 工程员：精读论文原理 → clone 开源基座搭环境（无开源按论文自实现）
    │                  → 复现 baseline 数字对齐（差距如实报告）→ 精读源码定位改动点 → 冻结 harness
    ├─ 阶段6 迭代实验  实验员⇄分析员轮次循环：一次一假设 → 实现与验证同步（单测/对拍先行）
    │                  → 冻结 harness 评测 → 保留/回退
    │                  （decisions.tsv）；主判据达标 → 盘点 A 档论文实验惯例（对比方法/指标/
    │                  平台/测试程序/验证方式）→ 3 实验方案竞标判定 → 补消融敏感性开销 → 实验总结冻结
    ├─ 阶段7 写作竞标  写作思路员 ×3（叙事主线/章节树/卖点排布/图表规划）→ 四条标准判定
    │                  → 写作方案 + 按章素材包
    ├─ 阶段8 写作      写手分章（方法→实验→相关工作→引言→结论→摘要）→ 统稿员合并
    │                  + check_paper_md.py 机械校验（writing-guide 从 4 篇顶刊方法论文提炼）
    ├─ 阶段9 画图      画图员每图一个（示意图 draw_figure 审计 / 数据图脚本可复跑）
    │                  + 视觉自检 2 轮 + 图评员多轮修复
    └─ 阶段10 评审闭环 ≥10 轮类型轮转评审（含方法正确性/实验公平性/数据真实性专项轮）
                       → 修复员（异于评审员）逐条处置 → 终审 → 论文终稿.md 交付

全程：research-<简称>/ 工作目录 + progress.md 进展日志 + decisions.tsv 决策日志
      + 每阶段门禁（产物落盘带元信息 + 脚本退出码 + 用户确认点）
      + T1/T2/T3 自主性分级（T3 越权动作必问）+ 实验数字全链溯源（06-实验/ 轮记录）
```

## 技能总表

### 一、主流程文档链（仓库根）

| 技能 | 职责 | 典型触发 | 上下游 |
|------|------|----------|--------|
| requirement-doc | 原始描述→规范需求文档（入口先 sharpen 锐化；复杂需求可先 arena 多候选；白话速览+术语首现行文解释+文末术语表；文风红线去 AI 味，禁「」/X 侧/口径等词，标题无括号） | "把这个想法整理成需求文档" | 上游 dev-flow/sharpen/arena；下游 tech-design-doc |
| tech-design-doc | 需求文档→可落地设计（强制 ≥2 套候选形态对比；产出任务拆分与依赖 DAG；「原有/目标」代码对比三段式+白话速览+术语表；解释融进行文，少用括号/冒号插入；文风红线去 AI 味，标题无括号，图表在首次引用后） | "根据需求文档生成技术设计" | 上游 requirement-doc；下游 tdd-implement |
| tdd-implement | 设计→TDD 代码实施 + 评审问题修复（偏差自主性三级；代码量六条硬约束；评审问题点名一个清一类——同类实例遍历全修；昂贵测试例外通道；任务级 worktree；DAG 并行） | "按设计文档开始开发""按评审文档改一改" | 上游 tech-design-doc / code-review-doc；下游 code-review-doc |
| code-review-doc | 三份文档为基准的合规性评审（含代码量六条硬约束；只评审不改代码；改动速览+涉及文件带职责+术语表；解释融进行文，少用括号/冒号插入；文风红线去 AI 味，问题标题用竖线分隔不带括号冒号） | "评审一下这次改动" | 上游 tdd-implement；下游 tdd-implement 阶段五 |
| review-fix-loop | 评审↔修复自动迭代程序（loop.py，可配 interrogate 对抗阶段与 techdoc 收尾） | `python3 loop.py` | 上游 code-review-doc/tdd-implement；下游 techdoc |
| techdoc | 通用/交付技术文档（只读代码不改代码；概念与交付以段落为主、操作指南步骤化、参考内容表格化；短文档可裁剪导语/总体图/术语表；按语义选图且主题中立；文风红线去 AI 味，check_techdoc.py 查占位符/图表引用/围栏/链接/路径行号/套话/中文格式+T10 直角引号/AI 味词/标题括号冒号/冒号括号密度，可用 mmdc 渲染 Mermaid；证据状态与敏感信息仍做语义核对） | "写一份最终技术文档" | 上游全流程 |

### 二、pstack 借用技能（`pstack/` 子文件夹，保留英文名与英文正文）

**引入方式**：`pstack/` 下的技能不会被 Claude Code 自动注册为斜杠技能（实测），由其他技能或主控**按路径调用**：`Read ~/.claude/skills/pstack/<名>/SKILL.md 并遵循`。

| 技能 | 职责 | 被谁调用 |
|------|------|----------|
| pstack/sharpen | prompt 深度化重写：更深而非更大（专家会做什么/最原始材料/方法工具/何为正确） | requirement-doc 入口、dev-flow S0 |
| pstack/architect | 编码前强制比较两套类型/签名/模块边界再择一 | tech-design-doc、perf-optimize |
| pstack/arena | N 候选并行→跨厂商裁判→选 base→融合落选者强项（候选与裁判来自 dev-flow/config.toml） | requirement-doc/tech-design-doc 按需、dev-flow S1/S2 |
| pstack/interrogate | 多模型对抗评审：每条 finding 必须附真实运行证据，只报不改 | review-fix-loop interrogate 阶段、code-review-doc 高风险建议 |
| pstack/swarm | 并行 fan-out→汇聚→单报告的通用原语（会话内 Agent 或外部 agents.py worker） | 需要并行覆盖/竞速/普查时 |
| pstack/how | "X 怎么工作"：只读子代理调研调用链与架构解释 | 需求/设计阶段调研 |
| pstack/why | "X 为什么这样"：从 git 史挖设计动机与约束（区分作者原话与推断） | tech-design-doc 现状基线 |
| pstack/benchmark-checklist | 性能数字七问核验（limiter/调优/极限/错误/复现/相关性/发生否） | perf-optimize、hill-climb |
| pstack/show-me-your-work | decisions.tsv 决策日志纪律（append-only，证据指针） | dev-flow、hill-climb、review-fix-loop |
| pstack/create-verification-skill | 为项目生成"像用户一样驱动应用"的验证技能（备用：项目无现成验证命令时用） | 按需 |
| pstack/correct | 把 agent 反复犯的错误固化成硬规则（架构>类型>lint>测试>文档） | "同样的问题又犯了"时 |

### 三、性能与主控（仓库根，中文）

| 技能 | 职责 | 典型触发 |
|------|------|----------|
| dev-flow | 一键全流程：任务配置 + flow.py 确定性执行器串联锐化→需求→设计（single 3 轮自评审 / arena 多候选）→TDD→评审迭代（默认 20 轮）→技术文档；任务级 worktree、progress 进展日志、decisions.tsv、心跳+看门狗、--resume/--stage | "全流程开发""一键从需求到交付""dev-flow" |
| perf-optimize | 单点性能问题：复现优先 + trace 定位 + 性能咒语（最便宜优先）+ 七问核验 | "修一下这个性能问题" |
| hill-climb | 持续指标优化：冻结 harness 证灵敏度 + 一次一改一测 + 保留或回退 + decision.tsv + 停止谓词 | "围绕这个指标持续优化" |

### 四、论文与写作类（仓库根，与开发流水线无关）

| 技能 | 职责 |
|------|------|
| paper-reader | 学术论文 PDF→中文总结（md+docx；九章正文+参考文献章逐条附原文 References 条目+附录；示例说明配流程图与数据排布图；2026-12-04 增：docx 剥离中英文字间空格、构建后自检图数/零尺寸图、文风红线去 AI 味与「」禁用） |
| pdf2ppt | 学术论文 PDF→总结汇报 PPT + 逐页旁白（统一长讲预算 28–40 页/10000–12500 字，约 50–60 分钟硬上限 13000，--video 为兼容参数；全片从原理讲明白"问题是什么/传统为何不行/本文为何行"；现状=1 页总览（按 xxx 原理分 N 类+分类图）+每类 1 页（原理展开→由原理推出不足，每页 ≥1 图）；方法 3–8 页=总体框架原理页（从原理设计角度讲为何优于传统+原文框架图）+每部分 1 页（有原理有图，可自绘/复用 paper-reader word 底稿图）；方法与总结页只写有依据的评论，推断标 inference 并给推导，不强制第一人称或拔高；每张图逐张校对（裁剪完整/内容正确/清晰度/图文一致，word 底稿用过的图也不例外）；零基础大众定位：概念白话解释、按数据图/方法图/表格/公式分类讲解并落到结论、示例总分衔接、术语原词直读（batch 不硬译"批"）；封面无汇报人/单位（三槽块构建时无条件移除，发表信息走副标题）、封面不配图（cover.png 嵌概述页）、结尾页模板机构 logo 无条件移除——check_ppt 身份门禁硬拦；方法页关键公式 crop_eq.py 按 bbox 高清裁剪（编号不进图）+旁白公式白话四步模板（整体关系→逐符号→输入输出→落回结论），原图 DPI 偏软档走 fetch_arxiv_figs.py arXiv 源码矢量兜底；论文小节→页覆盖矩阵 coverage.md 防静默跳内容；页面重要论断由 claims.json 绑定原文页与连续 quote（单位/比较对象/实验条件、推断与示例标注），审核 agent 对照原文核对；编写/审核 agent 分离迭代校验（三道门禁+全片拼图 contact_sheet+跨页检测：连续无图页/旁白骤降+逐图校对+内容级自检+逐页三维打分 rubric 仅辅助定位问题，不以总分抵消高级问题），迭代 5 轮上限超限升级用户裁决；各阶段产物落盘断点续跑（已有产物不重跑 paper-reader）；色词完整、旁白不念网址、禁 AI 腔黑话；审核按高/中/低分级（高级清零、中级修复或明确接受、低级记录），无可靠渲染器时如实披露） |
| pdf2video | 学术论文 PDF→B 站风格讲解视频 mp4（先调 pdf2ppt 出 PPT+旁白底稿（28–40 页/10000–12500 字统一长讲预算（硬上限 13000 字），--video 兼容），视频经适配（删概述页等）后 45–60 分钟硬上限 1 小时讲清优先；过审旁白=演讲稿底本——视频侧默认照用不重写，适配只做视频必需细微调整（删页/删句后衔接、匿名化措辞），内容性问题回 content.json 走 pdf2ppt 修复循环；视频版适配全片匿名——封面不出现"汇报人/单位"字样、结尾页去机构 logo、旁白不念网址不报单位；CosyVoice2 本地女声（**整页合成+每页固定 seed**，开场白第 0 页同音色）+数字读法归一化+多音字/英文术语正音表+terms.json 术语盘点+**check_pron whisper 读音回验闭环**（只改读法不动字幕，硬错清零）；**词级强制对齐**（torchaudio MMS_FA，textmap 映射回原文 token）驱动字幕/光标/放大三路时间——不靠字数比例估算；**audio_polish 语速均衡**（atempo 逐页拉回中位 ±12%）+**逐页响度对齐**（页页听感一致）；光标按"图N"ref 精确指图+分句粒度；长讲图段 4K 局部放大且放大区域=解说对象；纯人声无背景音乐（默认禁用可配置启用）；门禁含指图一致性（IoU）+**时间耦合**（光标/放大落在所讲分句窗内）+**音字同步**+**语速一致**+**响度音色一致**+**timeline_review.json 核对表全覆盖**+全片匿名扫描；审核 agent 两遍校对（先纯旁白逻辑自洽小白能懂、再音画字逐段对应且每个放大段必抽帧）+视觉评审（图文不重叠）+试听验收；时间轴重建后手工校准脚本化重放；多 agent 编排，模板固化 config） |
| proposalword2ppt | 项目申请书→答辩 PPT + 旁白稿 |
| grant-writing | 科研基金申请书全流程撰写（NSFC 2026 三大块适配：立项依据/研究内容/研究基础、正文 ≤30 页、摘要 400 字、研究属性、官方提纲标题不可改；文献门槛按类别：面上 ≥81 篇/青年 C 类 ≥40 篇 CCF A/B/C 或权威期刊、优先近 5 年、逐篇关键点总结＋背景数字核验＋kd.nsfc.cn 撞题核查；三案竞标五条标准选优定基准＋调研论证＋对应链 CSV 机器校验〔不足→科学问题→内容→路线→成果→承诺三分类〕；专职画图 framework/flow/gantt 三型＋灰度打印安全审计；成稿后先模拟函评〔2–3 个互不通气评审员按科学价值/创新性/社会影响/方案可行性四维 1–5 打分＋A/B/C 资助建议＋≥15 篇文献对标＋change-log 回评，任一维 <3 返工、全 C 升级用户〕再过 C01–C22 机械校验＋十条验证点＋双路校对〔四级严重度＋反查防误报〕＋去 AI 味第 3 路（2026-12-04 C21 扩词：一侧/X 侧/画像/通常在/自造编号，「」禁用；docx 剥离中英文字间空格、构建后自检图数）；交付 md＋docx＋独立 AI 使用声明〔2026 通告三条件：人工核实/如实声明/标识〕＋形式审查自查清单＋页数估算；00-状态.json 断点续跑，角色模型与类别阈值 config.toml 可配） |
| writereviewpaper | 综述论文全流程撰写（入口 pstack/sharpen 锐化；关键字 2–3 路并行提案主 agent 遴选；arXiv/S2/引文交叉追踪检索下载 ≥100 篇全文，无权限落待下载清单，逐条检索式落检索日志保可复现；多阅读代理分片总结八字段+按论文类型附加字段（基准/理论/综述）+矛盾/分歧显式记录汇总成争议清单；3 思路代理互不通气竞标综述视角（A 档契合入选+显式让渡、B 档压缩三字段分级喂料+分块提纲合并防爆上下文），五条标准判定；成文后题目竞标 3–4 案四条标准定名（2026-12 增）；写作方法总纲（12 条铁律+摘要三配方+方法段五模座+挑战三形态+意义五型+段落制度）内化于 stage-5，分章写作统稿两遍走（机械合并+带邻章上下文奇偶两轮语义精炼）；画图单代理 taxonomy/framework/pipeline/timeline/contrast/biblio 六型+重叠审计+设计三问（purpose/emphasis/concept）+嵌入后删规格注释防泄漏（2026-12 增）；成稿后 ≥10 轮类型轮转评审+独立修复迭代——引文存在性+支持性三层核验（引用句四分类裁定）、A 档未引用论文逐篇过堂、AI 写作失败模式黑名单扫描（含 AI 味文风词表：口径/一侧/自造编号/流程元语言泄漏）、标题与文风版式专项轮（标题名词短语化、一级 ≤7 章、展望结论分立、括号冒号预算、文献[n]句式占比 ≤10%，机械校验 F17–F31 兜底）、结构范式符合度轮（2026-12-04 增：摘要 ≤350 字逐句模板、引言硬约定〔首段宏观/缺口段点名编号/末段路线图〕、梳理思路+总框架图章、主体章章首挂钩四型、「未来与展望」编号条目式、结论 1–2 段收束三型——六篇中文核心综述逐句实测固化）、全文 ≤25000 字、每轮打分落盘成分数轨迹、回退即强制停检、评审-修复总迭代 20 轮熔断+早停合并；终稿 md+docx+bib 三格式（脚本构建+自检+BibTeX 导出+引用句-文献映射；构建器剥离 HTML 注释、补 wp:inline dist 属性保 Word/WPS 图渲染、参考文献条目段距，2026-12 修；2026-12-04 增：缺图/坏图构建即失败不静默跳过、docx 剥离中英文字间空格（英文词间与数字空格不动）、--check 加零尺寸图与空格残留检查、F22 词表扩入缺口/通常在与 X 侧/面② 正则）；各角色模型 config.toml 按角色配置（附分档降本建议）；全程落盘支持断点续跑） |
| autoresearch | 端到端科研小论文流水线（自包含：锐化四问、检索/校验/画图脚本自带；入口做研究命题锐化+实验资源约束确认；检索下载 ≥60 篇并盘点开源代码；阅读十字段总结（含各论文实验设置）；3 思路代理竞标 idea——七切入法（前提假设突破/盲区与适用范围/手动启发式变自动/纳入被忽略关键信息/跨领域迁移/方法融合/新问题挖掘）+原理层创新四步链+查新，五条标准判定；开发路线（base 终选/环境方案/实现路线）3 案竞标评审定优，先精读 base 论文原理再搭环境、复现 baseline 后精读源码定位改动点再编码（无开源按论文自实现）；迭代实验一次一假设/实现与验证同步/冻结 harness/数字可溯源，好结果后先学领域实验惯例再 3 实验方案竞标定夺后补数据；3 写作思路代理竞标叙事（六槽位含章间衔接与关键词方案），按 4 篇顶刊方法论文逐句提炼的写作范式（章节组织/章间衔接五装置/每段每句模板/关键词五步法）分章写作；画图含可复跑数据图；≥10 轮评审含方法正确性/实验公平性/数据真实性专项轮；全程并发 ≤5、断点续跑、素材齐备可从写作切入） |
| AICompilerDailyTracker | AI 编译器领域每日论文跟踪日报 |
| claude-skills-research | Claude Skills/Agent 技术主题学术调研报告 |
| book-to-skill | 书籍/文档→结构化 agent 技能 |
| format-replica-skill-gen | 从文档抽取排版范式生成格式复刻子技能 |

### 五、CEVA 评测报告类（仓库根，中文）

| 技能 | 职责 | 典型触发 |
|------|------|----------|
| ceva-single-dpu-perf | 单颗 SMPU（DPU）端侧推理评测对比报告：genesim 相位级仿真链路取 strategypp1 单器件泳道读数（解码 tok/s、TTFT、容量），厂商官方数据对照调研（默认 Jetson Orin Nano 8GB 与 Rockchip RK1828，只采一手来源），复制既有对比报告模板逐段改写成稿 docx；三仓以 base_dir 相对路径寻址不绑机器，站点路径以 paths.json 为准；数字台账逐数溯源、必改变量全篇同步、数据与证据索引在正文指定位置引用；check_report_docx.py 机械校验段首两全角空格、中英文间空格去除、「」与 AI 味黑名单、括号冒号密度、标题禁括号、图表先引后出、图片完整性（wp:inline dist 属性与关系断链）、旧值残留清零，未过校验不交付 | "评测一下某模型在单颗 SMPU 上的解码速度""换个模型再出一版端侧对比 docx" |
| ceva-perf-ana | CEVA 整机多粒度性能瓶颈分析报告：以《面向CEVA的模拟器性能瓶颈分析报告》docx 为底版，extract_template.py 解模板成带块标记底稿+逐块改动清单（必改项全文同步清单防漏改交叉引用），apply_to_docx.py 复制模板原位替换内容成稿（段落保格式、表格增删行、插图补 wp:inline dist 属性防 Word/WPS 不渲染、空两格走结构缩进继承）；三仓 flagos-pim-compiler/genesim/FlagTree 以 work_root 相对路径寻址，先做脚本存在性自检（泳道脚本在部分副本未入 git，缺失时搜其他副本报用户裁决不静默切换），sidecar 静态输入复用判定+长跑 setsid nohup+聚合交付检查收口；芯片调研默认 Jetson Orin Nano Super，公开数据条件不对齐不入对照表；附录 C 数据与证据索引逐数登记五类来源；check_report.py+check_docx.py 机械校验（黑名单/中英空格/占位符/括号冒号预算/图表先引后出/旧值残留/图片渲染与数量/段落吞行防护/章节表格数与底稿一致）清零交付 | "按模板出一份新的 CEVA 性能瓶颈分析报告""这轮扫描做完了更新模板报告""评测 XX 模型在 genesim 上的性能并出报告" |

## 基础设施

### dev-flow/flow.py —— 一键全流程执行器

读任务配置驱动全流程（S4 生成任务级配置调 review-fix-loop，不动其全局 config.toml）：

```bash
python3 dev-flow/flow.py -c tasks/xxx.toml --check   # 校验配置/仓库/角色（不调模型）
python3 dev-flow/flow.py -c tasks/xxx.toml           # 一键全流程（后台运行）
python3 dev-flow/flow.py -c tasks/xxx.toml --resume  # 断点续跑；--stage S5 可单独补跑
python3 dev-flow/flow.py status <需求标识> --watch   # 实时状态（监控 Agent 用）
```

配套：`watchdog.py`（心跳停滞/进程死亡/总时长超限 → 事故记录 + watchdog-report 含流程改进建议）、`prompts/`（各阶段提示词模板，任务配置可覆盖）、`tasks/example.toml`（任务配置样例，真实路径只写在 tasks/ 下被 gitignore 的任务文件里）。

### dev-flow/agents.py —— 外部模型调度器

统一入口调用外部厂商模型（复用 review-fix-loop 的引擎层：claude/kimi/codex 的登录、settings 切厂商、会话清理）：

```bash
python3 dev-flow/agents.py list                    # 列出角色
python3 dev-flow/agents.py run leader -p "…"       # 运行主决策
python3 dev-flow/agents.py run arena:glm --prompt-file p.md --workdir <任务worktree>
python3 dev-flow/agents.py check leader arena:deepseek   # 连通测试
```

角色写法：`leader` / `doc` / `code` / `arena:<name 或序号>` / `interrogate:<name 或序号>`。需要 Python 3.11+（`/usr/bin/python3.12`）。

### dev-flow/config.toml —— 角色模型配置

模板 `config.example.toml` 入 git；实配 `config.toml` 已 gitignore（密钥在各 `--settings` 文件的 env 里，不进仓库）。角色三类：

- `[leader]` 主决策：分配任务、比较需求/设计候选、裁决、评审把关；
- `[worker.doc]` / `[worker.code]` 弱干活：写文档、写代码；
- `[[panel.arena]]` / `[[panel.interrogate]]` 多候选面板：几个条目并行几路。

**换厂商**：把角色条目的 `settings` 改指向对应配置文件（如 `~/.claude/settings.json.glm` / `.deepseek`）即可；**增减 arena 候选**：增删一个 `[[panel.arena]]` 块；裁判固定用 `[leader]` 不单配。proxy 需要时复用 `review-fix-loop/config.toml` 的 `[proxy]`。

### 验证命令约定

项目仓库在 CLAUDE.md（或 docs/verification.md）维护分层验证命令（L0 快速门禁 / L1 模块回归 / L2 全量含 slow），requirement-doc 验收标准、tdd-implement 回归门、interrogate 复现命令、hill-climb 冻结 harness 均引用该处，不各自复制。项目无现成验证命令且需要"像用户一样驱动应用"的验证时，用 pstack/create-verification-skill 生成。

## 快速上手

- **一键全流程**：说"dev-flow：<你的原始需求描述>"，主对话生成 `tasks/<需求标识>.toml`（T3 内容确认一次）→ `flow.py --check` 校验 → 后台跑 `flow.py` → `flow.py status <标识> --watch` 监控汇报；断点续跑 `--resume`，补跑某阶段 `--stage S3`。
- **单阶段**：按各技能触发语点名技能。
- **评审-修复迭代**：配置 `review-fix-loop/config.toml` 后 `python3 loop.py --check` 验证、`python3 loop.py` 运行；对抗评审开关 `[loop].interrogate = true`（攻击者来自 dev-flow/config.toml）。

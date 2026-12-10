---
name: pdf2video
description: 当用户提供一篇学术论文 PDF，要求生成讲解视频（mp4）时使用本技能。触发场景包括"把这篇论文做成讲解视频""论文转视频""用pdf2video生成""论文解说视频""论文视频带旁白字幕"等。本技能先调用 pdf2ppt 技能按其统一长讲预算（28–40 页、旁白 10000–12500 字（硬上限 13000），约 50–60 分钟，--video 为兼容参数）生成论文总结 PPT 与旁白（已有产物则复用并校验），经视频版适配（删概述页去重复、全片匿名——封面连"汇报人/单位"字样都不出现、结尾页去机构 logo、旁白不念网址、色词完整不回退）后转成 B 站风格讲解视频（成片 45–60 分钟，硬上限 1 小时，讲清优先）：**opening.json 内容型冷开场 + 前三分钟真实词级时刻门禁**；CosyVoice2 本地女声解说（**整页合成+固定声音配置指纹**，seed 只保证复现；数字读法归一化＋**多音字逐处拼音/语境/人耳审核**＋英文术语正音与 whisper 内容回验，只改读法不动字幕）、**词级强制对齐**驱动字幕/光标/放大三路时间（音字同步不靠估算）、固定目标语速＋页/句双层检测与逐页响度对齐、开场白与正文同一音色、讲解光标按"图 N"编号精确指图（ref 驱动+分句级粒度）、长讲图段从 4K 底图局部放大（放大区域必须与解说对象一致）、纯人声无背景音乐（如需可在 config 启用）。生成后由独立审核 agent 两遍校对（第一遍只读旁白：逻辑自洽、小白能听懂；第二遍音画字逐段对应、每个放大段必抽帧）＋门禁（清晰度/音画字对应/**音字同步**/**指图一致性与时间耦合**/女声/**语速一致**/**响度音色一致**/无背景音/封面图文不重叠/全片匿名/**时间轴核对表全覆盖**）＋视觉评审，修复后重新生成，按验收条件分级处理直至可交付。只处理学术论文 PDF；只出 PPT 不出视频走 pdf2ppt，纯文字总结走 paper-reader。
---

# 论文 PDF 转讲解视频（pdf2video）

把一篇论文 PDF 变成一支 **B 站风格讲解视频 mp4**：封面吸睛、女声拟人化解说
（本地 CosyVoice2，数字与多音字读法正确）、字幕与声音和画面逐页对应、光标指哪讲哪
（说的图=指的图、放大的部分=解说的部分）、纯人声无背景音乐。画面主体是 pdf2ppt 的
论文总结 PPT——**先有讲清楚的 PPT 与旁白，再有视频**。

**目标只有一个：一个小白看完能懂**。时长服从讲清：目标 45–60 分钟，
**硬上限 60 分钟**；讲不满就缩短，绝不为凑时长注水，也绝不为压时长砍原理。
**生成不是终点**：出片后必须走迭代校对（阶段 6），门禁清零 + 审核 agent
两遍校对通过才算交付。

内容纪律与 pdf2ppt 一致：视频不新增任何数字或机制描述，全部来自 pdf2ppt 底稿
（其素材又是 paper-reader 的 summary md/docx——白话解释与示例推演的原始出处）。

## 多 agent 协同（编写与审核分离）

主对话（编排者）只做调度、跑脚本、核对门禁、迭代轮次管理；编写与审核是
**不同的 agent**（Agent 工具 general-purpose，审核 agent 不带编写者上下文）：

| 角色 | 职责 |
|---|---|
| 编排者（主对话） | 流程调度、跑脚本、汇总门禁、多轮迭代 |
| 底稿 agent | 调用 pdf2ppt（统一长讲预算）完成内容与旁白（其内部编排见 pdf2ppt SKILL） |
| 适配 agent | 按 adapt_notes.json 微调衔接/匿名；用 pron_review.py 逐处确认多音字拼音与语境，再写 pron.json |
| 封面/开场 agent | 写 cover.json + opening.json；关键数字回链底稿，用真实时间轴验收前三分钟 |
| 视频制作 agent | 素材渲染、时间轴核对（逐段指图与放大区域核对）、渲染合成、试听与正音 |
| 审核 agent（独立） | 两遍校对：先只读旁白评逻辑自洽，再对照 timeline/srt/抽帧做视频级评审；只报不改 |

三层校对串行（每层达到验收条件才进下一层）：
**① md/docx（paper-reader 门禁）→ ② PPT+旁白（pdf2ppt 证据门禁+三道成品门禁+分级审核）→
③ 视频（本技能门禁+两遍审核）**。

## 工作流程

七阶段：0 环境 → 1 底稿（pdf2ppt 统一长讲预算，三层校对的第②层）→ 2 视频版适配 →
3 素材（封面/底图/TTS）→ 4 时间轴 → 5 渲染合成 → 6 迭代校对（**按分级验收迭代**）。

### 阶段 0：环境与目录

- `PY=<skill目录>/.venv/bin/python`，`S=<skill目录>/scripts`；`.venv` 缺失按
  requirements.txt 用 uv 重建（ffmpeg 由 imageio-ffmpeg 自带；CosyVoice2 走独立
  venv，见 TTS 一节）。TTS 需外网的仅 edge-tts 兜底路径。
- 模板配置固化在 `config.example.toml`，长期调整复制为 `config.toml`
  （.gitignore 忽略）；单次微调传 `--config`。**背景音乐默认禁用**
  （`[bgm].enabled=false`，纯人声解说；确要轻音乐再打开）。
- 工作目录：PDF 所在目录建 `<PDF名>_video/`（结构同 pdf2ppt 版，另含
  content_video.json、adapt_notes.json、opening.json、pron_review.json、pron.json、
  audio/、audio_report.json、cover/、slides/、timeline.json、subtitles.srt、segments/、
  frames/、listen_review.json）。

### 阶段 1：底稿——pdf2ppt 统一长讲预算（先做好 PPT 与旁白，再做视频）

调用 pdf2ppt 技能产出 `<PDF名>_ppt/`（content.json + slide.pptx + 旁白），
**按其统一长讲预算**：28–40 页、旁白 10000–12500 字（硬上限 13000）（约 50–60 分钟；
`--video` 为兼容参数，预算与默认相同），构建与校验带不带 `--video` 均可
（build_ppt / check_ppt / check_narration）。
讲清优先的具体落点（审核时重点核）：

- **传统研究现状**：总览页按原理分 N 类；每类一页，原理要展开讲透（它怎么工作：
  输入→处理→输出，3–5 句），再由原理推出不足（先原理后不足、一一对应），
  不是一两句带过；
- **本文方法**：总体页把「传统方法卡在原理的哪一点 → 本文换掉哪一环 →
  为什么这一环能接住 → 优势量化在哪」从原理设计角度讲全；每部分一页有原理
  有图；前置名词用白话+类比讲清；
- **讲图必落结论**：按图的类型讲——数据图讲轴/图例/比较/趋势，方法图讲目的/输入/
  流程/输出，表格讲行列/比较/差异，公式走白话模板；都要回答「这张图说明了什么」；
- **术语原词直读**：没有通行中文译名、或译名比原词更难懂的术语（batch、
  softmax、token、loss 这类），页面与旁白直接用英文原词（可写「中文（原词）」），
  **禁止硬造「批」这类单字生硬译名**；有通行译名的（注意力机制）用中文。

**pdf2ppt 的阶段 6 必须跑完**（证据门禁 + 三道成品门禁错误清零 + 高级问题清零 +
中低级问题按规范处理 + 逐图校对）——底稿没讲清楚，视频一定讲不清楚，这是硬前置。
已有产物则复用：核验 claims.json/content.json/pptx/旁白齐全，重跑 `check_claims.py`、
`check_narration.py`（带 `--claims` 与 `--content`）和 `check_ppt.py` 确认按现行门禁通过；
旧版无 claims 的产物先补证据链，20–24 页/9000 字以下的产物按现行长讲预算扩写补齐后再进视频。

**旁白即演讲稿底本**：过了阶段 6 的 pdf2ppt 旁白已经证据门禁 + 三道成品门禁 + 审核 agent 逐页
校对——PPT 讲得清楚，旁白就是对的。视频侧默认**照用这份旁白当演讲稿**，不在
视频层重写或回炉润色；只做视频必需的细微调整（阶段 2：删概述页/删网址句后的
衔接、匿名化措辞）。发现内容性问题（逻辑不自洽、听不懂、图说错了）不在适配层
修——回 content.json 走 pdf2ppt 的修复循环重新过审，再进视频。

旁白与讲解素材优先搬运 paper-reader 的 `<题目>_summary.md`（或同内容 docx）里的
白话解释、示例推演与不足分析——那是最接近小白话术的底稿，不要凭空另写。

### 阶段 2：视频版内容适配（不动 pdf2ppt 产物）

```bash
$PY $S/adapt_content.py --content <PDF名>_ppt/content.json --out <工作目录>
```

机械适配：**删除「一.论文概述」页**（与视频封面卡内容重复，其旁白要点并入
封面开场白与下一页开场）、**全片匿名**（封面 presenter/date/org 清空并置
`no_identity` 标志——封面连「汇报人：」「单位：」标签都不画，结尾页机构 logo
一并移除）、旁白删除含网址/DOI 的句子（网址只放页面）。产物 content_video.json +
adapt_notes.json；`--check` 残留校验零通过（网址/汇报人/身份字样/色词省略）。

**适配 agent** 按 adapt_notes.json 做视频版细微调整——底稿旁白已过 pdf2ppt
审核（演讲稿底本），**只调视频必需的，不重写、不润色**：删页/删句后衔接补顺
（上下文要通）、匿名化措辞（不提单位与作者归属——讲他人工作时说「有研究者
提出」而不是「某大学的研究」）。**调整不得引入色词省略与身份字样，说人话底线
不回退**（「橙色区域是X」不能改回「橙是X」）。改完重跑 `adapt_content.py --check`。

**唯一的结构化改写例外是开场与前三分钟**：可以重排底稿已有事实、缩短封面页自我介绍与
背景铺垫，但不得新增数字/机制，也不能为了钩子把「吞吐」写成「速度」。其余正文仍不重写。

**B 站冷开场与前三分钟（硬门）**：封面/开场 agent 写 `<工作目录>/opening.json`。
冷开场 60–190 字、音频 ≤45 秒，第一句直接给具体冲突/痛点/有范围的结果；禁止以
「大家好／今天用几分钟／今天读一篇论文」开头，会议等级、完整英文题目不占前 12 秒。
不是把原来的长概述照搬到封面：0–12 秒 hook，45 秒内问题，90 秒内在**正文页**
展开核心答案，150 秒内给证据，180 秒内给路线图。每拍 `quote` 必须逐字来自对应页旁白，
最终由真实词级时间戳核算出现时刻，不接受只写一份计划表。

```json
{"narration": "60–190 字的内容型冷开场",
 "claims": [{"quote": "开场里的完整结论句", "source_page": 1,
             "source_excerpt": "底稿中逐字相同的证据", "scope": "比较对象/场景"}],
 "beats": [{"name": "hook", "page": 0, "quote": "钩子原句片段", "by": 12},
           {"name": "problem", "page": 0, "quote": "痛点原句片段", "by": 45},
           {"name": "answer", "page": 1, "quote": "核心方法原句片段", "by": 90},
           {"name": "evidence", "page": 1, "quote": "证据原句片段", "by": 150},
           {"name": "roadmap", "page": 2, "quote": "路线原句片段", "by": 180}]}
```

所有开场数字都要有 claims 证据；数字结论的 `scope` 必须写进 quote。封面含数字时，
`cover.json` 另写 `claim_quote`，逐字引用一条已核证的 claims.quote；吞吐提升不能写「快」。
检查：`$PY $S/opening_review.py --content content_video.json --work <工作目录>`；
时间轴后加 `--final`。

**多音字先审后合成（硬门）**：不能用「行→航」全局替换，也不能只存替换而不写拼音。
运行 `$PY $S/pron_review.py --content content_video.json --work <工作目录>` 生成
`pron_review.json`，**逐处**按上下文填写：`pinyin`（如 `háng` 或 `hang2`）、
`action=keep/replace`、`reason`；replace 另填含原字的连续 `match` 与 `spoken`。
例如 DRAM 的「按行存放」填 háng、replace、「按航存放」；「串行执行」填 xíng、keep。
「逐行执行」更要逐字区分：逐行（háng）执行（xíng）。
然后 `--check --write-table` 合并进 pron.json。TTS 会拦截漏审、错拼音、表未同步。
合成后按页人耳确认并置 `verified=true`；`--final` 和 check_video 要求全部确认，
**Whisper 只能回验内容，不能证明 háng/xíng 声调正确**。

**视频版 deck 单独构建**（复用 pdf2ppt 脚本与 venv：`PY2=<pdf2ppt技能目录>/.venv/bin/python`，
`S2=<pdf2ppt技能目录>/scripts`；绝不复用完整版 pptx——页数不同会错位一页）：

```bash
cd <PDF名>_ppt   # cwd 必须在 ppt 工作目录，否则 figs/ 相对路径解析失败
$PY2 $S2/build_ppt.py --content ../<工作目录>/content_video.json --video \
        --out ../<工作目录>/slide_video.pptx --narration-out ../<工作目录>/旁白_video.md
$PY2 $S2/check_ppt.py <工作目录>/slide_video.pptx --content <工作目录>/content_video.json --video
```

版面门禁仍要清零：**图/表与文字不重叠、同一张图内部元素也不重叠不截断**——
check_ppt + 逐页看 preview，有问题回 content.json/content_video.json 修，迭代到
清零再进素材阶段。

### 阶段 3：素材

1. **封面文案（封面 agent）**：读 content_video.json 的题目/总结页与按需强调的关键词，
   写 `cover.json`：`main_title`（≤16 字带钩子：疑问/反差/有范围的收益数字）、
   数字封面必须填 `claim_quote` 回链 opening.json；`highlight`（要高亮的子串）、
   `sub_title`（英文原题）、`tags`（2–3 个）、
   `source`（会议/期刊+年份，**不写汇报人与单位**）。立即生成封面（时间轴依赖它）：
   `$PY $S/make_cover.py --content content_video.json --out <工作目录> --extract <PDF名>_ppt --minutes <预计分钟数>`。
2. **底图与槽位**：`$PY $S/render_slides.py --pptx slide_video.pptx --out <工作目录> --content content_video.json`
   ——4K 底图 + slots.json（标题/正文/图槽/总结区域几何 + 每张图的 ref/brief/axes
   元数据，指图一致性的依据）。
3. **解说 TTS（含正音与对齐）**：`$PY $S/tts_narration.py --content content_video.json --out <工作目录>`
   ——逐页合成女声（CosyVoice **整页一次合成 + 固定声音配置指纹**：句间停顿交给模型；
   开场白作为第 0 页进同一批次）。`voice_profile` 记录后端、说话人、模型、参考音路径与
   SHA256；全片不一致即报错。**固定 seed 只保证复现，不保证音色/语速天然稳定**。
   `--only` 定向重合成禁止自动退回 edge；CosyVoice 失败就修好原后端，不能混入另一声音。
   先用 `--only 0,1` 做开场+正文试音，确认参考音与目标语速后再跑全片。
   读法归一化两层，**只改喂给 TTS 的读法文本，字幕与旁白原文不变**：
   - **数字读法**（num_norm.py）：342→三百四十二、40%→百分之四十、2.81×→二点八一倍，
     映射存 tts.json 溯源；
   - **正音表**（pron_norm.py + `<工作目录>/pron.json`）：多音字按语境正音
     （「按行(háng)切分」不能念成 xíng 切）、英文术语读音校正（softmax 等读不准的
     用近似汉字拼出目标读法）。**汉字等重拼读会丢英文重音/弱读（等字数、每字带调，
     听感成逐字拼读）——拼读类条目（尤其 ≥4 字的）必须先做 A/B 候选样本人耳定稿**：
     候选至少含 ①原词直读 ②平铺拼读 ③**间隔号分组**（如「搜夫特·麦克斯」，间隔号
     让 TTS 按词组处理产生重音分组，实测普遍最优）④微调选字，用 cosyvoice_backend
     同 seed 逐个生成短句样本（存 `pron_ab/`），人耳选定后才进 pron.json；
     whisper 回验只能验「读法在场」，验不了「像不像/自然不自然」，人耳是唯一裁判；
   - **术语盘点（主动）**：合成完打印英文术语清单并写 `terms.json`（每词出现页、
     是否已有正音条目）——制作 agent **逐词定读法**（读得准的标 ok 跳过，读不准的
     补 pron.json），不再等人耳发现；
   - **词级强制对齐（自动）**：合成完自动跑 `align_words.py`（CosyVoice venv +
     torchaudio MMS_FA）对每页 wav 对出**真实**词级时间戳并映射回原文——
     字幕、光标、放大三路时间的唯一基准，**不靠字数比例估算**（旧版估算正是
     音字不同步的根因）。对齐失败页会被 check_video 音字同步门禁硬拦。
4. **音频后处理与声音验收**：`$PY $S/audio_polish.py --work <工作目录>`
   ——先锁定本片目标语速（`quality.rate_target_chars_per_sec >0` 用试听定稿值；0 则把
   首次实测中位写入 tts.json 锁定）。页级去停顿语速偏差 >4.5% 用 atempo 拉回，超过
   ±8% 不硬拉：按输出建议在 `[voice.cosy].page_speed` 设置该页绝对 speed 后重合成。
   `audio_report.json` 另报**逐句**速度：±25% 警告必须试听，±35% 硬错；不能只看页均值。
   响度仍逐页对齐。处理完**必须重跑 build_timeline**。
   最终读音回验在后处理后跑：`<CosyVoice>/.venv/bin/python $S/check_pron.py --work <工作目录>`。
   Whisper 只验内容/术语/数字读法在场，**验不了多音字声调与自然度**。ASR 误报须在
   `pron_overrides.json` 写 `verdict=ok + human_confirmed=true + 具体 note`，否则不放行。
   再跑 `$PY $S/make_voice_samples.py --work <工作目录>`，自动覆盖开场/数字/术语/
   多音字/最快句/最慢句/音色离群页。人耳在 `listen_review.json` 逐项签收，填
   `human_confirmed=true`、`voice_consistency=pass`、`rate_consistency=pass`；样本与
   每页源音频都带 SHA256，任何一页变了必须重听。多音字还要在 pron_review.json 全部 verified=true。
5. **背景音乐**：默认禁用（无 BGM）。确需启用：config `[bgm].enabled=true` 后
   `$PY $S/make_bgm.py --out <工作目录>/bgm/bgm.wav`（固定配方，每次同一首；
   path 可换自备音乐）。

### 阶段 4：时间轴（视频制作 agent 核对）

`$PY $S/build_timeline.py --content content_video.json --work <工作目录> --ppt-work <PDF名>_ppt`
随后跑 `$PY $S/opening_review.py --content content_video.json --work <工作目录> --final`，
把五节拍的真实出现时刻写入 opening_check.json；晚了就前移/压缩对应旁白并重合成，不改报告。

自动完成：字幕按标点+jieba 词元切行（≤18 字）并用**对齐出的真实词级时间戳**
对齐（不再按字数比例估算）；旁白按句聚成讲解段、**分句级**细分光标目标；
**指图用「图 N」编号精确匹配 figure.ref**，匹配不上退回 brief/axes 词面、
位置词兜底；光标落点解析"左上/右下"等位置词映射图内九宫格；长讲图段
（≥4s 且框能完整包含图区、不与其他区域相交）排局部放大；光标到位帧与放大段
带绑定信息（分句窗/段号），供 check_video 时间耦合门禁校验。
**视频制作 agent 逐段核对 timeline，核对必须有产物**：说的图=指的图
（segments[].fig 与旁白文本）、**放大画面=解说对象**（旁白讲的是图里哪个子区域，
放大框就对准那个子区域——自动框只保证整图，讲到局部时手工把 zooms[].box 调到
该局部）、光标终点是否落在真正描述的地方、不该放大的删 zooms。核对结论写
`timeline_review.json`（每页 segments/zooms 逐条 ok/fixed，契约见
`references/timeline-spec.md`）——check_video 校验覆盖率 100%，没有核对表不放行。
**时间轴重建后手工校准必须脚本化重放**（重放脚本先断言基线值再改，段边界
漂移会报错而不是静默丢校准；重放后受影响页 --render-only 重渲染）。

### 阶段 5：渲染合成

```bash
$PY $S/render_video.py --work <工作目录> --content content_video.json
```

封面卡图默认取论文首页截图并**裁到题目区**（不出现作者与单位行；cover.json 的
`card_crop` 可调）。渲染时长与视频等比例：60 分钟视频约 10 万帧、数小时，后台跑。
调动画 `--render-only --only <idx>`；调音量/字幕 `--assemble-only`。

### 阶段 6：迭代校对（按分级验收处理）

门禁错误必须清零；其他问题沿用 pdf2ppt 的分级原则：高级问题清零，中级问题修复或明确接受，
低级问题记录，不为装饰性清零反复震荡。

`$PY $S/check_video.py --work <工作目录> --content content_video.json --frames-out <工作目录>/frames`

门禁（**错误必须清零**，警告逐条确认）：

| 验证标准 | 门禁 |
|---|---|
| 1. 视频清晰 | 1080p/帧率/时长探针 + 抽帧拉普拉斯方差 ≥60 |
| 2. 旁白文字、声音、画面对应 | 字幕逐页还原旁白；抽帧与底图比对页序；字幕时间全落在对应页音频窗口 |
| 3. 解说女声、清楚、读音正确 | 全页 voice_profile 相同；响度达标无削波；check_pron 清零且人工放行已确认；多音字逐处 verified；七类试听样本哈希与签收有效 |
| 4. 纯人声无背景音（默认） | 配置禁用时：最响间隙近数字底噪（≤-45dB，无音乐能量）；启用时验闪避电平 |
| 5. 封面图文不重叠且钩子属实 | 包围盒不相交；数字封面 claim_quote 回链证据；吞吐不得写成速度 |
| 6. **指图一致性＋时间耦合** | 说图 N 的段：高亮框/放大框与图 N 的 bbox IoU ≥0.45；**光标到位/放大窗口落在所讲分句/段的时间窗内**（说的图≠指的图、指的时间不对都报错） |
| 7. **全片匿名** | 字幕/页面文本/封面文案扫描：汇报人、单位、机构名（中科院/ISCAS/××大学…）零残留 |
| 8. **音字同步** | 词级时间戳为真实对齐产物（aligner=mms_fa/edge-wb，估算即错）；字幕行时间与词级时间戳重算一致（±0.15s）；成片字幕窗口内有语音能量 |
| 9. **语速一致** | 页级去停顿语速对锁定目标偏差 ≤8%；单句 ±25% 警告须试听、±35% 报错，缺语速数据不得跳过 |
| 10. **响度/音色/语调一致** | 响度极差 ≤3.5dB；MFCC 离群须重录或人工放行；F0 离群报错；voice/rate_consistency 人耳通过 |
| 11. **时间轴核对表** | timeline_review.json 覆盖全部 segments 与 zooms——逐段核对无产物不放行 |
| 12. **冷开场与前三分钟** | opening.json 证据/范围完整；五节拍用真实词级时间戳定位，12/45/90/150/180 秒截止全部满足 |

外加：字幕无网址残留、动画生效抽帧、字幕可读性探针。

**审核 agent 两遍校对**（独立上下文，顺序不可换——先内容后画面）：

- **第一遍·只读旁白**（不看任何画面）：把旁白稿当广播稿通读——逻辑自洽吗
  （前后口径一致、承接自然、原理→不足→方法→实验链条闭合）？小白只听声音能
  听懂吗（术语首现有白话、概念不跳步、句子完整）？开头是否直接给冲突而非问候/会议信息，
  前三分钟是否完成问题→答案→证据→路线？术语用法统一吗（同一概念全程一个叫法，
  原词直读的不中英混着叫）？听不懂的段落标出来回底稿改；
- **第二遍·对照画面**：Read 抽帧 → 视觉模型评审（封面/开场卡/讲图页，
  逐项问文字截断、**图/表与文字是否重叠**、光标是否停在所讲对象上、每帧有没有
  机构 logo/页眉页脚等身份残留）；**每个放大段必查**（起始帧+中点帧：放大内容
  是否正是旁白正在讲的子区域，不再抽样）；字幕句与所在页画面是否同页同图；
  听感无法机器判定，交人工试听（voice_sample + 成片抽查，含最快/最慢页各一段）。

修复入口（改完重跑对应阶段，绝不手改 mp4）：

- 旁白听不懂/逻辑不顺/术语混乱 → 内容性问题回 content.json 走 pdf2ppt 修复
  循环重过审（衔接类小问题可只调 content_video.json）→ tts → build_timeline；
- 字幕/断词/对应 → content_video.json 旁白 → tts（--only）→ build_timeline；
- 音字同步报错（估算时间戳/时间轴与 tts 不同步）→ 先跑 align_words 确认对齐
  产物，再重建 build_timeline；改过音频没重建时间轴是最常见原因；
- 指错图/光标落点不准/放大区域≠解说对象 → 手改 timeline.json segments[].fig
  或 zooms[].box → render --render-only，并在 timeline_review.json 记 fixed；
- 数字/术语读错 → num_norm / pron.json；多音字读错 → 先改 pron_review.json 的
  拼音/语境决策并 --write-table，再 tts --only；最终重新 ASR+人耳，verified 才能置真；
- 语速不均衡（门禁 9）→ audio_polish；超 atempo 上限按建议配置 page_speed 后重合成；
  句级突变可拆长短句或重录该页；最后必须重建时间轴并渲染受影响页；
- 响度极差超限（门禁 10）→ audio_polish 响度对齐 → --assemble-only 重混；
- 音色/语调离群 → 保持 voice_profile，使用 page_seed 出候选并人耳 A/B；禁止换后端糊过去；
- 开场五节拍超时/证据缺失 → 改 opening.json 与对应页旁白，重合成受影响页、重建时间轴，
  再跑 opening_review --final；不得手改 opening_check.json；
- 音量不平衡 → config [mix] → assemble-only；
- 清晰度 → 确认 4K 底图、crf ≤18；图模糊回 pdf2ppt 换图；
- 身份字样残留 → 封面/页面/旁白对应层清除 → 重跑 adapt --check 与对应渲染；
- 封面 → 改 cover.json → make_cover；声音不自然 → config cosy 换 prompt_wav
  （真人录音克隆源）或换后端。

**内容级自检**（审核 agent，逐条）：旁白说的图=指的图（逐段）；放大区域=解说
对象；每张图的解说落到结论；光标停在真正描述的地方；旁白说人话（无「橙是X」式
省略、句子完整）；数字与专有名词读音正确；解说词与画面节奏匹配；封面文案概括
论文亮点。全过 + 门禁清零才交付。

## 交付物

1. `<论文题目>-video.mp4`：1080p 成片（封面开场 + PPT 讲解 + 女声解说 + 字幕，
   纯人声无背景音乐）；
2. `<论文题目>-字幕.srt`：软字幕；`<论文题目>-cover.png`：封面；
3. `voice_sample*.wav`：人耳试听样本；内部审核链保留 opening.json/opening_check.json、
   pron_review.json、audio_report.json、listen_review.json，不能只交一个“门禁通过”结论；
4. 对话里给出：视频大纲（页/时长/放大段）+ 渲染说明（声音配置、锁定目标语速、数字读法
   归一化条数、多音字审核数、封面/开场证据、迭代轮次、人工试听结论）+ 遗留问题；
   另给 B 站标题、简介与按成片真实时间计算的章节列表，不再只给 mp4。

## 检查点清单

- [ ] 三层校对串行完成：paper-reader 门禁 → pdf2ppt 门禁+审核 → 本技能门禁+两遍审核
- [ ] 底稿按统一长讲预算（28–40 页/10000–12500 字，硬上限 13000），门禁错误清零，问题按分级规范处理
- [ ] 多 agent 执行：封面/视频制作/审核为不同 agent，迭代 ≥1 轮
- [ ] 视频版适配完成：概述页已删、no_identity 已置、旁白无网址句、--check 零残留
      （含身份字样与色词省略）；除开场/前三分钟可重排已有事实外，正文未重写底稿
- [ ] 视频版 deck 从 content_video.json 单独构建，check_ppt --video 版面门禁清零
      （图文不重叠、图内元素不重叠）
- [ ] opening.json 冷开场无通用问候、数字/机制有 claims 证据；opening_review --final
      五节拍真实时刻全过；cover.json 数字有 claim_quote，封面重叠检测通过、无作者单位
- [ ] pron_review.json 覆盖全部候选多音字：逐处有拼音/语境/keep 或 replace 决策；
      pron.json 同步；合成后逐处 verified=true，未拿 Whisper 当声调裁判
- [ ] TTS 全页成功（开场第 0 页同批）；全片 voice_profile 相同，定向重合成未换后端；
      数字归一化与 terms.json 逐词定读法完成；check_pron 硬错清零，人工放行均已确认
- [ ] **词级强制对齐完成**：tts.json 每页 words 为 mms_fa/edge-wb 真实时间戳
      （align_words 自动跑，失败页为零）
- [ ] **audio_polish 已跑**：目标语速已锁定，页级 ±8% 内；句级 ±35% 硬错清零、
      ±25% 警告已试听；逐页响度对齐；跑过后时间轴已重建
- [ ] make_voice_samples 七类覆盖齐全；listen_review.json 人工确认、文件哈希、
      voice_consistency/rate_consistency 全过，未用旧音频签收新音频
- [ ] timeline 过目且**核对表齐全**：timeline_review.json 覆盖全部 segments/zooms，
      逐段「说的图=指的图」「放大区域=解说对象」；光标终点核对；时间轴重建后
      手工校准已脚本化重放
- [ ] check_video 门禁（含开场、读音、音字同步、指图一致性、页/句语速、响度音色语调、
      全片匿名、无背景音、核对表覆盖）+ 动画抽检全部通过，错误清零
- [ ] 审核 agent 两遍校对通过：第一遍纯旁白自洽可懂；第二遍音画字对应、每个放大段
      必抽帧、无图文重叠/无身份残留；人工试听通过（含最快/最慢页）
- [ ] 交付三件命名正确；B 站标题/简介/真实章节齐全；迭代轮次与遗留问题写进交付说明

## 硬性规则

1. 内容严格来自 pdf2ppt 底稿（其素材来自 paper-reader summary），视频不新增
   数字或机制描述。
2. 主播音用模板配置（默认本地 CosyVoice2 女声）；数字走 num_norm，英文术语走
   terms.json + pron.json A/B；多音字必须经 pron_review.json 逐处拼音/语境审核并
   人耳 verified。ASR 只验内容、不验声调，人工放行必须 human_confirmed=true；
   所有替换可溯源，硬错清零才进下一阶段。
3. **字幕、光标、放大三路时间必须由真实词级强制对齐驱动**（align_words 产物，
   禁止字数比例估算）；**解说词不念网址**；旁白说人话（完整句子，禁电报式省略
   ——「橙色区域是注意力层」不是「橙是注意力层」）；术语原词直读，不硬造「批」
   式译名。
4. **指图一致性硬规则**：旁白说的图与画面指的图必须一致，**且时间耦合**（光标
   到位/放大窗口落在所讲分句的时间窗内）——ref 驱动 + IoU/时间耦合双重门禁 +
   审核 agent 逐段核对（timeline_review.json 强制产物）；**放大区域必须正是旁白
   解说的对象**（讲到子区域就放大子区域），这是多次强调的重点。
5. **全片听感一致**：目标语速锁定，页级偏差 ≤8%，句级离群单独检查；逐页响度极差
   ≤3.5dB；voice_profile 全片一致，seed 只用于复现/候选，不当稳定性的证明；
   音色、语调、最快/最慢句经人耳签收，门禁不过不交付。
   **B 站前三分钟硬门**：opening.json 五节拍与证据齐全，真实时刻满足
   12/45/90/150/180 秒截止；不允许通用问候后接长概述。
6. **全片匿名**：任何页面、字幕、封面、抽帧不得出现汇报人/单位/机构身份字样
   （含封面空标签、结尾页 logo、图的页眉页脚水印）；adapt --check 与 check_video
   双重拦截。
7. **纯人声无背景音乐**（默认配置；启用需显式配置并过闪避门禁）。
8. **迭代校对必做**：门禁 + 两遍审核（先纯旁白自洽、再音画字对应）+ 人耳试听
   全过才交付；修复只走「改 content_video.json / opening.json / cover.json /
   pron_review.json / pron.json / timeline.json / config → 重跑脚本」；重合成后必须
   重新对齐，atempo 后等比更新时间戳；两者都重跑 ASR/试听与 build_timeline，旧签收不得复用。
9. 不修改 pdf2ppt 的产物与其 extract/；`<PDF名>_video/` 是唯一输出目录；
   视频版适配产物是 content_video.json，不回写 content.json。

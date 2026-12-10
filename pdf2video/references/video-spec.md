# 视频规格（渲染与音频链行为契约）

画面 1080p/30fps，底图 4K 超采样（`render_slides.py --base-scale 2.0`）；
libx264 crf 18。改这些默认值走 config `[video]`。

## 画面层（render_video.py 逐帧渲染）

| 元素 | 行为 | 参数 |
|---|---|---|
| 讲解光标 | 段切换时 0.45–1.0s 缓动滑到新区域中心，到位白圈脉冲（0.38s），页尾 0.35s 淡出；区域不变不移动 | 光标 56px 程序生成箭头 |
| 高亮框 | 当前讲解区域外扩 12px 描圆角黄框（#FFD54A，5px）+ 软填充，亮度脉动 0.62±0.30 | 讲解段存在时叠加 |
| 聚焦压暗 | 区域外整帧 ×0.84，30px 软边过渡；放大时不再叠加 | 与高亮同开 |
| 局部放大 | 从 4K 底图裁 16:9 放大框推近（0.55s 缓入）→ 保持 → 缓出；框=图区外扩 16% 取 16:9 居中、不出画布（保证图内边缘的标题标签不被裁）；放大期间光标/高亮淡出 | zooms[].box |
| 封面开场 | 开场卡整段 Ken Burns 缓推 3.5% | ken_burns |
| 页间过渡 | 黑场淡入淡出各 0.5s（旁白在 lead_in 之后，不受影响） | fade |

动画只画在「讲解段时间窗」内：窗 = segment t 外扩 0.15/0.45s。窗口之外
画面保持纯底图，因此 check_video 的「动画生效抽检」能检出光标没画上的页。

## 音频链（assemble）

**默认纯人声（无背景音乐）**：

```
逐页 wav/mp3 + 页级 gain_db --adelay(页起始+lead_in)--> amix(相加) --> aresample 44.1k 立体声
    --> volume(narration_gain_db) --> alimiter(0.95) --> aac 192k
```

config `[bgm].enabled=true` 时才铺乐（循环铺满 + 跟人声闪避）：

```
                                                  ├────────────┐
bgm 循环铺满 --> volume(gain_db) --> afade in 0.9s --> sidechaincompress(threshold .02,
                                                    ratio 6, attack 25ms, release 450ms)
                                                    --> volume(duck_db) --> afade out 1.5s
最终 amix --> alimiter(0.95) --> aac 192k
```

设计电平（check_video 按此核）：人声窗口 mean −20±8dB；**禁用 BGM 时最响间隙
≤−45dB（无音乐能量）**；启用时纯音乐间隙比人声低 ≥10dB、片头可闻（>−55dB）；
max ≤ −0.5dB 无削波。

## 字幕

- 切行：句读优先（。！？；），超长按逗号顿号补刀；硬切保留词间空格，中文词、
  英文术语组、破折号与算式不拆，上限 18 字/行；句尾 ≤4 个有效字的短尾可并回同一句
  上一行（最多放宽 3 字）；收尾标点悬挂上一行，不能出现在下一行行首或吞掉句界；
- 行间停顿 ≤1.5 秒时上一行保持到下一行开始，更长停顿在词尾后多留 0.3 秒；
  这只延长字幕显示，讲解段/光标/放大仍用未延长的真实发音时间；
- 显示文本剥行尾标点（广播字幕惯例），行内标点保留；行内原文仍含标点，
  讲解段按句末标点分组不受影响；
- 对齐：CosyVoice 用 MMS_FA 强制对齐，edge 用 WordBoundary；两者都映射回原文 token。
  缺真实词级时间戳或对不上即门禁错误，不再允许按字数比例冒充对齐；
- 烧录：**生成 .ass 交给 libass**（PlayRes 1080；实测 force_style 会丢
  BorderStyle，故不走 srt+force_style）。白字 + 0.24×字号 深描边 + 柔影，
  浅色总结条上"白芯黑边"仍清晰（已过可读性探针与视觉评审）；
- 字号/边距换算：`ass_size = config.size × 1080/288`、`margin_v × 1.5`；
  改字体/字号/颜色只动 config `[subtitle]`。

## 背景音乐配方（make_bgm.py，确定性；默认禁用）

**默认不铺背景音乐**（config `[bgm].enabled=false`，用户定稿：纯人声解说）。
确需启用时：C 大调 I–V–vi–IV 进行（收尾 Cmaj9 回环无缝）：软垫和弦（基频+2 个
低幅泛音，双声部 ±0.15% 失谐分左右）+ C2 低音 + 五声音阶稀疏拨音（55% 概率/2 拍）。
bpm 72、每和弦 8 拍、峰值 0.5。**同 seed 同输出**——全库系列视频共用同一首。

## TTS 后端（voice backend）

- 默认 **CosyVoice2 本地**（独立 venv：`~/models/CosyVoice/.venv`，模型
  `~/models/CosyVoice2-0.5B`）：整批走 `--job` 子进程，一次装载、整页合成；
  MMS_FA 强制对齐提供真实词级/句级时间，不做句内字数估算；
- 兜底 **edge-tts**（联网、快，WordBoundary）；只有全片统一重合成才可换后端。
  `--only` 定向修复时 CosyVoice 缺失/失败直接报错，禁止单页退回 edge 混音；
- 开场与正文都在 tts_narration 中作为第 0..N 页合成，build_timeline 不另起声音；
- `voice_profile` 记录后端/mode/speaker/模型/参考音绝对路径与 SHA256，逐页必须一致；
  固定 seed 只保证可复现。`page_speed` 用于定向校准速度，`page_seed` 用于语调/音色
  离群页候选；改动后都必须重新对齐、试听与验收；
- **数字读法归一化**（num_norm.py，两个后端共用）：342→三百四十二、40%→百分之四十、
  2.81×→二点八一倍、2024年→二零二四、3×128→三乘一百二十八、千分位剥逗号、
  引用标记 [N] 不念；映射存 tts.json num_map 供溯源；
- **正音表**（pron_norm.py + `<工作目录>/pron.json`，两个后端共用）：英文术语与
  确认后的多音字替换只改 TTS 输入，字幕/旁白原文不变。多音字先由 pron_review.py
  逐处生成审核记录，填写拼音、语境理由、keep/replace；例如「按行存放」在 DRAM 行语境
  记 `háng` 并可换「按航存放」，「串行执行」记 `xíng` 并保持原字。
  「逐行执行」须拆成逐行（háng）/执行（xíng）两处，禁止全局「行→航」；
- 合成后 pron_review `--final` 要求每处 verified=true。Whisper 回验内容/数字/术语，
  **不能验 háng/xíng 声调**；ASR 人工放行必须有 human_confirmed=true 和具体说明；
- **B0 验收门**：CosyVoice RTF > 8 只允许全片统一改用 edge-tts 并在报告注明；
- 声音试听：合成后抽 2–3 段（数字句/颜色句/**多音字句/英文术语句**）导出 wav 人耳验收。

## 语速与人耳一致性门禁

- 目标语速： `[quality] rate_target_chars_per_sec >0` 表示试听定稿值；0 表示首次以
  页级去停顿速度中位为目标，写入 tts.json 后锁定，后续迭代不再跟着漂移；
- 页级：有效字速对目标偏差 >4.5% 触发 atempo，最终必须 ≤8%；超过 atempo 上限不硬拉，
  按 audio_polish 输出设置 page_speed 并重合成该页；
- 句级：剔除 <1.5 秒或 <6 个有效字的句子，偏离全片句速中位 ±25% 警告并进入试听，
  ±35% 为硬错；页均合格不能抵消单句突变；
- MFCC/F0 是离群检测代理，不是音色/听感证明。低相似页须重录，或在 listen_review.json
  的 timbre_overrides 中由人工写明放行理由；
- make_voice_samples.py 自动覆盖 opening/number/term/polyphone/fastest/slowest/timbre。
  listen_review.json 必须含样本及每页源音频 SHA256、逐项 pass、human_confirmed=true、
  voice_consistency/rate_consistency=pass；任一源音频变化后旧哈希签收自动失效。

## 冷开场与前三分钟

`opening.json` 是必需产物：冷开场 60–190 字且音频 ≤45 秒；禁止通用问候开局。
claims 把开场数字/结论逐字回链底稿并写明比较范围；beats 必须含 hook/problem/answer/
evidence/roadmap，默认分别不晚于 12/45/90/150/180 秒。answer 和 evidence 必须在
正文页展开。opening_review.py --final 用 tts.json 的真实词级时间计算 quote 的全片出现
时刻并写 opening_check.json；不能靠计划值或手工改报告通过。数字封面还须 claim_quote，
「吞吐提升」不得缩写成含义不同的「快」。

## 指图一致性（check_video 门禁）

- 分派链：旁白「图 N / 表 N」→ figure.ref 编号精确匹配 → brief/axes 词面重合
  （≥2 实词）→ 左/右/上/下位置词 → 默认第 0 张；
- 光标分句级：句内按逗号顿号细分，目标变化且分句 ≥1.5s 才移动；图内落点解析
  位置词映射九宫格（左上/右下/中间…）；
- 门禁：说图 N 的段抽帧检测黄色高亮框（或放大框）与图 N bbox 的 IoU ≥0.45，
  否则报「说的图≠指的图」——用户三次强调的重点，机械拦截；
- **放大区域=解说对象**（审核 agent 逐段核对）：自动放大框只保证完整包含整图；
  旁白讲的是图内某个子区域（某组柱、某个模块、某条曲线）时，把该段 zooms[].box
  手工调到该子区域——观众看到的放大画面必须正是解说在讲的部分。

## 全片匿名（adapt_content + check_video 双重拦截）

- 封面：presenter/date/org 清空 + `no_identity` 标志 → build_ppt 连「汇报人：」
  「单位：」标签都不画（不留空标签）；
- 结尾页：`no_identity` 移除模板自带机构 logo 图片；
- 旁白/页面文本/字幕/封面文案：不得出现 汇报人/单位/机构名（中国科学院、中科院、
  ISCAS、××大学、××研究所…）；讲他人工作时说「有研究者提出」，不报单位归属；
- 封面卡图：论文首页截图默认裁到题目区（`card_crop=0.55`），作者与单位行不入画；
- 原文图裁剪时避开 PDF 页眉页脚（机构名/水印常在那里），见 pdf2ppt figure-spec。

## 修复入口速查

| 症状 | 动作 |
|---|---|
| 人声听不清 | `[mix] narration_gain_db` +2~4 → assemble-only |
| 间隙有音乐能量（已禁用 BGM） | 旧混音产物 → `--assemble-only` 重新合成 |
| BGM 抢解说（已启用时） | `[bgm] gain_db` 再 −2 或 `duck_db` 再 −2 → assemble-only |
| 数字/术语读错 | num_norm / pron.json 修正 → tts `--only <页>` → 对齐、ASR、试听 |
| 多音字读错 | 改 pron_review.json 拼音与决策 → `--check --write-table` → 重合成 → 人耳 verified |
| 页/句语速离群 | audio_polish；超限页设 page_speed 重合成；重建时间轴并重渲染 |
| 音色/语调离群 | 保持 voice_profile，page_seed 出候选并人耳 A/B；禁止定向退回 edge |
| 开场节拍晚/数字无出处 | 改 opening.json/对应旁白 → 重合成与时间轴 → opening_review --final |
| 某页糊 | 查 slides/ 对应底图是否 3840 宽；crf ≤18；原文图模糊回 pdf2ppt 换图 |
| 光标/高亮没出现 | 该页 segments 为空（旁白没被切出段）——查 build_timeline 输出 |
| 字幕越窗 | build_timeline 的行对齐退化（tts.json 词数异常）→ 重跑该页 TTS |
| 放大的不是解说对象 | 手改该段 zooms[].box 对准子区域 → render --render-only |
| 出现身份字样 | 对应层清除（旁白/页面/封面/logo）→ 重跑 adapt --check 与渲染 |

# 论点级证据链（claims.json）

`coverage.md` 回答「论文每个小节去了哪里」，`claims.json` 回答「这一页的重要论断凭什么成立」。两者都必须保留，不能互相替代。

## 1. 何时建立

- 阶段 2 深读时先登记候选论断；没有足够证据的论断缩窄、排除，并写 `excluded_reason`。
- 阶段 4 页面规划稳定后，把候选论断绑定到最终页码，并在 `content.json` 每个内容页写 `claim_ids`。
- 修改页面要点、旁白、图或页序时同步更新证据链；只改文件而不更新绑定视为校验失败。

只登记影响理解或结论的重要论断，不为「这一页介绍方法」之类导航句凑记录。一个论断只表达一个有边界的意思；不要把整段总结塞进一条 claim。

## 2. content.json 绑定

每个 `text-left` / `status` / `figure-left` 页增加非空 `claim_ids`，数组项为不重复的非空字符串：

```json
{
  "kind": "figure-left",
  "title": "七.实验结果：主结果",
  "claim_ids": ["C014", "C015"],
  "points": ["结果：{{1.95×}} 加速"],
  "figure": {"type": "image", "path": "figs/fig7.png", "ref": "Figure 7"}
}
```

封面、参考文献页和结束页不强制绑定。若这些页面包含新的实验数字或机制论断，也应建立 claim，而不是借封面豁免绕过溯源。

## 3. claims.json 契约

```json
{
  "schema_version": 1,
  "source_sufficiency": "full-paper",
  "claims": [
    {
      "id": "C014",
      "statement": "本文方法在原文指定负载下比四个基线平均快 1.95 倍",
      "type": "result",
      "support": "direct",
      "evidence": "原文报告平均端到端加速比为 1.95×",
      "unit": "倍（×）",
      "comparison": "NeuPIMs 等原文列出的四个基线",
      "conditions": "使用原文第 5 节的平台、负载和指标定义",
      "caveat": "仅适用于原文实验范围，不能外推为所有负载",
      "sources": [
        {
          "page": 9,
          "section": "5.2",
          "figure": "Figure 7",
          "panel": "a",
          "quote": "原文中包含该结果、比较对象和必要条件的连续文字"
        }
      ],
      "pages": [24]
    }
  ]
}
```

字段约定：

- `schema_version`：当前固定为 `1`。
- `source_sufficiency`：`full-paper` / `partial-paper` / `notes-only`。后两者不得伪装成通读全文；限制写入 QA 记录。
- `id`：稳定、唯一、非空的字符串短 ID，建议 `C001`、`C002`……；修复文字时保留 ID。
- `statement`：一个边界清楚的论断，必须包含必要的比较对象和适用范围。
- `type`：`context` / `method` / `result` / `validation` / `limitation` / `implication` / `example`。
- `support`：
  - `direct`：原文直接报告的事实或数字；
  - `author-interpretation`：作者对结果的解释，不能改写成已被实验证明的因果；
  - `inference`：编写者的综合、推断或评论，必须有 `derivation`，页面或旁白明确标「自析/推断」；
  - `example`：自构示例或示例取值，必须有 `derivation`，页面或旁白明确说「示例取值」。
- `evidence`：对证据的简明释义，不得用释义代替下面的原文定位。
- `unit` / `comparison` / `conditions`：`result` 与 `validation` 必填；不适用时写「不适用」，原文未报告时如实写「原文未报告」，禁止留空。
- `caveat`：不确定度、适用边界或缺失控制；确无补充时写「无额外限制」。
- `sources`：一条论断可引用多处来源。每项必须有：
  - `page`：PDF 页码，从 1 开始；
  - `quote`：从 `extract/text.md` 对应页复制的连续原文，保留数字、单位、比较对象和限制语；校验器只做空白归一化，不做语义猜测；
  - `section` / `figure` / `panel`：按实际来源填写，能定位面板时不得只写整图。
- 扫描页或只能从图读取的证据，用 `image`（如 `extract/pages/page09.png`）代替 `quote`，并保留 `page`。这种情况需要审核 agent 逐页看图确认，机械检查只确认文件存在，不声称文字证据已自动核验。
- `pages`：最终使用该论断的 PPT 页码数组，页码为不重复的整数，必须与各页 `claim_ids` 双向一致。
- 候选论断最终不采用时，`pages` 置为空数组并写 `excluded_reason`；不得保留无去向且未说明排除原因的候选论断。
- `derivation`：`inference` / `example` 必填，写清从哪些原文事实如何推导；换算值写换算关系，自构示例写哪些数值是假设、哪些规则来自论文。
  标注必须出现在实际呈现的页面文字、图内文字或旁白中；只写进 `ref` / `brief` / `axes` / `path` 等元数据不算已标注。

## 4. 机械校验与人工审核边界

阶段 4 先运行：

```bash
$PY $S/check_claims.py claims.json --content content.json --extract extract
```

校验器检查 schema、双向绑定、来源页、原文摘录、结果论断的单位/比较/条件字段，以及推断和示例标注。含 `quote` 时必须提供有效的 `--extract`；不传提取目录或 `text.md` 没有页码标记会报错，不能静默退化成未核验摘录。纯 `image` 证据可以只核对路径，但必须由审核 agent 看图。校验器不能证明因果表述一定正确，也不能保证所有重要句子都已登记；独立审核 agent 仍须逐页检查：

1. 当前页的每个重要论断是否都有 claim，是否存在只绑一条弱证据给整页背书的情况；
2. 摘录是否真正支持 `statement`，而不是只在别处出现同一个数字；
3. 数字、单位、分母、比较对象、实验条件、统计信息与原文是否一致；
4. 相关关系有没有被写成因果，作者解释有没有被写成直接事实；
5. `inference` 与 `example` 是否清楚标注，推导是否超出原文证据；
6. 裁剪图是否保留了理解该论断所需的轴、图例、panel、颜色条和限制条件。

证据校验通过只代表「结构与定位可检查」，内容正确性仍以原文对照审核为准。

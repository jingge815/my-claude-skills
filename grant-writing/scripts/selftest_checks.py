#!/usr/bin/env python3
"""selftest_checks.py — 文本、论证底账、逐节双审与路线图规格的回归自测（不改任何项目文件；路线图规格检查需 Pillow）。

用法：python3 selftest_checks.py [-v]

回归语料来自一次真实试跑中被用户点名的问题句（已去掉课题专名，只保留句式）：
摘要写成研究对象加逐条研究内容、结构预告句、“对应”元话语、槽位标签冒号、交叉引用、内部编号泄漏、
解释性括号、数字脚手架、预印本与自报级别不符、待补清单未关闭、中文顶刊无检索记录、卡片承接链断裂。
每条 BAD 用例断言指定检查项在指定行报出指定级别；每条 GOOD 用例断言范本式合法写法不被误报。
新增或修改检查规则后先跑本脚本；新增规则时把被点名的句子加进 BAD。
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_md  # noqa: E402
import check_argument  # noqa: E402
import check_cards  # noqa: E402
import check_md  # noqa: E402
import check_refs  # noqa: E402

IND = "　　"
# (编号, 检查项, 级别, 所在小节, 句子)
BAD = [
    ("B01", "C28", "E", "摘要", "本项目以跨池协同计算系统为研究对象，围绕同步开销机理这一主线开展研究。"),
    ("B02", "C28", "E", "摘要", "机理层以受控压测与仿真建立统一度量模型，方法层建立分级同步原语，规律层拟合伸缩规律。"),
    ("B03", "C28", "E", "摘要", "预期发表学术论文 3 篇、申请发明专利 1 项、发布开源工具集 1 套。"),
    ("B04", "C31", "E", "研究内容", "本项目围绕同步开销机理、分级同步方法与伸缩规律这一主线开展研究。"),
    ("B05", "C29", "E", "研究内容", "本项目设 3 条研究内容：研究内容 1 回答开销如何形成与度量，研究内容 2 回答方法如何设计，研究内容 3 回答产出如何伸缩。"),
    ("B06", "C29", "E", "研究目标", "总目标按机理、方法、规律 3 个层次分解为 3 条分目标。"),
    ("B07", "C30", "E", "研究目标", "目标 1（对应研究内容 1）：揭示同步开销的多源耦合机理，构建统一度量模型。"),
    ("B08", "C31", "E", "科学问题", "该问题的本质是：同步开销由通信依赖、一致性强度与资源约束三方因素决定。"),
    ("B09", "C30", "E", "科学问题", "该问题对应研究难点 1，由研究内容 1 回答。"),
    ("B10", "C31", "E", "创新", "参照对象：轮级共享把同步单位抬到轮级。差异：本项目把分级对象从数据项改为语义状态。重要性：交换曲线给出设计边界。验证或证伪：交换曲线由原型在开源基准上测得。"),
    ("B11", "C29", "E", "研究方案", "本项目设 3 项主要风险，逐项按控制手段、兜底方案与对总体目标的影响说明。"),
    ("B12", "C29", "E", "年度计划", "本项目研究周期为 36 个月，按 6 个阶段推进，每阶段约半年，各阶段产出如下。"),
    ("B13", "C29", "E", "预期结果", "本项目预期在机理、方法、规律 3 个层次形成 4 项研究结果。"),
    ("B14", "C29", "E", "研究意义", "统一度量模型、分级同步原语与拐点判据 3 类成果均以公开数据与开源框架承载。"),
    ("B15", "C29", "E", "研究意义", "系统层已出现三类降低同步开销的机制：去中心化基础设施、轮级缓存共享与准入控制。"),
    ("B16", "C29", "E", "研究现状", "3 个层次的耦合关系如下：两个维度在每个层次内成对展开。"),
    ("B17", "C30", "E", "研究现状", "本项目研究内容 1（开销形成机理与统一度量建模）据此承接：以并发规模与拓扑等因素受控压测。"),
    ("B18", "C30", "E", "研究思路", "本项目设 3 个研究难点，并与关键科学问题、研究内容一一对应。研究难点 1：多源耦合难以拆解，对应科学问题 1 与研究内容 1。"),
    ("B19", "C30", "E", "研究思路", "3 个难点的现状表现与缺口收窄口径见 1.2 节相应研究面。"),
    ("B20", "C31", "E", "研究思路", "研究思路按证据链组织：先以受控压测取得开销分解数据，再以统一度量模型升维。"),
    ("B21", "C30", "E", "研究方案", "研究难点 2 的两端可行：可调仲裁已有长期实测。"),
    ("B22", "C30", "W", "研究方案", "对象与数据为开源引擎承载的群体负载（算力池维度，含异构池建模、放置决策、资源投入档位等）；平台同上。"),
    ("B23", "C29", "W", "研究意义", "压测覆盖并发规模、拓扑与一致性强度 4 类因素。"),
    ("B24", "C30", "E", "可行性", "该结论见资料库 P07 p3 的实测数据。"),
    ("B25", "C31", "E", "研究意义", "供需矛盾的深层原因在于负载形态的转变：交互负载以多轮交互与共享状态为特征。"),
    ("B26", "C32", "E", "研究思路", "目前，需要研究以下问题：多轮调用节律如何决定缓存驻留时长？"),
    ("B27", "C32", "E", "科学问题", "**多轮调用节律如何决定缓存驻留与复用结构？**"),
    ("B28", "C32", "E", "研究目标", "**缓存驻留与复用结构演化机理。**揭示缓存驻留结构随调用节律变化的规律。"),
    ("B29", "C32", "E", "研究方案", "**负载与数据方案：**选取公开负载并开展受控重放。"),
    ("B30", "C32", "E", "研究意义", "指南任务 3.1 把并发规模列为国家任务级目标，本项目提炼其背后的科学问题，不作体量承诺。"),
    ("B31", "C32", "W", "研究意义", "破局的关键在于由驻留与复用机理推导、可在调度前预测资源需求与相互干扰的定量模型。"),
    ("B32", "C32", "W", "研究现状", "用开源智能体框架自采 trace 补齐工具调用节律。"),
    ("B33", "C32", "W", "摘要", "同 GPU 混批秒级停顿亦有实测，根源是节律与私有历史使驻留复用前提失效。"),
]
GOOD = [
    ("G01", "C29", "研究意义", "腐蚀、辐照和应力是引起该合金损伤失效的三个关键环境因素。"),
    ("G02", "C29", "研究现状", "目前，基于建模的寿命预测方法主要包括经验模型、统计模型和机器学习模型。"),
    ("G03", "C29", "研究现状", "构建寿命预测模型主要包括数据收集和预处理、特征选择与构建、模型选择与训练、模型评估与优化四个方面。"),
    ("G04", "C31", "研究方案", "**研究腐蚀损伤机制：**将合金加工成图 1a 所示的样品尺寸，借助原位测试装置开展实验。"),
    ("G05", "C31", "研究思路", "目前，需要研究单一环境下合金损伤行为的演化机制，并明确其与宏观性能退化的联系。"),
    ("G06", "C31", "年度计划", "本项目计划 4 年（2027 年 1 月至 2030 年 12 月）完成，年度研究计划如下表所示："),
    ("G07", "C29", "研究内容", "以乏燃料后处理关键设备用合金为研究对象，在单一和多因素耦合环境下开展以下研究："),
    ("G08", "C30", "研究意义", "乏燃料后处理（以下简称后处理）可提高核燃料的利用率，但年处理能力仅为 50 吨（法国等>1000 吨）。"),
    ("G09", "C30", "研究方案", "电化学试样在不同浓度（1、3、6、9 和 12 mol/L）的硝酸中开展测试。"),
    ("G10", "C29", "研究方案", "压测按并发规模与通信拓扑 2 类因素扫描，每档重复 5 次。"),
    ("G11", "C30", "研究内容", "（1）研究单一环境下合金的腐蚀行为随时间的变化规律，获取腐蚀电位与失重等关键数据；"),
    ("G12", "C29", "研究现状", "经验模型主要依据专家知识构建，与经验模型不同，统计模型主要基于统计方法建立。"),
    ("G13", "C29", "研究内容", "探究不同辐照剂量后合金的微观组织变化，揭示辐照损伤机制；"),
    ("G14", "C32", "科学问题", "**耦合环境下材料微观损伤与宏观性能退化的内在联系**"),
    ("G15", "C32", "研究目标", "揭示耦合环境下材料的损伤规律，构建服役寿命预测模型。"),
    ("G16", "C32", "研究方案", "**设计耦合对照实验：**固定两个环境因素，改变另一个因素并测量损伤指标。"),
]

SECTIONS = {
    "研究意义": "##### 1.1 研究意义",
    "研究现状": "##### 1.2 国内外研究现状及发展动态分析",
    "研究思路": "##### 1.3 本项目的研究思路",
    "研究内容": "##### 2.1 主要研究内容",
    "研究目标": "##### 2.2 研究目标",
    "科学问题": "##### 2.3 拟解决的关键科学问题",
    "研究方案": "##### 2.4 研究方案",
    "创新": "##### 2.6 项目的特色与创新之处",
    "年度计划": "##### 2.7 年度研究计划",
    "预期结果": "##### 2.8 预期研究结果",
    "可行性": "##### 1.3 项目可行性分析",
}
ORDER = ["研究意义", "研究现状", "研究思路", "研究内容", "研究目标", "科学问题", "研究方案", "创新", "年度计划", "预期结果", "可行性"]
LONG_ABSTRACT = "本项目聚焦跨池协同计算系统的同步开销问题。" * 22


def build_doc() -> tuple[list[str], dict[str, int]]:
    lines: list[str] = ["# 回归自测项目", "", "## 摘要", ""]
    for case in BAD:
        if case[3] == "摘要":
            lines.append(IND + case[4])
            lines.append("")
    lines.append(IND + LONG_ABSTRACT)
    lines.append("")
    lines.append(IND + "关键词：回归自测；同步开销")
    lines += ["", "## 报告正文（2026 版）", "", IND + "参照以下提纲撰写。请勿删除或改动下述提纲标题及括号中的文字。", "",
              "### （一）立项依据：", IND + "（为什么要开展此项研究，研究的科学技术价值如何）", ""]
    where: dict[str, int] = {}
    for name in ORDER:
        if name == "研究内容":
            lines += ["### （二）研究内容：", IND + "（提纲不做限制，请按照研究工作的自身逻辑撰写。应提炼出特色与创新点、年度研究计划）", ""]
        if name == "可行性":
            lines += ["### （三）研究基础：", "#### 1．研究基础与可行性分析（与本项相关的研究工作积累和已取得的研究工作成绩，研究风险的应对措施等）", ""]
        lines += [SECTIONS[name], ""]
        for case in BAD + GOOD:
            if case[3 if case[0].startswith("B") else 2] == name:
                lines.append(IND + case[4 if case[0].startswith("B") else 3])
                where[case[0]] = len(lines)
                lines.append("")
    lines += ["#### 2．工作条件（包括已具备的实验条件，尚缺少的实验条件和拟解决的途径）", "", IND + "已具备常规实验条件。",
              "", "#### 3．正在承担的与本项目相关的科研项目情况", "", IND + "无。",
              "", "#### 4．完成国家自然科学基金项目情况", "", IND + "无。",
              "", "### （四）其他需要说明的情况：", "", IND + "其他：无。", "", "## 参考文献", "",
              "[1] TEST A. Title of testing paper[C]//Proceedings of the ACM Symposium on Operating Systems Principles (SOSP). 2023."]
    return lines, where


def run_md_checks() -> dict[str, list[check_md.Finding]]:
    lines, where = build_doc()
    tmp = Path(tempfile.mkdtemp(prefix="gw_selftest_"))
    ctx = check_md.build_ctx(lines, tmp, tmp, False, None)
    ctx.structure = "nsfc2026"
    ctx.abstract_limit = 400
    out: dict[str, list[check_md.Finding]] = {}
    for code in ("C17", "C19", "C28", "C29", "C30", "C31", "C32"):
        out[code] = getattr(check_md, f"check_{code.lower()}")(ctx)
    return out


def run_refs_cases() -> list[str]:
    fails: list[str] = []
    base_card = ("### {pid}\n- 编号：{pid}\n- 出处与年份：{venue}\n- 来源等级：{level}\n- 相关性：直接\n- 支撑论断：测试\n"
                 "- 原文证据：「test」（p1）\n- 匹配判定：直接支撑\n- 正式版：{formal}\n")
    refs = ["## 参考文献", "",
            "[1] TEST A, et al. Alpha systems[C]//Proceedings of the 29th Symposium on Operating Systems Principles (SOSP). 2023.",
            "[2] TEST B, et al. Beta serving[C]//Proceedings of the USENIX Symposium on Networked Systems Design and Implementation (NSDI). 2024.",
            "[3] TEST C, et al. Gamma trace[EB/OL]. (2026-01-01). https://arxiv.org/abs/2601.00001.（预印本）",
            "[4] SOME ORG. Some white paper about systems[R/OL]. (2025). https://example.com/wp."]

    def make(cards: str, pending: str = "", record: str = "", refs_list: list[str] | None = None) -> Path:
        d = Path(tempfile.mkdtemp(prefix="gw_refs_"))
        (d / "02-资料库").mkdir()
        (d / "02-资料库" / "index.md").write_text("# 资料库\n## 论文卡片\n\n" + cards, encoding="utf-8")
        (d / "02-资料库" / "待补全文.md").write_text(pending, encoding="utf-8")
        (d / "02-资料库" / "证据覆盖.md").write_text(record or "# 证据覆盖\n", encoding="utf-8")
        (d / "05-申请书.md").write_text("# t\n\n## 摘要\n\n" + IND + "本项目聚焦 x，利用 y，结合 z，构建 w。在此基础上，研究 v。研究成果不仅 a，还能为 b。\n"
                                       "## 报告正文（2026 版）\n\n### （一）立项依据：\n" + IND + "（为什么要开展此项研究）\n\n"
                                       + "\n".join(refs_list if refs_list is not None else refs) + "\n", encoding="utf-8")
        return d

    ccf = check_refs.load_ccf_list(check_refs.DEFAULT_CCF_LIST)
    cases = [
        ("R05 自报级别与目录不符→R01 E", make(base_card.format(pid="P01", venue="某系统, NSDI 2024", level="L2（CCF-B）", formal="无") + base_card.format(pid="P02", venue="某系统, SOSP 2023", level="L1", formal="无")
                                           + base_card.format(pid="P03", venue="某系统, arXiv:2601.00001（预印本）", level="L4", formal="无") + base_card.format(pid="D01", venue="白皮书", level="L5", formal="无")),
         ("R01", "E")),
        ("R06 有正式版仍引 arXiv→R04 E", make(base_card.format(pid="P01", venue="某系统, SOSP 2023", level="L1", formal="无")
                                              + base_card.format(pid="P02", venue="某系统, NSDI 2024", level="L1", formal="无")
                                              + base_card.format(pid="P03", venue="某系统, arXiv:2601.00001（预印本；正式版改题 Nature Machine Intelligence 2026）", level="L4", formal="有")),
         ("R04", "E")),
        ("R07 核心待补未关闭→R06 E", make(base_card.format(pid="P01", venue="某系统, SOSP 2023", level="L1", formal="无")
                                         + base_card.format(pid="P02", venue="某系统, NSDI 2024", level="L1", formal="无")
                                         + base_card.format(pid="P03", venue="某系统, arXiv:2601.00001（预印本）", level="L4", formal="无")
                                         + base_card.format(pid="D01", venue="白皮书", level="L5", formal="无"),
                                         pending="| 编号 | 题名 | 作者 | 出处 | DOI | 重要性 | 访问状态 | 需用户 |\n|---|---|---|---|---|---|---|---|\n| T01 | 某论文 | 甲 | 某会 2024 | 10.1/x | 核心对比（核心） | 付费墙 | 下载 |\n"),
         ("R06", "E")),
        ("R08 中文顶刊 0 条无记录→R07 E", make(base_card.format(pid="P01", venue="某系统, SOSP 2023", level="L1", formal="无")
                                             + base_card.format(pid="P02", venue="某系统, NSDI 2024", level="L1", formal="无")
                                             + base_card.format(pid="P03", venue="某系统, arXiv:2601.00001（预印本）", level="L4", formal="无")
                                             + base_card.format(pid="D01", venue="白皮书", level="L5", formal="无")),
         ("R07", "E")),
        ("R09 预印本超 20% 且顶级不足→R02 E", make(base_card.format(pid="P01", venue="某系统, SOSP 2023", level="L1", formal="无")
                                                + base_card.format(pid="P02", venue="某系统, arXiv:2601.00001（预印本）", level="L4", formal="无")),
         ("R02", "E")),
    ]
    for title, d, (code, level) in cases:
        findings, _ = check_refs.check(d, d / "02-资料库" / "index.md", None, d / "05-申请书.md", ccf, 0.6, 0.8, 0.2, 0.3)
        if not any(c == code and lv == level for c, lv, _ in findings):
            fails.append(f"{title}：未报 {code} {level}；实际 {[(c, lv) for c, lv, _ in findings if lv != 'I']}")
    return fails


def run_cards_cases() -> list[str]:
    fails: list[str] = []
    scheme_ok = ("# 03-思路方案\n\n**研究意义四段卡**\n\n| 段 | 一句话 | 承接词 | 数字（逐个，含支撑判断） | 论断（各带编号） | 证据（编号/等级） | 政策 |\n"
                 "|---|---|---|---|---|---|---|\n"
                 "| P1 | 背景问题＋核心研究问题 | — | 1000 吨（年产生量）、50 吨（年处理能力） | 年产生量远超处理能力（P01） | P01（L1）/A 格 | 无 |\n"
                 "| P2 | 复述 P1 问题＋C 格原因 | 损伤失效、耦合 | 无 | 耦合环境是失效主因（P03） | P03（L1）/C 格 | 无 |\n"
                 "| P3 | 破局关键＋本文思路 | 寿命预测 | 无 | 关键在寿命预测模型（P04） | P04（L1）/D、E 格 | 无 |\n"
                 "| P4 | 科学意义＋工程价值 | 损伤行为、寿命预测 | 无 | 意义由目标推出 | E/创新 | 无 |\n\n"
                 "**摘要三段卡**\n\n| 段 | 一句话 | 数字 | 证据（编号/等级） |\n|---|---|---|---|\n"
                 "| P1 | 背景与严重问题 | 无 | A/B |\n| P2 | 聚焦-利用-结合-构建＋在此基础上 | 无 | 核心原理链 |\n| P3 | 不仅-还能为 | 无 | E/创新 |\n")
    proposal_ok = ("# t\n\n## 摘要\n\n" + IND + "本项目聚焦 x，利用 y，结合 z，构建 w。在此基础上，研究 v。研究成果不仅 a，还能为 b。\n\n"
                   "## 报告正文（2026 版）\n\n### （一）立项依据：\n" + IND + "（为什么要开展此项研究）\n\n##### 1.1 研究意义\n\n"
                   + IND + "某合金年产生量已达 1000 吨，而年处理能力仅为 50 吨，亟需开展损伤行为与机制研究，明确耦合损伤失效的边界条件，建立精准的寿命预测模型。\n\n"
                   + IND + "研究表明，多因素耦合极端环境是导致该合金损伤失效的主要原因，目前针对耦合作用下的损伤演化尚缺乏系统研究。\n\n"
                   + IND + "保障设备安全服役的关键在于建立精准的材料寿命预测模型，通过融合损伤机制与数据有望突破预测瓶颈。\n\n"
                   + IND + "因此，开展该合金损伤行为与寿命预测研究具有重要的科学意义和工程价值，一方面揭示耦合损伤机制，另一方面为设备运维提供支撑。\n")
    proposal_break = proposal_ok.replace("研究表明，多因素耦合极端环境是导致该合金损伤失效的主要原因",
                                         "研究表明，供需矛盾的深层原因在于负载形态的转变")
    for title, scheme, proposal, code, level in (("K01 缺卡→E", "", proposal_ok, "K01", "E"),
                                                 ("K02 P2 跑题→K04 E", scheme_ok, proposal_break, "K04", "E")):
        d = Path(tempfile.mkdtemp(prefix="gw_cards_"))
        (d / "03-思路方案.md").write_text(scheme, encoding="utf-8")
        (d / "05-申请书.md").write_text(proposal, encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            check_cards.main([str(d), "--quiet"])
        got = re.findall(r"\[cards\] (K\d+) ([EWI]):", buf.getvalue())
        if not any((c, lv) == (code, level) for c, lv in got):
            fails.append(f"{title}：未报 {code} {level}；实际 {got}")
    # 正常卡：K04 不得报 E
    d = Path(tempfile.mkdtemp(prefix="gw_cards_"))
    (d / "03-思路方案.md").write_text(scheme_ok, encoding="utf-8")
    (d / "05-申请书.md").write_text(proposal_ok, encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        check_cards.main([str(d)])
    if "K04 E" in buf.getvalue():
        fails.append("K03 正常承接链被误报 K04 E")
    return fails


def run_abstract_last_case() -> list[str]:
    fails = []
    base = ["# t", "", "## 摘要", "",
            IND + "本项目聚焦 x，利用 y，结合 z，构建 w。在此基础上，研究 v。研究成果不仅认识 a，还能为决策 b。"]
    for title, lines, expect_error in (
        ("摘要末句为作用意义→通过", base, False),
        ("摘要末句又引入方法→C28 E", base + ["", IND + "在此基础上，构建验证程序。"], True),
    ):
        tmp = Path(tempfile.mkdtemp(prefix="gw_abs_last_"))
        ctx = check_md.build_ctx(lines, tmp, tmp, False, None)
        got = check_md.check_c28(ctx)
        has_error = any(f.level == "E" for f in got)
        if has_error != expect_error:
            fails.append(f"{title}；实际 {[(f.level, f.message) for f in got]}")
    return fails


def run_argument_cases() -> list[str]:
    fails = []
    d = Path(tempfile.mkdtemp(prefix="gw_argument_"))
    (d / "05-分块").mkdir()
    (d / "03-思路方案.md").write_text("# 思路\n", encoding="utf-8")
    outputs = [("驻留复用表征模型", "模型"), ("资源干扰预测模型", "模型"), ("协同调度方法与验证程序", "方法")]
    contents = []
    for i, (name, kind) in enumerate(outputs, 1):
        cid = f"RC{i}"
        contents.append({
            "id": cid, "name": f"研究内容{i}", "problem_ids": ["P1"], "science_question_ids": [f"Q{i}"],
            "inputs": ["用户确认的研究对象"] if i == 1 else [outputs[i - 2][0]], "existing": "已有工作完成单点测量", "difference": "本项目引入跨阶段变量联系",
            "importance": "该联系决定后续预测是否成立", "goal": "构建可检验的研究结果",
            "scheme": ["研究变量之间的作用关系", "验证所得关系的适用边界"],
            "validation": "设计独立对照检验预测与实测差异",
            "tasks": [{"id": f"{cid}-T1", "text": "研究变量与条件", "depends_on": []},
                      {"id": f"{cid}-T2", "text": "验证变量关系", "depends_on": [f"{cid}-T1"]}],
            "output": {"name": name, "kind": kind},
            "consumers": [f"RC{i + 1}"] if i < 3 else ["VALIDATION"]})
    ledger = {
        "version": 1,
        "problems": [{"id": "P1", "background": "受控实验出现可观察失效", "research_question": "失效形成与调控关系尚未明确",
                      "evidence": ["P01 p2"], "related_work_ids": ["W1"],
                      "science_question_ids": ["Q1", "Q2", "Q3"], "research_content_ids": ["RC1", "RC2", "RC3"]}],
        "related_work": [{"id": "W1", "problem_id": "P1", "known": "已有工作测得单点失效", "boundary": "跨阶段关系未刻画", "evidence": ["P01 p2"]}],
        "research_contents": contents,
        "science_questions": [{"id": "Q1", "title": "并发负载下缓存驻留的形成机制", "unknown": "驻留随条件的变化关系", "depends_on": [], "dependency_note": "起始问题", "research_content_ids": ["RC1"]},
                              {"id": "Q2", "title": "驻留结构与资源干扰的定量联系", "unknown": "结构变量如何进入干扰关系", "depends_on": ["Q1"], "dependency_note": "消费 Q1 的驻留结构参数作为干扰模型输入", "research_content_ids": ["RC2"]},
                              {"id": "Q3", "title": "干扰预测驱动的协同调度建模方法", "unknown": "预测关系如何形成决策规则", "depends_on": ["Q2"], "dependency_note": "消费 Q2 的干扰预测关系形成调度规则", "research_content_ids": ["RC3"]}],
        "strong_numbers": [{"text": "18.5%", "problem_id": "P1", "object": "同类并发负载", "condition": "相同受控工况",
                            "source": "P01 p2", "role": "失效代价", "previous": "界定缓存挤占现象", "next": "解释驻留机制"}],
        "data_sources": [{"id": "DS1", "source": "公开与自采负载", "fields": ["时间戳"], "missing_fields": ["工具类型"],
                          "collection_reason": "公开负载未记录目标变量且不能间接估计", "validation": "与公开统计做同条件对照"}],
        "content_count_exception": "无",
        "validation_decision": {"independent_content": False, "reason": "原型仅检验调度方法，不承载独立科学问题",
                                "location": "第三项研究方案与预期结果", "metrics": ["预测误差", "尾部时延"]}}
    (d / "03-论证底账.json").write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    (d / "figs").mkdir()
    route = {"type": "route", "objective": "研究资源错配与调度",
             "questions": [{"id": "Q1", "text": "科学问题1 驻留形成机制", "spans": ["RC1"]},
                           {"id": "Q2", "text": "科学问题2 干扰定量联系", "spans": ["RC2"]},
                           {"id": "Q3", "text": "科学问题3 调度建模方法", "spans": ["RC3"]}],
             "modules": [{"id": f"RC{i}", "title": f"内容{i}", "items": ["研究变量", "验证关系"], "output": name}
                         for i, (name, _) in enumerate(outputs, 1)],
             "steps": [["RC1", "RC2", "结构参数建模"], ["RC2", "RC3", "预测模型调度"]],
             "footer": {"name": "预期产出", "items": [name for name, _ in outputs]}}
    (d / "figs" / "fig1.spec.json").write_text(json.dumps(route, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--scheme-only"])
    if rc != 0:
        fails.append("论证底账正常夹具未通过")
    ledger["science_questions"][0]["title"] = "缓存驻留时长如何形成？"
    (d / "03-论证底账.json").write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--scheme-only"])
    if rc == 0:
        fails.append("论证底账问句科学问题未被拦截")
    ledger["science_questions"][0]["title"] = "并发负载下缓存驻留的形成机制"
    ledger["research_contents"][1]["inputs"] = ["未点名的前序输入"]
    (d / "03-论证底账.json").write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--scheme-only"])
    if rc == 0:
        fails.append("下游内容未点名上游具体产出未被拦截")
    ledger["research_contents"][1]["inputs"] = [outputs[0][0]]
    (d / "03-论证底账.json").write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")

    source_for = {}
    for sid in check_argument.REQUIRED_SECTIONS:
        module = sid.split(".")[0]
        source_for[sid] = f"05-分块/{module}.md"
    for rel in sorted(set(source_for.values())):
        (d / rel).write_text("　　研究并验证具体机制。\n", encoding="utf-8")
    sections = []
    for sid in check_argument.REQUIRED_SECTIONS:
        rel = source_for[sid]
        content_checks = {k: {"status": "pass", "evidence": "L1 已核对主张、证据与具体关系"} for k in check_argument.CONTENT_CHECKS}
        form_checks = {k: {"status": "pass", "evidence": "L1 已核对本项体例与原文"} for k in check_argument.FORM_CHECKS}
        for role, checks in (("content", content_checks), ("form", form_checks)):
            (d / f"06-分节{role}_{sid}.md").write_text(f"# {sid} {role}\n已逐项核对。\n", encoding="utf-8")
        sections.append({"id": sid, "source": rel, "source_sha256": check_argument.sha256(d / rel), "owner": f"owner-{sid.split('.')[0]}",
                         "content": {"reviewer": "content-a", "report": f"06-分节content_{sid}.md", "verdict": "pass", "checks": content_checks},
                         "form": {"reviewer": "form-a", "report": f"06-分节form_{sid}.md", "verdict": "pass", "checks": form_checks},
                         "issues": []})
    (d / "06-分节双审.json").write_text(json.dumps({"version": 1, "sections": sections}, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--reviews-only"])
    if rc != 0:
        fails.append("逐节双审正常夹具未通过")
    sections[0]["form"]["reviewer"] = "content-a"
    (d / "06-分节双审.json").write_text(json.dumps({"version": 1, "sections": sections}, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--reviews-only"])
    if rc == 0:
        fails.append("内容/形式评审同人兼任未被拦截")
    sections[0]["form"]["reviewer"] = "form-a"
    (d / "06-分节双审.json").write_text(json.dumps({"version": 1, "sections": sections}, ensure_ascii=False), encoding="utf-8")
    (d / source_for["M1"]).write_text("　　评审后新增了未经复审的句子。\n", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = check_argument.main([str(d), "--reviews-only"])
    if rc == 0:
        fails.append("评审后正文哈希变化未被拦截")
    return fails


def run_assemble_cases() -> list[str]:
    fails: list[str] = []
    d = Path(tempfile.mkdtemp(prefix="gw_asm_"))
    (d / "05-分块").mkdir()
    (d / "02-资料库").mkdir()
    (d / "02-资料库" / "index.md").write_text(
        "# 资料库\n## 论文卡片\n\n### P01\n- 编号：P01\n- 引用条目：TEST A, et al. Alpha systems[C]//Proceedings of SOSP. 2023.\n\n"
        "### P02\n- 编号：P02\n- 引用条目：TEST B. Beta trace[EB/OL]. (2026). https://arxiv.org/abs/2601.00001.（预印本）\n", encoding="utf-8")
    for name in assemble_md.PARTS:
        (d / "05-分块" / f"{name}.md").write_text(IND + "占位。", encoding="utf-8")
    (d / "05-分块" / "M1.md").write_text("# 题目\n\n## 摘要\n\n" + IND + "本项目聚焦 x，利用 y，结合 z，构建 w。在此基础上，研究 v。研究成果不仅 a，还能为 b。\n\n" + IND + "关键词：甲；乙", encoding="utf-8")
    (d / "05-分块" / "M3.md").write_text("##### 1.2 国内外研究现状及发展动态分析\n\n" + IND + "已有工作 [P02] 与 [P01] 给出证据。", encoding="utf-8")
    (d / "05-分块" / "M8.md").write_text("#### 2．工作条件\n\n" + IND + "已具备。", encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = assemble_md.main([str(d), "--json", str(d / "asm.json")])
    doc = (d / "05-申请书.md").read_text(encoding="utf-8") if rc == 0 else ""
    if rc != 0 or "[1]" not in doc or "[2]" not in doc or "## 参考文献" not in doc or "### （一）立项依据：" not in doc:
        fails.append(f"A01 拼装失败：rc={rc}；输出 {buf.getvalue()[:200]}")
    else:
        m = re.search(r"已有工作 \[(\d)\] 与 \[(\d)\]", doc)
        if not (m and m.group(1) == "1" and m.group(2) == "2" and "[2] TEST A" in doc and "[1] TEST B" in doc):
            fails.append("A02 引用未按首现顺序改号")
    (d / "05-分块" / "M4.md").write_text("##### 1.3 本项目的研究思路\n\n" + IND + "无卡占位 [P99]。", encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = assemble_md.main([str(d)])
    if rc == 0:
        fails.append("A03 无卡片占位 [P99] 未报错")
    return fails


def run_gate_wiring_case() -> list[str]:
    import record_gate
    d = Path(tempfile.mkdtemp(prefix="gw_gate_wiring_"))
    spec = record_gate.stage_spec(d)
    fails = []
    for stage in ("3", "5b", "6b"):
        names = {cmd[0] for cmd in spec[stage]["checks"]}
        if "check_argument" not in names:
            fails.append(f"阶段 {stage} 未接入 check_argument")
    for stage, artifact in (("3", "03-论证底账.json"), ("5b", "06-分节双审.json"), ("6b", "figs/fig1.spec.json")):
        if artifact not in spec[stage]["artifacts"]:
            fails.append(f"阶段 {stage} 未绑定产物哈希：{artifact}")
    return fails


def run_route_spec_cases() -> list[str]:
    import draw_figure
    names = ["驻留复用表征模型", "资源干扰预测模型", "协同调度方法与验证程序"]
    spec = {"type": "route", "objective": "研究缓存资源错配机制与调度方法",
            "questions": [{"id": "Q1", "text": "科学问题1 驻留形成机制", "spans": ["m1"]},
                          {"id": "Q2", "text": "科学问题2 干扰定量联系", "spans": ["m2"]},
                          {"id": "Q3", "text": "科学问题3 调度建模方法", "spans": ["m3"]}],
            "modules": [{"id": f"m{i}", "title": f"内容{i}", "items": ["研究变量关系", "验证适用边界"], "output": name}
                        for i, name in enumerate(names, 1)],
            "steps": [["m1", "m2", "结构参数建模"], ["m2", "m3", "预测模型调度"]],
            "footer": {"name": "预期产出", "items": names}}
    fig = draw_figure.Figure.__new__(draw_figure.Figure)
    fig.spec = spec
    good = {name: ok for name, ok, _ in fig._route_spec_check()}
    fails = []
    if not good.get("route-questions") or not good.get("route-output-form"):
        fails.append(f"路线图正常陈述句与具体产出被误报：{good}")
    spec["questions"][0]["text"] = "科学问题1 驻留如何形成？"
    spec["modules"][0]["output"] = "驻留复用演化规律"
    spec["footer"]["items"][0] = "驻留复用演化规律"
    bad = {name: ok for name, ok, _ in fig._route_spec_check()}
    if bad.get("route-questions") or bad.get("route-output-form"):
        fails.append("路线图问句或规律型产出未被拦截")
    return fails


def main() -> int:
    verbose = "-v" in sys.argv
    fails: list[str] = []
    findings = run_md_checks()
    _, where = build_doc()
    flat = [(f.check, f.level, f.line) for fs in findings.values() for f in fs]
    msgs = [(f.check, f.level, f.line, f.message) for fs in findings.values() for f in fs]

    def anchors(cid: str, code: str, level: str, section: str) -> bool:
        line = where.get(cid) or 0
        pat = re.compile(rf"L{line}(?![0-9])")
        for c, lv, ln, msg in msgs:
            if c != code or lv != level:
                continue
            if section == "摘要" or ln == line or pat.search(msg):
                return True
        return False

    for cid, code, level, section, text in BAD:
        if not anchors(cid, code, level, section):
            fails.append(f"{cid} 未报 {code} {level}（L{where.get(cid)}）：{text[:30]}")
        elif verbose:
            print(f"  ok  {cid} {code} {level}")
    for cid, code, section, text in GOOD:
        line = where[cid]
        if any(c == code and lv == "E" and (ln == line or re.search(rf"L{line}(?![0-9])", msg)) for c, lv, ln, msg in msgs):
            fails.append(f"{cid} 范本式合法句被 {code} 误报 E（L{line}）：{text[:30]}")
        elif verbose:
            print(f"  ok  {cid} {code} 不误报")
    fails += run_refs_cases()
    fails += run_cards_cases()
    fails += run_assemble_cases()
    fails += run_abstract_last_case()
    fails += run_argument_cases()
    fails += run_gate_wiring_case()
    fails += run_route_spec_cases()
    total = len(BAD) + len(GOOD) + 5 + 3 + 3 + 2 + 5 + 1 + 2
    if fails:
        print(f"[selftest] 失败 {len(fails)} / {total}")
        for f in fails:
            print("  FAIL " + f)
        return 1
    print(f"[selftest] 全部通过：{len(BAD)} 条问题句被拦住，{len(GOOD)} 条合法句未误报，refs/cards/assemble/摘要末句/论证底账/双审/门禁接线/路线图用例通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Scientific Data Visualization Skill

## 好任务

科研图的风险不仅是“画不出来”，更是任务要求、源数据、统计定义、视觉编码和导出文件失去对应关系：样本量与误差棒不一致、类别被静默删去、图中单位缺失、位图尺寸不合要求，或交付代码无法复跑。

本 Skill 将任务限定为：从实际 CSV、无表头文本或只读 SQLite 数据生成可核验科研图，并保留从源行到统计、图注和视觉元素的证据。它交付真实文件和可执行检查，而不是只给绘图建议；机械验收也不冒充完整的科学审查。

## 好作品

### 触发、输入与任务转写

适用于科研散点图、折线图、条图、直方图、箱线图、Pearson 热图，以及图注、误差棒、数据到图件一致性、300 dpi PNG、可编辑 SVG 或 PDF 的要求。纯数据清洗、论文写作、装饰性图像和未定义统计推断不在范围内。

运行前读取实际 `case.json`、任务、数据字典、材料和原始 `output_contract`。FigureSpec 明确来源、字段、单位、过滤、缺失值、统计定义、类别顺序、编码、图注、物理尺寸和导出规格。原始数据只读，不静默抽样、去重、删除离群值、Top-N、平滑或归一化。

完整 FigureSpec 必须含非空 `acceptance`。断言只从原 task/contract 转写，每项都有任务原文出处且全部 mandatory；`failed`、`deferred`、`not_checked` 都不是通过。不得从当前输出反推期望值，也不擅自增加 SE、CI、显著性、额外交付物或更严精度。可能换行的类别名必须保留完整身份和顺序：逐 `xtick_N` 按文档顺序无损重建该 tick 的全部可见行，不跨 tick 拼接，不把输出中学到的换行写成任务要求。

外部 reviewer 的可得性本身不是新增阻塞项；未做的复核记为 `not_checked`。若原任务或效果主张依赖独立检查器，则相应证据必须包含真实实现、精确运行入口、实际结果、覆盖范围和限制，不能以文件名、不可访问的外部脚本或虚构“完整 hash”代替。renderer 的自审及逐字节 `reproduce.py` 不是独立实现。

### 执行、图形与数据语义

标准流程为 `profile → plan → render → audit`。首次成功 render 先在新 candidate 中形成真实 provisional `partial`，再非破坏性提升到最终目的地并完成首次 audit；不得先手填最终 output 或覆盖不同失败报告。完整规则见 [SKILL.md](SKILL.md) 和 [FigureSpec reference](references/figure-spec.md)。

普通分类 tick 和柱上 n 仅在实测碰撞时进行一次守恒恢复；无法消除碰撞或裁切就明确失败。热图继续使用 cividis、固定 `[-1,1]` 色标、逐格 r/n、RGB8 对比度选择及既有宽窄布局/恢复规则。

V5 保留当前数据与性能语义：整数 profile/filter 在运行时解析上限内使用精确整数比较；SQLite typed category 不因显示拼写相同而合并；多行 CSV 记录物理起始行；均值使用 `math.fsum`，SD/SE 使用文档化平移与求和公式；部分 set 仅优化成员检查，不改变源顺序、统计或证据语义。这些都不是任意精度统计、无限运行时或所有数据规模的保证。

### 输出、复跑与 manifest 范围

输出包括请求的 PNG/SVG/PDF、逐图图注、plot data、statistics、逐元素 visual ledger、来源快照、环境、复跑记录、规范与两个逐字节相同的 renderer 入口。audit 重载源数据并重算，检查合同、有效必需文件和真实导出，再 fresh rerender 比较；最终 PNG 仍须实际目检。

`evidence/manifest.json` 只覆盖 **renderer 生成核心文件**：核心证据、规范化合同、复跑记录、代码与规范副本、来源快照、图注和请求图件。它不覆盖自身、`result.json`、`validation.json`、Agent 提供的 required/acceptance-only 或其他外部文件，也不事后追加这些终态文件。排除项由各自适用的存在性、引用或 schema 检查处理，不宣称已被 manifest 哈希覆盖；最终整包完整性须在 audit/freeze 后用单独的外部真实哈希清单记录。

### 公开可复跑最小示例

随包 [最小示例](examples/minimal-example.md) 使用六条明确虚构的观测，不含正式案例答案。进入 `examples/minimal/`，确保 `example-output` 不存在或为空，然后运行：

```bash
python ../../scripts/scientific_viz.py profile --case case.json --spec figure_spec.json
python ../../scripts/scientific_viz.py plan --case case.json --spec figure_spec.json
python ../../scripts/scientific_viz.py render --case case.json --spec figure_spec.json --output example-output
python ../../scripts/scientific_viz.py audit --case case.json --spec figure_spec.json --output example-output
```

首次最终 audit 应得到 `success/checked` 和 3/3 mandatory acceptance；随后打开 `example-output/figures/response-by-predictor.png` 检查。复跑入口为 `example-output/code/reproduce.py`。

### 依赖与限制

验证环境为 Python 3.12.14、NumPy 2.5.3、Matplotlib 3.11.2、Pillow 12.3.0 和 Agg。字体必须真实安装并覆盖字符；字节复现要求相同 renderer、依赖和字体环境。JSON Schema 只支持文档列出的子集，XLS/XLSX 等格式需要实际可用的提取工具。

本 Skill 不证明任意自然语言完整理解、实验设计、因果关系、完整 WCAG/CVD、所有 PDF 查看器或未指定期刊合规，也不承诺任意数据规模都在 900 秒内完成。本地验证与盲评均不是官方成绩。

## 好效果

### 历史官方总分

| 版本 | 总分（/100） |
|---|---:|
| V1 | 74 |
| V2 | 79.3333 |
| V3 | 80.3333 |
| V4 | 77.3333 |

这些分数只属于各自历史提交；公开回执没有逐项扣分，不能据此归因某项修改。**V5 是开发候选，没有官方分，不声称提分。**

### 本地冷启动、复现与公平对照（非官方）

- 同一 synthetic cold task 中，V3 的原始/repeat/replay 都因严格嵌套 SQLite source 公共结果缺少 `query` 和 `source_url` 而最终失败，三次均为 0 checked / 6 not_checked；这是该合同下的实际失败，不外推到所有 V3 任务。V4 三次最终 audit 均通过，均为 7/7 mandatory acceptance，三份输出 23/23 文件逐字节一致。V5 接入 A 前的三次 fresh-Agent cold 开发运行分别通过其 5/5、5/5、6/6 mandatory acceptance，均完成 repeat/replay；它们与最终包复用的 V4 renderer 历史 44/44 real acceptance、112/112 repeat、112/112 replay 一样，都是同 renderer 的历史证据，不是本次回退后新跑的 V5 全量回归。第三次 pre-A cold 的端到端墙钟为 1155.926 s，因此不声称满足 900 s 总预算。
- 最终回退 renderer 的 SHA256 为 `ba456b2c2afe67070e86d31255cd37666a109021a1c7cd3b5a7f1c04fa625d0d`。本次只用回退后的 renderer 新跑随包最小 smoke/repeat/replay，三者均为 `success/checked`、3/3 acceptance，smoke 对 repeat、smoke 对 replay 均为 20/20 文件逐字节一致，三张新 PNG 均已实际目检。A 的 `final-real-and-stress` 与 `final-cold-a` 不作为此回退候选的新验证；最终 V5 全量回归仍待执行。
- 在一次 V4 与 no-Skill 的随机匿名单例对照中，双方数值和严格合同检查均通过；目检偏好 **no-Skill** 的长标签可读性、标题层级和数据区利用。V4 的优点是图内 SD/ddof 定义、逐类 n/均值/SD/SE 图注，以及更强的原始字节复现；no-Skill 原始 SVG 并非逐字节稳定。双方耗时统计边界不同，不能据此报告加速比或全面视觉优势。
- V3/V4 的 9 对匿名 PNG 复审为 **5 对平局、4 对偏好 V4、0 对偏好 V3**：普通/无碰撞图保持，长标签和密集 n 压力例改善。因此采纳“仅碰撞触发、信息守恒、残余问题明确失败”的规则，而不是宣称所有图都变好。
- 独立三臂匿名评审覆盖 10 组、30 张 PNG：**8/8 非热图均为 A > B > V5；2/2 热图为 A = V5**，B 仅在热图获低置信度轻微偏好。三臂 FigureSpec、plot data、statistics、visual ledger、accessibility、合同和图注一致；但 A 的 semibold 在当前环境实际映射为 weight **700**，C03 轴高度变化为 **-7.070664%**，所需 clean-Linux C03/C06 实验因环境不可用而未完成。按预定规则最终**不采用 A** 的 semibold 标题与开放 top/right spines，恢复 V4 renderer；8/8 只是单评审、单 Windows 环境和既定图组的有限偏好，不构成统计显著性、普遍美学或官方提分证明。

上述结果只支持所测场景下的工程质量、复现能力和有限视觉选择，不预测官方成绩，也不把图件一致性解释为实验或因果有效性。

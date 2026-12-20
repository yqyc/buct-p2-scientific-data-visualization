# Scientific Data Visualization Skill（V3 公开提交候选）

> **状态声明：**本目录是在八文件本地冻结候选之外单独建立的公开版本，仅加入真实 `GITHUB_URL.txt` 并调整本状态说明。用户已明确授权更新原公开仓库并创建一次 V3 正式 Attempt；实际公开 commit、提交回执和最终评分以项目 `execution/` 中的 V3 记录为准。V2 的官方成绩 **79.3333/100** 仅作历史基准，不是 V3 成绩，也不能证明 V3 提分。

## 好任务

科研图常见的高风险问题不是缺少绘图函数，而是任务要求、数据口径、统计定义、视觉编码和导出文件之间失去对应关系：均值与误差棒可能来自不同样本，图中类别可能被静默删去，颜色与图例可能不一致，位图可能尺寸或分辨率不合要求，图件也可能无法由交付代码复跑。

本作品将任务限定为“从实际 CSV、无表头文本或只读 SQLite 查询生成可核验科研图，并保留逐元素证据”。目标是让复核者能够从源行重新计算统计值、检查每个视觉元素、运行同一代码并审核真实导出文件，而不是只阅读一段绘图建议或一张无法追溯的图片。V3 增加任务来源可追溯的机械 acceptance 断言，但不把所写断言等同于任意自然语言理解或完整科学验收。

## 好作品

### 触发与输入

当任务要求科研数据图、图注、误差棒或统计标注、数据到图件一致性检查、300 dpi 位图、可编辑 SVG 或 PDF 导出时使用。纯数据清洗、论文写作、装饰性图像生成和未经定义的统计推断不属于本 Skill 的触发范围。

运行前读取实际 `case.json`、`task.md`、数据字典和材料；若平台另外提供 `environment/resources.yaml`，再读取该外部环境元数据。它不是八文件 Skill 包内的组成文件。FigureSpec 明确记录来源、字段、单位、过滤、缺失值处置、统计定义、编码、图注、物理尺寸和导出规格。原始数据不修改；不静默抽样、去重、删除离群值或进行 Top-N 截断。

### 任务转写与 acceptance 终门

每个含 `figures` 的完整 FigureSpec 必须有 `acceptance.version="scientific-viz-acceptance/v1"` 和非空 `requirements`；旧完整 spec 缺少它时，`plan/render/audit` 以 `REQUIREMENTS_MISSING` 阻断。只有 sources-only 的 `profile` 可以不写 figures/acceptance。

Agent 必须对照**本次实际 task、case、数据字典和材料**逐项转写，不得从当前渲染输出反向学习 `const`、样本数或顺序，也不得把 placeholder 当作真实期望值。每项包含唯一 `id`、安全输出相对 `path` 和人工追溯用 `source.document/quote`；所有项均为 mandatory，未知字段拒绝。quote 不驱动计算、不证明转写完整，也不会自动把 task 原文纳入哈希链。

两种只读断言为：

- `json_schema`：以 RFC 6901 pointer 选择 JSON 值，再使用与 output contract 共享的受限 JSON Schema 检查器；支持 `prefixItems/items`，不支持远程 `$ref`、组合 schema、表达式、浮点容差或无序 keyed-set。
- `svg_text`：在 FigureSpec 已声明 SVG 的单个 editable `<text>` 节点（含 tspan 的 `itertext()`）内检查大小写敏感子串；不跨节点拼接、不折叠空白、不做 Unicode 规范化/OCR，也不据此证明可见、未裁切、无碰撞或 PNG/PDF glyph 正确。

`effective_required_files = 原 output_contract.required_files ∪ 所有 acceptance.path`，统一影响 `agent_required`、deliverable selector、`required_not_enumerated` 和 audit 文件存在性；`maxItems` 仍只限制公开枚举。acceptance-only Agent 文件不会由 renderer 伪造，也不会仅因被引用就进入生成文件 manifest。

### 显式类别顺序与任务转写

`scatter/line/boxplot` 支持可选 `group.order`，`bar` 支持可选 `category.order`。值必须是非空数组，每项为不重复的非空白字符串；在显式 filters 和获授权的 invalid/category exclusions 之后，声明列表必须与**实际 observed 类别集合精确一致**。少列、额外加入、重复或类型错误均以 `CATEGORY_ORDER` 阻断，不静默补项、制造空图例或删数据。未声明时保留历史字母排序且不生成空 `order` 字段；顺序不是过滤器，也不授权重排原始散点/折线点。line categorical-x 仍为首次观察顺序，没有新增 `x.order`。

任务明确规定类别顺序时，必须把它转写进对应字段，而不是依赖字母排序或从当前输出反推。acceptance 可用 `const` 固定规格声明，并以精确长度 `prefixItems` 固定统计 `groups` 的逐位置类别及所需数值；规格声明、统计顺序和实际图例/tick 顺序是三层事实，`svg_text.contains` 不证明节点顺序，仍需独立 SVG 结构顺序检查与最终 PNG 目检。任务没有明确顺序时不虚构该字段或断言。

所有非空白类别名均按字面值处理，`__all__` 及其他下划线开头名称不是保留字。真实分组中的 `__all__` 在点、统计、ledger、图例和箱线图 tick 中保持原样；无 `group` 时才沿用既有的 `All` 公共显示与内部兼容行为。下划线类别不会被 Matplotlib 自动图例发现静默隐藏，必要时使用显式 artist/label 绑定。

### 调用与阶段语义

```bash
python <skill-dir>/scripts/scientific_viz.py profile --case <actual-case.json> --spec <work-directory>/figure_spec.json
python <skill-dir>/scripts/scientific_viz.py plan --case <actual-case.json> --spec <work-directory>/figure_spec.json
python <skill-dir>/scripts/scientific_viz.py render --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <new-empty-output>
python <skill-dir>/scripts/scientific_viz.py audit --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <candidate-output>
```

`profile` 只读输出实际源数据画像。`plan` 复用真实准备、合同投影和清单选择逻辑，列出有效映射、缺失结果字段、额外 `agent_required` 文件、预测交付清单和逐项 `acceptance.results`。可求值失败令 `render_ready=false` 并非零退出；真实 SVG、最终 result、provenance 和 Agent 文件可标为 `not_checked/deferred`，这不是通过。两者均只写 stdout，不创建输出目录，也不替代真实渲染、审核和视觉检查。

`render` 先执行同一内存终门前检查，再在 staging 中导出、重读真实 JSON/SVG 并复检；已执行失败会清理 staging 且不提交 output。最终 result 和 Agent 文件仍可 deferred，因此成功提交的 render 仍是 provisional `partial`，不表示 acceptance 全部通过。

`audit` 在源数据重载与重算、required files、真实导出、fresh rerender、manifest 和 success-candidate output contract 之后执行最后的 `task_requirements`。最终成功不允许 deferred；失败写逐项 acceptance 报告并降级 result。相同成功或失败审核的 validation bytes 确定一致，不同既有报告不覆盖。

### 图型、窄栏布局与灰度热图

支持 `scatter`、`line`、`bar`、`histogram`、`boxplot` 和 Pearson `heatmap`。CSV 适配器支持有/无表头、显式列名、分隔符、缺失标记和过滤；SQLite 使用只读、query-only 连接，仅接受单条 `SELECT` 或 `WITH ... SELECT`。

`bar` 明确区分 SD、SE 与无误差棒并记录 ddof，默认在图上标注各类别 n；直方图保留 bin 成员并显示 n/bin/计数或密度定义；箱线图保留四分位数、须和离群点源行，并在图内给出须定义和各组 n；热图采用 pairwise-complete Pearson r，记录每个单元的精确 n，在计算前缩放以避免极端有限值溢出。

散点默认 alpha=0.60，不抽样、不去重、不抖动或改坐标；结构化结果与图注记录全局、组内和跨组的精确重合统计。所有散点显示总 n，存在重合时增加唯一坐标数和单点最大行数。`export.placement_width_in` 将实际下游放置宽度及缩放后字号纳入审核，显式声明且等效字号低于 7 pt 时阻断。

V3 在 `placement_width_in <= 4.0` 时直接按真实目标尺寸重排：用实际字体测量换行标题、副标题、轴标题和热图刻度，不缩字号、不截断，也不是先画宽图再缩小。分组散点/折线先测四个图内角；四角均碰撞后依次测量 figure-level `outside lower center`、`outside center right`，只接受完整在画布内、与数据零碰撞且保留足够 axes 面积的候选，否则明确失败。本地窄 Wine 实测采用的是底部图外图例；这不保证任意右置或密集布局成功。

窄热图采用横向色条和 `aspect="auto"`，保留数值 r/n。普通宽度热图先尝试不换行的历史布局。最终几何实际 tick 碰撞，或首次文字 fit 在碰撞测量前抛出 `LAYOUT_CLIPPED`，都进入同一恢复请求：放弃尚未导出的 figure，从未改变的 prepared 数据在稳定初始几何干净重建一次。早期裁切转换只适用于尚未恢复的普通宽度热图；窄图、已恢复图、非热图及其他错误码均不误转。恢复最多一次，残余裁切/碰撞/其他几何错误仍明确阻断，不承诺任意极端输入都能成功。**所有宽窄热图**最终都检查相邻 tick 碰撞、逐格 annotation 是否越出本格及固定画布文字边界，对应 `LAYOUT_TICK_COLLISION`、`LAYOUT_CELL_TEXT_OVERFLOW` 和 `LAYOUT_CLIPPED`；不靠缩字号、旋标签、删变量或截断文字伪造成功。本地无碰撞字节保持与 C04 碰撞修复也仅覆盖报告所列场景。4.0 英寸是实现分支门控而非期刊标准。

热图使用固定 `[-1,1]` norm 的 `cividis`，色条明确写 `Pearson r: dark=-1, light=+1`，即低值深、高值浅；有符号 r 和 n 仍直接印出。逐格注释通过 Matplotlib `bytes=True` 取得量化 RGB8 背景，按 sRGB 相对明度计算黑/白对比度、选择较大者并记录两个候选及所选比值，不再用未量化浮点色图近似证据。本地 257 点灰度方向检查和选定宽/窄图目检只是限定证据，**不是 CVD 认证、完整 WCAG 合规、所有打印/显示设备保证或独立视觉验收**。

### 输出、复跑与恢复

输出包括实际 PNG/SVG/PDF、独立图注、`plot-data.json`、`statistics.json`、逐元素 `visual-ledger.json`、来源哈希与环境、运行日志、无障碍说明、输入快照、规范与代码副本、复跑记录和证据 manifest。

`code/scientific_viz.py` 与 `code/reproduce.py` 是同一实际渲染器的逐字节副本；复跑入口不会换成另一套视觉实现。审核重新加载源数据、重算结构化结果、核对 manifest 和合同、重开导出文件，检查当前 Matplotlib Type42 PDF 的 FontFile2/ToUnicode 资源链，并在临时目录重新渲染后逐字节比较图件。

`result.json` 按原始 `output_contract` 投影，支持严格 `additionalProperties:false`、字段别名、状态枚举和 `deliverables` 数量边界。所有有效必需文件始终逐项审核；公开清单受 `maxItems` 限制时按固定优先级保留完整图件组，不减少实际文件或证据。

固定内建产物使用跨平台一致的精确保留拼写：`Result.json` 不能替代 `result.json`。公共路径组件还统一拒绝冒号/NTFS ADS、尾随点或空格、ASCII 控制字符、Windows 禁止字符及 device basename，避免把宿主相关身份当作可移植文件。required/acceptance 及其 effective union 内部，以及它们与动态 figure/caption/source snapshot 之间，不同拼写的 casefold 冲突均阻断；合并 effective union 时精确重复只保留一个义务，不做小写磁盘查找。`plan/render/audit` 递归检查完整 spec 与原始 inline/external contract 的键、嵌套容器和字符串，阻断 Windows/UNC/POSIX 机器绝对路径以及大小写不敏感的 `file:/`、`file://`、`file:///` 等 file URI；render 在 staging 前以 `ABSOLUTE_PATH_OUTPUT` 失败，诊断将完整 URI token 脱敏为 `<file-url>`。acceptance 的 RFC 6901 pointer 是唯一复制 spec 的语法例外，科学 source snapshot 原始字节是独立数据例外，不能事后清洗 spec/contract 副本而破坏哈希绑定。这些规则不证明已覆盖全部短文件名、Unicode 规范化或链接别名。

最终 `result.json` acceptance 读取内存中的 success candidate，不回退到审核前的磁盘旧 result。非冲突终态提交把 `result.json + validation.json` 作为带回滚的应用层小事务：先保存两份旧字节/不存在状态，逐文件原子替换，任一写失败或两次写之间中断时尽力恢复并核验两份旧状态；可恢复写失败报 `TERMINAL_WRITE`，回滚失败继续尝试另一文件、尽力写非 success result 并报 `TERMINAL_INTEGRITY`。这不是文件系统跨双文件原子提交，也不承诺硬断电或无法执行回滚代码的 abrupt kill 后恢复。不同的既有 `validation.json` 仍不覆盖。

若只因额外有效必需文件（包括 acceptance-only Agent 文件）或合同允许编辑的自由文本缺失而审核失败，先把失败 `validation.json` 移到 output 外的 audit-history，再补真实内容并在原 output 重审。若 case、FigureSpec/acceptance、source 或 renderer 改变，哈希证据已失效，必须保留旧候选并在新空目录 render；不得删除或覆盖不同失败报告来绕过终门。

完整接口见 `references/figure-spec.md`；可直接运行、acceptance 来自示例 task 的合成数据示例见 `examples/minimal-example.md`。

### 依赖与限制

运行依赖为 Python 标准库、NumPy、Matplotlib 和 Pillow，使用 Agg 后端；实测版本为 Python 3.12.14、NumPy 2.5.3、Matplotlib 3.11.2、Pillow 12.3.0。唯一运行脚本为本包 `scripts/scientific_viz.py`，第三方包来源为各自的官方 Python 包发行版。平台运行使用实际预装版本；若平台另外提供 `environment/resources.yaml`，用它核对外部环境，但该文件不在八文件 Skill 包内。已验证环境无需联网或安装；独立本地环境若缺包且允许安装，可执行 `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`。其他版本未认证逐字节一致。

字体必须实际存在并覆盖图中字符；默认使用 Matplotlib 的 DejaVu Sans，中文或特殊字符通过 `export.font_families` 声明真实安装的回退字体，缺字警告会阻断。资源包不携带私有路径、账号凭证或预下载正式案例。

JSON Schema 仅支持文档列出的子集，未知约束明确失败。字节级复现要求相同渲染器、依赖版本和字体环境。审核和 acceptance 不证明任意自然语言完整理解、独立统计实现验证、实验设计、因果关系、完整 WCAG/CVD、所有查看器的 PDF 字体嵌入或任何未指定期刊的投稿合规。XLS/XLSX 等未内置适配器需要实际可用的提取工具，否则交付部分结果并说明阻断原因。

## 本地候选能力与限定证据（非官方结论）

最终本地渲染器 SHA256 为 `a2fb6f5c0a11f29d94838c95cdf0446be5946416e9ad6f604bbef82f502fb34f`。以下数字只对应这一脚本及项目 `validation/v3/` 中保留的实际记录，不把早期哈希、隔离实验或执行者自述合并成新的通过结论。

- **完整回归与对抗清零：** 主目录统一发现运行 **142/142** 通过，耗时 799.722 秒，日志为 `validation/v3/test-integration/final-142-stderr.log`。独立清零复审关闭 NTFS ADS 终态旁路、`file:/` 泄露、真实 `__all__` 类别身份、普通热图碰撞恢复及早裁切入口；其 139 项复核全部通过，48 组热图默认/稳定初始恢复对照均完成，没有“恢复可行而默认失败”的剩余配置。极端失败用例仍保持失败，未为清零改判成功。
- **四个真实案例：** Iris、Wine、Concrete、Iris-SQLite 均重新执行 profile/plan/render/audit/repeat 及交付代码 replay；**44/44 acceptance、108 个 required、112 个输出文件、112/112 repeat、112/112 replay、2593 项独立统计断言**通过。与前一冻结科学结果相比，30/30 图件和8/8科学表一致；10张彩色和10张灰度最终图均实际读取检查。证据位于 `validation/v3/release-final-cases/`。
- **六例压力：** 当前完整任务 **6/6**，缺文件、错误 schema 与恢复路径按预期工作，C04 所测碰撞/overflow 为0，C05 图例碰撞为0；两个全新 run 的最终输出 **116/116** 一致，六图均实际目检。与上一版的科学表/图件/图注为 **29/31**、PNG 为 **5/6** 字节一致，差异仅为 C04 PNG/SVG。专项审查确认两版科学数据、文字节点和零碰撞几何一致，允许将这两个文件列为已审查的布局例外；原历史字节门槛仍保留为未通过，不改写成31/31。证据位于 `validation/v3/release-final-stress/` 及 `C04_DIFF_REVIEW.md`。
- **未见任务与最小示例：** V2 和旧 V3 首次冷启动均因不能表达指定类别顺序而 partial；加入通用 `group.order` 后，第二个全新 V3 代理从零完成同一任务，独立评审为 complete。最终哈希同规格复验为 **12/12 acceptance、26/26 replay**，但不冒充第三次 fresh-Agent 试验。最小示例在最终哈希上完成 profile/plan/render/audit/repeat/replay，**3/3 acceptance、20/20** 文件一致。证据位于 `validation/v3/cold-start/independent-review/`、`release-final-cold/` 和 `release-final-smoke/`。
- **范围限制：** 上述验证覆盖当前 Windows、Python/NumPy/Matplotlib/Pillow 与字体环境。机械 acceptance 不等于任意自然语言完整转写；统计与视觉检查不证明实验/因果有效性、完整 WCAG/CVD、所有 PDF 查看器或未指定期刊合规。跨平台路径检查也未认证所有短文件名、Unicode 规范化、链接或并发别名，终态回滚不覆盖硬断电和强杀。

**V2 官方 79.3333/100 仅为历史基准；V3 的公开 commit 与正式提交状态以项目执行记录为准。当前没有 V3 官方分数或官方提分预测。** 完整验证汇总见项目 `V3_VALIDATION.md`；八文件本地冻结候选保持不变。

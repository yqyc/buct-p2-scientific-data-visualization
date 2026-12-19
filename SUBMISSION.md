# Scientific Data Visualization Skill

## 好任务

科研图常见的高风险问题不是缺少绘图函数，而是数据口径、统计定义、视觉编码和导出文件之间失去对应关系：均值与误差棒可能来自不同样本，图中类别可能被静默删去，颜色与图例可能不一致，位图可能尺寸或分辨率不合要求，图件也可能无法由交付代码复跑。

本作品将任务限定为“从实际 CSV、无表头文本或只读 SQLite 查询生成可核验科研图，并保留逐元素证据”。目标是让复核者能够从源行重新计算统计值、检查每个视觉元素、运行同一代码并审核真实导出文件，而不是只阅读一段绘图建议或一张无法追溯的图片。

## 好作品

### 触发与输入

当任务要求科研数据图、图注、误差棒或统计标注、数据到图件一致性检查、300 dpi 位图、可编辑 SVG 或 PDF 导出时使用。纯数据清洗、论文写作、装饰性图像生成和未经定义的统计推断不属于本 Skill 的触发范围。

运行前读取实际 `case.json`、`task.md`、数据字典、材料和 `environment/resources.yaml`。FigureSpec 明确记录来源、字段、单位、过滤、缺失值处置、统计定义、编码、图注、物理尺寸和导出规格。原始数据不修改；不静默抽样、去重、删除离群值或进行 Top-N 截断。

### 调用

```bash
python <skill-dir>/scripts/scientific_viz.py profile --case <actual-case.json> --spec <work-directory>/figure_spec.json
python <skill-dir>/scripts/scientific_viz.py plan --case <actual-case.json> --spec <work-directory>/figure_spec.json
python <skill-dir>/scripts/scientific_viz.py render --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <new-empty-output>
python <skill-dir>/scripts/scientific_viz.py audit --case <actual-case.json> --spec <work-directory>/figure_spec.json --output <candidate-output>
```

`profile` 只读输出实际源数据画像；`plan` 在导出前复用真实准备与合同选择逻辑，列出有效映射、缺失结果字段、额外 `agent_required` 文件和预测交付清单。两者均只写 stdout，不创建输出目录，也不替代真实渲染、审核和视觉检查。

支持 `scatter`、`line`、`bar`、`histogram`、`boxplot` 和 Pearson `heatmap`。CSV 适配器支持有/无表头、显式列名、分隔符、缺失标记和过滤；SQLite 使用只读、query-only 连接，仅接受单条 `SELECT` 或 `WITH ... SELECT`。

`bar` 明确区分 SD、SE 与无误差棒并记录 ddof，默认在图上标注各类别 n；直方图保留 bin 成员并显示 n/bin/计数或密度定义；箱线图保留四分位数、须和离群点源行，并在图内给出须定义和各组 n；热图采用 pairwise-complete Pearson r，记录每个单元的精确 n，在计算前缩放以避免极端有限值溢出，并按实际单元格背景逐格选择对比度更高的黑/白注释。

散点默认 alpha=0.60，不抽样、不去重、不抖动或改坐标；结构化结果与图注记录全局、组内和跨组的精确重合统计。所有散点显示总 n，存在重合时增加唯一坐标数和单点最大行数；分组散点/折线图通过实际图元碰撞测量选择图例位置，导出前检查文字边界并修复或明确阻断裁切。`export.placement_width_in` 将实际下游放置宽度及缩放后字号纳入审核，显式声明且等效字号低于 7 pt 时阻断。

### 输出与复跑

输出包括实际 PNG/SVG/PDF、独立图注、`plot-data.json`、`statistics.json`、逐元素 `visual-ledger.json`、来源哈希与环境、运行日志、无障碍说明、输入快照、规范与代码副本、复跑记录和证据 manifest。

`code/scientific_viz.py` 与 `code/reproduce.py` 是同一实际渲染器的逐字节副本；复跑入口不会换成另一套视觉实现。审核重新加载源数据、重算结构化结果、核对 manifest 和合同、重开导出文件，检查当前 Matplotlib Type42 PDF 的 FontFile2/ToUnicode 资源链，并在临时目录重新渲染后逐字节比较图件。

`result.json` 按原始 `output_contract` 投影，支持严格 `additionalProperties:false`、字段别名、状态枚举和 `deliverables` 数量边界。必需文件始终逐项审核；公开清单受 `maxItems` 限制时按固定优先级保留完整图件组，不减少实际文件或证据。

完整接口见 `references/figure-spec.md`；一个明确标注为合成数据的调用示例见 `examples/minimal-example.md`。

### 依赖与限制

运行依赖为 Python 标准库、NumPy、Matplotlib 和 Pillow，使用 Agg 后端；实测版本为 Python 3.12.14、NumPy 2.5.3、Matplotlib 3.11.2、Pillow 12.3.0。唯一运行脚本为本包 `scripts/scientific_viz.py`，第三方包来源为各自的官方 Python 包发行版。正式运行优先使用 `environment/resources.yaml` 中实际列出的平台预装版本，无需联网或安装；独立本地环境若缺包且允许安装，可执行 `python -m pip install numpy==2.5.3 matplotlib==3.11.2 pillow==12.3.0`。其他版本未认证逐字节一致。

字体必须实际存在并覆盖图中字符；默认使用 Matplotlib 的 DejaVu Sans，中文或特殊字符通过 `export.font_families` 声明真实安装的回退字体，缺字警告会阻断。资源包不携带私有路径、账号凭证或预下载正式案例。

JSON Schema 仅支持文档列出的子集，未知约束明确失败。字节级复现要求相同渲染器、依赖版本和字体环境。审核不证明实验设计、因果关系、完整 WCAG、所有查看器的 PDF 字体嵌入或任何未指定期刊的投稿合规。XLS/XLSX 等未内置适配器需要实际可用的提取工具，否则交付部分结果并说明阻断原因。

## 好效果

本地 V2 候选渲染器 SHA256 为 `0ea940625b05c878235410905dc878f530fa1633529462917f0e76584e309ea9`。已完成以下验证：

- 主代理运行 56 项回归测试全部通过，覆盖六种图型、只读画像与交付预检、真实导出、严格合同、重复/缺失条目、同步篡改哈希、SQL 只读、路径逃逸、无效日期、空图、极端浮点、字体覆盖、类别拥挤、图例碰撞、文字边界、统一复跑入口及清单数量边界。
- 完整 UCI Iris（150 行）、Wine（178 行）、Concrete（1030 行）和由真实 Iris 派生的 SQLite 案例均完成首次与重复审核。四个最终目录共 10 张图、30 个 PNG/SVG/PDF 和 10 份图注；108 个必需文件全部存在，四例 `plan` 预测均与实际文件及公开交付投影一致。10 张彩色 PNG 已逐张独立目检；最终候选的30个图件与目检版本逐字节相同。灰度热图仍须依靠印出的数值和正负号辨别方向，未宣称完整灰度、CVD 或 WCAG 认证。
- 同一模型的三个新代理分别在不使用 Skill、使用 V1、使用 V2 的条件下完成相同的 Wine 柱状图和散点任务，不能查看彼此或历史答案。基线两例通过，墙钟时间 659.834 秒；V1 柱状图通过、散点因 `groups` JSON 结构不符记为部分完成，墙钟时间 786.987 秒；初始 V2 结果类型相同，墙钟时间 601.929 秒。单次且计时边界不完全一致，不能据此推断稳定效率或普遍质量排序。
- 独立复核从源数据重算均值、样本 SD 和分组 n，实际打开七张对照 PNG，并在临时目录运行七份真实 `reproduce.py`。对照发现 V1/V2 共有的散点 `groups` 结构缺陷后，V2 改为自描述的 `category/n` 记录数组；修复版散点通过独立结构核对、渲染和两次审核，图件及逐行点数据未改变。该修复版不补造新的对照墙钟时间。

以上是本地验证结果，不是组织方固定案例、官方评分或正式性能增益。V1 的正式成绩为 74/100；V2 已公开，正式提交与成绩以平台记录为准，本地结果不冒充官方分数。

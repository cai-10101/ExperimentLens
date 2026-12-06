# 核心数据层、公共接口与集成设计（成员 A）

本文记录 A 的原始核心架构职责，以及当前分工下继续负责的公共接口、ZIP 证据包联调和最终发行核对。B 的 JSON 连接器与 C 的分析、CLI 原始模块分别见 `JSON_CONNECTOR.md`、`ANALYSIS_AND_CLI.md`。本轮五项升级的首版已在主线实现；下文的 B、C 修复和测试是后续责任分配，不表示他们已完成或审查了这些改动。

## 数据流与边界

`路径 → 注册表选择连接器 → load(source) → list[ExperimentRecord] → C 的分析模块`。A 负责模型、CSV、注册与调度；B 独立发布 JSON 连接器；C 实现可比性判断、指标分析、CLI 和报告。导入层只校验单条记录的数据合法性，不判断不同实验是否可比较。

## 公共数据模型

从 `experimentlens` 导入 `ExperimentRecord`。字段为 `experiment_id: str`、`model: str`、`dataset: str`、`task: str`、`split: str`、`metrics: dict[str, float]`、`config: dict[str, Any]`、`source: str`。前五项及 `source` 必须是非空字符串，保存前会去除首尾空白；`metrics` 至少有一个名称非空的有限数值指标，指标名同样去除首尾空白，归一化后重名会报错；`config` 是对象，缺省为空对象。连接器创建记录时负责填写实际来源路径。跨实验的指标含义是否一致及优化方向由 C 确定。

## Connector 契约（交给 B）

公开协议 `ExperimentConnector` 有 `name: str`、`extensions: tuple[str, ...]` 和 `load(source: str) -> list[ExperimentRecord]`。扩展名须为带点号的小写字符串，例如 `(".json",)`；`name` 须与包入口点名称相同。`load` 必须返回非空记录列表；遇到无效数据应抛 `DataValidationError`，不可读取的文件抛 `InputError`。不要让解析失败变成空列表或伪造记录。B 的包只依赖 `experimentlens` 公共导出。

独立包在自己的 `pyproject.toml` 中声明：

```toml
[project.entry-points."experimentlens.connectors"]
json = "b_package.connector:JsonConnector"
```

其中 `JsonConnector` 是无需参数即可实例化的类，`name = "json"`、`extensions = (".json",)`。核心使用 Python 包元数据自动发现，安装插件后不需要修改核心源码。重复名称或扩展名会在注册时报错；插件加载失败会报 `ConnectorRegistrationError`。

## 导入接口（交给 C）

`load_experiments(paths: list[str], *, disabled_connectors: set[str] | None = None) -> list[ExperimentRecord]`。支持文件和递归目录；返回扁平记录列表。同一次导入中 `experiment_id` 必须唯一，重复时会指出 ID 与冲突的来源文件。`disabled_connectors={"json"}` 可禁用 JSON 插件，独立 CSV 导入仍可运行。若目录包含 JSON，但 JSON 连接器缺失、禁用或损坏，整个导入会报错，以免调用方误以为拿到了完整目录结果；此时可单独指定 CSV 文件或 CSV 专用目录。核心不调用 C 的分析函数，也不输出报告。

公共异常根类是 `ExperimentLensError`。`InputError` 表示路径或文件读取失败；`DataValidationError` 表示内容无效；`ConnectorNotFoundError` 表示文件格式没有可用连接器；`ConnectorRegistrationError` 表示插件契约或发现失败；`ConnectorExecutionError` 表示插件运行异常。调用方可以捕获根类给用户友好反馈，也可以按子类区分处理。任何文件失败都会中止整次导入，避免得到不完整结果。

## 联调结论与接口演化

独立 JSON 包已按本契约接入，C 的分析器直接消费 CSV 与 JSON 产生的统一记录。当前主线已验证插件安装、禁用、混合输入按 `f1` 严格比较，以及 Markdown、CSV、HTML 报告导出。若后续需要扩展字段，应先共同修订公共契约，再更新连接器、分析模块和契约测试。

## 当前公共接口与模块交接

升级后的主流程是 `CSV/JSON 实验记录或逐样本预测 → ExperimentRecord → 基础指标与可选 MCC → 核心可比性与可选元数据审计 → AnalysisResult → Markdown/CSV/HTML、可选 LaTeX 与 ZIP 证据包`。`ExperimentRecord.evidence` 为可选映射；`AnalysisResult` 汇集指标计算、审计、Baseline 差值和配置差异。原始字段和导入调用保持兼容。

`extensions.py` 公开四种可选扩展协议：`MetricCalculator.calculate(counts)`、`ExperimentValidator.validate(records, comparability)`、`ReportExporter.export(analysis, destination)`、`ExperimentBundle.create(analysis, destination, overwrite=False)` 及 `verify(archive)`。相应入口点组为 `experimentlens.metrics`、`experimentlens.validators`、`experimentlens.exporters`、`experimentlens.bundles`。A 协调公共对象和错误边界：接口变更先明确输入、输出和失败语义，再由 B、C 更新各自模块及契约测试，最后检查组合安装与禁用场景。接口协调不代替 B、C 的代码所有权或真人 Review。

## A 当前负责的 ZIP 证据包

`plugins/evidence_bundle/` 是独立的 ZIP 插件。它从同一个 `AnalysisResult` 生成 `experiments.json`、`report.md`、`report.html` 和 `manifest.json`；清单为前三个文件记录 SHA-256。归档只含选中实验的记录、计算结果、审计结论和生成报告，不打包原始数据、模型权重或训练环境。创建时默认拒绝覆盖已有 ZIP；校验时不解压，检查成员名单、重复名、路径、符号链接、大小、清单结构和摘要。校验通过仅表示包内字节完整，不能证明实验可重现。

A 继续负责 ZIP 生成和校验的失败边界、CLI `--bundle` / `--verify-bundle` 联调，以及与 B 的指标和审计结果、C 的报告结果在同一份归档中的一致性。若未来改动归档 schema，应同步修改插件、验证器、文档和旧包兼容策略。

## 完整流程与最终发行核对

A 负责在干净环境中从当前提交安装核心与五个独立插件，依次验证 CSV 基础流程、CSV+JSON 混合输入、逐样本指标、MCC、审计、Baseline、Markdown/CSV/HTML、LaTeX、ZIP 创建与校验，并覆盖插件缺失或禁用、输入错误和输出路径冲突。各模块的定向回归由对应负责人提交，A 再做跨模块联调。

最终发行核对包括源码提交、适用的 Tag、六个 wheel、示例、许可证、README、发行 ZIP、SHA-256 和全新目录解压自检。当前 `v0.1.0` Tag 仍指向旧提交，不能据此声称它对应当前主线；新 Tag 应在最终成员信息、真人 Review 和发行检查完成后由团队按课程要求决定。A 在设计文档中记录真实验证结果，不代替 B、C 编写个人工作或审查记录。

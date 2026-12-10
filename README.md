# ExperimentLens

**零外部依赖、插件化扩展的模型实验记录分析与可信对比工具**

[![Python >= 3.10](https://img.shields.io/badge/Python-%E2%89%A53.10-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Runtime: Stdlib Only](https://img.shields.io/badge/Runtime-Pure%20Stdlib-brightgreen.svg)](#核心架构与扩展开发指南)
[![Repo](https://img.shields.io/badge/GitHub-cai--10101%2FExperimentLens-181717.svg)](https://github.com/cai-10101/ExperimentLens)

ExperimentLens 面向需要整理多轮模型实验的开发者与研究人员：通过统一数据模型汇总本地分散的 CSV、可选 JSON 及逐样本预测结果，严格检查任务/数据集/划分的可比性与证据完整性，最终生成口径一致的 Markdown、全精度 CSV、离线交互 HTML 报告及可选 LaTeX 表格与 SHA-256 证据包。

- **纯标准库核心**：核心包零第三方运行时依赖，未安装任何插件即可独立运行 CSV 分析与报告导出。
- **零侵入插件机制**：基于 Python `importlib.metadata.entry_points` 与 `typing.Protocol` 实现五大扩展点，安装/禁用插件均无需修改 `src/experimentlens/`。
- **跨格式数据同源**：所有内置及插件产出共享同一 `AnalysisResult`，保留完整浮点精度、智能识别指标优化方向（如 `loss` 越低越好）并拦截输入文件覆盖风险。
- **可核验与完整测试**：支持逐样本重算核验与防篡改 ZIP 清单，仓库配套 70 项自动化测试、敏感性抓错脚本及 GitHub Actions CI。

---

## 目录

- [用户、场景与能力边界](#用户场景与能力边界)
- [快速开始](#快速开始)
- [核心架构与扩展开发指南](#核心架构与扩展开发指南)
- [测试、质量检查与 CI](#测试质量检查与-ci)
- [协作与贡献](#协作与贡献)
- [成员贡献与 AI 核验](#成员贡献与-ai-核验)
- [许可证与已知限制](#许可证与已知限制)

---

## 用户、场景与能力边界

**典型工作流**：研究人员已完成多轮模型实验，希望在本地 CLI 一键完成数据汇总、同口径排名、Baseline 差异分析与证据校验：

```text
输入 (CSV / JSON / 逐样本预测 CSV)
  ──▶ 核心导入与统一 ExperimentRecord
        ──▶ 可比性检查 / 逐样本重算 / 审计拦截 / Baseline 分析
              ──▶ 产出 (Markdown / 全精度 CSV / 离线交互 HTML / 可选 LaTeX & ZIP)
```

| 能力模块 | 类型 | 核心功能 | 触发/启用方式 |
| --- | --- | --- | --- |
| 模型/导入/分析/CLI | **核心内置** | CSV 导入、可比性检查、配置差异、排序、Baseline 比较、防覆盖输出保护 | 默认内置，无需插件 |
| MD / CSV / 交互 HTML | **核心内置** | 汇总对比报告、全精度无损导出、离线浏览器搜索/排序/切换 Baseline | 默认内置（`-o` / `--csv-output` / `--html-output`） |
| `json` (`experimentlens-json`) | **独立插件** | 解析单条/数组/嵌套 JSON，映射 `run_id`、`model_info.name`、`results.f1_score` | 安装后读 `.json` 自动触发 |
| `mcc` (`experimentlens-mcc`) | **独立插件** | 基于混淆矩阵 `TP/FP/TN/FN` 计算马修斯相关系数（MCC） | 安装后传 `--predictions` 自动触发 |
| `metadata` (`experimentlens-metadata-validator`) | **独立插件** | 校验 `evidence` 摘要（数据版本、样本清单、配置哈希、指标定义、commit） | 安装后每次分析自动执行 |
| `latex` (`experimentlens-latex`) | **独立插件** | 生成自动转义 `_ % & #` 等字符的 `.tex` 论文表格（无需本机 TeX） | 传 `--export latex=<path>.tex` |
| `zip` (`experimentlens-bundle`) | **独立插件** | 打包摘要、manifest 与逐文件 SHA-256 为 `evidence.zip` 并提供完整性校验 | 传 `--bundle` / `--verify-bundle` |

**明确不做什么**：
- 不执行模型训练、超参数搜索或在线上传；
- 不内置数据库、账户体系、Web 后台服务，也不连接任何外部 API（无需 API Key）；
- 不从已汇总指标反推样本级混淆矩阵；
- 静态 HTML 仅支持离线交互查看预计算结果（无法在网页端导入新数据）；ZIP 校验仅证明归档文件字节一致，不宣称能复现训练过程。

---

## 快速开始

### 环境要求

- **Python >= 3.10**（仓库根目录运行以下所有命令；若直接运行预构建发行物，请参见交付包并列目录的 `../release/RELEASE.md`）。

### 1. 基础闭环（仅核心包，无插件）

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e .

experimentlens examples/experiments --sort-by f1 \
  -o ./out/csv-report.md \
  --csv-output ./out/csv-summary.csv \
  --html-output ./out/csv-report.html
```

- **预期结果**：命令返回退出码 `0`；两份 CSV 均为 `Dataset_A / classification / test`，`f1` 排名为 `exp_002 (0.81) > exp_001 (0.77)`，差值 `0.04`。双击打开 `./out/csv-report.html` 即可离线检索、排序与切换 Baseline。
- **无安装开发运行**：`PYTHONPATH=src python -m experimentlens examples/experiments --sort-by f1`（Windows PowerShell：`set PYTHONPATH=src` 或 `$env:PYTHONPATH="src"`）。

### 2. 接入独立扩展（不修改 `src/experimentlens/`）

```bash
# 安装独立 JSON 连接器插件并运行混合对比
python -m pip install -e plugins/json_connector
experimentlens examples/experiments plugins/json_connector/examples/nested.json \
  --sort-by f1 --strict-comparability \
  -o ./out/mixed-report.md \
  --csv-output ./out/mixed-summary.csv \
  --html-output ./out/mixed-report.html

# 禁用 JSON 插件后，显式指定 CSV 仍可安全回退（若仍传入 JSON 则报错，绝不静默跳过）
experimentlens examples/experiments/exp_001/metrics.csv \
  examples/experiments/exp_002/metrics.csv --disable-connector json
```

- **预期结果**：混合对比共 3 条记录，`f1` 排名更新为 `exp_003 (0.86) > exp_002 (0.81) > exp_001 (0.77)`，极差 `0.09`。

### 3. 逐样本预测与完整扩展工作流

```bash
# 按需安装 MCC 指标、元数据审计、LaTeX 导出与 ZIP 证据包插件
python -m pip install -e plugins/mcc_metric -e plugins/metadata_validator \
  -e plugins/latex_exporter -e plugins/evidence_bundle

experimentlens --predictions examples/predictions/binary.csv \
  --baseline pred_001 \
  -o ./out/upgrade-report.md \
  --csv-output ./out/upgrade-summary.csv \
  --html-output ./out/upgrade-report.html \
  --export latex=./out/table.tex \
  --bundle ./out/evidence.zip

experimentlens --verify-bundle ./out/evidence.zip
```

- **预期结果**：`binary.csv` 统计为 `TP=2, FP=1, TN=2, FN=0`，计算 `Accuracy=0.8`、`Precision=2/3`、`Recall=1.0`、`F1=0.8` 与扩展指标 `MCC=2/3`；`--verify-bundle` 输出 `PASS`。若同时提供汇总指标与 `--predictions`，系统保留原汇总值并在差异时发出不一致提示。

### 输入格式与 CLI 参数速查

- **实验汇总 CSV**：必填列 `experiment_id,model,dataset,task,split` 与至少一列 `metric.<名称>`；可选 `config`（JSON 对象）与 `evidence`（JSON 对象，支持 `sample_manifest_sha256`、`dataset_version_sha256`、`evaluation_config_sha256`、`metric_definitions`、`git_commit`）；支持 UTF-8 / UTF-8 BOM。
- **实验 JSON（需 `json` 插件）**：支持单对象、非空数组及 `{"experiments": [...]}` 包装格式；嵌套格式将 `run_id` → `experiment_id`、`model_info.name` → `model`、`results.f1_score` → `metrics.f1`。
- **逐样本预测 CSV**：必填 `experiment_id,sample_id,y_true,y_pred,positive_label`（仅靠预测文件创建实验时还需 `model,dataset,task,split`）；二分类计算，分母为零时返回 `0`。

| 参数 / 机制 | 作用说明 |
| --- | --- |
| `--filter-dataset` / `--filter-model` / `--filter-task` / `--filter-source` / `--filter-id` / `--filter-config KEY=VAL` | 筛选输入实验（支持点号嵌套键如 `optimizer.learning_rate=0.01`） |
| `--sort-by <metric>` / `--direction <metric>=higher\|lower` | 按共有指标排序并指定优化方向（`loss`、`latency` 等默认越低越好） |
| `--baseline <exp_id>` / `--strict-comparability` | 计算相对 Baseline 差值（基线为 0 时相对变化标“未定义”）/ 严格拦截不可比实验 |
| `--disable-connector` / `--disable-metric` / `--disable-validator` / `--disable-exporter` / `--disable-bundle` | 按名称在发现阶段跳过指定插件（审计插件不可用或失败时标 `WARN`，不伪装 `PASS`） |
| **防覆盖保护与退出码** | 拦截输出覆盖输入文件（含软/硬链接）及输出相互冲突；退出码：`0` 成功，`2` 输入/校验/严格不可比/IO 错误，`3` 连接器或插件错误 |

---

## 核心架构与扩展开发指南

```text
ExperimentLens/
├── src/experimentlens/      # 核心包（model, errors, connectors, registry, importer, analyzer, reporter, predictions, audit, extensions, cli）
├── plugins/                 # 5 个独立可打包插件（json_connector, mcc_metric, metadata_validator, latex_exporter, evidence_bundle）
├── tests/                   # 核心测试、夹具（fixtures/probe_connector）与 integration_smoke.py
├── scripts/                 # 敏感性验证脚本（test_sensitivity.py）
├── examples/                # 内置 CSV 与逐样本预测样例
├── docs/                    # 系统设计文档（ExperimentLens.docx）与模块说明
└── .github/workflows/       # CI 流水线（core.yml, json-connector.yml, extensions.yml）
```

### 公开扩展点与协议契约

核心通过 [connectors.py](src/experimentlens/connectors.py) 与 [extensions.py](src/experimentlens/extensions.py) 定义协议，当前接口兼容范围为**核心 `0.1.x` 与插件 `0.1.x`**（变更公共字段或异常约定前需先更新契约与测试）：

| 扩展点分组 (`entry_points`) | 公开协议与签名 | 禁用参数 |
| --- | --- | --- |
| `experimentlens.connectors` | `ExperimentConnector`: `name`, `extensions`, `load(source: str) -> list[ExperimentRecord]` | `--disable-connector` |
| `experimentlens.metrics` | `MetricCalculator`: `name`, `calculate(counts: ConfusionCounts) -> dict[str, float]` | `--disable-metric` |
| `experimentlens.validators` | `ExperimentValidator`: `name`, `validate(records, comparability) -> list[AuditFinding]` | `--disable-validator` |
| `experimentlens.exporters` | `ReportExporter`: `name`, `export(analysis: AnalysisResult, destination: Path) -> Path` | `--disable-exporter` |
| `experimentlens.bundles` | `ExperimentBundle`: `name`, `create(analysis, destination, overwrite=False) -> Path`, `verify(archive) -> list[str]` | `--disable-bundle` |

### 如何编写并独立发布新插件

1. **实现公开协议**：在独立项目目录中编写实现类，确保实例 `name` 与入口点注册名一致，并按约定抛出 `ExperimentLensError` 子类或规范异常。
2. **声明依赖与入口点**：在插件独立的 `pyproject.toml` 中声明 `dependencies = ["experimentlens>=0.1,<0.2"]` 与对应分组，例如：
   ```toml
   [project.entry-points."experimentlens.exporters"]
   my_format = "my_plugin:MyExporter"
   ```
3. **独立打包、安装与核验**：
   ```bash
   python -m pip install build
   python -m build plugins/<plugin_dir>          # 核心包同样支持 python -m build .
   python -m pip install <dist_wheel>.whl
   ```
   - CLI 每次执行都会重新扫描 `entry_points`；对于长驻 Python 进程，安装或卸载插件后按需重启即可。接入后可通过 `git diff src/` 验证核心源码零改动。

详细架构图、流程图与接口边界请参阅：[系统设计文档 (ExperimentLens.docx)](docs/ExperimentLens.docx)、[核心设计说明](docs/CORE_DESIGN.md)、[分析与 CLI 说明](docs/ANALYSIS_AND_CLI.md)、[JSON 连接器设计说明](docs/JSON_CONNECTOR.md)。

---

## 测试、质量检查与 CI

### 本地完整检查命令（仓库根目录执行）

```bash
python -m pip install -e tests/fixtures/probe_connector
python -m compileall -q src tests plugins
python -S -m unittest discover -s tests -p "test_*.py" -v   # 隔离站点已装插件，纯测核心 34 项
python tests/integration_smoke.py
python plugins/json_connector/tests/installation_smoke.py absent

python -m pip install -e plugins/json_connector
python -m unittest discover -s plugins/json_connector/tests -v
python plugins/json_connector/tests/installation_smoke.py installed

python -m pip install -e plugins/mcc_metric -e plugins/metadata_validator \
  -e plugins/latex_exporter -e plugins/evidence_bundle
for package in mcc_metric metadata_validator latex_exporter evidence_bundle; do
  python -m unittest discover -s "plugins/$package/tests" -v
done
python -m pip check
```

> **Windows 提示**：Powershell 下请将 `for` 循环改为逐条运行 `unittest`（或使用 `;` 分隔），`PYTHONPATH` 用分号拼接；非管理员 Windows 运行 `evidence_bundle` 的 `test_symlink_destination_rejected` 会因系统符号链接权限限制报 `WinError 1314`（该用例在 Linux / GitHub Actions CI 全绿通过）。

### 测试覆盖维度（共 70 项单元测试）

| 套件 | 数量 | 重点验证内容 |
| --- | --- | --- |
| 核心测试 (`tests/`) | 34 | 模型与 CSV 校验、插件发现/隔离/禁用、可比性、精准极差、无损 CSV 往返、软硬链接防覆盖、逐样本混淆矩阵与审计降级 |
| JSON 契约 (`plugins/json_connector/tests/`) | 26 | 单/多/嵌套记录映射、去空白与别名碰撞拦截、编码错误行定位、`absent/installed` 两态表现 |
| 扩展专项 (`plugins/{mcc,metadata,latex,evidence}/tests/`) | 10 | MCC 极值与零分母防护（2）、元数据 `WARN/BLOCK` 规则（3）、LaTeX 字符转义与基线变化（1）、ZIP SHA-256 篡改/路径穿越拦截（4） |
| 敏感性验证 (`scripts/test_sensitivity.py`) | 1 脚本 | 在临时副本中把 `model.py` 的有限数值检查篡改为 `if False`，验证 `test_record_validation` 捕获失败并在还原后重新通过（不修改工作区） |

### 持续集成（GitHub Actions）

仓库配置了 3 条覆盖 Python 3.10 与 3.12 矩阵的 CI 工作流，均执行静态语法、核心与插件测试、安装冒烟及 `pip check`：

| 工作流 | 配置文件 | 已验证成功记录（对应代码提交 `fa98508`） |
| --- | --- | --- |
| Core checks | [`.github/workflows/core.yml`](.github/workflows/core.yml) | [`actions/runs/47647685396`](https://github.com/cai-10101/ExperimentLens/actions/runs/47647685396) |
| JSON connector | [`.github/workflows/json-connector.yml`](.github/workflows/json-connector.yml) | [`actions/runs/47647685360`](https://github.com/cai-10101/ExperimentLens/actions/runs/47647685360) |
| B-C-D-E-F extensions | [`.github/workflows/extensions.yml`](.github/workflows/extensions.yml) | [`actions/runs/47647685461`](https://github.com/cai-10101/ExperimentLens/actions/runs/47647685461) |

> 注：上述链接对应功能代码提交 `fa98508`；后续文档更新提交的远程执行状态均以 GitHub Actions 页面实际最新运行结果为准。

---

## 协作与贡献

1. **提报问题**：在 GitHub Issue 中提供输入数据样例、实际输出、预期结果与复现命令。
2. **代码贡献流程**：从独立特性分支提交 PR → 描述改动范围与验证结果 → 由其他成员审查接口边界与测试 → 作者修订回应并由审查人复核批准 → 由具备仓库写入权限的维护者合并入 `main`。
3. **代表性真实 Review 闭环**：
   - [**PR #1**](https://github.com/cai-10101/ExperimentLens/pull/1)（A 提交 / C 审查）：指出核心异常分类与接口边界问题，A 修订并补充测试后获批合并。
   - [**PR #2**](https://github.com/cai-10101/ExperimentLens/pull/2)（C 提交 / B 审查）：指出输出覆盖输入风险（含硬链接）、极差舍入抹零及 CSV 精度截断问题，C 提交修复并补齐回归测试后获批合并。
   - [**PR #3**](https://github.com/cai-10101/ExperimentLens/pull/3)（B 提交 / A 审查）：指出 JSON 先映射后去空白导致的指标名冲突问题，B 提交 [`8d6a43c`](https://github.com/cai-10101/ExperimentLens/commit/8d6a43c) 修复并新增 3 项回归测试后获 A 复核批准。

---

## 成员贡献与 AI 核验

| 成员（学号 / GitHub） | 本人实质改动 | 审查他人改动与结果 | 关键决策与 AI 核验记录 |
| --- | --- | --- | --- |
| **马嘉悦**（2024302111042 / `@muer298`） | [PR #1](https://github.com/cai-10101/ExperimentLens/pull/1)：核心数据模型、CSV 导入、插件注册发现及测试；v0.2.0 扩展架构整合、ZIP 证据包插件及联调发行 | 审查 [PR #3](https://github.com/cai-10101/ExperimentLens/pull/3)：发现先映射后去空白导致的指标别名冲突并复核批准 | 采用 Codex 建议的空白规范化边界用例，在修复前复现失败、修复后验证冲突拦截与混合报告输出一致 |
| **缪榜**（2024302111354 / `@Megabytes-MB`） | [PR #3](https://github.com/cai-10101/ExperimentLens/pull/3)：独立 JSON 连接器包、26 项契约测试与安装冒烟；后续负责预测指标/MCC 与审计插件核验 | 审查 [PR #2](https://github.com/cai-10101/ExperimentLens/pull/2)：复现并发出输出覆盖、CSV 精度丢失及极小差值误判意见，复核新提交后批准 | 使用 Codex 辅助生成契约边界测试，采纳 PR #3 中“先去空白→映射 `f1_score→f1`→查重名”的修正方案提交 `8d6a43c`，经修复前失败/修复后通过与 Python 3.10/3.12 CI 实测核验 |
| **蔡昕升**（2024312111466 / `@cai-10101`） | [PR #2](https://github.com/cai-10101/ExperimentLens/pull/2)：可比性分析器、MD/CSV/HTML 报告、CLI 入口及测试；后续负责 LaTeX 导出与交互式 HTML 核验 | 审查 [PR #1](https://github.com/cai-10101/ExperimentLens/pull/1)：提出核心异常与接口校验意见，复核修订后批准 | 拒绝 AI 初版建议的 `spread` 10 位舍入与 CSV 数值截断方案，改为全精度计算与 `str(val)` 无损导出，并通过回归测试核验往返一致 |

---

## 许可证与已知限制

- **开源协议**：本项目及独立插件均采用 [MIT 许可证](LICENSE)——条款简明、商业与学术友好，允许自由使用、修改与再分发，仅需保留版权与许可声明；三位贡献者一致确认采用 MIT。运行时仅依赖 Python 标准库（`setuptools`/`build` 仅作构建期依赖），不打包第三方源码。
- **已知限制**：
  1. `f1_score` → `f1` 的别名映射仅作用于嵌套 JSON 的 `results` 对象；其余指标命名与方向需由使用者自行对齐或通过 `--direction` 显式覆盖。
  2. 质量审计仅核对实际提供的 `evidence` 字段与元数据，无法仅凭相同的 `dataset` 名称证明底层测试样本完全一致。
  3. 当审计插件缺失、被禁用或执行报错时，系统仅报告 `WARN`（不可比或规则明确阻断则停止跨实验排名），不会将未运行的规则伪装为 `PASS`。
  4. 本工具聚焦本地离线命令行分析，不提供远程数据源、训练调度或在线服务化接口。

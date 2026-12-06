"""Stable public API for ExperimentLens data producers and consumers."""

from .analyzer import (
    AnalysisResult,
    ComparabilityReport,
    MetricSummary,
    analyze_experiments,
    compare_config_to_baseline,
    compare_to_baseline,
    resolve_metric_direction,
)
from .connectors import ExperimentConnector
from .audit import AuditFinding, AuditResult, run_audit
from .extensions import ExperimentBundle, ExperimentValidator, MetricCalculator, ReportExporter, discover_extensions
from .errors import (
    ConnectorError,
    ConnectorExecutionError,
    ConnectorNotFoundError,
    ConnectorRegistrationError,
    DataValidationError,
    ExperimentLensError,
    InputError,
)
from .importer import load_experiments
from .model import ExperimentRecord
from .predictions import ConfusionCounts, MetricCalculation, PredictionBatch, PredictionRow, attach_calculations, calculate_metrics, load_prediction_csv
from .registry import ConnectorRegistry
from .reporter import export_summary_csv, generate_html_report, generate_report

__all__ = [
    "ExperimentRecord",
    "ExperimentConnector",
    "ConnectorRegistry",
    "load_experiments",
    "AnalysisResult",
    "ComparabilityReport",
    "MetricSummary",
    "analyze_experiments",
    "compare_to_baseline",
    "compare_config_to_baseline",
    "resolve_metric_direction",
    "generate_report",
    "export_summary_csv",
    "generate_html_report",
    "PredictionRow",
    "PredictionBatch",
    "ConfusionCounts",
    "MetricCalculation",
    "load_prediction_csv",
    "calculate_metrics",
    "attach_calculations",
    "AuditFinding",
    "AuditResult",
    "run_audit",
    "MetricCalculator",
    "ExperimentValidator",
    "ReportExporter",
    "ExperimentBundle",
    "discover_extensions",
    "ExperimentLensError",
    "InputError",
    "DataValidationError",
    "ConnectorError",
    "ConnectorNotFoundError",
    "ConnectorRegistrationError",
    "ConnectorExecutionError",
]

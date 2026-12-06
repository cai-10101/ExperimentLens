"""Import binary per-sample predictions and calculate reproducible metrics."""

import csv
from dataclasses import dataclass, replace
import hashlib
import math
from pathlib import Path

from .errors import DataValidationError, InputError
from .extensions import discover_extensions
from .model import ExperimentRecord


@dataclass(frozen=True)
class PredictionRow:
    experiment_id: str
    sample_id: str
    y_true: str
    y_pred: str
    positive_label: str
    source: str


@dataclass(frozen=True)
class ConfusionCounts:
    tp: int
    fp: int
    tn: int
    fn: int


@dataclass(frozen=True)
class PredictionBatch:
    experiment_id: str
    model: str
    dataset: str
    task: str
    split: str
    positive_label: str
    source: str
    rows: tuple[PredictionRow, ...]


@dataclass(frozen=True)
class MetricCalculation:
    experiment_id: str
    values: dict[str, float]
    counts: ConfusionCounts
    positive_label: str
    source: str
    sample_manifest_sha256: str
    zero_division: str = "0"


_REQUIRED = ("experiment_id", "sample_id", "y_true", "y_pred", "positive_label",
             "model", "dataset", "task", "split")


def load_prediction_csv(paths: list[str]) -> list[PredictionBatch]:
    """Read UTF-8 CSVs, with one row per sample and repeated experiment metadata."""
    if not paths:
        return []
    grouped: dict[str, list[PredictionRow]] = {}
    metadata: dict[str, tuple[str, str, str, str, str, str]] = {}
    ids: set[tuple[str, str]] = set()
    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file() or path.is_symlink():
            raise InputError(f"prediction source must be a regular non-symlink file: {raw_path}")
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                columns = [c.strip() for c in (reader.fieldnames or [])]
                if len(columns) != len(set(columns)) or set(_REQUIRED) - set(columns):
                    raise DataValidationError(f"{path}: missing or duplicate prediction columns")
                reader.fieldnames = columns
                count = 0
                for line, item in enumerate(reader, 2):
                    count += 1
                    if None in item or any(v is None for v in item.values()):
                        raise DataValidationError(f"{path}:{line}: wrong number of columns")
                    values = {key: item[key].strip() for key in _REQUIRED}
                    if any(not value for value in values.values()):
                        raise DataValidationError(f"{path}:{line}: required prediction value is empty")
                    exp_id = values["experiment_id"]
                    identity = (exp_id, values["sample_id"])
                    if identity in ids:
                        raise DataValidationError(f"{path}:{line}: duplicate sample_id {identity!r}")
                    ids.add(identity)
                    meta = tuple(values[k] for k in ("model", "dataset", "task", "split", "positive_label")) + (str(path),)
                    if exp_id in metadata and metadata[exp_id][:5] != meta[:5]:
                        raise DataValidationError(f"{path}:{line}: inconsistent metadata for {exp_id!r}")
                    metadata.setdefault(exp_id, meta)
                    grouped.setdefault(exp_id, []).append(PredictionRow(
                        exp_id, values["sample_id"], values["y_true"], values["y_pred"],
                        values["positive_label"], str(path),
                    ))
                if not count:
                    raise DataValidationError(f"{path}: prediction CSV has no rows")
        except UnicodeError as exc:
            raise DataValidationError(f"{path}: expected UTF-8 prediction CSV") from exc
        except csv.Error as exc:
            raise DataValidationError(f"{path}: malformed prediction CSV: {exc}") from exc
        except OSError as exc:
            raise InputError(f"{path}: cannot read predictions: {exc}") from exc
    return [PredictionBatch(exp_id, *metadata[exp_id], tuple(rows)) for exp_id, rows in grouped.items()]


def calculate_metrics(batch: PredictionBatch, disabled: set[str] | None = None) -> MetricCalculation:
    labels = {label for row in batch.rows for label in (row.y_true, row.y_pred)}
    if len(labels - {batch.positive_label}) > 1:
        raise DataValidationError(f"{batch.experiment_id}: more than two binary labels")
    tp = sum(r.y_true == batch.positive_label and r.y_pred == batch.positive_label for r in batch.rows)
    fp = sum(r.y_true != batch.positive_label and r.y_pred == batch.positive_label for r in batch.rows)
    tn = sum(r.y_true != batch.positive_label and r.y_pred != batch.positive_label for r in batch.rows)
    fn = sum(r.y_true == batch.positive_label and r.y_pred != batch.positive_label for r in batch.rows)
    counts = ConfusionCounts(tp, fp, tn, fn)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    values = {
        "accuracy": (tp + tn) / len(batch.rows), "precision": precision,
        "recall": recall, "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
    }
    plugins, errors = discover_extensions("experimentlens.metrics", disabled)
    if errors:
        raise DataValidationError(f"metric plugin discovery failed: {errors}")
    for name, plugin in plugins.items():
        try:
            extra = plugin.calculate(counts)
        except Exception as exc:
            raise DataValidationError(f"metric plugin {name!r} failed: {exc}") from exc
        if not isinstance(extra, dict) or not extra:
            raise DataValidationError(f"metric plugin {name!r} returned no metrics")
        for key, value in extra.items():
            if key in values or not isinstance(key, str) or not key.strip() or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise DataValidationError(f"metric plugin {name!r} returned invalid or duplicate metric")
            values[key] = float(value)
    canonical = "\n".join(f"{r.sample_id}\t{r.y_true}" for r in sorted(batch.rows, key=lambda r: r.sample_id))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return MetricCalculation(batch.experiment_id, values, counts, batch.positive_label, batch.source, digest)


def attach_calculations(
    records: list[ExperimentRecord], batches: list[PredictionBatch], disabled: set[str] | None = None,
) -> tuple[list[ExperimentRecord], dict[str, MetricCalculation], list[str]]:
    """Preserve stored values; add only absent metrics and report disagreements."""
    output = list(records)
    by_id = {record.experiment_id: i for i, record in enumerate(output)}
    calculations: dict[str, MetricCalculation] = {}
    warnings: list[str] = []
    for batch in batches:
        calc = calculate_metrics(batch, disabled)
        calculations[batch.experiment_id] = calc
        if batch.experiment_id not in by_id:
            by_id[batch.experiment_id] = len(output)
            output.append(ExperimentRecord(batch.experiment_id, batch.model, batch.dataset,
                                           batch.task, batch.split, calc.values, {}, batch.source,
                                           {"sample_manifest_sha256": calc.sample_manifest_sha256}))
            continue
        index = by_id[batch.experiment_id]
        record = output[index]
        if (record.model, record.dataset, record.task, record.split) != (batch.model, batch.dataset, batch.task, batch.split):
            raise DataValidationError(f"{batch.experiment_id}: prediction metadata disagrees with experiment record")
        merged = dict(record.metrics)
        evidence = dict(record.evidence)
        existing_digest = evidence.get("sample_manifest_sha256")
        if existing_digest and existing_digest != calc.sample_manifest_sha256:
            warnings.append(f"{batch.experiment_id}: stored sample manifest differs from predictions")
        else:
            evidence["sample_manifest_sha256"] = calc.sample_manifest_sha256
        for key, value in calc.values.items():
            if key in merged:
                if not math.isclose(merged[key], value, rel_tol=1e-6, abs_tol=1e-9):
                    warnings.append(f"{batch.experiment_id}: stored {key}={merged[key]} differs from calculated {value}")
            else:
                merged[key] = value
        output[index] = replace(record, metrics=merged, evidence=evidence)
    return output, calculations, warnings

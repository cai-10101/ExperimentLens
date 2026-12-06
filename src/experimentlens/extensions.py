"""Shared entry-point discovery and public contracts for optional extensions."""

from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Protocol


class MetricCalculator(Protocol):
    name: str

    def calculate(self, counts: "ConfusionCounts") -> dict[str, float]: ...


class ExperimentValidator(Protocol):
    name: str

    def validate(self, records: list["ExperimentRecord"], comparability: "ComparabilityReport") -> list["AuditFinding"]: ...


class ReportExporter(Protocol):
    name: str

    def export(self, analysis: "AnalysisResult", destination: Path) -> Path: ...


class ExperimentBundle(Protocol):
    name: str

    def create(self, analysis: "AnalysisResult", destination: Path, *, overwrite: bool = False) -> Path: ...

    def verify(self, archive: Path) -> list[str]: ...


def discover_extensions(group: str, disabled: set[str] | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """Load independently installed extensions, preserving discover failures."""
    found: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for ep in entry_points(group=group):
        if ep.name in (disabled or set()):
            continue
        try:
            instance = ep.load()()
            if instance.name != ep.name or ep.name in found:
                raise ValueError("entry-point name mismatch or duplicate")
            found[ep.name] = instance
        except Exception as exc:
            errors[ep.name] = str(exc)
    return found, errors

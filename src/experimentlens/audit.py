"""Public audit outcome and optional validator integration."""

from dataclasses import dataclass

from .extensions import discover_extensions
from .model import ExperimentRecord


@dataclass(frozen=True)
class AuditFinding:
    rule_id: str
    status: str
    location: str
    evidence: str
    reason: str
    suggestion: str


@dataclass(frozen=True)
class AuditResult:
    status: str
    findings: tuple[AuditFinding, ...]


def run_audit(records: list[ExperimentRecord], comparability: object,
              disabled: set[str] | None = None) -> AuditResult:
    validators, errors = discover_extensions("experimentlens.validators", disabled)
    findings: list[AuditFinding] = []
    if not comparability.is_comparable:
        findings.append(AuditFinding(
            "CORE_COMPARABILITY", "BLOCK", "all experiments", "; ".join(comparability.reasons),
            "Core comparison prerequisites failed.", "Select a comparable experiment subset.",
        ))
    else:
        findings.append(AuditFinding(
            "CORE_COMPARABILITY", "PASS", "all experiments", str(comparability.common_metrics),
            "Core task, dataset, split and common-metric checks passed.",
            "Confirm metric definitions and sample evidence separately.",
        ))
    for name, error in errors.items():
        findings.append(AuditFinding("PLUGIN_FAILURE", "WARN", name, "discovery error", error,
                                     "Repair or disable the validator; do not interpret this as a pass."))
    if not validators:
        findings.append(AuditFinding("EXTENSION_UNAVAILABLE", "WARN", "validator", "not installed or disabled",
                                     "Extended evidence checks were not run.", "Install an audit plugin for deeper checks."))
    for name, validator in validators.items():
        try:
            result = validator.validate(records, comparability)
        except Exception as exc:
            findings.append(AuditFinding("PLUGIN_FAILURE", "WARN", name, "runtime error", str(exc),
                                         "Repair the validator and repeat the audit."))
            continue
        if not isinstance(result, list) or any(
            not isinstance(item, AuditFinding) or item.status not in {"PASS", "WARN", "BLOCK"}
            for item in result
        ):
            findings.append(AuditFinding("PLUGIN_FAILURE", "WARN", name, "invalid result",
                                         "Validator returned findings outside the public contract.",
                                         "Repair the validator and repeat the audit."))
            continue
        findings.extend(result)
    status = "BLOCK" if any(f.status == "BLOCK" for f in findings) else (
        "WARN" if any(f.status == "WARN" for f in findings) else "PASS"
    )
    return AuditResult(status, tuple(findings))

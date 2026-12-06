"""Audit evidence without claiming that matching labels prove scientific validity."""

from pathlib import Path

from experimentlens import AuditFinding


class MetadataValidator:
    name = "metadata"

    def validate(self, records, comparability):
        findings = []

        def add(rule, status, location, evidence, reason, suggestion):
            findings.append(AuditFinding(rule, status, location, str(evidence), reason, suggestion))

        for field, rule in (("task", "TASK_MATCH"), ("dataset", "DATASET_MATCH"), ("split", "SPLIT_MATCH")):
            values = sorted({getattr(r, field) for r in records})
            add(rule, "PASS" if len(values) == 1 else "BLOCK", "all experiments", values,
                "Labels agree." if len(values) == 1 else f"{field} labels differ.",
                "Verify underlying data and evaluation, then compare a compatible subset.")
        if not comparability.common_metrics:
            add("COMMON_METRICS", "BLOCK", "all experiments", comparability.all_metrics,
                "No common metric is available.", "Use shared metric definitions.")
        else:
            add("COMMON_METRICS", "PASS", "all experiments", comparability.common_metrics,
                "Common metric names exist.", "Confirm definitions and units separately.")

        for key, rule in (("sample_manifest_sha256", "SAMPLE_MANIFEST"),
                          ("dataset_version_sha256", "DATASET_VERSION"),
                          ("evaluation_config_sha256", "EVALUATION_CONFIG"),
                          ("metric_definitions", "METRIC_DEFINITIONS")):
            values = [r.evidence.get(key) for r in records]
            present = [v for v in values if v is not None]
            if not present or len(present) != len(records):
                add(rule, "WARN", "all experiments", values, "Evidence is missing for at least one experiment.",
                    f"Provide actual {key} evidence; matching labels alone are insufficient.")
            elif any(v != present[0] for v in present[1:]):
                add(rule, "BLOCK", "all experiments", values, "Evidence conflicts across experiments.",
                    "Do not rank these experiments together; inspect provenance.")
            else:
                add(rule, "PASS", "all experiments", values[0], "Provided evidence matches.",
                    "Matching digests do not prove the underlying experiment was correct.")

        for record in records:
            if not record.config:
                add("CONFIG_PRESENT", "WARN", record.experiment_id, "empty config",
                    "Key configuration is absent.", "Record parameters used for the run.")
            else:
                add("CONFIG_PRESENT", "PASS", record.experiment_id, sorted(record.config),
                    "Configuration is present.", "Review completeness manually.")
            seed = record.config.get("seed", record.config.get("random_seed"))
            add("SEED_PRESENT", "PASS" if seed is not None else "WARN", record.experiment_id,
                seed if seed is not None else "missing", "Random seed is present." if seed is not None else "Random seed is missing.",
                "Record the actual seed if one was used.")
            source_exists = bool(record.source) and Path(record.source).is_file()
            add("SOURCE_TRACE", "PASS" if source_exists else "WARN", record.experiment_id,
                record.source, "Source file is readable." if source_exists else "Source file cannot be verified here.",
                "Keep the source file or an evidence manifest with the report.")
        return findings

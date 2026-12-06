import unittest

from experimentlens import ExperimentRecord, analyze_experiments
from experimentlens.audit import run_audit


def record(exp_id, sample_hash):
    return ExperimentRecord(exp_id, "M", "D", "classification", "test", {"f1": 0.8},
                            {"seed": 42}, "example.csv", {"sample_manifest_sha256": sample_hash})


class MetadataAuditTests(unittest.TestCase):
    def test_same_labels_without_evidence_warns(self):
        rows = [record("a", None), record("b", None)]
        preview = analyze_experiments(rows)
        result = run_audit(rows, preview.comparability)
        self.assertEqual(result.status, "WARN")
        self.assertTrue(any(f.rule_id == "SAMPLE_MANIFEST" and f.status == "WARN" for f in result.findings))

    def test_conflicting_sample_evidence_blocks_ranking(self):
        rows = [record("a", "abc"), record("b", "def")]
        preview = analyze_experiments(rows)
        audit = run_audit(rows, preview.comparability)
        self.assertEqual(audit.status, "BLOCK")
        blocks = [f.reason for f in audit.findings if f.status == "BLOCK"]
        final = analyze_experiments(rows, sort_by="f1", baseline_id="a", blocked_reasons=blocks)
        self.assertFalse(final.comparability.is_comparable)
        self.assertFalse(final.metric_summaries)
        self.assertFalse(final.baseline_changes)

    def test_disabled_validator_cannot_pass(self):
        rows = [record("a", "abc")]
        audit = run_audit(rows, analyze_experiments(rows).comparability, {"metadata"})
        self.assertEqual(audit.status, "WARN")
        self.assertTrue(any(f.rule_id == "EXTENSION_UNAVAILABLE" for f in audit.findings))

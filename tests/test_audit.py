import unittest
from unittest.mock import patch

from experimentlens import ExperimentRecord, analyze_experiments
from experimentlens.audit import run_audit


class BrokenValidator:
    name = "broken"

    def validate(self, records, comparability):
        raise RuntimeError("audit unavailable")


class AuditFailureTests(unittest.TestCase):
    def test_plugin_failure_is_warn_not_pass(self):
        records = [ExperimentRecord("a", "M", "D", "classification", "test", {"f1": 0.8}, {}, "a.csv")]
        comp = analyze_experiments(records).comparability
        with patch("experimentlens.audit.discover_extensions", return_value=({"broken": BrokenValidator()}, {})):
            result = run_audit(records, comp)
        self.assertEqual(result.status, "WARN")
        self.assertTrue(any(f.rule_id == "PLUGIN_FAILURE" and "audit unavailable" in f.reason
                            for f in result.findings))

    def test_core_mismatch_blocks_even_without_extension(self):
        rows = [
            ExperimentRecord("a", "M", "D1", "classification", "test", {"f1": 0.8}, {}, "a.csv"),
            ExperimentRecord("b", "M", "D2", "classification", "test", {"f1": 0.9}, {}, "b.csv"),
        ]
        comp = analyze_experiments(rows).comparability
        with patch("experimentlens.audit.discover_extensions", return_value=({}, {})):
            result = run_audit(rows, comp)
        self.assertEqual(result.status, "BLOCK")
        self.assertTrue(any(f.rule_id == "CORE_COMPARABILITY" and f.status == "BLOCK"
                            for f in result.findings))

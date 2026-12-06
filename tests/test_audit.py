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
        self.assertEqual(result.findings[0].rule_id, "PLUGIN_FAILURE")
        self.assertIn("audit unavailable", result.findings[0].reason)

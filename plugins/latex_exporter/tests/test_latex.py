import tempfile
import unittest
from pathlib import Path

from experimentlens import ExperimentRecord, analyze_experiments
from experimentlens_latex import LatexExporter, latex_escape


class LatexTests(unittest.TestCase):
    def test_special_chars_and_baseline_values(self):
        self.assertEqual(latex_escape(r"a_&%$#{}\~^"),
                         r"a\_\&\%\$\#\{\}\textbackslash{}\textasciitilde{}\textasciicircum{}")
        records = [
            ExperimentRecord("a_1", "M&1", "D", "classification", "test", {"f1": 0.5}, {}, "a.csv"),
            ExperimentRecord("b_2", "M%2", "D", "classification", "test", {"f1": 0.8}, {}, "b.csv"),
        ]
        analysis = analyze_experiments(records, sort_by="f1", baseline_id="a_1")
        with tempfile.TemporaryDirectory() as directory:
            text = LatexExporter().export(analysis, Path(directory) / "table.tex").read_text()
        self.assertIn(r"b\_2 & M\%2", text)
        self.assertIn("b.csv", text)
        self.assertIn(r"0.3 & 60\%", text)
        self.assertIn(r"\begin{tabular}", text)

import tempfile
import unittest
from pathlib import Path

from experimentlens import DataValidationError, ExperimentRecord
from experimentlens.predictions import attach_calculations, calculate_metrics, load_prediction_csv


HEADER = "experiment_id,sample_id,y_true,y_pred,positive_label,model,dataset,task,split\n"


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "predictions.csv"

    def write(self, lines):
        self.path.write_text(HEADER + lines, encoding="utf-8")
        return load_prediction_csv([str(self.path)])

    def test_binary_counts_and_metrics(self):
        batch = self.write(
            "e,s1,1,1,1,M,D,classification,test\n"
            "e,s2,1,1,1,M,D,classification,test\n"
            "e,s3,0,1,1,M,D,classification,test\n"
            "e,s4,0,0,1,M,D,classification,test\n"
            "e,s5,0,0,1,M,D,classification,test\n"
        )[0]
        result = calculate_metrics(batch)
        self.assertEqual((result.counts.tp, result.counts.fp, result.counts.tn, result.counts.fn), (2, 1, 2, 0))
        self.assertEqual(result.values, {"accuracy": 0.8, "precision": 2/3, "recall": 1.0, "f1": 0.8})

    def test_single_class_and_zero_denominators(self):
        batch = self.write("e,s1,0,0,1,M,D,classification,test\n")[0]
        result = calculate_metrics(batch)
        self.assertEqual((result.counts.tp, result.counts.fp, result.counts.tn, result.counts.fn), (0, 0, 1, 0))
        self.assertEqual(result.values["accuracy"], 1.0)
        self.assertEqual(result.values["f1"], 0.0)

    def test_invalid_rows_and_duplicates(self):
        for body in (
            "e,s1,,1,1,M,D,classification,test\n",
            "e,s1,0,0,1,M,D,classification,test\ne,s1,1,1,1,M,D,classification,test\n",
            "e,s1,0,0,1,M,D,classification,test\ne,s2,2,2,1,M,D,classification,test\ne,s3,3,3,1,M,D,classification,test\n",
        ):
            self.path.write_text(HEADER + body, encoding="utf-8")
            with self.assertRaises(DataValidationError):
                batch = load_prediction_csv([str(self.path)])[0]
                calculate_metrics(batch)

    def test_stored_summary_is_preserved_and_disagreement_reported(self):
        batch = self.write("e,s1,1,1,1,M,D,classification,test\n")[0]
        original = ExperimentRecord("e", "M", "D", "classification", "test", {"f1": 0.2}, {}, "stored.csv")
        merged, calculations, warnings = attach_calculations([original], [batch])
        self.assertEqual(original.metrics, {"f1": 0.2})
        self.assertEqual(merged[0].metrics["f1"], 0.2)
        self.assertEqual(calculations["e"].values["f1"], 1.0)
        self.assertTrue(any("stored f1" in warning for warning in warnings))

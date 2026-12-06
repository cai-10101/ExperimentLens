import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from experimentlens import ExperimentRecord, analyze_experiments
from experimentlens_bundle import ZipExperimentBundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plugin = ZipExperimentBundle()
        records = [ExperimentRecord("a", "M", "D", "classification", "test", {"f1": 0.8},
                                    {"seed": 42}, "missing-source.csv")]
        self.analysis = analyze_experiments(records, baseline_id="a")

    def test_bundle_and_missing_metadata(self):
        archive = self.plugin.create(self.analysis, self.root / "evidence.zip")
        self.assertEqual(self.plugin.verify(archive), [])
        with ZipFile(archive) as z:
            manifest = json.loads(z.read("manifest.json"))
            summary = json.loads(z.read("experiments.json"))
        self.assertNotIn("manifest.json", manifest["files"])
        self.assertIsNone(summary["experiments"][0]["git_commit"])
        self.assertEqual(summary["experiments"][0]["random_seed"], 42)
        with self.assertRaises(FileExistsError):
            self.plugin.create(self.analysis, archive)

    def test_tamper_missing_and_traversal(self):
        valid = self.plugin.create(self.analysis, self.root / "valid.zip")
        with ZipFile(valid) as z:
            data = {name: z.read(name) for name in z.namelist()}
        variants = (
            ("tampered.zip", {**data, "report.md": b"altered"}, "SHA-256 mismatch"),
            ("missing.zip", {k: v for k, v in data.items() if k != "report.md"}, "missing or unexpected"),
            ("traversal.zip", {**data, "../secret.txt": b"x"}, "unsafe ZIP member"),
        )
        for filename, files, reason in variants:
            path = self.root / filename
            with ZipFile(path, "w") as z:
                for name, content in files.items():
                    z.writestr(name, content)
            self.assertTrue(any(reason in problem for problem in self.plugin.verify(path)))

    def test_symlink_destination_rejected(self):
        target = self.root / "target.zip"
        target.write_bytes(b"unchanged")
        link = self.root / "link.zip"
        link.symlink_to(target)
        with self.assertRaises(FileExistsError):
            self.plugin.create(self.analysis, link, overwrite=True)
        self.assertEqual(target.read_bytes(), b"unchanged")

    def test_corrupt_archive_and_wrong_destination_suffix(self):
        archive = self.root / "broken.zip"
        archive.write_bytes(b"not a ZIP")
        self.assertTrue(any("invalid archive" in item for item in self.plugin.verify(archive)))
        with self.assertRaises(ValueError):
            self.plugin.create(self.analysis, self.root / "wrong.txt")
        malformed = self.root / "malformed.zip"
        with ZipFile(malformed, "w") as z:
            for name in ("experiments.json", "report.md", "report.html"):
                z.writestr(name, b"x")
            z.writestr("manifest.json", b"[]")
        self.assertEqual(self.plugin.verify(malformed), ["invalid manifest structure"])

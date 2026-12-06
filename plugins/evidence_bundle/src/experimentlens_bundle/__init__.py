"""Safe, small evidence ZIP containing generated summaries and per-file hashes."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

from experimentlens import generate_html_report, generate_report


_PAYLOAD = frozenset({"experiments.json", "report.md", "report.html"})
_ALL = _PAYLOAD | {"manifest.json"}
_MAX_FILE = 10 * 1024 * 1024


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ZipExperimentBundle:
    name = "zip"

    def create(self, analysis, destination: Path, *, overwrite: bool = False) -> Path:
        destination = Path(destination)
        if destination.suffix.lower() != ".zip":
            raise ValueError("evidence bundle must end in .zip")
        if destination.exists() or destination.is_symlink():
            if not overwrite or destination.is_symlink():
                raise FileExistsError(f"bundle destination already exists: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        records = []
        for rec in analysis.records:
            records.append({
                "experiment_id": rec.experiment_id, "model": rec.model,
                "dataset": rec.dataset, "task": rec.task, "split": rec.split,
                "metrics": rec.metrics, "config": rec.config, "evidence": rec.evidence,
                "source": rec.source, "random_seed": rec.config.get("seed", rec.config.get("random_seed")),
                "git_commit": rec.evidence.get("git_commit"),
            })
        summary = {
            "experiments": records, "baseline_id": analysis.baseline_id,
            "baseline_changes": analysis.baseline_changes,
            "audit_status": analysis.audit.status if analysis.audit else None,
            "audit_findings": [vars(f) for f in analysis.audit.findings] if analysis.audit else [],
            "calculations": {
                key: {"values": value.values, "counts": vars(value.counts),
                      "positive_label": value.positive_label, "source": value.source,
                      "sample_manifest_sha256": value.sample_manifest_sha256,
                      "zero_division": value.zero_division}
                for key, value in analysis.calculations.items()
            },
        }
        payload = {
            "experiments.json": (json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
            "report.md": generate_report(analysis).encode(),
            "report.html": generate_html_report(analysis).encode(),
        }
        if any(len(data) > _MAX_FILE for data in payload.values()):
            raise ValueError("generated bundle file is too large")
        manifest = {
            "schema": "experimentlens.bundle/1", "hash_algorithm": "sha256",
            "files": {name: _digest(data) for name, data in sorted(payload.items())},
            "note": "Integrity confirms these ZIP bytes only; it does not prove experimental reproducibility.",
        }
        payload["manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
        fd, tmp_name = tempfile.mkstemp(prefix=".experimentlens-bundle-", suffix=".zip", dir=destination.parent)
        os.close(fd)
        temp = Path(tmp_name)
        try:
            with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
                for name, data in sorted(payload.items()):
                    archive.writestr(name, data)
            if overwrite:
                os.replace(temp, destination)
            else:
                os.link(temp, destination)
            return destination
        finally:
            temp.unlink(missing_ok=True)

    def verify(self, archive: Path) -> list[str]:
        """Return all integrity errors without extracting any ZIP member."""
        archive = Path(archive)
        if not archive.is_file() or archive.is_symlink():
            return ["archive is not a regular non-symlink file"]
        errors: list[str] = []
        try:
            with ZipFile(archive) as z:
                infos = z.infolist()
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    errors.append("duplicate ZIP member name")
                if set(names) != _ALL:
                    errors.append(f"missing or unexpected files: {sorted(_ALL.symmetric_difference(names))}")
                for info in infos:
                    path = PurePosixPath(info.filename)
                    if (path.is_absolute() or ".." in path.parts or len(path.parts) != 1
                            or "\\" in info.filename or info.file_size > _MAX_FILE
                            or stat.S_ISLNK(info.external_attr >> 16)):
                        errors.append(f"unsafe ZIP member: {info.filename}")
                if errors:
                    return errors
                manifest = json.loads(z.read("manifest.json"))
                if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
                    return ["invalid manifest structure"]
                if manifest.get("schema") != "experimentlens.bundle/1" or manifest.get("hash_algorithm") != "sha256":
                    errors.append("invalid manifest schema or hash algorithm")
                if set(manifest.get("files", {})) != _PAYLOAD:
                    errors.append("manifest file list does not match payload")
                for name in sorted(_PAYLOAD):
                    if _digest(z.read(name)) != manifest.get("files", {}).get(name):
                        errors.append(f"SHA-256 mismatch: {name}")
        except (BadZipFile, OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid archive: {exc}")
        return errors

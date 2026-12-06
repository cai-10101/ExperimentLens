"""LaTeX tables from the public AnalysisResult contract; no TeX installation needed."""

from pathlib import Path


_SPECIAL = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$",
    "&": r"\&", "#": r"\#", "%": r"\%", "_": r"\_",
    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}


def latex_escape(value: object) -> str:
    return "".join(_SPECIAL.get(ch, ch) for ch in str(value))


class LatexExporter:
    name = "latex"

    def export(self, analysis, destination: Path) -> Path:
        if destination.suffix.lower() != ".tex":
            raise ValueError("LaTeX output must end in .tex")
        metrics = list(analysis.comparability.all_metrics)
        headers = ["Experiment", "Model", "Dataset", "Task", "Split", *metrics, "Source"]
        lines = ["% ExperimentLens table; include in a LaTeX document with input{...}.",
                 r"\begin{table}[htbp]", r"\centering", r"\small",
                 r"\begin{tabular}{" + "l" * len(headers) + "}", r"\hline",
                 " & ".join(latex_escape(x) for x in headers) + r" \\", r"\hline"]
        for record in analysis.records:
            vals = [record.experiment_id, record.model, record.dataset, record.task, record.split]
            vals += [format(record.metrics[m], ".12g") if m in record.metrics else "N/A" for m in metrics]
            vals.append(record.source)
            lines.append(" & ".join(latex_escape(x) for x in vals) + r" \\")
        lines.extend([r"\hline", r"\end{tabular}", r"\caption{ExperimentLens experiment comparison}", r"\end{table}"])
        if analysis.baseline_id and analysis.baseline_changes:
            lines.extend(["", "% Signed differences from baseline; relative change is undefined at zero.",
                          "% Baseline: " + latex_escape(analysis.baseline_id),
                          r"\begin{tabular}{llll}", r"\hline",
                          r"Experiment & Metric & Absolute change & Relative change \\", r"\hline"])
            for exp_id, changes in analysis.baseline_changes.items():
                for metric, values in changes.items():
                    relative = values["relative_percent"]
                    text = "undefined" if relative is None else format(relative, ".6g") + r"\%"
                    lines.append(" & ".join((latex_escape(exp_id), latex_escape(metric),
                                             latex_escape(format(values["absolute"], ".12g")), text)) + r" \\")
            lines.extend([r"\hline", r"\end{tabular}"])
        if analysis.audit:
            lines.append("% Audit status: " + latex_escape(analysis.audit.status))
            for finding in analysis.audit.findings:
                if finding.status != "PASS":
                    lines.append("% " + latex_escape(f"{finding.status} {finding.rule_id}: {finding.reason}"))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return destination

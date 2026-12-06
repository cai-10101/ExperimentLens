"""Markdown, CSV, and static HTML report generation for ExperimentLens."""

import csv
import html
import json
from pathlib import Path

from .analyzer import AnalysisResult, _format_num, compare_config_to_baseline, compare_to_baseline


def _escape_md(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def generate_report(
    analysis: AnalysisResult,
    *,
    title: str = "ExperimentLens 实验结果统一分析报告",
) -> str:
    """Render a structured, verifiable Markdown report from an AnalysisResult."""
    comp = analysis.comparability
    lines: list[str] = [f"# {title}", ""]

    lines.append("## 1. 概览与可比性检查")
    lines.append("")
    lines.append(f"- **实验数量**：{len(analysis.records)}")
    lines.append(f"- **可比性状态**：{'可比较 (Comparable)' if comp.is_comparable else '不可直接比较 (Not Comparable)'}")
    if comp.is_comparable:
        lines.append(f"- **统一任务 (Task)**：`{comp.task}`")
        lines.append(f"- **统一数据集 (Dataset)**：`{comp.dataset}`")
        lines.append(f"- **统一评价划分 (Split)**：`{comp.split}`")
    else:
        for reason in comp.reasons:
            lines.append(f"- **不可比较原因**：{reason}")
    for warning in comp.warnings:
        lines.append(f"- **异常/缺失提示**：{warning}")
    for warning in analysis.calculation_warnings:
        lines.append(f"- **原值与重算不一致**：{warning}")
    if analysis.audit:
        lines.append(f"- **扩展审计状态**：{analysis.audit.status}（仅表示已执行规则的结果）")
    if analysis.sort_by and comp.is_comparable:
        lines.append(f"- **排序依据指标**：`{analysis.sort_by}`")
    lines.append("")

    lines.append("## 2. 实验结果汇总表")
    lines.append("")
    metrics_cols = list(comp.all_metrics)
    headers = ["Experiment ID", "Model", "Dataset", "Task", "Split"] + metrics_cols + ["Config", "Source"]
    lines.append("| " + " | ".join(_escape_md(h) for h in headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")

    for rec in analysis.records:
        normalized_map = {k.strip(): v for k, v in rec.metrics.items()}
        metric_cells = [
            _format_num(normalized_map[m]) if m in normalized_map else "N/A"
            for m in metrics_cols
        ]
        config_str = json.dumps(rec.config, ensure_ascii=False, sort_keys=True) if rec.config else "{}"
        row = [
            rec.experiment_id.strip(),
            rec.model.strip(),
            rec.dataset.strip(),
            rec.task.strip(),
            rec.split.strip(),
            *metric_cells,
            config_str,
            rec.source.strip(),
        ]
        lines.append("| " + " | ".join(_escape_md(cell) for cell in row) + " |")
    lines.append("")

    lines.append("## 3. 指标统计与比较")
    lines.append("")
    if comp.is_comparable and analysis.metric_summaries:
        stat_headers = ["Metric", "Direction", "Best Experiment", "Best Value", "Max", "Min", "Delta (Max-Min)", "Ranking"]
        lines.append("| " + " | ".join(stat_headers) + " |")
        lines.append("| " + " | ".join("---" for _ in stat_headers) + " |")
        for m_name, summary in analysis.metric_summaries.items():
            dir_label = "higher (越大越好)" if summary.direction == "higher" else "lower (越小越好)"
            stat_row = [
                m_name,
                dir_label,
                summary.best_experiment_id,
                _format_num(summary.best_value),
                f"{_format_num(summary.max_value)} ({summary.max_experiment_id})",
                f"{_format_num(summary.min_value)} ({summary.min_experiment_id})",
                _format_num(summary.spread),
                " > ".join(summary.ranking),
            ]
            lines.append("| " + " | ".join(_escape_md(c) for c in stat_row) + " |")
    else:
        lines.append("> 当前实验集合不满足可比性条件，跳过跨实验极值与排名计算。")
    lines.append("")

    if analysis.config_diffs:
        lines.append("## 4. 实验配置差异")
        lines.append("")
        exp_ids = [r.experiment_id.strip() for r in analysis.records]
        cfg_headers = ["Config Key"] + exp_ids
        lines.append("| " + " | ".join(_escape_md(h) for h in cfg_headers) + " |")
        lines.append("| " + " | ".join("---" for _ in cfg_headers) + " |")
        for cfg_key, val_map in analysis.config_diffs.items():
            cfg_row = [cfg_key] + [json.dumps(val_map.get(eid), ensure_ascii=False) for eid in exp_ids]
            lines.append("| " + " | ".join(_escape_md(c) for c in cfg_row) + " |")
        lines.append("")

    if analysis.calculations:
        lines.append("## 逐样本指标计算")
        lines.append("")
        for exp_id, calc in analysis.calculations.items():
            lines.append(f"- `{_escape_md(exp_id)}`：正类 `{_escape_md(calc.positive_label)}`；零分母结果为 0；来源 `{_escape_md(calc.source)}`。")
            lines.append(f"  TP={calc.counts.tp}, FP={calc.counts.fp}, TN={calc.counts.tn}, FN={calc.counts.fn}；"
                         + ", ".join(f"{name}={_format_num(value)}" for name, value in calc.values.items()))
        lines.append("")

    if analysis.audit:
        lines.append("## 实验质量审计")
        lines.append("")
        lines.append("| 状态 | 规则 | 位置 | 证据 | 原因 | 建议 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for finding in analysis.audit.findings:
            lines.append("| " + " | ".join(_escape_md(x) for x in (
                finding.status, finding.rule_id, finding.location, finding.evidence,
                finding.reason, finding.suggestion,
            )) + " |")
        lines.append("")

    section_num = 5 if analysis.config_diffs else 4
    if analysis.baseline_id:
        lines.append(f"## {section_num}. 与 Baseline 比较")
        lines.append("")
        lines.append(f"Baseline：`{_escape_md(analysis.baseline_id)}`；绝对差值 = 实验值 − Baseline 值。相对变化使用 Baseline 绝对值作分母。")
        if analysis.baseline_changes:
            lines.append("| Experiment ID | Metric | 绝对差值（指标原单位） | 相对变化 (%) |")
            lines.append("| --- | --- | --- | --- |")
            for exp_id, metrics in analysis.baseline_changes.items():
                for name, delta in metrics.items():
                    relative = delta["relative_percent"]
                    lines.append("| " + " | ".join(_escape_md(x) for x in (
                        exp_id, name, _format_num(delta["absolute"]),
                        "未定义（基线为 0）" if relative is None else _format_num(relative),
                    )) + " |")
        else:
            lines.append("> 当前实验不可比较，未生成 Baseline 变化。")
        if analysis.baseline_config_changes:
            lines.append("")
            lines.append("| Experiment ID | 配置路径 | 变化类型 | Baseline 值 | 当前值 |")
            lines.append("| --- | --- | --- | --- | --- |")
            for exp_id, changes in analysis.baseline_config_changes.items():
                for key, change in changes.items():
                    lines.append("| " + " | ".join(_escape_md(x) for x in (
                        exp_id, key, change["kind"],
                        json.dumps(change["baseline"], ensure_ascii=False),
                        json.dumps(change["current"], ensure_ascii=False),
                    )) + " |")
        lines.append("")
        section_num += 1
    lines.append(f"## {section_num}. 分析结论")
    lines.append("")
    for conclusion in analysis.conclusions:
        lines.append(f"- {conclusion}")
    lines.append("")

    return "\n".join(lines)


def export_summary_csv(analysis: AnalysisResult, output_path: str | Path) -> Path:
    """Export unified experiment records into a flat CSV summary file, preserving full numeric precision."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    metrics_cols = list(analysis.comparability.all_metrics)
    fieldnames = [
        "experiment_id", "model", "dataset", "task", "split",
        *[f"metric.{m}" for m in metrics_cols],
        "config", "source",
    ]
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for rec in analysis.records:
            normalized_map = {k.strip(): v for k, v in rec.metrics.items()}
            row = {
                "experiment_id": rec.experiment_id.strip(),
                "model": rec.model.strip(),
                "dataset": rec.dataset.strip(),
                "task": rec.task.strip(),
                "split": rec.split.strip(),
                "config": json.dumps(rec.config, ensure_ascii=False, sort_keys=True),
                "source": rec.source.strip(),
            }
            for m in metrics_cols:
                # Use str(val) or repr(val) to preserve round-trip floating point precision
                row[f"metric.{m}"] = str(normalized_map[m]) if m in normalized_map else ""
            writer.writerow(row)
    return target


def generate_html_report(
    analysis: AnalysisResult,
    *,
    title: str = "ExperimentLens 实验结果统一分析报告",
) -> str:
    """Generate a self-contained static HTML report with tables, conclusions, and bar charts."""
    comp = analysis.comparability
    metrics_cols = list(comp.all_metrics)
    esc = html.escape

    best_by_metric = {
        m_name: summary.best_experiment_id
        for m_name, summary in analysis.metric_summaries.items()
    }

    unique_models = sorted({r.model.strip() for r in analysis.records})
    unique_datasets = sorted({r.dataset.strip() for r in analysis.records})

    rows_html = []
    for idx, rec in enumerate(analysis.records, start=1):
        exp_id = rec.experiment_id.strip()
        model_name = rec.model.strip()
        dataset_name = rec.dataset.strip()
        task_name = rec.task.strip()
        split_name = rec.split.strip()
        normalized_map = {k.strip(): v for k, v in rec.metrics.items()}
        metric_tds = []
        for m in metrics_cols:
            if m in normalized_map:
                raw_val = normalized_map[m]
                formatted = esc(_format_num(raw_val))
                is_best = comp.is_comparable and best_by_metric.get(m) == exp_id
                if is_best:
                    metric_tds.append(
                        f"<td class='num' data-sort-val='{raw_val!r}'><span class='best-val'>{formatted}</span></td>"
                    )
                else:
                    metric_tds.append(f"<td class='num' data-sort-val='{raw_val!r}'>{formatted}</td>")
            else:
                metric_tds.append("<td class='num muted' data-sort-val=''>N/A</td>")

        cfg_str = json.dumps(rec.config, ensure_ascii=False, sort_keys=True) if rec.config else "{}"
        source_str = rec.source.strip()
        rank_badge = (
            f"<span class='rank-badge rank-{idx if idx <= 3 else 'other'}'>#{idx}</span>"
            if comp.is_comparable and analysis.sort_by
            else ""
        )
        search_blob = f"{exp_id} {model_name} {dataset_name} {task_name} {split_name} {cfg_str} {source_str}".lower()
        rows_html.append(
            f"<tr data-exp-id='{esc(exp_id)}' data-model='{esc(model_name)}' "
            f"data-dataset='{esc(dataset_name)}' data-search='{esc(search_blob)}'>"
            f"<td class='exp-id-cell' data-sort-val='{esc(exp_id)}'>{rank_badge}<span class='exp-id'>{esc(exp_id)}</span></td>"
            f"<td data-sort-val='{esc(model_name)}'><span class='model-tag'>{esc(model_name)}</span></td>"
            f"<td data-sort-val='{esc(dataset_name)}'>{esc(dataset_name)}</td>"
            f"<td data-sort-val='{esc(task_name)}'>{esc(task_name)}</td>"
            f"<td data-sort-val='{esc(split_name)}'><span class='split-pill'>{esc(split_name)}</span></td>"
            f"{''.join(metric_tds)}"
            f"<td data-sort-val='{esc(cfg_str)}'><code class='cfg-code'>{esc(cfg_str)}</code></td>"
            f"<td class='source-cell' data-sort-val='{esc(source_str)}' title='{esc(source_str)}'>{esc(source_str)}</td>"
            "</tr>"
        )

    kpi_cards_html = []
    if comp.is_comparable and analysis.metric_summaries:
        for m_name, summary in analysis.metric_summaries.items():
            dir_text = "↑ 越大越好" if summary.direction == "higher" else "↓ 越小越好"
            kpi_cards_html.append(
                "<div class='kpi-card'>"
                "<div class='kpi-top'>"
                f"<span class='kpi-metric'>{esc(m_name)}</span>"
                f"<span class='dir-pill dir-{esc(summary.direction)}'>{dir_text}</span>"
                "</div>"
                f"<div class='kpi-value'>{esc(_format_num(summary.best_value))}</div>"
                "<div class='kpi-sub'>"
                f"<span>最优：<strong>{esc(summary.best_experiment_id)}</strong></span>"
                f"<span class='kpi-delta'>Δ {esc(_format_num(summary.spread))}</span>"
                "</div>"
                "</div>"
            )

    charts_html = []
    if comp.is_comparable and analysis.metric_summaries:
        for m_name, summary in analysis.metric_summaries.items():
            has_negative = summary.min_value < 0.0
            span = max(summary.max_value - summary.min_value, 1e-9)
            scale = max(abs(summary.max_value), 1e-9)
            dir_label = "越大越好" if summary.direction == "higher" else "越小越好"
            rank_map = {eid: rank for rank, eid in enumerate(summary.ranking, start=1)}
            bars = []
            for rec in analysis.records:
                exp_id = rec.experiment_id.strip()
                val = {k.strip(): v for k, v in rec.metrics.items()}[m_name]
                if has_negative:
                    width_pct = max(4.0, min(100.0, ((val - summary.min_value) / span) * 100.0))
                else:
                    width_pct = max(2.0, min(100.0, (max(val, 0.0) / scale) * 100.0))
                is_best = exp_id == summary.best_experiment_id
                bar_class = "bar-fill best" if is_best else "bar-fill"
                row_class = "bar-row is-best" if is_best else "bar-row"
                star = "<span class='best-star'>★</span>" if is_best else ""
                metric_rank = rank_map.get(exp_id, len(analysis.records))
                bars.append(
                    f"<div class='{row_class}' data-exp-id='{esc(exp_id)}' data-rank='{metric_rank}'>"
                    f"<div class='bar-label' title='{esc(exp_id)}'>{star}{esc(exp_id)}</div>"
                    "<div class='bar-track'>"
                    f"<div class='{bar_class}' style='width:{width_pct:.1f}%;'></div>"
                    "</div>"
                    f"<div class='bar-value'>{esc(_format_num(val))}</div>"
                    "</div>"
                )
            charts_html.append(
                "<div class='chart-card'>"
                "<div class='chart-header'>"
                f"<h3>指标图表：{esc(m_name)}</h3>"
                "<div class='chart-meta'>"
                f"<span class='meta-chip'>最优：{esc(summary.best_experiment_id)} = {esc(_format_num(summary.best_value))}</span>"
                f"<span class='meta-chip muted'>差值 Δ {esc(_format_num(summary.spread))} · {dir_label}</span>"
                "</div>"
                "</div>"
                f"<div class='bar-list'>{''.join(bars)}</div>"
                "</div>"
            )

    config_diff_section = ""
    if analysis.config_diffs:
        exp_ids = [r.experiment_id.strip() for r in analysis.records]
        cfg_th = "".join(f"<th>{esc(eid)}</th>" for eid in exp_ids)
        cfg_rows = []
        for cfg_key, val_map in analysis.config_diffs.items():
            tds = "".join(
                f"<td><code class='cfg-code'>{esc(json.dumps(val_map.get(eid), ensure_ascii=False))}</code></td>"
                for eid in exp_ids
            )
            cfg_rows.append(f"<tr><td><strong>{esc(cfg_key)}</strong></td>{tds}</tr>")
        config_diff_section = (
            "<section class='card'>"
            "<div class='section-head'><h2>实验配置差异</h2></div>"
            "<div class='table-wrap'>"
            "<table>"
            f"<thead><tr><th>Config Key</th>{cfg_th}</tr></thead>"
            f"<tbody>{''.join(cfg_rows)}</tbody>"
            "</table>"
            "</div>"
            "</section>"
        )

    warnings_html = ""
    all_warnings = [*comp.warnings, *analysis.calculation_warnings]
    if all_warnings:
        warn_items = "".join(f"<li>{esc(w)}</li>" for w in all_warnings)
        warnings_html = (
            "<div class='alert-box warning'>"
            "<div class='alert-title'>异常 / 缺失提示</div>"
            f"<ul>{warn_items}</ul>"
            "</div>"
        )

    meta_pills = [f"<span class='hero-pill'>实验数：{len(analysis.records)}</span>"]
    if comp.is_comparable:
        if comp.task:
            meta_pills.append(f"<span class='hero-pill'>任务：{esc(comp.task)}</span>")
        if comp.dataset:
            meta_pills.append(f"<span class='hero-pill'>数据集：{esc(comp.dataset)}</span>")
        if comp.split:
            meta_pills.append(f"<span class='hero-pill'>划分：{esc(comp.split)}</span>")
        if analysis.sort_by:
            meta_pills.append(f"<span class='hero-pill accent'>排序指标：{esc(analysis.sort_by)}</span>")

    model_options = "".join(f"<option value='{esc(m)}'>{esc(m)}</option>" for m in unique_models)
    dataset_options = "".join(f"<option value='{esc(d)}'>{esc(d)}</option>" for d in unique_datasets)
    dataset_filter_html = (
        "<select id='datasetFilter' class='ctrl-select' aria-label='按数据集筛选'>"
        f"<option value=''>全部数据集 ({len(unique_datasets)})</option>{dataset_options}"
        "</select>"
        if len(unique_datasets) > 1
        else ""
    )

    conclusions_li = "".join(f"<li>{esc(c)}</li>" for c in analysis.conclusions)
    metric_headers = "".join(
        f"<th class='num sortable' data-col='{5 + i}' data-type='number'>{esc(m)}<span class='sort-icon'>↕</span></th>"
        for i, m in enumerate(metrics_cols)
    )
    cfg_col_idx = 5 + len(metrics_cols)
    src_col_idx = 6 + len(metrics_cols)
    status_badge = "可比较 (Comparable)" if comp.is_comparable else f"不可直接比较 ({'; '.join(comp.reasons)})"
    status_class = "status-ok" if comp.is_comparable else "status-warn"

    kpi_section = (
        f"<section class='kpi-grid'>{''.join(kpi_cards_html)}</section>"
        if kpi_cards_html
        else ""
    )

    chart_controls_html = (
        "<div class='chart-controls no-print'>"
        "<label class='ctrl-label' for='topNSelect'>显示范围</label>"
        "<select id='topNSelect' class='ctrl-select'>"
        "<option value='all'>全部实验</option>"
        "<option value='3'>Top 3</option>"
        "<option value='5'>Top 5</option>"
        "<option value='10'>Top 10</option>"
        "</select>"
        "</div>"
        if charts_html
        else ""
    )

    baseline_section = ""
    if comp.is_comparable:
        selected_baseline = analysis.baseline_id or analysis.records[0].experiment_id
        options = "".join(
            f"<option value='{esc(r.experiment_id)}'{' selected' if r.experiment_id == selected_baseline else ''}>{esc(r.experiment_id)}</option>"
            for r in analysis.records
        )
        panels = []
        for baseline in analysis.records:
            changes = compare_to_baseline(analysis.records, baseline.experiment_id, comp)
            config_changes = compare_config_to_baseline(analysis.records, baseline.experiment_id)
            rows = []
            for rec in analysis.records:
                for metric, delta in changes[rec.experiment_id].items():
                    relative = delta["relative_percent"]
                    relative_text = "未定义（基线为 0）" if relative is None else f"{_format_num(relative)}%"
                    rows.append(
                        f"<tr><td>{esc(rec.experiment_id)}</td><td>{esc(metric)}</td>"
                        f"<td>{esc(_format_num(delta['absolute']))}</td><td>{esc(relative_text)}</td></tr>"
                    )
            config_rows = []
            for exp_id, per_key in config_changes.items():
                for key, change in per_key.items():
                    config_rows.append(
                        f"<tr><td>{esc(exp_id)}</td><td>{esc(key)}</td><td>{esc(change['kind'])}</td>"
                        f"<td>{esc(json.dumps(change['baseline'], ensure_ascii=False))}</td>"
                        f"<td>{esc(json.dumps(change['current'], ensure_ascii=False))}</td></tr>"
                    )
            config_table = (
                "<h3>相对基线的配置变化</h3><div class='table-wrap'><table>"
                "<thead><tr><th>实验</th><th>配置路径</th><th>类型</th><th>基线值</th><th>当前值</th></tr></thead>"
                f"<tbody>{''.join(config_rows)}</tbody></table></div>"
                if config_rows else "<p>配置与基线一致。</p>"
            )
            panels.append(
                f"<div class='baseline-panel{' is-hidden' if baseline.experiment_id != selected_baseline else ''}' "
                f"data-baseline-id='{esc(baseline.experiment_id)}'><div class='table-wrap'><table>"
                "<thead><tr><th>实验</th><th>指标</th><th>绝对差值（指标原单位）</th>"
                "<th>相对变化</th></tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table></div>{config_table}</div>"
            )
        baseline_section = (
            "<section class='card'><div class='section-head'><h2>Baseline 对比</h2>"
            "<label>选择基线 <select id='baselineSelect' class='ctrl-select'>"
            f"{options}</select></label></div>"
            "<p>绝对差值 = 实验值 − 基线值；相对变化以基线绝对值为分母。"
            "绝对差值保留指标原单位，不将比例值误写成百分比。</p>"
            f"{''.join(panels)}</section>"
        )

    tradeoff_section = ""
    if comp.is_comparable and len(analysis.records) > 1:
        cost = next((m for m in ("runtime", "latency") if m in comp.common_metrics), None)
        quality = next((m for m in comp.common_metrics if m not in {"runtime", "latency"}), None)
        if cost and quality:
            tradeoff_rows = "".join(
                f"<tr><td>{esc(rec.experiment_id)}</td><td>{esc(_format_num(rec.metrics[quality]))}</td>"
                f"<td>{esc(_format_num(rec.metrics[cost]))}</td></tr>"
                for rec in analysis.records
            )
            tradeoff_section = (
                "<section class='card'><h2>指标与耗时权衡</h2>"
                "<p>两列保留各自原单位；请结合指标优化方向查看，不能仅凭相关变化推断因果。</p>"
                "<div class='table-wrap'><table><thead><tr><th>实验</th>"
                f"<th>{esc(quality)}</th><th>{esc(cost)}</th></tr></thead>"
                f"<tbody>{tradeoff_rows}</tbody></table></div></section>"
            )

    calculation_section = ""
    if analysis.calculations:
        items = []
        for exp_id, calc in analysis.calculations.items():
            values = ", ".join(f"{esc(name)}={esc(_format_num(value))}" for name, value in calc.values.items())
            items.append(f"<li><strong>{esc(exp_id)}</strong>：正类 {esc(calc.positive_label)}；"
                         f"TP={calc.counts.tp}, FP={calc.counts.fp}, TN={calc.counts.tn}, FN={calc.counts.fn}；"
                         f"{values}；来源 {esc(calc.source)}；零分母结果为 0。</li>")
        calculation_section = "<section class='card'><h2>逐样本指标计算</h2><ul>" + "".join(items) + "</ul></section>"

    audit_section = ""
    if analysis.audit:
        findings = "".join(
            f"<tr><td>{esc(f.status)}</td><td>{esc(f.rule_id)}</td><td>{esc(f.location)}</td>"
            f"<td>{esc(f.evidence)}</td><td>{esc(f.reason)}</td><td>{esc(f.suggestion)}</td></tr>"
            for f in analysis.audit.findings
        )
        audit_section = (
            f"<section class='card'><h2>实验质量审计：{esc(analysis.audit.status)}</h2>"
            "<p>PASS 仅表示对应规则通过；WARN 表示证据不足或未验证；BLOCK 阻止跨实验排名。</p>"
            "<div class='table-wrap'><table><thead><tr><th>状态</th><th>规则</th><th>位置</th>"
            "<th>证据</th><th>原因</th><th>建议</th></tr></thead>"
            f"<tbody>{findings}</tbody></table></div></section>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
:root {{
  --bg: #f4f6fb;
  --surface: #ffffff;
  --surface-subtle: #f8fafc;
  --border: #e2e8f0;
  --text: #0f172a;
  --text-secondary: #475569;
  --text-muted: #64748b;
  --primary: #0f766e;
  --primary-light: #ccfbf1;
  --primary-grad: linear-gradient(90deg, #0d9488 0%, #2563eb 100%);
  --bar-muted: #94a3b8;
  --radius: 14px;
  --shadow: 0 4px 20px rgba(15, 23, 42, 0.06);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  padding: 28px 20px 48px;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}}
.container {{
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
}}
.hero {{
  background: linear-gradient(135deg, #0f172a 0%, #1e293b 55%, #134e4a 100%);
  color: #f8fafc;
  border-radius: 18px;
  padding: 28px 32px;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.14);
}}
.hero-top {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}}
.hero h1 {{
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.01em;
}}
.hero-bottom {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}}
.hero-actions {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}}
.action-btn {{
  appearance: none;
  border: 1px solid rgba(255, 255, 255, 0.22);
  background: rgba(255, 255, 255, 0.1);
  color: #f8fafc;
  padding: 6px 13px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}}
.action-btn:hover {{
  background: rgba(255, 255, 255, 0.2);
  border-color: rgba(255, 255, 255, 0.38);
}}
.status-badge {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
}}
.status-ok {{
  background: rgba(16, 185, 129, 0.18);
  color: #6ee7b7;
  border: 1px solid rgba(110, 231, 183, 0.35);
}}
.status-warn {{
  background: rgba(245, 158, 11, 0.18);
  color: #fcd34d;
  border: 1px solid rgba(252, 211, 77, 0.35);
}}
.hero-pills {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}}
.hero-pill {{
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.14);
  color: #e2e8f0;
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 13px;
}}
.hero-pill.accent {{
  background: rgba(45, 212, 191, 0.18);
  border-color: rgba(45, 212, 191, 0.35);
  color: #99f6e4;
}}
.kpi-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 16px;
}}
.kpi-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px 20px;
  box-shadow: var(--shadow);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}}
.kpi-card:hover {{
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.09);
}}
.kpi-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}}
.kpi-metric {{
  font-size: 13px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--text-secondary);
}}
.dir-pill {{
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}}
.dir-higher {{ background: #ecfdf5; color: #047857; }}
.dir-lower {{ background: #eff6ff; color: #1d4ed8; }}
.kpi-value {{
  font-size: 28px;
  font-weight: 700;
  color: var(--text);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  margin-bottom: 8px;
}}
.kpi-sub {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: var(--text-muted);
}}
.kpi-sub strong {{ color: var(--primary); }}
.kpi-delta {{
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  padding: 1px 8px;
  border-radius: 6px;
  font-variant-numeric: tabular-nums;
  font-size: 12px;
}}
.card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 22px 24px;
  box-shadow: var(--shadow);
}}
.section-head {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}}
.section-head h2 {{
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--text);
  display: flex;
  align-items: center;
  gap: 8px;
}}
.section-head h2::before {{
  content: "";
  display: inline-block;
  width: 4px;
  height: 18px;
  border-radius: 4px;
  background: var(--primary-grad);
}}
.toolbar {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}}
.ctrl-input, .ctrl-select {{
  height: 34px;
  padding: 0 11px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface-subtle);
  color: var(--text);
  font-size: 13px;
  outline: none;
  transition: border-color 0.15s ease, background 0.15s ease;
}}
.ctrl-input {{
  min-width: 220px;
}}
.ctrl-input:focus, .ctrl-select:focus {{
  border-color: #0d9488;
  background: #ffffff;
}}
.ctrl-btn {{
  height: 34px;
  padding: 0 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: #ffffff;
  color: var(--text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}}
.ctrl-btn:hover {{
  background: var(--surface-subtle);
  color: var(--text);
}}
.ctrl-label {{
  font-size: 13px;
  color: var(--text-muted);
}}
.match-count {{
  font-size: 12px;
  color: var(--text-muted);
  margin-left: 4px;
  font-variant-numeric: tabular-nums;
}}
.chart-controls {{
  display: flex;
  align-items: center;
  gap: 8px;
}}
.table-wrap {{
  overflow-x: auto;
  border: 1px solid var(--border);
  border-radius: 10px;
}}
table {{
  border-collapse: collapse;
  width: 100%;
  font-size: 14px;
}}
thead th {{
  background: var(--surface-subtle);
  color: var(--text-secondary);
  font-weight: 600;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  padding: 12px 14px;
  text-align: left;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
  user-select: none;
}}
thead th.sortable {{
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease;
}}
thead th.sortable:hover {{
  background: #eef2f7;
  color: var(--text);
}}
thead th.sort-active {{
  color: var(--primary);
}}
.sort-icon {{
  display: inline-block;
  margin-left: 5px;
  font-size: 11px;
  opacity: 0.45;
}}
thead th.sort-active .sort-icon {{
  opacity: 1;
}}
tbody td {{
  padding: 12px 14px;
  border-bottom: 1px solid #f1f5f9;
  color: var(--text);
  vertical-align: middle;
}}
tbody tr:last-child td {{ border-bottom: none; }}
tbody tr:hover {{ background: #f8fafc; }}
tbody tr.is-hidden {{ display: none; }}
th.num, td.num {{
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.muted {{ color: var(--text-muted); }}
.exp-id-cell {{
  white-space: nowrap;
  font-weight: 600;
}}
.rank-badge {{
  display: inline-block;
  margin-right: 8px;
  padding: 1px 7px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
}}
.rank-1 {{ background: #fef3c7; color: #b45309; }}
.rank-2 {{ background: #e2e8f0; color: #334155; }}
.rank-3 {{ background: #ffedd5; color: #c2410c; }}
.rank-other {{ background: #f1f5f9; color: #64748b; }}
.model-tag {{
  display: inline-block;
  padding: 2px 9px;
  border-radius: 6px;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 500;
  font-size: 13px;
}}
.split-pill {{
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 12px;
}}
.best-val {{
  display: inline-block;
  padding: 2px 8px;
  border-radius: 6px;
  background: var(--primary-light);
  color: var(--primary);
  font-weight: 700;
}}
.cfg-code {{
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  background: #f1f5f9;
  color: #334155;
  padding: 3px 7px;
  border-radius: 6px;
  white-space: nowrap;
}}
.source-cell {{
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-muted);
  font-size: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}}
.charts-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 16px;
}}
.chart-card {{
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 18px;
}}
.chart-header {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 14px;
}}
.chart-header h3 {{
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
}}
.chart-meta {{
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}}
.meta-chip {{
  font-size: 12px;
  padding: 2px 9px;
  border-radius: 999px;
  background: #ffffff;
  border: 1px solid var(--border);
  color: var(--primary);
  font-weight: 600;
}}
.meta-chip.muted {{
  color: var(--text-muted);
  font-weight: 500;
}}
.bar-list {{
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.bar-row {{
  display: grid;
  grid-template-columns: minmax(90px, 130px) 1fr 68px;
  align-items: center;
  gap: 12px;
}}
.bar-row.is-hidden {{ display: none; }}
.bar-label {{
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.bar-row.is-best .bar-label {{
  color: var(--text);
}}
.best-star {{
  color: #f59e0b;
  margin-right: 4px;
}}
.bar-track {{
  height: 22px;
  background: #e2e8f0;
  border-radius: 999px;
  overflow: hidden;
}}
.bar-fill {{
  height: 100%;
  background: var(--bar-muted);
  border-radius: 999px;
  transition: width 0.3s ease;
}}
.bar-fill.best {{
  background: var(--primary-grad);
}}
.bar-value {{
  text-align: right;
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--text-secondary);
}}
.bar-row.is-best .bar-value {{
  color: var(--primary);
  font-weight: 700;
}}
.conclusions-list {{
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.conclusions-list li {{
  position: relative;
  padding: 12px 16px 12px 38px;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-left: 3px solid var(--primary);
  border-radius: 10px;
  font-size: 14px;
  color: var(--text);
}}
.conclusions-list li::before {{
  content: "✓";
  position: absolute;
  left: 14px;
  top: 12px;
  color: var(--primary);
  font-weight: 700;
}}
.alert-box.warning {{
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: var(--radius);
  padding: 14px 18px;
  color: #92400e;
  font-size: 14px;
}}
.alert-title {{
  font-weight: 700;
  margin-bottom: 6px;
}}
.alert-box ul {{
  margin: 0;
  padding-left: 18px;
}}
.empty-note {{
  margin: 0;
  padding: 16px;
  background: var(--surface-subtle);
  border-radius: 10px;
  color: var(--text-muted);
  font-size: 14px;
}}
.empty-filter-row td {{
  text-align: center;
  color: var(--text-muted);
  padding: 20px;
}}
.footer {{
  text-align: center;
  font-size: 12px;
  color: var(--text-muted);
  padding-top: 4px;
}}
@media (max-width: 768px) {{
  body {{ padding: 14px 12px 32px; }}
  .hero {{ padding: 20px; }}
  .hero h1 {{ font-size: 20px; }}
  .card {{ padding: 16px; }}
  .ctrl-input {{ min-width: 160px; flex: 1; }}
  .charts-grid {{ grid-template-columns: 1fr; }}
  .bar-row {{ grid-template-columns: 88px 1fr 56px; gap: 8px; }}
}}
@media print {{
  body {{ background: #ffffff; padding: 0; }}
  .no-print {{ display: none !important; }}
  .card, .kpi-card, .hero {{ box-shadow: none; break-inside: avoid; }}
}}
</style>
</head>
<body>
<div class="container">
  <header class="hero">
    <div class="hero-top">
      <h1>{esc(title)}</h1>
      <span class="status-badge {status_class}">可比性状态：{esc(status_badge)}</span>
    </div>
    <div class="hero-bottom">
      <div class="hero-pills">{''.join(meta_pills)}</div>
      <div class="hero-actions no-print">
        <button type="button" id="copyConclusionsBtn" class="action-btn">复制结论</button>
        <button type="button" id="printReportBtn" class="action-btn">打印 / 导出 PDF</button>
      </div>
    </div>
  </header>

  {warnings_html}
  {kpi_section}
  {calculation_section}
  {audit_section}
  {baseline_section}
  {tradeoff_section}

  <section class="card">
    <div class="section-head">
      <h2>实验结果汇总表</h2>
      <div class="toolbar no-print">
        <input id="searchInput" class="ctrl-input" type="search" placeholder="搜索 ID / 模型 / 任务 / 配置 / 来源...">
        <select id="modelFilter" class="ctrl-select" aria-label="按模型筛选">
          <option value="">全部模型 ({len(unique_models)})</option>
          {model_options}
        </select>
        {dataset_filter_html}
        <button type="button" id="resetFilterBtn" class="ctrl-btn">重置</button>
        <span id="matchCount" class="match-count">显示 {len(analysis.records)} / {len(analysis.records)} 条</span>
      </div>
    </div>
    <div class="table-wrap">
      <table id="summaryTable">
        <thead>
          <tr>
            <th class="sortable" data-col="0" data-type="text">Experiment ID<span class="sort-icon">↕</span></th>
            <th class="sortable" data-col="1" data-type="text">Model<span class="sort-icon">↕</span></th>
            <th class="sortable" data-col="2" data-type="text">Dataset<span class="sort-icon">↕</span></th>
            <th class="sortable" data-col="3" data-type="text">Task<span class="sort-icon">↕</span></th>
            <th class="sortable" data-col="4" data-type="text">Split<span class="sort-icon">↕</span></th>
            {metric_headers}
            <th class="sortable" data-col="{cfg_col_idx}" data-type="text">Config<span class="sort-icon">↕</span></th>
            <th class="sortable" data-col="{src_col_idx}" data-type="text">Source<span class="sort-icon">↕</span></th>
          </tr>
        </thead>
        <tbody id="summaryTbody">
          {''.join(rows_html)}
          <tr id="emptyFilterRow" class="empty-filter-row is-hidden">
            <td colspan="{7 + len(metrics_cols)}">没有匹配当前筛选条件的实验记录。</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <section class="card">
    <div class="section-head">
      <h2>指标可视化与对比</h2>
      {chart_controls_html}
    </div>
    <p>图表随筛选显示相应实验；最优值、排名和分析结论依据本次完整导入集合。</p>
    {f"<div class='charts-grid'>{''.join(charts_html)}</div>" if charts_html else "<p class='empty-note'>不可直接比较，已省略图表。</p>"}
  </section>

  {config_diff_section}

  <section class="card">
    <div class="section-head"><h2>分析结论</h2></div>
    <ul id="conclusionsList" class="conclusions-list">{conclusions_li}</ul>
  </section>

  <footer class="footer">Generated by ExperimentLens · Static Self-Contained Report</footer>
</div>
<script>
(function () {{
  const tbody = document.getElementById("summaryTbody");
  const dataRows = tbody ? Array.from(tbody.querySelectorAll("tr[data-exp-id]")) : [];
  const emptyRow = document.getElementById("emptyFilterRow");
  const searchInput = document.getElementById("searchInput");
  const modelFilter = document.getElementById("modelFilter");
  const datasetFilter = document.getElementById("datasetFilter");
  const resetBtn = document.getElementById("resetFilterBtn");
  const matchCount = document.getElementById("matchCount");
  const topNSelect = document.getElementById("topNSelect");
  const barRows = Array.from(document.querySelectorAll(".bar-row[data-exp-id]"));
  const headers = Array.from(document.querySelectorAll("#summaryTable thead th.sortable"));
  const baselineSelect = document.getElementById("baselineSelect");
  if (baselineSelect) baselineSelect.addEventListener("change", () => {{
    document.querySelectorAll(".baseline-panel").forEach((panel) => {{
      panel.classList.toggle("is-hidden", panel.dataset.baselineId !== baselineSelect.value);
    }});
  }});

  let sortState = {{ col: -1, dir: "desc" }};

  function applyFilters() {{
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    const model = modelFilter ? modelFilter.value : "";
    const dataset = datasetFilter ? datasetFilter.value : "";
    const topNVal = topNSelect ? topNSelect.value : "all";
    const topN = topNVal === "all" ? Infinity : parseInt(topNVal, 10);

    const visibleIds = new Set();
    dataRows.forEach((row) => {{
      const hitSearch = !q || (row.dataset.search || "").includes(q);
      const hitModel = !model || row.dataset.model === model;
      const hitDataset = !dataset || row.dataset.dataset === dataset;
      const visible = hitSearch && hitModel && hitDataset;
      row.classList.toggle("is-hidden", !visible);
      if (visible) visibleIds.add(row.dataset.expId);
    }});

    if (emptyRow) {{
      emptyRow.classList.toggle("is-hidden", visibleIds.size > 0);
    }}
    if (matchCount) {{
      matchCount.textContent = "显示 " + visibleIds.size + " / " + dataRows.length + " 条";
    }}

    barRows.forEach((bar) => {{
      const expId = bar.dataset.expId;
      const rank = parseInt(bar.dataset.rank || "999999", 10);
      const visible = visibleIds.has(expId) && rank <= topN;
      bar.classList.toggle("is-hidden", !visible);
    }});
  }}

  function sortTable(colIdx, type) {{
    if (sortState.col === colIdx) {{
      sortState.dir = sortState.dir === "desc" ? "asc" : "desc";
    }} else {{
      sortState.col = colIdx;
      sortState.dir = type === "number" ? "desc" : "asc";
    }}

    const factor = sortState.dir === "asc" ? 1 : -1;
    dataRows.sort((a, b) => {{
      const cellA = a.children[colIdx];
      const cellB = b.children[colIdx];
      const rawA = cellA ? (cellA.dataset.sortVal || "") : "";
      const rawB = cellB ? (cellB.dataset.sortVal || "") : "";
      if (type === "number") {{
        if (rawA === "" || rawB === "") {{
          if (rawA === rawB) return (a.dataset.expId || "").localeCompare(b.dataset.expId || "");
          return rawA === "" ? 1 : -1;
        }}
        const numA = rawA === "" ? -Infinity : parseFloat(rawA);
        const numB = rawB === "" ? -Infinity : parseFloat(rawB);
        if (numA !== numB) return (numA - numB) * factor;
        return (a.dataset.expId || "").localeCompare(b.dataset.expId || "");
      }}
      return rawA.localeCompare(rawB, "zh-CN", {{ numeric: true }}) * factor;
    }});

    dataRows.forEach((row) => tbody.insertBefore(row, emptyRow));

    headers.forEach((th) => {{
      const icon = th.querySelector(".sort-icon");
      const isCurrent = parseInt(th.dataset.col, 10) === colIdx;
      th.classList.toggle("sort-active", isCurrent);
      if (icon) {{
        icon.textContent = isCurrent ? (sortState.dir === "asc" ? "↑" : "↓") : "↕";
      }}
    }});
  }}

  headers.forEach((th) => {{
    th.addEventListener("click", () => {{
      sortTable(parseInt(th.dataset.col, 10), th.dataset.type || "text");
    }});
  }});

  if (searchInput) searchInput.addEventListener("input", applyFilters);
  if (modelFilter) modelFilter.addEventListener("change", applyFilters);
  if (datasetFilter) datasetFilter.addEventListener("change", applyFilters);
  if (topNSelect) topNSelect.addEventListener("change", applyFilters);
  if (resetBtn) {{
    resetBtn.addEventListener("click", () => {{
      if (searchInput) searchInput.value = "";
      if (modelFilter) modelFilter.value = "";
      if (datasetFilter) datasetFilter.value = "";
      if (topNSelect) topNSelect.value = "all";
      applyFilters();
    }});
  }}

  const printBtn = document.getElementById("printReportBtn");
  if (printBtn) {{
    printBtn.addEventListener("click", () => window.print());
  }}

  const copyBtn = document.getElementById("copyConclusionsBtn");
  const conclusionsList = document.getElementById("conclusionsList");
  if (copyBtn && conclusionsList) {{
    copyBtn.addEventListener("click", () => {{
      const text = Array.from(conclusionsList.querySelectorAll("li"))
        .map((li) => "- " + li.textContent.trim())
        .join("\\n");
      const markCopied = () => {{
        const prev = copyBtn.textContent;
        copyBtn.textContent = "已复制 ✓";
        setTimeout(() => {{ copyBtn.textContent = prev; }}, 1600);
      }};
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(text).then(markCopied).catch(() => {{
          fallbackCopy(text, markCopied);
        }});
      }} else {{
        fallbackCopy(text, markCopied);
      }}
    }});
  }}

  function fallbackCopy(text, onDone) {{
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {{
      document.execCommand("copy");
      onDone();
    }} catch (_) {{}}
    document.body.removeChild(ta);
  }}
}})();
</script>
</body>
</html>
"""

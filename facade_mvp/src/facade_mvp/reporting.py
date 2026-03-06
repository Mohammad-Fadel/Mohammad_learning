from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import ComplianceReport


def write_report(report: ComplianceReport, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    md_path = output_dir / "report.md"

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "summary": report.summary,
                "unsupported_files": report.unsupported_files,
                "metadata": report.metadata,
                "matches": [asdict(match) for match in report.matches],
            },
            f,
            indent=2,
        )

    md_path.write_text(_to_markdown(report), encoding="utf-8")
    return json_path, md_path


def _to_markdown(report: ComplianceReport) -> str:
    lines = [
        "# Facade Compliance Report",
        "",
        "## Summary",
        "",
        f"- PASS: {report.summary.get('PASS', 0)}",
        f"- PARTIAL: {report.summary.get('PARTIAL', 0)}",
        f"- FAIL: {report.summary.get('FAIL', 0)}",
        f"- MISSING_EVIDENCE: {report.summary.get('MISSING_EVIDENCE', 0)}",
        "",
        "## Findings",
        "",
        "| Check | Status | Requirement | Matched Product | Matched Value | Confidence |",
        "|---|---|---|---|---|---|",
    ]

    for match in sorted(report.matches, key=lambda x: x.key):
        req_value = _render_value(match.requirement_value, match.requirement_unit)
        matched_value = _render_value(match.matched_value, match.matched_unit)
        lines.append(
            f"| {match.label} | {match.status} | {req_value} | {match.matched_product or '-'} | {matched_value} | {match.confidence:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Unsupported Files",
            "",
        ]
    )
    if report.unsupported_files:
        lines.append(f"- Total unsupported: {len(report.unsupported_files)}")
        lines.extend(f"- {path}" for path in report.unsupported_files[:30])
        if len(report.unsupported_files) > 30:
            lines.append(f"- ... and {len(report.unsupported_files) - 30} more")
    else:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def _render_value(value: float | None, unit: str | None) -> str:
    if value is None:
        return "-"
    if unit:
        return f"{value} {unit}"
    return str(value)

from __future__ import annotations

import json
from pathlib import Path

from facade_mvp.cli import main as cli_main
from facade_mvp.pipeline import run_pipeline


FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _case_dirs(case_name: str) -> tuple[Path, Path]:
    contractor_dir = FIXTURES_DIR / case_name / "contractor"
    supplier_dir = FIXTURES_DIR / case_name / "supplier"
    return contractor_dir, supplier_dir


def _status_map(report) -> dict[str, str]:
    return {match.key: match.status for match in report.matches}


def test_golden_case_1_matches_expected_statuses() -> None:
    contractor_dir, supplier_dir = _case_dirs("golden_case_1")
    expected_path = FIXTURES_DIR / "golden_case_1" / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))

    report = run_pipeline(contractor_dir=contractor_dir, supplier_dir=supplier_dir)

    assert _status_map(report) == expected["statuses"]
    assert report.summary == expected["summary"]
    assert any(path.endswith(".dwg") for path in report.unsupported_files)


def test_golden_case_2_all_core_checks_pass() -> None:
    contractor_dir, supplier_dir = _case_dirs("golden_case_2")

    report = run_pipeline(contractor_dir=contractor_dir, supplier_dir=supplier_dir)

    statuses = _status_map(report)
    assert statuses["thermal_uw"] == "PASS"
    assert statuses["acoustic"] == "PASS"
    assert statuses["warranty"] == "PASS"
    assert report.summary == {"PASS": 3}
    assert report.unsupported_files == []


def test_cli_generates_report_files(tmp_path: Path) -> None:
    contractor_dir, supplier_dir = _case_dirs("golden_case_1")
    output_dir = tmp_path / "out"

    exit_code = cli_main(
        [
            "--contractor-dir",
            str(contractor_dir),
            "--supplier-dir",
            str(supplier_dir),
            "--output-dir",
            str(output_dir),
        ]
    )

    assert exit_code == 0
    json_path = output_dir / "report.json"
    md_path = output_dir / "report.md"
    assert json_path.exists()
    assert md_path.exists()

    report_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert "summary" in report_json
    assert "matches" in report_json
    assert len(report_json["matches"]) >= 1


from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import run_pipeline
from .reporting import write_report


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run facade compliance MVP pipeline.")
    parser.add_argument("--contractor-dir", required=True, help="Path to contractor project folder.")
    parser.add_argument("--supplier-dir", required=True, help="Path to supplier catalog folder.")
    parser.add_argument("--output-dir", required=True, help="Path to output directory.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    contractor_dir = Path(args.contractor_dir).expanduser().resolve()
    supplier_dir = Path(args.supplier_dir).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()

    if not contractor_dir.exists():
        print(f"Contractor directory not found: {contractor_dir}")
        return 1
    if not supplier_dir.exists():
        print(f"Supplier directory not found: {supplier_dir}")
        return 1

    report = run_pipeline(contractor_dir=contractor_dir, supplier_dir=supplier_dir)
    json_path, md_path = write_report(report, output_dir=output_dir)

    print("MVP compliance check completed.")
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")
    print("Summary:", report.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


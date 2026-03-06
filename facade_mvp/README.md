# Facade Compliance MVP

Lean, deterministic MVP pipeline for checking contractor facade requirements against supplier product documents.

## What this MVP does
- Ingests contractor and supplier folders recursively.
- Extracts text from `pdf`, `docx`, and `xlsx` files.
- Classifies documents by content and filename hints.
- Normalizes requirement/capability snippets into a small canonical checklist.
- Runs rule-based matching to produce `PASS`, `PARTIAL`, `FAIL`, or `MISSING_EVIDENCE`.
- Writes JSON + Markdown reports with traceable evidence.

## What this MVP does not do
- No CAD parsing (`dwg` files are logged as unsupported inputs).
- No LLM inference, OCR, or advanced NLP.
- No UI or authentication layer.

## Quick start
```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python -m facade_mvp.cli \
  --contractor-dir "/Users/mohammadabdollah/Mohammad_learning/MVP Workshop/Contractor Side/Project Sample No.2" \
  --supplier-dir "/Users/mohammadabdollah/Mohammad_learning/MVP Workshop/Supplier Side" \
  --output-dir "/Users/mohammadabdollah/Mohammad_learning/facade_mvp/output/sample_project_2"
```

## Output
- `report.json`: full machine-readable result.
- `report.md`: human-readable report.

## Extension points
- Add OCR for scanned PDFs.
- Add DWG/DXF parsing adapter.
- Replace keyword extraction with stricter spec parsers and confidence calibration.

# Facade Compliance MVP

Lean, deterministic MVP pipeline for checking contractor facade requirements against supplier product documents.

Full technical documentation:
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/TECHNICAL_DOCUMENTATION.md`

## What this MVP does
- Ingests contractor and supplier folders recursively.
- Extracts text from `pdf`, `docx`, `xlsx`, and `txt` files.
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

## Web GUI
Run a local GUI for:
- Contractor project upload
- Producer catalogue upload/update
- Producer tabs with product visibility
- Compliance run against selected producer catalogue

```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
PYTHONPATH=src python3 -m facade_mvp.webapp --host 127.0.0.1 --port 8000
```

Then open: `http://127.0.0.1:8000`

### Web app data layout
The GUI stores data under:
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/data/projects/<project_name>/contractor_docs/`
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/data/producers/<producer_name>/<product_name>/`
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/data/reports/<project>__<producer>__<timestamp>/`

## Output
- `report.json`: full machine-readable result.
- `report.md`: human-readable report.

## Tests
```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
pip install -r requirements-dev.txt
pytest
```

Golden fixtures are stored under:
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/tests/fixtures/golden_case_1`
- `/Users/mohammadabdollah/Mohammad_learning/facade_mvp/tests/fixtures/golden_case_2`

## Extension points
- Add OCR for scanned PDFs.
- Add DWG/DXF parsing adapter.
- Replace keyword extraction with stricter spec parsers and confidence calibration.

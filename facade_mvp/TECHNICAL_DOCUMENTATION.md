# Facade Compliance MVP Technical Documentation

Last updated: 2026-03-06

## 1. Project Purpose

This project is a minimum viable platform to:

1. Ingest contractor project documents.
2. Ingest producer/supplier catalogue documents grouped by producer and product.
3. Extract requirements and product capabilities from heterogeneous files.
4. Run deterministic compliance matching.
5. Produce traceable reports (`JSON` + `Markdown`).
6. Provide a browser GUI for uploading data and running checks.

The implementation intentionally favors low operational complexity and no hard dependency on external services.

## 2. High-Level Architecture

```mermaid
flowchart LR
  A["GUI (Single HTML/JS)"] --> B["HTTP Server (webapp.py)"]
  B --> C["Data Storage on Disk"]
  B --> D["Pipeline (run_pipeline)"]
  D --> E["Ingestion"]
  E --> F["Extraction"]
  F --> G["Normalization"]
  G --> H["Rule Matching"]
  H --> I["Report Writer"]
  I --> C
  C --> A
```

## 3. Repository Structure

```text
facade_mvp/
  README.md
  TECHNICAL_DOCUMENTATION.md
  requirements.txt
  requirements-dev.txt
  pytest.ini
  src/facade_mvp/
    cli.py
    webapp.py
    pipeline.py
    ingestion.py
    extractors.py
    normalization.py
    matching.py
    reporting.py
    models.py
  tests/
    fixtures/
      golden_case_1/
      golden_case_2/
    test_golden_pipeline.py
    test_webapp_utils.py
    test_ingestion_utils.py
```

## 4. Runtime Data Layout

The web GUI stores runtime data under `facade_mvp/data/`:

```text
data/
  projects/
    <project_name>/
      contractor_docs/
        <uploaded files>
  producers/
    <producer_name>/
      <product_name>/
        <uploaded files>
  reports/
    <project>__<producer>__<timestamp>/
      report.json
      report.md
```

Notes:

1. Names are sanitized into filesystem-safe tokens (`_safe_name` in `webapp.py`).
2. File name collisions are handled by suffixing (`_2`, `_3`, ...).

## 5. Core Modules

## 5.1 `models.py`

Defines dataclasses:

1. `Document`
2. `Requirement`
3. `Capability`
4. `MatchResult`
5. `ComplianceReport`

These are the core data contracts between pipeline stages.

## 5.2 `extractors.py`

Supported textual extensions:

1. `.pdf`
2. `.docx`
3. `.xlsx`
4. `.txt`

Behavior:

1. PDF: uses `pdftotext` if available; otherwise ASCII salvage fallback.
2. DOCX: parses `word/document.xml` from zip container.
3. XLSX: parses `sharedStrings.xml` + worksheet XML.
4. TXT: UTF-8 then Latin-1 fallback.

Limitations:

1. No OCR.
2. No CAD text extraction (`.dwg` unsupported).
3. PDF fallback can be noisy when `pdftotext` is unavailable.

## 5.3 `ingestion.py`

Responsibilities:

1. Discover files recursively.
2. Enrich with extracted text and category.
3. Mark unsupported files.
4. Infer product name for supplier docs.

Important behavior:

1. Product inference now uses `parts[-2]` to support both:
   - `supplier_root/<product>/<file>`
   - `supplier_root/<supplier>/<product>/<file>`

## 5.4 `normalization.py`

Defines canonical check keys and extraction keywords:

1. `system_type`
2. `thermal_uw`
3. `shgc`
4. `air_tightness`
5. `water_tightness`
6. `wind_load`
7. `acoustic`
8. `fire_rating`
9. `warranty`
10. `finish`

Numeric extraction:

1. First number per matching line.
2. Per-key sanity ranges to reduce garbage values.

## 5.5 `matching.py`

Matching workflow:

1. Group capabilities by canonical key.
2. For each requirement, rank candidate capabilities.
3. Evaluate by deterministic rules:
   - Max-threshold keys (`thermal_uw`, etc.)
   - Min-threshold keys (`acoustic`, `warranty`, etc.)
4. De-duplicate to best result per key.

Statuses:

1. `PASS`
2. `PARTIAL`
3. `FAIL`
4. `MISSING_EVIDENCE`

## 5.6 `pipeline.py`

Orchestration:

1. Discover contractor + supplier docs.
2. Extract + classify.
3. Build requirements and capabilities.
4. Run matching.
5. Return `ComplianceReport`.

## 5.7 `reporting.py`

Outputs:

1. `report.json` (machine-readable)
2. `report.md` (human-readable)

Includes:

1. Summary counts.
2. Match rows.
3. Unsupported file list (capped display in markdown).

## 5.8 `cli.py`

Command-line runner for direct folder-to-folder checks:

```bash
PYTHONPATH=src python3 -m facade_mvp.cli \
  --contractor-dir "<path>" \
  --supplier-dir "<path>" \
  --output-dir "<path>"
```

## 5.9 `webapp.py`

Dependency-free local web app (`http.server`) with:

1. Embedded HTML/CSS/JS UI.
2. JSON API endpoints.
3. Upload parsing (`multipart/form-data`) without external libs.
4. Runtime state and report exposure.

## 6. GUI + API Specification

## 6.1 `GET /`

Returns HTML single-page app.

## 6.2 `GET /api/state`

Returns projects/producers/products summary:

```json
{
  "ok": true,
  "state": {
    "projects": [{"name": "ProjectA", "files": 12, "path": "..."}],
    "producers": [{"name": "ProducerX", "products": [...], "files": 25, "path": "..."}]
  }
}
```

## 6.3 `POST /api/upload/project`

Multipart form fields:

1. `project_name` (text)
2. `files` (one or more files)

Effect:

1. Stores files under `data/projects/<project_name>/contractor_docs/`.
2. Returns updated state.

## 6.4 `POST /api/upload/catalogue`

Multipart form fields:

1. `producer_name` (text)
2. `product_name` (text)
3. `files` (one or more files)

Effect:

1. Stores files under `data/producers/<producer_name>/<product_name>/`.
2. Returns updated state.

## 6.5 `POST /api/run-check`

JSON body:

```json
{
  "project_name": "ProjectA",
  "producer_name": "ProducerX"
}
```

Effect:

1. Runs `run_pipeline(contractor_dir, supplier_dir)`.
2. Writes report files under `data/reports/<project>__<producer>__<timestamp>/`.
3. Returns summary, matches, metadata, and report paths.

## 7. Frontend Behavior

The single-page app (embedded in `webapp.py`) has two primary tabs:

1. `Compliance Check`
2. `Producer Catalogues`

Producer UX:

1. Upload producer + product files.
2. Each producer becomes a sub-tab.
3. Product list with file counts is shown per producer.

Compliance UX:

1. Upload contractor files to a named project.
2. Select project and producer.
3. Run compliance.
4. View summary + match table + report paths.

## 8. Local Development and Operations

## 8.1 Run CLI

```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
PYTHONPATH=src python3 -m facade_mvp.cli \
  --contractor-dir "/path/to/contractor" \
  --supplier-dir "/path/to/supplier_or_producer_root" \
  --output-dir "/path/to/output"
```

## 8.2 Run Web GUI

```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
PYTHONPATH=src python3 -m facade_mvp.webapp --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## 8.3 Python / Environment Notes

1. Project currently runs on standard Python without third-party runtime dependencies.
2. Test suite uses `pytest` (development dependency).

## 9. Testing Strategy

## 9.1 Automated Tests

Files:

1. `test_golden_pipeline.py`: pipeline + CLI regression with deterministic fixtures.
2. `test_webapp_utils.py`: multipart parsing, state generation, unicode-safe names.
3. `test_ingestion_utils.py`: product name inference across directory layouts.

Run:

```bash
cd /Users/mohammadabdollah/Mohammad_learning/facade_mvp
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

## 9.2 Manual E2E Test (Web)

1. Start server.
2. Upload one project file set.
3. Upload one producer/product catalogue set.
4. Run check.
5. Verify report files exist in `data/reports/...`.

## 10. Known Limitations

1. PDF extraction quality depends on `pdftotext` availability.
2. No OCR for scanned documents.
3. No authentication or authorization.
4. No background job queue; heavy runs are synchronous per request.
5. No persistent database; filesystem is the storage layer.
6. No API schema validation library or OpenAPI generation.

## 11. Security and Safety Notes

Current baseline controls:

1. Name sanitization before filesystem writes.
2. File collisions handled safely (no overwrite).
3. No command execution from uploaded content.

Gaps to close before production:

1. AuthN/AuthZ for upload and run endpoints.
2. File size limits and request timeouts.
3. Malware scanning / content validation.
4. Stronger multipart parser hardening.
5. Upload quotas and rate limiting.

## 12. Extensibility Plan

Priority extensions:

1. Replace PDF fallback with robust parser + OCR pipeline.
2. Add asynchronous job queue and progress tracking.
3. Add richer domain schema and evidence-level trace extraction.
4. Add per-producer quality dashboards and versioned catalogues.
5. Add user accounts and role-based access.

## 13. Handover Checklist

When resuming this project later:

1. Read this file first.
2. Start web app and run a quick upload + run-check.
3. Run test suite to validate baseline.
4. Check `data/` for current operational datasets.
5. Prioritize PDF/OCR quality and auth if moving beyond MVP.


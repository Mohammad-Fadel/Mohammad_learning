from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .pipeline import run_pipeline
from .reporting import write_report


def _project_root() -> Path:
    # /.../facade_mvp/src/facade_mvp/webapp.py -> /.../facade_mvp
    return Path(__file__).resolve().parents[2]


def _safe_name(raw: str, fallback: str = "item") -> str:
    cleaned = re.sub(r"[^\w.-]+", "_", raw.strip(), flags=re.UNICODE)
    cleaned = cleaned.strip("._-")
    return cleaned or fallback


def _unique_file_path(base_dir: Path, filename: str) -> Path:
    safe = _safe_name(Path(filename).name, fallback="upload.bin")
    candidate = base_dir / safe
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2
    while True:
        alt = base_dir / f"{stem}_{counter}{suffix}"
        if not alt.exists():
            return alt
        counter += 1


def _count_files(root: Path) -> int:
    if not root.exists():
        return 0
    return sum(1 for p in root.rglob("*") if p.is_file())


def _list_state(projects_dir: Path, producers_dir: Path) -> dict[str, Any]:
    projects = []
    if projects_dir.exists():
        for project_dir in sorted([p for p in projects_dir.iterdir() if p.is_dir()], key=lambda x: x.name.lower()):
            contractor_dir = project_dir / "contractor_docs"
            projects.append(
                {
                    "name": project_dir.name,
                    "files": _count_files(contractor_dir),
                    "path": str(contractor_dir.resolve()),
                }
            )

    producers = []
    if producers_dir.exists():
        for producer_dir in sorted([p for p in producers_dir.iterdir() if p.is_dir()], key=lambda x: x.name.lower()):
            products = []
            for product_dir in sorted([p for p in producer_dir.iterdir() if p.is_dir()], key=lambda x: x.name.lower()):
                products.append(
                    {
                        "name": product_dir.name,
                        "files": _count_files(product_dir),
                        "path": str(product_dir.resolve()),
                    }
                )
            producers.append(
                {
                    "name": producer_dir.name,
                    "products": products,
                    "files": sum(product["files"] for product in products),
                    "path": str(producer_dir.resolve()),
                }
            )
    return {"projects": projects, "producers": producers}


@dataclass
class UploadedFile:
    filename: str
    content_type: str
    content: bytes


def _parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], dict[str, list[UploadedFile]]]:
    boundary_match = re.search(r"boundary=([^;]+)", content_type)
    if not boundary_match:
        raise ValueError("Missing multipart boundary.")

    boundary = boundary_match.group(1).strip().strip('"')
    delimiter = f"--{boundary}".encode("utf-8")
    segments = body.split(delimiter)

    fields: dict[str, str] = {}
    files: dict[str, list[UploadedFile]] = {}

    for segment in segments:
        segment = segment.strip()
        if not segment or segment == b"--":
            continue

        header_blob, separator, data = segment.partition(b"\r\n\r\n")
        if not separator:
            continue
        data = data.rstrip(b"\r\n")

        header_lines = header_blob.decode("utf-8", errors="ignore").split("\r\n")
        part_headers: dict[str, str] = {}
        for line in header_lines:
            if ":" in line:
                key, value = line.split(":", 1)
                part_headers[key.strip().lower()] = value.strip()

        disposition = part_headers.get("content-disposition", "")
        name_match = re.search(r'name="([^"]+)"', disposition)
        if not name_match:
            continue
        field_name = name_match.group(1)

        filename_match = re.search(r'filename="([^"]*)"', disposition)
        if filename_match and filename_match.group(1):
            upload = UploadedFile(
                filename=Path(filename_match.group(1)).name,
                content_type=part_headers.get("content-type", "application/octet-stream"),
                content=data,
            )
            files.setdefault(field_name, []).append(upload)
        else:
            fields[field_name] = data.decode("utf-8", errors="ignore")

    return fields, files


def _read_json(body: bytes) -> dict[str, Any]:
    text = body.decode("utf-8", errors="ignore")
    if not text:
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object.")
    return data


def _save_uploads(target_dir: Path, uploaded_files: list[UploadedFile]) -> list[str]:
    target_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[str] = []
    for uploaded in uploaded_files:
        destination = _unique_file_path(target_dir, uploaded.filename)
        destination.write_bytes(uploaded.content)
        saved_paths.append(str(destination.resolve()))
    return saved_paths


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, indent=2).encode("utf-8")


class FacadeRequestHandler(BaseHTTPRequestHandler):
    server_version = "FacadeMVP/0.1"

    @property
    def app(self) -> "FacadeWebAppServer":
        return self.server  # type: ignore[return-value]

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_html(INDEX_HTML)
            return
        if parsed.path == "/api/state":
            state = _list_state(self.app.projects_dir, self.app.producers_dir)
            self._send_json({"ok": True, "state": state}, status=HTTPStatus.OK)
            return
        self._send_json({"ok": False, "error": "Not found."}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/upload/project":
                self._handle_project_upload()
                return
            if parsed.path == "/api/upload/catalogue":
                self._handle_catalogue_upload()
                return
            if parsed.path == "/api/run-check":
                self._handle_run_check()
                return
            self._send_json({"ok": False, "error": "Not found."}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep console output concise and machine-readable.
        print(f"[web] {self.address_string()} - {fmt % args}")

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(length)

    def _handle_project_upload(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise ValueError("Expected multipart/form-data.")

        fields, files = _parse_multipart(content_type, self._read_body())
        project_name = _safe_name(fields.get("project_name", ""), fallback="")
        if not project_name:
            raise ValueError("project_name is required.")

        uploaded = files.get("files", [])
        if not uploaded:
            raise ValueError("At least one file is required.")

        project_dir = self.app.projects_dir / project_name / "contractor_docs"
        saved = _save_uploads(project_dir, uploaded)
        state = _list_state(self.app.projects_dir, self.app.producers_dir)

        self._send_json(
            {
                "ok": True,
                "message": f"Uploaded {len(saved)} file(s) to project '{project_name}'.",
                "saved_files": saved,
                "state": state,
            },
            status=HTTPStatus.OK,
        )

    def _handle_catalogue_upload(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise ValueError("Expected multipart/form-data.")

        fields, files = _parse_multipart(content_type, self._read_body())
        producer_name = _safe_name(fields.get("producer_name", ""), fallback="")
        product_name = _safe_name(fields.get("product_name", ""), fallback="")
        if not producer_name:
            raise ValueError("producer_name is required.")
        if not product_name:
            raise ValueError("product_name is required.")

        uploaded = files.get("files", [])
        if not uploaded:
            raise ValueError("At least one file is required.")

        product_dir = self.app.producers_dir / producer_name / product_name
        saved = _save_uploads(product_dir, uploaded)
        state = _list_state(self.app.projects_dir, self.app.producers_dir)

        self._send_json(
            {
                "ok": True,
                "message": f"Uploaded {len(saved)} file(s) to producer '{producer_name}' product '{product_name}'.",
                "saved_files": saved,
                "state": state,
            },
            status=HTTPStatus.OK,
        )

    def _handle_run_check(self) -> None:
        payload = _read_json(self._read_body())
        project_name = _safe_name(str(payload.get("project_name", "")), fallback="")
        producer_name = _safe_name(str(payload.get("producer_name", "")), fallback="")
        if not project_name:
            raise ValueError("project_name is required.")
        if not producer_name:
            raise ValueError("producer_name is required.")

        contractor_dir = self.app.projects_dir / project_name / "contractor_docs"
        supplier_dir = self.app.producers_dir / producer_name
        if not contractor_dir.exists():
            raise ValueError(f"Project not found: {project_name}")
        if not supplier_dir.exists():
            raise ValueError(f"Producer not found: {producer_name}")

        report = run_pipeline(contractor_dir=contractor_dir, supplier_dir=supplier_dir)
        run_id = time.strftime("%Y%m%d_%H%M%S")
        out_dir = self.app.reports_dir / f"{project_name}__{producer_name}__{run_id}"
        json_path, md_path = write_report(report, out_dir)

        self._send_json(
            {
                "ok": True,
                "summary": report.summary,
                "metadata": report.metadata,
                "matches": [asdict(match) for match in report.matches],
                "unsupported_files_count": len(report.unsupported_files),
                "unsupported_files": report.unsupported_files[:50],
                "report_paths": {
                    "json": str(json_path.resolve()),
                    "markdown": str(md_path.resolve()),
                },
            },
            status=HTTPStatus.OK,
        )

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = _json_bytes(payload)
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK.value)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class FacadeWebAppServer(ThreadingHTTPServer):
    def __init__(self, host: str, port: int, root_data_dir: Path):
        self.root_data_dir = root_data_dir
        self.projects_dir = self.root_data_dir / "projects"
        self.producers_dir = self.root_data_dir / "producers"
        self.reports_dir = self.root_data_dir / "reports"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.producers_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        super().__init__((host, port), FacadeRequestHandler)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Facade MVP web GUI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind. Default: 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind. Default: 8000")
    parser.add_argument(
        "--data-dir",
        default=str(_project_root() / "data"),
        help="Directory for uploaded projects, producer catalogues, and reports.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = Path(args.data_dir).expanduser().resolve()
    server = FacadeWebAppServer(args.host, args.port, data_dir)
    print(f"Facade MVP Web GUI running at http://{args.host}:{args.port}")
    print(f"Data directory: {data_dir}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Facade Compliance MVP</title>
  <style>
    :root {
      --bg: #f5f4ef;
      --card: #ffffff;
      --ink: #1f2933;
      --ink-soft: #52606d;
      --line: #d9e2ec;
      --accent: #0b6e4f;
      --accent-2: #084c61;
      --ok: #1f8a3b;
      --warn: #b7791f;
      --bad: #b42318;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "IBM Plex Sans", "Segoe UI", Arial, sans-serif;
      background: linear-gradient(140deg, #f5f4ef 0%, #e8f3ef 100%);
      color: var(--ink);
    }
    .wrap {
      max-width: 1200px;
      margin: 24px auto;
      padding: 0 16px 32px;
    }
    h1 { margin: 0 0 8px; font-size: 1.7rem; }
    p.subtitle { margin: 0 0 16px; color: var(--ink-soft); }
    .tabs {
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
    }
    .tab-btn {
      border: 1px solid var(--line);
      background: var(--card);
      border-radius: 10px;
      padding: 10px 14px;
      cursor: pointer;
      font-weight: 600;
    }
    .tab-btn.active {
      border-color: var(--accent);
      color: #fff;
      background: var(--accent);
    }
    .card {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 14px;
      margin-bottom: 14px;
      box-shadow: 0 1px 2px rgba(0,0,0,0.05);
    }
    .grid {
      display: grid;
      gap: 12px;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    }
    label { display: block; font-size: 0.9rem; margin-bottom: 4px; color: var(--ink-soft); }
    input[type="text"], select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 0.95rem;
      background: #fff;
    }
    input[type="file"] {
      width: 100%;
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 8px;
      background: #fff;
    }
    button.action {
      border: none;
      background: var(--accent-2);
      color: #fff;
      border-radius: 8px;
      padding: 10px 12px;
      font-weight: 700;
      cursor: pointer;
    }
    .message {
      padding: 8px 10px;
      border-radius: 8px;
      margin-top: 8px;
      font-size: 0.92rem;
      display: none;
    }
    .message.show { display: block; }
    .message.ok { background: #edfdf3; color: #155724; border: 1px solid #b7ebc6; }
    .message.err { background: #fef3f2; color: #8a1c13; border: 1px solid #fecdca; }
    .hidden { display: none; }
    .subtabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 10px;
    }
    .subtab-btn {
      border: 1px solid var(--line);
      background: #fff;
      border-radius: 8px;
      padding: 7px 10px;
      cursor: pointer;
      font-size: 0.9rem;
    }
    .subtab-btn.active {
      background: #e2f6ee;
      border-color: #8ed8be;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }
    th, td {
      border-bottom: 1px solid var(--line);
      padding: 8px 6px;
      text-align: left;
      vertical-align: top;
    }
    .status-pass { color: var(--ok); font-weight: 700; }
    .status-fail { color: var(--bad); font-weight: 700; }
    .status-partial, .status-missing_evidence { color: var(--warn); font-weight: 700; }
    code.inline-path {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.8rem;
      background: #f8fafc;
      padding: 2px 4px;
      border-radius: 4px;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Facade Compliance MVP</h1>
    <p class="subtitle">Upload contractor docs, manage producer catalogues, and run compliance checks.</p>

    <div class="tabs">
      <button id="tab-compliance-btn" class="tab-btn active" type="button">Compliance Check</button>
      <button id="tab-catalogue-btn" class="tab-btn" type="button">Producer Catalogues</button>
    </div>

    <section id="tab-compliance">
      <div class="card">
        <h3>1) Upload Contractor Project Files</h3>
        <form id="project-upload-form">
          <div class="grid">
            <div>
              <label for="project-name">Project Name</label>
              <input id="project-name" name="project_name" type="text" placeholder="e.g. CIP_Project_A" required />
            </div>
            <div>
              <label for="project-files">Project Files (multiple)</label>
              <input id="project-files" name="files" type="file" multiple required />
            </div>
          </div>
          <div style="margin-top: 10px;">
            <button class="action" type="submit">Upload Project Files</button>
          </div>
          <div id="project-upload-message" class="message"></div>
        </form>
      </div>

      <div class="card">
        <h3>2) Run Compliance Check</h3>
        <form id="run-check-form">
          <div class="grid">
            <div>
              <label for="run-project">Project</label>
              <select id="run-project" required></select>
            </div>
            <div>
              <label for="run-producer">Producer Catalogue</label>
              <select id="run-producer" required></select>
            </div>
          </div>
          <div style="margin-top: 10px;">
            <button class="action" type="submit">Run Check</button>
          </div>
          <div id="run-check-message" class="message"></div>
        </form>
      </div>

      <div class="card">
        <h3>Result</h3>
        <div id="result-summary">No run yet.</div>
        <div id="result-paths" style="margin: 8px 0;"></div>
        <div style="overflow-x:auto;">
          <table id="result-table">
            <thead>
              <tr>
                <th>Check</th>
                <th>Status</th>
                <th>Requirement</th>
                <th>Matched Product</th>
                <th>Matched Value</th>
                <th>Confidence</th>
              </tr>
            </thead>
            <tbody></tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="tab-catalogue" class="hidden">
      <div class="card">
        <h3>Upload / Update Producer Catalogue</h3>
        <form id="catalogue-upload-form">
          <div class="grid">
            <div>
              <label for="producer-name">Producer Name</label>
              <input id="producer-name" name="producer_name" type="text" placeholder="e.g. Aluk" required />
            </div>
            <div>
              <label for="product-name">Product Name</label>
              <input id="product-name" name="product_name" type="text" placeholder="e.g. Sliding SL146" required />
            </div>
            <div>
              <label for="catalogue-files">Catalogue Files (multiple)</label>
              <input id="catalogue-files" name="files" type="file" multiple required />
            </div>
          </div>
          <div style="margin-top: 10px;">
            <button class="action" type="submit">Upload Catalogue Files</button>
          </div>
          <div id="catalogue-upload-message" class="message"></div>
        </form>
      </div>

      <div class="card">
        <h3>Producers (each producer has its own tab)</h3>
        <div id="producer-tabs" class="subtabs"></div>
        <div id="producer-panel"></div>
      </div>
    </section>
  </div>

  <script>
    const state = { projects: [], producers: [] };

    function setMessage(el, text, isOk) {
      el.textContent = text;
      el.className = "message show " + (isOk ? "ok" : "err");
    }

    function clearMessage(el) {
      el.textContent = "";
      el.className = "message";
    }

    function showTab(which) {
      const comp = document.getElementById("tab-compliance");
      const cat = document.getElementById("tab-catalogue");
      const compBtn = document.getElementById("tab-compliance-btn");
      const catBtn = document.getElementById("tab-catalogue-btn");
      if (which === "compliance") {
        comp.classList.remove("hidden");
        cat.classList.add("hidden");
        compBtn.classList.add("active");
        catBtn.classList.remove("active");
      } else {
        cat.classList.remove("hidden");
        comp.classList.add("hidden");
        catBtn.classList.add("active");
        compBtn.classList.remove("active");
      }
    }

    async function refreshState() {
      const res = await fetch("/api/state");
      const payload = await res.json();
      if (!payload.ok) throw new Error(payload.error || "Failed to load state.");
      state.projects = payload.state.projects;
      state.producers = payload.state.producers;
      renderSelectors();
      renderProducerTabs();
    }

    function renderSelectors() {
      const projectSelect = document.getElementById("run-project");
      const producerSelect = document.getElementById("run-producer");
      projectSelect.innerHTML = "";
      producerSelect.innerHTML = "";

      if (state.projects.length === 0) {
        const opt = document.createElement("option");
        opt.textContent = "No projects uploaded";
        opt.value = "";
        projectSelect.appendChild(opt);
      } else {
        for (const project of state.projects) {
          const opt = document.createElement("option");
          opt.value = project.name;
          opt.textContent = project.name + " (" + project.files + " files)";
          projectSelect.appendChild(opt);
        }
      }

      if (state.producers.length === 0) {
        const opt = document.createElement("option");
        opt.textContent = "No producer catalogues uploaded";
        opt.value = "";
        producerSelect.appendChild(opt);
      } else {
        for (const producer of state.producers) {
          const opt = document.createElement("option");
          opt.value = producer.name;
          opt.textContent = producer.name + " (" + producer.products.length + " products)";
          producerSelect.appendChild(opt);
        }
      }
    }

    function renderProducerTabs() {
      const tabs = document.getElementById("producer-tabs");
      const panel = document.getElementById("producer-panel");
      tabs.innerHTML = "";
      panel.innerHTML = "";

      if (state.producers.length === 0) {
        panel.innerHTML = "<p>No producers uploaded yet.</p>";
        return;
      }

      function showProducer(index) {
        const producer = state.producers[index];
        const buttons = tabs.querySelectorAll("button");
        buttons.forEach((btn, i) => btn.classList.toggle("active", i === index));

        if (!producer) return;
        if (!producer.products.length) {
          panel.innerHTML = "<p><strong>" + producer.name + "</strong> has no products yet.</p>";
          return;
        }

        const rows = producer.products
          .map((p) => (
            "<tr>" +
            "<td>" + p.name + "</td>" +
            "<td>" + p.files + "</td>" +
            "<td><code class='inline-path'>" + p.path + "</code></td>" +
            "</tr>"
          ))
          .join("");

        panel.innerHTML =
          "<p><strong>" + producer.name + "</strong> (" + producer.products.length + " products)</p>" +
          "<div style='overflow-x:auto;'>" +
          "<table><thead><tr><th>Product</th><th>Files</th><th>Path</th></tr></thead><tbody>" +
          rows +
          "</tbody></table></div>";
      }

      state.producers.forEach((producer, index) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "subtab-btn" + (index === 0 ? " active" : "");
        btn.textContent = producer.name;
        btn.addEventListener("click", () => showProducer(index));
        tabs.appendChild(btn);
      });
      showProducer(0);
    }

    function renderResult(payload) {
      const summaryEl = document.getElementById("result-summary");
      const pathsEl = document.getElementById("result-paths");
      const tbody = document.querySelector("#result-table tbody");

      const summary = payload.summary || {};
      summaryEl.innerHTML =
        "<strong>Summary:</strong> " +
        "PASS=" + (summary.PASS || 0) + ", " +
        "PARTIAL=" + (summary.PARTIAL || 0) + ", " +
        "FAIL=" + (summary.FAIL || 0) + ", " +
        "MISSING_EVIDENCE=" + (summary.MISSING_EVIDENCE || 0) + ", " +
        "Unsupported files=" + (payload.unsupported_files_count || 0);

      const reportPaths = payload.report_paths || {};
      pathsEl.innerHTML =
        "<div><strong>Report JSON:</strong> <code class='inline-path'>" + (reportPaths.json || "-") + "</code></div>" +
        "<div><strong>Report Markdown:</strong> <code class='inline-path'>" + (reportPaths.markdown || "-") + "</code></div>";

      tbody.innerHTML = "";
      const rows = (payload.matches || []).slice(0, 60);
      for (const row of rows) {
        const tr = document.createElement("tr");
        const statusClass = "status-" + String(row.status || "").toLowerCase();
        tr.innerHTML =
          "<td>" + (row.label || row.key || "-") + "</td>" +
          "<td class='" + statusClass + "'>" + (row.status || "-") + "</td>" +
          "<td>" + renderValue(row.requirement_value, row.requirement_unit) + "</td>" +
          "<td>" + (row.matched_product || "-") + "</td>" +
          "<td>" + renderValue(row.matched_value, row.matched_unit) + "</td>" +
          "<td>" + formatConfidence(row.confidence) + "</td>";
        tbody.appendChild(tr);
      }
    }

    function renderValue(value, unit) {
      if (value === null || value === undefined) return "-";
      if (unit) return String(value) + " " + String(unit);
      return String(value);
    }

    function formatConfidence(value) {
      if (value === null || value === undefined || Number.isNaN(Number(value))) return "-";
      return Number(value).toFixed(2);
    }

    async function onProjectUpload(event) {
      event.preventDefault();
      const msg = document.getElementById("project-upload-message");
      clearMessage(msg);
      const formData = new FormData(event.currentTarget);
      const response = await fetch("/api/upload/project", { method: "POST", body: formData });
      const payload = await response.json();
      if (!payload.ok) {
        setMessage(msg, payload.error || "Upload failed.", false);
        return;
      }
      setMessage(msg, payload.message || "Project uploaded.", true);
      event.currentTarget.reset();
      await refreshState();
    }

    async function onCatalogueUpload(event) {
      event.preventDefault();
      const msg = document.getElementById("catalogue-upload-message");
      clearMessage(msg);
      const formData = new FormData(event.currentTarget);
      const response = await fetch("/api/upload/catalogue", { method: "POST", body: formData });
      const payload = await response.json();
      if (!payload.ok) {
        setMessage(msg, payload.error || "Upload failed.", false);
        return;
      }
      setMessage(msg, payload.message || "Catalogue uploaded.", true);
      event.currentTarget.reset();
      await refreshState();
    }

    async function onRunCheck(event) {
      event.preventDefault();
      const msg = document.getElementById("run-check-message");
      clearMessage(msg);
      const projectName = document.getElementById("run-project").value;
      const producerName = document.getElementById("run-producer").value;
      const response = await fetch("/api/run-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_name: projectName, producer_name: producerName })
      });
      const payload = await response.json();
      if (!payload.ok) {
        setMessage(msg, payload.error || "Run failed.", false);
        return;
      }
      setMessage(msg, "Compliance run completed.", true);
      renderResult(payload);
    }

    document.getElementById("tab-compliance-btn").addEventListener("click", () => showTab("compliance"));
    document.getElementById("tab-catalogue-btn").addEventListener("click", () => showTab("catalogue"));
    document.getElementById("project-upload-form").addEventListener("submit", onProjectUpload);
    document.getElementById("catalogue-upload-form").addEventListener("submit", onCatalogueUpload);
    document.getElementById("run-check-form").addEventListener("submit", onRunCheck);

    refreshState().catch((err) => {
      const msg = document.getElementById("run-check-message");
      setMessage(msg, "Failed to load initial state: " + err.message, false);
    });
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())

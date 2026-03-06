from __future__ import annotations

from pathlib import Path

from facade_mvp.webapp import _list_state, _parse_multipart, _safe_name


def _build_multipart(fields: dict[str, str], files: list[tuple[str, str, bytes]], boundary: str) -> bytes:
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        chunks.append(value.encode("utf-8"))
        chunks.append(b"\r\n")
    for field_name, filename, content in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; '
                f'filename="{filename}"\r\nContent-Type: text/plain\r\n\r\n'
            ).encode("utf-8")
        )
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks)


def test_parse_multipart_extracts_fields_and_files() -> None:
    boundary = "----testboundary"
    body = _build_multipart(
        fields={"project_name": "Project_One"},
        files=[("files", "spec.txt", b"Thermal U-Value (Uw) <= 2.0")],
        boundary=boundary,
    )
    content_type = f"multipart/form-data; boundary={boundary}"

    fields, files = _parse_multipart(content_type, body)

    assert fields["project_name"] == "Project_One"
    assert "files" in files
    assert len(files["files"]) == 1
    assert files["files"][0].filename == "spec.txt"
    assert b"Uw" in files["files"][0].content


def test_list_state_groups_projects_and_products(tmp_path: Path) -> None:
    projects_dir = tmp_path / "projects"
    producers_dir = tmp_path / "producers"
    (projects_dir / "ProjectA" / "contractor_docs").mkdir(parents=True)
    (projects_dir / "ProjectA" / "contractor_docs" / "spec.txt").write_text("spec", encoding="utf-8")
    (producers_dir / "ProducerX" / "Prod1").mkdir(parents=True)
    (producers_dir / "ProducerX" / "Prod1" / "datasheet.txt").write_text("data", encoding="utf-8")

    state = _list_state(projects_dir, producers_dir)

    assert len(state["projects"]) == 1
    assert state["projects"][0]["name"] == "ProjectA"
    assert state["projects"][0]["files"] == 1

    assert len(state["producers"]) == 1
    assert state["producers"][0]["name"] == "ProducerX"
    assert len(state["producers"][0]["products"]) == 1
    assert state["producers"][0]["products"][0]["name"] == "Prod1"
    assert state["producers"][0]["products"][0]["files"] == 1


def test_safe_name_supports_unicode() -> None:
    assert _safe_name("Sample Supplier 2 (Solarlux)", fallback="") == "Sample_Supplier_2_Solarlux"
    assert _safe_name("مورد", fallback="") == "مورد"
    assert _safe_name("منتج زجاج", fallback="") == "منتج_زجاج"

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import zipfile
from xml.etree import ElementTree as ET

SUPPORTED_TEXT_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".txt"}


def extract_text(file_path: Path) -> str:
    extension = file_path.suffix.lower()
    if extension == ".pdf":
        return _extract_pdf_text(file_path)
    if extension == ".docx":
        return _extract_docx_text(file_path)
    if extension == ".xlsx":
        return _extract_xlsx_text(file_path)
    if extension == ".txt":
        return _extract_txt_text(file_path)
    return ""


def _extract_txt_text(file_path: Path) -> str:
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            return file_path.read_text(encoding="latin-1")
        except Exception:
            return ""
    except Exception:
        return ""


def _extract_pdf_text(file_path: Path) -> str:
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            output = subprocess.run(
                [pdftotext, str(file_path), "-"],
                check=False,
                capture_output=True,
                text=True,
            )
            if output.stdout.strip():
                return output.stdout
        except Exception:
            pass

    try:
        raw = file_path.read_bytes()
        # Fallback when no PDF parser is available: salvage long readable sequences.
        chunks = re.findall(rb"[A-Za-z][\x20-\x7E]{30,}", raw)
        text_lines = [chunk.decode("latin-1", errors="ignore").strip() for chunk in chunks]
        return "\n".join(line for line in text_lines if line)
    except Exception:
        return ""


def _extract_docx_text(file_path: Path) -> str:
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            xml = zf.read("word/document.xml")
        root = ET.fromstring(xml)
        texts: list[str] = []
        for node in root.iter():
            if node.tag.endswith("}t") and node.text:
                value = node.text.strip()
                if value:
                    texts.append(value)
        return "\n".join(texts)
    except Exception:
        return ""


def _extract_xlsx_text(file_path: Path) -> str:
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            shared_strings = _read_shared_strings(zf)
            sheet_files = [
                name
                for name in zf.namelist()
                if name.startswith("xl/worksheets/") and name.endswith(".xml")
            ]
            lines: list[str] = []
            for sheet_file in sheet_files:
                sheet_name = Path(sheet_file).stem
                lines.append(f"[Sheet: {sheet_name}]")
                xml = zf.read(sheet_file)
                lines.extend(_read_sheet_rows(xml, shared_strings))
            return "\n".join(lines)
    except Exception:
        return ""


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    values: list[str] = []
    for si in root.iter():
        if si.tag.endswith("}si"):
            parts = []
            for text_node in si.iter():
                if text_node.tag.endswith("}t") and text_node.text:
                    parts.append(text_node.text)
            values.append("".join(parts).strip())
    return values


def _read_sheet_rows(xml: bytes, shared_strings: list[str]) -> list[str]:
    root = ET.fromstring(xml)
    lines: list[str] = []
    for row in root.iter():
        if not row.tag.endswith("}row"):
            continue
        cells: list[str] = []
        for cell in row:
            if not cell.tag.endswith("}c"):
                continue
            cell_type = cell.attrib.get("t")
            value = ""

            if cell_type == "inlineStr":
                for node in cell.iter():
                    if node.tag.endswith("}t") and node.text:
                        value = node.text.strip()
                        break
            else:
                v_node = next((n for n in cell if n.tag.endswith("}v")), None)
                if v_node is not None and v_node.text:
                    raw = v_node.text.strip()
                    if cell_type == "s" and raw.isdigit():
                        idx = int(raw)
                        if 0 <= idx < len(shared_strings):
                            value = shared_strings[idx]
                    else:
                        value = raw

            if value:
                cells.append(value)

        if cells:
            lines.append(" | ".join(cells))
    return lines

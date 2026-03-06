from __future__ import annotations

from pathlib import Path

from .extractors import SUPPORTED_TEXT_EXTENSIONS, extract_text
from .models import Document


def discover_documents(root: Path, role: str) -> list[Document]:
    docs: list[Document] = []
    for file_path in root.rglob("*"):
        if not file_path.is_file():
            continue
        ext = file_path.suffix.lower()
        product_name = _guess_product_name(file_path, root, role)
        docs.append(
            Document(
                path=file_path,
                role=role,
                extension=ext,
                product_name=product_name,
            )
        )
    return docs


def enrich_documents(docs: list[Document]) -> tuple[list[Document], list[str]]:
    unsupported: list[str] = []
    for doc in docs:
        if doc.extension in SUPPORTED_TEXT_EXTENSIONS:
            doc.text = extract_text(doc.path)
        else:
            unsupported.append(str(doc.path))
        doc.category = _classify_document(doc)
    return docs, unsupported


def _guess_product_name(file_path: Path, root: Path, role: str) -> str | None:
    if role != "supplier":
        return None
    try:
        relative = file_path.relative_to(root)
    except ValueError:
        return None
    parts = relative.parts
    if len(parts) >= 2:
        # Works for both:
        # - supplier_root / supplier_name / product_name / file
        # - supplier_root / product_name / file
        return parts[-2]
    if len(parts) == 1:
        return "unassigned"
    return None


def _classify_document(doc: Document) -> str:
    lowered_name = doc.path.name.lower()
    lowered_text = (doc.text[:4000]).lower()
    signal = f"{lowered_name}\n{lowered_text}"

    if "boq" in signal or doc.extension == ".xlsx":
        return "boq"
    if doc.extension == ".dwg":
        return "drawing_cad"
    if "drawing" in signal or "dwg" in signal:
        return "drawing"
    if "warranty" in signal:
        return "warranty"
    if "test report" in signal or "certificate" in signal:
        return "evidence"
    if "submittal" in signal or "data sheet" in signal:
        return "product_data"
    if "spec" in signal or "requirement" in signal:
        return "specification"
    return "unknown"

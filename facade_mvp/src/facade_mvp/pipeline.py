from __future__ import annotations

from collections import Counter
from pathlib import Path

from .ingestion import discover_documents, enrich_documents
from .matching import run_matching
from .models import ComplianceReport
from .normalization import extract_capabilities, extract_requirements


def run_pipeline(contractor_dir: Path, supplier_dir: Path) -> ComplianceReport:
    contractor_docs = discover_documents(contractor_dir, role="contractor")
    supplier_docs = discover_documents(supplier_dir, role="supplier")

    contractor_docs, unsupported_contractor = enrich_documents(contractor_docs)
    supplier_docs, unsupported_supplier = enrich_documents(supplier_docs)

    requirements = []
    for doc in contractor_docs:
        if not doc.text:
            continue
        requirements.extend(extract_requirements(doc.text, str(doc.path)))

    capabilities = []
    for doc in supplier_docs:
        if not doc.text:
            continue
        product = doc.product_name or "unassigned"
        capabilities.extend(extract_capabilities(doc.text, str(doc.path), product_name=product))

    matches = run_matching(requirements, capabilities)
    status_counts = Counter(match.status for match in matches)

    metadata = {
        "contractor_dir": str(contractor_dir),
        "supplier_dir": str(supplier_dir),
        "contractor_documents_discovered": len(contractor_docs),
        "supplier_documents_discovered": len(supplier_docs),
        "requirements_extracted": len(requirements),
        "capabilities_extracted": len(capabilities),
    }

    return ComplianceReport(
        summary=dict(status_counts),
        matches=matches,
        unsupported_files=unsupported_contractor + unsupported_supplier,
        metadata=metadata,
    )


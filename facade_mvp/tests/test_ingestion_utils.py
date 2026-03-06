from __future__ import annotations

from pathlib import Path

from facade_mvp.ingestion import _guess_product_name


def test_guess_product_name_with_direct_product_layout() -> None:
    root = Path("/tmp/producers/ProducerX")
    file_path = root / "ProdA" / "catalog.pdf"
    assert _guess_product_name(file_path, root, role="supplier") == "ProdA"


def test_guess_product_name_with_supplier_then_product_layout() -> None:
    root = Path("/tmp/supplier_root")
    file_path = root / "SupplierX" / "ProdA" / "catalog.pdf"
    assert _guess_product_name(file_path, root, role="supplier") == "ProdA"


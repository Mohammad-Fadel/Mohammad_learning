from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Document:
    path: Path
    role: str  # contractor|supplier
    extension: str
    category: str = "unknown"
    text: str = ""
    product_name: str | None = None


@dataclass
class Requirement:
    key: str
    label: str
    value: float | None
    unit: str | None
    raw_text: str
    source_path: str
    confidence: float


@dataclass
class Capability:
    key: str
    label: str
    value: float | None
    unit: str | None
    raw_text: str
    source_path: str
    product_name: str
    confidence: float


@dataclass
class MatchResult:
    key: str
    label: str
    status: str  # PASS|PARTIAL|FAIL|MISSING_EVIDENCE
    requirement_value: float | None
    requirement_unit: str | None
    matched_value: float | None
    matched_unit: str | None
    matched_product: str | None
    reasoning: str
    requirement_source: str
    capability_source: str | None
    confidence: float


@dataclass
class ComplianceReport:
    summary: dict[str, int]
    matches: list[MatchResult]
    unsupported_files: list[str]
    metadata: dict[str, Any] = field(default_factory=dict)

from __future__ import annotations

import re
from typing import Final

from .models import Capability, Requirement


CHECKS: Final[dict[str, dict[str, object]]] = {
    "system_type": {
        "label": "System Type",
        "keywords": ["curtain wall", "sliding", "bifold", "hinged", "window", "door"],
        "unit": None,
        "numeric": False,
    },
    "thermal_uw": {
        "label": "Thermal U-Value (Uw)",
        "keywords": ["u-value", "u value", "uw", "thermal transmittance"],
        "unit": "W/m2K",
        "numeric": True,
        "range": (0.1, 10.0),
    },
    "shgc": {
        "label": "Solar Heat Gain Coefficient (SHGC)",
        "keywords": ["shgc", "solar heat gain"],
        "unit": None,
        "numeric": True,
        "range": (0.0, 1.0),
    },
    "air_tightness": {
        "label": "Air Tightness",
        "keywords": ["air permeability", "air tightness", "air leakage"],
        "unit": None,
        "numeric": False,
    },
    "water_tightness": {
        "label": "Water Tightness",
        "keywords": ["water tightness", "watertightness", "water penetration"],
        "unit": None,
        "numeric": False,
    },
    "wind_load": {
        "label": "Wind Load",
        "keywords": ["wind load", "wind pressure"],
        "unit": "Pa",
        "numeric": True,
        "range": (100.0, 10000.0),
    },
    "acoustic": {
        "label": "Acoustic Performance",
        "keywords": ["acoustic", "sound insulation", "rw", "stc"],
        "unit": "dB",
        "numeric": True,
        "range": (20.0, 80.0),
    },
    "fire_rating": {
        "label": "Fire Rating",
        "keywords": ["fire rating", "fire resistance", "fire class"],
        "unit": "min",
        "numeric": True,
        "range": (15.0, 240.0),
    },
    "warranty": {
        "label": "Warranty",
        "keywords": ["warranty", "guarantee"],
        "unit": "years",
        "numeric": True,
        "range": (1.0, 30.0),
    },
    "finish": {
        "label": "Finish",
        "keywords": ["powder coating", "anodized", "finish"],
        "unit": None,
        "numeric": False,
    },
}

MAX_LIMIT_KEYS: Final[set[str]] = {"thermal_uw", "air_tightness", "water_tightness"}
MIN_LIMIT_KEYS: Final[set[str]] = {"wind_load", "acoustic", "fire_rating", "warranty"}
VALUE_RE: Final[re.Pattern[str]] = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)")


def _normalize_num(text: str) -> float | None:
    match = VALUE_RE.search(text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _valid_value(key: str, value: float | None) -> float | None:
    if value is None:
        return None
    value_range = CHECKS[key].get("range")
    if not value_range:
        return value
    minimum, maximum = value_range  # type: ignore[misc]
    if value < minimum or value > maximum:
        return None
    return value


def extract_requirements(text: str, source_path: str) -> list[Requirement]:
    rows: list[Requirement] = []
    for line in text.splitlines():
        normalized = line.strip().lower()
        if not normalized:
            continue
        for key, spec in CHECKS.items():
            keywords = spec["keywords"]
            if any(kw in normalized for kw in keywords):
                rows.append(
                    Requirement(
                        key=key,
                        label=str(spec["label"]),
                        value=_valid_value(
                            key,
                            _normalize_num(normalized) if bool(spec.get("numeric")) else None,
                        ),
                        unit=spec["unit"],  # type: ignore[assignment]
                        raw_text=line.strip(),
                        source_path=source_path,
                        confidence=0.6,
                    )
                )
                break
    return rows


def extract_capabilities(text: str, source_path: str, product_name: str) -> list[Capability]:
    rows: list[Capability] = []
    for line in text.splitlines():
        normalized = line.strip().lower()
        if not normalized:
            continue
        for key, spec in CHECKS.items():
            keywords = spec["keywords"]
            if any(kw in normalized for kw in keywords):
                rows.append(
                    Capability(
                        key=key,
                        label=str(spec["label"]),
                        value=_valid_value(
                            key,
                            _normalize_num(normalized) if bool(spec.get("numeric")) else None,
                        ),
                        unit=spec["unit"],  # type: ignore[assignment]
                        raw_text=line.strip(),
                        source_path=source_path,
                        product_name=product_name,
                        confidence=0.6,
                    )
                )
                break
    return rows

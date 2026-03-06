from __future__ import annotations

from .models import Capability, MatchResult, Requirement
from .normalization import MAX_LIMIT_KEYS, MIN_LIMIT_KEYS


def run_matching(requirements: list[Requirement], capabilities: list[Capability]) -> list[MatchResult]:
    results: list[MatchResult] = []

    caps_by_key: dict[str, list[Capability]] = {}
    for cap in capabilities:
        caps_by_key.setdefault(cap.key, []).append(cap)

    for req in requirements:
        candidate_caps = caps_by_key.get(req.key, [])
        if not candidate_caps:
            results.append(
                MatchResult(
                    key=req.key,
                    label=req.label,
                    status="MISSING_EVIDENCE",
                    requirement_value=req.value,
                    requirement_unit=req.unit,
                    matched_value=None,
                    matched_unit=None,
                    matched_product=None,
                    reasoning="No supplier evidence found for this requirement key.",
                    requirement_source=req.source_path,
                    capability_source=None,
                    confidence=0.35,
                )
            )
            continue

        ranked = sorted(
            candidate_caps,
            key=lambda cap: _score_candidate(req, cap),
            reverse=True,
        )
        best = ranked[0]
        status, reasoning, confidence = _evaluate(req, best)
        results.append(
            MatchResult(
                key=req.key,
                label=req.label,
                status=status,
                requirement_value=req.value,
                requirement_unit=req.unit,
                matched_value=best.value,
                matched_unit=best.unit,
                matched_product=best.product_name,
                reasoning=reasoning,
                requirement_source=req.source_path,
                capability_source=best.source_path,
                confidence=confidence,
            )
        )

    return deduplicate_best_results(results)


def deduplicate_best_results(results: list[MatchResult]) -> list[MatchResult]:
    grouped: dict[str, MatchResult] = {}
    ranking = {"PASS": 4, "PARTIAL": 3, "FAIL": 2, "MISSING_EVIDENCE": 1}
    for item in results:
        current = grouped.get(item.key)
        if current is None:
            grouped[item.key] = item
            continue
        if ranking[item.status] > ranking[current.status]:
            grouped[item.key] = item
            continue
        if ranking[item.status] == ranking[current.status] and item.confidence > current.confidence:
            grouped[item.key] = item
    return list(grouped.values())


def _score_candidate(req: Requirement, cap: Capability) -> float:
    score = 0.4
    if req.value is not None and cap.value is not None:
        score += 0.4
    overlap = _token_overlap(req.raw_text, cap.raw_text)
    score += overlap * 0.2
    return score


def _evaluate(req: Requirement, cap: Capability) -> tuple[str, str, float]:
    if req.value is None or cap.value is None:
        overlap = _token_overlap(req.raw_text, cap.raw_text)
        if overlap >= 0.35:
            return "PARTIAL", "Keyword evidence found but numeric comparison is unavailable.", 0.6
        return "PARTIAL", "Potential evidence found, but confidence is low and numeric comparison is unavailable.", 0.45

    if req.key in MAX_LIMIT_KEYS:
        if cap.value <= req.value:
            return "PASS", "Supplier value is within the required maximum limit.", 0.85
        return "FAIL", "Supplier value exceeds the required maximum limit.", 0.8

    if req.key in MIN_LIMIT_KEYS:
        if cap.value >= req.value:
            return "PASS", "Supplier value meets or exceeds the required minimum limit.", 0.85
        return "FAIL", "Supplier value is below the required minimum limit.", 0.8

    return "PARTIAL", "Matched by keyword only; rule threshold not defined for this key.", 0.55


def _token_overlap(left: str, right: str) -> float:
    left_tokens = set(_normalize_tokens(left))
    right_tokens = set(_normalize_tokens(right))
    if not left_tokens or not right_tokens:
        return 0.0
    intersection = len(left_tokens.intersection(right_tokens))
    return intersection / max(len(left_tokens), 1)


def _normalize_tokens(text: str) -> list[str]:
    tokens = []
    for part in text.lower().replace("/", " ").replace("-", " ").split():
        cleaned = "".join(ch for ch in part if ch.isalnum())
        if len(cleaned) >= 3:
            tokens.append(cleaned)
    return tokens

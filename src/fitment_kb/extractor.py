from __future__ import annotations

import re

from .models import ExtractedFitmentCase


KNOWN_MAKES = (
    "Bobcat",
    "Caterpillar",
    "CAT",
    "Case",
    "Deere",
    "John Deere",
    "Kubota",
    "New Holland",
    "Takeuchi",
    "Toro",
    "Vermeer",
)

ATTACHMENT_KEYWORDS = (
    "auger",
    "backhoe",
    "box blade",
    "brush cutter",
    "bucket",
    "grapple",
    "mulcher",
    "pallet forks",
    "snow blower",
    "sweeper",
    "trencher",
)


def extract_fitment_case(transcript: str) -> ExtractedFitmentCase:
    text = _normalize(transcript)
    machine_make, machine_model = _find_machine(text)
    attachment = _find_attachment(text)
    sku = _find_sku(text)
    year = _find_year(text)
    serial_number = _find_serial_number(text)
    question = _find_question(text, machine_make, machine_model, attachment)
    evidence = _find_evidence_quote(text, machine_model, attachment)

    constraints: list[str] = []
    required_specs: dict[str, str | int | float | None] = {}

    if not machine_model:
        constraints.append("Confirm exact machine model")
    if not attachment and not sku:
        constraints.append("Confirm attachment, part, or product SKU")

    if _mentions_hydraulics(text):
        required_specs["hydraulic_flow_gpm"] = _find_flow(text) or "mentioned but not confirmed"
    else:
        constraints.append("Confirm hydraulic flow range")
        required_specs["hydraulic_flow_gpm"] = "unknown"

    if _mentions_coupler(text):
        required_specs["coupler_type"] = "mentioned in call; verify exact type"
    else:
        constraints.append("Confirm coupler type")
        required_specs["coupler_type"] = "unknown"

    status, answer = _infer_status(text)
    if status in {"fits", "does_not_fit"} and not _has_clear_fitment_statement(text):
        status = "needs_more_info"
        answer = "The transcript does not contain enough verified information to make a fitment decision."

    confidence = _confidence(machine_model, attachment or sku, status, text)
    needs_review = status in {"unknown", "needs_more_info", "conditional"} or confidence < 0.85
    review_notes = None
    if needs_review:
        review_notes = "Review required before using this as a definitive fitment answer."

    return ExtractedFitmentCase(
        customer_question=question,
        machine_make=machine_make,
        machine_model=machine_model,
        machine_year=year,
        machine_type=_find_machine_type(text),
        serial_number=serial_number,
        attachment_or_part=attachment,
        product_sku=sku,
        fitment_status=status,
        fitment_answer=answer,
        constraints=constraints,
        required_specs=required_specs,
        confidence=confidence,
        evidence_quote=evidence,
        needs_human_review=needs_review,
        review_notes=review_notes,
    )


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _find_machine(text: str) -> tuple[str | None, str | None]:
    for make in sorted(KNOWN_MAKES, key=len, reverse=True):
        match = re.search(rf"\b{re.escape(make)}\s+([A-Z]?\d{{2,4}}[A-Z]?)\b", text, re.IGNORECASE)
        if match:
            normalized_make = "Caterpillar" if make.upper() == "CAT" else make
            return normalized_make, match.group(1).upper()
    model_match = re.search(r"\b([A-Z]\d{3,4}[A-Z]?)\b", text)
    return None, model_match.group(1).upper() if model_match else None


def _find_attachment(text: str) -> str | None:
    lower = text.lower()
    for keyword in ATTACHMENT_KEYWORDS:
        if keyword in lower:
            return keyword
    return None


def _find_sku(text: str) -> str | None:
    match = re.search(r"\b(?:sku|part number|item)\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{2,})\b", text, re.IGNORECASE)
    return match.group(1).upper() if match else None


def _find_year(text: str) -> int | None:
    match = re.search(r"\b(19[8-9]\d|20[0-3]\d)\b", text)
    return int(match.group(1)) if match else None


def _find_serial_number(text: str) -> str | None:
    match = re.search(r"\bserial(?: number| no\.?)?\s*[:#]?\s*([A-Z0-9-]{4,})\b", text, re.IGNORECASE)
    return match.group(1).upper() if match else None


def _find_question(text: str, make: str | None, model: str | None, attachment: str | None) -> str:
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        lower = sentence.lower()
        has_fitment_word = any(word in lower for word in ("fit", "compatible", "fitment"))
        has_context = bool((model and model.lower() in lower) or (attachment and attachment.lower() in lower))
        if has_fitment_word and has_context:
            return sentence.strip()
    sentence_match = re.search(r"([^.!?]*(?:fit|compatible|fitment)[^.!?]*[.!?])", text, re.IGNORECASE)
    if sentence_match:
        return sentence_match.group(1).strip()
    pieces = ["Fitment question"]
    if make or model:
        pieces.append(f"for {' '.join(part for part in [make, model] if part)}")
    if attachment:
        pieces.append(f"and {attachment}")
    return " ".join(pieces)


def _find_evidence_quote(text: str, model: str | None, attachment: str | None) -> str | None:
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        lower = sentence.lower()
        has_fitment_word = any(word in lower for word in ("fit", "compatible", "fitment"))
        has_context = bool((model and model.lower() in lower) or (attachment and attachment.lower() in lower))
        if has_fitment_word and has_context:
            return sentence[:500]
    terms = [term for term in [model, attachment] if term]
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if any(term.lower() in sentence.lower() for term in terms):
            return sentence[:500]
    return text[:500] if text else None


def _mentions_hydraulics(text: str) -> bool:
    return bool(re.search(r"\b(hydraulic|gpm|flow|high flow|standard flow)\b", text, re.IGNORECASE))


def _find_flow(text: str) -> str | None:
    match = re.search(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:to|-)\s*(\d{1,2}(?:\.\d+)?)\s*gpm\b", text, re.IGNORECASE)
    if match:
        return f"{match.group(1)}-{match.group(2)}"
    match = re.search(r"\b(\d{1,2}(?:\.\d+)?)\s*gpm\b", text, re.IGNORECASE)
    return match.group(1) if match else None


def _mentions_coupler(text: str) -> bool:
    return bool(re.search(r"\b(coupler|quick attach|quick-attach|skid steer attach|ssqa)\b", text, re.IGNORECASE))


def _infer_status(text: str) -> tuple[str, str]:
    lower = text.lower()
    if any(phrase in lower for phrase in ("will not fit", "won't fit", "does not fit", "not compatible")):
        return "does_not_fit", "The transcript appears to say this combination does not fit."
    if any(phrase in lower for phrase in ("if", "as long as", "provided that", "depends on")) and "fit" in lower:
        return "conditional", "Fitment appears conditional based on requirements mentioned in the call."
    if any(phrase in lower for phrase in ("will fit", "should fit", "is compatible", "works with")):
        return "fits", "The transcript appears to say this combination fits, pending human verification."
    return "needs_more_info", "The transcript does not contain enough verified information to make a fitment decision."


def _has_clear_fitment_statement(text: str) -> bool:
    return bool(
        re.search(
            r"\b(will fit|should fit|is compatible|works with|will not fit|won't fit|does not fit|not compatible)\b",
            text,
            re.IGNORECASE,
        )
    )


def _confidence(machine_model: str | None, attachment_or_sku: str | None, status: str, text: str) -> float:
    score = 0.25
    if machine_model:
        score += 0.2
    if attachment_or_sku:
        score += 0.2
    if _mentions_hydraulics(text):
        score += 0.1
    if _mentions_coupler(text):
        score += 0.1
    if status in {"fits", "does_not_fit"} and _has_clear_fitment_statement(text):
        score += 0.15
    return min(round(score, 2), 0.95)


def _find_machine_type(text: str) -> str | None:
    lower = text.lower()
    if "compact track loader" in lower or "track loader" in lower:
        return "compact track loader"
    if "skid steer" in lower:
        return "skid steer"
    if "compact tractor" in lower:
        return "compact tractor"
    return None

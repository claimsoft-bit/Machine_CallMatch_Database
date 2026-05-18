from __future__ import annotations

import json
import sqlite3
from typing import Any

from .repository import get_review_case, promote_case_to_rule, review_queue, update_review_case


def list_review_cases(conn: sqlite3.Connection, *, status: str = "pending", limit: int = 50) -> dict[str, Any]:
    rows = review_queue(conn, status=status, limit=limit)
    return {"items": [_case_summary(row) for row in rows]}


def get_review_case_payload(conn: sqlite3.Connection, case_id: int) -> dict[str, Any] | None:
    row = get_review_case(conn, case_id)
    if row is None:
        return None
    return _case_detail(row)


def submit_review_decision(conn: sqlite3.Connection, case_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    decision = str(payload.get("decision") or "").strip()
    if decision not in {"approved", "corrected", "rejected", "needs_more_info"}:
        raise ValueError("decision must be approved, corrected, rejected, or needs_more_info")

    row = update_review_case(
        conn,
        case_id,
        review_status=decision,
        reviewer=_string_or_none(payload.get("reviewer")),
        review_notes=_string_or_none(payload.get("review_notes")),
        corrections=_dict_or_none(payload.get("corrections")),
        crm_external_id=_string_or_none(payload.get("crm_external_id")),
    )

    rule_id = None
    if bool(payload.get("promote_to_rule")):
        rule_id = promote_case_to_rule(
            conn,
            case_id,
            rule_name=_string_or_none(payload.get("rule_name")),
        )

    return {"case": _case_detail(row), "promoted_rule_id": rule_id}


def _case_summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "crm_external_id": _row_value(row, "crm_external_id"),
        "review_status": _row_value(row, "review_status", "pending"),
        "needs_human_review": bool(row["needs_human_review"]),
        "customer_question": row["customer_question"],
        "machine": {
            "make": row["machine_make"],
            "model": row["machine_model"],
            "year": row["machine_year"],
            "type": row["machine_type"],
            "serial_number": row["serial_number"],
        },
        "product": {
            "sku": row["product_sku"],
            "attachment_or_part": row["attachment_or_part"],
        },
        "fitment": {
            "status": row["fitment_status"],
            "answer": row["fitment_answer"],
            "confidence": row["confidence"],
        },
        "call": {
            "id": row["call_id"],
            "quo_call_id": _row_value(row, "quo_call_id"),
            "participant_phone": _row_value(row, "participant_phone"),
            "completed_at": _row_value(row, "completed_at"),
        },
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _case_detail(row: sqlite3.Row) -> dict[str, Any]:
    payload = _case_summary(row)
    payload["constraints"] = _json_loads(row["constraints_json"], [])
    payload["required_specs"] = _json_loads(row["required_specs_json"], {})
    payload["evidence_quote"] = row["evidence_quote"]
    payload["review"] = {
        "reviewed_by": _row_value(row, "reviewed_by"),
        "reviewed_at": _row_value(row, "reviewed_at"),
        "review_notes": row["review_notes"],
    }
    transcript = _row_value(row, "transcript_text")
    if transcript is not None:
        payload["transcript_text"] = transcript
    return payload


def _json_loads(value: str | None, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def _string_or_none(value: object) -> str | None:
    return str(value) if value not in (None, "") else None


def _dict_or_none(value: object) -> dict[str, object] | None:
    return value if isinstance(value, dict) else None


def _row_value(row: sqlite3.Row, key: str, default=None):
    return row[key] if key in row.keys() else default

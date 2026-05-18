from __future__ import annotations

import json
import sqlite3
from typing import Iterable

from .models import ExtractedFitmentCase


def insert_raw_event(
    conn: sqlite3.Connection,
    *,
    source: str,
    event_type: str,
    external_id: str | None,
    payload: dict[str, object],
) -> tuple[int, bool]:
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO raw_events (source, event_type, external_id, payload_json)
        VALUES (?, ?, ?, ?)
        """,
        (source, event_type, external_id, json.dumps(payload, sort_keys=True)),
    )
    if cursor.rowcount:
        return int(cursor.lastrowid), True

    if external_id is not None:
        row = conn.execute(
            """
            SELECT id
            FROM raw_events
            WHERE source = ? AND event_type = ? AND external_id = ?
            """,
            (source, event_type, external_id),
        ).fetchone()
        if row:
            return int(row["id"]), False

    row = conn.execute("SELECT last_insert_rowid() AS id").fetchone()
    return int(row["id"]), False


def mark_raw_event_processed(conn: sqlite3.Connection, raw_event_id: int) -> None:
    conn.execute(
        "UPDATE raw_events SET processed_at = CURRENT_TIMESTAMP WHERE id = ?",
        (raw_event_id,),
    )


def upsert_call(
    conn: sqlite3.Connection,
    quo_call_id: str,
    status: str = "transcript_received",
    *,
    direction: str | None = None,
    started_at: str | None = None,
    completed_at: str | None = None,
    duration_seconds: int | None = None,
    phone_number_id: str | None = None,
    participant_phone: str | None = None,
    contact_ids: object | None = None,
    recording_url: str | None = None,
) -> int:
    conn.execute(
        """
        INSERT INTO calls (
            quo_call_id,
            direction,
            status,
            started_at,
            completed_at,
            duration_seconds,
            phone_number_id,
            participant_phone,
            contact_ids,
            recording_url
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(quo_call_id) DO UPDATE SET
            direction = COALESCE(excluded.direction, calls.direction),
            status = excluded.status,
            started_at = COALESCE(excluded.started_at, calls.started_at),
            completed_at = COALESCE(excluded.completed_at, calls.completed_at),
            duration_seconds = COALESCE(excluded.duration_seconds, calls.duration_seconds),
            phone_number_id = COALESCE(excluded.phone_number_id, calls.phone_number_id),
            participant_phone = COALESCE(excluded.participant_phone, calls.participant_phone),
            contact_ids = COALESCE(excluded.contact_ids, calls.contact_ids),
            recording_url = COALESCE(excluded.recording_url, calls.recording_url),
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            quo_call_id,
            direction,
            status,
            started_at,
            completed_at,
            duration_seconds,
            phone_number_id,
            participant_phone,
            json.dumps(contact_ids) if contact_ids is not None else None,
            recording_url,
        ),
    )
    row = conn.execute("SELECT id FROM calls WHERE quo_call_id = ?", (quo_call_id,)).fetchone()
    return int(row["id"])


def insert_transcript(
    conn: sqlite3.Connection,
    call_id: int,
    quo_call_id: str,
    plain_text: str,
    *,
    raw_dialogue: object | None = None,
    language: str | None = None,
    duration_seconds: int | None = None,
) -> tuple[int, bool]:
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO call_transcripts (
            call_id,
            quo_call_id,
            raw_dialogue_json,
            plain_text,
            language,
            duration_seconds
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            call_id,
            quo_call_id,
            json.dumps(raw_dialogue) if raw_dialogue is not None else None,
            plain_text,
            language,
            duration_seconds,
        ),
    )
    row = conn.execute("SELECT id FROM call_transcripts WHERE quo_call_id = ?", (quo_call_id,)).fetchone()
    return int(row["id"]), bool(cursor.rowcount)


def insert_summary(
    conn: sqlite3.Connection,
    call_id: int,
    quo_call_id: str,
    *,
    summary: object | None = None,
    next_steps: object | None = None,
) -> tuple[int, bool]:
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO call_summaries (
            call_id,
            quo_call_id,
            summary_json,
            next_steps_json
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            call_id,
            quo_call_id,
            json.dumps(summary) if summary is not None else None,
            json.dumps(next_steps) if next_steps is not None else None,
        ),
    )
    row = conn.execute("SELECT id FROM call_summaries WHERE quo_call_id = ?", (quo_call_id,)).fetchone()
    return int(row["id"]), bool(cursor.rowcount)


def insert_fitment_case(conn: sqlite3.Connection, call_id: int | None, case: ExtractedFitmentCase) -> int:
    cursor = conn.execute(
        """
        INSERT INTO fitment_cases (
            call_id,
            customer_question,
            machine_make,
            machine_model,
            machine_year,
            machine_type,
            serial_number,
            attachment_or_part,
            product_sku,
            fitment_status,
            fitment_answer,
            constraints_json,
            required_specs_json,
            confidence,
            evidence_quote,
            needs_human_review,
            review_notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            call_id,
            case.customer_question,
            case.machine_make,
            case.machine_model,
            case.machine_year,
            case.machine_type,
            case.serial_number,
            case.attachment_or_part,
            case.product_sku,
            case.fitment_status,
            case.fitment_answer,
            json.dumps(case.constraints),
            json.dumps(case.required_specs),
            case.confidence,
            case.evidence_quote,
            int(case.needs_human_review),
            case.review_notes,
        ),
    )
    return int(cursor.lastrowid)


def fitment_case_exists_for_call(conn: sqlite3.Connection, call_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM fitment_cases WHERE call_id = ? LIMIT 1",
        (call_id,),
    ).fetchone()
    return row is not None


def search_cases(conn: sqlite3.Connection, query: str, limit: int = 10) -> list[sqlite3.Row]:
    terms = [term for term in query.lower().split() if len(term) > 1]
    if not terms:
        return []

    rows = conn.execute(
        """
        SELECT *
        FROM fitment_cases
        ORDER BY created_at DESC
        LIMIT 200
        """
    ).fetchall()

    scored = []
    for row in rows:
        haystack = " ".join(
            str(row[key] or "")
            for key in (
                "customer_question",
                "machine_make",
                "machine_model",
                "attachment_or_part",
                "product_sku",
                "fitment_answer",
                "constraints_json",
            )
        ).lower()
        score = sum(1 for term in terms if term in haystack)
        if score:
            scored.append((score, row))

    scored.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
    return [row for _, row in scored[:limit]]


def review_cases(conn: sqlite3.Connection, limit: int = 20) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT *
        FROM fitment_cases
        WHERE needs_human_review = 1
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def seed_products(conn: sqlite3.Connection, products: Iterable[dict[str, object]]) -> None:
    conn.executemany(
        """
        INSERT INTO products (
            sku,
            name,
            category,
            required_flow_min_gpm,
            required_flow_max_gpm,
            compatible_couplers,
            notes
        )
        VALUES (:sku, :name, :category, :required_flow_min_gpm, :required_flow_max_gpm, :compatible_couplers, :notes)
        ON CONFLICT(sku) DO UPDATE SET
            name = excluded.name,
            category = excluded.category,
            required_flow_min_gpm = excluded.required_flow_min_gpm,
            required_flow_max_gpm = excluded.required_flow_max_gpm,
            compatible_couplers = excluded.compatible_couplers,
            notes = excluded.notes,
            updated_at = CURRENT_TIMESTAMP
        """,
        list(products),
    )


def get_review_case(conn: sqlite3.Connection, case_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT fc.*, c.quo_call_id, c.participant_phone, c.completed_at, ct.plain_text AS transcript_text
        FROM fitment_cases fc
        LEFT JOIN calls c ON c.id = fc.call_id
        LEFT JOIN call_transcripts ct ON ct.call_id = fc.call_id
        WHERE fc.id = ?
        """,
        (case_id,),
    ).fetchone()


def review_queue(conn: sqlite3.Connection, *, status: str = "pending", limit: int = 50) -> list[sqlite3.Row]:
    if status == "all":
        return conn.execute(
            """
            SELECT fc.*, c.quo_call_id, c.participant_phone, c.completed_at
            FROM fitment_cases fc
            LEFT JOIN calls c ON c.id = fc.call_id
            ORDER BY fc.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return conn.execute(
        """
        SELECT fc.*, c.quo_call_id, c.participant_phone, c.completed_at
        FROM fitment_cases fc
        LEFT JOIN calls c ON c.id = fc.call_id
        WHERE fc.review_status = ?
        ORDER BY fc.created_at DESC
        LIMIT ?
        """,
        (status, limit),
    ).fetchall()


def update_review_case(
    conn: sqlite3.Connection,
    case_id: int,
    *,
    review_status: str,
    reviewer: str | None = None,
    review_notes: str | None = None,
    corrections: dict[str, object] | None = None,
    crm_external_id: str | None = None,
) -> sqlite3.Row:
    allowed = {"pending", "approved", "corrected", "rejected", "needs_more_info"}
    if review_status not in allowed:
        raise ValueError(f"Invalid review status: {review_status}")

    current = get_review_case(conn, case_id)
    if current is None:
        raise KeyError(f"Fitment case not found: {case_id}")

    updates = {
        "customer_question": current["customer_question"],
        "machine_make": current["machine_make"],
        "machine_model": current["machine_model"],
        "machine_year": current["machine_year"],
        "machine_type": current["machine_type"],
        "serial_number": current["serial_number"],
        "attachment_or_part": current["attachment_or_part"],
        "product_sku": current["product_sku"],
        "fitment_status": current["fitment_status"],
        "fitment_answer": current["fitment_answer"],
        "constraints_json": current["constraints_json"],
        "required_specs_json": current["required_specs_json"],
        "confidence": current["confidence"],
        "evidence_quote": current["evidence_quote"],
    }

    for key, value in (corrections or {}).items():
        column = _correction_column(key)
        if column is None:
            continue
        if column in {"constraints_json", "required_specs_json"}:
            updates[column] = json.dumps(value)
        else:
            updates[column] = value

    conn.execute(
        """
        UPDATE fitment_cases
        SET customer_question = ?,
            machine_make = ?,
            machine_model = ?,
            machine_year = ?,
            machine_type = ?,
            serial_number = ?,
            attachment_or_part = ?,
            product_sku = ?,
            fitment_status = ?,
            fitment_answer = ?,
            constraints_json = ?,
            required_specs_json = ?,
            confidence = ?,
            evidence_quote = ?,
            needs_human_review = ?,
            review_status = ?,
            reviewed_by = ?,
            reviewed_at = CURRENT_TIMESTAMP,
            review_notes = ?,
            crm_external_id = COALESCE(?, crm_external_id),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            updates["customer_question"],
            updates["machine_make"],
            updates["machine_model"],
            updates["machine_year"],
            updates["machine_type"],
            updates["serial_number"],
            updates["attachment_or_part"],
            updates["product_sku"],
            updates["fitment_status"],
            updates["fitment_answer"],
            updates["constraints_json"],
            updates["required_specs_json"],
            updates["confidence"],
            updates["evidence_quote"],
            int(review_status in {"pending", "needs_more_info"}),
            review_status,
            reviewer,
            review_notes,
            crm_external_id,
            case_id,
        ),
    )
    row = get_review_case(conn, case_id)
    if row is None:
        raise KeyError(f"Fitment case not found after update: {case_id}")
    return row


def promote_case_to_rule(
    conn: sqlite3.Connection,
    case_id: int,
    *,
    rule_name: str | None = None,
    rule_type: str = "reviewed_fitment",
) -> int:
    case = get_review_case(conn, case_id)
    if case is None:
        raise KeyError(f"Fitment case not found: {case_id}")
    if case["review_status"] not in {"approved", "corrected"}:
        raise ValueError("Only approved or corrected cases can be promoted to fitment rules.")

    name = rule_name or _default_rule_name(case)
    condition = {
        "machine_make": case["machine_make"],
        "machine_model": case["machine_model"],
        "machine_year": case["machine_year"],
        "attachment_or_part": case["attachment_or_part"],
        "product_sku": case["product_sku"],
        "constraints": _json_loads(case["constraints_json"], []),
        "required_specs": _json_loads(case["required_specs_json"], {}),
    }
    cursor = conn.execute(
        """
        INSERT INTO fitment_rules (
            rule_name,
            machine_make,
            machine_model,
            product_sku,
            rule_type,
            condition_json,
            answer,
            source_case_id,
            source_call_id,
            confidence
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            name,
            case["machine_make"],
            case["machine_model"],
            case["product_sku"],
            rule_type,
            json.dumps(condition),
            case["fitment_answer"],
            case["id"],
            case["call_id"],
            max(float(case["confidence"] or 0), 0.85),
        ),
    )
    return int(cursor.lastrowid)


def _correction_column(key: str) -> str | None:
    mapping = {
        "customer_question": "customer_question",
        "machine_make": "machine_make",
        "machine_model": "machine_model",
        "machine_year": "machine_year",
        "machine_type": "machine_type",
        "serial_number": "serial_number",
        "attachment_or_part": "attachment_or_part",
        "product_sku": "product_sku",
        "fitment_status": "fitment_status",
        "fitment_answer": "fitment_answer",
        "constraints": "constraints_json",
        "required_specs": "required_specs_json",
        "confidence": "confidence",
        "evidence_quote": "evidence_quote",
    }
    return mapping.get(key)


def _default_rule_name(case: sqlite3.Row) -> str:
    machine = " ".join(part for part in [case["machine_make"], case["machine_model"]] if part) or "Unknown machine"
    product = case["product_sku"] or case["attachment_or_part"] or "unknown product"
    return f"{machine} -> {product}"


def _json_loads(value: str | None, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback

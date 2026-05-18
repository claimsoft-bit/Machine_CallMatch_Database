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

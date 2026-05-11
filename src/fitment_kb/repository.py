from __future__ import annotations

import json
import sqlite3
from typing import Iterable

from .models import ExtractedFitmentCase


def upsert_call(conn: sqlite3.Connection, quo_call_id: str, status: str = "transcript_received") -> int:
    conn.execute(
        """
        INSERT INTO calls (quo_call_id, status)
        VALUES (?, ?)
        ON CONFLICT(quo_call_id) DO UPDATE SET
            status = excluded.status,
            updated_at = CURRENT_TIMESTAMP
        """,
        (quo_call_id, status),
    )
    row = conn.execute("SELECT id FROM calls WHERE quo_call_id = ?", (quo_call_id,)).fetchone()
    return int(row["id"])


def insert_transcript(conn: sqlite3.Connection, call_id: int, quo_call_id: str, plain_text: str) -> int:
    cursor = conn.execute(
        """
        INSERT INTO call_transcripts (call_id, quo_call_id, plain_text)
        VALUES (?, ?, ?)
        """,
        (call_id, quo_call_id, plain_text),
    )
    return int(cursor.lastrowid)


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

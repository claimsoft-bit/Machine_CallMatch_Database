from __future__ import annotations

import argparse
import json
from pathlib import Path

from .database import connect, database_path, init_db
from .extractor import extract_fitment_case
from .repository import (
    insert_fitment_case,
    insert_transcript,
    review_cases,
    search_cases,
    seed_products,
    upsert_call,
)


def main() -> None:
    parser = argparse.ArgumentParser(prog="fitment-kb")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-db", help="Create or update the local database schema.")
    subparsers.add_parser("seed", help="Load starter product examples.")

    serve_parser = subparsers.add_parser("serve-webhooks", help="Run the local Quo webhook service.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)

    fetch_call_parser = subparsers.add_parser("fetch-call", help="Fetch call details from Quo by call ID.")
    fetch_call_parser.add_argument("call_id")

    fetch_transcript_parser = subparsers.add_parser("fetch-transcript", help="Fetch a call transcript from Quo by call ID.")
    fetch_transcript_parser.add_argument("call_id")

    fetch_summary_parser = subparsers.add_parser("fetch-summary", help="Fetch a call summary from Quo by call ID.")
    fetch_summary_parser.add_argument("call_id")

    ingest_parser = subparsers.add_parser("ingest", help="Ingest a plain-text transcript.")
    ingest_parser.add_argument("transcript_path", type=Path)
    ingest_parser.add_argument("--quo-call-id", required=True)

    search_parser = subparsers.add_parser("search", help="Search stored fitment cases.")
    search_parser.add_argument("query")
    search_parser.add_argument("--limit", type=int, default=10)

    review_parser = subparsers.add_parser("review", help="Show cases needing human review.")
    review_parser.add_argument("--limit", type=int, default=20)

    args = parser.parse_args()

    if args.command == "init-db":
        path = init_db()
        print(f"Database ready: {path}")
        return

    if args.command == "seed":
        init_db()
        with connect() as conn:
            seed_products(conn, _starter_products())
        print(f"Seed data loaded: {database_path()}")
        return

    if args.command == "ingest":
        init_db()
        transcript = args.transcript_path.read_text(encoding="utf-8")
        case = extract_fitment_case(transcript)
        with connect() as conn:
            call_id = upsert_call(conn, args.quo_call_id)
            insert_transcript(conn, call_id, args.quo_call_id, transcript)
            case_id = insert_fitment_case(conn, call_id, case)
        print(json.dumps({"fitment_case_id": case_id, "case": case.__dict__}, indent=2))
        return

    if args.command == "serve-webhooks":
        from .web import run_webhook_server

        run_webhook_server(host=args.host, port=args.port)
        return

    if args.command in {"fetch-call", "fetch-transcript", "fetch-summary"}:
        from .quo_api import QuoApiClient

        client = QuoApiClient.from_env()
        if args.command == "fetch-call":
            data = client.get_call(args.call_id)
        elif args.command == "fetch-transcript":
            data = client.get_call_transcript(args.call_id)
        else:
            data = client.get_call_summary(args.call_id)
        print(json.dumps(data, indent=2))
        return

    if args.command == "search":
        with connect() as conn:
            rows = search_cases(conn, args.query, args.limit)
        _print_cases(rows)
        return

    if args.command == "review":
        with connect() as conn:
            rows = review_cases(conn, args.limit)
        _print_cases(rows)
        return


def _starter_products() -> list[dict[str, object]]:
    return [
        {
            "sku": "SAMPLE-BRUSH-CUTTER",
            "name": "Sample Severe Duty Brush Cutter",
            "category": "brush cutter",
            "required_flow_min_gpm": 14,
            "required_flow_max_gpm": 25,
            "compatible_couplers": "standard skid steer quick attach",
            "notes": "Placeholder product for workflow testing. Replace with real catalog data.",
        },
        {
            "sku": "SAMPLE-AUGER",
            "name": "Sample Hydraulic Auger",
            "category": "auger",
            "required_flow_min_gpm": 10,
            "required_flow_max_gpm": 20,
            "compatible_couplers": "standard skid steer quick attach",
            "notes": "Placeholder product for workflow testing. Replace with real catalog data.",
        },
    ]


def _print_cases(rows) -> None:
    if not rows:
        print("No matching fitment cases found.")
        return

    for row in rows:
        machine = " ".join(part for part in [row["machine_make"], row["machine_model"]] if part) or "Unknown machine"
        product = row["product_sku"] or row["attachment_or_part"] or "Unknown product"
        review = "review needed" if row["needs_human_review"] else "reviewed"
        print(f"#{row['id']} | {machine} | {product} | {row['fitment_status']} | {review}")
        print(f"  {row['fitment_answer']}")
        if row["evidence_quote"]:
            print(f"  Evidence: {row['evidence_quote']}")

# Machine Fitment Knowledgebase

Starter project for turning Quo call transcripts into searchable machine-fitment knowledge for Skid Steer Store.

## What This Includes

- A durable fitment data model based on the project plan.
- A local SQLite database for fast development.
- A conservative transcript extractor that avoids inventing specs.
- CLI commands for initializing, ingesting, searching, and reviewing cases.
- Seed examples and tests.

The production target is PostgreSQL with vector search. SQLite is used here so the team can start entering and validating real knowledge immediately.

## Quick Start

```bash
python3 -m fitment_kb init-db
python3 -m fitment_kb seed
python3 -m fitment_kb ingest examples/sample-transcript.txt --quo-call-id demo-call-001
python3 -m fitment_kb search "Bobcat T650 brush cutter"
python3 -m fitment_kb review
```

By default the database is created at `data/fitment_kb.sqlite3`.

Use a different database path with:

```bash
FITMENT_DB_PATH=/path/to/fitment.sqlite3 python3 -m fitment_kb init-db
```

## Configuration

Keep real credentials out of Git. For local development, create a `.env` file from `.env.example` and set:

```bash
QUO_API_KEY=your-api-key
```

The webhook receiver does not need the API key just to receive Quo webhook payloads, but API fetch commands and sparse webhook enrichment read it from the environment.

## Quo Webhook Service

Run the local webhook receiver with:

```bash
PYTHONPATH=src python3 -m fitment_kb serve-webhooks --host 127.0.0.1 --port 8000
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Local transcript event test:

```bash
curl -X POST http://127.0.0.1:8000/quo/webhook \
  -H "Content-Type: application/json" \
  --data-binary @examples/webhooks/call-transcript-completed.json
```

Handled Quo event types:

- `call.completed`
- `call.recording.completed`
- `call.summary.completed`
- `call.transcript.completed`

Every webhook payload is first stored in `raw_events`. Transcript-completed events also store the transcript and create one conservative fitment case for human review. Duplicate webhook deliveries are ignored by event ID.

Fetch call data directly from Quo when you have a call ID:

```bash
PYTHONPATH=src python3 -m fitment_kb fetch-call QUO_CALL_ID
PYTHONPATH=src python3 -m fitment_kb fetch-transcript QUO_CALL_ID
PYTHONPATH=src python3 -m fitment_kb fetch-summary QUO_CALL_ID
```

If a transcript or summary webhook only contains the call ID, the webhook service will use `QUO_API_KEY` from `.env` to retrieve the missing transcript or summary from Quo before saving it.


## CRM Review API

The review queue is exposed as JSON endpoints so it can be embedded inside the CRM instead of living as a separate tool. See `docs/crm-review-api.md` for the handoff contract.

Core endpoints:

```text
GET  /crm/review-cases?status=pending&limit=50
GET  /crm/review-cases/{case_id}
POST /crm/review-cases/{case_id}/decision
```

Approved or corrected cases can be promoted into `fitment_rules`, which becomes the reviewed knowledge layer for future answer generation.

## Project Shape

- `sql/schema.sql`: local development schema.
- `src/fitment_kb/database.py`: database connection and setup helpers.
- `src/fitment_kb/extractor.py`: conservative transcript extraction.
- `src/fitment_kb/repository.py`: persistence and search operations.
- `src/fitment_kb/cli.py`: command-line workflow.
- `docs/project-plan.md`: original knowledgebase plan.

## Next Integration Milestones

1. Add Quo webhook receiver for call lifecycle events.
2. Persist raw webhook payloads before processing.
3. Fetch or receive transcripts and summaries from Quo.
4. Replace the local heuristic extractor with a reviewed AI extraction step.
5. Move durable storage from SQLite to PostgreSQL plus pgvector.
6. Add an internal review UI for `needs_human_review` cases.

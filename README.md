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

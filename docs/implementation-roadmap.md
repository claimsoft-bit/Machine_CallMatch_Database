# Implementation Roadmap

## Phase 1: Local Knowledgebase

- Create the database schema for calls, transcripts, summaries, fitment cases, machines, products, and rules.
- Ingest plain-text transcripts into the local database.
- Extract conservative fitment cases that default to human review when specs are unclear.
- Search prior cases by machine, model, product, and answer text.

Status: started.

## Phase 2: Quo Ingestion

- Add a webhook endpoint for Quo call events.
- Store every raw webhook event before processing.
- Fetch or receive completed summaries and transcripts.
- Add idempotency so duplicate webhook deliveries do not create duplicate cases.

Status: next.

## Phase 3: Review Workflow

- Build a review queue for `needs_human_review` cases.
- Let reviewers approve, correct, or reject extracted facts.
- Promote approved answers into reusable fitment rules.

Status: planned.

## Phase 4: Production Storage And Retrieval

- Move from local SQLite to PostgreSQL.
- Add pgvector-backed semantic search.
- Add product catalog imports.
- Add exact-match retrieval before semantic retrieval.

Status: planned.

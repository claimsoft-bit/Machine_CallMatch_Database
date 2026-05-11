# Skid Steer Store Machine Fitment Knowledgebase Plan

## Goal

Automate the capture of inbound machine-fitment questions from Quo phone conversations, turn each call into structured fitment knowledge, and store it in a database that can answer future questions such as:

- "Will this attachment fit my Bobcat T650?"
- "What coupler does this machine use?"
- "What flow range does this attachment need?"
- "Did we already answer this same machine/product combination?"

## Recommended System

Use Quo as the call source, an ingestion service as the processor, PostgreSQL as the durable database, vector search for semantic retrieval, and optional Obsidian notes as a human-readable review layer.

Primary flow:

1. Customer calls Skid Steer Store.
2. Quo records and transcribes the call.
3. Quo sends webhooks when the call, recording, transcript, or summary is completed.
4. The ingestion service receives the webhook and stores the raw event.
5. The service fetches or receives the transcript and summary.
6. An AI extraction step turns the conversation into structured fitment facts.
7. The structured facts are saved to the database.
8. A searchable knowledgebase retrieves matching prior cases for future inbound questions.
9. Optional: a Markdown note is written into an Obsidian vault for review, training, and tribal-knowledge browsing.

## Quo Integration Notes

Current Quo documentation supports the needed workflow:

- Quo webhooks can notify an application about call-related events including `call.completed`, `call.recording.completed`, `call.summary.completed`, and `call.transcript.completed`.
- Quo transcripts include speaker-separated dialogue with timestamps and contact IDs.
- Quo summaries include summary points, next steps, contact IDs, and call ID.
- Call transcripts and summaries require call recording and are available on Business or Scale plans.
- Quo currently supports retrieving a single call summary by call ID through the public API.
- Quo says bulk summary export is not currently available through the public API, so historical backfill may require support export or a one-time manual process.

Sources checked:

- https://openphone.mintlify.dev/docs/mdx/guides/webhooks
- https://support.quo.com/core-concepts/calling/summaries-and-transcripts
- https://support.quo.com/core-concepts/integrations/api

## Data Model

### calls

Stores one row per Quo call.

- `id`
- `quo_call_id`
- `direction`
- `status`
- `started_at`
- `completed_at`
- `duration_seconds`
- `phone_number_id`
- `participant_phone`
- `contact_ids`
- `recording_url`
- `created_at`
- `updated_at`

### call_transcripts

Stores the raw transcript.

- `id`
- `call_id`
- `quo_call_id`
- `raw_dialogue_json`
- `plain_text`
- `language`
- `duration_seconds`
- `created_at`

### call_summaries

Stores Quo's summary and action items.

- `id`
- `call_id`
- `quo_call_id`
- `summary_json`
- `next_steps_json`
- `created_at`

### fitment_cases

The core knowledgebase table. One call can generate zero, one, or many fitment cases.

- `id`
- `call_id`
- `customer_question`
- `machine_make`
- `machine_model`
- `machine_year`
- `machine_type`
- `serial_number`
- `attachment_or_part`
- `product_sku`
- `fitment_status`
- `fitment_answer`
- `constraints`
- `required_specs`
- `confidence`
- `evidence_quote`
- `needs_human_review`
- `review_notes`
- `created_at`
- `updated_at`

Suggested values for `fitment_status`:

- `fits`
- `does_not_fit`
- `conditional`
- `unknown`
- `needs_more_info`

### machine_specs

Normalized machine facts discovered over time.

- `id`
- `make`
- `model`
- `year_start`
- `year_end`
- `machine_type`
- `hydraulic_flow_gpm`
- `hydraulic_pressure_psi`
- `operating_capacity_lbs`
- `horsepower`
- `coupler_type`
- `notes`
- `source`
- `confidence`
- `created_at`
- `updated_at`

### products

Product catalog or attachment facts.

- `id`
- `sku`
- `name`
- `category`
- `required_flow_min_gpm`
- `required_flow_max_gpm`
- `required_pressure_psi`
- `compatible_couplers`
- `machine_class`
- `notes`
- `created_at`
- `updated_at`

### fitment_rules

Reusable decision rules learned from calls or entered manually.

- `id`
- `rule_name`
- `machine_make`
- `machine_model`
- `product_sku`
- `rule_type`
- `condition_json`
- `answer`
- `source_call_id`
- `confidence`
- `created_at`
- `updated_at`

## AI Extraction Schema

Each transcript should be converted into structured JSON like this:

```json
{
  "customer_question": "Will the Severe Duty brush cutter fit my Bobcat T650?",
  "machine": {
    "make": "Bobcat",
    "model": "T650",
    "year": null,
    "serial_number": null,
    "type": "compact track loader"
  },
  "attachment_or_part": {
    "name": "Severe Duty brush cutter",
    "sku": null,
    "category": "brush cutter"
  },
  "fitment": {
    "status": "conditional",
    "answer": "Likely compatible if the machine has the required hydraulic flow and standard skid steer quick attach.",
    "constraints": [
      "Confirm hydraulic flow range",
      "Confirm coupler type",
      "Confirm electrical control requirements if applicable"
    ],
    "required_specs": {
      "hydraulic_flow_gpm": "unknown",
      "coupler_type": "standard skid steer quick attach"
    }
  },
  "confidence": 0.74,
  "evidence_quote": "The caller said they have a Bobcat T650 and asked about the brush cutter.",
  "needs_human_review": true,
  "review_reason": "Hydraulic flow and exact product SKU were not confirmed."
}
```

## AI Processing Rules

The extraction step should be conservative.

- Do not invent machine specs.
- Do not claim a fit unless the call clearly supports it or a verified rule/product spec supports it.
- Mark `needs_human_review` when the machine model, product, coupler, hydraulic flow, or SKU is ambiguous.
- Preserve exact customer wording in `customer_question` when possible.
- Store a short supporting quote from the transcript for auditability.
- Separate facts stated by the customer from facts stated by the sales/support rep.

## Retrieval Workflow For Future Calls

When a new inbound fitment question arrives:

1. Extract the machine and product from the question.
2. Search exact fields first:
   - make
   - model
   - SKU/product name
   - attachment category
3. Search semantic embeddings second:
   - similar previous calls
   - similar fitment cases
   - similar product/machine constraints
4. Return an answer with:
   - best known fitment status
   - required confirmations
   - similar prior cases
   - confidence
   - source call links or Obsidian note links

## Obsidian Role

Obsidian is useful as a review and knowledge-management layer, but it should not be the only database.

Recommended approach:

- PostgreSQL is the source of truth.
- Obsidian receives one Markdown note per processed fitment case.
- Notes include frontmatter so they can be queried with Dataview.

Example Obsidian note:

```markdown
---
type: fitment-case
quo_call_id: QUO_CALL_ID_EXAMPLE
machine_make: Bobcat
machine_model: T650
product: Severe Duty brush cutter
fitment_status: conditional
confidence: 0.74
needs_review: true
created: 2026-05-11
---

# Bobcat T650 - Severe Duty Brush Cutter

## Customer Question

Will the Severe Duty brush cutter fit my Bobcat T650?

## Answer

Likely compatible if the machine has the required hydraulic flow and standard skid steer quick attach.

## Confirm Before Selling

- Hydraulic flow range
- Coupler type
- Exact product SKU

## Evidence

"The caller said they have a Bobcat T650 and asked about the brush cutter."

## Source

Quo call ID: QUO_CALL_ID_EXAMPLE
```

## MVP Build

### Phase 1: Capture

- Enable automatic call recording for the relevant Quo numbers.
- Confirm transcript and summary generation is enabled.
- Configure Quo webhooks for:
  - `call.completed`
  - `call.recording.completed`
  - `call.summary.completed`
  - `call.transcript.completed`
- Build a webhook receiver.
- Store every webhook event before processing it.

### Phase 2: Summarize And Extract

- Normalize Quo transcript dialogue into plain text.
- Save raw transcript and Quo summary.
- Run AI extraction into the `fitment_cases` schema.
- Flag uncertain cases for review.

### Phase 3: Searchable Knowledgebase

- Add full-text search over fitment cases.
- Add vector embeddings for transcript snippets and fitment answers.
- Build a simple internal search page:
  - machine make/model search
  - product/SKU search
  - "ask a fitment question" search
  - review queue for uncertain cases

### Phase 4: Obsidian Export

- Generate Markdown notes for reviewed fitment cases.
- Store notes in an Obsidian vault folder such as `Fitment Calls/`.
- Include frontmatter for filtering by make, model, SKU, confidence, and review status.

### Phase 5: Assisted Response

- Add a workflow for live reps:
  - rep enters customer machine and product
  - system retrieves prior cases and rules
  - system drafts a response
  - rep confirms before sending or saying it to the customer

## Suggested Tech Stack

- Backend: Node.js/TypeScript or Python/FastAPI
- Database: PostgreSQL
- Vector search: pgvector
- Queue: BullMQ, Cloud Tasks, or a simple database-backed job table
- AI extraction: structured JSON output from an LLM
- Storage: S3-compatible storage for recordings if recordings need to be archived outside Quo
- Human review UI: lightweight internal web app
- Obsidian export: Markdown files written to a synced vault folder

## Compliance Notes

Call recording laws vary by state. Quo's own documentation notes that some US states require consent from all parties before recording. The production workflow should:

- Use Quo's recording notification features.
- Include consent language in call flows where needed.
- Avoid storing unnecessary personal information.
- Restrict access to recordings, transcripts, and customer phone numbers.
- Keep an audit trail of AI-generated facts and human edits.

## Open Questions

- Which Quo plan is currently active?
- Are calls already auto-recorded for all relevant sales/support numbers?
- Do you want to process only future calls, or also import historical calls?
- Do you already have a machine/product catalog with SKUs and fitment rules?
- Should the first user interface be a private web dashboard, Obsidian-only, or both?
- Should answers be internal-only first, or eventually sent automatically by SMS/email?


# CRM Review API Contract

This project exposes a CRM-friendly review queue over JSON. The CRM should treat this service as the fitment knowledge intake/review backend.

## Base URL

Local development:

```text
http://127.0.0.1:8000
```

Run the service:

```bash
PYTHONPATH=src python3 -m fitment_kb serve-webhooks --host 127.0.0.1 --port 8000
```

## List Review Cases

```http
GET /crm/review-cases?status=pending&limit=50
```

Supported `status` values:

- `pending`
- `approved`
- `corrected`
- `rejected`
- `needs_more_info`
- `all`

Response shape:

```json
{
  "items": [
    {
      "id": 1,
      "crm_external_id": null,
      "review_status": "pending",
      "needs_human_review": true,
      "customer_question": "Customer asked whether a brush cutter will fit a Bobcat T650.",
      "machine": {
        "make": "Bobcat",
        "model": "T650",
        "year": null,
        "type": "compact track loader",
        "serial_number": null
      },
      "product": {
        "sku": null,
        "attachment_or_part": "brush cutter"
      },
      "fitment": {
        "status": "conditional",
        "answer": "Fitment appears conditional based on requirements mentioned in the call.",
        "confidence": 0.74
      },
      "call": {
        "id": 1,
        "quo_call_id": "quo-call-001",
        "participant_phone": null,
        "completed_at": null
      },
      "created_at": "2026-05-18 12:00:00",
      "updated_at": "2026-05-18 12:00:00"
    }
  ]
}
```

## Get One Review Case

```http
GET /crm/review-cases/{case_id}
```

This returns the same fields as the list endpoint plus:

- `constraints`
- `required_specs`
- `evidence_quote`
- `review`
- `transcript_text`

## Submit Review Decision

```http
POST /crm/review-cases/{case_id}/decision
Content-Type: application/json
```

Request body:

```json
{
  "decision": "corrected",
  "reviewer": "crm-user-17",
  "review_notes": "Confirmed product SKU and conditional answer.",
  "crm_external_id": "CRM-Q-1001",
  "promote_to_rule": true,
  "rule_name": "Bobcat T650 brush cutter conditional fit",
  "corrections": {
    "product_sku": "SAMPLE-BRUSH-CUTTER",
    "fitment_answer": "Conditional fit. Confirm hydraulic flow and standard skid steer quick attach before selling.",
    "constraints": [
      "Confirm hydraulic flow",
      "Confirm standard skid steer quick attach"
    ]
  }
}
```

Supported `decision` values:

- `approved`
- `corrected`
- `rejected`
- `needs_more_info`

When `promote_to_rule` is `true`, only `approved` and `corrected` cases can be promoted. Promotion creates a row in `fitment_rules`, which is the durable reviewed knowledge layer the CRM can later query for intelligent answers.

Supported correction fields:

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

## CRM Integration Notes

The CRM should display `pending` review cases wherever sales/support users already work inbound questions. The CRM does not need to understand Quo directly; this service owns Quo ingestion and fitment extraction.

Recommended CRM flow:

1. Poll or load `GET /crm/review-cases?status=pending`.
2. Show the customer question, machine, product, confidence, evidence, and transcript.
3. Let the reviewer approve, correct, reject, or request more information.
4. Send the reviewer decision to `POST /crm/review-cases/{case_id}/decision`.
5. Set `promote_to_rule: true` for answers trusted enough to use later.

This keeps the CRM as the working surface and this project as the fitment knowledge engine.

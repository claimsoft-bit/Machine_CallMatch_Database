from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .extractor import extract_fitment_case
from .quo_api import QuoApiClient, QuoApiError
from .repository import (
    fitment_case_exists_for_call,
    insert_fitment_case,
    insert_raw_event,
    insert_summary,
    insert_transcript,
    mark_raw_event_processed,
    upsert_call,
)

SUPPORTED_EVENTS = {
    "call.completed",
    "call.recording.completed",
    "call.summary.completed",
    "call.transcript.completed",
}

TYPE_ALIASES = {
    "call": "call.completed",
    "callRecording": "call.recording.completed",
    "callSummary": "call.summary.completed",
    "callTranscript": "call.transcript.completed",
}


@dataclass(frozen=True)
class WebhookResult:
    accepted: bool
    event_type: str
    raw_event_id: int | None = None
    duplicate: bool = False
    call_id: int | None = None
    transcript_id: int | None = None
    summary_id: int | None = None
    fitment_case_id: int | None = None
    messages: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "event_type": self.event_type,
            "raw_event_id": self.raw_event_id,
            "duplicate": self.duplicate,
            "call_id": self.call_id,
            "transcript_id": self.transcript_id,
            "summary_id": self.summary_id,
            "fitment_case_id": self.fitment_case_id,
            "messages": self.messages,
        }


def process_webhook_event(conn, payload: dict[str, Any], api_client: QuoApiClient | None = None) -> WebhookResult:
    event_type = normalize_event_type(payload)
    external_id = extract_event_external_id(payload)
    raw_event_id, inserted = insert_raw_event(
        conn,
        source="quo",
        event_type=event_type,
        external_id=external_id,
        payload=payload,
    )

    if not inserted and external_id:
        return WebhookResult(
            accepted=True,
            event_type=event_type,
            raw_event_id=raw_event_id,
            duplicate=True,
            messages=["Duplicate webhook event ignored."],
        )

    if event_type not in SUPPORTED_EVENTS:
        mark_raw_event_processed(conn, raw_event_id)
        return WebhookResult(
            accepted=True,
            event_type=event_type,
            raw_event_id=raw_event_id,
            messages=["Raw event stored; event type is not handled yet."],
        )

    result = _process_supported_event(conn, payload, event_type, raw_event_id, api_client)
    mark_raw_event_processed(conn, raw_event_id)
    return result


def normalize_event_type(payload: dict[str, Any]) -> str:
    raw_type = str(payload.get("event") or payload.get("type") or payload.get("eventType") or "unknown")
    return TYPE_ALIASES.get(raw_type, raw_type)


def extract_event_external_id(payload: dict[str, Any]) -> str | None:
    for key in ("id", "eventId", "webhookId"):
        value = payload.get(key)
        if value:
            return str(value)

    data = payload.get("data")
    if isinstance(data, dict):
        for key in ("id", "eventId"):
            value = data.get(key)
            if value:
                return str(value)

    event_type = normalize_event_type(payload)
    call_id = extract_quo_call_id(payload)
    if call_id:
        return f"{event_type}:{call_id}"
    return None


def extract_quo_call_id(payload: dict[str, Any]) -> str | None:
    candidates = [payload, _payload_object(payload)]
    data = payload.get("data")
    if isinstance(data, dict):
        candidates.append(data)

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        for key in ("callId", "call_id", "quoCallId", "quo_call_id"):
            value = candidate.get(key)
            if value:
                return str(value)

    obj = _payload_object(payload)
    if isinstance(obj, dict):
        value = obj.get("id")
        event_type = normalize_event_type(payload)
        if value and event_type in {"call.completed", "call.recording.completed"}:
            return str(value)
    return None


def extract_transcript_text(payload: dict[str, Any]) -> tuple[str | None, object | None]:
    obj = _payload_object(payload)
    candidates = [payload, obj]
    data = payload.get("data")
    if isinstance(data, dict):
        candidates.append(data)

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        for key in ("plainText", "plain_text", "text", "transcript"):
            value = candidate.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip(), candidate.get("dialogue") or candidate.get("segments")

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        dialogue = candidate.get("dialogue") or candidate.get("segments") or candidate.get("utterances")
        plain_text = dialogue_to_plain_text(dialogue)
        if plain_text:
            return plain_text, dialogue
    return None, None


def dialogue_to_plain_text(dialogue: object) -> str | None:
    if not isinstance(dialogue, list):
        return None

    lines = []
    for index, item in enumerate(dialogue, start=1):
        if isinstance(item, str):
            text = item.strip()
            if text:
                lines.append(text)
            continue
        if not isinstance(item, dict):
            continue
        text = str(item.get("content") or item.get("text") or item.get("message") or "").strip()
        if not text:
            continue
        speaker = item.get("speaker") or item.get("userName") or item.get("userId") or f"Speaker {index}"
        lines.append(f"{speaker}: {text}")
    return "\n".join(lines) if lines else None


def _process_supported_event(
    conn, payload: dict[str, Any], event_type: str, raw_event_id: int, api_client: QuoApiClient | None
) -> WebhookResult:
    quo_call_id = extract_quo_call_id(payload)
    if not quo_call_id:
        return WebhookResult(
            accepted=False,
            event_type=event_type,
            raw_event_id=raw_event_id,
            messages=["Webhook stored, but no Quo call ID was found."],
        )

    obj = _payload_object(payload)
    api_messages: list[str] = []
    if api_client is not None and event_type in {"call.completed", "call.recording.completed"}:
        try:
            obj = {**obj, **api_client.get_call(quo_call_id)}
            api_messages.append("Call details fetched from Quo API.")
        except QuoApiError as exc:
            api_messages.append(f"Could not fetch call details from Quo API: {exc}")

    call_id = upsert_call(conn, quo_call_id, status=_status_for_event(event_type), **_call_fields(obj))

    if event_type == "call.summary.completed":
        summary = _extract_summary(payload)
        next_steps = _extract_next_steps(payload)
        if api_client is not None and not _has_summary_content(summary, next_steps):
            try:
                summary_payload = api_client.get_call_summary(quo_call_id)
                summary = _extract_summary_from_object(summary_payload)
                next_steps = _extract_next_steps_from_object(summary_payload)
                api_messages.append("Summary fetched from Quo API.")
            except QuoApiError as exc:
                api_messages.append(f"Could not fetch summary from Quo API: {exc}")

        summary_id, inserted = insert_summary(
            conn,
            call_id,
            quo_call_id,
            summary=summary,
            next_steps=next_steps,
        )
        return WebhookResult(
            accepted=True,
            event_type=event_type,
            raw_event_id=raw_event_id,
            duplicate=not inserted,
            call_id=call_id,
            summary_id=summary_id,
            messages=api_messages + ["Summary stored." if inserted else "Summary already existed; no duplicate stored."],
        )

    if event_type == "call.transcript.completed":
        plain_text, raw_dialogue = extract_transcript_text(payload)
        transcript_payload = None
        if api_client is not None and not plain_text:
            try:
                transcript_payload = api_client.get_call_transcript(quo_call_id)
                plain_text, raw_dialogue = extract_transcript_text(transcript_payload)
                api_messages.append("Transcript fetched from Quo API.")
            except QuoApiError as exc:
                api_messages.append(f"Could not fetch transcript from Quo API: {exc}")

        if not plain_text:
            return WebhookResult(
                accepted=False,
                event_type=event_type,
                raw_event_id=raw_event_id,
                call_id=call_id,
                messages=api_messages + ["Transcript event stored, but no transcript text was found."],
            )

        transcript_id, inserted = insert_transcript(
            conn,
            call_id,
            quo_call_id,
            plain_text,
            raw_dialogue=raw_dialogue,
            language=_extract_language(transcript_payload or payload),
            duration_seconds=_extract_duration_seconds(transcript_payload or payload),
        )

        fitment_case_id = None
        messages = api_messages + ["Transcript stored." if inserted else "Transcript already existed; no duplicate stored."]
        if not fitment_case_exists_for_call(conn, call_id):
            case = extract_fitment_case(plain_text)
            fitment_case_id = insert_fitment_case(conn, call_id, case)
            messages.append("Fitment case extracted for review.")
        else:
            messages.append("Fitment case already exists for this call; extraction skipped.")

        return WebhookResult(
            accepted=True,
            event_type=event_type,
            raw_event_id=raw_event_id,
            duplicate=not inserted,
            call_id=call_id,
            transcript_id=transcript_id,
            fitment_case_id=fitment_case_id,
            messages=messages,
        )

    return WebhookResult(
        accepted=True,
        event_type=event_type,
        raw_event_id=raw_event_id,
        call_id=call_id,
        messages=api_messages + ["Call event stored."],
    )



def _has_summary_content(summary: object | None, next_steps: object | None) -> bool:
    return bool(summary or next_steps)


def _extract_summary_from_object(obj: dict[str, Any]) -> object | None:
    return obj.get("summary") or obj.get("summaryPoints") or obj.get("points")


def _extract_next_steps_from_object(obj: dict[str, Any]) -> object | None:
    return obj.get("nextSteps") or obj.get("next_steps")

def _payload_object(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if isinstance(data, dict):
        obj = data.get("object") or data.get("call")
        if isinstance(obj, dict):
            return obj
    obj = payload.get("object") or payload.get("call")
    return obj if isinstance(obj, dict) else {}


def _call_fields(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "direction": _string_or_none(obj.get("direction")),
        "started_at": _string_or_none(obj.get("startedAt") or obj.get("started_at")),
        "completed_at": _string_or_none(obj.get("completedAt") or obj.get("completed_at")),
        "duration_seconds": _int_or_none(obj.get("duration") or obj.get("durationSeconds") or obj.get("duration_seconds")),
        "phone_number_id": _string_or_none(obj.get("phoneNumberId") or obj.get("phone_number_id")),
        "participant_phone": _string_or_none(obj.get("participantPhone") or obj.get("participant_phone")),
        "contact_ids": obj.get("contactIds") or obj.get("contact_ids"),
        "recording_url": _string_or_none(obj.get("recordingUrl") or obj.get("recording_url")),
    }


def _status_for_event(event_type: str) -> str:
    return {
        "call.completed": "completed",
        "call.recording.completed": "recording_completed",
        "call.summary.completed": "summary_completed",
        "call.transcript.completed": "transcript_completed",
    }.get(event_type, "received")


def _extract_summary(payload: dict[str, Any]) -> object | None:
    obj = _payload_object(payload)
    return _extract_summary_from_object(obj)


def _extract_next_steps(payload: dict[str, Any]) -> object | None:
    obj = _payload_object(payload)
    return _extract_next_steps_from_object(obj)


def _extract_language(payload: dict[str, Any]) -> str | None:
    obj = _payload_object(payload)
    return _string_or_none(obj.get("language") or payload.get("language"))


def _extract_duration_seconds(payload: dict[str, Any]) -> int | None:
    obj = _payload_object(payload)
    return _int_or_none(obj.get("duration") or obj.get("durationSeconds") or payload.get("durationSeconds"))


def _string_or_none(value: object) -> str | None:
    return str(value) if value not in (None, "") else None


def _int_or_none(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

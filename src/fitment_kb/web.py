from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .crm_review import get_review_case_payload, list_review_cases, submit_review_decision
from .database import connect, init_db
from .quo_api import QuoApiClient
from .quo_webhook import process_webhook_event


def run_webhook_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), QuoWebhookHandler)
    print(f"Listening for Quo webhooks at http://{host}:{port}/quo/webhook")
    server.serve_forever()



def _optional_api_client() -> QuoApiClient | None:
    try:
        return QuoApiClient.from_env()
    except RuntimeError:
        return None


class QuoWebhookHandler(BaseHTTPRequestHandler):
    server_version = "FitmentWebhook/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        if parsed.path == "/crm/review-cases":
            query = parse_qs(parsed.query)
            status = query.get("status", ["pending"])[0]
            limit = _safe_int(query.get("limit", ["50"])[0], default=50, maximum=200)
            with connect() as conn:
                payload = list_review_cases(conn, status=status, limit=limit)
            self._send_json(HTTPStatus.OK, payload)
            return
        case_id = _case_id_from_path(parsed.path)
        if case_id is not None:
            with connect() as conn:
                payload = get_review_case_payload(conn, case_id)
            if payload is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Review case not found"})
            else:
                self._send_json(HTTPStatus.OK, payload)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        payload = self._read_json_body()
        if payload is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Expected a JSON request body"})
            return

        if path == "/quo/webhook":
            api_client = _optional_api_client()
            with connect() as conn:
                result = process_webhook_event(conn, payload, api_client=api_client)

            status = HTTPStatus.ACCEPTED if result.accepted else HTTPStatus.UNPROCESSABLE_ENTITY
            self._send_json(status, result.as_dict())
            return

        decision_case_id = _decision_case_id_from_path(path)
        if decision_case_id is not None:
            try:
                with connect() as conn:
                    result = submit_review_decision(conn, decision_case_id, payload)
            except KeyError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Review case not found"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            else:
                self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}")

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0:
            return None

        raw_body = self.rfile.read(length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _case_id_from_path(path: str) -> int | None:
    prefix = "/crm/review-cases/"
    if not path.startswith(prefix):
        return None
    remainder = path[len(prefix):].strip("/")
    if not remainder or "/" in remainder:
        return None
    return _int_or_none(remainder)


def _decision_case_id_from_path(path: str) -> int | None:
    prefix = "/crm/review-cases/"
    suffix = "/decision"
    if not path.startswith(prefix) or not path.endswith(suffix):
        return None
    raw_id = path[len(prefix):-len(suffix)].strip("/")
    return _int_or_none(raw_id)


def _int_or_none(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def _safe_int(value: str, *, default: int, maximum: int) -> int:
    parsed = _int_or_none(value)
    if parsed is None or parsed < 1:
        return default
    return min(parsed, maximum)

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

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
        if self.path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path != "/quo/webhook":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        payload = self._read_json_body()
        if payload is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Expected a JSON request body"})
            return

        api_client = _optional_api_client()
        with connect() as conn:
            result = process_webhook_event(conn, payload, api_client=api_client)

        status = HTTPStatus.ACCEPTED if result.accepted else HTTPStatus.UNPROCESSABLE_ENTITY
        self._send_json(status, result.as_dict())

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

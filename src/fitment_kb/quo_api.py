from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .config import get_required_env

Transport = Callable[[Request, int], bytes]


class QuoApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class QuoApiClient:
    api_key: str
    base_url: str = "https://api.openphone.com/v1"
    timeout_seconds: int = 20
    transport: Transport | None = None

    @classmethod
    def from_env(cls) -> "QuoApiClient":
        return cls(api_key=get_required_env("QUO_API_KEY"))

    def get_call(self, call_id: str) -> dict[str, Any]:
        return self._get_data(f"/calls/{_path_part(call_id)}")

    def get_call_transcript(self, call_id: str) -> dict[str, Any]:
        return self._get_data(f"/call-transcripts/{_path_part(call_id)}")

    def get_call_summary(self, call_id: str) -> dict[str, Any]:
        return self._get_data(f"/call-summaries/{_path_part(call_id)}")

    def _get_data(self, path: str) -> dict[str, Any]:
        payload = self._request_json(path)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise QuoApiError("Quo API response did not include an object in the data field.")
        return data

    def _request_json(self, path: str) -> dict[str, Any]:
        request = Request(
            url=f"{self.base_url}{path}",
            headers={
                "Authorization": self.api_key,
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            if self.transport:
                body = self.transport(request, self.timeout_seconds)
            else:
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    body = response.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise QuoApiError(f"Quo API returned HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise QuoApiError(f"Could not reach Quo API: {exc.reason}") from exc

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise QuoApiError("Quo API returned invalid JSON.") from exc

        if not isinstance(payload, dict):
            raise QuoApiError("Quo API response was not a JSON object.")
        return payload


def _path_part(value: str) -> str:
    return quote(value, safe="")

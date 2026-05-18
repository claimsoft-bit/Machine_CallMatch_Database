import json
import unittest

from fitment_kb.quo_api import QuoApiClient


class QuoApiClientTests(unittest.TestCase):
    def test_fetches_transcript_with_expected_url_and_auth_header(self):
        seen = {}

        def transport(request, timeout):
            seen["url"] = request.full_url
            seen["auth"] = request.headers["Authorization"]
            seen["timeout"] = timeout
            return json.dumps({"data": {"callId": "quo-call-001", "dialogue": []}}).encode("utf-8")

        client = QuoApiClient(api_key="test-key", transport=transport, timeout_seconds=7)
        data = client.get_call_transcript("quo-call-001")

        self.assertEqual(data["callId"], "quo-call-001")
        self.assertEqual(seen["url"], "https://api.openphone.com/v1/call-transcripts/quo-call-001")
        self.assertEqual(seen["auth"], "test-key")
        self.assertEqual(seen["timeout"], 7)


if __name__ == "__main__":
    unittest.main()

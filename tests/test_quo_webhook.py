import os
import tempfile
import unittest

from fitment_kb.database import connect, init_db
from fitment_kb.quo_webhook import process_webhook_event


class QuoWebhookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.previous_db_path = os.environ.get("FITMENT_DB_PATH")
        os.environ["FITMENT_DB_PATH"] = f"{self.tmp.name}/fitment.sqlite3"
        init_db()

    def tearDown(self):
        if self.previous_db_path is None:
            os.environ.pop("FITMENT_DB_PATH", None)
        else:
            os.environ["FITMENT_DB_PATH"] = self.previous_db_path
        self.tmp.cleanup()

    def test_transcript_event_stores_raw_event_and_extracts_fitment_case(self):
        payload = {
            "id": "evt-transcript-001",
            "type": "call.transcript.completed",
            "data": {
                "object": {
                    "callId": "quo-call-001",
                    "language": "en",
                    "dialogue": [
                        {"speaker": "Customer", "text": "I have a Bobcat T650 and need to know if a brush cutter will fit."},
                        {"speaker": "Rep", "text": "It should fit if it has standard skid steer quick attach and enough hydraulic flow."},
                    ],
                }
            },
        }

        with connect() as conn:
            result = process_webhook_event(conn, payload)
            duplicate = process_webhook_event(conn, payload)
            case_count = conn.execute("SELECT COUNT(*) AS count FROM fitment_cases").fetchone()["count"]
            raw_count = conn.execute("SELECT COUNT(*) AS count FROM raw_events").fetchone()["count"]

        self.assertTrue(result.accepted)
        self.assertEqual(result.event_type, "call.transcript.completed")
        self.assertIsNotNone(result.transcript_id)
        self.assertIsNotNone(result.fitment_case_id)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(case_count, 1)
        self.assertEqual(raw_count, 1)

    def test_summary_event_is_stored(self):
        payload = {
            "id": "evt-summary-001",
            "type": "call.summary.completed",
            "data": {
                "object": {
                    "callId": "quo-call-002",
                    "summary": ["Customer asked about brush cutter fitment."],
                    "nextSteps": ["Confirm hydraulic flow."],
                }
            },
        }

        with connect() as conn:
            result = process_webhook_event(conn, payload)
            summary_count = conn.execute("SELECT COUNT(*) AS count FROM call_summaries").fetchone()["count"]

        self.assertTrue(result.accepted)
        self.assertEqual(result.event_type, "call.summary.completed")
        self.assertIsNotNone(result.summary_id)
        self.assertEqual(summary_count, 1)

    def test_sparse_transcript_event_fetches_transcript_from_api(self):
        class FakeClient:
            def get_call_transcript(self, call_id):
                self.call_id = call_id
                return {
                    "callId": call_id,
                    "dialogue": [
                        {"identifier": "+15555550123", "content": "I have a Bobcat T650 and need a brush cutter."},
                        {"userId": "US123", "content": "It should fit if hydraulic flow is confirmed."},
                    ],
                }

        payload = {
            "id": "evt-transcript-sparse-001",
            "type": "call.transcript.completed",
            "data": {"object": {"callId": "quo-call-003"}},
        }

        fake_client = FakeClient()
        with connect() as conn:
            result = process_webhook_event(conn, payload, api_client=fake_client)
            transcript = conn.execute("SELECT plain_text FROM call_transcripts").fetchone()["plain_text"]

        self.assertTrue(result.accepted)
        self.assertEqual(fake_client.call_id, "quo-call-003")
        self.assertIn("Transcript fetched from Quo API.", result.messages)
        self.assertIn("Bobcat T650", transcript)

    def test_sparse_summary_event_fetches_summary_from_api(self):
        class FakeClient:
            def get_call_summary(self, call_id):
                self.call_id = call_id
                return {
                    "callId": call_id,
                    "summary": ["Customer asked about fitment."],
                    "nextSteps": ["Confirm hydraulic flow."],
                }

        payload = {
            "id": "evt-summary-sparse-001",
            "type": "call.summary.completed",
            "data": {"object": {"callId": "quo-call-004"}},
        }

        fake_client = FakeClient()
        with connect() as conn:
            result = process_webhook_event(conn, payload, api_client=fake_client)

        self.assertTrue(result.accepted)
        self.assertEqual(fake_client.call_id, "quo-call-004")
        self.assertIn("Summary fetched from Quo API.", result.messages)


if __name__ == "__main__":
    unittest.main()

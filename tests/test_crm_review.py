import os
import tempfile
import unittest

from fitment_kb.crm_review import get_review_case_payload, list_review_cases, submit_review_decision
from fitment_kb.database import connect, init_db
from fitment_kb.extractor import extract_fitment_case
from fitment_kb.repository import insert_fitment_case, insert_transcript, upsert_call


class CrmReviewTests(unittest.TestCase):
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

    def test_lists_pending_review_cases_for_crm(self):
        case_id = self._create_case()

        with connect() as conn:
            payload = list_review_cases(conn)

        self.assertEqual(payload["items"][0]["id"], case_id)
        self.assertEqual(payload["items"][0]["review_status"], "pending")
        self.assertEqual(payload["items"][0]["machine"]["model"], "T650")

    def test_approve_correct_and_promote_case_to_rule(self):
        case_id = self._create_case()
        decision = {
            "decision": "corrected",
            "reviewer": "crm-user-17",
            "review_notes": "Confirmed exact product and answer with team.",
            "crm_external_id": "CRM-Q-1001",
            "promote_to_rule": True,
            "corrections": {
                "product_sku": "SAMPLE-BRUSH-CUTTER",
                "fitment_answer": "Conditional fit. Confirm hydraulic flow and standard skid steer quick attach before selling.",
                "constraints": ["Confirm hydraulic flow", "Confirm standard skid steer quick attach"],
            },
        }

        with connect() as conn:
            result = submit_review_decision(conn, case_id, decision)
            rule_count = conn.execute("SELECT COUNT(*) AS count FROM fitment_rules").fetchone()["count"]

        self.assertEqual(result["case"]["review_status"], "corrected")
        self.assertEqual(result["case"]["product"]["sku"], "SAMPLE-BRUSH-CUTTER")
        self.assertEqual(result["case"]["crm_external_id"], "CRM-Q-1001")
        self.assertIsNotNone(result["promoted_rule_id"])
        self.assertEqual(rule_count, 1)

    def test_case_detail_includes_transcript_for_crm_context(self):
        case_id = self._create_case()

        with connect() as conn:
            detail = get_review_case_payload(conn, case_id)

        self.assertIsNotNone(detail)
        self.assertIn("Bobcat T650", detail["transcript_text"])

    def _create_case(self):
        transcript = "Customer: I have a Bobcat T650 and need to know if a brush cutter will fit. Rep: It should fit if flow is confirmed."
        case = extract_fitment_case(transcript)
        with connect() as conn:
            call_id = upsert_call(conn, "quo-review-001")
            insert_transcript(conn, call_id, "quo-review-001", transcript)
            return insert_fitment_case(conn, call_id, case)


if __name__ == "__main__":
    unittest.main()

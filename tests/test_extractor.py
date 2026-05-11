import unittest

from fitment_kb.extractor import extract_fitment_case


class ExtractorTests(unittest.TestCase):
    def test_extracts_machine_attachment_and_review_flag(self):
        transcript = """
        Customer: I have a Bobcat T650 and need to know if a brush cutter will fit.
        Rep: It should fit if it has standard skid steer quick attach and enough hydraulic flow.
        """

        case = extract_fitment_case(transcript)

        self.assertEqual(case.machine_make, "Bobcat")
        self.assertEqual(case.machine_model, "T650")
        self.assertEqual(case.attachment_or_part, "brush cutter")
        self.assertIn(case.fitment_status, {"fits", "conditional"})
        self.assertIs(case.needs_human_review, True)

    def test_avoids_definitive_answer_without_clear_statement(self):
        transcript = "Customer has a Deere 333G and mentioned a mulcher. Flow is unknown."

        case = extract_fitment_case(transcript)

        self.assertEqual(case.machine_make, "Deere")
        self.assertEqual(case.machine_model, "333G")
        self.assertEqual(case.fitment_status, "needs_more_info")
        self.assertIs(case.needs_human_review, True)


if __name__ == "__main__":
    unittest.main()

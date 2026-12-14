import unittest
from pathlib import Path

from assistant.answer import answer
from assistant.ingest import claims_from_job, claims_from_resume

FIXTURE = Path(__file__).parent / "fixtures"
RESUME = FIXTURE / "resume.txt"
JOB = FIXTURE / "job.txt"


class MeetingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claims = claims_from_resume(RESUME) + claims_from_job(JOB)

    def ask(self, question: str):
        return answer(question, mode="extractive", claims=self.claims)

    def test_resume_roles_and_bullets_stay_attached(self):
        roles = [claim for claim in self.claims if claim.kind == "role"]
        self.assertEqual([claim.employer for claim in roles], ["Acme Robotics", "Northwind"])
        acme = next(claim for claim in self.claims if claim.quote.startswith("Built Python"))
        self.assertEqual(acme.employer, "Acme Robotics")
        self.assertEqual(acme.parent_id, "r1")

    def test_experience_question_does_not_quote_the_posting_as_work(self):
        result = self.ask("What did you build at Acme?")
        self.assertIn("Python billing", result.answer)
        self.assertNotIn("Kubernetes", result.answer)
        self.assertNotIn("Job description:", result.answer)

    def test_posting_question_is_labeled_and_is_not_experience(self):
        result = self.ask("What does the job description require?")
        self.assertFalse(result.refused)
        self.assertIn("Job description:", result.answer)
        self.assertIn("Kubernetes", result.answer)
        self.assertNotIn("Built Python", result.answer)
        self.assertIn("not the candidate's experience", result.answer)

    def test_fit_question_shows_both_and_keeps_them_apart(self):
        result = self.ask("Do I meet the Python requirement?")
        self.assertIn("Built Python", result.answer)
        self.assertIn("Job description:", result.answer)
        self.assertIn("not the candidate's experience", result.answer)

    def test_unknown_employer_refuses_and_known_employer_does_not(self):
        google = self.ask("Did you work at Google?")
        self.assertTrue(google.refused)
        self.assertEqual(google.claim_ids, [])
        acme = self.ask("Did you work at Acme?")
        self.assertFalse(acme.refused)
        self.assertIn("Acme Robotics", acme.answer)

    def test_education_is_not_an_acme_bullet(self):
        degree = next(claim for claim in self.claims if "Mathematics" in claim.quote)
        self.assertIsNone(degree.employer)
        self.assertEqual(degree.kind, "fact")


if __name__ == "__main__":
    unittest.main()
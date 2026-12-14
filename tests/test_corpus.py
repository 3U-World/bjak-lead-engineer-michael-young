import re
import unittest
from pathlib import Path

from assistant.config import ENV_NAMES
from assistant.load import SOURCES, load_claims
from assistant.notes import NOTE_TRIGGERS

ROOT = Path(__file__).resolve().parents[1]


class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.claims = load_claims()
        self.by_id = {claim.id: claim for claim in self.claims}

    def test_ids_unique_and_parents_resolve(self):
        self.assertGreaterEqual(len(self.claims), 40)
        for claim in self.claims:
            if claim.parent_id:
                parent = self.by_id[claim.parent_id]
                self.assertEqual(parent.kind, "role")
                self.assertEqual(parent.employer, claim.employer)

    def test_every_curator_note_has_one_trigger(self):
        note_ids = [claim.id for claim in self.claims if claim.kind in {"conflict", "gap"}]
        trigger_ids = [note_id for note_id, _pattern in NOTE_TRIGGERS]
        self.assertEqual(sorted(note_ids), sorted(trigger_ids))
        self.assertEqual(len(trigger_ids), len(set(trigger_ids)))

    def test_quotes_occur_in_their_files(self):
        for claim in self.claims:
            text = re.sub(r"\s+", " ", (ROOT / claim.source_file).read_text(encoding="utf-8"))
            self.assertIn(claim.quote, text, claim.id)

    def test_contact_details_and_unrelated_job_spec_are_absent(self):
        files = "\n".join(path.read_text(encoding="utf-8") for path in SOURCES.glob("*.md"))
        quotes = "\n".join(claim.quote for claim in self.claims)
        self.assertIsNone(re.search(r"@|\+\d|92618", files))
        self.assertNotIn("Doit", quotes)
        self.assertIn("improving frontend responsiveness by 38%", quotes)

    def test_env_example_names_every_variable(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for name in ENV_NAMES:
            self.assertIn(name + "=", example)

    def test_staff_title_is_not_an_employment_entry(self):
        roles = [claim.quote for claim in self.claims if claim.kind == "role"]
        self.assertTrue(any("Staff Software Engineer" in claim.quote for claim in self.claims))
        self.assertFalse(any(quote.startswith("Staff ") for quote in roles))


if __name__ == "__main__":
    unittest.main()

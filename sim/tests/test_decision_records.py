"""Each decision record has its own number, and every link names the right one.

Run from the repo root:  python3 -m unittest discover -s sim/tests
Two branches can each add a record with the same number under different
filenames. Git merges that without a conflict.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RECORDS = sorted((REPO / "spec/decision-records").glob("[0-9]*.md"))
DOCS = [REPO / "README.md"] + [
    path for top in ("design", "layout", "sim", "spec") for path in (REPO / top).rglob("*.md")]
LINK = re.compile(r"\[DR-(\d{4})\]\(([^)#\s]*decision-records/|)(\d{4})-([^)#\s]+\.md)")


class DecisionRecordTest(unittest.TestCase):
    def test_numbers_are_unique(self):
        numbers = [path.name[:4] for path in RECORDS]
        self.assertTrue(numbers)
        self.assertEqual(sorted(set(numbers)), numbers)

    def test_title_carries_the_file_number(self):
        for path in RECORDS:
            with self.subTest(record=path.name):
                title = path.read_text().splitlines()[0]
                self.assertRegex(title, rf"^# (DR-)?{path.name[:4]}\b")

    def test_links_name_the_record_they_open(self):
        checked = 0
        for doc in DOCS:
            for label, folder, number, rest in LINK.findall(doc.read_text()):
                with self.subTest(doc=str(doc.relative_to(REPO)), label=label):
                    self.assertEqual(label, number)
                    self.assertTrue((doc.parent / f"{folder}{number}-{rest}").is_file())
                    checked += 1
        self.assertTrue(checked)


if __name__ == "__main__":
    unittest.main()

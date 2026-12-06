"""Regression checks for student archives exported by older Labtainers VMs."""

import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from check_submission import evidence_reader


class EvidenceArchiveTests(unittest.TestCase):
    def read_fixture(self, files):
        inner = io.BytesIO()
        with ZipFile(inner, "w") as archive:
            for path, text in files:
                archive.writestr(path, text)
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "submission.lab"
            with ZipFile(path, "w") as archive:
                archive.writestr(
                    "test=ai-backdoor-01.ai-backdoor-01.student.zip", inner.getvalue()
                )
            return evidence_reader(path)("graph.txt")

    def test_ignores_other_users_copy(self):
        result = self.read_fixture([
            ("ai-backdoor/evidence/graph.txt", "primary"),
            ("other_users/analyst/ai-backdoor/evidence/graph.txt", "other"),
        ])
        self.assertEqual(result, "primary")

    def test_accepts_legacy_home_path(self):
        result = self.read_fixture([
            ("home/analyst/ai-backdoor/evidence/graph.txt", "legacy"),
        ])
        self.assertEqual(result, "legacy")

    def test_other_users_copy_cannot_replace_missing_primary(self):
        with self.assertRaises(ValueError):
            self.read_fixture([
                ("other_users/analyst/ai-backdoor/evidence/graph.txt", "other"),
            ])

    def test_rejects_two_primary_paths(self):
        with self.assertRaises(ValueError):
            self.read_fixture([
                ("ai-backdoor/evidence/graph.txt", "primary"),
                ("./ai-backdoor/evidence/graph.txt", "duplicate"),
            ])


if __name__ == "__main__":
    unittest.main()

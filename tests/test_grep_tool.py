import os
import tempfile
import unittest
from unittest.mock import patch

from core import projects
from tools import grep


class GrepToolTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        projects.set_active(self.temp_dir.name)
        self.rg_patcher = patch.object(grep, "_find_rg", return_value=None)
        self.rg_patcher.start()

    def tearDown(self):
        self.rg_patcher.stop()
        projects.set_active(None)
        self.temp_dir.cleanup()

    def _write(self, relative_path, content, binary=False):
        path = os.path.join(self.temp_dir.name, relative_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if binary:
            with open(path, "wb") as target:
                target.write(content)
        else:
            with open(path, "w", encoding="utf-8") as target:
                target.write(content)

    def test_python_fallback_supports_glob_context_and_count(self):
        self._write("src/alpha.py", "before\nBeta\nbeta again\nafter\n")
        self._write("src/other.txt", "Beta\n")
        self._write("node_modules/vendor.py", "Beta\n")
        self._write("src/binary.py", b"\x00Beta\n", binary=True)

        content = grep.execute({
            "pattern": "beta",
            "path": "src",
            "glob": "*.py",
            "case_insensitive": True,
            "context_lines": 1,
        })
        self.assertTrue(content["success"])
        self.assertIn("src/alpha.py:2:Beta", content["message"])
        self.assertIn("src/alpha.py:3:beta again", content["message"])
        self.assertIn("src/alpha.py-1-before", content["message"])
        self.assertIn("src/alpha.py-4-after", content["message"])
        self.assertNotIn("vendor.py", content["message"])
        skipped_directory = grep.execute({"pattern": "Beta", "path": "node_modules"})
        self.assertEqual(skipped_directory["message"], "No matches found.")

        counts = grep.execute({
            "pattern": "beta",
            "glob": "*.py",
            "case_insensitive": True,
            "output_mode": "count",
        })
        self.assertEqual(counts["message"], "src/alpha.py:2")

    def test_rejects_escape_and_invalid_regex(self):
        outside = grep.execute({"pattern": "x", "path": "..\\outside"})
        self.assertFalse(outside["success"])
        self.assertIn("outside the project", outside["message"])

        invalid = grep.execute({"pattern": "["})
        self.assertFalse(invalid["success"])
        self.assertIn("Invalid regex", invalid["message"])

    def test_truncates_long_output_and_reports_it(self):
        self._write("large.txt", "x" * 9000)
        result = grep.execute({"pattern": "x"})
        self.assertTrue(result["success"])
        self.assertLessEqual(len(result["message"]), 8000)
        self.assertIn("output truncated", result["message"])


if __name__ == "__main__":
    unittest.main()

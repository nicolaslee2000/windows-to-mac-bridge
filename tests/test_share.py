from pathlib import Path
import subprocess
import unittest

from tools.check_share import check_blob, check_path, selection


class ShareTests(unittest.TestCase):
    def test_only_literal_opt_in(self):
        self.assertEqual(selection("!/apps/demo-app/\n!/apps/*/\n!/apps/bad_2/\n"), {"demo-app"})

    def test_reject_generated_and_private_even_when_forced(self):
        for name in ("apps/extra/README.md", "local/task.md", "notes.md", "apps/demo/logs/data.json",
                     "docs/Installer.app/entry.py", "docs/out.local.json", "apps/demo/customer.ame",
                     "apps/demo/Models/sample.py", "apps/demo/subfolder/file.zip", "tools/out.csv"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_path(name, {"demo"})
        check_path("apps/demo/recipe.json", {"demo"})

    def test_detect_sensitive_text(self):
        for text in ("/Users/" + "someone/file", "192." + "168.3.8", "ghp_" + "Z" * 27,
                     "12345@" + "licenses.corp", "abc\0"):
            with self.assertRaises(ValueError):
                check_blob(text.encode())
        check_blob(b"27000@lic.example")

    def test_ignore_unselected_files(self):
        root = Path(__file__).resolve().parents[1]
        if not (root / ".git").exists():
            self.skipTest("Git checkout required")
        for path in ("apps/not-selected/recipe.json", "apps/amesim/outputs/result.json",
                     "build/helper.py", "dist/setup.dmg", "local/plans.md", "scratch.txt"):
            code = subprocess.run(["git", "check-ignore", "--no-index", "-q", "--", path], cwd=root).returncode
            self.assertEqual(code, 0, path)

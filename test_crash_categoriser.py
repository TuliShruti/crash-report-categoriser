import tempfile
import unittest
from pathlib import Path

from crash_categoriser import Categoriser, parse_reports


def report(rid, day, user="u1", method="MoodChart.drawAverage", line=102):
    user_field = f"user: {user}\n" if user else ""
    return (f"=== report {rid} ===\ntime: 2026-11-{day:02d}T09:23:00Z\n"
            "release: 4.1.0\ndevice: Pixel 8 (Android 15)\n" + user_field +
            "crashed: yes\n\njava.lang.IllegalArgumentException: Cannot round NaN value.\n"
            f"    at com.driftwood.journal.insights.{method}(MoodChart.kt:{line})\n"
            "    at android.os.Looper.loop(Looper.java:289)\n")


class CategoriserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.app = Categoriser(self.state)

    def tearDown(self):
        self.tmp.cleanup()

    def process(self, name, text):
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return self.app.process(path)

    def test_status_lifecycle_and_persistence(self):
        self.process("week1", report("r1", 2))
        iid = next(iter(self.app.state["issues"]))
        self.assertEqual(self.app.state["issues"][iid]["status"], "new")
        self.process("week2", report("r2", 9, line=288))
        self.assertEqual(self.app.state["issues"][iid]["status"], "ongoing")
        self.process("week3", "")
        self.assertEqual(self.app.state["issues"][iid]["status"], "quiet")
        self.process("week4", report("r4", 23))
        self.assertEqual(self.app.state["issues"][iid]["status"], "back")
        restored = Categoriser(self.state)
        self.assertEqual(restored.state["issues"][iid]["status"], "back")
        self.assertEqual(len(restored.state["issues"][iid]["reports"]), 3)

    def test_duplicate_and_invalid_summary(self):
        valid = report("r1", 2)
        summary = self.process("week", valid + valid + "=== report bad ===\ntime: invalid\n")
        self.assertEqual(summary, {"added": 1, "duplicates": 1, "invalid": 1})

    def test_missing_user_is_not_counted(self):
        self.process("week", report("r1", 2, user=""))
        issue = next(iter(self.app.state["issues"].values()))
        self.assertEqual(len(issue["reports"]), 1)
        self.assertEqual(issue["users"], [])

    def test_wrapped_cause_matches_and_different_exception_splits(self):
        direct = report("direct", 2).replace(
            "java.lang.IllegalArgumentException: Cannot round NaN value.",
            "java.net.SocketTimeoutException: timeout",
        )
        wrapped = report("wrapped", 3).replace(
            "java.lang.IllegalArgumentException: Cannot round NaN value.",
            "java.util.concurrent.ExecutionException: request failed\nCaused by: java.net.SocketTimeoutException: timeout",
        )
        self.process("week1", direct + wrapped)
        self.assertEqual(len(self.app.state["issues"]), 1)
        other = report("other", 4).replace(
            "java.lang.IllegalArgumentException: Cannot round NaN value.",
            "java.lang.IllegalStateException: different failure",
        )
        self.process("week2", other)
        self.assertEqual(len(self.app.state["issues"]), 2)

    def test_empty_or_headerless_input(self):
        self.assertEqual(list(parse_reports("noise only")), [])
        self.assertEqual(self.process("empty", ""), {"added": 0, "duplicates": 0, "invalid": 0})


if __name__ == "__main__":
    unittest.main()

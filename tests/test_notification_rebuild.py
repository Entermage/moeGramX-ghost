"""A rebuild of one chat's notifications must not clear the rest of the shade.

The production methods run on the JVM against a double of Android's rule that
cancelling a group summary removes the whole group.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
STYLE = ROOT / "app/src/main/java/org/thunderdog/challegram/telegram/TdlibNotificationStyle.java"


def run(style):
    methods = "\n".join(block(style, signature) for signature in (
        "public final void rebuildNotificationsSilently (", "protected final void hideExtraSummaryNotifications ("))
    with tempfile.TemporaryDirectory(prefix="notification-rebuild-") as tmp:
        java = Path(tmp) / "NotificationRebuildHarness.java"
        java.write_text((ROOT / "tests/NotificationRebuildHarness.java").read_text().replace("/* STYLE_METHODS */", methods))
        subprocess.run(["javac", "-d", tmp, str(java)], check=True)
        return subprocess.run(["java", "-ea", "-cp", tmp, "NotificationRebuildHarness"], text=True, capture_output=True)


class NotificationRebuildTest(unittest.TestCase):
    def test_partial_rebuild_keeps_other_notifications(self):
        result = run(STYLE)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_partial_rebuild_that_hides_other_summaries(self):
        text = STYLE.read_text()
        guard = "if (scope == null && specificChatId == 0 && specificGroupId == 0) {"
        self.assertEqual(text.count(guard), 1)
        with tempfile.TemporaryDirectory(prefix="notification-rebuild-old-") as tmp:
            previous = Path(tmp) / STYLE.name
            previous.write_text(text.replace(guard, "if (true) {"))
            result = run(previous)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("a settings change of a chat without notifications keeps the others", result.stderr)


if __name__ == "__main__":
    unittest.main()

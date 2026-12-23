"""Run TDLib's production scheduled message synchronization with doubles for the server and storage.

A list requested right before a message was scheduled may come without it, but after the message was sent.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
TD_SOURCE = ROOT / 'tdlib/source/td'
MANAGER = 'td/telegram/MessagesManager.cpp'
GUARD = re.compile(r'\n  if \(table_remove_if\(old_server_message_ids,.*?\n  \}\n', re.S)


class ScheduledMessagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # CI runs this before it patches the TDLib checkout, so the patch is applied to a copy.
        patch = ROOT / 'patches/tdlib-ghost-mode.patch'
        with tempfile.TemporaryDirectory(prefix='scheduled-patched-') as tmp:
            for name in re.findall(r'^--- a/(.+)$', patch.read_text(), re.M):
                target = Path(tmp) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(subprocess.check_output(['git', '-C', str(TD_SOURCE), 'show', 'HEAD:' + name]))
            subprocess.run(['git', 'apply', str(patch)], cwd=tmp, check=True)
            cls.methods = '\n\n'.join(block(Path(tmp) / MANAGER, signature) for signature in (
                'void MessagesManager::on_get_scheduled_server_messages(',
                'void MessagesManager::load_dialog_scheduled_messages(',
            ))

    def run_harness(self, methods):
        harness = (ROOT / 'tests/scheduled_messages_harness.cpp').read_text()
        self.assertEqual(harness.count('/* PRODUCTION_METHODS */'), 1)
        with tempfile.TemporaryDirectory(prefix='scheduled-messages-') as tmp:
            source, executable = Path(tmp) / 'scheduled.cpp', Path(tmp) / 'scheduled'
            source.write_text(harness.replace('/* PRODUCTION_METHODS */', methods))
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Wno-unused-parameter',
                            '-Wno-unused-lambda-capture', '-fsanitize=address,undefined', '-g',
                            '-o', str(executable), str(source)], check=True)
            return subprocess.run([str(executable)], capture_output=True, text=True)

    def test_late_answer_keeps_just_scheduled_message(self):
        result = self.run_harness(self.methods)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_without_guard_message_is_lost(self):
        methods, count = GUARD.subn('\n', self.methods)
        self.assertEqual(count, 1)
        result = self.run_harness(methods)
        self.assertEqual(result.returncode, 1)
        self.assertIn('just scheduled message lost', result.stderr)


if __name__ == '__main__':
    unittest.main()

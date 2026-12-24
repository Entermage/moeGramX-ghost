"""Run TDLib's production writer of the file database with doubles for the actor, the clock and the storage.

Changes are written together and unchanged records are left out; the table must end up as with single writes.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
TD_SOURCE = ROOT / 'tdlib/source/td'
FILE_DB = 'td/telegram/files/FileDb.cpp'


class FileDbWritesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # CI runs this before it patches the TDLib checkout, so the patch is applied to a copy.
        patch = ROOT / 'patches/tdlib-ghost-mode.patch'
        with tempfile.TemporaryDirectory(prefix='file-db-patched-') as tmp:
            target = Path(tmp) / FILE_DB
            target.parent.mkdir(parents=True)
            target.write_bytes(subprocess.check_output(['git', '-C', str(TD_SOURCE), 'show', 'HEAD:' + FILE_DB]))
            subprocess.run(['git', 'apply', '--include=' + FILE_DB, str(patch)], cwd=tmp, check=True)
            cls.patch = patch.read_text()
            cls.source = target.read_text()
            cls.writer = block(target, 'class FileDbActor final : public Actor')

    def run_harness(self, writer):
        harness = (ROOT / 'tests/file_db_harness.cpp').read_text()
        self.assertEqual(harness.count('/* PRODUCTION_CLASS */'), 1)
        with tempfile.TemporaryDirectory(prefix='file-db-') as tmp:
            source, executable = Path(tmp) / 'file_db.cpp', Path(tmp) / 'file_db'
            source.write_text(harness.replace('/* PRODUCTION_CLASS */', writer))
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-fsanitize=address,undefined', '-g',
                            '-o', str(executable), str(source)], check=True)
            return subprocess.run([str(executable)], capture_output=True, text=True)

    def assert_fails(self, pattern, replacement, message):
        writer, count = re.subn(pattern, replacement, self.writer, count=1, flags=re.S)
        self.assertEqual(count, 1)
        result = self.run_harness(writer)
        self.assertEqual(result.returncode, 1)
        self.assertIn(message, result.stderr)

    def test_writes_together_and_like_single_writes(self):
        result = self.run_harness(self.writer)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_without_flush_on_close(self):
        self.assert_fails(r'(void close\(Promise<> promise\) \{\s*)flush\(\);', r'\1', 'changes lost on close')

    def test_negative_without_check_for_changes(self):
        self.assert_fails(r'\n +table_remove_if\(pending_changes_,.*?\}\);', '', 'unchanged records must not be written')

    def test_writer_is_the_only_one(self):
        # The check for changes reads outside of the transaction, so nothing else may write to the table
        self.assertEqual(len(re.findall(r'\.(?:set|erase|erase_batch|erase_by_prefix|set_all)\(', self.source)), 2)
        table = r'file_db(_|_shared\(\))->pmc\(\)'
        users = subprocess.run(['git', '-C', str(TD_SOURCE), 'grep', '-n', '-E', table, 'HEAD', '--', 'td'],
                               capture_output=True, text=True, check=True).stdout.splitlines()
        users += [line for line in self.patch.splitlines() if re.match(r'\+.*' + table, line)]
        self.assertEqual(len(users), 2)
        for line in users:
            self.assertIn('->pmc().get_by_range(', line)


if __name__ == '__main__':
    unittest.main()

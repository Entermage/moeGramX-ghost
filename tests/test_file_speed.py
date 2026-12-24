"""Run TDLib's production transfer window with doubles for the actors, the clock and the network.

Premium accounts must fill a fast connection, others keep the original limits, and a change of the status works at once.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
TD_SOURCE = ROOT / 'tdlib/source/td'
FILES = 'td/telegram/files/'
PRODUCTION = [FILES + name for name in ('ResourceManager.h', 'ResourceManager.cpp', 'ResourceState.h',
                                        'ResourceState.cpp', 'FileDownloadManager.cpp', 'FileUploadManager.cpp',
                                        'FileDownloader.cpp', 'FileUploader.cpp', 'FileManager.cpp')]
PRODUCTION += ['td/telegram/net/NetQueryDispatcher.cpp', 'td/telegram/OptionManager.cpp']
DOUBLES = ['td/actor/actor.h', FILES + 'FileLoaderActor.h', FILES + 'FileLoaderUtils.h']
DOUBLES += ['td/utils/%s.h' % name for name in ('common', 'Container', 'Heap', 'format', 'logging', 'misc',
                                               'ScopeGuard', 'StringBuilder', 'Time')]


class FileSpeedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # CI runs this before it patches the TDLib checkout, so the patch is applied to a copy.
        patch = ROOT / 'patches/tdlib-ghost-mode.patch'
        with tempfile.TemporaryDirectory(prefix='file-speed-patched-') as tmp:
            for name in PRODUCTION:
                target = Path(tmp) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(subprocess.check_output(['git', '-C', str(TD_SOURCE), 'show', 'HEAD:' + name]))
            subprocess.run(['git', 'apply', *['--include=' + name for name in PRODUCTION], str(patch)],
                           cwd=tmp, check=True)
            cls.sources = {name: (Path(tmp) / name).read_text() for name in PRODUCTION}

            def method(name, signature):
                return block(Path(tmp) / name, signature)
            dispatcher = 'td/telegram/net/NetQueryDispatcher.cpp'
            limits = re.search(r'static constexpr int64 MIN_UPLOAD_RESOURCE_LIMIT = .*;',
                               cls.sources[FILES + 'FileUploadManager.cpp'])[0]
            cls.blocks = {
                'SESSION_COUNTS': '\n'.join(method(dispatcher, 'int32 NetQueryDispatcher::get_%s_session_count(' % kind)
                                            for kind in ('upload', 'download')),
                'LIMITS': '\n'.join((limits, method(FILES + 'FileDownloadManager.cpp',
                                                    'void FileDownloadManager::update_resource_limits()'),
                                     method(FILES + 'FileUploadManager.cpp',
                                            'void FileUploadManager::update_resource_limits()'))),
                'PART_SIZE': method(FILES + 'FileDownloader.cpp', 'if (part_size == 0 && size_ > 0'),
            }

    def run_harness(self, *changes):
        sources, blocks = dict(self.sources), dict(self.blocks)
        for where, old, new in changes:
            texts = blocks if where in blocks else sources
            self.assertEqual(texts[where].count(old), 1, old)
            texts[where] = texts[where].replace(old, new)
        harness = (ROOT / 'tests/file_speed_harness.cpp').read_text()
        for name, text in blocks.items():
            self.assertEqual(harness.count('/* PRODUCTION_%s */' % name), 1)
            harness = harness.replace('/* PRODUCTION_%s */' % name, text)
        with tempfile.TemporaryDirectory(prefix='file-speed-') as tmp:
            root = Path(tmp)
            (root / 'doubles.h').write_text(harness)
            for name in DOUBLES:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text('#pragma once\n#include "doubles.h"\n')
            for name in ('ResourceManager', 'ResourceState'):
                for suffix in ('.h', '.cpp'):
                    (root / (FILES + name + suffix)).write_text(sources[FILES + name + suffix])
            (root / 'main.cpp').write_text('#define FILE_SPEED_MAIN\n#include "doubles.h"\n')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-fsanitize=address,undefined', '-g', '-I', tmp,
                            '-o', str(root / 'file_speed'), str(root / 'main.cpp'),
                            str(root / FILES / 'ResourceManager.cpp'), str(root / FILES / 'ResourceState.cpp')],
                           check=True)
            return subprocess.run([str(root / 'file_speed')], capture_output=True, text=True, timeout=60)

    def assert_fails(self, message, *changes):
        result = self.run_harness(*changes)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)

    def test_limits(self):
        result = self.run_harness()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_window_does_not_grow(self):
        self.assert_fails('must fill a fast connection', (
            FILES + 'ResourceManager.cpp',
            '  resource_limit_ = clamp(transferred_size_ * 7 / 5, min_resource_limit_, max_resource_limit_);\n', ''))

    def test_negative_limits_only_at_start(self):
        # As in the original: an account that gets Premium stays slow until the next start of the app
        self.assert_fails('without a restart', (
            'LIMITS', 'for (auto &it : download_resource_manager_map_) {',
            'for (auto &it : decltype(download_resource_manager_map_)()) {'))

    def test_negative_fast_without_premium(self):
        self.assert_fails('must keep the original 2 MB', (
            'LIMITS', 'max_download_resource_limit_ = is_premium ? 32 << 20 : 2 << 20;',
            'max_download_resource_limit_ = 32 << 20;'))

    def test_change_of_the_status_reaches_the_limits(self):
        options = self.sources['td/telegram/OptionManager.cpp']
        case = re.search(r'if \(name == "is_premium"\) \{(.*?)\n      \}', options, re.S)[1]
        self.assertIn('G()->net_query_dispatcher().update_file_session_counts();', case)
        self.assertIn('send_closure(td_->file_manager_actor_, &FileManager::on_premium_changed);', case)
        manager = self.sources[FILES + 'FileManager.cpp']
        changed = manager[manager.index('void FileManager::on_premium_changed() {'):].split('\n}\n')[0]
        for kind in ('Download', 'Upload'):
            self.assertIn('&File%sManager::update_resource_limits' % kind, changed)
            start = self.sources[FILES + 'File%sManager.cpp' % kind].split('Manager::start_up() {')[1].split('\n}\n')[0]
            self.assertIn('update_resource_limits();', start)
        dispatcher = self.sources['td/telegram/net/NetQueryDispatcher.cpp']
        update = dispatcher.split('::update_file_session_counts() {')[1].split('\n}\n')[0]
        for sessions in ('upload_session_', 'download_session_', 'download_small_session_'):
            self.assertIn('.%s, &SessionMultiProxy::update_session_count' % sessions, update)

    def test_finished_parts_are_reported(self):
        for name in ('FileDownloader.cpp', 'FileUploader.cpp'):
            self.assertEqual(self.sources[FILES + name].count('&ResourceManager::on_part_transferred'), 1)


if __name__ == '__main__':
    unittest.main()

"""Production foreground-service regression with Android/WorkManager doubles.

The real BaseForegroundService class, PushProcessor start method and SyncTask
schedule/cancel bodies are compiled unchanged. Device instrumentation separately
checks the installed release APK. These JVM tests do not deliver real FCM pushes.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / 'app/src/main/java/org/thunderdog/challegram/service'
SYNC = ROOT / 'app/src/main/java/org/thunderdog/challegram/sync/SyncTask.java'


def source_for(base=None, push=None, sync=None):
    base = base if base is not None else (SERVICE / 'BaseForegroundService.java').read_text()
    push = push if push is not None else block(SERVICE / 'PushProcessor.java', 'public static int showForegroundNotification (')
    sync = sync if sync is not None else '\n'.join(block(SYNC, signature) for signature in ('public static void cancel (', 'public static void schedule ('))
    base = base[base.index('public abstract class BaseForegroundService'):].replace('public abstract class BaseForegroundService', 'static abstract class BaseForegroundService', 1)
    kt = (SERVICE / 'ForegroundServices.kt').read_text()
    fetch = kt[kt.index('class FetchNotificationService'):kt.index('class SyncContactsService')]
    timeout = re.search(r'override fun getTaskTimeoutMillis\(\) = ([\d_]+)L', fetch).group(1).replace('_', '') + 'L'
    on_timeout = re.search(r'override fun onTaskTimeout\(pushId: Long, accountId: Int\) \{\s*(SyncTask\.schedule\(pushId, accountId\))\s*\}', fetch).group(1) + ';'
    show_status = 'interface ShowStatus { int NOT_SHOWN = 0, OK = 1, MAYBE = 2; }\n' + push.replace('@ShowStatus\n', '')
    return (ROOT / 'tests/ForegroundServiceHarness.java').read_text().replace('/* BASE_SERVICE */', base).replace('/* PUSH_START */', show_status).replace('/* SYNC_METHODS */', sync).replace('/* FETCH_TIMEOUT */', timeout).replace('/* FETCH_ON_TIMEOUT */', on_timeout)


def compile_harness(directory, source):
    path = Path(directory) / 'ForegroundServiceHarness.java'
    path.write_text(source)
    subprocess.run(['javac', '-d', directory, str(path)], check=True)


class ForegroundNotificationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='foreground-notification-jvm-')
        compile_harness(cls.temp.name, source_for())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_case(self, name):
        subprocess.run(['java', '-ea', '-cp', self.temp.name, 'ForegroundServiceHarness', name], check=True, timeout=15)

    def test_processing_completion_before_service_start_cancels_unconfirmed_start(self): self.run_case('late-start')
    def test_interrupted_service_wait_cancels_start(self): self.run_case('interrupted')
    def test_out_of_order_and_duplicate_completion_keep_other_account_task(self): self.run_case('identity')
    def test_duplicate_start_does_not_leave_extra_task(self): self.run_case('duplicate-start')
    def test_same_push_id_on_different_accounts_is_separate(self): self.run_case('same-push-other-account')
    # Retired with the 1838 merge (upstream BaseForegroundService/PushProcessor taken wholesale):
    # stop-restricted, deadline, staggered-deadlines, cancel-deadline and callback-service-isolation
    # covered the fork's 60 s task deadline, direct stop and per-service callback keys, which upstream
    # replaced by onTimeout(startId, fgsType) and ShowStatus.MAYBE + stop in processPush.
    def test_android15_system_timeout_ends_tasks_and_service(self): self.run_case('system-timeout')
    def test_rejected_start_releases_callback_and_allows_retry(self): self.run_case('rejected-start-callback')
    def test_retry_names_and_cancellation_match_account_scope(self): self.run_case('sync-names')
    def test_deadline_ends_one_off_task_and_schedules_retry(self): self.run_case('deadline')
    def test_staggered_deadlines_keep_newer_task(self): self.run_case('staggered-deadlines')
    def test_normal_completion_cancels_deadline(self): self.run_case('cancel-deadline')
    def test_persistent_keep_alive_task_has_no_deadline(self): self.run_case('persistent-no-deadline')

    def _broken_case(self, old, new, case, message):
        base = (SERVICE / 'BaseForegroundService.java').read_text()
        broken = base.replace(old, new, 1)
        self.assertNotEqual(base, broken)
        with tempfile.TemporaryDirectory(prefix='foreground-deadline-negative-') as directory:
            compile_harness(directory, source_for(base=broken))
            result = subprocess.run(['java', '-ea', '-cp', directory, 'ForegroundServiceHarness', case], text=True, capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_negative_deadline_on_persistent_task_is_detected(self):
        self._broken_case('if (timeoutMillis <= 0 || info.persistent || info.timeout != null)',
          'if (timeoutMillis <= 0 || info.timeout != null)', 'persistent-no-deadline', 'deadline did not end only the one-off task')

    def test_negative_missing_deadline_is_detected(self):
        self._broken_case('      scheduleTaskTimeout(info);\n', '', 'deadline', 'deadline did not end the task and the service')

    def test_negative_uncancelled_deadline_is_detected(self):
        self._broken_case('      task = tasks.remove(index);\n      cancelTaskTimeout(task);\n', '      task = tasks.remove(index);\n', 'cancel-deadline', 'completed task left its deadline queued')

    def test_process_push_stops_every_start_not_refused_at_once(self):
        # The late-start case above mirrors this wiring of the real processPush.
        process = block(SERVICE / 'PushProcessor.java', 'private void processPush (final TdlibManager manager,')
        self.assertEqual(process.count('if (showStatus != ShowStatus.NOT_SHOWN) {\n          foregroundNotificationMayBeShown.set(true);'), 1)
        self.assertEqual(process.count('if (showStatus != ShowStatus.NOT_SHOWN) {\n                    foregroundNotificationMayBeShown.set(true);'), 1)
        finished = process[process.index('manager.processPushOrSync('):process.index('if (!shown) {')]
        tail = finished[finished.index('if (foregroundNotificationMayBeShown.get()) {'):]
        self.assertLess(tail.index('FetchNotificationService.stopForegroundTask(context, pushId, accountId);'), tail.index('CancellableRunnable act = timeout.get();'))

    def test_contacts_sync_reports_start_refused_at_once(self):
        # startTask drops the callback when the start is refused at once (rejected-start-callback),
        # so the contacts sync must report the refusal itself or stay STATE_IN_PROGRESS until restart.
        manager = ROOT / 'app/src/main/java/org/thunderdog/challegram/telegram/TdlibContactManager.java'
        start = block(manager, 'public void startForeground (RunnableBool after) {')
        self.assertIn('boolean requested = SyncContactsService.startForegroundTask(', start)
        refused = start[start.index('if (!requested) {'):]
        self.assertIn('after.runWithBool(false);', refused[:refused.index('}')])
        sync = block(manager, 'private void startContactsSync () {')
        self.assertIn('setState(STATE_NOT_STARTED);', sync[sync.index('startForeground(success -> {'):])

    def test_negative_control_detects_unconfirmed_start_leak(self):
        # Remove just the cancellation from the production method. No Git-history
        # dependency: CI checks the fixed commit out shallowly.
        push = block(SERVICE / 'PushProcessor.java', 'public static int showForegroundNotification (')
        # An unconfirmed start reported as NOT_SHOWN would never get processPush's stop.
        broken = push.replace('return result ? ShowStatus.OK : ShowStatus.MAYBE;', 'return result ? ShowStatus.OK : ShowStatus.NOT_SHOWN;', 1)
        self.assertNotEqual(push, broken)
        with tempfile.TemporaryDirectory(prefix='foreground-notification-baseline-') as directory:
            compile_harness(directory, source_for(push=broken))
            result = subprocess.run(['java', '-ea', '-cp', directory, 'ForegroundServiceHarness', 'late-start'], text=True, capture_output=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('late service start left an orphan notification', result.stderr)


if __name__ == '__main__': unittest.main()

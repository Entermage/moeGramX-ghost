"""Run real notification cache methods on the JVM with Android/TDLib doubles.

The Group.updateGroup and Helper.updateGroup/onGroupChanged bodies are extracted
unchanged from production. Android posting and TDLib delivery are doubles; these
checks do not replace FCM, notification shade, or OEM background device tests.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "app/src/main/java/org/thunderdog/challegram/telegram"
GROUP = BASE / "TdlibNotificationGroup.java"
HELPER = BASE / "TdlibNotificationHelper.java"
NOTIFICATION = BASE / "TdlibNotification.java"
DROPPED = "private final Map<Integer, Set<Long>> droppedMessageIds = new HashMap<>();\n"


def source_for(group=GROUP, helper=HELPER):
    group_methods = "\n".join(block(group, signature) for signature in (
        "public int updateGroup (", "public TdlibNotification removeNotification (",
        "public List<TdlibNotification> notifications ()", "public int getTotalCount ()",
        "public int maxNotificationId ()", "public boolean isEmpty ()",
        "public boolean isHidden ()", "public boolean isHidden (int notificationId)",
        "private void setNotificationData (", "private void increaseHiddenNotificationId (",
        "public void markAsVisible ()", "private void restoreData ()",
        "public int countWithout (", "private int indexOfNotification (",
    ))
    helper_methods = "\n".join(block(helper, signature) for signature in (
        "public void updateGroup (", "private void onGroupChanged (",
        "private boolean dropsGroupPins (", "private boolean topicEnablesPins (", "private boolean isTopicUnknown (",
        "private static boolean isPinnedNotification (",
        "private TdApi.Notification[] withoutMutedGroupPins (", "private int dropMutedGroupPinNotifications (",
        "public void restoreState (", "private void drop (", "private int withoutDropped (",
        "private boolean isFromHiddenUser (", "private TdApi.Notification[] withoutHiddenUsers (",
        "private int dropHiddenUserNotifications (", "public void onHiddenUsersChanged (",
    )).replace("moe.kirao.mgx.topics.XgramTopicMute", "Mute")
    drop_method = block(helper, "private int dropMutedTopicNotifications (").replace(
        "moe.kirao.mgx.topics.XgramTopicMute", "Mute")
    return (ROOT / "tests/NotificationCacheHarness.java").read_text().replace(
        "/* GROUP_METHODS */", group_methods).replace(
        "/* HELPER_METHODS */", DROPPED + helper_methods).replace("/* DROP_METHOD */", drop_method).replace(
        "/* NOTIFICATION_HIDDEN_METHOD */", block(NOTIFICATION, "public boolean isHidden ()"))


def compile_harness(directory, source):
    java = Path(directory) / "NotificationCacheHarness.java"
    java.write_text(source)
    subprocess.run(["javac", "-Xlint:all", "-d", directory, str(java)], check=True)


class NotificationCacheTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="notification-cache-jvm-")
        compile_harness(cls.temp.name, source_for())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_case(self, scenario):
        subprocess.run(["java", "-ea", "-cp", self.temp.name,
                        "NotificationCacheHarness", scenario], check=True)

    def test_empty_group_clears_stale_and_current_notifications_and_global_cache(self):
        self.run_case("stale-and-current")

    def test_empty_group_without_removed_ids_clears_retained_notifications(self):
        self.run_case("no-removed-ids")

    def test_nonempty_group_keeps_retained_dismissed_messages(self):
        self.run_case("nonempty")

    def test_push_replacement_preserves_hidden_boundary(self):
        self.run_case("push-replacement")

    def test_later_new_message_cannot_restore_old_empty_group_entries(self):
        self.run_case("later-new-message")

    def test_empty_unknown_group_does_not_accept_added_notifications(self):
        self.run_case("unknown-empty")

    def test_fully_filtered_topic_update_is_silent_and_not_counted(self):
        self.run_case("filtered-all")

    def test_filtered_topic_update_keeps_dismissed_group_hidden(self):
        self.run_case("filtered-hidden")

    def test_partially_filtered_update_alerts_for_real_message(self):
        self.run_case("filtered-partial")

    def test_pure_deletion_is_unchanged(self):
        self.run_case("pure-deletion")

    def test_muted_group_drops_pins_but_keeps_mentions(self):
        self.run_case("muted-group-pins")

    def test_restored_pins_of_a_muted_group_do_not_come_back(self):
        self.run_case("restored-pins")

    def test_negative_unfiltered_restore_shows_old_pins_again(self):
        self.filter_negative("withoutMutedGroupPins(rawGroup.chatId, rawGroup.id, rawGroup.notifications, true);",
                             "rawGroup.notifications;", "restored-pins", "restored pins of a muted group are dropped")

    def test_negative_restore_that_ignores_unloaded_topics_drops_their_pins(self):
        self.filter_negative(" && !(restored && isTopicUnknown(notification))", "", "restored-pins",
                             "a restored pin of a topic that is not loaded yet stays")

    def test_unmuted_exception_and_private_chats_keep_pins(self):
        self.run_case("unmuted-group-pins")

    def test_negative_without_group_pin_filter_pins_still_alert(self):
        self.filter_negative("&& !tdlib.chatNotificationsEnabled(chat);", "&& false;",
                             "muted-group-pins", "pins in a muted group are dropped")

    def test_negative_dropping_every_notification_silences_mentions(self):
        self.filter_negative("if (isPinnedNotification(notification) && !topicEnablesPins(notification) && !(restored && isTopicUnknown(notification))) {", "if (true) {",
                             "muted-group-pins", "pins in a muted group are dropped")

    def test_negative_ignoring_group_exceptions_drops_their_pins(self):
        self.filter_negative("&& !tdlib.chatNotificationsEnabled(chat);",
                             "&& (tdlib.scopeMuteFor > 0 || !tdlib.chatNotificationsEnabled(chat));",
                             "unmuted-group-pins", "explicitly unmuted group keeps pin notifications")

    def test_chat_or_topic_pin_setting_keeps_pins_in_muted_group(self):
        self.run_case("own-pin-settings")

    def test_negative_ignoring_chat_pin_setting_drops_its_pins(self):
        self.filter_negative("chat.notificationSettings.useDefaultDisablePinnedMessageNotifications &&", "",
                             "own-pin-settings", "a pin setting set on the muted group keeps its pins")

    def test_negative_ignoring_topic_pin_setting_drops_its_pins(self):
        self.filter_negative(" && !topicEnablesPins(notification)", "",
                             "own-pin-settings", "a topic that enables pins keeps them; other pins drop")

    def test_mentions_group_reaches_the_mention_decision(self):
        self.run_case("mentions-group")

    def filter_negative(self, old, new, scenario, message):
        with tempfile.TemporaryDirectory(prefix="notification-filter-baseline-") as tmp:
            previous = Path(tmp) / HELPER.name
            text = HELPER.read_text()
            self.assertEqual(text.count(old), 1, old)
            previous.write_text(text.replace(old, new, 1))
            compile_harness(tmp, source_for(helper=previous))
            result = subprocess.run(["java", "-ea", "-cp", tmp, "NotificationCacheHarness", scenario],
                                    text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_negative_filter_without_silence_rings_and_reshows(self):
        self.filter_negative(
            "boolean isSilent = update.notificationSoundId == 0 || (droppedCount > 0 && update.addedNotifications.length == 0);",
            "boolean isSilent = update.notificationSoundId == 0;", "filtered-hidden",
            "deletion plus filtered message keeps a dismissed group hidden")

    def test_negative_filter_without_count_adjustment(self):
        self.filter_negative("update.totalCount = withoutDropped(update.notificationGroupId, update.chatId, update.totalCount, shownCount);", "",
                             "filtered-partial", "count excludes only the filtered notification")

    def test_negative_dropped_messages_leave_the_count_only_once(self):
        # As before: subtracted from the update that brought them, back again with TDLib's next total.
        self.filter_negative("update.totalCount = withoutDropped(update.notificationGroupId, update.chatId, update.totalCount, shownCount);",
                             "update.totalCount = Math.max(0, update.totalCount - droppedCount);",
                             "filtered-all", "unread messages without a notification show nothing again")

    def test_hidden_user_never_notifies(self):
        self.run_case("hidden-user")

    def test_hidden_user_stays_away_after_a_restart(self):
        self.run_case("hidden-user-restored")

    def test_hiding_a_user_removes_what_is_shown(self):
        self.run_case("hidden-later")

    def test_negative_without_hidden_user_filter_pushes_alert(self):
        self.filter_negative("dropHiddenUserNotifications(update) + ", "", "hidden-user",
                             "a push from a hidden user shows nothing")

    def test_negative_restore_without_hidden_user_filter(self):
        self.filter_negative("rawGroup.notifications = withoutHiddenUsers(rawGroup.id, rawGroup.notifications);", "",
                             "hidden-user-restored", "stored notifications of a hidden user don't come back")

    def test_negative_read_messages_left_out_of_the_count(self):
        self.filter_negative("if (iterator.next() <= chat.lastReadInboxMessageId) iterator.remove();", "iterator.next();",
                             "hidden-user", "nothing is remembered about read messages")

    def test_negative_previous_filter_rings_for_filtered_burst(self):
        text = HELPER.read_text()
        old = "update.totalCount = withoutDropped(update.notificationGroupId, update.chatId, update.totalCount, shownCount);"
        self.assertEqual(text.count(old), 1)
        with tempfile.TemporaryDirectory(prefix="notification-filter-previous-") as tmp:
            previous = Path(tmp) / HELPER.name
            previous.write_text(text.replace(old, "").replace(
                "boolean isSilent = update.notificationSoundId == 0 || (droppedCount > 0 && update.addedNotifications.length == 0);",
                "boolean isSilent = update.notificationSoundId == 0;"))
            compile_harness(tmp, source_for(helper=previous))
            result = subprocess.run(["java", "-ea", "-cp", tmp, "NotificationCacheHarness", "filtered-all"],
                                    text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fully filtered update must not re-show or ring", result.stderr)

    def test_negative_mentions_group_treated_as_messages(self):
        self.filter_negative("final boolean mentionGroup = update.type instanceof TdApi.NotificationGroupTypeMentions;",
                             "final boolean mentionGroup = false;", "mentions-group",
                             "the Mentions group is decided by mention settings")

    def test_stale_cache_regression_detects_missing_empty_group_cleanup(self):
        # A negative control removes only the fix from the production group.
        # Avoid HEAD/history dependencies: CI checks out the fixed commit shallowly.
        with tempfile.TemporaryDirectory(prefix="notification-cache-baseline-") as tmp:
            previous = Path(tmp) / GROUP.name
            cleanup = block(GROUP, "if (update.totalCount == 0)")
            previous.write_text(GROUP.read_text().replace(cleanup, "", 1))
            compile_harness(tmp, source_for(group=previous))
            result = subprocess.run(["java", "-ea", "-cp", tmp,
                                     "NotificationCacheHarness", "stale-and-current"],
                                    text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("authoritative empty group must clear stale 4522", result.stderr)


if __name__ == "__main__":
    unittest.main()

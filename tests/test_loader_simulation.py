"""The production MessagesLoader as a whole, on a chat of which only a part is stored and a server that asks to wait.

The other loader tests take single methods and arrange what is around them. Here the complete class runs against a small
model of the message list, TDLib and the server (loader-simulation/), so that what one step leaves behind meets the next
one: chats opened again within a wait and with what was shown last, jumps over hidden messages, users shown again, messages
deleted, and random mixtures of all that.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java"
CHAT = JAVA / "org/thunderdog/challegram/component/chat"
MODEL = Path(__file__).resolve().parent / "loader-simulation"
PACKAGE = "package org.thunderdog.challegram.component.chat; import sim.S.*; "
MANAGER_METHODS = (
    "public void loadFromStart ()", "public void refreshMessageFilter ()", "private void loadFromStart (MessageId fromId, TGMessage startMessage)",
    "private void loadFromMessage (MessageId messageId, int highlightMode, boolean force)", "public void resetByMessage (",
    "public void ensureContentHeight ()", "private void onFocus ()", "private void onBlur ()",
    "private void rememberHistoryPreview ()", "public @Nullable MessageId findHistoryPreviewAnchor ()", "public void displayHistoryPreview (", "public void replaceUnreadHistoryPreview (",
    "public void replaceHistoryPreview (", "private void completeAlbum (", "public void displayMessagesInPlace (",
    "private void updateNewMessage (", "private void showSentMessage (", "private void showNewMessage (", "void replaceSentMessage (", "public void onMessagesDeleted (final long chatId, final long[] messageIds)", "private void updateMessageSendSucceeded (", "private void updateMessageSendFailed (",
)
ADAPTER_METHODS = ("private void joinAlbums (", "public void replaceItem (", "public void insertMessage (")
ROW_METHODS = ("public final long getSmallestId ()", "public final long getBiggestId ()", "public final boolean hasUnsentMessages ()")
# Not reached here: the search in a chat, and the local scan of a topic.
STUBS = {
    "MessagesSearchManagerMiddleware": "public class MessagesSearchManagerMiddleware { void search (TdApi.SearchSecretMessages f, TdApi.MessageSender s, Client.ResultHandler h) { } void search (TdApi.SearchChatMessages f, Client.ResultHandler h) { } }",
    "LocalTopicHistory": "class LocalTopicHistory { static final int PAGE_SIZE = 100; long chatId, topicId; LocalTopicHistory (long c, long t, long f, boolean u) { } boolean track (Tdlib t) { return false; } void untrack (Tdlib t) { } long nextFromMessageId () { return 0; } boolean accept (TdApi.Message[] m, long l) { return false; } boolean publish (Tdlib t) { return false; } }",
}


def method(text, signature):
    start = text.index(signature)
    end = text.index("{", start) + 1
    depth = 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


def without(text, start, end, instead=""):
    first = text.index(start)
    return text[:first] + instead + text[text.index(end, first):]


def build(out, *changes):
    """Compiles the simulation with the production loader and list; each change is an (old, new) of one of them."""
    loader, manager, preview = ((CHAT / f"{name}.java").read_text(encoding="utf-8") for name in ("MessagesLoader", "MessagesManager", "MessageHistoryPreview"))
    adapter = (CHAT / "MessagesAdapter.java").read_text(encoding="utf-8")
    row = (JAVA / "org/thunderdog/challegram/data/TGMessage.java").read_text(encoding="utf-8")
    adapter, row = "\n".join(method(adapter, name) for name in ADAPTER_METHODS), "\n".join(method(row, name) for name in ROW_METHODS)
    for old, new in changes:
        if (loader + manager + adapter + row).count(old) != 1:
            raise AssertionError(f"{(loader + manager + adapter + row).count(old)}x: {old}")
        loader, manager, adapter, row = (text.replace(old, new) for text in (loader, manager, adapter, row))
    # The demo chat of the settings and the recent actions of a chat bring in much of the app.
    loader = without(loader, "  public void loadPreviewMessages ()", "  public void loadFromStart (MessageId startMessageId) {")
    loader = without(loader, "  private TdApi.Message newMessage (", "  private long measuredStartTime;",
                     "  private TdApi.Message[] parseChatEvents (long chatId, TdApi.ChatEvent[] events) { return new TdApi.Message[0]; }\n")
    loader = re.sub(r"^import .*\n", "", loader, flags=re.M).replace("moe.kirao.mgx.topics.", "").replace(
        "package org.thunderdog.challegram.component.chat;", "package org.thunderdog.challegram.component.chat;\nimport java.util.*; import sim.S; import sim.S.*;", 1)
    to_start = re.sub(r"if \(hasReturnMessage\(\) && !force\) \{.*?return;\s*\}", "", method(manager, "public void scrollToStart (boolean force)"), flags=re.S)
    preload = re.findall(r"(?:private|public) static final int (?:BOTTOM|TOP)_PRELOAD_COUNT = \d+;", manager)
    if len(preload) != 2:
        raise AssertionError(preload)
    config = re.findall(r"public static final boolean (?:ALLOW_MORE_CACHED_MESSAGES|NEED_MEDIA_GROUP_MERGE_REQUESTS) = (?:true|false);",
                        (JAVA / "org/thunderdog/challegram/config/Config.java").read_text(encoding="utf-8"))
    if len(config) != 2:
        raise AssertionError(config)
    forums = (JAVA / "moe/kirao/mgx/topics/XgramForums.java").read_text(encoding="utf-8")
    sources = {
        "MessagesLoader": loader,
        "MessagesManager": (MODEL / "MessagesManager.java").read_text(encoding="utf-8").replace("/*PRELOAD*/", " ".join(preload)).replace(
            "/*METHODS*/", ("\n".join(method(manager, name) for name in MANAGER_METHODS) + "\n" + to_start).replace("moe.kirao.mgx.topics.", "")).replace("/*ADAPTER*/", adapter),
        "MessageHistoryPreview": re.sub(r"^import .*\n", "", preview, flags=re.M).replace("package org.thunderdog.challegram.component.chat;", PACKAGE + "import java.util.*;", 1),
        "VisibleUnreadAnchor": (CHAT / "VisibleUnreadAnchor.java").read_text(encoding="utf-8"),
        **{name: PACKAGE + text for name, text in STUBS.items()},
    }
    chat = out / "org/thunderdog/challegram/component/chat"
    chat.mkdir(parents=True)
    for name, text in sources.items():
        (chat / f"{name}.java").write_text(text, encoding="utf-8")
    (out / "S.java").write_text((MODEL / "S.java").read_text(encoding="utf-8").replace("/*CONFIG*/", " ".join(config)).replace("/*EDGES*/", row).replace(
        "/*FORUMS*/", method(forums, "public static long retryAfterMs (") + method(forums, "public static boolean isPermanentError (")), encoding="utf-8")
    for name in ("Cases.java", "Fuzz.java"):
        shutil.copy(MODEL / name, out)
    result = subprocess.run(["javac", "-nowarn", "-d", str(out / "classes"), *map(str, out.rglob("*.java"))], capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stderr[:4000])


def java(out, main, *arguments):
    result = subprocess.run(["java", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-cp", str(out / "classes"), f"sim.{main}", *map(str, arguments)],
                            capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise AssertionError(result.stderr[:4000])
    return result.stdout


def case(out, name):
    """The printed states of a case, by what they are after."""
    states = {}
    for line in java(out, "Cases", name).splitlines():
        what, _, values = line.rpartition(": ")
        states[what.strip()] = {key: int(value) if re.fullmatch(r"\d+", value) else value for key, value in re.findall(r"(\w+)=(\S+)", values)}
    return states


def random_use(out, first, count):
    return {kind: int(number) for number, kind in re.findall(r"^(\d+)\t([^\t]+)\t", java(out, "Fuzz", first, first + count, 100), re.M)}


class LoaderSimulationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="loader-simulation-")
        cls.out = Path(cls.temp.name)
        build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    # Each check takes the states of its case.

    def opened_again(self, states, rows=5):
        for i in range(4):
            self.assertEqual((states[f"open {i}"]["rows"], states[f"open {i}"]["errors"], states[f"open {i}"]["withinWait"]), (rows, 1, 1), "refused once, and what is stored is there")

    def shows_context(self, states):
        self.opened_again(states, 15)

    def goes_on_after_the_wait(self, states):
        self.assertEqual(states["after the wait"]["rows"], 51)
        self.assertEqual(states["after the wait"]["errors"], 1)

    def covered_search(self, states):
        self.assertEqual((states["covered for 2 s"]["rows"], states["covered for 2 s"]["withinWait"]), (20, 1), "all it needs is stored")

    def list_goes_on_after_a_refused_jump(self, states):
        self.assertEqual((states["jumped, scrolled down"]["loading"], states["jumped, scrolled down"]["rows"]), ("false", 200))

    def list_goes_on_after_a_refused_arrow(self, states):
        self.assertEqual((states["arrow, scrolled up"]["loading"], states["arrow, scrolled up"]["rows"]), ("false", 168))

    def opened_at_the_refused_page(self, states):
        for i in range(4):
            self.assertEqual((states[f"open {i} at 3010"]["errors"], states[f"open {i} at 3010"]["withinWait"]), (1, 1), "refused once")

    def jump_to_nothing_visible(self, states):
        self.assertEqual(states["jumped"], {**states["opened"], "asked": states["jumped"]["asked"], "canLoadTop": "true", "canLoadBottom": "false"}, "the list stays")
        self.assertGreater(states["jumped"]["rows"], 0)

    def refused_jump_after_the_arrow(self, states):
        self.assertEqual((states["after it"]["bottom"], states["after it"]["canLoadBottom"]), (5000, "false"), "the end is still loaded")
        self.assertEqual((states["new message"]["bottom"], states["new message"]["it"]), (5010, 5000))

    def message_while_the_arrow_skips_hidden_ones(self, states):
        self.assertEqual(states[""]["bottom"], states[""]["newest"])

    def unread_shown_again(self, states, unread=3510):
        self.assertEqual(states["all hidden"]["rows"], 0)
        self.assertLessEqual(states["shown again"]["from"], unread)

    def other_unread_shown_again(self, states):
        self.unread_shown_again(states, 310)

    def users_shown_again(self, states):
        self.assertEqual(states["shown again"]["asked"], states["a jump refused"]["asked"], "not within the wait")
        self.assertEqual(states["shown again"]["errors"], 1, "nobody asked for it")
        self.assertGreater(states["after the wait"]["rows"], states["opened"]["rows"])

    def users_shown_again_while_it_fails(self, states):
        self.assertEqual((states["failing"]["errors"], states["failing"]["loading"]), (0, "false"), "nobody asked for it")
        self.assertGreater(states["and then"]["rows"], states["failing"]["rows"])

    def nothing_around_the_shown_row(self, states):
        self.assertEqual((states["changed"]["rows"], states["changed"]["toasts"], states["changed"]["loading"]), (1, 0, "false"))
        self.assertLess(states["changed"]["again"], 5, "asked for once")

    def nothing_missing(self, states):
        for what, values in states.items():
            self.assertEqual([values.get(name, 0) for name in ("missing", "extra", "bad")], [0, 0, 0], what)
            self.assertGreater(values.get("moments", 1), 0, "it came to that")

    def snapshot_replaced(self, states):
        self.assertEqual((states["the end is asked for"]["preview"], states["then"]["preview"]), ("true", "false"))
        self.nothing_missing(states)

    def reload_after_the_arrow(self, states):
        self.assertEqual(states["after the arrow"]["rows"], 33, "without a drag")
        self.nothing_missing(states)

    def stays_where_it_is(self, states):
        self.assertEqual(states["scrolled"]["at"], states["scrolled"]["then"])
        self.nothing_missing(states)

    def row_deleted(self, states):
        self.assertGreater(states["after the wait"]["rows"], 0)

    def deleted_messages(self, states):
        self.assertEqual((states["search"]["shown"], states["end"]["shown"]), ("false", "false"))

    def message_after_a_snapshot(self, states):
        self.assertEqual((states["opened"]["preview"], states["back"]["unread"]), ("true", "true"))
        self.nothing_missing(states)

    def message_on_a_snapshot(self, states):
        self.assertEqual((states["opened"]["preview"], states["opened"]["bottom"], states["after the wait"]["preview"]), ("true", 4010, "false"))
        self.nothing_missing(states)

    def message_after_the_end(self, states):
        self.assertEqual(states["arrow"]["bottom"], states["arrow"]["newest"])

    def goes_on_after_the_snapshot(self, states):
        self.assertEqual((states["opened again"]["preview"], states["then"]["from"]), ("true", 5610), "not from the end of the page")
        self.nothing_missing(states)

    def snapshot_given_up(self, states):
        for what in ("page", "left"):
            self.assertEqual((states[what]["came"], states[what]["late"], states[what]["destroyed"], states[what]["preview"]), ("true", 0, 5, "false"), "no row is built for nothing")
        self.assertGreater(states["page"]["rows"], 0)

    def one_error(self, states):
        self.assertGreater(states["refused again"]["asked"], 4, "it is asked for by itself")
        self.assertEqual(states["refused again"]["errors"], 1)
        self.assertGreater(states["came"]["rows"], states["refused again"]["rows"])

    def refusal_of_a_closed_chat(self, states):
        self.assertEqual((states["closed"]["withinWait"], states["opened again"]["withinWait"], states["opened again"]["errors"]), (1, 1, 0))

    def test_cases(self):
        checks = {
            "p1": self.opened_again, "p4": self.shows_context, "p3": self.goes_on_after_the_wait, "p3b": self.goes_on_after_the_wait, "p3c": self.goes_on_after_the_wait,
            "a": self.covered_search, "f": self.list_goes_on_after_a_refused_jump, "g": self.list_goes_on_after_a_refused_arrow, "k": self.opened_at_the_refused_page,
            "w": self.jump_to_nothing_visible, "j": self.refused_jump_after_the_arrow, "r2": self.message_while_the_arrow_skips_hidden_ones, "s2": self.unread_shown_again, "s4": self.unread_shown_again, "s3": self.other_unread_shown_again,
            "shown": self.users_shown_again, "shown-failing": self.users_shown_again_while_it_fails, "dropped": self.refusal_of_a_closed_chat,
            "alone": self.nothing_around_the_shown_row, "left": self.nothing_missing, "left-end": self.nothing_missing, "hidden-place": self.snapshot_replaced, "hidden-place-failing": self.snapshot_replaced,
            "arrow-shown": self.nothing_missing, "arrow-nothing": self.reload_after_the_arrow, "scrolled": self.stays_where_it_is, "scrolled-far": self.stays_where_it_is, "row-deleted": self.row_deleted,
            "deleted": self.deleted_messages, "new-after-snapshot": self.message_after_a_snapshot, "snapshot-late": self.snapshot_given_up, "new-on-snapshot": self.message_on_a_snapshot, "new-after-end": self.message_after_the_end, "refused-again": self.one_error,
            **{name: self.nothing_missing for name, _ in self.TAKEN_BACK.values()}, "sent-first": self.nothing_missing, "deleted-only": self.nothing_missing, "first-visible": self.nothing_missing, "new-meanwhile": self.goes_on_after_the_snapshot,
        }
        with ThreadPoolExecutor(4) as pool:
            for (name, check), states in zip(checks.items(), pool.map(lambda name: case(self.out, name), checks)):
                with self.subTest(name, states=states):
                    check(states)

    def test_random_use(self):
        """Nothing stays empty, loading or incomplete. A page refused before may be asked for: see the cases for when not."""
        with ThreadPoolExecutor(4) as pool:
            for found in pool.map(lambda part: random_use(self.out, part * 1_000_000, 8000), range(4)):
                self.assertEqual({kind: number for kind, number in found.items() if not kind.startswith("REPEAT")}, {})

    def rejected(self, name, check, *change):
        with tempfile.TemporaryDirectory(prefix="loader-simulation-") as out:
            build(Path(out), change)
            states = case(Path(out), name)
        with self.assertRaises(AssertionError, msg=str(states)):
            check(states)

    # What each of these cases needs: without it, messages are missing or shown twice.
    TAKEN_BACK = {
        "a page with only the rest of an album": ("album-edge", (" && combineWithMessages.isEmpty();", ";")),
        "the rest of an album in the snapshot": ("album-snapshot", ("        completeAlbum(fresh, row, oldest, newest, isContinuous, isEnd);\n", "")),
        "the ends of the list until a page is shown": ("jump-late", ("    isPageWaiting = true;\n", "")),
        "the oldest message isn't in the last row": ("sent-several", ("oldest ? Math.min(id, row.getSmallestId())", "oldest ? id")),
        "sent before the page is shown": ("sent-meanwhile", ("      replacedMessages.put(oldMessageId, message);\n", "")),
        "deleted before the page is shown": ("deleted-late", ("\n      if (changesSincePage() != changes) applyChangesToRows();\n", "\n")),
        "sending on a snapshot": ("sent-on-snapshot", ("      if (loader.isShowingHistoryPreview()) {\n        loader.showHistoryPreviewEnd(); // as scrollToStart\n", "      if (false) {\n")),
        "sent without a row": ("sent-first", ("    } else {\n      showSentMessage(message);\n", "    } else {\n")),
        "a snapshot without a gap": ("sent-slowly-snapshot", ("    messages.removeIf(message -> message.id <= keepAfter || message.id >= keepBefore);\n", "")),
        "a snapshot only of what was read": ("sent-last", ("readUntil != 0 ? readUntil + 1 : Long.MAX_VALUE", "Long.MAX_VALUE")),
        "until where was read, until the next page is shown": ("sent-last-late", ("        if (loadingMode != MODE_MORE_BOTTOM) stretch.cursor = null;", "        stretch.cursor = null;")),
        "a row newer than the page": ("sent-far", ("shownBottom = loadingMode == MODE_MORE_BOTTOM || isArrow", "shownBottom = isArrow")),
        "sent after others that weren't loaded": ("sent-far", ("      if (readUntil != null) hiddenBelow.cursor = readUntil;\n", "")),
        "the next page starts where the last one ended": ("sent-far", ("      Math.min(newestShown.getMessageId(), pageFrom.getMessageId()) : newestShown.getMessageId();", "      newestShown.getMessageId() : newestShown.getMessageId();")),
        "an older request, stopped in the middle of its page": ("tap", ("      if (contextId != currentContextId) return; // another request meanwhile: this is its state now\n", "")),
        "a request made in the middle of the page before": ("tap", ("          if (contextId != currentContextId || lastHandler != this) return; // the handler of another request meanwhile stays\n", "")),
        "the oldest message of an album isn't its first": ("album-shuffled", ("          id = Math.min(id, message.id);", "          id = combinedMessages.get(0).id;")),
        "the newest message of an album isn't its last": ("album-shuffled", ("          id = Math.max(id, message.id);", "          id = combinedMessages.get(combinedMessages.size() - 1).id;")),
        "an album of which a part is a row": ("album-secret", ("      if (!hasMore) continue;", "      if (true) continue;")),
        "own messages still being sent stay last": ("sent-secret", ("    while (index < adapter.getMessageCount() && adapter.getMessage(index).hasUnsentMessages()) index++;\n", "")),
        "also once the server acknowledged them": ("sent-secret", ("adapter.getMessage(index).hasUnsentMessages()) index++;", "adapter.getMessage(index).isSending()) index++;")),
        "sent where all is hidden, with pages that don't have what is on its way": ("sent-general", ("    if (adapter.getMessageCount() == 0 && loader.canLoadBottom() && !loader.isLoading()) {", "    if (false) {")),
        "sent as a sender hidden meanwhile": ("sent-hidden", ("    if (!MoexShadowUnreadManager.areHiddenUsersReady(tdlib) || MoexMessageFilter.shouldHideInChat(tdlib, message, isChannel())) return;\n    // Those", "    // Those")),
        "the rest of an album, sent before the page is shown": ("album-busy", ("          if (manager.getAdapter().indexOfMessageContainer(message.id) != -1) continue; // sent meanwhile, so its row has it\n", "")),
        "sent before a page comes that was read before": ("sent-busy", ("message.id != oldMessageId && adapter.indexOfMessageContainer(message.id) != -1 ?", "false ?")),
        "the rest of an album whatever was asked for meanwhile": ("album-rest", ("        for (TdApi.Message message : combineWithMessages) {", "        if (contextId != currentContextId) return;\n        for (TdApi.Message message : combineWithMessages) {")),
        "deleted between closing the chat and the list": ("deleted-closing", ("      MessageHistoryPreview.onMessagesDeleted(tdlib, chatId, messageIds);\n", "")),
        "the end is where was read until": ("sent-far", ("if (readUntil != null ? isEndReached(readUntil) : isEndReached()) {", "if (isEndReached()) {")),
    }

    def test_negative_taken_back(self):
        def is_noticed(part):
            name, change = part
            with tempfile.TemporaryDirectory(prefix="loader-simulation-") as out:
                build(Path(out), change)
                try:
                    self.nothing_missing(case(Path(out), name)) # a message that gets two rows ends the case already
                except AssertionError:
                    return True
                return False
        with ThreadPoolExecutor(6) as pool:
            for what, noticed in zip(self.TAKEN_BACK, pool.map(is_noticed, self.TAKEN_BACK.values())):
                with self.subTest(what):
                    self.assertTrue(noticed)

    def test_negative_snapshot_built_to_the_end(self):
        for condition in ("contextId != currentContextId", "historyPublished"):
            with self.subTest(condition):
                self.rejected("snapshot-late", self.snapshot_given_up, "if (preview != null && (contextId != currentContextId || historyPublished)) {", f"if (preview != null && {condition}) {{")

    def test_negative_page_before_the_snapshots_rows(self):
        self.rejected("new-meanwhile", self.goes_on_after_the_snapshot, " && newestRow.getMessageId() > hiddenBelow.cursor.getMessageId()) hiddenBelow.cursor = newestRow;", " && false) hiddenBelow.cursor = newestRow;")

    def test_negative_stored_context_not_shown(self):
        self.rejected("p4", self.shows_context, "        if (!navigation.isOnlyHidden()) {\n", "        if (false) {\n")

    def test_negative_refused_page_ends_the_loading(self):
        self.rejected("p3c", self.goes_on_after_the_wait, "          scheduleHistoryPreviewReload(currentContextId, 0); // After the wait", "          // After the wait")

    def test_negative_covered_search_waits(self):
        self.rejected("a", self.covered_search, "pausedUnreadSearch != null ? unreadSearchPage(pausedUnreadSearch) : new MessageId(getChatId(), unreadNavigationBoundary)))",
                      "new MessageId(getChatId(), unreadNavigationBoundary)) || !resumesWithStored)")

    def test_negative_jump_freezes_the_list(self):
        self.rejected("f", self.list_goes_on_after_a_refused_jump, "final boolean staysAtRows = mode == MODE_REPEAT_INITIAL && ", "final boolean staysAtRows = false && ")

    def test_negative_arrow_freezes_the_list(self):
        self.rejected("g", self.list_goes_on_after_a_refused_arrow, "final boolean staysAtRows = mode == MODE_REPEAT_INITIAL && ", "final boolean staysAtRows = false && ")

    def test_negative_page_next_to_the_refused_one(self):
        self.rejected("k", self.opened_at_the_refused_page, "fromMessageId.isHistoryEnd() || oldestId < fromMessageId.getMessageId()", "true")

    def test_negative_jump_clears_the_list(self):
        self.rejected("w", self.jump_to_nothing_visible, "      if (onlyHiddenBefore) {\n", "      if (onlyHiddenBefore && manager.getAdapter().getMessageCount() == 0) {\n")

    def test_negative_jump_forgets_the_end(self):
        self.rejected("j", self.refused_jump_after_the_arrow, "    boolean previousCanLoadBottom = canLoadBottom();\n    boolean keepPreview", "    boolean previousCanLoadBottom = canLoadBottom;\n    boolean keepPreview")

    def test_negative_message_missed_by_the_arrow(self):
        self.rejected("r2", self.message_while_the_arrow_skips_hidden_ones, "newestSkipped != 0 ? !isEndReached(newestRead) :", "newestSkipped != 0 ? false :")

    def test_negative_end_instead_of_the_unread_messages(self):
        self.rejected("s3", self.other_unread_shown_again, "    if (isEmpty && skippedUnread) {\n", "    if (false) {\n")

    def test_negative_end_asked_for_instead_of_the_unread_messages(self):
        self.rejected("s2", self.unread_shown_again, "        resumeTarget = null; // it starts over, instead of the end\n", "")

    def test_negative_new_message_instead_of_the_unread_ones(self):
        self.rejected("s4", self.unread_shown_again, "        canLoadTop = canLoadBottom = true; // until then a new message must not become the only row\n", "")

    def test_negative_users_shown_again_only_when_reopened(self):
        self.rejected("shown", self.users_shown_again, "        } else if (!retryFilterReload()) {\n", "        } else {\n")

    def test_negative_error_for_a_reload_nobody_asked_for(self):
        self.rejected("shown-failing", self.users_shown_again_while_it_fails, "        showsError = false; // Nobody asked for it, and it is asked for again.\n", "")

    def test_negative_reload_without_an_end(self):
        self.rejected("alone", self.nothing_around_the_shown_row, "        if (this.scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE) {\n", "        if (false) {\n")

    def test_negative_snapshot_joined_whatever_was_hidden(self):
        self.rejected("left", self.nothing_missing, "final boolean isContinuous = overlap && sameFilter;", "final boolean isContinuous = overlap;")

    def test_negative_snapshot_without_a_way_out(self):
        self.rejected("hidden-place", self.snapshot_replaced, "          showHistoryPreviewEnd(); // The snapshot has only rows after it, and nothing else would replace them.\n", "          historyPreviewShown = false;\n")

    def test_negative_reload_forgotten_by_a_paused_search(self):
        self.rejected("arrow-shown", self.nothing_missing, "    filterReloadPending |= !isEmpty;", "    //")

    def test_negative_reload_forgotten_after_the_arrow(self):
        self.rejected("arrow-nothing", self.reload_after_the_arrow, "        continueHistoryPreview(currentContextId, null);\n        if (manager.isFocused()) retryFilterReload();\n", "        continueHistoryPreview(currentContextId, null);\n")

    def test_negative_reload_goes_back(self):
        self.rejected("scrolled", self.stays_where_it_is, "        manager.findHistoryPreviewAnchor() : null;", "        null : null;")

    def test_negative_reload_goes_far_back(self):
        self.rejected("scrolled-far", self.stays_where_it_is, "          manager.getUserScrollActionsCount() != filterReloadScrollActions) {", "          false) {")

    def test_negative_reload_needs_a_row(self):
        self.rejected("row-deleted", self.row_deleted, "if (!filterReloadPending || historyPreviewShown) return false;", "if (!filterReloadPending || historyPreviewShown || manager.getAdapter().getMessageCount() == 0) return false;")

    def test_negative_deleted_message_shown(self):
        self.rejected("deleted", self.deleted_messages, "deletedMessageIds.contains(rawMessage.id) || ", "")

    def test_negative_message_joined_to_a_snapshot(self):
        self.rejected("new-on-snapshot", self.message_on_a_snapshot, "isContinuous && row.getBiggestId() <= historyPreviewNewestId", "isContinuous")

    def test_negative_end_instead_of_the_unread_messages_after_a_snapshot(self):
        self.rejected("new-after-snapshot", self.message_after_a_snapshot, "final boolean isLoaded = !resumeUnreadOnFocus && !historyPreviewShown;", "final boolean isLoaded = !resumeUnreadOnFocus;")

    def test_negative_message_missed_at_the_end(self):
        self.rejected("new-after-end", self.message_after_the_end, "!isEndReached(newestRead) : newestSeen > newestRead.getMessageId()", "!isEndReached(newestRead) : false")

    def test_negative_error_each_time(self):
        self.rejected("refused-again", self.one_error, "showsError &= !page.equals(refusedMorePage);", "")

    def test_negative_dropped_refusal_forgotten(self):
        self.rejected("dropped", self.refusal_of_a_closed_chat, "    if (fromMessageId != null) {\n      refusedPages.", "    if (fromMessageId != null && fromMessageId == lastFromMessageId) {\n      refusedPages.")

    def test_negative_random_use(self):
        """The random runs notice when something is missing."""
        with tempfile.TemporaryDirectory(prefix="loader-simulation-") as out:
            build(Path(out), ("    if (!filterReloadPending || historyPreviewShown) return false;", "    if (true) return false;"))
            found = random_use(Path(out), 0, 8000)
        self.assertGreater(sum(number for kind, number in found.items() if kind.startswith("INCOMPLETE")), 10, found)


if __name__ == "__main__":
    unittest.main()

"""What an open chat asks for: pinned messages of a topic, a topic switch, the unread badge, the app in the background.

Production sources with TDLib and Android doubles, not device E2E.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java"
BASE = JAVA / "org/thunderdog/challegram"
CONTROLLER = BASE / "ui/MessagesController.java"
MANAGER = BASE / "component/chat/MessagesManager.java"
LOCATION = BASE / "helper/LiveLocationHelper.java"

CHECK = '''
  static int checks;
  static void check(boolean ok, String what) { checks++; if (!ok) throw new AssertionError(what); }
'''


def run_java(sources, main):
    with tempfile.TemporaryDirectory(prefix="open-chat-test-") as directory:
        paths = []
        for name, content in sources.items():
            path = Path(directory) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            paths.append(str(path))
        compiled = subprocess.run(["javac", "-d", directory, *paths], capture_output=True, text=True)
        if compiled.returncode:
            raise AssertionError(compiled.stderr)
        result = subprocess.run(["java", "-cp", directory, main], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        return result.stdout


def constant(path, name):
    return re.search(r"^  private static final [^=;\n]*\b%s = [^;]*;" % name, path.read_text(encoding="utf-8"), re.M).group()


def pinned_list_sources():
    """The real list managers, with TDLib answering from a list of pinned messages."""
    sources = {}
    for name in ("Nullable", "NonNull", "UiThread"):
        sources[f"androidx/annotation/{name}.java"] = f"package androidx.annotation; public @interface {name} {{}}"
    for name in ("telegram/ListManager.java", "telegram/MessageListManager.java", "telegram/MessageListener.java",
                 "telegram/TdlibProvider.java"):
        sources["org/thunderdog/challegram/" + name] = (BASE / name).read_text(encoding="utf-8")
    sources["org/drinkless/tdlib/TdApi.java"] = r'''
package org.drinkless.tdlib;
public class TdApi {
  public static class Object { public int getConstructor() { return 0; } }
  public static class Function<T extends Object> extends Object {}
  public static class Error extends Object {
    public static final int CONSTRUCTOR = 1;
    public int getConstructor() { return CONSTRUCTOR; }
  }
  public static class MessageTopic extends Object {}
  public static class MessageTopicForum extends MessageTopic {}
  public static class MessageSender extends Object {}
  public static class SearchMessagesFilter extends Object {}
  public static class SearchMessagesFilterPinned extends SearchMessagesFilter {}
  public static class MessageContent {} public static class EphemeralMessageContent {} public static class ReplyMarkup {}
  public static class MessageInteractionInfo {} public static class UnreadReaction {} public static class Sticker {}
  public static class Message extends Object {
    public static final int CONSTRUCTOR = 2;
    public long id, chatId = 5; public int editDate; public boolean isPinned = true, containsUnreadMention;
    public MessageSender senderId; public MessageTopic topicId; public MessageContent content; public ReplyMarkup replyMarkup;
    public UnreadReaction[] unreadReactions; public MessageInteractionInfo interactionInfo;
    public Message(long id) { this.id = id; }
    public int getConstructor() { return CONSTRUCTOR; }
  }
  public static class Messages extends Object {
    public static final int CONSTRUCTOR = 3;
    public Message[] messages; public int totalCount;
    public int getConstructor() { return CONSTRUCTOR; }
  }
  public static class FoundChatMessages extends Object {
    public static final int CONSTRUCTOR = 4;
    public Message[] messages; public int totalCount; public long nextFromMessageId;
    public int getConstructor() { return CONSTRUCTOR; }
  }
  public static class Count extends Object { public int count; }
  public static class GetChatMessageCount extends Function<Count> {
    public boolean local;
    public GetChatMessageCount(long c, MessageTopic t, SearchMessagesFilter f, boolean local) { this.local = local; }
  }
  public static class SearchChatMessages extends Function<FoundChatMessages> {
    public long from; public int offset, limit;
    public SearchChatMessages(long c, MessageTopic t, String q, MessageSender s, long from, int offset, int limit, SearchMessagesFilter f) {
      this.from = from; this.offset = offset; this.limit = limit;
    }
  }
  public static class GetChatHistory extends Function<Messages> { public GetChatHistory(long c, long from, int offset, int limit, boolean local) {} }
  public static class GetMessage extends Function<Message> { public GetMessage(long c, long m) {} }
  public static class GetMessageLocally extends Function<Message> { public GetMessageLocally(long c, long m) {} }
}
'''
    sources["org/drinkless/tdlib/Client.java"] = r'''
package org.drinkless.tdlib;
public class Client {
  public interface ResultHandler { void onResult(TdApi.Object object); }
  public java.util.function.BiConsumer<TdApi.Function<?>, ResultHandler> server;
  public void send(TdApi.Function<?> f, ResultHandler h) { server.accept(f, h); }
}
'''
    sources["org/thunderdog/challegram/telegram/Tdlib.java"] = r'''
package org.thunderdog.challegram.telegram;
import org.drinkless.tdlib.*;
import java.util.*;
public class Tdlib {
  public interface Handler<T> { void onResult(T result, TdApi.Error error); }
  public static class Dispatcher {
    public Queue<Runnable> tasks = new ArrayDeque<>();
    public void post(Runnable r) { tasks.add(r); }
  }
  public static class Listeners {
    public void subscribeToMessageUpdates(long c, MessageListener l) {}
    public void unsubscribeFromMessageUpdates(long c, MessageListener l) {}
  }
  public static class SettingsManager {
    public long dismissed;
    public boolean isMessageDismissed(long c, long m) { return m <= dismissed; }
    public boolean hasDismissedMessages(long c) { return dismissed != 0; }
    public void addPinnedMessageDismissListener(Object o) {}
  }
  public int pins, serverRequests, localRequests; public boolean fails;
  public Queue<Runnable> network = new ArrayDeque<>();
  public final Dispatcher ui = new Dispatcher(); final Client client = new Client(); final SettingsManager settings = new SettingsManager();
  final Listeners listeners = new Listeners();
  public Tdlib() { client.server = (f, h) -> { serverRequests++; network.add(() -> h.onResult(fails ? new TdApi.Error() : page((TdApi.SearchChatMessages) f))); }; }
  // The newest message has the highest identifier, as many as there are pins.
  TdApi.FoundChatMessages page(TdApi.SearchChatMessages f) {
    TdApi.FoundChatMessages found = new TdApi.FoundChatMessages(); found.totalCount = pins;
    List<TdApi.Message> page = new ArrayList<>();
    for (long id = f.from == 0 ? pins : f.from - 1; id > 0 && page.size() < f.limit; id--) page.add(new TdApi.Message(id));
    found.messages = page.toArray(new TdApi.Message[0]); found.nextFromMessageId = page.isEmpty() ? 0 : page.get(page.size() - 1).id;
    return found;
  }
  @SuppressWarnings("unchecked")
  public <T extends TdApi.Object> void send(TdApi.Function<T> f, Handler<T> h) {
    boolean local = ((TdApi.GetChatMessageCount) f).local;
    if (local) localRequests++; else serverRequests++;
    network.add(() -> {
      TdApi.Count count = new TdApi.Count(); count.count = local ? -1 : pins;
      if (fails) h.onResult(null, new TdApi.Error()); else h.onResult((T) count, null);
    });
  }
  /** One round trip: everything sent until now is answered. */
  public void roundTrip() {
    for (int i = network.size(); i > 0; i--) network.remove().run();
    while (!ui.tasks.isEmpty()) ui.tasks.remove().run();
  }
  public int id() { return 1; }
  public Client client() { return client; }
  public Dispatcher ui() { return ui; }
  public Listeners listeners() { return listeners; }
  public SettingsManager settings() { return settings; }
  public boolean chatRestricted(long c) { return false; }
}
'''
    sources["org/thunderdog/challegram/tool/UI.java"] = '''
package org.thunderdog.challegram.tool;
public class UI { public static int errors; public static void showError(Object error) { errors++; } }
'''
    sources["org/thunderdog/challegram/Log.java"] = '''
package org.thunderdog.challegram;
public class Log { public static int errors; public static void e(String format, Object... args) { errors++; } }
'''
    sources["org/thunderdog/challegram/data/TD.java"] = '''
package org.thunderdog.challegram.data;
public class TD { public static String toErrorString(Object o) { return "error"; } public static void setMessageOpened(Object o) {} }
'''
    sources["tgx/td/Td.java"] = '''
package tgx.td;
import org.drinkless.tdlib.TdApi;
public class Td {
  public static boolean equalsTo(Object a, Object b) { return a == b; }
  public static boolean matchesFilter(TdApi.Message m, Object f) { return m.isPinned; }
  public static boolean matchesTopic(Object a, Object b) { return true; }
  public static boolean isPinnedFilter(Object f) { return true; }
}
'''
    sources["me/vkryl/core/StringUtils.java"] = "package me.vkryl.core; public class StringUtils { public static boolean isEmpty(CharSequence s) { return s == null || s.length() == 0; } }"
    sources["me/vkryl/core/lambda/RunnableInt.java"] = "package me.vkryl.core.lambda; public interface RunnableInt { void runWithInt(int v); }"
    sources["me/vkryl/core/lambda/Destroyable.java"] = "package me.vkryl.core.lambda; public interface Destroyable { void performDestroy(); }"
    return sources


class TopicPinnedMessagesTest(unittest.TestCase):
    def test_one_request_tells_the_pinned_messages_and_their_number(self):
        members = "\n".join(block(MANAGER, signature) + end for signature, end in (
            ("private final MessageListManager.MaxMessageIdListener pinnedMessageAvailabilityChangeListener", ";"),
            ("private final MessageListManager.ChangeListener pinnedMessageListener", ";"),
            ("private void setPinnedMessagesAvailable (", ""), ("private void initPinned (", ""),
        ))
        sources = pinned_list_sources()
        sources["PinnedHarness.java"] = '''
import androidx.annotation.Nullable;
import java.util.*;
import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.telegram.*;
import org.thunderdog.challegram.tool.UI;
public class PinnedHarness {
  static class Loader { long getChatId() { return 5; } }
  /** What the bar above the messages shows. It takes the list like PinnedMessagesBar.setMessageList. */
  static class Bar implements MessageListManager.ChangeListener {
    final List<Long> rows = new ArrayList<>(); int count = -9; List<String> changes = new ArrayList<>();
    void executeScheduledAnimation() {}
    void showHidePinnedMessages(boolean show, MessageListManager list) {
      changes.add((show ? "show " : "hide ") + list.getCount() + "/" + list.getTotalCount());
      if (!show) return;
      list.addChangeListener(this); rows.clear(); count = list.getTotalCount();
      for (TdApi.Message message : list) rows.add(message.id);
      list.loadInitialChunk(null);
    }
    public void onItemsAdded(ListManager<TdApi.Message> list, List<TdApi.Message> items, int start, boolean initial) {
      for (TdApi.Message message : items) rows.add(message.id);
    }
    public void onTotalCountChanged(ListManager<TdApi.Message> list, int total) { count = total; }
  }
  final Tdlib tdlib = new Tdlib(); final Loader loader = new Loader(); final Bar controller = new Bar();
  MessageListManager pinnedMessages; boolean pinnedMessagesAvailable, awaitingForPinnedMessages;
''' + members + CHECK + '''
  static PinnedHarness open(int pins, long dismissed, boolean inTopic) {
    PinnedHarness h = new PinnedHarness(); h.tdlib.pins = pins; h.tdlib.settings().dismissed = dismissed;
    h.initPinned(5, inTopic ? new TdApi.MessageTopicForum() : null, 10, 50);
    return h;
  }
  public static void main(String[] args) {
    for (int pins : new int[] {1, 3, 9, 10, 25}) {
      PinnedHarness h = open(pins, 0, true);
      check(h.controller.changes.isEmpty(), "nothing before the answer");
      h.tdlib.roundTrip();
      int loaded = Math.min(pins, 10);
      check(h.controller.changes.equals(List.of("show " + loaded + "/" + pins)), "filled when it appears: " + h.controller.changes);
      check(h.controller.rows.size() == loaded && h.controller.rows.get(0) == pins && h.controller.count == pins, "rows " + h.controller.rows);
      h.tdlib.roundTrip(); h.tdlib.roundTrip();
      check(h.tdlib.serverRequests == 1 && h.tdlib.localRequests == 0, pins + " pins: " + h.tdlib.serverRequests + " requests");
      h.pinnedMessages.loadItems(false, null); h.tdlib.roundTrip();
      check(h.controller.rows.size() == pins && new HashSet<>(h.controller.rows).size() == pins, "older ones on demand");
      check(h.tdlib.serverRequests == (pins > 10 ? 2 : 1), "a complete list asks for nothing");
    }
    PinnedHarness h = open(0, 0, true); h.tdlib.roundTrip(); h.tdlib.roundTrip();
    check(h.controller.changes.isEmpty() && h.tdlib.serverRequests == 1 && h.pinnedMessages.getTotalCount() == 0, "nothing pinned");
    // Pinned while the topic is open
    h.pinnedMessages.onNewMessage(new TdApi.Message(1)); h.tdlib.roundTrip();
    check(h.controller.rows.equals(List.of(1L)) && h.controller.count == 1, "a new pin shows: " + h.controller.rows + h.controller.count);
    h = open(3, 3, true); h.tdlib.roundTrip();
    check(h.controller.changes.isEmpty() && h.tdlib.serverRequests == 1 && h.pinnedMessages.isAvailable(), "all dismissed, can be restored");
    h = open(3, 2, true); h.tdlib.roundTrip();
    check(h.controller.changes.equals(List.of("show 3/3")), "a newer one than those dismissed");
    // The topic was left
    h = open(3, 0, true); h.pinnedMessages.performDestroy(); h.tdlib.roundTrip();
    check(h.controller.changes.isEmpty() && h.tdlib.serverRequests == 1, "left before the answer");
    // Offline: as silent as the count request
    h = open(3, 0, true); h.tdlib.fails = true; h.tdlib.roundTrip(); h.tdlib.roundTrip();
    check(UI.errors == 0 && Log.errors == 1 && h.tdlib.serverRequests == 1 && h.controller.changes.isEmpty(), "first page failed");
    h = open(25, 0, true); h.tdlib.roundTrip(); h.tdlib.fails = true; h.pinnedMessages.loadItems(false, null); h.tdlib.roundTrip();
    check(UI.errors == 1 && h.controller.rows.size() == 10, "an error while scrolling is shown");
    // Outside topics: the count first, which TDLib may know without the server
    h = open(3, 0, false);
    check(h.tdlib.localRequests == 1 && h.tdlib.serverRequests == 0, "local count first");
    h.tdlib.roundTrip(); h.tdlib.roundTrip(); h.tdlib.roundTrip();
    check(h.controller.rows.size() == 3 && h.controller.count == 3, "then the messages");
    System.out.println("Pinned messages: " + checks + " checks passed");
  }
}
'''
        self.assertIn(" checks passed", run_java(sources, "PinnedHarness"))


class TopicSwitchTest(unittest.TestCase):
    def test_administrators_of_the_topic_before_are_dropped(self):
        # TDLib answers with a list that may be old, and doesn't tell when it renews it. Rows of the next topic built with
        # the list before would keep the sign of a former administrator: only updateAdministratorSigns() takes it away,
        # from rows that are in the adapter by then and aren't one's own.
        self.assertIn("\n    chatAdmins = null;", block(MANAGER, "public void destroy (ViewController<?> context)"))
        self.assertIn("\n    manager.destroy(this);", block(CONTROLLER, "private void xgramSwitchTab ("))
        assigned = re.findall(r"^    (?:this\.)?chatAdmins = [^;]*;", MANAGER.read_text(encoding="utf-8"), re.M)
        self.assertEqual(assigned, ["    this.chatAdmins = chatAdmins;", "    chatAdmins = null;"]) # setChatAdmins and destroy
        self.assertIn("\n    tdlib.client().send(new TdApi.GetChatAdministrators(chatId), adminsHandler", block(CONTROLLER, "private void updateView ()"))

    def test_live_locations_go_on_with_their_timers(self):
        harness = '''
import java.util.*;
public class LocationHarness {
  @interface UiThread {} @interface Nullable {}
  static class SystemClock { static long now = 5_000; static long elapsedRealtime() { return now; } }
  static class UI { static final Queue<Runnable> tasks = new ArrayDeque<>(); static void post(Runnable r) { tasks.add(r); } static void flush() { while (!tasks.isEmpty()) tasks.remove().run(); } }
  static class TdApi {
    static class Object { int getConstructor() { return 0; } }
    static class Error extends Object {}
    static class MessageTopic {}
    static class MessageLiveLocation { int expiresIn = 60; }
    static class Message { java.lang.Object content = new MessageLiveLocation(); }
    static class Messages extends Object { static final int CONSTRUCTOR = 1; Message[] messages = {new Message()}; int getConstructor() { return CONSTRUCTOR; } }
    static class SearchChatRecentLocationMessages { SearchChatRecentLocationMessages(long c, int limit) {} }
  }
  static class Td { static boolean isLiveLocation(java.lang.Object o) { return o instanceof TdApi.MessageLiveLocation; } }
  interface Handler { void onResult(TdApi.Object o); }
  static class Client { int sent; Handler pending; void send(java.lang.Object f, Handler h) { sent++; pending = h; } }
  static class LiveLocation { void addListener(java.lang.Object l) {} }
  static class Context { LiveLocation liveLocation() { return new LiveLocation(); } }
  static class Tdlib { Client client = new Client(); Client client() { return client; } Context context() { return new Context(); } }
  final Tdlib tdlib = new Tdlib(); final long chatId = 5; TdApi.MessageTopic topicId; boolean isDestroyed; ArrayList<TdApi.Message> locationMessages;
  boolean isLoadingChatMessages; long chatMessagesLoadedAt;
  void setChatMessages(ArrayList<TdApi.Message> messages) { locationMessages = messages; }
''' + constant(LOCATION, "CHAT_MESSAGES_RECENT_MS") + block(LOCATION, "public boolean switchToTopic (") + \
            block(LOCATION, "public LiveLocationHelper init ()").replace("LiveLocationHelper init", "LocationHarness init") + CHECK + '''
  void answer(TdApi.Object o) { tdlib.client.pending.onResult(o); UI.flush(); }
  public static void main(String[] args) {
    LocationHarness h = new LocationHarness().init(); TdApi.MessageTopic topic = new TdApi.MessageTopic();
    check(h.switchToTopic(topic) && h.topicId == topic, "the request on its way is for the whole chat");
    h.answer(new TdApi.Messages());
    check(h.locationMessages.size() == 1, "its answer arrives after the switch");
    ArrayList<TdApi.Message> list = h.locationMessages;
    SystemClock.now += 59_999;
    check(h.switchToTopic(null) && h.topicId == null && h.locationMessages == list && h.tdlib.client.sent == 1, "same list, no request");
    SystemClock.now += 1;
    check(!h.switchToTopic(topic), "asked for again after a minute, as before");
    h = new LocationHarness().init(); h.answer(new TdApi.Error());
    check(!h.switchToTopic(topic), "a failed request is repeated");
    h = new LocationHarness().init(); h.isDestroyed = true;
    check(!h.switchToTopic(topic), "destroyed");
    System.out.println("Live locations: " + checks + " checks passed");
  }
}
'''
        self.assertIn(" checks passed", run_java({"LocationHarness.java": harness}, "LocationHarness"))

    def test_only_a_topic_switch_keeps_what_belongs_to_the_chat(self):
        switch = block(CONTROLLER, "private void xgramSwitchTab (")
        steps = [switch.index(step) for step in ("manager.destroy(this);", "xgramSwitchingTopic = true;",
                                                 "setArguments(", "xgramSwitchingTopic = false;")]
        self.assertEqual(steps, sorted(steps))
        source = CONTROLLER.read_text(encoding="utf-8")
        self.assertEqual(source.count("xgramSwitchingTopic = true;"), 1)
        update = block(CONTROLLER, "private void updateView ()")
        kept = update.index("if (xgramSwitchingTopic && chat != null && !inPreviewMode && liveLocation.switchToTopic(getMessageTopicId())) {")
        # The bar was just hidden with the others, and the messages are placed below it.
        self.assertLess(update.index("topBar.hideAll(false);"), kept)
        self.assertLess(kept, update.index("topBar.forceItemVisibility(liveLocationItem, liveLocation.isVisible(), liveLocation.getVisibilityFactor());"))
        self.assertLess(update.index("topBar.forceItemVisibility("), update.index("manager.openChat("))
        self.assertIn("liveLocation.destroy();\n        liveLocation = null;", update)
        self.assertIn("if (liveLocation == null) {\n      liveLocation = new LiveLocationHelper(", update)


class UnreadBadgeTest(unittest.TestCase):
    def test_badge_waits_for_the_count_of_a_new_message(self):
        harness = '''
import java.util.*;
public class BadgeHarness {
  @interface Nullable {}
  static class TdApi {
    static class Message { long id; boolean isOutgoing; Object sendingState; Message(long id) { this.id = id; } }
    static class Chat { long id = 5, lastReadInboxMessageId = 10; int unreadCount = 3; Message lastMessage; }
  }
  static class Tdlib {}
  static class MoexShadowUnreadManager {
    static final int UNKNOWN_HIDDEN_UNREAD_COUNT = -1; static int known = -1;
    static int getKnownHiddenUnreadCount(Tdlib t, TdApi.Chat c) { return known; }
  }
  static class Manager { int hints; void onMissedMessagesHintReceived() { hints++; } }
  static class Task { long at; Runnable job; Task(long at, Runnable job) { this.at = at; this.job = job; } }
  interface FutureBool { boolean getBoolValue(); }
  final Tdlib tdlib = new Tdlib(); final Manager manager = new Manager(); TdApi.Chat chat = new TdApi.Chat(); Object messageThread;
  long now, shadowUnreadCounterGeneration; boolean inForumTopic, destroyed; final List<Task> tasks = new ArrayList<>(); final List<Long> updates = new ArrayList<>();
  boolean xgramInForumTopic() { return inForumTopic; }
  long getChatId() { return chat != null ? chat.id : 0; }
  void updateCounters(boolean animated) { shadowUnreadCounterGeneration++; updates.add(now); }
  void runOnUiThreadOptional(Runnable r) { runOnUiThreadOptional(r, null, 0); }
  void runOnUiThreadOptional(Runnable r, FutureBool condition, long delay) { tasks.add(new Task(now + delay, () -> { if (!destroyed) r.run(); })); }
  void advance(long until) {
    for (;;) {
      Task next = null;
      for (Task task : tasks) if (task.at <= until && (next == null || task.at < next.at)) next = task;
      if (next == null) break;
      tasks.remove(next); now = next.at; next.job.run();
    }
    now = until;
  }
''' + constant(CONTROLLER, "UNREAD_COUNT_DELAY_MS") + block(CONTROLLER, "public void onChatTopMessageChanged (") + \
            block(CONTROLLER, "private boolean isUnreadCountOnItsWay (") + CHECK + '''
  /** TDLib: the new last message now, the unread count with it 0.1 seconds later. */
  void newMessage(long id) { chat.lastMessage = new TdApi.Message(id); onChatTopMessageChanged(5, chat.lastMessage); }
  static BadgeHarness create(int known) { MoexShadowUnreadManager.known = known; return new BadgeHarness(); }
  public static void main(String[] args) {
    BadgeHarness h = create(-1);
    h.newMessage(20); h.advance(99);
    check(h.updates.isEmpty(), "no scan of a state that is about to end");
    h.advance(100); h.chat.unreadCount = 4; h.updateCounters(true); h.advance(1000);
    check(h.updates.equals(List.of(100L)), "the count came: nothing is repeated " + h.updates);
    // No count follows, for example because the message changed only
    h = create(-1); h.newMessage(20); h.advance(1000);
    check(h.updates.equals(List.of(150L)), "never lost " + h.updates);
    // A burst doesn't put the first one off
    h = create(-1); for (int i = 0; i < 10; i++) { h.newMessage(20 + i); h.advance((i + 1) * 40); } h.advance(1000);
    check(h.updates.get(0) == 150 && h.updates.size() <= 4, "burst " + h.updates);
    // Known at once: shown at once
    h = create(1); h.newMessage(20); h.advance(0);
    check(h.updates.equals(List.of(0L)), "known count");
    // Messages no count follows for
    h = create(-1); h.chat.lastMessage = new TdApi.Message(20); h.chat.lastMessage.isOutgoing = true; h.onChatTopMessageChanged(5, h.chat.lastMessage); h.advance(0);
    check(h.updates.equals(List.of(0L)), "own message");
    h = create(-1); h.newMessage(10); h.advance(0); check(h.updates.equals(List.of(0L)), "read message");
    h = create(-1); h.chat.lastMessage = null; h.onChatTopMessageChanged(5, null); h.advance(0); check(h.updates.equals(List.of(0L)) && h.manager.hints == 1, "no last message");
    h = create(-1); h.chat.unreadCount = 0; h.newMessage(20); h.advance(0); check(h.updates.equals(List.of(0L)), "nothing unread yet");
    h = create(-1); h.inForumTopic = true; h.newMessage(20); h.advance(0); check(h.updates.equals(List.of(0L)), "a topic has its own count");
    h = create(-1); h.messageThread = new Object(); h.newMessage(20); h.advance(0); check(h.updates.equals(List.of(0L)), "comments have their own count");
    // Another chat or topic is shown meanwhile: it has refreshed the badge itself
    h = create(-1); h.newMessage(20); h.advance(50); h.chat = new TdApi.Chat(); h.chat.id = 6; h.updateCounters(false); h.advance(1000);
    check(h.updates.equals(List.of(50L)), "chat changed");
    h = create(-1); h.newMessage(20); h.advance(50); h.inForumTopic = true; h.updateCounters(false); h.advance(1000);
    check(h.updates.equals(List.of(50L)), "topic changed");
    h = create(-1); h.newMessage(20); h.advance(50); h.chat = null; h.advance(1000); check(h.updates.isEmpty(), "chat closed");
    h = create(-1); h.newMessage(20); h.advance(50); h.destroyed = true; h.advance(1000); check(h.updates.isEmpty(), "destroyed");
    h = create(-1); h.onChatTopMessageChanged(6, new TdApi.Message(20)); h.advance(1000); check(h.updates.isEmpty(), "other chat");
    System.out.println("Unread badge: " + checks + " checks passed");
  }
}
'''
        self.assertIn(" checks passed", run_java({"BadgeHarness.java": harness}, "BadgeHarness"))
        # Opening a chat or a topic refreshes the badge at once, which is why a delayed refresh may be dropped then.
        self.assertIn("updateCounters(false);", block(CONTROLLER, "private void updateView ()"))
        self.assertIn("shadowUnreadCounterGeneration++;", block(CONTROLLER, "private void updateCounters ("))


if __name__ == "__main__":
    unittest.main()

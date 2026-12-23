"""The chain of message search pages, unchanged from the sources, against a small paging server.

Counts requests as well as the result: a folder search filters the matches of the whole account and
must find the same ones in the same order, also those of chats whose place in the folder is told late.
"""
from pathlib import Path
import unittest

from test_forum_navigation_counters import run_java
from test_upstream_backports import method

BASE = Path(__file__).resolve().parents[1] / 'app/src/main/java/org/thunderdog/challegram'
SEARCH = 'component/dialogs/SearchManager.java'
CONTROLLER, MAIN = 'navigation/TelegramViewController.java', 'ui/MainController.java'


def between(path, start, end):
    source = (BASE / path).read_text(encoding='utf-8')
    begin = source.index(start)
    return source[begin:source.index(end, begin)]


HARNESS = r'''
import java.util.*;
import java.util.function.*;
public class SearchPages {
  @interface Nullable {} @interface NonNull {}
  static int checks;
  static void check(boolean ok, String what) { checks++; if (!ok) throw new AssertionError(what); }

  static class Log { static void w(String s, Object... a) {} }
  static class TD { static String toErrorString(Object o) { return ""; } }
  static class Td { static boolean equalsTo(Object a, Object b) { return a == b; } }
  static class StringUtils {
    static boolean isEmpty(String s) { return s == null || s.isEmpty(); }
    static boolean equalsOrBothEmpty(String a, String b) { return isEmpty(a) ? isEmpty(b) : a.equals(b); }
  }
  static class Screen { static int widestSide() { return 870; } static int dp(float v) { return (int) v; } static int calculateLoadingItems(int height, int min, int target) { return Math.max(min, target / height + 1); } }
  static class TdApi {
    static class Object {} static class Error extends Object {} static class ChatList { final int id; ChatList(int id) { this.id = id; } } static class Chat { long id; Chat(long id) { this.id = id; } }
    static class Function<T extends Object> {}
    static class Message { long id, chatId; Message(long id, long chatId) { this.id = id; this.chatId = chatId; } }
    static class FoundMessages extends Object { int totalCount; Message[] messages; String nextOffset; FoundMessages(int totalCount, Message[] messages, String nextOffset) { this.totalCount = totalCount; this.messages = messages; this.nextOffset = nextOffset; } }
    static class SearchMessages extends Function<FoundMessages> { String query, offset; int limit; SearchMessages(ChatList l, String query, String offset, int limit, java.lang.Object f, java.lang.Object c, int min, int max) { this.query = query; this.offset = offset; this.limit = limit; } }
  }
  static class SystemClock { static long now = 1_000_000; static long elapsedRealtime() { return now; } }
  static class TGFoundMessage { final long id; TGFoundMessage(Tdlib t, TdApi.ChatList l, TdApi.Chat c, TdApi.Message m, String q) { id = m.id; check(!onUi, "rows are not made on the UI thread"); } }

  static boolean onUi;
  static class Handler {
    final ArrayDeque<Runnable> jobs = new ArrayDeque<>();
    void post(Runnable r) { jobs.add(r); }
    void postDelayed(Runnable r, long ms) { jobs.add(r); }
    void run() { for (Runnable r; (r = jobs.poll()) != null; onUi = false) { onUi = true; r.run(); } }
  }
  static final Handler handler = new Handler();
  static class UI { static Handler getAppHandler() { return handler; } }
  static abstract class CancellableRunnable implements Runnable {
    boolean cancelled; public abstract void act(); public void run() { if (!cancelled) act(); }
    void cancel() { cancelled = true; handler.jobs.remove(this); } void removeOnCancel(Handler h) {}
  }

  static class Tdlib {
    interface ResultHandler<T extends TdApi.Object> { void onResult(T result, TdApi.Error error); }
    static class Call { TdApi.SearchMessages request; ResultHandler<TdApi.FoundMessages> handler; }
    int matches = 1000, folderEach = 1; // each n-th match is in the folder, 0: none
    final List<Call> pending = new ArrayList<>(), all = new ArrayList<>();
    Handler ui() { return handler; }
    boolean isBotAccount() { return false; }
    int lateFrom = Integer.MAX_VALUE; // the folder's matches from here on are in chat 3, whose place in the folder is told later
    boolean lateKnown;
    TdApi.Chat chat(long id) { return new TdApi.Chat(id); }
    @SuppressWarnings("unchecked") <T extends TdApi.Object> void send(TdApi.Function<T> function, ResultHandler<T> h) {
      Call c = new Call(); c.request = (TdApi.SearchMessages) function; c.handler = (ResultHandler<TdApi.FoundMessages>) (ResultHandler<?>) h; pending.add(c); all.add(c);
      check(pending.size() == 1, "one request at a time");
    }
    void answer(boolean fail) {
      Call c = pending.remove(0);
      if (fail) { c.handler.onResult(null, new TdApi.Error()); return; }
      List<TdApi.Message> page = new ArrayList<>(); int next = c.request.offset == null ? 0 : Integer.parseInt(c.request.offset);
      for (; next < matches && page.size() < Math.min(100, c.request.limit); next++) {
        int chatId = folderEach != 0 && next % folderEach == folderEach - 1 ? next >= lateFrom ? 3 : 1 : 2;
        page.add(new TdApi.Message(next, chatId));
      }
      // TDLib gives an offset with every page that isn't empty, and tells the chats of the messages first
      TdApi.FoundMessages found = new TdApi.FoundMessages(matches, page.toArray(new TdApi.Message[0]), page.isEmpty() ? "" : Long.toString(page.get(page.size() - 1).id + 1));
      c.handler.onResult(found, null);
    }
    void finish() { handler.run(); while (!pending.isEmpty()) { answer(false); handler.run(); } }
  }

  static class Listener {
    List<Long> shown = new ArrayList<>(); int ends; final Tdlib tdlib;
    Listener(Tdlib tdlib) { this.tdlib = tdlib; }
    void onOpen() {} void onClose() {} void onPerformNewSearch(boolean isDefault) {} void onHeavyPartFinished(int contextId) {} void onHeavyPartReached(int contextId) {}
    int getMessagesHeightOffset() { return 0; }
    boolean filterMessageSearchResultSource(TdApi.Chat chat) { return chat.id == 1 || chat.id == 3 && tdlib.lateKnown; }
    boolean ready = true; boolean isMessageSearchFilterReady() { return ready; }
    void set(List<TGFoundMessage> messages) { shown.clear(); for (TGFoundMessage m : messages) shown.add(m.id); }
    void onAddMessages(ArrayList<TGFoundMessage> m) { set(m); } void onUpdateMessages(int old, ArrayList<TGFoundMessage> m) { set(m); } void onAddMoreMessages(int old, ArrayList<TGFoundMessage> m) { check(old == shown.size(), "rows are appended"); set(m); }
    void onRemoveMessages(int old) { shown.clear(); }
    void onEndReached() { ends++; }
  }

  static class SearchManager {
    static final int FLAG_NEED_MESSAGES = 2, FLAG_NO_CHATS = 32;
    final Tdlib tdlib; final Listener listener; int searchFlags = FLAG_NEED_MESSAGES | FLAG_NO_CHATS;
    volatile int contextId; String lastQuery; TdApi.ChatList lastChatList; boolean isOpen, scheduledShowHideTop;
    SearchManager(Tdlib tdlib, Listener listener) { this.tdlib = tdlib; this.listener = listener; }
    void reloadTopChats() {} void loadTopChats(int c, TdApi.ChatList l, String q, boolean isCheck) {} void addRecentlyFoundChat(Object o) {}
SEARCH
  }

  final Tdlib tdlib = new Tdlib(); final Listener listener = new Listener(tdlib); final SearchManager search = new SearchManager(tdlib, listener);
  SearchPages(int matches, int folderEach) { tdlib.matches = matches; tdlib.folderEach = folderEach; }
  void ui(Runnable r) { handler.post(r); handler.run(); }
  void type(String query) { ui(() -> search.onQueryChanged(null, query)); }
  void scroll() { ui(search::loadMoreMessages); }
  int sent() { return tdlib.all.size(); }
  List<Long> expected() { List<Long> ids = new ArrayList<>(); for (long i = 0; i < tdlib.matches; i++) if (tdlib.folderEach != 0 && i % tdlib.folderEach == tdlib.folderEach - 1) ids.add(i); return ids; }
  void scrollToEnd() { int before = -1; for (int i = 0; before != listener.shown.size(); i++) { check(i < 200, "scrolling comes to an end"); before = listener.shown.size(); scroll(); tdlib.finish(); } }
  void scrollAtEnd() { for (int i = 0; i < 20; i++) { scroll(); tdlib.finish(); } }

  static void sameResultsInLargerPages() {
    for (int matches : new int[] {0, 1, 12, 13, 14, 99, 100, 101, 113, 114, 1000}) for (int each : new int[] {0, 1, 2, 7, 50, 150, 999}) {
      int[] sent = new int[2];
      for (boolean ready : new boolean[] {false, true}) {
        SearchPages s = new SearchPages(matches, each); s.listener.ready = ready; s.type("a"); s.tdlib.finish(); s.scrollToEnd();
        check(s.listener.shown.equals(s.expected()), "all matches of the folder in order, " + matches + " / " + each + ": " + s.listener.shown.size());
        sent[ready ? 1 : 0] = s.sent();
      }
      check(sent[1] <= sent[0], "never more requests than with small pages, " + matches + " / " + each + ": " + sent[1] + " / " + sent[0]);
    }
    SearchPages s = new SearchPages(10000, 0); s.type("a"); s.tdlib.finish();
    check(s.tdlib.all.get(0).request.limit == 13, "the first page still fills the screen only");
    check(s.tdlib.all.get(1).request.limit == 100, "the others are large");
    check(s.sent() <= 102, "10,000 matches outside the folder: " + s.sent());
    s = new SearchPages(1000, 1); s.type("a"); s.tdlib.finish(); s.scroll();
    check(s.tdlib.all.get(1).request.limit == 30, "scrolling still asks for 30");
  }

  static void endIsNotReadAgainAtOnce() {
    SearchPages s = new SearchPages(1000, 400); s.type("a"); s.tdlib.finish(); s.scrollToEnd();
    check(s.listener.shown.equals(List.of(399L, 799L)), "both matches");
    int before = s.sent(); s.scrollAtEnd(); SystemClock.now += 14_000; s.scrollAtEnd();
    check(s.sent() == before, "scrolling at the end requests nothing");
    SystemClock.now += 1_000; s.scrollAtEnd(); int again = s.sent() - before;
    check(again == 4, "it is read once more after a while, 30 + 100 + 70 matches and the empty page: " + again);
    s.type("b"); s.tdlib.finish(); check(s.listener.shown.equals(List.of(399L)), "a new query starts from the top");

    s = new SearchPages(1000, 400); s.type("a"); s.tdlib.finish(); s.scroll(); s.tdlib.answer(false); handler.run(); s.tdlib.answer(true); s.tdlib.finish();
    check(s.listener.shown.equals(List.of(399L)), "the chain failed");
    s.scrollToEnd(); check(s.listener.shown.equals(List.of(399L, 799L)), "scrolling retries at once after an error");
  }

  static void chatsOfTheFolderKnownLater() {
    // While the folder is loading the end is read on each scroll, as before. A chat that joins it later is found, too.
    for (boolean ready : new boolean[] {false, true}) {
      SearchPages s = new SearchPages(1000, 400); s.listener.ready = ready; s.tdlib.lateFrom = 700; s.type("a"); s.tdlib.finish(); s.scrollToEnd();
      check(s.listener.shown.equals(List.of(399L)), "one is known");
      s.tdlib.lateKnown = true; if (ready) SystemClock.now += 15_000;
      s.scroll(); s.tdlib.finish(); check(s.listener.shown.equals(List.of(399L, 799L)), "scrolling finds the other");
    }
  }

  static void folderStillLoading() {
    // As fast as with small pages, as it is told only during the chain which chats belong to the folder
    SearchPages s = new SearchPages(1000, 400); s.listener.ready = false; s.tdlib.lateFrom = 0; s.type("a");
    for (int i = 0; i < 9; i++) { s.tdlib.answer(false); handler.run(); }
    for (Tdlib.Call call : s.tdlib.all) check(call.request.limit == 13, "small pages: " + call.request.limit);
    s.tdlib.lateKnown = true; s.listener.ready = true; s.tdlib.finish(); check(s.tdlib.all.get(10).request.limit == 100, "large ones as soon as all are known");
    s.scrollToEnd(); check(s.listener.shown.equals(List.of(399L, 799L)), "both, " + s.listener.shown);
    s = new SearchPages(1000, 400); s.listener.ready = false; s.type("a"); s.tdlib.finish(); s.scroll(); s.tdlib.answer(false); handler.run();
    check(s.tdlib.pending.get(0).request.limit == 30, "scrolling goes on in the pages it started with");
  }

  /** Search mode is on, a query runs, and the empty query of a closed search asks for no messages. */
  static SearchPages opened(int folderEach) {
    SearchPages s = new SearchPages(1000, folderEach);
    s.search.searchFlags = SearchManager.FLAG_NO_CHATS; s.ui(() -> s.search.onOpen(null));
    s.search.searchFlags |= SearchManager.FLAG_NEED_MESSAGES; s.type("a");
    s.search.searchFlags = SearchManager.FLAG_NO_CHATS;
    check(s.sent() == 1, "one request"); return s;
  }

  static void droppedForGood() {
    List<Consumer<SearchPages>> stops = List.of(s -> s.search.onClose(null), s -> s.search.cancel());
    for (Consumer<SearchPages> stop : stops) {
      SearchPages s = opened(0); s.ui(() -> stop.accept(s)); s.tdlib.answer(false); handler.run();
      check(s.sent() == 1, "a page answered after that is dropped");
      SearchPages found = opened(1); found.tdlib.answer(false); handler.run(); int rows = found.listener.shown.size();
      found.search.searchFlags |= SearchManager.FLAG_NEED_MESSAGES; found.scroll(); found.search.searchFlags = SearchManager.FLAG_NO_CHATS;
      found.ui(() -> stop.accept(found)); found.tdlib.answer(false); handler.run();
      check(rows == 13 && found.listener.shown.size() <= rows && found.sent() == 2, "so are further rows");
    }
    SearchPages s = new SearchPages(1000, 400); s.type("a"); s.tdlib.answer(false); s.tdlib.pending.clear(); s.type("b"); s.tdlib.finish();
    check(s.listener.shown.equals(List.of(399L)) && s.tdlib.all.get(2).request.query.equals("b"), "only the new query goes on");
  }

  public static void main(String[] args) {
    switch (CASE) {
      case "pages": sameResultsInLargerPages(); break;
      case "end": endIsNotReadAgainAtOnce(); break;
      case "late": chatsOfTheFolderKnownLater(); break;
      case "loading": folderStillLoading(); break;
      case "drop": droppedForGood(); break;
    }
    System.out.println(checks + " checks passed");
  }
  static final String CASE = "CASE_NAME";
}
'''


def harness(case):
    search = ''.join(method(SEARCH, signature) + '\n' for signature in (
        'public void onOpen (final', 'public void onClose (@Nullable', 'public void onQueryChanged (',
        'public void cancel (', 'private int incrementContextId (', 'private void reset (', 'private void performSearch ('))
    search += between(SEARCH, '  private static final int FORCE_MODE_NONE', '  private void performSearch (')
    search += between(SEARCH, '  private static class MessagesList {', '  public boolean isHeavyPartReached (')
    return HARNESS.replace('SEARCH', search).replace('CASE_NAME', case)


KNOWN = r'''
import java.util.*;
public class KnownChats {
  static class TdApi { static class ChatList { final int id; ChatList(int id) { this.id = id; } } }
  static class TD { static boolean isChatListFolder(TdApi.ChatList l) { return l != null && l.id >= 2; } }
  static class ChatPosition { static final TdApi.ChatList CHAT_LIST_MAIN = new TdApi.ChatList(0), CHAT_LIST_ARCHIVE = new TdApi.ChatList(1); }
  static class TdlibChatList { final int count; TdlibChatList(int count) { this.count = count; } int count(Object filter) { return count; } }
  static class Tdlib { final int[] total = {-1, -1, -1}, told = {0, 0, 0}; int getTotalChatsCount(TdApi.ChatList l) { return total[l.id]; } TdlibChatList chatList(TdApi.ChatList l) { return new TdlibChatList(told[l.id]); } }
  static class ChatsController { TdApi.ChatList list; ChatsController(TdApi.ChatList list) { this.list = list; } TdApi.ChatList chatList() { return list; } }
  static class Base { protected boolean isChatMessageSearchFilterReady() { return false; } }
  static class Main extends Base {
    final Tdlib tdlib = new Tdlib(); ChatsController c; ChatsController findChatsControllerForSearchMessages() { return c; }
METHODS
  }
  static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
  static void counts(int[] a, int... values) { System.arraycopy(values, 0, a, 0, 3); }
  public static void main(String[] args) {
    Main m = new Main(); check(m.isChatMessageSearchFilterReady(), "nothing is filtered");
    m.c = new ChatsController(ChatPosition.CHAT_LIST_MAIN); check(m.isChatMessageSearchFilterReady(), "the type of a chat is always known");
    m.c = new ChatsController(new TdApi.ChatList(2)); check(!m.isChatMessageSearchFilterReady(), "no list is told yet");
    counts(m.tdlib.total, 100, 5, 10); check(!m.isChatMessageSearchFilterReady(), "none of the chats");
    // A folder may have got more chats than it had when its count was saved, so its own one isn't enough
    counts(m.tdlib.told, 60, 5, 10); check(!m.isChatMessageSearchFilterReady(), "older chats of the main list are missing");
    counts(m.tdlib.told, 100, 3, 10); check(!m.isChatMessageSearchFilterReady(), "archived ones are missing");
    counts(m.tdlib.told, 100, 5, 9); check(!m.isChatMessageSearchFilterReady(), "one of the folder is missing");
    counts(m.tdlib.told, 100, 5, 10); check(m.isChatMessageSearchFilterReady(), "all are told");
    counts(m.tdlib.total, 100, 0, 0); counts(m.tdlib.told, 100, 0, 0); check(m.isChatMessageSearchFilterReady(), "an empty folder without an archive");
    System.out.println("checks passed");
  }
}
'''


class SearchMessagePagesTest(unittest.TestCase):
    def run_case(self, case):
        result = run_java({'SearchPages.java': harness(case)}, 'SearchPages')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(' checks passed', result.stdout)

    def test_same_matches_in_the_same_order_with_far_fewer_requests(self):
        self.run_case('pages')

    def test_the_end_is_not_read_again_at_once_but_an_error_is_retried(self):
        self.run_case('end')

    def test_a_chat_that_joins_the_folder_later_is_still_found(self):
        self.run_case('late')

    def test_small_pages_while_the_folder_is_loading(self):
        self.run_case('loading')

    def test_new_query_close_and_destroy_drop_the_running_search(self):
        self.run_case('drop')

    def test_a_folder_is_known_when_all_three_lists_are(self):
        methods = ''.join(method(MAIN, signature) + '\n' for signature in ('protected boolean isChatMessageSearchFilterReady (', 'private boolean areAllChatsKnown ('))
        result = run_java({'KnownChats.java': KNOWN.replace('METHODS', methods)}, 'KnownChats')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_screen_tells_the_search_when_to_stop_and_when_the_folder_is_known(self):
        self.assertTrue('chatSearchManager.cancel();' in method(CONTROLLER, 'public void destroy ('), 'destroy lacks chatSearchManager.cancel();')
        create = method(CONTROLLER, 'protected final CustomRecyclerView generateChatSearchView (')
        self.assertTrue('return TelegramViewController.this.isChatMessageSearchFilterReady();' in create)


if __name__ == '__main__':
    unittest.main()

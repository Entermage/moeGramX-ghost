"""Requests and work which can't change anything aren't made; extracted production methods with JVM doubles."""
from pathlib import Path
import re
import unittest

from test_forum_navigation_counters import run_java
from test_upstream_backports import method

BASE = Path(__file__).resolve().parents[1] / 'app/src/main/java/org/thunderdog/challegram'
FILES, TDLIB = 'telegram/TdlibFilesManager.java', 'telegram/Tdlib.java'
MANAGER, SETTINGS = 'telegram/TdlibManager.java', 'unsorted/Settings.java'


def constants(path, pattern):
    """Whole declarations of static final fields whose name matches."""
    found = re.findall(r'^  (?:public|private) static final [^=;\n]*\b(?:%s)\s*=[^;]*;' % pattern,
                       (BASE / path).read_text(encoding='utf-8'), re.M)
    if not found:
        raise AssertionError(pattern)
    return '\n'.join(found)


CHECK = '''
  static int checks;
  static void check(boolean ok, String what) { checks++; if (!ok) throw new AssertionError(what); }
  @interface Nullable {} @interface NonNull {} @interface MediaDownloadType {} @interface TdlibThread {} @interface IntRange { int from(); int to(); }
'''


def run(test, name, body):
    result = run_java({name + '.java': 'import java.util.*;\nimport java.util.regex.Pattern;\nimport java.util.concurrent.atomic.AtomicBoolean;\npublic class '
                       + name + ' {' + CHECK + body + '\n}'}, name)
    test.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    test.assertIn(' checks passed', result.stdout)


class NeedlessRequestsTest(unittest.TestCase):
    def test_only_what_the_download_list_can_hold_asks_for_the_message(self):
        run(self, 'AutoDownload', '''
  static class TdApi { static class File {} static class ChatType {} }
  static class TD { static boolean isFileLoaded(TdApi.File f) { return loaded; } }
  static final int PRIORITY_AUTOMATIC_DOWNLOAD = 7;
  static boolean loaded, allowed = true;
  static final List<String> calls = new ArrayList<>();
  boolean canAutomaticallyDownload(TdApi.File f, int type, TdApi.ChatType c) { return allowed; }
  void addFileToDownloads(TdApi.File f, long chatId, long messageId, int priority) { calls.add("list " + chatId + " " + messageId + " " + priority); }
  void downloadFile(TdApi.File f) { calls.add("download"); }
''' + constants(FILES, 'DOWNLOAD_FLAG\\w*') + method(FILES, 'public boolean downloadAutomatically (') + '''
  public static void main(String[] args) {
    AutoDownload files = new AutoDownload();
    for (int type : new int[] {DOWNLOAD_FLAG_VIDEO, DOWNLOAD_FLAG_FILE, DOWNLOAD_FLAG_MUSIC}) {
      calls.clear();
      check(files.downloadAutomatically(new TdApi.File(), null, type, false, 5, 6), "started");
      // The download starts last: the list must still see that nothing is pending
      check(calls.equals(List.of("list 5 6 7", "download")), "listed type " + type + ": " + calls);
    }
    for (int type : new int[] {DOWNLOAD_FLAG_PHOTO, DOWNLOAD_FLAG_VOICE, DOWNLOAD_FLAG_GIF, DOWNLOAD_FLAG_VIDEO_NOTE}) {
      calls.clear();
      check(files.downloadAutomatically(new TdApi.File(), null, type, false, 5, 6), "started");
      check(calls.equals(List.of("download")), "other type " + type + ": " + calls);
    }
    calls.clear();
    loaded = true;
    check(!files.downloadAutomatically(new TdApi.File(), null, DOWNLOAD_FLAG_VIDEO, false, 5, 6) && calls.isEmpty(), "loaded");
    check(files.downloadAutomatically(new TdApi.File(), null, DOWNLOAD_FLAG_PHOTO, true, 5, 6) && calls.size() == 1, "forced");
    calls.clear();
    allowed = false;
    check(!files.downloadAutomatically(new TdApi.File(), null, DOWNLOAD_FLAG_VIDEO, true, 5, 6) && calls.isEmpty(), "not allowed");
    System.out.println("Automatic downloads: " + checks + " checks passed");
  }''')
        # Exactly the messages of these types are put into the list, and the user's own requests always ask
        source = method(FILES, 'public void addFileToDownloads (')
        self.assertEqual(set(re.findall(r'case TdApi\.(\w+)\.CONSTRUCTOR', source)),
                         {'MessageDocument', 'MessageAudio', 'MessageVideo'})
        self.assertIn('addFileToDownloads(', method(FILES, 'public void downloadMessageFile ('))

    def test_the_download_list_is_searched_after_the_chat_list_unless_it_matters(self):
        run(self, 'DownloadList', '''
  static class TdApi { static class ToggleDownloadIsPaused { int id; boolean paused; ToggleDownloadIsPaused(int i, boolean p) { id = i; paused = p; } } }
  static class Status { static final int UNKNOWN = 0, UNAUTHORIZED = 1, READY = 2; }
  interface Handler { void onResult(Object o); }
  static class Client { void send(TdApi.ToggleDownloadIsPaused f, Handler h) { calls.add("resume " + f.id + " " + f.paused); h.onResult(null); } }
  static class ClientHolder { Client client = new Client(); }
  static final List<String> calls = new ArrayList<>();
  static class Ui { final List<Runnable> posted = new ArrayList<>(); long delay;
    void postDelayed(Runnable r, long ms) { posted.add(r); delay = ms; }
    void run() { List<Runnable> all = new ArrayList<>(posted); posted.clear(); for (Runnable r : all) r.run(); } }
  static class Files {
    DownloadList tdlib; int downloadInPrivateChats, downloadInGroupChats, downloadInChannelChats;
''' + constants(FILES, 'DOWNLOAD_FLAG\\w*') + '\n' + constants(FILES, 'DOWNLOAD_(?:PRIVATE|GROUPS|CHANNELS)_SHIFT|DOWNLOAD_DEFAULTS')
            + method(FILES, 'boolean canAutomaticallyDownloadListedFiles (') + method(FILES, 'void resumeListedDownloads (') + '''
    void loadPausedDownloads(String offset) {
      calls.add("search");
      check(tdlib.client != null && !tdlib.instancePaused, "never sent to a paused instance");
      check(tdlib.ui.posted.isEmpty() && tdlib.expectLock == Thread.holdsLock(tdlib.clientLock), "can't be paused before it is sent");
    }
    void set(int flags) { downloadInPrivateChats = (flags >> DOWNLOAD_PRIVATE_SHIFT) & 0xff; downloadInGroupChats = (flags >> DOWNLOAD_GROUPS_SHIFT) & 0xff; downloadInChannelChats = (flags >> DOWNLOAD_CHANNELS_SHIFT) & 0xff; }
  }
  final Object clientLock = new Object(); final Ui ui = new Ui(); final Files files = new Files();
  ClientHolder client = new ClientHolder(); boolean instancePaused, expectLock; int status = Status.READY;
  long restartScheduledTime, restartTimeout;
  DownloadList(int flags) { files.tdlib = this; files.set(flags); calls.clear(); }
  Client client() { return client.client; } Files files() { return files; } Ui ui() { return ui; } int authorizationStatus() { return status; }
''' + constants(TDLIB, 'DOWNLOAD_LIST_DELAY_MS') + method(TDLIB, 'private void loadDownloadList (')
            + method(TDLIB, 'private void searchDownloadListLater (') + '''
  static DownloadList ready(int flags) { DownloadList t = new DownloadList(flags); t.loadDownloadList(t.client); return t; }
  static final List<String> RESUMED = List.of("resume 0 false");
  public static void main(String[] args) {
    // Unfinished downloads go on at once in any case; only the search waits
    DownloadList t = ready(Files.DOWNLOAD_DEFAULTS);
    check(calls.equals(RESUMED) && t.ui.delay == 5000, "default settings: " + calls);
    t.expectLock = true; t.ui.run();
    check(calls.equals(List.of("resume 0 false", "search")), "searched later: " + calls);
    t = ready(Files.DOWNLOAD_DEFAULTS); t.instancePaused = true; t.ui.run(); check(calls.equals(RESUMED), "closing");
    t = ready(Files.DOWNLOAD_DEFAULTS); t.client = null; t.ui.run(); check(calls.equals(RESUMED), "paused");
    t = ready(Files.DOWNLOAD_DEFAULTS); t.client = new ClientHolder(); t.ui.run(); check(calls.equals(RESUMED), "the next client has its own");
    t = ready(Files.DOWNLOAD_DEFAULTS); t.status = Status.UNAUTHORIZED; t.ui.run(); check(calls.equals(RESUMED), "logged out");
    // About to be paused: the messages aren't read just before the instance closes
    for (long timeout : new long[] {1000, 5000}) {
      t = ready(Files.DOWNLOAD_DEFAULTS); t.restartScheduledTime = 1; t.restartTimeout = timeout; t.ui.run();
      check(calls.equals(RESUMED) && t.ui.posted.size() == 1 && t.ui.delay == 5000, "closes soon: " + calls);
      t.instancePaused = true; t.ui.run(); check(calls.equals(RESUMED) && t.ui.posted.isEmpty(), "closed without a search: " + calls);
    }
    // Needed again after all: the search is made up for, once
    t = ready(Files.DOWNLOAD_DEFAULTS); t.expectLock = true; t.restartScheduledTime = 1; t.restartTimeout = 5000; t.ui.run(); t.ui.run();
    check(calls.equals(RESUMED) && t.ui.posted.size() == 1, "one check at a time: " + calls);
    t.restartScheduledTime = 0; t.ui.run(); t.ui.run();
    check(calls.equals(List.of("resume 0 false", "search")) && t.ui.posted.isEmpty(), "used again: " + calls);
    // An instance which is kept for minutes doesn't wait for its pause
    t = ready(Files.DOWNLOAD_DEFAULTS); t.expectLock = true; t.restartScheduledTime = 1; t.restartTimeout = 120000; t.ui.run();
    check(calls.equals(List.of("resume 0 false", "search")) && t.ui.posted.isEmpty(), "kept: " + calls);
    // A paused file must not start automatically: its state is needed before the first message is shown
    for (int type : new int[] {Files.DOWNLOAD_FLAG_VIDEO, Files.DOWNLOAD_FLAG_FILE, Files.DOWNLOAD_FLAG_MUSIC})
      for (int shift : new int[] {Files.DOWNLOAD_PRIVATE_SHIFT, Files.DOWNLOAD_GROUPS_SHIFT, Files.DOWNLOAD_CHANNELS_SHIFT}) {
        t = ready(type << shift); check(calls.equals(List.of("search")) && t.ui.posted.isEmpty(), "at once for " + type + " " + shift + ": " + calls);
      }
    System.out.println("Download list: " + checks + " checks passed");
  }''')
        self.assertIn('loadDownloadList(context);', method(TDLIB, 'private void updateAuthState ('))

    def test_a_pause_during_the_search_ends_it(self):
        handler = method(TDLIB, 'static <T extends TdApi.Object> Client.ResultHandler toTdlibHandler (')
        run(self, 'DownloadPages', '''
  interface RunnableData<T> { void runWithData(T t); }
  static class TdApi {
    static class Object { int getConstructor() { return 0; } } static class Function<T extends Object> {}
    static class Error extends Object { static final int CONSTRUCTOR = 1; int getConstructor() { return CONSTRUCTOR; } }
    static class SetAlarm extends Function<Object> { public String toString() { return "alarm"; } }
    static class Close extends Function<Object> { public String toString() { return "close"; } }
    static class ToggleDownloadIsPaused extends Function<Object> { ToggleDownloadIsPaused(int i, boolean p) {} public String toString() { return "resume"; } }
    static class FileDownload { int fileId; boolean isPaused; FileDownload(int i, boolean p) { fileId = i; isPaused = p; } }
    static class FoundFileDownloads extends Object { FileDownload[] files; String nextOffset; FoundFileDownloads(String o, FileDownload... f) { files = f; nextOffset = o; } }
    static class SearchFileDownloads extends Function<FoundFileDownloads> { String offset; SearchFileDownloads(String q, boolean active, boolean completed, String o, int limit) { offset = o; } public String toString() { return "search " + offset; } }
  }
  static class Client { interface ResultHandler { void onResult(TdApi.Object o); }
    final List<String> requests = new ArrayList<>(); final List<ResultHandler> handlers = new ArrayList<>();
    void send(TdApi.Function<?> f, ResultHandler h) { requests.add(f.toString()); handlers.add(h); } }
  static class Status { static final int UNKNOWN = 0, UNAUTHORIZED = 1, READY = 2; }
  static class Log { static final int TAG_ACCOUNTS = 1; static void i(int tag, String s, Object... a) {} static void e(int tag, String s, Object... a) {} }
  static class StringUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } }
  static class Account { boolean keepAlive() { return false; } }
  static class Ui { final List<Runnable> posted = new ArrayList<>(); void postDelayed(Runnable r, long ms) { posted.add(r); } }
  static class ClientHolder { final Client client = new Client();
    void runOnTdlibThread(Runnable r) { client.send(new TdApi.SetAlarm(), ignored -> r.run()); }
    void sendClose() { client.send(new TdApi.Close(), ignored -> { }); } }
  static class Tdlib {
    interface ResultHandler<T extends TdApi.Object> { void onResult(T result, TdApi.Error error); ''' + handler + ''' }
    final Object clientLock = new Object(); final Ui ui = new Ui(); final Files files = new Files(this); final int accountId = 0;
    ClientHolder client = new ClientHolder(); boolean instancePaused, isNetworkWithheld, inTdlibThread; long restartScheduledTime, restartTimeout; int references;
    boolean shouldPause() { return !instancePaused && references == 0; } int getReferenceCount() { return references; } Account account() { return new Account(); }
    int authorizationStatus() { return Status.READY; } boolean inTdlibThread() { return inTdlibThread; } Ui ui() { return ui; } Files files() { return files; }
    void newClient() { throw new AssertionError("started for the search"); } void checkPauseTimeout() {}
    Client client() { synchronized (clientLock) { return clientHolderUnsafe().client; } }
    <T extends TdApi.Object> void send(TdApi.Function<T> f, ResultHandler<T> h) { client().send(f, ResultHandler.toTdlibHandler(h)); }
''' + constants(TDLIB, 'DOWNLOAD_LIST_DELAY_MS')
            + ''.join(method(TDLIB, name) for name in ('private void doPauseImpl (', 'private ClientHolder clientHolderUnsafe (', 'private boolean performOptional (',
                                                       'public boolean sendOptional (', 'private void loadDownloadList (', 'private void searchDownloadListLater (')) + '''
    // The oldest request is answered, on the thread of TDLib
    void answer(TdApi.Object result) { inTdlibThread = true; client.client.requests.remove(0); client.client.handlers.remove(0).onResult(result); inTdlibThread = false; }
    void runUi() { List<Runnable> all = new ArrayList<>(ui.posted); ui.posted.clear(); for (Runnable r : all) r.run(); }
    void pauseIsDue() { restartScheduledTime = 1; restartTimeout = 5000; synchronized (clientLock) { doPauseImpl(); } }
    boolean waits(String... requests) { return client.client.requests.equals(List.of(requests)); }
  }
  static class Files {
    final Tdlib tdlib; final Set<String> manuallyCancelledFiles = new TreeSet<>(); boolean automatic; Files(Tdlib t) { tdlib = t; }
    boolean canAutomaticallyDownloadListedFiles() { return automatic; } String toCancelledFileKey(TdApi.FileDownload d) { return "file" + d.fileId; }
''' + method(FILES, 'void resumeListedDownloads (') + method(FILES, 'void loadPausedDownloads (') + '''
  }
  static final TdApi.Object OK = new TdApi.Object();
  static TdApi.FoundFileDownloads page(int id) { return new TdApi.FoundFileDownloads(Integer.toString(id), new TdApi.FileDownload(id + 1, false), new TdApi.FileDownload(id, true)); }
  static Tdlib ready(boolean automatic) {
    Tdlib t = new Tdlib(); t.files.automatic = automatic; t.inTdlibThread = true; t.loadDownloadList(t.client); t.inTdlibThread = false;
    if (!automatic) { check(t.waits("resume"), "resumed: " + t.client.client.requests); t.answer(new TdApi.Error()); }
    return t;
  }
  public static void main(String[] args) {
    for (boolean automatic : new boolean[] {true, false}) {
      Tdlib t = ready(automatic); t.runUi();
      check(t.waits("search "), "first page"); t.answer(page(30)); check(t.waits("search 30"), "second page"); t.answer(page(10)); check(t.waits("search 10"), "third page");
      t.answer(new TdApi.FoundFileDownloads("")); check(t.waits() && t.files.manuallyCancelledFiles.equals(Set.of("file30", "file10")), "every page: " + t.files.manuallyCancelledFiles);
      t = ready(automatic); t.runUi(); t.answer(new TdApi.Error()); check(t.waits() && t.files.manuallyCancelledFiles.isEmpty(), "refused");
      // The pause comes between two pages: TDLib still answers the one it has, no other may be asked for
      t = ready(automatic); t.runUi(); t.answer(page(30)); t.pauseIsDue(); check(t.waits("search 30", "alarm"), "pause asked for");
      t.answer(page(20)); check(t.waits("alarm", "search 20"), "not paused yet");
      t.answer(OK); check(t.instancePaused && t.waits("search 20", "close"), "paused");
      t.answer(page(10)); check(t.waits("close") && t.files.manuallyCancelledFiles.equals(Set.of("file30", "file20", "file10")), "closes: " + t.client.client.requests);
    }
    // Both were due while the main thread was held up: the pause is under way, but nothing shows it yet
    Tdlib t = ready(false); t.pauseIsDue(); t.runUi(); check(!t.instancePaused && t.waits("alarm", "search "), "searched behind the pause: " + t.client.client.requests);
    t.answer(OK); check(t.instancePaused && t.waits("search ", "close"), "paused before the first page");
    t.answer(page(30)); check(t.waits("close") && t.files.manuallyCancelledFiles.equals(Set.of("file30")), "the only page: " + t.client.client.requests);
    // Used again before TDLib answered: it isn't paused, and the list is read to its end
    t = ready(false); t.pauseIsDue(); t.runUi(); t.references++; t.answer(OK); t.answer(page(30)); check(!t.instancePaused && t.waits("search 30"), "used again");
    System.out.println("Download pages: " + checks + " checks passed");
  }''')

    def test_the_vpn_is_only_watched_for_the_setting(self):
        source = (BASE / MANAGER).read_text(encoding='utf-8')
        listener = source[source.index('private final MoexConfig.SettingsChangeListener moexProxyListener'):]
        listener = listener[:listener.index('\n  };') + len('\n  };')]
        field = re.search(r'private final AtomicBoolean vpnListenerRegistered = .*;', source).group()
        run(self, 'VpnListener', '''
  static class MoexConfig { static final String KEY_DISABLE_PROXY_ON_VPN = "vpn"; static boolean disableProxyOnVpn;
    interface SettingsChangeListener { void onSettingsChanged(String key, Object newValue, Object oldValue); } }
  static class SystemUtils { static final List<Runnable> registered = new ArrayList<>(); static void registerVpnStateListener(Runnable r) { registered.add(r); } }
  int applied; void applyCurrentProxyState() { applied++; }
''' + listener + field + method(MANAGER, 'private void registerVpnListenerIfNeeded (') + '''
  void toggle(boolean on) { MoexConfig.disableProxyOnVpn = on; moexProxyListener.onSettingsChanged("vpn", on, !on); }
  public static void main(String[] args) {
    List<Runnable> registered = SystemUtils.registered;
    VpnListener m = new VpnListener(); m.registerVpnListenerIfNeeded();
    check(registered.isEmpty(), "off at start");
    m.moexProxyListener.onSettingsChanged("other", true, false); check(registered.isEmpty() && m.applied == 0, "another setting");
    m.toggle(true); check(registered.size() == 1 && m.applied == 1, "turned on");
    registered.get(0).run(); check(m.applied == 2, "VPN changed");
    m.toggle(false); check(registered.size() == 1 && m.applied == 3, "turned off");
    registered.get(0).run(); check(m.applied == 3, "VPN changed while off");
    m.toggle(true); check(registered.size() == 1 && m.applied == 4, "registered once");
    registered.clear(); m = new VpnListener(); m.registerVpnListenerIfNeeded();
    check(registered.size() == 1 && m.applied == 0, "on at start");
    m.registerVpnListenerIfNeeded(); check(registered.size() == 1, "still once");
    System.out.println("VPN listener: " + checks + " checks passed");
  }''')
        self.assertIn('registerVpnListenerIfNeeded();', method(MANAGER, 'private TdlibManager (int firstInstanceId'))
        self.assertEqual(source.count('SystemUtils.registerVpnStateListener('), 1)

    def test_scroll_positions_of_topics_match_as_with_the_literal_expressions(self):
        read = method(SETTINGS, 'public SavedMessageId getScrollMessageId (')
        update = method(SETTINGS, 'public void updateScrollMessageId (')
        for compiled_per_entry in ('.matches("', '.replaceAll("_', 'Pattern.compile('):
            self.assertNotIn(compiled_per_entry, read + update)
        run(self, 'ScrollKeys', '''
  static class TdApi { static class MessageTopic { String key; MessageTopic(String k) { key = k; } } }
  static class Td { static String cacheKey(TdApi.MessageTopic t) { return t.key; } static void assertMessageTopic_98b4a9a3() {} }
  static class TdConstants { static final boolean COMPILE_CHECK = false; }
  static class StringUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } static int length(String s) { return s == null ? 0 : s.length(); } }
  static class ArrayUtils { static int indexOf(long[] a, long v) { for (int i = 0; i < a.length; i++) if (a[i] == v) return i; return -1; } }
  interface SharedPreferences { interface Editor { Editor putLong(String k, long v); void apply(); } }
  static class LevelDB implements SharedPreferences.Editor {
    final TreeMap<String, Object> all = new TreeMap<>(), edits = new TreeMap<>();
    static class Entry { String key; Object value; Entry(String k, Object v) { key = k; value = v; }
      String key() { return key; } long asLong() { return (Long) value; } int asInt() { return (Integer) value; } boolean asBoolean() { return (Boolean) value; } long[] asLongArray() { return (long[]) value; } byte[] asByteArray() { return (byte[]) value; } }
    List<Entry> find(String prefix) { List<Entry> l = new ArrayList<>(); for (Map.Entry<String, Object> e : all.entrySet()) if (e.getKey().startsWith(prefix)) l.add(new Entry(e.getKey(), e.getValue())); return l; }
    public LevelDB putLong(String k, long v) { edits.put(k, v); return this; } void putLongArray(String k, long[] v) { edits.put(k, v); } void putByteArray(String k, byte[] v) { edits.put(k, v); }
    public void apply() { all.putAll(edits); edits.clear(); }
  }
  static class MessageState { static MessageState[] fromByteArray(byte[] b) { return null; } static byte[] replaceMessageId(byte[] b, long o, long n) { return null; } }
  static class SavedMessageId { long id; int offset;
    static class Builder { long messageChatId, messageId, topEndMessageId; long[] otherMessageIds, returnToMessageIds; int offsetPixels; boolean readFully; MessageState[] states, returnToStates;
      Builder(long c) { messageChatId = c; } SavedMessageId build() { SavedMessageId s = new SavedMessageId(); s.id = messageId; s.offset = offsetPixels; return s; } } }
  final LevelDB pmc = new LevelDB(); LevelDB edit() { return pmc; }
''' + constants(SETTINGS, 'KEY_SCROLL_CHAT\\w*|SCROLL_TOPIC_KEY|SCROLL_THREAD_SUFFIX') + method(SETTINGS, 'private static String key (')
            + method(SETTINGS, 'private static String makeScrollChatKey (') + read + update + '''
  static SavedMessageId expect(SavedMessageId s, long id, int offset, String what) { check(s != null && s.id == id && s.offset == offset, what + (s == null ? ": none" : ": " + s.id + " " + s.offset)); return s; }
  public static void main(String[] args) {
    String[] names = {"", "_message", "_chat", "_stack", "_stack_states", "_offset", "_x"}, ends = {"", "_thread12", "_forum7", "_direct9", "_saved3", "_threadforum4", "_thread", "_forum7_thread8", "_thread8_forum7", "_other5", "_thread12\\n", "_thread-3"};
    for (String account : new String[] {"", "2_"}) for (String name : names) for (String end : ends) for (String chat : new String[] {"5", "-1005"}) {
      String key = account + "scroll_chat" + chat + name + end;
      check(SCROLL_TOPIC_KEY.matcher(key).matches() == key.matches("^.+_(?:thread|forum|direct|saved)+\\\\d+$"), "topic of " + key);
      check(SCROLL_THREAD_SUFFIX.matcher(key).replaceAll("").equals(key.replaceAll("_thread[\\\\d]+$", "")), "thread of " + key);
    }
    for (int account : new int[] {0, 2}) {
      ScrollKeys s = new ScrollKeys(); TdApi.MessageTopic forum = new TdApi.MessageTopic("forum7"), thread = new TdApi.MessageTopic("thread12");
      check(s.getScrollMessageId(account, -1005, null) == null, "nothing saved");
      s.pmc.all.put(makeScrollChatKey("_message", account, -1005, forum), 70L); s.pmc.all.put(makeScrollChatKey("_offset", account, -1005, forum), 71);
      check(s.getScrollMessageId(account, -1005, null) == null, "only a topic");
      s.pmc.all.put(makeScrollChatKey("_message", account, -1005, thread), 120L); s.pmc.all.put(makeScrollChatKey("_message", account, -1005, null), 50L); s.pmc.all.put(makeScrollChatKey("_offset", account, -1005, null), 51);
      expect(s.getScrollMessageId(account, -1005, null), 50, 51, "chat"); expect(s.getScrollMessageId(account, -1005, forum), 70, 71, "topic"); expect(s.getScrollMessageId(account, -1005, thread), 120, 0, "thread");
      s.updateScrollMessageId(account, -1005, 120, 121); s.updateScrollMessageId(account, -1005, 50, 52); s.updateScrollMessageId(account, -1005, 70, 72);
      expect(s.getScrollMessageId(account, -1005, thread), 121, 0, "sent in the thread"); expect(s.getScrollMessageId(account, -1005, null), 52, 51, "sent in the chat");
      expect(s.getScrollMessageId(account, -1005, forum), 70, 71, "an entry of a forum topic isn't updated, as before");
    }
    System.out.println("Scroll keys: " + checks + " checks passed");
  }''')


if __name__ == '__main__':
    unittest.main()

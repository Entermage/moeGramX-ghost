"""Targeted JVM regressions for the 2026-11-25 upstream batch & moegramX adaptations.

All tests compile and execute extracted production methods/classes against minimal
JVM state doubles, paired with negative controls verifying that reverting each fix
causes the corresponding assertion to fail. Not an Android device/network E2E test.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_chat_navigation import block

BASE = Path(__file__).resolve().parents[1] / "app/src/main/java/org/thunderdog/challegram"


def prod_block(rel_path: str, signature: str) -> str:
    return block(BASE / rel_path, signature)


def run_java(body: str, extra_sources: dict = None):
    with tempfile.TemporaryDirectory(prefix="upstream-20261125-") as tmp:
        root = Path(tmp) / "src"
        root.mkdir(parents=True, exist_ok=True)
        src = root / "Harness.java"
        src.write_text(
            "import java.io.*;\nimport java.lang.ref.WeakReference;\nimport java.text.Normalizer;\n"
            "import java.util.*;\nimport java.util.concurrent.atomic.*;\n"
            "public class Harness {\n" + body + "\n}\n",
            encoding="utf-8",
        )
        for rel, content in (extra_sources or {}).items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        classes = Path(tmp) / "classes"
        classes.mkdir(parents=True, exist_ok=True)
        compiled = subprocess.run(
            ["javac", "-nowarn", "-d", str(classes), *map(str, root.rglob("*.java"))],
            capture_output=True,
            text=True,
        )
        if compiled.returncode != 0:
            raise AssertionError(f"javac failed:\n{compiled.stderr}")
        return subprocess.run(["java", "-cp", str(classes), "Harness", tmp], capture_output=True, text=True)


PRELUDE = """
static int checks;
static void check(boolean ok, String msg) {
  checks++;
  if (!ok) throw new AssertionError(msg + " (check #" + checks + ")");
}
@interface Nullable {}
@interface NonNull {}
@interface RequiresApi { int value() default 0; }
@interface TextEntityOption {}
@interface DrawableRes {}
@interface TdlibThread {}
"""


def image_cache_source() -> str:
    cached_cls = prod_block("loader/ImageCache.java", "private static class CachedBitmap {")
    lru_cls = prod_block("loader/ImageCache.java", "private class BitmapLruCache extends LruCache<String, CachedBitmap> {")
    recycle_fn = prod_block("loader/ImageCache.java", "private void recycleUnreferenced (String key, Bitmap bitmap)")
    put_fn = prod_block("loader/ImageCache.java", "public void putBitmap (ImageFile file, Bitmap bitmap)")
    get_fn = prod_block("loader/ImageCache.java", "public Bitmap getBitmap (ImageFile file)")
    forget_fn = prod_block("loader/ImageCache.java", "private void forgetInstanceKey (String key)")
    return PRELUDE + """
static class Build {
  static class VERSION { static int SDK_INT = 35; }
  static class VERSION_CODES { static final int KITKAT = 19; }
}
static class Bitmap {
  final int allocBytes;
  boolean recycled;
  Bitmap(int allocBytes) { this.allocBytes = allocBytes; }
  boolean isRecycled() { return recycled; }
  void recycle() { recycled = true; }
  int getAllocationByteCount() { if (recycled) throw new IllegalStateException("recycled"); return allocBytes; }
  int getByteCount() { return allocBytes; }
}
static class ImageFile {
  final String k; int rot; int account = -1;
  ImageFile(String k) { this.k = k; }
  boolean isKeyOfInstance() { return account >= 0; }
  int accountId() { return account; }
  int getRotation() { return rot; }
  void setRotation(int r) { rot = r; }
  @Override public String toString() { return k; }
}
static class UI {
  static boolean uiThread = true;
  static final List<Runnable> queue = new ArrayList<>();
  static boolean inUiThread() { return uiThread; }
  static void post(Runnable r) { queue.add(r); }
  static void flush() {
    uiThread = true;
    while (!queue.isEmpty()) queue.remove(0).run();
  }
}
static class Log {
  static final int TAG_IMAGE_LOADER = 1;
  static boolean isEnabled(int tag) { return false; }
  static void v(int tag, String fmt, Object... args) {}
}
static class U {
  static void recycle(Bitmap b) { if (b != null && !b.isRecycled()) b.recycle(); }
}
static abstract class LruCache<K, V> {
  private final LinkedHashMap<K, V> map = new LinkedHashMap<>(16, 0.75f, true);
  private int size;
  private final int maxSize;
  LruCache(int maxSize) { this.maxSize = maxSize; }
  protected abstract int sizeOf(K key, V value);
  protected void entryRemoved(boolean evicted, K key, V oldValue, V newValue) {}
  synchronized V get(K key) { return map.get(key); }
  synchronized int size() { return size; }
  synchronized V put(K key, V value) {
    V prev = map.put(key, value);
    size += sizeOf(key, value);
    if (prev != null) {
      size -= sizeOf(key, prev);
    }
    if (size < 0 || (map.isEmpty() && size != 0)) {
      throw new IllegalStateException("Inconsistent LruCache size: " + size);
    }
    if (prev != null) {
      entryRemoved(false, key, prev, value);
    }
    trimToSize(maxSize);
    return prev;
  }
  synchronized void trimToSize(int max) {
    while (size > max && !map.isEmpty()) {
      Map.Entry<K, V> eldest = map.entrySet().iterator().next();
      K k = eldest.getKey();
      V v = eldest.getValue();
      map.remove(k);
      size -= sizeOf(k, v);
      if (size < 0 || (map.isEmpty() && size != 0)) {
        throw new IllegalStateException("Inconsistent LruCache size on evict: " + size);
      }
      entryRemoved(true, k, v, null);
    }
  }
}
static final boolean ALLOW_REFERENCES = false;
final Map<String, Integer> counters = new HashMap<>();
final Map<String, Integer> rotations = new HashMap<>();
final Map<String, WeakReference<Bitmap>> references = new HashMap<>();
final BitmapLruCache memcache = new BitmapLruCache(1000);
static class SparseArray<T> {
  final TreeMap<Integer, T> m = new TreeMap<>();
  T get(int k) { return m.get(k); } void put(int k, T v) { m.put(k, v); } int size() { return m.size(); }
  T valueAt(int i) { return new ArrayList<>(m.values()).get(i); }
}
final SparseArray<HashSet<String>> instanceKeys = new SparseArray<>();
""" + "\n".join([cached_cls, lru_cls, recycle_fn, put_fn, get_fn, forget_fn]) + """
public static void main(String[] args) {
  Harness h = new Harness();
  ImageFile f1 = new ImageFile("k1");
  ImageFile f2 = new ImageFile("k2");
  f1.account = 3; f1.setRotation(90);
  Bitmap b1 = new Bitmap(600);
  h.putBitmap(f1, b1);
  check(h.getBitmap(f1) == b1 && h.memcache.size() == 600, "cached initial size");
  check(h.instanceKeys.get(3).contains("k1"), "account-keyed image remembered for its instance");

  b1.recycle();
  Bitmap b2 = new Bitmap(700);
  UI.uiThread = false;
  h.putBitmap(f2, b2);
  check(h.memcache.size() == 700, "size remains consistent after evicting recycled bitmap");
  check(!h.instanceKeys.get(3).contains("k1") && !h.rotations.containsKey("k1"), "evicted instance key forgotten with its rotation");

  Bitmap b3 = new Bitmap(700);
  h.putBitmap(f1, b3);
  check(!b2.isRecycled() && UI.queue.size() >= 1, "worker eviction deferred to UI thread");
  h.putBitmap(f2, b2);
  UI.flush();
  check(!b2.isRecycled(), "re-cached bitmap must not be recycled by delayed UI post");
  check(b3.isRecycled(), "truly evicted unreferenced bitmap recycled on UI thread");

  check(CachedBitmap.getSize(null) == 1, "missing bitmap has a fixed cache size");
}
"""


def notification_intent_source(style_override: str = None) -> str:
    style_text = style_override or (BASE / "telegram/TdlibNotificationStyle.java").read_text(encoding="utf-8")
    summary_expr = "singleChatId != 0 ? tdlib.settings().getLocalChatId(singleChatId) : 0"
    has_guard = summary_expr in style_text
    # Each overload that callers use, and the one below it that catches the vendor limit
    tnu_act = "\n".join(prod_block("telegram/TdlibNotificationUtils.java", signature) for signature in (
        "static PendingIntent newActivityIntent (int requestCode, Intent intent, int flags) {",
        "static PendingIntent newActivityIntent (int requestCode, Intent intent, int flags,\n",
    ))
    tnu_bc = "\n".join(prod_block("telegram/TdlibNotificationUtils.java", signature) for signature in (
        "static PendingIntent newBroadcastIntent (int requestCode, Intent intent) {",
        "static PendingIntent newBroadcastIntent (int requestCode, Intent intent, int flags) {",
        "static PendingIntent newBroadcastIntent (int requestCode, Intent intent, int flags,\n",
    ))
    tnu_i3 = prod_block("telegram/TdlibNotificationUtils.java", "static PendingIntent newIntent (\n    int notificationId,\n    int accountId,\n    long forLocalChatId,\n    long specificMessageId,\n    int xgramForumTopicId")
    tnu_core = prod_block("telegram/TdlibNotificationUtils.java", "static Intent newCoreIntent (")
    int_chat = prod_block("tool/Intents.java", "public static Intent valueOfLocalChatId (")
    int_main = prod_block("tool/Intents.java", "public static Intent valueOfMain (")
    guard_line = summary_expr if has_guard else "tdlib.settings().getLocalChatId(singleChatId)"
    return PRELUDE + f"""
static class Context {{}}
static class MainActivity {{}}
interface RunnableData<T> {{ void runWithData(T arg); }}
static class ReplyReceiver {{}}
static class RemoveReceiver {{}}
static class UI {{
  static Context getContext() {{ return new Context(); }}
  static Context getAppContext() {{ return new Context(); }}
}}
static class AppContext {{ static Context get() {{ return new Context(); }} }}
static class Log {{ static void e(String m, Throwable t) {{}} }}
static class moe {{ static class kirao {{ static class mgx {{ static class topics {{
  static class XgramForums {{ static final String EXTRA_NOTIFICATION_TOPIC_ID = "xgram_notification_topic_id"; }}
}} }} }} }}
static class Intent {{
  final Class<?> component;
  String action;
  final Map<String, Object> extras = new HashMap<>();
  Intent(Context c, Class<?> cls) {{ this.component = cls; }}
  Intent setAction(String a) {{ this.action = a; return this; }}
  Intent putExtra(String k, Object v) {{ extras.put(k, v); return this; }}
}}
// Models Android ActivityManagerService PendingIntentRecord key matching + FLAG_UPDATE_CURRENT
static class PendingIntent {{
  static final int FLAG_UPDATE_CURRENT = 1 << 27;
  static boolean throwLimit;
  record Key(String type, int requestCode, String action, Class<?> component) {{}}
  static final Map<Key, PendingIntent> pool = new HashMap<>();

  final Key key;
  final int requestCode;
  int flags;
  Intent intent;
  PendingIntent(Key key, int rc, Intent i, int f) {{
    this.key = key; this.requestCode = rc; this.intent = i; this.flags = f;
  }}
  private static PendingIntent obtain(String type, int rc, Intent i, int f) {{
    if (throwLimit) throw new SecurityException("MIUI/HyperOS PendingIntent quota");
    Key k = new Key(type, rc, i.action, i.component);
    PendingIntent existing = pool.get(k);
    if (existing != null) {{
      if ((f & FLAG_UPDATE_CURRENT) != 0) {{
        existing.intent.extras.clear();
        existing.intent.extras.putAll(i.extras);
        existing.flags = f;
      }}
      return existing;
    }}
    PendingIntent created = new PendingIntent(k, rc, i, f);
    pool.put(k, created);
    return created;
  }}
  static PendingIntent getActivity(Context c, int rc, Intent i, int f) {{ return obtain("activity", rc, i, f); }}
  static PendingIntent getBroadcast(Context c, int rc, Intent i, int f) {{ return obtain("broadcast", rc, i, f); }}
}}
static class Intents {{
  static final String ACTION_OPEN_CHAT = "com.ayx.mgx.OPEN_CHAT";
  static final String ACTION_OPEN_MAIN = "com.ayx.mgx.OPEN_MAIN";
  static void secureIntent(Intent i, boolean allow) {{}}
  static int mutabilityFlags(boolean mutable) {{ return PendingIntent.FLAG_UPDATE_CURRENT | 32; }}
  {int_chat}
  {int_main}
}}
static class SettingsStub {{
  long nextAllocated = 900;
  long getLocalChatId(long chatId) {{ return chatId == 0 ? ++nextAllocated : chatId + 100; }}
}}
static class TdlibStub {{
  final SettingsStub s = new SettingsStub();
  SettingsStub settings() {{ return s; }}
  int id() {{ return 2; }}
}}
{tnu_act}
{tnu_bc}
{tnu_i3}
{tnu_core}
public static void main(String[] args) {{
  TdlibStub tdlib = new TdlibStub();
  long singleChatId = 0;
  long summaryLocalId = {guard_line};
  PendingIntent summaryPi = newIntent(501, tdlib.id(), summaryLocalId, 0, 0);
  check(summaryPi != null && summaryPi.requestCode == 501, "summary uses notificationId requestCode");
  check("com.ayx.mgx.OPEN_MAIN.2".equals(summaryPi.intent.action), "multi-chat summary opens main, got " + summaryPi.intent.action);
  check(!summaryPi.intent.extras.containsKey("xgram_notification_topic_id"), "summary omits topic extra");

  // Same notificationId updates extras in-place via FLAG_UPDATE_CURRENT; distinct notificationId stays isolated
  singleChatId = 77;
  long chatLocalId = {guard_line};
  PendingIntent chatPi1 = newIntent(502, tdlib.id(), chatLocalId, 888L, 42);
  PendingIntent otherNotifPi = newIntent(509, tdlib.id(), chatLocalId, 111L, 7);
  check(chatPi1 != otherNotifPi, "distinct notificationId creates distinct PendingIntent record");
  PendingIntent chatPiUpdated = newIntent(502, tdlib.id(), chatLocalId, 999L, 84);
  check(chatPi1 == chatPiUpdated, "same notificationId reuses PendingIntent record without Math.random() leak");
  check(Integer.valueOf(84).equals(chatPi1.intent.extras.get("xgram_notification_topic_id")),
    "FLAG_UPDATE_CURRENT updates topic extra in place");
  check(Long.valueOf(999L).equals(chatPi1.intent.extras.get("message_id")),
    "FLAG_UPDATE_CURRENT updates message_id in place");
  check(Integer.valueOf(7).equals(otherNotifPi.intent.extras.get("xgram_notification_topic_id")),
    "other notificationId extras remain isolated");

  // Reply vs Delete broadcast PendingIntents with same notificationId do not collide due to distinct component
  PendingIntent replyPi = newBroadcastIntent(502, new Intent(null, ReplyReceiver.class).putExtra("kind", "reply"));
  PendingIntent removePi = newBroadcastIntent(502, new Intent(null, RemoveReceiver.class).putExtra("kind", "remove"));
  check(replyPi != removePi && "reply".equals(replyPi.intent.extras.get("kind")),
    "activity, reply broadcast, and remove broadcast do not collide on same notificationId");

  PendingIntent.throwLimit = true;
  check(newIntent(503, 2, chatLocalId, 1L, 0) == null, "activity PendingIntent limit caught");
  check(newBroadcastIntent(503, new Intent(null, ReplyReceiver.class)) == null, "broadcast PendingIntent limit caught");
}}
"""


def gif_bridge_source() -> str:
    # Upstream 1838 GifBridge/GifFile: one onUpdateFile entry, keyed by remote unique id when known and by
    # account + file id otherwise; records of other accounts sharing a key are skipped.
    gf_key = prod_block("loader/gif/GifFile.java", "public String getFileKey ()")
    gf_tokey = prod_block("loader/gif/GifFile.java", "static String toFileKey (")
    gf_acc = prod_block("loader/gif/GifFile.java", "static int accountId (")
    gb_update = prod_block("loader/gif/GifBridge.java", "public void onUpdateFile (Tdlib tdlib, TdApi.UpdateFile update)")
    return PRELUDE + """
static class TdlibAccount { static final int NO_ID = -1; boolean isDebug() { return false; } }
static class StringUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } }
static class Tdlib {
  final int accId;
  Tdlib(int accId) { this.accId = accId; }
  int accountId() { return accId; }
  TdlibAccount account() { return new TdlibAccount(); }
}
static class TdApi {
  static class RemoteFile { String uniqueId = ""; }
  static class File {
    int id;
    String path = "";
    RemoteFile remote = new RemoteFile();
    File(int id, String uniqueId, String path) { this.id = id; this.remote.uniqueId = uniqueId; this.path = path; }
  }
  static class UpdateFile { final File file; UpdateFile(File f) { file = f; } }
}
static class GifFile {
  private static final String KEY_PREFIX_DEBUG = "debug_";
  private static final String KEY_PREFIX_UNIQUE_ID = "unique_";
  final Tdlib tdlib;
  final TdApi.File file;
  private String fileKey;
  GifFile(Tdlib tdlib, TdApi.File file) { this.tdlib = tdlib; this.file = file; }
  Tdlib tdlib() { return tdlib; }
  TdApi.File getFile() { return file; }
""" + "\n".join([gf_key, gf_tokey, gf_acc]) + """
}
static class GifActor { final List<String> updates = new ArrayList<>(); }
static class GifRecord {
  final GifFile file;
  final GifActor actor = new GifActor();
  GifRecord(GifFile f) { this.file = f; }
  GifFile getFile() { return file; }
  GifActor getActor() { return actor; }
}
static class GifThread {
  void onUpdateFile(GifActor actor, TdApi.File file) { actor.updates.add(file.path); }
}
final Object records = new Object();
final HashMap<String, ArrayList<GifRecord>> fileKeyToRecordList = new HashMap<>();
final GifThread thread = new GifThread();
void add(GifRecord r) { fileKeyToRecordList.computeIfAbsent(r.getFile().getFileKey(), k -> new ArrayList<>()).add(r); }
""" + gb_update + """
public static void main(String[] args) {
  Harness bridge = new Harness();
  Tdlib acc0 = new Tdlib(0);
  Tdlib acc1 = new Tdlib(1);

  // Same file id in two accounts without a remote id: separate keys.
  GifRecord local0 = new GifRecord(new GifFile(acc0, new TdApi.File(42, "", "")));
  GifRecord local1 = new GifRecord(new GifFile(acc1, new TdApi.File(42, "", "")));
  bridge.add(local0); bridge.add(local1);
  check(!local0.getFile().getFileKey().equals(local1.getFile().getFileKey()), "file id keys are account-scoped");
  bridge.onUpdateFile(acc1, new TdApi.UpdateFile(new TdApi.File(42, "", "/acc1.mp4")));
  check(local1.actor.updates.equals(List.of("/acc1.mp4")) && local0.actor.updates.isEmpty(), "acc0 isolated from acc1 update by file id");

  // The same remote file in two accounts shares the key; each update reaches only its own account.
  GifRecord shared0 = new GifRecord(new GifFile(acc0, new TdApi.File(7, "AQAD_shared", "")));
  GifRecord shared1 = new GifRecord(new GifFile(acc1, new TdApi.File(9, "AQAD_shared", "")));
  bridge.add(shared0); bridge.add(shared1);
  check(shared0.getFile().getFileKey().equals(shared1.getFile().getFileKey()), "remote unique id key is shared");
  bridge.onUpdateFile(acc0, new TdApi.UpdateFile(new TdApi.File(7, "AQAD_shared", "/acc0.mp4")));
  check(shared0.actor.updates.equals(List.of("/acc0.mp4")) && shared1.actor.updates.isEmpty(), "acc1 untouched by acc0 update of a shared remote file");
}
"""


def gesture_cancel_source() -> str:
    touch_fn = prod_block("navigation/NavigationGestureController.java", "public boolean onTouchEvent (MotionEvent event)")
    cancel_fn = prod_block("navigation/NavigationGestureController.java", "private boolean onTouchCancel ()")
    target_fn = prod_block("navigation/NavigationGestureController.java", "private NavigationController target ()")
    return PRELUDE + """
static class MotionEvent {
  static final int ACTION_DOWN = 0, ACTION_UP = 1, ACTION_MOVE = 2, ACTION_CANCEL = 3;
  final int action;
  MotionEvent(int action) { this.action = action; }
  int getAction() { return action; }
}
static class GestureDetector {
  int seenAction = -1;
  boolean onTouchEvent(MotionEvent e) { seenAction = e.action; return false; }
}
static class NavigationController {
  boolean destroyed;
  int closedPreviewCount;
  boolean isDestroyed() { return destroyed; }
  void closePreview(float v) { closedPreviewCount++; }
}
static class DrawerController {
  int dropped;
  void drop() { dropped++; }
}
final GestureDetector gestureDetector = new GestureDetector();
final NavigationController navigation = new NavigationController();
final DrawerController drawer = new DrawerController();
private NavigationController target;
boolean slidingBack, slidingDrawer, cleared;
boolean onUp(MotionEvent e) { return false; }
boolean onDrag(MotionEvent e) { return false; }
void clear(boolean flag) { slidingBack = false; slidingDrawer = false; cleared = flag; }
""" + "\n".join([touch_fn, cancel_fn, target_fn]) + """
public static void main(String[] args) {
  Harness g = new Harness();
  NavigationController leftListNav = new NavigationController();
  g.target = leftListNav;
  g.slidingBack = true;
  boolean handled = g.onTouchEvent(new MotionEvent(MotionEvent.ACTION_CANCEL));
  check(!handled && g.cleared, "ACTION_CANCEL clears active gesture");
  check(leftListNav.closedPreviewCount == 1 && g.navigation.closedPreviewCount == 0,
    "two-pane ACTION_CANCEL closes preview on active left target pane, not primary right pane");

  g.slidingDrawer = true;
  g.cleared = false;
  g.onTouchEvent(new MotionEvent(MotionEvent.ACTION_CANCEL));
  check(g.drawer.dropped == 1 && g.cleared, "ACTION_CANCEL drops open drawer drag");
}
"""


def input_and_datetime_source() -> str:
    set_input_fn = prod_block("component/chat/InputView.java", "public void setInput (CharSequence text, boolean moveCursor, boolean byUserAction)")
    style_filter_fn = prod_block("component/chat/InputView.java", "private InputFilter newStyleFilter ()")
    csf_should = prod_block("util/CharacterStyleFilter.java", "protected boolean shouldRemoveSpan (")
    csf_conv = prod_block("util/CharacterStyleFilter.java", "private static boolean canConvertToTelegramEntity (")
    csf_style = prod_block("util/CharacterStyleFilter.java", "private static boolean isStyleSpan (")
    csf_service = prod_block("util/CharacterStyleFilter.java", "protected boolean isServiceSpan (")
    # Upstream 1838: a date span converts through its calendar URL (isDateTimeUrl), not by its class.
    dt_url = prod_block("data/TD.java", "private static boolean isDateTimeUrl (").replace("TimeUnit.", "java.util.concurrent.TimeUnit.")
    dt_cls = prod_block("data/TD.java", "private static final class DateTimeSpan extends URLSpan {")
    dt_is = prod_block("data/TD.java", "public static boolean isDateTimeSpan (")
    td_clone = prod_block("data/TD.java", "public static Object cloneSpan (Object span)")
    td_can = prod_block("data/TD.java", "public static boolean canConvertToEntityType (Object span)")
    td_ent = prod_block("data/TD.java", "public static TdApi.TextEntityType[] toEntityType (Object span)")
    return PRELUDE + """
interface InputFilter {}
interface NoCopySpan {}
interface SpanChangeListener { void onSpansChanged(Harness v); }
static class CharacterStyle {}
static class ParagraphStyle {}
static class SuggestionSpan extends CharacterStyle {}
static class EmojiSpan extends CharacterStyle {
  boolean isCustomEmoji() { return false; }
  long getCustomEmojiId() { return 0; }
}
static class URLSpan extends CharacterStyle {
  final String url;
  URLSpan(String u) { url = u; }
  String getURL() { return url; }
}
static class StyleSpan extends CharacterStyle {
  final int style; StyleSpan(int s) { style = s; } int getStyle() { return style; }
}
static class Typeface { static final int NORMAL = 0, BOLD = 1, ITALIC = 2, BOLD_ITALIC = 3; }
static class TypefaceSpan extends CharacterStyle {
  TypefaceSpan() {}
  TypefaceSpan(Typeface t) {}
  TypefaceSpan(String f) {}
  String getFamily() { return "monospace"; }
  Typeface getTypeface() { return null; }
}
static class BackgroundColorSpan extends CharacterStyle {
  final int c; BackgroundColorSpan(int c) { this.c = c; } int getBackgroundColor() { return c; }
}
static class StrikethroughSpan extends CharacterStyle {}
static class UnderlineSpan extends CharacterStyle {}
static class QuoteSpan { boolean isExpandable() { return false; } }
static class CustomTypefaceSpan extends CharacterStyle {
  CustomTypefaceSpan(CustomTypefaceSpan o) {}
  TdApi.TextEntityType getTextEntityType() { return null; }
}
static class Build {
  static class VERSION { static int SDK_INT = 35; }
  static class VERSION_CODES { static final int P = 28; }
}
static class Config { static final boolean SUPPORT_SYSTEM_UNDERLINE_SPAN = true; }
static class BitwiseUtils { static boolean hasFlag(int f, int m) { return (f & m) != 0; } }
static class Strings {
  static boolean isValidLink(String s) { return s != null && (s.startsWith("https://") || s.startsWith("http://")); }
  static boolean hostsEqual(String a, String b) { return Objects.equals(a, b); }
}
static class Spanned implements CharSequence {
  static final int SPAN_COMPOSING = 256;
  final String text;
  final Map<Object, int[]> spans = new HashMap<>();
  Spanned(String t) { text = t; }
  void attach(Object s, int start, int end, int flags) { spans.put(s, new int[]{start, end, flags}); }
  int getSpanStart(Object s) { return spans.get(s)[0]; }
  int getSpanEnd(Object s) { return spans.get(s)[1]; }
  int getSpanFlags(Object s) { return spans.get(s)[2]; }
  @Override public int length() { return text.length(); }
  @Override public char charAt(int i) { return text.charAt(i); }
  @Override public CharSequence subSequence(int a, int b) { return text.substring(a, b); }
  @Override public String toString() { return text; }
}
static class TdApi {
  static abstract class TextEntityType {}
  static class DateTimeFormattingType { final String tag; DateTimeFormattingType(String t) { tag = t; } }
  static class TextEntityTypeDateTime extends TextEntityType {
    final int unixTime; final DateTimeFormattingType formattingType;
    TextEntityTypeDateTime(int u, DateTimeFormattingType f) { unixTime = u; formattingType = f; }
  }
  static class TextEntityTypeTextUrl extends TextEntityType { final String url; TextEntityTypeTextUrl(String u) { url = u; } }
  static class TextEntityTypeBold extends TextEntityType {}
  static class TextEntityTypeItalic extends TextEntityType {}
  static class TextEntityTypeCode extends TextEntityType {}
  static class TextEntityTypeSpoiler extends TextEntityType {}
  static class TextEntityTypeStrikethrough extends TextEntityType {}
  static class TextEntityTypeUnderline extends TextEntityType {}
  static class TextEntityTypeCustomEmoji extends TextEntityType { TextEntityTypeCustomEmoji(long id) {} }
  static class TextEntityTypeBlockQuote extends TextEntityType {}
  static class TextEntityTypeExpandableBlockQuote extends TextEntityType {}
}
static class TD {
  static final int SPOILER_BACKGROUND_COLOR = 0x1234;
  static Object toUri(TdApi.TextEntityTypeDateTime dt) { return "content://com.android.calendar/time/" + (dt.unixTime * 1000L); }
  private static boolean canConvertToEntityType(TypefaceSpan s) { return true; }
  private static TdApi.TextEntityType[] toEntityType(TypefaceSpan s) { return new TdApi.TextEntityType[]{new TdApi.TextEntityTypeCode()}; }
  static Object newDateTimeSpan(TdApi.TextEntityTypeDateTime dt) { return new DateTimeSpan(dt); }
  private static final String DATE_TIME_URL_PREFIX = "content://com.android.calendar/time/";
  private static final long MAX_DATE_TIME_MILLIS = java.util.concurrent.TimeUnit.SECONDS.toMillis(Integer.MAX_VALUE + 1L);
  // Only reached for plain URL spans here; the calendar URI parser needs android.net.Uri.
  private static TdApi.TextEntityTypeDateTime toDateTime(String url) { return null; }
""" + "\n".join([dt_cls, dt_is, dt_url, td_clone, td_can, td_ent]) + """
}
static class CharacterStyleFilter implements InputFilter {
  private final boolean allowTelegramEntities;
  CharacterStyleFilter(boolean allow) { allowTelegramEntities = allow; }
""" + "\n".join([csf_style, csf_service, csf_should, csf_conv]) + """
}
boolean isSettingText, settingByUserAction, throwOnSetText;
SpanChangeListener spanChangeListener;
void setText(CharSequence t) { if (throwOnSetText) throw new RuntimeException("boom"); }
void restoreSpans(Spanned s) {}
void setSelection(int pos) {}
void updateCodeBlocks(boolean b) {}
int getLength() { return 0; }
""" + "\n".join([set_input_fn, style_filter_fn]) + """
public static void main(String[] args) {
  Harness iv = new Harness();
  CharacterStyleFilter filter = (CharacterStyleFilter) iv.newStyleFilter();
  Spanned spanned = new Spanned("https://visible.example");
  URLSpan redirectLink = new URLSpan("https://redirect.example/out");
  spanned.attach(redirectLink, 0, spanned.text.length(), 0);

  iv.isSettingText = false;
  check(filter.shouldRemoveSpan(spanned, redirectLink), "paste strips host-mismatched URLSpan");

  iv.isSettingText = true;
  check(!filter.shouldRemoveSpan(spanned, redirectLink), "editing message or draft keeps own URLSpan");

  // setInput resets isSettingText in finally even if setText throws
  iv.isSettingText = false;
  iv.throwOnSetText = true;
  boolean threw = false;
  try { iv.setInput("draft", true, false); } catch (RuntimeException expected) { threw = true; }
  check(threw && !iv.isSettingText, "setInput resets isSettingText in finally after exception");
  check(filter.shouldRemoveSpan(spanned, redirectLink), "paste sanitization remains active after failed setInput");

  // DateTimeSpan round-trip
  TdApi.DateTimeFormattingType fmt = new TdApi.DateTimeFormattingType("relative");
  TdApi.TextEntityTypeDateTime orig = new TdApi.TextEntityTypeDateTime(1764000000, fmt);
  CharacterStyle dtSpan = (CharacterStyle) TD.newDateTimeSpan(orig);
  check(TD.canConvertToEntityType(dtSpan), "DateTimeSpan is convertible to entity type");
  Spanned dtText = new Spanned("https://2026.example");
  dtText.attach(dtSpan, 0, dtText.text.length(), 0);
  check(!filter.shouldRemoveSpan(dtText, dtSpan), "DateTimeSpan preserved even when text looks like link");
  Object cloned = TD.cloneSpan(dtSpan);
  TdApi.TextEntityType[] entities = TD.toEntityType(cloned);
  check(entities != null && entities.length == 1 && entities[0] instanceof TdApi.TextEntityTypeDateTime,
    "cloned DateTimeSpan converts back to TextEntityTypeDateTime");
  TdApi.TextEntityTypeDateTime restored = (TdApi.TextEntityTypeDateTime) entities[0];
  check(restored.unixTime == 1764000000 && restored.formattingType == fmt,
    "DateTimeSpan preserves unixTime and formattingType across edits");
}
"""


def uri_security_boundary_source() -> str:
    u_try = prod_block("U.java", "public static String tryResolveFilePath (final Uri uri)")
    u_res = prod_block("U.java", "public static @Nullable String resolveSharedFilePath (Uri uri)")
    u_iuri = prod_block("U.java", "public static boolean isInternalUri (@Nullable Uri uri)")
    u_ipath = prod_block("U.java", "public static boolean isInternalPath (@Nullable String path)")
    u_dedir = prod_block("U.java", "private static @Nullable String getDeviceProtectedDataDirPath (Context context)")
    u_fold = prod_block("U.java", "private static String foldName (String name)")
    u_canon = prod_block("U.java", "public static @Nullable String getCanonicalPath (String path)")
    u_inside = prod_block("U.java", "private static boolean isInsideDir (String path, @Nullable String dir)")

    esu_src = (BASE / "ui/ExternalShareUtils.java").read_text(encoding="utf-8")
    esu_auth_cache = block(BASE / "ui/ExternalShareUtils.java", "private static Set<String> getCachedOwnAuthorities (")
    esu_pol_cache = block(BASE / "ui/ExternalShareUtils.java", "private static SharePolicy getCachedPolicy (")
    esu_is_auth = block(BASE / "ui/ExternalShareUtils.java", "public static boolean isOwnAppAuthority (")
    esu_is_priv = block(BASE / "ui/ExternalShareUtils.java", "public static boolean isPrivateAppPath (")
    esu_within = block(BASE / "ui/ExternalShareUtils.java", "static boolean isPathWithinDirectory (")
    esu_app_root = block(BASE / "ui/ExternalShareUtils.java", "static File appSpecificRoot (")
    esu_policy = block(BASE / "ui/ExternalShareUtils.java", "static final class SharePolicy {")

    return PRELUDE + """
static class Build {
  static class VERSION { static int SDK_INT = 35; }
  static class VERSION_CODES { static final int KITKAT = 19, N = 24; }
}
// Mirrors ICU4J UTS #46 / NFKC_Casefold (NFKC + Default_Ignorable removal + lowercase)
static class android {
// Upstream 1838 tryResolveFilePath names android.provider.DocumentsContract in full.
static class provider { static class DocumentsContract extends Harness.DocumentsContract {} }
static class icu { static class text { static class Normalizer2 {
  static Normalizer2 getNFKCCasefoldInstance() { return new Normalizer2(); }
  String normalize(String s) {
    String nfkc = Normalizer.normalize(s, Normalizer.Form.NFKC);
    return nfkc.replaceAll("[\\u200B-\\u200F\\uFEFF\\u00AD]", "").toLowerCase(Locale.ROOT);
  }
} } } }
static class Uri {
  final String raw;
  Uri(String r) { raw = r; }
  static Uri parse(String s) { return new Uri(s); }
  String getScheme() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(0, i) : null; }
  String getAuthority() {
    int i = raw.indexOf("://");
    if (i < 0) return null;
    String rest = raw.substring(i + 3);
    int s = rest.indexOf('/');
    return s >= 0 ? rest.substring(0, s) : rest;
  }
  String getPath() {
    int i = raw.indexOf("://");
    if (i < 0) return raw;
    String rest = raw.substring(i + 3);
    int s = rest.indexOf('/');
    return s >= 0 ? rest.substring(s) : "";
  }
  @Override public String toString() { return raw; }
}
static class ProviderInfo { String authority; ProviderInfo(String a) { authority = a; } }
static class PackageInfo { ProviderInfo[] providers; }
static class PackageManager {
  static final int GET_PROVIDERS = 8;
  static class NameNotFoundException extends Exception {}
  int getPackageInfoCalls;
  PackageInfo getPackageInfo(String pkg, int flags) throws NameNotFoundException {
    getPackageInfoCalls++;
    PackageInfo pi = new PackageInfo();
    pi.providers = new ProviderInfo[]{ new ProviderInfo("com.ayx.mgx.provider;moe.custom.auth") };
    return pi;
  }
}
static class ApplicationInfo { String dataDir; }
static class Context {
  final ApplicationInfo appInfo = new ApplicationInfo();
  final PackageManager pm = new PackageManager();
  File deDir;
  File extFilesDir;
  boolean throwDe;
  int externalDirsCalls;
  ApplicationInfo getApplicationInfo() { return appInfo; }
  String getPackageName() { return "com.ayx.mgx"; }
  PackageManager getPackageManager() { return pm; }
  File[] getExternalFilesDirs(String type) { externalDirsCalls++; return extFilesDir != null ? new File[]{extFilesDir} : new File[0]; }
  File[] getExternalCacheDirs() { return new File[0]; }
  File[] getExternalMediaDirs() { return new File[0]; }
  File[] getObbDirs() { return new File[0]; }
  Context createDeviceProtectedStorageContext() {
    if (throwDe) throw new RuntimeException("DE unavailable");
    return this;
  }
  File getDataDir() { return deDir; }
}
static class UI {
  static Context ctx = new Context();
  static Context getContext() { return ctx; }
}
static class AppContext {
  static Context get() { return UI.ctx; }
}
static class DocumentsContract {
  static boolean isDocumentUri(Context c, Uri u) {
    String a = u.getAuthority();
    return "com.android.externalstorage.documents".equals(a) ||
      "com.android.providers.downloads.documents".equals(a) ||
      "com.android.providers.media.documents".equals(a);
  }
  static String getDocumentId(Uri u) {
    String p = u.getPath();
    return p.startsWith("/document/") ? p.substring("/document/".length()) : p.substring(p.lastIndexOf('/') + 1);
  }
}
static class ContentUris { static Uri withAppendedId(Uri u, long id) { return Uri.parse(u.toString() + "/" + id); } }
static File mockExtRoot;
static class Environment { static File getExternalStorageDirectory() { return mockExtRoot; } }
static class MediaStore {
  static class Images { static class Media { static final Uri EXTERNAL_CONTENT_URI = Uri.parse("content://media/external/images/media"); } }
  static class Video { static class Media { static final Uri EXTERNAL_CONTENT_URI = Uri.parse("content://media/external/video/media"); } }
  static class Audio { static class Media { static final Uri EXTERNAL_CONTENT_URI = Uri.parse("content://media/external/audio/media"); } }
}
static class StringUtils {
  static boolean isEmpty(CharSequence s) { return s == null || s.length() == 0; }
  static long parseLong(String s) { return Long.parseLong(s); }
}
static class Log { static void w(String m, Throwable t) {} }
static class ExternalShareUtils {
  private static final WeakHashMap<Context, Set<String>> OWN_AUTHORITIES_CACHE = new WeakHashMap<>();
  private static final WeakHashMap<Context, SharePolicy> POLICY_CACHE = new WeakHashMap<>();
""" + "\n".join([esu_auth_cache, esu_pol_cache, esu_is_auth, esu_is_priv, esu_within, esu_app_root, esu_policy]) + """
}
static boolean isExternalStorageDocument(Uri u) { return "com.android.externalstorage.documents".equals(u.getAuthority()); }
static boolean isDownloadsDocument(Uri u) { return "com.android.providers.downloads.documents".equals(u.getAuthority()); }
static boolean isMediaDocument(Uri u) { return "com.android.providers.media.documents".equals(u.getAuthority()); }
static String mockedDataColumn;
static int dataColumnQueries;
static String getDataColumn(Context c, Uri u, String sel, String[] args) {
  dataColumnQueries++;
  return mockedDataColumn;
}
""" + "\n".join([u_try, u_res, u_iuri, u_ipath, u_dedir, u_fold, u_canon, u_inside]) + """
public static void main(String[] args) throws Exception {
  File tmp = new File(args[0]);
  File ce = new File(tmp, "data_ce/com.ayx.mgx"); ce.mkdirs();
  File de = new File(tmp, "data_de/com.ayx.mgx"); de.mkdirs();
  mockExtRoot = new File(tmp, "sdcard");
  File extPrivate = new File(mockExtRoot, "Android/data/com.ayx.mgx/files/documents"); extPrivate.mkdirs();
  File extPublic = new File(mockExtRoot, "Download"); extPublic.mkdirs();
  File secretDoc = new File(extPrivate, "secret.pdf"); secretDoc.createNewFile();
  File ceDb = new File(ce, "pmc.db"); ceDb.createNewFile();
  File deDb = new File(de, "pmc_de.db"); deDb.createNewFile();
  File pubImg = new File(extPublic, "photo.jpg"); pubImg.createNewFile();

  UI.ctx.appInfo.dataDir = ce.getCanonicalPath();
  UI.ctx.deDir = de.getCanonicalFile();
  UI.ctx.extFilesDir = extPrivate.getParentFile();

  // 1. Own authorities (including custom manifest authority & 0@ prefix) blocked WITHOUT touching external dirs
  check(isInternalUri(Uri.parse("content://com.ayx.mgx.provider/external_files/documents/secret.pdf")), "own FileProvider blocked");
  check(isInternalUri(Uri.parse("content://0@moe.custom.auth/secret")), "manifest custom authority with 0@ blocked");
  check(isInternalUri(Uri.parse("content://moe.custom.auth/secret2")), "manifest custom authority cached");
  check(UI.ctx.externalDirsCalls == 0, "isOwnAppAuthority never queries getExternalFilesDirs on main thread");
  check(UI.ctx.pm.getPackageInfoCalls == 1, "getCachedOwnAuthorities calls getPackageInfo only once per Context");

  // 2. Foreign authority is NEVER queried for _data column
  mockedDataColumn = ceDb.getCanonicalPath();
  dataColumnQueries = 0;
  String foreignResolved = resolveSharedFilePath(Uri.parse("content://thirdparty.provider/item/1"));
  check(dataColumnQueries == 0 && "content://thirdparty.provider/item/1".equals(foreignResolved),
    "foreign authority must not query _data column");

  // 3. DocumentsContract branches: valid primary doc, traversal primary:../../data_ce/..., downloads, media
  check(pubImg.getCanonicalPath().equals(resolveSharedFilePath(
    Uri.parse("content://com.android.externalstorage.documents/document/primary:Download/photo.jpg"))),
    "valid ExternalStorage primary document resolves");
  check(resolveSharedFilePath(
    Uri.parse("content://com.android.externalstorage.documents/document/primary:../data_ce/com.ayx.mgx/pmc.db")) == null,
    "ExternalStorage primary:../ traversal into CE dataDir is rejected");
  mockedDataColumn = pubImg.getCanonicalPath();
  check(pubImg.getCanonicalPath().equals(resolveSharedFilePath(
    Uri.parse("content://com.android.providers.downloads.documents/document/42"))),
    "Downloads document resolves public file");
  mockedDataColumn = secretDoc.getCanonicalPath();
  check(resolveSharedFilePath(
    Uri.parse("content://com.android.providers.media.documents/document/image:99")) == null,
    "Media document whose _data points into Scoped Storage is rejected");

  // 4. NFKC fullwidth + ZWJ (\u200D) folding, DE dir, /proc/, and SharePolicy caching
  String nfkcZwjPath = secretDoc.getCanonicalPath().replace("/Android/data/com.ayx.mgx/", "/\\uFF21ndroid/d\\u200Data/com.ayx.mgx/");
  check(isInternalPath(nfkcZwjPath), "NFKC fullwidth + ZWJ folded /Android/data/<pkg>/ blocked");
  check(resolveSharedFilePath(Uri.parse("file://" + deDb.getAbsolutePath())) == null, "DE storage blocked");
  check(isInternalPath("/proc/self/cmdline"), "/proc/ blocked");
  check(pubImg.getCanonicalPath().equals(resolveSharedFilePath(Uri.parse("file://" + pubImg.getAbsolutePath()))), "public Download file allowed");
  check(pubImg.getCanonicalPath().equals(resolveSharedFilePath(Uri.parse("file://" + pubImg.getAbsolutePath()))), "second call uses cached SharePolicy");
  check(UI.ctx.externalDirsCalls == 1, "SharePolicy cached per Context across repeated path checks");

  // 5. Fail-closed when DE lookup fails on a fresh Context (and failure is NOT cached)
  Context brokenDeCtx = new Context();
  brokenDeCtx.appInfo.dataDir = ce.getCanonicalPath();
  brokenDeCtx.throwDe = true;
  UI.ctx = brokenDeCtx;
  check(isInternalPath(pubImg.getCanonicalPath()), "DE failure fails closed in U.isInternalPath");
  check(ExternalShareUtils.isPrivateAppPath(brokenDeCtx, pubImg.getCanonicalPath()), "DE failure fails closed in SharePolicy");
  brokenDeCtx.throwDe = false;
  brokenDeCtx.deDir = de.getCanonicalFile();
  check(!isInternalPath(pubImg.getCanonicalPath()), "transient DE failure was not cached once DE becomes available");
}
"""


def video_player_source() -> str:
    vpv_prep = prod_block("mediaview/VideoPlayerView.java", "private void prepareWithSurface ()")
    vpv_surf = prod_block("mediaview/VideoPlayerView.java", "public void onSurfaceSizeChanged (int width, int height)")
    vpv_next = prod_block("mediaview/VideoPlayerView.java", "private boolean playByNextDecoder (PlaybackException error)")
    vpv_repl = prod_block("mediaview/VideoPlayerView.java", "private boolean replaceFailedOriginal (@Nullable PlaybackException error)")
    # Upstream 1838 splits the replacement into playAlternativesOfOriginal -> restartVideo.
    vpv_failed = prod_block("mediaview/VideoPlayerView.java", "private static @Nullable MediaCodecInfo getFailedDecoder (")
    vpv_alt = prod_block("mediaview/VideoPlayerView.java", "private void playAlternativesOfOriginal (")
    vpv_restart = prod_block("mediaview/VideoPlayerView.java", "private void restartVideo ()")
    return PRELUDE + """
static class Log {
  static final int TAG_VIDEO = 1;
  static void w(int t, String m, Throwable e, Object... a) {}
}
static class MediaCodecInfo { final String name; MediaCodecInfo(String n) { name = n; } }
static class MediaCodecDecoderException extends Exception {
  final MediaCodecInfo codecInfo;
  MediaCodecDecoderException(MediaCodecInfo info) { this.codecInfo = info; }
}
static class PlaybackException extends Exception {
  static final int ERROR_CODE_DECODING_FAILED = 4003;
  static final int ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES = 4004;
  final int errorCode;
  PlaybackException(int code, Throwable cause) { super(cause); this.errorCode = code; }
}
static class ExoPlaybackException extends PlaybackException { ExoPlaybackException(int c, Throwable t) { super(c, t); } }
static class RenderView { boolean available; boolean isAvailable() { return available; } }
static class ExoPlayer {
  int prepares; long pos = 4321L; long seeked = -1L;
  void prepare() { prepares++; }
  long getCurrentPosition() { return pos; }
  void seekTo(long p) { seeked = p; }
}
static class DecoderSelector {
  final List<String> all = new ArrayList<>(List.of("hw.avc", "sw.avc"));
  final Set<String> leftOut = new HashSet<>();
  boolean leaveOut(MediaCodecInfo d, PlaybackException error) {
    int idx = all.indexOf(d.name);
    boolean hasNext = idx >= 0 && all.subList(idx + 1, all.size()).stream().anyMatch(n -> !leftOut.contains(n));
    return hasNext && leftOut.add(d.name);
  }
}
static class OriginalFailures {
  final Set<String> once = new HashSet<>(), remembered = new HashSet<>();
  boolean isRemembered(String id) { return remembered.contains(id); }
  void addSoftwareDecoder(String id) { if (!once.add(id)) remembered.add(id); }
  void addDecoderError(String id, int code) {
    if (code == PlaybackException.ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES || !once.add(id)) remembered.add(id);
  }
}
static class TdApi {
  static class RemoteFile { String uniqueId = "uid_4k"; }
  static class File { RemoteFile remote = new RemoteFile(); }
  static class Video { File video = new File(); }
}
static class HlsVideo { TdApi.Video video = new TdApi.Video(); }
static class MediaItem {}

static final OriginalFailures originalFailures = new OriginalFailures();
static boolean allowReplace = true;
static boolean canReplaceOriginal(MediaItem m, HlsVideo h) { return allowReplace; }
HlsVideo downloadedAlternatives;
int decoderResets;
HlsVideo findReplacementOfOriginal(MediaItem m, HlsVideo h) { return canReplaceOriginal(m, h) ? h : null; }
void resetVideoDecoder() { decoderResets++; }

final RenderView renderView = new RenderView();
final DecoderSelector decoderSelector = new DecoderSelector();
ExoPlayer player = new ExoPlayer();
MediaItem currentItem = new MediaItem();
HlsVideo alternativesOfOriginal = new HlsVideo();
boolean needPrepareOnSurface, hasOriginalFailed;
int releaseCount, setVideoCalls;
boolean lastSetVideoFailedFlag;

void releasePlayer() { releaseCount++; player = null; }
void setVideo(MediaItem item, boolean failed) {
  setVideoCalls++;
  currentItem = item;
  hasOriginalFailed = failed;
  player = new ExoPlayer();
}
""" + "\n".join([vpv_prep, vpv_surf.replace("@Override\n  ", ""), vpv_next, vpv_repl, vpv_failed, vpv_alt, vpv_restart]) + """
public static void main(String[] args) {
  // 1. prepareWithSurface waits until non-zero onSurfaceSizeChanged when TextureView is not yet available
  Harness v = new Harness();
  v.renderView.available = false;
  v.prepareWithSurface();
  check(v.player.prepares == 0 && v.needPrepareOnSurface, "defers prepare until surface is ready");
  v.onSurfaceSizeChanged(0, 0);
  check(v.player.prepares == 0 && v.needPrepareOnSurface, "ignores 0x0 surface size");
  v.onSurfaceSizeChanged(1080, 1920);
  check(v.player.prepares == 1 && !v.needPrepareOnSurface, "prepares once valid surface size arrives");

  // 2. playByNextDecoder leaves out failing hardware codec and stops before leaving zero decoders
  v.renderView.available = true;
  PlaybackException hwErr = new PlaybackException(PlaybackException.ERROR_CODE_DECODING_FAILED,
    new MediaCodecDecoderException(new MediaCodecInfo("hw.avc")));
  check(v.playByNextDecoder(hwErr) && v.player.prepares == 2 && v.decoderResets == 1, "switches from hw.avc to sw.avc and re-prepares");
  PlaybackException swErr = new PlaybackException(PlaybackException.ERROR_CODE_DECODING_FAILED,
    new MediaCodecDecoderException(new MediaCodecInfo("sw.avc")));
  check(!v.playByNextDecoder(swErr) && v.player.prepares == 2, "refuses to leave out last remaining decoder");

  // 3. replaceFailedOriginal records failure, releases old player, reloads HLS alternatives, and restores position
  PlaybackException capErr = new PlaybackException(PlaybackException.ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES, null);
  check(v.replaceFailedOriginal(capErr), "replaces failed original with HLS alternatives");
  check(originalFailures.isRemembered("uid_4k"), "exceeds-capabilities failure remembered immediately");
  check(v.releaseCount == 1 && v.setVideoCalls == 1 && v.hasOriginalFailed && v.player.seeked == 4321L,
    "recreates player with hasOriginalFailed=true and seeks to saved position");
}
"""


def service_sort_pause_and_ghost_source() -> str:
    # BaseForegroundService start coalescing/callback chaining (addOrChainCallback) was the fork's and
    # went away with the upstream 1838 service; tests/test_foreground_notifications.py covers upstream's.
    # The account insertion sort moved to vkryl's Kotlin ArrayUtils in upstream 1838; see
    # test_account_sort_uses_non_throwing_insertion_sort.
    tdlib_pause = prod_block("telegram/Tdlib.java", "private boolean shouldPause ()")
    tdlib_send_opt = prod_block("telegram/Tdlib.java", "public boolean sendOptional (")
    tdlib_sched_res = prod_block("telegram/Tdlib.java", "private void scheduleConnectionResolver ()")
    tdlib_ghost_reset = prod_block("telegram/Tdlib.java", "private void resetGhostReadOperations ()")
    tdlib_ghost_enq = prod_block("telegram/Tdlib.java", "private void enqueueGhostReadOperation (")
    tdlib_ghost_fin = prod_block("telegram/Tdlib.java", "private void finishGhostReadOperation ()")
    return PRELUDE + """
interface ClientActor { void act(Client c); }
""" + """
@interface Status { int UNKNOWN = 0, UNAUTHORIZED = 1, READY = 2; }
static class TdApi {
  static class Object {}
  static class Function<R> extends Object {}
  static class SetAlarm extends Function<Object> {
    final double seconds; SetAlarm(double s) { seconds = s; }
  }
  static abstract class AuthorizationState { abstract int getConstructor(); }
  static class AuthorizationStateWaitPhoneNumber extends AuthorizationState {
    static final int CONSTRUCTOR = 1; int getConstructor() { return CONSTRUCTOR; }
  }
  static class AuthorizationStateWaitCode extends AuthorizationState {
    static final int CONSTRUCTOR = 2; int getConstructor() { return CONSTRUCTOR; }
  }
  static class AuthorizationStateReady extends AuthorizationState {
    static final int CONSTRUCTOR = 3; int getConstructor() { return CONSTRUCTOR; }
  }
}
static class Client {
  interface ResultHandler { void onResult(TdApi.Object o); }
  final List<TdApi.Function<?>> sent = new ArrayList<>();
  final List<ResultHandler> handlers = new ArrayList<>();
  void send(TdApi.Function<?> fn, ResultHandler h) { sent.add(fn); handlers.add(h); }
}
static abstract class CancellableRunnable implements Runnable {
  boolean isPending = true;
  public void cancel() { isPending = false; }
  public abstract void act();
  @Override public final void run() { if (isPending) act(); }
}
static class Settings { static final int PROXY_ID_NONE = -1; }
static class Options { boolean expectBlocking; }
static class AccountStub {
  boolean keepAlive; boolean registered = true;
  boolean keepAlive() { return keepAlive; }
  boolean isDeviceRegistered() { return registered; }
}
static final double CONNECTION_TIMEOUT_DIRECT = 5.0, CONNECTION_TIMEOUT_DIRECT_CENSORED = 8.0, CONNECTION_TIMEOUT_PROXY = 10.0;
boolean instancePaused, keepAliveFlag;
// Upstream 1838 shouldPause: an authorized account whose network is withheld pauses once pushes are done.
boolean isNetworkWithheld, haveDelayedNotifications, hasUnprocessedPushes;
boolean isAuthorized() { return authStatus == Status.READY; }
int authStatus = Status.READY, refCount, effectiveProxyId = Settings.PROXY_ID_NONE, resolvedIssues;
final Options options = new Options();
TdApi.AuthorizationState authorizationState = new TdApi.AuthorizationStateReady();
final AccountStub acc = new AccountStub();
Client activeClient;
CancellableRunnable connectionResolver;
private final Object ghostReadOperationLock = new Object();
private final ArrayDeque<Runnable> ghostReadOperations = new ArrayDeque<>();
private boolean ghostReadOperationActive;

int authorizationStatus() { return authStatus; }
boolean checkKeepAlive() { return keepAliveFlag; }
AccountStub account() { return acc; }
int getReferenceCount() { return refCount; }
boolean performOptional(ClientActor actor, Runnable ifPaused) {
  if (activeClient != null) { actor.act(activeClient); return true; }
  if (ifPaused != null) ifPaused.run();
  return false;
}
void cancelConnectionResolver() {
  if (connectionResolver != null) { connectionResolver.cancel(); connectionResolver = null; }
}
void resolveConnectionIssues(boolean force) { resolvedIssues++; }
""" + "\n".join([tdlib_pause, tdlib_send_opt, tdlib_sched_res, tdlib_ghost_reset, tdlib_ghost_enq, tdlib_ghost_fin]) + """
public static void main(String[] args) {
  // 3. Tdlib.shouldPause + sendOptional / scheduleConnectionResolver while paused vs active
  Harness td = new Harness();
  check(td.shouldPause(), "idle authorized background account should pause");
  td.authStatus = Status.UNAUTHORIZED;
  td.authorizationState = new TdApi.AuthorizationStateWaitCode();
  check(!td.shouldPause(), "account waiting for login code must not pause");
  td.authorizationState = new TdApi.AuthorizationStateWaitPhoneNumber();
  check(td.shouldPause(), "unstarted WaitPhoneNumber account may pause");

  td.activeClient = null; // paused
  td.scheduleConnectionResolver();
  check(td.resolvedIssues == 0, "scheduleConnectionResolver does not wake paused client");

  td.activeClient = new Client(); // awake
  td.scheduleConnectionResolver();
  check(td.activeClient.sent.size() == 1 && td.activeClient.sent.get(0) instanceof TdApi.SetAlarm, "SetAlarm sent when awake");
  td.cancelConnectionResolver(); // simulates pause/close cancelling pending resolver
  td.activeClient.handlers.get(0).onResult(new TdApi.Object());
  check(td.resolvedIssues == 0, "cancelled connectionResolver does not fire after pause");

  // 4. P2-2: resetGhostReadOperations on AuthorizationStateClosed unsticks stranded ghostReadOperationActive
  AtomicInteger ran = new AtomicInteger();
  td.enqueueGhostReadOperation(() -> ran.incrementAndGet()); // starts op 1, never calls finish (simulating dropped request on close)
  td.enqueueGhostReadOperation(() -> ran.addAndGet(10));     // queued behind op 1
  check(ran.get() == 1 && td.ghostReadOperationActive, "op 1 active before close");
  td.resetGhostReadOperations(); // called on AuthorizationStateClosed
  td.enqueueGhostReadOperation(() -> { ran.addAndGet(100); td.finishGhostReadOperation(); });
  check(ran.get() == 101 && !td.ghostReadOperationActive,
    "resetGhostReadOperations clears stranded active flag so resumed client runs new ghost read operations");
}
"""


class Upstream20261125RegressionTest(unittest.TestCase):
    def test_image_cache_size_invariance_and_ui_recycle_guard(self):
        r = run_java(image_cache_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_image_cache_dynamic_sizeof_breaks_lru(self):
        broken = image_cache_source().replace("return value.size;", "return CachedBitmap.getSize(value.bitmap);")
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_negative_image_cache_missing_recache_check_recycles_live_bitmap(self):
        broken = image_cache_source().replace("&& (current == null || current.bitmap != bitmap)", "")
        self.assertNotEqual(broken, image_cache_source())
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("re-cached bitmap must not be recycled", r.stderr)

    def test_negative_image_cache_size_without_null_guard(self):
        broken = image_cache_source().replace("if (bitmap == null || bitmap.isRecycled()) {", "if (bitmap.isRecycled()) {")
        self.assertNotEqual(broken, image_cache_source())
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("NullPointerException", r.stderr)

    def test_notification_summary_main_intent_topic_extra_and_limit_catch(self):
        r = run_java(notification_intent_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_notification_summary_without_zero_guard_opens_chat(self):
        style_text = (BASE / "telegram/TdlibNotificationStyle.java").read_text(encoding="utf-8")
        target = "singleChatId != 0 ? tdlib.settings().getLocalChatId(singleChatId) : 0"
        self.assertEqual(style_text.count(target), 1)
        r = run_java(notification_intent_source(style_text.replace(target, "tdlib.settings().getLocalChatId(singleChatId)")))
        self.assertNotEqual(r.returncode, 0)

    def test_negative_notification_zero_request_code_collides_across_notifications(self):
        broken = notification_intent_source().replace(
            "return newActivityIntent(\n      notificationId,\n      intent,",
            "return newActivityIntent(\n      0,\n      intent,",
        )
        self.assertNotEqual(broken, notification_intent_source())
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    # Upload key invariance (account + file id key kept after the remote id arrives) was the fork's
    # GifBridge.onLoad/onProgress; upstream 1838 keys by remote unique id and was taken wholesale.
    def test_gif_bridge_account_isolation_and_upload_key_invariance(self):
        r = run_java(gif_bridge_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_gif_bridge_file_id_only_leaks_across_accounts(self):
        broken = gif_bridge_source().replace("if (GifFile.accountId(record.getFile().tdlib()) == GifFile.accountId(tdlib)) {", "if (true) {")
        self.assertNotEqual(broken, gif_bridge_source())
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_two_pane_gesture_cancel_routes_to_active_target_pane(self):
        r = run_java(gesture_cancel_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_two_pane_gesture_cancel_primary_navigation_misses_left_pane(self):
        broken = gesture_cancel_source().replace("target().closePreview(0f);", "navigation.closePreview(0f);")
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_input_style_filter_finally_reset_and_datetime_span_roundtrip(self):
        r = run_java(input_and_datetime_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_set_input_without_finally_leaves_paste_guard_disabled(self):
        broken = input_and_datetime_source().replace(
            "    } finally {\n      this.isSettingText = false;\n    }",
            "    this.isSettingText = false;",
        ).replace("    try {\n", "")
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_negative_datetime_span_without_can_convert_loses_entity(self):
        broken = input_and_datetime_source().replace("return isDateTimeUrl(url) || Strings.isValidLink(url);", "return Strings.isValidLink(url);")
        self.assertNotEqual(broken, input_and_datetime_source())
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_uri_documents_nfkc_zwj_caching_and_de_fail_closed(self):
        r = run_java(uri_security_boundary_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_foreign_authority_data_column_query_detected(self):
        broken = uri_security_boundary_source().replace(
            'else if ("content".equalsIgnoreCase(uri.getScheme()) && "media".equalsIgnoreCase(uri.getAuthority()))',
            'else if ("content".equalsIgnoreCase(uri.getScheme()))',
        )
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_video_player_surface_wait_next_decoder_and_hls_fallback(self):
        r = run_java(video_player_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_negative_video_player_prepare_without_surface_check(self):
        broken = video_player_source().replace("if (renderView.isAvailable()) {", "if (true) {")
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_foreground_service_sort_pause_and_ghost_queue_reset(self):
        r = run_java(service_sort_pause_and_ghost_source())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_account_sort_uses_non_throwing_insertion_sort(self):
        manager = (BASE / "telegram/TdlibManager.java").read_text(encoding="utf-8")
        self.assertEqual(manager.count("ArrayUtils.insertionSort("), 2)
        self.assertNotIn("Collections.sort(accounts", manager)
        arrays = (BASE.parents[6] / "vkryl/core/src/main/java/me/vkryl/core/Arrays.kt").read_text(encoding="utf-8")
        body = arrays[arrays.index("fun <T> MutableList<T>.insertionSort("):]
        body = body[:body.index("\n}\n")]
        self.assertIn("while (j >= 0 && comparator.compare(this[j], item) > 0)", body)
        self.assertNotIn("sort(", body.split("\n", 1)[1])

    def test_negative_missing_ghost_queue_reset_strands_resumed_client(self):
        broken = service_sort_pause_and_ghost_source().replace("ghostReadOperationActive = false;", "")
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)

    def test_negative_should_pause_inverted_authorized_condition(self):
        broken = service_sort_pause_and_ghost_source().replace(
            "if (authorizationStatus == Status.UNAUTHORIZED &&",
            "if (authorizationStatus != Status.UNAUTHORIZED ||",
        )
        r = run_java(broken)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()

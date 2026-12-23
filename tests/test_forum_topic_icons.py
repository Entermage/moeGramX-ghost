"""Animated topic icons: what holds a decoder while the topic list, the tabs, the icon grid and a topic's header are used
and closed."""
import pathlib
import re
import unittest
import test_history_preview as base
from test_history_preview import method

JAVA = base.ROOT / 'app/src/main/java'
TOPICS = JAVA / 'moe/kirao/mgx/topics'

HARNESS = r'''
import java.util.*;

public class Harness {
  static int checks;
  static void check(boolean ok, String what) { checks++; if (!ok) throw new AssertionError(what); }

  // ---- the decoders: held by the loader for as long as a receiver didn't let go of them ----
  static class GifFile {
    static class OptimizationMode { static final int STICKER_PREVIEW = 1, EMOJI_PREVIEW = 2; }
    final long id; final int mode; boolean playOnce, looped = true, keepsFrames;
    GifFile(long id, int mode) { this.id = id; this.mode = mode; }
    void setPlayOnce(boolean v) { playOnce = v; } void setLooped(boolean v) { looped = v; }
    int getOptimizationMode() { return mode; } void setKeepsFrameCache(boolean v) { keepsFrames = v; }
  }
  static class ImageFile {}
  static final Set<GifReceiver> live = Collections.newSetFromMap(new IdentityHashMap<>());
  static int loads;
  static class GifReceiver {
    GifFile file, cachedFile; boolean isDetached;
    GifReceiver(View v) {}
    void requestFile(GifFile f) {
      if (isDetached) { cachedFile = f; return; }
      file = f; live.remove(this); if (f != null) { live.add(this); loads++; }
    }
    void detach() { if (!isDetached) { cachedFile = file; requestFile(null); isDetached = true; } }
    void attach() { if (isDetached) { isDetached = false; GifFile f = cachedFile; cachedFile = null; requestFile(f); } }
    void destroy() { if (isDetached) cachedFile = null; else requestFile(null); }
  }
  static class ImageReceiver { ImageReceiver(View v, int r) {} void requestFile(ImageFile f) {} void attach() {} void detach() {} void destroy() {} }
  static class ComplexReceiver { boolean destroyed; void attach() {} void detach() {} void clear() {} void performDestroy() { destroyed = true; } }

  static class R { static class drawable { static final int baseline_premium_star_28 = 1; } }
  static class Drawable { Drawable mutate() { return this; } }
  static class Drawables { static Drawable get(int id) { return new Drawable(); } }
  static class AnimatedEmojiDrawable implements Destroyable {
    final ImageReceiver imageReceiver; final GifReceiver gifReceiver; Drawable drawable;
    AnimatedEmojiDrawable(View v) { imageReceiver = new ImageReceiver(v, 0); gifReceiver = new GifReceiver(v); }
    DRAWABLE_METHODS
  }

  static class TdApi {
    static class Sticker { long id; Object fullType; Sticker(long id) { this.id = id; } }
    static class ForumTopicIcon { long customEmojiId; }
    static class ForumTopicInfo { ForumTopicIcon icon = new ForumTopicIcon(); boolean isGeneral; ForumTopicInfo(long id) { icon.customEmojiId = id; } }
  }
  static class TGStickerObj {
    final long id; int mode = GifFile.OptimizationMode.STICKER_PREVIEW;
    TGStickerObj(Tdlib t, TdApi.Sticker s, String emoji, Object type) { id = s.id; }
    TGStickerObj setPreviewOptimizationMode(int mode) { this.mode = mode; return this; }
    boolean isDefaultPremiumStar() { return false; } ImageFile getImage() { return new ImageFile(); }
    GifFile getPreviewAnimation() { return new GifFile(id, mode); }
  }
  static class Tdlib {
    static class Entry { TdApi.Sticker value; }
    interface Watcher { void onLoaded(Entry e, boolean inPlace); }
    boolean known = true; final List<Runnable> answers = new ArrayList<>(), posted = new ArrayList<>();
    Tdlib emoji() { return this; } Tdlib ui() { return this; }
    void findOrRequest(long id, Watcher w) {
      Entry e = new Entry(); e.value = new TdApi.Sticker(id);
      if (known) w.onLoaded(e, true); else answers.add(() -> w.onLoaded(e, false));
    }
    void post(Runnable r) { posted.add(r); }
    void answer() { answers.forEach(Runnable::run); answers.clear(); posted.forEach(Runnable::run); posted.clear(); }
  }

  // ---- views ----
  interface Destroyable { void performDestroy(); }
  interface WebViewHolder { void destroyWebView(); }
  static class View {
    int getMeasuredWidth() { return 100; } void invalidate() {}
    protected void onAttachedToWindow() {} protected void onDetachedFromWindow() {}
  }
  static class SparseBooleanArray { final TreeSet<Integer> keys = new TreeSet<>(); void put(int k, boolean v) { keys.add(k); } int size() { return keys.size(); } int keyAt(int i) { return new ArrayList<>(keys).get(i); } }
  static class LinearLayoutManager { boolean prefetch = true; boolean isItemPrefetchEnabled() { return prefetch; } void setItemPrefetchEnabled(boolean v) { prefetch = v; } }

  /** What RecyclerView tells of its rows: on and off the screen, recycled; nothing when the whole list leaves the window. */
  static class RecyclerView extends View {
    static class Holder { final View itemView; int position; Holder(View v) { itemView = v; } }
    static abstract class Adapter<T> {
      abstract int getItemCount(); int getItemViewType(int position) { return 0; }
      abstract Holder create(); abstract void bind(Holder h, int position);
      public void onViewAttachedToWindow(Holder h) {} public void onViewDetachedFromWindow(Holder h) {} public void onViewRecycled(Holder h) {}
    }
    interface RecyclerListener { void onViewRecycled(Holder h); }
    static class RecycledViewPool { final ArrayDeque<Holder> holders = new ArrayDeque<>(); Holder getRecycledView(int type) { return holders.poll(); } }
    final LinearLayoutManager manager = new LinearLayoutManager(); final RecycledViewPool pool = new RecycledViewPool();
    final List<Holder> children = new ArrayList<>(), cached = new ArrayList<>(); final List<RecyclerListener> listeners = new ArrayList<>();
    Adapter<Holder> adapter; int cacheSize = 2; boolean inWindow = true;
    LinearLayoutManager getLayoutManager() { return manager; } RecycledViewPool getRecycledViewPool() { return pool; } Adapter<?> getAdapter() { return adapter; }
    int getChildCount() { return children.size(); } View getChildAt(int i) { return children.get(i).itemView; }
    void addRecyclerListener(RecyclerListener l) { listeners.add(l); } void removeRecyclerListener(RecyclerListener l) { listeners.remove(l); }
    void setItemViewCacheSize(int size) { cacheSize = size; trim(); }
    void trim() { while (cached.size() > cacheSize) recycle(cached.remove(0)); }
    void recycle(Holder h) { for (RecyclerListener l : listeners) l.onViewRecycled(h); adapter.onViewRecycled(h); if (pool.holders.size() < 5) pool.holders.add(h); /* else dropped */ }
    Holder obtain(int position) {
      for (Holder h : cached) if (h.position == position) { cached.remove(h); return h; }
      Holder h = pool.getRecycledView(0); if (h == null) h = adapter.create();
      h.position = position; adapter.bind(h, position); return h;
    }
    void show(int from, int count) {
      for (Holder h : new ArrayList<>(children)) if (h.position < from || h.position >= from + count) {
        children.remove(h); adapter.onViewDetachedFromWindow(h); if (inWindow) h.itemView.onDetachedFromWindow(); cached.add(h); trim();
      }
      for (int i = from; i < from + count; i++) {
        int position = i; if (children.stream().anyMatch(h -> h.position == position)) continue;
        Holder h = obtain(i); children.add(h); if (inWindow) h.itemView.onAttachedToWindow(); adapter.onViewAttachedToWindow(h);
      }
    }
    void prefetch(int position) { cached.add(obtain(position)); trim(); }
    /** With stable ids the same views are bound to the same rows. */
    void notifyDataSetChanged() { for (Holder h : children) adapter.bind(h, h.position); }
    void setInWindow(boolean v) { if (inWindow != v) { inWindow = v; for (Holder h : children) if (v) h.itemView.onAttachedToWindow(); else h.itemView.onDetachedFromWindow(); } }
    void removeAllViewsInLayout() { for (Holder h : children) if (inWindow) h.itemView.onDetachedFromWindow(); children.clear(); }
  }
  static class Views {
    static final int DEFAULT_ITEM_VIEW_CACHE_SIZE = 2;
    VIEWS_METHODS
  }

  // ---- topic list ----
  static class Text { void requestMedia(ComplexReceiver r) {} }
  static class TGForumTopic {
    final long icon; final Set<ForumTopicView> views = new HashSet<>(); TGForumTopic(long icon) { this.icon = icon; }
    void attachToView(ForumTopicView v) { views.add(v); } void detachFromView(ForumTopicView v) { views.remove(v); }
    boolean checkLayout(int w) { return false; } Text getText() { return null; } long getIconCustomEmojiId() { return icon; }
  }
  static class SparseDrawableView extends View {}
  ROW_CLASS
    final Tdlib tdlib; final ComplexReceiver textMediaReceiver = new ComplexReceiver();
    TGForumTopic topic; AnimatedEmojiDrawable emojiIcon; long emojiIconId; boolean isAttached;
    ForumTopicView(Tdlib t) { tdlib = t; }
    ROW_METHODS
  }
  static class Topics extends RecyclerView.Adapter<RecyclerView.Holder> {
    final Tdlib tdlib; final List<TGForumTopic> rows = new ArrayList<>();
    Topics(Tdlib t, int count) { tdlib = t; for (int i = 0; i < count; i++) rows.add(new TGForumTopic(1000 + i)); }
    int getItemCount() { return rows.size(); }
    RecyclerView.Holder create() { return new RecyclerView.Holder(new ForumTopicView(tdlib)); }
    void bind(RecyclerView.Holder h, int position) { ((ForumTopicView) h.itemView).setTopic(rows.get(position)); }
    ROW_CALLBACKS
  }

  // ---- tabs ----
  static class ForumTabsView extends RecyclerView {
    Object list; long chatId = 1; void stopListening() {}
    TABS_DESTROY
    static class TabView extends View {
      final Tdlib tdlib; AnimatedEmojiDrawable emoji; long emojiId; boolean isAttached; TabView(Tdlib t) { tdlib = t; }
      TAB_METHODS
    }
    static class Tabs extends RecyclerView.Adapter<RecyclerView.Holder> {
      final Tdlib tdlib; Tabs(Tdlib t) { tdlib = t; } int getItemCount() { return 40; }
      RecyclerView.Holder create() { return new RecyclerView.Holder(new TabView(tdlib)); }
      void bind(RecyclerView.Holder h, int position) { ((TabView) h.itemView).setEmoji(1000 + position); }
      TAB_CALLBACKS
    }
  }

  // ---- icons to choose from ----
  ICON_CLASS
    final Tdlib tdlib; AnimatedEmojiDrawable emoji; long emojiId; boolean isAttached; IconView(Tdlib t) { tdlib = t; }
    ICON_METHODS
  }
  static class Icons extends RecyclerView.Adapter<RecyclerView.Holder> {
    final Tdlib tdlib; Icons(Tdlib t) { tdlib = t; } int getItemCount() { return 40; }
    RecyclerView.Holder create() { return new RecyclerView.Holder(new IconView(tdlib)); }
    void bind(RecyclerView.Holder h, int position) { ((IconView) h.itemView).setEmoji(1000 + position, new TdApi.Sticker(1000 + position)); }
    ICON_CALLBACKS
  }

  // ---- beside the title of a topic's chat ----
  static class ForumTopicIconDrawable { ForumTopicIconDrawable(TdApi.ForumTopicInfo i) {} ForumTopicIconDrawable(boolean g, int color, String name) {} }
  static class ComplexHeaderView extends View {
    TopicHeaderIcon listener; Object avatar; boolean inWindow;
    boolean isAttachedToWindow() { return inWindow; } void xgramSetAvatarDrawable(Object d) { avatar = d; }
    void addOnAttachStateChangeListener(TopicHeaderIcon l) { listener = l; } void removeOnAttachStateChangeListener(TopicHeaderIcon l) { listener = null; }
    void setInWindow(boolean v) { inWindow = v; if (listener != null) { if (v) listener.onViewAttachedToWindow(this); else listener.onViewDetachedFromWindow(this); } }
  }
  static class TopicHeaderIcon implements Destroyable {
    final ComplexHeaderView cell; boolean active; long emojiId; AnimatedEmojiDrawable emoji;
    TopicHeaderIcon(ComplexHeaderView c) { cell = c; c.addOnAttachStateChangeListener(this); }
    HEADER_METHODS
  }

  static void sizes(int mode) { for (GifReceiver r : live) check(r.file.mode == mode, "an icon decoded at the size of a sticker"); }

  static void rows() {
    for (int covered = 0; covered < 2; covered++) {
      Tdlib t = new Tdlib(); RecyclerView v = new RecyclerView(); Topics a = new Topics(t, 40); v.adapter = a; loads = 0;
      v.show(0, 10);
      check(live.size() == 10 && loads == 10, "one decoder for each row on screen, " + live.size());
      sizes(GifFile.OptimizationMode.EMOJI_PREVIEW);
      for (GifReceiver r : live) check(r.file.playOnce && !r.file.looped && r.file.keepsFrames, "an icon of the list plays once, and its frames wait for the next opening");
      v.prefetch(10); check(live.size() == 10, "a prefetched row decodes ahead");
      v.show(3, 10); v.show(12, 10); v.show(4, 10);
      check(live.size() == 10, "rows off the screen keep their decoders, " + live.size());
      // Under a chat and back: the list leaves the window as a whole, its rows stay as they are.
      int before = loads; Set<GifReceiver> shown = new HashSet<>(live);
      v.setInWindow(false); v.notifyDataSetChanged(); v.setInWindow(true); v.notifyDataSetChanged();
      check(loads == before && live.equals(shown), "the icons play again on the way back");
      if (covered == 1) v.setInWindow(false);
      List<View> rows = new ArrayList<>(); for (int i = 0; i < v.getChildCount(); i++) rows.add(v.getChildAt(i));
      v.prefetch(30);
      Views.destroyRecyclerView(v);
      check(live.isEmpty(), "a closed topic list keeps " + live.size() + " icons decoded");
      for (TGForumTopic row : a.rows) check(row.views.isEmpty(), "a topic keeps the view of a closed list");
      for (View row : rows) check(((ForumTopicView) row).textMediaReceiver.destroyed, "emoji of the text kept");
      Views.destroyRecyclerView(v); for (View row : rows) ((ForumTopicView) row).performDestroy();
      check(live.isEmpty() && loads == before, "destroyed twice");
    }
    // The sticker comes after the list was closed.
    Tdlib t = new Tdlib(); t.known = false; RecyclerView v = new RecyclerView(); v.adapter = new Topics(t, 40); v.show(0, 10);
    check(t.answers.size() == 10 && live.isEmpty(), "asked for"); t.answer(); check(live.size() == 10, "late stickers show");
    v.show(20, 10); check(live.isEmpty() && t.answers.size() == 10, "others asked for");
    for (Runnable r : t.answers) r.run(); t.answers.clear();
    Views.destroyRecyclerView(v); int before = loads; t.answer();
    check(live.isEmpty() && loads == before, "a sticker that came late is decoded for a closed list");
  }

  static void tabs() {
    Tdlib t = new Tdlib(); ForumTabsView v = new ForumTabsView(); v.adapter = new ForumTabsView.Tabs(t); loads = 0;
    v.show(0, 8); check(live.size() == 8 && loads == 8, "one decoder for each tab on screen"); sizes(GifFile.OptimizationMode.EMOJI_PREVIEW);
    v.prefetch(9); v.show(4, 8); v.show(20, 8); check(live.size() == 8, "tabs off the screen keep their decoders, " + live.size());
    int before = loads; v.setInWindow(false); v.setInWindow(true); v.notifyDataSetChanged(); check(loads == before, "the icons play again on the way back");
    v.performDestroy(); check(live.isEmpty(), "closed tabs keep " + live.size() + " icons decoded");
    t = new Tdlib(); t.known = false; v = new ForumTabsView(); v.adapter = new ForumTabsView.Tabs(t); v.show(0, 8);
    v.performDestroy(); before = loads; t.answer(); check(live.isEmpty() && loads == before, "a sticker that came late is decoded for closed tabs");
  }

  static void icons() {
    Tdlib t = new Tdlib(); RecyclerView v = new RecyclerView(); v.adapter = new Icons(t); loads = 0;
    v.show(0, 16); v.prefetch(16); v.prefetch(17); check(live.size() == 18, "icons ahead of the scroll load at once");
    // Further ahead, then back: the pool has no room for all of them.
    v.setItemViewCacheSize(12); for (int i = 18; i < 28; i++) v.prefetch(i); v.setItemViewCacheSize(2); check(live.size() == 18, "icons that never got on screen keep their decoders, " + live.size());
    int before = loads; Views.destroyRecyclerView(v); check(live.isEmpty(), "a closed icon grid keeps " + live.size() + " icons decoded"); check(loads == before, "loaded while closing");
    // The icon beside the name, one of all custom emoji.
    t.known = false; IconView preview = new IconView(t); preview.onAttachedToWindow(); preview.setEmoji(5, null); preview.performDestroy(); t.answer();
    check(live.isEmpty(), "a sticker that came late is decoded for a closed editor");
  }

  static void header() {
    Tdlib t = new Tdlib(); ComplexHeaderView cell = new ComplexHeaderView(); TopicHeaderIcon icon = new TopicHeaderIcon(cell);
    icon.set(t, new TdApi.ForumTopicInfo(7)); check(live.isEmpty(), "decoded for a header that isn't on screen");
    cell.setInWindow(true); check(live.size() == 1 && cell.avatar == icon.emoji, "the topic's icon in the header");
    int before = loads; icon.set(t, new TdApi.ForumTopicInfo(7)); check(loads == before && cell.avatar == icon.emoji, "the same icon plays again");
    icon.set(t, new TdApi.ForumTopicInfo(8)); check(live.size() == 1, "the icon before it stays decoded");
    cell.setInWindow(false); check(live.isEmpty(), "decoded under another screen"); cell.setInWindow(true); check(live.size() == 1, "gone on the way back");
    icon.performDestroy(); check(live.isEmpty() && cell.avatar == null && cell.listener == null, "a closed header keeps its icon decoded");
    icon = new TopicHeaderIcon(cell); t.known = false; icon.set(t, new TdApi.ForumTopicInfo(9)); icon.performDestroy(); before = loads; t.answer();
    check(live.isEmpty() && loads == before, "a sticker that came late is decoded for a closed header");
  }

  public static void main(String[] args) {
    rows(); tabs(); icons(); header();
    System.out.println("Topic icons: " + checks + " checks passed");
  }
}
'''

FRAME_FILES = r'''
import java.io.File;
import java.util.*;

public class Harness {
  static class TimeUnit { static final TimeUnit MINUTES = new TimeUnit(); long toMillis(long v) { return v * 60000; } }
  static class SystemClock { static long uptimeMillis() { return 1000; } }
  static class OptimizationMode { static final int NONE = 0, STICKER_PREVIEW = 1, EMOJI = 2, EMOJI_PREVIEW = 3; }
  static class GifFile {
    int optimizationMode; boolean keepsFrameCache;
    FILE_METHODS
    int getFitzpatrickType() { return 0; }
  }
  static class Handler { void removeCallbacks(Runnable r) {} }
  static class GcThread { int gcs; void post(Runnable r, long delay) { if (delay > 0) gcs++; else r.run(); } Handler getHandler() { return new Handler(); } }
  static class LottieCache {
    static final LottieCache instance = new LottieCache(); static LottieCache instance() { return instance; }
    static final long KEPT_FILES_LIFETIME_MS = TimeUnit.MINUTES.toMillis(30);
    final GcThread gcThread = new GcThread(); final Runnable gcRunnable = () -> {}; long scheduledAt; int checked;
    void checkFile(GifFile f, File cacheFile, boolean optimize, int size, int fitz) { checked++; if (optimize) cacheFile.delete(); }
    CACHE_METHODS
  }
  static class N {
    static boolean errors; static void cancelLottieDecoder(long p) {} static boolean destroyLottieDecoder(long p) { return errors; } static void destroyDecoder(long p) {}
  }
  long nativePtr = 1; boolean isLottie = true; final Object nativeSync = new Object(); File lottieCacheFile; int lottieCacheFileSize = 105; GifFile file = new GifFile();
  DESTROY

  static boolean left(int mode, boolean keep, boolean errors, boolean restart) throws Exception {
    Harness h = new Harness(); h.file.optimizationMode = mode; h.file.setKeepsFrameCache(keep); N.errors = errors;
    h.lottieCacheFile = File.createTempFile("frames", null);
    h.destroyDecoder(restart); boolean exists = h.lottieCacheFile.exists(); h.lottieCacheFile.delete();
    if (h.nativePtr != 0) throw new AssertionError("decoder kept");
    return exists;
  }
  static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
  public static void main(String[] args) throws Exception {
    LottieCache c = LottieCache.instance;
    check(!left(OptimizationMode.EMOJI_PREVIEW, false, false, false) && !left(OptimizationMode.STICKER_PREVIEW, false, false, false) && c.gcThread.gcs == 0, "a file used once is kept");
    check(left(OptimizationMode.EMOJI_PREVIEW, true, false, false), "the frames of an icon are made again");
    check(left(OptimizationMode.EMOJI_PREVIEW, true, false, false) && c.gcThread.gcs == 1, "nothing deletes the kept files later, or each asks for it");
    check(!left(OptimizationMode.EMOJI_PREVIEW, true, true, false), "a file with errors is kept");
    check(!left(OptimizationMode.EMOJI_PREVIEW, true, false, true), "another file at the same path would read the old frames");
    int before = c.checked; check(left(OptimizationMode.NONE, true, false, false) && c.checked == before + 1, "the time of a sticker's file isn't checked");
  }
}
'''


def read(path):
    return path.read_text(encoding='utf-8')


def methods(source, *signatures):
    return '\n'.join(re.sub(r'@(?:NonNull|Nullable) ', '', method(source, signature)) for signature in signatures)


class ForumTopicIconsTest(unittest.TestCase):
    run_java = base.HistoryPreviewTest.run_java

    def run_harness(self, *changes):
        source = {name: read(TOPICS / (name + '.java')) for name in
                  ('ForumTopicView', 'ForumTopicsController', 'ForumTabsView', 'ForumTopicEditController', 'TopicHeaderIcon')}
        for name, old, new in changes:
            self.assertEqual(source[name].count(old), 1, old)
            source[name] = source[name].replace(old, new)
        row, screen, tabs, editor, header = source.values()
        callbacks = [f'public void {name} (@NonNull Holder holder)' for name in ('onViewAttachedToWindow', 'onViewDetachedFromWindow', 'onViewRecycled')]
        holder = lambda code: code.replace('(Holder holder)', '(RecyclerView.Holder holder)')
        tab = tabs[tabs.index('class TabView'):]
        icon = editor[editor.index('class IconView'):]
        views = methods(read(JAVA / 'org/thunderdog/challegram/tool/Views.java'), 'public static void destroyRecyclerView (', 'private static void destroyItemView (')
        parts = {
            'DRAWABLE_METHODS': methods(read(JAVA / 'org/thunderdog/challegram/component/emoji/AnimatedEmojiDrawable.java'),
                                        'public void setSticker (', 'public void attach ()', 'public void detach ()', 'public void performDestroy ()'),
            'VIEWS_METHODS': views.replace('RecyclerView.ViewHolder', 'RecyclerView.Holder'),
            'ROW_CLASS': 'static ' + re.search(r'final class ForumTopicView .*\{', row).group(),
            'ROW_METHODS': methods(row, 'public void setTopic (', 'private void requestContent ()', 'private void requestEmojiIcon (', 'public void attach ()',
                                   'public void detach ()', 'public void performDestroy ()'),
            'ROW_CALLBACKS': holder(methods(screen, *callbacks)),
            'TABS_DESTROY': methods(tabs, 'public void performDestroy ()'),
            'TAB_METHODS': methods(tab, 'private void setEmoji (', 'void attach ()', 'void detach ()', 'void performDestroy ()'),
            'TAB_CALLBACKS': holder(methods(tabs, *callbacks[:2])),
            'ICON_CLASS': 'static final class IconView extends View {',
            'ICON_METHODS': methods(icon, 'void setEmoji (', 'private void setEmojiSticker (', 'protected void onAttachedToWindow ()', 'protected void onDetachedFromWindow ()',
                                    'void performDestroy ()'),
            'ICON_CALLBACKS': holder(methods(editor, callbacks[2])),
            'HEADER_METHODS': methods(header, 'public void set (', 'public void clear ()', 'private void destroyEmoji ()', 'public void onViewAttachedToWindow (',
                                      'public void onViewDetachedFromWindow (', 'public void performDestroy ()'),
        }
        harness = HARNESS
        for place, code in parts.items():
            harness = harness.replace(place, code)
        return self.run_java({'Harness.java': harness})

    def rejected(self, message, *change):
        result = self.run_harness(change)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stderr, message)

    def test_production(self):
        result = self.run_harness()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('checks passed', result.stdout)

    def run_frame_files(self, old='', new=''):
        actor = read(JAVA / 'org/thunderdog/challegram/loader/gif/GifActor.java')
        file = read(JAVA / 'org/thunderdog/challegram/loader/gif/GifFile.java')
        cache = read(JAVA / 'org/thunderdog/challegram/loader/gif/LottieCache.java')
        destroy = method(actor, 'private void destroyDecoder (boolean restart)')
        self.assertIn(old, destroy)
        return self.run_java({'Harness.java': FRAME_FILES.replace('DESTROY', destroy.replace(old, new) if old else destroy)
            .replace('FILE_METHODS', methods(file, 'public boolean isOneTimeCache ()', 'public void setKeepsFrameCache (', 'public boolean keepsFrameCache ()'))
            .replace('CACHE_METHODS', methods(cache, 'public void onFileKept ()', 'private void scheduleGc (', 'private void cancelScheduledGc ()'))})

    def test_files_with_frames(self):
        result = self.run_frame_files()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_file_with_errors_kept(self):
        result = self.run_frame_files(' && !deleteLottieCacheFile) {\n            LottieCache.instance().onFileKept', ') {\n            LottieCache.instance().onFileKept')
        self.assertIn('a file with errors is kept', result.stderr)

    def test_negative_rows_not_destroyed(self):
        self.rejected('a closed topic list keeps 10 icons decoded',
                      'ForumTopicView', 'extends SparseDrawableView implements Destroyable', 'extends SparseDrawableView')

    def test_negative_grid_icons_dropped_by_the_pool(self):
        self.rejected('never got on screen keep their decoders, 28',
                      'ForumTopicEditController', '        ((IconView) holder.itemView).performDestroy();\n', '')

    def test_negative_late_sticker_of_the_editor(self):
        self.rejected('came late is decoded for a closed editor',
                      'ForumTopicEditController', 'if (this.emojiId == emojiId && emoji == null && entry.value != null) {', 'if (emoji == null && entry.value != null) {')

    def test_negative_header_not_destroyed(self):
        self.rejected('the icon before it stays decoded', 'TopicHeaderIcon', '      emoji.performDestroy();\n', '')

    def test_owners_close_the_header_icon_and_the_tabs(self):
        for name, first, closed in (('MessagesController', 'xgramCancelTopicRefresh();', ('xgramTopicIcon', 'xgramTabs', 'xgramSideTabs')),
                                    ('ProfileController', 'moe.kirao.mgx.topics.ForumRequests.cancel(tdlib, this);', ('xgramTopicIcon',))):
            destroy = method(read(JAVA / f'org/thunderdog/challegram/ui/{name}.java'), '  public void destroy () {\n    ' + first)
            for field in closed:
                self.assertIn(field + '.performDestroy();', destroy)
        destroy = method(read(JAVA / 'org/thunderdog/challegram/ui/RecyclerViewController.java'), '  public void destroy () {')
        self.assertIn('Views.destroyRecyclerView(recyclerView);', destroy)
        self.assertIn('super.destroy();', method(read(TOPICS / 'ForumTopicsController.java'), '  public void destroy () {'))

    def test_negative_tabs_not_destroyed(self):
        self.rejected('closed tabs keep 8 icons decoded', 'ForumTabsView', '((TabView) view).performDestroy();', '')

    def test_negative_late_sticker(self):
        self.rejected('came late is decoded for a closed list',
                      'ForumTopicView', 'if (emojiIconId != customEmojiId || emojiIcon != null || entry.value == null) {', 'if (emojiIcon != null || entry.value == null) {')

    def test_negative_prefetched_row(self):
        self.rejected('a prefetched row decodes ahead', 'ForumTopicView', 'if (!isAttached) drawable.detach();', '')

    def test_negative_size(self):
        for name in ('ForumTopicView', 'ForumTabsView'):
            self.rejected('decoded at the size of a sticker', name, '.setPreviewOptimizationMode(GifFile.OptimizationMode.EMOJI_PREVIEW)', '')

    def test_size_of_the_header_icon(self):
        # As big as a chat photo: it stays a sticker.
        self.assertNotIn('EMOJI_PREVIEW', read(TOPICS / 'TopicHeaderIcon.java'))


if __name__ == '__main__':
    unittest.main()

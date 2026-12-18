"""Regression tests for Save GIF and saved GIF list refresh, running extracted production methods on the JVM.

Covers:
* EmojiMediaListController: reloading saved GIFs even when gifsView is null, coalescing updates while loading,
  recovering from TdApi.Error, and invalidating flow layout / item decorations on update.
* TdlibUi.saveGifs: suppressing success toasts when all requests fail and reporting the actual saved count.
* NewFlowLayoutManager: recomputing cached spans when adapter items change without changing item count.
* Wiring checks in TdlibListeners, MessageView, MessagesController, and MediaViewController.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_history_preview import method

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "app/src/main/java/org/thunderdog/challegram"


def run_java(sources, main, *args):
    with tempfile.TemporaryDirectory(prefix="save-gif-") as tmp:
        root = Path(tmp) / "src"
        for name, text in sources.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        classes = Path(tmp) / "classes"
        subprocess.run(
            ["javac", "-nowarn", "-d", str(classes), *map(str, root.rglob("*.java"))],
            check=True,
        )
        return subprocess.run(
            ["java", "-cp", str(classes), main, *args],
            capture_output=True,
            text=True,
        )


EMOJI_GIF_HARNESS = r'''
import java.util.*;

public class EmojiGifHarness {
  static final int SECTION_GIFS = 1;

  static class TdApi {
    static class Object {
      final int ctor;
      Object (int ctor) { this.ctor = ctor; }
      int getConstructor () { return ctor; }
    }
    static class Animation {
      final int id;
      Animation (int id) { this.id = id; }
    }
    static class Animations extends Object {
      static final int CONSTRUCTOR = 1;
      final Animation[] animations;
      Animations (Animation... animations) { super(CONSTRUCTOR); this.animations = animations; }
    }
    static class Error extends Object {
      static final int CONSTRUCTOR = 2;
      final String message;
      Error (String message) { super(CONSTRUCTOR); this.message = message; }
    }
    static class GetSavedAnimations {}
  }

  interface ResultHandler { void onResult (TdApi.Object result); }

  static class Client {
    final Deque<ResultHandler> pending = new ArrayDeque<>();
    int requestCount;
    void send (TdApi.GetSavedAnimations fn, ResultHandler handler) {
      requestCount++;
      pending.addLast(handler);
    }
  }

  static class Listeners {
    int subscribeCount;
    void subscribeForAnimationsUpdates (Object listener) { subscribeCount++; }
  }

  static class Tdlib {
    final Client c = new Client();
    final Listeners l = new Listeners();
    Client client () { return c; }
    Listeners listeners () { return l; }
  }

  static class TGGif {
    final int id;
    TGGif (Tdlib tdlib, TdApi.Animation a) { this.id = a.id; }
    int getId () { return id; }
  }

  static class UI {
    static int errorCount;
    static void showError (TdApi.Object obj) { errorCount++; }
  }

  static class NewFlowLayoutManager {
    int invalidateCount;
    void invalidateLayout () { invalidateCount++; }
  }

  static class RecyclerView {
    final NewFlowLayoutManager lm = new NewFlowLayoutManager();
    int invalidateDecorationsCount;
    Object getLayoutManager () { return lm; }
    void invalidateItemDecorations () { invalidateDecorationsCount++; }
  }

  static class MediaGifsAdapter {
    ArrayList<TGGif> items;
    int setCalls;
    boolean setGIFs (ArrayList<TGGif> gifs) {
      setCalls++;
      int oldCount = items != null ? items.size() : 0;
      int newCount = gifs != null ? gifs.size() : 0;
      if (oldCount == newCount) {
        if (newCount == 0) return false;
        boolean diff = false;
        for (int i = 0; i < newCount; i++) {
          if (gifs.get(i).getId() != items.get(i).getId()) {
            diff = true;
            break;
          }
        }
        if (!diff) return false;
      }
      items = gifs;
      return true;
    }
  }

  static class ContentView {
    int currentSection = 0;
    boolean canChangeSection () { return true; }
    boolean changeSection (int section, boolean a, int b) { currentSection = section; return true; }
    int getCurrentSection () { return currentSection; }
  }

  final Tdlib tdlib = new Tdlib();
  final MediaGifsAdapter gifsAdapter = new MediaGifsAdapter();
  final ContentView contentView = new ContentView();
  RecyclerView gifsView;
  int showStickersCalls;
  boolean destroyed;

  void runOnUiThreadOptional (Runnable r) {
    if (!destroyed) r.run();
  }

  void initGIFs () {
    if (gifsView == null) {
      gifsView = new RecyclerView();
    }
  }

  void showStickers () {
    showStickersCalls++;
    contentView.currentSection = 0;
  }

  private boolean loadingGIFs;
  private boolean pendingReloadGIFs;
  private ArrayList<TGGif> gifs;

  /* ON_SAVED_ANIMATIONS_UPDATED */
  /* LOAD_GIFS */
  /* SET_GIFS */
  /* SHOW_GIFS */

  static void assertEq (int actual, int expected, String msg) {
    if (actual != expected) {
      throw new AssertionError(msg + ": expected " + expected + ", got " + actual);
    }
  }

  static void assertTrue (boolean cond, String msg) {
    if (!cond) {
      throw new AssertionError(msg);
    }
  }

  public static void main (String[] args) {
    // 1. Empty saved GIFs with gifsView == null -> Save GIF arrives -> must reload and allow showGIFs()
    EmojiGifHarness h = new EmojiGifHarness();
    h.loadGIFs();
    assertEq(h.tdlib.c.requestCount, 1, "initial load");
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Animations());
    assertTrue(h.gifsView == null, "gifsView initially null");
    assertTrue(!h.showGIFs(), "empty list should not open GIF tab");

    h.onSavedAnimationsUpdated(new int[] { 101 });
    assertEq(h.tdlib.c.requestCount, 2, "must reload even when gifsView is null");
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Animations(new TdApi.Animation(101)));
    assertEq(h.gifs.size(), 1, "new GIF must be cached");
    assertEq(h.gifs.get(0).getId(), 101, "new GIF id");
    assertTrue(h.showGIFs(), "showGIFs must succeed after saving first GIF");
    assertTrue(h.gifsView != null, "gifsView initialized on showGIFs");

    // 2. Concurrent update while loading -> coalesced into pendingReloadGIFs
    h.onSavedAnimationsUpdated(new int[] { 202, 101 });
    assertEq(h.tdlib.c.requestCount, 3, "reload started");
    h.onSavedAnimationsUpdated(new int[] { 303, 202, 101 });
    assertEq(h.tdlib.c.requestCount, 3, "second update waits while loading");
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Animations(new TdApi.Animation(202), new TdApi.Animation(101)));
    assertEq(h.tdlib.c.requestCount, 4, "pending reload fires after first finishes");
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Animations(new TdApi.Animation(303), new TdApi.Animation(202), new TdApi.Animation(101)));
    assertEq(h.gifs.size(), 3, "coalesced latest GIF list applied");
    assertEq(h.gifs.get(0).getId(), 303, "latest top GIF");

    // 3. Same-count reorder invalidates layout manager and decorations
    int prevInv = h.gifsView.lm.invalidateCount;
    int prevDec = h.gifsView.invalidateDecorationsCount;
    h.onSavedAnimationsUpdated(new int[] { 101, 303, 202 });
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Animations(new TdApi.Animation(101), new TdApi.Animation(303), new TdApi.Animation(202)));
    assertTrue(h.gifsView.lm.invalidateCount > prevInv, "same-count reorder must invalidate layout");
    assertTrue(h.gifsView.invalidateDecorationsCount > prevDec, "same-count reorder must invalidate decorations");

    // 4. Error must reset loadingGIFs and honor pending reload
    UI.errorCount = 0;
    h.onSavedAnimationsUpdated(new int[] { 404 });
    assertEq(h.tdlib.c.requestCount, 6, "error test load");
    h.onSavedAnimationsUpdated(new int[] { 505 });
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Error("temp"));
    assertEq(UI.errorCount, 1, "error reported");
    assertEq(h.tdlib.c.requestCount, 7, "pending reload retried after error");
    h.tdlib.c.pending.removeFirst().onResult(new TdApi.Error("temp2"));
    assertTrue(!h.loadingGIFs, "loadingGIFs reset after error without pending reload");
    h.onSavedAnimationsUpdated(new int[] { 606 });
    assertEq(h.tdlib.c.requestCount, 8, "subsequent reload works after error");

    System.out.println("emoji gif refresh ok");
  }
}
'''


SAVE_GIFS_HARNESS = r'''
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;

public class SaveGifsHarness {
  static class R {
    static class string {
      static final int GifSaved = 1;
      static final int XGifSaved = 2;
    }
  }
  static class Toast {
    static final int LENGTH_SHORT = 0;
  }
  static class Lang {
    static String pluralBold (int res, int count) {
      return "PLURAL:" + res + ":" + count;
    }
  }
  static class UI {
    static final List<String> toasts = new ArrayList<>();
    static final List<String> errors = new ArrayList<>();
    static void showToast (int res, int duration) { toasts.add("RES:" + res); }
    static void showToast (CharSequence msg, int duration) { toasts.add(String.valueOf(msg)); }
    static void showError (TdApi.Object obj) { errors.add("ERR:" + ((TdApi.Error) obj).message); }
    static void reset () { toasts.clear(); errors.clear(); }
  }
  static class TdApi {
    static class Object {
      final int ctor;
      Object (int ctor) { this.ctor = ctor; }
      int getConstructor () { return ctor; }
    }
    static class Ok extends Object {
      static final int CONSTRUCTOR = 1;
      Ok () { super(CONSTRUCTOR); }
    }
    static class Error extends Object {
      static final int CONSTRUCTOR = 2;
      final String message;
      Error (String message) { super(CONSTRUCTOR); this.message = message; }
    }
    static class InputFileId {
      final int id;
      InputFileId (int id) { this.id = id; }
    }
    static class AddSavedAnimation {
      final InputFileId file;
      AddSavedAnimation (InputFileId file) { this.file = file; }
    }
  }
  static class TD {
    static class DownloadedFile {
      final int fileId;
      DownloadedFile (int fileId) { this.fileId = fileId; }
      int getFileId () { return fileId; }
    }
  }
  interface ResultHandler { void onResult (TdApi.Object obj); }
  static class Client {
    final Map<Integer, TdApi.Object> responses = new HashMap<>();
    int calls;
    void send (TdApi.AddSavedAnimation fn, ResultHandler handler) {
      calls++;
      handler.onResult(responses.get(fn.file.id));
    }
  }
  static class Tdlib {
    final Client c = new Client();
    Client client () { return c; }
  }

  final Tdlib tdlib = new Tdlib();

  /* SAVE_GIFS */

  public static void main (String[] args) {
    SaveGifsHarness h = new SaveGifsHarness();

    // 1. All fail -> error shown, ZERO success toasts
    UI.reset();
    h.tdlib.c.responses.put(10, new TdApi.Error("Only MPEG4 animations can be saved"));
    h.saveGifs(Collections.singletonList(new TD.DownloadedFile(10)));
    if (UI.errors.size() != 1 || !UI.toasts.isEmpty()) {
      throw new AssertionError("all-fail must not show success toast, errors=" + UI.errors + " toasts=" + UI.toasts);
    }

    // 2. Single success -> GifSaved toast
    UI.reset();
    h.tdlib.c.responses.put(11, new TdApi.Ok());
    h.saveGifs(Collections.singletonList(new TD.DownloadedFile(11)));
    if (!UI.errors.isEmpty() || !UI.toasts.equals(Collections.singletonList("RES:1"))) {
      throw new AssertionError("single success expected GifSaved, got " + UI.toasts);
    }

    // 3. Partial success (2 of 3) -> 1 error + XGifSaved with count 2 (not 3)
    UI.reset();
    h.tdlib.c.responses.put(21, new TdApi.Ok());
    h.tdlib.c.responses.put(22, new TdApi.Error("fail"));
    h.tdlib.c.responses.put(23, new TdApi.Ok());
    h.saveGifs(Arrays.asList(new TD.DownloadedFile(21), new TD.DownloadedFile(22), new TD.DownloadedFile(23)));
    if (UI.errors.size() != 1 || !UI.toasts.equals(Collections.singletonList("PLURAL:2:2"))) {
      throw new AssertionError("partial success expected count=2, got errors=" + UI.errors + " toasts=" + UI.toasts);
    }

    // 4. Empty / null list -> safe no-op
    UI.reset();
    int beforeCalls = h.tdlib.c.calls;
    h.saveGifs(Collections.emptyList());
    h.saveGifs(null);
    if (h.tdlib.c.calls != beforeCalls || !UI.toasts.isEmpty()) {
      throw new AssertionError("empty/null must be no-op");
    }

    System.out.println("saveGifs toast ok");
  }
}
'''


FLOW_STUBS = {
    "android/content/Context.java": "package android.content; public class Context {}",
    "android/util/SparseIntArray.java": """
package android.util;
import java.util.*;
public class SparseIntArray {
  private final Map<Integer, Integer> map = new HashMap<>();
  public void clear() { map.clear(); }
  public void put(int k, int v) { map.put(k, v); }
  public int get(int k) { return map.getOrDefault(k, 0); }
  public int get(int k, int def) { return map.getOrDefault(k, def); }
  public int size() { return map.size(); }
}
""",
    "androidx/annotation/NonNull.java": "package androidx.annotation; public @interface NonNull {}",
    "androidx/recyclerview/widget/RecyclerView.java": "package androidx.recyclerview.widget; public class RecyclerView {}",
    "androidx/recyclerview/widget/GridLayoutManager.java": """
package androidx.recyclerview.widget;
import android.content.Context;
public class GridLayoutManager {
  private final int spanCount;
  public int width = 1000;
  public int itemCount = 0;
  public GridLayoutManager(Context c, int spanCount) { this.spanCount = spanCount; }
  public int getSpanCount() { return spanCount; }
  public int getWidth() { return width; }
  public int getItemCount() { return itemCount; }
  public boolean supportsPredictiveItemAnimations() { return true; }
  public void onItemsChanged(RecyclerView rv) {}
  public void onItemsAdded(RecyclerView rv, int start, int count) {}
  public void onItemsRemoved(RecyclerView rv, int start, int count) {}
  public void onItemsUpdated(RecyclerView rv, int start, int count) {}
  public void onItemsMoved(RecyclerView rv, int from, int to, int count) {}
}
""",
    "org/thunderdog/challegram/tool/Screen.java": """
package org.thunderdog.challegram.tool;
public class Screen {
  public static int dp(float v) { return Math.round(v * 2f); }
}
""",
    "FlowHarness.java": r'''
import org.thunderdog.challegram.v.NewFlowLayoutManager;

public class FlowHarness {
  public static void main (String[] args) {
    final float[][] dims = new float[][] {
      { 100f, 100f },
      { 300f, 100f },
      { 100f, 200f },
      { 200f, 100f },
    };
    NewFlowLayoutManager lm = new NewFlowLayoutManager(null, 100) {
      @Override
      protected Size getSizeForItem (int i) {
        return new Size(dims[i][0], dims[i][1]);
      }
    };
    lm.itemCount = dims.length;
    lm.width = 1000;

    int span0Before = lm.getSpanSizeForItem(0);
    int span1Before = lm.getSpanSizeForItem(1);
    if (span0Before >= span1Before) {
      throw new AssertionError("expected square item0 < wide item1 before reorder: " + span0Before + " vs " + span1Before);
    }

    // Reorder items without changing item count (simulates saving an existing or 200th-limit GIF)
    float[] tmp = dims[0];
    dims[0] = dims[1];
    dims[1] = tmp;
    lm.onItemsChanged(null);

    int span0After = lm.getSpanSizeForItem(0);
    int span1After = lm.getSpanSizeForItem(1);
    if (span0After <= span1After) {
      throw new AssertionError("expected wide item0 > square item1 after reorder: " + span0After + " vs " + span1After);
    }
    System.out.println("flow layout invalidation ok");
  }
}
''',
}


class SaveGifTests(unittest.TestCase):
    def test_emoji_media_list_controller_reloads_and_recovers(self):
        src = (SRC / "ui/EmojiMediaListController.java").read_text(encoding="utf-8")
        on_upd = method(src, "public void onSavedAnimationsUpdated (int[] animationIds)")
        load_gifs = method(src, "private void loadGIFs ()")
        set_gifs = method(src, "private void setGIFs (ArrayList<TGGif> gifs)")
        show_gifs = method(src, "public boolean showGIFs ()")

        harness = (
            EMOJI_GIF_HARNESS
            .replace("/* ON_SAVED_ANIMATIONS_UPDATED */", on_upd)
            .replace("/* LOAD_GIFS */", load_gifs)
            .replace("/* SET_GIFS */", set_gifs)
            .replace("/* SHOW_GIFS */", show_gifs)
        )
        res = run_java({"EmojiGifHarness.java": harness}, "EmojiGifHarness")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("emoji gif refresh ok", res.stdout)

        # Negative control: old gifsView != null guard must fail the exact scenario
        old_on_upd = """
        public void onSavedAnimationsUpdated (int[] animationIds) {
          runOnUiThreadOptional(() -> {
            if (gifsView != null) {
              loadGIFs();
            }
          });
        }
        """
        bad = (
            EMOJI_GIF_HARNESS
            .replace("/* ON_SAVED_ANIMATIONS_UPDATED */", old_on_upd)
            .replace("/* LOAD_GIFS */", load_gifs)
            .replace("/* SET_GIFS */", set_gifs)
            .replace("/* SHOW_GIFS */", show_gifs)
        )
        res_bad = run_java({"EmojiGifHarness.java": bad}, "EmojiGifHarness")
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertIn("must reload even when gifsView is null", res_bad.stderr)

    def test_tdlib_ui_save_gifs_toasts(self):
        src = (SRC / "telegram/TdlibUi.java").read_text(encoding="utf-8")
        save_gifs = method(src, "public void saveGifs (List<TD.DownloadedFile> downloadedFiles)")

        harness = SAVE_GIFS_HARNESS.replace("/* SAVE_GIFS */", save_gifs)
        res = run_java({"SaveGifsHarness.java": harness}, "SaveGifsHarness")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("saveGifs toast ok", res.stdout)

        # Negative control: old else branch without savedCount > 0 check must fail
        old_save_gifs = re.sub(
            r"else if \(savedCount > 1\) \{[^}]+\}",
            "else { UI.showToast(Lang.pluralBold(R.string.XGifSaved, downloadedFiles.size()), Toast.LENGTH_SHORT); }",
            save_gifs,
        )
        bad = SAVE_GIFS_HARNESS.replace("/* SAVE_GIFS */", old_save_gifs)
        res_bad = run_java({"SaveGifsHarness.java": bad}, "SaveGifsHarness")
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertIn("all-fail must not show success toast", res_bad.stderr)

    def test_new_flow_layout_manager_recomputes_on_same_count_change(self):
        flow_src = (SRC / "v/NewFlowLayoutManager.java").read_text(encoding="utf-8")
        sources = dict(FLOW_STUBS)
        sources["org/thunderdog/challegram/v/NewFlowLayoutManager.java"] = flow_src
        res = run_java(sources, "FlowHarness")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("flow layout invalidation ok", res.stdout)

        # Negative control: removing invalidateLayout() from onItemsChanged keeps stale spans
        stale_flow = flow_src.replace(
            "super.onItemsChanged(recyclerView);\n    invalidateLayout();",
            "super.onItemsChanged(recyclerView);",
        )
        bad_sources = dict(FLOW_STUBS)
        bad_sources["org/thunderdog/challegram/v/NewFlowLayoutManager.java"] = stale_flow
        res_bad = run_java(bad_sources, "FlowHarness")
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertIn("after reorder", res_bad.stderr)

    def test_wiring_listeners_and_entry_points(self):
        emoji_src = (SRC / "ui/EmojiMediaListController.java").read_text(encoding="utf-8")
        self.assertIn(
            "tdlib.listeners().subscribeForAnimationsUpdates(this);\n    loadGIFs();",
            emoji_src,
        )

        listeners_src = (SRC / "telegram/TdlibListeners.java").read_text(encoding="utf-8")
        self.assertIn("this.animationsListeners = new ReferenceList<>(true);", listeners_src)
        self.assertIn(
            "if (globalListener instanceof AnimationsListener) {\n        animationsListeners.remove((AnimationsListener) globalListener);",
            listeners_src,
        )

        msg_view_src = (SRC / "component/chat/MessageView.java").read_text(encoding="utf-8")
        self.assertIn(
            "if (!addedSaveGif && msg.canBeSaved() && allMessages.length == 1 && singleMessage.content.getConstructor() == TdApi.MessageAnimation.CONSTRUCTOR)",
            msg_view_src,
        )

        msgs_ctrl_src = (SRC / "ui/MessagesController.java").read_text(encoding="utf-8")
        self.assertIn("if (selectedMessageTag instanceof List) {", msgs_ctrl_src)
        self.assertIn("tdlib.ui().saveGif(animation.animation.id);", msgs_ctrl_src)

        media_view_src = (SRC / "mediaview/MediaViewController.java").read_text(encoding="utf-8")
        self.assertIn(
            "if (mode != MODE_GALLERY && item.isGifType() && item.getSourceDocument() == null && item.getTargetFile() != null && item.canBeSaved())",
            media_view_src,
        )


if __name__ == "__main__":
    unittest.main()

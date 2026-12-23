"""Run the production snapshot exit paths on the JVM; NOT an Android or network E2E test.

The loader/manager methods that cancel, fail, retry, pause, resume and re-arm a displayed
history snapshot are extracted unchanged, together with the manager's real lifecycle and
gesture entry points (destroy, onBlur, onFocus, scrollToStart and the RecyclerView drag
callback). TDLib sends, the Android main-thread Handler and RecyclerView are doubles: a
request is recorded instead of sent, delayed callbacks sit in one process-wide queue (like
the main Looper, which outlives pages) and run in due order on a simulated elapsedRealtime
clock. The existing publication step (processMessages -> replaceHistoryPreview, covered by
test_history_preview) is applied explicitly when a test lets a request succeed.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from test_history_preview import method

ROOT = Path(__file__).resolve().parents[1]
CHAT = ROOT / "app/src/main/java/org/thunderdog/challegram/component/chat"
LOADER = CHAT / "MessagesLoader.java"
ANCHOR = LOADER.with_name("VisibleUnreadAnchor.java")
MANAGER = CHAT / "MessagesManager.java"
FORUMS = ROOT / "app/src/main/java/moe/kirao/mgx/topics/XgramForums.java"

LOADER_METHODS = (
    "public boolean isShowingHistoryPreview ()",
    "public boolean isRetainingHistory ()",
    "private void restoreRetainedHistory ()",
    "static long historyPreviewRetryDelay (",
    "long historyPreviewWaitMs ()",
    "private void continueHistoryPreview (",
    "private void scheduleHistoryPreviewReload (",
    "private void cancelHistoryPreviewRetry ()",
    "public void pauseHistoryPreview ()",
    "public boolean resumeHistoryPreview ()",
    "public void onHistoryPreviewDragged ()",
    "public void showHistoryPreviewEnd ()",
    "private boolean canReloadHistoryPreview ()",
    "private boolean reloadHistoryPreview ()",
    "private boolean replaceHistoryPreviewRequest ()",
    "private void onHistoryError (",
    "private void noteServerWait (",
    "private String historyKey ()",
    "public long historyPreviewTopic ()",
    "private boolean isServerHistory ()",
    "private boolean isPageOnServer (",
    "private static String pageKey (",
    "private void notePageStored (",
    "private boolean isLoadingAbove ()",
    "private long initialPageWaitMs (",
    "public void reloadForFilter (",
    "private boolean retryFilterReload ()",
    "private boolean isNextPageOnServer (",
    "private boolean postponeEnd ()",
    "public boolean resumeHiddenUsersLoad ()",
    "public void reuse ()",
    "public void loadFromStart (MessageId startMessageId)",
    "public void loadFromStart (MessageId startMessageId, boolean retain)",
    "public void loadFromMessage (",
    "private void loadFromMessage (",
    "private MessageId unreadSearchPage (",
    "private void loadUnreadSearchPage (",
    "private void continueUnreadSearch (",
    "public boolean isUnreadSearchWithoutRows ()",
    "public void onUserDrag ()",
    "public void cancelUnreadNavigation ()",
    "public void resumeUnreadNavigation ()",
    "public boolean restartInitialLoad ()",
    "public boolean loadMore (boolean fromTop)",
    "private boolean loadMore (boolean fromTop, int count, boolean onlyLocal)",
    "private static final class HiddenStretch",
    "private HiddenStretch hiddenStretch (int mode)",
    "private void resetFilteredContinuation ()",
    "public void resumeFilteredContinuation ()",
    "public boolean canLoadTop ()",
    "public void destroy ()",
)
MANAGER_METHODS = (
    "public @Nullable MessageId findHistoryPreviewAnchor ()",
    "public boolean readMessagesDisabled ()",
    "public void destroy (ViewController<?> context)",
    "private void onBlur ()",
    "private void onFocus ()",
    "public void scrollToStart (boolean force)",
    "public void loadFromStart ()",
    "private void loadFromStart (MessageId fromId, TGMessage startMessage)",
)
SCROLL_LISTENER = "public void onScrollStateChanged (RecyclerView recyclerView, int newState)"

HARNESS = r'''
import java.lang.ref.WeakReference;
import java.util.*;
public class Harness {
  @interface Nullable {}
  static final List<Runnable> uiQueue = new ArrayList<>();
  static final List<long[]> timerDelays = new ArrayList<>();
  static int errorsShown;
  static void flushUi () { while (!uiQueue.isEmpty()) uiQueue.remove(0).run(); }
  static class SystemClock { static long now = 1_000_000; static long elapsedRealtime () { return now; } }
  // The main Looper: one process-wide queue of delayed callbacks, run in due order.
  static final class Delayed { final Runnable r; final long due; Delayed (Runnable r, long due) { this.r = r; this.due = due; } }
  static final List<Delayed> looper = new ArrayList<>();
  static int pending () { return looper.size(); }
  static long nextDelay () { return looper.isEmpty() ? -1 : looper.get(0).due - SystemClock.now; }
  // Runs the callbacks already due at the current time (a zero-delay post, for example).
  static void runDue () {
    flushUi();
    while (!looper.isEmpty() && looper.stream().mapToLong(d -> d.due).min().getAsLong() <= SystemClock.now) runTimer();
  }
  static boolean runTimer () {
    flushUi(); if (looper.isEmpty()) return false;
    looper.sort(Comparator.comparingLong(d -> d.due));
    Delayed d = looper.remove(0); SystemClock.now = Math.max(SystemClock.now, d.due);
    d.r.run(); flushUi(); return true;
  }
  static class UI {
    static void post (Runnable r) { uiQueue.add(r); }
    static void showError (Object error) { errorsShown++; }
  }
  static class Handler {
    void postDelayed (Runnable r, long delay) { timerDelays.add(new long[] {delay}); looper.add(new Delayed(r, SystemClock.now + delay)); }
    void removeCallbacks (Runnable r) { looper.removeIf(d -> d.r == r); }
  }
  static class TdlibSettings { void removePinnedMessageDismissListener (Object listener) { } }
  static class Tdlib {
    final Handler ui = new Handler(); final TdlibSettings settings = new TdlibSettings(); int closed;
    Handler ui () { return ui; } TdlibSettings settings () { return settings; }
    void closeChat (long chatId, Object context, boolean force) { closed++; }
  }
  static class ViewController<T> { }
  static class Log {
    static final int TAG_MESSAGES_LOADER = 1;
    static boolean isEnabled (int tag) { return false; }
    static void i (int tag, String format, Object... args) { }
    static void w (String format, Object... args) { }
    static Throwable generateException (int skip) { return null; }
  }
  static class TdApi {
    static class Error { int code; String message; Error (int c, String m) { code = c; message = m; } }
    static class Message { long id, chatId = 100; }
    static class Messages { final Message[] messages; Messages (long id) { messages = new Message[] {new Message()}; messages[0].id = id; } }
    static class SearchMessagesFilter { }
    static class MessageTopic { } static class MessageTopicForum extends MessageTopic { int forumTopicId = 3; }
  }
  static class Client { interface ResultHandler { void onResult (Object object); } }
  static class MessageId {
    final long chatId, messageId;
    MessageId (long chatId, long messageId) { this.chatId = chatId; this.messageId = messageId; }
    long getChatId () { return chatId; } long getMessageId () { return messageId; }
    boolean isHistoryEnd () { return messageId == 0; }
    boolean compareTo (MessageId other) { return chatId == other.chatId && messageId == other.messageId; }
  }
  static class ArrayUtils { static long[] removeElement (long[] array, int index) { return Arrays.copyOf(array, index); } }
  /* ANCHOR */
  static class MoexShadowUnreadManager {
    interface HiddenUsersCallback { void onResult (boolean ready); }
    static void cancelHiddenUsers (Tdlib tdlib, HiddenUsersCallback callback) { }
    static boolean areHiddenUsersReady (Tdlib tdlib) { return true; }
  }
  static class Settings {
    static final Settings S = new Settings(); static Settings instance () { return S; }
    boolean dontReadMessages () { return false; } boolean needHideChatKeyboardOnScroll () { return false; }
    // Upstream 1838 per-message layout states (return position); not part of the snapshot paths.
    static class MessageState { static MessageState find (MessageState[] states, long messageId) { return null; } }
  }
  static class ThreadInfo { long getOldestMessageId () { return 7L << 20; } }
  static class MessageResize { void setListDragged (boolean dragged) { } void onListScrolled (int dy) { } void onListScrolled () { } }
  static class Sponsored { void cancel () { } }
  static class Background { static Background instance () { return new Background(); } void post (Runnable r) { r.run(); } }
  static class RecyclerView { static final int SCROLL_STATE_IDLE = 0, SCROLL_STATE_DRAGGING = 1, SCROLL_STATE_SETTLING = 2; }
  static class MessagesRecyclerView extends RecyclerView { void setIsScrolling (boolean scrolling) { } }
  /* FORUMS */
  static class Controller {
    String subtitle; int errors;
    boolean inPreviewMode () { return false; } boolean isInForceTouchMode () { return false; }
    void setHistoryLoading (boolean loading, boolean updating) { subtitle = loading ? "updating" : null; }
    void setHistoryLoadingError () { subtitle = "failed"; errors++; }
    void collapsePinnedMessagesBar (boolean animated) { } void hideAllKeyboards () { }
  }
  static class TGMessage {
    final long id; TGMessage (long id) { this.id = id; }
    boolean isSponsoredMessage () { return false; } boolean isThreadHeader () { return false; }
    long getChatId () { return 100; } long getId () { return id; }
  }
  static class Adapter {
    final List<TGMessage> rows = new ArrayList<>(); int resets;
    int getMessageCount () { return rows.size(); }
    TGMessage getMessage (int i) { return i >= 0 && i < rows.size() ? rows.get(i) : null; }
    void reset (TGMessage start) { resets++; rows.clear(); if (start != null) rows.add(start); }
    void clear (boolean destroy) { rows.clear(); }
  }
  static class Layout { int first; int findFirstVisibleItemPosition () { return first; } }
  static class Destroyable { void performDestroy () { } }

  static class MessagesManager {
    static final int HIGHLIGHT_MODE_NONE = 0, HIGHLIGHT_MODE_NORMAL = 1, HIGHLIGHT_MODE_UNREAD = 2, HIGHLIGHT_MODE_POSITION_RESTORE = 3, HIGHLIGHT_MODE_UNREAD_NEXT = 4;
    final Controller controller = new Controller(); final Adapter adapter = new Adapter(); final Layout manager = new Layout();
    final Tdlib tdlib;
    MessagesLoader loader; boolean focused = true; int userScrollActionsCount, networkSent, unavailable, bottomScrolls;
    boolean wasScrollByUser, isScrolling, hasScrolled, pinnedMessagesAvailable, hasVisibleProtectedContent, awaitingForPinnedMessages;
    long[] returnToMessageIds; MessageId highlightMessageId; int highlightMode;
    Settings.MessageState[] returnToStates; Settings.MessageState returnState; final MessageResize messageResize = new MessageResize();
    long lastViewedMentionMessageId, lastViewedReactionMessageId, lastViewedFilteredMessageId;
    Object chatAdmins, mentionsHandler, reactionsHandler, closestMentions, closestUnreadReactions, messageViewer;
    Destroyable pinnedMessages;
    MessagesManager (Tdlib tdlib) { this.tdlib = tdlib; }
    Controller controller () { return controller; } Adapter getAdapter () { return adapter; }
    boolean isFocused () { return focused; } boolean isScrolling () { return isScrolling; } int getUserScrollActionsCount () { return userScrollActionsCount; }
    void onNetworkRequestSent () { networkSent++; } void onUnreadAnchorUnavailable () { unavailable++; }
    boolean inSpecialMode () { return false; } boolean hasReturnMessage () { return false; }
    void highlightMessage (MessageId id, int mode, long[] returnTo, boolean smooth) { }
    void revokeReturnMessages () { } void stopScroll () { }
    void scrollToBottom (boolean smooth) { bottomScrolls++; }
    void scrollToPositionWithOffsetImpl (int position, int offset) { }
    void rememberHistoryPreview () { } void clearMessageLinkTarget () { } void saveScrollPosition () { }
    int filterReloads; void refreshMessageFilter () { filterReloads++; if (adapter.rows.isEmpty()) loader.loadFromStart(new MessageId(100, 0)); else loader.reloadForFilter(new MessageId(100, adapter.rows.get(0).id)); }
    void viewMessages (boolean byScroll) { if (focused && !adapter.rows.isEmpty()) loader.loadMore(true); } void checkSponsoredMessages () { } void scheduleMessageLinkTarget () { }
    void resetScroll () { } void unsubscribeFromUpdates () { } void resetSponsoredContext () { } void clearHeaderMessage () { }
    // RecyclerView.OnScrollListener of the constructor, with its production body.
    final class Listener { /* SCROLL_LISTENER */ }
    final Listener listener = new Listener();
    void drag () { listener.onScrollStateChanged(new MessagesRecyclerView(), RecyclerView.SCROLL_STATE_DRAGGING); }
    void blur () { focused = false; onBlur(); }
    void focus () { focused = true; onFocus(); }
    /* MANAGER_METHODS */
  }

  static class Request {
    final MessageId from; final int offset, limit, mode, highlight; final long context; final boolean onlyLocal;
    Request (MessageId from, int offset, int limit, int mode, int highlight, long context, boolean onlyLocal) {
      this.from = from; this.offset = offset; this.limit = limit; this.mode = mode; this.highlight = highlight; this.context = context; this.onlyLocal = onlyLocal;
    }
    boolean toEnd () { return from.getMessageId() == 0 && mode == MessagesLoader.MODE_REPEAT_INITIAL; }
  }

  static class MessagesLoader {
    static final int MODE_INITIAL = 0, MODE_MORE_TOP = 1, MODE_MORE_BOTTOM = 2, MODE_REPEAT_INITIAL = 3;
    static final int SPECIAL_MODE_NONE = 0;
    private static final boolean DEBUG_HANDLER = false;
    private static final int CHUNK_SIZE_SMALL = 15, CHUNK_SIZE_BIG = 50, CHUNK_SEARCH_OFFSET = -19, CHUNK_SIZE_SEARCH = 33, CHUNK_SIZE_BOTTOM = 31, CHUNK_BOTTOM_OFFSET = -30;
    private static final int MERGE_MODE_NONE = 0;
    /* MAX_RETRIES */
    final MessagesManager manager; final Tdlib tdlib; final Object lock = new Object();
    final List<Request> requests = new ArrayList<>(); final List<Long> processed = new ArrayList<>();
    TdApi.Message[] fallback = new TdApi.Message[0];
    boolean canLoadTop, canLoadBottom, isLoading, historyPreviewShown, historyPublished, historyPreviewAttempted;
    boolean retainingHistory, retainedCanLoadTop, retainedCanLoadBottom; int retainedScrollActions;
    boolean unreadNavigationPending, resolvedUnreadTarget, unreadNavigationStopped, unreadAnchorUnavailable;
    boolean unreadPreviousCanLoadTop, unreadPreviousCanLoadBottom, resumeUnreadOnFocus, resumesWithStored;
    boolean foundUnreadAtLeastOnce, loadingSupportsFilteredContinuation, loadingLocal, loadingAllowMoreTop, loadingAllowMoreBottom;
    int loadingMode, unreadNavigationScrollActions, scrollHighlightMode, knownTotalMessageCount, specialMode, mergeMode;
    long contextId = 1, unreadNavigationBoundary; int lastOffset, lastLimit;
    Client.ResultHandler lastHandler; Object mergeChunk; VisibleUnreadAnchor visibleUnreadAnchor, pausedUnreadSearch;
    /* MAX_WAIT */ TdApi.MessageTopic topicId; ThreadInfo messageThread; MessageId resumeTarget; int resumeHighlightMode, initialLoadFailures; Sponsored sponsoredResultHandler;
    int historyPreviewFailures; @Nullable Runnable historyPreviewRetry; long historyPreviewRetryContext; final Map<String, Long> historyPreviewAllowedAt = new java.util.concurrent.ConcurrentHashMap<>(); boolean historyPreviewToEnd;
    boolean publishedToEnd;
    MessageId scrollMessageId, lastFromMessageId; TdApi.SearchMessagesFilter searchFilter;
    MoexShadowUnreadManager.HiddenUsersCallback hiddenUsersCallback; Runnable retryHiddenUsersLoad;
    HiddenStretch hiddenInitial = new HiddenStretch(), hiddenAbove = new HiddenStretch(), hiddenBelow = new HiddenStretch();
    static final int FILTERED_PAGE_CHUNK_SIZE = 100, FILTERED_PAGE_BOTTOM_OFFSET = -99, FILTERED_PAGE_MAX_CONTINUATIONS = 10;
    static final long FILTERED_PAGE_CONTINUATION_DELAY_MS = 500L, FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS = 5000L;
    final Map<String, Set<String>> refusedPages = new java.util.concurrent.ConcurrentHashMap<>(); boolean filterReloadPending, skippedUnread; int filterReloadScrollActions; String refusedMorePage; volatile boolean isPageWaiting; boolean listCanLoadTop, listCanLoadBottom; final Map<Long, TdApi.Message> replacedMessages = new HashMap<>(); long missedMessageId; final Set<Long> deletedMessageIds = new HashSet<>();
    boolean nothingRefused () { return refusedPages.values().stream().allMatch(Set::isEmpty); }
    /** What the production handler does first with a page: this one ends at that message. */
    void arrived (long id) { notePageStored(new TdApi.Messages(id), historyKey(), isLoadingAbove(), lastFromMessageId); }
    static long filteredPageContinuationDelay (int count) { return 500L; }
    /** The production step after a page without a visible message. */
    void hiddenPage (long id) {
      final long currentContextId = contextId; lastHandler = null; arrived(id);
      TdApi.Message continuationRawMessage = new TdApi.Message(), newestRawMessage = continuationRawMessage; continuationRawMessage.id = id;
      boolean continueTowardBottom = loadingMode == MODE_MORE_BOTTOM, canContinueFilteredPage = true; long previousRawCursor = 0;
      /* HIDDEN_PAGE */
    }
    /** The production condition: a page around the saved position without a visible message. */
    boolean onlyHiddenBefore (int mode, boolean continuationSupported, boolean unreadNavigationResult, int totalCount, int filteredMessageCount) {
      final MessageId pageTarget = scrollMessageId;
      loadingMode = mode;
      /* ONLY_HIDDEN_BEFORE */
      return onlyHiddenBefore;
    }
    /** The production step after a stored page without a visible message. */
    void emptyLocalPage () {
      check(loadingLocal && isLoading, "a stored page was asked for"); List<Object> items = List.of(); lastHandler = null;
      /* EMPTY_LOCAL_PAGE */
      throw new AssertionError("nothing follows");
    }
    final java.util.concurrent.atomic.AtomicLong filteredEndMessageId = new java.util.concurrent.atomic.AtomicLong();
    final java.util.Queue<Object> hiddenMentions = new java.util.ArrayDeque<>();
    final TreeMap<Long, TdApi.Message> unreadAnchorMessages = new TreeMap<>();
    MessagesLoader (MessagesManager manager) { this.manager = manager; this.tdlib = manager.tdlib; manager.loader = this; }
    long getChatId () { return 100; }
    boolean supportsHistoryPreview () { return true; }
    void retryHiddenUsersOnFocus () { }
    boolean canLoadBottom () { return retainingHistory ? retainedCanLoadBottom : canLoadBottom; }
    int edges; // each looks through all rows
    MessageId getStartTop () { edges++; return manager.adapter.rows.isEmpty() ? null : new MessageId(100, manager.adapter.rows.get(manager.adapter.rows.size() - 1).id); }
    MessageId getStartBottom () { edges++; return manager.adapter.rows.isEmpty() ? null : new MessageId(100, manager.adapter.rows.get(0).id); }
    TdApi.Message[] finishVisibleUnreadPage (boolean found) { visibleUnreadAnchor = null; return fallback; }
    void processMessages (long context, TdApi.Message[] messages, int count, String next, long nextId, boolean find, Object missing) { processed.add(context); }
    // TDLib transport double: records the function instead of sending it.
    void load (MessageId from, int offset, int limit, int mode, boolean onlyLocal, boolean top, boolean bottom) {
      synchronized (lock) {
        if (isLoading) return;
        isLoading = true; loadingMode = mode; lastFromMessageId = from; loadingLocal = onlyLocal; lastOffset = offset; lastLimit = limit;
        lastHandler = object -> { };
        requests.add(new Request(from, offset, limit, mode, scrollHighlightMode, contextId, onlyLocal));
      }
    }
    Client.ResultHandler handler () { return lastHandler; }
    Request last () { return requests.get(requests.size() - 1); }
    // An error as the production handler takes it: the wait first (see test_wait_of_a_dropped_request).
    void fail (TdApi.Error error) { fail(contextId, handler(), error, historyKey()); }
    void fail (long context, Client.ResultHandler handler, TdApi.Error error, String historyKey) {
      noteServerWait(error, historyKey, isLoadingAbove(), lastFromMessageId); onHistoryError(context, handler, error); flushUi();
    }
    // Applies the existing publication step of processMessages for a successful page.
    void publish () {
      final long from = lastFromMessageId.getMessageId(); arrived(from == 0 ? 1 : isLoadingAbove() ? from - 1 : from + 1);
      publishedToEnd = historyPreviewShown && historyPreviewToEnd;
      historyPublished = true; historyPreviewShown = false; historyPreviewToEnd = false;
      lastHandler = null; isLoading = false; canLoadTop = true;
    }
    // The local topic scan pauseHistoryPreview() and reuse() end: run in test_topic_local_preview.
    private void endLocalTopicPreview () { }
    private void recycleMessageViewer () { }
    /* LOADER_METHODS */
  }

  static int checks;
  static void check (boolean value, String message) { checks++; if (!value) throw new AssertionError(message); }

  static MessagesLoader openedSnapshot () {
    uiQueue.clear(); looper.clear(); timerDelays.clear(); errorsShown = 0;
    MessagesManager manager = new MessagesManager(new Tdlib()); MessagesLoader loader = new MessagesLoader(manager);
    loader.loadFromMessage(new MessageId(100, 50), MessagesManager.HIGHLIGHT_MODE_UNREAD, true);
    // Arrange what the snapshot display step does once its rows are on screen.
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id));
    manager.manager.first = 1; loader.historyPreviewShown = true;
    check(loader.requests.size() == 1 && loader.unreadNavigationPending, "fixture opens with one unread request");
    return loader;
  }

  static void cancelledUnread () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    Client.ResultHandler staleHandler = loader.handler(); long staleContext = loader.contextId;
    manager.userScrollActionsCount++; loader.cancelUnreadNavigation();
    check(manager.readMessagesDisabled() && !loader.loadMore(true, 50, false), "snapshot is read-only before its replacement");
    while (runTimer()) { }
    check(loader.requests.size() == 2, "cancelled unread navigation left the snapshot read-only");
    Request reload = loader.requests.get(1);
    check(reload.from.getMessageId() == 80 && reload.mode == MessagesLoader.MODE_REPEAT_INITIAL &&
      reload.highlight == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, "reload must keep the visible anchor");
    check(loader.historyPreviewShown && manager.adapter.rows.size() == 3, "visible snapshot rows must stay until replaced");
    loader.onHistoryError(staleContext, staleHandler, new TdApi.Error(500, "late"));
    while (runTimer()) { }
    check(loader.requests.size() == 2 && loader.isLoading && errorsShown == 0, "old generation must not touch the new request");
    manager.drag(); loader.cancelUnreadNavigation();
    check(loader.requests.size() == 2, "a drag during the reload must not restart it");
    loader.publish();
    check(!manager.readMessagesDisabled(), "authoritative page must end read-only state");
    check(loader.loadMore(true, 50, false) && loader.requests.get(2).mode == MessagesLoader.MODE_MORE_TOP, "pagination resumes after replacement");
  }

  static void boundedFailures () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.unreadNavigationPending = false; // A non-unread entry; its own request fails.
    loader.fail(new TdApi.Error(500, "Internal"));
    check(manager.controller.subtitle.equals("failed") && errorsShown == 1, "failure is reported");
    for (int i = 0; i < 20 && runTimer(); i++) {
      if (loader.isLoading) loader.fail(new TdApi.Error(500, "Internal"));
    }
    check(loader.requests.size() == 1 + MessagesLoader.MAX_HISTORY_PREVIEW_RETRIES, "retries must be bounded, got " + loader.requests.size());
    check(timerDelays.size() == 3 && timerDelays.get(0)[0] == 2000 && timerDelays.get(1)[0] == 4000 && timerDelays.get(2)[0] == 8000, "retry backoff");
    check(pending() == 0 && uiQueue.isEmpty() && !loader.isLoading, "exhausted retries leave no busy loop");
    for (Request r : loader.requests.subList(1, loader.requests.size()))
      check(r.from.getMessageId() == 80 && r.highlight == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, "retries keep the anchor");
    loader.resumeUnreadNavigation();
    check(loader.requests.size() == 5 && loader.isLoading, "focus re-arms a stalled snapshot");
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 30"));
    check(timerDelays.get(timerDelays.size() - 1)[0] == 30000, "flood wait delays the retry");
    check(!loader.resumeHistoryPreview() && loader.requests.size() == 5, "a pending retry is not duplicated by user actions");
    runTimer();
    check(loader.requests.size() == 6, "the retry runs once the server's wait is over");
    loader.publish();
    check(!manager.readMessagesDisabled(), "a later success ends read-only state");
  }

  static void blurredAndStale () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    manager.blur();
    while (runTimer()) { }
    check(loader.requests.size() == 1 && pending() == 0, "a blurred page waits for focus");
    manager.focus();
    check(loader.requests.size() == 2, "focus resumes the snapshot");
    loader.fail(new TdApi.Error(500, "x"));
    check(pending() == 1, "retry scheduled");
    loader.loadFromMessage(new MessageId(100, 7), MessagesManager.HIGHLIGHT_MODE_UNREAD, true);
    int afterNavigation = loader.requests.size();
    check(pending() == 0, "an explicit navigation removes the snapshot retry callback");
    while (runTimer()) { }
    check(loader.requests.size() == afterNavigation && !loader.historyPreviewShown, "an explicit navigation drops the snapshot retry");
  }

  static void staleRetry () {
    MessagesLoader loader = openedSnapshot();
    loader.unreadNavigationPending = false;
    loader.fail(new TdApi.Error(500, "x"));
    check(pending() == 1, "retry scheduled");
    // A filter refresh reloads the same snapshot in a newer generation, and fails too.
    loader.loadFromMessage(new MessageId(100, 80), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, false);
    check(pending() == 0, "a reused page must remove the old retry callback");
    loader.fail(new TdApi.Error(500, "x"));
    check(pending() == 1 && loader.requests.size() == 2 && loader.historyPreviewShown, "only the current generation is scheduled");
    check(timerDelays.get(1)[0] == 4000, "the newer generation keeps its backoff");
    runTimer();
    check(loader.requests.size() == 3, "the current generation retries");
  }

  static void pageErrors () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.unreadNavigationPending = false; loader.publish(); manager.controller.subtitle = null;
    check(loader.loadMore(true, 50, false), "page request");
    loader.fail(new TdApi.Error(500, "x"));
    check(manager.controller.subtitle == null && manager.controller.errors == 0, "a failed page must not mark the header as failed");
    check(pending() == 0 && loader.loadMore(true, 50, false), "page failures do not schedule snapshot reloads");
    loader.loadFromMessage(new MessageId(100, 5), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true);
    loader.fail(new TdApi.Error(500, "x"));
    check("failed".equals(manager.controller.subtitle), "initial failures are still reported");
  }

  static void cancelWithoutSnapshot () {
    uiQueue.clear(); looper.clear(); timerDelays.clear();
    MessagesManager manager = new MessagesManager(new Tdlib()); MessagesLoader loader = new MessagesLoader(manager);
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id));
    // A repeat unread navigation over a normal page; its request shows "Updating messages".
    loader.loadFromMessage(new MessageId(100, 50), MessagesManager.HIGHLIGHT_MODE_UNREAD, false);
    manager.controller.setHistoryLoading(true, true);
    manager.userScrollActionsCount++; loader.cancelUnreadNavigation();
    while (runTimer()) { }
    check(manager.controller.subtitle == null, "cancelled navigation must clear the updating subtitle");
    check(loader.requests.size() == 1 && !loader.historyPreviewShown, "a normal page is not reloaded");
  }

  static void unreadFallback () {
    MessagesLoader loader = openedSnapshot();
    loader.fallback = new TdApi.Message[] {new TdApi.Message()};
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 3"));
    while (runTimer()) { }
    check(loader.processed.size() == 1 && loader.requests.size() == 1, "unread fallback publishes without an extra reload");
  }

  /** A 24 h FLOOD_WAIT retry must not keep a closed page: destroy removes the real callback. */
  static void closeReleasesPage () {
    MessagesLoader loader = openedSnapshot();
    loader.unreadNavigationPending = false;
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 86400"));
    check(pending() == 1 && nextDelay() == 86_400_000L, "a 24 h server wait schedules one reload, got " + nextDelay());
    WeakReference<MessagesManager> page = new WeakReference<>(loader.manager);
    WeakReference<MessagesLoader> pageLoader = new WeakReference<>(loader);
    loader.manager.destroy(new ViewController<Object>());
    check(pending() == 0 && loader.historyPreviewRetry == null, "closing the page must remove the pending snapshot reload");
    loader = null;
    for (int i = 0; i < 50 && (page.get() != null || pageLoader.get() != null); i++) {
      System.gc();
      try { Thread.sleep(10); } catch (InterruptedException e) { throw new AssertionError(e); }
    }
    check(page.get() == null && pageLoader.get() == null, "the main-thread queue must not keep a closed page alive");
  }

  /** Reusing the page for another chat removes the callback but keeps the server's wait. */
  static void reuseKeepsServerWait () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.unreadNavigationPending = false;
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 600"));
    check(pending() == 1, "server wait scheduled");
    manager.destroy(new ViewController<Object>());
    check(pending() == 0, "reuse removes the pending reload");
    // The same controller shows a snapshot of the next chat, which also needs a reload.
    loader.loadFromMessage(new MessageId(100, 50), MessagesManager.HIGHLIGHT_MODE_UNREAD, true);
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id));
    loader.historyPreviewShown = true;
    int sent = loader.requests.size();
    manager.userScrollActionsCount++; loader.cancelUnreadNavigation();
    flushUi(); manager.drag(); runDue();
    check(loader.requests.size() == sent, "a reused page must not reload before the server's wait ends");
    check(pending() == 1 && nextDelay() == 600_000L, "one reload waits for the rest of the server's wait, got " + nextDelay());
    runTimer();
    check(loader.requests.size() == sent + 1 && SystemClock.now >= loader.historyPreviewAllowedAt.get("100_0"), "the reload is sent when the wait ends");
  }

  /** Blur removes the callback; focus resumes it, without bypassing the server's wait. */
  static void focusKeepsServerWait () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.unreadNavigationPending = false;
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 600"));
    long allowedAt = loader.historyPreviewAllowedAt.get("100_0");
    check(pending() == 1 && allowedAt == SystemClock.now + 600_000L, "server wait recorded");
    manager.blur();
    check(pending() == 0 && loader.historyPreviewRetry == null, "leaving the page must remove the pending reload");
    SystemClock.now += 10_000;
    manager.focus(); runDue();
    check(loader.requests.size() == 1, "focus must not bypass the server wait");
    check(pending() == 1 && nextDelay() == 590_000L, "focus waits for the rest of the server's wait, got " + nextDelay());
    manager.drag(); manager.scrollToStart(false); manager.scrollToStart(false); runDue();
    check(loader.requests.size() == 1 && pending() == 1, "drags and the arrow share the one pending reload during the wait");
    manager.blur(); manager.focus(); manager.blur(); manager.focus(); runDue();
    check(pending() == 1 && loader.requests.size() == 1, "repeated blur/focus keeps one callback");
    runTimer();
    check(loader.requests.size() == 2 && SystemClock.now >= allowedAt, "the reload is sent once the wait ends");
    check(loader.last().toEnd(), "the arrow tapped during the wait still asks for the history end");
    // A new wait on the end request: blur/focus or a drag still cannot send before it ends.
    loader.fail(new TdApi.Error(429, "Too Many Requests: retry after 60"));
    manager.blur(); manager.focus(); manager.drag(); runDue();
    check(loader.requests.size() == 2 && pending() == 1 && nextDelay() == 60_000L, "focus after a new wait must not send at once");
    runTimer();
    check(loader.requests.size() == 3 && loader.last().from.getMessageId() == 80,
      "after a drag during the wait, the one retry reloads around the visible row");
  }

  /** One tap on the arrow over a snapshot: keep the rows, ask for the history end once. */
  static void arrowLatest (boolean unreadPending) {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    if (!unreadPending) {
      loader.unreadNavigationPending = false; loader.fail(new TdApi.Error(500, "x"));
      runTimer(); check(loader.requests.size() == 2 && !loader.last().toEnd(), "a reload around the visible row is in flight");
    }
    Client.ResultHandler oldHandler = loader.handler(); long oldContext = loader.contextId;
    int sent = loader.requests.size(), errors = errorsShown;
    manager.scrollToStart(false);
    check(loader.requests.size() == sent + 1 && loader.last().toEnd(), "one tap on a snapshot must request the history end");
    check(loader.last().onlyLocal && loader.last().limit == MessagesLoader.CHUNK_SIZE_SMALL, "the same first request as opening a chat at its end");
    check(manager.bottomScrolls == 1 && manager.adapter.resets == 0 && manager.adapter.rows.size() == 3,
      "the tap keeps the snapshot rows on screen (no single seed, no blank list)");
    check(loader.historyPreviewShown && manager.readMessagesDisabled() && !loader.loadMore(true, 50, false), "rows stay read-only until replaced");
    loader.onHistoryError(oldContext, oldHandler, new TdApi.Error(500, "late"));
    flushUi();
    check(loader.isLoading && errorsShown == errors && pending() == 0, "the superseded request's late answer is ignored");
    manager.scrollToStart(false); manager.scrollToStart(false);
    check(loader.requests.size() == sent + 1 && manager.bottomScrolls == 3, "repeated taps must share the end request");
    check(!loader.resumeHistoryPreview(), "focus does not restart the end request");
    loader.fail(new TdApi.Error(500, "x"));
    runTimer();
    check(loader.requests.size() == sent + 2 && loader.last().toEnd(), "a failed end request retries the end");
    loader.publish();
    check(loader.publishedToEnd && !manager.readMessagesDisabled(), "the end page replaces the snapshot at the bottom");
    manager.scrollToStart(false);
    check(loader.requests.size() == sent + 2, "at the end of an authoritative page the arrow only scrolls");
  }

  static void arrowThenDrag () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    manager.scrollToStart(false);
    Client.ResultHandler endHandler = loader.handler(); long endContext = loader.contextId;
    check(loader.last().toEnd(), "end request");
    manager.drag();
    check(loader.requests.size() == 3 && loader.last().from.getMessageId() == 80 &&
      loader.last().highlight == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, "a drag replaces the end request with one around the visible row");
    loader.onHistoryError(endContext, endHandler, new TdApi.Error(500, "late"));
    flushUi();
    check(errorsShown == 0 && loader.isLoading && pending() == 0, "the cancelled end request's answer is ignored");
    manager.drag();
    check(loader.requests.size() == 3, "further drags do not restart the reload");
  }

  /** A stretch of hidden messages: where each direction goes on, and when. */
  static void skippedHidden () {
    uiQueue.clear(); looper.clear(); timerDelays.clear();
    MessagesManager manager = new MessagesManager(new Tdlib()); MessagesLoader loader = new MessagesLoader(manager);
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id));
    loader.canLoadTop = loader.canLoadBottom = true;
    // A short window between two hidden stretches: both directions skip pages at once.
    check(loader.loadMore(false, 50, false) && loader.last().from.getMessageId() == 90, "below");
    loader.hiddenPage(200);
    check(!loader.loadMore(false, 50, false), "the next hidden page is already on its way");
    check(loader.loadMore(true, 50, false) && loader.last().from.getMessageId() == 70, "the other direction loads meanwhile");
    loader.hiddenPage(50);
    int sent = loader.requests.size();
    check(!loader.loadMore(false, 50, false) && !loader.loadMore(true, 50, false), "one direction waiting doesn't release the other");
    check(timerDelays.size() == 2 && loader.requests.size() == sent, "each page waits its delay");
    check(runTimer() && loader.last().from.getMessageId() == 200 && loader.last().mode == MessagesLoader.MODE_MORE_BOTTOM, "below goes on at its cursor");
    check(!loader.hiddenBelow.pending && loader.hiddenAbove.pending, "only the direction that went on stops waiting");
    runTimer(); check(loader.requests.size() == sent + 1, "above waits while a page is loading");
    loader.hiddenPage(300); runTimer(); runTimer();
    check(loader.requests.size() == sent + 2, "one request at a time");
    // Ten pages in one direction, whatever the other does.
    loader.hiddenAbove.pending = false; looper.clear(); loader.isLoading = false; loader.lastHandler = null; loader.hiddenBelow = new MessagesLoader.HiddenStretch(); loader.hiddenAbove = new MessagesLoader.HiddenStretch();
    long above = 60, below = 1000; int abovePages = 0;
    check(loader.loadMore(true, 50, false), "above starts");
    for (int i = 0; i < 40; i++) {
      if (loader.isLoading) {
        if (loader.loadingMode == MessagesLoader.MODE_MORE_TOP) { abovePages++; loader.hiddenPage(--above); } else loader.hiddenPage(++below);
      }
      if (i == 4) check(loader.loadMore(false, 50, false), "below joins");
      if (!loader.isLoading) runTimer();
    }
    check(abovePages == 10 && loader.hiddenAbove.stopped && loader.hiddenBelow.stopped, "each direction stops after its own ten pages, above " + abovePages);
    check(pending() == 0 && !loader.isLoading, "nothing goes on by itself then");
    sent = loader.requests.size();
    check(!loader.loadMore(true, 50, false) && !loader.loadMore(false, 50, false) && loader.requests.size() == sent, "after many hidden pages loading waits for the user");
    manager.userScrollActionsCount++;
    check(loader.loadMore(true, 50, false) && loader.last().from.getMessageId() == above, "scrolling goes on where the hidden stretch was left");
    check(!loader.hiddenAbove.stopped && loader.hiddenBelow.stopped, "scrolling ends the stop of the direction that loads");
    loader.hiddenPage(--above); manager.blur(); runTimer(); int waiting = loader.requests.size();
    check(!loader.isLoading && loader.hiddenAbove.onFocus != null, "a covered chat skips no pages");
    manager.focus(); manager.blur(); manager.focus();
    check(loader.requests.size() == waiting + 1 && loader.last().from.getMessageId() == above, "a page that waited for focus goes on once");
    loader.hiddenPage(--above); manager.blur(); runTimer(); loader.filteredEndMessageId.set(500); waiting = loader.requests.size();
    loader.reuse(); manager.focus();
    check(loader.requests.size() == waiting && loader.hiddenAbove.cursor == null && loader.filteredEndMessageId.get() == 0, "another chat starts afresh");
  }

  /** The search for the first unread message was dropped when the chat was covered. */
  static void droppedUnreadSearch () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.historyPreviewShown = false; manager.adapter.rows.clear(); manager.focused = false;
    loader.cancelUnreadNavigation(); flushUi();
    check(loader.resumeUnreadOnFocus && loader.requests.size() == 1, "a covered empty chat looks for it again later");
    manager.adapter.rows.add(new TGMessage(90)); int sent = loader.requests.size();
    loader.resumeUnreadNavigation();
    check(loader.requests.size() == sent + 1 && loader.last().mode == MessagesLoader.MODE_MORE_TOP && loader.last().from.getMessageId() == 90 && !loader.resumeUnreadOnFocus,
      "rows that came meanwhile aren't loaded over, what is before them is loaded");
    loader = openedSnapshot(); loader.historyPreviewShown = false; loader.manager.adapter.rows.clear(); loader.manager.focused = false; loader.cancelUnreadNavigation(); flushUi();
    sent = loader.requests.size(); loader.resumeUnreadNavigation();
    check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 50 && loader.unreadNavigationPending, "without rows it starts over");
  }

  /** Dragging an empty list while the first unread message is searched. */
  static void draggedUnreadSearch () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    loader.historyPreviewShown = false; manager.adapter.rows.clear();
    manager.drag(); flushUi();
    long context = loader.contextId;
    for (int i = 0; i < 5; i++) manager.drag();
    while (runTimer()) { }
    check(loader.requests.size() == 1 && loader.contextId == context && loader.unreadNavigationPending && loader.unreadNavigationScrollActions == manager.userScrollActionsCount,
      "an empty list has nothing to stay at: the search goes on");
    manager.adapter.rows.add(new TGMessage(90)); manager.drag(); flushUi();
    check(!loader.unreadNavigationPending, "with rows it gives way");
  }

  static MessagesLoader searching (long hiddenUpTo) {
    MessagesLoader loader = openedSnapshot(); loader.historyPreviewShown = false; loader.manager.adapter.rows.clear();
    if (hiddenUpTo != 0) {
      loader.visibleUnreadAnchor.setNothingShown(true, false);
      check(loader.visibleUnreadAnchor.acceptPage(new long[] {hiddenUpTo, 51}, new boolean[2], 100000) == VisibleUnreadAnchor.Result.CONTINUE, "a page of hidden messages");
      loader.lastFromMessageId = new MessageId(100, hiddenUpTo); // the page asked for since
    }
    return loader;
  }

  /** The chat was covered while thousands of hidden messages were searched. */
  static void pausedUnreadSearch () {
    MessagesLoader loader = searching(900); MessagesManager manager = loader.manager;
    manager.blur(); while (runTimer()) { }
    check(loader.requests.size() == 1 && !loader.unreadNavigationPending, "a covered chat searches nothing");
    manager.focus(); flushUi();
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 900 && loader.last().limit == 100 && loader.last().offset == -99 &&
      loader.visibleUnreadAnchor.boundary() == 50 && loader.visibleUnreadAnchor.pages() == 1, "the search goes on where it was");
    // The hidden users changed meanwhile: what was skipped may be visible.
    manager.blur(); while (runTimer()) { }
    int sent = loader.requests.size(); loader.resumeHiddenUsersLoad(); flushUi();
    check(loader.requests.size() == sent, "not while the chat is covered"); manager.focus(); flushUi();
    check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 50 && loader.visibleUnreadAnchor.pages() == 0, "else it starts over");
    loader = searching(900); loader.manager.blur(); flushUi(); loader.reuse();
    check(loader.pausedUnreadSearch == null, "another chat doesn't get it");
  }

  /** A page of the search fails, and there is nothing to show instead. */
  static void failedUnreadSearch () {
    TdApi.Error internal = new TdApi.Error(500, "x");
    for (long at : new long[] {0, 900}) {
      MessagesLoader loader = searching(at); int limit = at == 0 ? 33 : 100, sent = 1;
      loader.fail(internal);
      check(errorsShown == 0 && pending() == 1 && nextDelay() == 2000 && loader.unreadNavigationPending && loader.isLoading, "asked for again soon");
      for (long delay : new long[] {4000, 8000, 16000, 32000, 32000, 32000}) {
        runTimer();
        check(loader.requests.size() == ++sent && loader.last().from.getMessageId() == (at == 0 ? 50 : at) && loader.last().limit == limit && !loader.last().onlyLocal,
          "the same page, never the end of the chat: its unread messages would count as read");
        loader.fail(internal);
        check(errorsShown == 1 && "failed".equals(loader.manager.controller.subtitle) && !loader.isLoading && !loader.unreadNavigationPending, "the error is shown once");
        check(pending() == 1 && nextDelay() == delay, "less and less often, " + nextDelay());
      }
      loader.manager.blur(); flushUi();
      check(pending() == 0, "a covered chat asks for nothing");
      loader.manager.focus(); flushUi();
      check(loader.requests.size() == ++sent && loader.last().from.getMessageId() == (at == 0 ? 50 : at) && loader.unreadNavigationPending, "a return to the chat goes on");
      loader.visibleUnreadAnchor.acceptPage(new long[] {950}, new boolean[1], 100000); loader.fail(internal);
      check(nextDelay() == 2000 && loader.unreadNavigationPending && errorsShown == 1, "a page that came starts the count over");
      runTimer(); loader.fail(internal);
      check(errorsShown == 2, "and a later error is shown again");
      loader = searching(at); loader.fail(internal); loader.reuse(); sent = loader.requests.size();
      while (runTimer()) { }
      check(loader.requests.size() == sent, "nothing follows in another chat");
    }
  }

  static TdApi.Error flood (int seconds) { return new TdApi.Error(429, "Too Many Requests: retry after " + seconds); }

  /** The server asks to wait before the page of the search may be asked for again. */
  static void searchServerWait () {
    for (int wait : new int[] {10, 300}) for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(900, kind); MessagesManager manager = loader.manager;
      long until = SystemClock.now + wait * 1000L; loader.fail(flood(wait));
      check(errorsShown == (wait > 15 ? 1 : 0), "a long wait is reported");
      for (int i = 0; i < 3; i++) {
        SystemClock.now += 1000; manager.blur(); flushUi();
        check(looper.stream().noneMatch(d -> d.r == loader.historyPreviewRetry) && loader.historyPreviewRetry == null, "a covered chat keeps no retry");
        manager.focus(); runDue();
      }
      check(loader.requests.size() == 1, "leaving and returning asks for nothing within the server's wait");
      if (wait > 15) {
        loader.resumeHiddenUsersLoad(); flushUi();
        if (kind == 0) { check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 50 && loader.unreadNavigationPending && pending() == 0, "a chat starts over in what is stored"); continue; }
        check(loader.requests.size() == 1 && loader.resumeUnreadOnFocus, "nor does a change of the hidden users");
      }
      while (loader.requests.size() == 1 && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == 2 && loader.last().from.getMessageId() == (wait > 15 ? 50 : 900) && loader.unreadNavigationPending, "then it goes on where it was");
      while (runTimer()) { }
      check(loader.requests.size() == 2, "once");
    }
  }

  static void longWaitsInARow () {
    MessagesLoader loader = searching(900, 1);
    for (int i = 1; i <= 3; i++) {
      loader.fail(flood(300)); check(errorsShown == 1, "a wait right after another isn't reported again");
      while (loader.requests.size() == i && runTimer()) { }
      check(loader.requests.size() == i + 1 && loader.last().from.getMessageId() == 900, "each is waited for");
    }
  }

  static MessagesLoader searching (long hiddenUpTo, int kind) {
    MessagesLoader loader = searching(hiddenUpTo);
    if (kind == 1) loader.topicId = new TdApi.MessageTopicForum(); else if (kind == 2) loader.messageThread = new ThreadInfo();
    return loader;
  }

  /** The arrow, a tap on the open tab or an own message during that wait. */
  static void endWithinServerWait () {
    for (int wait : new int[] {10, 300}) for (int kind = 0; kind < 3; kind++) for (boolean arrow : new boolean[] {false, true}) {
      MessagesLoader loader = searching(900, kind); long until = SystemClock.now + wait * 1000L; loader.fail(flood(wait));
      SystemClock.now += 2000;
      for (int i = 0; i < 2; i++) { if (arrow) loader.manager.scrollToStart(false); else loader.manager.loadFromStart(); runDue(); }
      if (kind == 0) {
        check(loader.requests.size() >= 2 && loader.last().from.getMessageId() == 0 && loader.last().onlyLocal, "a chat opens its stored end at once");
        continue;
      }
      check(loader.requests.size() == 1, "a topic asks for nothing within the server's wait");
      loader.manager.blur(); flushUi(); loader.manager.focus(); runDue();
      check(loader.requests.size() == 1, "also after a return");
      while (loader.requests.size() == 1 && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == 2 && loader.last().from.getMessageId() == 0 && loader.resumeTarget == null, "then its end is asked for");
      while (runTimer()) { }
      check(loader.requests.size() == 2, "once");
      loader.fail(flood(20)); check(errorsShown == (wait > 15 ? 2 : 1) && pending() == 1, "it fails as well");
      while (loader.requests.size() == 2 && runTimer()) { }
      check(loader.requests.size() == 3 && loader.last().from.getMessageId() == 0, "and is asked for again");
    }
  }

  /** The first page fails, and nothing is stored: at the end or at a saved position. */
  static void failedFirstPage () {
    for (long at : new long[] {0, 70}) for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind);
      if (at == 0) loader.loadFromStart(new MessageId(100, 0)); else loader.loadFromMessage(new MessageId(100, at), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true);
      int sent = loader.requests.size();
      for (long delay : new long[] {2000, 4000, 8000, 16000, 32000, 32000}) {
        loader.fail(new TdApi.Error(500, "x")); check(errorsShown == 1, "the error is shown once");
        check(pending() == 1 && nextDelay() == delay, "asked for again, " + nextDelay());
        check(loader.canLoadTop && loader.canLoadBottom == (kind != 0 || at != 0), "a new message doesn't become the only row meanwhile"); runTimer();
        check(loader.requests.size() == ++sent && loader.last().from.getMessageId() == at && loader.last().highlight == (at == 0 ? 0 : MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE), "at the same place");
      }
      loader.fail(new TdApi.Error(400, "TOPIC_DELETED")); check(pending() == 0, "a refusal ends it");
      check(kind == 0 && at != 0 || !loader.canLoadBottom, "new messages are shown then");
    }
  }

  /** A message arrives while the end of a chat is on its way: it becomes a row, and then the request fails. */
  static void messageBeforeFirstPage () {
    for (int kind = 0; kind < 3; kind++) for (int wait : new int[] {0, 120}) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); int sent = loader.requests.size();
      check(!loader.canLoadBottom, "at the end"); loader.manager.adapter.rows.add(new TGMessage(950));
      long until = SystemClock.now + wait * 1000L; loader.fail(wait > 0 ? flood(wait) : new TdApi.Error(500, "x"));
      check(!loader.canLoadBottom && loader.canLoadTop, "the next message is shown as well");
      check(pending() == 1 && loader.requests.size() == sent, "the messages before it are asked for later");
      loader.manager.blur(); flushUi(); check(pending() == 0, "not while the page is covered"); loader.manager.focus(); runDue();
      if (wait > 0 && kind == 0) {
        // In a chat something may be stored before that message. It is asked for once.
        check(loader.requests.size() == ++sent && loader.last().from.getMessageId() == 950, "what is stored before it");
        until = SystemClock.now + wait * 1000L; loader.fail(flood(wait)); check(errorsShown == 1, "the error is shown once"); loader.manager.blur(); flushUi(); loader.manager.focus(); runDue();
      }
      if (wait > 0) check(loader.requests.size() == sent, "nor within the server's wait");
      while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().mode == MessagesLoader.MODE_MORE_TOP && loader.last().from.getMessageId() == 950,
        "then what is before it is loaded");
      while (runTimer()) { } check(loader.requests.size() == sent + 1, "once");
      // It fails as well, more than once: still nothing else would load what is before that message.
      for (int again = 0; again < 3; again++) {
        int before = loader.requests.size(), errors = errorsShown; loader.fail(new TdApi.Error(500, "x"));
        check(pending() == 1 && loader.requests.size() == before, "a page before it that failed is asked for later");
        while (loader.requests.size() == before && runTimer()) { }
        check(loader.requests.size() == before + 1 && loader.last().mode == MessagesLoader.MODE_MORE_TOP && loader.last().from.getMessageId() == 950, "and comes from where it was left");
        check(errorsShown == errors, "without an error each time");
      }
    }
  }

  /** The server asks to wait while pages of hidden messages are skipped: the next one is asked for after it. */
  static void hiddenPagesWithinServerWait () {
    for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); looper.clear();
      loader.manager.adapter.rows.add(new TGMessage(900)); loader.canLoadTop = true;
      check(loader.loadMore(true), "above"); loader.hiddenPage(800); int sent = loader.requests.size();
      long until = SystemClock.now + 60_000; loader.historyPreviewAllowedAt.put(loader.historyKey(), until);
      if (kind == 0) { runTimer(); check(loader.requests.size() == sent + 1, "a chat goes on in what is stored"); continue; }
      while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 800, "a hidden page is skipped after the server's wait");
    }
  }

  /** Scrolling near an end of the list within the server's wait. */
  static void scrollWithinServerWait () {
    for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); loader.publish();
      loader.manager.adapter.rows.add(new TGMessage(900)); int sent = loader.requests.size(); long until = SystemClock.now + 300_000;
      check(loader.loadMore(true) && loader.requests.size() == ++sent, "asked for"); loader.fail(flood(300)); check(errorsShown == 1, "refused");
      for (int i = 0; i < 5; i++) { check(!loader.loadMore(true) && !loader.loadMore(false), "not asked for again"); SystemClock.now += 1000; }
      check(loader.requests.size() == sent && errorsShown == 1 && pending() == 1, "no request and no error for each scroll, one timer");
      while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().mode == MessagesLoader.MODE_MORE_TOP, "loaded after it");
    }
    // A wait from another place of a chat, e.g. after a jump to an old message: what is stored needs no server.
    for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); looper.clear();
      loader.manager.adapter.rows.add(new TGMessage(900)); loader.noteServerWait(flood(300), loader.historyKey(), true, null); int sent = loader.requests.size();
      check(loader.loadMore(true) == (kind == 0) && loader.requests.size() == sent + (kind == 0 ? 1 : 0), "a chat goes on in what is stored, a topic can't");
      if (kind != 0) continue;
      loader.publish(); loader.manager.adapter.rows.add(new TGMessage(800)); check(loader.loadMore(true), "further up"); loader.fail(flood(300));
      check(!loader.loadMore(true) && errorsShown == 1, "until a page isn't stored"); loader.manager.adapter.rows.add(new TGMessage(700)); check(loader.loadMore(true), "another place");
      // Both ends of a short list are near: asked for by turns, each refused page would be forgotten for the other one.
      loader.fail(flood(300)); loader.canLoadBottom = true; int before = loader.requests.size(); errorsShown = 0;
      for (int i = 0; i < 20; i++) { for (int end = 0; end < 2; end++) if (loader.loadMore(end == 0)) loader.fail(flood(300)); SystemClock.now += 1000; }
      check(loader.requests.size() == before + 1 && errorsShown == 1, "each end asked for once within the wait, " + (loader.requests.size() - before));
    }
    // The refused page came after the wait, so it is stored; the same rows again, and the other end is refused.
    for (boolean top : new boolean[] {true, false}) {
      MessagesLoader loader = searching(0, 0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); looper.clear();
      loader.manager.adapter.rows.add(new TGMessage(900)); loader.canLoadBottom = true;
      check(loader.loadMore(top), "asked for"); loader.fail(flood(10)); check(!loader.loadMore(top), "refused"); SystemClock.now += 11_000; looper.clear(); loader.historyPreviewRetry = null;
      check(loader.loadMore(top), "asked for after the wait"); loader.publish(); loader.canLoadBottom = true;
      check(loader.loadMore(!top), "the other end"); loader.fail(flood(300)); check(!loader.loadMore(!top), "is refused"); check(loader.loadMore(top), "a page that came is stored: it needs no server");
    }
    // Refused, and the wait ended while the chat was closed; then another wait, for another page.
    MessagesLoader loader = searching(0, 0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); looper.clear(); loader.manager.adapter.rows.add(new TGMessage(900));
    check(loader.loadMore(true), "asked for"); loader.fail(flood(10)); SystemClock.now += 11_000; looper.clear(); loader.historyPreviewRetry = null;
    loader.manager.adapter.rows.add(new TGMessage(800)); check(loader.loadMore(true), "another page"); loader.fail(flood(300)); check(!loader.loadMore(true), "is refused");
    loader.manager.adapter.rows.remove(1); check(loader.loadMore(true), "a page refused before that wait, maybe stored since, is asked for");
  }

  /** Each frame of a scroll near an end asks for more, mostly where nothing is left: that must not cost a look through all rows. */
  static void scrollAtReachedEnd () {
    for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); looper.clear();
      for (long id = 900; id > 600; id -= 10) loader.manager.adapter.rows.add(new TGMessage(id));
      for (int wait = 0; wait < 2; wait++) {
        if (wait == 1) loader.noteServerWait(flood(300), loader.historyKey(), true, new MessageId(100, 300));
        for (boolean top : new boolean[] {true, false}) {
          loader.canLoadTop = !top; loader.canLoadBottom = top; loader.edges = 0; int sent = loader.requests.size();
          for (int i = 0; i < 20; i++) check(!loader.loadMore(top), "nothing is left there");
          check(loader.edges == 0 && loader.requests.size() == sent && pending() == 0, "rows are looked through at an end that is reached");
        }
      }
      // A page was read that ends the list, but the rows before it are still shown: the end counts for those.
      loader.historyPreviewAllowedAt.clear(); loader.refusedPages.clear(); loader.isPageWaiting = true; loader.canLoadTop = loader.canLoadBottom = false; loader.listCanLoadTop = loader.listCanLoadBottom = false;
      check(!loader.loadMore(true) && !loader.loadMore(false) && loader.edges == 0, "nor while a page waits");
      loader.isPageWaiting = false; loader.canLoadTop = loader.canLoadBottom = true; loader.edges = 0;
      check(loader.loadMore(false) && loader.last().from.getMessageId() == 900 && loader.edges == 1, "one look for the page below, " + loader.edges); loader.publish(); loader.edges = 0;
      check(loader.loadMore(true) && loader.last().from.getMessageId() == 610 && loader.edges == 1, "one look for the page above, " + loader.edges);
    }
  }

  /** The server refuses the pages of a topic for good, but a new message arrived. */
  static void refusedPages () {
    for (int kind = 0; kind < 3; kind++) {
      MessagesLoader loader = searching(0, kind); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900));
      check(loader.loadMore(true), "above"); int sent = loader.requests.size(); loader.fail(new TdApi.Error(400, "TOPIC_DELETED"));
      for (int i = 0; i < 4 && loader.loadMore(true); i++) loader.fail(new TdApi.Error(400, "TOPIC_DELETED"));
      check((loader.requests.size() == sent && errorsShown == 1) == (kind != 0), "a topic is asked for once, not for each scroll");
    }
  }

  /** A chat opened again within the server's wait: what was refused isn't asked for, whatever leads to it. */
  static void openedAgainWithinServerWait () {
    // The page above the few stored messages at its end; or one further up, above a hidden page.
    for (int hidden : new int[] {0, 1, 3}) {
      final long refused = hidden == 0 ? 900 : 800 - hidden;
      MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900));
      check(loader.loadMore(true), "above"); for (int i = 1; i <= hidden; i++) { loader.hiddenPage(800 - i); runTimer(); } check(loader.last().from.getMessageId() == refused, "further up");
      long until = SystemClock.now + 300_000; loader.fail(flood(300)); check(errorsShown == 1, "refused");
      for (int i = 0; i < 3; i++) {
        loader.reuse(); loader.manager.adapter.rows.clear(); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900));
        check(loader.loadMore(true, 10, true), "what is stored above"); int sent = loader.requests.size(); loader.emptyLocalPage();
        for (int page = 1; page <= hidden; page++) {
          check(loader.requests.size() == ++sent && !loader.last().onlyLocal && loader.last().limit == (page == 1 ? 10 : 100), "stored as well"); loader.hiddenPage(800 - page); SystemClock.now += 1000; runDue();
        }
        SystemClock.now += 5000; runDue(); check(loader.requests.size() == sent && errorsShown == 1, "a refused page is asked for each time the chat opens");
        check(!loader.isLoading, "nothing is on its way");
      }
      int sent = loader.requests.size(); while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == refused && !loader.last().onlyLocal, "after the wait it is, by itself");
      loader.publish(); check(loader.nothingRefused(), "and then it is stored");
    }
    // Shown pages before the refused one; and at the other end, after a saved position, a hidden one.
    for (int i = 0; i < 2; i++) {
      MessagesLoader loader = searching(0); int sent = 0;
      for (int open = 0; open < 3; open++) {
        loader.reuse(); looper.clear(); loader.manager.adapter.rows.clear(); loader.loadFromMessage(new MessageId(100, 900), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true); loader.publish();
        loader.manager.adapter.rows.add(new TGMessage(900)); loader.canLoadBottom = true; check(loader.loadMore(i == 0), "stored next to it");
        if (i == 0) { loader.publish(); loader.manager.adapter.rows.add(new TGMessage(800)); } else loader.hiddenPage(1000);
        sent = loader.requests.size(); if (i == 0) { check(loader.loadMore(true) == (open == 0), "a refused page is asked for each time the chat opens"); } else { SystemClock.now += 1000; runDue(); check(loader.isLoading == (open == 0), "a refused page below is asked for each time the chat opens"); }
        if (open == 0) { check(loader.last().from.getMessageId() == (i == 0 ? 800 : 1000), "the next one"); loader.fail(flood(300)); } else check(loader.requests.size() == sent, "nothing is asked for");
      }
      while (loader.requests.size() == sent && runTimer()) { }
      check(loader.last().from.getMessageId() == (i == 0 ? 800 : 1000) && loader.requests.size() == sent + 1, "after the wait it is");
    }
    // The same of the search for the first unread message.
    {
      MessagesLoader loader = searching(0); int sent = 0; long until = 0;
      for (int open = 0; open < 3; open++) {
        if (open > 0) { loader.reuse(); loader.loadFromMessage(new MessageId(100, 50), MessagesManager.HIGHLIGHT_MODE_UNREAD, true); }
        loader.visibleUnreadAnchor.setNothingShown(true, false); loader.visibleUnreadAnchor.acceptPage(new long[] {900, 51}, new boolean[2], 100000); loader.lastHandler = null; loader.arrived(900);
        loader.continueUnreadSearch(loader.visibleUnreadAnchor, loader.contextId, loader.loadingMode, 0); sent = loader.requests.size(); runDue();
        if (open == 0) { check(loader.requests.size() == ++sent && loader.last().from.getMessageId() == 900, "goes on"); until = SystemClock.now + 300_000; loader.fail(flood(300)); }
        else { SystemClock.now += 5000; runDue(); check(loader.requests.size() == sent && errorsShown == 1 && loader.unreadNavigationPending, "a refused page of the search is asked for each time the chat opens"); }
      }
      check(looper.stream().allMatch(d -> d.due - SystemClock.now <= 5000), "a closed chat is let go soon");
      while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 900, "after the wait it is"); loader.publish(); check(loader.nothingRefused(), "stored now");
    }
    // The oldest stored message, above which the page was refused: the chat is opened right there, or jumps there.
    for (boolean force : new boolean[] {true, false}) {
      MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); check(loader.loadMore(true), "above"); loader.fail(flood(300));
      loader.loadFromMessage(new MessageId(100, 900), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, force); loader.arrived(900); loader.lastHandler = null; loader.isLoading = false; loader.canLoadTop = true;
      check(!loader.loadMore(true), "the messages next to it came, not the refused ones above");
    }
    // Several places refused within one wait: none of them forgets another one.
    {
      MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); check(loader.loadMore(true), "above"); loader.fail(flood(300));
      for (int i = 0; i < 3; i++) { loader.loadFromMessage(new MessageId(100, 300 + i), MessagesManager.HIGHLIGHT_MODE_NORMAL, false); loader.fail(flood(300)); check(!loader.loadMore(true), "a refused jump changes nothing about the page above"); }
    }
    // A forum's topic in the same loader: its pages say nothing about those of all messages, and the other way round.
    {
      MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); check(loader.loadMore(true), "above"); loader.fail(flood(300));
      loader.reuse(); loader.topicId = new TdApi.MessageTopicForum(); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); check(loader.loadMore(true), "the topic isn't refused"); loader.publish();
      loader.reuse(); loader.topicId = null; loader.loadFromStart(new MessageId(100, 0)); loader.publish(); check(!loader.loadMore(true), "a page of a topic changes nothing about the chat's refused one");
      loader = searching(0, 1); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); check(loader.loadMore(true), "above"); loader.fail(flood(300));
      loader.reuse(); loader.topicId = null; loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.noteServerWait(flood(300), loader.historyKey(), true, null); check(loader.loadMore(true), "a page refused in a topic is stored in the chat");
    }
    // Without a wait the server is asked at once.
    MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); loader.loadMore(true, 10, true); int sent = loader.requests.size(); loader.emptyLocalPage();
    check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 900 && !loader.last().onlyLocal && loader.last().limit == 10, "no wait");
    loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); sent = loader.requests.size(); loader.emptyLocalPage();
    check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 0 && !loader.last().onlyLocal, "nothing stored: its end is asked for");
    // Refused at one end, while a page comes at the other one.
    for (boolean above : new boolean[] {false, true}) {
      loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.publish(); loader.manager.adapter.rows.add(new TGMessage(900)); loader.canLoadBottom = true;
      check(loader.loadMore(above), "one end"); loader.fail(flood(300)); check(!loader.loadMore(above), "refused"); check(loader.loadMore(!above), "the other end"); loader.publish(); loader.canLoadBottom = true;
      check(!loader.loadMore(above), "a page at the other end changes nothing about a refused one");
    }
  }

  /** All that is stored at the end of a chat, or up to its saved position, is hidden, and the page after it fails. */
  static void onlyHiddenStored () {
    for (long at : new long[] {0, 70}) for (int wait : new int[] {0, 300}) {
      MessagesLoader loader = searching(0); MessagesManager manager = loader.manager; int errors = 0;
      if (at == 0) loader.loadFromStart(new MessageId(100, 0)); else loader.loadFromMessage(new MessageId(100, at), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true);
      for (int i = 0; i < 3; i++) {
        loader.hiddenPage(60); runTimer(); check(loader.last().from.getMessageId() == 60 && loader.isLoading, "goes on above it"); int sent = loader.requests.size(); long until = SystemClock.now + wait * 1000L;
        loader.fail(wait == 0 ? new TdApi.Error(500, "x") : flood(wait)); check(errorsShown == 1, "the error is shown once"); check(pending() == 1 && (wait != 0 || nextDelay() == 2000L << i), "a chat of hidden messages stays empty for good");
        check(loader.canLoadTop && loader.canLoadBottom == (at != 0), "a new message is shown at the end");
        if (i == 1) { manager.blur(); flushUi(); check(pending() == 0, "not while it is covered"); manager.focus(); runDue(); }
        while (loader.requests.size() == sent && runTimer()) { }
        check(SystemClock.now >= until && loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == at && (at != 0 || loader.last().onlyLocal), "asked for again from the start");
      }
      loader.publish(); check(loader.initialLoadFailures == 0 || !loader.resumeUnreadOnFocus, "and then it is there");
      // Opened again within the wait.
      if (wait == 0 || at != 0) continue;
      loader.hiddenPage(60); loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.hiddenPage(60); runTimer(); long until = SystemClock.now + 300_000; loader.fail(flood(300)); loader.reuse(); loader.loadFromStart(new MessageId(100, 0));
      loader.hiddenPage(60); int sent = loader.requests.size(); while (loader.requests.size() == sent && runTimer()) { }
      check(SystemClock.now >= until && loader.last().from.getMessageId() == 60 && errorsShown == 1, "a refused page is asked for when the chat opens again");
      loader.publish(); check(loader.nothingRefused(), "stored now");
    }
    // Other users are hidden now: what is stored may be visible, and needs no server. Unless nothing is stored.
    for (long at : new long[] {0, 70}) for (boolean covered : new boolean[] {false, true}) for (boolean stored : new boolean[] {true, false}) {
      MessagesLoader loader = searching(0); if (at == 0) loader.loadFromStart(new MessageId(100, 0)); else loader.loadFromMessage(new MessageId(100, at), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true);
      if (stored) { loader.hiddenPage(60); runTimer(); } long until = SystemClock.now + 300_000; loader.fail(flood(300)); int sent = loader.requests.size();
      if (covered) { loader.manager.blur(); flushUi(); } check(loader.resumeHiddenUsersLoad(), "handled"); runDue();
      if (covered) { check(loader.requests.size() == sent, "not while it is covered"); loader.manager.focus(); runDue(); }
      check(loader.requests.size() == sent + (stored ? 1 : 0), stored ? "what is stored is shown at once" : "a refused first page isn't asked for again");
      while (loader.requests.size() == sent && runTimer()) { }
      check(stored || SystemClock.now >= until, "only after the wait"); check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == at, "from the start");
      check(!loader.resumesWithStored, "once");
      if (stored) { loader.hiddenPage(60); SystemClock.now += 5000; runDue(); check(loader.requests.size() == sent + 1 && errorsShown == 1, "still hidden: the refused page waits"); }
    }
    // A message that comes meanwhile is shown, and what is before it comes after the wait.
    MessagesLoader loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.hiddenPage(60); runTimer(); loader.fail(flood(300)); loader.manager.adapter.rows.add(new TGMessage(950)); int sent = loader.requests.size();
    while (loader.requests.size() == sent && runTimer()) { }
    check(loader.last().from.getMessageId() == 950 && loader.last().mode == MessagesLoader.MODE_MORE_TOP, "goes on above the new message");
    // Refused for good: as any chat, nothing more is asked for.
    loader = searching(0); loader.loadFromStart(new MessageId(100, 0)); loader.hiddenPage(60); runTimer(); sent = loader.requests.size(); loader.fail(new TdApi.Error(400, "CHANNEL_PRIVATE")); while (runTimer()) { }
    check(loader.requests.size() == sent && errorsShown == 1, "a refusal ends it");
  }

  /** Messages that arrive while an empty chat waits: they must not become its only rows. */
  static void messageWhileWaiting () {
    for (boolean arrow : new boolean[] {false, true}) for (boolean previous : new boolean[] {false, true}) {
      MessagesLoader loader = searching(900, 1); loader.unreadPreviousCanLoadTop = loader.unreadPreviousCanLoadBottom = previous;
      loader.fail(flood(10)); if (arrow) loader.manager.scrollToStart(false); else check(loader.restartInitialLoad(), "handled"); runDue();
      check(loader.requests.size() == 1 && loader.canLoadBottom && loader.canLoadTop, "the chat still isn't loaded: new messages come with the page");
    }
    MessagesLoader paused = searching(900, 1); paused.canLoadTop = paused.canLoadBottom = false; paused.fail(flood(60));
    check(paused.resumeUnreadOnFocus && paused.canLoadTop && paused.canLoadBottom, "nor while the search is paused");
    MessagesLoader loader = searching(900); loader.unreadPreviousCanLoadTop = loader.unreadPreviousCanLoadBottom = false; loader.manager.blur(); flushUi();
    check(loader.canLoadBottom && loader.canLoadTop, "also while it is covered");
    loader = openedSnapshot(); loader.unreadPreviousCanLoadTop = loader.unreadPreviousCanLoadBottom = false; loader.cancelUnreadNavigation();
    check(loader.canLoadTop && loader.canLoadBottom, "nor the last one of a snapshot");
    loader = openedSnapshot(); loader.historyPreviewShown = false; loader.unreadPreviousCanLoadTop = true; loader.unreadPreviousCanLoadBottom = false; loader.cancelUnreadNavigation();
    check(loader.canLoadTop && !loader.canLoadBottom, "shown rows keep what is known about their ends");
  }

  /** Two tabs of a forum wait on their own. */
  static void waitsOfTwoTabs () {
    MessagesLoader loader = searching(900, 1); loader.fail(flood(100)); loader.noteServerWait(flood(20), "100_0", true, null);
    check(loader.historyPreviewWaitMs() == 100000, "another tab's shorter wait doesn't replace this one"); loader.topicId = null;
    check(loader.historyPreviewWaitMs() == 20000, "and has its own"); SystemClock.now += 30000; loader.noteServerWait(flood(5), "7_0", true, null);
    check(loader.historyPreviewWaitMs() == 0 && loader.historyPreviewAllowedAt.size() == 2, "ended ones are forgotten");
  }

  /** The chat was covered, and its request dropped, before the server's answer came. */
  static void droppedWithServerWait () {
    MessagesLoader loader = searching(900, 1); MessagesManager manager = loader.manager;
    Client.ResultHandler handler = loader.handler(); long context = loader.contextId;
    manager.blur(); flushUi(); loader.fail(context, handler, flood(60), "100_3"); manager.focus(); runDue();
    check(loader.requests.size() == 1 && errorsShown == 0, "the wait holds although the request was dropped");
    while (loader.requests.size() == 1 && runTimer()) { }
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 900, "then it goes on");
    // Another tab of the forum, opened in the same loader, was not asked to wait.
    loader = searching(900, 1); manager = loader.manager; loader.fail(flood(300));
    loader.topicId = null; loader.loadFromMessage(new MessageId(100, 50), MessagesManager.HIGHLIGHT_MODE_UNREAD, true); int sent = loader.requests.size();
    manager.blur(); flushUi(); manager.focus(); runDue();
    check(loader.requests.size() == sent + 1 && loader.last().from.getMessageId() == 50, "the wait of a topic doesn't hold up another tab");
  }

  /** The hidden users changed during the first, silent wait. */
  static void changedWithinServerWait () {
    MessagesLoader loader = searching(900, 1); loader.fail(flood(10));
    check(!loader.resumeHiddenUsersLoad() && loader.restartInitialLoad(), "handled"); runDue();
    check(loader.requests.size() == 1, "the page isn't asked for within the wait");
    while (loader.requests.size() == 1 && runTimer()) { }
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 50 && loader.visibleUnreadAnchor.pages() == 0, "then the search starts over");
    // A chat has the messages before that page.
    loader = searching(900); loader.fail(flood(10)); check(loader.restartInitialLoad(), "handled"); runDue();
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 50 && loader.visibleUnreadAnchor.pages() == 0, "a chat starts over at once");
    loader = searching(0); loader.fail(flood(10)); check(loader.restartInitialLoad(), "handled"); runDue(); check(loader.requests.size() == 1, "unless its first page was refused");
    while (loader.requests.size() == 1 && runTimer()) { } check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 50, "which comes after the wait");
    // Under another page.
    loader = searching(900, 1); loader.fail(flood(60)); loader.manager.blur(); flushUi(); SystemClock.now += 100_000;
    check(loader.resumeHiddenUsersLoad(), "handled"); runDue(); check(loader.requests.size() == 1 && loader.resumeUnreadOnFocus, "a covered chat stays paused");
    loader.manager.focus(); runDue(); check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 50, "and starts over on focus");
    // A stored page came on the screen meanwhile.
    loader = searching(900, 1); MessagesManager manager = loader.manager; loader.fail(flood(10));
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id)); loader.historyPreviewShown = true;
    check(loader.restartInitialLoad(), "handled"); runDue(); check(loader.requests.size() == 1, "a shown page waits as well");
    while (loader.requests.size() == 1 && runTimer()) { }
    check(loader.requests.size() == 2 && loader.last().highlight == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE && manager.adapter.rows.size() == 3, "and is replaced around its row");
  }

  /** The server refuses the page of the search for good. */
  static void refusedSearch () {
    MessagesLoader loader = searching(0); loader.fail(new TdApi.Error(400, "MSG_ID_INVALID")); while (runTimer()) { }
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 0 && loader.last().onlyLocal && errorsShown == 1, "a chat shows its saved messages at once");
    for (int kind = 1; kind < 3; kind++) {
      loader = searching(0, kind); check(loader.canLoadBottom, "new messages wait for the search");
      loader.fail(new TdApi.Error(400, "TOPIC_DELETED")); while (runTimer()) { }
      check(loader.requests.size() == 1 && errorsShown == 1, "a topic has none, and asks for nothing more");
      check(!loader.canLoadBottom, "but new messages are shown");
    }
    loader = openedSnapshot(); loader.fail(new TdApi.Error(400, "CHANNEL_PRIVATE")); while (runTimer()) { }
    check(loader.requests.size() == 1 && loader.historyPreviewShown, "a shown page stays, without further requests");
  }

  /** The arrow, or a tap on the open tab, while nothing is shown yet. */
  static void endWhileSearching () {
    MessagesLoader loader = searching(900);
    loader.manager.scrollToStart(false); while (runTimer()) { }
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 0 && !loader.unreadNavigationPending && loader.manager.bottomScrolls == 0, "opens the end");
  }

  /** The hidden users changed before the first page came. */
  static void changedBeforeFirstPage () {
    MessagesLoader loader = openedSnapshot(); MessagesManager manager = loader.manager;
    check(loader.restartInitialLoad() && loader.last().from.getMessageId() == 50 && loader.unreadNavigationPending && manager.adapter.rows.size() == 3,
      "a search for the first unread message starts over and keeps the shown page");
    loader.historyPreviewShown = false; manager.adapter.rows.clear();
    check(loader.restartInitialLoad() && loader.last().from.getMessageId() == 50 && loader.requests.size() == 3 && loader.unreadNavigationPending,
      "also without a page");
    loader.unreadNavigationPending = false; loader.publish(); manager.adapter.rows.add(new TGMessage(60));
    check(!loader.restartInitialLoad() && loader.requests.size() == 3, "a loaded page is only filtered again");
    manager.adapter.rows.clear();
    check(!loader.restartInitialLoad() && loader.requests.size() == 3, "also when nothing of it is left");
    loader.loadFromMessage(new MessageId(100, 70), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true); manager.adapter.rows.clear();
    check(loader.restartInitialLoad() && loader.last().from.getMessageId() == 70 && loader.last().highlight == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE,
      "a saved position stays the target");
    loader.loadFromStart(new MessageId(100, 0), false); int sent = loader.requests.size();
    check(!loader.restartInitialLoad() && loader.requests.size() == sent, "the end is loaded the usual way");
  }

  /** The chat slides in once its first messages are there, or won't be soon. */
  static void slidesIn () {
    uiQueue.clear(); looper.clear(); timerDelays.clear();
    MessagesManager manager = new MessagesManager(new Tdlib()); MessagesLoader loader = new MessagesLoader(manager); manager.focused = false;
    loader.loadFromMessage(new MessageId(100, 70), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true); flushUi();
    check(manager.networkSent == 0 && loader.requests.size() == 1, "waits for its first page");
    loader.hiddenPage(60); flushUi();
    check(manager.networkSent == 1, "a first page of hidden messages holds the slide");
    while (runTimer()) { }
    check(loader.requests.size() == 1, "the next one waits for the chat to be in place"); manager.focus();
    check(loader.requests.size() == 2 && loader.last().from.getMessageId() == 60, "and is loaded then");
    loader.publish(); manager.adapter.rows.add(new TGMessage(50)); int sent = manager.networkSent;
    check(loader.loadMore(true, 50, false), "above"); loader.hiddenPage(40); flushUi();
    check(manager.networkSent == sent, "later pages have nothing to do with it");
    loader = new MessagesLoader(manager = new MessagesManager(new Tdlib()));
    loader.loadFromMessage(new MessageId(100, 70), MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, true); loader.hiddenPage(60); loader.reuse(); flushUi();
    check(manager.networkSent == 0, "another chat waits for its own page");
    loader = searching(0); sent = loader.manager.networkSent; loader.fail(new TdApi.Error(500, "x"));
    check(loader.manager.networkSent == sent + 1 && loader.unreadNavigationPending, "a failed first page holds the slide");
  }

  /** Only hidden messages up to the saved position. */
  static void hiddenSavedPosition () {
    MessagesLoader loader = openedSnapshot(); int first = MessagesLoader.MODE_INITIAL;
    loader.scrollMessageId = new MessageId(100, 70);
    check(loader.onlyHiddenBefore(first, true, false, 0, 4), "nothing to show there");
    check(loader.onlyHiddenBefore(MessagesLoader.MODE_REPEAT_INITIAL, true, false, 0, 1), "nor after a repeated request");
    check(!loader.onlyHiddenBefore(first, true, false, 2, 4), "a visible message is enough");
    check(!loader.onlyHiddenBefore(first, true, false, 0, 0), "an empty page says nothing about hidden messages");
    loader.hiddenInitial.pages = 2;
    check(loader.onlyHiddenBefore(first, true, false, 0, 0), "unless hidden pages were skipped before it");
    check(!loader.onlyHiddenBefore(MessagesLoader.MODE_MORE_TOP, true, false, 0, 4) && !loader.onlyHiddenBefore(first, true, true, 0, 4), "neither further pages nor the unread search");
    loader.scrollMessageId = new MessageId(100, 0);
    check(!loader.onlyHiddenBefore(first, true, false, 0, 4), "the end isn't loaded again");
  }

  /** A normal page keeps its existing arrow paths. */
  static void arrowNormalPage () {
    uiQueue.clear(); looper.clear(); timerDelays.clear();
    MessagesManager manager = new MessagesManager(new Tdlib()); MessagesLoader loader = new MessagesLoader(manager);
    for (long id = 90; id > 60; id -= 10) manager.adapter.rows.add(new TGMessage(id));
    loader.canLoadBottom = true;
    manager.scrollToStart(false);
    check(loader.requests.size() == 1 && loader.last().toEnd() && loader.retainingHistory && manager.adapter.resets == 0,
      "a page above the end keeps its rows while the end loads");
    manager.scrollToStart(false);
    check(loader.requests.size() == 1, "repeated taps share the retained end request");
    loader.retainingHistory = false; loader.isLoading = false; loader.lastHandler = null; loader.canLoadBottom = false;
    manager.scrollToStart(false);
    check(loader.requests.size() == 1 && manager.bottomScrolls == 1, "at the end the arrow only scrolls");
  }

  public static void main (String[] args) {
    switch (args[0]) {
      case "cancel": cancelledUnread(); break;
      case "failures": boundedFailures(); break;
      case "blur": blurredAndStale(); break;
      case "stale": staleRetry(); break;
      case "pages": pageErrors(); break;
      case "fallback": unreadFallback(); break;
      case "subtitle": cancelWithoutSnapshot(); break;
      case "close": closeReleasesPage(); break;
      case "reuse": reuseKeepsServerWait(); break;
      case "focus": focusKeepsServerWait(); break;
      case "arrow": arrowLatest(true); arrowLatest(false); break;
      case "arrow-drag": arrowThenDrag(); break;
      case "arrow-normal": arrowNormalPage(); break;
      case "hidden-stretch": skippedHidden(); break;
      case "unread-dropped": droppedUnreadSearch(); break;
      case "unread-dragged": draggedUnreadSearch(); break;
      case "unread-paused": pausedUnreadSearch(); break;
      case "unread-failed": failedUnreadSearch(); break;
      case "unread-wait": searchServerWait(); longWaitsInARow(); break;
      case "unread-refused": refusedSearch(); break;
      case "unread-wait-end": endWithinServerWait(); break;
      case "unread-wait-dropped": droppedWithServerWait(); waitsOfTwoTabs(); break;
      case "unread-wait-message": messageWhileWaiting(); break;
      case "first-page-failed": failedFirstPage(); break;
      case "first-page-message": messageBeforeFirstPage(); break;
      case "hidden-wait": hiddenPagesWithinServerWait(); break;
      case "scroll-wait": scrollWithinServerWait(); break;
      case "scroll-end": scrollAtReachedEnd(); break;
      case "unread-wait-changed": changedWithinServerWait(); break;
      case "unread-end": endWhileSearching(); break;
      case "filter-changed": changedBeforeFirstPage(); break;
      case "hidden-saved": hiddenSavedPosition(); break;
      case "slide": slidesIn(); break;
      case "refused-pages": refusedPages(); break;
      case "opened-again": openedAgainWithinServerWait(); break;
      case "only-hidden": onlyHiddenStored(); break;
      default: throw new AssertionError(args[0]);
    }
    System.out.println("history snapshot recovery " + args[0] + ": " + checks + " checks passed");
  }
}
'''


def sources(loader_text=None, manager_text=None):
    loader = loader_text or LOADER.read_text(encoding="utf-8")
    manager = manager_text or MANAGER.read_text(encoding="utf-8")
    max_retries = re.search(r"static final int MAX_HISTORY_PREVIEW_RETRIES = \d+;", loader).group(0)
    return (HARNESS.replace("/* LOADER_METHODS */", "\n".join(method(loader, s) for s in LOADER_METHODS))
            .replace("/* MANAGER_METHODS */", "\n".join(method(manager, s) for s in MANAGER_METHODS))
            .replace("/* SCROLL_LISTENER */", method(manager, SCROLL_LISTENER))
            .replace("/* MAX_RETRIES */", max_retries)
            .replace("/* MAX_WAIT */", re.search(r"private static final long MAX_UNREAD_SEARCH_WAIT_MS = [^;]+;", loader).group(0))
            .replace("/* ANCHOR */", re.sub(r"package [^;]+;", "", ANCHOR.read_text(encoding="utf-8")).replace("public final class", "static final class"))
            .replace("/* ONLY_HIDDEN_BEFORE */", re.search(r"final boolean onlyHiddenBefore = .*?;", loader, re.S).group(0))
            .replace("/* HIDDEN_PAGE */", method(loader, "if (canContinueFilteredPage)"))
            .replace("/* EMPTY_LOCAL_PAGE */", method(loader, "if (loadingLocal) {\n        if (items.isEmpty()) {"))
            .replace("/* FORUMS */", "static class XgramForums {\n" +
                     method(FORUMS.read_text(encoding="utf-8"), "public static long retryAfterMs (") +
                     method(FORUMS.read_text(encoding="utf-8"), "public static boolean isPermanentError (") + "\n}"))


class HistoryPreviewRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="history-preview-recovery-")
        cls.compile(cls.temp.name, sources())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @staticmethod
    def compile(directory, source):
        java = Path(directory) / "Harness.java"
        java.write_text(source, encoding="utf-8")
        subprocess.run(["javac", "-d", directory, str(java)], check=True)

    def run_case(self, scenario, directory=None):
        return subprocess.run(["java", "-ea", "-cp", directory or self.temp.name, "Harness", scenario],
                              capture_output=True, text=True, timeout=120)

    def assert_passes(self, scenario):
        result = self.run_case(scenario)
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def test_cancelled_unread_navigation_reloads_around_visible_snapshot(self):
        self.assert_passes("cancel")

    def test_failed_snapshot_requests_retry_with_bounded_backoff(self):
        self.assert_passes("failures")

    def test_blurred_page_waits_for_focus_and_navigation_drops_retry(self):
        self.assert_passes("blur")

    def test_stale_retry_generation_is_removed(self):
        self.assert_passes("stale")

    def test_page_errors_keep_header_and_pagination(self):
        self.assert_passes("pages")

    def test_unread_fallback_is_not_reloaded_twice(self):
        self.assert_passes("fallback")

    def test_cancel_without_snapshot_clears_subtitle(self):
        self.assert_passes("subtitle")

    def test_closing_page_removes_long_flood_wait_callback(self):
        self.assert_passes("close")

    def test_reused_page_removes_callback_and_keeps_server_wait(self):
        self.assert_passes("reuse")

    def test_focus_resumes_after_server_wait_only(self):
        self.assert_passes("focus")

    def test_arrow_on_snapshot_requests_history_end_once(self):
        self.assert_passes("arrow")

    def test_drag_replaces_pending_end_request(self):
        self.assert_passes("arrow-drag")

    def test_arrow_on_normal_page_keeps_existing_paths(self):
        self.assert_passes("arrow-normal")

    def test_hidden_stretch_continues_from_its_cursor(self):
        self.assert_passes("hidden-stretch")

    def test_dropped_unread_search_starts_over_only_without_rows(self):
        self.assert_passes("unread-dropped")

    def test_drag_on_an_empty_list_goes_on_searching(self):
        self.assert_passes("unread-dragged")

    def test_hidden_users_changed_before_the_first_page(self):
        self.assert_passes("filter-changed")

    def test_saved_position_among_hidden_messages(self):
        self.assert_passes("hidden-saved")

    def test_chat_slides_in(self):
        self.assert_passes("slide")

    def test_pages_refused_for_good(self):
        self.assert_passes("refused-pages")

    def test_negative_wait_from_another_place(self):
        self.negative("onlyLocal || !isNextPageOnServer(fromTop) ? 0", "onlyLocal ? 0", "scroll-wait", "a chat goes on in what is stored")

    def test_negative_refused_page_asked_for_again(self):
        self.negative(self.REFUSED, "", "scroll-wait", "not asked for again")

    def test_negative_page_that_came_still_refused(self):
        self.negative("      pages.remove(pageKey(fromTop, fromMessageId));\n", "", "opened-again", "and then it is stored")

    def test_negative_one_refused_page_for_both_ends(self):
        self.negative('return (fromTop ? "above " : "below ") + ', 'return ', "scroll-wait", "a page that came is stored")

    REFUSED = "      refusedPages.computeIfAbsent(historyKey, key -> java.util.concurrent.ConcurrentHashMap.newKeySet()).add(pageKey(fromTop, fromMessageId));\n"

    def test_negative_refused_in_an_earlier_wait(self):
        self.negative("    refusedPages.keySet().retainAll(historyPreviewAllowedAt.keySet()); // may be asked for again since then\n", "", "scroll-wait", "refused before that wait, maybe stored since")

    def test_negative_hidden_page_holds_the_slide(self):
        self.negative("          if (contextId == continuationContextId) manager.onNetworkRequestSent();", "", "slide",
                      "a first page of hidden messages holds the slide")

    def test_negative_failed_page_holds_the_slide(self):
        self.negative("            if (contextId == currentContextId) manager.onNetworkRequestSent();", "", "slide",
                      "a failed first page holds the slide")

    def test_negative_drag_leaves_an_empty_chat(self):
        self.negative("      if (isUnreadSearchWithoutRows()) {", "      if (false) {", "unread-dragged",
                      "the search goes on")

    def test_paused_search_goes_on(self):
        self.assert_passes("unread-paused")

    def test_failed_search_does_not_leave_an_empty_chat(self):
        self.assert_passes("unread-failed")

    def test_end_asked_for_while_searching(self):
        self.assert_passes("unread-end")

    def test_search_waits_as_long_as_the_server_asks(self):
        self.assert_passes("unread-wait")

    def test_end_within_the_server_wait(self):
        self.assert_passes("unread-wait-end")

    def test_wait_of_a_dropped_request(self):
        self.assert_passes("unread-wait-dropped")
        handler = method(LOADER.read_text(encoding="utf-8"), "private Client.ResultHandler newHandler (")
        self.assertIn("askedHistoryKey = historyKey();", handler[:handler.index("onResult")])
        self.assertIn("askedAbove = isLoadingAbove();\n    final MessageId askedFrom = lastFromMessageId;", handler[:handler.index("onResult")])
        self.assertLess(handler.index("noteServerWait((TdApi.Error) object, askedHistoryKey, askedAbove, askedFrom);"), handler.index("contextId != currentContextId"))
        self.assertLess(handler.index("notePageStored((TdApi.Messages) object, askedHistoryKey, askedAbove, askedFrom);"), handler.index("contextId != currentContextId"))

    def test_hidden_users_change_within_the_server_wait(self):
        self.assert_passes("unread-wait-changed")

    def test_negative_end_within_the_server_wait(self):
        self.negative("    if (postponeEnd()) return;\n", "", "unread-wait-end", "a topic asks for nothing within the server's wait")

    def test_failed_first_page_of_a_topic(self):
        self.assert_passes("first-page-failed")

    def test_message_while_an_empty_chat_waits(self):
        self.assert_passes("unread-wait-message")

    def test_negative_message_becomes_the_only_row(self):
        self.negative("canLoadBottom = !isLoaded || unreadPreviousCanLoadBottom;", "canLoadBottom = unreadPreviousCanLoadBottom;", "unread-wait-message", "new messages come with the page")

    def test_negative_message_ends_the_retry_of_a_first_page(self):
        self.negative("canLoadBottom = isServerHistory() || !scrollMessageId.isHistoryEnd();", "", "first-page-failed", "doesn't become the only row")

    def test_negative_failed_first_page_given_up(self):
        self.negative("} else if (!unreadNavigationPending && specialMode ==", "} else if (false && specialMode ==", "first-page-failed", "asked for again")

    def test_negative_end_forgotten(self):
        self.negative("    resumeTarget = new MessageId(getChatId(), 0);\n", "", "unread-wait-end", "then its end is asked for")

    def test_negative_wait_of_another_tab(self):
        self.negative("historyPreviewAllowedAt.get(historyKey());", "historyPreviewAllowedAt.values().stream().max(Long::compare).orElse(null);", "unread-wait-dropped", "and has its own")

    def test_negative_change_within_the_server_wait(self):
        self.negative("if (unreadNavigationPending && historyPreviewWaitMs() > 0) {", "if (false) {", "unread-wait-changed", "isn't asked for within the wait")

    def test_negative_new_messages_hidden_after_refusal(self):
        self.negative("          canLoadBottom = false; // It would", "          // It would", "unread-refused", "but new messages are shown")

    def test_negative_refused_page_under_a_snapshot(self):
        self.negative("if (XgramForums.isPermanentError(error) || ++historyPreviewFailures", "if (++historyPreviewFailures", "unread-refused", "without further requests")

    def test_negative_error_shown_each_time(self):
        self.negative("      if (isNewError) UI.showError(error);\n", "      UI.showError(error);\n", "unread-failed", "the error is shown once")

    def test_refused_search(self):
        self.assert_passes("unread-refused")

    def test_negative_failed_search_leaves_an_empty_chat(self):
        self.negative("if (manager.isFocused()) scheduleHistoryPreviewReload(currentContextId, retryDelay);", "", "unread-failed", "less and less often")

    def test_negative_failed_search_opens_the_end(self):
        self.negative("      if (isPausedSearch) {\n", "      if (isPausedSearch) { loadFromStart(new MessageId(getChatId(), 0)); }\n      if (isPausedSearch) {\n", "unread-failed", "the error is shown once")

    def test_negative_return_within_the_server_wait(self):
        self.negative("long wait = isPaused && needsServer ? historyPreviewWaitMs() : 0;", "long wait = 0;", "unread-wait", "asks for nothing within the server's wait")

    def test_negative_server_wait_not_noted(self):
        self.negative("    historyPreviewAllowedAt.merge(historyKey, now + serverWait, Math::max);\n", "", "unread-wait", "asks for nothing within the server's wait")

    def test_negative_refused_page_is_asked_for_again(self):
        self.negative(" &&\n          !XgramForums.isPermanentError(error)) {", ") {", "unread-refused", "shows its saved messages at once")

    def test_negative_refused_topic_asks_for_its_end(self):
        self.negative("            (isUnreadSearch || initialLoad", "            false && (isUnreadSearch || initialLoad", "unread-refused", "asks for nothing more")

    def test_negative_paused_search_starts_over(self):
        self.negative("true, pausedUnreadSearch);", "true, null);", "unread-paused", "goes on where it was")

    def test_negative_changed_users_reload_a_loaded_page(self):
        self.negative("if (historyPublished || scrollMessageId == null ||", "if (scrollMessageId == null ||", "filter-changed",
                      "also when nothing of it is left")

    def test_negative_hidden_stretch_restarts_at_visible_row(self):
        self.negative("hiddenCursor != null ? hiddenCursor : getStartTop()", "getStartTop()", "hidden-stretch",
                      "scrolling goes on where the hidden stretch was left")

    def test_negative_hidden_stretches_share_one_state(self):
        self.negative("return mode == MODE_MORE_TOP ? hiddenAbove : mode == MODE_MORE_BOTTOM ? hiddenBelow : hiddenInitial;", "return hiddenAbove;",
                      "hidden-stretch", "the other direction loads meanwhile")

    def test_negative_initial_load_over_rows(self):
        self.negative("isPaused && manager.getAdapter().getMessageCount() == 0;", "isPaused;", "unread-dropped",
                      "rows that came meanwhile aren't loaded over")

    def test_message_before_the_first_page_of_a_topic(self):
        self.assert_passes("first-page-message")

    def test_scrolling_asks_for_nothing_within_the_servers_wait(self):
        self.assert_passes("scroll-wait")

    def test_scrolling_at_a_reached_end_reads_only_flags(self):
        self.assert_passes("scroll-end")

    def test_negative_rows_looked_through_at_a_reached_end(self):
        self.negative("    if (fromTop ? !canLoadTop() : !(isPageWaiting ? listCanLoadBottom : hasMoreBelow)) {", "    if (false) {",
                      "scroll-end", "rows are looked through at an end that is reached")

    def test_negative_rows_looked_through_for_the_server(self):
        self.negative("    if (refusedPages.isEmpty()) return false; // without looking through the rows for their edge\n", "",
                      "scroll-end", "one look for the page below")

    def test_negative_message_before_the_first_page_ends_the_retries(self):
        self.negative("(failedMode == MODE_INITIAL || failedMode == MODE_MORE_TOP) && !historyPublished && !historyPreviewShown)) {", "false)) {",
                      "first-page-message", "the messages before it are asked for later")

    def test_negative_failed_page_before_a_new_message_ends_the_retries(self):
        self.negative("(failedMode == MODE_INITIAL || failedMode == MODE_MORE_TOP) && !historyPublished", "failedMode == MODE_INITIAL && !historyPublished",
                      "first-page-message", "a page before it that failed is asked for later")

    def test_hidden_pages_within_the_servers_wait(self):
        self.assert_passes("hidden-wait")

    HIDDEN_PAGE_WAIT = ("final long wait = isInitialPage ? initialPageWaitMs(continuationMode, fromTop, continuationMessageId) :\n"
                        "            isPageOnServer(fromTop, continuationMessageId) ? historyPreviewWaitMs() : 0;")

    def test_chat_opened_again_within_the_servers_wait(self):
        self.assert_passes("opened-again")

    def test_chat_with_only_hidden_messages_stored(self):
        self.assert_passes("only-hidden")

    def test_negative_refused_page_asked_for_by_each_opening(self):
        self.negative("            loadMore(loadingMode == MODE_MORE_TOP, lastLimit, false); // unless the server refused it until later\n",
                      "            load(lastFromMessageId, lastOffset, lastLimit, loadingMode, false, loadingAllowMoreTop, loadingAllowMoreBottom);\n",
                      "opened-again", "a refused page is asked for each time the chat opens")

    def test_negative_refused_page_after_a_hidden_one(self):
        self.negative(self.HIDDEN_PAGE_WAIT, "final long wait = isServerHistory() ? historyPreviewWaitMs() : 0;",
                      "opened-again", "a refused page is asked for each time the chat opens")

    def test_negative_any_page_forgets_the_refused_one(self):
        self.negative("if (fromTop ? fromMessageId.isHistoryEnd() || oldestId < fromMessageId.getMessageId() : newestId > fromMessageId.getMessageId()) {", "if (true) {",
                      "opened-again", "the messages next to it came, not the refused ones above")

    def test_negative_page_at_the_other_end_forgets_the_refused_one(self):
        self.negative("return loadingMode == MODE_MORE_TOP || loadingMode != MODE_MORE_BOTTOM && !unreadNavigationPending;", "return loadingMode != MODE_MORE_TOP;", "scroll-wait", "not asked for again")

    def test_negative_page_of_the_search_not_remembered(self):
        self.negative(" || loadingMode != MODE_MORE_BOTTOM && !unreadNavigationPending;", " || loadingMode != MODE_MORE_BOTTOM;", "opened-again", "a refused page of the search is asked for each time the chat opens")

    def test_negative_search_asks_for_a_refused_page(self):
        self.negative("final long wait = initialPageWaitMs(mode, false, unreadSearchPage(navigation));", "final long wait = 0;", "opened-again",
                      "a refused page of the search is asked for each time the chat opens")

    def test_negative_hidden_page_below(self):
        self.negative("final boolean fromTop = continuationMode != MODE_MORE_BOTTOM;", "final boolean fromTop = true;", "opened-again", "a refused page below is asked for each time the chat opens")

    def test_negative_chat_waits_with_what_is_stored(self):
        self.negative("target != null ? !resumesWithStored || isPageOnServer(true, target)", "target != null ? true", "only-hidden", "what is stored is shown at once")

    def test_negative_refused_first_page_asked_for_again(self):
        self.negative("target != null ? !resumesWithStored || isPageOnServer(true, target)", "target != null ? !resumesWithStored", "only-hidden", "a refused first page isn't asked for again")

    def test_negative_changed_users_within_the_first_wait(self):
        self.negative("isPageOnServer(false, pausedUnreadSearch != null ? unreadSearchPage(pausedUnreadSearch) : new MessageId(getChatId(), unreadNavigationBoundary))", "true", "unread-wait-changed", "a chat starts over at once")

    def test_negative_only_hidden_messages_stay_an_empty_chat(self):
        self.negative("} else if (!unreadNavigationPending && specialMode ==", "} else if (!unreadNavigationPending && isServerHistory() && specialMode ==", "only-hidden", "stays empty for good")

    def test_negative_first_page_not_remembered_as_refused(self):
        self.negative(self.REFUSED, "      if (loadingMode == MODE_MORE_TOP) " + self.REFUSED.strip() + "\n", "only-hidden", "a refused page is asked for when the chat opens again")

    def test_negative_new_message_held_back(self):
        self.negative("canLoadBottom = isServerHistory() || !scrollMessageId.isHistoryEnd();", "canLoadBottom = true;", "only-hidden", "a new message is shown at the end")

    def test_negative_hidden_page_asked_for_within_the_servers_wait(self):
        self.negative(self.HIDDEN_PAGE_WAIT, "final long wait = 0;",
                      "hidden-wait", "a hidden page is skipped after the server's wait")

    def test_negative_nothing_loads_what_is_before_a_new_message(self):
        self.negative("if (!resumeHistoryPreview() && !retryFilterReload() && isPaused) loadMore(true);", "resumeHistoryPreview();",
                      "first-page-message", "and comes from where it was left")

    def test_negative_each_scroll_asks_within_the_servers_wait(self):
        self.negative("final long wait = onlyLocal || !isNextPageOnServer(fromTop) ? 0 : historyPreviewWaitMs();", "final long wait = 0;",
                      "scroll-wait", "not asked for again")

    def test_negative_covered_chat_searches(self):
        self.negative("if (manager.isFocused()) resumeUnreadNavigation(); // else focus does", "resumeUnreadNavigation();",
                      "unread-wait-changed", "a covered chat stays paused")

    def test_negative_paused_search_shows_a_new_message_alone(self):
        self.negative("""        unreadAnchorMessages.clear();
        canLoadTop = canLoadBottom = true; // new messages come with the page, not as the only row
""", "        unreadAnchorMessages.clear();\n", "unread-wait-message", "nor while the search is paused")

    def test_negative_refused_position_hides_new_messages(self):
        self.negative("(isUnreadSearch || initialLoad && XgramForums.isPermanentError(error))", "isUnreadSearch",
                      "first-page-failed", "new messages are shown then")

    def negative(self, old, new, scenario, message, target=LOADER):
        text = target.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, old)
        changed = text.replace(old, new)
        with tempfile.TemporaryDirectory(prefix="history-preview-baseline-") as tmp:
            if target == LOADER:
                self.compile(tmp, sources(loader_text=changed))
            else:
                self.compile(tmp, sources(manager_text=changed))
            result = self.run_case(scenario, tmp)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)

    def test_negative_cancel_without_continuation_stays_read_only(self):
        self.negative("        continueHistoryPreview(context, null);\n      } else if (", "      } else if (", "cancel",
                      "cancelled unread navigation left the snapshot read-only")

    def test_negative_cancel_keeps_updating_subtitle(self):
        self.negative("        manager.controller().setHistoryLoading(false, false); // Nothing is being updated anymore.\n", "",
                      "subtitle", "cancelled navigation must clear the updating subtitle")

    def test_negative_error_without_continuation_stays_read_only(self):
        self.negative("      if (!hasFallback) continueHistoryPreview(currentContextId, error);\n", "", "failures",
                      "retries must be bounded, got 1")

    def test_negative_unbounded_retries(self):
        self.negative("++historyPreviewFailures > MAX_HISTORY_PREVIEW_RETRIES", "++historyPreviewFailures < 0",
                      "failures", "retries must be bounded")

    def test_negative_page_error_marks_header(self):
        self.negative("(initialLoad || historyPreviewShown)", "true", "pages",
                      "a failed page must not mark the header as failed")

    # The first round only ignored a stale callback by contextId; it still held the page.
    REUSE_CANCEL = ("    // Closing or renavigating removes the pending reload itself; historyPreviewAllowedAt stays.\n"
                    "    cancelHistoryPreviewRetry();\n")

    def test_negative_reuse_keeps_callback_stale_generation(self):
        self.negative(self.REUSE_CANCEL, "", "stale", "a reused page must remove the old retry callback")

    def test_negative_reuse_keeps_callback_closed_page(self):
        self.negative(self.REUSE_CANCEL, "", "close", "closing the page must remove the pending snapshot reload")

    def test_negative_blur_keeps_callback(self):
        self.negative("    loader.pauseHistoryPreview();\n", "", "focus",
                      "leaving the page must remove the pending reload", target=MANAGER)

    def test_negative_focus_bypasses_server_wait(self):
        self.negative("    if (wait > 0) {\n      scheduleHistoryPreviewReload(contextId, wait); // Never",
                      "    if (false) {\n      scheduleHistoryPreviewReload(contextId, wait); // Never", "focus",
                      "focus must not bypass the server wait")

    def test_negative_reuse_forgets_server_wait(self):
        self.negative("    historyPreviewToEnd = false;\n    manager.controller().setHistoryLoading(false, false);",
                      "    historyPreviewToEnd = false;\n    historyPreviewAllowedAt.clear();\n    manager.controller().setHistoryLoading(false, false);",
                      "reuse", "a reused page must not reload before the server's wait ends")

    def test_negative_arrow_reloads_old_anchor(self):
        # First-round arrow: scroll the snapshot, then reload around the old visible row.
        old = ("    if (loader.isShowingHistoryPreview()) {\n"
               "      // The snapshot may be older than the chat: keep it on screen and replace it with the history end.\n"
               "      scrollToBottom(true);\n"
               "      loader.showHistoryPreviewEnd();\n"
               "    } else if (isBlank || loader.canLoadBottom()) {\n"
               "      loadFromStart();\n"
               "    } else {\n"
               "      scrollToBottom(true);\n"
               "    }\n")
        new = ("    if (!loader.isShowingHistoryPreview() && loader.canLoadBottom()) {\n"
               "      loadFromStart();\n"
               "    } else {\n"
               "      scrollToBottom(true);\n"
               "      loader.resumeHistoryPreview();\n"
               "    }\n")
        self.negative(old, new, "arrow", "one tap on a snapshot must request the history end", target=MANAGER)

    def test_negative_arrow_taps_restart_end_request(self):
        self.negative("    if (historyPreviewToEnd && pending) return; // Repeated taps share the pending end request.\n", "",
                      "arrow", "repeated taps must share the end request")

    def test_negative_drag_keeps_end_request(self):
        self.negative("  public void onHistoryPreviewDragged () {\n    if (historyPreviewToEnd && historyPreviewShown && !historyPublished) {",
                      "  public void onHistoryPreviewDragged () {\n    if (false) {", "arrow-drag",
                      "a drag replaces the end request with one around the visible row")


if __name__ == "__main__":
    unittest.main()

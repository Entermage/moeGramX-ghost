/*
 * This file is a part of Telegram X
 * Copyright © 2014 (tgx-android@pm.me)
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 *
 * File created on 24/09/2015 at 23:57
 */
package org.thunderdog.challegram.component.chat;

import android.os.SystemClock;
import android.widget.Toast;

import androidx.annotation.Nullable;
import androidx.annotation.StringRes;
import androidx.collection.LongSparseArray;

import org.drinkless.tdlib.Client;
import org.drinkless.tdlib.TdApi;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.thunderdog.challegram.BuildConfig;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.config.Config;
import org.thunderdog.challegram.core.Background;
import org.thunderdog.challegram.core.Lang;
import org.thunderdog.challegram.data.ChatEventUtil;
import org.thunderdog.challegram.data.TD;
import org.thunderdog.challegram.data.TGMessage;
import org.thunderdog.challegram.data.TdApiExt;
import org.thunderdog.challegram.data.ThreadInfo;
import org.thunderdog.challegram.emoji.EmojiCodes;
import org.thunderdog.challegram.telegram.Tdlib;
import org.thunderdog.challegram.telegram.TdlibDelegate;
import org.thunderdog.challegram.telegram.TdlibMessageViewer;
import org.thunderdog.challegram.tool.Strings;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.unsorted.Settings;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.List;
import java.util.TreeMap;

import moe.kirao.mgx.MoexMessageFilter;
import moe.kirao.mgx.MoexShadowUnreadManager;
import moe.kirao.mgx.topics.XgramForums;

import me.vkryl.core.DateUtils;
import me.vkryl.core.MathUtils;
import me.vkryl.core.StringUtils;
import me.vkryl.core.lambda.RunnableData;
import tgx.td.ChatId;
import tgx.td.MessageId;
import tgx.td.Td;
import tgx.td.TdConstants;

public class MessagesLoader implements Client.ResultHandler {
  private static final boolean DEBUG_HANDLER = false;
  private static final int CHUNK_SIZE_BIG = 50;
  private static final int CHUNK_SIZE_SMALL = 19;

  private static final int CHUNK_SEARCH_OFFSET = -19;
  private static final int CHUNK_SIZE_SEARCH = -CHUNK_SEARCH_OFFSET + 14;

  private static final int CHUNK_SIZE_BOTTOM = 31;
  private static final int CHUNK_BOTTOM_OFFSET = -30;

  private static final int FILTERED_PAGE_CHUNK_SIZE = 100;
  private static final int FILTERED_PAGE_BOTTOM_OFFSET = -(FILTERED_PAGE_CHUNK_SIZE - 1);
  private static final long FILTERED_PAGE_CONTINUATION_DELAY_MS = 500L;
  private static final long FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS = 5000L;
  /** So many pages without a visible message are skipped by themselves; the next ones when the user scrolls on. */
  private static final int FILTERED_PAGE_MAX_CONTINUATIONS = 10;

  private static long filteredPageContinuationDelay (int continuationCount) {
    int delayStep = Math.min(4, Math.max(0, continuationCount - 1) / 8);
    return Math.min(FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS,
      FILTERED_PAGE_CONTINUATION_DELAY_MS << delayStep);
  }

  public static final int MODE_INITIAL = 0;
  public static final int MODE_MORE_TOP = 1;
  public static final int MODE_MORE_BOTTOM = 2;
  public static final int MODE_REPEAT_INITIAL = 3;

  private final MessagesManager manager;
  private final Tdlib tdlib;

  private volatile boolean canLoadTop;
  private volatile boolean canLoadBottom;

  private boolean isLoading;
  private volatile boolean historyPreviewShown, historyPublished;
  private boolean historyPreviewAttempted;
  // The local topic scan this page started, until it ends: blur, reuse and the history arriving end it.
  private final java.util.concurrent.atomic.AtomicReference<LocalTopicHistory> localTopicScan = new java.util.concurrent.atomic.AtomicReference<>();
  private volatile boolean retainingHistory;
  private boolean retainedCanLoadTop, retainedCanLoadBottom;
  private int retainedScrollActions;

  public boolean isRetainingHistory () { return retainingHistory; }

  // A page was read, which changed canLoadTop and canLoadBottom, but isn't shown yet: the ends of the list are still
  // those from before. A new message must not be put before the rows of the page, and a tap may come first.
  private volatile boolean isPageWaiting;
  private volatile boolean listCanLoadTop, listCanLoadBottom;

  // The newest message that came since the last request without becoming a row, as the list didn't reach its end.
  private long missedMessageId;

  public void noteMissedMessage (long messageId) {
    missedMessageId = Math.max(missedMessageId, messageId);
  }

  /** The message up to which the list was read, if there are rows after it: others are missing before those. Else 0. */
  public long readUntilMessageId () {
    final MessageId readUntil = hiddenBelow.cursor;
    return readUntil != null && canLoadBottom() ? readUntil.getMessageId() : 0;
  }

  private boolean cancelRetainedHistoryOnScroll () {
    if (!retainingHistory || manager.getUserScrollActionsCount() == retainedScrollActions) return false;
    synchronized (lock) {
      restoreRetainedHistory();
      isPageWaiting = false;
      contextId++;
      lastHandler = null;
      isLoading = false;
    }
    manager.controller().setHistoryLoading(false, false);
    retryFilterReload();
    return true;
  }

  private void restoreRetainedHistory () {
    if (retainingHistory) {
      canLoadTop = retainedCanLoadTop;
      canLoadBottom = retainedCanLoadBottom;
      retainingHistory = false;
    }
  }

  public boolean isShowingHistoryPreview () { return historyPreviewShown; }

  // A shown snapshot stays read-only until an authoritative page replaces it. When that request
  // is cancelled or fails, reload it: a few delayed retries, then user actions. The pending retry is
  // a real Handler callback, removed when the page blurs or is reused, so it never keeps the page.
  static final int MAX_HISTORY_PREVIEW_RETRIES = 3;
  private int historyPreviewFailures;
  private @Nullable Runnable historyPreviewRetry;
  private long historyPreviewRetryContext;
  // End of a server FLOOD_WAIT (elapsedRealtime). Survives blur, focus and reuse: nothing reloads earlier.
  // By chat and topic or comment thread, as the loader stays when another tab is opened.
  private final java.util.Map<String, Long> historyPreviewAllowedAt = new java.util.concurrent.ConcurrentHashMap<>();
  // The arrow asked for the latest messages: the replacement request starts at the history end.
  private boolean historyPreviewToEnd;

  static long historyPreviewRetryDelay (int failures, @Nullable TdApi.Error error) {
    long fallback = 2000L << Math.min(Math.max(failures - 1, 0), 4);
    return error != null ? XgramForums.retryAfterMs(error, fallback) : fallback;
  }

  long historyPreviewWaitMs () {
    Long allowedAt = historyPreviewAllowedAt.get(historyKey());
    return allowedAt != null ? Math.max(0, allowedAt - SystemClock.elapsedRealtime()) : 0;
  }

  private String historyKey () {
    return getChatId() + "_" + (messageThread != null ? messageThread.getOldestMessageId() : historyPreviewTopic());
  }

  /** Topics and comments are always asked for on the server: nothing of them is stored to open with. */
  private boolean isServerHistory () {
    return messageThread != null || topicId instanceof TdApi.MessageTopicForum;
  }

  // The pages of ordinary chats that the server refused, by history, until the end of its wait.
  private final java.util.Map<String, java.util.Set<String>> refusedPages = new java.util.concurrent.ConcurrentHashMap<>();

  private static String pageKey (boolean fromTop, MessageId fromMessageId) {
    return (fromTop ? "above " : "below ") + fromMessageId.getChatId() + "_" + fromMessageId.getMessageId();
  }

  /** Whether a page can only come from the server. A chat has stored ones, unless this very page was refused. */
  private boolean isPageOnServer (boolean fromTop, @Nullable MessageId fromMessageId) {
    if (isServerHistory()) return true;
    final java.util.Set<String> pages = refusedPages.get(historyKey());
    return pages != null && fromMessageId != null && pages.contains(pageKey(fromTop, fromMessageId));
  }

  /** Any thread, for dropped answers too: a page came with messages that way, so it is stored now. */
  private void notePageStored (TdApi.Messages page, String historyKey, boolean fromTop, @Nullable MessageId fromMessageId) {
    final java.util.Set<String> pages = refusedPages.get(historyKey);
    if (pages == null || fromMessageId == null || page.messages.length == 0) return;
    final long newestId = page.messages[0].id, oldestId = page.messages[page.messages.length - 1].id;
    if (fromTop ? fromMessageId.isHistoryEnd() || oldestId < fromMessageId.getMessageId() : newestId > fromMessageId.getMessageId()) {
      pages.remove(pageKey(fromTop, fromMessageId));
    }
  }

  /** Whether the page being asked for lies above its message. The search for the first unread message goes on below. */
  private boolean isLoadingAbove () {
    return loadingMode == MODE_MORE_TOP || loadingMode != MODE_MORE_BOTTOM && !unreadNavigationPending;
  }

  private boolean isNextPageOnServer (boolean fromTop) {
    if (isServerHistory()) return true;
    if (refusedPages.isEmpty()) return false; // without looking through the rows for their edge
    synchronized (lock) {
      final MessageId hiddenCursor = hiddenStretch(fromTop ? MODE_MORE_TOP : MODE_MORE_BOTTOM).cursor;
      return isPageOnServer(fromTop, hiddenCursor != null ? hiddenCursor : fromTop ? getStartTop() : getStartBottom());
    }
  }

  /** Any thread, for dropped answers too: the server refused this page, and asked to wait before the next request for this history. */
  private void noteServerWait (TdApi.Error error, String historyKey, boolean fromTop, @Nullable MessageId fromMessageId) {
    long serverWait = XgramForums.retryAfterMs(error, 0);
    if (serverWait <= 0) return;
    long now = SystemClock.elapsedRealtime();
    historyPreviewAllowedAt.values().removeIf(allowedAt -> allowedAt <= now);
    refusedPages.keySet().retainAll(historyPreviewAllowedAt.keySet()); // may be asked for again since then
    historyPreviewAllowedAt.merge(historyKey, now + serverWait, Math::max);
    if (fromMessageId != null) {
      refusedPages.computeIfAbsent(historyKey, key -> java.util.concurrent.ConcurrentHashMap.newKeySet()).add(pageKey(fromTop, fromMessageId));
    }
  }

  private void continueHistoryPreview (long context, @Nullable TdApi.Error error) {
    if (contextId != context) return;
    if (!historyPreviewShown || historyPublished || (historyPreviewRetry != null && historyPreviewRetryContext == context)) return;
    long delay = 0;
    if (error != null) {
      if (XgramForums.isPermanentError(error) || ++historyPreviewFailures > MAX_HISTORY_PREVIEW_RETRIES) return; // Focus, a drag or the arrow retries.
      delay = historyPreviewRetryDelay(historyPreviewFailures, error);
    }
    if (manager.isFocused()) scheduleHistoryPreviewReload(context, delay); // A blurred page resumes on focus.
  }

  private void scheduleHistoryPreviewReload (long context, long delay) {
    cancelHistoryPreviewRetry();
    Runnable retry = new Runnable() {
      @Override
      public void run () {
        if (historyPreviewRetry != this) return;
        historyPreviewRetry = null;
        if (contextId != context || !manager.isFocused()) return;
        if (resumeUnreadOnFocus) {
          resumeUnreadNavigation(); // An empty chat whose search for the first unread message was paused.
        } else if (historyPreviewShown) {
          reloadHistoryPreview();
        } else if (!retryFilterReload()) {
          manager.viewMessages(false); // Loads more if an end of the list is still near.
        }
      }
    };
    historyPreviewRetry = retry;
    historyPreviewRetryContext = context;
    tdlib.ui().postDelayed(retry, Math.max(delay, historyPreviewWaitMs()));
  }

  // Of the filter the shown rows went through. After another one, messages visible since then may be missing between them.
  private volatile long listFilterRevision;

  public long listFilterRevision () {
    return listFilterRevision;
  }

  // Another list of hidden users: the shown rows stay without the messages visible since then until this reload comes.
  private volatile boolean filterReloadPending;
  private int filterReloadScrollActions;

  public void reloadForFilter (MessageId visibleMessageId) {
    filterReloadPending = true;
    final long wait = isPageOnServer(true, visibleMessageId) && !historyPreviewShown ? historyPreviewWaitMs() : 0;
    if (wait > 0 && !isLoading) { // a page on its way may have been read with the old list: it is replaced
      if (manager.isFocused()) scheduleHistoryPreviewReload(contextId, wait); // else focus does
      return;
    }
    filterReloadScrollActions = manager.isScrolling() ? -1 : manager.getUserScrollActionsCount();
    loadFromMessage(visibleMessageId, MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, false);
  }

  /** The reload failed: it is asked for again, around what is visible then, once the server may be asked. */
  private boolean retryFilterReload () {
    if (!filterReloadPending || historyPreviewShown) return false;
    final long wait = isLoading ? FILTERED_PAGE_CONTINUATION_DELAY_MS : historyPreviewWaitMs();
    if (wait > 0) {
      scheduleHistoryPreviewReload(contextId, wait);
    } else {
      manager.refreshMessageFilter();
    }
    return true;
  }

  private void cancelHistoryPreviewRetry () {
    Runnable retry = historyPreviewRetry;
    if (retry != null) {
      historyPreviewRetry = null;
      tdlib.ui().removeCallbacks(retry);
    }
  }

  /**
   * The page lost focus: drop the pending reload and end a local topic scan. Focus resumes the reload, still after any
   * server wait; the topic keeps the normal loading state instead of the scan.
   */
  public void pauseHistoryPreview () {
    cancelHistoryPreviewRetry();
    endLocalTopicPreview();
  }

  /** An explicit user action re-arms a stalled snapshot, unless a delayed retry is pending. */
  public boolean resumeHistoryPreview () {
    if ((historyPreviewRetry != null && historyPreviewRetryContext == contextId) || !canReloadHistoryPreview()) return false;
    historyPreviewFailures = 0;
    return reloadHistoryPreview();
  }

  /** A drag reads the snapshot rows: a pending request for the history end gives way to one around them. */
  public void onHistoryPreviewDragged () {
    if (historyPreviewToEnd && historyPreviewShown && !historyPublished) {
      historyPreviewToEnd = false;
      historyPreviewFailures = 0;
      cancelHistoryPreviewRetry();
      replaceHistoryPreviewRequest();
    } else {
      resumeHistoryPreview();
    }
  }

  /** The arrow on a snapshot: keep its rows on screen and replace them with the history end, once. */
  public void showHistoryPreviewEnd () {
    if (!historyPreviewShown || historyPublished || getChatId() == 0) return;
    boolean pending;
    synchronized (lock) {
      pending = isLoading || lastHandler != null || hiddenUsersCallback != null;
    }
    historyPreviewFailures = 0;
    if (historyPreviewToEnd && pending) return; // Repeated taps share the pending end request.
    historyPreviewToEnd = true;
    // Supersedes a reload around the visible rows; its late answer is dropped by contextId.
    cancelHistoryPreviewRetry();
    replaceHistoryPreviewRequest();
  }

  private boolean canReloadHistoryPreview () {
    synchronized (lock) {
      return historyPreviewShown && !historyPublished && !isLoading && lastHandler == null && getChatId() != 0;
    }
  }

  private boolean reloadHistoryPreview () {
    return canReloadHistoryPreview() && replaceHistoryPreviewRequest();
  }

  private boolean replaceHistoryPreviewRequest () {
    long wait = historyPreviewWaitMs();
    if (wait > 0) {
      scheduleHistoryPreviewReload(contextId, wait); // Never ask again before the server's wait ends.
      return false;
    }
    if (historyPreviewToEnd) {
      MessageId end = new MessageId(getChatId(), 0);
      reuse();
      historyPreviewShown = true; // Read-only until the end page replaces it, like a reload around a row.
      historyPreviewToEnd = true;
      canLoadTop = true;
      scrollMessageId = end;
      scrollHighlightMode = MessagesManager.HIGHLIGHT_MODE_NONE;
      load(end, 0, CHUNK_SIZE_SMALL, MODE_REPEAT_INITIAL, true, true, true);
      return true;
    }
    MessageId anchor = manager.findHistoryPreviewAnchor();
    if (anchor == null) return false;
    // Same request as a filter refresh: the snapshot stays and is replaced around this row.
    loadFromMessage(anchor, MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE, false);
    return true;
  }

  public boolean supportsHistoryPreview () {
    return chat != null && !ChatId.isSecret(chat.id) && specialMode == SPECIAL_MODE_NONE &&
      messageThread == null && searchFilter == null &&
      (topicId == null || topicId instanceof TdApi.MessageTopicForum) &&
      !manager.controller().inPreviewMode() && !manager.controller().isInForceTouchMode();
  }

  public long historyPreviewTopic () {
    return topicId instanceof TdApi.MessageTopicForum ? ((TdApi.MessageTopicForum) topicId).forumTopicId : 0;
  }

  private void showHistoryLoading (long context, boolean loading) {
    UI.post(() -> {
      if (contextId == context && supportsHistoryPreview())
        manager.controller().setHistoryLoading(loading, manager.getAdapter().getMessageCount() > 0);
    });
  }

  private void tryHistoryPreview (MessageId from, int mode) {
    if (historyPreviewAttempted || historyPublished || mode != MODE_INITIAL ||
        !supportsHistoryPreview() || manager.getAdapter().getMessageCount() != 0) return;
    historyPreviewAttempted = true;
    boolean unreadEntry = scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_UNREAD ||
      scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_UNREAD_NEXT;
    if (!unreadEntry && scrollHighlightMode != MessagesManager.HIGHLIGHT_MODE_NONE &&
        scrollHighlightMode != MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE) return;
    final MessageHistoryPreview.Window window = MessageHistoryPreview.get(tdlib, getChatId(),
      historyPreviewTopic(), from.getMessageId(), from.isHistoryEnd(), unreadEntry);
    if (window == null) {
      tryLocalTopicPreview(from, unreadEntry);
      return;
    }
    final long context = contextId;
    Background.instance().post(() -> {
      if (contextId == context && !historyPublished && MessageHistoryPreview.isValid(tdlib, window))
        processMessages(context, window.messages, -1, null, 0, true, null, window);
    });
  }

  // Topic history is always a server query, while ordinary chats open from their stored history.
  // Without a recent window, show the topic's messages already stored for the chat until it arrives.
  private void tryLocalTopicPreview (MessageId from, boolean unreadEntry) {
    if (!(topicId instanceof TdApi.MessageTopicForum) || chat == null) return;
    endLocalTopicPreview();
    LocalTopicHistory scan = new LocalTopicHistory(chat.id, historyPreviewTopic(), from.getMessageId(), unreadEntry);
    // No rows are shown yet to remove a message deleted while it reads, nor a stored window to invalidate:
    // the scan follows deletions and edits of the chat itself until it ends.
    if (!scan.track(tdlib)) return;
    localTopicScan.set(scan);
    requestLocalTopicPage(contextId, scan, from, unreadEntry);
  }

  /** Ends this page's local topic scan at once: its TDLib callback may come late or never, and finds it ended. */
  private void endLocalTopicPreview () {
    LocalTopicHistory scan = localTopicScan.getAndSet(null);
    if (scan != null) scan.untrack(tdlib);
  }

  private void requestLocalTopicPage (long context, LocalTopicHistory scan, MessageId from, boolean unreadEntry) {
    tdlib.send(new TdApi.GetChatHistory(scan.chatId, scan.nextFromMessageId(), 0, LocalTopicHistory.PAGE_SIZE, true), (result, error) -> {
      if (contextId != context || historyPublished || localTopicScan.get() != scan) {
        scan.untrack(tdlib);
        return;
      }
      TdApi.Chat current = chat;
      long chatLastMessageId = current != null && current.lastMessage != null ? current.lastMessage.id : 0;
      if (result != null && scan.accept(result.messages, chatLastMessageId)) {
        requestLocalTopicPage(context, scan, from, unreadEntry);
        return;
      }
      // Ended by its owner meanwhile, it isn't published (it no longer follows the chat's changes).
      boolean published = scan.publish(tdlib);
      localTopicScan.compareAndSet(scan, null);
      if (!published) return;
      // Same acceptance as a remembered window: an end entry needs the topic's tail, a position its row.
      final MessageHistoryPreview.Window window = MessageHistoryPreview.get(tdlib, scan.chatId, scan.topicId,
        from.getMessageId(), from.isHistoryEnd(), unreadEntry);
      if (window == null) return;
      Background.instance().post(() -> {
        if (contextId == context && !historyPublished && MessageHistoryPreview.isValid(tdlib, window))
          processMessages(context, window.messages, -1, null, 0, true, null, window);
      });
    });
  }
  private int loadingMode;

  /** A stretch of hidden messages being skipped, page by page. Both directions may be at it at once. */
  private static final class HiddenStretch {
    int pages;
    /** Loading goes on here, not at the last visible row. */
    @Nullable MessageId cursor;
    /** The newest message, if these are at the end of the history. */
    long newestId;
    /** The next page is on its way after a delay. */
    boolean pending;
    /** Many pages were skipped: the next ones once the user scrolls. */
    boolean stopped;
    int stoppedScrollActions;
    @Nullable Runnable onFocus;
  }
  private HiddenStretch hiddenInitial = new HiddenStretch(), hiddenAbove = new HiddenStretch(), hiddenBelow = new HiddenStretch();

  private HiddenStretch hiddenStretch (int mode) {
    return mode == MODE_MORE_TOP ? hiddenAbove : mode == MODE_MORE_BOTTOM ? hiddenBelow : hiddenInitial;
  }

  private void resetFilteredContinuation () {
    synchronized (lock) {
      hiddenInitial = new HiddenStretch();
      hiddenAbove = new HiddenStretch();
      hiddenBelow = new HiddenStretch();
    }
  }

  public void resumeFilteredContinuation () {
    for (HiddenStretch stretch : new HiddenStretch[] {hiddenInitial, hiddenAbove, hiddenBelow}) {
      Runnable continuation = stretch.onFocus;
      stretch.onFocus = null;
      if (continuation != null) continuation.run();
    }
  }
  private MoexShadowUnreadManager.HiddenUsersCallback hiddenUsersCallback;
  private Runnable retryHiddenUsersLoad;

  public boolean isWaitingForHiddenUsers () {
    return hiddenUsersCallback != null;
  }

  /** The list of hidden users arrived after the history gave up waiting for it: loads what was asked for then. */
  public boolean resumeHiddenUsersLoad () {
    pausedUnreadSearch = null; // what it skipped may be visible now
    if (!MoexShadowUnreadManager.areHiddenUsersReady(tdlib)) return false;
    if (resumeUnreadOnFocus && manager.getAdapter().getMessageCount() == 0) {
      // The search for the first unread message was dropped: the page asked for then isn't enough.
      if (skippedUnread) {
        resumeTarget = null; // it starts over, instead of the end
        canLoadTop = canLoadBottom = true; // until then a new message must not become the only row
      }
      resumesWithStored = true;
      if (manager.isFocused()) resumeUnreadNavigation(); // else focus does
      return true;
    }
    Runnable retry = retryHiddenUsersLoad;
    if (retry == null) return false;
    retryHiddenUsersLoad = null;
    retry.run();
    return true;
  }

  /**
   * The hidden users changed while the first page is on its way: it is asked for again with its own target. Loaded
   * from the end instead, a chat would skip its unread messages.
   */
  public boolean restartInitialLoad () {
    boolean isEmpty = manager.getAdapter().getMessageCount() == 0;
    if (isEmpty && skippedUnread) {
      loadFromMessage(new MessageId(getChatId(), unreadNavigationBoundary), MessagesManager.HIGHLIGHT_MODE_UNREAD, true);
      return true;
    }
    if (historyPublished || scrollMessageId == null || scrollMessageId.isHistoryEnd() || !isEmpty && !unreadNavigationPending) return false;
    filterReloadPending |= !isEmpty; // for the shown rows, which stay if the search finds nothing or is given up
    if (unreadNavigationPending && historyPreviewWaitMs() > 0) {
      cancelUnreadNavigation(); // Paused, if it needs the server until its wait ends; then it starts over or replaces the shown page.
      pausedUnreadSearch = null;
      return true;
    }
    loadFromMessage(unreadNavigationPending ? new MessageId(getChatId(), unreadNavigationBoundary) : scrollMessageId, scrollHighlightMode, isEmpty);
    return true;
  }

  // Messages hidden by the text filter, not by their sender: the newest one of the open history.
  private final java.util.concurrent.atomic.AtomicLong filteredEndMessageId = new java.util.concurrent.atomic.AtomicLong();

  public long filteredEndMessageId () {
    return filteredEndMessageId.get();
  }

  /** Without rows: the history was loaded from its end, and nothing in it is shown. */
  public boolean isOnlyHiddenHistory () {
    return historyPublished && !canLoadTop() && !canLoadBottom() && (scrollMessageId == null || scrollMessageId.isHistoryEnd());
  }

  /** Any thread. Returns whether the message is the newest of them. */
  public boolean noteFilteredMessage (TdApi.Message message) {
    if (specialMode != SPECIAL_MODE_NONE || searchFilter != null || message.isOutgoing || message.sendingState != null ||
        message.chatId != getChatId() || MoexMessageFilter.isShadowBanned(tdlib, message)) return false;
    long previous = filteredEndMessageId.get();
    return message.id > previous && filteredEndMessageId.compareAndSet(previous, message.id);
  }

  // Of the open history. Reading them doesn't read the messages before them.
  private final java.util.Queue<TdApi.Message> hiddenMentions = new java.util.concurrent.ConcurrentLinkedQueue<>();

  /** Any thread. Returns whether the message is one that nothing else marks as read. */
  public boolean noteHiddenMention (TdApi.Message message) {
    return specialMode == SPECIAL_MODE_NONE && searchFilter == null && message.chatId == getChatId() &&
      MoexMessageFilter.isHiddenUnreadMention(tdlib, message, isChannel()) && hiddenMentions.add(message);
  }

  public @Nullable TdApi.Message pollHiddenMention () {
    return hiddenMentions.poll();
  }

  public void retryHiddenUsersOnFocus () {
    MoexShadowUnreadManager.refreshHiddenUsers(tdlib, false);
    Runnable retry = retryHiddenUsersLoad;
    retryHiddenUsersLoad = null;
    if (retry != null) retry.run();
  }

  private boolean awaitHiddenUsers (MessageId fromMessageId, int offset, int limit, int mode,
                                    boolean onlyLocal, boolean allowMoreTop, boolean allowMoreBottom) {
    if (MoexShadowUnreadManager.areHiddenUsersReady(tdlib)) {
      retryHiddenUsersLoad = null;
      return false;
    }
    final long currentContextId = contextId;
    isLoading = true;
    hiddenUsersCallback = ready -> {
      if (contextId != currentContextId || hiddenUsersCallback == null) return;
      hiddenUsersCallback = null;
      isLoading = false;
      if (ready) {
        load(fromMessageId, offset, limit, mode, onlyLocal, allowMoreTop, allowMoreBottom);
      } else {
        // Keep an existing visible page. A missing blacklist is never an empty blacklist.
        retryHiddenUsersLoad = () -> load(fromMessageId, offset, limit, mode, onlyLocal,
          allowMoreTop, allowMoreBottom);
        if (supportsHistoryPreview()) manager.controller().setHistoryLoadingError();
        manager.onNetworkRequestSent();
        UI.showToast(R.string.Error, Toast.LENGTH_SHORT);
      }
    };
    MoexShadowUnreadManager.ensureHiddenUsers(tdlib, hiddenUsersCallback);
    return true;
  }

  // A raw read cursor is a search boundary, not necessarily a visible message.
  private @Nullable VisibleUnreadAnchor visibleUnreadAnchor;
  private final TreeMap<Long, TdApi.Message> unreadAnchorMessages = new TreeMap<>();
  private boolean unreadNavigationPending, resolvedUnreadTarget, unreadNavigationStopped;
  private boolean unreadAnchorUnavailable;
  private int unreadNavigationScrollActions;
  private boolean unreadPreviousCanLoadTop, unreadPreviousCanLoadBottom, resumeUnreadOnFocus;
  /** The search to go on with then, or null to start over. */
  private @Nullable VisibleUnreadAnchor pausedUnreadSearch;
  /** What to load then instead: the end, asked for by the arrow or a message being sent, or a first page that failed. */
  private @Nullable MessageId resumeTarget;
  /** Stored messages may be visible now that other users are hidden: a chat shows them within the server's wait. */
  private boolean resumesWithStored;
  private int resumeHighlightMode, initialLoadFailures;
  /** The end is shown only because the search for the first unread message found nothing visible. */
  private boolean skippedUnread;
  /** An empty chat shows no error yet if a failed page of the search may be asked for again within this time. */
  private static final long MAX_UNREAD_SEARCH_WAIT_MS = 15_000L;
  private long unreadNavigationBoundary;

  private boolean isLoadingSponsoredMessage;

  // private TGMessage edgeMessage;

  private int knownTotalMessageCount = -1;
  private MessageId scrollMessageId;
  private int scrollHighlightMode;
  private TdlibMessageViewer.Viewport viewport;

  public static final int SPECIAL_MODE_NONE = 0;
  public static final int SPECIAL_MODE_EVENT_LOG = 1;
  public static final int SPECIAL_MODE_SEARCH = 2;
  public static final int SPECIAL_MODE_RESTRICTED = 3;
  public static final int SPECIAL_MODE_SCHEDULED = 4;

  private int specialMode;

  private String searchQuery;
  private TdApi.MessageSender searchSender;
  private TdApi.SearchMessagesFilter searchFilter;
  private TdApi.MessageSource messageSource;

  private @Nullable TdApi.Chat chat;
  private @Nullable ThreadInfo messageThread;
  private @Nullable TdApi.MessageTopic topicId;

  private Tdlib.CancellableResultHandler<TdApi.SponsoredMessages> sponsoredResultHandler;
  private final MessagesSearchManagerMiddleware searchManagerMiddleware;

  private volatile long contextId;

  private boolean canShowSponsoredMessage (long chatId) {
    return tdlib.isChannel(chatId) && !manager.controller().isInForceTouchMode() && !manager.controller().inPreviewMode() && !manager.controller().areScheduledOnly() && !manager.controller().arePinnedMessages();
  }

  public void requestSponsoredMessages (long chatId, RunnableData<TdApi.SponsoredMessages> callback) {
    if (!canShowSponsoredMessage(chatId) || isLoadingSponsoredMessage) {
      return;
    }
    isLoadingSponsoredMessage = true;
    final long contextId = this.contextId;
    sponsoredResultHandler = new Tdlib.CancellableResultHandler<>() {
      @Override
      public void act (TdApi.SponsoredMessages sponsoredMessages, @Nullable TdApi.Error error) {
        UI.post(() -> {
          isLoadingSponsoredMessage = false;
          sponsoredResultHandler = null;
          if (chatId == getChatId() && MessagesLoader.this.contextId == contextId) {
            callback.runWithData(sponsoredMessages);
          }
        });
      }
    };
    tdlib.send(new TdApi.GetChatSponsoredMessages(chatId), sponsoredResultHandler);
  }

  public MessagesLoader (MessagesManager manager, MessagesSearchManagerMiddleware searchMiddleware) {
    this.manager = manager;
    this.tdlib = manager.controller().tdlib();
    this.searchManagerMiddleware = searchMiddleware;
    reuse();
  }

  public void setChat (@Nullable TdApi.Chat chat, @Nullable ThreadInfo messageThread, @Nullable TdApi.MessageTopic topicId, int mode, TdApi.SearchMessagesFilter filter) {
    this.chat = chat;
    this.messageThread = messageThread;
    this.topicId = topicId;
    this.specialMode = mode;
    this.searchFilter = filter;
    this.initialLoadFailures = 0;
    this.filterReloadPending = false;
    this.messageSource = newMessageSource();
    recycleMessageViewer();
    this.viewport = tdlib.messageViewer().createViewport(messageSource, manager.controller());
  }

  private void recycleMessageViewer () {
    if (viewport != null) {
      viewport.performDestroy();
      viewport = null;
    }
  }

  public TdlibMessageViewer.Viewport viewport () {
    if (viewport == null)
      throw new IllegalStateException();
    return viewport;
  }

  public TdApi.MessageSource messageSource () {
    return messageSource;
  }

  private TdApi.MessageSource newMessageSource () {
    if (manager.readMessagesDisabled()) {
      return new TdApi.MessageSourceHistoryPreview();
    } else if (specialMode == MessagesLoader.SPECIAL_MODE_EVENT_LOG) {
      return new TdApi.MessageSourceChatEventLog();
    } else if (specialMode == MessagesLoader.SPECIAL_MODE_SEARCH) {
      return new TdApi.MessageSourceSearch();
    } else if (topicId != null) {
      return switch (topicId.getConstructor()) {
        case TdApi.MessageTopicThread.CONSTRUCTOR ->
          new TdApi.MessageSourceMessageThreadHistory();
        case TdApi.MessageTopicForum.CONSTRUCTOR ->
          new TdApi.MessageSourceForumTopicHistory();
        case TdApi.MessageTopicDirectMessages.CONSTRUCTOR ->
          new TdApi.MessageSourceDirectMessagesChatTopicHistory();
        case TdApi.MessageTopicSavedMessages.CONSTRUCTOR ->
          new TdApi.MessageSourceChatHistory();
        default -> {
          Td.assertMessageTopic_98b4a9a3();
          throw Td.unsupported(topicId);
        }
      };
    } else {
      return new TdApi.MessageSourceChatHistory();
    }
  }

  public void setSearchParameters (String query, TdApi.MessageSender sender, TdApi.SearchMessagesFilter filter) {
    this.searchQuery = query;
    this.searchSender = sender;
    this.searchFilter = filter;
    this.lastSearchNextOffset = null;
    this.lastSearchNextFromMessageId = 0;
  }

  public int getSpecialMode () {
    return specialMode;
  }

  public long getChatId () {
    return messageThread != null ? messageThread.getChatId() : chat != null ? chat.id : 0;
  }

  @Nullable
  public TdApi.MessageTopic getMessageTopicId () {
    return messageThread != null ? messageThread.getMessageTopicId() : null;
  }

  /** XGram: the topic this history belongs to: the thread's, or the open forum topic (scroll positions and live filters). */
  @Nullable
  public TdApi.MessageTopic xgramTopicKey () {
    if (messageThread != null) {
      return messageThread.getMessageTopicId();
    }
    return topicId instanceof TdApi.MessageTopicForum ? topicId : null;
  }

  @Nullable
  public TdApi.MessageTopic getTopicId () {
    return topicId;
  }

  @Nullable
  public ThreadInfo getMessageThread () {
    return messageThread;
  }

  private static final int MERGE_MODE_NONE = 0;
  private static final int MERGE_MODE_TOP = 1;
  private static final int MERGE_MODE_BOTTOM = 2;

  private volatile Client.ResultHandler lastHandler;
  private TdApi.Message[] mergeChunk;
  private int mergeMode;

  private Client.ResultHandler newHandler (final boolean allowMoreTop, final boolean allowMoreBottom, boolean needFindUnread) {
    final long currentContextId = contextId;
    final String askedHistoryKey = historyKey();
    final boolean askedAbove = isLoadingAbove();
    final MessageId askedFrom = lastFromMessageId;
    Client.ResultHandler handler = new Client.ResultHandler() {
      @Override
      public void onResult (final TdApi.Object object) {
        if (object.getConstructor() == TdApi.Error.CONSTRUCTOR) {
          noteServerWait((TdApi.Error) object, askedHistoryKey, askedAbove, askedFrom);
        } else if (object.getConstructor() == TdApi.Messages.CONSTRUCTOR) {
          notePageStored((TdApi.Messages) object, askedHistoryKey, askedAbove, askedFrom);
        }
        if (contextId != currentContextId) {
          Log.i(Log.TAG_MESSAGES_LOADER, "Ignoring messages result, because contextId has changed");
          return;
        }
        if (lastHandler != this) {
          Log.i(Log.TAG_MESSAGES_LOADER, "Ignoring messages result, because lastHandler has changed");
          return;
        }

        if (object.getConstructor() == TdApi.Error.CONSTRUCTOR) {
          Log.w(Log.TAG_MESSAGES_LOADER, "Received error: %s", TD.toErrorString(object));
          onHistoryError(currentContextId, this, (TdApi.Error) object);
          return;
        }

        long ms = SystemClock.elapsedRealtime() - lastRequestTime;

        // int constructor = object.getConstructor();

        final int knownTotalCount;
        TdApi.Message[] messages;
        final String nextSearchOffset;
        final long nextSearchFromMessageId;
        switch (object.getConstructor()) {
          case TdApi.Messages.CONSTRUCTOR: {
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Received %d messages in %dms", ((TdApi.Messages) object).messages.length, ms);
            }
            TdApi.Messages result = (TdApi.Messages) object;
            messages = result.messages;
            knownTotalCount = result.totalCount;
            nextSearchOffset = null; nextSearchFromMessageId = 0;
            break;
          }
          case TdApi.FoundChatMessages.CONSTRUCTOR: {
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Received %d found messages in %dms", ((TdApi.FoundChatMessages) object).messages.length, ms);
            }
            TdApi.FoundChatMessages result = (TdApi.FoundChatMessages) object;
            messages = result.messages;
            knownTotalCount = result.totalCount;
            nextSearchFromMessageId = result.nextFromMessageId;
            nextSearchOffset = null;
            break;
          }
          case TdApi.FoundMessages.CONSTRUCTOR: {
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Received %d secret messages in %dms", ((TdApi.FoundMessages) object).messages.length, ms);
            }
            TdApi.FoundMessages foundMessages = (TdApi.FoundMessages) object;
            messages = foundMessages.messages;
            nextSearchOffset = foundMessages.nextOffset;
            knownTotalCount = foundMessages.totalCount;
            nextSearchFromMessageId = 0;
            break;
          }
          case TdApi.ChatEvents.CONSTRUCTOR: {
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Received %d events in %dms", ((TdApi.ChatEvents) object).events.length, ms);
            }
            messages = parseChatEvents(getChatId(), ((TdApi.ChatEvents) object).events);
            knownTotalCount = -1;
            nextSearchOffset = null; nextSearchFromMessageId = 0;
            break;
          }
          default: {
            throw new UnsupportedOperationException(object.toString());
          }
        }

        boolean needMoreTop = allowMoreTop;
        boolean needMoreBottom = allowMoreBottom;
        if (visibleUnreadAnchor != null && object.getConstructor() == TdApi.Messages.CONSTRUCTOR &&
            mergeMode == MERGE_MODE_NONE) {
          messages = prepareVisibleUnreadPage(currentContextId, messages);
          if (messages == null) {
            return;
          }
          if (unreadNavigationStopped) {
            // No additional album/history requests after exhaustion or a failed search.
            needMoreTop = needMoreBottom = false;
          }
        }
        TdApi.Message[] mergingChunk = mergeChunk;
        int mergingMode = mergeMode;

        if (mergingMode == MERGE_MODE_TOP) {
          needMoreTop = false;
          long mediaGroupId = mergingChunk[mergeChunk.length - 1].mediaAlbumId;
          long messageId = mergingChunk[mergeChunk.length - 1].id;
          int skipCount = 0;
          int addCount = 0;
          for (int i = 0; i < messages.length; i++) {
            TdApi.Message message = messages[i];
            if (message.id >= messageId) {
              skipCount++;
            } else if (message.mediaAlbumId == mediaGroupId) {
              addCount++;
            } else if (message.mediaAlbumId == 0) {
              if (Config.ALLOW_MORE_CACHED_MESSAGES) {
                addCount++;
              } else {
                break;
              }
            } else {
              if (!Config.ALLOW_MORE_CACHED_MESSAGES) {
                break;
              }
              int attemptCount = 1;
              long attemptMediaId = message.mediaAlbumId;
              while (i + 1 < messages.length) {
                TdApi.Message nextMessage = messages[i + 1];
                if (nextMessage.mediaAlbumId != attemptMediaId) {
                  addCount += attemptCount;
                  i++;
                  while (i < messages.length && (attemptMediaId = messages[i].mediaAlbumId) == 0) {
                    addCount++;
                    i++;
                  }
                  attemptCount = 1;
                } else {
                  attemptCount++;
                  i++;
                }
              }
              if (attemptCount == TdConstants.MAX_MESSAGE_GROUP_SIZE) {
                addCount += attemptCount;
              }
              break;
            }
          }
          Log.i(Log.TAG_MESSAGES_LOADER, "Found %d good messages on top, totalCount: %d", addCount, mergingChunk.length + addCount);
          if (addCount > 0) {
            TdApi.Message[] resultChunk = new TdApi.Message[mergingChunk.length + addCount];
            System.arraycopy(mergingChunk, 0, resultChunk, 0, mergingChunk.length);
            System.arraycopy(messages, skipCount, resultChunk, mergingChunk.length, addCount);
            messages = resultChunk;
          } else {
            messages = mergingChunk;
          }
        } else if (mergingMode == MERGE_MODE_BOTTOM) {
          needMoreBottom = false;
          needMoreTop = false;

          long mediaGroupId = mergingChunk[0].mediaAlbumId;
          long messageId = mergingChunk[0].id;

          int skipCount = 0;
          int addCount = 0;

          for (int i = messages.length - 1; i >= 0; i--) {
            TdApi.Message message = messages[i];
            if (message.id <= messageId) {
              skipCount++;
            } else if (message.mediaAlbumId == mediaGroupId) {
              addCount++;
            } else if (message.mediaAlbumId == 0) {
              if (Config.ALLOW_MORE_CACHED_MESSAGES) {
                addCount++;
              } else {
                break;
              }
            } else {
              if (!Config.ALLOW_MORE_CACHED_MESSAGES) {
                break;
              }
              int attemptCount = 1;
              long attemptMediaId = message.mediaAlbumId;
              while (i - 1 >= 0) {
                TdApi.Message prevMessage = messages[i - 1];
                if (prevMessage.mediaAlbumId != attemptMediaId) {
                  addCount += attemptCount;
                  i--;
                  while (i >= 0 && (attemptMediaId = messages[i].mediaAlbumId) == 0) {
                    addCount++;
                    i--;
                  }
                  attemptCount = 1;
                } else {
                  attemptCount++;
                  i--;
                }
              }
              if (attemptCount == TdConstants.MAX_MESSAGE_GROUP_SIZE) {
                addCount += attemptCount;
              }
              break;
            }
          }

          Log.i(Log.TAG_MESSAGES_LOADER, "Found %d good messages on bottom, totalCount: %d", addCount, mergingChunk.length + addCount);
          if (addCount > 0) {
            TdApi.Message[] resultChunk = new TdApi.Message[mergingChunk.length + addCount];
            System.arraycopy(messages, messages.length - skipCount - addCount, resultChunk, 0, addCount);
            System.arraycopy(mergingChunk, 0, resultChunk, addCount, mergingChunk.length);
            messages = resultChunk;
          } else {
            messages = mergingChunk;
          }
        }

        List<List<TdApi.Message>> missingAlbums = null;

        if (hasSearchFilter()) {
          if (searchFilter instanceof TdApi.SearchMessagesFilterPinned) {
            // FIXME why the fuck server thinks it's client's job to fetch these messages
            for (int i = 0; i < messages.length; i++) {
              TdApi.Message message = messages[i];
              if (message.mediaAlbumId != 0) {
                int albumSize = 1;
                while (i + albumSize < messages.length && messages[i + albumSize].mediaAlbumId == message.mediaAlbumId) {
                  albumSize++;
                }

                int remainSize = TdConstants.MAX_MESSAGE_GROUP_SIZE - albumSize;
                if (remainSize > 0) {
                  List<TdApi.Message> albumMessages = new ArrayList<>(albumSize);
                  for (int index = 0; index < albumSize; index++) {
                    albumMessages.add(messages[i + index]);
                  }
                  if (missingAlbums == null) {
                    missingAlbums = new ArrayList<>();
                  }
                  missingAlbums.add(albumMessages);
                }
                i += albumSize - 1;
              }
            }
          }
        } else if (Config.NEED_MEDIA_GROUP_MERGE_REQUESTS && messages.length != 0 && (needMoreTop || needMoreBottom)) {
          // Let's check if we need to load anything more

          TdApi.Message oldestMessage = messages[messages.length - 1];
          TdApi.Message newestMessage = messages[0];

          int loadMoreTopCount = 0;
          int loadMoreBottomCount = 0;

          int availableMessageCount = messages.length;
          if (needMoreTop && oldestMessage.mediaAlbumId != 0) {
            loadMoreTopCount = TdConstants.MAX_MESSAGE_GROUP_SIZE - 1;
            long mediaGroupId = oldestMessage.mediaAlbumId;
            for (int i = messages.length - 2; i >= 0 && loadMoreTopCount > 0; i--) {
              if (messages[i].mediaAlbumId == mediaGroupId) {
                loadMoreTopCount--;
                availableMessageCount--;
              } else {
                break;
              }
            }
          }
          if (needMoreBottom && availableMessageCount > 0 && newestMessage.mediaAlbumId != 0) {
            loadMoreBottomCount = TdConstants.MAX_MESSAGE_GROUP_SIZE - 1;
            long mediaGroupId = newestMessage.mediaAlbumId;
            for (TdApi.Message message : messages) {
              if (message.mediaAlbumId == mediaGroupId) {
                loadMoreBottomCount--;
              } else {
                break;
              }
            }
          }

          if (loadMoreTopCount > 0) {
            mergeMode = MERGE_MODE_TOP;
            mergeChunk = messages;
            Log.i(Log.TAG_MESSAGES_LOADER, "Loading more groupped messages on the top, count: %d, fromMessageId: %d", loadMoreTopCount, oldestMessage.id);
            Log.ensureReturnType(TdApi.GetChatHistory.class, TdApi.Messages.class);
            tdlib.client().send(albumHistoryChunk(messages[0].chatId, oldestMessage.id, 0, loadMoreTopCount), this);
            return;
          } else if (loadMoreBottomCount > 0) {
            mergeMode = MERGE_MODE_BOTTOM;
            mergeChunk = messages;
            Log.i(Log.TAG_MESSAGES_LOADER, "Loading more groupped messages on the bottom, count: %d, fromMessageId: %d", loadMoreBottomCount + 1, newestMessage.id);
            Log.ensureReturnType(TdApi.GetChatHistory.class, TdApi.Messages.class);
            tdlib.client().send(albumHistoryChunk(messages[0].chatId, newestMessage.id, -loadMoreBottomCount, loadMoreBottomCount + 1), this);
            return;
          }
        }

        synchronized (lock) {
          if (contextId != currentContextId || lastHandler != this) return; // the handler of another request meanwhile stays
          mergeMode = MERGE_MODE_NONE;
          mergeChunk = null;
          if (DEBUG_HANDLER) {
            Log.w("lastHandler = null [1]", Log.generateException(1));
          }
          lastHandler = null;
        }

        processMessages(currentContextId,
          messages, knownTotalCount, nextSearchOffset, nextSearchFromMessageId,
          needFindUnread && object.getConstructor() == TdApi.Messages.CONSTRUCTOR, missingAlbums);
      }
    };
    synchronized (lock) {
      if (DEBUG_HANDLER) {
        Log.w("lastHandler = [new instance], error: %b", Log.generateException(1), lastHandler != null);
      }
      if (lastHandler != null) {
        throw new IllegalStateException("lastHandler != null");
      }
      lastHandler = handler;
      return handler;
    }
  }

  /** The next page whose refusal was shown last. */
  private @Nullable String refusedMorePage;

  private void onHistoryError (long currentContextId, Client.ResultHandler handler, TdApi.Error error) {
    TdApi.Message[] unreadFallback = null;
    boolean wasUnreadSearch = false, isPaused = false, showsError = true;
    long pausedForMs = 0;
    final int failedMode;
    synchronized (lock) {
      if (contextId != currentContextId || lastHandler != handler) {
        return;
      }
      failedMode = loadingMode;
      if ((failedMode == MODE_MORE_TOP || failedMode == MODE_MORE_BOTTOM) && isServerHistory() && XgramForums.isPermanentError(error)) {
        // It would be refused again, with an error for each scroll.
        if (failedMode == MODE_MORE_TOP) canLoadTop = false; else canLoadBottom = false;
      }
      lastHandler = null;
      isLoading = false;
      mergeMode = MERGE_MODE_NONE;
      mergeChunk = null;
      hiddenStretch(failedMode).pages = 0;
      restoreRetainedHistory();
      final VisibleUnreadAnchor search = visibleUnreadAnchor;
      final boolean isEmpty = manager.getAdapter().getMessageCount() == 0;
      if (unreadNavigationPending && search != null && search.isOnlyHidden() && isEmpty &&
          !XgramForums.isPermanentError(error)) {
        // There is nothing to show instead, and at the end of the chat its unread messages would count as read. So the
        // same page is asked for again: once without showing the error, then as a paused search, less and less often.
        final int failures = search.onPageFailed();
        final long delay = historyPreviewRetryDelay(failures, error);
        if (failures == 1 && delay <= MAX_UNREAD_SEARCH_WAIT_MS) {
          isLoading = true;
          UI.post(() -> {
            if (contextId == currentContextId) manager.onNetworkRequestSent(); // the chat doesn't wait for it to slide in
          });
          continueUnreadSearch(search, currentContextId, failedMode, delay);
          return;
        }
        isPaused = resumeUnreadOnFocus = true;
        showsError = search.showsError();
        pausedForMs = delay;
        pausedUnreadSearch = search;
        visibleUnreadAnchor = null;
        unreadNavigationPending = resolvedUnreadTarget = unreadNavigationStopped = false;
        unreadAnchorMessages.clear();
        canLoadTop = canLoadBottom = true; // new messages come with the page, not as the only row
      } else if (!unreadNavigationPending && specialMode == SPECIAL_MODE_NONE && searchFilter == null &&
          scrollMessageId != null && !XgramForums.isPermanentError(error) && (isEmpty ?
            failedMode == MODE_INITIAL || failedMode == MODE_REPEAT_INITIAL :
            (failedMode == MODE_INITIAL || failedMode == MODE_MORE_TOP) && !historyPublished && !historyPreviewShown)) {
        // The first page, at the end or a saved position, maybe after hidden ones: nothing stored can be shown instead
        // either. A chat has shown it already if there is something.
        resumeTarget = scrollMessageId;
        resumeHighlightMode = scrollHighlightMode;
        // Only a message that came while the end was loading is shown: what is before it is loaded then. At the end of a
        // chat, one that comes later is as well.
        if (isEmpty) {
          canLoadTop = true;
          canLoadBottom = isServerHistory() || !scrollMessageId.isHistoryEnd();
        }
        isPaused = resumeUnreadOnFocus = true;
        showsError = ++initialLoadFailures == 1;
        pausedForMs = historyPreviewRetryDelay(initialLoadFailures, error);
      }
      if ((failedMode == MODE_MORE_TOP || failedMode == MODE_MORE_BOTTOM) && lastFromMessageId != null && XgramForums.retryAfterMs(error, 0) > 0) {
        final String page = pageKey(failedMode == MODE_MORE_TOP, lastFromMessageId);
        showsError &= !page.equals(refusedMorePage); // It is asked for again by itself after the wait.
        refusedMorePage = page;
      }
      if (filterReloadPending && !isEmpty && failedMode == MODE_REPEAT_INITIAL && scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE) {
        showsError = false; // Nobody asked for it, and it is asked for again.
      }
      if (unreadNavigationPending) {
        TdApi.Message[] fallback = finishVisibleUnreadPage(false);
        if (fallback.length > 0 && !unreadAnchorUnavailable) {
          unreadFallback = fallback;
          isLoading = true;
        } else {
          wasUnreadSearch = true;
          unreadNavigationPending = false;
          unreadAnchorMessages.clear();
        }
      }
    }
    if (unreadFallback != null) {
      processMessages(currentContextId, unreadFallback, -1, null, 0, true, null);
    }
    final boolean hasFallback = unreadFallback != null;
    final boolean isUnreadSearch = wasUnreadSearch, isPausedSearch = isPaused, isNewError = showsError;
    final long retryDelay = pausedForMs;
    UI.post(() -> {
      if (contextId != currentContextId) return;
      // A failed page load leaves the shown history intact; only an initial load or snapshot reports it.
      boolean initialLoad = failedMode == MODE_INITIAL || failedMode == MODE_REPEAT_INITIAL;
      if (supportsHistoryPreview() && (initialLoad || historyPreviewShown)) manager.controller().setHistoryLoadingError();
      manager.onNetworkRequestSent();
      if (unreadAnchorUnavailable) manager.onUnreadAnchorUnavailable();
      if (isNewError) UI.showError(error);
      if (isPausedSearch) {
        if (manager.isFocused()) scheduleHistoryPreviewReload(currentContextId, retryDelay);
        return;
      }
      if (manager.getAdapter().getMessageCount() == 0) {
        // The server refuses this page for good.
        if (isServerHistory() && specialMode == SPECIAL_MODE_NONE && searchFilter == null &&
            (isUnreadSearch || initialLoad && XgramForums.isPermanentError(error))) {
          canLoadBottom = false; // It would refuse the end as well, but new messages can be shown.
        } else if (isUnreadSearch) {
          loadFromStart(new MessageId(getChatId(), 0)); // Saved messages at least, instead of an empty chat.
          skippedUnread = true;
          return;
        }
      }
      if (!historyPreviewShown && manager.isFocused()) {
        if (filterReloadPending && !XgramForums.isPermanentError(error)) {
          scheduleHistoryPreviewReload(currentContextId, historyPreviewRetryDelay(++initialLoadFailures, error));
        } else if (!initialLoad && XgramForums.retryAfterMs(error, 0) > 0) {
          scheduleHistoryPreviewReload(currentContextId, 0); // After the wait, if this end of the list is still near then.
        }
      }
      if (!hasFallback) continueHistoryPreview(currentContextId, error);
    });
  }

  // XGram: completing an album at a page edge must not pull messages from other forum topics.
  private TdApi.Function<TdApi.Messages> albumHistoryChunk (long chatId, long fromMessageId, int offset, int limit) {
    if (topicId instanceof TdApi.MessageTopicForum) {
      return new TdApi.GetForumTopicHistory(chatId, ((TdApi.MessageTopicForum) topicId).forumTopicId, fromMessageId, offset, limit);
    }
    return new TdApi.GetChatHistory(chatId, fromMessageId, offset, limit, true);
  }

  public void reuse () {
    restoreRetainedHistory();
    endLocalTopicPreview();
    historyPreviewShown = historyPublished = historyPreviewAttempted = false;
    // Closing or renavigating removes the pending reload itself; historyPreviewAllowedAt stays.
    cancelHistoryPreviewRetry();
    historyPreviewToEnd = false;
    manager.controller().setHistoryLoading(false, false);
    if (hiddenUsersCallback != null) {
      MoexShadowUnreadManager.cancelHiddenUsers(tdlib, hiddenUsersCallback);
      hiddenUsersCallback = null;
    }
    retryHiddenUsersLoad = null;
    synchronized (lock) {
      contextId = contextId == Long.MAX_VALUE ? 1 : contextId + 1;
      visibleUnreadAnchor = null;
      unreadAnchorMessages.clear();
      unreadNavigationPending = resolvedUnreadTarget = unreadNavigationStopped = false;
      unreadAnchorUnavailable = false;
      resumeUnreadOnFocus = resumesWithStored = skippedUnread = false;
      pausedUnreadSearch = null;
      resumeTarget = null;
    }
    scrollMessageId = null;
    scrollHighlightMode = 0;

    knownTotalMessageCount = -1;

    foundUnreadAtLeastOnce = false;
    resetFilteredContinuation();
    filteredEndMessageId.set(0);
    hiddenMentions.clear();
    loadingSupportsFilteredContinuation = false;
    loadingLocal = false;
    loadingAllowMoreTop = false;
    loadingAllowMoreBottom = false;
    lastFromMessageId = null;
    refusedMorePage = null;
    missedMessageId = 0;
    isPageWaiting = false;
    deletedMessageIds.clear();
    replacedMessages.clear();

    canLoadTop = false;
    canLoadBottom = false;

    mergeMode = MERGE_MODE_NONE;
    mergeChunk = null;

    if (sponsoredResultHandler != null) {
      sponsoredResultHandler.cancel();
      sponsoredResultHandler = null;
    }

    synchronized (lock) {
      if (DEBUG_HANDLER) {
        Log.w("lastHandler = null [2]", Log.generateException(1));
      }
      lastHandler = null;
      isLoading = false;
    }
  }

  public void destroy () {
    reuse();
    recycleMessageViewer();
  }

  public void loadPreviewMessages () {
    reuse();

    canLoadTop = false;
    canLoadBottom = false;
    isLoading = true;
    loadingMode = MODE_INITIAL;

    Background.instance().post(() -> {
      List<TdApi.Message> messages = new ArrayList<>();
      LongSparseArray<TdApi.User> participants = new LongSparseArray<>();
      boolean isGroupChat = manager.controller().inStickerAppearanceMode() ?
        fillStickerAppearancePreview(manager.controller(), messages, participants) :
        fillPreviewMessages(manager.controller(), messages, participants);

      manager.setDemoParticipants(participants, isGroupChat);

      TdApi.Message[] messagesArray = new TdApi.Message[messages.size()];
      messages.toArray(messagesArray);
      processMessages(
        contextId, messagesArray,
        0, null, 0,
        true, null
      );
    });
  }

  private static class PreviewMessage {
    public final int date;
    public final int after;
    public final boolean out;
    public final long senderUserId;
    public final TdApi.MessageContent content;

    public PreviewMessage (int date, int after, boolean out, long senderUserId, TdApi.MessageContent content) {
      this.date = date;
      this.after = after;
      this.out = out;
      this.senderUserId = senderUserId;
      this.content = content;
    }
  }

  private static @StringRes int getPreviewStringKey (String key) {
    switch (key) {
      case "json_1_name": return R.string.json_1_name;
      case "json_1_audioTitle": return R.string.json_1_audioTitle;
      case "json_1_audioPerformer": return R.string.json_1_audioPerformer;
      case "json_1_text1": return R.string.json_1_text1;
      case "json_1_text2": return R.string.json_1_text2;
      case "json_1_text3": return R.string.json_1_text3;
      case "json_1_text4": return R.string.json_1_text4;
      case "json_2_name1": return R.string.json_2_name1;
      case "json_2_name2": return R.string.json_2_name2;
      case "json_2_name3": return R.string.json_2_name3;
      case "json_2_name4": return R.string.json_2_name4;
      case "json_2_title": return R.string.json_2_title;
      case "json_2_text1": return R.string.json_2_text1;
      case "json_2_text2": return R.string.json_2_text2;
      case "json_2_text3": return R.string.json_2_text3;
      case "json_2_text4": return R.string.json_2_text4;
      case "json_2_text5": return R.string.json_2_text5;

      case "json_3_name": return R.string.json_3_name;
      case "json_3_text1": return R.string.json_3_text1;
      case "json_3_text2": return R.string.json_3_text2;
      case "json_3_text3": return R.string.json_3_text3;
      case "json_3_text4": return R.string.json_3_text4;
      case "json_3_text5": return R.string.json_3_text5;
      case "json_3_text6": return R.string.json_3_text6;
      case "json_3_text7": return R.string.json_3_text7;

      case "json_4_name": return R.string.json_4_name;
      case "json_4_text1": return R.string.json_4_text1;
      case "json_4_text2": return R.string.json_4_text2;
    }
    return 0;
  }

  private static String parsePreviewString (String string, int lang) {
    if (lang != 0) {
      String key = "json_" + lang + "_" + string;
      int resId = getPreviewStringKey(key);
      if (resId != 0)
        return Lang.getString(resId);
      String result = Lang.getStringByKey(key);
      if (result == null)
        throw new IllegalArgumentException("Invalid variable: json_" + lang + "_" + string);
      return result;
    }
    return string;
  }

  private static TdApi.User parsePreviewUser (Tdlib tdlib, JSONArray data, int lang) throws JSONException {
    int dataArrayLength = data.length();
    long userId = data.getLong(0);
    TdApi.User user = TD.newFakeUser(userId, parsePreviewString(data.getString(1), lang), dataArrayLength > 2 ? parsePreviewString(data.getString(2), lang) : null);
    String remoteId = dataArrayLength > 3 ? data.getString(3) : null;
    if (!StringUtils.isEmpty(remoteId) && !TD.isUrlRemoteId(remoteId)) {
      TdApi.File remoteFile = tdlib.getRemoteFile(remoteId, new TdApi.FileTypeProfilePhoto(), 0);
      if (remoteFile != null) {
        user.profilePhoto = new TdApi.ProfilePhoto(0, remoteFile, remoteFile, null, false, true);
      }
    }
    return user;
  }

  private static class SceneScore {
    public int score;
    public JSONObject data;

    public SceneScore (int score, JSONObject data) {
      this.score = score;
      this.data = data;
    }
  }

  private static boolean parsePreviewMessages (TdlibDelegate context, List<TdApi.Message> out, LongSparseArray<TdApi.User> participants, String json) throws Throwable {
    Tdlib tdlib = context.tdlib();
    boolean isGroupChat = false;
    final long myUserId = tdlib.myUserId();
    final TdApi.MessageSender mySender = tdlib.mySender();

    JSONObject chat = null;
    JSONArray chatsArray = new JSONArray(json.startsWith("[") && json.endsWith("]") ? json : "[" + json + "]");
    if (chatsArray.length() > 0) {
      int length = chatsArray.length();
      List<SceneScore> picked = null;
      List<JSONObject> available = null;
      for (int i = 0; i < length; i++) {
        chat = chatsArray.getJSONObject(i);
        if (chat.has("min_version") && BuildConfig.ORIGINAL_VERSION_CODE < chat.getInt("min_version"))
          continue;
        if (chat.has("max_version") && BuildConfig.ORIGINAL_VERSION_CODE > chat.getInt("max_version"))
          continue;
        boolean isTest = chat.has("guide") && chat.getInt("guide") == 1;
        if (isTest && !(BuildConfig.DEBUG || TD.isRawLanguage(Lang.packId())))
          continue;
        if (isTest && !Settings.instance().needTutorial(Settings.TUTORIAL_CHAT_DEMO_TRANSLATION))
          continue;
        if (chat.has("on_date")) {
          JSONArray date = chat.getJSONArray("on_date");
          int dateLength = date.length();
          int day = date.getInt(0);
          int month = dateLength > 1 ? date.getInt(1) : -1;
          int year = dateLength > 2 ? date.getInt(2) : -1;
          int hour = dateLength > 3 ? date.getInt(3) : -1;
          int minute = dateLength > 4 ? date.getInt(4) : -1;

          int score = 0;

          Calendar c = DateUtils.getNowCalendar();
          if ((day == -1 || (day == c.get(Calendar.DAY_OF_MONTH) && ++score > 0)) &&
            (month == -1 || (month == c.get(Calendar.MONTH) + 1 && ++score > 0)) &&
            (year == -1 || (year == c.get(Calendar.YEAR) && ++score > 0)) &&
            (hour == -1 || (hour == c.get(Calendar.HOUR_OF_DAY) && ++score > 0)) &&
            (minute == -1 || (minute == c.get(Calendar.MINUTE) && ++score > 0))) {
            if (picked == null)
              picked = new ArrayList<>();
            picked.add(new SceneScore(score, chat));
            break;
          }
          continue;
        }
        if (isTest) {
          available = null;
          if (picked == null)
            picked = new ArrayList<>();
          else
            picked.clear();
          picked.add(new SceneScore(0, chat));
          Settings.instance().markTutorialAsComplete(Settings.TUTORIAL_CHAT_DEMO_TRANSLATION);
          break;
        }
        if (available == null)
          available = new ArrayList<>(length);
        available.add(chat);
      }
      if (picked != null && !picked.isEmpty()) {
        if (picked.size() > 1) {
          Collections.sort(picked, (a, b) -> Integer.compare(b.score, a.score));
          if (picked.get(0).score == picked.get(1).score) {
            int count = 1;
            int score = picked.get(0).score;
            while (picked.get(count).score == score) {
              count++;
            }
            chat = picked.get(MathUtils.random(0, count)).data;
          } else {
            chat = picked.get(0).data;
          }
        } else {
          chat = picked.get(0).data;
        }
      } else if (available != null && !available.isEmpty()) {
        chat = available.get(MathUtils.random(0, available.size() - 1));
      } else {
        chat = null;
      }
    }

    if (chat == null)
      throw new JSONException("No chat available");

    int lang = chat.has("lang") ? chat.getInt("lang") : 0;
    if (chat.has("member")) {
      Object memberRaw = chat.get("member");
      if (memberRaw instanceof String) {
        participants.put(0, TD.newFakeUser(0, parsePreviewString((String) memberRaw, lang), null));
      } else if (memberRaw instanceof JSONArray) {
        TdApi.User user = parsePreviewUser(tdlib, (JSONArray) memberRaw, lang);
        participants.put(user.id, user);
      } else {
        throw new JSONException("Invalid member type: " + memberRaw);
      }
    } else if (chat.has("members")) {
      isGroupChat = true;
      JSONArray membersArray = chat.getJSONArray("members");
      int length = membersArray.length();
      for (int i = 0; i < length; i++) {
        JSONArray dataArray = membersArray.getJSONArray(i);
        TdApi.User user = parsePreviewUser(tdlib, dataArray, lang);
        participants.put(user.id, user);
      }
    } else {
      throw new IllegalStateException();
    }
    JSONArray messagesArray = chat.getJSONArray("_");
    int length = messagesArray.length();
    if (length <= 0 || length >= 1000)
      throw new JSONException("Invalid message count: " + length);

    int afterSum = 0;
    int lastKnownDate = 0;

    List<PreviewMessage> messages = new ArrayList<>();
    for (int i = 0; i < length; i++) {
      JSONObject data = messagesArray.getJSONObject(i);

      boolean isOut = false;
      int date = 0;
      int after = 60;
      long senderUserId = 0;
      TdApi.FormattedText text = null;
      TdApi.Photo photo = null;
      TdApi.Sticker sticker = null;
      TdApi.Audio audio = null;
      TdApi.VoiceNote voice = null;
      TdApi.MessageChatDeleteMember left = null;
      TdApi.MessageSupergroupChatCreate created = null;
      TdApi.MessageChatSetMessageAutoDeleteTime autoDeleteTime = null;

      if (data.has("out"))
        isOut = data.getInt("out") == 1;

      if (data.has("date"))
        date = data.getInt("date");

      if (data.has("after"))
        after = Math.max(0, data.getInt("after"));

      if (data.has("author"))
        senderUserId = data.getInt("author");

      if (data.has("text")) {
        String message; int flags;

        Object rawItem = data.get("text");
        if (rawItem instanceof String) {
          message = parsePreviewString((String) rawItem, lang);
          flags = 0;
        } else if (rawItem instanceof JSONArray) {
          JSONArray item = (JSONArray) rawItem;
          int itemLength = item.length();
          message = parsePreviewString(item.getString(0), lang);
          flags = itemLength > 1 ? item.getInt(1) : 0;
        } else {
          throw new JSONException("Invalid text value: " + rawItem);
        }
        boolean needMarkdown = (flags & 1) == 1;

        if (needMarkdown) {
          text = TD.newText(Strings.buildMarkdown(context, message, null));
          Td.addDefaultEntities(text);
        } else {
          text = new TdApi.FormattedText(message, Td.findEntities(message));
        }
      }

      if (data.has("audio")) {
        int duration; String title; String performer;

        JSONArray item = data.getJSONArray("audio");
        duration = item.getInt(0);
        title = parsePreviewString(item.getString(1), lang).trim();
        performer = parsePreviewString(item.getString(2), lang).trim();
        if (duration <= 0)
          throw new JSONException("audio.duration <= 0");
        if (title.isEmpty())
          throw new JSONException("audio.title is empty");
        if (performer.isEmpty())
          throw new JSONException("audio.performer is empty");
        audio = new TdApi.Audio(duration, title, performer, "audio.mp3", "audio/mp3", null, null, null, new TdApi.File());
      }

      if (data.has("voice")) {
        int duration;

        Object rawItem = data.get("voice");
        if (rawItem instanceof Integer) {
          duration = (Integer) rawItem;
        } else if (rawItem instanceof JSONArray) {
          JSONArray item = (JSONArray) rawItem;
          duration = item.getInt(0);
        } else {
          throw new JSONException("Invalid voice value: " + rawItem);
        }
        voice = new TdApi.VoiceNote(duration, TD.newRandomWaveform(), "audio/ogg", null, new TdApi.File());
      }

      if (data.has("photo")) {
        String query; int width, height;

        Object rawItem = data.get("photo");
        if (rawItem instanceof String) {
          query = (String) rawItem;
          width = height = 0;
        } else if (rawItem instanceof JSONArray) {
          JSONArray item = (JSONArray) rawItem;
          int itemLength = item.length();
          query = item.getString(0).trim();
          if (query.isEmpty())
            throw new JSONException("photo query is empty");
          width = itemLength > 2 ? item.getInt(1) : 0;
          height = itemLength > 2 ? item.getInt(2) : 0;
        } else {
          throw new JSONException("Invalid photo value: " + rawItem);
        }
        if (width <= 0 || height <= 0) {
          width = 640;
          height = 360;
        }
        photo = new TdApi.Photo(false, null, new TdApi.PhotoSize[] {new TdApi.PhotoSize(query, new TdApi.File(), width, height, null)});
      }

      if (data.has("sticker")) {
        // Blahaj {\"sticker\":[512,512,\"AAQCABPgWrYOAARorGGPXaunph-dAAIC\",\"CAADAgADuQcAAhhC7ghaNsLzTm3DpgI\",643524467607207965],\"out\":1}
        int width, height; String thumbFileId, fileId; long setId;

        JSONArray item = data.getJSONArray("sticker");
        width = item.getInt(0);
        height = item.getInt(1);
        thumbFileId = item.getString(2);
        fileId = item.getString(3);
        setId = item.length() > 4 ? item.getLong(4) : 0;

        if (TD.isUrlRemoteId(thumbFileId) || TD.isUrlRemoteId(fileId))
          throw new JSONException("Can't use HTTP links in stickers");
        TdApi.File thumbFile = tdlib.getRemoteFile(thumbFileId, new TdApi.FileTypeThumbnail(), 0);
        TdApi.File file = tdlib.getRemoteFile(fileId, new TdApi.FileTypeSticker(), 0);
        if (thumbFile == null || file == null)
          throw new JSONException("sticker.thumbFile == null || sticker.file == null");
        sticker = new TdApi.Sticker(
          file.id,
          setId,
          width,
          height,
          null,
          new TdApi.StickerFormatWebp(), new TdApi.StickerFullTypeRegular(),
          new TdApi.Thumbnail(new TdApi.ThumbnailFormatWebp(), width, height, thumbFile),
          file
        );
      }

      if (data.has("left")) {
        long userId;

        userId = data.getLong("left");
        left = new TdApi.MessageChatDeleteMember(userId);
        senderUserId = userId;
      }

      if (data.has("created")) {
        String title;

        title = parsePreviewString(data.getString("created"),lang);
        created = new TdApi.MessageSupergroupChatCreate(title);
      }

      if (data.has("ttl")) {
        int seconds;

        seconds = data.getInt("ttl");
        autoDeleteTime = new TdApi.MessageChatSetMessageAutoDeleteTime(seconds, 0);
      }

      if (date == 0) {
        if (lastKnownDate != 0)
          date = lastKnownDate = lastKnownDate + after;
        else
          afterSum += after;
      } else {
        lastKnownDate = date;
      }

      TdApi.MessageContent content;
      if (photo != null)
        content = new TdApi.MessagePhoto(photo, null, text, false, false, false);
      else if (sticker != null)
        content = new TdApi.MessageSticker(sticker, false);
      else if (audio != null)
        content = new TdApi.MessageAudio(audio, text);
      else if (voice != null)
        content = new TdApi.MessageVoiceNote(voice, text, isOut);
      else if (left != null)
        content = left;
      else if (created != null)
        content = created;
      else if (autoDeleteTime != null)
        content = autoDeleteTime;
      else if (text != null)
        content = new TdApi.MessageText(text, null, null);
      else
        throw new JSONException("Invalid message: " + data);
      messages.add(new PreviewMessage(date, after, isOut, senderUserId, content));
    }

    if (!messages.isEmpty()) {
      int maxDate = (int) (System.currentTimeMillis() / 1000l - 60l);
      int minDate = maxDate - afterSum;
      long maxId = 1000;
      int i = 0;
      for (int a = 0; a < messages.size(); a++) {
        PreviewMessage message = messages.get(a);
        TdApi.Message msg = new TdApi.Message();
        boolean isLast = a == messages.size() - 1;
        msg.id = maxId - messages.size() + i;
        msg.date = message.date != 0 ? message.date : (minDate = minDate + message.after);
        msg.isOutgoing = message.out;
        msg.senderId = message.out ? mySender : new TdApi.MessageSenderUser(message.senderUserId);
        msg.content = message.content;
        if (isLast) {
          msg.interactionInfo = new TdApi.MessageInteractionInfo();
          msg.interactionInfo.reactions = new TdApi.MessageReactions(
            new TdApi.MessageReaction[]{
              new TdApi.MessageReaction(new TdApi.ReactionTypeEmoji(EmojiCodes.THUMBS_UP), 5, true, mySender, new TdApi.MessageSender[0])
            },
            false,
            new TdApi.PaidReactor[0],
            false
          );
        }
        out.add(msg);
        i++;
      }
      Collections.reverse(out);
      return isGroupChat;
    }

    return false;
  }

  private static boolean fillStickerAppearancePreview (TdlibDelegate context, List<TdApi.Message> out, LongSparseArray<TdApi.User> participants) {
    String json = "{\"member\":" + JSONObject.quote(Lang.getString(R.string.json_1_name)) + ",\"_\":[{\"text\":" + JSONObject.quote(Lang.getString(R.string.StickerPreviewMessage)) + "},{\"sticker\":[512,512,\"AAQCABMktIENAAQ7jAMIc7zJ7Xd8AAIC\",\"CAADAgADQQIAAkf7CQw2YkvFWC1DowI\",867500685606780933],\"out\":1}]}";
    try {
      parsePreviewMessages(context, out, participants, json);
    } catch (Throwable t) {
      Log.e("Cannot build sticker appearance preview", t);
      out.clear();
      participants.clear();
      return false;
    }
    TdApi.StickerSet stickerSet = context.tdlib().clientExecuteT(new TdApi.SearchStickerSet("shimejisimulation", false), 3000, false);
    TdApi.Sticker sticker = stickerSet != null && stickerSet.stickers.length >= 5 ? stickerSet.stickers[stickerSet.stickers.length - 5] : null;
    for (TdApi.Message message : out) {
      message.interactionInfo = null;
      if (sticker != null && message.content.getConstructor() == TdApi.MessageSticker.CONSTRUCTOR) {
        message.content = new TdApi.MessageSticker(sticker, false);
      }
    }
    return false;
  }

  private static boolean fillPreviewMessages (TdlibDelegate context, List<TdApi.Message> out, LongSparseArray<TdApi.User> participants) {
    String json = Lang.getString(R.string.json_ChatDemo);
    if (!StringUtils.isEmpty(json) && !json.equals("0")) {
      try {
        return parsePreviewMessages(context, out, participants, json);
      } catch (Throwable t) {
        Log.e("Cannot parse chat demo content", t);
        out.clear();
        participants.clear();
      }
    }
    json = "[{\"lang\":1,\"member\":\"name\",\"_\":[{\"sticker\":[512,512,\"AAQCABMktIENAAQ7jAMIc7zJ7Xd8AAIC\",\"CAADAgADQQIAAkf7CQw2YkvFWC1DowI\",867500685606780933]},{\"text\":[\"text1\",1]},{\"text\":[\"text2\",1],\"out\":1},{\"voice\":3,\"out\":1},{\"text\":[\"text3\",1]},{\"audio\":[243,\"audioTitle\",\"audioPerformer\"]},{\"text\":[\"text4\",1],\"out\":1}]},{\"lang\":2,\"members\":[[6,\"name1\"],[7,\"name2\"],[3,\"name3\"],[1,\"name4\"]],\"_\":[{\"created\":\"title\",\"out\":1},{\"text\":[\"text1\",1],\"author\":6},{\"text\":[\"text2\",1],\"out\":1},{\"text\":[\"text3\",1],\"author\":7},{\"text\":[\"text4\",1],\"author\":3},{\"left\":3},{\"text\":[\"text5\",1],\"author\":1},{\"sticker\":[467,512,\"AAQCABNfgVkqAAT-l09kzZivgi08AAIC\",\"CAADAgAD3gAD9HsZAAG9he9u98XOPQI\",7173162320003073],\"out\":1}]},{\"lang\":3,\"member\":[0,\"name\"],\"_\":[{\"sticker\":[512,512,\"AAQCABOzP0sNAATjTYV36dMVWNVCAQABAg\",\"CAADAgADfgUAAvoLtghVynd3kd-TuAI\"]},{\"text\":[\"text1\",1],\"out\":1},{\"text\":[\"text2\",1]},{\"text\":[\"text3\",1],\"out\":1},{\"text\":[\"text4\",1]},{\"text\":[\"text5\",1],\"out\":1},{\"text\":[\"text6\",1]},{\"ttl\":15},{\"text\":[\"text7\",1],\"out\":1}]},{\"lang\":4,\"member\":\"name\",\"_\":[{\"text\":[\"text1\",1]},{\"text\":[\"text2\",1],\"out\":1}],\"guide\":1}]";
    try {
      return parsePreviewMessages(context, out, participants, json);
    } catch (Throwable t) {
      Log.e(t);
      out.clear();
      participants.clear();
      return false;
    }
  }

  public void loadFromStart (MessageId startMessageId) {
    loadFromStart(startMessageId, false);
  }

  public void loadFromStart (MessageId startMessageId, boolean retain) {
    // Repeated arrow taps share the pending tail request instead of restarting it.
    if (retain && retainingHistory && (isLoading || hiddenUsersCallback != null)) return;
    if (postponeEnd()) return;
    boolean previousTop = canLoadTop();
    boolean previousBottom = canLoadBottom();
    final MessageId readUntil = retain ? hiddenBelow.cursor : null;
    reuse();
    hiddenBelow.cursor = readUntil; // for the rows that stay if the end is refused
    retainingHistory = retain;
    retainedScrollActions = manager.getUserScrollActionsCount();
    retainedCanLoadTop = previousTop;
    retainedCanLoadBottom = previousBottom;
    canLoadTop = true;
    canLoadBottom = false;
    scrollMessageId = startMessageId;
    scrollHighlightMode = MessagesManager.HIGHLIGHT_MODE_NONE;

    load(startMessageId, 0, CHUNK_SIZE_SMALL, retain ? MODE_REPEAT_INITIAL : MODE_INITIAL, true, true, true);
  }

  /** An empty topic whose search waits for the server: its end isn't asked for earlier either, but instead. */
  private boolean postponeEnd () {
    if (!isServerHistory() || manager.getAdapter().getMessageCount() != 0) return false;
    long wait = historyPreviewWaitMs();
    if (wait == 0) return false;
    cancelUnreadNavigation();
    if (!resumeUnreadOnFocus) return false;
    resumeTarget = new MessageId(getChatId(), 0);
    resumeHighlightMode = MessagesManager.HIGHLIGHT_MODE_NONE;
    scheduleHistoryPreviewReload(contextId, wait);
    return true;
  }

  public void loadFromMessage (MessageId messageId, final int highlightMode, boolean force) {
    loadFromMessage(messageId, highlightMode, force, null);
  }

  private void loadFromMessage (MessageId messageId, final int highlightMode, boolean force, @Nullable VisibleUnreadAnchor pausedSearch) {
    boolean previousCanLoadTop = canLoadTop();
    boolean previousCanLoadBottom = canLoadBottom();
    boolean keepPreview = !force && historyPreviewShown;
    final MessageId readUntil = force ? null : hiddenBelow.cursor;
    reuse();
    hiddenBelow.cursor = readUntil; // for the rows that stay if the target is refused
    historyPreviewShown = keepPreview;

    // A repeat navigation keeps the existing list until a usable page arrives.
    canLoadTop = force || previousCanLoadTop;
    canLoadBottom = force || previousCanLoadBottom;
    scrollMessageId = messageId;
    scrollHighlightMode = highlightMode;

    if ((highlightMode == MessagesManager.HIGHLIGHT_MODE_UNREAD ||
         highlightMode == MessagesManager.HIGHLIGHT_MODE_UNREAD_NEXT) &&
        specialMode == SPECIAL_MODE_NONE && searchFilter == null &&
        !manager.controller().inPreviewMode() && !manager.controller().isInForceTouchMode() &&
        (messageId.getChatId() == 0 || messageId.getChatId() == getChatId())) {
      visibleUnreadAnchor = pausedSearch != null ? pausedSearch : new VisibleUnreadAnchor(messageId.getMessageId());
      unreadNavigationPending = true;
      unreadNavigationScrollActions = manager.getUserScrollActionsCount();
      unreadNavigationBoundary = messageId.getMessageId();
      unreadPreviousCanLoadTop = previousCanLoadTop;
      unreadPreviousCanLoadBottom = previousCanLoadBottom;
    }

    final int mode = force ? MODE_INITIAL : MODE_REPEAT_INITIAL;
    if (visibleUnreadAnchor != null && visibleUnreadAnchor.pages() > 0) {
      loadUnreadSearchPage(visibleUnreadAnchor, mode); // goes on where it was paused
    } else {
      load(messageId, CHUNK_SEARCH_OFFSET, CHUNK_SIZE_SEARCH, mode, false, true, true);
    }
  }

  private MessageId unreadSearchPage (VisibleUnreadAnchor search) {
    return new MessageId(getChatId(), search.pages() == 0 ? search.boundary() : search.cursor());
  }

  private void loadUnreadSearchPage (VisibleUnreadAnchor search, int mode) {
    if (search.pages() == 0) {
      load(unreadSearchPage(search), CHUNK_SEARCH_OFFSET, CHUNK_SIZE_SEARCH, mode, false, true, true);
    } else {
      load(unreadSearchPage(search), -(VisibleUnreadAnchor.PAGE_LIMIT - 1),
        VisibleUnreadAnchor.PAGE_LIMIT, mode, false, true, true);
    }
  }

  /**
   * How long to wait before the next page of a search or a first page. Over shown rows, the user asked to go somewhere
   * else: that isn't kept from them for minutes, but asked for, and once refused the list goes on.
   */
  private long initialPageWaitMs (int mode, boolean fromTop, MessageId fromMessageId) {
    final boolean staysAtRows = mode == MODE_REPEAT_INITIAL && manager.getAdapter().getMessageCount() > 0 && !historyPreviewShown;
    return !staysAtRows && isPageOnServer(fromTop, fromMessageId) ? historyPreviewWaitMs() : 0;
  }

  /** The next page of the search, or a failed one again, after a delay. */
  private void continueUnreadSearch (VisibleUnreadAnchor navigation, long currentContextId, int mode, long delay) {
    tdlib.ui().postDelayed(() -> {
      if (contextId != currentContextId || visibleUnreadAnchor != navigation || !unreadNavigationPending) return;
      if (manager.getUserScrollActionsCount() != unreadNavigationScrollActions) {
        cancelUnreadNavigation();
        return;
      }
      final long wait = initialPageWaitMs(mode, false, unreadSearchPage(navigation));
      if (wait > 0) {
        // The server refused it when the chat was open before, and would again.
        if (!navigation.isOnlyHidden()) {
          final TdApi.Message[] found = finishVisibleUnreadPage(false); // what comes before the unread messages, as after a refusal
          if (!unreadAnchorUnavailable) {
            Background.instance().post(() -> processMessages(currentContextId, found, -1, null, 0, true, null));
            return;
          }
          unreadAnchorUnavailable = false;
          visibleUnreadAnchor = navigation;
        }
        continueUnreadSearch(navigation, currentContextId, mode, Math.min(wait, FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS));
        return;
      }
      synchronized (lock) {
        isLoading = false;
      }
      loadUnreadSearchPage(navigation, mode);
    }, delay);
  }

  public boolean isUnreadAnchorUnavailable () {
    return unreadAnchorUnavailable;
  }

  public boolean isUnreadSearchWithoutRows () {
    return unreadNavigationPending && manager.getAdapter().getMessageCount() == 0;
  }

  /** The user drags the list, which is counted right after this. The search gives way, unless there is nothing to stay at. */
  public void onUserDrag () {
    synchronized (lock) {
      if (isUnreadSearchWithoutRows()) {
        unreadNavigationScrollActions = manager.getUserScrollActionsCount() + 1;
        return;
      }
    }
    cancelUnreadNavigation();
  }

  public void cancelUnreadNavigation () {
    final long context;
    synchronized (lock) {
      if (!unreadNavigationPending) return;
      contextId++;
      context = contextId;
      resumeUnreadOnFocus = manager.getAdapter().getMessageCount() == 0;
      pausedUnreadSearch = resumeUnreadOnFocus && visibleUnreadAnchor != null && visibleUnreadAnchor.isOnlyHidden() ? visibleUnreadAnchor : null;
      visibleUnreadAnchor = null;
      unreadAnchorMessages.clear();
      unreadNavigationPending = resolvedUnreadTarget = unreadNavigationStopped = false;
      lastHandler = null;
      isLoading = false;
      mergeMode = MERGE_MODE_NONE;
      mergeChunk = null;
      // An empty chat stays one that isn't loaded: a new message must not become its only row meanwhile. Nor the last
      // one of a snapshot, which would then be replaced by the end instead of the unread messages.
      isPageWaiting = false;
      final boolean isLoaded = !resumeUnreadOnFocus && !historyPreviewShown;
      canLoadTop = !isLoaded || unreadPreviousCanLoadTop;
      canLoadBottom = !isLoaded || unreadPreviousCanLoadBottom;
    }
    UI.post(() -> {
      if (contextId != context) return;
      if (historyPreviewShown && !historyPublished && manager.getAdapter().getMessageCount() > 0) {
        // The dropped request was the snapshot's only way out; keep its rows and reload around them.
        continueHistoryPreview(context, null);
      } else if (resumeUnreadOnFocus && manager.isFocused()) {
        resumeUnreadNavigation(); // There is nothing to stay at.
      } else {
        manager.controller().setHistoryLoading(false, false); // Nothing is being updated anymore.
        if (manager.isFocused()) retryFilterReload();
      }
    });
  }

  public void resumeUnreadNavigation () {
    // Rows that came meanwhile stay: an initial load on top of them would mix up the order.
    final boolean isPaused = resumeUnreadOnFocus;
    boolean resumeUnread = isPaused && manager.getAdapter().getMessageCount() == 0;
    final MessageId target = resumeTarget;
    final boolean needsServer = !resumeUnread || (target != null ? !resumesWithStored || isPageOnServer(true, target) :
      isPageOnServer(false, pausedUnreadSearch != null ? unreadSearchPage(pausedUnreadSearch) : new MessageId(getChatId(), unreadNavigationBoundary)));
    long wait = isPaused && needsServer ? historyPreviewWaitMs() : 0;
    if (wait > 0) {
      scheduleHistoryPreviewReload(contextId, wait); // It stays paused until the server's wait ends.
      return;
    }
    resumeUnreadOnFocus = false;
    if (!resumeUnread) {
      if (!resumeHistoryPreview() && !retryFilterReload() && isPaused) loadMore(true); // What is before them.
    } else if (target == null) {
      loadFromMessage(new MessageId(getChatId(), unreadNavigationBoundary), MessagesManager.HIGHLIGHT_MODE_UNREAD, true, pausedUnreadSearch);
    } else if (target.isHistoryEnd()) {
      final boolean isInsteadOfUnread = skippedUnread;
      loadFromStart(target);
      skippedUnread = isInsteadOfUnread;
    } else {
      loadFromMessage(target, resumeHighlightMode, true);
    }
  }

  /** The last message the search can come to, 0 if unknown. */
  private long unreadSearchEnd (long boundary) {
    if (messageThread != null) return messageThread.getLastMessageId();
    TdApi.ForumTopic topic = topicId instanceof TdApi.MessageTopicForum ? manager.controller().xgramTopicReadState() : null;
    if (topic != null && topic.lastMessage != null && topic.lastMessage.id > boundary) {
      return topic.lastMessage.id; // the chat's last message is mostly one of another topic
    }
    return chat != null && chat.lastMessage != null ? chat.lastMessage.id : 0;
  }

  // Since the last request: its answer may have been read before.
  private final java.util.Set<Long> deletedMessageIds = java.util.concurrent.ConcurrentHashMap.newKeySet();
  // Own messages by the identifier they had on their way.
  private final java.util.Map<Long, TdApi.Message> replacedMessages = new java.util.concurrent.ConcurrentHashMap<>();

  /** Neither the page on its way nor the search for the first unread message must show them again. */
  public void onMessagesDeleted (long[] messageIds) {
    synchronized (lock) {
      for (long messageId : messageIds) {
        deletedMessageIds.add(messageId);
        unreadAnchorMessages.remove(messageId);
      }
    }
  }

  /** Sent, or failed to be, under another identifier: the page on its way may still have it as a message being sent. */
  public void onMessageReplaced (TdApi.Message message, long oldMessageId) {
    if (message.id == oldMessageId) return;
    // Its row is newer than others that came meanwhile then, which are still to be loaded.
    final MessageId readUntil = hiddenBelow.cursor == null && canLoadBottom() ? getStartBottom() : null;
    synchronized (lock) {
      if (readUntil != null) hiddenBelow.cursor = readUntil;
      replacedMessages.put(oldMessageId, message);
      if (unreadAnchorMessages.remove(oldMessageId) != null) unreadAnchorMessages.put(message.id, message);
    }
  }

  private int changesSincePage () {
    return deletedMessageIds.size() + replacedMessages.size();
  }

  /** The messages of a page as they are now: own ones may have been sent since it was read. */
  private TdApi.Message[] withChanges (TdApi.Message[] messages) {
    TdApi.Message[] changed = null;
    for (int i = 0; i < messages.length; i++) {
      TdApi.Message now = messages[i] != null ? replacedMessages.get(messages[i].id) : null;
      if (now == null) continue;
      if (changed == null) changed = messages.clone();
      changed[i] = now;
    }
    if (changed == null) return messages;
    java.util.Arrays.sort(changed, (a, b) -> Long.compare(b != null ? b.id : 0, a != null ? a.id : 0));
    return changed;
  }

  /** What changed between reading a page and showing it, when its messages were no rows yet. */
  private void applyChangesToRows () {
    for (java.util.Map.Entry<Long, TdApi.Message> entry : replacedMessages.entrySet()) {
      if (manager.getAdapter().indexOfMessageContainer(entry.getKey()) != -1) manager.replaceSentMessage(entry.getValue(), entry.getKey());
    }
    List<Long> found = null;
    for (long messageId : deletedMessageIds) {
      if (manager.getAdapter().indexOfMessageContainer(messageId) == -1) continue;
      if (found == null) found = new ArrayList<>();
      found.add(messageId);
    }
    if (found == null) return;
    final long[] messageIds = new long[found.size()];
    for (int i = 0; i < messageIds.length; i++) messageIds[i] = found.get(i);
    manager.updateMessagesDeleted(getChatId(), messageIds);
  }

  private @Nullable TdApi.Message[] prepareVisibleUnreadPage (long currentContextId, TdApi.Message[] messages) {
    synchronized (lock) {
      if (contextId != currentContextId || visibleUnreadAnchor == null) return null;
      return prepareVisibleUnreadPageLocked(currentContextId, messages);
    }
  }

  private @Nullable TdApi.Message[] prepareVisibleUnreadPageLocked (long currentContextId, TdApi.Message[] messages) {
    if (manager.getUserScrollActionsCount() != unreadNavigationScrollActions) {
      cancelUnreadNavigation();
      return null;
    }
    VisibleUnreadAnchor navigation = visibleUnreadAnchor;
    long[] ids = new long[messages.length];
    boolean[] visibleIncoming = new boolean[messages.length];
    boolean visibleFound = false;
    for (int i = 0; i < messages.length; i++) {
      TdApi.Message message = messages[i];
      if (message == null || message.chatId != getChatId()) continue;
      ids[i] = message.sendingState == null ? message.id : 0;
      boolean isVisible = !MoexMessageFilter.shouldHideInChat(tdlib, message, isChannel());
      visibleFound |= isVisible;
      visibleIncoming[i] = isVisible && !message.isOutgoing && message.sendingState == null;
      unreadAnchorMessages.put(message.id, message);
    }
    long lastMessageId = unreadSearchEnd(navigation.boundary());
    navigation.setNothingShown(manager.getAdapter().getMessageCount() == 0, visibleFound);
    VisibleUnreadAnchor.Result result = navigation.acceptPage(ids, visibleIncoming, lastMessageId);
    if (result == VisibleUnreadAnchor.Result.CONTINUE) {
      final int mode = loadingMode;
      synchronized (lock) {
        lastHandler = null;
      }
      Log.i(Log.TAG_MESSAGES_LOADER, "Finding visible unread, page:%d", navigation.pages());
      continueUnreadSearch(navigation, currentContextId, mode, navigation.delayMillis());
      return null;
    }
    TdApi.Message[] resultMessages = finishVisibleUnreadPage(result == VisibleUnreadAnchor.Result.FOUND);
    if (unreadAnchorUnavailable) {
      synchronized (lock) {
        lastHandler = null;
        isLoading = false;
      }
      unreadNavigationPending = false;
      unreadAnchorMessages.clear();
      UI.post(() -> {
        if (contextId != currentContextId) return;
        if (manager.getAdapter().getMessageCount() == 0) {
          // Every unread message found is hidden, and so is what comes before them: the chat opens at its end.
          loadFromStart(new MessageId(getChatId(), 0));
          skippedUnread = true;
          return;
        }
        manager.onUnreadAnchorUnavailable();
        UI.showToast(R.string.MessageNotFound, Toast.LENGTH_SHORT);
        continueHistoryPreview(currentContextId, null);
        if (manager.isFocused()) retryFilterReload();
      });
      return null;
    }
    return resultMessages;
  }

  private TdApi.Message[] finishVisibleUnreadPage (boolean found) {
    synchronized (lock) {
      return finishVisibleUnreadPageLocked(found);
    }
  }

  private TdApi.Message[] finishVisibleUnreadPageLocked (boolean found) {
    long target = found && visibleUnreadAnchor != null ? visibleUnreadAnchor.targetMessageId() : 0;
    if (target == 0 && resolvedUnreadTarget && scrollMessageId != null) {
      target = scrollMessageId.getMessageId(); // Keep a found target if local album completion fails.
    }
    if (target == 0) {
      for (TdApi.Message message : unreadAnchorMessages.descendingMap().values()) {
        if (!MoexMessageFilter.shouldHideInChat(tdlib, message, isChannel())) {
          target = message.id;
          break;
        }
      }
    }
    unreadNavigationStopped = !found;
    unreadAnchorUnavailable = target == 0;
    resolvedUnreadTarget = target != 0;
    if (target != 0) scrollMessageId = new MessageId(getChatId(), target);
    visibleUnreadAnchor = null;
    return unreadAnchorMessages.descendingMap().values().toArray(new TdApi.Message[0]);
  }

  public boolean isLoading () {
    return isLoading;
  }

  private long lastRequestTime;

  private boolean loadingSupportsFilteredContinuation;
  private boolean loadingLocal, loadingAllowMoreTop, loadingAllowMoreBottom;

  private MessageId lastFromMessageId;
  private String lastSearchNextOffset;
  private long lastSearchNextFromMessageId;
  private int lastOffset, lastLimit;
  private boolean foundUnreadAtLeastOnce;
  private final Object lock = new Object();

  boolean hasSearchFilter () {
    return searchFilter != null;
  }

  private void load (final MessageId fromMessageId, final int offset, final int limit, int mode, boolean onlyLocal, boolean allowMoreTop, boolean allowMoreBottom) {
    synchronized (lock) {
      if (isLoading)
        return;
      if (specialMode == SPECIAL_MODE_RESTRICTED) {
        canLoadTop = canLoadBottom = false;
        UI.post(() -> {
          manager.onNetworkRequestSent();
          manager.displayMessages(new ArrayList<>(), mode, 0, null, null, MessagesManager.HIGHLIGHT_MODE_NONE, false, false);
        });
        return;
      }

      if (mode == MODE_INITIAL || mode == MODE_REPEAT_INITIAL) showHistoryLoading(contextId, true);
      if (awaitHiddenUsers(fromMessageId, offset, limit, mode, onlyLocal, allowMoreTop, allowMoreBottom)) return;
      tryHistoryPreview(fromMessageId, mode);

      final long sourceChatId = fromMessageId.getChatId() != 0 ? fromMessageId.getChatId() : messageThread != null ? messageThread.getChatId() : getChatId();

      isLoading = true;

      loadingMode = mode;
      loadingLocal = onlyLocal;
      loadingAllowMoreTop = allowMoreTop;
      loadingAllowMoreBottom = allowMoreBottom;
      loadingSupportsFilteredContinuation = false;

      TdApi.Function<?> function;

      switch (specialMode) {
        case SPECIAL_MODE_EVENT_LOG:
          Log.ensureReturnType(TdApi.GetChatEventLog.class, TdApi.ChatEvents.class);
          function = new TdApi.GetChatEventLog(sourceChatId, manager.getEventLogQuery(), (lastFromMessageId = fromMessageId).getMessageId(), lastLimit = limit, manager.getEventLogFilters(), manager.getEventLogUserIds());
          break;
        case SPECIAL_MODE_SEARCH: {
          long chatId = getChatId();
          if (ChatId.isSecret(chatId)) {
            Log.ensureReturnType(TdApi.SearchSecretMessages.class, TdApi.FoundMessages.class);
            function = new TdApi.SearchSecretMessages(sourceChatId, searchQuery, lastSearchNextOffset, limit, searchFilter);
          } else {
            Log.ensureReturnType(TdApi.SearchChatMessages.class, TdApi.FoundChatMessages.class);
            function = new TdApi.SearchChatMessages(sourceChatId, topicId, searchQuery, searchSender, (lastFromMessageId = fromMessageId).getMessageId(), lastOffset = offset, lastLimit = limit, searchFilter);
          }
          break;
        }
        case SPECIAL_MODE_SCHEDULED:
          loadingAllowMoreBottom = loadingAllowMoreTop = loadingLocal = allowMoreBottom = allowMoreTop = onlyLocal = false;
          Log.ensureReturnType(TdApi.GetChatScheduledMessages.class, TdApi.Messages.class);
          function = new TdApi.GetChatScheduledMessages(sourceChatId);
          break;
        default:
          if (hasSearchFilter()) {
            loadingLocal = false;
            Log.ensureReturnType(TdApi.SearchChatMessages.class, TdApi.FoundChatMessages.class);
            function = new TdApi.SearchChatMessages(sourceChatId, topicId, null, null, (lastFromMessageId = fromMessageId).getMessageId(), lastOffset = offset, lastLimit = limit, searchFilter);
          } else if (messageThread != null) {
            loadingLocal = false;
            loadingSupportsFilteredContinuation = !manager.controller().inPreviewMode() &&
              !manager.controller().isInForceTouchMode();
            Log.ensureReturnType(TdApi.GetMessageThreadHistory.class, TdApi.Messages.class);
            function = new TdApi.GetMessageThreadHistory(sourceChatId, messageThread.getOldestMessageId(), (lastFromMessageId = fromMessageId).getMessageId(), lastOffset = offset, lastLimit = limit);
          } else if (topicId instanceof TdApi.MessageTopicForum) {
            loadingLocal = false;
            loadingSupportsFilteredContinuation = !manager.controller().inPreviewMode() &&
              !manager.controller().isInForceTouchMode();
            function = new TdApi.GetForumTopicHistory(sourceChatId, ((TdApi.MessageTopicForum) topicId).forumTopicId,
              (lastFromMessageId = fromMessageId).getMessageId(), lastOffset = offset, lastLimit = limit);
          } else {
            loadingSupportsFilteredContinuation = !manager.controller().inPreviewMode() &&
              !manager.controller().isInForceTouchMode();
            Log.ensureReturnType(TdApi.GetChatHistory.class, TdApi.Messages.class);
            function = new TdApi.GetChatHistory(sourceChatId, (lastFromMessageId = fromMessageId).getMessageId(), lastOffset = offset, lastLimit = limit, loadingLocal);
          }
          break;
      }

      if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
        lastRequestTime = SystemClock.elapsedRealtime();
        Log.i(Log.TAG_MESSAGES_LOADER, "allowMoreTop:%b, allowMoreBottom:%b. Invoking %s, onlyLocal:%b", allowMoreTop, allowMoreBottom, function, loadingLocal);
      }

      Client.ResultHandler handler = newHandler(allowMoreTop, allowMoreBottom, (mode != MODE_MORE_TOP && mode != MODE_MORE_BOTTOM) || !foundUnreadAtLeastOnce);
      //noinspection SwitchIntDef
      switch (function.getConstructor()) {
        case TdApi.SearchSecretMessages.CONSTRUCTOR: {
          searchManagerMiddleware.search((TdApi.SearchSecretMessages) function, searchSender, handler);
          break;
        }
        case TdApi.SearchChatMessages.CONSTRUCTOR: {
          searchManagerMiddleware.search((TdApi.SearchChatMessages) function, handler);
          break;
        }
        default: {
          tdlib.client().send(function, handler);
          break;
        }
      }
    }
  }

  public boolean loadMoreInAnyDirection () {
    return loadMore(canLoadTop());
  }

  public boolean loadMore (boolean fromTop) {
    return loadMore(fromTop, fromTop ? CHUNK_SIZE_BIG : CHUNK_SIZE_BOTTOM, false);
  }

  private boolean loadMore (boolean fromTop, int count, boolean onlyLocal) {
    if (isLoading || historyPreviewShown || retainingHistory || getChatId() == 0 || lastHandler != null) {
      return false;
    }
    if (unreadNavigationStopped && manager.getUserScrollActionsCount() == unreadNavigationScrollActions) {
      return false; // No automatic retry/prefetch after a bounded search or 429. User scrolling can resume.
    }
    // At an end that is reached, each frame of a scroll comes by here: only the flags are read, not all rows for their edge.
    // Not by canLoadBottom(), which may find that out itself and then tells the manager.
    final boolean hasMoreBelow = canLoadBottom; // before isPageWaiting, which is set first
    if (fromTop ? !canLoadTop() : !(isPageWaiting ? listCanLoadBottom : hasMoreBelow)) {
      return false;
    }
    final long wait = onlyLocal || !isNextPageOnServer(fromTop) ? 0 : historyPreviewWaitMs();
    if (wait > 0) {
      // The server would only refuse, with an error for each scroll.
      if (historyPreviewRetry == null && manager.isFocused() && (fromTop ? canLoadTop() : canLoadBottom())) {
        scheduleHistoryPreviewReload(contextId, wait);
      }
      return false;
    }
    final MessageId hiddenCursor;
    synchronized (lock) {
      HiddenStretch stretch = hiddenStretch(fromTop ? MODE_MORE_TOP : MODE_MORE_BOTTOM);
      if (stretch.pending || stretch.stopped && manager.getUserScrollActionsCount() == stretch.stoppedScrollActions) {
        return false;
      }
      stretch.stopped = false;
      hiddenCursor = stretch.cursor;
    }
    if (fromTop) {
      final MessageId startTop = hiddenCursor != null ? hiddenCursor : getStartTop();
      if (canLoadTop() && startTop != null) {
        if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
          Log.i(Log.TAG_MESSAGES_LOADER, "Loading more messages on top.");
        }
        load(startTop, 0, count, MODE_MORE_TOP, onlyLocal, true, false);
        return true;
      }
    } else {
      final MessageId startBottom = hiddenCursor != null ? hiddenCursor : getStartBottom();
      if (canLoadBottom() && startBottom != null) {
        if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
          Log.i(Log.TAG_MESSAGES_LOADER, "Loading more messages on bottom.");
        }

        // Parameter limit must be greater than -offset
        // -offset
        load(startBottom, CHUNK_BOTTOM_OFFSET, count, MODE_MORE_BOTTOM, onlyLocal, false, true);
        return true;
      }
    }
    return false;
  }

  // Processing

  private TdApi.Message newMessage (final long chatId, final boolean isChannel, final TdApi.ChatEvent event) {
    TdApi.Message relatedMessage = Td.findRelatedMessage(event.action);
    boolean canBeSaved = relatedMessage == null || relatedMessage.canBeSaved;
    return new TdApi.Message(
      event.id,
      event.memberId,
      null,
      chatId,
      null,
      null,
      tdlib.isSelfSender(event.memberId),
      false, false, canBeSaved, false,
      isChannel, false, false, false, false,
      event.date, 0,
      null, null, null, null,
      null, null, null, null,
      null, 0, 0,
      0, null, 0, 0, "", 0, null,
      0, 0,
      null, null, null, null, null, 0, 0
    );
  }

  private TdApi.Message[] parseChatEvents (final long chatId, final TdApi.ChatEvent[] events) {
    final ArrayList<TdApi.Message> out = new ArrayList<>(events.length);

    final boolean isChannel = tdlib.isChannel(chatId);

    for (TdApi.ChatEvent event : events) {
      TdApi.Message m;
      switch (ChatEventUtil.getActionMessageMode(event.action)) {
        case ChatEventUtil.ActionMessageMode.ONLY_FULL: {
          // Only full message
          m = newMessage(chatId, isChannel, event);
          m.content = new TdApiExt.MessageChatEvent(event, true, false);
          break;
        }
        case ChatEventUtil.ActionMessageMode.ONLY_SERVICE: {
          // Only service message
          m = newMessage(chatId, isChannel, event);
          m.content = new TdApiExt.MessageChatEvent(event, false, false);
          break;
        }
        case ChatEventUtil.ActionMessageMode.SERVICE_AND_FULL: {
          // Service + full message

          m = newMessage(chatId, isChannel, event);
          m.content = new TdApiExt.MessageChatEvent(event, true, true);
          out.add(m);

          m = newMessage(chatId, isChannel, event);
          m.content = new TdApiExt.MessageChatEvent(event, false, false);
          break;
        }
        default:
          throw new UnsupportedOperationException(event.action.toString());
      }
      out.add(m);
    }
    TdApi.Message[] array = new TdApi.Message[out.size()];
    out.toArray(array);
    return array;
  }

  private long measuredStartTime;
  private long measuredTotalMs;
  private int stepsCount;

  private void startMeasureStep () {
    measuredStartTime = SystemClock.uptimeMillis();
  }

  private void endMeasureStep (TGMessage result, long messageId, int size) {
    long ms = SystemClock.uptimeMillis() - measuredStartTime;
    Log.i(Log.TAG_MESSAGES_LOADER, "message_id=%d (size: %d) took %dms (%s)", messageId, size, ms, result != null ? result.getClass().getName() : "combination");
    measuredTotalMs += ms;
    stepsCount++;
  }

  private void completeMeasure () {
    Log.i(Log.TAG_MESSAGES_LOADER, "processed %d steps in %dms (average %dms per step)", stepsCount, measuredTotalMs, stepsCount == 0 ? -1 : (measuredTotalMs / stepsCount));
    measuredTotalMs = 0;
    stepsCount = 0;
  }

  private void processMessages (final long currentContextId, TdApi.Message[] messages, int knownTotalMessageCount,
                                String nextSearchOffset, long nextSearchFromMessageId,
                                boolean needFindUnread, @Nullable List<List<TdApi.Message>> missingAlbums) {
    processMessages(currentContextId, messages, knownTotalMessageCount, nextSearchOffset,
      nextSearchFromMessageId, needFindUnread, missingAlbums, null);
  }

  private void processMessages (final long currentContextId, TdApi.Message[] messages, int knownTotalMessageCount,
                                String nextSearchOffset, long nextSearchFromMessageId,
                                boolean needFindUnread, @Nullable List<List<TdApi.Message>> missingAlbums,
                                @Nullable MessageHistoryPreview.Window preview) {
    if (contextId != currentContextId) return;
    long newestId = 0; // as the page was read: an own message in it may have been sent since then, after others came
    for (TdApi.Message message : messages) {
      if (message != null) newestId = Math.max(newestId, message.id);
    }
    final long newestRawId = newestId;
    final int changes = changesSincePage();
    if (changes != 0) messages = withChanges(messages);
    final int loadingMode = preview != null ? MODE_INITIAL : this.loadingMode;
    final long filterRevision = MoexShadowUnreadManager.hiddenUsersRevision(tdlib);
    final long pageFilterRevision = MoexMessageFilter.revision(tdlib);
    if (chat != null && !MoexShadowUnreadManager.areHiddenUsersReady(tdlib)) return;
    if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
      Log.v(Log.TAG_MESSAGES_LOADER, "Processing %d messages...", messages.length);
    }

    final ArrayList<TGMessage> items = new ArrayList<>(messages.length);
    final boolean unreadNavigationResult = preview == null && unreadNavigationPending;
    final boolean stopUnreadPrefetch = unreadNavigationResult && unreadNavigationStopped;
    final boolean hasResolvedUnreadTarget = unreadNavigationResult && resolvedUnreadTarget;

    final long chatId, lastReadOutboxMessageId, lastReadInboxMessageId;
    final boolean hasUnreadMessages;
    final LongSparseArray<TdApi.ChatAdministrator> chatAdmins = manager.getChatAdmins();
    if (messageThread != null) {
      chatId = messageThread.getChatId();
      lastReadOutboxMessageId = messageThread.getLastReadOutboxMessageId();
      lastReadInboxMessageId = messageThread.getLastReadInboxMessageId();
      hasUnreadMessages = messageThread.hasUnreadMessages(chat);
    } else if (chat != null && topicId instanceof TdApi.MessageTopicForum) {
      // XGram: inside a forum topic the topic's own read positions; the chat's cover the whole forum
      // (its unread count is the sum over all topics, so a read topic would show the separator at an old message).
      TdApi.ForumTopic topic = manager.controller().xgramTopicReadState();
      chatId = chat.id;
      lastReadOutboxMessageId = Math.max(chat.lastReadOutboxMessageId, moe.kirao.mgx.topics.XgramTopicReadOutbox.get(tdlib, chat.id, ((TdApi.MessageTopicForum) topicId).forumTopicId));
      lastReadInboxMessageId = topic != null ? moe.kirao.mgx.topics.XgramForums.topicReadInboxId(tdlib, chat.id, topic) : chat.lastReadInboxMessageId; // XGram: ghost mode, read up to what was viewed here
      hasUnreadMessages = topic != null && topic.unreadCount > 0;
    } else if (chat != null) {
      chatId = chat.id;
      lastReadOutboxMessageId = chat.lastReadOutboxMessageId;
      lastReadInboxMessageId = chat.lastReadInboxMessageId;
      hasUnreadMessages = chat.unreadCount > 0;
    } else {
      chatId = lastReadInboxMessageId = lastReadOutboxMessageId = 0;
      hasUnreadMessages = false;
    }

    long id = 0;

    TGMessage cur = null, top = null;

    boolean lookForInbox = false;

    boolean isStub = chat == null;
    boolean isSupergroup = chat != null && TD.isSupergroup(chat.type);
    boolean isChannel = chat != null && !isSupergroup && TD.isChannel(chat.type);

    int scrollItemIndex = -1;
    TGMessage scrollItem = null;

    final boolean needMeasureSpeed = Log.isEnabled(Log.TAG_MESSAGES_LOADER) && Log.checkLogLevel(Log.LEVEL_INFO);

    final MessageId pageFrom = lastFromMessageId, pageTarget = scrollMessageId; // another request clears them meanwhile
    final TGMessage bottomMessage = manager.getAdapter().getBottomMessage();
    final MessageId newestShown = getStartBottom(), oldestShown = getStartTop();
    // The newest row may have been sent since the page was asked for: what is between is new all the same.
    final long startBottom = newestShown == null ? 0 : this.loadingMode == MODE_MORE_BOTTOM && pageFrom != null ?
      Math.min(newestShown.getMessageId(), pageFrom.getMessageId()) : newestShown.getMessageId();
    final TGMessage topMessage = manager.getAdapter().getTopMessage();
    final long startTop = oldestShown != null ? oldestShown.getMessageId() : 0;

    long adminUserId = 0;
    TdApi.ChatAdministrator administrator = null;

    int minIndex = 0;
    int maxIndex = messages.length - 1;

    boolean reachedChatHistoryEnd = false;
    if (specialMode == SPECIAL_MODE_NONE && messageThread == null && searchFilter == null &&
        chat != null && chat.lastMessage != null) {
      long lastMessageId = chat.lastMessage.id;
      for (TdApi.Message message : messages) {
        if (message != null && message.chatId == chat.id && message.id == lastMessageId) {
          reachedChatHistoryEnd = true;
          break;
        }
      }
    }

    int filteredMessageCount = 0;
    TdApi.Message oldestRawMessage = null;
    TdApi.Message newestRawMessage = null;
    boolean[] hiddenMessages = new boolean[messages.length];
    for (int i = 0; i < messages.length; i++) {
      TdApi.Message rawMessage = messages[i];
      if (rawMessage == null) continue;
      if (oldestRawMessage == null || rawMessage.id < oldestRawMessage.id) {
        oldestRawMessage = rawMessage;
      }
      if (newestRawMessage == null || rawMessage.id > newestRawMessage.id) {
        newestRawMessage = rawMessage;
      }
      // Loading goes on from a deleted one as from a hidden one: without it the page may look like the end.
      hiddenMessages[i] = deletedMessageIds.contains(rawMessage.id) || MoexMessageFilter.shouldHideInChat(tdlib, rawMessage, isChannel);
      if (hiddenMessages[i]) filteredMessageCount++;
    }
    if (preview == null && filteredMessageCount > 0) {
      synchronized (lock) {
        if (contextId != currentContextId) return;
        for (int i = 0; i < messages.length; i++) {
          if (!hiddenMessages[i] || deletedMessageIds.contains(messages[i].id)) continue;
          noteFilteredMessage(messages[i]);
          noteHiddenMention(messages[i]);
        }
      }
    }

    final List<TdApi.Message> combineWithMessages = new ArrayList<>();

    if (needMeasureSpeed) {
      startMeasureStep();
    }
    if (messages.length > 0) {
      switch (loadingMode) {
        case MODE_MORE_BOTTOM: {
          while (maxIndex >= 0) {
            if (messages[maxIndex].id > startBottom) {
              if (hiddenMessages[maxIndex] || bottomMessage != null && bottomMessage.isDescendantOrSelf(messages[maxIndex].id)) {
                maxIndex--;
                continue;
              }
              if (bottomMessage == null || !bottomMessage.wouldCombineWith(messages[maxIndex]))
                break;
              combineWithMessages.add(messages[maxIndex]);
            }
            maxIndex--;
          }
          break;
        }
        case MODE_MORE_TOP: {
          while (minIndex < messages.length) {
            if (messages[minIndex].id < startTop) {
              if (hiddenMessages[minIndex]) {
                minIndex++;
                continue;
              }
              if (topMessage == null || !topMessage.wouldCombineWith(messages[minIndex]))
                break;
              combineWithMessages.add(messages[minIndex]);
            }
            minIndex++;
          }
          break;
        }
      }
    }
    if (needMeasureSpeed) {
      endMeasureStep(null, 0, 0);
    }

    if (!combineWithMessages.isEmpty()) {
      final boolean bottom = loadingMode == MODE_MORE_BOTTOM;
      UI.post(() -> { // whatever was asked for meanwhile: the row may stay, and this page isn't read again
        for (TdApi.Message message : combineWithMessages) {
          if (manager.getAdapter().indexOfMessageContainer(message.id) != -1) continue; // sent meanwhile, so its row has it
          if (bottom) {
            bottomMessage.combineWith(message, true);
          } else {
            topMessage.combineWith(message, false);
          }
        }
      });
    }

    boolean unreadFound = !needFindUnread;
    TGMessage unreadBadged = null;
    final boolean isInitial = loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL;
    final Settings.MessageState[] keptStates = isInitial ? manager.findKeptStates() : null;

    for (int j = maxIndex; j >= minIndex; j--) {
      if (preview != null && (contextId != currentContextId || historyPublished)) {
        // The page came first, or the chat was left. Both are final for this snapshot, so its other rows would be built for nothing.
        UI.post(() -> {
          for (TGMessage item : items) item.onDestroy();
        });
        return;
      }
      if (hiddenMessages[j]) {
        continue;
      }
      if (needMeasureSpeed) {
        startMeasureStep();
      }
      boolean containsScrollingMessage = false;
      try {
        if (chatAdmins != null) {
          if (adminUserId != Td.getSenderUserId(messages[j])) {
            adminUserId = Td.getSenderUserId(messages[j]);
            administrator = chatAdmins.get(adminUserId);
          }
        }
        cur = TGMessage.valueOf(manager, messages[j], chat, messageThread, administrator);
        if (cur != null) {
          if (!containsScrollingMessage && pageTarget != null && pageTarget.compareTo(messages[j].chatId, messages[j].id)) {
            containsScrollingMessage = true;
          }
          if (j > minIndex) {
            while (j > minIndex) {
              if (hiddenMessages[j - 1]) {
                j--;
                continue;
              }
              if (!cur.combineWith(messages[j - 1], true)) {
                break;
              }
              if (!containsScrollingMessage && pageTarget != null && pageTarget.compareTo(messages[j - 1].chatId, messages[j - 1].id)) {
                containsScrollingMessage = true;
              }
              j--;
            }
          }
        }
      } catch (Throwable t) {
        Log.critical("Couldn't parse message", t);
        if (needMeasureSpeed) {
          endMeasureStep(null, 0, -1);
        }
        continue;
      }

      if (!isChannel) {
        if (cur.isOutgoing()) {
          if (!isStub) {
            cur.setUnread(lastReadOutboxMessageId);
          }
        } else if (!isStub) {
          cur.setUnread(lastReadInboxMessageId);
        }
      }

      if (hasUnreadMessages) {
        if (hasResolvedUnreadTarget && !stopUnreadPrefetch) {
          if (containsScrollingMessage && !cur.isOutgoing()) {
            unreadFound = true;
            cur.setShowUnreadBadge(true);
            unreadBadged = cur;
          }
        } else if (lookForInbox) {
          if (!cur.isOutgoing()) {
            lookForInbox = false;
            cur.setShowUnreadBadge(true);
            unreadBadged = cur;
          }
        } else if (!unreadFound) {
          // The last read message itself may be hidden or deleted: the first one after it is unread all the same.
          if (top != null && (top.getBiggestId() >= lastReadInboxMessageId || cur.getSmallestId() > lastReadInboxMessageId) ||
              ((messageThread != null || topicId instanceof TdApi.MessageTopicForum) && cur.getBiggestId() > lastReadInboxMessageId)) { // XGram: a topic page can start right after the read position, like a thread
            unreadFound = true;
            if (cur.isOutgoing()) {
              lookForInbox = true;
            } else {
              cur.setShowUnreadBadge(true);
              unreadBadged = cur;
            }
          }
        }
      }

      if (id == 0l) {
        id = cur.getChatId();
      }

      cur.mergeWith(top, j == minIndex);
      // States kept with the chat, e.g. an expanded quote, come before the first layout
      final Settings.MessageState keptState =
        isInitial ? manager.findKeptState(cur, keptStates) : null;
      if (keptState != null && keptState.blocks != null) {
        cur.restoreSwitchedBlocks(keptState.blocks);
      }
      cur.prepareLayout();

      items.add(0, cur);

      if (containsScrollingMessage) {
        scrollItemIndex = items.size();
        scrollItem = cur;
      }

      top = cur;

      if (needMeasureSpeed) {
        endMeasureStep(cur, cur.getId(), cur.getMessageCount());
      }
    }

    if (needMeasureSpeed) {
      completeMeasure();
    }

    if (unreadFound && lookForInbox) {
      unreadFound = false;
    }


    if (scrollItemIndex == -1 && pageTarget != null && (scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_NORMAL || scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_NORMAL_NEXT) && specialMode == SPECIAL_MODE_SEARCH) {
      TGMessage highlightItem = null;
      long minDistance = -1;
      for (TGMessage item : items) {
        long distance = (item.getId() - pageTarget.getMessageId());
        if (distance >= 0 && (minDistance == -1 || distance < minDistance)) {
          minDistance = distance;
          highlightItem = item;
        }
      }
      if (highlightItem != null) {
        int i = items.indexOf(highlightItem);
        if (i != -1) {
          synchronized (lock) {
            if (contextId == currentContextId) scrollMessageId = highlightItem.toMessageId();
          }
          scrollItemIndex = items.size() - 1 - i;
          scrollItem = highlightItem;
        }
      }
    }

    if (scrollItemIndex == -1 && (scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_NORMAL || scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_NORMAL_NEXT) && unreadBadged != null) {
      scrollItem = unreadBadged;
      int i = items.indexOf(unreadBadged);
      if (i == -1)
        throw new AssertionError();
      scrollItemIndex = items.size() - i;
    }

    int totalCount = items.size();

    if (scrollItemIndex != -1) {
      scrollItemIndex = items.size() - scrollItemIndex;
      if (scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_NORMAL_NEXT && scrollItemIndex > 0) {
        scrollItemIndex--;
        scrollItem = items.get(scrollItemIndex);
      }
      switch (scrollHighlightMode) {
        case MessagesManager.HIGHLIGHT_MODE_NONE: {
          break;
        }
        case MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE: {
          if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
            Log.i(Log.TAG_MESSAGES_LOADER, "Restoring scroll position for message: %s", scrollMessageId);
          }
          break;
        }
        case MessagesManager.HIGHLIGHT_MODE_NORMAL:
        case MessagesManager.HIGHLIGHT_MODE_NORMAL_NEXT: {
          scrollItem.highlight(false);
          break;
        }
        case MessagesManager.HIGHLIGHT_MODE_UNREAD:
        case MessagesManager.HIGHLIGHT_MODE_UNREAD_NEXT: {
          if (!hasResolvedUnreadTarget && scrollItemIndex > 0) {
            scrollItemIndex--;
          }
          scrollItem = items.get(scrollItemIndex);
          break;
        }
      }
    }

    if (preview != null) {
      UI.post(() -> {
        if (contextId != currentContextId || historyPublished || !MessageHistoryPreview.isValid(tdlib, preview) ||
            !MoexShadowUnreadManager.areHiddenUsersReady(tdlib) ||
            MoexShadowUnreadManager.hiddenUsersRevision(tdlib) != filterRevision ||
            manager.getAdapter().getMessageCount() != 0 || items.isEmpty()) {
          for (TGMessage item : items) item.onDestroy();
          return;
        }
        historyPreviewShown = true;
        historyPreviewFailures = 0;
        listFilterRevision = preview.filterRevision == MessageHistoryPreview.UNFILTERED ? pageFilterRevision : preview.filterRevision;
        manager.displayHistoryPreview(items, preview.anchorId, preview.offset);
        if (changesSincePage() != changes) applyChangesToRows();
        manager.controller().setHistoryLoading(true, true);
      });
      return;
    }

    boolean filteredOnlyPage = totalCount == 0 && filteredMessageCount > 0;
    boolean continueTowardBottom = loadingMode == MODE_MORE_BOTTOM;
    TdApi.Message continuationRawMessage = continueTowardBottom ?
      newestRawMessage : oldestRawMessage;
    long previousRawCursor = pageFrom != null ? pageFrom.getMessageId() : 0;
    boolean rawCursorAdvanced = continuationRawMessage != null &&
      canContinueFilteredHistory(loadingMode, lastOffset, previousRawCursor, continuationRawMessage.id);
    boolean reachedRequestedRawEdge = continueTowardBottom && reachedChatHistoryEnd;
    boolean continuationSupported = loadingSupportsFilteredContinuation &&
      specialMode == SPECIAL_MODE_NONE && searchFilter == null;
    boolean canContinueFilteredPage = continuationSupported && !loadingLocal &&
      !unreadNavigationResult && filteredOnlyPage && rawCursorAdvanced && !reachedRequestedRawEdge;

    if (canContinueFilteredPage) {
      final long continuationContextId = currentContextId;
      final MessageId continuationMessageId = new MessageId(
        continuationRawMessage.chatId, continuationRawMessage.id);
      final int continuationOffset = continueTowardBottom ? FILTERED_PAGE_BOTTOM_OFFSET : 0;
      final int continuationMode = loadingMode;
      final boolean continuationAllowMoreTop = loadingAllowMoreTop;
      final boolean continuationAllowMoreBottom = loadingAllowMoreBottom;
      final boolean isInitialPage = continuationMode != MODE_MORE_TOP && continuationMode != MODE_MORE_BOTTOM;
      final HiddenStretch stretch;
      final long continuationDelay;
      synchronized (lock) {
        if (contextId != continuationContextId) return;
        stretch = hiddenStretch(continuationMode);
        stretch.pages++;
        if (isInitialPage && previousRawCursor == 0 && newestRawMessage != null) stretch.newestId = newestRawMessage.id;
        continuationDelay = filteredPageContinuationDelay(stretch.pages);
        Log.i(Log.TAG_MESSAGES_LOADER,
          "Skipping fully filtered history page %d, mode:%d previous:%d next:%s delay:%dms",
          stretch.pages, continuationMode, previousRawCursor,
          continuationMessageId, continuationDelay);
        if (!isInitialPage) {
          stretch.cursor = continuationMessageId;
          isLoading = false; // the other direction may load meanwhile
          if (stretch.pages >= FILTERED_PAGE_MAX_CONTINUATIONS) {
            stretch.pages = 0;
            stretch.stopped = true;
            stretch.stoppedScrollActions = manager.getUserScrollActionsCount();
            return;
          }
          stretch.pending = true;
        }
      }
      final Runnable continuation = new Runnable() {
        @Override
        public void run () {
          if (contextId != continuationContextId || getChatId() == 0) {
            return;
          }
          if (!manager.isFocused()) {
            stretch.onFocus = this;
            return;
          }
          final boolean fromTop = continuationMode != MODE_MORE_BOTTOM;
          final long wait = isInitialPage ? initialPageWaitMs(continuationMode, fromTop, continuationMessageId) :
            isPageOnServer(fromTop, continuationMessageId) ? historyPreviewWaitMs() : 0;
          if (wait > 0) {
            // The server asked to wait: the page would be refused. A long wait must not keep a closed chat.
            tdlib.ui().postDelayed(this, Math.min(wait, FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS));
            return;
          }
          synchronized (lock) {
            if (isInitialPage) {
              isLoading = false;
            } else if (isLoading) {
              tdlib.ui().postDelayed(this, FILTERED_PAGE_CONTINUATION_DELAY_MS);
              return;
            }
            stretch.pending = false;
          }
          load(continuationMessageId, continuationOffset, FILTERED_PAGE_CHUNK_SIZE,
            continuationMode, false, continuationAllowMoreTop, continuationAllowMoreBottom);
        }
      };
      if (isInitialPage) {
        UI.post(() -> {
          if (contextId == continuationContextId) manager.onNetworkRequestSent(); // the next page waits for the chat to be in place
        });
      }
      tdlib.ui().postDelayed(continuation, continuationDelay);
      return;
    }

    boolean filteredPageCannotAdvance = filteredOnlyPage && !loadingLocal &&
      (!continuationSupported || reachedRequestedRawEdge || !rawCursorAdvanced);
    // Messages that joined the album at the edge of the list are new ones, too.
    boolean rawPageCannotProduceNewItems = messages.length == 0 ||
      totalCount == 0 && filteredMessageCount == 0 && combineWithMessages.isEmpty();
    // Everything up to the saved position is hidden: what comes after it isn't known, so the chat opens at its end.
    final boolean onlyHiddenBefore = (loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL) &&
      continuationSupported && !loadingLocal && !unreadNavigationResult && totalCount == 0 &&
      (filteredMessageCount > 0 || hiddenInitial.pages > 0) &&
      pageTarget != null && !pageTarget.isHistoryEnd();
    final boolean couldLoadTop, couldLoadBottom, pageCanLoadBottom;
    synchronized (lock) {
      if (contextId != currentContextId) return; // another request meanwhile: this is its state now
      if (!filteredOnlyPage || filteredPageCannotAdvance) {
        HiddenStretch stretch = hiddenStretch(loadingMode);
        stretch.pages = 0;
        if (loadingMode != MODE_MORE_BOTTOM) stretch.cursor = null; // the rows were read until there, as long as this page isn't one
      }

      couldLoadTop = canLoadTop;
      couldLoadBottom = canLoadBottom;
      listCanLoadTop = canLoadTop;
      listCanLoadBottom = canLoadBottom;
      isPageWaiting = true;

      switch (loadingMode) {
        case MODE_INITIAL:
        case MODE_REPEAT_INITIAL: {
          TGMessage suitableMessage = null;

          if (!items.isEmpty()) {
            for (TGMessage message : items) {
              if (!message.isSponsoredMessage()) {
                suitableMessage = message;
                break;
              }
            }
          }

          final boolean canLoadMore = loadingLocal || (totalCount != 0 && getChatId() != 0);
          canLoadTop = specialMode != SPECIAL_MODE_SCHEDULED && (scrollMessageId == null || !scrollMessageId.isHistoryStart()) && canLoadMore && !isLoadingFromThreadStart(scrollMessageId);
          canLoadBottom = specialMode != SPECIAL_MODE_SCHEDULED && (scrollMessageId == null || !scrollMessageId.isHistoryEnd()) && canLoadMore && suitableMessage != null && !isEndReached(new MessageId(suitableMessage.getChatId(), suitableMessage.getId()));

          if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
            Log.i(Log.TAG_MESSAGES_LOADER, "Received initial chunk, startTop:%s startBottom:%s canLoadTop:%b canLoadBottom:%b", getStartTop(), getStartBottom(), canLoadTop, canLoadBottom);
          }
          break;
        }
        case MODE_MORE_BOTTOM: {
          if ((rawPageCannotProduceNewItems || filteredPageCannotAdvance) && !loadingLocal) {
            hiddenBelow.cursor = null;
            canLoadBottom = isPageWaiting = false;
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Bottom end reached.");
            }
            UI.post(() -> {
              if (contextId != currentContextId) return;
              synchronized (lock) {
                isLoading = false;
              }
              manager.onBottomEndLoaded();
              manager.onBottomEndChecked();
              manager.viewFilteredEnd();
            });
            return;
          }

          if (messages.length > 0) {
            long lastMessageId = messageThread != null ? messageThread.getLastMessageId() : chat.lastMessage != null ? chat.lastMessage.id : 0;
            if (lastMessageId != 0 && lastMessageId == messages[0].id) {
              UI.post(manager::onBottomEndChecked);
            }
          }

          if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
            Log.i(Log.TAG_MESSAGES_LOADER, "Received more bottom messages, new startBottom:%s canLoadTop:%b canLoadBottom:%b", getStartBottom(), canLoadTop, canLoadBottom);
          }
          break;
        }
        case MODE_MORE_TOP: {
          if ((rawPageCannotProduceNewItems || filteredPageCannotAdvance) && !loadingLocal) {
            canLoadTop = isPageWaiting = false;
            if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
              Log.i(Log.TAG_MESSAGES_LOADER, "Top end reached.");
            }
            UI.post(() -> {
              if (contextId != currentContextId) return;
              synchronized (lock) {
                isLoading = false;
              }
              manager.onTopEndLoaded();
              if (!canLoadBottom) {
                manager.onBottomEndChecked();
              }
              manager.viewFilteredEnd();
            });
            return;
          }

          if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
            Log.i(Log.TAG_MESSAGES_LOADER, "Received more top messages, new startTop:%s canLoadTop:%b canLoadBottom:%b", getStartTop(), canLoadTop, canLoadBottom);
          }
          break;
        }
      }

      if (reachedChatHistoryEnd) {
        canLoadBottom = false;
      }
      pageCanLoadBottom = canLoadBottom;
    }

    final TdApi.Message[] rawHistory = messages;
    final int scrollPosition = scrollItemIndex == -1 ? 0 : scrollItemIndex;
    final MessageId scrollMessageId;
    if (!hasResolvedUnreadTarget && unreadBadged != null && !isLoadingFromThreadStart(this.scrollMessageId)) {
      scrollMessageId = new MessageId(unreadBadged.getChatId(), unreadBadged.getSmallestId());
    } else {
      scrollMessageId = this.scrollMessageId;
    }
    final int scrollItemIndexFinal = scrollItemIndex;
    final TGMessage scrollItemView = scrollItem;
    boolean unreadFoundFinal = unreadFound;

    UI.post(() -> {
      if (contextId != currentContextId || getChatId() != chatId ||
          (chat != null && (!MoexShadowUnreadManager.areHiddenUsersReady(tdlib) ||
            MoexShadowUnreadManager.hiddenUsersRevision(tdlib) != filterRevision))) {
        return;
      }
      isPageWaiting = false;
      if (cancelRetainedHistoryOnScroll()) {
        for (TGMessage item : items) item.onDestroy();
        return;
      }
      if (onlyHiddenBefore) {
        if (manager.getAdapter().getMessageCount() == 0) {
          loadFromStart(new MessageId(chatId, 0));
          return;
        }
        // There is nothing to show at the target of a jump, so the list stays where it is.
        canLoadTop = couldLoadTop;
        canLoadBottom = couldLoadBottom;
        synchronized (lock) {
          isLoading = false;
        }
        if (historyPreviewShown) {
          showHistoryPreviewEnd(); // The snapshot has only rows after it, and nothing else would replace them.
          return;
        }
        manager.controller().setHistoryLoading(false, false);
        if (this.scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE) {
          filterReloadPending = false; // Nor around the shown rows, for which the page was asked for again.
        } else {
          UI.showToast(R.string.MessageNotFound, Toast.LENGTH_SHORT);
          retryFilterReload();
        }
        return;
      }
      if (unreadNavigationResult && manager.getUserScrollActionsCount() != unreadNavigationScrollActions) {
        cancelUnreadNavigation();
        return;
      }
      // Nobody asked for the page of a filter reload: it must not take the user back to where they were when it was asked for.
      final MessageId firstVisible = filterReloadPending && !historyPreviewShown && !unreadNavigationResult && !items.isEmpty() &&
        loadingMode == MODE_REPEAT_INITIAL && this.scrollHighlightMode == MessagesManager.HIGHLIGHT_MODE_POSITION_RESTORE ?
        manager.findHistoryPreviewAnchor() : null;
      int firstVisibleIndex = -1;
      for (int i = 0; firstVisible != null && firstVisibleIndex == -1 && i < items.size(); i++) {
        if (items.get(i).isDescendantOrSelf(firstVisible.getMessageId())) firstVisibleIndex = i;
      }
      if (firstVisible != null && firstVisibleIndex == -1 && !firstVisible.compareTo(this.scrollMessageId) &&
          manager.getUserScrollActionsCount() != filterReloadScrollActions) {
        for (TGMessage item : items) item.onDestroy();
        canLoadTop = couldLoadTop;
        canLoadBottom = couldLoadBottom;
        synchronized (lock) {
          isLoading = false;
        }
        manager.controller().setHistoryLoading(false, false);
        retryFilterReload(); // around what is visible now
        return;
      }

      setKnownTotalMessageCount(knownTotalMessageCount);
      lastSearchNextOffset = nextSearchOffset;
      lastSearchNextFromMessageId = nextSearchFromMessageId;

      foundUnreadAtLeastOnce = foundUnreadAtLeastOnce || unreadFoundFinal;

      if (missingAlbums != null) {
        for (List<TdApi.Message> missingAlbum : missingAlbums) {
          fetchAlbum(missingAlbum);
        }
      }

      if (loadingLocal) {
        if (items.isEmpty()) {
          manager.onNetworkRequestSent();
          synchronized (lock) {
            isLoading = false;
          }
          if (loadingMode == MODE_MORE_TOP || loadingMode == MODE_MORE_BOTTOM) {
            loadMore(loadingMode == MODE_MORE_TOP, lastLimit, false); // unless the server refused it until later
          } else {
            load(lastFromMessageId, lastOffset, lastLimit, loadingMode, false, loadingAllowMoreTop, loadingAllowMoreBottom);
          }
          return;
        }
      }

      final int chunkSize = scrollItemIndexFinal == -1 ? CHUNK_SIZE_SMALL : CHUNK_SIZE_SEARCH;
      boolean willTryAgain = (loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL) && items.size() < chunkSize && items.size() > 0;
      historyPublished = true;
      endLocalTopicPreview(); // The history is in: a scan still reading isn't needed.
      final boolean sameFilter = listFilterRevision == pageFilterRevision;
      if (loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL) {
        filterReloadPending = false;
        listFilterRevision = pageFilterRevision;
      }
      initialLoadFailures = 0;
      retainingHistory = false;
      // Asked about the rows shown meanwhile, canLoadBottom() may have taken their end for the end of this page.
      if (loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL) canLoadBottom |= pageCanLoadBottom;
      if (loadingMode != MODE_MORE_TOP) {
        synchronized (lock) {
          hiddenBelow.cursor = null; // that was for the rows before
        }
        // What came after the page was read isn't in it, but loaded now. At the end, which the arrow asks for, that may
        // also be the rows it replaces, unless they stay with a snapshot; hidden messages there take several pages. The
        // same goes for an own message whose row was before this page, but which was sent after others.
        final boolean isArrow = loadingMode == MODE_REPEAT_INITIAL && !items.isEmpty() && this.scrollMessageId != null && this.scrollMessageId.isHistoryEnd();
        final MessageId shownBottom = loadingMode == MODE_MORE_BOTTOM || isArrow && !historyPreviewShown ? getStartBottom() : null;
        final long newestSeen = Math.max(missedMessageId, shownBottom != null ? shownBottom.getMessageId() : 0);
        final long newestSkipped = loadingMode != MODE_MORE_BOTTOM ? hiddenInitial.newestId : 0;
        final MessageId newestRead = new MessageId(chatId, newestSkipped != 0 ? newestSkipped : newestRawId);
        if (newestRead.getMessageId() != 0 && (isArrow && newestSkipped != 0 ? !isEndReached(newestRead) : newestSeen > newestRead.getMessageId())) {
          synchronized (lock) {
            hiddenBelow.cursor = newestRead;
          }
          canLoadBottom = true;
        }
      }
      boolean replacingPreview = historyPreviewShown;
      boolean previewToEnd = replacingPreview && historyPreviewToEnd;
      historyPreviewShown = false;
      historyPreviewToEnd = false;
      if (replacingPreview && unreadNavigationResult) {
        // The preview is not the unread target. Finish the original navigation with the
        // resolved fresh page, using replacement semantics so rows are never duplicated.
        manager.replaceUnreadHistoryPreview(items, scrollPosition, scrollItemView, scrollMessageId,
          scrollHighlightMode, willTryAgain && loadingLocal, canLoadTop);
      } else if (replacingPreview) {
        manager.replaceHistoryPreview(items, rawHistory, willTryAgain && loadingLocal, canLoadTop, previewToEnd, sameFilter, !canLoadBottom);
        final MessageId newestRow = getStartBottom(); // rows of the snapshot that stay may be newer than the page
        synchronized (lock) {
          if (hiddenBelow.cursor != null && newestRow != null && newestRow.getMessageId() > hiddenBelow.cursor.getMessageId()) hiddenBelow.cursor = newestRow;
        }
      } else if (firstVisibleIndex != -1) {
        manager.displayMessagesInPlace(items, firstVisibleIndex, firstVisible, willTryAgain && loadingLocal, canLoadTop);
      } else {
        manager.displayMessages(items, loadingMode, scrollPosition, scrollItemView, scrollMessageId, scrollHighlightMode, willTryAgain && loadingLocal, canLoadTop);
      }
      if (changesSincePage() != changes) applyChangesToRows();
      if (contextId != currentContextId) return; // the last row was deleted, so the chat is loaded again
      manager.controller().setHistoryLoading(false, false);
      if (unreadNavigationResult) {
        synchronized (lock) {
          unreadNavigationPending = resolvedUnreadTarget = false;
          unreadAnchorMessages.clear();
        }
      }

      synchronized (lock) {
        isLoading = false;
      }

      boolean ignoreEndCheck = false;

      if (!stopUnreadPrefetch && (loadingMode == MODE_INITIAL || loadingMode == MODE_REPEAT_INITIAL)) {
        int count = items.size();
        if (count > 0 && count < chunkSize) {
          if (Log.isEnabled(Log.TAG_MESSAGES_LOADER)) {
            Log.i(Log.TAG_MESSAGES_LOADER, "Loading more messages, because we received too few messages");
          }
          ignoreEndCheck = true;
          loadMore(true, chunkSize - count, willTryAgain && loadingLocal);
        }
      }

      if (canLoadTop != couldLoadTop && !canLoadTop) {
        manager.onTopEndLoaded();
      }
      if (canLoadBottom != couldLoadBottom && !canLoadBottom) {
        manager.onBottomEndLoaded();
      }
      if (!canLoadBottom && !ignoreEndCheck) {
        manager.onBottomEndChecked();
      }
      if (!stopUnreadPrefetch) manager.ensureContentHeight();
      manager.viewFilteredEnd(); // without rows no layout or scroll follows that would do it
    });
  }

  static boolean canContinueFilteredHistory (int mode, int offset, long previousId, long nextId) {
    if (nextId == 0) return false;
    if (mode == MODE_MORE_BOTTOM) {
      return previousId != 0 && nextId > previousId;
    }
    // A centered history request may return only its cached anchor (or newer
    // messages). If all are hidden, switch to the older window once. Subsequent
    // offset=0 pages must move strictly backwards, so repeated cursors still stop.
    return previousId == 0 || nextId < previousId ||
      offset < 0 && (mode == MODE_INITIAL || mode == MODE_REPEAT_INITIAL);
  }

  private void fetchAlbum (List<TdApi.Message> album) {
    tdlib.getAlbum(album, true, null, localAlbum -> {
      if (localAlbum.messages.size() != album.size()) {
        tdlib.ui().post(() ->
          manager.updateAlbum(album, localAlbum)
        );
        // TODO update album
      }
      if (localAlbum.mayHaveMoreItems()) {
        tdlib.getAlbum(localAlbum.messages, false, localAlbum, remoteAlbum -> {
          if (remoteAlbum.messages.size() != localAlbum.messages.size()) {
            // TODO update album

          }
        });
      }
    });
  }

  public boolean isSecretChat () {
    return chat != null && chat.type.getConstructor() == TdApi.ChatTypeSecret.CONSTRUCTOR;
  }

  public int getKnownTotalMessageCount () {
    return knownTotalMessageCount;
  }

  private void setKnownTotalMessageCount (int knownTotalMessageCount) {
    if (this.knownTotalMessageCount != knownTotalMessageCount) {
      this.knownTotalMessageCount = knownTotalMessageCount;
      manager.controller().onKnownMessageCountChanged(getChatId(), knownTotalMessageCount);
    }
  }

  public boolean isChannel () {
    return tdlib.isChannelChat(chat);
  }

  @Override
  public void onResult (TdApi.Object object) {
    if (object.getConstructor() != TdApi.Ok.CONSTRUCTOR) {
      UI.showToast("Weird viewMessage response: " + object.toString(), Toast.LENGTH_LONG);
    }
  }

  public boolean canLoadTop () {
    final boolean hasMore = canLoadTop; // before isPageWaiting, which is set first
    return retainingHistory ? retainedCanLoadTop : isPageWaiting ? listCanLoadTop : hasMore;
  }

  @Nullable
  private MessageId getStartBottom () {
    return findEdge(false);
  }

  @Nullable
  private MessageId getStartTop () {
    return findEdge(true);
  }

  /**
   * The oldest or newest message of the rows. It isn't always in the row at that end: a message keeps its row once it is
   * sent, but is then newer than those that came meanwhile.
   */
  @Nullable
  private MessageId findEdge (boolean oldest) {
    long chatId = 0, id = 0;
    try {
      final TGMessage edge = oldest ? manager.getAdapter().getTopActiveMessage() : manager.getAdapter().getBottomActiveMessage();
      if (edge == null) return null;
      id = oldest ? edge.getSmallestId() : edge.getBiggestId();
      chatId = edge.getChatId();
      for (int i = manager.getAdapter().getMessageCount() - 1; i >= 0; i--) {
        TGMessage row = manager.getAdapter().getMessage(i);
        if (row == null || row.isSponsoredMessage() || row.getChatId() != chatId) continue;
        id = oldest ? Math.min(id, row.getSmallestId()) : Math.max(id, row.getBiggestId());
      }
    } catch (IndexOutOfBoundsException | NullPointerException ignored) {
      // Rows were removed meanwhile: a page is processed in the background, see MessagesAdapter.getTopMessage.
    }
    return chatId != 0 ? new MessageId(chatId, id) : null;
  }

  private boolean isLoadingFromThreadStart (MessageId messageId) {
    if (messageId != null && messageThread != null) {
      return messageId.isHistoryStart() ||
        messageThread.getOldestMessageId() <= messageId.getMessageId() &&
        messageThread.getNewestMessageId() >= messageId.getMessageId();
    }
    return false;
  }

  private boolean isEndReached () {
    return isEndReached(getStartBottom());
  }

  private boolean isEndReached (MessageId messageId) {
    if (specialMode == SPECIAL_MODE_RESTRICTED)
      return true;
    if (messageId != null) {
      if (specialMode == SPECIAL_MODE_SCHEDULED)
        return true;
      if (getChatId() == messageId.getChatId()) {
        if (messageThread != null) {
          if (messageId.getMessageId() >= messageThread.getLastMessageId()) {
            return true;
          }
        } else if (chat != null) {
          if (chat.lastMessage != null && messageId.getMessageId() >= chat.lastMessage.id) {
            return true;
          }
        }
        if (searchFilter != null && Td.isPinnedFilter(searchFilter) && manager.maxPinnedMessageId() != 0 && messageId.getMessageId() >= manager.maxPinnedMessageId()) {
          return true;
        }
      }
    }
    return false;
  }

  public void setCanLoadBottom () {
    canLoadBottom = true;
  }

  public boolean canLoadBottom () {
    final boolean hasMore = canLoadBottom; // before isPageWaiting, which is set first
    if (retainingHistory) return retainedCanLoadBottom;
    if (isPageWaiting) return listCanLoadBottom;
    if (hasMore) {
      final MessageId readUntil = hiddenBelow.cursor; // what is after it wasn't read yet, whatever the newest row is
      if (readUntil != null ? isEndReached(readUntil) : isEndReached()) {
        canLoadBottom = false;
        manager.onBottomEndLoaded();
        return false;
      }
      return true;
    }
    return false;
  }
}

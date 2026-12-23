/*
 * This file is a part of XGram, a fork of Telegram X
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 */
package moe.kirao.mgx.topics;

import androidx.annotation.Nullable;
import androidx.annotation.UiThread;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.telegram.ChatListener;
import org.thunderdog.challegram.telegram.MessageListener;
import org.thunderdog.challegram.telegram.NotificationSettingsListener;
import org.thunderdog.challegram.telegram.Tdlib;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;

import me.vkryl.core.collection.IntList;
import me.vkryl.core.collection.IntSet;
import me.vkryl.core.lambda.Destroyable;
import me.vkryl.core.reference.ReferenceList;

/**
 * Live, sorted and paged list of topics of one forum chat.
 *
 * TDLib reports pin, read and notification changes through {@code updateForumTopic}, but not changes to
 * {@code order}, {@code last_message} or {@code unread_count}. Topics affected by new, sent or deleted
 * messages are therefore refreshed with {@code getForumTopic}, batched to one request per topic per
 * {@link #REFRESH_DELAY_MS}. A new message itself shows at once, from its update.
 */
public final class ForumTopicList implements ChatListener, MessageListener, NotificationSettingsListener, Destroyable {
  public interface Listener {
    default void onTopicsLoaded (ForumTopicList list) { }
    /** The first page failed or has to wait: it comes later, by itself. */
    default void onFirstPageDelayed (ForumTopicList list) { }
    default void onTopicInserted (ForumTopicList list, int index) { }
    default void onTopicRemoved (ForumTopicList list, int index) { }
    default void onTopicMoved (ForumTopicList list, int fromIndex, int toIndex) { }
    default void onTopicChanged (ForumTopicList list, int index) { }
    /** A page that failed or had to wait may be asked again: load it if the end of the list is on screen. */
    default void onLoadMoreAvailable (ForumTopicList list) { }
    /** The forum, or all groups, were muted or unmuted: topics that follow them look different. */
    default void onDefaultMuteChanged (ForumTopicList list) { }
  }

  private static final int FIRST_PAGE_SIZE = 20;
  private static final int NEXT_PAGE_SIZE = 100;
  private static final long REFRESH_DELAY_MS = 300;
  /** A new message shows at once from the update; only what the update lacks is fetched, once for several messages. */
  private static final long MESSAGE_REFRESH_DELAY_MS = 3000;
  /** Reading moves the read position several times a second. In "All", the topics are fetched once it rests. */
  private static final long READ_REFRESH_DELAY_MS = 2000, READ_REFRESH_MAX_WAIT_MS = 6000;
  private static final long NEXT_PAGE_GAP_MS = 500;
  /** More pending topics than this are refreshed with one page request. */
  private static final int BATCH_THRESHOLD = 5;
  /** At most this many single-topic requests after a page request. */
  private static final int MAX_SINGLE_FETCHES = 10;

  /** The first page is fetched again at most this often (uptime ms) to follow pin and order changes made elsewhere. */
  private static final long RESYNC_INTERVAL_MS = 30_000;
  /** As above for a list that was off the screen and missed the updates meanwhile. */
  private static final long RESTORED_RESYNC_INTERVAL_MS = 5_000;
  /** After a page of a refresh failed. */
  private static final long FAILED_REFRESH_DELAY_MS = 5_000, MAX_RESYNC_RETRY_DELAY_MS = 60_000, MAX_NEXT_PAGE_RETRY_DELAY_MS = 60_000;
  private static final int MAX_FAILED_REFRESH_PAGES = 3;

  /**
   * Pinned topics in their server order (ids). TDLib's {@code order} only follows the last message and the draft,
   * never pinning, so this list is what keeps pinned topics on top and in the order the user chose.
   */
  private final IntList pinnedOrder = new IntList(8);

  private final Comparator<TdApi.ForumTopic> comparator = (a, b) -> {
    // Hidden General goes first, like the official app's pull-down row.
    boolean aHidden = a.info.isHidden, bHidden = b.info.isHidden;
    if (aHidden != bHidden) {
      return aHidden ? -1 : 1;
    }
    if (a.isPinned != b.isPinned) {
      return a.isPinned ? -1 : 1;
    }
    if (a.isPinned) {
      int aIndex = pinnedIndex(a.info.forumTopicId), bIndex = pinnedIndex(b.info.forumTopicId);
      if (aIndex != bIndex) {
        return Integer.compare(aIndex, bIndex);
      }
    }
    if (a.order != b.order) {
      return Long.compare(b.order, a.order);
    }
    return Integer.compare(b.info.forumTopicId, a.info.forumTopicId);
  };

  /** Position of a pinned topic in {@link #pinnedOrder}; topics the order doesn't know go after the known ones. */
  private int pinnedIndex (int forumTopicId) {
    int index = pinnedOrder.indexOf(forumTopicId);
    return index == -1 ? Integer.MAX_VALUE : index;
  }

  // Visible controllers share a list. The last observer releases it and its subscriptions.
  private static final int CACHE_SIZE = 8;
  private static final LinkedHashMap<String, ForumTopicList> cache = new LinkedHashMap<>(16, .75f, true);

  /** Returns the cached topic list of the chat, or a new one. Call {@link #loadMore()} if it isn't loaded. */
  @UiThread
  public static ForumTopicList obtain (Tdlib tdlib, long chatId) {
    String key = tdlib.id() + "_" + chatId;
    ForumTopicList list = cache.get(key);
    if (list == null || list.isDestroyed) {
      list = new ForumTopicList(tdlib, chatId);
      cache.put(key, list);
      trimCache();
    } else if (list.loadFailed) {
      // Reset in place: screens still bound to this instance keep a list that loads and updates again. Replacing it
      // would leave them a dead, empty one, as they don't obtain the list again for the same chat.
      list.resetAfterFailure();
      list.notifyReloaded();
    }
    return list;
  }

  /** Restore only display data from a covered controller; requests and listeners never survive release. */
  @UiThread
  public void restoreFrom (ForumTopicList previous) {
    if (previous == null || previous == this || previous.tdlib != tdlib || previous.chatId != chatId ||
        !previous.isLoaded || previous.loadFailed || isLoaded || isLoading || isDestroyed) return;
    // The memory followed what happened while the list was covered: a last message was deleted, one being sent failed.
    final ForumTopicMemory.Page known = ForumUnreadBadges.coveredTopics(tdlib, chatId);
    final List<TdApi.ForumTopic> rows = new ArrayList<>(previous.topics.size());
    for (TdApi.ForumTopic topic : previous.topics) {
      final int forumTopicId = topic.info.forumTopicId;
      TdApi.ForumTopic latest = known != null ? known.find(forumTopicId) : null;
      if (previous.awaited.contains(forumTopicId) || previous.overdue.contains(forumTopicId)) {
        overdue.add(forumTopicId);
      }
      if (latest != null) {
        if (latest.lastMessage == null && topic.lastMessage != null) {
          overdue.add(forumTopicId);
        }
        XgramTopicReadOutbox.set(tdlib, chatId, latest);
        rows.add(XgramForums.normalizeUnread(tdlib, latest));
      } else {
        if (isBeingSent(topic.lastMessage)) {
          topic.lastMessage = null; // or not any more: nothing would tell
          overdue.add(forumTopicId);
        }
        rows.add(topic);
      }
    }
    addRestored(rows);
    nextOffsetDate = previous.nextOffsetDate;
    nextOffsetMessageId = previous.nextOffsetMessageId;
    nextOffsetForumTopicId = previous.nextOffsetForumTopicId;
    endReached = previous.endReached;
    isLoaded = true;
    generalChecked = previous.generalChecked;
    if (indexOf(XgramForums.GENERAL_TOPIC_ID) == -1 &&
        (previous.awaited.contains(XgramForums.GENERAL_TOPIC_ID) || previous.overdue.contains(XgramForums.GENERAL_TOPIC_ID))) {
      overdue.add(XgramForums.GENERAL_TOPIC_ID); // the hidden one goes first, whatever its page: see checkGeneral
    }
    replacePinnedOrder(known != null ? known.pinnedTopicIds() : previous.pinnedTopicIds());
    Collections.sort(topics, comparator);
    localReorderVersion = previous.localReorderVersion;
    if (!previous.hadUnfinishedRefresh) {
      lastResyncAt = previous.lastResyncAt;
      lastReturnRefreshAt = previous.lastReturnRefreshAt;
    } // else what it was still fetching is asked for again right away
    missedUpdates = true;
    loadRetryAfter = previous.loadRetryAfter;
    final long retryIn = loadRetryAfter - android.os.SystemClock.uptimeMillis();
    if (retryIn > 0 && !endReached) scheduleLoadRetry(retryIn); // the one of the covered list went with it
    nextPageFailures = previous.nextPageFailures;
    pagesNotBefore = previous.pagesNotBefore;
    abandonedRefreshes = previous.abandonedRefreshes;
    isRemembered = previous.isRemembered;
    notifyReloaded();
  }

  /** Topics to be fetched, until they are. */
  private final java.util.Set<Integer> awaited = new java.util.HashSet<>();
  /**
   * Those that weren't: the list was covered before, or the server failed. The next return asks for them, also for the
   * ones below the first page.
   */
  private final java.util.Set<Integer> overdue = new java.util.HashSet<>();

  /**
   * Without topics deleted meanwhile. A list whose first page failed may have rows already, from messages since: they
   * are as the server sent them.
   */
  private void addRestored (List<TdApi.ForumTopic> rows) {
    final boolean hadRows = !topics.isEmpty();
    for (TdApi.ForumTopic topic : rows) {
      final int forumTopicId = topic.info.forumTopicId;
      if (!ForumUnreadBadges.isTopicDeleted(tdlib, chatId, forumTopicId) && !(hadRows && indexOf(forumTopicId) != -1)) {
        topics.add(topic);
      }
    }
  }

  private static boolean isBeingSent (@Nullable TdApi.Message message) {
    return message != null && message.sendingState instanceof TdApi.MessageSendingStatePending;
  }

  /** For screens that show this list already while another one opens with it. */
  private void notifyReloaded () {
    for (Listener listener : listeners) {
      listener.onTopicsLoaded(this);
    }
  }

  /**
   * The rows are those of {@link #restoreRemembered}. The first page the server sends takes their place, see
   * {@link #applyFirstPage}: only that page tells what else there is, so no other one is asked for before it.
   */
  private boolean isRemembered;

  /**
   * Fills a new list with the topics last known of the forum, for its first frame. Nothing is asked for here: call
   * {@link #refreshOnReturn} once the list is on screen.
   */
  @UiThread
  public void restoreRemembered () {
    if (isLoaded || isLoading || isDestroyed || loadFailed) return;
    ForumTopicMemory.Page page = ForumUnreadBadges.rememberedTopics(tdlib, chatId);
    if (page == null) return;
    final List<TdApi.ForumTopic> rows = new ArrayList<>(page.topics.length);
    for (TdApi.ForumTopic topic : page.topics) {
      XgramTopicReadOutbox.set(tdlib, chatId, topic);
      rows.add(XgramForums.normalizeUnread(tdlib, topic));
    }
    addRestored(rows);
    if (topics.isEmpty()) return;
    replacePinnedOrder(page.pinnedTopicIds());
    Collections.sort(topics, comparator);
    endReached = page.endReached; // whether more is shown to come below them
    isLoaded = isRemembered = true;
    notifyReloaded();
  }

  /** Whether the list still shows only what {@link #restoreRemembered} knew: it has to be refreshed once it is on screen. */
  public boolean isRemembered () {
    return isRemembered;
  }

  /** Lets a list whose first page failed try again: not loaded, nothing reached, offsets at the start. */
  @UiThread
  private void resetAfterFailure () {
    loadFailed = false;
    firstPageRetries = nextPageFailures = 0;
    endReached = false;
    isLoaded = false;
    isLoading = false;
    loadRetryAfter = 0;
    nextOffsetDate = 0;
    nextOffsetMessageId = 0;
    nextOffsetForumTopicId = 0;
  }

  /** A topic from the cached list of the chat, without creating or loading a list. */
  @UiThread
  @Nullable
  public static TdApi.ForumTopic peekTopic (Tdlib tdlib, long chatId, int forumTopicId) {
    ForumTopicList list = cache.get(tdlib.id() + "_" + chatId);
    return list != null && !list.isDestroyed ? list.find(forumTopicId) : null;
  }

  /** True while a cached, live list of the chat holds all of its topics: its sum is then the forum's badge. */
  @UiThread
  public static boolean isFullyLoaded (Tdlib tdlib, long chatId) {
    ForumTopicList list = cache.get(tdlib.id() + "_" + chatId);
    return list != null && !list.isDestroyed && list.isLoaded && list.endReached && !list.loadFailed;
  }

  /** A topic was deleted here. TDLib sends no update for it, so the cached list of the chat drops it now. */
  @UiThread
  public static void onTopicDeleted (Tdlib tdlib, long chatId, int forumTopicId) {
    ForumTopicList list = cache.get(tdlib.id() + "_" + chatId);
    if (list != null && !list.isDestroyed) {
      list.removeTopic(forumTopicId);
    }
  }

  @UiThread
  public static void forgetAccount (Tdlib tdlib) {
    Iterator<ForumTopicList> it = cache.values().iterator();
    while (it.hasNext()) {
      ForumTopicList list = it.next();
      if (list.tdlib == tdlib) {
        it.remove();
        list.destroy(false);
      }
    }
  }

  private static void trimCache () {
    Iterator<ForumTopicList> it = cache.values().iterator();
    while (cache.size() > CACHE_SIZE && it.hasNext()) {
      ForumTopicList eldest = it.next();
      if (eldest.listeners.isEmpty()) {
        it.remove();
        eldest.performDestroy();
      }
    }
  }

  private final Tdlib tdlib;
  private final long chatId;
  private final List<TdApi.ForumTopic> topics = new ArrayList<>();
  private final ReferenceList<Listener> listeners = new ReferenceList<>();

  private int nextOffsetDate;
  private long nextOffsetMessageId;
  private int nextOffsetForumTopicId;
  private boolean isLoading, endReached, isLoaded, isDestroyed, loadFailed;

  private final IntSet pendingRefresh = new IntSet();
  private boolean refreshScheduled;
  private long refreshAt;
  private final Runnable refreshTask = this::performRefresh;
  /** A page that failed to load isn't asked again before this (uptime ms), so scrolling can't hammer an offline server. */
  private long loadRetryAfter;
  private static final int MAX_FIRST_PAGE_RETRIES = 4;
  private int firstPageRetries, nextPageFailures;
  /** Topics whose fetch failed once (not as deleted): they get one more try. */
  private final java.util.Set<Integer> retriedOnce = new java.util.HashSet<>();
  /** A retry of a failed or postponed page is on its way ({@link #scheduleLoadRetry}). */
  private boolean loadRetryScheduled;

  // Updates of topics that aren't rows yet while a page is loading. TDLib sends them as it takes the page in (those
  // match the page) or for changes made meanwhile (those are newer): kept, they are applied once the page is in, as
  // dropping them lost read and pin changes made during the first load.
  private final java.util.Map<Integer, TdApi.UpdateForumTopic> updatesWhileLoading = new java.util.HashMap<>();
  private final java.util.Map<Integer, TdApi.ForumTopicInfo> infosWhileLoading = new java.util.HashMap<>();
  /** Topics fetched before the first page was in: fetched again after it, as the page may be older than them. */
  private final IntSet fetchedWhileLoading = new IntSet();
  /** The General topic was looked for once, as the hidden one goes first but may be on a later page. */
  private boolean generalChecked;

  public ForumTopicList (Tdlib tdlib, long chatId) {
    this.tdlib = tdlib;
    this.chatId = chatId;
    tdlib.listeners().subscribeToChatUpdates(chatId, this);
    tdlib.listeners().subscribeToMessageUpdates(chatId, this);
    tdlib.listeners().subscribeToSettingsUpdates(this); // of all chats, this one too
    TdApi.Chat chat = tdlib.chat(chatId);
    if (chat != null) {
      // The chat's read state when the list was made: the first read update compares with it (refreshing every unread topic otherwise).
      lastChatReadInboxMessageId = chat.lastReadInboxMessageId;
    }
  }

  public long chatId () {
    return chatId;
  }

  public void addListener (Listener listener) {
    listeners.add(listener);
  }

  public void removeListener (Listener listener) {
    listeners.remove(listener);
    if (listeners.isEmpty()) {
      performDestroy();
      cache.values().removeIf(value -> value == this);
    }
  }

  public int size () {
    return topics.size();
  }

  public TdApi.ForumTopic get (int index) {
    return topics.get(index);
  }

  public boolean isLoaded () {
    return isLoaded;
  }

  public boolean isLoading () {
    return isLoading;
  }

  public boolean isEndReached () {
    return endReached;
  }

  public boolean canLoadMore () {
    return !endReached && !isLoading && !isRemembered && !isDestroyed && android.os.SystemClock.uptimeMillis() >= loadRetryAfter;
  }

  public int indexOf (int forumTopicId) {
    for (int i = 0; i < topics.size(); i++) {
      if (topics.get(i).info.forumTopicId == forumTopicId) {
        return i;
      }
    }
    return -1;
  }

  @Nullable
  public TdApi.ForumTopic find (int forumTopicId) {
    int index = indexOf(forumTopicId);
    return index != -1 ? topics.get(index) : null;
  }

  // Loading

  static boolean endOfPage (int returned, int loaded, int total, int oldDate, long oldMessage, int oldTopic,
                            int nextDate, long nextMessage, int nextTopic) {
    return returned == 0 || (nextDate == 0 && nextMessage == 0 && nextTopic == 0) ||
      (oldDate == nextDate && oldMessage == nextMessage && oldTopic == nextTopic) ||
      (total > 0 && loaded >= total);
  }

  @UiThread
  public void loadMore () {
    if (!canLoadMore()) {
      return;
    }
    long floodWait = XgramTopicFlood.waitMs(tdlib);
    if (floodWait > 0) {
      // The server asked to wait: the page is asked for once it may be.
      loadRetryAfter = android.os.SystemClock.uptimeMillis() + floodWait;
      scheduleLoadRetry(floodWait);
      return; // isLoading stays false: a screen that opens doesn't wait for it
    }
    isLoading = true;
    int limit = topics.isEmpty() ? FIRST_PAGE_SIZE : NEXT_PAGE_SIZE;
    // The server lists pinned topics first on the first page: that is the only place their order comes from.
    final boolean firstPage = nextOffsetDate == 0 && nextOffsetMessageId == 0 && nextOffsetForumTopicId == 0;
    final int oldDate = nextOffsetDate, oldTopic = nextOffsetForumTopicId;
    final long oldMessage = nextOffsetMessageId;
    ForumRequests.sendEach(tdlib, this, new TdApi.GetForumTopics(chatId, "", 0, false, false, nextOffsetDate, nextOffsetMessageId, nextOffsetForumTopicId, limit), (result, error) -> {
      if (isDestroyed) {
        return;
      }
      isLoading = false;
      if (error != null) {
        // The end of the list stays on the screen, so a page that keeps failing is asked for ever less.
        long delay = XgramTopicFlood.onError(tdlib, error, topics.isEmpty() ? 3000 : Math.min(MAX_NEXT_PAGE_RETRY_DELAY_MS, FAILED_REFRESH_DELAY_MS << Math.min(nextPageFailures++, 4)));
        if (topics.isEmpty() && !isLoaded && !listeners.isEmpty() && firstPageRetries < MAX_FIRST_PAGE_RETRIES && !XgramForums.isPermanentError(error)) {
          // An open screen keeps its spinner and tries again (FLOOD_WAIT after a burst is common), instead of "No topics".
          firstPageRetries++;
          loadRetryAfter = android.os.SystemClock.uptimeMillis() + delay;
          scheduleLoadRetry(delay);
          for (Listener listener : listeners) {
            listener.onFirstPageDelayed(this);
          }
          return;
        }
        if (topics.isEmpty()) {
          endReached = true;
          loadFailed = true;
        } else {
          // Keep what's loaded and try the next page again a bit later, without waiting for the next scroll.
          loadRetryAfter = android.os.SystemClock.uptimeMillis() + delay;
          if (!XgramForums.isPermanentError(error)) scheduleLoadRetry(delay); // else a scroll or the next return asks
        }
      } else {
        nextPageFailures = 0;
        for (TdApi.ForumTopic topic : result.topics) {
          if (ForumUnreadBadges.isTopicDeleted(tdlib, chatId, topic.info.forumTopicId)) {
            continue; // Deleted here after the page was asked for: it doesn't come back.
          }
          XgramTopicReadOutbox.set(tdlib, chatId, topic);
          XgramTopicMute.onSettings(tdlib, chatId, topic);
          ForumUnreadBadges.onTopicLoaded(tdlib, chatId, topic);
          if (indexOf(topic.info.forumTopicId) == -1) {
            topics.add(XgramForums.normalizeUnread(tdlib, topic));
          }
        }
        if (firstPage) {
          replacePinnedOrder(serverPinnedIds(result.topics));
        }
        Collections.sort(topics, comparator);
        nextOffsetDate = result.nextOffsetDate;
        nextOffsetMessageId = result.nextOffsetMessageId;
        nextOffsetForumTopicId = result.nextOffsetForumTopicId;
        endReached = endOfPage(result.topics.length, topics.size(), result.totalCount,
          oldDate, oldMessage, oldTopic, nextOffsetDate, nextOffsetMessageId, nextOffsetForumTopicId);
      }
      isLoaded = true;
      for (Listener listener : listeners) {
        listener.onTopicsLoaded(this);
      }
      applyUpdatesWhileLoading();

      if (firstPage && error == null) {
        checkGeneral();
      }
    });
  }

  /**
   * After a page failed or had to wait: once it may be asked again, a first page loads by itself and screens are told
   * the next one can (they load it if the end of the list is on screen), so no scroll is needed to try again.
   */
  private final Object retryToken = new Object();

  private void postRetry (Runnable task, long delay) {
    if (!isDestroyed) tdlib.ui().postAtTime(task, retryToken, android.os.SystemClock.uptimeMillis() + Math.max(0, delay));
  }

  @UiThread
  private void scheduleLoadRetry (long delay) {
    if (loadRetryScheduled) {
      return;
    }
    loadRetryScheduled = true;
    postRetry(() -> {
      loadRetryScheduled = false;
      if (isDestroyed || listeners.isEmpty()) {
        return;
      }
      long left = loadRetryAfter - android.os.SystemClock.uptimeMillis();
      if (left > 0) {
        scheduleLoadRetry(left); // the wait grew meanwhile
        return;
      }
      if (!isLoaded) {
        loadMore();
      } else {
        for (Listener listener : listeners) {
          listener.onLoadMoreAvailable(this);
        }
      }
    }, Math.max(0, delay));
  }

  /** Applies what TDLib said about topics that weren't rows while the page was loading, now that they may be. */
  @UiThread
  private void applyUpdatesWhileLoading () {
    if (!infosWhileLoading.isEmpty()) {
      List<TdApi.ForumTopicInfo> infos = new ArrayList<>(infosWhileLoading.values());
      infosWhileLoading.clear();
      for (TdApi.ForumTopicInfo info : infos) {
        applyTopicInfo(info);
      }
    }
    if (!updatesWhileLoading.isEmpty()) {
      List<TdApi.UpdateForumTopic> updates = new ArrayList<>(updatesWhileLoading.values());
      updatesWhileLoading.clear();
      for (TdApi.UpdateForumTopic update : updates) {
        applyTopicUpdate(update);
      }
    }
    if (!fetchedWhileLoading.isEmpty()) {
      int[] forumTopicIds = fetchedWhileLoading.toArray();
      fetchedWhileLoading.clear();
      for (int forumTopicId : forumTopicIds) {
        scheduleRefresh(forumTopicId);
      }
    }
  }

  /**
   * After the first page: the hidden General goes on top, but a quiet one sorts onto a later page on the server and
   * would only show up (and jump to the top) once the list is scrolled that far. Fetched once if it isn't a row.
   */
  @UiThread
  private void checkGeneral () {
    if (generalChecked || endReached || isDestroyed) {
      return;
    }
    generalChecked = true;
    if (indexOf(XgramForums.GENERAL_TOPIC_ID) == -1) {
      scheduleRefresh(XgramForums.GENERAL_TOPIC_ID); // a General that isn't hidden stays out: its page isn't loaded
    }
  }

  // Refreshing single topics

  private void scheduleRefresh (int forumTopicId) {
    scheduleRefresh(forumTopicId, REFRESH_DELAY_MS);
  }

  private void scheduleRefresh (int forumTopicId, long delay) {
    if (forumTopicId == 0 || isDestroyed) {
      return;
    }
    pendingRefresh.add(forumTopicId);
    awaited.add(forumTopicId);
    postRefresh(delay);
  }

  /** The earliest deadline asked for counts: more changes can't put it off. */
  private void postRefresh (long delay) {
    long now = android.os.SystemClock.uptimeMillis();
    delay = Math.max(delay, refreshNotBefore - now);
    long at = now + delay;
    if (refreshScheduled) {
      if (refreshAt <= at) {
        return;
      }
      tdlib.ui().removeCallbacks(refreshTask);
    }
    refreshScheduled = true;
    refreshAt = at;
    tdlib.ui().postDelayed(refreshTask, delay);
  }

  private void performRefresh () {
    refreshScheduled = false;
    if (isDestroyed || pendingRefresh.isEmpty()) {
      return;
    }
    long wait = Math.max(XgramTopicFlood.waitMs(tdlib), refreshNotBefore - android.os.SystemClock.uptimeMillis());
    if (wait > 0) {
      // The server asked to wait, or a page just failed: the topics stay pending until then (more may join them).
      postRefresh(wait);
      return;
    }
    int[] forumTopicIds = pendingRefresh.toArray();
    pendingRefresh.clear();
    if (forumTopicIds.length <= BATCH_THRESHOLD) {
      List<Integer> ids = new ArrayList<>(forumTopicIds.length);
      for (int forumTopicId : forumTopicIds) {
        ids.add(forumTopicId);
      }
      fetchSingles(ids);
      return;
    }
    long pause = pagesNotBefore - android.os.SystemClock.uptimeMillis();
    if (pause > 0) {
      // Pages keep failing: the unread topics are asked for after the pause, all others show what updates tell. A page
      // asked for since the pause began doesn't answer this, so it is noted again.
      resyncLater(pause, false);
      return;
    }
    // Many topics at once (a read in "All", a burst of messages): one page instead of one request per topic, which
    // ends in FLOOD_WAIT. Topics not on that page are fetched one by one, a few at a time.
    final long askedAt = android.os.SystemClock.uptimeMillis();
    final int requestedReorderVersion = localReorderVersion;
    refreshesRunning++;
    ForumRequests.sendEach(tdlib, this, new TdApi.GetForumTopics(chatId, "", 0, false, false, 0, 0, 0, firstPageLimit()), (result, error) -> {
      if (isDestroyed) {
        return;
      }
      refreshesRunning--;
      java.util.Set<Integer> left = new java.util.LinkedHashSet<>();
      for (int forumTopicId : forumTopicIds) {
        left.add(forumTopicId);
      }
      if (result == null) {
        refreshAgain(left, error);
        return;
      }
      // It answers a first page wanted since the list came back as well, so also for the topics that one was for.
      if (resyncScheduled && askedAt > resyncWantedAt) {
        addUnreadTopics(left);
        resyncScheduled = resyncScheduledForce = false; // once: the next page of many topics isn't for them again
      }
      left.addAll(overdue);
      awaited.addAll(overdue);
      overdue.clear();
      lastResyncAt = Math.max(lastResyncAt, askedAt);
      missedUpdates = false;
      applyFirstPage(result, requestedReorderVersion);
      for (TdApi.ForumTopic topic : result.topics) {
        left.remove(topic.info.forumTopicId);
      }
      fetchBelowPage(left, result, topics.size() / NEXT_PAGE_SIZE + 1);
    });
  }

  /** Requests of refreshes on their way, or with their next page waiting. */
  private int refreshesRunning;
  /** The list was released before all it wanted to refresh was in. */
  private boolean hadUnfinishedRefresh;
  private int failedRefreshPages, abandonedRefreshes;
  /** After a page failed, nothing is refreshed before this time (uptime ms), whatever changes meanwhile. */
  private long refreshNotBefore;
  /** After giving up, no pages of many topics are asked for before this time, however much is read meanwhile. */
  private long pagesNotBefore;

  /**
   * A page with these topics failed: they are asked for again together, after the flood wait or a few seconds. One
   * request per topic instead would only fail too. After a few failures that aren't flood waits, the first page and
   * the unread topics are asked for much later, or by the next return to the list.
   */
  @UiThread
  private void refreshAgain (java.util.Set<Integer> forumTopicIds, TdApi.Error error) {
    long delay = Math.max(FAILED_REFRESH_DELAY_MS, XgramTopicFlood.onError(tdlib, error, 0));
    refreshNotBefore = Math.max(refreshNotBefore, android.os.SystemClock.uptimeMillis() + delay);
    if (XgramForums.isPermanentError(error) || error.code != 429 && ++failedRefreshPages >= MAX_FAILED_REFRESH_PAGES) {
      failedRefreshPages = 0;
      lastReturnRefreshAt = lastResyncAt = 0;
      // Offline (504) nothing is sent while the old request waits. A server that keeps failing is asked ever less.
      long pause = error.code == 504 ? MAX_RESYNC_RETRY_DELAY_MS : MAX_RESYNC_RETRY_DELAY_MS << Math.min(abandonedRefreshes++, 4);
      pagesNotBefore = android.os.SystemClock.uptimeMillis() + pause;
      if (!XgramForums.isPermanentError(error)) {
        resyncLater(pause, true);
      }
      return;
    }
    for (int forumTopicId : forumTopicIds) {
      scheduleRefresh(forumTopicId, delay);
    }
  }

  /**
   * Topics further down than {@code page}: many of them with the pages that follow it, a few of them one by one.
   * One request per topic took minutes in a forum with hundreds of unread topics.
   */
  @UiThread
  private void fetchBelowPage (java.util.Set<Integer> left, TdApi.ForumTopics page, int pagesLeft) {
    boolean hasNextPage = page.topics.length > 0 &&
      (page.nextOffsetDate != 0 || page.nextOffsetMessageId != 0 || page.nextOffsetForumTopicId != 0);
    if (left.size() <= BATCH_THRESHOLD || !hasNextPage || pagesLeft <= 0) {
      pagesNotBefore = failedRefreshPages = abandonedRefreshes = 0; // only now: a first page that comes doesn't make up for the next one
      fetchSingles(new ArrayList<>(left));
      return;
    }
    refreshesRunning++;
    postRetry(() -> ForumRequests.sendEach(tdlib, this, new TdApi.GetForumTopics(chatId, "", 0, false, false, page.nextOffsetDate, page.nextOffsetMessageId, page.nextOffsetForumTopicId, NEXT_PAGE_SIZE), (result, error) -> {
      if (isDestroyed) {
        return;
      }
      refreshesRunning--;
      if (result == null) {
        refreshAgain(left, error);
        return;
      }
      for (TdApi.ForumTopic topic : result.topics) {
        putTopicImpl(topic);
        left.remove(topic.info.forumTopicId);
      }
      fetchBelowPage(left, result, pagesLeft - 1);
    }), Math.max(NEXT_PAGE_GAP_MS, XgramTopicFlood.waitMs(tdlib)));
  }

  /** Topics to fetch one by one. Shared by everyone who asks, so a topic isn't fetched twice. */
  private final java.util.LinkedHashSet<Integer> singleFetches = new java.util.LinkedHashSet<>();
  private boolean singleFetchesScheduled;

  /** Fetches topics one by one, {@link #MAX_SINGLE_FETCHES} a second, after any flood wait. */
  @UiThread
  private void fetchSingles (List<Integer> forumTopicIds) {
    singleFetches.addAll(forumTopicIds);
    awaited.addAll(forumTopicIds);
    if (!singleFetchesScheduled) {
      fetchNextSingles();
    }
  }

  @UiThread
  private void fetchNextSingles () {
    singleFetchesScheduled = false;
    if (isDestroyed || singleFetches.isEmpty()) {
      return;
    }
    long floodWait = XgramTopicFlood.waitMs(tdlib);
    if (floodWait <= 0) {
      Iterator<Integer> it = singleFetches.iterator();
      for (int i = 0; i < MAX_SINGLE_FETCHES && it.hasNext(); i++) {
        int forumTopicId = it.next();
        it.remove();
        fetchTopic(forumTopicId);
      }
    }
    // Also with none left: more may be asked for right after these.
    singleFetchesScheduled = true;
    postRetry(this::fetchNextSingles, floodWait > 0 ? floodWait : 1000);
  }

  private void fetchTopic (int forumTopicId) {
    refreshesRunning++;
    ForumRequests.sendEach(tdlib, this, new TdApi.GetForumTopic(chatId, forumTopicId), (topic, error) -> {
      if (isDestroyed) {
        return;
      }
      refreshesRunning--;
      if (error == null) {
        retriedOnce.remove(forumTopicId);
        putTopic(topic);
      } else if (XgramForums.isTopicGone(error)) {
        retriedOnce.remove(forumTopicId);
        removeTopic(forumTopicId);
        // Deleted elsewhere: the badge stops counting it too. General can't be deleted, so it isn't kept as deleted.
        if (forumTopicId != XgramForums.GENERAL_TOPIC_ID) {
          ForumUnreadBadges.onTopicDeleted(tdlib, chatId, forumTopicId);
        }

      } else {
        long delay = XgramTopicFlood.onError(tdlib, error, 5000);
        if (retriedOnce.add(forumTopicId)) {
          // Offline, flood wait, a server hiccup: the topic still exists. Try once more, later.
          postRetry(() -> scheduleRefresh(forumTopicId), delay);
        } else {
          // Gave up for now: the next update of this topic or the next return tries again.
          retriedOnce.remove(forumTopicId);
          awaited.remove(forumTopicId);
          overdue.add(forumTopicId);
        }
      }
    });
  }

  @UiThread
  private void putTopic (TdApi.ForumTopic topic) {
    putTopicImpl(topic);

  }

  @UiThread
  private void putTopicImpl (TdApi.ForumTopic topic) {
    if (ForumUnreadBadges.isTopicDeleted(tdlib, chatId, topic.info.forumTopicId)) {
      return; // Deleted here after it was asked for: an older answer doesn't bring it back.
    }
    XgramForums.normalizeUnread(tdlib, topic);
    XgramTopicReadOutbox.set(tdlib, chatId, topic);
    XgramTopicMute.onSettings(tdlib, chatId, topic);
    ForumUnreadBadges.onTopicLoaded(tdlib, chatId, topic);
    retriedOnce.remove(topic.info.forumTopicId); // came with a page meanwhile
    awaited.remove(topic.info.forumTopicId);
    overdue.remove(topic.info.forumTopicId);
    int oldIndex = indexOf(topic.info.forumTopicId);
    // A topic pinned or unpinned since the last fetch (or one not seen before): keep the pinned order in step before
    // the comparator places it. A fresh pin goes on top, as it does on the server.
    if (topic.isPinned) {
      if (!pinnedOrder.contains(topic.info.forumTopicId)) {
        prependPinned(topic.info.forumTopicId);
      }
    } else {
      pinnedOrder.remove(topic.info.forumTopicId);
    }
    if (oldIndex == -1) {
      if (!isLoaded) {
        if (isLoading) {
          // Fetched while the first page loads, which may be older: fetched again once the page is in.
          fetchedWhileLoading.add(topic.info.forumTopicId);
        }
        return;
      }
      int newIndex = insertionIndex(topic);
      if (newIndex == topics.size() && !endReached) {
        // Belongs to a page that hasn't been loaded yet.
        return;
      }
      topics.add(newIndex, topic);
      for (Listener listener : listeners) {
        listener.onTopicInserted(this, newIndex);
      }
      return;
    }
    TdApi.ForumTopic oldTopic = topics.remove(oldIndex);
    if (isBeingSent(oldTopic.lastMessage) &&
      (topic.lastMessage == null || topic.lastMessage.id < oldTopic.lastMessage.id)) {
      // Still sending: the server doesn't know the message yet. Keep its preview until it is sent or fails.
      topic.lastMessage = oldTopic.lastMessage;
    }
    int newIndex = insertionIndex(topic);
    topics.add(newIndex, topic);
    boolean changed = !sameVisibleState(oldTopic, topic);
    for (Listener listener : listeners) {
      if (oldIndex != newIndex) {
        listener.onTopicMoved(this, oldIndex, newIndex);
      }
      if (changed) {
        listener.onTopicChanged(this, newIndex);
      }
    }
  }

  private static boolean sameVisibleState (TdApi.ForumTopic a, TdApi.ForumTopic b) {
    return a.order == b.order &&
      a.isPinned == b.isPinned &&
      a.unreadCount == b.unreadCount &&
      a.unreadMentionCount == b.unreadMentionCount &&
      a.unreadReactionCount == b.unreadReactionCount &&
      a.lastReadOutboxMessageId == b.lastReadOutboxMessageId &&
      sameMessage(a.lastMessage, b.lastMessage) &&
      sameDraft(a.draftMessage, b.draftMessage) &&
      sameNotificationSettings(a.notificationSettings, b.notificationSettings) &&
      a.info.isClosed == b.info.isClosed &&
      a.info.isHidden == b.info.isHidden &&
      a.info.name.equals(b.info.name) &&
      sameIcon(a.info.icon, b.info.icon);
  }

  private static boolean sameMessage (@Nullable TdApi.Message a, @Nullable TdApi.Message b) {
    if (a == null || b == null) {
      return a == b;
    }
    return a.id == b.id && a.editDate == b.editDate && a.content.getConstructor() == b.content.getConstructor();
  }

  private static boolean sameDraft (@Nullable TdApi.DraftMessage a, @Nullable TdApi.DraftMessage b) {
    if (a == null || b == null) {
      return a == b;
    }
    return tgx.td.Td.equalsTo(a, b);
  }

  private static boolean sameIcon (@Nullable TdApi.ForumTopicIcon a, @Nullable TdApi.ForumTopicIcon b) {
    if (a == null || b == null) {
      return a == b;
    }
    return a.color == b.color && a.customEmojiId == b.customEmojiId;
  }

  private static boolean sameNotificationSettings (@Nullable TdApi.ChatNotificationSettings a, @Nullable TdApi.ChatNotificationSettings b) {
    if (a == null || b == null) {
      return a == b;
    }
    return a.useDefaultMuteFor == b.useDefaultMuteFor && a.muteFor == b.muteFor;
  }

  private int insertionIndex (TdApi.ForumTopic topic) {
    int index = Collections.binarySearch(topics, topic, comparator);
    return index >= 0 ? index : -index - 1;
  }

  // Pinned order

  /** Pinned topics, in their current order (the ids {@code SetPinnedForumTopics} takes). */
  public int[] pinnedTopicIds () {
    return pinnedOrder.get().clone(); // IntList.get() is its own array
  }

  /** Ids of the pinned topics of a server page, in the server's order. */
  static int[] serverPinnedIds (TdApi.ForumTopic[] serverTopics) {
    IntList ids = new IntList(8);
    for (TdApi.ForumTopic topic : serverTopics) {
      if (topic.isPinned) {
        ids.append(topic.info.forumTopicId);
      }
    }
    return ids.get();
  }

  private void replacePinnedOrder (int[] ids) {
    pinnedOrder.clear();
    pinnedOrder.appendAll(ids);
  }

  private void prependPinned (int forumTopicId) {
    insertPinnedAt(0, forumTopicId);
  }

  /** Puts the id at {@code position} among the other ids (removing it first if it is already there). */
  private void insertPinnedAt (int position, int forumTopicId) {
    int[] rest = pinnedOrder.get().clone(); // IntList.get() is its own array, cleared and refilled below
    pinnedOrder.clear();
    int i = 0;
    boolean inserted = false;
    for (int id : rest) {
      if (id == forumTopicId) {
        continue;
      }
      if (i == position) {
        pinnedOrder.append(forumTopicId);
        inserted = true;
      }
      pinnedOrder.append(id);
      i++;
    }
    if (!inserted) {
      pinnedOrder.append(forumTopicId);
    }
  }

  /**
   * Makes the pinned order match the pinned rows as they are listed: every pinned row is in it, in list order, and
   * nothing else. Rows the order didn't know (sorted after the known ones) get their place that way.
   */
  private void normalizePinnedOrder () {
    IntList ids = new IntList(Math.max(8, pinnedOrder.size()));
    for (TdApi.ForumTopic topic : topics) {
      if (topic.isPinned) {
        ids.append(topic.info.forumTopicId);
      }
    }
    // Pinned topics that are known but not loaded as rows (a failed fetch) stay, so a reorder can't unpin them.
    for (int i = 0; i < pinnedOrder.size(); i++) {
      int id = pinnedOrder.get(i);
      if (!ids.contains(id)) {
        ids.append(id);
      }
    }
    replacePinnedOrder(ids.get());
  }

  /**
   * Sets the pinned order (e.g. the ids the server accepted in {@code SetPinnedForumTopics}) and moves the rows to
   * match it.
   */
  @UiThread
  public void setPinnedOrder (int[] ids) {
    if (isDestroyed) {
      return;
    }
    replacePinnedOrder(ids);
    resort();
  }

  /** Moves rows until the list is sorted by {@link #comparator} again, one {@code onTopicMoved} per moved row. */
  @UiThread
  private void resort () {
    List<TdApi.ForumTopic> sorted = new ArrayList<>(topics);
    Collections.sort(sorted, comparator);
    for (int i = 0; i < sorted.size(); i++) {
      TdApi.ForumTopic expected = sorted.get(i);
      if (topics.get(i) == expected) {
        continue;
      }
      int fromIndex = -1;
      for (int j = i + 1; j < topics.size(); j++) {
        if (topics.get(j) == expected) {
          fromIndex = j;
          break;
        }
      }
      if (fromIndex == -1) {
        continue;
      }
      topics.remove(fromIndex);
      topics.add(i, expected);
      for (Listener listener : listeners) {
        listener.onTopicMoved(this, fromIndex, i);
      }
    }
  }

  /**
   * Moves a pinned topic among the pinned ones before the server confirms it: the pinned order changes with it, so
   * the list stays sorted, and {@link #pinnedTopicIds()} gives the ids to send in {@code SetPinnedForumTopics}.
   */
  @UiThread
  public boolean movePinnedLocally (int fromIndex, int toIndex) {
    if (fromIndex == toIndex || fromIndex < 0 || toIndex < 0 || fromIndex >= topics.size() || toIndex >= topics.size()) {
      return false;
    }
    int step = toIndex > fromIndex ? 1 : -1;
    for (int i = fromIndex; ; i += step) {
      TdApi.ForumTopic topic = topics.get(i);
      if (!topic.isPinned || topic.info.isHidden) {
        // Only through pinned rows, and never across the hidden General, which stays first whatever its pin.
        return false;
      }
      if (i == toIndex) {
        break;
      }
    }
    normalizePinnedOrder();
    TdApi.ForumTopic moved = topics.get(fromIndex);
    int fromPosition = pinnedOrder.indexOf(moved.info.forumTopicId);
    int toPosition = pinnedOrder.indexOf(topics.get(toIndex).info.forumTopicId);
    if (fromPosition == -1 || toPosition == -1) {
      return false;
    }
    insertPinnedAt(toPosition, moved.info.forumTopicId);
    localReorderVersion++;
    topics.remove(fromIndex);
    topics.add(toIndex, moved);
    for (Listener listener : listeners) {
      listener.onTopicMoved(this, fromIndex, toIndex);
    }
    return true;
  }

  private long lastResyncAt;
  /** The list was off the screen since then: {@link #RESTORED_RESYNC_INTERVAL_MS} is long enough. */
  private boolean missedUpdates;

  /**
   * Counts drag moves made here. A first page asked for before the latest move carries the old server order, so it
   * must not undo the move (mid-drag, or before {@code SetPinnedForumTopics} answers).
   */
  private int localReorderVersion;

  /** The current {@link #localReorderVersion}: pass it back to {@link #setPinnedOrder(int[], int)}. */
  public int localReorderVersion () {
    return localReorderVersion;
  }

  /** As {@link #setPinnedOrder(int[])}, unless the user moved a pinned topic again since {@code reorderVersion}. */
  @UiThread
  public void setPinnedOrder (int[] ids, int reorderVersion) {
    if (reorderVersion == localReorderVersion) {
      setPinnedOrder(ids);
    }
  }

  private int firstPageLimit () {
    return Math.min(100, Math.max(20, topics.size()));
  }

  /**
   * Fetches the first page again and takes its pin state and pinned order (at most once per
   * {@link #RESYNC_INTERVAL_MS}): the way to follow a reorder made on another device, which TDLib doesn't report.
   */
  @UiThread
  public boolean resyncFirstPage () {
    return resyncFirstPage(false);
  }

  /**
   * As {@link #resyncFirstPage()}; {@code force} skips the throttle, e.g. to undo a reorder the server refused.
   * Returns whether the page was asked for.
   */
  @UiThread
  public boolean resyncFirstPage (boolean force) {
    return resyncFirstPage(force, false);
  }

  /** @param unreadBelow fetch the unread topics below the page too, from where the page ends */
  @UiThread
  private boolean resyncFirstPage (boolean force, boolean unreadBelow) {
    if (isDestroyed || !isLoaded || loadFailed) {
      return false;
    }
    final long now = android.os.SystemClock.uptimeMillis();
    if (!force) {
      if (resyncsRunning > 0) {
        resyncUnreadBelow |= unreadBelow;
        return true; // its answer is on the way
      }
      final long interval = missedUpdates ? RESTORED_RESYNC_INTERVAL_MS : RESYNC_INTERVAL_MS;
      long wait = Math.max(lastResyncAt != 0 ? lastResyncAt + interval - now : 0, XgramTopicFlood.waitMs(tdlib));
      if (wait > 0) {
        if (unreadBelow) {
          resyncLater(wait, false);
        }
        return false;
      }
    }
    resyncUnreadBelow |= unreadBelow;
    final int requestedReorderVersion = localReorderVersion;
    resyncsRunning++;
    ForumRequests.sendEach(tdlib, this, new TdApi.GetForumTopics(chatId, "", 0, false, false, 0, 0, 0, firstPageLimit()), (result, error) -> {
      if (isDestroyed) {
        return;
      }
      resyncsRunning--;
      if (result == null) {
        if (XgramForums.isPermanentError(error)) {
          if (isRemembered && !endReached) {
            endReached = true; // for now nothing comes below what is remembered: no spinner there
            for (Listener listener : listeners) {
              listener.onTopicsLoaded(this);
            }
          }
          return; // the next return to the list asks again
        }
        long backoff = Math.min(MAX_RESYNC_RETRY_DELAY_MS, FAILED_REFRESH_DELAY_MS << Math.min(resyncFailures++, 4));
        resyncLater(Math.max(FAILED_REFRESH_DELAY_MS, XgramTopicFlood.onError(tdlib, error, backoff)), true);
        return;
      }
      resyncFailures = 0;
      // Only now: a page that never came must not keep the next return from asking.
      lastResyncAt = Math.max(lastResyncAt, now);
      missedUpdates = false;
      applyFirstPage(result, requestedReorderVersion);
      if (resyncUnreadBelow) {
        resyncUnreadBelow = false;
        java.util.Set<Integer> left = new java.util.LinkedHashSet<>();
        addUnreadTopics(left);
        left.addAll(overdue);
        awaited.addAll(overdue);
        overdue.clear();
        for (TdApi.ForumTopic topic : result.topics) {
          left.remove(topic.info.forumTopicId);
        }
        fetchBelowPage(left, result, topics.size() / NEXT_PAGE_SIZE + 1);
      }
    });
    return true;
  }

  private void addUnreadTopics (java.util.Set<Integer> forumTopicIds) {
    for (TdApi.ForumTopic topic : topics) {
      if (isUnread(topic)) {
        forumTopicIds.add(topic.info.forumTopicId);
      }
    }
  }

  private int resyncsRunning, resyncFailures;
  /** The page on its way was also asked for the unread topics below it. */
  private boolean resyncUnreadBelow;
  private boolean resyncScheduled, resyncScheduledForce;
  private long resyncScheduledAt, resyncWantedAt;

  /** The first page was wanted but could not be asked for, or didn't come: it is asked for at the earliest time wanted. */
  @UiThread
  private void resyncLater (long delay, boolean force) {
    resyncWantedAt = android.os.SystemClock.uptimeMillis();
    resyncScheduledForce |= force;
    final long at = resyncWantedAt + delay;
    if (resyncScheduled && resyncScheduledAt <= at) {
      return;
    }
    resyncScheduled = true;
    resyncScheduledAt = at;
    postRetry(() -> {
      if (!resyncScheduled || resyncScheduledAt != at) {
        return; // asked for earlier instead
      }
      boolean forced = resyncScheduledForce;
      resyncScheduled = resyncScheduledForce = false;
      // Without a screen the next one asks again; and a page asked for since then answers this too.
      if (!listeners.isEmpty() && lastResyncAt <= resyncWantedAt) {
        resyncFirstPage(forced, true);
      }
    }, delay);
  }

  /**
   * Puts the topics of a first page in and takes the server's pinned order from it, unless a pinned topic was moved
   * here after the page was asked for (its order is then older than the one shown). Remembered rows give way to it: the
   * list is then as if this page had just been loaded, and goes on from its end.
   */
  @UiThread
  private void applyFirstPage (TdApi.ForumTopics result, int requestedReorderVersion) {
    final boolean confirmsRemembered = isRemembered, endWasReached = endReached;
    if (confirmsRemembered) {
      isRemembered = false;
      endReached = true; // each topic of the page is a row, also one below all that was remembered
    }
    for (TdApi.ForumTopic topic : result.topics) {
      putTopicImpl(topic);
    }
    setPinnedOrder(serverPinnedIds(result.topics), requestedReorderVersion);
    checkMissingRows(result, confirmsRemembered);
    if (confirmsRemembered) {
      nextOffsetDate = result.nextOffsetDate;
      nextOffsetMessageId = result.nextOffsetMessageId;
      nextOffsetForumTopicId = result.nextOffsetForumTopicId;
      endReached = endOfPage(result.topics.length, result.topics.length, result.totalCount,
        0, 0, 0, nextOffsetDate, nextOffsetMessageId, nextOffsetForumTopicId);
      checkGeneral();
      for (Listener listener : listeners) {
        if (endReached != endWasReached) {
          listener.onTopicsLoaded(this); // a spinner comes or goes below the rows
        }
        listener.onLoadMoreAvailable(this);
      }
    }
  }

  /**
   * Rows listed among the topics of a fresh first page that the page doesn't have: deleted elsewhere (TDLib sends no
   * update for that, so they stayed for good) or out of place. Each is fetched: a deleted one goes, others move.
   * With {@code removeOthers} no other row stays that the page doesn't have: it comes with a later page, if at all.
   */
  @UiThread
  private void checkMissingRows (TdApi.ForumTopics result, boolean removeOthers) {
    if (result.topics.length == 0 && !removeOthers) {
      return;
    }
    java.util.Set<Integer> onPage = new java.util.HashSet<>();
    for (TdApi.ForumTopic topic : result.topics) {
      onPage.add(topic.info.forumTopicId);
    }
    // The page holds every topic: any other row is gone. Else only rows listed above its last one are suspect.
    int end = -1;
    if (result.topics.length >= result.totalCount) {
      end = topics.size();
    } else {
      for (int i = 0; i < topics.size(); i++) {
        if (onPage.contains(topics.get(i).info.forumTopicId)) {
          end = i;
        }
      }
    }
    List<Integer> missing = new ArrayList<>();
    // A few per page: more would be a burst of requests (the rest are seen at the next resync).
    for (int i = 0; i < end && missing.size() < MAX_SINGLE_FETCHES; i++) {
      TdApi.ForumTopic topic = topics.get(i);
      // General can't be deleted, and the hidden one is listed first here whatever its place on the server.
      if ((!topic.info.isGeneral || removeOthers) && !onPage.contains(topic.info.forumTopicId)) {
        missing.add(topic.info.forumTopicId);
      }
    }
    if (removeOthers) {
      for (int i = topics.size() - 1; i >= 0; i--) {
        int forumTopicId = topics.get(i).info.forumTopicId;
        if (!onPage.contains(forumTopicId) && !missing.contains(forumTopicId)) {
          removeTopic(forumTopicId);
        }
      }
    }
    fetchSingles(missing);
  }

  /** Fetches topics again, e.g. after their pinned order changed on the server. */
  @UiThread
  public void refreshTopics (int[] forumTopicIds) {
    for (int forumTopicId : forumTopicIds) {
      scheduleRefresh(forumTopicId);
    }
  }

  @UiThread
  private void removeTopic (int forumTopicId) {
    pinnedOrder.remove(forumTopicId);
    awaited.remove(forumTopicId);
    overdue.remove(forumTopicId);
    int index = indexOf(forumTopicId);
    if (index != -1) {
      topics.remove(index);
      for (Listener listener : listeners) {
        listener.onTopicRemoved(this, index);
      }
    }
  }

  @UiThread
  private void notifyChanged (int index) {
    for (Listener listener : listeners) {
      listener.onTopicChanged(this, index);
    }
  }

  static int forumTopicId (@Nullable TdApi.MessageTopic topicId) {
    if (topicId == null) {
      // A message of this forum without a topic is one of General (messages sent there go without one), whose row
      // didn't follow them.
      return XgramForums.GENERAL_TOPIC_ID;
    }
    return topicId instanceof TdApi.MessageTopicForum ? ((TdApi.MessageTopicForum) topicId).forumTopicId : 0;
  }

  // ChatListener (TDLib thread)

  private long lastChatReadInboxMessageId = -1;

  @Override
  public void onChatReadInbox (long chatId, long lastReadInboxMessageId, int unreadCount, boolean availabilityChanged) {
    // Reading from the "All" tab, the merged view or another device marks messages read in their topics without
    // an update for each topic: fetch the topics that still look unread. Only when the chat's state changed, so a
    // refresh that makes TDLib resend the same state can't loop.
    // The server's position: ghost mode moves the one in the update up to each message viewed, nothing read on the
    // server, and refreshing every unread topic for each of them flooded the server while scrolling. Topics viewed
    // that way are refreshed through onLocalReadChanged.
    long serverReadId = lastReadInboxMessageId;
    tdlib.ui().post(() -> {
      // Only a moved read position: new messages change unreadCount too, and they arrive through onNewMessage.
      if (lastChatReadInboxMessageId == serverReadId) {
        return;
      }
      lastChatReadInboxMessageId = serverReadId;
      scheduleReadRefresh();
    });
  }

  private long readRefreshSince;
  private final Runnable readRefreshTask = () -> {
    readRefreshSince = 0;
    refreshUnreadTopics();
  };

  @UiThread
  private void scheduleReadRefresh () {
    if (isDestroyed) {
      return;
    }
    long now = android.os.SystemClock.uptimeMillis();
    if (readRefreshSince == 0) {
      readRefreshSince = now;
    }
    tdlib.ui().removeCallbacks(readRefreshTask);
    tdlib.ui().postDelayed(readRefreshTask, Math.max(0, Math.min(READ_REFRESH_DELAY_MS, readRefreshSince + READ_REFRESH_MAX_WAIT_MS - now)));
  }

  private static boolean isUnread (TdApi.ForumTopic topic) {
    return topic.unreadCount > 0 || topic.unreadMentionCount > 0 || topic.unreadReactionCount > 0;
  }

  /** Fetches the real counters of every topic that looks unread (batched with other refreshes). */
  @UiThread
  public void refreshUnreadTopics () {
    if (isDestroyed) {
      return;
    }
    for (TdApi.ForumTopic topic : topics) {
      if (isUnread(topic)) {
        scheduleRefresh(topic.info.forumTopicId);
      }
    }
  }

  /**
   * A screen shows this list again (a cached list reused, or the topic list back in front): what changed meanwhile
   * without an update, such as the order, last messages and counters, is fetched again. The first page comes in one
   * request (throttled), unread topics below it with the next pages.
   */
  @UiThread
  public void refreshOnReturn () {
    if (isDestroyed || !isLoaded) {
      return;
    }
    if (loadFailed) {
      // "No topics" after the first page failed (offline, flood wait): load it again, the screens show the spinner.
      resetAfterFailure();
      notifyReloaded();
      loadMore();
      return;
    }
    boolean resynced = resyncFirstPage(false, true);
    long now = android.os.SystemClock.uptimeMillis();
    if (isRemembered) {
      lastReturnRefreshAt = now;
      return; // the first page tells all there is to know, now or once the server may be asked
    }
    if (!resynced && lastReturnRefreshAt != 0 && now - lastReturnRefreshAt < RETURN_REFRESH_INTERVAL_MS) {
      // Back again right away (in and out of topics): what changed since the last time came through updates.
      return;
    }
    lastReturnRefreshAt = now;
    if (!resynced && !missedUpdates) { // else the first page asked for as soon as allowed brings them
      refreshUnreadTopics();
    }
  }

  /** The unread topics are refreshed on return at most this often (uptime ms), unless the first page is fetched. */
  private static final long RETURN_REFRESH_INTERVAL_MS = 10_000;
  private long lastReturnRefreshAt;

  @Override
  public void onChatTopMessageChanged (long chatId, @Nullable TdApi.Message topMessage) {
    // The chat's last message moved without a new message for this list, e.g. after a gap was filled on reconnect:
    // its topic's last message and order may be stale. (Deleted last messages are handled in onMessagesDeleted.)
    if (topMessage == null || topMessage.sendingState != null) {
      return; // messages being sent show at once through onNewMessage
    }
    int forumTopicId = forumTopicId(topMessage.topicId);
    long messageId = topMessage.id;
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      TdApi.ForumTopic topic = find(forumTopicId);
      if (topic != null && (topic.lastMessage == null || topic.lastMessage.id < messageId)) {
        scheduleRefresh(forumTopicId);
      }
    });
  }

  @Override
  public void onForumTopicInfoChanged (TdApi.ForumTopicInfo info) {
    tdlib.ui().post(() -> applyTopicInfo(info));
  }

  @UiThread
  private void applyTopicInfo (TdApi.ForumTopicInfo info) {
    if (isDestroyed) {
      return;
    }
    int index = indexOf(info.forumTopicId);
    if (index == -1) {
      if (isLoading) {
        infosWhileLoading.put(info.forumTopicId, info);
      }
      // Not loaded (yet). A new topic arrives with its "topic created" message through onNewMessage; fetching here
      // too would request every topic TDLib tells about while pages are loading.
      return;
    }
    TdApi.ForumTopic topic = topics.get(index);
    boolean hiddenChanged = topic.info.isHidden != info.isHidden;
    boolean changed = !sameInfo(topic.info, info);
    topic.info = info;
    if (hiddenChanged) {
      // The hidden General goes first: it moves now, as a row out of order misplaces the rows put in after it too.
      index = reposition(index);
      scheduleRefresh(info.forumTopicId);
    }
    if (changed) {
      notifyChanged(index);
    }
  }

  private static boolean sameInfo (TdApi.ForumTopicInfo a, TdApi.ForumTopicInfo b) {
    return a.isClosed == b.isClosed &&
      a.isHidden == b.isHidden &&
      a.name.equals(b.name) &&
      sameIcon(a.icon, b.icon);
  }

  /** Moves the row at {@code index} to where the comparator puts it now. Returns its new index. */
  @UiThread
  private int reposition (int index) {
    TdApi.ForumTopic topic = topics.remove(index);
    int newIndex = insertionIndex(topic);
    topics.add(newIndex, topic);
    if (newIndex != index) {
      for (Listener listener : listeners) {
        listener.onTopicMoved(this, index, newIndex);
      }
    }
    return newIndex;
  }

  @Override
  public void onForumTopicUpdated (TdApi.UpdateForumTopic update) {
    tdlib.ui().post(() -> applyTopicUpdate(update));
  }

  @UiThread
  private void applyTopicUpdate (TdApi.UpdateForumTopic update) {
    if (isDestroyed) {
      return;
    }
    int index = indexOf(update.forumTopicId);
    if (index == -1) {
      if (isLoading) {
        // It may be a row once the page is in: applied then (the last one of each topic).
        updatesWhileLoading.put(update.forumTopicId, update);
        return;
      }
      if (!update.isPinned) {
        // Known as pinned but not loaded as a row: forget it, or the next reorder would pin it again.
        pinnedOrder.remove(update.forumTopicId);
      }
      return;
    }
    TdApi.ForumTopic topic = topics.get(index);
    // Ghost mode: mentions viewed without reading them count as read here.
    int mentions = update.unreadMentionCount;
    boolean readChanged = topic.lastReadInboxMessageId != update.lastReadInboxMessageId;
    boolean pinChanged = topic.isPinned != update.isPinned;
    boolean draftChanged = !sameDraft(topic.draftMessage, update.draftMessage);
    boolean changed = readChanged || pinChanged || draftChanged ||
      topic.lastReadOutboxMessageId != update.lastReadOutboxMessageId ||
      topic.unreadMentionCount != mentions ||
      topic.unreadReactionCount != update.unreadReactionCount ||
      topic.unreadPollVoteCount != update.unreadPollVoteCount ||
      !sameNotificationSettings(topic.notificationSettings, update.notificationSettings);
    topic.isPinned = update.isPinned;
    topic.lastReadInboxMessageId = update.lastReadInboxMessageId;
    topic.lastReadOutboxMessageId = update.lastReadOutboxMessageId;
    topic.unreadMentionCount = mentions;
    topic.unreadReactionCount = update.unreadReactionCount;
    topic.unreadPollVoteCount = update.unreadPollVoteCount;
    topic.notificationSettings = update.notificationSettings;
    topic.draftMessage = update.draftMessage;
    // unread_count isn't part of this update. Reading up to the last message means nothing is left.
    boolean readFully = topic.lastMessage != null && topic.lastReadInboxMessageId >= topic.lastMessage.id;
    if (readFully && topic.unreadCount != 0) {
      topic.unreadCount = 0;
      changed = true;
    }
    if (pinChanged) {
      // Pinned here or elsewhere: it goes on top of the pinned ones (as on the server); unpinned, it falls back to
      // its place by date. No fetch is needed, as order doesn't follow pinning.
      if (update.isPinned) {
        prependPinned(update.forumTopicId);
      } else {
        pinnedOrder.remove(update.forumTopicId);
      }
      index = reposition(index);
    }
    if (changed) {
      notifyChanged(index);

    }
    // Partial reads change the unread count, and a draft the order (which this update doesn't carry): fetch the
    // exact values. Fetching on every update can loop, as fetching a topic may emit this update again.
    if ((readChanged && !readFully) || draftChanged) {
      scheduleRefresh(update.forumTopicId, draftChanged ? REFRESH_DELAY_MS : READ_REFRESH_DELAY_MS);
    }
  }

  // MessageListener (TDLib thread)

  @Override
  public void onNewMessage (TdApi.Message message) {
    if (message.schedulingState != null) {
      return; // in the topic only once it is sent, and then it arrives as another message
    }
    int forumTopicId = forumTopicId(message.topicId);
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      if (message.sendingState == null) {
        ForumRequests.onNewMessage(tdlib, forumTopicId, message);
      } else {
        int index = indexOf(forumTopicId);
        if (index != -1) {
          // A message being sent: TDLib's topic last_message only comes from the server, which doesn't know it yet, so
          // a fetch would return the previous message. Show the clock and the new preview now; the server order is
          // fetched once it is sent.
          topics.get(index).lastMessage = message;
          notifyChanged(index);
          return;
        }
      }
      scheduleRefresh(forumTopicId, applyNewMessage(forumTopicId, message) ? MESSAGE_REFRESH_DELAY_MS : REFRESH_DELAY_MS);
    });
  }

  /** Shows a new message in its row: preview, count and place. Returns false if the topic has to be fetched for that. */
  @UiThread
  private boolean applyNewMessage (int forumTopicId, TdApi.Message message) {
    int index = indexOf(forumTopicId);
    if (index == -1) {
      return false;
    }
    TdApi.ForumTopic topic = topics.get(index);
    if (topic.lastMessage == null || topic.lastMessage.sendingState != null || message.id <= topic.lastMessage.id) {
      return false;
    }
    topic.lastMessage = message;
    if (ForumTopicCounters.isIncomingAfter(message, chatId, forumTopicId, topic.lastReadInboxMessageId)) {
      topic.unreadCount++;
    }
    topic.order = Math.max(topic.order, ForumTopicSnapshotUpdates.order(message));
    notifyChanged(reposition(index));
    return true;
  }

  // NotificationSettingsListener (TDLib thread)

  @Override
  public void onNotificationSettingsChanged (long chatId, TdApi.ChatNotificationSettings settings) {
    if (chatId == this.chatId) {
      notifyDefaultMuteChanged();
    }
  }

  @Override
  public void onNotificationSettingsChanged (TdApi.NotificationSettingsScope scope, TdApi.ScopeNotificationSettings settings) {
    if (scope.getConstructor() == TdApi.NotificationSettingsScopeGroupChats.CONSTRUCTOR) {
      notifyDefaultMuteChanged();
    }
  }

  private void notifyDefaultMuteChanged () {
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      for (Listener listener : listeners) {
        listener.onDefaultMuteChanged(this);
      }
    });
  }

  @Override
  public void onMessageSendSucceeded (TdApi.Message message, long oldMessageId) {
    if (message.schedulingState != null) {
      return;
    }
    int forumTopicId = forumTopicId(message.topicId);
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      ForumRequests.onNewMessage(tdlib, forumTopicId, message);
      int index = indexOf(forumTopicId);
      if (index != -1) {
        TdApi.ForumTopic topic = topics.get(index);
        if (topic.lastMessage != null && topic.lastMessage.id == oldMessageId) {
          // The clock goes away at once; the fetch below brings the server order.
          topic.lastMessage = message;
          notifyChanged(index);
        }
      }
      scheduleRefresh(forumTopicId);
    });
  }

  @Override
  public void onMessageSendFailed (TdApi.Message message, long oldMessageId, TdApi.Error error) {
    int forumTopicId = forumTopicId(message.topicId);
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      int index = indexOf(forumTopicId);
      if (index != -1) {
        TdApi.ForumTopic topic = topics.get(index);
        if (topic.lastMessage != null && topic.lastMessage.id == oldMessageId) {
          // Not pending any more: left as it was, putTopicImpl would keep the pending preview over the server's for good.
          topic.lastMessage = message;
          notifyChanged(index);
        }
      }
      scheduleRefresh(forumTopicId);
    });
  }

  @Override
  public void onMessageContentChanged (long chatId, long messageId, TdApi.MessageContent newContent) {
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      for (int i = 0; i < topics.size(); i++) {
        TdApi.Message lastMessage = topics.get(i).lastMessage;
        if (lastMessage != null && lastMessage.id == messageId) {
          // A copy: an open chat shows the same object, and compares its old content with the new one itself.
          topics.get(i).lastMessage = withContent(lastMessage, newContent);
          notifyChanged(i);
          break;
        }
      }
    });
  }

  static TdApi.Message withContent (TdApi.Message m, TdApi.MessageContent content) {
    return new TdApi.Message(m.id, m.senderId, m.receiverId, m.chatId, m.sendingState, m.schedulingState, m.isOutgoing,
      m.isPinned, m.isFromOffline, m.canBeSaved, m.hasTimestampedMedia, m.isChannelPost, m.isPaidStarSuggestedPost,
      m.isPaidGramSuggestedPost, m.containsUnreadMention, m.containsUnreadPollVotes, m.date, m.editDate, m.forwardInfo,
      m.importInfo, m.interactionInfo, m.unreadReactions, m.factCheck, m.suggestedPostInfo, m.replyTo, m.topicId,
      m.selfDestructType, m.selfDestructIn, m.autoDeleteIn, m.viaBotUserId, m.guestBotCallerId, m.senderBusinessBotUserId,
      m.senderBoostCount, m.senderTag, m.paidMessageStarCount, m.authorSignature, m.mediaAlbumId, m.effectId,
      m.restrictionInfo, m.summaryLanguageCode, content, m.ephemeralContent, m.replyMarkup, m.ephemeralMessageId, m.chatInstance);
  }

  @Override
  public void onMessagesDeleted (long chatId, long[] messageIds) {
    tdlib.ui().post(() -> {
      if (isDestroyed) {
        return;
      }
      ForumRequests.onMessagesDeleted(tdlib, chatId, messageIds);
      for (int i = 0; i < topics.size(); i++) {
        TdApi.ForumTopic topic = topics.get(i);
        if (topic.lastMessage != null) {
          for (long messageId : messageIds) {
            if (topic.lastMessage.id == messageId) {
              if (topic.lastMessage.sendingState != null) {
                // Deleted before it was sent (or after it failed): only this list knows it. Drop it, or
                // putTopicImpl would keep its preview over the server's last message.
                topic.lastMessage = null;
                notifyChanged(i);
              } else {
                deletedPreviews.add(messageId); // shown until the one before it is here
              }
              scheduleRefresh(topic.info.forumTopicId);
              break;
            }
          }
        }
      }
    });
  }

  /** Last messages that were deleted: a list closed before the answer isn't remembered with them. */
  private final java.util.Set<Long> deletedPreviews = new java.util.HashSet<>();

  @Override
  public void performDestroy () {
    destroy(true);
  }

  private void destroy (boolean remember) {
    if (!isDestroyed) {
      isDestroyed = true;
      hadUnfinishedRefresh = refreshesRunning > 0 || resyncsRunning > 0 || resyncScheduledForce || readRefreshSince != 0 ||
        !singleFetches.isEmpty() || !retriedOnce.isEmpty(); // topics waiting for their refresh are overdue then
      for (TdApi.ForumTopic topic : topics) {
        if (topic.lastMessage != null && deletedPreviews.contains(topic.lastMessage.id)) {
          topic.lastMessage = null;
        }
      }
      if (remember && isLoaded && !loadFailed) {
        ForumUnreadBadges.rememberTopics(tdlib, chatId, new ForumTopicMemory.Page(topics.toArray(new TdApi.ForumTopic[0]), pinnedTopicIds(), endReached));
      }
      ForumRequests.cancel(tdlib, this);
      tdlib.ui().removeCallbacks(refreshTask);
      tdlib.ui().removeCallbacks(readRefreshTask);
      tdlib.ui().removeCallbacksAndMessages(retryToken);
      pendingRefresh.clear();
      updatesWhileLoading.clear();
      infosWhileLoading.clear();
      fetchedWhileLoading.clear();
      tdlib.listeners().unsubscribeFromChatUpdates(chatId, this);
      tdlib.listeners().unsubscribeFromMessageUpdates(chatId, this);
      tdlib.listeners().unsubscribeFromSettingsUpdates(this);
      listeners.clear();
    }
  }
}

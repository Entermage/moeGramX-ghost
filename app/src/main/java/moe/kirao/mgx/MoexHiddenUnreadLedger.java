package moe.kirao.mgx;

import java.util.Collection;
import java.util.Collections;
import java.util.NavigableMap;
import java.util.TreeMap;
import java.util.TreeSet;

/**
 * Follows which unread messages of one group come from hidden users, so that a new message or a local read
 * doesn't need another scan of the history. It starts from an exact state (a finished scan, or a chat without
 * unread messages) and gives no answer as soon as the numbers don't add up. Not thread-safe.
 */
final class MoexHiddenUnreadLedger {
  static final int UNKNOWN = -1;
  private static final int MAX_NEW_MESSAGES = 1000;

  private boolean known;
  private long lastReadId, topId;
  private int unreadCount;
  private int deletions;
  private long scannedAfterId;
  private final TreeSet<Long> hidden = new TreeSet<>();
  /** Incoming messages newer than {@link #topId}: whether each comes from a hidden user. */
  private final TreeMap<Long, Boolean> newMessages = new TreeMap<>();

  /** Changes when unread messages may have been deleted: a scan that ran meanwhile describes no state the chat had. */
  int deletions () {
    return deletions;
  }

  /** A scan of the messages after this one starts. Returns {@link #deletions()}: older ones may go meanwhile. */
  int startScan (long lastReadId) {
    scannedAfterId = lastReadId;
    return deletions;
  }

  /** An exact state. Messages that arrived after it, while it was being scanned, are kept. */
  void start (long lastReadId, long topId, int unreadCount, Collection<Long> hiddenIds) {
    if (topId == 0 || known && topId < this.topId) {
      return; // a scan of an older state than the one followed since
    }
    known = true;
    this.lastReadId = lastReadId;
    this.topId = topId;
    this.unreadCount = unreadCount;
    hidden.clear();
    hidden.addAll(hiddenIds);
    newMessages.headMap(topId, true).clear();
  }

  /**
   * The newest message is the only unread one, and visible. An exact state is kept if this may only be its old total
   * next to a newer message: the new total comes later, and is counted from that state. Not so if it ends at this very
   * message (then it began before the message was counted), nor if it was read further since.
   */
  void startWithOnlyVisible (long lastReadId, long messageId) {
    if (known && topId != messageId && lastReadId <= this.lastReadId) return;
    start(lastReadId, messageId, 1, Collections.emptyList());
  }

  void onNewMessage (long messageId, boolean fromHiddenUser) {
    if (known && messageId <= topId) {
      return;
    }
    if (newMessages.size() >= MAX_NEW_MESSAGES) {
      newMessages.clear(); // nobody asked for a long time: the count no longer adds up, and a scan starts over
    }
    newMessages.put(messageId, fromHiddenUser);
  }

  void onMessagesDeleted (long[] messageIds) {
    for (long messageId : messageIds) {
      newMessages.remove(messageId);
      if (messageId > scannedAfterId) {
        deletions++;
      }
      if (known && messageId > lastReadId) {
        known = false; // an unread message may be gone, and only a scan tells which count it leaves
      }
    }
  }

  /**
   * The number of hidden unread messages in the given state of the chat, or {@link #UNKNOWN}.
   * @param topId the newest message, or 0 while it is being sent
   */
  int count (long lastReadId, long topId, int unreadCount) {
    if (unreadCount <= 0) {
      return 0;
    }
    if (!known || lastReadId < this.lastReadId || topId != 0 && topId < this.topId) {
      return UNKNOWN;
    }
    if (topId == 0) {
      topId = this.topId;
    }
    if (lastReadId == this.lastReadId) {
      NavigableMap<Long, Boolean> added = newMessages.headMap(topId, true);
      int expected = this.unreadCount + added.size();
      if (expected != unreadCount) {
        if (topId != this.topId && unreadCount > expected) {
          known = false; // messages came that no update told about
        }
        return UNKNOWN; // or one of the two updates of a new message is still on its way
      }
      for (NavigableMap.Entry<Long, Boolean> message : added.entrySet()) {
        if (message.getValue()) {
          hidden.add(message.getKey());
        }
      }
      added.clear();
      this.topId = topId;
      this.unreadCount = unreadCount;
      return hidden.size();
    }
    if (!newMessages.isEmpty()) {
      return UNKNOWN; // newer than topId, but the new total may count them already
    }
    // Read further: the server tells only the new total, which has to fit the messages known to be read or unread.
    int stillHidden = hidden.tailSet(lastReadId, false).size();
    int hiddenRead = hidden.size() - stillHidden;
    if (topId != this.topId || unreadCount < stillHidden || unreadCount > this.unreadCount - hiddenRead) {
      return UNKNOWN;
    }
    hidden.headSet(lastReadId, true).clear();
    this.lastReadId = lastReadId;
    this.unreadCount = unreadCount;
    return stillHidden;
  }
}

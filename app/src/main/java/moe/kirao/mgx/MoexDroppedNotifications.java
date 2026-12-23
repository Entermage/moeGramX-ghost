package moe.kirao.mgx;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

/**
 * Notifications dropped before anybody saw them. TDLib's total of a group is the number of unread messages, with or
 * without a notification, so it still contains these: they are left out of the number shown.
 *
 * <p>TDLib counts such a message until it works its total out anew: for messages when the chat is read further, for
 * mentions seldom, for both when it starts. It doesn't when the message is deleted. So an entry is kept for as long
 * as TDLib counts it, and only what is still unread is stored for the next start: a message until the chat is read up
 * to it, a mention until it is read itself, as reading the chat leaves it unread. After a long time offline TDLib can
 * also count anew at the same read position: messages deleted before are then left out once too often until it moves.
 *
 * <p>Used on the notification thread only.
 */
public final class MoexDroppedNotifications {
  public interface Storage {
    void save (int notificationId, int groupId, long chatId, long messageId, boolean isMention);
    void remove (int notificationId);
    void removeAll ();
  }

  /** More unread messages than this without a notification make the number too high, nothing else. */
  public static final int MAX_COUNT = 200;

  private static final class Entry {
    final int groupId;
    final long chatId, messageId;
    boolean isMention;
    boolean isStored;
    boolean isRestored; // from before this start of TDLib, and not counted since
    boolean isPending; // a push that TDLib still has: it takes it out of the total itself once the message arrives
    boolean isGone; // no unread message anymore, but still in the total
    long goneWhenReadUpTo;

    Entry (int groupId, long chatId, long messageId) {
      this.groupId = groupId;
      this.chatId = chatId;
      this.messageId = messageId;
    }
  }

  private final Storage storage;
  private final TreeMap<Integer, Entry> entries = new TreeMap<>(); // by notification: later ones have greater ids

  public MoexDroppedNotifications (Storage storage) {
    this.storage = storage;
  }

  /** TDLib starts: it counts what is unread now. Followed by {@link #restore} for everything stored. */
  public void onStart () {
    entries.clear();
  }

  public void restore (int notificationId, int groupId, long chatId, long messageId, boolean isMention) {
    Entry entry = new Entry(groupId, chatId, messageId);
    entry.isMention = isMention;
    entry.isStored = entry.isRestored = true;
    entries.put(notificationId, entry);
  }

  /** The pin of a group of mentions, which TDLib was asked to remove: it doesn't count it anymore at the next start. */
  public void addPin (int notificationId, int groupId, long chatId, long messageId) {
    Entry entry = new Entry(groupId, chatId, messageId);
    entry.isMention = true;
    entries.put(notificationId, entry);
    trim();
  }

  /** The notification of a message, which TDLib was asked to remove. */
  public void add (int notificationId, int groupId, long chatId, long messageId, boolean isMention) {
    Entry entry = new Entry(groupId, chatId, messageId);
    entry.isMention = isMention;
    entry.isStored = true;
    entries.put(notificationId, entry);
    storage.save(notificationId, groupId, chatId, messageId, isMention);
    trim();
  }

  private void trim () {
    while (entries.size() > MAX_COUNT) {
      Map.Entry<Integer, Entry> oldest = entries.pollFirstEntry();
      if (oldest.getValue().isStored) storage.remove(oldest.getKey());
    }
  }

  /** A push that came before its message, and that TDLib keeps until then. */
  public void addPending (int notificationId, int groupId, long chatId, long messageId) {
    Entry entry = new Entry(groupId, chatId, messageId);
    entry.isPending = true;
    entries.put(notificationId, entry);
  }

  /** The same, but TDLib was asked to remove it: then it no longer takes it out of the total. */
  public void addRemovedPush (int notificationId, int groupId, long chatId, long messageId, long lastReadMessageId) {
    Entry entry = new Entry(groupId, chatId, messageId);
    entry.isGone = true;
    entry.goneWhenReadUpTo = lastReadMessageId;
    entries.put(notificationId, entry);
  }

  public void onRemovedByTdlib (int[] notificationIds) {
    if (notificationIds == null || entries.isEmpty()) return;
    for (int notificationId : notificationIds) {
      Entry entry = entries.get(notificationId);
      if (entry != null && entry.isPending) entries.remove(notificationId);
    }
  }

  /**
   * @param messageIds in ascending order
   * @param lastReadMessageId the chat's read position when they were deleted
   */
  public void onMessagesDeleted (long chatId, long[] messageIds, long lastReadMessageId) {
    Iterator<Map.Entry<Integer, Entry>> iterator = entries.entrySet().iterator();
    while (iterator.hasNext()) {
      Map.Entry<Integer, Entry> item = iterator.next();
      Entry entry = item.getValue();
      if (entry.chatId != chatId || !entry.isStored || Arrays.binarySearch(messageIds, entry.messageId) < 0) continue;
      storage.remove(item.getKey());
      entry.isStored = false;
      if (entry.isRestored || !entry.isMention && entry.messageId <= lastReadMessageId) {
        // TDLib hasn't counted this group since it started, or counted it anew when the message was read.
        iterator.remove();
      } else {
        entry.isGone = true;
        entry.goneWhenReadUpTo = lastReadMessageId;
      }
    }
  }

  /** A mention was read by itself. TDLib goes on counting it, until it starts again. */
  public void onMentionRead (long chatId, long messageId) {
    onMentionsRead(chatId, messageId);
  }

  /** The chat has no unread mentions left. TDLib tells of those read all at once only by this. */
  public void onAllMentionsRead (long chatId) {
    onMentionsRead(chatId, 0);
  }

  /** The chats with a mention that wasn't read as far as known: nothing tells of those read while the app wasn't there. */
  public Set<Long> chatsWithMentions () {
    Set<Long> chatIds = new HashSet<>();
    for (Entry entry : entries.values()) {
      if (entry.isMention && entry.isStored) chatIds.add(entry.chatId);
    }
    return chatIds;
  }

  private void onMentionsRead (long chatId, long messageId) {
    Iterator<Map.Entry<Integer, Entry>> iterator = entries.entrySet().iterator();
    while (iterator.hasNext()) {
      Map.Entry<Integer, Entry> item = iterator.next();
      Entry entry = item.getValue();
      if (entry.chatId == chatId && (messageId == 0 || entry.messageId == messageId) && entry.isMention && entry.isStored) {
        entry.isStored = false;
        storage.remove(item.getKey());
        if (entry.isRestored) iterator.remove(); // not counted yet since TDLib started, and it won't be
      }
    }
  }

  /** How many messages in the total TDLib gave for this group have no notification. */
  public int count (int groupId, long chatId, boolean areMentions, int totalCount, long lastReadMessageId) {
    int count = 0;
    Iterator<Map.Entry<Integer, Entry>> iterator = entries.entrySet().iterator();
    while (iterator.hasNext()) {
      Map.Entry<Integer, Entry> item = iterator.next();
      final int notificationId = item.getKey(); // removal may put another entry into this node
      Entry entry = item.getValue();
      if (entry.groupId != groupId) continue;
      // TDLib may give the number of a group that ended to another chat.
      if (totalCount != 0 && entry.chatId == chatId && isCounted(entry, areMentions, lastReadMessageId)) {
        entry.isRestored = false;
        entry.isMention = areMentions;
        count++;
      } else {
        iterator.remove();
        if (entry.isStored) storage.remove(notificationId);
      }
    }
    return count;
  }

  private static boolean isCounted (Entry entry, boolean areMentions, long lastReadMessageId) {
    if (entry.isPending) return true;
    if (entry.isGone) return areMentions || lastReadMessageId <= entry.goneWhenReadUpTo;
    return areMentions || entry.messageId > lastReadMessageId;
  }

  /** Also what is stored, but not restored yet. */
  public void clear () {
    entries.clear();
    storage.removeAll();
  }

  public int size () {
    return entries.size();
  }
}

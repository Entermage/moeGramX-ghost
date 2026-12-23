package moe.kirao.mgx.topics;

import org.drinkless.tdlib.TdApi;
import java.util.HashMap;
import java.util.Map;
import java.util.NavigableMap;
import java.util.TreeMap;

/** Updates observed after a metadata request started must survive its older response. UI thread only. */
final class ForumTopicSnapshotUpdates {
  private static final int MAX_TOPICS = 256, MAX_MESSAGES = 256;
  private static final class Delta {
    TdApi.ForumTopicInfo info;
    TdApi.UpdateForumTopic update;
    /** By id: those newer than the last message of the answer weren't known to it. */
    final TreeMap<Long, TdApi.Message> messages = new TreeMap<>();
  }
  private final Map<Integer, Delta> topics = new HashMap<>();
  private boolean overflow;

  private Delta topic (int id) {
    Delta delta = topics.get(id);
    if (delta == null) {
      if (topics.size() >= MAX_TOPICS) { overflow = true; return null; }
      delta = new Delta();
      topics.put(id, delta);
    }
    return delta;
  }

  void record (TdApi.ForumTopicInfo info) {
    Delta delta = topic(info.forumTopicId);
    if (delta != null) delta.info = info;
  }

  void record (TdApi.UpdateForumTopic update) {
    Delta delta = topic(update.forumTopicId);
    if (delta != null) delta.update = update;
  }

  void record (int forumTopicId, TdApi.Message message) {
    Delta delta = topic(forumTopicId);
    if (delta == null) return;
    delta.messages.put(message.id, message);
    if (delta.messages.size() > MAX_MESSAGES) delta.messages.pollFirstEntry();
  }

  void forget (long[] messageIds) {
    for (Delta delta : topics.values()) for (long messageId : messageIds) delta.messages.remove(messageId);
  }

  boolean overflowed () { return overflow; }

  /** As TDLib orders topics: by date, then by the server's message id. */
  static long order (TdApi.Message lastMessage) {
    return ((long) lastMessage.date << 32) + (lastMessage.id >> 20);
  }

  private TdApi.ForumTopic apply (TdApi.ForumTopic value) {
    if (value == null || value.info == null) return value;
    Delta delta = topics.get(value.info.forumTopicId);
    if (delta == null) return value;
    TdApi.UpdateForumTopic update = delta.update;
    long readInbox = update != null ? Math.max(value.lastReadInboxMessageId, update.lastReadInboxMessageId) : value.lastReadInboxMessageId;
    int unread = update != null && value.lastMessage != null && readInbox >= value.lastMessage.id ? 0 : value.unreadCount;
    TdApi.Message lastMessage = value.lastMessage;
    long order = value.order;
    NavigableMap<Long, TdApi.Message> newer = delta.messages.tailMap(lastMessage != null ? lastMessage.id : 0, false);
    if (!newer.isEmpty()) {
      lastMessage = newer.lastEntry().getValue();
      order = Math.max(order, order(lastMessage));
      for (TdApi.Message message : newer.values()) if (!message.isOutgoing && message.id > readInbox) unread++;
    }
    return new TdApi.ForumTopic(delta.info != null ? delta.info : value.info, lastMessage, order,
      update != null ? update.isPinned : value.isPinned, unread, readInbox,
      update != null ? Math.max(value.lastReadOutboxMessageId, update.lastReadOutboxMessageId) : value.lastReadOutboxMessageId,
      update != null ? update.unreadMentionCount : value.unreadMentionCount,
      update != null ? update.unreadReactionCount : value.unreadReactionCount,
      update != null ? update.unreadPollVoteCount : value.unreadPollVoteCount,
      update != null ? update.notificationSettings : value.notificationSettings,
      update != null ? update.draftMessage : value.draftMessage);
  }

  TdApi.Object apply (TdApi.Object value) {
    if (value instanceof TdApi.ForumTopic) return apply((TdApi.ForumTopic) value);
    if (value instanceof TdApi.ForumTopics && !topics.isEmpty()) {
      TdApi.ForumTopics page = (TdApi.ForumTopics) value;
      TdApi.ForumTopic[] merged = page.topics.clone();
      for (int i = 0; i < merged.length; i++) merged[i] = apply(merged[i]);
      return new TdApi.ForumTopics(page.totalCount, merged, page.nextOffsetDate, page.nextOffsetMessageId, page.nextOffsetForumTopicId);
    }
    return value;
  }
}

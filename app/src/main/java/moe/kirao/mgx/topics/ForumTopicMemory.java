package moe.kirao.mgx.topics;

import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import me.vkryl.core.collection.IntList;

/**
 * The first topics of a forum as last known, so that its topic list opens with rows on it instead of a spinner: from
 * the page its chat list badge loaded or from its topic list once that was closed, kept from the updates that come
 * since. For display only: once the list is on screen, the server's first page takes their place. A list that comes back
 * on screen takes from here what changed while it was covered. UI thread only.
 */
final class ForumTopicMemory {
  /** As many as one answer of the server can confirm. */
  static final int MAX_TOPICS = 100;
  /** Kept for a list that is covered, which comes back with all of its rows. */
  static final int MAX_COVERED_TOPICS = 300;

  static final class Page {
    final TdApi.ForumTopic[] topics;
    private int[] pinnedTopicIds;
    /** Whether the forum had no other topics. */
    final boolean endReached;
    /** As many of the topics came together. The others were known before, below them: only a list that has them wants them. */
    private final int length;

    Page (TdApi.ForumTopic[] topics, int[] pinnedTopicIds, boolean endReached) {
      this(topics, pinnedTopicIds, endReached, topics.length);
    }

    private Page (TdApi.ForumTopic[] topics, int[] pinnedTopicIds, boolean endReached, int length) {
      this.topics = topics;
      this.pinnedTopicIds = pinnedTopicIds;
      this.endReached = endReached;
      this.length = length;
    }

    int[] pinnedTopicIds () {
      return pinnedTopicIds;
    }

    @Nullable
    TdApi.ForumTopic find (int forumTopicId) {
      for (TdApi.ForumTopic topic : topics) {
        if (topic.info.forumTopicId == forumTopicId) return topic;
      }
      return null;
    }

    private boolean isPinned (int forumTopicId) {
      TdApi.ForumTopic topic = find(forumTopicId);
      if (topic != null) return topic.isPinned;
      for (int id : pinnedTopicIds) {
        if (id == forumTopicId) return true;
      }
      return false;
    }

    /** Lists change their topics in place, and an answer may be shared by several of them. */
    private Page copy (int maxTopics) {
      TdApi.ForumTopic[] copies = new TdApi.ForumTopic[Math.min(topics.length, maxTopics)];
      for (int i = 0; i < copies.length; i++) copies[i] = ForumTopicMemory.copy(topics[i], topics[i].lastMessage, topics[i].order);
      return new Page(copies, pinnedTopicIds, endReached && copies.length == topics.length, Math.min(length, copies.length));
    }

    /** With the topics known before that aren't on this page. A pinned one would be: the server lists them first. */
    private Page above (Page before) {
      Set<Integer> known = new HashSet<>();
      List<TdApi.ForumTopic> all = new ArrayList<>(topics.length + before.topics.length);
      for (TdApi.ForumTopic topic : topics) {
        known.add(topic.info.forumTopicId);
        all.add(topic);
      }
      for (TdApi.ForumTopic topic : before.topics) {
        if (!topic.isPinned && !known.contains(topic.info.forumTopicId)) all.add(topic);
      }
      return new Page(all.toArray(new TdApi.ForumTopic[0]), pinnedTopicIds, false, topics.length);
    }
  }

  private @Nullable Page page;

  void put (Page page) {
    final Page before = this.page;
    this.page = page.topics.length == 0 ? null :
      (before != null && !page.endReached ? page.above(before) : page).copy(MAX_COVERED_TOPICS);
  }

  /** A first page as the server sent it. */
  void put (TdApi.ForumTopics result) {
    put(new Page(result.topics, ForumTopicList.serverPinnedIds(result.topics),
      ForumTopicList.endOfPage(result.topics.length, result.topics.length, result.totalCount, 0, 0, 0,
        result.nextOffsetDate, result.nextOffsetMessageId, result.nextOffsetForumTopicId)));
  }

  /** For a list that opens. */
  @Nullable
  Page get () {
    return page != null ? page.copy(Math.min(MAX_TOPICS, page.length)) : null;
  }

  /** For a list that had these topics before it was covered. */
  @Nullable
  Page getCovered () {
    return page != null ? page.copy(MAX_COVERED_TOPICS) : null;
  }

  private int indexOf (int forumTopicId) {
    if (page != null) {
      for (int i = 0; i < page.topics.length; i++) {
        if (page.topics[i].info.forumTopicId == forumTopicId) return i;
      }
    }
    return -1;
  }

  private void apply (int index, ForumTopicSnapshotUpdates updates) {
    page.topics[index] = (TdApi.ForumTopic) updates.apply(page.topics[index]);
  }

  void onTopicInfo (TdApi.ForumTopicInfo info) {
    int index = indexOf(info.forumTopicId);
    if (index != -1) {
      ForumTopicSnapshotUpdates updates = new ForumTopicSnapshotUpdates();
      updates.record(info);
      apply(index, updates);
    }
  }

  void onTopicUpdated (TdApi.UpdateForumTopic update) {
    if (page != null && page.isPinned(update.forumTopicId) != update.isPinned) {
      // As in the list: a pinned one goes on top of the others.
      IntList ids = new IntList(page.pinnedTopicIds.length + 1);
      if (update.isPinned) ids.append(update.forumTopicId);
      for (int id : page.pinnedTopicIds) {
        if (id != update.forumTopicId) ids.append(id);
      }
      page.pinnedTopicIds = ids.get();
    }
    int index = indexOf(update.forumTopicId);
    if (index != -1) {
      ForumTopicSnapshotUpdates updates = new ForumTopicSnapshotUpdates();
      updates.record(update);
      apply(index, updates);
    }
  }

  void onMessage (int forumTopicId, TdApi.Message message) {
    int index = message.schedulingState == null && message.sendingState == null ? indexOf(forumTopicId) : -1;
    if (index != -1) {
      ForumTopicSnapshotUpdates updates = new ForumTopicSnapshotUpdates();
      updates.record(forumTopicId, message);
      apply(index, updates);
    }
  }

  /** A message that was being sent was sent, or failed: it isn't on its way any more. */
  void onMessageSent (long oldMessageId, TdApi.Message message) {
    int index = message.schedulingState == null ? indexOfLast(oldMessageId) : -1;
    if (index != -1) {
      TdApi.ForumTopic topic = page.topics[index];
      page.topics[index] = copy(topic, message, message.sendingState == null ?
        Math.max(topic.order, ForumTopicSnapshotUpdates.order(message)) : topic.order);
    }
  }

  void onMessageContentChanged (long messageId, TdApi.MessageContent newContent) {
    int index = indexOfLast(messageId);
    if (index != -1) {
      TdApi.ForumTopic topic = page.topics[index];
      page.topics[index] = copy(topic, ForumTopicList.withContent(topic.lastMessage, newContent), topic.order);
    }
  }

  /** What was before a deleted last message isn't known, but the message isn't shown again. */
  void onMessagesDeleted (long[] messageIds) {
    for (long messageId : messageIds) {
      int index = indexOfLast(messageId);
      if (index != -1) {
        page.topics[index] = copy(page.topics[index], null, page.topics[index].order);
      }
    }
  }

  private int indexOfLast (long messageId) {
    if (page != null) {
      for (int i = 0; i < page.topics.length; i++) {
        TdApi.Message last = page.topics[i].lastMessage;
        if (last != null && last.id == messageId) return i;
      }
    }
    return -1;
  }

  private static TdApi.ForumTopic copy (TdApi.ForumTopic topic, @Nullable TdApi.Message lastMessage, long order) {
    return new TdApi.ForumTopic(topic.info, lastMessage, order, topic.isPinned,
      topic.unreadCount, topic.lastReadInboxMessageId, topic.lastReadOutboxMessageId,
      topic.unreadMentionCount, topic.unreadReactionCount, topic.unreadPollVoteCount,
      topic.notificationSettings, topic.draftMessage);
  }
}

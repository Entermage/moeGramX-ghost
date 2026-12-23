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
 * File created on 10/09/2015 at 16:45
 */
package org.thunderdog.challegram.component.chat;

import android.content.Context;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.U;
import org.thunderdog.challegram.config.Config;
import org.thunderdog.challegram.data.TGMessage;
import org.thunderdog.challegram.data.TGMessageBotInfo;
import org.thunderdog.challegram.data.TGMessageMedia;
import org.thunderdog.challegram.data.TGMessagePoll;
import org.thunderdog.challegram.data.ThreadInfo;
import org.thunderdog.challegram.mediaview.data.MediaItem;
import org.thunderdog.challegram.navigation.ViewController;
import org.thunderdog.challegram.ui.ListItem;
import org.thunderdog.challegram.v.MessagesRecyclerView;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

import me.vkryl.core.lambda.Filter;
import tgx.td.MessageId;

public class MessagesAdapter extends RecyclerView.Adapter<MessagesHolder> {
  private static final int INITIAL_CAPACITY = 15;

  private final Context context;
  private final MessagesManager manager;
  private @Nullable TdApi.ChatType chatType;
  private @Nullable ArrayList<TGMessage> items;

  private final @Nullable ViewController<?> themeProvider;

  public MessagesAdapter (Context context, MessagesManager manager, @Nullable ViewController<?> themeProvider) {
    this.context = context;
    this.manager = manager;
    this.themeProvider = themeProvider;
  }

  public void invalidateAllMessages () {
    if (items != null) {
      for (TGMessage message : items) {
        message.invalidate();
      }
    }
    MessagesRecyclerView recyclerView = manager.controller().getMessagesView();
    if (recyclerView != null) {
      recyclerView.invalidate();
    }
  }

  public void checkAllMessages () {
    if (items != null) {
      for (TGMessage message : items) {
        message.checkHighlightedText();
      }
    }
  }

  public void setChatType (@Nullable TdApi.ChatType info) {
    this.chatType = info;
  }

  @Override
  public @NonNull MessagesHolder onCreateViewHolder (ViewGroup parent, int viewType) {
    return MessagesHolder.create(context, manager, viewType, themeProvider);
  }

  @Override
  public void onBindViewHolder (MessagesHolder holder, int position) {
    switch (holder.getItemViewType()) {
      case ListItem.TYPE_CHAT_EMPTY: {
        manager.setEmptyText((TextView) holder.itemView, items != null);
        break;
      }
      case ListItem.TYPE_SECRET_CHAT_INFO:
      case ListItem.TYPE_SECRET_CHAT_INFO_BUBBLE: {
        break;
      }
      default: {
        if (items != null) {
          TGMessage msg = items.get(position);
          if (chatType != null) {
            msg.autoDownloadContent(chatType);
          }
          holder.setMessage(msg);
        }
        break;
      }
    }
  }

  public int findMessageByMediaItem (MediaItem item) {
    if (items != null && !items.isEmpty()) {
      switch (item.getType()) {
        case MediaItem.TYPE_PHOTO:
        case MediaItem.TYPE_VIDEO:
        case MediaItem.TYPE_CHAT_PROFILE:
        case MediaItem.TYPE_GIF: {
          int i = 0;
          for (TGMessage msg : items) {
            if (msg.isDescendantOrSelf(item.getSourceMessageId()) || item.getSourceMessage() == msg) {
              return i;
            }
            i++;
          }
          break;
        }
      }
    }
    return -1;
  }

  @Override
  public int getItemCount () {
    return items == null || items.isEmpty() ? 1 : items.size();
  }

  public boolean updateLocale () {
    final int firstItemViewType = getItemViewType(0);
    if (firstItemViewType == ListItem.TYPE_CHAT_EMPTY || firstItemViewType == ListItem.TYPE_SECRET_CHAT_INFO) {
      notifyItemChanged(0);
      return true;
    }
    if (items == null) {
      return true;
    }
    boolean updated = false;
    for (TGMessage msg : items) {
      if (msg.updateLocale()) {
        updated = true;
      }
    }
    return updated;
  }

  @Override
  public int getItemViewType (int position) {
    if (items == null || items.isEmpty() || position >= items.size() || position < 0) {
      return items != null && manager.isSecretChat() ? (manager.useBubbles() ? ListItem.TYPE_SECRET_CHAT_INFO_BUBBLE : ListItem.TYPE_SECRET_CHAT_INFO) : ListItem.TYPE_CHAT_EMPTY;
    } else {
      int viewType;
      TGMessage msg = items.get(position);
      if (msg.needComplexReceiver() || msg instanceof TGMessageMedia || (msg instanceof TGMessagePoll && !((TGMessagePoll) msg).isAnonymous())) {
        viewType = /*msg.hasReply() ? MessagesHolder.TYPE_MESSAGE_COMPLEX_MEDIA_REPLY :*/ ListItem.TYPE_MESSAGE_COMPLEX_MEDIA;
      } else {
        boolean isMedia = msg.needGifReceiver() || msg.needImageReceiver();
        viewType = isMedia ? (/*msg.hasReply() ? MessagesHolder.TYPE_MESSAGE_MEDIA_REPLY :*/ ListItem.TYPE_MESSAGE_MEDIA) : (/*msg.hasReply() ? MessagesHolder.TYPE_MESSAGE_REPLY :*/ ListItem.TYPE_MESSAGE);
      }
      if (msg.needViewGroup()) {
        viewType += ListItem.TYPE_MESSAGE_VIEW_GROUP;
      }
      return viewType;
    }
  }

  // View manipulation

  @Override
  public void onViewAttachedToWindow (MessagesHolder holder) {
    holder.attach();
  }

  @Override
  public void onViewDetachedFromWindow (MessagesHolder holder) {
    holder.detach();
  }

  // Data getters

  public TGMessage getTopMessage () {
    final ArrayList<TGMessage> items = this.items;
    if (items == null)
      return null;
    // FIXME #thread-safe Replace this dumb crash fix with proper thread safety
    try {
      return getMessage(items.size() - 1);
    } catch (IndexOutOfBoundsException e) {
      return getTopMessage();
    }
  }

  public TGMessage getBottomMessage () {
    return getMessage(0);
  }

  public TGMessage getBottomActiveMessage () {
    int index = indexOfMessage(m -> !m.isSponsoredMessage());
    return getMessage(index);
  }

  public TGMessage getTopActiveMessage () {
    int index = indexOfMessageReverse(m -> !m.isSponsoredMessage());
    return getMessage(index);
  }

  public TGMessage getMessage (int index) {
    final ArrayList<TGMessage> items = this.items;
    try {
      return items == null || index < 0 || index >= items.size() ? null : items.get(index);
    } catch (IndexOutOfBoundsException e) {
      return null; // Removed meanwhile: the loader asks from its thread, too.
    }
  }

  public TGMessage getItem (int index) {
    return items == null ? null : items.get(index);
  }

  public void replaceItem (int index, TGMessage msg) {
    if (items != null) {
      TGMessage previous = items.get(index);
      if (previous.isFirstUnread()) {
        msg.setShowUnreadBadge(true);
      }
      previous.onDestroy();
      items.set(index, msg);
      // The newer neighbour has never been merged with the replacement
      int newestIndex = TGMessage.remergeItems(items, index, Math.max(index - 1, 0));
      int oldestIndex = Math.min(index + 1, items.size() - 1);
      notifyItemRangeChanged(newestIndex, oldestIndex - newestIndex + 1);
    }
  }

  /** For a message that comes after the row at the index was added, but belongs before it. */
  public void insertMessage (int index, TGMessage message) {
    items.add(index, message);
    notifyItemInserted(index);
    int newestIndex = TGMessage.remergeItems(items, index, Math.max(index - 1, 0));
    int oldestIndex = Math.min(index + 1, items.size() - 1);
    notifyItemRangeChanged(newestIndex, oldestIndex - newestIndex + 1);
  }

  public int getMessageCount () {
    return items == null ? 0 : items.size();
  }

  public TdApi.Message tryFindMessage (long chatId, long messageId) {
    if (items == null)
      return null;
    try {
      for (TGMessage msg : items) {
        if (msg.getChatId() == chatId) {
          TdApi.Message message = msg.getMessage(messageId);
          if (message != null) {
            return message;
          }
        }
      }
    } catch (Throwable t) {
      Log.i("Error occured during message lookup", t);
    }
    return null;
  }

  public TGMessage findMessageById (long messageId) {
    if (items == null) {
      return null;
    }
    for (TGMessage msg : items) {
      if (msg.getId() == messageId) {
        return msg;
      }
    }
    return null;
  }

  public @Nullable ArrayList<TGMessage> getItems () {
    return items;
  }

  // Index getters

  public int indexOfMessageContainer (MessageId messageId) {
    if (items != null) {
      int i = 0;
      for (TGMessage item : items) {
        if (item.getChatId() == messageId.getChatId() && item.isDescendantOrSelf(messageId.getMessageId(), messageId.getOtherMessageIds())) {
          return i;
        }
        i++;
      }
    }
    return -1;
  }

  public int indexOfMessageContainer (long messageId) {
    if (items == null) {
      return -1;
    }
    int i = 0;
    for (TGMessage item : items) {
      if (item.isDescendantOrSelf(messageId)) {
        return i;
      }
      i++;
    }
    return -1;
  }

  // Data deletion

  public void clear (boolean reset) {
    int oldItemCount = getItemCount();
    if (reset) {
      if (items != null && items.size() > 0) {
        for (TGMessage msg : items) {
          msg.onDestroy();
        }
      }
      items = null;
    } else if (items != null) {
      for (TGMessage msg : items) {
        msg.onDestroy();
      }
      items.clear();
    }
    U.notifyItemsReplaced(this, oldItemCount);
  }

  public void moveItem (int fromIndex, int toIndex) {
    if (items == null || fromIndex == toIndex) {
      return;
    }
    TGMessage msg = items.remove(fromIndex);
    items.add(toIndex, msg);

    TGMessage topMessage = getMessage(toIndex + 1);

    msg.mergeWith(topMessage, toIndex == 0);
    msg.rebuildLayout();

    if (topMessage != null) {
      topMessage.mergeWith(getMessage(toIndex + 2), false);
      topMessage.rebuildLayout();
    }

    notifyItemMoved(fromIndex, toIndex);
    if (topMessage != null) {
      notifyItemRangeChanged(toIndex, 2);
    } else {
      notifyItemChanged(toIndex);
    }

    int lookupIndex = fromIndex < toIndex ? fromIndex - 1 : toIndex;

    TGMessage currentMessage = getMessage(lookupIndex);
    TGMessage bottomMessage = getMessage(lookupIndex - 1);

    if (bottomMessage != null) {
      bottomMessage.mergeWith(currentMessage, lookupIndex == 1);
      bottomMessage.rebuildLayout();
      notifyItemChanged(lookupIndex - 1);
    } else if (currentMessage != null) {
      currentMessage.mergeWith(getMessage(lookupIndex + 1), lookupIndex == 0);
      currentMessage.rebuildLayout();
      notifyItemChanged(lookupIndex);
    }
  }

  public TGMessage removeItem (int index) {
    if (items == null) {
      return null;
    }
    TGMessage msg = items.remove(index);
    msg.onDestroy();
    notifyItemRemoved(index);
    if (items.size() != 0) {
      int fromIndex = Math.max(index - 1, 0);
      int newestIndex = TGMessage.remergeItems(items, fromIndex, fromIndex);
      // The older neighbour may now end its group
      int oldestIndex = index > 0 ? Math.min(index, items.size() - 1) : fromIndex;
      notifyItemRangeChanged(newestIndex, oldestIndex - newestIndex + 1);
    } else {
      notifyItemRangeInserted(0, getItemCount());
    }
    return msg;
  }

  // Data insertion

  public void reset (TGMessage message) {
    int oldItemCount = getItemCount();
    if (items != null) {
      for (TGMessage msg : items) {
        msg.onDestroy();
      }
      items.clear();
    }
    if (message == null) {
      if (items != null) {
        items = null;
        U.notifyItemsReplaced(this, oldItemCount);
      }
    } else {
      if (items == null) {
        items = new ArrayList<>(INITIAL_CAPACITY);
      }
      items.add(message);
      U.notifyItemsReplaced(this, oldItemCount);
    }
  }

  public boolean hasUnreadSeparator () {
    if (items != null) {
      for (TGMessage item : items) {
        if (item.hasUnreadBadge()) {
          return true;
        }
      }
    }
    return false;
  }

  public int indexOfMessageWithUnreadSeparator () {
    return indexOfMessageWithUnreadSeparator(0, items != null ? items.size() - 1 : -1);
  }

  public int indexOfMessageWithUnreadSeparator (int fromIndex, int toIndex) {
    if (items == null) {
      return -1;
    }
    for (int i = Math.max(0, fromIndex); i <= toIndex && i < items.size(); i++) {
      if (items.get(i).hasUnreadBadge()) {
        return i;
      }
    }
    return -1;
  }

  public boolean addMessage (TGMessage message, boolean top, boolean needScrollToBottom) {
    if (!top && !needScrollToBottom) {
      AtomicBoolean tempRes = new AtomicBoolean();
      manager.maintainScrollPositionAndOffset(() -> {
        boolean res = addMessageImpl(message, top, needScrollToBottom);
        tempRes.set(res);
        return !res;
      });
      return tempRes.get();
    } else {
      return addMessageImpl(message, top, needScrollToBottom);
    }
  }

  private boolean hasMessageContainer (TGMessage message) {
    if (items == null) {
      return false;
    }
    final long messageId = message.getId();
    // An own message keeps its row once it is sent, but is then newer than those that came meanwhile
    final boolean isOrderedByIds = !manager.needSort() && !message.isOutgoing();
    for (TGMessage item : items) {
      if (item.isDescendantOrSelf(messageId)) {
        return true;
      }
      // Sponsored messages have ids out of the order of the others, and a sorted list, e.g. of
      // scheduled messages, is ordered by dates
      if (isOrderedByIds && !item.isSponsoredMessage() && item.getBiggestId() < messageId) {
        return false;
      }
    }
    return false;
  }

  public boolean addMessageImpl (TGMessage message, boolean top, boolean needScrollToBottom) {
    if (manager.needRemoveDuplicates() && hasMessageContainer(message))
      return false;

    if (manager.needSort() && items != null && !items.isEmpty()) {
      int index = Collections.binarySearch(items, message);
      if (index < 0) {
        index = (-index) - 1;
        TGMessage topMessage = index < items.size() ? items.get(index) : null;
        TGMessage bottomMessage = index > 0 && index - 1 < items.size() ? items.get(index - 1) : null;

        message.mergeWith(topMessage, index == 0);
        message.prepareLayout();
        if (topMessage != null) {
          notifyItemChanged(index);
        }

        items.add(index, message);
        notifyItemInserted(index);

        if (bottomMessage != null) {
          int newestIndex = TGMessage.remergeItems(items, index - 1, index - 1);
          notifyItemRangeChanged(newestIndex, index - newestIndex);
        }

        if (message.isScheduled() && message.isNotSent() && index != 0) {
          manager.controller().highlightMessage(message.toMessageId());
          return true;
        }

        return false;
      }
    }

    TGMessage bottomMessage = top ? null : getMessage(0);
    TGMessage topMessage = top ? getMessage(getMessageCount() - 1) : null;
    boolean hasFollowingSponsoredMessage = bottomMessage != null && bottomMessage.isSponsoredMessage();

    if (hasFollowingSponsoredMessage && items != null) {
      for (TGMessage msg : items) {
        if (!msg.isSponsoredMessage()) {
          bottomMessage = msg;
          break;
        }
      }
    }

    if (!top) {
      if (!message.isOld()) {
        message.markAsBeingAdded(true);
      }
      if (!message.isSponsoredMessage() && (!needScrollToBottom || message.isOld()) && !message.isOutgoing() && message.checkIsUnread(false) && !hasUnreadSeparator()) {
        TdApi.Chat chat = message.tdlib().chat(message.getChatId());
        if (chat != null) {
          ThreadInfo messageThread = message.messagesController().getMessageThread();
          if (messageThread != null) {
            message.setShowUnreadBadge(messageThread.hasUnreadMessages(chat));
          } else {
            message.setShowUnreadBadge(chat.unreadCount > 0);
          }
        }
      }
    }
    message.mergeWith(bottomMessage, !top || this.items == null || this.items.isEmpty());
    if (bottomMessage != null && getBottomMessage().isSponsoredMessage() && !message.isSponsoredMessage()) {
      bottomMessage.setNeedExtraPresponsoredPadding(false);
      bottomMessage.setNeedExtraPadding(false);
      message.setNeedExtraPresponsoredPadding(true);
    }
    message.prepareLayout();
    if (items == null) {
      items = new ArrayList<>(INITIAL_CAPACITY);
    }
    int prevSize = items.size();
    if (top) {
      items.add(message);
      if (prevSize == 0) {
        notifyItemChanged(0);
      } else {
        notifyItemInserted(items.size() - 1);
        // The previous top message may now merge with the new one, so its newer neighbours may change too
        int newestIndex = TGMessage.remergeItems(items, prevSize - 1, prevSize - 1);
        notifyItemRangeChanged(newestIndex, prevSize - newestIndex);
      }
    } else {
      int insertionIndex = hasFollowingSponsoredMessage ? 1 : 0;
      if (bottomMessage != null) {
        notifyItemChanged(insertionIndex);
      }
      items.add(insertionIndex, message);
      if (prevSize == 0) {
        notifyItemChanged(0);
      } else {
        notifyItemInserted(insertionIndex);
        if (insertionIndex + 1 < items.size()) {
          notifyItemChanged(insertionIndex + 1);
        }
        if (insertionIndex > 0) {
          notifyItemChanged(insertionIndex - 1);
        }
      }
    }

    return false;
  }

  public void resetMessages (ArrayList<TGMessage> items) {
    int oldItemCount = getItemCount();

    if (this.items == null) {
      this.items = new ArrayList<>(INITIAL_CAPACITY);
    } else {
      this.items.clear();
    }
    this.items.addAll(items);
    U.notifyItemsReplaced(this, oldItemCount);
  }

  public int countMessages (@NonNull Filter<TGMessage> filter) {
    if (items != null) {
      int count = 0;
      for (TGMessage message : items) {
        if (filter.accept(message)) {
          count++;
        }
      }
      return count;
    }
    return 0;
  }

  public int indexOfMessageReverse (@NonNull Filter<TGMessage> filter) {
    if (items != null) {
      for (int i = items.size() - 1; i >= 0; i--) {
        TGMessage message = items.get(i);
        if (filter.accept(message)) {
          return i;
        }
      }
    }
    return -1;
  }

  public int indexOfMessage (@NonNull Filter<TGMessage> filter) {
    if (items != null) {
      for (int i = 0; i < items.size(); i++) {
        TGMessage message = items.get(i);
        if (filter.accept(message)) {
          return i;
        }
      }
    }
    return -1;
  }

  /** An album of which the list has a row with only some of its messages, as they came one by one, gets the others from the page. */
  private void joinAlbums (List<TGMessage> page) {
    long oldestShown = Long.MAX_VALUE, newestShown = Long.MIN_VALUE;
    for (int i = page.size() - 1; i >= 0; i--) {
      final TGMessage album = page.get(i);
      final TdApi.Message[] messages = album.getAllMessages();
      if (messages.length < 2) continue;
      if (oldestShown > newestShown) { // the first album: a page without any doesn't need it
        for (TGMessage row : items) {
          oldestShown = Math.min(oldestShown, row.getSmallestId());
          newestShown = Math.max(newestShown, row.getBiggestId());
        }
      }
      // Mostly the page lies beyond the rows: then they needn't be looked through for each message.
      if (album.getBiggestId() < oldestShown || album.getSmallestId() > newestShown) continue;
      int index = -1;
      boolean hasMore = false, isInOneRow = true;
      for (TdApi.Message message : messages) {
        final int at = indexOfMessageContainer(message.id);
        hasMore |= at == -1;
        isInOneRow &= at == -1 || index == -1 || at == index;
        if (at != -1) index = at;
      }
      if (index == -1) continue;
      page.remove(i);
      if (!page.isEmpty()) TGMessage.remergeItems(page, Math.max(i - 1, 0), Math.max(i - 1, 0));
      if (!hasMore) continue;
      final TGMessage row = items.get(index);
      final TdApi.Message[] shown = row.getAllMessages();
      boolean hasAll = isInOneRow;
      for (TdApi.Message message : shown) hasAll &= album.isDescendantOrSelf(message.id);
      if (hasAll) {
        replaceItem(index, album);
        continue;
      }
      final long oldest = row.getSmallestId(), newest = row.getBiggestId();
      for (int j = messages.length - 1; j >= 0; j--) {
        if (messages[j].id < oldest && indexOfMessageContainer(messages[j].id) == -1) row.combineWith(messages[j], false);
      }
      for (TdApi.Message message : messages) {
        if (message.id > newest && indexOfMessageContainer(message.id) == -1) row.combineWith(message, true);
      }
      notifyItemChanged(index);
    }
  }

  public void addMessages (List<TGMessage> items, boolean fromTop) {
    if (this.items == null) {
      this.items = new ArrayList<>(INITIAL_CAPACITY);
    }
    if (!this.items.isEmpty() && manager.needRemoveDuplicates()) joinAlbums(items);

    final int count = this.items.size();

    if (count > 0 && !items.isEmpty() && manager.needRemoveDuplicates()) {
      if (items.size() > count) {
        for (int i = items.size() - 1; i >= 0; i--) {
          TGMessage msg = items.get(i);
          if ((!Config.TEST_MULTI_SPONSORED_MESSAGES || !msg.isSponsoredMessage()) && indexOfMessageContainer(msg.getId()) != -1) {
            items.remove(i);
            if (!items.isEmpty()) {
              TGMessage.remergeItems(items, Math.max(i - 1, 0), Math.max(i - 1, 0));
            }
          }
        }
      } else {
        for (TGMessage item : this.items) {
          for (int i = items.size() - 1; i >= 0; i--) {
            TGMessage newItem = items.get(i);
            if ((!Config.TEST_MULTI_SPONSORED_MESSAGES || !newItem.isSponsoredMessage()) && item.isDescendantOrSelf(newItem.getId())) {
              items.remove(i);
              if (!items.isEmpty()) {
                TGMessage.remergeItems(items, Math.max(i - 1, 0), Math.max(i - 1, 0));
              }
              break;
            }
          }
          if (items.isEmpty())
            break;
        }
      }
    }

    final int newCount = items.size();
    final int oldItemCount = getItemCount();

    if (fromTop) {
      this.items.addAll(items);
      if (newCount > 0 && count > 0) {
        int newestIndex = TGMessage.remergeItems(this.items, count - 1, count - 1);
        notifyItemRangeChanged(newestIndex, count - newestIndex);
      }
      if (count == 0) {
        U.notifyItemsReplaced(this, oldItemCount);
      } else {
        notifyItemRangeInserted(count, items.size());
      }
    } else {
      int unreadIndex = -1;
      if (!hasUnreadSeparator()) {
        for (int i = items.size() - 1; i >= 0; i--) {
          TGMessage message = items.get(i);
          if (!message.isOutgoing() /*&& (message.isOld() || )*/ && message.checkIsUnread(false)) {
            TdApi.Chat chat = message.tdlib().chat(message.getChatId());
            if (chat != null) {
              ThreadInfo messageThread = message.messagesController().getMessageThread();
              if (messageThread != null) {
                message.setShowUnreadBadge(messageThread.hasUnreadMessages(chat));
              } else {
                message.setShowUnreadBadge(chat.unreadCount > 0);
              }
              unreadIndex = i;
            }
            break;
          }
        }
      }
      if (newCount > 0 && count > 0) {
        notifyItemChanged(0);
      }
      this.items.addAll(0, items);
      if (newCount > 0 && count > 0) {
        TGMessage.remergeItems(this.items, newCount - 1, newCount - 1);
      }
      if (unreadIndex != -1) {
        // The page was merged before the separator was placed
        TGMessage.remergeItems(this.items, unreadIndex, unreadIndex);
      }
      if (count == 0) {
        U.notifyItemsReplaced(this, oldItemCount);
      } else {
        notifyItemRangeInserted(0, items.size());
      }
    }
  }

  public boolean isEmpty () {
    return items == null || items.size() == 0 || (items.size() == 1 && items.get(0) instanceof TGMessageBotInfo);
  }

  /*@Override
  public void onViewRecycled (MessagesHolder holder) {
    int type = holder.getItemViewType();
    if (type == MessagesHolder.TYPE_MESSAGE_MEDIA_REPLY || type == MessagesHolder.TYPE_MESSAGE)
  }*/
}

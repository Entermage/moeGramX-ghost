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
 * File created on 25/12/2018
 */
package org.thunderdog.challegram.telegram;

import android.content.Context;
import android.os.Build;

import androidx.annotation.AnyThread;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.annotation.RequiresApi;
import androidx.core.app.NotificationManagerCompat;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.TDLib;
import org.thunderdog.challegram.config.Config;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.unsorted.AppContext;
import org.thunderdog.challegram.unsorted.Passcode;
import org.thunderdog.challegram.unsorted.Settings;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

import me.vkryl.core.util.FilteredIterator;
import moe.kirao.mgx.MoexDroppedNotifications;
import moe.kirao.mgx.MoexMessageFilter;
import tgx.td.ChatId;
import tgx.td.Td;

public class TdlibNotificationHelper implements Iterable<TdlibNotificationGroup> {
  private final TdlibNotificationManager context;
  private final Tdlib tdlib;
  private final int baseNotificationId;

  private final TdlibNotificationStyleDelegate style;

  TdlibNotificationHelper (TdlibNotificationManager context, Tdlib tdlib) {
    this.context = context;
    this.tdlib = tdlib;
    this.baseNotificationId = TdlibNotificationManager.calculateBaseNotificationId(tdlib);
    this.style = new TdlibNotificationStyle(this, tdlib);
  }

  public TdlibNotificationManager context () {
    return context;
  }

  // API

  private final ArrayList<TdlibNotification> notifications = new ArrayList<>();
  private final Map<Integer, TdlibNotificationGroup> groups = new HashMap<>();

  @Nullable
  private TdlibNotificationGroup findNotificationGroup (int groupId) {
    return groups.get(groupId);
  }

  private int indexOfNotification (int notificationId) {
    int i = 0;
    for (TdlibNotification notification : notifications) {
      if (notification.getId() == notificationId)
        return i;
      i++;
    }
    return -1;
  }

  private static boolean accept (TdApi.NotificationGroupType type) {
    if (Config.FORCE_DISABLE_NOTIFICATIONS) {
      // Ignore all notifications in experimental builds
      return false;
    }
    switch (type.getConstructor()) {
      case TdApi.NotificationGroupTypeMessages.CONSTRUCTOR:
      case TdApi.NotificationGroupTypeMentions.CONSTRUCTOR:
      case TdApi.NotificationGroupTypeSecretChat.CONSTRUCTOR: {
        return true;
      }
      case TdApi.NotificationGroupTypeCalls.CONSTRUCTOR:
        break;
    }
    return false;
  }

  public void onTdlibRestart () { // This update means soon updateActiveNotifications will arrive
    // notifications.clear();
    // groups.clear();
  }

  private void hideUnknownNotification (NotificationManagerCompat manager, String tag, int notificationId, boolean isSummary, TdlibNotificationExtras extras) {
    manager.cancel(
      tag,
      notificationId
    );
  }

  @AnyThread
  public boolean isUnknownGroup (int groupId) {
    try {
      return !groups.containsKey(groupId);
    } catch (Throwable ignored) { }
    return true;
  }

  public void removeNotificationGroup (TdlibNotificationExtras extras) {
    TdlibNotificationGroup group = findNotificationGroup(extras.notificationGroupId);
    if (group != null && !group.isEmpty()) {
      tdlib.client().send(new TdApi.RemoveNotificationGroup(extras.notificationGroupId, extras.maxNotificationId), tdlib.silentHandler());
    } else {
      String notificationTag = TdlibNotificationManager.getMessageNotificationTag(extras.accountId, extras.category);
      int notificationId = getNotificationIdForGroup(extras.notificationGroupId);
      NotificationManagerCompat manager = manager();
      hideUnknownNotification(manager, notificationTag, notificationId, false, extras);
      if (!hasVisibleNotifications(extras.category)) {
        int baseNotificationId = getBaseNotificationId(extras.category);
        hideUnknownNotification(manager, notificationTag, baseNotificationId, true, extras);
      }
    }
  }

  public void abortCancelableOperations () {
    Context context = AppContext.get();
    style.cancelPendingMediaPreviewDownloads(context, this);
  }

  public void restoreState (TdApi.UpdateActiveNotifications update) {
    this.notifications.clear();
    this.groups.clear();
    dropped.onStart();
    tdlib.settings().restoreDroppedNotifications(dropped);
    unknownMentionChats.clear();
    for (long chatId : dropped.chatsWithMentions()) {
      unknownMentionChats.add(chatId); // before it is looked up: it may be coming in right now
      final TdApi.Chat chat = tdlib.chat(chatId);
      if (chat != null && areMentionsOutdated(chat)) dropped.onAllMentionsRead(chatId);
    }

    boolean needRebuild = false;
    for (TdApi.NotificationGroup rawGroup : update.groups) {
      if (accept(rawGroup.type)) {
        // TDLib may still store pins from before their group was muted, or from before they were filtered.
        // Without this they come back on every start.
        rawGroup.notifications = withoutHiddenUsers(rawGroup.chatId, rawGroup.id, rawGroup.type, rawGroup.notifications);
        rawGroup.notifications = withoutMutedGroupPins(rawGroup.chatId, rawGroup.id, rawGroup.type, rawGroup.notifications, true);
        rawGroup.totalCount = withoutDropped(rawGroup.id, rawGroup.type, rawGroup.chatId, rawGroup.totalCount, rawGroup.notifications.length);
        TdlibNotificationGroup group = new TdlibNotificationGroup(tdlib, rawGroup);
        if (!group.isEmpty()) {
          groups.put(rawGroup.id, group);
          notifications.addAll(group.notifications());
          needRebuild = needRebuild || (!group.isEmpty() && !group.isHidden());
        }
      }
    }
    if (!notifications.isEmpty()) {
      Collections.sort(notifications);
      tdlib.context().setHavePendingNotifications(tdlib.id(), true);
    }
    if (needRebuild) {
      if (!haveRebuilt || Settings.instance().needNotificationAppVersionUpdate(tdlib.id())) {
        haveRebuilt = true;
        rebuild();
      }
    }
    retainIcons();
  }

  private boolean haveRebuilt;

  private final MoexDroppedNotifications dropped = new MoexDroppedNotifications(new MoexDroppedNotifications.Storage() {
    @Override
    public void save (int notificationId, int groupId, long chatId, long messageId, boolean isMention) {
      tdlib.settings().setDroppedNotification(notificationId, groupId, chatId, messageId, isMention);
    }

    @Override
    public void remove (int notificationId) {
      tdlib.settings().deleteDroppedNotification(notificationId);
    }

    @Override
    public void removeAll () {
      tdlib.settings().deleteDroppedNotifications();
    }
  });

  /** With dropped mentions from before this start, and not seen since. */
  private final Set<Long> unknownMentionChats = Collections.newSetFromMap(new ConcurrentHashMap<>());

  /** Whether all of them were read while the app wasn't there. True once at most after each start. */
  @AnyThread
  boolean areMentionsOutdated (TdApi.Chat chat) {
    return unknownMentionChats.remove(chat.id) && chat.unreadMentionCount == 0;
  }

  /** How many removals drop() asked TDLib for. Only used on the notification thread. */
  private int requestedRemovals;

  private void drop (int notificationGroupId, long chatId, boolean isMention, int notificationId, TdApi.NotificationType type, boolean isShown) {
    if (type instanceof TdApi.NotificationTypeNewPushMessage) {
      final long messageId = ((TdApi.NotificationTypeNewPushMessage) type).messageId;
      if (!isShown) {
        // TDLib replaces it by the message. Without it there the message would be counted twice.
        dropped.addPending(notificationId, notificationGroupId, chatId, messageId);
        return;
      }
      dropped.addRemovedPush(notificationId, notificationGroupId, chatId, messageId, lastReadMessageId(chatId));
    } else if (type instanceof TdApi.NotificationTypeNewMessage) {
      final TdApi.Message message = ((TdApi.NotificationTypeNewMessage) type).message;
      if (isMention && !message.containsUnreadMention && Td.isPinned(message.content)) {
        dropped.addPin(notificationId, notificationGroupId, chatId, message.id);
      } else {
        dropped.add(notificationId, notificationGroupId, chatId, message.id, isMention);
      }
    }
    requestedRemovals++;
    tdlib.client().send(new TdApi.RemoveNotification(notificationGroupId, notificationId), result -> {
      tdlib.silentHandler().onResult(result);
      context.onNotificationRemoved(notificationGroupId);
    });
  }

  /**
   * TDLib handled a removal asked for by drop(), or refused it. The update of the group comes before this answer,
   * so a draw that still waits for it would never happen: nothing was left to remove, or TDLib is closing.
   */
  public void onNotificationRemoved (int notificationGroupId) {
    final TdlibNotificationGroup group = findNotificationGroup(notificationGroupId);
    if (group == null || !group.needsRedraw() || tdlib.isUnauthorized()) return;
    if (!allowNotificationPreview()) return; // locked meanwhile: everything is rebuilt then, and again after unlocking
    onGroupChanged(group, false, 0, null);
  }

  private long lastReadMessageId (long chatId) {
    final TdApi.Chat chat = tdlib.chat(chatId);
    return chat != null ? chat.lastReadInboxMessageId : 0;
  }

  // Counting what was dropped would show the chat's other notifications again, with a wrong number.
  private int withoutDropped (int notificationGroupId, TdApi.NotificationGroupType type, long chatId, int totalCount, int shownCount) {
    final int droppedCount = dropped.count(notificationGroupId, chatId, type instanceof TdApi.NotificationGroupTypeMentions, totalCount, lastReadMessageId(chatId));
    return droppedCount == 0 ? totalCount : Math.max(shownCount, totalCount - droppedCount);
  }

  /**
   * @param messageIds in ascending order
   * @param lastReadMessageId the chat's read position when TDLib told it
   */
  public void onMessagesDeleted (long chatId, long[] messageIds, long lastReadMessageId) {
    dropped.onMessagesDeleted(chatId, messageIds, lastReadMessageId);
  }

  /** @param messageId 0 if there are no unread mentions left in the chat */
  public void onMentionRead (long chatId, long messageId) {
    if (messageId != 0) {
      dropped.onMentionRead(chatId, messageId);
    } else {
      dropped.onAllMentionsRead(chatId);
    }
  }

  // Messages of somebody hidden by Shadow Ban or by Telegram's block list aren't shown in chats, so they don't notify.
  // Calls and new secret chats aren't messages.
  private boolean isFromHiddenUser (TdApi.NotificationType type) {
    final TdApi.MessageSender senderId;
    switch (type.getConstructor()) {
      case TdApi.NotificationTypeNewMessage.CONSTRUCTOR:
        senderId = ((TdApi.NotificationTypeNewMessage) type).message.senderId;
        break;
      case TdApi.NotificationTypeNewPushMessage.CONSTRUCTOR:
        senderId = ((TdApi.NotificationTypeNewPushMessage) type).senderId;
        break;
      default:
        return false;
    }
    return senderId instanceof TdApi.MessageSenderUser &&
      MoexMessageFilter.hidesNotificationsFrom(tdlib, ((TdApi.MessageSenderUser) senderId).userId);
  }

  // Returns the notifications to keep.
  private TdApi.Notification[] withoutHiddenUsers (long chatId, int notificationGroupId, TdApi.NotificationGroupType groupType, TdApi.Notification[] notifications) {
    List<TdApi.Notification> kept = new ArrayList<>(notifications.length);
    for (TdApi.Notification notification : notifications) {
      if (isFromHiddenUser(notification.type)) {
        drop(notificationGroupId, chatId, groupType instanceof TdApi.NotificationGroupTypeMentions, notification.id, notification.type, false);
      } else {
        kept.add(notification);
      }
    }
    return kept.size() == notifications.length ? notifications : kept.toArray(new TdApi.Notification[0]);
  }

  // Returns how many of the added notifications were dropped.
  private int dropHiddenUserNotifications (TdApi.UpdateNotificationGroup update) {
    if (update.addedNotifications == null) return 0;
    final int addedCount = update.addedNotifications.length;
    update.addedNotifications = withoutHiddenUsers(update.chatId, update.notificationGroupId, update.type, update.addedNotifications);
    return addedCount - update.addedNotifications.length;
  }

  // Somebody was hidden just now: what they sent before goes too. TDLib's answer takes it from the lists here and
  // from the screen.
  public void onHiddenUsersChanged () {
    for (TdlibNotification notification : notifications) {
      if (isFromHiddenUser(notification.getNotificationContent())) {
        drop(notification.group().getId(), notification.group().getChatId(), notification.group().isMention(), notification.getId(), notification.getNotificationContent(), true);
      }
    }
  }

  // Topic settings are separate from the chat mute state used by this TDLib's local notifications.
  // Returns how many of the added notifications were dropped.
  private int dropMutedTopicNotifications (TdApi.UpdateNotificationGroup update) {
    if (update.addedNotifications == null || update.addedNotifications.length == 0) return 0;
    final boolean mentionGroup = update.type instanceof TdApi.NotificationGroupTypeMentions;
    List<TdApi.Notification> kept = null;
    for (int i = 0; i < update.addedNotifications.length; i++) {
      TdApi.Notification notification = update.addedNotifications[i];
      boolean muted = notification.type instanceof TdApi.NotificationTypeNewMessage &&
        moe.kirao.mgx.topics.XgramTopicMute.dropsNotification(tdlib, ((TdApi.NotificationTypeNewMessage) notification.type).message, mentionGroup);
      if (muted) {
        if (kept == null) {
          kept = new ArrayList<>();
          for (int j = 0; j < i; j++) kept.add(update.addedNotifications[j]);
        }
        drop(update.notificationGroupId, update.chatId, mentionGroup, notification.id, notification.type, false);
      } else if (kept != null) {
        kept.add(notification);
      }
    }
    if (kept == null) return 0;
    int dropped = update.addedNotifications.length - kept.size();
    update.addedNotifications = kept.toArray(new TdApi.Notification[0]);
    return dropped;
  }

  // A muted group whose pin setting is left at the default. A pin setting set on the chat itself wins:
  // TDLib already applies "disabled", and "enabled" is an explicit wish to keep pin alerts.
  private boolean dropsGroupPins (long chatId) {
    TdApi.Chat chat = tdlib.chat(chatId);
    return chat != null && chat.notificationSettings.useDefaultDisablePinnedMessageNotifications &&
      context.scope(chat) instanceof TdApi.NotificationSettingsScopeGroupChats && !tdlib.chatNotificationsEnabled(chat);
  }

  // A forum topic that enables pin alerts by its own settings keeps them, like a chat-level setting.
  private boolean topicEnablesPins (TdApi.Notification notification) {
    return notification.type instanceof TdApi.NotificationTypeNewMessage &&
      moe.kirao.mgx.topics.XgramTopicMute.enablesPins(tdlib, ((TdApi.NotificationTypeNewMessage) notification.type).message);
  }

  // Topic settings are loaded after the notifications are restored. Such a pin has been let through before,
  // maybe because its topic enables pins, so it stays.
  private boolean isTopicUnknown (TdApi.Notification notification) {
    return notification.type instanceof TdApi.NotificationTypeNewMessage &&
      moe.kirao.mgx.topics.XgramTopicMute.isTopicUnknown(tdlib, ((TdApi.NotificationTypeNewMessage) notification.type).message);
  }

  private static boolean isPinnedNotification (TdApi.Notification notification) {
    switch (notification.type.getConstructor()) {
      case TdApi.NotificationTypeNewMessage.CONSTRUCTOR:
        return Td.isPinned(((TdApi.NotificationTypeNewMessage) notification.type).message.content);
      case TdApi.NotificationTypeNewPushMessage.CONSTRUCTOR:
        return Td.isPinned(((TdApi.NotificationTypeNewPushMessage) notification.type).content);
    }
    return false;
  }

  // TDLib treats a pin like a mention and checks the sender's mute state, so a pin in a
  // muted group (group master switch off, or the group muted by hand) still alerts.
  // Drop pins there. Mentions and replies keep notifying; explicitly unmuted groups and pin
  // settings set on the chat or topic itself are respected. Returns the notifications to keep.
  private TdApi.Notification[] withoutMutedGroupPins (long chatId, int notificationGroupId, TdApi.NotificationGroupType groupType, TdApi.Notification[] notifications, boolean restored) {
    if (notifications.length == 0 || !dropsGroupPins(chatId)) return notifications;
    List<TdApi.Notification> kept = new ArrayList<>(notifications.length);
    for (TdApi.Notification notification : notifications) {
      if (isPinnedNotification(notification) && !topicEnablesPins(notification) && !(restored && isTopicUnknown(notification))) {
        drop(notificationGroupId, chatId, groupType instanceof TdApi.NotificationGroupTypeMentions, notification.id, notification.type, false);
      } else {
        kept.add(notification);
      }
    }
    return kept.size() == notifications.length ? notifications : kept.toArray(new TdApi.Notification[0]);
  }

  // Returns how many of the added notifications were dropped.
  private int dropMutedGroupPinNotifications (TdApi.UpdateNotificationGroup update) {
    if (update.addedNotifications == null) return 0;
    final int addedCount = update.addedNotifications.length;
    update.addedNotifications = withoutMutedGroupPins(update.chatId, update.notificationGroupId, update.type, update.addedNotifications, false);
    return addedCount - update.addedNotifications.length;
  }

  public void updateGroup (TdApi.UpdateNotificationGroup update) {
    if (!accept(update.type))
      return;
    dropped.onRemovedByTdlib(update.removedNotificationIds);
    final int previousRemovals = requestedRemovals;
    final int droppedCount = dropHiddenUserNotifications(update) + dropMutedTopicNotifications(update) + dropMutedGroupPinNotifications(update);
    TdlibNotificationGroup group = findNotificationGroup(update.notificationGroupId);
    int shownCount = update.addedNotifications != null ? update.addedNotifications.length : 0;
    if (group != null) {
      shownCount += group.countWithout(update.removedNotificationIds);
    }
    update.totalCount = withoutDropped(update.notificationGroupId, update.type, update.chatId, update.totalCount, shownCount);
    // Nothing that was added is left to alert about: no sound, no re-shown dismissed group.
    boolean isSilent = update.notificationSoundId == 0 || (droppedCount > 0 && update.addedNotifications.length == 0);
    if (!isSilent && update.notificationSettingsChatId != 0 && ChatId.isUserChat(update.notificationSettingsChatId) && tdlib.settings().needMuteNonContacts()) {
      TdApi.User user = tdlib.chatUser(update.notificationSettingsChatId);
      if (user != null && !user.isContact) {
        TDLib.Tag.notifications("Making notification from chatId=%d silent, because of user preferences for %d", update.chatId, update.notificationSettingsChatId);
        isSilent = true;
      }
    }
    if (group != null) {
      List<TdlibNotification> addedNotifications, removedNotifications;
      if (update.addedNotifications != null && update.addedNotifications.length > 0) {
        addedNotifications = new ArrayList<>(update.addedNotifications.length);
      } else {
        addedNotifications = null;
      }
      if (update.totalCount == 0) {
        // Keep the global cache in sync with every entry cleared by updateGroup.
        removedNotifications = new ArrayList<>(group.notifications().size());
      } else if (update.removedNotificationIds != null && update.removedNotificationIds.length > 0) {
        removedNotifications = new ArrayList<>(update.removedNotificationIds.length);
      } else {
        removedNotifications = null;
      }

      int oldTotalCount = group.getTotalCount();

      int visualChangeCount = group.updateGroup(update, addedNotifications, removedNotifications);

      if (removedNotifications != null && !removedNotifications.isEmpty()) {
        notifications.removeAll(removedNotifications);
      }

      if (addedNotifications != null && !addedNotifications.isEmpty()) {
        notifications.addAll(addedNotifications);
        Collections.sort(notifications);
      }

      if (visualChangeCount == 0 && !group.needsRedraw()) // Nothing visually changed
        return;

      if (group.isEmpty() || tdlib.isUnauthorized()) {
        groups.remove(group.getId());
        // Log.i("Finally hiding notification group %d", group.getId());
        hideNotificationGroup(group);
        return;
      }

      if (oldTotalCount == update.totalCount && isSilent) {
        boolean hasVisualChange = false;
        if (addedNotifications != null) {
          for (TdlibNotification notification : addedNotifications) {
            if (!notification.isHidden()) {
              hasVisualChange = true;
            }
          }
        }
        if (!hasVisualChange && removedNotifications != null) {
          for (TdlibNotification notification : removedNotifications) {
            if (!notification.isHidden()) {
              hasVisualChange = true;
            }
          }
        }
        if (!hasVisualChange && !group.needsRedraw()) {
          // nothing changed visually, ignoring update
          return;
        }
      }
      if (!allowNotificationPreview() && isSilent) {
        // nothing changed visually, ignoring update
        return;
      }
      if (isSilent && requestedRemovals != previousRemovals && addedNotifications == null && !group.isHidden()) {
        // To make room for what was just dropped, TDLib took out the oldest notification. It gives it back right away
        // when it handles the removal, so showing the chat without it in between is wasted. That update draws even if
        // it changes nothing here, and onNotificationRemoved does if it doesn't come.
        group.setNeedsRedraw(true);
        return;
      }
    } else {
      if (update.removedNotificationIds != null && update.removedNotificationIds.length > 0) {
        for (int notificationId : update.removedNotificationIds) {
          int i = indexOfNotification(notificationId);
          if (i != -1) {
            notifications.remove(i);
          }
        }
      }
      if (update.totalCount == 0 || update.addedNotifications == null || update.addedNotifications.length == 0 || tdlib.isUnauthorized())
        return;
      group = new TdlibNotificationGroup(tdlib, update);
      if (group.isEmpty())
        return;
      groups.put(update.notificationGroupId, group);
      notifications.addAll(group.notifications());
      Collections.sort(notifications);
    }
    boolean needNotification = !isSilent && context.allowNotificationSound(update.chatId);
    onGroupChanged(group, needNotification, update.notificationSettingsChatId, null);
  }

  public void editNotification (TdApi.UpdateNotification update) {
    TdlibNotificationGroup group = findNotificationGroup(update.notificationGroupId);
    if (group != null) {
      TdlibNotification editedNotification = group.updateNotification(update.notification);
      if (editedNotification != null) {
        int i = indexOfNotification(update.notification.id);
        if (i == -1)
          throw new IllegalStateException("Notification not found in the global list");
        notifications.set(i, editedNotification);
        onGroupChanged(group, false, 0, editedNotification);
      }
    }
  }

  private void onGroupChanged (TdlibNotificationGroup group, boolean needNotification, long notificationSettingsChatId, @Nullable TdlibNotification edited) {
    if (!needNotification && group.isHidden()) {
      if (edited != null) {
        edited.markAsEdited(true);
        if (edited.isHidden())
          return;
      } else {
        return;
      }
    } else if (edited != null) {
      edited.markAsEdited(false);
    }
    group.markAsVisible();
    group.setNeedsRedraw(false);
    displayNotificationGroup(group, needNotification, notificationSettingsChatId);
  }

  public void onNotificationChannelGroupReset (long accountUserId) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      if (context.resetChannelCache(accountUserId)) {
        rebuild();
      }
    }
  }

  // Getters

  public NotificationManagerCompat manager () {
    return NotificationManagerCompat.from(UI.getContext());
  }

  public Tdlib tdlib () {
    return tdlib;
  }

  public String tag (int category) {
    return TdlibNotificationManager.getMessageNotificationTag(tdlib.accountId(), category);
  }

  public int getBaseNotificationId (int category) {
    return baseNotificationId + category;
  }

  public int getNotificationIdForGroup (int groupId) {
    int offset = TdlibNotificationGroup.MAX_CATEGORY + 1 + groupId;
    int available = Integer.MAX_VALUE - baseNotificationId;
    if (offset >= available) {
      return 1 + offset;
    } else {
      return baseNotificationId + offset;
    }
  }

  public boolean isEmpty () {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      long accountUserId = tdlib.myUserId(true);
      // Only channels made already: this makes none, e.g. when the data of an account that logs
      // out is dropped and its channels are deleted
      TdlibNotificationChannelGroup channelGroup = context.getExistingChannelCache();
      if (accountUserId != 0 && channelGroup != null) {
        try {
          for (TdlibNotificationGroup group : this) {
            if (channelGroup.getChannel(group, false) != null)
              return false;
          }
          return true;
        } catch (TdlibNotificationChannelGroup.ChannelCreationFailureException e) {
          TDLib.Tag.notifications("Unable to create some notification channels for userId %d:\n%s",
            accountUserId,
            Log.toString(e)
          );
          tdlib.settings().trackNotificationChannelProblem(e, 0);
        }
      }
    }
    return !iterator().hasNext();
  }

  // Grouped notification

  @Nullable
  public TdlibNotificationGroup findGroup (int groupId) {
    TdlibNotificationGroup group = groups.get(groupId);
    return group != null && !group.isEmpty() && !group.isHidden() ? group : null;
  }

  @RequiresApi(Build.VERSION_CODES.O)
  public String findCommonChannelId (int category) throws TdlibNotificationChannelGroup.ChannelCreationFailureException {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      TdlibNotificationChannelGroup channelGroup = context.getChannelCache();
      android.app.NotificationChannel channel = null;
      List<TdlibNotification> notifications = lastNotifications(category, true);
      if (notifications != null && !notifications.isEmpty()) {
        for (int i = notifications.size() - 1; i >= 0; i--) {
          channel = (android.app.NotificationChannel) channelGroup.getChannel(notifications.get(i).group(), false);
          if (channel != null)
            break;
        }
      }
      if (channel == null) {
        notifications = lastNotifications(category, false);
        if (notifications != null && !notifications.isEmpty()) {
          for (int i = notifications.size() - 1; i >= 0; i--) {
            channel = (android.app.NotificationChannel) channelGroup.getChannel(notifications.get(i).group(), false);
            if (channel != null)
              break;
          }
          if (channel == null) {
            channel = (android.app.NotificationChannel) channelGroup.getChannel(notifications.get(notifications.size() - 1).group(), true);
          }
        }
      }
      return channel != null ? channel.getId() : null;
    }
    return null;
  }

  public List<TdlibNotification> lastNotifications (int category, boolean onlyVisible) {
    ArrayList<TdlibNotification> notifications = null;
    if (onlyVisible) {
      for (TdlibNotificationGroup group : this) {
        if (group.matchesCategory(category)) {
          if (notifications == null)
            notifications = new ArrayList<>(groups.size());
          notifications.add(group.lastNotification());
        }
      }
    } else if (!groups.isEmpty()) {
      notifications = new ArrayList<>(groups.size());
      for (TdlibNotificationGroup group : groups.values()) {
        if (group.matchesCategory(category)) {
          notifications.add(group.lastNotification());
        }
      }
    }
    if (notifications != null) {
      Collections.sort(notifications);
      notifications.trimToSize();
    }
    return notifications;
  }

  public boolean allowNotificationPreview () {
    return !Passcode.instance().isLocked() || Passcode.instance().displayNotifications();
  }

  public int getTotalCount (int category) {
    int totalCount = 0;
    for (TdlibNotificationGroup group : groups.values()) {
      if (group.matchesCategory(category))
        totalCount += group.getTotalCount();
    }
    return totalCount;
  }

  public boolean hasVisibleNotifications (int category) {
    for (TdlibNotificationGroup group : this) {
      if (group.matchesCategory(category))
        return true;
    }
    return false;
  }

  public List<TdlibNotification> getVisibleNotifications (int category) {
    List<TdlibNotification> notifications = new ArrayList<>(this.notifications.size());
    for (TdlibNotification notification : this.notifications) {
      TdlibNotificationGroup group = notification.group();
      if (group.matchesCategory(category) && !group.isHidden() && !notification.isHidden()) {
        notifications.add(notification);
      }
    }
    return notifications;
  }

  public int calculateMessageCount (int category) {
    int totalCount = 0;
    for (TdlibNotificationGroup group : groups.values()) {
      if (group.matchesCategory(category))
        totalCount += group.visualSize();
    }
    return totalCount;
  }

  public int calculateChatsCount (int category) {
    Set<Long> chatIds = new HashSet<>(groups.size());
    for (TdlibNotificationGroup group : groups.values()) {
      if (group.matchesCategory(category))
        chatIds.add(group.getChatId());
    }
    return chatIds.size();
  }

  @NonNull
  @Override
  public Iterator<TdlibNotificationGroup> iterator () {
    return new FilteredIterator<>(groups.values(), item -> !item.isEmpty() && !item.isHidden());
  }

  public void onHideAll (int category) {
    for (TdlibNotificationGroup group : this) {
      if (group.matchesCategory(category))
        group.markAsHidden(TdlibNotificationGroup.HIDE_REASON_GLOBAL);
    }
    retainIcons();
  }

  public void onHide (TdlibNotificationExtras extras) {
    TdlibNotificationGroup group = groups.get(extras.notificationGroupId);
    if (group != null) {
      group.markAsHidden(TdlibNotificationGroup.HIDE_REASON_DEFAULT);
    } else {
      tdlib.settings().setNotificationGroupData(extras.notificationGroupId, extras.maxNotificationId, 0);
    }
    retainIcons();
  }

  public void onDropNotificationData (boolean hideAll) {
    boolean update = false;
    for (TdlibNotificationGroup group : groups.values()) {
      if (group.dropNotificationData()) {
        update = true;
      }
    }
    if (hideAll) {
      for (TdlibNotificationGroup group : this) {
        group.markAsHidden(TdlibNotificationGroup.HIDE_REASON_DATA_DROP);
        hideNotificationGroup(group);
      }
      groups.clear();
      notifications.clear();
      dropped.clear();
    }
    tdlib.settings().deleteHiddenNotificationIds();
    if (!hideAll && update) {
      rebuild();
    }
    retainIcons();
  }

  public long findSingleChatId () {
    if (!groups.isEmpty()) {
      long singleChatId = 0;
      for (TdlibNotificationGroup group : groups.values()) {
        long chatId = group.getChatId();
        if (singleChatId == 0)
          singleChatId = chatId;
        else if (singleChatId != chatId)
          return 0;
      }
      return singleChatId;
    }
    return 0;
  }

  public long findSingleMessageId (long chatId) {
    TdlibNotificationGroup oldestGroup = null;
    for (TdlibNotificationGroup group : groups.values()) {
      if (group.getChatId() == chatId) {
        if (oldestGroup == null || oldestGroup.firstNotificationId() > group.firstNotificationId()) {
          oldestGroup = group;
        }
      }
    }
    return oldestGroup != null ? oldestGroup.findTargetMessageId() : 0;
  }

  public boolean needPreview (@NonNull TdlibNotificationGroup group) {
    return context.isShowPreviewEnabled(group.getChatId(), group.isMention());
  }

  public boolean needContentPreview (@NonNull TdlibNotificationGroup group) {
    return context.needContentPreview(group.getChatId(), group.isMention());
  }

  public boolean needContentPreview (@NonNull TdlibNotificationGroup group, @Nullable TdlibNotification notification) {
    return notification != null && needContentPreview(group) && notification.needContentPreview();
  }

  // Impl

  private void displayNotificationGroup (@NonNull TdlibNotificationGroup group, boolean needNotification, long notificationSettingsChatId) {
    Context context = AppContext.get();
    int badgeCount = tdlib.getUnreadBadgeCount();
    boolean allowPreview = allowNotificationPreview();
    TdlibNotificationSettings settings = needNotification && !group.isHidden() ? new TdlibNotificationSettings(tdlib, notificationSettingsChatId, group) : null;
    style.displayNotificationGroup(context, this, badgeCount, allowPreview, group, settings);
    tdlib.context().setHavePendingNotifications(tdlib.id(), true);
    retainIcons();
  }

  private void hideNotificationGroup (@NonNull TdlibNotificationGroup group) {
    Context context = AppContext.get();
    int badgeCount = tdlib.getUnreadBadgeCount();
    boolean allowPreview = allowNotificationPreview();
    style.hideNotificationGroup(context, this, badgeCount, allowPreview, group);
    tdlib.context().setHavePendingNotifications(tdlib.id(), !isEmpty());
    retainIcons();
  }

  private void rebuild (@Nullable TdApi.NotificationSettingsScope scope, long specificChatId, int specificGroupId) {
    final boolean haveNotifications = !isEmpty();
    if (haveNotifications) {
      Context context = AppContext.get();
      int badgeCount = tdlib.getUnreadBadgeCount();
      boolean allowPreview = allowNotificationPreview();
      style.rebuildNotificationsSilently(context, this, badgeCount, allowPreview, scope, specificChatId, specificGroupId);
    }
    tdlib.context().setHavePendingNotifications(tdlib.id(), haveNotifications);
    retainIcons();
  }

  public void rebuild () {
    rebuild(null, 0, 0);
  }

  public void rebuild (TdApi.NotificationSettingsScope scope) {
    rebuild(scope, 0, 0);
  }

  public void rebuildChat (long specificChatId) {
    rebuild(null, specificChatId, 0);
  }

  public void rebuildGroup (int groupId) {
    rebuild(null, 0, groupId);
  }

  private void retainIcons () {
    // Muted groups keep their icons while mentions or pinned messages can still come there
    if (!Config.REUSE_NOTIFICATION_ICONS) {
      return;
    }
    final Set<Long> chatIds = new HashSet<>();
    for (TdlibNotificationGroup group : this) {
      final long chatId = group.getChatId();
      if (canNotify(chatId)) {
        chatIds.add(chatId);
      }
    }
    tdlib.context().notificationIcons().retainChats(tdlib.id(), chatIds);
  }

  private boolean canNotify (long chatId) {
    return tdlib.chatNotificationsEnabled(chatId) || (tdlib.isMultiChat(chatId) && !(
      context.areMentionsDisabled(chatId) && context.arePinnedMessagesDisabled(chatId)
    ));
  }

  public void onChatOpened (long chatId) {
    if (ChatId.isSecret(chatId)) {
      for (TdlibNotificationGroup group : groups.values()) {
        if (group.getChatId() == chatId) {
          for (TdlibNotification notification : group.notifications()) {
            if (notification.isNewSecretChat()) {
              tdlib.client().send(new TdApi.RemoveNotification(group.getId(), notification.getId()), tdlib.silentHandler());
            }
          }
          break;
        }
      }
    }
  }
}

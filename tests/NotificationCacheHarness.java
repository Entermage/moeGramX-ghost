import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import moe.kirao.mgx.MoexDroppedNotifications;

/** Production notification cache methods with Android and TDLib runtime doubles. */
public class NotificationCacheHarness {
  @interface Nullable {} @interface AnyThread {}
  static class Type { final int value; Type(int v) { value=v; } int getConstructor() { return value; } }
  static class TdApi {
    static class ChatNotificationSettings { boolean useDefaultMuteFor=true, useDefaultDisablePinnedMessageNotifications=true; int muteFor; }
    static class Chat { long id, lastReadInboxMessageId; int unreadMentionCount; final ChatNotificationSettings notificationSettings=new ChatNotificationSettings(); Chat(long id) { this.id=id; } }
    static class NotificationSettingsScope {}
    static class NotificationSettingsScopeGroupChats extends NotificationSettingsScope {}
    static class NotificationGroupType extends Type { NotificationGroupType() { super(0); } }
    static class NotificationGroupTypeMentions extends NotificationGroupType { }
    static class NotificationType extends Type { NotificationType(int v) { super(v); } }
    static class MessageSender {}
    static class MessageSenderUser extends MessageSender { final long userId; MessageSenderUser(long id) { userId=id; } }
    static class MessageSenderChat extends MessageSender {}
    static class RemoveNotification { final int group, id; RemoveNotification(int g,int i) { group=g; id=i; } }
    static class NotificationTypeNewMessage extends NotificationType {
      static final int CONSTRUCTOR=1; Message message;
      NotificationTypeNewMessage(Message m) { super(CONSTRUCTOR); message=m; }
    }
    static class NotificationTypeNewPushMessage extends NotificationType {
      static final int CONSTRUCTOR=2; long messageId; MessageSender senderId; Object content;
      NotificationTypeNewPushMessage(long id) { super(CONSTRUCTOR); messageId=id; senderId=ORDINARY; }
    }
    static class Message { boolean containsUnreadMention; long id, chatId=123; MessageSender senderId=ORDINARY; Object content; boolean topicMuted, topicPinsEnabled, topicUnknown; Message(long i) { id=i; } }
    static class FormattedText { TextEntity[] entities; }
    static class TextEntity { Type type; }
    static class User { boolean isContact=true; }
    static class Notification { int id; NotificationType type; Notification(int i,NotificationType t) { id=i; type=t; } }
    static class NotificationGroup {
      int id, totalCount; long chatId; NotificationGroupType type; Notification[] notifications;
      NotificationGroup(int i,NotificationGroupType t,long c,int count,Notification... n) { id=i; type=t; chatId=c; totalCount=count; notifications=n; }
    }
    static class UpdateActiveNotifications { NotificationGroup[] groups; UpdateActiveNotifications(NotificationGroup... g) { groups=g; } }
    static class UpdateNotificationGroup {
      int notificationGroupId=4, totalCount; long chatId=123, notificationSoundId=0, notificationSettingsChatId=123;
      NotificationGroupType type=new NotificationGroupType();
      Notification[] addedNotifications; int[] removedNotificationIds;
    }
  }
  static class TD { static boolean isVisual(Type type,boolean b) { return false; } }
  static class Td {
    static boolean equalsTo(Object a,Object b) { return Objects.equals(a,b); }
    static TdApi.FormattedText textOrCaption(Object content) { return null; }
    static boolean isEmpty(TdApi.FormattedText text) { return text==null; }
    static boolean isPinned(Object content) { return content==PIN; }
  }
  static class ChatId { static boolean isUserChat(long id) { return true; } }
  static class TDLib { static class Tag { static void notifications(String text,Object... args) {} } }
  static class BitwiseUtils {
    static int splitLongToFirstInt(long value) { return (int)(value>>32); }
    static int splitLongToSecondInt(long value) { return (int)value; }
  }
  static class TdlibSettings {
    final Map<Integer,long[]> dropped=new TreeMap<>();
    void setDroppedNotification(int id,int group,long chat,long message,boolean mention) { dropped.put(id,new long[]{group,chat,message,mention?1:0}); }
    void deleteDroppedNotification(int id) { dropped.remove(id); }
    void deleteDroppedNotifications() { dropped.clear(); }
    void deleteHiddenNotificationIds() { notificationGroupData.clear(); }
    void restoreDroppedNotifications(MoexDroppedNotifications target) { dropped.forEach((id,d)->target.restore(id,(int)d[0],d[1],d[2],d[3]!=0)); }
    final Map<Integer,Long> notificationGroupData=new HashMap<>();
    boolean needMuteNonContacts() { return false; }
    long getNotificationGroupData(int id) { return notificationGroupData.getOrDefault(id,0L); }
    void setNotificationGroupData(int id,int hiddenId,int flags) {
      notificationGroupData.put(id,((long)hiddenId<<32)|(flags&0xffffffffL));
    }
  }
  static class Settings {
    static final Settings INSTANCE=new Settings();
    static Settings instance() { return INSTANCE; }
    boolean needNotificationAppVersionUpdate(int accountId) { return false; }
  }
  static class Client {
    final List<Integer> removed=new ArrayList<>(), removedFrom=new ArrayList<>();
    void send(TdApi.RemoveNotification query,Object handler) { removed.add(query.id); removedFrom.add(query.group); }
  }
  // Topic settings double; XgramTopicMute's own decision has a production-class suite (test_forum_notification).
  static class Mute {
    static boolean dropsNotification(Tdlib tdlib,TdApi.Message message,boolean mentionGroup) { return message.topicMuted && !mentionGroup; }
    static boolean isTopicUnknown(Tdlib tdlib,TdApi.Message message) { return message.topicUnknown; }
    static boolean enablesPins(Tdlib tdlib,TdApi.Message message) { return message.topicPinsEnabled; }
  }
  static final Object PIN=new Object();
  static final TdApi.MessageSenderUser ORDINARY=new TdApi.MessageSenderUser(7), HIDDEN=new TdApi.MessageSenderUser(666);
  // Who is hidden is decided by production classes in test_shadow_membership.
  static class MoexMessageFilter {
    static boolean hidesNotificationsFrom(Tdlib tdlib,long userId) { return tdlib.hiddenUsers.contains(userId); }
  }
  static class Tdlib {
    // Chat 123 is a group, 55 is a private chat.
    final Set<Long> hiddenUsers=new HashSet<>(); long lastRead; int unreadMentions=1; boolean unknownChats;
    int scopeMuteFor; boolean useDefaultMuteFor=true, useDefaultPins=true; int chatMuteFor;
    TdApi.Chat chat(long id) {
      if (unknownChats) return null;
      TdApi.Chat chat=new TdApi.Chat(id); chat.lastReadInboxMessageId=lastRead; chat.unreadMentionCount=unreadMentions;
      chat.notificationSettings.useDefaultMuteFor=useDefaultMuteFor; chat.notificationSettings.muteFor=chatMuteFor;
      chat.notificationSettings.useDefaultDisablePinnedMessageNotifications=useDefaultPins;
      return chat;
    }
    boolean chatNotificationsEnabled(TdApi.Chat chat) {
      return chat.notificationSettings.useDefaultMuteFor ? scopeMuteFor==0 : chat.notificationSettings.muteFor==0;
    }
    final Client client=new Client();
    Client client() { return client; }
    Object silentHandler() { return null; }
    TdlibSettings settings=new TdlibSettings();
    TdlibSettings settings() { return settings; }
    boolean isUnauthorized() { return false; }
    TdApi.User chatUser(long id) { return new TdApi.User(); }
    boolean pending;
    Tdlib context() { return this; }
    int id() { return 0; }
    void setHavePendingNotifications(int accountId,boolean pending) { this.pending=pending; }
  }
  static class NotificationContext {
    TdApi.NotificationSettingsScope scope(TdApi.Chat chat) {
      return chat.id==123 ? new TdApi.NotificationSettingsScopeGroupChats() : new TdApi.NotificationSettingsScope();
    }
    boolean allowNotificationSound(long chatId) { return true; }
  }
  static class TdlibNotification implements Comparable<TdlibNotification> {
    final TdApi.Notification raw; final TdlibNotificationGroup group; final int id;
    TdlibNotification(Tdlib tdlib,TdApi.Notification raw,TdlibNotificationGroup group) { this.raw=raw; this.group=group; this.id=raw.id; }
    TdlibNotification(int id) { this.raw=null; this.group=null; this.id=id; }
    int getId() { return id; }
    long getChatId() { return group.chatId; }
    TdApi.NotificationType getNotificationContent() { return raw.type; }
    TdlibNotificationGroup group() { return group; }
    void markAsEdited(boolean display) {}
    public int compareTo(TdlibNotification other) { return Integer.compare(getId(),other.getId()); }
    /* NOTIFICATION_HIDDEN_METHOD */
  }
  static class TdlibNotificationGroup {
    static final int FLAG_VISIBLE=2, FLAG_HIDDEN_GLOBALLY=1;
    final Tdlib tdlib; final int id; final long chatId;
    int totalCount, hiddenNotificationId, flags=FLAG_VISIBLE;
    boolean isMention() { return false; }
    // Mirrors the Android object/database fixture, not its update policy.
    boolean removeDismissed=false;
    final ArrayList<TdlibNotification> notifications=new ArrayList<>();
    TdlibNotificationGroup(Tdlib tdlib,TdApi.UpdateNotificationGroup update) {
      this.tdlib=tdlib; id=update.notificationGroupId; chatId=update.chatId; totalCount=update.totalCount;
      if(update.addedNotifications!=null) for(TdApi.Notification raw:update.addedNotifications)
        notifications.add(new TdlibNotification(tdlib,raw,this));
      Collections.sort(notifications);
      restoreData();
    }
    TdlibNotificationGroup(Tdlib tdlib,TdApi.NotificationGroup raw) {
      this.tdlib=tdlib; id=raw.id; chatId=raw.chatId; totalCount=raw.totalCount;
      for(TdApi.Notification notification:raw.notifications) notifications.add(new TdlibNotification(tdlib,notification,this));
      Collections.sort(notifications);
      restoreData();
    }
    int getId() { return id; }
    long getChatId() { return chatId; }
    boolean needRemoveDismissedMessages() { return removeDismissed; }
    static final int HIDE_REASON_DATA_DROP=4;
    boolean dropNotificationData() { return false; }
    void markAsHidden(int reason) {}
    /* GROUP_METHODS */
  }
  static class Helper implements Iterable<TdlibNotificationGroup> {
    public Iterator<TdlibNotificationGroup> iterator() { return groups.values().iterator(); }
    final Tdlib tdlib=new Tdlib(); final NotificationContext context=new NotificationContext();
    final ArrayList<TdlibNotification> notifications=new ArrayList<>();
    final Map<Integer,TdlibNotificationGroup> groups=new HashMap<>();
    int hides, displays, alerts, rebuilds; boolean haveRebuilt;
    void rebuild() { rebuilds++; }
    void retainIcons() {}
    final List<Integer> displayedIds=new ArrayList<>();
    boolean accept(TdApi.NotificationGroupType type) { return true; }
    /* DROP_METHOD */
    boolean allowNotificationPreview() { return true; }
    TdlibNotificationGroup findNotificationGroup(int id) { return groups.get(id); }
    int indexOfNotification(int id) {
      for(int i=0;i<notifications.size();i++) if(notifications.get(i).getId()==id) return i;
      return -1;
    }
    void hideNotificationGroup(TdlibNotificationGroup group) { hides++; }
    void displayNotificationGroup(TdlibNotificationGroup group,boolean alert,long settingsChatId) {
      displays++; if(alert) alerts++; displayedIds.clear();
      for(TdlibNotification notification:group.notifications())
        if(!notification.isHidden()) displayedIds.add(notification.getId());
    }
    /* HELPER_METHODS */
  }
  static TdApi.Notification message(int id,long messageId) {
    return new TdApi.Notification(id,new TdApi.NotificationTypeNewMessage(new TdApi.Message(messageId)));
  }
  static TdApi.Notification push(int id,long messageId) {
    return new TdApi.Notification(id,new TdApi.NotificationTypeNewPushMessage(messageId));
  }
  static TdApi.UpdateNotificationGroup update(int count,TdApi.Notification[] added,int... removed) {
    TdApi.UpdateNotificationGroup update=new TdApi.UpdateNotificationGroup();
    update.totalCount=count; update.addedNotifications=added; update.removedNotificationIds=removed; return update;
  }
  static TdlibNotificationGroup fixture(Helper helper,int id,int count,TdApi.Notification... raws) {
    TdApi.UpdateNotificationGroup initial=update(count,raws); initial.notificationGroupId=id;
    TdlibNotificationGroup group=new TdlibNotificationGroup(helper.tdlib,initial);
    helper.groups.put(id,group); helper.notifications.addAll(group.notifications());
    Collections.sort(helper.notifications); return group;
  }
  static void check(boolean value,String message) { if(!value) throw new AssertionError(message); }
  static void zero(Helper helper,TdlibNotificationGroup group) {
    check(group.notifications().isEmpty(),"authoritative empty group must clear stale 4522");
    check(group.getTotalCount()==0,"empty group count must be zero");
    check(!helper.groups.containsKey(4),"empty group must be removed from helper");
    check(helper.notifications.stream().noneMatch(n->n.group().getId()==4),"global cache must lose every cleared group entry");
    check(helper.hides==1,"empty group must hide the Android notification once");
    check(helper.displays==0,"empty group must not re-post stale notifications");
  }
  static void staleAndCurrent() {
    Helper helper=new Helper();
    TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111),push(4839,222));
    fixture(helper,5,1,message(4500,99));
    helper.updateGroup(update(0,new TdApi.Notification[0],4839));
    zero(helper,group);
    check(helper.notifications.size()==1 && helper.notifications.get(0).getId()==4500,"other group cache must survive");
    check(helper.groups.containsKey(5),"other notification group must survive");
  }
  static void noRemovedIds() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111));
    group.hiddenNotificationId=4522; // Existing retention setting makes this individually visible.
    check(!group.notifications().get(0).isHidden(),"retained dismissed message fixture must match private-chat UX");
    TdApi.UpdateNotificationGroup empty=update(0,null); empty.removedNotificationIds=null;
    helper.updateGroup(empty); zero(helper,group);
  }
  static void nonempty() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111));
    group.hiddenNotificationId=4522; group.flags=0;
    helper.updateGroup(update(2,new TdApi.Notification[]{push(4839,222)}));
    check(group.notifications().size()==2 && helper.notifications.size()==2,"nonzero update keeps retained history");
    check(helper.displayedIds.equals(Arrays.asList(4522,4839)),"ordinary new push retains dismissed-message display UX");
    helper.updateGroup(update(1,null,4839));
    check(group.notifications().size()==1 && group.notifications().get(0).getId()==4522,"partial deletion preserves retained entry");
    check(helper.groups.get(4)==group && helper.hides==0,"nonzero group must remain available");
    check(helper.notifications.size()==1,"partial deletion must synchronize global cache");
  }
  static void pushReplacement() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,push(4839,222));
    group.hiddenNotificationId=4839; group.flags=0;
    helper.updateGroup(update(1,new TdApi.Notification[]{message(4840,222)},4839));
    check(group.hiddenNotificationId==4840 && group.isHidden(),"silent formal replacement must inherit dismissed state");
    check(helper.displays==0 && helper.hides==0,"dismissed push replacement must not display or remove valid group");
    check(group.notifications().size()==1 && group.notifications().get(0).getId()==4840,"replacement must update group cache");
    check(helper.notifications.size()==1 && helper.notifications.get(0).getId()==4840,"replacement must synchronize global cache");
  }
  static void laterNewMessage() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111),push(4839,222));
    group.setNotificationData(4839,0);
    long persistedBoundary=helper.tdlib.settings().getNotificationGroupData(4);
    check(group.isHidden(),"dismissed group fixture must start with a persisted hidden boundary");
    TdlibNotificationGroup otherGroup=fixture(helper,5,1,message(4500,99));
    otherGroup.setNotificationData(4500,0);
    long otherGroupData=helper.tdlib.settings().getNotificationGroupData(5);
    Helper otherAccount=new Helper();
    TdlibNotificationGroup accountGroup=fixture(otherAccount,4,1,message(7000,444));
    accountGroup.setNotificationData(7000,0);
    long otherAccountData=otherAccount.tdlib.settings().getNotificationGroupData(4);
    helper.updateGroup(update(0,null,4839)); zero(helper,group);
    check(helper.tdlib.settings().getNotificationGroupData(4)==persistedBoundary,"empty cache cleanup must preserve stored dismissal boundary");
    helper.updateGroup(update(1,new TdApi.Notification[]{message(4840,333)}));
    TdlibNotificationGroup rebuilt=helper.groups.get(4);
    check(rebuilt!=group && rebuilt.hiddenNotificationId==4839,"recreated group must restore persisted hidden boundary");
    check(!rebuilt.isHidden(),"new ID 4840 beyond boundary 4839 must be visible");
    check(helper.notifications.stream().filter(n->n.group().getId()==4).count()==1 && rebuilt.notifications().get(0).getId()==4840,"new activity must not resurrect old 4522");
    check(helper.displayedIds.equals(List.of(4840)),"only the genuinely new notification may display");
    helper.updateGroup(update(0,null,4840));
    check(!helper.groups.containsKey(4) && helper.notifications.stream().noneMatch(n->n.group().getId()==4),"subsequent empty cycle must remain consistent");
    check(helper.hides==2 && helper.displays==1,"read-clear cycles must not re-post old notification");
    check(helper.groups.get(5)==otherGroup && helper.notifications.size()==1 && helper.notifications.get(0).getId()==4500,"other group cache must survive clear and recreation");
    check(helper.tdlib.settings().getNotificationGroupData(5)==otherGroupData,"other group persisted boundary must not change");
    check(otherAccount.groups.get(4)==accountGroup && otherAccount.notifications.size()==1 && otherAccount.notifications.get(0).getId()==7000,"same group ID in another account must remain isolated");
    check(otherAccount.tdlib.settings().getNotificationGroupData(4)==otherAccountData && accountGroup.isHidden(),"other account persisted dismissal must not change");
    check(otherAccount.hides==0 && otherAccount.displays==0,"other account must receive no notification side effects");
  }
  static void unknownEmpty() {
    Helper helper=new Helper();
    helper.updateGroup(update(0,new TdApi.Notification[]{message(4522,111)}));
    check(helper.groups.isEmpty() && helper.notifications.isEmpty(),"zero total cannot create an unknown notification group");
    check(helper.displays==0,"contradictory empty update must not post a notification");
  }
  static TdApi.Notification mutedTopic(int id,long messageId) {
    TdApi.Notification notification=message(id,messageId);
    ((TdApi.NotificationTypeNewMessage)notification.type).message.topicMuted=true; return notification;
  }
  static TdApi.UpdateNotificationGroup sounding(int count,TdApi.Notification[] added,int... removed) {
    TdApi.UpdateNotificationGroup update=update(count,added,removed); update.notificationSoundId=5; return update;
  }
  static void filteredAll() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111));
    // TDLib counts and rings for a burst that is entirely in a muted topic.
    helper.updateGroup(sounding(3,new TdApi.Notification[]{mutedTopic(4523,112),mutedTopic(4524,113)}));
    check(helper.tdlib.client.removed.equals(List.of(4523,4524)),"filtered notifications are removed from TDLib");
    check(helper.displays==0 && helper.alerts==0,"fully filtered update must not re-show or ring");
    check(group.getTotalCount()==1,"filtered notifications must not inflate the summary count");
    check(group.notifications().size()==1 && helper.notifications.size()==1,"cache keeps only real notifications");
    helper.updateGroup(update(1,null,4523,4524)); // TDLib's answer to RemoveNotification
    check(helper.displays==0 && helper.hides==0 && group.notifications().size()==1,"the later TDLib removal changes nothing visible");
    // The total is the number of unread messages: TDLib keeps the dropped ones in it.
    helper=new Helper(); group=fixture(helper,4,1,message(4522,111));
    helper.updateGroup(sounding(3,new TdApi.Notification[]{mutedTopic(4523,112),mutedTopic(4524,113)}));
    helper.updateGroup(update(3,null,4523,4524));
    check(helper.displays==0 && helper.hides==0 && group.getTotalCount()==1,"unread messages without a notification show nothing again");
  }
  static void filteredHidden() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,2,message(4521,110),message(4522,111));
    group.setNotificationData(4522,0);
    check(group.isHidden(),"dismissed group fixture");
    helper.updateGroup(sounding(3,new TdApi.Notification[]{mutedTopic(4523,112)}));
    check(group.isHidden() && helper.displays==0 && helper.alerts==0,"a dismissed group must stay dismissed for filtered messages");
    helper.updateGroup(sounding(2,new TdApi.Notification[]{mutedTopic(4525,114)},4521));
    check(group.isHidden() && helper.displays==0 && helper.alerts==0 && group.getTotalCount()==1,"deletion plus filtered message keeps a dismissed group hidden");
    check(group.notifications().size()==1 && group.notifications().get(0).getId()==4522,"the deletion still applies");
    helper.updateGroup(sounding(1,new TdApi.Notification[]{mutedTopic(4526,115)},4522));
    check(!helper.groups.containsKey(4) && helper.hides==1 && helper.displays==0,"an emptied group is hidden without ringing");
  }
  static void filteredPartial() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,1,message(4522,111));
    helper.updateGroup(sounding(3,new TdApi.Notification[]{mutedTopic(4523,112),message(4524,113)}));
    check(helper.displays==1 && helper.alerts==1,"a real new message in the same update still alerts once");
    check(group.getTotalCount()==2,"count excludes only the filtered notification");
    check(helper.displayedIds.equals(List.of(4522,4524)),"only real notifications are shown");
  }
  static void pureDeletion() {
    Helper helper=new Helper(); TdlibNotificationGroup group=fixture(helper,4,2,message(4522,111),message(4523,112));
    helper.updateGroup(update(1,null,4523));
    check(helper.tdlib.client.removed.isEmpty(),"a deletion is never filtered");
    check(group.notifications().size()==1 && group.getTotalCount()==1 && helper.displays==1 && helper.alerts==0,"deletion updates silently");
  }
  static void mentionsGroup() {
    Helper helper=new Helper();
    TdApi.UpdateNotificationGroup mention=sounding(1,new TdApi.Notification[]{mutedTopic(4600,200)});
    mention.type=new TdApi.NotificationGroupTypeMentions(); mention.notificationGroupId=9;
    helper.updateGroup(mention);
    check(helper.tdlib.client.removed.isEmpty() && helper.groups.containsKey(9),"the Mentions group is decided by mention settings, not the topic mute");
    check(helper.displays==1 && helper.alerts==1,"mention in a muted topic still notifies");
  }
  static TdApi.Notification pinMessage(int id,long messageId) {
    TdApi.Notification n=message(id,messageId); ((TdApi.NotificationTypeNewMessage) n.type).message.content=PIN; return n;
  }
  static TdApi.Notification pinPush(int id,long messageId) {
    TdApi.Notification n=push(id,messageId); ((TdApi.NotificationTypeNewPushMessage) n.type).content=PIN; return n;
  }
  static Helper pinCase(int scopeMuteFor,boolean useDefault,int chatMuteFor,long chatId) {
    Helper h=new Helper();
    h.tdlib.scopeMuteFor=scopeMuteFor; h.tdlib.useDefaultMuteFor=useDefault; h.tdlib.chatMuteFor=chatMuteFor;
    TdApi.UpdateNotificationGroup u=sounding(3,new TdApi.Notification[]{pinMessage(40,400),message(41,401),pinPush(42,402)});
    u.type=new TdApi.NotificationGroupTypeMentions(); u.chatId=chatId;
    h.updateGroup(u);
    return h;
  }
  static void mutedGroupPins() {
    for (Helper h : new Helper[]{pinCase(Integer.MAX_VALUE,true,0,123),pinCase(0,false,3600,123)}) {
      check(h.tdlib.client.removed.equals(List.of(40)),"pins in a muted group are dropped");
      check(h.alerts==1 && h.displayedIds.equals(List.of(41)),"mention in a muted group still notifies");
      check(h.groups.get(4).getTotalCount()==1,"dropped pins are not counted");
      check(h.tdlib.settings.dropped.isEmpty() && h.dropped.size()==2,"TDLib doesn't count a removed pin after a restart");
    }
    Helper onlyPin=new Helper();
    onlyPin.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    TdApi.UpdateNotificationGroup u=sounding(1,new TdApi.Notification[]{pinPush(43,403)});
    u.type=new TdApi.NotificationGroupTypeMentions();
    onlyPin.updateGroup(u);
    check(onlyPin.alerts==0 && onlyPin.displays==0,"a pin-only update in a muted group stays silent");
  }
  static void restoredPins() {
    Helper h=new Helper(); h.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    TdApi.NotificationGroupType mentions=new TdApi.NotificationGroupTypeMentions();
    h.restoreState(new TdApi.UpdateActiveNotifications(
      new TdApi.NotificationGroup(4,mentions,123,3,pinMessage(40,400),message(41,401),pinPush(42,402)),
      new TdApi.NotificationGroup(5,mentions,123,1,pinMessage(43,403)),
      new TdApi.NotificationGroup(6,new TdApi.NotificationGroupType(),55,1,pinMessage(44,404))));
    check(h.tdlib.client.removed.equals(List.of(40,43)),"restored pins of a muted group are dropped");
    check(h.groups.keySet().equals(Set.of(4,6)),"a group left without notifications is not restored");
    check(h.groups.get(4).getTotalCount()==1 && h.groups.get(6).getTotalCount()==1,"dropped pins are not counted after a restart");
    check(h.notifications.size()==2 && h.notifications.get(0).getId()==41 && h.notifications.get(1).getId()==44,"mentions and private pins are restored");
    check(h.rebuilds==1 && h.tdlib.pending,"what is left is shown again");
    TdApi.Notification topicPin=pinMessage(45,405); ((TdApi.NotificationTypeNewMessage) topicPin.type).message.topicUnknown=true;
    Helper forum=new Helper(); forum.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    forum.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(5,mentions,123,2,pinMessage(43,403),topicPin)));
    check(forum.tdlib.client.removed.equals(List.of(43)) && forum.groups.get(5).getTotalCount()==1,"a restored pin of a topic that is not loaded yet stays");
    Helper live=new Helper(); live.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    TdApi.UpdateNotificationGroup u=sounding(1,new TdApi.Notification[]{topicPin}); u.type=mentions;
    live.updateGroup(u);
    check(live.tdlib.client.removed.equals(List.of(45)) && live.displays==0,"a new pin of an unloaded topic in a muted group is still dropped");
    Helper only=new Helper(); only.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    only.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(5,mentions,123,1,pinMessage(43,403))));
    check(only.rebuilds==0 && !only.tdlib.pending && only.groups.isEmpty(),"nothing is shown when only muted pins were stored");
    Helper unmuted=new Helper();
    unmuted.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(5,mentions,123,1,pinMessage(43,403))));
    check(unmuted.tdlib.client.removed.isEmpty() && unmuted.groups.get(5).getTotalCount()==1,"an unmuted group keeps its restored pins");
  }
  static void unmutedGroupPins() {
    Helper[] cases={pinCase(Integer.MAX_VALUE,false,0,123),pinCase(0,true,0,123),pinCase(Integer.MAX_VALUE,true,0,55)};
    String[] names={"explicitly unmuted group","unmuted group","private chat"};
    for (int i=0;i<cases.length;i++) {
      check(cases[i].tdlib.client.removed.isEmpty() && cases[i].displayedIds.equals(List.of(40,41,42)),names[i]+" keeps pin notifications");
    }
  }
  static void ownPinSettings() {
    Helper chatLevel=new Helper();
    chatLevel.tdlib.scopeMuteFor=Integer.MAX_VALUE; chatLevel.tdlib.useDefaultPins=false;
    TdApi.UpdateNotificationGroup u=sounding(2,new TdApi.Notification[]{pinMessage(50,500),pinPush(51,501)});
    u.type=new TdApi.NotificationGroupTypeMentions();
    chatLevel.updateGroup(u);
    check(chatLevel.tdlib.client.removed.isEmpty() && chatLevel.displayedIds.equals(List.of(50,51)),"a pin setting set on the muted group keeps its pins");
    Helper topicLevel=new Helper();
    topicLevel.tdlib.scopeMuteFor=Integer.MAX_VALUE;
    TdApi.Notification topicPin=pinMessage(52,502); ((TdApi.NotificationTypeNewMessage) topicPin.type).message.topicPinsEnabled=true;
    u=sounding(2,new TdApi.Notification[]{topicPin,pinMessage(53,503)});
    u.type=new TdApi.NotificationGroupTypeMentions();
    topicLevel.updateGroup(u);
    check(topicLevel.tdlib.client.removed.equals(List.of(53)) && topicLevel.displayedIds.equals(List.of(52)),"a topic that enables pins keeps them; other pins drop");
  }
  static TdApi.Notification from(TdApi.MessageSender sender,TdApi.Notification n) {
    if (n.type instanceof TdApi.NotificationTypeNewMessage) ((TdApi.NotificationTypeNewMessage) n.type).message.senderId=sender;
    else ((TdApi.NotificationTypeNewPushMessage) n.type).senderId=sender;
    return n;
  }
  static Helper hiding() { Helper h=new Helper(); h.tdlib.hiddenUsers.add(666L); return h; }
  static void hiddenUser() {
    Helper h=hiding();
    h.updateGroup(sounding(1,new TdApi.Notification[]{from(HIDDEN,push(60,600))}));
    check(h.alerts==0 && h.displays==0 && h.groups.isEmpty() && !h.tdlib.pending,"a push from a hidden user shows nothing");
    h.updateGroup(sounding(1,new TdApi.Notification[]{from(HIDDEN,message(61,600))},60));
    check(h.alerts==0 && h.displays==0 && h.groups.isEmpty() && h.tdlib.client.removed.equals(List.of(61)),"nor does the message that replaces it");
    TdApi.UpdateNotificationGroup mention=sounding(1,new TdApi.Notification[]{from(HIDDEN,message(62,601))});
    mention.type=new TdApi.NotificationGroupTypeMentions(); mention.notificationGroupId=9;
    h.updateGroup(mention);
    check(h.alerts==0 && h.displays==0 && h.tdlib.client.removedFrom.equals(List.of(4,9)),"a mention by a hidden user doesn't notify either");
    h.updateGroup(sounding(3,new TdApi.Notification[]{from(HIDDEN,message(63,602)),message(64,603)}));
    check(h.alerts==1 && h.displayedIds.equals(List.of(64)),"the next message of somebody else notifies");
    check(h.groups.get(4).getTotalCount()==1,"messages of hidden users aren't counted");
    h.updateGroup(update(3,null,63));
    check(h.displays==1 && h.groups.get(4).getTotalCount()==1,"TDLib's removal doesn't show the chat again");
    h.updateGroup(sounding(4,new TdApi.Notification[]{from(HIDDEN,message(65,604))})); h.updateGroup(update(4,null,65));
    check(h.displays==1 && h.alerts==1,"a later message of a hidden user leaves the notification alone");
    h.updateGroup(sounding(5,new TdApi.Notification[]{from(new TdApi.MessageSenderChat(),message(66,605))}));
    check(h.alerts==2 && h.groups.get(4).getTotalCount()==2,"a chat as the sender is never a hidden user");
    h.tdlib.lastRead=604; // everything up to here was read
    h.updateGroup(update(1,null,64));
    check(h.groups.get(4).getTotalCount()==1 && h.displayedIds.equals(List.of(66)),"read messages aren't left out of the count twice");
    h.updateGroup(sounding(2,new TdApi.Notification[]{message(67,606)}));
    check(h.groups.get(4).getTotalCount()==2 && h.tdlib.settings.dropped.keySet().equals(Set.of(62)) && h.dropped.size()==1,"nothing is remembered about read messages");
    h.updateGroup(update(0,null,66,67));
    check(h.groups.isEmpty() && h.notifications.isEmpty() && h.hides==1,"a read chat is hidden as before");
  }
  static void hiddenUserRestored() {
    Helper h=hiding(); TdApi.NotificationGroupType messages=new TdApi.NotificationGroupType();
    h.restoreState(new TdApi.UpdateActiveNotifications(
      new TdApi.NotificationGroup(4,messages,123,3,from(HIDDEN,message(70,700)),message(71,701),from(HIDDEN,push(72,702))),
      new TdApi.NotificationGroup(5,messages,55,1,from(HIDDEN,message(73,703)))));
    check(h.tdlib.client.removed.equals(List.of(70,73)) && h.tdlib.client.removedFrom.equals(List.of(4,5)),"stored notifications of a hidden user don't come back");
    check(h.groups.keySet().equals(Set.of(4)) && h.groups.get(4).getTotalCount()==1 && h.notifications.size()==1,"what is left is restored and counted");
    h.updateGroup(update(3,null,70));
    check(h.displays==0 && h.groups.get(4).getTotalCount()==1,"TDLib's removal changes nothing after a restart either");
  }
  static void hiddenLater() {
    Helper h=new Helper();
    TdlibNotificationGroup mixed=fixture(h,4,3,from(HIDDEN,message(80,800)),message(81,801),from(HIDDEN,push(82,802)));
    fixture(h,5,1,from(HIDDEN,message(83,803))); fixture(h,6,1,message(84,804));
    h.onHiddenUsersChanged();
    check(h.tdlib.client.removed.isEmpty(),"nobody hidden: nothing goes");
    h.tdlib.hiddenUsers.add(666L); h.onHiddenUsersChanged();
    check(h.tdlib.client.removed.equals(List.of(80,82,83)) && h.tdlib.client.removedFrom.equals(List.of(4,4,5)),"only what the hidden user sent goes, from its own group");
    h.updateGroup(update(3,null,80)); h.updateGroup(update(3,null,82));
    TdApi.UpdateNotificationGroup last=update(1,null,83); last.notificationGroupId=5; h.updateGroup(last);
    check(h.alerts==0 && h.hides==1 && !h.groups.containsKey(5),"a chat left without notifications disappears silently");
    check(h.displayedIds.equals(List.of(81)) && mixed.getTotalCount()==1 && h.notifications.size()==2,"the others stay with the right count");
  }
  static void total(Helper h,int total,int shows,String message) { h.updateGroup(update(total,null)); check(h.groups.get(4).getTotalCount()==shows,message+", shows "+h.groups.get(4).getTotalCount()); }
  static void pushThenMessage() {
    Helper h=hiding(); h.updateGroup(sounding(1,new TdApi.Notification[]{message(90,900)}));
    h.updateGroup(sounding(2,new TdApi.Notification[]{from(HIDDEN,push(91,901))}));
    check(h.tdlib.client.removed.isEmpty() && h.tdlib.settings.dropped.isEmpty(),"TDLib takes a push out of its total only if it still has it");
    check(h.alerts==1 && h.displays==1 && h.groups.get(4).getTotalCount()==1,"the push changes nothing");
    h.updateGroup(sounding(2,new TdApi.Notification[]{from(HIDDEN,message(92,901))},91)); total(h,3,2,"its message counts once, one more has no notification of its own");
    h.updateGroup(sounding(4,new TdApi.Notification[]{message(93,902)}));
    check(h.alerts==2 && h.groups.get(4).getTotalCount()==3 && h.displayedIds.equals(List.of(90,93)),"the next message counts");
    // The server's messages come without it: it was read elsewhere or deleted.
    h.updateGroup(sounding(5,new TdApi.Notification[]{from(HIDDEN,push(94,903))})); h.updateGroup(update(4,null,94)); total(h,4,3,"a push without a message");
  }
  static void restarted() {
    Helper h=hiding(); h.updateGroup(sounding(2,new TdApi.Notification[]{from(HIDDEN,message(100,1000)),message(101,1001)})); h.updateGroup(update(2,null,100));
    check(h.groups.get(4).getTotalCount()==1,"left out");
    Helper next=hiding(); next.tdlib.settings=h.tdlib.settings;
    next.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(4,new TdApi.NotificationGroupType(),123,2,message(101,1001))));
    check(next.groups.get(4).getTotalCount()==1,"still left out after a restart");
    next.tdlib.lastRead=1000; total(next,1,1,"read messages leave TDLib's total"); check(next.tdlib.settings.dropped.isEmpty(),"and are forgotten");
    // Deleted: TDLib counts it until the chat is read further, but not after a start.
    h=hiding(); h.updateGroup(sounding(2,new TdApi.Notification[]{from(HIDDEN,message(100,1000)),message(101,1001)}));
    h.onMessagesDeleted(55,new long[]{1000},0); check(h.tdlib.settings.dropped.size()==1,"of another chat");
    h.onMessagesDeleted(123,new long[]{999,1000},0); check(h.tdlib.settings.dropped.isEmpty(),"not kept for the next start"); total(h,2,1,"a deleted message is still in the total");
    h.updateGroup(sounding(3,new TdApi.Notification[]{message(102,1002)})); check(h.groups.get(4).getTotalCount()==2,"and still left out");
    h.tdlib.lastRead=1001; h.updateGroup(update(1,null,101)); check(h.groups.get(4).getTotalCount()==1 && h.dropped.size()==0,"until the chat is read further");
    // A mention read by itself: TDLib goes on counting it until it starts again.
    h=hiding(); TdApi.Notification mention=from(HIDDEN,message(110,1100)); ((TdApi.NotificationTypeNewMessage) mention.type).message.containsUnreadMention=true;
    TdApi.UpdateNotificationGroup u=sounding(2,new TdApi.Notification[]{mention,message(111,1101)}); u.type=new TdApi.NotificationGroupTypeMentions(); h.updateGroup(u);
    check(h.tdlib.settings.dropped.size()==1,"an unread mention is kept for the next start");
    // The app was gone when TDLib told that it was read: the chat has no unread mentions after the start.
    for (int left=0;left<3;left++) {
      Helper started=hiding(); started.tdlib.settings.dropped.putAll(h.tdlib.settings.dropped); started.tdlib.unreadMentions=left==1?1:0; started.tdlib.unknownChats=left==2;
      started.restoreState(new TdApi.UpdateActiveNotifications()); check(started.tdlib.settings.dropped.size()==(left==0?0:1) && started.dropped.size()==(left==0?0:1),"a mention read while the app was gone, "+left);
    }
    // TDLib tells about most chats only after its notifications.
    for (int unread=0;unread<2;unread++) {
      Helper started=hiding(); started.tdlib.settings.dropped.putAll(h.tdlib.settings.dropped); started.tdlib.unknownChats=true; started.restoreState(new TdApi.UpdateActiveNotifications());
      TdApi.Chat other=new TdApi.Chat(55), chat=new TdApi.Chat(123); chat.unreadMentionCount=unread;
      check(!started.areMentionsOutdated(other) && started.areMentionsOutdated(chat)==(unread==0),"a chat that comes later, "+unread);
      chat.unreadMentionCount=0; check(!started.areMentionsOutdated(chat),"only when it comes for the first time");
    }
    // The number of the group itself: read ones aren't in TDLib's total after a start. Two pins, one without a notification.
    Helper pinned=hiding(); pinned.tdlib.settings.dropped.putAll(h.tdlib.settings.dropped); pinned.tdlib.unreadMentions=0;
    pinned.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(4,new TdApi.NotificationGroupTypeMentions(),123,2,pinMessage(112,1102))));
    check(pinned.groups.get(4).getTotalCount()==2,"what was read before the start is left out of the number, "+pinned.groups.get(4).getTotalCount());
    // Logged out, or the database erased, maybe before anything was restored.
    for (boolean restored:new boolean[]{false,true}) {
      Helper out=hiding(); out.tdlib.settings.dropped.putAll(h.tdlib.settings.dropped); if (restored) out.restoreState(new TdApi.UpdateActiveNotifications(new TdApi.NotificationGroup(4,new TdApi.NotificationGroupTypeMentions(),123,2,message(111,1101))));
      check(out.dropped.size()==(restored?1:0),"before"); out.onDropNotificationData(false); check(out.tdlib.settings.dropped.size()==1,"nothing is forgotten for less");
      out.onDropNotificationData(true); check(out.dropped.size()==0 && out.tdlib.settings.dropped.isEmpty() && out.groups.isEmpty(),"the next account inherits dropped notifications, "+restored);
    }
    h.onMentionRead(123,1100); check(h.tdlib.settings.dropped.isEmpty() && h.dropped.size()==1,"a read one isn't");
  }
  public static void main(String[] args) {
    switch(args[0]) {
      case "stale-and-current": staleAndCurrent(); break;
      case "no-removed-ids": noRemovedIds(); break;
      case "nonempty": nonempty(); break;
      case "push-replacement": pushReplacement(); break;
      case "later-new-message": laterNewMessage(); break;
      case "unknown-empty": unknownEmpty(); break;
      case "filtered-all": filteredAll(); break;
      case "filtered-hidden": filteredHidden(); break;
      case "filtered-partial": filteredPartial(); break;
      case "pure-deletion": pureDeletion(); break;
      case "mentions-group": mentionsGroup(); break;
      case "muted-group-pins": mutedGroupPins(); break;
      case "restored-pins": restoredPins(); break;
      case "unmuted-group-pins": unmutedGroupPins(); break;
      case "own-pin-settings": ownPinSettings(); break;
      case "hidden-user": hiddenUser(); break;
      case "hidden-user-restored": hiddenUserRestored(); break;
      case "hidden-later": hiddenLater(); break;
      case "push-then-message": pushThenMessage(); break;
      case "restarted": restarted(); break;
      default: throw new AssertionError("unknown scenario: "+args[0]);
    }
    System.out.println("Notification cache production-method scenario passed: "+args[0]);
  }
}

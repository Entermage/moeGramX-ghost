import java.util.*;

/** Production rebuildNotificationsSilently/hideExtraSummaryNotifications with an Android notification shade double. */
public class NotificationRebuildHarness {
  @interface NonNull {}
  static class Context {}
  static class SparseIntArray {
    final TreeMap<Integer,Integer> map=new TreeMap<>();
    SparseIntArray(int capacity) {}
    void put(int k,int v) { map.put(k,v); }
    int size() { return map.size(); }
    int keyAt(int i) { return new ArrayList<>(map.keySet()).get(i); }
    int indexOfKey(int k) { return map.containsKey(k) ? 0 : -1; }
  }
  static class TdApi {
    static class NotificationSettingsScope { int getConstructor() { return 0; } }
    static class NotificationSettingsScopePrivateChats extends NotificationSettingsScope { static final int CONSTRUCTOR=1; int getConstructor() { return 1; } }
    static class NotificationSettingsScopeGroupChats extends NotificationSettingsScope { static final int CONSTRUCTOR=2; int getConstructor() { return 2; } }
    static class NotificationSettingsScopeChannelChats extends NotificationSettingsScope { static final int CONSTRUCTOR=3; int getConstructor() { return 3; } }
  }
  static class Td {
    static void assertNotificationSettingsScope_edff9c28() {}
    static RuntimeException unsupported(Object o) { return new UnsupportedOperationException(); }
  }
  // Chats below 100 are private, others are groups.
  static class ChatId {
    static boolean isUserChat(long id) { return id<100; }
    static boolean isBasicGroup(long id) { return id>=100; }
    static boolean isSupergroup(long id) { return false; }
  }
  static class Tdlib { boolean isChannelFast(long id) { return false; } }
  static class TdlibNotificationSettings {}
  static class TdlibNotificationGroup {
    static final int CATEGORY_DEFAULT=0, MAX_CATEGORY=3;
    final int id, category; final long chatId;
    TdlibNotificationGroup(int id,long chatId,int category) { this.id=id; this.chatId=chatId; this.category=category; }
    long getChatId() { return chatId; }
    int getCategory() { return category; }
  }
  /** Android's shade: cancelling a group summary removes its children too. */
  static class NotificationManagerCompat {
    final Set<String> shown=new TreeSet<>();
    void cancel(String tag,int id) {
      shown.remove(tag+":"+id);
      if (id<10) shown.removeIf(key->key.startsWith(tag+":"));
    }
  }
  static class TdlibNotificationHelper implements Iterable<TdlibNotificationGroup> {
    final List<TdlibNotificationGroup> groups=new ArrayList<>();
    final NotificationManagerCompat manager=new NotificationManagerCompat();
    NotificationManagerCompat manager() { return manager; }
    TdlibNotificationGroup findGroup(int id) { return groups.stream().filter(g->g.id==id).findFirst().orElse(null); }
    String tag(int category) { return "c"+category; }
    int getBaseNotificationId(int category) { return category; }
    public Iterator<TdlibNotificationGroup> iterator() { return groups.iterator(); }
  }
  static final int DISPLAY_STATE_FAIL=0, DISPLAY_STATE_OK=1;
  static final boolean USE_GROUPS=true;
  final Tdlib tdlib=new Tdlib();
  int displayChildNotification(NotificationManagerCompat manager,Context context,TdlibNotificationHelper helper,int badge,boolean preview,TdlibNotificationGroup group,TdlibNotificationSettings settings,boolean rebuild) {
    manager.shown.add(helper.tag(group.category)+":"+(100+group.id)); return DISPLAY_STATE_OK;
  }
  void displaySummaryNotification(NotificationManagerCompat manager,Context context,TdlibNotificationHelper helper,int badge,boolean preview,TdlibNotificationSettings settings,int category,boolean rebuild) {
    manager.shown.add(helper.tag(category)+":"+category);
  }
  /* STYLE_METHODS */

  static void check(boolean value,String message) { if(!value) throw new AssertionError(message); }
  static TdlibNotificationHelper shade(NotificationRebuildHarness style) {
    TdlibNotificationHelper helper=new TdlibNotificationHelper();
    helper.groups.add(new TdlibNotificationGroup(1,11,0)); helper.groups.add(new TdlibNotificationGroup(2,12,0));
    helper.groups.add(new TdlibNotificationGroup(3,101,2));
    style.rebuildNotificationsSilently(new Context(),helper,0,true,null,0,0);
    check(helper.manager.shown.equals(Set.of("c0:0","c0:101","c0:102","c2:2","c2:103")),"a full rebuild shows every group");
    return helper;
  }
  public static void main(String[] args) {
    NotificationRebuildHarness style=new NotificationRebuildHarness();
    TdlibNotificationHelper helper=shade(style); Set<String> all=new TreeSet<>(helper.manager.shown);
    style.rebuildNotificationsSilently(new Context(),helper,0,true,null,999,0);
    check(helper.manager.shown.equals(all),"a settings change of a chat without notifications keeps the others");
    style.rebuildNotificationsSilently(new Context(),helper,0,true,null,101,0);
    check(helper.manager.shown.equals(all),"rebuilding one chat keeps other categories");
    style.rebuildNotificationsSilently(new Context(),helper,0,true,null,0,1);
    check(helper.manager.shown.equals(all),"rebuilding one notification group keeps other categories");
    style.rebuildNotificationsSilently(new Context(),helper,0,true,new TdApi.NotificationSettingsScopeChannelChats(),0,0);
    check(helper.manager.shown.equals(all),"rebuilding one scope keeps other categories");
    helper.groups.remove(2);
    style.rebuildNotificationsSilently(new Context(),helper,0,true,null,0,0);
    check(helper.manager.shown.equals(Set.of("c0:0","c0:101","c0:102")),"a full rebuild still removes the summary of an empty category");
    System.out.println("notification rebuild scenarios passed");
  }
}

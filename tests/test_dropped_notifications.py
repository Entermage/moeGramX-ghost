"""The number on a chat's notification when some of its messages were dropped, against a simulated TDLib.

Runs the unchanged production class on the JVM. The simulation counts as TDLib does (NotificationManager and
MessagesManager of the version in use): a message without a notification stays in the total until the chat is read
further, also when it was deleted; a push is taken out when its message comes, unless it was removed before. Reading the
chat leaves its mentions unread, each is read by itself.
"""
from pathlib import Path
import unittest

from test_chat_open_latency import method
from test_forum_navigation_counters import run_java

DROPPED = Path(__file__).resolve().parents[1] / "app/src/main/java/moe/kirao/mgx/MoexDroppedNotifications.java"

HARNESS = r"""
package moe.kirao.mgx;
import java.util.*;
public class DroppedHarness {
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static final class Store implements MoexDroppedNotifications.Storage {
    final TreeMap<Integer,long[]> saved=new TreeMap<>();int writes;
    public void save(int id,int group,long chat,long message,boolean mention){writes++;saved.put(id,new long[]{group,chat,message,mention?1:0});}
    public void remove(int id){check(saved.remove(id)!=null,"only what is stored is removed");}
    public void removeAll(){saved.clear();}
    void load(MoexDroppedNotifications to){to.onStart();for(Map.Entry<Integer,long[]> e:saved.entrySet())to.restore(e.getKey(),(int)e.getValue()[0],e.getValue()[1],e.getValue()[2],e.getValue()[3]!=0);}
  }
  static final class Msg {long id;boolean hidden,dropped;int notification;Msg(long i,boolean h){id=i;hidden=h;}}
  /** One notification group of TDLib with what the app shows of it. */
  static final class Group {
    final int id;final long chat;final boolean mentions;final MoexDroppedNotifications dropped;
    final TreeMap<Long,Msg> unread=new TreeMap<>();final List<Msg> pushes=new ArrayList<>();int total;long read;
    Group(int i,long c,boolean m,MoexDroppedNotifications d){id=i;chat=c;mentions=m;dropped=d;}
    int shown(){int n=0;for(Msg m:unread.values())if(!m.dropped)n++;for(Msg m:pushes)if(!m.dropped)n++;return n;}
    int count(){return total-dropped.count(id,chat,mentions,total,read);}
    void endPushes(){int[] ids=new int[pushes.size()];for(int i=0;i<ids.length;i++)ids[i]=pushes.get(i).notification;total-=ids.length;pushes.clear();dropped.onRemovedByTdlib(ids);}
    void push(Msg m,int n){m=new Msg(m.id,m.hidden);m.notification=n;pushes.add(m);total++;if(m.hidden){m.dropped=true;dropped.addPending(n,id,chat,m.id);}}
    void message(Msg m,int n){endPushes();m.notification=n;unread.put(m.id,m);total++;if(m.hidden){m.dropped=true;dropped.add(n,id,chat,m.id,mentions);}}
    /** A pin notifies like a mention, but isn't an unread one. */
    void pin(int n){total++;dropped.addPin(n,id,chat,n*1000L);}
    /** A mention opened by itself: nothing before it is read. */
    void readOne(Msg m){unread.remove(m.id);if(!m.dropped)total--;told(m);}
    /** TDLib tells how many are left with it: none is the end of all. */
    void told(Msg m){if(unread.isEmpty())dropped.onAllMentionsRead(chat);else dropped.onMentionRead(chat,m.id);}
    /** TDLib empties the group then. */
    void readAll(){endPushes();unread.clear();total=0;dropped.onAllMentionsRead(chat);}
    void readUpTo(long upTo,boolean seen){if(upTo<=read)return;read=upTo;for(Msg m:new ArrayList<>(unread.headMap(upTo,true).values())){if(!mentions)unread.remove(m.id);else if(seen)readOne(m);}if(!mentions)total=unread.size()+pushes.size();}
    void delete(Msg m){unread.remove(m.id);if(!m.dropped)total--;if(mentions&&m.id%2==0)told(m);dropped.onMessagesDeleted(chat,new long[]{m.id-1,m.id,m.id+1},read);}
    void hide(){for(Msg m:unread.values())if(!m.dropped){m.dropped=true;dropped.add(m.notification,id,chat,m.id,mentions);}
      for(Iterator<Msg> i=pushes.iterator();i.hasNext();){Msg m=i.next();if(!m.dropped){i.remove();dropped.addRemovedPush(m.notification,id,chat,m.id,read);}}}
    void restarted(Random r){if(r.nextBoolean()&&!unread.isEmpty()){Msg m=unread.firstEntry().getValue();unread.remove(m.id);if(mentions&&r.nextBoolean())dropped.onMentionRead(chat,m.id);else dropped.onMessagesDeleted(chat,new long[]{m.id},read);} // before TDLib counted
      total=unread.size()+pushes.size();for(Msg m:pushes)if(m.dropped)dropped.addPending(m.notification,id,chat,m.id);}
  }
  static void simulate(boolean deleting){
    for(int seed=0;seed<6000;seed++){
      Random r=new Random(seed);Store store=new Store();MoexDroppedNotifications dropped=new MoexDroppedNotifications(store);
      Group[] groups={new Group(4,100,false,dropped),new Group(5,200,false,dropped),new Group(6,100,true,dropped)};long next=10;int notification=0;
      for(int step=0;step<80;step++){
        Group g=groups[r.nextInt(groups.length)];next+=2+r.nextInt(3);String when="seed "+seed+" step "+step;
        switch(r.nextInt(10)){
          case 0:case 1: g.message(new Msg(next,r.nextBoolean()),++notification);break;
          case 2: {Msg m=new Msg(next,r.nextBoolean());g.push(m,++notification);check(g.count()==g.shown(),"with a push, "+when);if(r.nextInt(3)>0)g.message(m,++notification);break;}
          case 3: g.endPushes();break; // the server's messages came without it: read or deleted meanwhile
          case 4: if(!g.unread.isEmpty())g.readUpTo(r.nextBoolean()?g.unread.lastKey():g.unread.firstKey(),r.nextBoolean());break; // seen, or only marked as read
          case 5: if(deleting&&!g.unread.isEmpty()){List<Msg> all=new ArrayList<>(g.unread.values());g.delete(all.get(r.nextInt(all.size())));}break;
          case 6: if(r.nextInt(4)==0)g.hide();break;
          case 7: if(r.nextInt(3)==0){dropped=null;MoexDroppedNotifications started=groups[0].dropped;store.load(started);for(Group each:groups)each.restarted(r);}break;
          case 8: if(!g.mentions)break;if(r.nextInt(6)==0)g.readAll();else if(r.nextInt(3)==0)g.pin(++notification);else if(!g.unread.isEmpty()){List<Msg> all=new ArrayList<>(g.unread.values());g.readOne(all.get(r.nextInt(all.size())));}break;
          default: g.message(new Msg(next,false),++notification);
        }
        for(Group each:groups)check(each.count()==each.shown(),"shows "+each.count()+" instead of "+each.shown()+", "+when);
      }
      for(Group g:groups)if(!g.mentions){g.endPushes();g.readUpTo(next+1,true);g.count();}
      for(long[] saved:store.saved.values())check(saved[0]==6,"nothing is stored about read messages");
    }
  }
  public static void main(String[] args){
    simulate(false);simulate(true);
    // Bounded, the oldest go first; other groups and accounts aren't touched.
    Store store=new Store();MoexDroppedNotifications d=new MoexDroppedNotifications(store);int max=MoexDroppedNotifications.MAX_COUNT;
    for(int i=1;i<=max+50;i++)d.add(i,i<=60?4:5,100,1000+i,false);
    check(d.size()==max&&store.saved.size()==max&&store.saved.firstKey()==51,"bounded in memory and in the store");
    check(d.count(4,100,false,500,0)==10&&d.count(5,100,false,500,0)==max-10,"by group");
    int writes=store.writes;for(int i=0;i<100;i++)d.count(5,100,false,500,0);check(store.writes==writes,"counting writes nothing");
    check(d.count(5,100,false,0,0)==0&&d.size()==10&&store.saved.size()==10,"an empty group is forgotten");
    d.clear();check(d.size()==0&&store.saved.isEmpty(),"everything is forgotten with the account");
    d.onRemovedByTdlib(null);d.add(7,4,100,50,false);d.onRemovedByTdlib(new int[]{7});check(d.count(4,100,false,3,0)==1,"TDLib's answer to the removal isn't the end of the message");
    d.onMessagesDeleted(200,new long[]{50},0);
    check(d.count(4,300,false,3,0)==0&&d.size()==0&&store.saved.isEmpty(),"another chat got the number of the group");
    for(int i=1;i<=max+5;i++)d.addPin(i,4,100,i);check(d.size()==max&&store.saved.isEmpty(),"pins are bounded too, and not kept for the next start");
    d.clear();d.add(1,4,100,50,false);d.onMentionRead(100,50);check(store.saved.size()==1,"a message of a group without mentions stays unread");d.clear();
    // All mentions of a chat read at once: those not in memory are only told by the count.
    d.add(1,6,100,50,true);d.add(2,6,100,51,true);d.add(3,4,100,52,false);d.add(4,7,101,50,true);List<Object[]> kept=new ArrayList<>();store.saved.forEach((id,v)->kept.add(new Object[]{id,v}));
    d.onAllMentionsRead(100);check(store.saved.keySet().equals(Set.of(3,4)),"mentions read all at once are kept for the next start");check(d.count(6,100,true,5,60)==2,"but go on being counted now");
    d.onStart();for(Object[] e:kept){long[] v=(long[])e[1];store.saved.put((Integer)e[0],v);d.restore((Integer)e[0],(int)v[0],v[1],v[2],v[3]!=0);}d.onAllMentionsRead(100);check(d.count(6,100,true,12,60)==0&&d.count(4,100,false,1,10)==1&&d.count(7,101,true,1,60)==1,"after a start twelve new mentions are twelve");d.clear();
    d.add(1,6,100,50,true);d.add(2,4,101,51,false);d.addPin(3,6,102,52);d.add(4,6,103,53,true);d.onMentionRead(103,53);check(d.chatsWithMentions().equals(Set.of(100L)),"only unread mentions are asked about after a start");d.clear();
    // Read, then deleted, before TDLib gave another number: it counted anew when the message was read.
    d.add(1,4,100,50,false);d.onMessagesDeleted(100,new long[]{50},60);check(d.count(4,100,false,3,60)==0,"a message read before it was deleted is left out");
    d.add(1,6,100,50,true);d.onMessagesDeleted(100,new long[]{50},60);check(d.count(6,100,true,3,60)==1,"but a mention isn't counted anew then");d.clear();
    System.out.println("Dropped notifications: "+checks+" checks passed");
  }
}
"""


STORE = r"""
import java.util.*;
public class StoreHarness {
  static class MoexDroppedNotifications {final List<String> got=new ArrayList<>();void restore(int id,int group,long chat,long message,boolean mention){got.add(id+" "+group+" "+chat+" "+message+" "+mention);}}
  static class LevelDB {static class Entry {String key;long[] value;String key(){return key;}long[] asLongArray(){return value;}}}
  static class Settings {static final Settings I=new Settings();final TreeMap<String,long[]> data=new TreeMap<>();static Settings instance(){return I;}Settings pmc(){return this;}void putLongArray(String k,long[] v){data.put(k,v);}void remove(String k){data.remove(k);}void removeByPrefix(String p){data.keySet().removeIf(k->k.startsWith(p));}
    List<LevelDB.Entry> find(String prefix){List<LevelDB.Entry> l=new ArrayList<>();for(Map.Entry<String,long[]> e:data.entrySet())if(e.getKey().startsWith(prefix)){LevelDB.Entry x=new LevelDB.Entry();x.key=e.getKey();x.value=e.getValue();l.add(x);}return l;}}
  static class Tdlib {int id;int id(){return id;}}
  static final String DROPPED_NOTIFICATION_PREFIX="dropped_";static String key(String k,int account){return account+"_"+k;}
  final Tdlib tdlib=new Tdlib();StoreHarness(int account){tdlib.id=account;}
  METHODS
  public static void main(String[] args){
    StoreHarness a=new StoreHarness(0),b=new StoreHarness(1);a.setDroppedNotification(7,4,-100L,1L<<40,true);a.setDroppedNotification(8,5,200,3,false);b.setDroppedNotification(7,1,1,1,false);a.setDroppedNotification(9,5,200,4,false);a.deleteDroppedNotification(9);
    Settings.I.data.put(key("dropped_5",0),new long[]{5,1,1,1});
    MoexDroppedNotifications d=new MoexDroppedNotifications();a.restoreDroppedNotifications(d);if(Settings.I.data.size()!=3)throw new AssertionError("one of an earlier version stays for good");
    if(!d.got.equals(List.of("7 4 -100 "+(1L<<40)+" true","8 5 200 3 false")))throw new AssertionError(d.got.toString());
    b.deleteDroppedNotifications();d.got.clear();b.restoreDroppedNotifications(d);if(!d.got.isEmpty()||Settings.I.data.size()!=2)throw new AssertionError("all of one account, none of another "+Settings.I.data.keySet());
  }
}
"""


HANDED_ON = r"""
import java.util.*;
public class TdlibNotificationManager {
  @interface AnyThread {} @interface NotificationThread {}
  static class TdApi {static class UpdateMessageMentionRead {long chatId,messageId;int unreadMentionCount;}static class UpdateChatUnreadMentionCount {long chatId;int unreadMentionCount;}
    static class Chat {long id,lastReadInboxMessageId;int unreadMentionCount;}static class UpdateDeleteMessages {long chatId;long[] messageIds;boolean fromCache;}}
  static class Dropped {final List<String> got=new ArrayList<>();void onMentionRead(long chat,long message){got.add(chat+" "+message);}void onAllMentionsRead(long chat){got.add(chat+" all");}void onMessagesDeleted(long chat,long[] messages,long read){got.add(chat+" deleted "+Arrays.toString(messages)+" read "+read);}}
  static class MoexShadowUnreadManager {static void onMessagesDeleted(Object tdlib,long chat,long[] messages){}}
  static class Tdlib {
    static class Listeners {void updateMessagesDeleted(TdApi.UpdateDeleteMessages u){}}static class Global {Global global(){return this;}void notifyUpdateMessagesDeleted(Tdlib t,TdApi.UpdateDeleteMessages u){}}
    final Listeners listeners=new Listeners();final Global context=new Global();final TdlibNotificationManager notificationManager;Tdlib(TdlibNotificationManager m){notificationManager=m;}
    TdApi.Chat chat(long id){if(id!=100)return null;TdApi.Chat c=new TdApi.Chat();c.lastReadInboxMessageId=77;return c;}
    TDLIB_METHOD
  }
  static class Helper {final Dropped dropped=new Dropped();boolean areMentionsOutdated(TdApi.Chat chat){return chat.id==102;}
    HELPER_METHOD
  }
  static class Queue {void send(int what,Object object){switch(what){
    HANDLER
    default:throw new AssertionError();
  }}}
  static final int ON_MENTION_READ=31,ON_MESSAGES_DELETED=30;final Queue queue=new Queue();final Helper notification=new Helper();
  METHODS
  public static void main(String[] args){
    TdlibNotificationManager h=new TdlibNotificationManager();TdApi.UpdateMessageMentionRead one=new TdApi.UpdateMessageMentionRead();one.chatId=100;one.messageId=50;one.unreadMentionCount=2;h.onMentionRead(one);one.unreadMentionCount=0;h.onMentionRead(one);
    TdApi.UpdateChatUnreadMentionCount count=new TdApi.UpdateChatUnreadMentionCount();count.chatId=101;count.unreadMentionCount=3;h.onUnreadMentionCount(count);count.unreadMentionCount=0;h.onUnreadMentionCount(count);
    for(long id=102;id<104;id++){TdApi.Chat chat=new TdApi.Chat();chat.id=id;h.onNewChat(chat);}
    for(int i=0;i<3;i++){TdApi.UpdateDeleteMessages gone=new TdApi.UpdateDeleteMessages();gone.chatId=i==1?200:100;gone.messageIds=new long[]{9,5};gone.fromCache=i==2;new Tdlib(h).updateMessagesDeleted(gone);}
    if(!h.notification.dropped.got.equals(List.of("100 50","100 all","101 all","102 all","100 deleted [5, 9] read 77","200 deleted [5, 9] read 0")))throw new AssertionError(h.notification.dropped.got.toString());
  }
}
"""


def files(source=None):
    text = DROPPED.read_text(encoding="utf-8")
    return {"moe/kirao/mgx/DroppedHarness.java": HARNESS, "moe/kirao/mgx/MoexDroppedNotifications.java": source(text) if source else text}


class DroppedNotificationsTest(unittest.TestCase):
    def test_number_is_exact(self):
        result = run_java(files(), "moe.kirao.mgx.DroppedHarness")
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def fails(self, old, new, message):
        def change(text):
            self.assertEqual(text.count(old), 1, old)
            return text.replace(old, new)
        result = run_java(files(change), "moe.kirao.mgx.DroppedHarness")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_negative_key_read_after_the_removal(self):
        # TreeMap moves the next entry into the node of the removed one.
        self.fails("if (entry.isStored) storage.remove(notificationId);", "if (entry.isStored) storage.remove(item.getKey());", "only what is stored is removed")

    def test_negative_push_counted_after_its_message(self):
        self.fails("if (entry != null && entry.isPending) entries.remove(notificationId);", "", "instead of")

    def test_negative_removed_push_forgotten_at_once(self):
        self.fails("    entry.isGone = true;\n    entry.goneWhenReadUpTo = lastReadMessageId;\n    entries.put(notificationId, entry);", "", "instead of")

    def test_negative_deleted_message_forgotten_at_once(self):
        self.fails("if (entry.isGone) return areMentions || lastReadMessageId <= entry.goneWhenReadUpTo;", "if (entry.isGone) return false;", "instead of")

    def test_negative_deleted_message_kept_for_the_next_start(self):
        self.fails("      storage.remove(item.getKey());\n      entry.isStored = false;\n      if", "      if", "nothing is stored about read messages")

    def test_negative_mention_read_by_itself_kept_for_the_next_start(self):
        self.fails("entry.isMention && entry.isStored) {", "false) {", "instead of")

    def test_negative_deleted_before_it_was_counted(self):
        self.fails("if (entry.isRestored || !entry.isMention &&", "if (!entry.isMention &&", "instead of")

    def test_negative_group_number_used_again(self):
        self.fails("entry.chatId == chatId && isCounted", "isCounted", "another chat got the number")

    def test_negative_mention_forgotten_when_the_chat_was_read(self):
        # As before: after a start a mention counted only above the chat's read position.
        self.fails("return areMentions || entry.messageId", "return areMentions && !entry.isRestored || entry.messageId", "instead of")

    def test_negative_mention_read_before_it_was_counted(self):
        self.fails("        if (entry.isRestored) iterator.remove(); // not counted yet since TDLib started, and it won't be\n", "", "instead of")

    def test_negative_read_all_at_once(self):
        self.fails("onMentionsRead(chatId, 0);", "", "instead of")

    def hand_on(self, change=None):
        root = DROPPED.parents[3] / "org/thunderdog/challegram/telegram"
        manager = (root / "TdlibNotificationManager.java").read_text(encoding="utf-8")
        source = (HANDED_ON.replace("METHODS", "\n".join(method(manager, s) for s in (
            "public void onMentionRead (", "public void onUnreadMentionCount (", "private void onMentionReadImpl (", "public void onNewChat (",
            "public void onMessagesDeleted (", "private void onMessagesDeletedImpl (")))
            .replace("HANDLER", method(manager, "case ON_MENTION_READ:") + "\n" + method(manager, "case ON_MESSAGES_DELETED:"))
            .replace("HELPER_METHOD", "\n".join(method((root / "TdlibNotificationHelper.java").read_text(encoding="utf-8"), s) for s in (
                "public void onMentionRead (", "public void onMessagesDeleted (")))
            .replace("TDLIB_METHOD", method((root / "Tdlib.java").read_text(encoding="utf-8"), "private void updateMessagesDeleted (")))
        if change:
            self.assertEqual(source.count(change[0]), 1, change[0])
            source = source.replace(*change)
        return run_java({"TdlibNotificationManager.java": source}, "TdlibNotificationManager")

    def test_read_mentions_are_followed(self):
        tdlib = (DROPPED.parents[3] / "org/thunderdog/challegram/telegram/Tdlib.java").read_text(encoding="utf-8")
        self.assertIn("notificationManager.onUnreadMentionCount(update);", method(tdlib, "private void updateChatUnreadMentionCount ("))
        self.assertIn("notificationManager.onMentionRead(update);", method(tdlib, "private void updateMessageMentionRead ("))
        new_chat = method(tdlib, "private void updateNewChat (")
        # Known before it is reported, and expected before it is looked up: else a chat coming in meanwhile is missed.
        self.assertLess(new_chat.index("chats.put(update.chat.id, update.chat);"), new_chat.index("notificationManager.onNewChat(update.chat);"))
        helper = (DROPPED.parents[3] / "org/thunderdog/challegram/telegram/TdlibNotificationHelper.java").read_text(encoding="utf-8")
        self.assertLess(helper.index("unknownMentionChats.add(chatId);"), helper.index("areMentionsOutdated(chat)) dropped"))
        result = self.hand_on()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_mention_and_all_mentions_confused(self):
        self.assertNotEqual(self.hand_on(("if (messageId != 0) {", "if (messageId == 0) {")).returncode, 0)

    def test_negative_chat_and_message_confused(self):
        self.assertNotEqual(self.hand_on(("onMentionReadImpl((long) data[1], (long) data[2])", "onMentionReadImpl((long) data[2], (long) data[1])")).returncode, 0)

    def test_negative_deletion_not_handed_on(self):
        self.assertNotEqual(self.hand_on(("    notificationManager.onMessagesDeleted(update, chat != null ? chat.lastReadInboxMessageId : 0);\n", "")).returncode, 0)

    def test_negative_deletion_without_the_read_position(self):
        self.assertNotEqual(self.hand_on(("chat != null ? chat.lastReadInboxMessageId : 0", "0")).returncode, 0)

    def test_negative_read_before_it_was_deleted(self):
        self.fails("entry.isRestored || !entry.isMention && entry.messageId <= lastReadMessageId", "entry.isRestored", "a message read before it was deleted")

    def test_stored_as_it_is_read(self):
        source = (DROPPED.parents[3] / "org/thunderdog/challegram/telegram/TdlibSettingsManager.java").read_text(encoding="utf-8")
        methods = "\n".join(method(source, signature) for signature in (
            "public void setDroppedNotification (", "public void deleteDroppedNotification (", "public void deleteDroppedNotifications (", "public void restoreDroppedNotifications ("))
        result = run_java({"StoreHarness.java": STORE.replace("METHODS", methods)}, "StoreHarness")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_read_messages_left_out_twice(self):
        self.fails("entry.messageId > lastReadMessageId;", "true;", "instead of")

    def test_negative_mentions_end_with_the_chat(self):
        self.fails("return areMentions || entry.messageId", "return entry.messageId", "instead of")

    def test_negative_nothing_remembered_after_a_start(self):
        self.fails("    entry.isStored = entry.isRestored = true;\n    entries.put(notificationId, entry);", "", "instead of")

    def test_negative_unbounded(self):
        self.fails("while (entries.size() > MAX_COUNT)", "while (entries.size() > MAX_COUNT * 9)", "bounded in memory")


if __name__ == "__main__":
    unittest.main()

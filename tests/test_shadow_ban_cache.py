"""The manual hidden-user lists and the keep-alive flag of MoexConfig against a counting LevelDB double.

The methods are extracted unchanged from the production class; only the database and the listeners are doubles.
"""
import subprocess
import unittest

from test_chat_navigation import block
from test_preview_filter import CONFIG, run_java

HARNESS = r"""
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
public class ShadowBanCacheHarness {
  static class LevelDB {
    final Map<String,Object> values=new HashMap<>();int reads,writes;Runnable duringRead;
    synchronized long[] getLongArray(String k){reads++;long[] v=(long[])values.get(k);v=v!=null?v.clone():null;
      Runnable r=duringRead;duringRead=null;if(r!=null)r.run();return v;}
    Runnable afterWrite=()->{};
    synchronized void putLongArray(String k,long[] v){writes++;values.put(k,v.clone());afterWrite.run();}
    synchronized void remove(String k){writes++;values.remove(k);afterWrite.run();}
    synchronized void putBoolean(String k,boolean v){writes++;values.put(k,v);}
    synchronized boolean getBoolean(String k,boolean d){return (Boolean)values.getOrDefault(k,d);}
  }
  static class MoexShadowUnreadManager {
    static Runnable onInvalidate;
    static void invalidateAccount(int account){if(onInvalidate!=null)onInvalidate.run();}
  }
  static class MoexConfig {
    static final String KEY_SHADOW_BANNED_USERS_PREFIX="shadow_banned_users_",KEY_MAIN_BLOCKED_USERS_PREFIX="main_",KEY_MAIN_BLOCKED_USERS_HEAD_PREFIX="main_head_",KEY_KEEP_ALIVE_SERVICE_STARTED="started";
    final LevelDB config=new LevelDB();
    void notifyClientListeners(String k,Object n,Object o){}
    __METHODS__
  }
  static int checks;
  static void check(boolean value,String reason){checks++;if(!value)throw new AssertionError(reason);}
  public static void main(String[] args) throws Exception {
    MoexConfig c=new MoexConfig();
    for(int i=0;i<300;i++)check(!c.isShadowBanned(1,42),"nobody is hidden");
    check(c.config.reads==1,"a missing list is looked up once, not "+c.config.reads+" times");
    // Whoever is told of a change sees it: pages filtered before it are told apart by the revision that follows.
    MoexShadowUnreadManager.onInvalidate=()->check(c.isShadowBanned(1,42),"the new list is there before anybody is told");
    c.setShadowBanned(1,42,true);
    MoexShadowUnreadManager.onInvalidate=()->check(!c.isShadowBanned(1,42)&&c.isShadowBanned(1,43),"so is a whole new list");
    long[] mine={43,44};c.setShadowBannedUsers(1,mine);mine[0]=42;
    MoexShadowUnreadManager.onInvalidate=null;
    c.getShadowBannedUsers(1)[1]=42;
    check(!c.isShadowBanned(1,42)&&c.isShadowBanned(1,43)&&c.isShadowBanned(1,44),"arrays of the callers are their own");
    check(!c.isShadowBanned(2,43),"other accounts have their own list");
    int reads=c.config.reads;for(int i=0;i<300;i++)c.isShadowBanned(i%2+1,43);
    check(c.config.reads==reads,"no database access for each message");
    MoexConfig restarted=new MoexConfig();restarted.config.values.putAll(c.config.values);
    check(restarted.isShadowBanned(1,44)&&!restarted.isShadowBanned(1,42),"the database has the same list");
    MoexShadowUnreadManager.onInvalidate=()->check(!c.isShadowBanned(1,43),"the next login doesn't inherit it");
    c.clearAccountData(1);MoexShadowUnreadManager.onInvalidate=null;
    check(!c.isShadowBanned(1,43)&&c.getShadowBannedUsers(1).length==0,"cleared");

    // A change while the list is read for the first time: the old one must not stay.
    MoexConfig race=new MoexConfig();Thread[] writer={null};
    race.config.duringRead=()->{writer[0]=new Thread(()->race.setShadowBanned(1,7,true));writer[0].start();try{writer[0].join(200);}catch(InterruptedException e){}};
    race.isShadowBanned(1,7);writer[0].join(5000);
    check(race.isShadowBanned(1,7),"a list read before a change replaced the new one");

    c.config.writes=0;c.setKeepAliveServiceStarted(false);c.setKeepAliveServiceStarted(false);
    check(c.config.writes==0,"nothing to delete");
    c.setKeepAliveServiceStarted(true);c.setKeepAliveServiceStarted(true);
    check(c.config.writes==1&&c.wasKeepAliveServiceStarted(),"written once");
    c.setKeepAliveServiceStarted(false);
    check(c.config.writes==2&&!c.wasKeepAliveServiceStarted()&&!c.config.values.containsKey("started"),"and deleted");
    // The saved block list and how the server began it: list n belongs to head n. The process may end after any write.
    MoexConfig b=new MoexConfig();
    b.config.afterWrite=()->{
      long[] head=b.getMainBlockedUsersHead(1,500),list=b.getMainBlockedUsers(1,500);
      check(head==null||list!=null&&list[0]==head[0],"the head of another list after write "+b.config.writes);
    };
    b.setMainBlockedUsers(1,500,new long[]{1,9},new long[]{1,350,9});
    check(Arrays.equals(b.getMainBlockedUsers(1,500),new long[]{1,9})&&Arrays.equals(b.getMainBlockedUsersHead(1,500),new long[]{1,350,9}),"both are saved");
    check(b.getMainBlockedUsersHead(1,501)==null&&b.getMainBlockedUsersHead(2,500)==null,"for this login only");
    b.setMainBlockedUsers(1,500,new long[]{2,9},new long[]{2,351,9});
    check(b.getMainBlockedUsersHead(1,500)[1]==351,"a new list with its own head");
    b.setMainBlockedUsers(1,500,new long[]{2,8,9},null);
    check(b.getMainBlockedUsersHead(1,500)==null&&b.getMainBlockedUsers(1,500).length==3,"a change without one drops it");
    b.config.writes=0;b.setMainBlockedUsers(1,500,new long[]{2,8,9},null);check(b.config.writes==0,"nothing new, nothing written");
    b.setMainBlockedUsers(1,500,new long[]{2,8,9},new long[]{2,352,9});check(b.config.writes==1,"the same list keeps its place");
    b.clearAccountData(1);check(b.getMainBlockedUsersHead(1,500)==null&&b.getMainBlockedUsers(1,500)==null,"both are cleared");
    System.out.println("Shadow Ban cache: "+checks+" production checks passed");
  }
}
"""


def harness():
    field = next(line for line in CONFIG.read_text(encoding="utf-8").splitlines() if " shadowBannedUsers = " in line)
    methods = field + "\n" + "\n".join(block(CONFIG, name) for name in (
        "public void remove (String key)", "public void putLongArray (", "public long[] getLongArray (",
        "public void putBoolean (", "public boolean getBoolean (",
        "private static String shadowBannedUsersKey (", "public boolean isShadowBanned (",
        "private synchronized long[] loadShadowBannedUsers (", "private synchronized void saveShadowBannedUsers (",
        "public synchronized void setShadowBanned (", "public synchronized long[] getShadowBannedUsers (",
        "public synchronized void setShadowBannedUsers (", "public synchronized void clearAccountData (",
        "public @Nullable long[] getMainBlockedUsers (", "public @Nullable long[] getMainBlockedUsersHead (",
        "public void setMainBlockedUsers (", "private static long[] withUserId (",
        "public boolean wasKeepAliveServiceStarted (", "public void setKeepAliveServiceStarted (",
    ))
    return HARNESS.replace("__METHODS__", methods.replace("@Nullable ", ""))


class ShadowBanCacheTest(unittest.TestCase):
    def test_lists_are_read_once_and_never_stale(self):
        run_java({"ShadowBanCacheHarness.java": harness()}, "ShadowBanCacheHarness")

    def test_filling_the_cache_without_the_lock_keeps_an_old_list(self):
        source = harness()
        self.assertEqual(source.count("private synchronized long[] loadShadowBannedUsers ("), 1)
        source = source.replace("private synchronized long[] loadShadowBannedUsers (", "private long[] loadShadowBannedUsers (") \
            .replace("public synchronized long[] getShadowBannedUsers (", "public long[] getShadowBannedUsers (") \
            .replace("synchronized long[] getLongArray(", "long[] getLongArray(")
        with self.assertRaises(subprocess.CalledProcessError):
            run_java({"ShadowBanCacheHarness.java": source}, "ShadowBanCacheHarness")

    def test_the_first_page_never_outlives_its_list(self):
        for old, new in (("if ((changed || head == null) && getLongArray(headKey) != null) remove(headKey);", "if (head == null) remove(headKey);"),
                         ("    remove(KEY_MAIN_BLOCKED_USERS_HEAD_PREFIX + accountId);\n", "")):
            source = harness()
            self.assertEqual(source.count(old), 1)
            with self.subTest(old), self.assertRaises(subprocess.CalledProcessError):
                run_java({"ShadowBanCacheHarness.java": source.replace(old, new)}, "ShadowBanCacheHarness")


if __name__ == "__main__":
    unittest.main()

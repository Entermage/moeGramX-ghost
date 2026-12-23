"""Production blacklist synchronization with deterministic transport/clock doubles."""
import subprocess
import unittest

from test_chat_navigation import block
from test_preview_filter import run_java
from test_shadow_membership import membership_sources, JAVA
from test_shadow_membership_reads import chat_sources
from test_shadow_timeout_lifecycle import lifecycle_sources, COMMON

KEY = "moe/kirao/mgx/MoexShadowUnreadManager.java"
TDLIB = "org/thunderdog/challegram/telegram/Tdlib.java"
API = "org/drinkless/tdlib/TdApi.java"


def run_case(body, *, sources=None):
    sources = lifecycle_sources() if sources is None else sources
    sources[KEY] = sources[KEY].replace("__HARNESS__", COMMON.replace("__SCENARIO__", body).replace("Shadow timeout lifecycle:", "Blacklist sync:"))
    run_java(sources, "moe.kirao.mgx.MoexShadowUnreadManager")


def event_sources(old_local=False, old_profile=False):
    sources = lifecycle_sources()
    local = block(JAVA / TDLIB, "public void blockSender (").replace("@Nullable ", "")
    if old_local:
        local = "public void blockSender(TdApi.MessageSender sender,TdApi.BlockList blockList,Client.ResultHandler handler){client().send(new TdApi.SetMessageSenderBlockList(sender,blockList),handler);}"
    sources[TDLIB] = sources[TDLIB].replace("public class Tdlib {", """
import org.drinkless.tdlib.Client;
import moe.kirao.mgx.MoexShadowUnreadManager;
public class Tdlib {
  public final Client localClient=new Client();
  public Client client(){return localClient;}
  public void uiExecute(Runnable r){ui().post(r);}
""" + local)
    sources["org/drinkless/tdlib/Client.java"] = """
package org.drinkless.tdlib;
public class Client {
  public interface ResultHandler {void onResult(TdApi.Object result);}
  public java.util.Queue<ResultHandler> pending=new java.util.ArrayDeque<>();
  public void send(TdApi.SetMessageSenderBlockList f,ResultHandler h){pending.add(h);}
  public void answer(TdApi.Object result){pending.remove().onResult(result);}
}
"""
    sources[API] = sources[API].replace("public class TdApi {", """
public class TdApi {
  public static class SetMessageSenderBlockList {public SetMessageSenderBlockList(MessageSender s,BlockList b){}}
  public static class UserFullInfo {public BlockList blockList; public String bio;}
  public static class UpdateUserFullInfo {public long userId; public UserFullInfo userFullInfo=new UserFullInfo();}
""")
    profile = block(JAVA / "org/thunderdog/challegram/telegram/TdlibCache.java", "void onUpdateUserFull (")
    if old_profile:
        profile = profile.replace("    MoexShadowUnreadManager.onBlockListChanged(tdlib, update.userId,\n      update.userFullInfo.blockList instanceof TdApi.BlockListMain);\n", "")
    sources[KEY] = sources[KEY].replace("__HARNESS__", """
  static class UserCache {
    final Tdlib tdlib; final Object dataLock=new Object(); long myUserId;
    final List<Object> myUserListeners=new ArrayList<>();
    UserCache(Tdlib t){tdlib=t;}
    boolean putUserFull(long u,TdApi.UserFullInfo f){return true;}
    void notifyUserFullListeners(long u,TdApi.UserFullInfo f){}
    void notifyMyUserBioListeners(Iterator<Object> i,String b){}
""" + profile + "\n}\n__HARNESS__")
    return sources


def background_sources():
    """With the checks of chats that no row or open chat asks for."""
    sources = lifecycle_sources()
    stub = "  public static void scheduleForChat(Tdlib t,long chatId) {}\n"
    assert sources[KEY].count(stub) == 1
    sources[KEY] = sources[KEY].replace(stub, "")
    return chat_sources(sources, (
        "public static void scheduleForChat (", "private static boolean mayHaveAllUnreadHidden (",
        "public static int getKnownHiddenUnreadCount (",
    ), "  private static final long CHAT_STATE_DEBOUNCE_MS=150;\n")


class ShadowBlockSyncTest(unittest.TestCase):
    def test_local_success_and_profile_updates_without_private_chat(self):
        run_case(r"""
    Tdlib t=ready(); int[] callbacks={0}; long before=hiddenUsersRevision(t);
    t.blockSender(new TdApi.MessageSenderUser(55),new TdApi.BlockListMain(),r->callbacks[0]++);
    check(!isMainBlocked(t,55),"pending request cannot optimistically hide a sender");
    t.localClient.answer(new TdApi.Ok());t.ui().flush();
    check(isMainBlocked(t,55)&&t.cachedBlocked.isEmpty()&&callbacks[0]==1,"successful block hides without a private Chat or chat update");
    check(hiddenUsersRevision(t)>before,"successful block refreshes visible messages");
    t.blockSender(new TdApi.MessageSenderUser(56),new TdApi.BlockListMain(),r->callbacks[0]++);
    t.localClient.answer(new TdApi.Error(400,"denied"));
    check(!isMainBlocked(t,56)&&callbacks[0]==2,"failed block preserves filtering and caller error callback");
    t.blockSender(new TdApi.MessageSenderUser(55),null,r->{});t.localClient.answer(new TdApi.Ok());
    check(!isMainBlocked(t,55),"unblock immediately removes server membership");
    MoexConfig.instance().set(t.id(),42);
    t.blockSender(new TdApi.MessageSenderUser(42),null,r->{});t.localClient.answer(new TdApi.Ok());
    check(!isMainBlocked(t,42)&&MoexMessageFilter.isShadowBannedUser(t,42),"server unblock preserves separate manual ban");
    UserCache cache=new UserCache(t);TdApi.UpdateUserFullInfo update=new TdApi.UpdateUserFullInfo();
    update.userId=77;update.userFullInfo.blockList=new TdApi.BlockListMain();cache.onUpdateUserFull(update);
    check(isMainBlocked(t,77),"profile-only block event reaches filter with no Chat");
    long revision=hiddenUsersRevision(t);cache.onUpdateUserFull(update);
    check(hiddenUsersRevision(t)==revision,"duplicate event does not reload history");
    update.userFullInfo.blockList=new TdApi.BlockListStories();cache.onUpdateUserFull(update);
    check(!isMainBlocked(t,77),"stories-only block is not a main blacklist ban");
    t.blockSender(new TdApi.MessageSenderUser(88),new TdApi.BlockListMain(),r->{});
    invalidate(t);t.localClient.answer(new TdApi.Ok());
    check(!isMainBlocked(t,88),"old authorization callback cannot contaminate a new snapshot");
""", sources=event_sources())

    def test_old_event_paths_reproduce_missing_sync(self):
        run_case(r"""
    Tdlib t=ready();t.blockSender(new TdApi.MessageSenderUser(55),new TdApi.BlockListMain(),r->{});
    t.localClient.answer(new TdApi.Ok());
    check(!isMainBlocked(t,55),"old local success path leaves ready snapshot stale");
    UserCache cache=new UserCache(t);TdApi.UpdateUserFullInfo u=new TdApi.UpdateUserFullInfo();
    u.userId=77;u.userFullInfo.blockList=new TdApi.BlockListMain();cache.onUpdateUserFull(u);
    check(!isMainBlocked(t,77),"old profile-only path also leaves snapshot stale");
""", sources=event_sources(True, True))

    def test_short_pages_continue_to_reported_total(self):
        run_case(r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();
    t.answerPage(5,42,43);t.ui().advance(250);
    check(!areHiddenUsersReady(t)&&t.pending.peek().f.offset==2,"short page is not end of the reported list");
    t.answerPage(5,44);t.ui().advance(250);
    check(t.pending.peek().f.offset==3,"offset follows returned entries, not requested page size");
    t.answerPage(5,45,46);t.ui().flush();
    check(areHiddenUsersReady(t)&&isMainBlocked(t,46)&&t.sends==3,"entire list is atomic and terminal total avoids extra request");
    Tdlib empty=empty();ensureHiddenUsers(empty,membership);empty.ui().flush();empty.answerPage(0);empty.ui().flush();
    check(areHiddenUsersReady(empty)&&empty.sends==1,"empty list completes without a loop");
""")

    def test_long_lists_load_completely(self):
        scenario = r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();int before=membershipSuccesses,total=5000;
    for(int offset=0;offset<total;offset+=100){
      check(t.pending.size()==1&&t.pending.peek().f.offset==offset,"page at "+offset);
      long[] page=new long[100];for(int i=0;i<100;i++)page[i]=10000+offset+i;
      t.answerPage(total,page);t.ui().advance(250);
    }
    check(areHiddenUsersReady(t)&&membershipSuccesses==before+1&&t.sends==50,"more pages than the ordinary limit");
    check(isMainBlocked(t,10000)&&isMainBlocked(t,14999)&&!isMainBlocked(t,15000),"with everybody in it");
    ensureHiddenUsers(t,membership);t.ui().advance(60000);check(t.sends==50,"the next chat asks for nothing");

    for(int reported:new int[]{0,10000}){ // a server that never comes to an end
      Tdlib u=empty();ensureHiddenUsers(u,membership);u.ui().flush();int no=membershipFailures;
      while(!u.pending.isEmpty()){u.answerPage(reported,10000+u.sends);u.ui().advance(250);}
      check(!areHiddenUsersReady(u)&&membershipFailures==no+1&&u.sends==(reported==0?40:202),"gives up, requests "+u.sends);
    }
"""
        run_case(scenario)
        sources=lifecycle_sources()
        bound="Math.max(MAX_BLOCKED_USERS_PAGES,\n              2 * (messageSenders.totalCount / PAGE_SIZE + 1))"
        self.assertEqual(sources[KEY].count(bound),1)
        sources[KEY]=sources[KEY].replace(bound,"MAX_BLOCKED_USERS_PAGES")
        with self.assertRaises(subprocess.CalledProcessError):
            run_case(scenario,sources=sources)

    def test_hidden_set_is_built_only_after_a_change(self):
        run_case(r"""
    Tdlib t=ready();MoexConfig.instance().set(t.id(),77);t.ui().flush();
    Set<Long> hidden=accountState(t).hiddenUserIds;check(hidden.equals(new HashSet<>(Arrays.asList(42L,77L))),"both lists");
    for(int i=0;i<20;i++){onBlockListChanged(t,42,true);onBlockListChanged(t,1000+i,false);}
    check(accountState(t).hiddenUserIds==hidden,"profiles that say what is known");
    refreshHiddenUsers(t,true);t.ui().flush();t.answer(42);t.ui().flush();
    check(accountState(t).hiddenUserIds==hidden,"a refresh with the same list");
    onBlockListChanged(t,43,true);
    check(hidden.size()==2&&accountState(t).hiddenUserIds.equals(new HashSet<>(Arrays.asList(42L,43L,77L))),"a change makes a new set, a running scan keeps its own");
    onBlockListChanged(t,42,false);MoexConfig.instance().set(t.id());t.ui().flush();
    check(accountState(t).hiddenUserIds.equals(new HashSet<>(Arrays.asList(43L))),"removed from either list");
    refreshHiddenUsers(t,true);t.ui().flush();t.answer(44);t.ui().flush();
    check(accountState(t).hiddenUserIds.equals(new HashSet<>(Arrays.asList(44L))),"a refresh with another list");
    invalidate(t);check(accountState(t).hiddenUserIds.isEmpty(),"nobody after logging out");
""")

    def test_old_short_page_rule_reproduces_truncation(self):
        sources=lifecycle_sources()
        sources[KEY]=sources[KEY].replace("receivedCount > 0 && messageSenders.totalCount > 0 && nextOffset >= messageSenders.totalCount", "receivedCount > 0 && receivedCount < PAGE_SIZE")
        run_case(r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();t.answerPage(5,42,43);t.ui().flush();
    check(areHiddenUsersReady(t)&&!isMainBlocked(t,46)&&t.sends==1,"old short-page rule publishes an incomplete blacklist");
""",sources=sources)

    def test_refresh_throttle_live_overrides_and_manual_independence(self):
        run_case(r"""
    Tdlib t=ready();MoexConfig.instance().set(t.id(),77);t.ui().flush();int sends=t.sends;
    refreshHiddenUsers(t,false);t.ui().flush();check(t.sends==sends,"recent initial snapshot suppresses automatic refresh");
    t.ui().advance(HIDDEN_USERS_REFRESH_INTERVAL_MS-1);refreshHiddenUsers(t,false);t.ui().flush();check(t.sends==sends,"no refresh before the interval ends");
    t.ui().advance(1);refreshHiddenUsers(t,false);refreshHiddenUsers(t,false);t.ui().flush();
    check(t.sends==sends+1&&areHiddenUsersReady(t)&&isMainBlocked(t,42),"refresh coalesces and retains known filter while loading");
    onBlockListChanged(t,42,false);onBlockListChanged(t,88,true);
    t.answer(42,55);t.ui().flush();
    check(!isMainBlocked(t,42)&&isMainBlocked(t,55)&&isMainBlocked(t,88),"events received during refresh override older response");
    check(MoexMessageFilter.isShadowBannedUser(t,77),"server refresh does not overwrite manual list");
    long revision=hiddenUsersRevision(t);refreshHiddenUsers(t,true);t.ui().flush();t.answer(55,88);t.ui().flush();
    check(hiddenUsersRevision(t)==revision,"identical refresh does not churn visible history");
    refreshHiddenUsers(t,true);t.ui().flush();t.answer(66);t.ui().flush();
    check(!isMainBlocked(t,55)&&!isMainBlocked(t,88)&&isMainBlocked(t,66),"full refresh reconciles both external block and unblock");
    check(hiddenUsersRevision(t)>revision,"changed snapshot invalidates rendered and unread results");
""")

    def test_incomplete_refresh_and_errors_keep_valid_cache(self):
        run_case(r"""
    Tdlib t=ready();ask(t,-200);success(t);int sends=t.sends;
    refreshHiddenUsers(t,true);t.ui().flush();t.fail(400);t.ui().flush();
    check(areHiddenUsersReady(t)&&isMainBlocked(t,42),"failed refresh preserves known membership");
    ask(t,-200);check(t.sends==sends+1,"failed refresh preserves valid unread result");
    refreshHiddenUsers(t,true);t.ui().advance(15000);t.answerPage(3);t.ui().flush();
    check(areHiddenUsersReady(t)&&isMainBlocked(t,42),"empty page before reported total cannot erase known blacklist");
    t.ui().advance(15000);check(t.pending.size()==1,"incomplete page has one bounded retry");
    t.answerPage(3);t.ui().flush();t.ui().advance(120000);
    check(t.pending.isEmpty()&&isMainBlocked(t,42)&&!accountState(t).hiddenUsersRefreshPending,"repeated incomplete responses stop without clearing cache");
""")

    def test_refresh_shares_native_gate_with_scans_and_timeouts(self):
        run_case(r"""
    Tdlib t=ready();ask(t,-100);check(t.scans.size()==1,"scan owns transport before refresh");
    refreshHiddenUsers(t,true);t.ui().flush();check(t.pending.isEmpty(),"refresh waits for active scan");
    success(t);t.ui().advance(500);check(t.pending.size()==1,"scan completion starts queued refresh");
    t.answerPage(3,42);t.ui().flush();ask(t,-101);t.ui().advance(250);
    check(t.scans.isEmpty()&&t.pending.peek().f.offset==1,"between pages, scan cannot steal refresh transport");
    t.answerPage(3,43,44);t.ui().flush();
    check(isMainBlocked(t,44)&&!accountState(t).hiddenUsersLoading,"refresh completes without a stuck loading flag");
    refreshHiddenUsers(t,true);t.ui().flush();int sends=t.sends;
    t.ui().advance(30000);check(areHiddenUsersReady(t)&&isMainBlocked(t,44)&&accountState(t).apiAttemptTimedOut,"timeout preserves valid cache and native permit");
    for(int i=0;i<20;i++){refreshHiddenUsers(t,true);t.ui().advance(1000);}
    check(t.sends==sends&&t.pending.size()==1,"repeated focus does not overlap timed-out request");
    t.answer(9999);t.ui().flush();
    check(t.pending.size()==1&&!isMainBlocked(t,9999),"real late callback unlocks exactly one fresh reconciliation");
    t.answer(42);t.ui().flush();check(isMainBlocked(t,42)&&!isMainBlocked(t,44),"fresh refresh recovers after timeout");
""")

    SERVER = r"""
  static final long ME=500, DAY=24*60*60000L;
  static long[] ids(long first,int count){long[] ids=new long[count];for(int i=0;i<count;i++)ids[i]=first+i;return ids;}
  /** The server's list, the one blocked last first, with every tenth entry a channel. */
  static List<Long> list(int count){List<Long> list=new ArrayList<>();for(long id:ids(10000,count))list.add(id%10==5?-id:id);return list;}
  /** Runs once, while the last page of a list is on its way. */
  static Runnable atLastPage;
  /** Answers with pages of that list for as long as they are asked for. Returns how many it took. */
  static int serve(Tdlib t,List<Long> list){
    int pages=0;t.ui().flush();
    while(!t.pending.isEmpty()){
      int from=t.pending.peek().f.offset;long[] page=new long[Math.min(100,list.size()-from)];
      if(from+100>=list.size()&&atLastPage!=null){Runnable now=atLastPage;atLastPage=null;now.run();}
      for(int i=0;i<page.length;i++)page[i]=list.get(from+i);
      t.answerPage(list.size(),page);pages++;t.ui().advance(250);
    }
    return pages;
  }
  static int refresh(Tdlib t,List<Long> list){t.ui().advance(LONG_HIDDEN_USERS_REFRESH_INTERVAL_MS);refreshHiddenUsers(t,false);return serve(t,list);}
  static int force(Tdlib t,List<Long> list){refreshHiddenUsers(t,true);return serve(t,list);}
  static Tdlib start(int account){Tdlib t=new Tdlib(account);t.myUserId=ME;ensureHiddenUsers(t,membership);t.ui().flush();return t;}
  static void same(Tdlib t,List<Long> list){
    Set<Long> users=new HashSet<>();for(long id:list)if(id>0)users.add(id);
    check(accountState(t).mainUserIds.equals(users),"the users of the server's list");
    check(accountState(t).hiddenUserIds.equals(users),"and they are hidden");
  }
  __HARNESS__
"""

    def run_server(self, scenario, change=None, sources=lifecycle_sources):
        sources = sources()
        if change:
            self.assertEqual(sources[KEY].count(change[0]), 1, change[0])
            sources[KEY] = sources[KEY].replace(*change)
        sources[KEY] = sources[KEY].replace("__HARNESS__", self.SERVER)
        run_case(scenario, sources=sources)

    def fails(self, scenario, *changes, sources=lifecycle_sources):
        for change in changes:
            with self.subTest(change[0]), self.assertRaises(subprocess.CalledProcessError) as caught:
                self.run_server(scenario, change, sources)
            self.assertEqual(caught.exception.cmd[0], "java")

    LONG_LIST = r"""
    List<Long> list=list(350);Tdlib t=start(1);
    check(serve(t,list)==4,"the first time all pages");same(t,list);
    long revision=hiddenUsersRevision(t);Set<Long> hidden=accountState(t).hiddenUserIds;
    for(int i=0;i<3;i++)check(refresh(t,list)==1,"one request while nothing changes");
    check(hiddenUsersRevision(t)==revision&&accountState(t).hiddenUserIds==hidden,"and nobody is told of a change");
    list.add(0,7L);check(refresh(t,list)==4&&isMainBlocked(t,7),"one blocked elsewhere");same(t,list);
    list.remove(340);check(refresh(t,list)==4,"one unblocked elsewhere, far down the list");same(t,list);
    list.remove(300);list.add(0,8L);check(refresh(t,list)==4&&isMainBlocked(t,8),"both, so that the number stays");same(t,list);
    list.set(list.indexOf(-10005L),-9L);check(refresh(t,list)==4,"another channel on the first page");same(t,list);
    check(refresh(t,list)==1,"known again");
    list.remove(200);list.add(200,9L);check(refresh(t,list)==1&&!isMainBlocked(t,9),"in an order no block leads to, a pair isn't seen");
    accountState(t).mainListHead[0]-=DAY-60000;check(refresh(t,list)==1,"nor before a day is over");
    accountState(t).mainListHead[0]-=60000;check(refresh(t,list)==4&&isMainBlocked(t,9),"but then");same(t,list);
    check(refresh(t,list)==1,"for the next day");
    accountState(t).mainListHead[0]+=60*60000;check(refresh(t,list)==4,"a clock that was set back can't tell the age");
"""

    def test_long_list_is_loaded_again_only_after_a_change_or_a_day(self):
        self.run_server(self.LONG_LIST)
        self.fails(self.LONG_LIST,
                   ("if (known[i] != head[i]) return null;", "if (i == 1 && known[i] != head[i]) return null;"),
                   ("if (ageMillis < 0 || ageMillis >= FULL_HIDDEN_USERS_LOAD_INTERVAL_MS) return null;", ""))

    FORCED = r"""
    List<Long> list=list(350);Tdlib t=start(1);serve(t,list);
    check(force(t,list)==4,"the list of blocked users asks for everything");
    check(refresh(t,list)==1,"later refreshes don't");
    t.ui().advance(LONG_HIDDEN_USERS_REFRESH_INTERVAL_MS);refreshHiddenUsers(t,false);t.ui().flush();
    refreshHiddenUsers(t,true);check(serve(t,list)==4,"also if a refresh is on its way already");
    t.ui().advance(LONG_HIDDEN_USERS_REFRESH_INTERVAL_MS);ask(t,-100);check(t.scans.size()==1,"a running scan");
    refreshHiddenUsers(t,false);refreshHiddenUsers(t,true);t.ui().flush();check(t.pending.isEmpty(),"lets both wait");
    success(t);check(serve(t,list)==4,"and then everything is loaded");
    refreshHiddenUsers(t,true);t.ui().flush();
    long[] page=new long[100];for(int i=0;i<100;i++)page[i]=list.get(i);
    t.answerPage(350,page);t.ui().advance(250);check(t.pending.peek().f.offset==100,"the second page");t.fail(400);t.ui().flush();
    check(refresh(t,list)==4,"a forced load that failed is made up for");
    check(refresh(t,list)==1,"once");
"""

    def test_forced_load_is_never_cut_short(self):
        self.run_server(self.FORCED)
        self.fails(self.FORCED,
                   ("      if (force) state.hiddenUsersFullLoadRequired = true;", "     "))

    def test_forced_while_the_first_page_is_compared(self):
        # Between the comparison and the completion: here from the thread that asks for the blocked users' screen.
        scenario = r"""
    List<Long> list=list(350);Tdlib t=start(1);serve(t,list);
    meanwhile=()->refreshHiddenUsers(t,true);
    check(refresh(t,list)==5&&!accountState(t).hiddenUsersFullLoadRequired,"the first page once, then all of them");same(t,list);
    meanwhile=()->onBlockListChanged(t,10000,false);
    check(refresh(t,list)==1&&!isMainBlocked(t,10000)&&accountState(t).mainListHead==null,"a change at that moment stays");
"""
        sources = lifecycle_sources()
        old = "        if (knownUserIds != null) {\n"
        self.assertEqual(sources[KEY].count(old), 1)
        sources[KEY] = sources[KEY].replace(old, old + "          Runnable now=meanwhile;meanwhile=null;if(now!=null)now.run();\n")
        sources[KEY] = sources[KEY].replace("__HARNESS__", "static Runnable meanwhile;\n" + self.SERVER)
        run_case(scenario, sources=sources)

    CHANGES = r"""
    List<Long> list=list(350);Tdlib t=start(1);serve(t,list);
    onBlockListChanged(t,10000,true);check(refresh(t,list)==1,"what is known already is no change");
    onBlockListChanged(t,10000,false);
    check(refresh(t,list)==4&&isMainBlocked(t,10000),"after a change here the server's list counts, not the first page");
    // A change that arrives while the first page is on its way is newer than that page.
    t.ui().advance(LONG_HIDDEN_USERS_REFRESH_INTERVAL_MS);refreshHiddenUsers(t,false);t.ui().flush();
    onBlockListChanged(t,10001,false);serve(t,list);check(!isMainBlocked(t,10001),"an unblock during the request stays");
    list.remove(Long.valueOf(10001));check(refresh(t,list)==4,"such a list isn't compared later");same(t,list);
    check(refresh(t,list)==1,"the next one is");
    // The list changes between two pages.
    list.add(0,7L);t.ui().advance(LONG_HIDDEN_USERS_REFRESH_INTERVAL_MS);refreshHiddenUsers(t,false);t.ui().flush();
    long[] page=new long[100];for(int i=0;i<100;i++)page[i]=list.get(i);t.answerPage(350,page);
    list.add(0,8L);t.ui().advance(250);serve(t,list);
    check(accountState(t).mainListHead==null&&refresh(t,list)==4,"pages of two lists are no list to compare with");same(t,list);
    invalidate(t);check(accountState(t).mainListHead==null&&accountState(t).mainUserIds.isEmpty(),"nothing in memory after logging out");
"""

    def test_first_page_stands_for_the_known_list_only(self):
        self.run_server(self.CHANGES)
        self.fails(self.CHANGES,
                   ("          state.mainListHead = null;\n          rebuildHiddenUsers(state);", "          rebuildHiddenUsers(state);"),
                   ("head != null && head[1] == messageSenders.totalCount ? head : null;", "head;"))

    PROFILES = r"""
    List<Long> list=list(350);Tdlib t=start(1);
    // Opening a private chat starts a refresh, and the profile it asks for arrives before the last page.
    atLastPage=()->{onBlockListChanged(t,900000,false);onBlockListChanged(t,10001,true);};
    check(serve(t,list)==4,"the first time all pages");same(t,list);
    check(refresh(t,list)==1,"profiles that say what the list says too don't stand in the way");
    atLastPage=()->onBlockListChanged(t,900001,false);
    check(force(t,list)==4&&refresh(t,list)==1,"nor do they later");
    atLastPage=()->onBlockListChanged(t,10001,false);
    check(force(t,list)==4&&!isMainBlocked(t,10001),"an unblock is newer than the pages");
    check(refresh(t,list)==4&&isMainBlocked(t,10001),"and what they said isn't compared later");same(t,list);
    atLastPage=()->onBlockListChanged(t,7,true);
    check(force(t,list)==4&&isMainBlocked(t,7)&&refresh(t,list)==4,"nor after a block");same(t,list);
    check(refresh(t,list)==1,"until all is loaded again");
"""

    def test_profiles_during_a_load_keep_the_first_page_unless_they_change_the_list(self):
        self.run_server(self.PROFILES)
        self.fails(self.PROFILES,
                   ("mainListHead = !overridden &&", "mainListHead = accountState.blockOverrides.isEmpty() &&"),
                   ("mainListHead = !overridden &&", "mainListHead ="))

    def test_short_lists_and_lists_of_few_users_are_always_loaded(self):
        self.run_server(r"""
    List<Long> list=list(80);Tdlib t=start(1);serve(t,list);
    check(accountState(t).mainListHead==null&&refresh(t,list)==1,"one page is the whole list");
    List<Long> channels=new ArrayList<>();for(int i=1;i<=150;i++)channels.add(i>110?i:(long)-i);
    Tdlib u=start(2);serve(u,channels);check(accountState(u).mainUserIds.size()==40&&refresh(u,channels)==2,"scans ask for so few users by name: TDLib gets them all");
    channels.add(0,151L);serve(u,channels);check(refresh(u,channels)==2&&refresh(u,channels)==1,"one more is enough");
""")

    RESTART = r"""
    MoexConfig config=MoexConfig.instance();List<Long> list=list(350);serve(start(1),list);
    Tdlib t=start(1);check(isMainBlocked(t,10000)&&serve(t,list)==1,"the next start needs one request");same(t,list);
    check(refresh(t,list)==1,"and so do its refreshes");
    list.add(0,7L);t=start(1);check(serve(t,list)==4,"blocked elsewhere while the app was closed");same(t,list);
    onBlockListChanged(t,7,false);list.remove(0);
    check(config.heads.isEmpty(),"no first page is saved with a list it doesn't belong to");
    t=start(1);check(serve(t,list)==4,"after a change here");same(t,list);
    config.heads.get("1/500")[0]-=DAY;check(serve(start(1),list)==4,"a day after the last complete load");
    Tdlib closed=start(1);serve(closed,list);closed.auth=new TdApi.AuthorizationStateClosed();invalidate(closed);
    check(serve(start(1),list)==1,"closing the client keeps what is saved");
    t=new Tdlib(1);t.myUserId=ME;onBlockListChanged(t,10000,false);ensureHiddenUsers(t,membership);
    check(!isMainBlocked(t,10000)&&accountState(t).mainListHead==null&&config.heads.size()==1,"changed before the saved list was read");
    check(serve(t,list)==4,"so it isn't known");same(t,list);
    Tdlib other=new Tdlib(1);other.myUserId=ME+1;ensureHiddenUsers(other,membership);
    check(serve(other,list)==4,"another login starts from nothing");
"""

    def test_next_start_asks_for_the_first_page_only(self):
        self.run_server(self.RESTART)
        self.fails(self.RESTART, ("        if (changed) state.mainListHead = null;", ""))

    WOKEN = r"""
    List<Long> list=list(350);serve(start(1),list);
    Tdlib t=new Tdlib(1);t.myUserId=ME;ask(t,-100);
    check(areHiddenUsersReady(t)&&isMainBlocked(t,10000),"a message in the background is counted with the saved list");
    check(serve(t,list)==1&&t.scans.size()==1,"one request instead of the whole list, then the scan starts");
    success(t);check(accountState(t).chatRequests.get(-100L).valid&&t.sends==2,"no other request");
    t.ui().advance(HIDDEN_USERS_REFRESH_INTERVAL_MS);refreshHiddenUsers(t,false);t.ui().flush();
    check(t.pending.isEmpty(),"opening the app soon after doesn't ask again");
    ensureHiddenUsers(t,membership);t.ui().flush();check(t.pending.isEmpty(),"nor does its chat list");
    Tdlib nothing=empty();nothing.myUserId=ME;ask(nothing,-100);
    check(!areHiddenUsersReady(nothing)&&serve(nothing,list)==4,"without a saved list everything is loaded as before");
"""

    def test_background_start_uses_the_saved_list(self):
        self.run_server(self.WOKEN)
        self.fails(self.WOKEN, ("    restoreHiddenUsers(tdlib, accountState); // a push", "    // a push"))

    WOKEN_AFTER_CHANGE = r"""
    List<Long> list=list(350);serve(start(1),list);list.add(0,7L); // blocked elsewhere since
    // A push starts the app: no chat list and no open chat, so nobody hears of the change and asks again.
    Tdlib t=new Tdlib(1);t.myUserId=ME;t.currentChat=new TdApi.Chat();t.currentChat.lastMessage.userId=10000;
    MoexConfig.instance().set(1,10000); // or nobody is known to be hidden before the saved list is read
    scheduleForChat(t,-100);t.ui().advance(150);MoexConfig.instance().manual.clear();
    check(areHiddenUsersReady(t)&&accountState(t).chatRequests.get(-100L).highPriority&&t.scans.isEmpty(),"the check waits for the list");
    check(serve(t,list)==4&&isMainBlocked(t,7),"which is another one");
    check(t.scans.size()==1,"the check is made up for");
    TdApi.Message a=new TdApi.Message(10000),b=new TdApi.Message(7);a.id=12;b.id=11;
    t.answerScan(new TdApi.Messages(a,b),null);t.flushLocalReads();
    check(t.localReadCommits==1,"and the chat is read here, going by the new list");
    t.currentChat.unreadCount=0;t.ui().advance(60000);check(t.scanSends==1&&t.sends==5,"once");

    // The same for what has not come that far when the list arrives.
    list.add(0,8L);Tdlib soon=start(1);soon.currentChat=t.currentChat;soon.currentChat.unreadCount=2;
    atLastPage=()->scheduleForChat(soon,-100);
    check(serve(soon,list)==4&&soon.scans.size()==1,"an update right before");
    list.add(0,9L);Tdlib late=start(1);late.currentChat=t.currentChat;late.currentChat.unreadCount=1;
    atLastPage=()->{scheduleForChat(late,-100);late.ui().flush();check(late.localReads.size()==1,"known without a scan");};
    check(serve(late,list)==4,"while the chat is being read here");late.flushLocalReads();
    check(late.localReadSubmissions==2&&late.localReadCommits==1,"that is stopped, and done again");

    list.remove(Long.valueOf(10000));Tdlib visible=start(1);visible.currentChat=t.currentChat;visible.currentChat.unreadCount=2;
    scheduleForChat(visible,-100);visible.ui().advance(150);check(accountState(visible).chatRequests.size()==1,"waits");
    check(serve(visible,list)==4,"unblocked elsewhere");visible.ui().advance(60000);
    check(visible.scanSends==0&&visible.localReadSubmissions==0,"the newest message is visible now: stays unread, needs no scan");
"""

    def test_background_check_outlives_a_list_changed_elsewhere(self):
        self.run_server(self.WOKEN_AFTER_CHANGE, sources=background_sources)
        self.fails(self.WOKEN_AFTER_CHANGE,
                   ("    for (long chatId : lostChecks) scheduleForChat(tdlib, chatId);\n", ""),
                   ("new HashSet<>(state.scheduledChecks.keySet());", "new HashSet<>();"),
                   ("    chatIds.addAll(state.localReadRequests.keySet());\n", ""),
                   sources=background_sources)


if __name__ == "__main__":
    unittest.main()

"""Production Shadow lifecycle with deterministic time/network doubles.

All scheduler, membership, scan, timeout, completion and invalidation methods are
extracted unchanged from the production source. Only the Android clock/UI queue,
TDLib transport and configuration are doubles. This tests outstanding Java API
callbacks, not native MTProto query coalescing or Android/Telegram E2E behavior.
"""
import re
import subprocess
import unittest

from test_chat_navigation import block
from test_preview_filter import run_java
from test_shadow_membership import membership_sources, SHADOW

KEY = "moe/kirao/mgx/MoexShadowUnreadManager.java"
LEDGER_KEY = "moe/kirao/mgx/MoexHiddenUnreadLedger.java"


def lifecycle_sources():
    sources = membership_sources()
    source = SHADOW.read_text()
    methods = (
        "private enum ScanOutcome", "private interface ScanCallback",
        "private static void request (@NonNull Tdlib",
        "private static void enqueueScanRequest (", "private static void scheduleScanPump (",
        "private static void runScanPump (", "private static int countOnlyUnreadLocked (",
        "private static boolean isScanTooLongLocked (", "private static long historyPageEstimate (",
        "private static void executeRequest (",
        "private static void searchNextUser (", "private static void searchUserPage (",
        "private static void loadHistoryPage (", "private static long beginScanAttempt (",
        "private static boolean deferScanForCooldown (", "private static boolean finishScanAttempt (",
        "private static void onScanAttemptTimeout (", "private static void completeRequest (",
        "private static boolean isCurrent (AccountState accountState, ChatRequest",
        "private static boolean isCurrentLocked (", "private static boolean isScanCurrentLocked (", "private static void deliver (",
        "public static void onNewMessage (", "public static void onMessagesDeleted (",
    )
    manager = sources[KEY].replace(
        "private static void scheduleScanPump(Tdlib t,AccountState s) {}", ""
    ).replace(
        "private static void enqueueScanRequest(Tdlib t,AccountState s,ChatRequest r) {}", ""
    ).replace(
        "private static void deliver(Tdlib t,Callback c,boolean success,int n) {t.ui().post(()->c.onResult(success,n));}", ""
    )
    constants = []
    for name in ("SCAN_REQUEST_GAP_MS", "SCAN_INCOMPLETE_RETRY_DELAY_MS",
                 "SCAN_TOO_LONG_MAX_BACKOFF_MS"):
        constants.append(re.search(r"private static final (?:int|long) " + name + r"\s*=\s*[^;]+;", source).group())
    manager = manager.replace("__HARNESS__", "\n".join(constants) + "\n" +
                              "\n".join(block(SHADOW, name) for name in methods) + "\n__HARNESS__")
    sources[KEY] = manager
    api = "org/drinkless/tdlib/TdApi.java"
    sources[api] = sources[api].replace("public class TdApi {", r"""
public class TdApi {
  public static class Messages {public Message[] messages;public long nextFrom;public Messages(Message... m){messages=m;}}
  public static class FoundChatMessages {public Message[] messages;public long nextFromMessageId;public FoundChatMessages(Message... m){messages=m;}}
  public static class GetChatHistory {public long chat,from;public GetChatHistory(long c,long f,int o,int l,boolean local){chat=c;from=f;}}
  public static class SearchChatMessages {public long chat,from;public SearchChatMessages(long c,java.lang.Object topic,String q,MessageSenderUser s,long f,int o,int l,java.lang.Object filter){chat=c;from=f;}}
""").replace('public java.lang.Object content="ordinary";', 'public java.lang.Object content="ordinary"; public boolean isOutgoing; public Object sendingState,schedulingState;')
    tdlib = "org/thunderdog/challegram/telegram/Tdlib.java"
    sources[tdlib] = sources[tdlib].replace("public class Tdlib {", r"""
public class Tdlib {
  public interface HistoryHandler {void result(TdApi.Messages m,TdApi.Error e);}
  public interface SearchHandler {void result(TdApi.FoundChatMessages m,TdApi.Error e);}
  public static class Scan {
    public final java.lang.Object query;public final HistoryHandler handler;
    Scan(java.lang.Object q,HistoryHandler h){query=q;handler=h;}
    public void answer(TdApi.Messages m,TdApi.Error e){handler.result(m,e);}
  }
  public final ArrayList<Scan> scans=new ArrayList<>();
  public final List<Long> sendTimes=new ArrayList<>();
  public int scanSends,peakScans;
  public void send(TdApi.GetChatHistory q,HistoryHandler h){
    sends++;scanSends++;sendTimes.add(SystemClock.now);scans.add(new Scan(q,h));peakScans=Math.max(peakScans,scans.size());
  }
  public void send(TdApi.SearchChatMessages q,SearchHandler h){
    sends++;scanSends++;sendTimes.add(SystemClock.now);
    scans.add(new Scan(q,(m,e)->{
      TdApi.FoundChatMessages found=m==null?null:new TdApi.FoundChatMessages(m.messages);
      if(found!=null)found.nextFromMessageId=m.nextFrom;
      h.result(found,e);
    }));
    peakScans=Math.max(peakScans,scans.size());
  }
  public Scan takeScan(){return scans.remove(0);}
  public void answerScan(TdApi.Messages m,TdApi.Error e){takeScan().answer(m,e);dispatcher.flush();}
""").replace("public void advance(long d){SystemClock.now+=d;flush();}", r"""
    public void advance(long d){
      long end=SystemClock.now+d;int count=0;
      while(!tasks.isEmpty()&&tasks.peek().time<=end){
        if(++count>100000)throw new AssertionError("timer loop");
        SystemClock.now=Math.max(SystemClock.now,tasks.peek().time);flush();
      }
      SystemClock.now=end;flush();
    }
""")
    return sources


COMMON = r"""
  static int checks,successes,failures,membershipSuccesses,membershipFailures;
  static int nextAccount=1000;
  static final Callback callback=(ok,n)->{if(ok)successes++;else failures++;};
  static final HiddenUsersCallback membership=ok->{if(ok)membershipSuccesses++;else membershipFailures++;};
  static void check(boolean value,String reason){checks++;if(!value)throw new AssertionError(reason);}
  static Tdlib empty(){return new Tdlib(nextAccount++);}
  static Tdlib ready(){Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();t.answer(42);t.ui().flush();return t;}
  static void request(Tdlib t,long chat,int unread,long read,long top,Callback c,boolean urgent){request(t,chat,unread,read,top,null,c,urgent);}
  static void ask(Tdlib t,long chat,int unread,long top){request(t,chat,unread,90,top,callback,false);t.ui().flush();}
  static void ask(Tdlib t,long chat){ask(t,chat,1,100);}
  static TdApi.Messages one(){TdApi.Message m=new TdApi.Message(42);m.id=100;return new TdApi.Messages(m);}
  static void success(Tdlib t){t.answerScan(one(),null);t.ui().advance(500);}
  static void error(Tdlib t,int code){t.answerScan(null,new TdApi.Error(code,"temporary failure"));}
  static void mainChecks(){__SCENARIO__}
  public static void main(String[] args){mainChecks();System.out.println("Shadow timeout lifecycle: "+checks+" production checks passed");}
"""


class ShadowTimeoutLifecycleTest(unittest.TestCase):
    def changed(self, source, old, new):
        self.assertEqual(source.count(old), 1, old)
        return source.replace(old, new)

    def run_scenario(self, scenario, mutate=None, ledger_change=None):
        sources = lifecycle_sources()
        if ledger_change:
            sources[LEDGER_KEY] = self.changed(sources[LEDGER_KEY], *ledger_change)
        if mutate:
            sources[KEY] = mutate(sources[KEY])
        sources[KEY] = sources[KEY].replace("__HARNESS__", COMMON.replace("__SCENARIO__", scenario))
        run_java(sources, "moe.kirao.mgx.MoexShadowUnreadManager")

    def test_history_and_search_stay_bounded_with_ten_minutes_of_demand(self):
        self.run_scenario(r"""
    for(int unread:new int[]{1,200}){
      Tdlib t=ready();ask(t,-100,unread,100);int before=failures;
      for(int i=0;i<600;i++){t.ui().advance(1000);ask(t,-100,unread,100);}
      check(t.scanSends==1&&t.scans.size()==1,"unresolved API must retain its permit for ten minutes");
      check(failures>before,"timeout still releases user waiters");
      check(t.peakScans==1,"no overlap of retries, including real search path");
      check(failures-before==601,"every old and renewed demand receives a terminal unknown result");
      check(accountState(t).chatRequests.get(-100L).callbacks.isEmpty(),"draining does not accumulate waiter callbacks");
    }
""")

    def test_single_retry_waits_for_real_completion_and_ignores_late_payload(self):
        self.run_scenario(r"""
    for(boolean fail:new boolean[]{false,true}){
      Tdlib t=ready();ask(t,-101);int before=successes;
      t.ui().advance(45000);check(t.scanSends==1,"45s retry cannot overtake old API");
      if(fail)error(t,500);else t.answerScan(one(),null);
      t.ui().advance(15000);
      check(t.scanSends==2&&t.scans.size()==1,"real completion wakes exactly one retry");
      check(successes==before,"late old payload cannot publish stale count");
      ChatRequest active=accountState(t).chatRequests.get(-101L);
      success(t);check(active.valid&&t.scans.isEmpty(),"fresh retry success becomes valid");
      t.ui().advance(600000);check(t.scanSends==2,"settled request stays settled");
    }
""")

    def test_thirty_second_deadline_finishes_waiters_exactly_once(self):
        self.run_scenario(r"""
    for(int unread:new int[]{1,200}){
      Tdlib t=ready();int before=failures,ok=successes;ask(t,-102,unread,100);
      t.ui().advance(29999);check(failures==before,"waiter remains pending before deadline");
      t.ui().advance(1);check(failures==before+1&&successes==ok,"30s deadline fails current waiter once");
      t.ui().advance(600000);check(failures==before+1&&t.scanSends==1,"unresolved transport cannot keep notifying old waiter");
      t.answerScan(one(),null);t.ui().advance(15000);
      check(failures==before+1&&successes==ok,"late success only drains transport, not stale caller");
      ask(t,-102,unread,100);success(t);
      check(successes==ok+1,"new demand receives recovered success");
    }
    Tdlib m=empty();int before=membershipFailures;ensureHiddenUsers(m,membership);m.ui().flush();
    m.ui().advance(29999);check(membershipFailures==before,"membership waiter before deadline");
    m.ui().advance(1);check(membershipFailures==before+1,"membership waiter released at 30s");
    m.ui().advance(600000);check(membershipFailures==before+1&&m.pending.size()==1,"membership deadline does not repeat or duplicate RPC");
    m.answer(9999);m.ui().flush();m.ui().advance(15000);
    check(membershipFailures==before+1&&!isMainBlocked(m,9999),"late membership payload cannot notify old caller");
    ensureHiddenUsers(m,membership);m.ui().flush();m.answer(42);m.ui().flush();
    check(isMainBlocked(m,42),"new membership demand can recover");
""")

    def test_queued_chats_are_bounded_and_continue_after_recovery(self):
        self.run_scenario(r"""
    Tdlib t=ready();int before=failures;for(int i=0;i<20;i++)ask(t,-200-i);
    t.ui().advance(30000);check(failures==before+20,"transport timeout releases waiters for all queued chats");
    for(ChatRequest r:accountState(t).chatRequests.values())check(r.callbacks.isEmpty(),"queued callback lists are drained");
    t.ui().advance(570000);check(t.scanSends==1&&t.scans.size()==1,"20 queued chats retain only one live API");
    t.answerScan(one(),null);t.ui().advance(15000);
    check(t.scanSends==2&&t.scans.size()==1,"late completion resumes queued work");
    long chat=((TdApi.GetChatHistory)t.scans.get(0).query).chat;
    check(chat!=-200,"other queued chat can make progress");
    success(t);check(accountState(t).chatRequests.get(chat).valid,"next chat completes normally");
""")

    def test_negative_control_without_api_reservation_reproduces_overlap(self):
        def release_permit(source):
            original = block(SHADOW, "private static long beginScanAttempt (")
            self.assertEqual(original.count("accountState.activeApiAttemptId = attemptId;"), 1)
            source = source.replace(original, original.replace("accountState.activeApiAttemptId = attemptId;", "accountState.activeApiAttemptId = 0;"))
            timeout = block(SHADOW, "private static void onScanAttemptTimeout (")
            self.assertIn("accountState.activeApiAttemptId != attemptId || ", timeout)
            return source.replace(timeout, timeout.replace("accountState.activeApiAttemptId != attemptId || ", ""))
        # This intentionally removes real transport reservation, without replacing
        # the scheduling algorithm, to prove the regression detects overlapping work.
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-800);
    for(int i=0;i<600;i++){t.ui().advance(1000);ask(t,-800);}
    check(t.scanSends>1&&t.scans.size()>1,"negative control must reproduce unresolved API accumulation");
""", mutate=release_permit)

    def test_new_membership_waiters_do_not_accumulate_while_draining(self):
        self.run_scenario(r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();t.ui().advance(30000);
    int before=membershipFailures;
    for(int i=0;i<600;i++){
      final int capture=i;
      ensureHiddenUsers(t,ok->{if(capture>=0){if(ok)membershipSuccesses++;else membershipFailures++;}});
      t.ui().advance(1000);
      check(accountState(t).hiddenUsersCallbacks.isEmpty(),"draining cannot retain fresh membership callbacks");
    }
    check(membershipFailures==before+600&&t.sends==1,"all new membership demand receives unknown without another API");
    t.answer(9999);t.ui().flush();t.ui().advance(15000);
    check(t.pending.size()==1,"merged membership demand resumes when transport drains");
    t.answer(42);t.ui().flush();check(isMainBlocked(t,42),"merged demand can recover membership snapshot");
""")

    def test_late_rate_limit_applies_only_to_matching_transport_generation(self):
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-810);t.ui().advance(45000);
    t.answerScan(null,new TdApi.Error(429,"retry after 60"));t.ui().advance(59999);
    check(t.scanSends==1,"late 429 preserves its actual retry-after cooldown");
    t.ui().advance(1);check(t.scanSends==2,"matching transport resumes at cooldown boundary");success(t);
    Tdlib u=ready();ask(u,-811);Tdlib.Scan old=u.takeScan();
    u.auth=new TdApi.AuthorizationStateClosed();invalidate(u);u.auth=new TdApi.AuthorizationStateReady();
    ensureHiddenUsers(u,membership);u.ui().flush();long token=accountState(u).activeApiAttemptId;
    long cooldown=accountState(u).scanRetryAfterUptimeMillis;
    old.answer(null,new TdApi.Error(429,"retry after 600"));u.ui().flush();
    check(accountState(u).activeApiAttemptId==token,"old error cannot release new transport token");
    check(accountState(u).scanRetryAfterUptimeMillis==cooldown,"old error cannot delay new authorization");
    u.answer(42);u.ui().flush();ask(u,-812);u.ui().advance(500);success(u);
    check(accountState(u).chatRequests.get(-812L).valid,"new authorization succeeds after old rate-limit callback");
""")

    def test_snapshot_replacement_and_manual_invalidation_keep_transport_slot(self):
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-300);t.ui().advance(10000);ask(t,-300,1,101);
    ChatRequest replacement=accountState(t).chatRequests.get(-300L);
    t.ui().advance(90000);check(t.scanSends==1,"replacement snapshot waits for old transport");
    t.answerScan(one(),null);t.ui().advance(15000);
    check(t.scanSends==2&&accountState(t).activeScanRequest==replacement,"replacement resumes after late completion");
    success(t);check(replacement.valid,"replacement can finish");

    Tdlib manual=ready();ask(manual,-301);MoexConfig.instance().set(manual.id(),55);manual.ui().flush();ask(manual,-301);
    ChatRequest newGeneration=accountState(manual).chatRequests.get(-301L);
    manual.ui().advance(600000);check(manual.scanSends==1,"manual invalidation preserves unresolved API permit");
    manual.answerScan(one(),null);manual.ui().advance(15000);
    check(manual.scanSends==2&&accountState(manual).activeScanRequest==newGeneration,"new manual generation resumes safely");
    success(manual);check(newGeneration.valid,"new manual generation succeeds");
""")

    BUSY = r"""
    Tdlib t=ready();int ok=successes,no=failures;ask(t,-900,2,101);
    TdApi.Message a=msg(101,42),b=msg(100,7);
    onNewMessage(t,msg(102,42));ask(t,-900,3,102);
    check(t.scanSends==1&&failures==no+1,"the older caller is told, the running scan goes on");
    t.answerScan(new TdApi.Messages(a,b),null);t.ui().flush();
    ChatRequest newer=accountState(t).chatRequests.get(-900L);
    check(newer.valid&&newer.hiddenUnreadCount==2&&successes==ok+1,"the newer state is counted from the finished scan");
    onNewMessage(t,msg(103,7));ask(t,-900,4,103);onNewMessage(t,msg(104,42));ask(t,-900,5,104);
    check(accountState(t).chatRequests.get(-900L).hiddenUnreadCount==3&&successes==ok+3,"later messages are counted from their updates");
    t.ui().advance(600000);check(t.scanSends==1,"a busy group needs one scan");
    onMessagesDeleted(t,-900,new long[]{104});ask(t,-900,4,103);t.ui().advance(500);
    check(t.scanSends==2,"after a deletion the history is asked again");
"""

    def test_busy_group_is_scanned_once(self):
        self.run_scenario(self.BUSY, mutate=lambda s: s.replace("__HARNESS__", "static TdApi.Message msg(long id,long user){TdApi.Message m=new TdApi.Message(user);m.id=id;m.chatId=-900;return m;}\n__HARNESS__"))

    def test_incomplete_scan_backs_off(self):
        self.run_scenario(r"""
    Tdlib t=ready();int no=failures;ask(t,-910,2,101);t.answerScan(new TdApi.Messages(),null);t.ui().flush();
    check(failures==no+1&&t.scanSends==1,"a history that ends too early gives no count");
    for(int i=0;i<50;i++){t.ui().advance(1000);ask(t,-910,3+i,102+i);}
    check(t.scanSends==1&&failures==no+51,"new messages don't scan it again for a minute");
    t.ui().advance(11000);ask(t,-910,60,160);t.ui().advance(500);check(t.scanSends==2,"then it is tried again");
""")

    MSG = "static TdApi.Message msg(long id,long user){TdApi.Message m=new TdApi.Message(user);m.id=id;m.chatId=-910;return m;}\n__HARNESS__"

    def test_deletion_during_a_scan_is_no_reason_to_back_off(self):
        scenario = r"""
    Tdlib t=ready();int no=failures,yes=successes;ask(t,-910,2,101);
    onMessagesDeleted(t,-910,new long[]{100});t.answerScan(new TdApi.Messages(msg(101,42)),null);t.ui().advance(500);t.answerScan(new TdApi.Messages(),null);t.ui().flush();
    check(failures==no+1,"one of the two was deleted: no count");
    ask(t,-910,2,102);t.ui().advance(500);check(t.scanSends==3,"the state after it is scanned at once");
    t.answerScan(new TdApi.Messages(msg(102,42),msg(101,42)),null);t.ui().flush();check(successes==yes+1,"and gives the count");
"""
        self.run_scenario(scenario, mutate=lambda s: s.replace("__HARNESS__", self.MSG))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: self.changed(s, "request.ledgerDeletions == ledgerLocked(accountState, request.chatId).deletions())) {", "true)) {").replace("__HARNESS__", self.MSG))

    def test_newer_state_waits_for_the_scan_that_may_answer_it(self):
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-910,2,101);t.answerScan(new TdApi.Messages(),null);t.ui().flush(); // backs off
    int no=failures,yes=successes;
    request(t,-910,2,90,101,callback,true);t.ui().advance(500);check(t.scanSends==2,"an urgent request tries again");
    onNewMessage(t,msg(102,44));ask(t,-910,3,102);
    check(failures==no+1&&successes==yes,"only the replaced state is answered with no count");
    t.answerScan(new TdApi.Messages(msg(101,42),msg(100,44)),null);t.ui().flush();
    check(successes==yes+1&&t.scanSends==2,"the newer state gets its count from that scan");
""", mutate=lambda s: s.replace("__HARNESS__", self.MSG))

    def test_urgent_scans_back_off_after_their_retry(self):
        self.run_scenario(r"""
    Tdlib t=ready();request(t,-910,2,90,101,callback,true);t.ui().flush();
    t.answerScan(new TdApi.Messages(),null);t.ui().advance(3000);check(t.scanSends==2,"an urgent scan is tried twice");
    int no=failures;request(t,-910,3,90,102,callback,true);t.ui().flush(); // waits behind the retry
    t.answerScan(new TdApi.Messages(),null);t.ui().advance(3000);
    check(t.scanSends==2&&failures==no+2,"what waited behind it isn't scanned in vain");
    for(int i=0;i<20;i++){request(t,-910,4+i,90,103+i,callback,true);t.ui().advance(1000);}
    check(t.scanSends==2,"nor is any newer state for a minute");
    t.ui().advance(60000);request(t,-910,60,90,170,callback,true);t.ui().advance(500);check(t.scanSends==3,"then it is tried again");
""")

    def test_a_scan_at_its_limit_backs_off_despite_deletions(self):
        scenario = r"""
    Tdlib t=ready();ask(t,-910,60,20000);long next=20000; // pages of one message each
    for(int i=0;i<200;i++){
      if(i%5==0){onMessagesDeleted(t,-910,new long[]{19000-i});ask(t,-910,61+i/5,20001+i);}
      if(!t.scans.isEmpty())t.answerScan(new TdApi.Messages(msg(--next,44)),null);
      t.ui().advance(250);
    }
    check(t.scanSends<=MAX_SCAN_REQUESTS,"one scan up to its limit, then a pause, requests "+t.scanSends);
"""
        self.run_scenario(scenario, mutate=lambda s: s.replace("__HARNESS__", self.MSG))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: self.changed(s, "(request.sentRequestCount >= MAX_SCAN_REQUESTS || ", "(").replace("__HARNESS__", self.MSG))

    def test_newer_states_during_every_scan_do_not_keep_it_going(self):
        self.run_scenario(r"""
    Tdlib t=ready();request(t,-910,2,90,101,callback,true);t.ui().advance(500);
    for(int i=0;i<50;i++){
      request(t,-910,3+i,90,102+i,callback,true); // a new message during each of them
      if(!t.scans.isEmpty())t.answerScan(new TdApi.Messages(),null);
      t.ui().advance(1000);
    }
    check(t.scanSends<=2,"an endless series of incomplete scans: "+t.scanSends);
""")

    def test_refreshed_list_does_not_repeat_failed_scans(self):
        scenario = r"""
    Tdlib t=ready();ask(t,-910,2,101);t.answerScan(new TdApi.Messages(),null);t.ui().advance(3000);
    check(accountState(t).chatRequests.get(-910L).failed&&t.scanSends==1,"incomplete");
    List<ChatRequest> started=new ArrayList<>();startWaitingRequests(accountState(t),started);
    check(started.isEmpty(),"a refreshed list of hidden users starts it again");
"""
        self.run_scenario(scenario)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: self.changed(s, "!request.valid && !request.started && !request.failed", "!request.valid"))

    def test_reading_on_shortens_the_pause(self):
        self.run_scenario(r"""
    Tdlib t=ready();request(t,-910,10,90,101,callback,false);t.ui().advance(500);t.answerScan(new TdApi.Messages(),null);t.ui().advance(500);
    check(t.scanSends==1,"incomplete");
    request(t,-910,8,92,101,callback,false);t.ui().advance(500);check(t.scanSends==1,"a little read: as long as before");
    request(t,-910,5,90,101,callback,false);t.ui().advance(500);check(t.scanSends==1,"fewer without reading, e.g. deleted: the same history");
    request(t,-910,5,95,101,callback,false);t.ui().advance(500);check(t.scanSends==2,"half of them read: scanned at once");
""")

    LONG = MSG.replace("__HARNESS__", "") + r"""
  static Tdlib hiding(int users){
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();
    long[] ids=new long[users];for(int i=0;i<users;i++)ids[i]=5000+i;
    t.answer(ids);t.ui().flush();return t;
  }
  static TdApi.Messages page(long newest,int count){
    TdApi.Message[] m=new TdApi.Message[count];for(int i=0;i<count;i++)m[i]=msg(newest-i,i==0?5000:7);
    return new TdApi.Messages(m);
  }
  /** Answers one message at a time until the scan has no requests left. */
  static long useUp(Tdlib t,long next){
    while(!t.scans.isEmpty()){t.answerScan(page(--next,1),null);t.ui().advance(250);}
    return next;
  }
  /** Answers searches: the first hidden user has that many pages of unread messages, the others have none. */
  static void search(Tdlib t,int pages){
    for(int served=1;!t.scans.isEmpty();served++){
      check(t.scans.get(0).query instanceof TdApi.SearchChatMessages,"searched by user");
      TdApi.Messages m=new TdApi.Messages();if(served<pages)m.nextFrom=1000000-served;
      t.answerScan(m,null);t.ui().advance(250);
    }
  }
  /** Two hours of new messages and useless searches: the pause is long, and the last search just ended. */
  static Tdlib tired(){
    Tdlib t=hiding(3);unread=350;top=2000000;
    for(int i=0;i<7200;i++){ask(t,-910,++unread,++top);search(t,50);t.ui().advance(1000);}
    check(t.scanSends>=5*40&&t.scanSends<=8*40,"twice as long each time, up to an hour, requests "+t.scanSends);
    int sent=t.scanSends;while(t.scanSends==sent){ask(t,-910,++unread,++top);search(t,50);t.ui().advance(1000);}
    return t;
  }
  static int unread;static long top;
  /** Whether that state is searched after a minute, and not before. */
  static void afterAMinute(Tdlib t,int unread,long read,long top,int pages,String what){
    int sent=t.scanSends;t.ui().advance(5000);request(t,-910,unread,read,top,callback,false);t.ui().flush();
    check(t.scanSends==sent,what+": as before not at once");
    t.ui().advance(60000);request(t,-910,unread,read,top,callback,false);t.ui().flush();
    check(t.scanSends==sent+1,what+": after a minute");search(t,pages);
  }
__HARNESS__"""

    def run_long(self, scenario, mutate=lambda s: s):
        self.run_scenario(scenario, mutate=lambda s: mutate(s).replace("__HARNESS__", self.LONG))

    def test_a_scan_that_cannot_succeed_never_starts(self):
        scenario = r"""
    Tdlib t=hiding(MAX_SCAN_REQUESTS+1);int no=failures;long top=20000;
    for(int i=0;i<300;i++){ // five minutes of a busy group
      request(t,-910,4001+i,90,top+i,callback,i%3==0);t.ui().advance(1000);
    }
    check(t.scanSends==0&&failures==no+300,"more messages than all requests can bring, and more users: answered at once, requests "+t.scanSends);
    check(accountState(t).activeScanRequest==null&&accountState(t).scanQueue.isEmpty(),"nor does it hold up other chats");
    request(t,-910,4000,90,top+300,callback,false);t.ui().flush();
    check(t.scanSends==1,"it starts with the first number that it can count, without any pause");

    Tdlib users=hiding(MAX_SCAN_REQUESTS+1);ask(users,-910,5000,top);check(users.scanSends==0,"too long");
    onBlockListChanged(users,5000,false);ask(users,-910,5000,top);
    check(users.scanSends==1&&users.scans.get(0).query instanceof TdApi.SearchChatMessages,"few enough hidden users: searched one by one");

    Tdlib early=empty();no=failures;ask(early,-910,5000,top);early.answer(new long[0]);early.ui().flush();
    check(failures==no,"nobody hidden: counted");
    early=empty();ask(early,-910,5000,top);request(early,-911,5000,90,top,callback,true);early.ui().flush();
    long[] ids=new long[MAX_SCAN_REQUESTS+1];for(int i=0;i<ids.length;i++)ids[i]=5000+i;
    early.answer(ids);early.ui().advance(5000);
    check(early.scanSends==0&&failures==no+2,"what waited for the list is told too, once");
    ask(early,-910,3999,top);check(early.scanSends==1,"and leaves no pause behind");
"""
        self.run_long(scenario)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_long(scenario, mutate=lambda s: self.changed(s, "accountState.hiddenUserIds.size()) > MAX_SCAN_REQUESTS;", "accountState.hiddenUserIds.size()) > Integer.MAX_VALUE;"))

    def test_a_running_scan_still_answers_a_newer_state_that_is_too_long(self):
        self.run_long(r"""
    Tdlib t=hiding(MAX_SCAN_REQUESTS+1);int yes=successes;long top=20000,next=top;ask(t,-910,4000,top);
    onNewMessage(t,msg(top+1,5000));ask(t,-910,4001,top+1);
    while(!t.scans.isEmpty()){t.answerScan(page(next,100),null);next-=100;t.ui().advance(250);}
    ChatRequest newer=accountState(t).chatRequests.get(-910L);
    check(t.scanSends==40&&newer.valid&&newer.hiddenUnreadCount==41&&successes==yes+1,"one more than a scan can count, but it follows from the one that ran");
""")

    def test_searches_that_use_up_their_requests_pause_longer_each_time(self):
        self.run_long(r"""
    Tdlib t=hiding(3);top=2000000;
    ask(t,-910,350,top);search(t,50);check(t.scanSends==40,"used up");
    for(int i=0;i<55;i++){ask(t,-910,350,++top);t.ui().advance(1000);}
    check(t.scanSends==40,"a minute's pause at first");
    t=tired();int sent=t.scanSends;
    for(int i=0;i<1800;i++){ask(t,-910,++unread,++top);t.ui().advance(1000);}
    check(t.scanSends==sent,"half an hour is nothing by then");
""")

    def test_reading_on_ends_the_long_pause(self):
        scenario = r"""
    Tdlib t=tired();unread-=50;int yes=successes;
    afterAMinute(t,unread,91,top,50,"read further, still too long");
    afterAMinute(t,unread,91,top,50,"the pause starts over with the shorter list");
    afterAMinute(t,unread-10,92,top,30,"read further again");
    check(successes==yes+1&&accountState(t).chatRequests.get(-910L).valid,"counted, as few enough are left");
"""
        self.run_long(scenario)
        for old, new in (
            ("now < tooLongUntilUptimeMillis && lastReadInboxMessageId <= this.lastReadInboxMessageId &&\n        rawUnreadCount >= this.rawUnreadCount &&", "now < tooLongUntilUptimeMillis &&"),
            ("if (previous != null && request.lastReadInboxMessageId <= previous.lastReadInboxMessageId) {", "if (previous != null) {"),
        ):
            with self.subTest(old), self.assertRaises(subprocess.CalledProcessError):
                self.run_long(scenario, mutate=lambda s: self.changed(s, old, new))

    def test_deletions_end_the_long_pause(self):
        scenario = r"""
    Tdlib t=tired();onMessagesDeleted(t,-910,new long[]{80});ask(t,-910,++unread,++top);
    t.ui().advance(65000);int sent=t.scanSends;ask(t,-910,++unread,++top);check(t.scanSends==sent,"one read long ago changes nothing");
    t=tired();onMessagesDeleted(t,-910,new long[]{19000});int yes=successes;
    afterAMinute(t,++unread,90,++top,30,"as many new ones as deleted ones");check(successes==yes+1,"counted");
    t=tired();afterAMinute(t,unread-1,90,top,30,"fewer than then");check(successes==yes+2,"counted");
"""
        self.run_long(scenario)
        for old, new in ((" && deletions == this.deletions;", ";"), ("rawUnreadCount >= this.rawUnreadCount && ", "")):
            with self.subTest(old), self.assertRaises(subprocess.CalledProcessError):
                self.run_long(scenario, mutate=lambda s: self.changed(s, old, new))

    def test_a_history_that_uses_up_its_requests_is_tried_again_every_minute(self):
        # Its pages may be fuller next time, and with more unread messages the users are searched instead.
        scenario = r"""
    Tdlib t=hiding(3);top=20000; // pages of one message each
    ask(t,-910,60,top);useUp(t,top);check(t.scanSends==40,"used up");
    ask(t,-910,41,top);check(t.scanSends==40,"more than those requests found: still too long");
    for(int i=0;i<600;i++){ask(t,-910,60,++top);useUp(t,top);t.ui().advance(1000);}
    check(t.scanSends>=8*40&&t.scanSends<=10*40,"every minute, requests "+t.scanSends);
    t=hiding(3);ask(t,-910,60,top);useUp(t,top);ask(t,-910,40,top);t.ui().advance(500);check(t.scanSends==41,"as many as they found: scanned at once");
    t=hiding(3);top=2000000;for(int i=0;i<200;i++){ask(t,-910,300,++top);useUp(t,top);t.ui().advance(1000);}
    int yes=successes;t.ui().advance(60000);ask(t,-910,301,++top);search(t,1);check(successes==yes+1,"one more, and the search counts them");
"""
        self.run_long(scenario)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_long(scenario, mutate=lambda s: self.changed(s, "if (isTooLong && request.searchesUsers) {", "if (isTooLong) {"))

    def test_a_search_that_uses_up_its_requests_runs_as_soon_as_the_history_is_short(self):
        self.run_long(r"""
    Tdlib t=hiding(3);long top=20000,next=top;ask(t,-910,350,top);
    check(t.scans.get(0).query instanceof TdApi.SearchChatMessages,"fewer users than pages");
    while(!t.scans.isEmpty()){TdApi.Messages m=page(--next,1);m.nextFrom=next;t.answerScan(m,null);t.ui().advance(250);}
    check(t.scanSends==40,"used up by one user");
    request(t,-910,301,91,top,callback,false);t.ui().advance(500);check(t.scanSends==40,"still searched by user: no use");
    request(t,-910,300,92,top,callback,false);t.ui().advance(500);
    check(t.scanSends==41&&t.scans.get(0).query instanceof TdApi.GetChatHistory,"now the history is as short: at once");
""")

    def test_reading_on_during_a_scan_that_is_too_long(self):
        scenario = r"""
    Tdlib t=hiding(3);long top=20000;ask(t,-910,60,top);
    request(t,-910,30,19969,top,callback,false);t.ui().flush();int no=failures;useUp(t,top);t.ui().advance(500);
    check(t.scanSends==41&&failures==no,"few enough left: scanned next, not told to wait");
"""
        self.run_long(scenario)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_long(scenario, mutate=lambda s: self.changed(s, "(!newer.highPriority || incomplete.retried) &&\n            incomplete.covers(now, newer.rawUnreadCount, newer.lastReadInboxMessageId, incomplete.deletions)) {", "(!newer.highPriority || incomplete.retried)) {"))

    def test_scans_run_in_the_order_they_were_asked_for(self):
        scenario = r"""
    Tdlib t=ready();List<Long> order=new ArrayList<>();
    for(long chat=1;chat<=4;chat++)request(t,-chat,1,90,100,callback,false); // the page on the screen
    t.ui().flush();
    for(long chat=101;chat<=104;chat++)request(t,-chat,1,90,100,callback,false); // the pager lays out the folder next to it
    t.ui().flush();
    request(t,-9,1,90,100,callback,true);t.ui().flush(); // urgent
    while(!t.scans.isEmpty()){order.add(-((TdApi.GetChatHistory)t.scans.get(0).query).chat);success(t);}
    check(order.equals(Arrays.asList(1L,9L,2L,3L,4L,101L,102L,103L,104L)),"order "+order);

    Tdlib failing=ready();for(long chat=1;chat<=3;chat++)request(failing,-chat,1,90,100,callback,false);
    failing.ui().flush();success(failing);order.clear();error(failing,500);failing.ui().advance(15000); // the second fails once
    while(!failing.scans.isEmpty()){order.add(-((TdApi.GetChatHistory)failing.scans.get(0).query).chat);success(failing);}
    check(order.equals(Arrays.asList(3L,2L)),"a retry waits behind the others: "+order);
"""
        self.run_scenario(scenario)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: self.changed(s, "accountState.scanQueue.pollFirst();", "accountState.scanQueue.pollLast();"))

    def test_a_busy_group_does_not_keep_the_others_waiting(self):
        scenario = r"""
    Tdlib t=ready();List<Long> order=new ArrayList<>();long top=101;
    request(t,-910,2,90,top,callback,false);request(t,-911,1,90,100,callback,false);t.ui().flush();
    for(int i=0;i<5;i++){
      long chat=((TdApi.GetChatHistory)t.scans.get(0).query).chat;order.add(-chat);
      if(chat==-911){success(t);continue;}
      TdApi.Messages scanned=new TdApi.Messages(msg(top,7),msg(top-1,42)); // one is deleted and another arrives during every scan
      onMessagesDeleted(t,-910,new long[]{top-1});onNewMessage(t,msg(++top,7));request(t,-910,2,90,top,callback,false);
      t.answerScan(scanned,null);t.ui().advance(500);
    }
    check(order.equals(Arrays.asList(910L,911L,910L,910L,910L)),"order "+order);
"""
        self.run_scenario(scenario, mutate=lambda s: s.replace("__HARNESS__", self.MSG))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: self.changed(s, "accountState.scanQueue.pollFirst();", "accountState.scanQueue.pollLast();").replace("__HARNESS__", self.MSG))

    def test_a_late_total_needs_no_scan(self):
        scenario = r"""
    Tdlib t=ready();int yes=successes;
    request(t,-910,1,90,100,msg(100,7),callback,false);t.ui().advance(500);
    onNewMessage(t,msg(101,42));onNewMessage(t,msg(102,7)); // the chat has the newest message, but still the old total
    request(t,-910,1,90,102,msg(102,7),callback,false);t.ui().advance(500);
    check(successes==yes+2&&accountState(t).chatRequests.get(-910L).hiddenUnreadCount==0,"both answered");
    request(t,-910,3,90,102,callback,false);t.ui().advance(500);
    ChatRequest late=accountState(t).chatRequests.get(-910L);
    check(late.valid&&late.hiddenUnreadCount==1&&successes==yes+3&&t.scanSends==0,"the total is counted at once, scans "+t.scanSends);
"""
        self.run_scenario(scenario, mutate=lambda s: s.replace("__HARNESS__", self.MSG))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_scenario(scenario, mutate=lambda s: s.replace("__HARNESS__", self.MSG),
                              ledger_change=("if (known && topId != messageId && lastReadId <= this.lastReadId) return;", ""))

    def test_a_total_told_after_its_message_needs_no_scan(self):
        scenario = r"""
    Tdlib t=ready();int yes=successes;MoexHiddenUnreadLedger ledger=ledgerLocked(accountState(t),-910);
    ledger.start(90,100,0,Collections.emptyList()); // the chat had its newest message before it had anything unread
    request(t,-910,1,90,100,msg(100,7),callback,false);t.ui().advance(500);
    onNewMessage(t,msg(101,42));ask(t,-910,2,101);
    check(successes==yes+2&&accountState(t).chatRequests.get(-910L).hiddenUnreadCount==1,"the hidden one is known at once");
    onNewMessage(t,msg(102,7));request(t,-910,1,101,102,msg(102,7),callback,false);t.ui().flush(); // read elsewhere
    onNewMessage(t,msg(103,42));request(t,-910,2,101,103,callback,false);t.ui().flush();
    check(successes==yes+4&&accountState(t).chatRequests.get(-910L).hiddenUnreadCount==1,"nor is it lost by reading");
    t.ui().advance(60000);check(t.scanSends==0,"all that without a scan");
"""
        with_msg = lambda s: s.replace("__HARNESS__", self.MSG)
        self.run_scenario(scenario, mutate=with_msg)
        for change in ((" && topId != messageId", ""), (" && lastReadId <= this.lastReadId) return;", ") return;")):
            with self.subTest(change[0]), self.assertRaises(subprocess.CalledProcessError):
                self.run_scenario(scenario, mutate=with_msg, ledger_change=change)

    def test_accounts_remain_independent_when_switching_back(self):
        self.run_scenario(r"""
    Tdlib a=ready(),b=ready();ask(a,-400);ask(b,-401);
    a.ui().advance(45000);b.ui().flush();check(a.scanSends==1&&b.scanSends==1,"each account owns one live API");
    a.answerScan(one(),null);a.ui().advance(15000);success(a);
    check(accountState(a).chatRequests.get(-400L).valid&&b.scans.size()==1,"one account recovers independently");
    ask(b,-401);b.ui().advance(90000);check(b.scanSends==1,"switching back cannot duplicate old account request");
    b.answerScan(one(),null);b.ui().advance(15000);success(b);
    check(accountState(b).chatRequests.get(-401L).valid,"second account independently recovers");
""")

    def test_logging_out_waits_and_closed_client_is_a_safe_boundary(self):
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-500);t.auth=new TdApi.AuthorizationStateLoggingOut();invalidate(t);
    ensureHiddenUsers(t,membership);t.ui().flush();t.ui().advance(600000);
    check(t.sends==2&&t.pending.isEmpty(),"logging out cannot release a still-live scan API");
    Tdlib.Scan old=t.takeScan();t.auth=new TdApi.AuthorizationStateClosed();invalidate(t);
    t.auth=new TdApi.AuthorizationStateReady();ensureHiddenUsers(t,membership);t.ui().flush();t.ui().advance(15000);
    check(t.pending.size()==1,"confirmed Closed permits a new authorization generation");
    long token=accountState(t).activeApiAttemptId;
    old.answer(one(),null);t.ui().flush();
    check(accountState(t).activeApiAttemptId==token&&t.pending.size()==1,"old callback cannot release new generation membership token");
    t.answer(42);t.ui().flush();ask(t,-501);check(t.scans.size()==1,"new login can scan normally");
    success(t);check(accountState(t).chatRequests.get(-501L).valid,"new login success is retained");
""")

    def test_membership_timeout_and_scan_share_one_transport_slot(self):
        self.run_scenario(r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();ask(t,-600);
    int before=membershipFailures;t.ui().advance(600000);
    check(t.sends==1&&t.pending.size()==1&&t.scans.isEmpty(),"membership timeout blocks retries and scans behind same permit");
    check(membershipFailures>before,"membership timeout reports failure to waiter");
    t.answer(9999);t.ui().flush();t.ui().advance(15000);
    check(!isMainBlocked(t,9999)&&t.pending.size()==1,"late old membership payload ignored, one fresh retry begins");
    t.answer(42);t.ui().flush();t.ui().advance(500);
    check(areHiddenUsersReady(t)&&t.scans.size()==1,"fresh membership lets scan queue progress");
    success(t);check(accountState(t).chatRequests.get(-600L).valid,"scan result succeeds after membership recovery");
""")

    def test_membership_pagination_late_error_and_old_generation(self):
        self.run_scenario(r"""
    Tdlib t=empty();ensureHiddenUsers(t,membership);t.ui().flush();long[] page=new long[100];for(int i=0;i<100;i++)page[i]=1000+i;
    t.answer(page);t.ui().advance(250);check(t.pending.peek().f.offset==100,"real second membership page is pending");
    t.ui().advance(45000);check(t.sends==2&&t.pending.size()==1,"second page timeout cannot spawn overlapping page");
    t.fail(500);t.ui().flush();t.ui().advance(15000);
    check(t.sends==3&&t.pending.peek().f.offset==0,"late failed page resumes one fresh snapshot");
    t.answer(42);t.ui().flush();check(isMainBlocked(t,42)&&!isMainBlocked(t,1000),"partial old page never becomes authoritative");

    Tdlib u=empty();ensureHiddenUsers(u,membership);u.ui().flush();Tdlib.Request old=u.pending.remove();
    u.auth=new TdApi.AuthorizationStateClosed();invalidate(u);u.auth=new TdApi.AuthorizationStateReady();ensureHiddenUsers(u,membership);u.ui().flush();
    long token=accountState(u).activeApiAttemptId;old.h.result(new TdApi.MessageSenders(9999),null);u.ui().flush();
    check(accountState(u).activeApiAttemptId==token&&u.pending.size()==1,"old membership callback cannot clear new token");
    u.answer(43);u.ui().flush();check(isMainBlocked(u,43)&&!isMainBlocked(u,9999),"new membership stays authoritative");
""")

    def test_healthy_completion_error_and_pagination_still_work(self):
        self.run_scenario(r"""
    Tdlib t=ready();ask(t,-700);success(t);t.ui().advance(600000);check(t.scanSends==1,"healthy scan timeout is inert");
    Tdlib retry=ready();ask(retry,-701);error(retry,500);retry.ui().advance(15000);check(retry.scanSends==2,"real transient failure keeps bounded retry");
    success(retry);check(accountState(retry).chatRequests.get(-701L).valid,"transient recovery succeeds");
    Tdlib permanent=ready();ask(permanent,-702);error(permanent,400);permanent.ui().advance(600000);check(permanent.scanSends==1,"permanent error does not retry-loop");
    Tdlib pages=ready();ask(pages,-703,2,101);pages.answerScan(one(),null);pages.ui().advance(250);
    check(pages.scanSends==2&&pages.scans.size()==1,"next page waits for completed transport");
    TdApi.Message m=new TdApi.Message(42);m.id=99;pages.answerScan(new TdApi.Messages(m),null);pages.ui().advance(500);
    check(accountState(pages).chatRequests.get(-703L).valid&&pages.peakScans==1,"real history pagination completes without overlap");
""")


if __name__ == "__main__":
    unittest.main()

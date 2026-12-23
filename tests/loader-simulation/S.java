package sim;
// What MessagesLoader needs around it, for test_loader_simulation.py: the main looper with its own clock, TDLib's types,
// and a server (World) that has all messages of a chat while only some are stored, and that refuses pages for a while.
import java.util.*;
import org.thunderdog.challegram.component.chat.*;
public class S {
  public @interface Nullable {} public @interface StringRes {} public @interface NonNull {}
  public static class SystemClock { public static long now; public static long elapsedRealtime(){return now;} public static long uptimeMillis(){return now;} }
  public static class Toast { public static final int LENGTH_SHORT=0, LENGTH_LONG=1; }
  public static class R { public static class string { public static final int Error=1, MessageNotFound=2; } }
  public static class Config { /*CONFIG*/ }
  public static class TdConstants { public static final int MAX_MESSAGE_GROUP_SIZE=10; }
  public interface RunnableData<T> { void runWithData(T t); }
  // main looper
  public static final class Delayed { public final Runnable r; public final long due; public final long seq; public final boolean ui; public Delayed(Runnable r,long due,boolean ui){this.r=r;this.due=due;this.seq=seqs++;this.ui=ui;} }
  static long seqs; public static final ArrayList<Delayed> looper=new ArrayList<>(); public static final ArrayDeque<Runnable> ui=new ArrayDeque<>();
  public static int errors, toasts;
  public static void flush(){ int n=0; while(!ui.isEmpty()){ ui.poll().run(); if(++n>100000) throw new AssertionError("UI loop"); } }
  public static Delayed next(){ Delayed b=null; for(Delayed d:looper) if(b==null||d.due<b.due||d.due==b.due&&d.seq<b.seq) b=d; return b; }
  public static boolean step(long until){ flush(); Delayed d=next(); if(d==null||d.due>until){ SystemClock.now=Math.max(SystemClock.now,until); return false; } looper.remove(d); SystemClock.now=Math.max(SystemClock.now,d.due); if(d.ui) toUi(d.r); else d.r.run(); flush(); return true; }
  public static void run(long ms){ long u=SystemClock.now+ms; int n=0; while(step(u)) if(++n>200000) throw new AssertionError("timer loop"); }
  // the UI thread may be busy when a page was read: what is posted waits, in its order, and a tap may come before it
  public static final ArrayDeque<Runnable> late=new ArrayDeque<>(); static void toUi(Runnable r){ if(late.isEmpty()&&SystemClock.now>=World.w.busyUntil){ ui.add(r); return; } if(late.isEmpty()) looper.add(new Delayed(()->{ui.addAll(late);late.clear();},World.w.busyUntil,false)); late.add(r); }
  public static class UI { public static void post(Runnable r){toUi(r);} public static void showToast(int s,int l){toasts++;} public static void showToast(String s,int l){toasts++;} public static void showError(java.lang.Object e){errors++; if(Trace.on) Trace.p("  ERROR SHOWN");} }
  public static class Trace { public static boolean on; public static void p(String s){ if(on) System.out.println("["+(SystemClock.now/1000.0)+"] "+s); } }
  public static class Handler { public void post(Runnable r){toUi(r);} public void postDelayed(Runnable r,long d){looper.add(new Delayed(r,SystemClock.now+d,true));} public void removeCallbacks(Runnable r){looper.removeIf(x->x.r==r);late.remove(r);ui.remove(r);} }
  public static class Background { static final Background B=new Background(); public static Background instance(){return B;} public void post(Runnable r){ui.add(r);} }
  public static class Log { public static final int TAG_MESSAGES_LOADER=1, LEVEL_INFO=1; public static boolean isEnabled(int t){World.middle();return false;} public static boolean checkLogLevel(int l){return false;}
    public static void i(int t,String f,java.lang.Object...a){} public static void v(int t,String f,java.lang.Object...a){} public static void w(int t,String f,java.lang.Object...a){} public static void w(String f,java.lang.Object...a){} public static void e(java.lang.Object...a){} public static void critical(String s,Throwable t){throw new AssertionError(s,t);} public static Throwable generateException(int i){return null;} public static void ensureReturnType(Class<?> a,Class<?> b){} }
  public static class LongSparseArray<T> { public T get(long k){return null;} }
  public static class TdApi {
    public static abstract class Object { public abstract int getConstructor(); }
    public static abstract class Function<T extends Object> extends Object { public int getConstructor(){return 1000;} }
    public static class Error extends Object { public static final int CONSTRUCTOR=1; public int code; public String message; public Error(int c,String m){code=c;message=m;} public int getConstructor(){return 1;} }
    public static class Ok extends Object { public static final int CONSTRUCTOR=2; public int getConstructor(){return 2;} }
    public static class Messages extends Object { public static final int CONSTRUCTOR=3; public int totalCount; public Message[] messages; public Messages(Message[] m){messages=m;totalCount=m.length;} public int getConstructor(){return 3;} }
    public static class FoundChatMessages extends Object { public static final int CONSTRUCTOR=4; public int totalCount; public Message[] messages; public long nextFromMessageId; public int getConstructor(){return 4;} }
    public static class FoundMessages extends Object { public static final int CONSTRUCTOR=5; public int totalCount; public Message[] messages; public String nextOffset; public int getConstructor(){return 5;} }
    public static class MessageContent {} public static class EphemeralMessageContent {} public static class ReplyMarkup {}
    public static class ChatEvent {} public static class ChatEvents extends Object { public static final int CONSTRUCTOR=6; public ChatEvent[] events; public int getConstructor(){return 6;} }
    public static class MessageSendingState extends Object { final int type; MessageSendingState(int type){this.type=type;} public int getConstructor(){return type;} } public static class MessageSendingStatePending { public static final int CONSTRUCTOR=71; }
    public static class Message { public long id, chatId=100, mediaAlbumId; public MessageSendingState sendingState; public java.lang.Object schedulingState, selfDestructType; public double autoDeleteIn; public boolean isOutgoing; public int sender; public MessageTopic topicId; }
    public static class ChatType { public int getConstructor(){return 1;} } public static class ChatTypeSecret extends ChatType { public static final int CONSTRUCTOR=99; }
    public static class Chat { public long id=100, lastReadInboxMessageId, lastReadOutboxMessageId; public int unreadCount; public Message lastMessage; public ChatType type=new ChatType(); }
    public static class ChatAdministrator {} public static class MessageSender {} public static class ForumTopic { public int unreadCount; public Message lastMessage; public long lastReadInboxMessageId; }
    public static class SearchMessagesFilter {} public static class SearchMessagesFilterPinned extends SearchMessagesFilter {}
    public static class MessageTopic { public int getConstructor(){return 10;} } public static class MessageTopicForum extends MessageTopic { public static final int CONSTRUCTOR=11; public int forumTopicId=3; public int getConstructor(){return 11;} }
    public static class MessageTopicThread extends MessageTopic { public static final int CONSTRUCTOR=12; } public static class MessageTopicDirectMessages extends MessageTopic { public static final int CONSTRUCTOR=13; } public static class MessageTopicSavedMessages extends MessageTopic { public static final int CONSTRUCTOR=14; }
    public static class MessageSource {} public static class MessageSourceHistoryPreview extends MessageSource {} public static class MessageSourceChatEventLog extends MessageSource {} public static class MessageSourceSearch extends MessageSource {} public static class MessageSourceMessageThreadHistory extends MessageSource {} public static class MessageSourceForumTopicHistory extends MessageSource {} public static class MessageSourceDirectMessagesChatTopicHistory extends MessageSource {} public static class MessageSourceChatHistory extends MessageSource {}
    public static class SponsoredMessages extends Object { public int getConstructor(){return 20;} } public static class GetChatSponsoredMessages extends Function<SponsoredMessages> { public GetChatSponsoredMessages(long c){} }
    public static class GetChatEventLog extends Function<ChatEvents> { public GetChatEventLog(long c,java.lang.Object q,long f,int l,java.lang.Object a,java.lang.Object b){} }
    public static class GetChatScheduledMessages extends Function<Messages> { public GetChatScheduledMessages(long c){} }
    public static class SearchSecretMessages extends Function<FoundMessages> { public static final int CONSTRUCTOR=31; public SearchSecretMessages(long c,String q,String o,int l,SearchMessagesFilter f){} public int getConstructor(){return 31;} }
    public static class SearchChatMessages extends Function<FoundChatMessages> { public static final int CONSTRUCTOR=32; public SearchChatMessages(long c,MessageTopic t,String q,MessageSender s,long f,int o,int l,SearchMessagesFilter x){} public int getConstructor(){return 32;} }
    public static class History extends Function<Messages> { public long from; public int offset, limit; public boolean onlyLocal, topic; }
    public static class GetChatHistory extends History { public GetChatHistory(long c,long f,int o,int l,boolean only){from=f;offset=o;limit=l;onlyLocal=only;} }
    public static class GetMessageThreadHistory extends History { public GetMessageThreadHistory(long c,long m,long f,int o,int l){from=f;offset=o;limit=l;topic=true;} }
    public static class GetForumTopicHistory extends History { public GetForumTopicHistory(long c,int t,long f,int o,int l){from=f;offset=o;limit=l;topic=true;} }
  }
  public static class Client { public interface ResultHandler { void onResult(TdApi.Object o); } public void send(TdApi.Function<?> f, ResultHandler h){ World.w.send((TdApi.History)f,h); } }
  public static class Tdlib {
    final Client client=new Client(); final Handler handler=new Handler(); public Client client(){return client;} public Handler ui(){return handler;}
    public boolean isChannel(long c){return false;} public boolean isChannelChat(TdApi.Chat c){return false;} public TdApi.Chat chatStrict(long c){return World.w.chat;}
    public interface RH<T> { void onResult(T r, TdApi.Error e); } public <T extends TdApi.Object> void send(TdApi.Function<T> f, RH<T> h){}
    public static abstract class CancellableResultHandler<T> implements RH<T> { public void cancel(){} public void onResult(T r,TdApi.Error e){act(r,e);} public abstract void act(T r,TdApi.Error e); }
    public static class Album { public List<TdApi.Message> messages; public boolean mayHaveMoreItems(){return false;} } public void getAlbum(List<TdApi.Message> l,boolean b,Album a,java.util.function.Consumer<Album> c){}
    public TdlibMessageViewer messageViewer(){return new TdlibMessageViewer();}
    public boolean isAuthorized(){return true;} final Listeners listeners=new Listeners(); public Listeners listeners(){return listeners;}
  }
  public interface MessageListener { void onMessageContentChanged(long c,long id,TdApi.MessageContent x); void onMessageEphemeralContentChanged(long c,long id,TdApi.EphemeralMessageContent x); void onMessageEdited(long c,long id,int d,TdApi.ReplyMarkup m); void onMessagesDeleted(long c,long[] ids); void onMessageSendSucceeded(TdApi.Message m,long o); void onMessageSendFailed(TdApi.Message m,long o,TdApi.Error e); }
  public static class Listeners { public MessageListener global; public void subscribeForGlobalUpdates(MessageListener l){global=l;} public void unsubscribeFromGlobalUpdates(MessageListener l){if(global==l) global=null;} }
  public static class View { public java.lang.Object getParent(){return null;} }
  public static class TdlibDelegate {}
  public static class TdlibMessageViewer { public static class Viewport { public void performDestroy(){} } public Viewport createViewport(java.lang.Object a,java.lang.Object b){return new Viewport();} }
  public static class ThreadInfo { public void updateNewMessage(TGMessage m){} public void updateReadInbox(TdApi.Message m){} public long getChatId(){return 100;} public long getLastMessageId(){return World.w.lastTopicId();} public long getLastReadInboxMessageId(){return World.w.chat.lastReadInboxMessageId;} public long getLastReadOutboxMessageId(){return 0;} public TdApi.MessageTopic getMessageTopicId(){return null;} public long getNewestMessageId(){return 5;} public long getOldestMessageId(){return 5;} public boolean hasUnreadMessages(TdApi.Chat c){return false;} }
  public static class ChatId { public static boolean isSecret(long id){return World.w.secret;} }
  public static class TD { public static boolean isChannel(java.lang.Object t){return false;} public static boolean isScheduled(TdApi.Message m){return false;} public static boolean isSupergroup(java.lang.Object t){return true;} public static String toErrorString(java.lang.Object o){return "";} }
  public static class Td { public static TdApi.Message copyOf(TdApi.Message m){return m;} public static void assertMessageTopic_98b4a9a3(){} public static boolean matchesTopic(TdApi.MessageTopic t,TdApi.MessageTopic filter){return filter==null||t!=null;} public static RuntimeException unsupported(java.lang.Object o){return new RuntimeException();} public static long getSenderUserId(TdApi.Message m){return m.sender;} public static boolean isPinnedFilter(java.lang.Object f){return false;} }
  public static class MessageId { final long c,m; public MessageId(long c,long m){this.c=c;this.m=m;} public long getChatId(){return c;} public long getMessageId(){return m;} public boolean isHistoryEnd(){return m==0;} public boolean isHistoryStart(){return m==1;} public boolean compareTo(MessageId o){return c==o.c&&m==o.m;} public boolean compareTo(long c,long m){return this.c==c&&this.m==m;} public String toString(){return ""+m;} }
  public static class Settings { public static class MessageState { public java.lang.Object blocks; } }
  public static class MoexMessageFilter { public static long revision(Tdlib t){return MoexShadowUnreadManager.rev;} public static boolean shouldHideInChat(Tdlib t,TdApi.Message m,boolean c){World.middle();return World.w.hidden.contains(m.sender);} public static boolean isShadowBanned(Tdlib t,TdApi.Message m){return true;} public static boolean isHiddenUnreadMention(Tdlib t,TdApi.Message m,boolean c){return false;} }
  public static class MoexShadowUnreadManager { public static long rev=1; public interface HiddenUsersCallback { void onResult(boolean ready); } public static boolean areHiddenUsersReady(Tdlib t){return true;} public static void cancelHiddenUsers(Tdlib t,HiddenUsersCallback c){} public static void ensureHiddenUsers(Tdlib t,HiddenUsersCallback c){} public static long hiddenUsersRevision(Tdlib t){return rev;} public static void refreshHiddenUsers(Tdlib t,boolean b){} }
  public static class XgramForums { public static boolean isInTopic(TdApi.Message m,int t){return m.topicId!=null;} public static long topicReadInboxId(Tdlib t,long c,TdApi.ForumTopic x){return x.lastReadInboxMessageId;}
    /*FORUMS*/ }
  public static class XgramTopicReadOutbox { public static long get(Tdlib t,long c,int x){return 0;} }
  public static class TGMessage { TdApi.Message msg; final ArrayList<TdApi.Message> combinedMessages=new ArrayList<>(); TGMessage(TdApi.Message m){msg=m;combinedMessages.add(m);} public static final int MESSAGE_NOT_CHANGED=0,MESSAGE_INVALIDATED=1,MESSAGE_CHANGED=2,MESSAGE_REPLACE_REQUIRED=3;
    public static int built,destroyed; public static Runnable onBuilt=()->{}; public static TGMessage valueOf(MessagesManager mm,TdApi.Message m,TdApi.Chat c,ThreadInfo t,TdApi.ChatAdministrator a){built++; onBuilt.run(); return new TGMessage(m);} public static TGMessage valueOf(MessagesManager mm,TdApi.Message m,TdApi.Chat c,ThreadInfo t,LongSparseArray<TdApi.ChatAdministrator> a){return new TGMessage(m);}
    // an album is one row
    public boolean wouldCombineWith(TdApi.Message x){return msg.mediaAlbumId!=0&&msg.mediaAlbumId==x.mediaAlbumId;} public boolean combineWith(TdApi.Message x,boolean atBottom){ if(!wouldCombineWith(x)) return false; if(atBottom){combinedMessages.add(x);msg=x;} else combinedMessages.add(0,x); return true; }
    public boolean remove(long id){ combinedMessages.removeIf(x->x.id==id); if(combinedMessages.isEmpty()) return true; msg=combinedMessages.get(combinedMessages.size()-1); return false; } public int setSendSucceeded(TdApi.Message x,long old){ for(int i=0;i<combinedMessages.size();i++) if(combinedMessages.get(i).id==old) combinedMessages.set(i,x); msg=combinedMessages.get(combinedMessages.size()-1); return MESSAGE_INVALIDATED; } public boolean setSendFailed(TdApi.Message x,long old){return setSendSucceeded(x,old)==MESSAGE_INVALIDATED;}
    public static final int REMOVE_NOTHING=0,REMOVE_COMPLETELY=1,REMOVE_COMBINATION=2; public int removeMessage(long id){return !isDescendantOrSelf(id)?REMOVE_NOTHING:remove(id)?REMOVE_COMPLETELY:REMOVE_COMBINATION;} public static int remergeItems(List<TGMessage> l,int from,int to){return to;} public static void remergeAll(List<TGMessage> l){} public void rebuildLayout(){}
    /*EDGES*/
    public TdApi.Message[] getAllMessages(){return combinedMessages.toArray(new TdApi.Message[0]);} public boolean isDescendantOrSelf(long id){ for(TdApi.Message x:combinedMessages) if(x.id==id) return true; return false; } public int getMessageCount(){return combinedMessages.size();}
    public boolean isSending(){return msg.sendingState==World.SENDING&&!World.w.acked.contains(msg.id);} public boolean isOld(){return false;} public boolean isChatMember(){return false;} public TdApi.MessageTopic getMessageTopicId(){return msg.topicId;} public void markAsUnread(){} public void invalidateContentReceiver(long id,int k){}
    public long getChatId(){return msg.chatId;} public long getId(){return msg.id;} public boolean isOutgoing(){return msg.isOutgoing;} public void setUnread(long l){} public boolean isFirstUnread(){return false;} public void setShowUnreadBadge(boolean b){} public void mergeWith(TGMessage t,boolean b){} public void prepareLayout(){} public void restoreSwitchedBlocks(java.lang.Object b){} public void onDestroy(){destroyed++;} public void highlight(boolean b){} public boolean isSponsoredMessage(){return false;} public boolean isThreadHeader(){return false;} public void buildLayout(int w){} public MessageId toMessageId(){return new MessageId(msg.chatId,msg.id);} public TdApi.Message getMessage(){return msg;} public int getHeight(){return 100;} }
  public static class Controller { public void checkSwitchPm(TdApi.Message m){} public boolean canWriteMessages(){return true;} final Tdlib tdlib; public String status; public Controller(Tdlib t){tdlib=t;} public Tdlib tdlib(){return tdlib;} public boolean arePinnedMessages(){return false;} public boolean areScheduledOnly(){return false;} public boolean inPreviewMode(){return false;} public boolean isInForceTouchMode(){return false;} public void onKnownMessageCountChanged(long c,int n){} public void setHistoryLoading(boolean a,boolean b){status=a?"loading":null;} public void setHistoryLoadingError(){status="failed";}
    public TdApi.ForumTopic xgramTopicReadState(){ return World.w.topicState(); } }
  /** A chat of messages 10,20,...; every third one is of the topic. Some are stored, the rest only the server has. */
  public static class World { public static World w; public final ArrayList<TdApi.Message> all=new ArrayList<>(); public final ArrayList<Boolean> stored=new ArrayList<>(); public final Set<Integer> hidden=new HashSet<>(); public final TdApi.Chat chat=new TdApi.Chat();
    public Random rnd; public double refuse, fail; public int repeats; final Map<String,Long> refusedPages=new HashMap<>(); public String repeatInfo=""; public int maxWait=300; public final Map<Boolean,Long> until=new HashMap<>(); public final ArrayList<String> log=new ArrayList<>(); public MessagesManager mm; public String action=""; public Runnable onRepeat=()->{}, onLoop=()->{}; final Map<String,Integer> byItself=new HashMap<>(); public int ops; public boolean endFails, endIsRead; /* before it comes: stricter than TDLib, unless albums are completed (NEED_MEDIA_GROUP_MERGE_REQUESTS) */
    public static class Asked { public long at,from; public int offset; public boolean local,topic,refused,within; public String action; } public final ArrayList<Asked> asked=new ArrayList<>();
    public World(long seed){rnd=new Random(seed);}
    public TdApi.Message add(int sender,boolean isStored){ return add(sender,isStored,0,all.size()%3==0); }
    public TdApi.Message add(int sender,boolean isStored,long album,boolean inTopic){ TdApi.Message m=new TdApi.Message(); m.id=(all.size()+1)*10; m.sender=sender; m.mediaAlbumId=album; if(inTopic) m.topicId=new TdApi.MessageTopicForum(); all.add(m); stored.add(isStored); last(); return m; }
    // Own messages: on their way they have an identifier just after the last message, which others may pass. Pages have them, too.
    static final TdApi.MessageSendingState SENDING=new TdApi.MessageSendingState(TdApi.MessageSendingStatePending.CONSTRUCTOR), FAILED=new TdApi.MessageSendingState(72);
    // The server may acknowledge them first. Pages of the General topic don't have them.
    public boolean acks, isGeneral; public final Set<Long> acked=new HashSet<>(); public static final int SELF=9; public long busyUntil; public int answered, sends; public final ArrayList<TdApi.Message> pending=new ArrayList<>();
    void last(){ chat.lastMessage=null; for(int i=all.size()-1;i>=0&&chat.lastMessage==null;i--) if(!gone.contains(all.get(i).id)) chat.lastMessage=all.get(i); for(TdApi.Message p:pending) if(chat.lastMessage==null||p.id>chat.lastMessage.id) chat.lastMessage=p; }
    TdApi.Message own(long id,TdApi.MessageTopic topic,TdApi.MessageSendingState state,long album){ TdApi.Message m=new TdApi.Message(); m.id=id; m.mediaAlbumId=album; m.sender=SELF; m.isOutgoing=true; m.topicId=topic; m.sendingState=state; return m; }
    public boolean isFull(){ return free()%10>5; } // its next identifiers would be those of the server
    // A secret chat: all of it is stored, and there are no snapshots of it.
    public boolean secret; public int lag=40;
    // What the user does while a page is processed on TDLib's thread: the n-th time that comes by here outside of the lock.
    public Runnable during; public int duringAt; boolean onTdlib; static void middle(){ World w=World.w; if(w==null||!w.onTdlib||w.during==null||--w.duringAt>0||Thread.holdsLock(w.mm.lock())) return; Runnable r=w.during; w.during=null; w.onTdlib=false; flush(); Trace.p("  IN THE MIDDLE:"); if(w.rnd.nextBoolean()){ w.busyUntil=0; ui.addAll(late); late.clear(); flush(); } r.run(); flush(); w.onTdlib=true; }
    // The same page again and again, with nothing done in between.
    final Map<String,Integer> came=new HashMap<>(); void came(TdApi.History h,TdApi.Object answer,int ops){ if(answer instanceof TdApi.Error){ came.clear(); return; } String k=h.topic+"_"+h.from+"_"+h.offset+"_"+h.limit+"_"+h.onlyLocal+"_"+ops+"_"+all.size(); if(came.merge(k,1,Integer::sum)==4) onAgain.run(); } public Runnable onAgain=()->{};
    long free(){ long id=all.size()*10+1; for(TdApi.Message p:pending) id=Math.max(id,p.id+1); return id; }
    public void send(boolean inTopic,long after,boolean fails){ sends++; TdApi.Message p=pending(inTopic,0); looper.add(new Delayed(()->sent(p,fails),SystemClock.now+after,false)); }
    /** Its messages get identifiers that follow each other, but not always in the order they were in. */
    public void sendAlbum(boolean inTopic,int count,long after,boolean isShuffled,int failing){ sends++; ArrayList<TdApi.Message> album=new ArrayList<>(); for(int i=0;i<count;i++) album.add(pending(inTopic,-sends)); final TdApi.Message failed=failing<count?album.get(failing):null; if(isShuffled) Collections.shuffle(album,rnd); looper.add(new Delayed(()->{ for(TdApi.Message p:album) sent(p,p==failed); },SystemClock.now+after,false)); }
    TdApi.Message pending(boolean inTopic,long album){ TdApi.Message p=own(free(),inTopic?new TdApi.MessageTopicForum():null,SENDING,album); pending.add(p); last(); if(acks) looper.add(new Delayed(()->acked.add(p.id),SystemClock.now+1+rnd.nextInt(300),false)); mm.incoming(p); return p; }
    void sent(TdApi.Message p,boolean fails){ pending.remove(p); final TdApi.Message m; if(fails) pending.add(m=own(free(),p.topicId,FAILED,p.mediaAlbumId)); else { m=own((all.size()+1)*10,p.topicId,null,p.mediaAlbumId); all.add(m); stored.add(true); } last(); Trace.p("  "+(fails?"FAILED ":"SENT ")+p.id+" is "+m.id);
      if(mm.tdlib.listeners.global!=null){ if(fails) mm.tdlib.listeners.global.onMessageSendFailed(m,p.id,null); else mm.tdlib.listeners.global.onMessageSendSucceeded(m,p.id); } mm.sent(m,p.id,fails); }
    public final Set<Long> gone=new HashSet<>(); boolean is(int i,TdApi.History h){ TdApi.Message m=all.get(i); return !gone.contains(m.id)&&(!h.topic||m.topicId!=null); }
    public void delete(long id){ gone.add(id); last(); if(mm.tdlib.listeners.global!=null) mm.tdlib.listeners.global.onMessagesDeleted(100,new long[]{id}); mm.deleted(id); }
    public long lastTopicId(){ for(int i=all.size()-1;i>=0;i--) if(all.get(i).topicId!=null&&!gone.contains(all.get(i).id)) return all.get(i).id; return 0; }
    public TdApi.ForumTopic topicState(){ TdApi.ForumTopic t=new TdApi.ForumTopic(); t.lastReadInboxMessageId=chat.lastReadInboxMessageId; for(TdApi.Message m:all) if(m.topicId!=null&&!gone.contains(m.id)){ t.lastMessage=m; if(m.id>t.lastReadInboxMessageId) t.unreadCount++; } for(TdApi.Message p:pending) if(p.topicId!=null&&(t.lastMessage==null||p.id>t.lastMessage.id)) t.lastMessage=p; return t; }
    public long waitLeft(boolean topic){ return Math.max(0,until.getOrDefault(topic,0L)-SystemClock.now); }
    public List<Integer> page(TdApi.History h, boolean local){ ArrayList<Integer> r=new ArrayList<>(); int n=all.size(); int at=h.from==0?n:(int)((h.from+9)/10)-1; // index of from
      if(local&&(n==0||at<n&&!stored.get(at)&&at>=0)) return r; int newer=-h.offset, older=h.limit+h.offset; ArrayList<Integer> up=new ArrayList<>();
      for(int i=at;i<n&&up.size()<newer;i++){ if(gone.contains(all.get(i).id)) continue; if(local&&!stored.get(i)) break; if(!is(i,h)) continue; up.add(i);} Collections.reverse(up); r.addAll(up); int c=0;
      for(int i=at-1;i>=0&&c<older;i--){ if(gone.contains(all.get(i).id)) continue; if(local&&!stored.get(i)) break; if(!is(i,h)) continue; r.add(i); c++; } return r; }
    public void send(TdApi.History h, Client.ResultHandler handler){ Asked a=new Asked(); a.at=SystemClock.now; a.from=h.from; a.offset=h.offset; a.local=h.onlyLocal; a.topic=h.topic; a.action=action; asked.add(a);
      List<Integer> ids=h.topic?List.of():page(h,true); int n=all.size(); int at=h.from==0?n-1:(int)((h.from+9)/10)-1; int next=at+1; while(next<n&&gone.contains(all.get(next).id)) next++; final boolean gapAbove=!h.topic&&!h.onlyLocal&&h.offset<0&&next<n&&!stored.get(next);
      final boolean fromStored=!h.topic&&(h.onlyLocal||!ids.isEmpty()&&!gapAbove); final TdApi.Object answer; if(fromStored) answer=result(ids,h);
      else { long left=waitLeft(h.topic); if(left>0){ a.refused=a.within=true; Long u=refusedPages.get(h.topic+"_"+h.from+"_"+(h.offset==0)); if(u!=null&&u.equals(until.get(h.topic))){ repeats++; repeatInfo=(h.topic?"topic ":"")+(h.from==0?"END":h.offset==0?"above":h.offset==-19?"FIRST":h.offset==-99?"search/below":"below")+" after "+action; onRepeat.run(); if(byItself.merge(h.topic+"_"+h.from+"_"+h.offset+"_"+u+"_"+ops,1,Integer::sum)==3) onLoop.run(); } answer=new TdApi.Error(429,"Too Many Requests: retry after "+((left+999)/1000)); }
        else if(rnd.nextDouble()<fail) answer=new TdApi.Error(500,"Internal");
        else if(rnd.nextDouble()<refuse){ a.refused=true; int s=5+rnd.nextInt(maxWait); until.put(h.topic,SystemClock.now+s*1000L); answer=new TdApi.Error(429,"Too Many Requests: retry after "+s); }
        else { ids=page(h,false); if(!h.topic&&!ids.isEmpty()) for(int i=ids.get(ids.size()-1);i<=ids.get(0);i++) stored.set(i,true); answer=result(ids,h);} }
      if(a.refused) refusedPages.put(h.topic+"_"+h.from+"_"+(h.offset==0),until.get(h.topic));
      Trace.p("  ASK "+(h.topic?"topic ":"")+"from="+h.from+" offset="+h.offset+" limit="+h.limit+(h.onlyLocal?" local":"")+" -> "+(answer instanceof TdApi.Error?((TdApi.Error)answer).message+(a.within?" (WITHIN)":""):((TdApi.Messages)answer).messages.length+" messages"));

      // what came until the answer is in it: updates and answers keep their order
      final int asked=ops; final boolean early=endIsRead&&h.from==0&&!(answer instanceof TdApi.Error); looper.add(new Delayed(()->{ answered++; came(h,answer,asked); if(lags) busyUntil=Math.max(busyUntil,SystemClock.now+rnd.nextInt(lag)); onTdlib=true; handler.onResult(endFails&&h.from==0?new TdApi.Error(500,"Internal"):answer instanceof TdApi.Error||early?answer:result(page(h,fromStored&&(h.onlyLocal||!page(h,true).isEmpty())),h)); onTdlib=false; },SystemClock.now+20+rnd.nextInt(200),false)); }
    public boolean lags;
    TdApi.Messages result(List<Integer> ids,TdApi.History h){ ArrayList<TdApi.Message> m=new ArrayList<>(); for(int i:ids) m.add(all.get(i)); if(m.isEmpty()&&h.from!=0&&h.from<=all.size()*10) return new TdApi.Messages(new TdApi.Message[0]);
      long oldest=m.isEmpty()?0:m.get(m.size()-1).id, newest=m.isEmpty()?0:m.get(0).id; boolean end=true; for(int i=all.size()-1;i>=0&&all.get(i).id>newest;i--) end&=!is(i,h);
      for(TdApi.Message p:pending) if(!(h.topic&&isGeneral)&&(!h.topic||p.topicId!=null)&&p.id>oldest&&(h.offset==0?h.from==0||p.id<h.from:end||p.id<newest)) m.add(p); m.sort((a,b)->Long.compare(b.id,a.id)); return new TdApi.Messages(m.toArray(new TdApi.Message[0])); }
  }
}

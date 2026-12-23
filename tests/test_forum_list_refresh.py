"""The topic list, its request queue and its flood wait, all unchanged, against a small forum server.

Counts requests as well as the result: refreshes must neither lose a change nor flood the server.
Only TDLib, the Android clock and the classes that show or store a topic elsewhere are doubles.
"""
from pathlib import Path
import re
import unittest

from test_forum_navigation_counters import run_java

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "app/src/main/java/moe/kirao/mgx/topics"
CORE = ROOT / "vkryl/core/src/main/java/me/vkryl/core"

API = r"""
package org.drinkless.tdlib;
public class TdApi {
 public static class Object {public int getConstructor(){return 0;}}
 public static class Function<T extends Object> extends Object {}
 public static class Error extends Object {public int code;public String message;public Error(int c,String m){code=c;message=m;}}
 public static class MessageTopic extends Object {}
 public static class MessageTopicForum extends MessageTopic {public int forumTopicId;public MessageTopicForum(int id){forumTopicId=id;}}
 public static class MessageSendingState extends Object {}
 public static class MessageSendingStatePending extends MessageSendingState {}
 public static class MessageContent extends Object {}
 public static class Message extends Object {public long id,chatId;public int date,editDate;public boolean isOutgoing;public MessageTopic topicId;public Object schedulingState;public MessageSendingState sendingState;public MessageContent content=new MessageContent();
  public Message with(MessageContent c){Message m=new Message();m.id=id;m.chatId=chatId;m.date=date;m.isOutgoing=isOutgoing;m.topicId=topicId;m.content=c;return m;}}
 public static class ForumTopicIcon extends Object {public int color;public long customEmojiId;}
 public static class ForumTopicInfo extends Object {public long chatId;public int forumTopicId;public String name="t";public ForumTopicIcon icon;public boolean isGeneral,isHidden,isClosed;public ForumTopicInfo(long c,int i){chatId=c;forumTopicId=i;}}
 public static class DraftMessage extends Object {}
 public static class ChatNotificationSettings extends Object {public int muteFor;public boolean useDefaultMuteFor;}
 public static class ScopeNotificationSettings extends Object {}
 public static class NotificationSettingsScope extends Object {}
 public static class NotificationSettingsScopeGroupChats extends NotificationSettingsScope {public static final int CONSTRUCTOR=7;public int getConstructor(){return 7;}}
 public static class Chat extends Object {public long id,lastReadInboxMessageId;public int unreadCount;public boolean isMarkedAsUnread,viewAsTopics=true;}
 public static class UpdateForumTopic extends Object {public long chatId,lastReadInboxMessageId,lastReadOutboxMessageId;public int forumTopicId,unreadMentionCount,unreadReactionCount,unreadPollVoteCount;public boolean isPinned;public ChatNotificationSettings notificationSettings;public DraftMessage draftMessage;}
 public static class ForumTopic extends Object {public ForumTopicInfo info;public Message lastMessage;public long order,lastReadInboxMessageId,lastReadOutboxMessageId;public boolean isPinned;public int unreadCount,unreadMentionCount,unreadReactionCount,unreadPollVoteCount;public ChatNotificationSettings notificationSettings;public DraftMessage draftMessage;
 public ForumTopic(ForumTopicInfo i,Message m,long o,boolean p,int u,long read,long out,int mentions,int reactions,int polls,ChatNotificationSettings settings,DraftMessage draft){info=i;lastMessage=m;order=o;isPinned=p;unreadCount=u;lastReadInboxMessageId=read;lastReadOutboxMessageId=out;unreadMentionCount=mentions;unreadReactionCount=reactions;unreadPollVoteCount=polls;notificationSettings=settings;draftMessage=draft;}}
 public static class ForumTopics extends Object {public int totalCount,nextOffsetDate,nextOffsetForumTopicId;public long nextOffsetMessageId;public ForumTopic[] topics;public ForumTopics(int total,ForumTopic[] rows,int d,long m,int t){totalCount=total;topics=rows;nextOffsetDate=d;nextOffsetMessageId=m;nextOffsetForumTopicId=t;}}
 public static class GetForumTopic extends Function<ForumTopic> {public long chatId;public int forumTopicId;public GetForumTopic(long c,int t){chatId=c;forumTopicId=t;}}
 public static class GetForumTopics extends Function<ForumTopics> {public long chatId,offsetMessageId,iconCustomEmojiId;public int offsetDate,offsetForumTopicId,limit;public String query="";public boolean excludeOpen,excludeClosed;public GetForumTopics(long c,String q,long e,boolean xo,boolean xc,int d,long m,int t,int l){chatId=c;query=q;offsetDate=d;offsetMessageId=m;offsetForumTopicId=t;limit=l;}}
}
"""

TDLIB = r"""
package org.thunderdog.challegram.telegram;
import org.drinkless.tdlib.TdApi;import android.os.SystemClock;import java.util.*;
public class Tdlib {
 public interface ResultHandler<T extends TdApi.Object>{void onResult(T value,TdApi.Error error);}
 public static final class Clock {
  static class Job {long at,seq;Runnable task;Object token;}
  final ArrayList<Job> jobs=new ArrayList<>();long sequence;
  void add(Runnable r,Object token,long at){Job j=new Job();j.at=at;j.seq=sequence++;j.task=r;j.token=token;jobs.add(j);}
  public void post(Runnable r){add(r,null,SystemClock.now);}
  public void postDelayed(Runnable r,long ms){add(r,null,SystemClock.now+ms);}
  public void postAtTime(Runnable r,Object token,long at){add(r,token,at);}
  public void removeCallbacks(Runnable r){jobs.removeIf(j->j.task==r);}
  public void removeCallbacksAndMessages(Object token){jobs.removeIf(j->j.token==token);}
  public int size(){return jobs.size();}
  public void advance(long ms){long end=SystemClock.now+ms;int guard=0;while(true){Job next=null;for(Job j:jobs)if(j.at<=end&&(next==null||j.at<next.at||j.at==next.at&&j.seq<next.seq))next=j;if(next==null)break;if(++guard>100000)throw new AssertionError("busy loop");jobs.remove(next);SystemClock.now=Math.max(SystemClock.now,next.at);next.task.run();}SystemClock.now=end;}
 }
 public static class Call {public TdApi.Function<?> query;public ResultHandler<TdApi.Object> handler;public long at;}
 public static class Listeners {public int settings;public final ArrayList<ChatListener> chats=new ArrayList<>();public final ArrayList<MessageListener> messages=new ArrayList<>();
  public void subscribeToChatUpdates(long c,ChatListener o){chats.add(o);}public void unsubscribeFromChatUpdates(long c,ChatListener o){chats.remove(o);}
  public void subscribeToMessageUpdates(long c,MessageListener o){messages.add(o);}public void unsubscribeFromMessageUpdates(long c,MessageListener o){messages.remove(o);}
  public void subscribeToSettingsUpdates(Object o){settings++;}public void unsubscribeFromSettingsUpdates(Object o){settings--;}}
 public static final int CHAT_MARKED_AS_UNREAD=-1;public boolean isForum(long c){return true;}
 static int ids;final int id=ids++;final Listeners listeners=new Listeners();
 public final Clock clock=new Clock();public final ArrayList<Call> calls=new ArrayList<>();public java.util.function.Consumer<Call> server;
 public Clock ui(){return clock;}public int id(){return id;}public Listeners listeners(){return listeners;}
 public TdApi.Chat chat(long c){return new TdApi.Chat();}
 @SuppressWarnings("unchecked") public <T extends TdApi.Object> void send(TdApi.Function<T> q,ResultHandler<T> h){Call c=new Call();c.query=q;c.handler=(ResultHandler<TdApi.Object>)(ResultHandler<?>)h;c.at=SystemClock.now;calls.add(c);if(server!=null)server.accept(c);}
}
"""

HARNESS = r"""
package moe.kirao.mgx.topics;
import org.drinkless.tdlib.TdApi;import org.thunderdog.challegram.telegram.*;import android.os.SystemClock;import java.util.*;
public class ListHarness {
 static final long CHAT=-100;static int checks;
 static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
 static class Screen implements ForumTopicList.Listener {int loaded,more,mute,delayed;public void onFirstPageDelayed(ForumTopicList l){delayed++;}final List<int[]> moves=new ArrayList<>();
  public void onTopicsLoaded(ForumTopicList l){loaded++;}public void onLoadMoreAvailable(ForumTopicList l){more++;}public void onDefaultMuteChanged(ForumTopicList l){mute++;}
  public void onTopicMoved(ForumTopicList l,int a,int b){moves.add(new int[]{a,b});}}
 static class Forum {
  final Tdlib tdlib=new Tdlib();final TreeMap<Integer,TdApi.ForumTopic> topics=new TreeMap<>();long delay=100,nextMessage=1L<<30;TdApi.Error error;boolean hold;final List<Tdlib.Call> held=new ArrayList<>();
  int errorsLeft;boolean failLaterPagesOnly;
  Forum(int count,int unread){for(int i=1;i<=count;i++){TdApi.ForumTopic t=new TdApi.ForumTopic(new TdApi.ForumTopicInfo(CHAT,i+1),null,0,false,0,0,0,0,0,0,new TdApi.ChatNotificationSettings(),null);topics.put(i+1,t);
    message(i+1,false);t.lastReadInboxMessageId=t.lastMessage.id;t.unreadCount=0;}
   // the oldest are the unread ones
   for(int i=1;i<=unread;i++){TdApi.ForumTopic t=topics.get(i+1);t.unreadCount=3;t.lastReadInboxMessageId=0;}
   tdlib.server=c->{if(hold)held.add(c);else {TdApi.Object a=answer(c.query);boolean later=c.query instanceof TdApi.GetForumTopics&&((TdApi.GetForumTopics)c.query).offsetForumTopicId!=0;TdApi.Error e=error!=null&&errorsLeft>0&&(!failLaterPagesOnly||later)?error:null;if(e!=null)errorsLeft--;tdlib.clock.postDelayed(()->reply(c,e==null?a:null,e),delay);}};}
  void reply(Tdlib.Call c,TdApi.Object a,TdApi.Error e){c.handler.onResult(e==null&&a==null?null:a,e!=null?e:a==null?new TdApi.Error(404,"gone"):null);}
  TdApi.Message message(int topic,boolean out){TdApi.Message m=new TdApi.Message();m.id=nextMessage+=1<<20;m.date=(int)(nextMessage>>20);m.chatId=CHAT;m.isOutgoing=out;m.topicId=new TdApi.MessageTopicForum(topic);
   TdApi.ForumTopic t=topics.get(topic);t.lastMessage=m;t.order=((long)m.date<<32)+(m.id>>20);if(!out)t.unreadCount++;return m;}
  static TdApi.ForumTopic copy(TdApi.ForumTopic t){return ForumTopicCounters.copy(t);}
  List<TdApi.ForumTopic> sorted(){List<TdApi.ForumTopic> l=new ArrayList<>(topics.values());l.sort((a,b)->a.isPinned!=b.isPinned?(a.isPinned?-1:1):Long.compare(b.order,a.order));return l;}
  TdApi.Object answer(TdApi.Function<?> f){
   if(f instanceof TdApi.GetForumTopic){TdApi.ForumTopic t=topics.get(((TdApi.GetForumTopic)f).forumTopicId);return t==null?null:copy(t);}
   TdApi.GetForumTopics q=(TdApi.GetForumTopics)f;List<TdApi.ForumTopic> all=sorted();int from=0;
   if(q.offsetForumTopicId!=0){for(int i=0;i<all.size();i++)if(all.get(i).order<((long)q.offsetDate<<32)+(q.offsetMessageId>>20)){from=i;break;}else from=i+1;}
   int to=Math.min(all.size(),from+q.limit);TdApi.ForumTopic[] page=new TdApi.ForumTopic[to-from];for(int i=from;i<to;i++)page[i-from]=copy(all.get(i));
   TdApi.ForumTopic last=page.length>0&&to<all.size()?page[page.length-1]:null;
   return new TdApi.ForumTopics(all.size(),page,last!=null?last.lastMessage.date:0,last!=null?last.lastMessage.id:0,last!=null?last.info.forumTopicId:0);
  }
  int pages(){int n=0;for(Tdlib.Call c:tdlib.calls)if(c.query instanceof TdApi.GetForumTopics)n++;return n;}
  int singles(){return tdlib.calls.size()-pages();}
  void release(){hold=false;List<Tdlib.Call> l=new ArrayList<>(held);held.clear();for(Tdlib.Call c:l)reply(c,answer(c.query),null);}
 }
 static ForumTopicList open(Forum f,Screen s){ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();f.tdlib.clock.advance(1000);while(!l.isEndReached()){l.loadMore();f.tdlib.clock.advance(1000);}f.tdlib.clock.advance(60000);f.tdlib.calls.clear();s.moves.clear();return l;}
 static void same(Forum f,ForumTopicList l,String m){List<TdApi.ForumTopic> all=f.sorted();check(l.size()==all.size(),m+": size");for(int i=0;i<all.size();i++){TdApi.ForumTopic a=all.get(i),b=l.get(i);check(a.info.forumTopicId==b.info.forumTopicId,m+": place "+i);check(a.unreadCount==b.unreadCount&&a.lastMessage.id==b.lastMessage.id,m+": topic "+a.info.forumTopicId);}}

 /** Read elsewhere in part, without an update: only a refresh shows it. */
 static void changed(Forum f){for(TdApi.ForumTopic t:f.topics.values())if(t.unreadCount>0)t.unreadCount=2;}
 static void messages(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);
  for(int i=0;i<10;i++){TdApi.Message m=f.message(5,false);l.onNewMessage(m);f.tdlib.clock.advance(200);check(l.get(0).info.forumTopicId==5&&l.get(0).unreadCount==i+1&&l.get(0).lastMessage==m,"a new message shows at once, at the top");}
  check(f.tdlib.calls.isEmpty(),"without a request per message");
  f.tdlib.clock.advance(5000);check(f.tdlib.calls.size()==1,"what the update lacks is fetched once, requests "+f.tdlib.calls.size());same(f,l,"messages");
  // Several busy topics: never more than one page every three seconds.
  f.tdlib.calls.clear();for(int i=0;i<300;i++){l.onNewMessage(f.message(2+i%12,false));f.tdlib.clock.advance(100);}
  check(f.tdlib.calls.size()<=11,"30 s of a busy forum, requests "+f.tdlib.calls.size());f.tdlib.clock.advance(5000);same(f,l,"busy forum");
  // The answer on its way is older than the message.
  f.hold=true;l.onNewMessage(f.message(9,false));f.tdlib.clock.advance(3100);check(f.held.size()==1,"asked");TdApi.Object old=f.answer(f.held.get(0).query);
  TdApi.Message m=f.message(9,false);l.onNewMessage(m);f.tdlib.clock.advance(10);Tdlib.Call c=f.held.remove(0);f.hold=false;c.handler.onResult(old,null);f.tdlib.clock.advance(10);
  check(l.find(9).lastMessage.id==m.id&&l.find(9).unreadCount==f.topics.get(9).unreadCount,"an older answer doesn't undo a message shown meanwhile");
  f.tdlib.clock.advance(5000);same(f,l,"older answer");
  // Deleted while an answer is on its way: it doesn't come back.
  TdApi.Message before=f.topics.get(9).lastMessage;long order=f.topics.get(9).order;f.hold=true;m=f.message(9,false);l.onNewMessage(m);f.tdlib.clock.advance(3100);
  TdApi.Message later=f.message(9,false);l.onNewMessage(later);l.onMessagesDeleted(CHAT,new long[]{later.id});f.topics.get(9).lastMessage=m;f.topics.get(9).order=((long)m.date<<32)+(m.id>>20);f.topics.get(9).unreadCount--;
  f.release();f.tdlib.clock.advance(5000);same(f,l,"deleted");
  // An open chat shares the message object.
  TdApi.Message shown=l.find(9).lastMessage;TdApi.MessageContent content=shown.content,edited=new TdApi.MessageContent();l.onMessageContentChanged(CHAT,shown.id,edited);f.tdlib.clock.advance(1);
  check(l.find(9).lastMessage.content==edited&&shown.content==content,"an edit doesn't change the chat's own object");
 }
 static void reading(){
  Forum f=new Forum(60,40);Screen s=new Screen();ForumTopicList l=open(f,s);
  for(int i=0;i<60;i++){f.topics.get(2+i%40).unreadCount=1;l.onChatReadInbox(CHAT,1000+i,100-i,false);f.tdlib.clock.advance(200);}
  f.tdlib.clock.advance(4000);check(f.singles()==0&&f.pages()<=6,"12 s of reading in All, requests "+f.tdlib.calls.size());same(f,l,"reading");
  int n=f.tdlib.calls.size();l.onChatReadInbox(CHAT,1059,3,false);f.tdlib.clock.advance(5000);check(f.tdlib.calls.size()==n,"the same position again isn't a read");
 }
 static void returning(){
  Forum f=new Forum(450,300);Screen s=new Screen();ForumTopicList l=open(f,s);
  for(TdApi.ForumTopic t:f.topics.values())t.unreadCount=0;f.message(200,false);
  l.refreshOnReturn();f.tdlib.clock.advance(20000);
  check(f.singles()<=5&&f.pages()<=6,"300 unread topics below the first page, requests "+f.pages()+"+"+f.singles());same(f,l,"return");
  // Back again too early: later, once.
  f.tdlib.calls.clear();f.message(300,false);f.topics.get(300).unreadCount=2;f.tdlib.clock.advance(1000);l.refreshOnReturn();l.refreshOnReturn();f.tdlib.clock.advance(4000);
  int early=f.pages();f.tdlib.clock.advance(30000);check(early==0&&f.pages()>=1&&f.pages()<=2,"a throttled return is made up for once, pages "+early+", "+f.pages());same(f,l,"throttled return");
  f.tdlib.calls.clear();f.tdlib.clock.advance(120000);check(f.tdlib.calls.isEmpty(),"nothing by itself afterwards");
 }
 static void failures(){
  Forum f=new Forum(450,300);Screen s=new Screen();ForumTopicList l=open(f,s);
  for(TdApi.ForumTopic t:f.topics.values())t.unreadCount=0;
  f.error=new TdApi.Error(429,"Too Many Requests: retry after 30");f.errorsLeft=1;f.failLaterPagesOnly=true;l.refreshOnReturn();f.tdlib.clock.advance(20000);
  int asked=f.tdlib.calls.size();check(asked==2,"a flood wait on the second page stops the requests, "+asked);
  f.tdlib.clock.advance(60000);same(f,l,"flood wait below the first page");check(f.singles()<=5&&f.pages()<=9,"and goes on with pages, "+f.pages()+"+"+f.singles());
  // The first page fails: the throttle doesn't count it.
  f.tdlib.calls.clear();f.failLaterPagesOnly=false;f.error=new TdApi.Error(500,"offline");f.errorsLeft=2;f.message(77,false);l.refreshOnReturn();f.tdlib.clock.advance(40000);
  same(f,l,"failed return");check(f.pages()<=5,"with growing pauses, pages "+f.pages());
  // Offline for good: few requests, and the next return asks at once.
  f.tdlib.calls.clear();f.errorsLeft=100000;for(int i=0;i<12;i++)l.onNewMessage(f.message(2+i,false));f.tdlib.clock.advance(120000);int offline=f.tdlib.calls.size();check(offline<=8,"asks ever less, "+offline);
  l.refreshOnReturn();f.tdlib.clock.advance(600000);check(f.tdlib.calls.size()-offline<=20,"ten minutes offline, requests "+(f.tdlib.calls.size()-offline));
  f.errorsLeft=0;f.tdlib.clock.advance(61000);same(f,l,"back online");
 }
 // Only the pages below the first fail, for good. The first one that comes doesn't start the count over.
 static void laterPages(){
  Forum f=new Forum(450,300);Screen s=new Screen();ForumTopicList l=open(f,s);changed(f);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=1000000;f.failLaterPagesOnly=true;l.refreshOnReturn();
  f.tdlib.clock.advance(300000);int first=f.tdlib.calls.size();f.tdlib.clock.advance(300000);int all=f.tdlib.calls.size();
  check(first<=20&&all-first<=8,"a page that always fails is asked for ever less, "+first+", then "+(all-first));
  f.errorsLeft=0;f.tdlib.clock.advance(1000000);same(f,l,"once it works");
 }
 // As above while the user reads in "All": reading must not start the failing page over.
 static void readingWhileFailing(){
  Forum f=new Forum(450,300);Screen s=new Screen();ForumTopicList l=open(f,s);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=1000000;f.failLaterPagesOnly=true;
  for(int i=0;i<1500;i++){f.topics.get(2+i%300).unreadCount=1;l.onChatReadInbox(CHAT,1000+i,5000-i,false);f.tdlib.clock.advance(400);}
  check(f.tdlib.calls.size()<=30,"ten minutes of reading in All, requests "+f.tdlib.calls.size());
  f.errorsLeft=0;f.tdlib.clock.advance(1000000);same(f,l,"once it works again");
 }
 // The next page of the list itself fails, with the end of the list on the screen.
 static void nextPage(){
  Forum f=new Forum(450,0);Screen s=new Screen(){public void onLoadMoreAvailable(ForumTopicList l){l.loadMore();}};ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();f.tdlib.clock.advance(5000);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=1000000;f.failLaterPagesOnly=true;f.tdlib.calls.clear();l.loadMore();f.tdlib.clock.advance(600000);
  check(f.tdlib.calls.size()>=5&&f.tdlib.calls.size()<=15,"a next page that always fails, requests in ten minutes "+f.tdlib.calls.size());
  f.errorsLeft=0;f.tdlib.clock.advance(61000);check(l.size()>20,"goes on once it works");
  int n=f.tdlib.calls.size();f.errorsLeft=1;l.loadMore();f.tdlib.clock.advance(5500);check(f.tdlib.calls.size()==n+2,"and the next failure waits only five seconds again");
 }
 // Back at the list while its later pages pause: the first page comes, the next one fails again.
 static void returnInPause(){
  Forum f=new Forum(450,300);Screen s=new Screen();ForumTopicList l=open(f,s);changed(f);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=1000000;f.failLaterPagesOnly=true;l.refreshOnReturn();
  f.tdlib.clock.advance(30000);l.refreshOnReturn();f.tdlib.clock.advance(20000);
  f.errorsLeft=0;f.tdlib.clock.advance(120000);same(f,l,"after the pause a return fell into");
 }
 // The list asks for its next page once a minute by now. A flood wait of three seconds is one of three seconds.
 static void nextPageFlood(){
  Forum f=new Forum(450,0);Screen s=new Screen(){public void onLoadMoreAvailable(ForumTopicList l){l.loadMore();}};ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();f.tdlib.clock.advance(5000);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=5;f.failLaterPagesOnly=true;l.loadMore();while(f.errorsLeft>0)f.tdlib.clock.advance(1000);
  f.error=new TdApi.Error(429,"Too Many Requests: retry after 3");f.errorsLeft=1;int asked=f.tdlib.calls.size();while(f.errorsLeft>0)f.tdlib.clock.advance(1000);
  check(XgramTopicFlood.waitMs(f.tdlib)<=3000,"the account waits as long as the server asks, "+XgramTopicFlood.waitMs(f.tdlib));
  int n=f.tdlib.calls.size();f.tdlib.clock.advance(30000);check(f.tdlib.calls.size()==n,"the page itself keeps its longer pause");
  f.tdlib.clock.advance(31000);check(f.tdlib.calls.size()>n,"and comes after it");
 }
 static void firstPageRefused(){
  Forum f=new Forum(30,0);Screen s=new Screen();f.error=new TdApi.Error(400,"CHANNEL_FORUM_MISSING");f.errorsLeft=1000000;ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();f.tdlib.clock.advance(60000);
  check(f.tdlib.calls.size()==1&&s.loaded==1,"a refused first page isn't asked for again, "+f.tdlib.calls.size());
 }
 // A screen waiting for the first page to slide in is told when it can't come soon.
 static void firstPageDelayed(){
  Forum f=new Forum(30,0);Screen s=new Screen();f.error=new TdApi.Error(500,"internal");f.errorsLeft=1;ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();
  check(l.isLoading()&&!l.isLoaded(),"on its way");f.tdlib.clock.advance(150);check(s.delayed==1&&s.loaded==0&&!l.isLoading(),"told that the first page is delayed, "+s.delayed);
  f.tdlib.clock.advance(60000);check(l.isLoaded()&&!l.isLoading()&&s.loaded==1&&s.delayed==1,"and it comes by itself");
  f=new Forum(30,0);f.error=new TdApi.Error(429,"Too Many Requests: retry after 30");f.errorsLeft=1;s=new Screen();l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);l.loadMore();f.tdlib.clock.advance(150);
  check(s.delayed==1&&!l.isLoading(),"a flood wait");ForumTopicList other=new ForumTopicList(f.tdlib,CHAT-1);other.loadMore();check(!other.isLoading()&&!other.isLoaded(),"a list that has to wait for it isn't loading");
 }
 // After a failure nothing is asked for within five seconds, whatever changes meanwhile.
 static void pause(){
  Forum f=new Forum(450,0);Screen s=new Screen();ForumTopicList l=open(f,s);
  f.error=new TdApi.Error(500,"internal");f.errorsLeft=2;for(int i=0;i<8;i++)l.onNewMessage(f.message(2+i,false));
  for(int i=0;i<100;i++){l.onNewMessage(f.message(20,false));l.refreshTopics(new int[]{21});f.tdlib.clock.advance(200);}
  List<Long> at=new ArrayList<>();for(Tdlib.Call c:f.tdlib.calls)if(c.query instanceof TdApi.GetForumTopics)at.add(c.at);
  check(at.size()>=3&&at.get(1)-at.get(0)>=5000&&at.get(2)-at.get(1)>=5000,"a pause after each failure, "+at);
  f.tdlib.clock.advance(20000);same(f,l,"after the pauses");
 }
 // TDLib keeps a request while there is no network: it neither fails nor may be sent again.
 static void offline(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);
  f.hold=true;for(int i=0;i<12;i++){l.refreshTopics(new int[]{2+i});f.topics.get(2+i).unreadCount=7;}
  f.tdlib.clock.advance(60000);check(f.tdlib.calls.size()==1,"one request offline, "+f.tdlib.calls.size());
  f.release();f.tdlib.clock.advance(61000);same(f,l,"back online with the list on the screen");check(f.tdlib.calls.size()<=2,"with one more request, "+f.tdlib.calls.size());
 }
 static void permanent(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);f.error=new TdApi.Error(400,"Can't access the chat");f.errorsLeft=1000000;
  l.refreshOnReturn();f.tdlib.clock.advance(3600000);check(f.tdlib.calls.size()==1,"refused for good, requests "+f.tdlib.calls.size());
  f.errorsLeft=0;f.message(4,false);l.refreshOnReturn();f.tdlib.clock.advance(3000);same(f,l,"the next return asks");
 }
 // Told by TDLib right behind the answer: both wait on the UI thread, and the older one must not win.
 static void behind(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);
  f.hold=true;l.refreshTopics(new int[]{9});f.tdlib.clock.advance(400);Tdlib.Call c=f.held.remove(0);TdApi.Object old=f.answer(c.query);f.hold=false;
  c.handler.onResult(old,null);l.onNewMessage(f.message(9,false));f.tdlib.clock.advance(1);same(f,l,"a message right behind the answer");
  f.tdlib.clock.advance(20000);f.hold=true;l.refreshTopics(new int[]{9});f.tdlib.clock.advance(400);c=f.held.remove(0);old=f.answer(c.query);f.hold=false;
  c.handler.onResult(old,null);TdApi.ForumTopic t=f.topics.get(9);t.unreadCount=0;t.lastReadInboxMessageId=t.lastMessage.id;
  TdApi.UpdateForumTopic u=new TdApi.UpdateForumTopic();u.chatId=CHAT;u.forumTopicId=9;u.lastReadInboxMessageId=t.lastMessage.id;u.notificationSettings=t.notificationSettings;
  f.tdlib.ui().post(()->ForumRequests.onTopicUpdate(f.tdlib,u));l.onForumTopicUpdated(u);f.tdlib.clock.advance(1);same(f,l,"a read right behind the answer");
 }
 // A scheduled message has a date in the future: it is no message of the topic yet.
 static void scheduled(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);f.hold=true;l.refreshTopics(new int[]{9});f.tdlib.clock.advance(400);
  TdApi.Message m=new TdApi.Message();m.id=1L<<50;m.date=1800000000;m.chatId=CHAT;m.isOutgoing=true;m.topicId=new TdApi.MessageTopicForum(9);m.schedulingState=new TdApi.Object();
  l.onNewMessage(m);l.onMessageSendSucceeded(m,1);f.tdlib.clock.advance(1);f.release();f.tdlib.clock.advance(50);same(f,l,"scheduled");
  f.tdlib.clock.advance(5000);check(f.tdlib.calls.size()==1,"nothing to fetch for it, requests "+f.tdlib.calls.size());
 }
 // Reading through one topic, never up to its end.
 static void topicRead(){
  Forum f=new Forum(30,0);Screen s=new Screen();ForumTopicList l=open(f,s);for(int i=0;i<200;i++)l.onNewMessage(f.message(9,false));f.tdlib.clock.advance(20000);f.tdlib.calls.clear();
  TdApi.ForumTopic t=f.topics.get(9);long first=t.lastMessage.id-(200L<<20);
  for(int i=1;i<=150;i++){t.lastReadInboxMessageId=first+((long)i<<20);t.unreadCount=200-i;TdApi.UpdateForumTopic u=new TdApi.UpdateForumTopic();u.chatId=CHAT;u.forumTopicId=9;u.lastReadInboxMessageId=t.lastReadInboxMessageId;u.notificationSettings=t.notificationSettings;l.onForumTopicUpdated(u);f.tdlib.clock.advance(200);}
  check(f.tdlib.calls.size()<=15,"30 s of reading a topic, requests "+f.tdlib.calls.size());f.tdlib.clock.advance(3000);same(f,l,"reading a topic");
 }
 static void sharedPage(){
  // The first page loads for the screen while the same page is asked for by a refresh: the spinner ends.
  Forum f=new Forum(15,15);Screen s=new Screen();ForumTopicList l=new ForumTopicList(f.tdlib,CHAT);l.addListener(s);f.hold=true;l.loadMore();
  for(int i=0;i<8;i++)l.onNewMessage(f.message(2+i,false));f.tdlib.clock.advance(400);f.release();f.tdlib.clock.advance(5000);
  check(s.loaded>=1&&l.isLoaded()&&!l.canLoadMore(),"the page asked for twice still loads the list");same(f,l,"shared page");
 }
 static void pace(){
  Forum f=new Forum(300,0);Screen s=new Screen();ForumTopicList l=open(f,s);
  for(int i=0;i<4;i++){for(int j=0;j<5;j++)l.refreshTopics(new int[]{2+i*5+j});f.tdlib.clock.advance(400);}
  Map<Long,Integer> perSecond=new HashMap<>();f.tdlib.clock.advance(5000);
  for(int i=0;i<f.tdlib.calls.size();i++){long from=f.tdlib.calls.get(i).at;int n=0;for(Tdlib.Call c:f.tdlib.calls)if(c.at>=from&&c.at<from+1000)n++;check(n<=10,"single requests a second: "+n);}
  check(f.singles()==20,"each topic once");
 }
 static void released(){
  Forum f=new Forum(30,30);Screen s=new Screen();ForumTopicList l=open(f,s);
  l.onNotificationSettingsChanged(-7L,new TdApi.ChatNotificationSettings());f.tdlib.clock.advance(1);check(s.mute==0,"another chat's mute");
  l.onNotificationSettingsChanged(CHAT,new TdApi.ChatNotificationSettings());f.tdlib.clock.advance(1);check(s.mute==1,"this chat's mute, told once");
  l.refreshOnReturn();l.onChatReadInbox(CHAT,99,1,false);f.tdlib.clock.advance(50);l.removeListener(s);int n=f.tdlib.calls.size();
  f.tdlib.clock.advance(600000);check(f.tdlib.calls.size()==n&&f.tdlib.clock.size()==0,"a closed list is quiet");check(f.tdlib.listeners().settings==0,"and unsubscribed");
  ForumTopicList next=new ForumTopicList(f.tdlib,CHAT);Screen s2=new Screen();next.restoreFrom(l);next.addListener(s2);f.message(8,false);next.refreshOnReturn();f.tdlib.clock.advance(3000);same(f,next,"the next list makes up for it");
  // A topic deleted while no list was shown doesn't come back with the kept rows. One waiting for its second try is asked for.
  f.error=new TdApi.Error(500,"hiccup");f.errorsLeft=1;next.refreshTopics(new int[]{12});f.tdlib.clock.advance(1000);f.topics.get(12).unreadCount=9;next.removeListener(s2);
  ForumUnreadBadges.deleted=11;f.topics.remove(11);ForumTopicList third=new ForumTopicList(f.tdlib,CHAT);third.restoreFrom(next);third.addListener(new Screen());check(third.find(11)==null,"a deleted topic");
  third.refreshOnReturn();f.tdlib.clock.advance(3000);same(f,third,"unfinished single request");ForumUnreadBadges.deleted=0;
 }
 public static void main(String[] args){
  switch(args.length>0?args[0]:CASE){case "messages":messages();break;case "reading":reading();break;case "returning":returning();break;case "failures":failures();break;case "shared":sharedPage();break;case "pace":pace();break;case "released":released();break;case "laterPages":laterPages();break;case "pause":pause();break;case "offline":offline();break;case "permanent":permanent();break;case "readingWhileFailing":readingWhileFailing();break;case "nextPage":nextPage();break;case "returnInPause":returnInPause();break;case "nextPageFlood":nextPageFlood();break;case "firstPageRefused":firstPageRefused();break;case "firstPageDelayed":firstPageDelayed();break;case "behind":behind();break;case "scheduled":scheduled();break;case "topicRead":topicRead();break;default:throw new AssertionError();}
  System.out.println("Topic list refresh: "+checks+" checks passed");
 }
 static final String CASE="@CASE@";
}
"""

EMPTY_LISTENER = "package org.thunderdog.challegram.telegram;import org.drinkless.tdlib.TdApi;public interface %s {%s}"


def sources(case):
    files = {
        "org/drinkless/tdlib/TdApi.java": API,
        "org/thunderdog/challegram/telegram/Tdlib.java": TDLIB,
        "android/os/SystemClock.java": "package android.os;public class SystemClock {public static long now=1000000;public static long uptimeMillis(){return now;}}",
        "org/thunderdog/challegram/tool/UI.java": "package org.thunderdog.challegram.tool;public class UI {public static boolean inUiThread(){return true;}}",
        "tgx/td/Td.java": "package tgx.td;public class Td {public static boolean equalsTo(Object a,Object b){return a==b;}}",
        "me/vkryl/core/lambda/Destroyable.java": "package me.vkryl.core.lambda;public interface Destroyable {void performDestroy();}",
        "org/thunderdog/challegram/telegram/ChatListener.java": EMPTY_LISTENER % ("ChatListener",
            "default void onChatReadInbox(long c,long r,int u,boolean a){}default void onChatTopMessageChanged(long c,TdApi.Message m){}default void onForumTopicInfoChanged(TdApi.ForumTopicInfo i){}default void onForumTopicUpdated(TdApi.UpdateForumTopic u){}"),
        "org/thunderdog/challegram/telegram/MessageListener.java": EMPTY_LISTENER % ("MessageListener",
            "default void onNewMessage(TdApi.Message m){}default void onMessageSendSucceeded(TdApi.Message m,long o){}default void onMessageSendFailed(TdApi.Message m,long o,TdApi.Error e){}default void onMessageContentChanged(long c,long m,TdApi.MessageContent n){}default void onMessagesDeleted(long c,long[] m){}"),
        "org/thunderdog/challegram/telegram/NotificationSettingsListener.java": EMPTY_LISTENER % ("NotificationSettingsListener",
            "default void onNotificationSettingsChanged(long c,TdApi.ChatNotificationSettings s){}default void onNotificationSettingsChanged(TdApi.NotificationSettingsScope s,TdApi.ScopeNotificationSettings n){}"),
        "moe/kirao/mgx/topics/XgramForums.java": r"""package moe.kirao.mgx.topics;import org.drinkless.tdlib.TdApi;import org.thunderdog.challegram.telegram.Tdlib;
public class XgramForums {static final int GENERAL_TOPIC_ID=1;static TdApi.ForumTopic normalizeUnread(Tdlib t,TdApi.ForumTopic f){return f;}static boolean isTopicGone(TdApi.Error e){return e.code==404;}static boolean isPermanentError(TdApi.Error e){return e.code>=400&&e.code<500&&e.code!=420&&e.code!=429;}
 static boolean isInTopic(TdApi.Message m,int id){return ((TdApi.MessageTopicForum)m.topicId).forumTopicId==id;}
 static long retryAfterMs(TdApi.Error e,long fallback){return e.code==429?Math.max(fallback,1000L*Long.parseLong(e.message.replaceAll("\\D+",""))):fallback;}}""",
        "moe/kirao/mgx/topics/ForumUnreadBadges.java": "package moe.kirao.mgx.topics;import org.thunderdog.challegram.telegram.Tdlib;import org.drinkless.tdlib.TdApi;class ForumUnreadBadges {static final java.util.Map<Long,ForumTopicMemory> known=new java.util.HashMap<>();static ForumTopicMemory.Page rememberedTopics(Tdlib t,long c){return known.containsKey(c)?known.get(c).get():null;}static ForumTopicMemory.Page coveredTopics(Tdlib t,long c){return known.containsKey(c)?known.get(c).getCovered():null;}static void rememberTopics(Tdlib t,long c,ForumTopicMemory.Page p){known.computeIfAbsent(c,k->new ForumTopicMemory()).put(p);}static int deleted;static boolean isTopicDeleted(Tdlib t,long c,int id){return id==deleted;}static void onTopicLoaded(Tdlib t,long c,TdApi.ForumTopic f){}static void onTopicDeleted(Tdlib t,long c,int id){}}",
        "moe/kirao/mgx/topics/XgramTopicMute.java": "package moe.kirao.mgx.topics;class XgramTopicMute {static void onSettings(Object t,long c,Object f){}}",
        "moe/kirao/mgx/topics/XgramTopicReadOutbox.java": "package moe.kirao.mgx.topics;class XgramTopicReadOutbox {static void set(Object t,long c,Object f){}}",
        "moe/kirao/mgx/topics/ListHarness.java": HARNESS.replace("@CASE@", case),
    }
    for name in ("LongSparseArray", "SparseArrayCompat"):  # ReferenceUtils mentions them, the list doesn't
        files["androidx/collection/%s.java" % name] = "package androidx.collection;public class %s<E> {public E get(long k){return null;}public void put(long k,E v){}public void put(int k,E v){}public void remove(long k){}public void remove(int k){}public void delete(int k){}public int size(){return 0;}public E valueAt(int i){return null;}}" % name
    for name in ("NonNull", "Nullable", "UiThread", "Keep"):
        files["androidx/annotation/%s.java" % name] = "package androidx.annotation;public @interface %s {}" % name
    for name in ("ForumTopicList", "ForumTopicMemory", "ForumRequests", "ForumTopicSnapshotUpdates", "ForumTopicCounters", "XgramTopicFlood"):
        files["moe/kirao/mgx/topics/%s.java" % name] = (TOPICS / (name + ".java")).read_text(encoding="utf-8")
    for name in ("collection/IntList", "collection/IntSet", "collection/RawSet", "reference/ReferenceList", "reference/ReferenceCreator", "reference/ReferenceUtils", "lambda/RunnableData"):
        files["me/vkryl/core/%s.java" % name] = (CORE / (name + ".java")).read_text(encoding="utf-8")
    key = "moe/kirao/mgx/topics/ForumTopicList.java"
    # The real constructor takes every field of a message; the double has only those the list reads.
    files[key], count = re.subn(r"return new TdApi\.Message\(m\.id,.*?m\.chatInstance\);", "return m.with(content);", files[key], flags=re.S)
    assert count == 1
    return files


class ForumListRefreshTest(unittest.TestCase):
    def run_case(self, case, change=None, name="ForumTopicList"):
        files = sources(case)
        if change:
            key = "moe/kirao/mgx/topics/%s.java" % name
            self.assertEqual(files[key].count(change[0]), 1, change[0])
            files[key] = files[key].replace(*change)
        return run_java(files, "moe.kirao.mgx.topics.ListHarness")

    def passes(self, case):
        result = self.run_case(case)
        self.assertEqual(result.returncode, 0, result.stderr)

    def fails(self, case, message, change, name="ForumTopicList"):
        result = self.run_case(case, change, name)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_new_messages(self):
        self.passes("messages")

    def test_reading_in_all(self):
        self.passes("reading")

    def test_returning_to_many_unread_topics(self):
        self.passes("returning")

    def test_failures_and_flood_waits(self):
        self.passes("failures")

    def test_page_asked_for_twice(self):
        self.passes("shared")

    def test_single_requests_are_paced(self):
        self.passes("pace")

    def test_released_list(self):
        self.passes("released")

    def test_later_page_that_always_fails(self):
        self.passes("laterPages")

    def test_pause_after_a_failure(self):
        self.passes("pause")

    def test_offline_and_back(self):
        self.passes("offline")

    def test_permanent_error(self):
        self.passes("permanent")

    def test_update_right_behind_the_answer(self):
        self.passes("behind")

    def test_scheduled_message(self):
        self.passes("scheduled")

    def test_reading_one_topic(self):
        self.passes("topicRead")

    def test_reading_while_a_page_fails(self):
        self.passes("readingWhileFailing")

    def test_next_page_that_always_fails(self):
        self.passes("nextPage")

    def test_return_while_pages_pause(self):
        self.passes("returnInPause")

    def test_negative_topics_forgotten_in_a_pause(self):
        self.fails("returnInPause", "after the pause a return fell into", ("      resyncLater(pause, false);\n", ""))

    def test_flood_wait_after_failures(self):
        self.passes("nextPageFlood")

    def test_negative_own_pause_for_the_whole_account(self):
        self.fails("nextPageFlood", "as long as the server asks", ("Math.max(serverWait, 1000)", "Math.max(Math.max(serverWait, fallbackMs), 1000)"), "XgramTopicFlood")

    def test_refused_first_page(self):
        self.passes("firstPageRefused")

    def test_first_page_delayed(self):
        self.passes("firstPageDelayed")

    def test_negative_delayed_first_page_not_told(self):
        self.fails("firstPageDelayed", "told that the first page is delayed", ("            listener.onFirstPageDelayed(this);\n", ""))

    def test_negative_reading_starts_failing_pages_over(self):
        self.fails("readingWhileFailing", "reading in All", ("    if (pause > 0) {\n", "    if (false) {\n"))

    def test_negative_next_page_without_growing_pause(self):
        self.fails("nextPage", "a next page that always fails", ("<< Math.min(nextPageFailures++, 4)", "<< 0"))

    def test_negative_answer_applied_later(self):
        self.fails("behind", "right behind the answer", ("      refreshesRunning--;\n      if (error == null) {", "      if (topic != null) { final TdApi.ForumTopic t = topic; tdlib.ui().post(() -> putTopic(t)); return; }\n      if (error == null) {"))

    def test_negative_no_pause(self):
        self.fails("pause", "a pause after each failure", ("    refreshNotBefore = Math.max(refreshNotBefore, android.os.SystemClock.uptimeMillis() + delay);\n", ""))

    def test_negative_gives_up_on_screen(self):
        self.fails("offline", "back online with the list on the screen", ("      if (!XgramForums.isPermanentError(error)) {\n", "      if (false) {\n"))

    def test_negative_answer_replaces_newer_message(self):
        self.fails("messages", "an older answer doesn't undo", ("entry.updates.record(forumTopicId, message);", ""), "ForumRequests")

    def test_negative_failed_page_forgets_topics(self):
        self.fails("failures", "flood wait below the first page", ("""      refreshesRunning--;
      if (result == null) {
        refreshAgain(left, error);
        return;
      }
      for""", """      refreshesRunning--;
      if (result == null) {
        return;
      }
      for"""))

    def test_negative_throttled_return_is_lost(self):
        self.fails("returning", "a throttled return is made up for once", ("          resyncLater(wait, false);\n", ""))


if __name__ == "__main__":
    unittest.main()

"""A forum opens with the topics known of it: the real list, chat list badge, request queue and memory, and what the two
screens do with them, against the small forum server of test_forum_list_refresh."""
import unittest

from test_chat_open_latency import method
from test_forum_list_refresh import TOPICS, sources
from test_forum_navigation_counters import run_java

HARNESS = r"""
package moe.kirao.mgx.topics;
import org.drinkless.tdlib.TdApi;import org.thunderdog.challegram.telegram.*;import moe.kirao.mgx.topics.ListHarness.*;import java.util.*;
public class MemoryHarness {
 static final long CHAT=ListHarness.CHAT;static int checks;
 static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
 static class Row implements ForumUnreadBadges.Listener {public void onForumUnreadTopicsChanged(long c){}}
 /** For as long as the test runs: listeners are held weakly. */
 static final Row ROW=new Row();

 static String content(TdApi.ForumTopic t){return "unread "+t.unreadCount+", last "+(t.lastMessage==null?null:t.lastMessage.id+(t.lastMessage.sendingState!=null?" "+t.lastMessage.sendingState.getClass().getSimpleName():""))+(t.isPinned?", pinned ":", ")+t.info.name;}
 /** RecyclerView: shows what its adapter told it, which has to be what there is whenever it is laid out. A row isn't made again by itself. */
 static abstract class Rows {
  final ArrayList<Integer> shown=new ArrayList<>(),removed=new ArrayList<>();final Map<Integer,String> made=new HashMap<>();int visible=12,resets;
  /** Where it is scrolled to: the first row on screen and its top, rows being 10 high; and what is on screen since it was laid out. */
  int first,offset;final ArrayList<View> children=new ArrayList<>();
  void scrollTo(int p,int o){while(o>0&&p>0){p--;o-=10;}while(o<=-10){p++;o+=10;}first=p;offset=p==0&&o>0?0:o;}
  TGForumTopic rowOf(int id){return null;}
  int top(int id){for(View v:children)if(v instanceof ForumTopicView&&((ForumTopicView)v).row.getForumTopicId()==id)return v.top;return 9999;}
  abstract ArrayList<Integer> actual();abstract ForumTopicList topics();
  int getItemCount(){return actual().size();}
  void make(int id){if(id>0)made.put(id,content(topics().find(id)));}
  void notifyDataSetChanged(){resets++;shown.clear();shown.addAll(actual());for(int id:shown)make(id);first=Math.max(0,Math.min(first,shown.size()-1));}
  void notifyItemInserted(int i){int id=actual().get(i);shown.add(i,id);make(id);if(i<=first)first++;}void notifyItemRemoved(int i){removed.add(shown.remove(i));if(i<first)first--;}void notifyItemMoved(int a,int b){shown.add(b,shown.remove(a));if(a==first)first=b;else if(a<first&&b>=first)first--;else if(a>first&&b<=first)first++;}void notifyItemChanged(int i){make(actual().get(i));}
  void laidOut(){check(shown.equals(actual()),"the screen shows other rows than there are: "+shown+" "+actual());
   for(int id:shown)if(id>0){String now=content(topics().find(id));check(now.equals(made.get(id)),"a row shows what was: topic "+id+" "+made.get(id)+" is "+now);}
   for(View v:children)if(v instanceof ForumTopicView)((ForumTopicView)v).row.onScreen=false;children.clear();
   for(int p=first;p<shown.size()&&p<=first+visible;p++){TGForumTopic row=rowOf(shown.get(p));View v=row!=null?new ForumTopicView(row):new View();v.top=offset+(p-first)*10;if(row!=null)row.onScreen=true;children.add(v);}}
 }
 static class View {int top;}
 /** A row on screen counts up or down to a new number, unless told not to. It shows what the topic was when it was set. */
 static class TGForumTopic {static int counted;TdApi.ForumTopic topic;boolean onScreen,isViewAttached,shownPinned;long shownOrder;int number,currentWidth;String text;
  static class Views {void invalidate(){}}final Views currentViews=new Views();boolean iconMatches(TdApi.ForumTopicInfo i){return true;}void buildIcon(TdApi.ForumTopicInfo i){}void checkLayout(int w){}boolean needAnimateChanges(){return onScreen;}
  void setCounter(boolean animated){if(animated&&number!=topic.unreadCount)counted++;number=topic.unreadCount;text=content(topic);}
  TGForumTopic(Object context,long chat,TdApi.ForumTopic t){setTopic(t,false);}int getForumTopicId(){return topic.info.forumTopicId;}TdApi.ForumTopic getTopic(){return topic;}
  ROW_METHODS
 }
 static class ForumTopicView extends View {final TGForumTopic row;ForumTopicView(TGForumTopic r){row=r;}TGForumTopic getTopic(){return row;}void onTopicChanged(){}}
 static class RecyclerView {static final int SCROLL_STATE_IDLE=0,NO_POSITION=-1;}
 static class LinearLayoutManager {final Rows rows;LinearLayoutManager(Rows r){rows=r;}int getDecoratedTop(View v){return v.top;}int getPaddingTop(){return 0;}int findFirstVisibleItemPosition(){return rows.first;}View findViewByPosition(int p){return rows.children.get(p-rows.first);}void scrollToPositionWithOffset(int p,int o){rows.scrollTo(p,o);}}
 static class CustomRecyclerView {final Tdlib t;final Rows rows;final LinearLayoutManager manager;CustomRecyclerView(Tdlib t,Rows r){this.t=t;rows=r;manager=new LinearLayoutManager(r);}void post(Runnable r){t.clock.post(r);}
  int getChildCount(){return rows.children.size();}View getChildAt(int i){return rows.children.get(i);}int getScrollState(){return 0;}Object getLayoutManager(){return manager;}boolean canScrollVertically(int d){return rows.first>0||rows.offset<0;}boolean hasPendingAdapterUpdates(){return false;}}
 static class Base {boolean focused;boolean isFocused(){return focused;}void onActivityResume(){}void onFocus(){focused=true;}void onPrepareToShow(){}void onCleanAfterHide(){}}
 /** The topic list. */
 static class TopicsScreen extends Base implements ForumTopicList.Listener {
  static class Args {TdApi.Chat chat=new TdApi.Chat();}
  final Tdlib tdlib;final Args args=new Args();final TdApi.Chat chat=args.chat;ForumTopicList list;boolean listAttached,xgramFocusedOnce,slid,dragging;List<TdApi.ForumTopic> searchResults;final CustomRecyclerView recycler;
  final Map<Integer,TGForumTopic> rows=new HashMap<>();ForumTopicView findTopicView(int id){return null;}
  final Rows adapter=new Rows(){ForumTopicList topics(){return list;}TGForumTopic rowOf(int id){return rows.get(id);}void make(int id){if(id>0)made.put(id,rowFor(list.find(id)).text);}ArrayList<Integer> actual(){ArrayList<Integer> l=new ArrayList<>();if(searchResults!=null){for(TdApi.ForumTopic t:searchResults)l.add(t.info.forumTopicId);return l;}if(list==null)return l;for(int i=0;i<list.size();i++)l.add(list.get(i).info.forumTopicId);if(!list.isLoaded()||!list.isEndReached())l.add(-1);else if(l.isEmpty())l.add(-2);return l;}};
  TopicsScreen(Forum f){tdlib=f.tdlib;args.chat.id=CHAT;recycler=new CustomRecyclerView(tdlib,adapter);}
  Args getArgumentsStrict(){return args;}CustomRecyclerView getRecyclerView(){return recycler;}void executeScheduledAnimation(){slid=true;}void resumeSearch(){}void cancelSearchRequests(){}
  int findLastVisiblePosition(){return Math.min(adapter.first+adapter.visible,adapter.getItemCount()-1);}
  TOPICS_METHODS
  /** Attached to the screen: laid out with what is known; asks the server if that is nothing. Later on the way back. */
  TopicsScreen attach(){if(list==null){ensureLoadedList();adapter.notifyDataSetChanged();}else onPrepareToShow();adapter.laidOut();return this;}
  TopicsScreen focus(){onFocus();return settle();}
  TopicsScreen settle(){for(int i=0;i<600;i++){tdlib.clock.advance(100);adapter.laidOut();}return this;}
  void toEnd(){adapter.visible=100000;checkLoadMore();settle();check(list.isEndReached(),"to the end");}
  TopicsScreen close(){focused=false;releaseList();return this;}
 }
 static class Screen {static int dp(float v){return (int)v;}}
 /** The tabs over a chat. */
 static class TabsScreen implements ForumTopicList.Listener {
  static final int NO_POSITION=-1,TOPICS_OFFSET=2;final Tdlib tdlib;ForumTopicList list;boolean isListening,needScrollToSelected,canCreate;long chatId;int selectedTab=XgramForums.TAB_ALL,at=-1;
  class Manager {int findFirstCompletelyVisibleItemPosition(){return 0;}int findLastCompletelyVisibleItemPosition(){return 5;}int findLastVisibleItemPosition(){return Math.min(adapter.visible,adapter.getItemCount()-1);}void scrollToPositionWithOffset(int p,int o){at=p;}}
  final Manager manager=new Manager();void smoothScrollToPosition(int p){at=p;}
  final Rows adapter=new Rows(){ForumTopicList topics(){return list;}ArrayList<Integer> actual(){ArrayList<Integer> l=new ArrayList<>(List.of(-10,-11));for(int i=0;list!=null&&i<list.size();i++)l.add(list.get(i).info.forumTopicId);return l;}};
  TabsScreen(Forum f){tdlib=f.tdlib;}
  void post(Runnable r){tdlib.clock.post(r);}
  void setSelectedTab(int tab){selectedTab=tab;}
  TABS_METHODS
  TabsScreen show(int tab){TdApi.Chat c=new TdApi.Chat();c.id=CHAT;setChat(c,tab);adapter.laidOut();return this;}
  TabsScreen settle(){for(int i=0;i<600;i++){tdlib.clock.advance(100);adapter.laidOut();}return this;}
 }

 static TopicsScreen open(Forum f){return new TopicsScreen(f).attach();}
 /** A forum whose topic list was open before, all of it, with nothing left to do. */
 static Forum seen(int count){Forum f=new Forum(count,0);TopicsScreen s=open(f);s.focus();s.toEnd();s.close();f.tdlib.clock.advance(60000);f.tdlib.calls.clear();return f;}
 static void all(Forum f,java.util.function.Consumer<ChatListener> chats,java.util.function.Consumer<MessageListener> messages){
  if(chats!=null)for(ChatListener l:new ArrayList<>(f.tdlib.listeners().chats))chats.accept(l);if(messages!=null)for(MessageListener l:new ArrayList<>(f.tdlib.listeners().messages))messages.accept(l);f.tdlib.clock.advance(1);}
 static void unique(ForumTopicList l){Set<Integer> ids=new HashSet<>();for(int i=0;i<l.size();i++)check(ids.add(l.get(i).info.forumTopicId),"a topic twice");}
 static int laterPages(Forum f){int n=0;for(Tdlib.Call c:f.tdlib.calls)if(c.query instanceof TdApi.GetForumTopics&&((TdApi.GetForumTopics)c.query).offsetForumTopicId!=0)n++;return n;}
 static int asked(Forum f,int topic){int n=0;for(Tdlib.Call c:f.tdlib.calls)if(c.query instanceof TdApi.GetForumTopic&&((TdApi.GetForumTopic)c.query).forumTopicId==topic)n++;return n;}
 static TdApi.UpdateForumTopic update(Forum f,int topic){TdApi.ForumTopic t=f.topics.get(topic);TdApi.UpdateForumTopic u=new TdApi.UpdateForumTopic();u.chatId=CHAT;u.forumTopicId=topic;u.isPinned=t.isPinned;u.lastReadInboxMessageId=t.lastReadInboxMessageId;u.notificationSettings=t.notificationSettings;return u;}

 // The chat list shows the forum: its badge has loaded the first topics.
 static void badge(){
  Forum f=new Forum(60,0);f.topics.get(40).isPinned=true;ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);check(f.pages()==1,"the badge's page");
  TopicsScreen s=open(f);check(s.list.size()==ForumUnreadBadges.PAGE_SIZE&&!s.needAsynchronousAnimation(),"the topic list opens with the topics of the badge, "+s.list.size());
  check(s.list.get(0).info.forumTopicId==40&&s.list.pinnedTopicIds().length==1&&s.list.pinnedTopicIds()[0]==40,"the pinned one first");
  f.tdlib.clock.advance(5000);check(f.tdlib.calls.size()==1&&!s.list.isEndReached(),"without asking the server before it is in place");
  s.focus();check(!s.list.isRemembered()&&f.pages()==2&&laterPages(f)==0,"then the server is asked once, "+f.pages());check(s.adapter.resets==1,"rows that stay aren't laid out again");
  s.toEnd();unique(s.list);ListHarness.same(f,s.list,"all of it");
 }
 // Opened from a search or a link: no row in the chat list, nothing known the first time.
 static void closed(){
  Forum f=new Forum(60,0);TopicsScreen s=open(f);check(s.list.size()==0&&s.needAsynchronousAnimation(),"nothing known: it waits");f.tdlib.clock.advance(200);check(s.slid&&s.list.size()==20,"then slides in");
  s.focus();s.toEnd();s.close();f.tdlib.clock.advance(60000);f.tdlib.calls.clear();
  TdApi.Message m=f.message(30,false);all(f,null,x->x.onNewMessage(m));
  TdApi.MessageContent edited=new TdApi.MessageContent();TdApi.Message before=f.topics.get(20).lastMessage;f.topics.get(20).lastMessage=before.with(edited);all(f,null,x->x.onMessageContentChanged(CHAT,before.id,edited));
  TdApi.ForumTopicInfo renamed=new TdApi.ForumTopicInfo(CHAT,21);renamed.name="new";f.topics.get(21).info=renamed;all(f,x->x.onForumTopicInfoChanged(renamed),null);
  TdApi.Message second=f.message(22,false);all(f,null,x->x.onNewMessage(second));f.topics.get(22).unreadCount=0;f.topics.get(22).lastReadInboxMessageId=second.id;all(f,x->x.onForumTopicUpdated(update(f,22)),null);
  f.topics.remove(23);ForumUnreadBadges.onTopicDeleted(f.tdlib,CHAT,23);
  check(f.tdlib.calls.isEmpty(),"followed without requests");
  TopicsScreen again=open(f);ForumTopicList l=again.list;check(l!=s.list&&l.isLoaded()&&f.tdlib.calls.isEmpty(),"opened without a row, it opens with its topics again");
  check(l.find(30).lastMessage==m&&l.find(30).unreadCount==1&&l.get(1).info.forumTopicId==30,"a message that came while it was closed");
  check(l.find(20).lastMessage.content==edited,"an edited last message");check(l.find(21).info.name.equals("new"),"a renamed topic");
  check(l.find(22).unreadCount==0&&l.get(0).info.forumTopicId==22,"a topic read meanwhile");check(l.find(23)==null,"a deleted topic");
  ListHarness.same(f,l,"as the server has it, before asking");check(l.isEndReached(),"to the end");
  // What it couldn't know is there after the refresh.
  f.topics.get(25).unreadCount=9;again.focus();ListHarness.same(f,l,"refreshed once in place");check(f.tdlib.calls.size()==1,"with one page, "+f.tdlib.calls.size());
 }
 // Many topics were active meanwhile, which no update told: what is between the server's page and what was known isn't lost.
 static void gap(){
  Forum f=new Forum(100,0);ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);for(int i=2;i<27;i++)f.message(i,false);
  TopicsScreen s=open(f).focus();s.toEnd();unique(s.list);ListHarness.same(f,s.list,"after the badge's page");s.close();f.tdlib.clock.advance(60000);
  f=seen(250);for(int i=2;i<140;i++)f.message(i,false);s=open(f);check(s.list.size()==100,"a long list opens with its first topics, "+s.list.size());s.focus();check(f.pages()==1,"one page of them");s.toEnd();unique(s.list);ListHarness.same(f,s.list,"after a long list");
  // Others came to the end: more or less below the rows than before.
  f=seen(30);for(int i=0;i<5;i++){int id=40+i;f.topics.put(id,new TdApi.ForumTopic(new TdApi.ForumTopicInfo(CHAT,id),null,0,false,0,0,0,0,0,0,new TdApi.ChatNotificationSettings(),null));f.message(id,false);}
  s=open(f);check(s.list.isEndReached(),"no spinner below all topics");s.adapter.visible=3;s.focus();check(!s.list.isEndReached()&&s.list.size()==30,"more came");s.toEnd();ListHarness.same(f,s.list,"more topics");
  f=new Forum(25,0);ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);for(int i=2;i<9;i++)f.topics.remove(i);s=open(f);check(!s.list.isEndReached(),"more was known");s.focus();check(s.list.isEndReached(),"all there is now");ListHarness.same(f,s.list,"fewer topics");
 }
 // Deleted on another device, which TDLib doesn't tell.
 static void gone(){
  Forum f=seen(250);List<TdApi.ForumTopic> all=f.sorted();for(int i:new int[]{3,90,150})f.topics.remove(all.get(i).info.forumTopicId);
  TopicsScreen s=open(f).focus();check(s.list.find(all.get(3).info.forumTopicId)==null&&s.list.find(all.get(90).info.forumTopicId)==null,"a deleted topic stays in the list");check(f.singles()-asked(f,1)==2,"asked for by themselves, "+f.singles());
  s.toEnd();ListHarness.same(f,s.list,"without them");s.close();f.tdlib.clock.advance(60000);
  f=seen(120);all=f.sorted();for(int i=0;i<40;i++)f.topics.remove(all.get(i*2).info.forumTopicId);s=open(f).focus();check(f.singles()<=11,"many deleted: a few requests, "+f.singles());ListHarness.same(f,s.list,"many deleted");
  f=seen(30);f.topics.clear();s=open(f).focus();check(s.list.size()<=20&&s.list.isEndReached(),"nothing left");
 }
 // A message being sent when the list was closed.
 static TdApi.Message sending(Forum f,int topic,TopicsScreen s){TdApi.Message m=new TdApi.Message();m.id=f.nextMessage+1;m.date=(int)(f.nextMessage>>20);m.chatId=CHAT;m.isOutgoing=true;m.topicId=new TdApi.MessageTopicForum(topic);m.sendingState=new TdApi.MessageSendingStatePending();
  s.list.onNewMessage(m);f.tdlib.clock.advance(1);check(s.list.find(topic).lastMessage==m,"shown while it is sent");return m;}
 static void sending(){
  Forum f=seen(30);TopicsScreen s=open(f).focus();TdApi.Message m=sending(f,9,s);s.close();check(open(f).list.find(9).lastMessage==m,"still being sent");
  TdApi.Message failed=m.with(m.content);failed.id=m.id+1;failed.sendingState=new TdApi.MessageSendingState();all(f,null,x->x.onMessageSendFailed(failed,m.id,new TdApi.Error(400,"no")));
  f=seen(30);s=open(f).focus();TdApi.Message lost=sending(f,9,s);s.close();TdApi.Message lostNow=lost.with(lost.content);lostNow.id=lost.id+1;lostNow.sendingState=new TdApi.MessageSendingState();all(f,null,x->x.onMessageSendFailed(lostNow,lost.id,new TdApi.Error(400,"no")));
  s=open(f);check(s.list.find(9).lastMessage==lostNow,"a failed message isn't shown as being sent");s.focus();ListHarness.same(f,s.list,"after a failed message");
  TdApi.Message dropped=sending(f,9,s);s.close();all(f,null,x->x.onMessagesDeleted(CHAT,new long[]{dropped.id}));
  s=open(f);check(s.list.find(9).lastMessage==null,"a message deleted before it was sent isn't shown");s.focus();ListHarness.same(f,s.list,"after a dropped message");
  TdApi.Message sent=sending(f,9,s);s.close();TdApi.Message arrived=f.message(9,true);all(f,null,x->x.onMessageSendSucceeded(arrived,sent.id));
  s=open(f);check(s.list.find(9).lastMessage==arrived&&s.list.get(0).info.forumTopicId==9,"a sent message, at its place");s.focus();ListHarness.same(f,s.list,"after a sent message");
 }
 // The last message was deleted while the list was closed: it isn't shown again.
 static void deleted(){
  Forum f=seen(30);long last=f.topics.get(9).lastMessage.id;f.message(9,true);f.topics.get(9).lastMessage.id=last-1;all(f,null,x->x.onMessagesDeleted(CHAT,new long[]{5,last}));
  TopicsScreen s=open(f);check(s.list.find(9).lastMessage==null,"a deleted last message is shown again");s.focus();ListHarness.same(f,s.list,"what was before it");
  // The badge's page was on its way: it still has the message.
  f=new Forum(30,0);f.hold=true;ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1);TdApi.Object old=f.answer(f.held.get(0).query);long id=f.topics.get(29).lastMessage.id;all(f,null,x->x.onMessagesDeleted(CHAT,new long[]{id}));Tdlib.Call c=f.held.remove(0);f.hold=false;c.handler.onResult(old,null);f.tdlib.clock.advance(1);
  s=open(f);TdApi.ForumTopic t=s.list.find(29);check(t!=null&&(t.lastMessage==null||t.lastMessage.id!=id),"a deleted last message comes back with the badge's page");
 }
 // Covered by one of its topics, or the app in the background, while something happened to a last message.
 static void updated(Forum f,int topic){all(f,x->x.onForumTopicUpdated(update(f,topic)),null);}
 static void covered(){
  for(int how=0;how<3;how++)for(boolean tabs:new boolean[]{false,true}){
   Forum f=seen(30);TopicsScreen s=open(f).focus();TdApi.Message p=sending(f,9,s);TabsScreen t=new TabsScreen(f);if(tabs)t.show(9);s.close();if(tabs)t.settle().release();
   final TdApi.Message now=how==0?null:how==1?p.with(p.content):f.message(9,true);if(how==1){now.id=p.id+1;now.sendingState=new TdApi.MessageSendingState();}
   all(f,null,x->{if(now==null)x.onMessagesDeleted(CHAT,new long[]{p.id});else if(now.sendingState!=null)x.onMessageSendFailed(now,p.id,new TdApi.Error(400,"no"));else x.onMessageSendSucceeded(now,p.id);});
   ForumTopicList l=tabs?t.show(9).list:s.attach().list;check(l.find(9).lastMessage==now,"back on screen with a message that isn't being sent any more "+how);check(how!=2||l.get(0).info.forumTopicId==9,"at its place");
   if(tabs)t.settle().release();else s.focus().close();f.tdlib.clock.advance(60000);s=open(f).focus();s.toEnd();ListHarness.same(f,s.list,"later "+how);
  }
  Forum f=seen(30);TopicsScreen s=open(f).focus();TdApi.ForumTopic t=f.topics.get(9);long last=t.lastMessage.id;s.close();t.lastMessage=t.lastMessage.with(t.lastMessage.content);t.lastMessage.id=last-1;all(f,null,x->x.onMessagesDeleted(CHAT,new long[]{last}));
  s.attach();check(s.list.find(9).lastMessage==null,"a last message deleted meanwhile is shown on the way back");s.onFocus();s.close();s=open(f);check(s.list.find(9).lastMessage==null,"or remembered again");s.close();
  // The same just before it was closed or covered: the one before it wasn't fetched yet.
  for(boolean back:new boolean[]{false,true}){f=seen(30);s=open(f).focus();TdApi.ForumTopic y=f.topics.get(9);long now=y.lastMessage.id;y.lastMessage=y.lastMessage.with(y.lastMessage.content);y.lastMessage.id=now-1;all(f,null,z->z.onMessagesDeleted(CHAT,new long[]{now}));check(s.list.find(9).lastMessage!=null,"no gap on the screen");s.close();
   s=back?s.attach():open(f);check(s.list.find(9).lastMessage==null,"a last message deleted just before is remembered");s.close();}
  // The badge loaded its page meanwhile, without the topic: nothing tells what became of the message.
  f=seen(30);s=open(f).focus();sending(f,9,s);s.close();for(int left:new int[]{0,1})ForumUnreadBadges.rememberTopics(f.tdlib,CHAT,new ForumTopicMemory.Page(left==0?new TdApi.ForumTopic[0]:new TdApi.ForumTopic[]{f.topics.get(10)},new int[0],false));s.attach();check(s.list.size()==30&&s.list.find(9).lastMessage==null,"a message that may not be on its way");s.focus();ListHarness.same(f,s.list,"as the server has it");
  // Below the page that is asked for on the return.
  f=seen(250);s=open(f).focus();s.toEnd();int[] low={s.list.get(110).info.forumTopicId,s.list.get(200).info.forumTopicId};s.close();
  for(int id:low){TdApi.ForumTopic x=f.topics.get(id);long gone=x.lastMessage.id;x.lastMessage=x.lastMessage.with(x.lastMessage.content);x.lastMessage.id=gone-1;all(f,null,z->z.onMessagesDeleted(CHAT,new long[]{gone}));}
  f.tdlib.clock.advance(60000);f.tdlib.calls.clear();s.attach();check(s.list.size()==250&&s.list.find(low[0]).lastMessage==null&&s.list.find(low[1]).lastMessage==null,"one far below, deleted meanwhile, is shown on the way back");
  s.onFocus();s.close();s.attach();s.focus();check(s.list.find(low[0]).lastMessage!=null&&s.list.find(low[1]).lastMessage!=null,"far below too");ListHarness.same(f,s.list,"far below");check(asked(f,low[0])==1&&asked(f,low[1])==1&&f.pages()<=2,"each asked for once, "+f.pages());int before=f.tdlib.calls.size();s.close();f.tdlib.clock.advance(60000);s.attach().focus();check(f.tdlib.calls.size()==before+1,"and not each time");
  // Covered before the list could ask for one whose last message was just deleted.
  TdApi.ForumTopic far=f.topics.get(low[0]);long gone=far.lastMessage.id;far.lastMessage=far.lastMessage.with(far.lastMessage.content);far.lastMessage.id=gone-1;all(f,null,z->z.onMessagesDeleted(CHAT,new long[]{gone}));s.close();s.attach().focus();ListHarness.same(f,s.list,"asked for on the return");
  // Its refresh waits, as the last one was just now. Then many topics change at once, and the page for those comes first, without it.
  s.close();f=seen(250);s=open(f).focus();s.toEnd();int deep=s.list.get(200).info.forumTopicId;s.close();f.tdlib.clock.advance(60000);s.attach();s.onFocus();f.tdlib.clock.advance(1000);TdApi.ForumTopic w=f.topics.get(deep);long end=w.lastMessage.id;w.lastMessage=w.lastMessage.with(w.lastMessage.content);w.lastMessage.id=end-1;all(f,null,z->z.onMessagesDeleted(CHAT,new long[]{end}));
  s.close();s.attach();s.onFocus();int asked=f.pages();for(int i=0;i<8;i++){TdApi.Message n=f.message(2+i,false);all(f,null,x->x.onNewMessage(n));}s.settle();check(f.pages()>asked,"a page for the changed ones");check(s.list.find(deep).lastMessage!=null,"one far below isn't forgotten for them");ListHarness.same(f,s.list,"nor anything else");s.close();
  // The same with a topic far below that was read on another device, which nothing tells: the return wanted to ask for the unread ones.
  f=seen(250);int unread=f.sorted().get(200).info.forumTopicId;f.topics.get(unread).unreadCount=3;s=open(f).focus();s.toEnd();check(s.list.find(unread).unreadCount==3,"unread");s.close();f.tdlib.clock.advance(60000);s.attach();s.onFocus();f.tdlib.clock.advance(1000);
  s.close();f.topics.get(unread).unreadCount=0;s.attach();s.onFocus();int pages=f.pages();for(int i=0;i<8;i++){TdApi.Message n=f.message(2+i,false);all(f,null,x->x.onNewMessage(n));}s.settle();check(f.pages()==pages+1,"one page for both, "+(f.pages()-pages));check(s.list.find(unread).unreadCount==0,"a topic read elsewhere stays unread far below");ListHarness.same(f,s.list,"read elsewhere");s.close();
  // Many are unread far below. They are asked for with the first of the pages that follow each other then, not with each.
  f=seen(250);for(int i=0;i<60;i++)f.topics.get(f.sorted().get(150+i).info.forumTopicId).unreadCount=3;s=open(f).focus();s.toEnd();f.tdlib.clock.advance(60000);s.list.refreshOnReturn();f.tdlib.clock.advance(1000);s.list.refreshOnReturn();
  int start=f.pages();for(int k=0;k<4;k++){for(int i=0;i<8;i++){TdApi.Message n=f.message(2+i,false);all(f,null,x->x.onNewMessage(n));}f.tdlib.clock.advance(4500);}check(f.pages()-start<=7,"the unread ones are asked for with each page, "+(f.pages()-start));s.settle();ListHarness.same(f,s.list,"unread far below");
  // Read and pinned meanwhile.
  f=new Forum(30,0);f.topics.get(14).isPinned=true;s=open(f).focus();s.toEnd();s.close();f.topics.get(9).isPinned=true;f.message(12,false);TdApi.Message m=f.topics.get(12).lastMessage;updated(f,9);all(f,null,x->x.onNewMessage(m));s.attach();check(s.list.get(0).info.forumTopicId==9&&s.list.get(1).info.forumTopicId==14&&s.list.get(2).info.forumTopicId==12&&s.list.get(2).unreadCount==1,"as it is now, before asking");
 }
 // On the way back from a topic: what happened meanwhile is on the rows from the start of the slide, before the server is asked.
 static void back(){
  Forum f=seen(15);for(int i=0;i<3;i++)f.message(9,false);TopicsScreen s=open(f).focus();check(s.list.find(9).unreadCount==3,"unread");s.close();f.tdlib.calls.clear();
  TdApi.ForumTopic t=f.topics.get(9);t.unreadCount=0;t.lastReadInboxMessageId=t.lastMessage.id;updated(f,9);int counted=TGForumTopic.counted;check(s.adapter.top(9)<100,"on screen");s.attach();check(s.list.find(9).unreadCount==0&&s.adapter.made.get(9).startsWith("unread 0,"),"read");check(TGForumTopic.counted==counted,"a number counts down while the screen slides in");
  // The way back was cancelled: nothing goes on behind the topic.
  int followed=f.tdlib.listeners().chats.size();s.onCleanAfterHide();check(!s.listAttached&&f.tdlib.listeners().chats.size()==followed-1&&f.tdlib.calls.isEmpty(),"covered again");
  TdApi.ForumTopicInfo n=new TdApi.ForumTopicInfo(CHAT,16);n.name="renamed";f.topics.get(16).info=n;all(f,x->x.onForumTopicInfoChanged(n),null);TdApi.Message m=f.message(12,true);all(f,null,x->x.onNewMessage(m));s.attach();check(s.list.get(0).info.forumTopicId==12&&f.tdlib.calls.isEmpty(),"another at the top");s.focus().close();
  // Deleted from its profile: a row fewer than were laid out.
  f=seen(5);s=open(f).focus();s.close();f.topics.remove(3);ForumUnreadBadges.onTopicDeleted(f.tdlib,CHAT,3);ForumTopicList.onTopicDeleted(f.tdlib,CHAT,3);s.attach();check(s.list.size()==4,"without it");s.focus().close();
  // Another screen of the forum has a shorter list.
  f=seen(120);s=open(f).focus();s.toEnd();s.close();TopicsScreen o=open(f).focus();s.attach();check(s.list==o.list,"the same list");s.focus();s.close();o.close();
  // The app comes back from the background without a way back; with a search on the screen its results stay.
  s.onFocus();s.adapter.laidOut();s.close();s.searchResults=new ArrayList<>();int resets=s.adapter.resets;s.onPrepareToShow();check(s.adapter.resets==resets,"the results of a search");s.close();
 }
 // The place on the screen: that of the topics there, whatever came in above them.
 static void place(){
  Forum f=seen(60);TopicsScreen s=open(f).focus();s.adapter.scrollTo(20,-4);s.adapter.laidOut();int first=s.list.get(20).info.forumTopicId,second=s.list.get(21).info.forumTopicId,low=s.list.get(40).info.forumTopicId;check(s.adapter.top(first)==-4&&s.adapter.top(second)==6,"scrolled");s.close();
  TdApi.Message a=f.message(low,false);all(f,null,x->x.onNewMessage(a));s.attach();check(s.list.get(0).info.forumTopicId==low&&s.adapter.top(first)==-4,"another topic came in at the top: the ones on screen stay there, "+s.adapter.top(first));s.onCleanAfterHide();
  TdApi.Message b=f.message(first,false);all(f,null,x->x.onNewMessage(b));s.attach();check(s.list.get(0).info.forumTopicId==first&&s.adapter.top(second)==6,"the first one on screen moved itself: the next one stays, "+s.adapter.top(second));
  s.focus();s.adapter.scrollTo(0,0);s.adapter.laidOut();s.close();TdApi.Message c=f.message(s.list.get(30).info.forumTopicId,false);all(f,null,x->x.onNewMessage(c));s.attach();check(s.adapter.first==0&&s.adapter.offset==0,"at the top it stays at the top");s.focus();ListHarness.same(f,s.list,"afterwards");s.close();
  // A row that RecyclerView keeps just below the screen comes in with the numbers it has now.
  f=seen(60);s=open(f).focus();int below=s.list.get(14).info.forumTopicId;s.rows.get(below).onScreen=true;s.close();TdApi.Message d=f.message(below,false);all(f,null,x->x.onNewMessage(d));int counted=TGForumTopic.counted;s.attach();
  check(s.list.get(0).info.forumTopicId==below&&TGForumTopic.counted==counted,"a row that comes in counts up while the screen slides in");s.focus().close();
  // The tabs over a topic keep the same list going: it changes the topics this screen has, in place.
  for(int k=0;k<2;k++){f=seen(60);s=open(f).focus();s.adapter.scrollTo(20,-4);s.adapter.laidOut();first=s.list.get(20).info.forumTopicId;second=s.list.get(21).info.forumTopicId;TabsScreen t=new TabsScreen(f).show(5);check(t.list==s.list,"shared");f.tdlib.clock.advance(200);s.adapter.notifyDataSetChanged();s.adapter.laidOut();s.close();
   TdApi.ForumTopic same=s.list.find(first);if(k==0){TdApi.Message m=f.message(first,false);all(f,null,x->x.onNewMessage(m));}else{f.topics.get(first).isPinned=true;updated(f,first);}check(s.list.find(first)==same,"in place");
   s.attach();check(s.list.get(0).info.forumTopicId==first&&s.adapter.top(second)==6,"the list jumps when another screen changed it, "+s.adapter.top(second));s.focus();ListHarness.same(f,s.list,"shared");s.close();t.release();}
 }
 // Gestures back, cancelled or not: the server is asked once the list is in front, and not more often because of them.
 static void gestures(){
  Forum f=new Forum(30,0);f.hold=true;TopicsScreen s=open(f);check(f.pages()==1,"asked when it opens");s.close();f.release();f.tdlib.clock.advance(1000);f.tdlib.calls.clear();
  for(int i=0;i<3;i++){s.attach();f.tdlib.clock.advance(100);s.onCleanAfterHide();}check(f.tdlib.calls.isEmpty(),"a gesture back asks for the topics, "+f.tdlib.calls.size());s.attach().focus();check(s.list.size()==20,"in front it does");s.close();
  f=seen(15);s=open(f).focus();s.close();s.attach();s.onFocus();f.tdlib.clock.advance(500);int pages=f.pages();
  for(int i=0;i<5;i++){s.close();s.attach();s.onCleanAfterHide();s.attach();s.onFocus();f.tdlib.clock.advance(300);}check(f.pages()==pages,"asked again within five seconds, "+(f.pages()-pages));f.tdlib.clock.advance(6000);check(f.pages()==pages+1,"but then, once, "+(f.pages()-pages));
  f.tdlib.clock.advance(8000);check(!s.list.resyncFirstPage(),"on screen it is asked for every thirty seconds again");s.settle().close();
  // Short visits, each with a new message, whose missing parts are still to be fetched when it ends.
  s.attach();s.onFocus();f.tdlib.clock.advance(500);pages=f.pages();for(int i=0;i<8;i++){TdApi.Message m=f.message(2+i,false);all(f,null,x->x.onNewMessage(m));f.tdlib.clock.advance(400);s.close();s.attach();s.onFocus();}
  check(f.pages()==pages,"each short visit asks for the first page, "+(f.pages()-pages));f.tdlib.clock.advance(6000);check(f.pages()==pages+1,"once, "+(f.pages()-pages));s.adapter.laidOut();ListHarness.same(f,s.list,"after short visits");s.settle().close();
  // Short visits for a minute, with many unread topics: they come with the first page, which isn't asked for more often.
  for(int i=0;i<8;i++)f.message(2+i,false);f.tdlib.clock.advance(60000);pages=f.pages();for(int i=0;i<17;i++){s.attach();s.onFocus();f.tdlib.clock.advance(3500);s.close();}check(f.pages()-pages<=13,"the unread topics are asked for in between, "+(f.pages()-pages));f.tdlib.clock.advance(60000);
  // Many topics changed right after a return: the page that brings them all is the refresh.
  s.attach();s.onFocus();f.tdlib.clock.advance(500);s.close();s.attach();s.onFocus();pages=f.pages();for(int i=0;i<8;i++){TdApi.Message m=f.message(2+i,false);all(f,null,x->x.onNewMessage(m));}f.tdlib.clock.advance(20000);check(f.pages()==pages+1,"one page for all of it, "+(f.pages()-pages));check(!s.list.resyncFirstPage(),"which counts as any refresh");s.settle().close();
  // Near the end of what is loaded, with a page that failed: nothing is asked for before the list is in front.
  f=new Forum(60,0);s=open(f).focus();s.adapter.visible=100000;f.error=new TdApi.Error(500,"no");f.errorsLeft=1;s.checkLoadMore();f.tdlib.clock.advance(100);check(s.list.size()==20,"failed");s.close();f.tdlib.calls.clear();
  for(int i=0;i<3;i++){s.attach();s.checkLoadMore();f.tdlib.clock.advance(9000);s.onCleanAfterHide();}check(f.tdlib.calls.isEmpty(),"a gesture back asks for the next page, "+f.tdlib.calls.size());s.attach().focus();check(s.list.isEndReached(),"in front it does");s.close();
  // The app was in the background before the first page came.
  f=new Forum(30,0);f.hold=true;s=open(f);s.onFocus();s.releaseList();f.tdlib.clock.advance(1000);f.hold=false;f.release();s.onActivityResume();s.adapter.laidOut();s.settle();check(s.list.size()==20,"empty for good after the background, "+s.list.size());s.close();
 }
 // The next page was on its way or had failed when the screen was covered: it still comes, without a scroll.
 static void ends(){
  for(boolean failed:new boolean[]{false,true})for(int screen=0;screen<3;screen++){
   Forum f=new Forum(60,0);String when=(failed?"failed":"on its way")+", screen "+screen;TopicsScreen s=null;TabsScreen t=null;ForumTopicList l;
   if(screen<2){s=open(f).focus();l=s.list;s.adapter.visible=100000;}else{t=new TabsScreen(f).show(5).settle();l=t.list;t.adapter.visible=100000;}
   check(l.size()==20&&!l.isEndReached(),"more to come, "+when);if(failed){f.error=new TdApi.Error(500,"no");f.errorsLeft=1;}else f.hold=true;
   if(s!=null)s.checkLoadMore();else t.checkLoadMore();f.tdlib.clock.advance(100);check(l.isLoading()!=failed&&l.size()==20,"asked for, "+when);if(screen==0)s.close();else if(screen==1)s.releaseList();else t.release();f.hold=false;f.release();
   if(screen==0)s.attach().focus();else if(screen==1){s.onActivityResume();s.adapter.laidOut();s.settle();}else t.show(5).settle();l=s!=null?s.list:t.list;check(l.isEndReached()&&l.size()==60,"the end of the list waits for good, "+when+", "+l.size());ListHarness.same(f,l,when);
  }
  Forum f=new Forum(60,0);TopicsScreen s=open(f);s.adapter.visible=100000;s.searchResults=new ArrayList<>();s.adapter.notifyDataSetChanged();s.focus();s.checkLoadMore();s.settle();check(s.list.size()==20&&f.pages()==1,"nothing more is asked for behind a search, "+s.list.size());s.setSearchResults(null);s.settle();check(s.list.isEndReached(),"but after it");s.close();
  // Refused, but only once: the next return asks again, so the end of the list doesn't wait for good.
  for(int screen=0;screen<2;screen++){
   f=new Forum(60,0);TabsScreen t=null;if(screen==0){s=open(f).focus();s.adapter.visible=100000;}else{t=new TabsScreen(f).show(5).settle();t.adapter.visible=100000;}
   f.error=new TdApi.Error(403,"no");f.errorsLeft=1;if(screen==0)s.checkLoadMore();else t.checkLoadMore();f.tdlib.clock.advance(60000);check((screen==0?s.list:t.list).size()==20&&f.errorsLeft==0,"refused");
   if(screen==0)s.close().attach().focus();else{t.release();t.show(5).settle();}check((screen==0?s.list:t.list).isEndReached(),"a refused page is never asked for again, screen "+screen);
  }
 }
 // The first page was refused, a message brought a row; then another screen of the forum opens over the first one.
 static void refused(){
  Forum f=new Forum(30,0);f.error=new TdApi.Error(403,"no");f.errorsLeft=1;TopicsScreen s=open(f).focus();check(s.list.size()==0&&s.list.isEndReached(),"refused");
  new TabsScreen(f).show(9);s.adapter.laidOut();check(s.adapter.shown.equals(List.of(-1)),"both wait for the topics");s.settle();check(s.list.size()==20,"and get them");
  f=new Forum(30,0);f.error=new TdApi.Error(403,"no");f.errorsLeft=1;s=open(f).focus();TdApi.Message m=f.message(9,false);all(f,null,x->x.onNewMessage(m));s.settle();check(s.list.size()==1,"a row with a message, "+s.list.size());
  ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);TabsScreen t=new TabsScreen(f).show(9);unique(t.list);check(t.list==s.list&&t.list.size()==20,"the topics of the badge, "+t.list.size());s.adapter.laidOut();
  t.settle();s.adapter.laidOut();t.adapter.visible=100000;t.checkLoadMore();t.settle();ListHarness.same(f,t.list,"all of them");
 }
 // Pinned or unpinned while the list was closed.
 static void pins(){
  Forum f=new Forum(30,0);f.topics.get(9).isPinned=true;TopicsScreen s=open(f).focus();s.toEnd();s.close();f.topics.get(12).isPinned=true;updated(f,12);
  s=open(f);check(s.list.get(0).info.forumTopicId==12&&s.list.get(1).info.forumTopicId==9&&Arrays.equals(s.list.pinnedTopicIds(),new int[]{12,9}),"a pinned topic goes on top of the others, "+Arrays.toString(s.list.pinnedTopicIds()));s.close();
  f.topics.get(9).isPinned=false;updated(f,9);s=open(f);check(s.list.get(0).info.forumTopicId==12&&s.list.get(1).info.forumTopicId==31&&Arrays.equals(s.list.pinnedTopicIds(),new int[]{12}),"an unpinned one goes back to its place");s.focus();ListHarness.same(f,s.list,"as the server has them");
  // One that isn't among the topics known.
  f=new Forum(60,0);ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);f.topics.get(9).isPinned=f.topics.get(55).isPinned=true;updated(f,9);updated(f,55);
  check(Arrays.equals(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).pinnedTopicIds(),new int[]{55,9}),"its place is known");f.topics.get(9).isPinned=false;updated(f,9);
  check(Arrays.equals(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).pinnedTopicIds(),new int[]{55}),"until it is unpinned");
 }
 // The server doesn't answer: what is known stays, and nothing is taken for what is below it.
 static void offline(){
  Forum f=seen(150);for(int i=2;i<40;i++)f.message(i,false);f.error=new TdApi.Error(500,"no");f.errorsLeft=3;TopicsScreen s=open(f);s.onFocus();f.tdlib.clock.advance(3000);s.adapter.visible=1000;s.checkLoadMore();s.adapter.laidOut();
  check(s.list.size()==100&&s.list.isRemembered()&&f.pages()==1,"rows stay, and no page below them is asked for: "+f.pages());s.settle();check(!s.list.isRemembered(),"asked again by itself");s.toEnd();ListHarness.same(f,s.list,"back online");s.close();
  // Covered by a topic before the answer: the same on the way back.
  f=seen(150);for(int i=2;i<40;i++)f.message(i,false);f.hold=true;s=open(f);s.onFocus();f.tdlib.clock.advance(100);s.close();s.attach();check(s.list.size()==100&&s.list.isRemembered(),"rows stay on the way back");
  s.onFocus();f.release();s.settle();check(f.pages()<=2&&!s.list.isRemembered(),"then they are asked for, "+f.pages());s.toEnd();unique(s.list);ListHarness.same(f,s.list,"after the way back");s.close();
  // Refused for good: no spinner below the rows, and the next time may be different.
  f=seen(150);f.error=new TdApi.Error(403,"no");f.errorsLeft=1;s=open(f);check(!s.list.isEndReached(),"more is below");s.focus();check(s.list.size()==100&&s.list.isEndReached()&&f.pages()==1,"refused: nothing more comes");
  s.focus();check(!s.list.isRemembered()&&!s.list.isEndReached(),"asked again on the next return");s.toEnd();ListHarness.same(f,s.list,"after a refusal");
  // The server asks to wait.
  f=seen(30);TopicsScreen busy=open(f);f.error=new TdApi.Error(429,"retry after 20");f.errorsLeft=1;busy.onFocus();f.tdlib.clock.advance(10000);check(f.tdlib.calls.size()==1,"nothing is asked for in a flood wait");busy.onFocus();f.tdlib.clock.advance(5000);check(f.tdlib.calls.size()==1,"nor on a return");busy.settle();check(!busy.list.isRemembered(),"but after it");
 }
 // Its topics change in place: neither a second list nor what is remembered may see that.
 static void copies(){
  Forum f=seen(30);ForumTopicList a=new ForumTopicList(f.tdlib,CHAT);a.restoreRemembered();ForumTopicList b=new ForumTopicList(f.tdlib,CHAT);b.restoreRemembered();
  for(int i=0;i<30;i++)check(a.get(i)!=b.get(i),"two lists share a topic");
  TdApi.Message m=f.message(9,false);a.onNewMessage(m);a.onNewMessage(f.message(9,false));f.tdlib.clock.advance(1);check(a.find(9).unreadCount==2&&b.find(9).unreadCount==0&&ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics.length==30,"counted in one list only");
  for(TdApi.ForumTopic t:ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics)check(t.info.forumTopicId!=9||t.unreadCount==0,"counted in the memory");
 }
 static void bounds(){
  Forum f=seen(250);check(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics.length==100,"more than one answer can confirm is kept");
  // A list opened with those above is closed: what is below them stays known for the list that has it.
  TopicsScreen s=open(f).focus();s.toEnd();s.close();int low=s.list.get(200).info.forumTopicId;TdApi.ForumTopic x=f.topics.get(low);long gone=x.lastMessage.id;x.lastMessage=x.lastMessage.with(x.lastMessage.content);x.lastMessage.id=gone-1;all(f,null,z->z.onMessagesDeleted(CHAT,new long[]{gone}));
  TdApi.ForumTopicInfo n=new TdApi.ForumTopicInfo(CHAT,low);n.name="renamed";x.info=n;all(f,z->z.onForumTopicInfoChanged(n),null);TopicsScreen o=open(f).focus();check(o.list.size()==100,"the first ones");o.close();f.tdlib.clock.advance(60000);
  s.attach();check(s.list.size()==250&&s.list.find(low).lastMessage==null&&s.list.find(low).info.name.equals("renamed"),"another list of the forum shortened what is known");s.focus();ListHarness.same(f,s.list,"all of it");s.close();
  ForumUnreadBadges.rememberTopics(f.tdlib,CHAT,new ForumTopicMemory.Page(Arrays.copyOf(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics,20),new int[0],false));check(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics.length==20&&ForumUnreadBadges.coveredTopics(f.tdlib,CHAT).topics.length==250,"a list that opens has the page only");
  ForumUnreadBadges.rememberTopics(f.tdlib,CHAT,new ForumTopicMemory.Page(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT).topics,new int[0],true));check(ForumUnreadBadges.coveredTopics(f.tdlib,CHAT).topics.length==20,"all there are");
  // Forums without a row are followed too, but not without end.
  f=new Forum(3,0);for(int i=1;i<=80;i++)ForumUnreadBadges.rememberTopics(f.tdlib,CHAT-i,new ForumTopicMemory.Page(f.topics.values().toArray(new TdApi.ForumTopic[0]),new int[0],true));
  int kept=0;for(int i=1;i<=80;i++)if(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT-i)!=null)kept++;
  check(kept==64&&ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT-80)!=null&&f.tdlib.listeners().chats.size()==64,"the forums seen last, "+kept);
  ForumUnreadBadges.rememberTopics(f.tdlib,CHAT-80,new ForumTopicMemory.Page(new TdApi.ForumTopic[0],new int[0],true));check(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT-80)==null,"no topics left: nothing to open with");
 }
 // Another account may sign in to the same client object.
 static void account(){
  Forum f=new Forum(30,0);TopicsScreen s=open(f);f.tdlib.clock.advance(1000);
  ForumUnreadBadges.forgetAccount(f.tdlib);ForumRequests.onClientClosed(f.tdlib);ForumTopicList.forgetAccount(f.tdlib);s.close(); // as XgramForums.onClientClosed, then the screen closes
  check(ForumUnreadBadges.rememberedTopics(f.tdlib,CHAT)==null,"topics of a closed account are remembered");check(f.tdlib.listeners().chats.isEmpty(),"or followed");
 }
 // A hidden General topic goes first, but may be below the first page: looked for once in place.
 static void general(){
  Forum f=new Forum(60,0);TdApi.ForumTopic g=new TdApi.ForumTopic(new TdApi.ForumTopicInfo(CHAT,1),null,0,false,0,0,0,0,0,0,new TdApi.ChatNotificationSettings(),null);f.topics.put(1,g);TdApi.Message m=new TdApi.Message();m.id=1<<20;m.date=1;m.chatId=CHAT;m.topicId=new TdApi.MessageTopicForum(1);g.lastMessage=m;g.order=1;g.info.isGeneral=g.info.isHidden=true;
  ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);f.tdlib.calls.clear();
  TopicsScreen s=open(f);f.tdlib.clock.advance(5000);check(f.tdlib.calls.isEmpty(),"nothing asked for during the slide");s.focus();check(asked(f,1)==1&&s.list.get(0).info.forumTopicId==1&&s.list.size()==21,"the General topic is looked for once, "+asked(f,1));
  s.close();f.tdlib.calls.clear();g.unreadCount=4;s=open(f);check(s.list.get(0).info.forumTopicId==1,"known from then on");s.focus();check(s.list.get(0).info.forumTopicId==1&&s.list.get(0).unreadCount==4&&asked(f,1)==1,"and refreshed too, "+asked(f,1));check(s.adapter.removed.isEmpty(),"the General topic goes and comes back");s.close();
  // Covered, or no answer, before it was found: the next return looks for it.
  for(int wait:new int[]{0,150,350,-1}){ForumTopicList.forgetAccount(f.tdlib);ForumUnreadBadges.forgetAccount(f.tdlib);f.tdlib.clock.advance(60000);s=open(f);f.tdlib.clock.advance(120);check(s.list.isLoaded()&&s.list.find(1)==null,"a page without it");
   if(wait<0){f.error=new TdApi.Error(500,"no");f.errorsLeft=2;}s.onFocus();f.tdlib.clock.advance(wait<0?30000:wait);check(s.list.find(1)==null,"not yet "+wait);s.close();f.tdlib.clock.advance(20000);s.attach().focus();check(s.list.find(1)!=null&&s.list.get(0).info.forumTopicId==1,"the General topic is still missing after a return, "+wait);s.close();}
 }
 // The tabs over a chat open with the same topics.
 static void tabs(){
  Forum f=new Forum(60,0);ForumUnreadBadges.attach(f.tdlib,CHAT,new Row());f.tdlib.clock.advance(1000);f.tdlib.calls.clear();for(int i=5;i<15;i++)f.message(i,false); // not told: only the server's page has them
  TabsScreen t=new TabsScreen(f).show(5);check(t.adapter.shown.size()==22,"the tabs open with the topics known, "+t.adapter.shown.size());check(t.at==-1,"the selected one isn't among them");
  t.settle();check(f.pages()==1&&!t.list.isRemembered(),"the server is asked once, "+f.pages());check(t.at==t.list.indexOf(5)+2,"then the selected tab is on screen, "+t.at);
  t.adapter.visible=100000;t.checkLoadMore();t.settle();ListHarness.same(f,t.list,"all tabs");
  t.release();f.tdlib.clock.advance(60000);f.tdlib.calls.clear();t.show(5);check(t.list.size()==60&&f.tdlib.calls.size()<=1,"back on the screen");t.settle();ListHarness.same(f,t.list,"back");
  t.release();f.tdlib.clock.advance(60000);f.tdlib.calls.clear();t=new TabsScreen(f).show(0);check(t.list.size()==60,"another chat screen of the forum");t.settle();check(f.pages()==1,"asked once, "+f.pages());
  t.release();f.tdlib.calls.clear();TopicsScreen s=open(f);check(s.list.size()==60&&!s.needAsynchronousAnimation(),"and its topic list");
 }
 static int badgeOf(Forum f){TdApi.Chat c=new TdApi.Chat();c.id=CHAT;return ForumUnreadBadges.badgeCount(f.tdlib,c);}
 static void incoming(Forum f,int topic){TdApi.Message m=f.message(topic,false);all(f,null,x->x.onNewMessage(m));}
 /** All messages read, as messages, in the first tab or elsewhere: TDLib tells the position in the chat, and nothing of the topics. */
 static void readAll(Forum f){for(TdApi.ForumTopic t:f.topics.values()){t.unreadCount=0;t.lastReadInboxMessageId=t.lastMessage.id;}all(f,x->x.onChatReadInbox(CHAT,f.nextMessage,0,false),null);}
 static TabsScreen allTabs(Forum f){TabsScreen t=new TabsScreen(f).show(0).settle();t.adapter.visible=100000;t.checkLoadMore();t.settle();check(t.list.size()==60&&t.list.isEndReached(),"setup: all tabs, "+t.list.size());return t;}
 static Forum shown(int count){Forum f=new Forum(count,0);ForumUnreadBadges.attach(f.tdlib,CHAT,ROW);f.tdlib.clock.advance(1000);return f;}
 static void known(ForumTopicList l,String m){for(int id=2;id<6;id++)check(l.find(id)!=null&&l.find(id).unreadCount==0,m+": topic "+id);}
 // Read in the All tab: the badge knows as soon as without the tabs, which fetch their unread topics meanwhile, and also once they are closed.
 static void reads(){
  for(int stay:new int[]{1000,2100,30000}){
   Forum f=shown(60);TabsScreen t=allTabs(f);for(int id=2;id<6;id++)incoming(f,id);t.settle();check(badgeOf(f)==4,"setup: unread topics "+badgeOf(f));
   f.delay=300;readAll(f);f.tdlib.clock.advance(stay);t.release();f.tdlib.clock.advance(Math.max(0,2310-stay));check(badgeOf(f)==0,"the badge after a read in All, left after "+stay+": "+badgeOf(f));
   f.tdlib.clock.advance(60000);check(badgeOf(f)==0,"for good");t=new TabsScreen(f).show(0);known(t.list,"opened again, left after "+stay);if(stay==30000)check(t.list.size()==60,"all tabs known, "+t.list.size());t.settle();t.release();
  }
 }
 // Read while the forum is viewed as messages: its topic list opens before the server is told that it is one again.
 static void readsMessages(){
  Forum f=shown(30);TopicsScreen s=open(f).focus();s.toEnd();for(int id=2;id<6;id++)incoming(f,id);s.settle().close();check(badgeOf(f)==4,"setup: unread topics "+badgeOf(f));
  Tdlib.topicsView=false;readAll(f);f.tdlib.clock.advance(20000);s=open(f);Tdlib.topicsView=true;known(s.list,"the first frame of the topic list");check(badgeOf(f)==0,"the badge, "+badgeOf(f));
 }
 // Messages came in a gap the server doesn't fill in: neither the badge nor the tabs know of them until the page after a read.
 static void readsGap(){
  Forum f=shown(60);TabsScreen t=allTabs(f);for(int id=2;id<5;id++)f.message(id,false);incoming(f,5);t.settle();check(badgeOf(f)==1,"setup: a gap, "+badgeOf(f));
  TdApi.ForumTopic r=f.topics.get(5);r.unreadCount=0;r.lastReadInboxMessageId=r.lastMessage.id;all(f,x->x.onChatReadInbox(CHAT,f.nextMessage,3,false),null);
  f.tdlib.clock.advance(20000);t.release();f.tdlib.clock.advance(60000);check(badgeOf(f)==3,"topics unread since a gap, "+badgeOf(f));
 }
 // A message came after the badge asked for its page and before the tabs opened, which take the same answer: only the badge knows of it.
 static void readsBetween(){
  Forum f=new Forum(60,0);f.delay=1500;ForumUnreadBadges.attach(f.tdlib,CHAT,ROW);f.tdlib.clock.advance(500);incoming(f,50);TabsScreen t=allTabs(f);
  check(f.tdlib.calls.size()>0&&badgeOf(f)==1&&t.list.find(50).unreadCount==0,"setup: they disagree, "+badgeOf(f));
  f.delay=100;readAll(f);f.tdlib.clock.advance(30000);t.release();f.tdlib.clock.advance(60000);check(badgeOf(f)==0,"nothing is unread, "+badgeOf(f));
 }
 public static void main(String[] args){
  switch("@CASE@"){case "reads":reads();break;case "readsMessages":readsMessages();break;case "readsGap":readsGap();break;case "readsBetween":readsBetween();break;case "badge":badge();break;case "closed":closed();break;case "gap":gap();break;case "gone":gone();break;case "sending":sending();break;case "deleted":deleted();break;case "covered":covered();break;case "back":back();break;case "place":place();break;case "gestures":gestures();break;case "ends":ends();break;case "refused":refused();break;case "pins":pins();break;case "offline":offline();break;
   case "copies":copies();break;case "bounds":bounds();break;case "account":account();break;case "general":general();break;case "tabs":tabs();break;default:throw new AssertionError();}
  System.out.println("Topic memory: "+checks+" checks passed");
 }
}
"""

SCREENS = (
    ("ROW_METHODS", "TGForumTopic", ("public boolean isWhereShown (", "public void setTopic (TdApi.ForumTopic topic)", "public void setTopic (TdApi.ForumTopic topic, boolean animated)")),
    ("TOPICS_METHODS", "ForumTopicsController", (
        "private void ensureLoadedList ()", "private ForumTopicList ensureList ()", "private void updateRows ()", "private int[] captureScroll ()", "private void restoreScroll (",
        "private void setSearchResults (", "private TGForumTopic rowFor (", "public void onActivityResume ()", "public void onFocus ()", "private void releaseList ()", "public boolean needAsynchronousAnimation ()",
        "private void checkLoadMore ()", "public void onTopicsLoaded (", "public void onFirstPageDelayed (", "public void onLoadMoreAvailable (",
        "public void onTopicInserted (", "public void onTopicRemoved (", "public void onTopicMoved (", "public void onTopicChanged (",
        "public void onPrepareToShow ()", "public void onCleanAfterHide ()")),
    ("TABS_METHODS", "ForumTabsView", (
        "public void setChat (", "private void listen ()", "private void stopListening ()", "public void release ()", "private void scrollToSelected (",
        "private int positionOf (", "private int topicCount ()", "private void checkLoadMore ()", "public void onTopicsLoaded (", "public void onTopicInserted (",
        "public void onTopicRemoved (", "public void onTopicMoved (", "public void onTopicChanged (", "public void onLoadMoreAvailable (")),
)


class ForumTopicMemoryTest(unittest.TestCase):
    def run_case(self, case, change=None, name=None):
        files = sources("messages")
        package = "moe/kirao/mgx/topics/%s.java"
        files[package % "ListHarness"] = files[package % "ListHarness"].replace("ForumUnreadBadges.deleted", "deleted").replace(
            "static final long CHAT=-100;", "static final long CHAT=-100;static int deleted;")
        forums = files[package % "XgramForums"]
        files[package % "XgramForums"] = forums.replace("static boolean isInTopic", """static final int TAB_ALL=0;static boolean hasForumTabs(Tdlib t,TdApi.Chat c){return false;}
 static boolean canCreateTopics(Tdlib t,TdApi.Chat c){return false;}
 static boolean isInTopic""", 1)
        tdlib = "org/thunderdog/challegram/telegram/Tdlib.java"
        chat = "public TdApi.Chat chat(long c){return new TdApi.Chat();}"
        self.assertEqual(files[tdlib].count(chat), 1)
        files[tdlib] = files[tdlib].replace(chat, "public static boolean topicsView=true;public TdApi.Chat chat(long c){TdApi.Chat x=new TdApi.Chat();x.viewAsTopics=topicsView;return x;}")
        for real in ("ForumUnreadBadges", "ForumUnreadTopics"):
            files[package % real] = (TOPICS / (real + ".java")).read_text(encoding="utf-8")
        harness = HARNESS.replace("@CASE@", case)
        for place, screen, signatures in SCREENS:
            source = (TOPICS / (screen + ".java")).read_text(encoding="utf-8")
            harness = harness.replace(place, "\n".join(method(source, signature) for signature in signatures))
        files[package % "MemoryHarness"] = harness
        if change:
            self.assertEqual(files[package % name].count(change[0]), 1, change[0])
            files[package % name] = files[package % name].replace(*change)
        return run_java(files, "moe.kirao.mgx.topics.MemoryHarness")

    def passes(self, case):
        result = self.run_case(case)
        self.assertEqual(result.returncode, 0, result.stderr)

    def fails(self, case, message, change, name):
        result = self.run_case(case, change, name)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_read_in_the_all_tab(self):
        self.passes("reads")

    def test_read_as_messages(self):
        self.passes("readsMessages")

    def test_read_after_a_gap(self):
        self.passes("readsGap")

    def test_read_of_a_topic_only_the_badge_counts(self):
        self.passes("readsBetween")

    # A page less for a read, as the topic list fetches its unread topics too or the badge isn't shown: something is told by that page only.
    READ_PAGE = "if (topics.isLoaded() || loading == this) {"

    def test_negative_no_page_beside_the_tabs(self):
        skipped = (self.READ_PAGE, "if (!ForumTopicList.isFullyLoaded(tdlib, chatId) && (topics.isLoaded() || loading == this)) {")
        for case, message in (("reads", "the badge after a read in All, left after 1000: 4"), ("readsGap", "topics unread since a gap, 0"), ("readsBetween", "nothing is unread, 1")):
            with self.subTest(case):
                self.fails(case, message, skipped, "ForumUnreadBadges")

    def test_negative_no_page_as_messages(self):
        self.fails("readsMessages", "the first frame of the topic list: topic 2",
                   (self.READ_PAGE, "if (usesTopics(tdlib, chatId) && (topics.isLoaded() || loading == this)) {"), "ForumUnreadBadges")

    def test_topics_of_the_badge(self):
        self.passes("badge")

    def test_closed_list(self):
        self.passes("closed")

    def test_topics_active_meanwhile(self):
        self.passes("gap")

    def test_topics_deleted_elsewhere(self):
        self.passes("gone")

    def test_message_being_sent(self):
        self.passes("sending")

    def test_deleted_last_message(self):
        self.passes("deleted")

    def test_covered(self):
        self.passes("covered")

    def test_way_back(self):
        self.passes("back")

    def test_place_on_the_way_back(self):
        self.passes("place")

    def test_gestures_back(self):
        self.passes("gestures")

    def test_end_of_the_list_after_a_return(self):
        self.passes("ends")

    def test_negative_rows_not_made_again(self):
        self.fails("back", "a row shows what was: topic 9 unread 3", ("        updateRows(); // other topics than the rows were made for, maybe fewer\n", ""), "MemoryHarness")

    def test_negative_numbers_count_during_the_slide(self):
        self.fails("back", "a number counts down while the screen slides in", ("if (row != null) row.setTopic(topic, false);", "if (row != null) row.setTopic(topic);"), "MemoryHarness")

    def test_negative_place_by_row_number(self):
        self.fails("place", "the ones on screen stay there", ("    if (scroll != null && placeKnown) {", "    if (false) {"), "MemoryHarness")

    def test_negative_place_of_a_topic_that_moved(self):
        self.fails("place", "the next one stays", ("topic.order == shownOrder && ", ""), "MemoryHarness")

    def test_negative_place_of_a_topic_that_was_pinned(self):
        self.fails("place", "the list jumps when another screen changed it", (" && topic.isPinned == shownPinned", ""), "MemoryHarness")

    def test_negative_place_compared_with_the_topic_itself(self):
        self.fails("place", "the list jumps when another screen changed it", ("row.isWhereShown(list.get(index))", "row.getTopic().order == list.get(index).order"), "MemoryHarness")

    def test_negative_topics_changed_in_place(self):
        self.fails("place", "a row shows what was", ("if (row != null) row.setTopic(topic, false);", "if (row != null && row.getTopic() != topic) row.setTopic(topic, false);"), "MemoryHarness")

    def test_negative_only_rows_on_screen_made_again(self):
        self.fails("place", "a row that comes in counts up", ("if (row != null) row.setTopic(topic, false);", "if (row != null && findTopicView(row.getForumTopicId()) != null) row.setTopic(topic, false);"), "MemoryHarness")

    def test_negative_animated_although_told_not_to(self):
        self.fails("back", "a number counts down while the screen slides in", ("    setCounter(animated);\n", "    setCounter(needAnimateChanges());\n"), "MemoryHarness")

    def test_negative_gesture_loads_the_next_page(self):
        self.fails("gestures", "a gesture back asks for the next page", ("isFocused() && listAttached && searchResults", "listAttached && searchResults"), "MemoryHarness")

    def test_negative_short_visits(self):
        self.fails("gestures", "each short visit asks for the first page", ("        !singleFetches.isEmpty() || !retriedOnce", "        !pendingRefresh.isEmpty() || !singleFetches.isEmpty() || !retriedOnce"), "ForumTopicList")

    def test_negative_shorter_interval_for_good(self):
        self.fails("gestures", "every thirty seconds again", ("      missedUpdates = false;\n      applyFirstPage(result, requestedReorderVersion);\n      if (resyncUnreadBelow)", "      applyFirstPage(result, requestedReorderVersion);\n      if (resyncUnreadBelow)"), "ForumTopicList")

    def test_negative_shorter_interval_after_a_page(self):
        self.fails("gestures", "which counts as any refresh", ("      missedUpdates = false;\n      applyFirstPage(result, requestedReorderVersion);\n      for (", "      applyFirstPage(result, requestedReorderVersion);\n      for ("), "ForumTopicList")

    def test_negative_empty_after_the_background(self):
        self.fails("gestures", "empty for good after the background", ("      ensureLoadedList();\n      if (list.isLoaded()) list.refreshOnReturn();", "      ensureList();\n      if (list.isLoaded()) list.refreshOnReturn();"), "MemoryHarness")

    def test_negative_gesture_loads(self):
        self.fails("gestures", "a gesture back asks for the topics", ("    if (adapter != null) ensureList();\n", "    if (adapter != null) ensureLoadedList();\n"), "MemoryHarness")

    def test_negative_each_gesture_shortens_the_interval(self):
        self.fails("gestures", "asked again within five seconds", ("      lastResyncAt = previous.lastResyncAt;\n", "      lastResyncAt = Math.max(1, previous.lastResyncAt - 25_000);\n"), "ForumTopicList")

    def test_negative_interval_of_a_list_on_screen(self):
        self.fails("gestures", "but then, once", ("    missedUpdates = true;\n", ""), "ForumTopicList")

    def test_negative_page_on_its_way_forgotten(self):
        self.fails("ends", "waits for good, on its way, screen 0", ("    getRecyclerView().post(this::checkLoadMore); // the next page may have been on its way, or failed\n", ""), "MemoryHarness")

    def test_negative_page_forgotten_in_the_background(self):
        self.fails("ends", "waits for good, on its way, screen 1", ("      getRecyclerView().post(this::checkLoadMore);\n      resumeSearch();", "      resumeSearch();"), "MemoryHarness")

    def test_negative_page_forgotten_by_the_tabs(self):
        self.fails("ends", "waits for good, on its way, screen 2", ("        post(this::checkLoadMore); // the next page may have been on its way, or failed\n", ""), "MemoryHarness")

    def test_negative_failed_page_forgotten(self):
        self.fails("ends", "waits for good, failed, screen 0", ("    if (retryIn > 0 && !endReached) scheduleLoadRetry(retryIn); // the one of the covered list went with it\n", ""), "ForumTopicList")

    def test_negative_pages_behind_a_search(self):
        self.fails("ends", "nothing more is asked for behind a search", ("listAttached && searchResults == null && list.canLoadMore()", "listAttached && list.canLoadMore()"), "MemoryHarness")

    def test_negative_page_forgotten_after_a_search(self):
        self.fails("ends", "but after it", ("      if (results == null) getRecyclerView().post(this::checkLoadMore);\n", ""), "MemoryHarness")

    def test_negative_way_back_with_old_rows(self):
        self.fails("back", "read", ("    if (adapter != null) ensureList();\n", ""), "MemoryHarness")

    def test_negative_cancelled_way_back_goes_on(self):
        self.fails("back", "covered again", ("    super.onCleanAfterHide();\n    releaseList();\n", "    super.onCleanAfterHide();\n"), "MemoryHarness")

    def test_negative_search_results_replaced(self):
        self.fails("back", "the results of a search", ("previous != null && adapter != null && searchResults == null", "previous != null && adapter != null"), "MemoryHarness")

    def test_negative_general_topic_given_up(self):
        self.fails("general", "still missing after a return", ("      overdue.add(XgramForums.GENERAL_TOPIC_ID); // the hidden one goes first, whatever its page: see checkGeneral\n", ""), "ForumTopicList")

    def test_negative_page_for_many_forgets_one_far_below(self):
        self.fails("covered", "one far below isn't forgotten for them", ("""      left.addAll(overdue);
      awaited.addAll(overdue);
      overdue.clear();
      lastResyncAt""", "      lastResyncAt"), "ForumTopicList")

    def test_negative_page_for_many_forgets_the_unread_ones(self):
        self.fails("covered", "stays unread far below", ("""      if (resyncScheduled && askedAt > resyncWantedAt) {
        addUnreadTopics(left);
        resyncScheduled = resyncScheduledForce = false; // once: the next page of many topics isn't for them again
      }
""", ""), "ForumTopicList")

    def test_negative_unread_ones_with_each_page(self):
        self.fails("covered", "the unread ones are asked for with each page", ("        resyncScheduled = resyncScheduledForce = false; // once: the next page of many topics isn't for them again\n", ""), "ForumTopicList")

    def test_negative_unread_topics_asked_for_before_the_first_page(self):
        self.fails("gestures", "the unread topics are asked for in between", ("    if (!resynced && !missedUpdates) {", "    if (!resynced) {"), "ForumTopicList")

    def test_negative_only_rows_are_overdue(self):
        self.fails("general", "still missing after a return", ("        left.addAll(overdue);\n", "        for (int id : overdue) if (indexOf(id) != -1) left.add(id);\n"), "ForumTopicList")

    def test_negative_shorter_page_in_memory(self):
        self.fails("bounds", "another list of the forum shortened what is known", ("before != null && !page.endReached ? page.above(before) : page", "page"), "ForumTopicMemory")

    def test_negative_list_opens_with_older_topics(self):
        self.fails("bounds", "a list that opens has the page only", ("page.copy(Math.min(MAX_TOPICS, page.length))", "page.copy(MAX_TOPICS)"), "ForumTopicMemory")

    def test_refused(self):
        self.passes("refused")

    def test_pinned_meanwhile(self):
        self.passes("pins")

    def test_no_answer(self):
        self.passes("offline")

    def test_copies(self):
        self.passes("copies")

    def test_bounds(self):
        self.passes("bounds")

    def test_closed_account(self):
        self.passes("account")

    def test_general_topic(self):
        self.passes("general")

    def test_tabs(self):
        self.passes("tabs")

    def test_negative_topic_list_without_memory(self):
        self.fails("badge", "the topic list opens with the topics of the badge", ("      list.restoreFrom(previous);\n      list.restoreRemembered();\n      list.addListener(this);\n", "      list.restoreFrom(previous);\n      list.addListener(this);\n"), "MemoryHarness")

    def test_negative_topic_list_never_refreshed(self):
        self.fails("badge", "then the server is asked once", ("(xgramFocusedOnce || list.isRemembered())", "xgramFocusedOnce"), "MemoryHarness")

    def test_negative_tabs_without_memory(self):
        self.fails("tabs", "the tabs open with the topics known", ("      list = ForumTopicList.obtain(tdlib, chat.id);\n      list.restoreRemembered();\n", "      list = ForumTopicList.obtain(tdlib, chat.id);\n"), "MemoryHarness")

    def test_negative_selected_tab_not_scrolled_to(self):
        self.fails("tabs", "then the selected tab is on screen", ("    if (needScrollToSelected) {\n      scrollToSelected(false);\n    }\n    checkLoadMore();", "    checkLoadMore();"), "MemoryHarness")

    def test_negative_unconfirmed_rows_stay(self):
        self.fails("gone", "many deleted", ("    checkMissingRows(result, confirmsRemembered);\n", "    checkMissingRows(result, false);\n"), "ForumTopicList")

    def test_negative_page_ends_below_remembered(self):
        self.fails("gone", "without them", ("      endReached = true; // each topic of the page is a row, also one below all that was remembered\n", ""), "ForumTopicList")

    def test_negative_spinner_not_told(self):
        self.fails("gap", "the screen shows other rows than there are", ("        if (endReached != endWasReached) {\n", "        if (false) {\n"), "ForumTopicList")

    def test_negative_page_below_remembered(self):
        self.fails("offline", "no page below them is asked for", ("!isLoading && !isRemembered &&", "!isLoading &&"), "ForumTopicList")

    def test_negative_return_before_the_answer(self):
        self.fails("offline", "rows stay on the way back", ("    isRemembered = previous.isRemembered;\n", ""), "ForumTopicList")

    def test_negative_failed_message_still_sending(self):
        self.fails("sending", "a failed message isn't shown as being sent", ("      tdlib.ui().post(() -> memory.onMessageSent(oldMessageId, message));\n", ""), "ForumUnreadBadges")

    def test_negative_deleted_message_shown(self):
        self.fails("deleted", "a deleted last message is shown again", ("        memory.onMessagesDeleted(messageIds);\n        if (loading", "        if (loading"), "ForumUnreadBadges")

    def test_negative_deleted_message_in_the_page(self):
        self.fails("deleted", "comes back with the badge's page", ("          forum.memory.onMessagesDeleted(messageIds);\n", ""), "ForumUnreadBadges")

    def test_negative_covered_rows_as_before(self):
        self.fails("covered", "back on screen with a message that isn't being sent any more", ("known != null ? known.find(forumTopicId) : null", "null"), "ForumTopicList")

    def test_negative_message_that_may_not_be_sent(self):
        self.fails("covered", "a message that may not be on its way", ("          topic.lastMessage = null; // or not any more: nothing would tell\n", ""), "ForumTopicList")

    def test_negative_lost_preview_not_fetched(self):
        self.fails("covered", "far below too", ("        left.addAll(overdue);\n", ""), "ForumTopicList")

    def test_negative_awaited_topic_forgotten(self):
        self.fails("covered", "far below too", ("previous.awaited.contains(forumTopicId) || previous.overdue.contains(forumTopicId)", "false"), "ForumTopicList")

    def test_negative_deleted_just_before(self):
        self.fails("covered", "a last message deleted just before is remembered", ("                deletedPreviews.add(messageId); // shown until the one before it is here\n", ""), "ForumTopicList")

    def test_negative_covered_order(self):
        self.fails("covered", "at its place", ("previous.pinnedTopicIds());\n    Collections.sort(topics, comparator);\n", "previous.pinnedTopicIds());\n"), "ForumTopicList")

    def test_negative_covered_pin_order(self):
        self.fails("covered", "as it is now, before asking", ("known != null ? known.pinnedTopicIds() : previous.pinnedTopicIds()", "previous.pinnedTopicIds()"), "ForumTopicList")

    def test_negative_row_twice(self):
        self.fails("refused", "a topic twice", (" && !(hadRows && indexOf(forumTopicId) != -1)", ""), "ForumTopicList")

    def test_negative_other_screen_not_told(self):
        self.fails("refused", "the screen shows other rows than there are", ("      list.resetAfterFailure();\n      list.notifyReloaded();\n", "      list.resetAfterFailure();\n"), "ForumTopicList")

    def test_negative_other_screen_not_told_of_rows(self):
        self.fails("refused", "the screen shows other rows than there are", ("    isLoaded = isRemembered = true;\n    notifyReloaded();\n", "    isLoaded = isRemembered = true;\n"), "ForumTopicList")

    def test_negative_pin_order(self):
        self.fails("pins", "a pinned topic goes on top of the others", ("      page.pinnedTopicIds = ids.get();\n", ""), "ForumTopicMemory")

    def test_negative_pin_of_another_topic(self):
        self.fails("pins", "its place is known", ("page != null && page.isPinned(update.forumTopicId) != update.isPinned", "page != null && page.find(update.forumTopicId) != null && page.isPinned(update.forumTopicId) != update.isPinned"), "ForumTopicMemory")

    def test_negative_general_not_refreshed(self):
        self.fails("general", "the General topic goes and comes back", ("(!topic.info.isGeneral || removeOthers)", "!topic.info.isGeneral"), "ForumTopicList")

    def test_negative_forum_without_a_row(self):
        self.fails("closed", "opened without a row", ("badges.follow(chatId).memory.put(page);",
                   "if (badges.forums.get(chatId) != null) badges.forums.get(chatId).memory.put(page);"), "ForumUnreadBadges")

    def test_negative_shared_topics(self):
        self.fails("copies", "two lists share a topic", ("return page != null ? page.copy(Math.min(MAX_TOPICS, page.length)) : null;", "return page;"), "ForumTopicMemory")

    def test_negative_message_while_closed(self):
        self.fails("closed", "a message that came while it was closed", ("      memory.onMessage(ForumTopicList.forumTopicId(message.topicId), message);\n", ""), "ForumUnreadBadges")

    def test_negative_edit_while_closed(self):
        self.fails("closed", "an edited last message", ("      tdlib.ui().post(() -> memory.onMessageContentChanged(messageId, newContent));\n", ""), "ForumUnreadBadges")

    def test_negative_closed_account(self):
        self.fails("account", "topics of a closed account", ("        list.destroy(false);\n", "        list.destroy(true);\n"), "ForumTopicList")

    def test_negative_unbounded(self):
        self.fails("bounds", "more than one answer can confirm", ("page.copy(Math.min(MAX_TOPICS, page.length))", "page.copy(Math.min(MAX_COVERED_TOPICS, page.length))"), "ForumTopicMemory")


if __name__ == "__main__":
    unittest.main()

"""Hidden messages at the end of a chat: when they count as read, and where a chat of only them opens.

Also the count of a chat row off the screen after the hidden users changed, and a reply put back into the input.
The methods are the production ones, only what they call is a double.
"""
from pathlib import Path
import unittest

from test_forum_navigation_counters import run_java
from test_chat_navigation import block

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/org/thunderdog/challegram"
MANAGER = JAVA / "component/chat/MessagesManager.java"
LOADER = JAVA / "component/chat/MessagesLoader.java"
FILTER = JAVA.parents[2] / "moe/kirao/mgx/MoexMessageFilter.java"
ANCHOR = JAVA / "component/chat/VisibleUnreadAnchor.java"
ROW = JAVA / "data/TGChat.java"
CONTROLLER = JAVA / "ui/MessagesController.java"

VIEWED = r"""
import java.util.*;
public class ViewedHarness {
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class TdApi {static class MessageText {}static class MessageVoiceNote {}static class MessageVideoNote {}static class MessageLiveLocation {}static class Message {long id,chatId=5;boolean containsUnreadMention=true,hidden=true;Object content=new MessageText();Message(long i){id=i;}}static class OpenMessageContent {long chat,id;OpenMessageContent(long c,long i){chat=c;id=i;}}static class ViewMessages {long id;ViewMessages(long c,long[] ids,Object source,boolean force){id=ids[0];if(force)throw new AssertionError("forced");}}}
  static class MoexMessageFilter {static boolean shouldHideInChat(Tdlib t,TdApi.Message m,boolean c){return m.hidden;}
    HIDDEN_MENTION
  }
  static class Tdlib {List<Long> read=new ArrayList<>();Tdlib client(){return this;}Object silentHandler(){return null;}void send(TdApi.OpenMessageContent o,Object h){if(o.chat!=5)throw new AssertionError("another chat");read.add(o.id);}
    List<Long> viewed=new ArrayList<>();List<Runnable> posts=new ArrayList<>();Tdlib ui(){return this;}void post(Runnable r){posts.add(r);}void run(){while(!posts.isEmpty())posts.remove(0).run();}void send(TdApi.ViewMessages v,Object h){viewed.add(v.id);}Object typedOkHandler(){return null;}}
  static class Loader {long hidden;boolean bottom,only,loading;Object thread;long filteredEndMessageId(){return hidden;}boolean canLoadBottom(){return bottom;}boolean isOnlyHiddenHistory(){return only;}boolean isLoading(){return loading;}Object getMessageThread(){return thread;}long getChatId(){return 5;}Object messageSource(){return null;}
    static final int SPECIAL_MODE_NONE=0;int specialMode;Object searchFilter;Tdlib tdlib;Queue<TdApi.Message> hiddenMentions=new ArrayDeque<>();boolean isChannel(){return false;}
    LOADER_METHODS
  }
  static class TGMessage {long id;TGMessage(long i){id=i;}long getBiggestId(){return id;}}
  static class Adapter {List<TGMessage> rows=new ArrayList<>();int getMessageCount(){return rows.size();}TGMessage getBottomActiveMessage(){return rows.isEmpty()?null:rows.get(0);}}
  static class View {boolean layout;boolean isLayoutRequested(){return layout;}}
  static class Controller {View view=new View();View getMessagesView(){return view;}}
  Tdlib tdlib=new Tdlib();Loader loader=new Loader();Adapter adapter=new Adapter();Controller controller=new Controller();boolean isFocused=true,atBottom=true,readable=true,filteredEndPosted;long lastViewedFilteredMessageId;
  boolean canRead(){return readable;}void viewMessages(boolean byScroll){}void saveScrollPositionOnLayout(){}
  boolean isAtVeryBottom(){return atBottom;}
  List<TdApi.Message> closestMentions;int jumps;void scrollToNextMention(){jumps++;closestMentions.remove(0);}
  METHOD
  static void mentions(){
    ViewedHarness h=chat(0,10);TdApi.Message m=new TdApi.Message(7);check(h.loader.noteHiddenMention(m),"noted");
    h.isFocused=false;h.viewFilteredEnd();h.isFocused=true;h.readable=false;h.viewFilteredEnd();check(h.tdlib.read.isEmpty(),"a mention is not read while the chat is covered or only a saved page");
    h.readable=true;h.atBottom=false;h.viewFilteredEnd();h.viewFilteredEnd();check(h.tdlib.read.equals(List.of(7L))&&h.tdlib.viewed.isEmpty(),"read once, wherever the chat is scrolled to, and nothing else");
    m=new TdApi.Message(9);h.loader.noteHiddenMention(m);m.hidden=false;h.viewFilteredEnd();m.hidden=true;h.viewFilteredEnd();check(h.tdlib.read.equals(List.of(7L)),"a mention that is shown again before it was read stays unread");
    m=new TdApi.Message(8);m.hidden=false;check(!h.loader.noteHiddenMention(m),"a shown mention is read when it is seen");
    m=new TdApi.Message(8);m.containsUnreadMention=false;check(!h.loader.noteHiddenMention(m),"no mention, or a read one");
    m=new TdApi.Message(8);m.content=new TdApi.MessageVoiceNote();boolean voice=h.loader.noteHiddenMention(m);m.content=new TdApi.MessageVideoNote();check(!voice&&!h.loader.noteHiddenMention(m),"a voice or video message would show as played");
    m=new TdApi.Message(8);m.content=new TdApi.MessageLiveLocation();check(!h.loader.noteHiddenMention(m),"a live location would show as watched");
    m=new TdApi.Message(8);m.chatId=6;check(!h.loader.noteHiddenMention(m),"of another chat");m.chatId=5;h.loader.searchFilter="f";check(!h.loader.noteHiddenMention(m),"in a search");h.loader.searchFilter=null;h.loader.specialMode=1;check(!h.loader.noteHiddenMention(m),"in the event log");
    h=chat(0,10);TdApi.Message shown=new TdApi.Message(21);shown.hidden=false;h.setMentionsImpl(new TdApi.Message[]{new TdApi.Message(20),shown,new TdApi.Message(22)},0);
    check(h.jumps==1&&h.closestMentions.isEmpty()&&h.tdlib.read.equals(List.of(20L,22L)),"the @ button goes to the mention that is shown and reads the others");
    h=chat(0,10);h.setMentionsImpl(new TdApi.Message[]{new TdApi.Message(20)},0);check(h.jumps==0&&h.tdlib.read.equals(List.of(20L)),"only a hidden one: nowhere to go, the badge goes");
  }
  static ViewedHarness chat(long hidden,long... rows){ViewedHarness h=new ViewedHarness();h.loader.tdlib=h.tdlib;h.loader.hidden=hidden;h.loader.only=rows.length==0;for(long r:rows)h.adapter.rows.add(new TGMessage(r));return h;}
  int asked(){viewFilteredEnd();return tdlib.viewed.size();}
  public static void main(String[] args){
    mentions();
    ViewedHarness h=chat(20,10);check(h.asked()==1&&h.tdlib.viewed.get(0)==20&&h.asked()==1,"a hidden message after the last row is viewed once");
    h=chat(20);check(h.asked()==1,"a chat of only hidden messages");
    h=chat(20);h.loader.only=false;check(h.asked()==0,"a chat whose history didn't load is not read by a new hidden message");
    h=chat(20,10);h.atBottom=false;check(h.asked()==0,"further up");h.atBottom=true;h.controller.view.layout=true;check(h.asked()==0,"before the layout the place is unknown");h.controller.view.layout=false;check(h.asked()==1,"then viewed");
    h=chat(20,10);h.controller.view.layout=true;h.onViewportMeasure();h.onViewportMeasure();check(h.tdlib.viewed.isEmpty()&&h.tdlib.posts.size()==1,"within a layout the check is put off, once");
    h.controller.view.layout=false;h.tdlib.run();check(h.tdlib.viewed.size()==1,"viewed right after the layout, without a scroll");h.onViewportMeasure();check(h.tdlib.posts.isEmpty(),"nothing more to check");
    h=chat(20,10);h.readable=false;check(h.asked()==0,"a saved page shown before the history reads nothing");
    h=chat(20,10);h.isFocused=false;check(h.asked()==0,"covered");h=chat(20,10);h.loader.bottom=true;check(h.asked()==0,"newer messages not loaded");
    h=chat(20,10);h.loader.loading=true;check(h.asked()==0,"while loading");h=chat(20,10);h.loader.thread="t";check(h.asked()==0,"comments");h=chat(20,30);check(h.asked()==0,"viewed with the row after it");h=chat(0,30);check(h.asked()==0,"none");
    System.out.println("Hidden end viewed: "+checks+" checks passed");
  }
}
"""

OPENED = r"""
import java.util.*;import org.thunderdog.challegram.component.chat.VisibleUnreadAnchor;
public class OpenedHarness {
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class Log {static final int TAG_MESSAGES_LOADER=1;static void i(int t,String f,Object... a){}}
  static class R {static class string {static final int MessageNotFound=1;}}static class Toast {static final int LENGTH_SHORT=0;}
  static List<Runnable> posts=new ArrayList<>();
  static class UI {static int toasts;static void post(Runnable r){posts.add(r);}static void showToast(int s,int l){toasts++;}}
  static class TdApi {static class Message {long id,chatId=5;boolean isOutgoing,hidden;Object sendingState;Message(long i,boolean h){id=i;hidden=h;}}static class Chat {Message lastMessage;}static class ForumTopic {Message lastMessage;}static class MessageTopicForum {}}
  static class MoexMessageFilter {static boolean shouldHideInChat(Object t,TdApi.Message m,boolean c){return m.hidden;}}
  static class MessageId {long chat,id;MessageId(long c,long i){chat=c;id=i;}long getMessageId(){return id;}}
  static class Thread_ {long getLastMessageId(){return 0;}}
  static class Clock {void postDelayed(Runnable r,long d){posts.add(r);}}static class Tdlib {Clock ui(){return new Clock();}}
  static class Manager {boolean isFocused(){return true;}TdApi.ForumTopic topic;Manager controller(){return this;}TdApi.ForumTopic xgramTopicReadState(){return topic;}int rows,unavailable;int getUserScrollActionsCount(){return 0;}Manager getAdapter(){return this;}int getMessageCount(){return rows;}void onUnreadAnchorUnavailable(){unavailable++;}}
  static final int CHUNK_SEARCH_OFFSET=-19,CHUNK_SIZE_SEARCH=33;final Object lock=new Object();Manager manager=new Manager();Tdlib tdlib=new Tdlib();TdApi.Chat chat=new TdApi.Chat();Object topicId;Thread_ messageThread;Object lastHandler;
  long contextId=1;int unreadNavigationScrollActions,loadingMode,loads;boolean isLoading,unreadNavigationPending=true,unreadNavigationStopped,unreadAnchorUnavailable,resolvedUnreadTarget;MessageId scrollMessageId,start;
  VisibleUnreadAnchor visibleUnreadAnchor=new VisibleUnreadAnchor(10);final TreeMap<Long,TdApi.Message> unreadAnchorMessages=new TreeMap<>();
  long getChatId(){return 5;}boolean isChannel(){return false;}void cancelUnreadNavigation(){}void continueHistoryPreview(long c,Object e){}boolean retryFilterReload(){return false;}static class Background{static Background instance(){return new Background();}void post(Runnable r){r.run();}}
  static final long FILTERED_PAGE_MAX_CONTINUATION_DELAY_MS=5000;boolean skippedUnread;long initialPageWaitMs(int mode,boolean top,MessageId page){return 0;}void processMessages(long c,TdApi.Message[] m,int n,String o,long x,boolean f,Object a){}
  MessageId asked;void load(MessageId id,int o,int l,int m,boolean a,boolean b,boolean c){loads++;asked=id;}void loadFromStart(MessageId id){start=id;}
  METHODS
  static void run(){while(!posts.isEmpty())posts.remove(0).run();}
  static OpenedHarness open(int rows,long last,boolean... hidden){posts.clear();UI.toasts=0;OpenedHarness h=new OpenedHarness();h.manager.rows=rows;h.chat.lastMessage=new TdApi.Message(last,true);
    TdApi.Message[] page=new TdApi.Message[hidden.length];for(int i=0;i<page.length;i++)page[i]=new TdApi.Message(10+page.length-1-i,hidden[i]);
    TdApi.Message[] result=h.prepareVisibleUnreadPageLocked(1,page);h.shown=result!=null;run();return h;}
  static OpenedHarness topic(long last){posts.clear();UI.toasts=0;OpenedHarness h=new OpenedHarness();h.topicId=new TdApi.MessageTopicForum();h.chat.lastMessage=new TdApi.Message(99,true);h.manager.topic=new TdApi.ForumTopic();
    if(last!=0)h.manager.topic.lastMessage=new TdApi.Message(last,true);TdApi.Message[] page=new TdApi.Message[5];for(int i=0;i<5;i++)page[i]=new TdApi.Message(14-i,true);h.shown=h.prepareVisibleUnreadPageLocked(1,page)!=null;run();return h;}
  static OpenedHarness pages(int rows){return pages(rows,false);}
  static OpenedHarness pages(int rows,boolean readShown){posts.clear();UI.toasts=0;OpenedHarness h=new OpenedHarness();h.manager.rows=rows;h.chat.lastMessage=new TdApi.Message(1000000,true);
    for(int p=0;p<100&&h.start==null&&UI.toasts==0;p++){TdApi.Message[] page=new TdApi.Message[5];for(int i=0;i<5;i++)page[i]=new TdApi.Message(15+5*p-i,true);if(readShown&&p==0)page[4]=new TdApi.Message(8,false);h.shown=h.prepareVisibleUnreadPageLocked(1,page)!=null;run();if(h.shown)break;}return h;}
  boolean shown;
  public static void main(String[] args){
    OpenedHarness h=open(0,14,true,true,true,true,true);check(h.start!=null&&h.start.id==0&&UI.toasts==0&&h.manager.unavailable==0,"only hidden messages up to the end: opens at the end");
    h=open(3,14,true,true,true,true,true);check(h.start==null&&UI.toasts==1&&h.manager.unavailable==1,"rows already shown stay");
    h=open(0,99,true,true,true,true,true);check(h.start==null&&h.loads==1,"the search goes on while there is more");
    h=open(0,14,true,false,true,true,true);check(h.shown&&h.start==null&&h.scrollMessageId.id==13,"a visible unread message is found");
    h=open(0,14,true,true,true,true,false);check(h.shown&&h.start==null&&h.scrollMessageId.id==10,"with only a visible message before them the chat opens there");
    h=pages(0);check(h.loads==VisibleUnreadAnchor.MAX_PAGES_EMPTY-1&&h.start!=null&&h.start.id==0&&UI.toasts==0,"thousands of hidden unread messages: fifty pages, then the end, got "+h.loads);
    h=pages(3);check(h.loads==VisibleUnreadAnchor.MAX_PAGES-1&&h.start==null&&UI.toasts==1,"with a page on the screen the search stays short, got "+h.loads);
    h=pages(0,true);check(h.shown&&h.loads==VisibleUnreadAnchor.MAX_PAGES-1&&h.scrollMessageId.id==8&&h.start==null,"read messages before them are shown after a few pages, got "+h.loads);
    // Only cached messages came back: what follows them isn't known yet.
    h=open(0,99,true,true,true,true,true);TdApi.Message[] same={new TdApi.Message(14,true)};h.prepareVisibleUnreadPageLocked(1,same);run();check(h.loads==2&&h.start==null&&h.asked.id==14,"the same place is asked for once more");
    h.prepareVisibleUnreadPageLocked(1,new TdApi.Message[]{new TdApi.Message(20,false),new TdApi.Message(14,true)});check(h.scrollMessageId.id==20&&h.start==null,"and the visible message after it is found");
    h=open(0,99,true,true,true,true,true);h.prepareVisibleUnreadPageLocked(1,same);run();h.prepareVisibleUnreadPageLocked(1,same);run();check(h.loads==2&&h.start!=null&&h.start.id==0,"only once");
    // In a forum topic the chat's last message is one of another topic.
    h=topic(14);check(h.loads==0&&h.start!=null&&h.start.id==0,"the end of the topic ends the search, requests "+h.loads);
    h=topic(20);check(h.loads==1&&h.start==null,"before it the search goes on");
    h=topic(5);check(h.loads==1&&h.start==null,"a last message older than the read position says nothing");
    h=topic(0);check(h.loads==1&&h.start==null,"nor does an unknown one");
    System.out.println("Only hidden unread messages: "+checks+" checks passed");
  }
}
"""

ROW_COUNT = r"""
import java.util.*;
public class RowHarness {
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class Message {long id=9;}static class Chat {int unreadCount=5;long lastReadInboxMessageId=1;Message lastMessage=new Message();}
  static class MoexMessageFilter {static boolean matches(Object t,Message m){return false;}}
  static class Views {void invalidate(){}}static class Emoji {void onAppear(){}}
  static final int FLAG_ATTACHED=256;int flags=FLAG_ATTACHED;Chat chat=new Chat();Object tdlib;Views currentViews=new Views();Emoji emojiStatusDrawable;boolean wasLastMessageFiltered;
  boolean shadowBannedUnreadCountValid;int shadowBannedUnreadCount,shadowBannedUnreadForRawCount,requests;long shadowBannedUnreadForLastReadInboxMessageId,shadowBannedUnreadForTopMessageId;
  long filteredPreviewRequestGeneration,filteredPreviewForLastMessageId,filteredPreviewRequestMessageId;Object filteredPreviewMessage;
  boolean isArchive(){return false;}void setText(){}long getTopMessageId(){return chat.lastMessage.id;}
  void refreshShadowBannedUnreadCount(){if((flags&FLAG_ATTACHED)==0)return;requests++;shadowBannedUnreadCountValid=true;shadowBannedUnreadForRawCount=5;shadowBannedUnreadForLastReadInboxMessageId=1;shadowBannedUnreadForTopMessageId=9;}
  METHODS
  public static void main(String[] args){
    RowHarness r=new RowHarness();r.onAttachToView();check(r.requests==1,"a shown row asks for its count");
    r.flags=0;r.flags=FLAG_ATTACHED;r.onAttachToView();check(r.requests==1,"scrolling away and back asks nothing");
    r.flags=0;r.refreshHiddenUsers();r.flags=FLAG_ATTACHED;r.onAttachToView();check(r.requests==2,"a row off the screen counts again after the hidden users changed");
    r.flags=0;r.refreshMessageFilter();r.flags=FLAG_ATTACHED;r.onAttachToView();check(r.requests==3,"and after the filter changed");
    r.refreshHiddenUsers();check(r.requests==4&&r.shadowBannedUnreadCountValid,"a shown row at once, keeping its number until then");
    System.out.println("Chat row counts: "+checks+" checks passed");
  }
}
"""

REPLY = r"""
import java.util.*;
public class ReplyHarness {
  @interface Nullable {}
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class TdApi {static class MessageTopic {int id;MessageTopic(int i){id=i;}int getConstructor(){return 1;}}static class MessageTopicSavedMessages {static final int CONSTRUCTOR=2;}static class Message {long chatId=5;MessageTopic topicId;Message(MessageTopic t){topicId=t;}}}
  static class Td {static boolean equalsTo(TdApi.MessageTopic a,TdApi.MessageTopic b){return a==b||a!=null&&b!=null&&a.id==b.id;}}
  static class Holder {TdApi.Message message;Holder(TdApi.Message m){message=m;}}
  static class ReplyInfo {Object tdlib;Holder message;Object quote;int checklistTaskId;String pollOptionId;long inChatId;TdApi.MessageTopic inTopicId;
    ReplyInfo(Object t,Holder m,Object q,int c,String p,long chat,TdApi.MessageTopic topic){tdlib=t;message=m;quote=q;checklistTaskId=c;pollOptionId=p;inChatId=chat;inTopicId=topic;}
    WITH_TOPIC
  }
  ReplyInfo reply;boolean destroyed,editing;long chat=5;TdApi.MessageTopic open;int shown;
  boolean isDestroyed(){return destroyed;}long getChatId(){return chat;}long getMessageThreadChatId(){return chat;}boolean isEditingMessage(){return editing;}TdApi.MessageTopic getMessageTopicId(){return open;}
  void showReply(Holder m,Object q,int c,String p,boolean a,boolean b){shown++;}
  RESTORE
  static ReplyHarness chat(TdApi.MessageTopic open){ReplyHarness h=new ReplyHarness();h.open=open;return h;}
  static ReplyInfo taken(ReplyHarness h,TdApi.MessageTopic own){return new ReplyInfo(null,new Holder(new TdApi.Message(own)),null,0,null,0,null).withTopic(h.getMessageThreadChatId(),h.getMessageTopicId());}
  public static void main(String[] args){
    ReplyHarness h=chat(null);h.restoreReply(5,taken(h,new TdApi.MessageTopic(7)));check(h.shown==1,"a reply to a message with a topic of its own, no topic open");
    h=chat(null);h.restoreReply(5,taken(h,null));check(h.shown==1,"without topics");
    h=chat(new TdApi.MessageTopic(7));h.restoreReply(5,taken(h,new TdApi.MessageTopic(7)));check(h.shown==1,"in its topic");
    h=chat(new TdApi.MessageTopic(7));ReplyInfo r=taken(h,new TdApi.MessageTopic(7));h.open=new TdApi.MessageTopic(8);h.restoreReply(5,r);check(h.shown==0,"another topic is open now");
    h=chat(null);r=taken(h,null);h.chat=6;h.restoreReply(5,r);check(h.shown==0,"another chat is open now");
    h=chat(null);r=taken(h,null);h.reply=r;h.restoreReply(5,r);h.reply=null;h.editing=true;h.restoreReply(5,r);h.editing=false;h.destroyed=true;h.restoreReply(5,r);h.destroyed=false;h.restoreReply(5,null);check(h.shown==0,"never over another reply or an edit");
    System.out.println("Reply put back: "+checks+" checks passed");
  }
}
"""


MENTION_BUTTON = r"""
import java.util.*;import java.util.concurrent.atomic.AtomicBoolean;
public class MentionButtonHarness {
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class TdApi {static class Object {int getConstructor(){return 0;}}static class MessageTopic {}static class Error extends Object {}static class SearchMessagesFilterUnreadMention {}
    static class Message {long id,chatId=5;Message(long i){id=i;}}
    static class FoundChatMessages extends Object {static final int CONSTRUCTOR=1;int getConstructor(){return 1;}int totalCount;Message[] messages;}
    static class SearchChatMessages {long from;int offset,limit;SearchChatMessages(long c,MessageTopic t,String q,java.lang.Object s,long from,int offset,int limit,java.lang.Object f){this.from=from;this.offset=offset;this.limit=limit;}}}
  static class MessageId {long id;MessageId(long c,long i){id=i;}}static final int HIGHLIGHT_MODE_NORMAL=1;
  static abstract class CancellableResultHandler {abstract void processResult(TdApi.Object o);}
  /** As the server: the total counts every unread mention, a page has those around the message asked from. */
  static class Tdlib {final TreeSet<Long> mentions=new TreeSet<>();final List<TdApi.SearchChatMessages> asked=new ArrayList<>();boolean fails;Tdlib client(){return this;}Tdlib ui(){return this;}void post(Runnable r){r.run();}
    void send(TdApi.SearchChatMessages q,CancellableResultHandler h){asked.add(q);if(asked.size()>5)throw new AssertionError("asked for ever");if(fails){h.processResult(new TdApi.Error());return;}
      TdApi.FoundChatMessages r=new TdApi.FoundChatMessages();r.totalCount=mentions.size();List<TdApi.Message> page=new ArrayList<>();
      if(q.from==0){for(long id:mentions.descendingSet())if(page.size()<q.limit)page.add(new TdApi.Message(id));}
      else {List<Long> newer=new ArrayList<>(mentions.tailSet(q.from,true));for(int i=Math.min(-q.offset,newer.size())-1;i>=0;i--)page.add(new TdApi.Message(newer.get(i)));}
      r.messages=page.toArray(new TdApi.Message[0]);h.processResult(r);}}
  static class Loader {long getChatId(){return 5;}TdApi.MessageTopic getTopicId(){return null;}boolean noteHiddenMention(TdApi.Message m){return false;}}
  static class TGMessage {long getBiggestId(){return 100;}}static class Adapter {TGMessage getTopMessage(){return new TGMessage();}}
  Tdlib tdlib=new Tdlib();Loader loader=new Loader();Adapter adapter=new Adapter();ArrayList<TdApi.Message> closestMentions;CancellableResultHandler mentionsHandler;long lastViewedMentionMessageId;List<Long> shown=new ArrayList<>();
  void readHiddenMentions(){}void highlightMessage(MessageId id,int mode,Object o,boolean b){shown.add(id.id);}
  METHOD
  public static void main(String[] args){
    MentionButtonHarness h=new MentionButtonHarness();h.tdlib.mentions.addAll(List.of(120L,130L));h.scrollToNextMention();check(h.shown.size()==1&&h.tdlib.asked.size()==1,"a mention near the place on the screen");
    h=new MentionButtonHarness();h.lastViewedMentionMessageId=500;h.tdlib.mentions.add(50L);h.scrollToNextMention();check(h.tdlib.asked.size()==2&&h.tdlib.asked.get(1).from==0&&h.shown.equals(List.of(50L)),"none there: looked for once from the end of the chat, "+h.shown);
    h=new MentionButtonHarness();h.scrollToNextMention();check(h.tdlib.asked.size()==1&&h.shown.isEmpty()&&h.mentionsHandler==null,"no mentions left");
    h=new MentionButtonHarness();h.tdlib.fails=true;h.scrollToNextMention();check(h.tdlib.asked.size()==1&&h.mentionsHandler==null,"after an error the next tap asks again");
    System.out.println("Mention button: "+checks+" checks passed");
  }
}
"""


ARRIVING = r"""
import java.util.*;
public class ArrivingHarness {
  static int checks;static void check(boolean ok,String message){checks++;if(!ok)throw new AssertionError(message);}
  static class TdApi {static class MessageTopic {final int id;MessageTopic(int id){this.id=id;}}static class MessageTopicForum extends MessageTopic {int forumTopicId;MessageTopicForum(int id){super(id);forumTopicId=id;}}static class Chat {long id;}static class Message {long chatId=5,id=9;MessageTopic topicId;boolean hidden=true;}}
  static class Td {static boolean matchesTopic(TdApi.MessageTopic t,TdApi.MessageTopic viewing){return viewing==null||t!=null&&t.id==viewing.id;}}
  static class TD {static boolean isScheduled(TdApi.Message m){return false;}}static class ThreadInfo {}static class TGMessage {static TGMessage valueOf(Object m,TdApi.Message x,TdApi.Chat c,ThreadInfo t,Object a){return new TGMessage();}}
  static class XgramForums {static boolean isInTopic(TdApi.Message m,int topic){return m.topicId!=null&&m.topicId.id==topic;}}static class MoexShadowUnreadManager {static boolean areHiddenUsersReady(Tdlib t){return true;}}
  static class MoexMessageFilter {static boolean shouldHideInChat(Tdlib t,TdApi.Message m,boolean channel){return m.hidden;}}
  static class Tdlib {int posted;TdApi.Chat chatStrict(long id){return new TdApi.Chat();}boolean isChannelChat(TdApi.Chat c){return false;}Tdlib ui(){return this;}void post(Runnable r){posted++;}}
  static class Loader {TdApi.MessageTopic comments,topic;int mentions,ends;TdApi.MessageTopic xgramTopicKey(){return comments!=null?comments:topic;}TdApi.MessageTopic getMessageTopicId(){return comments;}ThreadInfo getMessageThread(){return comments!=null?new ThreadInfo():null;}
    boolean noteHiddenMention(TdApi.Message m){mentions++;return true;}boolean noteFilteredMessage(TdApi.Message m){ends++;return true;}}
  static class Controller {void viewScheduledMessages(boolean b){}}
  Tdlib tdlib=new Tdlib();Loader loader=new Loader();Controller controller=new Controller();Object chatAdmins;int shown;boolean areScheduled(){return false;}boolean isFocused(){return true;}void viewFilteredEnd(){}int indexOfSentMessage(long c,long id){return -1;}void showMessage(long c,TGMessage m){shown++;}
  METHOD
  /** Whether a hidden message of a topic (0: none) is taken as one of the open history. */
  static boolean taken(TdApi.MessageTopic comments,TdApi.MessageTopic topic,int of){ArrivingHarness h=new ArrivingHarness();h.loader.comments=comments;h.loader.topic=topic;TdApi.Message m=new TdApi.Message();m.topicId=of==0?null:new TdApi.MessageTopic(of);h.onNewMessage(m);
    check(h.shown==0&&h.loader.mentions==h.loader.ends&&h.tdlib.posted==h.loader.ends,"not shown, both noted or none");return h.loader.ends==1;}
  public static void main(String[] args){
    check(taken(null,null,0)&&taken(null,null,3),"any message of an open chat");
    check(taken(new TdApi.MessageTopic(3),null,3),"one of the open comments");
    check(!taken(new TdApi.MessageTopic(3),null,4)&&!taken(new TdApi.MessageTopic(3),null,0),"comments of another post would be read unseen");
    check(taken(null,new TdApi.MessageTopicForum(3),3)&&!taken(null,new TdApi.MessageTopicForum(3),4),"one of the open topic only");
    ArrivingHarness h=new ArrivingHarness();TdApi.Message m=new TdApi.Message();m.hidden=false;h.onNewMessage(m);check(h.shown==1&&h.loader.ends==0,"others are shown");
    System.out.println("Arriving hidden messages: "+checks+" checks passed");
  }
}
"""


def arriving(source=None):
    body = block(MANAGER, "public void onNewMessage (final TdApi.Message message)").replace("moe.kirao.mgx.topics.", "")
    return {"ArrivingHarness.java": ARRIVING.replace("METHOD", source(body) if source else body)}


def plain(text):
    return text.replace("@Nullable ", "")


def mention_button(source=None):
    body = "\n".join(block(MANAGER, name) for name in ("public void scrollToNextMention ()", "private void setMentions (", "private void setMentionsImpl ("))
    return {"MentionButtonHarness.java": MENTION_BUTTON.replace("METHOD", source(body) if source else body)}


def viewed(source=None):
    text = VIEWED.replace("HIDDEN_MENTION", block(FILTER, "public static boolean isHiddenUnreadMention (")).replace(
        "LOADER_METHODS", "\n".join(plain(block(LOADER, name)) for name in ("public boolean noteHiddenMention (", "public @Nullable TdApi.Message pollHiddenMention ()"))).replace(
        "METHOD", "\n".join(block(MANAGER, name) for name in (
            "void viewFilteredEnd ()", "private void readHiddenMentions ()", "public void onViewportMeasure ()", "private void setMentionsImpl (")))
    return {"ViewedHarness.java": source(text) if source else text}


def opened(source=None):
    body = "\n".join(plain(block(LOADER, name)) for name in (
        "private long unreadSearchEnd (", "private @Nullable TdApi.Message[] prepareVisibleUnreadPageLocked (", "private TdApi.Message[] finishVisibleUnreadPage (",
        "private TdApi.Message[] finishVisibleUnreadPageLocked (", "private void continueUnreadSearch (", "private MessageId unreadSearchPage (", "private void loadUnreadSearchPage ("))
    return {"OpenedHarness.java": OPENED.replace("METHODS", source(body) if source else body),
            "org/thunderdog/challegram/component/chat/VisibleUnreadAnchor.java": ANCHOR.read_text(encoding="utf-8")}


def row(source=None):
    body = "\n".join(block(ROW, name) for name in (
        "public void onAttachToView ()", "private boolean isShadowBannedUnreadCountCurrent ()", "public void refreshMessageFilter ()",
        "public boolean refreshHiddenUsers ()", "private void forgetHiddenUnreadCountOffScreen ()"))
    return {"RowHarness.java": ROW_COUNT.replace("METHODS", source(body) if source else body)}


def reply(source=None):
    body = plain(block(CONTROLLER, "public void restoreReply ("))
    return {"ReplyHarness.java": REPLY.replace("WITH_TOPIC", plain(block(CONTROLLER, "public ReplyInfo withTopic (")))
            .replace("RESTORE", source(body) if source else body)}


class HiddenMessagesViewedTest(unittest.TestCase):
    def passes(self, files, main):
        result = run_java(files, main)
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def fails(self, files, main, old, new, message):
        def change(text):
            self.assertEqual(text.count(old), 1, old)
            return text.replace(old, new)
        result = run_java(files(change), main)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_hidden_end(self):
        self.passes(viewed(), "ViewedHarness")

    def test_negative_topic_searched_beyond_its_end(self):
        self.fails(opened, "OpenedHarness", "topic.lastMessage.id > boundary", "false", "the end of the topic ends the search")

    def test_only_hidden_unread(self):
        self.passes(opened(), "OpenedHarness")

    def test_row_off_screen(self):
        self.passes(row(), "RowHarness")

    def test_reply_put_back(self):
        self.passes(reply(), "ReplyHarness")

    def test_negative_failed_history_reads_the_chat(self):
        self.fails(viewed, "ViewedHarness", "if (!loader.isOnlyHiddenHistory()) {", "if (false) {", "whose history didn't load")

    def test_negative_mention_read_while_covered(self):
        self.fails(viewed, "ViewedHarness", "if (!isFocused || !canRead()) return;", "", "while the chat is covered")

    def test_negative_voice_message_shown_as_played(self):
        self.fails(viewed, "ViewedHarness", "!(message.content instanceof TdApi.MessageVoiceNote) &&", "", "would show as played")

    def test_negative_button_goes_to_a_hidden_mention(self):
        self.fails(viewed, "ViewedHarness", "if (!loader.noteHiddenMention(message)) {", "if (true) {", "the @ button goes to")

    def test_negative_mention_shown_again_is_read(self):
        self.fails(viewed, "ViewedHarness", "      if (!MoexMessageFilter.isHiddenUnreadMention(tdlib, message, loader.isChannel())) continue; // shown again meanwhile\n", "", "shown again before it was read")

    def test_arriving(self):
        self.passes(arriving(), "ArrivingHarness")

    def test_negative_comments_of_another_post(self):
        self.fails(arriving, "ArrivingHarness", "if (!Td.matchesTopic(message.topicId, loader.getMessageTopicId())) return; // not of the open comments\n", "", "would be read unseen")

    def test_mention_button(self):
        self.passes(mention_button(), "MentionButtonHarness")

    def test_negative_mention_button_gives_up(self):
        # As Telegram X has it: the flag is still false the first time.
        self.fails(mention_button, "MentionButtonHarness", "!isRetry.getAndSet(true)", "isRetry.getAndSet(true)", "looked for once from the end of the chat")

    def test_negative_mention_stays_unread(self):
        self.fails(viewed, "ViewedHarness", "void viewFilteredEnd () {\n    readHiddenMentions();", "void viewFilteredEnd () {", "read once")

    def test_negative_only_hidden_stays_empty(self):
        self.fails(opened, "OpenedHarness", "if (manager.getAdapter().getMessageCount() == 0) {", "if (false) {", "opens at the end")

    def test_negative_long_hidden_stretch_gives_up_early(self):
        self.fails(opened, "OpenedHarness", "navigation.setNothingShown(manager.getAdapter().getMessageCount() == 0, visibleFound);", "", "fifty pages")

    def test_negative_layout_is_not_followed_up(self):
        self.fails(viewed, "ViewedHarness", "      tdlib.ui().post(() -> {", "      ((Runnable) () -> {}).run(); Runnable never = (() -> {", "within a layout the check is put off")

    def test_negative_row_keeps_old_count(self):
        self.fails(row, "RowHarness", "shadowBannedUnreadCountValid = false;", "", "counts again after the hidden users changed")

    def test_negative_reply_compared_with_open_topic(self):
        self.fails(reply, "ReplyHarness", "replyTo.withTopic(getMessageThreadChatId(), getMessageTopicId()).inTopicId", "getMessageTopicId()", "no topic open")


if __name__ == "__main__":
    unittest.main()

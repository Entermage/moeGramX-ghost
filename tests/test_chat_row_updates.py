"""Rows of the chat list: changes while no activity is started, and the message shown instead of a filtered one.

The methods are the production ones of TGChat and BaseActivity, only what they call is a double. These checks don't
cover the drawing of the rows or the lifecycle of a real activity.
"""
from pathlib import Path
import re
import unittest

from test_forum_navigation_counters import run_java
from test_chat_navigation import block

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/org/thunderdog/challegram"
ROW = JAVA / "data/TGChat.java"
PREVIEW = JAVA / "data/ContentPreview.java"
ACTIVITY = JAVA / "BaseActivity.java"

HELD = r"""
import java.util.*;
public class HeldHarness {
  @interface Nullable {}
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class SystemClock {static long now=10_000;static long uptimeMillis(){return now;}}
  static class Config {static final boolean ENABLE_TEST_HOOKS=true;static final long CHAT_CHANGES_INTERVAL_MS=100;}
  static class BitwiseUtils {static int setFlag(int f,int b,boolean on){return on?f|b:f&~b;}}
  static class Choreographer {interface FrameCallback {void doFrame(long t);}static final Choreographer one=new Choreographer();static Choreographer getInstance(){return one;}
    final TreeMap<Long,FrameCallback> frames=new TreeMap<>();void postFrameCallbackDelayed(FrameCallback c,long d){long at=SystemClock.now+d;while(frames.containsKey(at))at++;frames.put(at,c);}void removeFrameCallback(FrameCallback c){frames.values().removeIf(x->x==c);}
    void run(long ms){long end=SystemClock.now+ms;while(!frames.isEmpty()&&frames.firstKey()<=end){Map.Entry<Long,FrameCallback> e=frames.pollFirstEntry();SystemClock.now=Math.max(SystemClock.now,e.getKey());e.getValue().doFrame(0);}SystemClock.now=end;}}
  static class View {}
  static class ViewController<T> {static ViewController<?> findRoot(View v){return null;}boolean isAttachedToNavigationController(){return true;}}
  static class Views {final List<View> views=new ArrayList<>();int invalidated;View findAnyTarget(){return views.isEmpty()?null:views.get(0);}void invalidate(){invalidated++;}boolean attachToView(View v){return views.add(v);}boolean detachFromView(View v){return views.remove(v);}boolean hasAnyTargetToInvalidate(){return !views.isEmpty();}}
  static class ForumUnreadBadges {static void attach(Object t,long c,Object o){}static void detach(Object t,long c,Object o){}}
  static class Helper {void attachToChat(long c,Object o){}void detachFromAnyChat(){}}
  static class TdApi {static class MessageContent {int getConstructor(){return 9;}}static class FormattedText {boolean customEmoji;}static class LinkPreview {boolean media;}
    static class MessageText extends MessageContent {static final int CONSTRUCTOR=1;FormattedText text=new FormattedText();LinkPreview linkPreview;int getConstructor(){return CONSTRUCTOR;}}
    static class MessageReactions {boolean isEmpty;}static class MessageInteractionInfo {MessageReactions reactions;}static class DraftMessageContentText {FormattedText text=new FormattedText();}static class DraftMessage {Object content=new DraftMessageContentText();}
    static class Message {long id;boolean filtered;String text;MessageContent content=new MessageText();MessageInteractionInfo interactionInfo;Message(long i,String t){id=i;text=t;}}static class Chat {long id=1,lastReadInboxMessageId;int unreadCount;Message lastMessage=new Message(1,"");DraftMessage draftMessage;}}
  static class TD {static boolean hasCustomEmoji(TdApi.FormattedText t){return t.customEmoji;}}static class Td {static boolean isEmpty(TdApi.MessageReactions r){return r==null||r.isEmpty;}}static class MediaPreview {static boolean hasMedia(TdApi.LinkPreview l){return l.media;}}
  static class MoexMessageFilter {static boolean matches(Object t,TdApi.Message m){return m.filtered;}}
  static class TGChat {
    static final int FLAG_ATTACHED=1<<8,FLAG_CHANGES_POSTED=1<<18,FLAG_CHANGES_HELD=1<<19,CHANGE_COUNTER=1,CHANGE_TIME=2,CHANGE_TEXT=4,CHANGE_TITLE=8;
    int flags,pendingChanges;long lastChangesLayoutAt,changesPendingSince;static long changesLagMax,changesLagSum,changesLagCount;
    static final ArrayList<TGChat> chatsWithChanges=new ArrayList<>();static boolean isChangesFramePosted,changesHeld;
    static final Choreographer.FrameCallback changesFrame=t->layoutPostedChanges(false);
    final Views currentViews=new Views();final Helper statusHelper=new Helper();final Object tdlib=null;final TdApi.Chat chat=new TdApi.Chat();long getChatId(){return chat.id;}
    int texts,animated,shownUnread,hidden;boolean known=true;String shownText="";
    void setText(){pendingChanges&=~CHANGE_TEXT;texts++;shownText=text();}String text(){return showDraft()?"draft":chat.lastMessage.text;}void setTime(){}void layoutTitle(boolean b){}boolean usesForumTopicBadge(){return false;}boolean showDraft(){return chat.unreadCount==0&&chat.draftMessage!=null;}void scheduleShadowBannedUnreadRefresh(){}
    boolean isUnreadCountKnown(){return known;}int number(){return known?chat.unreadCount-hidden:chat.unreadCount;}
    void setCounter(boolean allow){int number=number();if(shownUnread!=number&&allow&&needAnimateChanges())animated++;shownUnread=number;}
    void top(TdApi.Message m){updateTopMessage(1,m);}void unread(int count){updateChatReadInbox(1,0,count);}
    void message(String text){top(new TdApi.Message(chat.lastMessage.id+1,text));unread(chat.unreadCount+1);}
    static final int KINDS=5;
    TdApi.Message loading(String text,int kind){TdApi.Message m=new TdApi.Message(chat.lastMessage.id+1,text);TdApi.MessageText c=(TdApi.MessageText)m.content;if(kind==0)m.content=new TdApi.MessageContent();else if(kind==1)c.text.customEmoji=true;else if(kind==2){c.linkPreview=new TdApi.LinkPreview();c.linkPreview.media=true;}
      else if(kind==3){m.interactionInfo=new TdApi.MessageInteractionInfo();m.interactionInfo.reactions=new TdApi.MessageReactions();}else m.filtered=true;return m;}
    boolean isCurrent(){return shownText.equals(text())&&shownUnread==number()&&pendingChanges==0;}
    ROW_METHODS
  }
  static class FragmentActivity {void onStart(){}void onStop(){}}
  static class TGCallService {static void checkIncomingNotification(){}}
  static class BaseActivity extends FragmentActivity {boolean isRequestingMicForCall;static int startedCount;boolean isStarted;
    ACTIVITY_METHODS
  }
  static TGChat row(){TGChat r=new TGChat();r.attachToView(new View());return r;}
  static final Choreographer frames=Choreographer.one;
  public static void main(String[] args){
    BaseActivity main=new BaseActivity();main.onStart();TGChat a=row(),b=row();
    a.message("1");check(!a.isCurrent(),"put off to the next frame");frames.run(200);check(a.isCurrent()&&a.texts==1&&a.animated==1,"a change on screen, animated");

    main.onStop();
    for(int i=0;i<50;i++){a.message("a"+i);b.message("b"+i);frames.run(500);}
    check(a.texts==1&&b.texts==0,"nothing is laid out for nobody");check(frames.frames.isEmpty(),"and no frame is asked for");
    b.message("last");SystemClock.now+=5;long lags=TGChat.changesLagCount;
    main.onStart();check(a.isCurrent()&&b.isCurrent(),"every row is current before the first frame");
    check(a.texts==2&&b.texts==1,"laid out once each");check(a.animated==1&&b.animated==0,"without an animation");
    check(a.currentViews.invalidated==2&&b.currentViews.invalidated==1,"drawn again");check(TGChat.changesLagCount==lags,"the wait isn't a lag");
    check(TGChat.chatsWithChanges.isEmpty()&&frames.frames.isEmpty(),"nothing left");
    a.message("again");check(!a.isCurrent(),"at most once in 100 ms, as before");frames.run(200);check(a.isCurrent()&&a.animated==2,"then as ever");

    // Changed just before the stop, and just before the return
    a.message("before the stop");main.onStop();frames.run(1000);check(a.isCurrent()&&a.texts==4,"the frame was asked for");a.message("and once more");frames.run(1000);check(a.texts==4,"waits");
    main.onStart();check(a.isCurrent(),"shown on return");main.onStop();a.message("at once");main.onStart();check(a.isCurrent(),"even less than 100 ms after the last layout");

    // Another activity on top, e.g. a call: the next one starts before the one below stops
    BaseActivity call=new BaseActivity();call.onStart();main.onStop();a.message("call");frames.run(200);check(a.isCurrent(),"another activity can be seen");
    main.onStart();call.onStop();a.message("back");frames.run(200);check(a.isCurrent(),"back in the first one");
    call.onStart();call.onStop();a.message("over");frames.run(200);check(a.isCurrent(),"the first one stayed started below");
    main.onStop();main.onStop();main.onStart();a.message("twice");frames.run(200);check(a.isCurrent(),"a second stop doesn't break the count");

    // Rows that leave their view meanwhile
    main.onStop();View v=b.currentViews.findAnyTarget();b.message("gone");b.detachFromView(v);check(TGChat.chatsWithChanges.isEmpty(),"a row without a view isn't kept, its activity may be destroyed");
    int texts=b.texts;main.onStart();check(b.texts==texts,"not laid out off the screen");b.attachToView(v);check(b.isCurrent(),"but once it is shown");
    main.onStop();b.message("while bound");b.detachFromView(v);b.attachToView(v);b.message("and again");main.onStart();check(b.isCurrent(),"bound again while nobody looked");
    main.onStop();main=new BaseActivity();main.onStart();a.message("new");frames.run(200);check(a.isCurrent(),"the activity was created again");

    // The number: a row keeps it until it is known how many of the new messages are hidden, e.g. during a long scan
    TGChat c=row();c.hidden=1;c.unread(5);frames.run(200);check(c.shownUnread==4,"without the hidden one");
    main.onStop();c.message("known");check(c.shownUnread==5,"the number isn't held");c.known=false;c.message("unknown");c.unread(300);frames.run(5000);check(c.shownUnread==5,"keeps its number");
    main.onStart();check(c.shownUnread==5&&c.shownText.equals("unknown"),"the number of all messages, with the hidden ones");frames.run(5000);check(c.shownUnread==5,"nor later");
    c.known=true;c.hidden=100;c.unread(301);frames.run(200);check(c.shownUnread==201,"and then the real one");
    c.message("just before the stop");main.onStop();c.message("and after");c.known=false;c.unread(500);main.onStart();check(c.shownUnread==203,"known when it was posted, got "+c.shownUnread);c.known=true;frames.run(200);
    main.onStop();c.hidden=0;c.unread(400);c.unread(3);check(c.shownUnread==3,"read on another device");c.known=false;c.unread(2);check(c.shownUnread==2,"fewer: at once, as ever");c.known=true;main.onStart();check(c.shownUnread==2&&c.animated==2,"without an animation of the number, got "+c.animated);

    // A row that asks TDLib or loads something isn't left for the first frame: it would show a placeholder
    for(int kind=0;kind<TGChat.KINDS;kind++){
      main.onStop();texts=a.texts;a.message("held");frames.run(500);check(a.texts==texts,"held");
      a.top(a.loading("loading "+kind,kind));check(a.texts==texts,"at the next frame");frames.run(500);check(a.isCurrent()&&a.texts==texts+1,"loaded while nobody looks, kind "+kind);
      for(int i=0;i<10;i++){SystemClock.now+=1;a.top(a.loading("more "+i,kind));}int before=a.texts;frames.run(500);check(a.isCurrent()&&a.texts==before+1,"at most once in 100 ms");
      a.unread(a.chat.unreadCount+1);frames.run(500);b.message("beside it");a.message("ordinary");texts=a.texts;int other=b.texts;frames.run(500);check(a.texts==texts&&b.texts==other&&frames.frames.isEmpty(),"held again");
      b.top(b.loading("late",kind));main.onStart();check(a.isCurrent()&&b.isCurrent()&&TGChat.chatsWithChanges.isEmpty()&&frames.frames.isEmpty(),"all at once on return");
      check((a.flags&(TGChat.FLAG_CHANGES_POSTED|TGChat.FLAG_CHANGES_HELD))==0,"and free again");
    }
    // A link without a picture and an empty list of reactions load nothing. Nor does a deleted message
    main.onStop();TdApi.Message link=a.loading("link",2);((TdApi.MessageText)link.content).linkPreview.media=false;link.interactionInfo=new TdApi.MessageInteractionInfo();texts=a.texts;a.top(link);frames.run(500);check(a.texts==texts,"a plain link is held");
    main.onStart();check(a.isCurrent(),"and shown on return");
    // Read on another device: the draft is shown instead of the message, with its own custom emoji
    TGChat d=row();d.message("unread");frames.run(200);d.chat.draftMessage=new TdApi.DraftMessage();main.onStop();texts=d.texts;d.unread(0);frames.run(500);check(d.texts==texts,"a draft of plain text is held");
    main.onStart();check(d.isCurrent()&&d.shownText.equals("draft"),"the draft on return");d.unread(1);frames.run(200);((TdApi.DraftMessageContentText)d.chat.draftMessage.content).text.customEmoji=true;
    main.onStop();texts=d.texts;d.unread(0);frames.run(500);check(d.isCurrent()&&d.texts==texts+1,"a draft with a custom emoji isn't");main.onStart();

    // Changed right before the stop: laid out at the frame it was posted for
    int shown=b.animated;b.message("posted");main.onStop();frames.run(500);check(b.isCurrent(),"as before");check(b.animated==shown,"nobody sees an animation");main.onStart();
    b.message("posted again");main.onStop();main.onStart();check(b.isCurrent()&&b.animated==shown,"nor on return");
    System.out.println("Held chat rows: "+checks+" checks passed");
  }
}
"""

FILTERED = r"""
import java.util.*;
public class FilteredHarness {
  @interface Nullable {}
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class TdApi {static class Message {long id;boolean hidden;Message(long i,boolean h){id=i;hidden=h;}}static class Messages {Message[] messages;Messages(Message... m){messages=m;}}static class Error {}static class Chat {long id;Message lastMessage;}
    static class GetChatHistory {long chat,from;GetChatHistory(long c,long f,int o,int l,boolean local){chat=c;from=f;if(o!=0||l!=100||local)throw new AssertionError("another request");}}}
  static class MoexMessageFilter {static long revision;static long revision(Tdlib t){return revision;}static boolean matches(Tdlib t,TdApi.Message m){return m.hidden;}}
  static class UI {static boolean ui=true;static boolean inUiThread(){return ui;}}
  interface Handler {void onResult(TdApi.Messages m,TdApi.Error e);}
  static class Tdlib {final List<TdApi.GetChatHistory> asked=new ArrayList<>();final List<Handler> handlers=new ArrayList<>();final List<Runnable> posts=new ArrayList<>(),delayed=new ArrayList<>();
    void send(TdApi.GetChatHistory r,Handler h){asked.add(r);handlers.add(h);}Tdlib ui(){return this;}void post(Runnable r){posts.add(r);}void postDelayed(Runnable r,long d){if(d!=250)throw new AssertionError("gap");delayed.add(r);}
    void run(){while(!posts.isEmpty())posts.remove(0).run();}void gap(){while(!delayed.isEmpty())delayed.remove(0).run();}
    void answer(TdApi.Message... m){handlers.remove(0).onResult(new TdApi.Messages(m),null);run();}void fail(){handlers.remove(0).onResult(null,new TdApi.Error());run();}}
  static class Views {int invalidated;void invalidate(){invalidated++;}}
  static class TGChat {
    static final int FILTERED_PREVIEW_PAGE_SIZE=100,FILTERED_PREVIEW_MAX_PAGES=3;static final long FILTERED_PREVIEW_PAGE_GAP_MS=250;
    static final ArrayList<FilteredPreviewRequest> filteredPreviewRequests=new ArrayList<>();
    final Tdlib tdlib;final TdApi.Chat chat=new TdApi.Chat();final Views currentViews=new Views();boolean isDestroyed;
    long filteredPreviewForLastMessageId,filteredPreviewRequestMessageId,filteredPreviewRequestGeneration;TdApi.Message filteredPreviewMessage;String shown="";
    TGChat(Tdlib t,long id,long top){tdlib=t;chat.id=id;chat.lastMessage=new TdApi.Message(top,true);setText();}
    void setText(){if(chat.lastMessage==null){shown="none";return;}if(!chat.lastMessage.hidden){shown=""+chat.lastMessage.id;return;}
      TdApi.Message f=filteredPreviewForLastMessageId==chat.lastMessage.id?filteredPreviewMessage:null;if(f!=null&&!f.hidden){shown=""+f.id;}else{shown="filtered";requestFilteredPreview(chat.lastMessage.id);}}
    void top(long id,boolean hidden){chat.lastMessage=new TdApi.Message(id,hidden);setText();}
    void refresh(){filteredPreviewRequestGeneration++;filteredPreviewForLastMessageId=0;filteredPreviewRequestMessageId=0;filteredPreviewMessage=null;setText();}
    void destroy(){isDestroyed=true;filteredPreviewRequestGeneration++;}
    METHODS
  }
  static TdApi.Message hidden(long id){return new TdApi.Message(id,true);}static TdApi.Message seen(long id){return new TdApi.Message(id,false);}
  static boolean idle(){return TGChat.filteredPreviewRequests.isEmpty();}
  public static void main(String[] args){
    Tdlib t=new Tdlib();TGChat a=new TGChat(t,5,100),b=new TGChat(t,5,100),c=new TGChat(t,5,100);
    check(t.asked.size()==1&&t.asked.get(0).chat==5&&t.asked.get(0).from==100,"rows of three folders ask once");
    t.answer(hidden(100),hidden(99),seen(98));check(a.shown.equals("98")&&b.shown.equals("98")&&c.shown.equals("98"),"all of them get the answer");
    check(a.currentViews.invalidated==1&&c.currentViews.invalidated==1&&idle(),"and are drawn again");
    a.setText();check(t.asked.size()==1,"known from now on");
    a.top(110,true);b.top(110,true);c.top(110,true);check(t.asked.size()==2,"the next filtered message, once again");

    // The row that asked goes, the others still wait. One of them shows a new message by now.
    a.destroy();b.top(120,false);t.answer(hidden(109),seen(97));check(a.shown.equals("filtered")&&b.shown.equals("120")&&c.shown.equals("97")&&idle(),"only the row that still waits");
    b.top(110,true);check(t.asked.size()==3&&b.shown.equals("filtered"),"the message is on top again: asked again");t.answer(seen(97));check(b.shown.equals("97"),"answered");

    // Pages: 250 ms apart, three at most, for as long as any row waits
    t=new Tdlib();a=new TGChat(t,5,100);b=new TGChat(t,5,100);t.answer(hidden(90),hidden(80));check(t.asked.size()==1&&t.delayed.size()==1,"a pause before the next page");
    a.destroy();c=new TGChat(t,5,100);t.gap();check(t.asked.size()==2&&t.asked.get(1).from==80,"goes on for the other rows");t.answer(hidden(70));t.gap();check(t.asked.size()==3&&t.asked.get(2).from==70,"the third page");
    t.answer(hidden(60));check(t.asked.size()==3&&t.delayed.isEmpty()&&idle(),"the last one");check(b.shown.equals("filtered")&&c.shown.equals("filtered")&&b.currentViews.invalidated==1,"nothing to show, for both");
    b.setText();c.setText();check(t.asked.size()==3,"and not asked again for the same message");
    t=new Tdlib();a=new TGChat(t,5,100);b=new TGChat(t,5,100);t.answer(hidden(90));a.destroy();b.top(130,false);t.gap();check(t.asked.size()==1&&idle(),"no row waits any more: no next page");
    t=new Tdlib();a=new TGChat(t,5,100);a.destroy();t.answer(hidden(90));check(t.delayed.isEmpty()&&idle(),"nor a pause for it");

    // An error: every row may ask again
    t=new Tdlib();a=new TGChat(t,5,100);b=new TGChat(t,5,100);t.fail();check(idle(),"over");a.setText();b.setText();check(t.asked.size()==2,"asked again after an error, once");t.answer(seen(50));check(a.shown.equals("50")&&b.shown.equals("50"),"with an answer");

    // Another filter, chat or account: not the same question
    t=new Tdlib();a=new TGChat(t,5,100);MoexMessageFilter.revision++;b=new TGChat(t,5,100);check(t.asked.size()==2,"an answer of the filter before isn't taken");
    a.refresh();check(t.asked.size()==2,"a row built again after the change joins the new request");t.answer(seen(40));check(a.shown.equals("filtered")&&b.shown.equals("filtered"),"the old one is for nobody");t.answer(seen(41));check(a.shown.equals("41")&&b.shown.equals("41")&&idle(),"the new one for both");
    t=new Tdlib();a=new TGChat(t,5,100);b=new TGChat(t,6,100);Tdlib other=new Tdlib();c=new TGChat(other,5,100);check(t.asked.size()==2&&other.asked.size()==1,"other chats and accounts");
    other.answer(seen(30));check(c.shown.equals("30")&&a.shown.equals("filtered"),"answered for its own account");t.answer(seen(31));t.answer(seen(32));check(a.shown.equals("31")&&b.shown.equals("32")&&idle(),"each its own");

    // Rows built on the TDLib thread aren't ready for the answer to an earlier request
    t=new Tdlib();a=new TGChat(t,5,100);UI.ui=false;b=new TGChat(t,5,100);UI.ui=true;check(t.asked.size()==2&&TGChat.filteredPreviewRequests.size()==1,"alone");
    t.answer(seen(20));check(a.shown.equals("20")&&b.shown.equals("filtered"),"not from the UI thread's request");t.answer(seen(20));check(b.shown.equals("20")&&idle(),"but from its own");

    // A fallback that is hidden by now: the row that takes it doesn't ask in circles
    t=new Tdlib();a=new TGChat(t,5,100);b=new TGChat(t,5,100);TdApi.Message late=seen(10);Handler h=t.handlers.remove(0);h.onResult(new TdApi.Messages(late),null);late.hidden=true;t.run();check(a.shown.equals("filtered")&&b.shown.equals("filtered")&&t.asked.size()==1&&idle(),"no new request");
    System.out.println("Shared filtered previews: "+checks+" checks passed");
  }
}
"""


def row_methods(*signatures):
    return "\n".join(block(ROW, signature) for signature in signatures)


def held_harness():
    return HELD.replace("ROW_METHODS", row_methods(
        "public boolean updateTopMessage (long chatId, @Nullable TdApi.Message message)",
        "public boolean updateChatReadInbox (long chatId, final long lastReadInboxMessageId, final int unreadCount)",
        "private void postChanges (int changes)", "private boolean isPlainText ()", "public static void setChangesHeld (boolean areHeld)",
        "private static void postChangesFrame ()", "private static void layoutPostedChanges (boolean allAtOnce)",
        "private void applyChanges ()", "public boolean needAnimateChanges ()", "public void attachToView (View view)",
        "public void detachFromView (View view)", "private void setViewAttached (boolean isAttached)",
    )).replace("ACTIVITY_METHODS", "\n".join(block(ACTIVITY, signature) for signature in (
        "private void setStarted (boolean isStarted)", "protected void onStart ()", "protected void onStop ()")))


class ChatRowUpdatesTest(unittest.TestCase):
    def passes(self, name, source):
        result = run_java({name + ".java": source}, name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("checks passed", result.stdout)

    def fails(self, message, name, source, old, new):
        self.assertIn(old, source)
        result = run_java({name + ".java": source.replace(old, new)}, name)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_changes_wait_while_no_activity_is_started(self):
        source = held_harness()
        self.passes("HeldHarness", source)
        self.fails("nothing is laid out for nobody", "HeldHarness", source, "TGChat.setChangesHeld(startedCount == 0);", "")
        self.fails("even less than 100 ms after the last layout", "HeldHarness", source,
                   "else if (allAtOnce || (chat.flags & FLAG_CHANGES_HELD) == 0 &&", "else if ((allAtOnce || (chat.flags & FLAG_CHANGES_HELD) == 0) &&")
        self.fails("nobody sees an animation", "HeldHarness", source, "view == null || changesHeld", "view == null")
        self.fails("the number isn't held", "HeldHarness", source, "if ((pendingChanges & CHANGE_COUNTER) != 0) {", "if (false) {")
        self.fails("keeps its number", "HeldHarness", source, "pendingChanges &= ~CHANGE_COUNTER;", "")
        for kind, condition in enumerate((None, "!TD.hasCustomEmoji(content.text)", "!MediaPreview.hasMedia(content.linkPreview)",
                                          "!Td.isEmpty(message.interactionInfo.reactions)", "!MoexMessageFilter.matches(tdlib, message)")):
            if condition:
                self.fails(f"loaded while nobody looks, kind {kind}", "HeldHarness", source, condition, "false" if kind == 3 else "true")
        self.fails("ClassCastException", "HeldHarness", source, "message.content.getConstructor() != TdApi.MessageText.CONSTRUCTOR", "false")
        self.fails("a draft with a custom emoji isn't", "HeldHarness", source, "if (showDraft() && ", "if (false && ")

    def test_plain_text_asks_and_loads_nothing(self):
        # A refresher replaces the text later. One for a message with text only would have to be known to isPlainText()
        content = block(PREVIEW, "private static ContentPreview getContentPreview (")
        text = content[content.index("case TdApi.MessageText.CONSTRUCTOR: {"):]
        text = text[:text.index("\n      case ")]
        self.assertIn("isUrl", text)
        self.assertNotIn("efresher", text)
        self.assertEqual(content.count(".setRefresher("), 3)
        self.assertIn("if (message.mediaAlbumId != 0 && TD.getCombineMode(message) != TD.COMBINE_MODE_NONE) {\n      refresher = ", content)
        self.assertNotIn("TdApi.MessageText.", block(JAVA / "data/TD.java", "public static int getCombineMode (TdApi.Message message)"))
        # Every link that gives a row a picture is known to hasMedia()
        media = JAVA / "component/chat/MediaPreview.java"
        row = block(media, "public static MediaPreview valueOf (Tdlib tdlib, TdApi.Message message, @Nullable ContentPreview preview, int size, int cornerRadius, boolean thumbnailOnly)")
        row = row[:row.index("case TdApi.MessageRichMessage.CONSTRUCTOR")]
        pictures = self.link_types_that_return(row)
        self.assertGreaterEqual(len(pictures), 6)
        self.assertEqual(pictures - self.link_types_that_return(block(media, "public static boolean hasMedia (TdApi.LinkPreview linkPreview)")), set())

    @staticmethod
    def link_types_that_return(source):
        types, labels = set(), []
        for part in re.split(r"case TdApi\.(?=LinkPreviewType)", source)[1:]:
            name, body = part.split(".CONSTRUCTOR:", 1)
            labels.append(name)
            if body.strip():  # otherwise the next label shares its body
                if "return" in body.split("default:")[0]:
                    types.update(labels)
                labels = []
        return types

    def test_no_activity_skips_the_count(self):
        # An activity that overrides these without calling super would keep every chat row as it was
        for path in JAVA.rglob("*.java"):
            text = path.read_text(encoding="utf-8")
            if "extends BaseActivity" in text:
                self.assertNotIn("void onStart ()", text, path.name)
                self.assertNotIn("void onStop ()", text, path.name)
        self.assertNotIn("setStarted", block(ACTIVITY, "public void onPause ()"))
        # Reactions animate on their own, without needAnimateChanges
        self.assertIn("setReactions(UI.inUiThread() && !changesHeld)", block(ROW, "public boolean setTime ()"))

    def test_rows_of_a_chat_share_the_filtered_preview_request(self):
        source = FILTERED.replace("METHODS", row_methods(
            "private void requestFilteredPreview (long lastMessageId)",
            "private boolean isFilteredPreviewAwaited (long lastMessageId, long requestGeneration)",
            "private static final class FilteredPreviewRequest",
            "private void completeFilteredPreviewRequest (long lastMessageId, @Nullable TdApi.Message fallback)",
        ))
        self.passes("FilteredHarness", source)
        self.fails("rows of three folders ask once", "FilteredHarness", source, "boolean isShared = UI.inUiThread();", "boolean isShared = false;")
        self.fails("not from the UI thread's request", "FilteredHarness", source.replace("t.asked.size()==2&&TGChat.filteredPreviewRequests.size()==1", "true"),
                   "boolean isShared = UI.inUiThread();", "boolean isShared = true;")


if __name__ == "__main__":
    unittest.main()

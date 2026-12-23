"""Production methods of screens that did needless work, run with UI doubles. Not a device test.

* WallpaperView keeps an inverted pattern in a hardware layer, and only then.
* MainController does not request a layout of the header on each download progress event.
* DownloadsController builds a page of rows before it goes to the main thread.
* ProfileController does not request a topic a second time while it opens, but does when the first focus comes late.
* MessageDetailsController asks for an author once, unless the lookup failed.
* SettingHolder releases the media of the personal channel row, also when only the screen is destroyed, and the row
  still works when it is reused.
"""
from pathlib import Path
import unittest

from test_chat_navigation import block
from test_preview_filter import run_java

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java"
BASE = JAVA / "org/thunderdog/challegram"
WALLPAPER = BASE / "component/chat/WallpaperView.java"
CHAT = BASE / "ui/MessagesController.java"
MAIN = BASE / "ui/MainController.java"
PROFILE = BASE / "ui/ProfileController.java"
HOLDER = BASE / "ui/SettingHolder.java"
CONTROLLER = BASE / "navigation/ViewController.java"
DOWNLOADS = JAVA / "moe/kirao/mgx/ui/DownloadsController.java"
DETAILS = JAVA / "moe/kirao/mgx/ui/MessageDetailsController.java"

CHECK = r'''
  static int checks;
  static void check(boolean yes,String why){checks++;if(!yes)throw new AssertionError(why);}
'''


class WallpaperLayerTest(unittest.TestCase):
    def test_layer_only_for_a_visible_inverted_pattern_in_bubbles(self):
        harness = r'''
public class LayerHarness {
  static final int LAYER_TYPE_NONE=0,LAYER_TYPE_HARDWARE=2;
  static class TGBackground {boolean inverted;TGBackground(boolean i){inverted=i;}boolean isPatternInverted(){return inverted;}}
  static class Manager {boolean bubbles=true;boolean useBubbles(){return bubbles;}}
  Manager manager=new Manager();TGBackground wallpaper;float alpha=1f;int layer,changes;
  float getAlpha(){return alpha;}int getLayerType(){return layer;}
  void setLayerType(int type,Object paint){layer=type;changes++;}
  __METHOD__
  __CHECK__
  public static void main(String[] args){
    LayerHarness v=new LayerHarness();
    v.updateLayer();check(v.layer==0&&v.changes==0,"no wallpaper needs no layer");
    v.wallpaper=new TGBackground(false);v.updateLayer();check(v.changes==0,"other wallpapers draw directly");
    v.wallpaper=new TGBackground(true);v.updateLayer();check(v.layer==2&&v.changes==1,"inverted pattern is kept in a layer");
    v.updateLayer();check(v.changes==1,"an unchanged choice must not touch the view");
    v.manager.bubbles=false;v.updateLayer();check(v.layer==0&&v.changes==2,"reused for a channel without bubbles");
    v.manager.bubbles=true;v.alpha=0f;v.updateLayer();check(v.layer==0&&v.changes==2,"a transparent view gets no layer");
    v.alpha=1f;v.updateLayer();check(v.layer==2,"back in a chat with bubbles");
    v.wallpaper=null;v.updateLayer();check(v.layer==0,"wallpaper removed");
    System.out.println("Wallpaper layer: "+checks+" production checks passed");
  }
}
'''.replace("__METHOD__", block(WALLPAPER, "public void updateLayer ()")).replace("__CHECK__", CHECK)
        run_java({"LayerHarness.java": harness}, "LayerHarness")

    def test_layer_follows_every_input(self):
        call = "updateLayer();"
        self.assertIn(call, block(WALLPAPER, "protected void onAttachedToWindow ()"))
        self.assertIn(call, block(WALLPAPER, "public void onChatStyleChanged ("))
        direct = block(WALLPAPER, "private void setWallpaper (")
        self.assertLess(direct.index("this.wallpaper = wallpaper;"), direct.index(call))
        faded = block(WALLPAPER, "public void onFactorChangeFinished (")
        self.assertLess(faded.index("wallpaper = previewWallpaper;"), faded.index(call))
        # setLayerType invalidates the view, so from onDraw it would draw again and again.
        self.assertNotIn(call, block(WALLPAPER, "protected void onDraw (Canvas c)"))
        # A controller that is reused for another chat: useBubbles() is known once updateView has opened it.
        # That includes the search and event log branches, which return before the ordinary openChat.
        reused = block(CHAT, "public void setArguments (Arguments args)")
        self.assertLess(reused.index("updateView();"), reused.index("wallpaperView.updateLayer();"))


class HeaderMarginsTest(unittest.TestCase):
    def test_progress_events_do_not_request_a_layout(self):
        harness = r'''
public class HeaderHarness {
  static class TdApi {static class UpdateFileDownloads {long totalSize;}}
  static class ViewGroup {static class MarginLayoutParams {int leftMargin,rightMargin;}}
  static class Pad {
    int l,t,r,b,layouts;
    int getPaddingLeft(){return l;}int getPaddingRight(){return r;}int getPaddingTop(){return t;}int getPaddingBottom(){return b;}
    void setPadding(int l,int t,int r,int b){if(this.l==l&&this.t==t&&this.r==r&&this.b==b)return;this.l=l;this.t=t;this.r=r;this.b=b;layouts++;}
  }
  static class RecyclerView extends Pad {
    boolean clip=true;ViewGroup.MarginLayoutParams params=new ViewGroup.MarginLayoutParams();
    ViewGroup.MarginLayoutParams getLayoutParams(){return params;}void setLayoutParams(ViewGroup.MarginLayoutParams p){layouts++;}
    boolean getClipToPadding(){return clip;}
    void setClipToPadding(boolean value){clip=value;layouts++;} // as androidx: also for the same value
  }
  static class ViewPagerHeaderViewCompact extends Pad {RecyclerView recycler=new RecyclerView();RecyclerView getRecyclerView(){return recycler;}}
  static class Cell {ViewPagerHeaderViewCompact view=new ViewPagerHeaderViewCompact();Object getView(){return view;}}
  static class Screen {static int dp(float v){return (int)v;}}
  static class Lang {static boolean rtl(){return false;}}
  static class Passcode {static Passcode instance(){return new Passcode();}boolean isEnabled(){return false;}}
  static class Tdlib {TdApi.UpdateFileDownloads downloads;TdApi.UpdateFileDownloads fileDownloads(){return downloads;}}
  Tdlib tdlib=new Tdlib();Cell headerCell=new Cell();boolean displayTabsAtBottom(){return false;}
  __METHOD__
  __CHECK__
  public static void main(String[] args){
    HeaderHarness h=new HeaderHarness();RecyclerView list=h.headerCell.view.recycler;
    h.checkHeaderMargins();
    check(!list.clip&&list.l==12&&list.r==12,"first call sets up the list");
    int layouts=list.layouts,header=h.headerCell.view.layouts,right=h.headerCell.view.r;
    h.tdlib.downloads=new TdApi.UpdateFileDownloads();h.tdlib.downloads.totalSize=1;
    for(int i=0;i<320;i++)h.checkHeaderMargins();
    check(list.layouts==layouts,"progress events must not request a layout, got "+(list.layouts-layouts));
    check(h.headerCell.view.layouts==header+1&&h.headerCell.view.r==right+48,"room for the downloads button is still made, once");
    System.out.println("Header margins: "+checks+" production checks passed");
  }
}
'''.replace("__METHOD__", block(MAIN, "private void checkHeaderMargins ()")).replace("__CHECK__", CHECK)
        run_java({"HeaderHarness.java": harness}, "HeaderHarness")


class DownloadsPageTest(unittest.TestCase):
    def test_rows_are_built_before_the_main_thread(self):
        harness = r'''
import java.util.*;
public class DownloadsHarness {
  @interface Nullable {}
  interface ResultHandler<T> {void onResult(T result,Object error);}
  static class TdApi {
    static class Content {int type;Content(int t){type=t;}int getConstructor(){return type;}}
    static class Video {String fileName="",mimeType;Object minithumbnail,thumbnail,video;}
    static class MessageVideo extends Content {static final int CONSTRUCTOR=1;Video video=new Video();MessageVideo(){super(1);}}
    static class Document {String name;Document(String n,String m,Object a,Object b,Object c){name=n;}}
    static class Message {Content content;Message(Content c){content=c;}}
    static class FileDownload {int fileId,completeDate;Message message;boolean isPaused;FileDownload(int id,int date,Message m){fileId=id;completeDate=date;message=m;}}
    static class FoundFileDownloads {FileDownload[] files;String nextOffset;FoundFileDownloads(String next,FileDownload... f){files=f;nextOffset=next;}}
    static class SearchFileDownloads {String offset;SearchFileDownloads(String q,boolean a,boolean c,String offset,int limit){this.offset=offset;}}
  }
  static class Td {static boolean isAudio(TdApi.Content c){return c.type==2;}}
  static class StringUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
  static class R {static class string {static final int Video=1;}static class id {static final int btn_file=1,btn_clearRecentDownloads=2;}}
  static class Lang {static String getString(int id){return "Video";}}
  static class InlineResult<T> {
    static int built;TdApi.Message message;InlineResult(){built++;}
    InlineResult<T> setMessage(TdApi.Message m){message=m;return this;}
    static InlineResult<?> valueOf(Object c,Object t,TdApi.Message m){return m.content.type==9?null:new InlineResultCommon(c,t,m,null).setMessage(m);}
  }
  static class InlineResultCommon extends InlineResult<Object> {
    boolean track=true;TdApi.Document document;
    InlineResultCommon(Object c,Object t,TdApi.Message m,TdApi.Document d){document=d;}void setIsTrack(boolean v){track=v;}
  }
  static class SparseArrayCompat<T> extends TreeMap<Integer,T> {}
  static class ListItem {static final int TYPE_SHADOW_TOP=1,TYPE_SHADOW_BOTTOM=2;ListItem(int t){}}
  static class Adapter {
    int indexOfViewByIdAndValue(int a,int b){return 0;}int indexOfViewById(int a){return 0;}int getItemCount(){return 1;}
    void setItem(int p,ListItem i){}void removeItem(int p){}void addItem(int p,ListItem i){}void addItems(int p,ListItem... i){}
  }
  static class Tdlib {
    TdApi.SearchFileDownloads request;ResultHandler<TdApi.FoundFileDownloads> handler;int sent;
    void send(TdApi.SearchFileDownloads f,ResultHandler<TdApi.FoundFileDownloads> h){request=f;handler=h;sent++;}
  }
  static final int PAGE_SIZE=100,ACTIVE_HEADER_POSITION=1;
  Object context=new Object();Tdlib tdlib=new Tdlib();Adapter adapter=new Adapter();boolean isLoaded;int cells;
  ArrayList<TdApi.FileDownload> active=new ArrayList<>(),completed=new ArrayList<>();ArrayList<Integer> removed=new ArrayList<>();
  SparseArrayCompat<InlineResult<?>> results=new SparseArrayCompat<>();ArrayDeque<Runnable> ui=new ArrayDeque<>();
  void runOnUiThreadOptional(Runnable r){ui.add(r);}void flush(){while(!ui.isEmpty())ui.remove().run();}
  void buildCells(){cells++;}void removeDownload(int id){removed.add(id);}void updatePauseAllButton(){}
  ListItem newDownloadItem(TdApi.FileDownload d){return new ListItem(0);}ListItem newSectionHeader(boolean c){return new ListItem(0);}
  TdApi.FileDownload findDownload(int id){for(TdApi.FileDownload d:active)if(d.fileId==id)return d;for(TdApi.FileDownload d:completed)if(d.fileId==id)return d;return null;}
  __METHODS__
  __CHECK__
  static TdApi.Message message(int type){return new TdApi.Message(type==1?new TdApi.MessageVideo():new TdApi.Content(type));}
  public static void main(String[] args){
    DownloadsHarness h=new DownloadsHarness();h.load("");
    h.tdlib.handler.onResult(new TdApi.FoundFileDownloads("next",new TdApi.FileDownload(1,0,message(0)),new TdApi.FileDownload(2,5,message(1)),
      new TdApi.FileDownload(3,5,null),new TdApi.FileDownload(4,5,message(9))),null);
    check(InlineResult.built==2,"the rows of the page are built in the TDLib callback");
    check(h.results.isEmpty()&&h.active.isEmpty()&&h.completed.isEmpty()&&h.removed.isEmpty(),"screen state waits for the main thread");
    h.flush();
    check(InlineResult.built==2,"nothing is built again on the main thread");
    check(h.active.size()==1&&h.completed.size()==1&&h.results.size()==2,"rows are added on the main thread");
    check(((InlineResultCommon)h.results.get(2)).document.name.equals("Video"),"a video is still shown as a file");
    check(h.removed.equals(Arrays.asList(3,4)),"downloads that cannot be shown are removed");
    check(h.tdlib.sent==2&&h.tdlib.request.offset.equals("next")&&h.cells==0&&!h.isLoaded,"the next page follows");
    h.tdlib.handler.onResult(new TdApi.FoundFileDownloads("",new TdApi.FileDownload(5,9,message(2))),null);
    // A live update that came after the page is applied after it.
    h.updateFileAddedToDownloads(new TdApi.FileDownload(6,0,message(0)),null);
    h.flush();
    check(h.isLoaded&&h.cells==1&&h.completed.get(0).fileId==5,"the last page sorts and shows the list");
    check(!((InlineResultCommon)h.results.get(5)).track,"audio is not shown as a track");
    check(h.active.get(0).fileId==6&&h.active.size()==2,"live update order is kept");
    DownloadsHarness failed=new DownloadsHarness();failed.load("");failed.tdlib.handler.onResult(null,new Object());failed.flush();
    check(failed.isLoaded&&failed.cells==1,"an error shows the empty list");
    System.out.println("Downloads page: "+checks+" production checks passed");
  }
}
'''
        methods = "\n".join(block(DOWNLOADS, s) for s in (
            "private void load (String offset)",
            "private @Nullable InlineResult<?> createResult (",
            "private void addDownload (",
            "public void updateFileAddedToDownloads ("))
        methods = methods.replace("TdApi.DownloadedFileCounts counts", "Object counts")
        run_java({"DownloadsHarness.java": harness.replace("__METHODS__", methods).replace("__CHECK__", CHECK)}, "DownloadsHarness")


class TopicProfileTest(unittest.TestCase):
    def test_topic_is_requested_once_while_opening(self):
        harness = r'''
import java.util.*;
public class TopicProfileHarness {
  interface Handler<T> {void onResult(T result,Object error);}
  static class TdApi {
    static class ForumTopic {}static class Link {String link="link";}
    static class GetForumTopic {GetForumTopic(long c,int t){}}static class GetForumTopicLink {GetForumTopicLink(long c,int t){}}
  }
  static class ForumTopicList {static TdApi.ForumTopic peekTopic(Object t,long c,int id){return null;}}
  static class XgramTopicMute {static void onSettings(Object t,long c,TdApi.ForumTopic topic){}}
  static class ForumRequests {
    static ArrayList<Handler<TdApi.ForumTopic>> sent=new ArrayList<>();
    static void send(Object t,Object owner,TdApi.GetForumTopic f,Handler<TdApi.ForumTopic> h){sent.add(h);}
  }
  static class Tdlib {void send(TdApi.GetForumTopicLink f,Handler<TdApi.Link> h){h.onResult(new TdApi.Link(),null);}}
  static class Adapter {void notifyDataSetChanged(){}void updateValuedSettingById(int id){}void setFactorLocked(boolean b){}}
  static class ComplexRecyclerView extends Adapter {}
  static class R {static class id {static final int btn_xgramTopicLink=1;}}
  static class Chat {long id=7;}
  static class Parent {void onFocus(){}}
  static class SystemClock {static long now=1;static long elapsedRealtime(){return now;}}
  static class Profile extends Parent {
    Tdlib tdlib=new Tdlib();Chat chat=new Chat();int xgramTopicId=9,changed;TdApi.ForumTopic xgramTopic;String xgramTopicLink;
    Adapter baseAdapter=new Adapter(),pagerAdapter=new Adapter();Object baseRecyclerView=new ComplexRecyclerView();boolean oneShot;
    boolean isEditing(){return false;}void runOnUiThreadOptional(Runnable r){r.run();}void xgramOnTopicChanged(){changed++;}
    __METHODS__
  }
  __CHECK__
  static int sent(){return ForumRequests.sent.size();}
  static void answer(TdApi.ForumTopic topic){ForumRequests.sent.get(sent()-1).onResult(topic,topic==null?new Object():null);}
  public static void main(String[] args){
    Profile p=new Profile();p.xgramLoadTopic();answer(new TdApi.ForumTopic());SystemClock.now+=300;p.onFocus();
    check(sent()==1&&p.changed==1,"the answer that arrived while the page opened is enough");
    p.onFocus();check(sent()==2,"coming back after editing or muting still reloads");
    ForumRequests.sent.clear();p=new Profile();p.xgramLoadTopic();answer(null);p.onFocus();
    check(sent()==2,"the first focus repeats a failed request");
    answer(new TdApi.ForumTopic());check(p.changed==1&&p.xgramTopic!=null,"and its answer is shown");
    ForumRequests.sent.clear();p=new Profile();p.xgramLoadTopic();p.onFocus();
    check(sent()==2,"a running request is handed to the queue, which merges it");
    // Restored below another page: the answer comes at once, the first focus only when the user goes back.
    ForumRequests.sent.clear();p=new Profile();p.xgramLoadTopic();answer(new TdApi.ForumTopic());SystemClock.now+=60_000;p.onFocus();
    TdApi.ForumTopic renamed=new TdApi.ForumTopic();
    check(sent()==2,"a late first focus asks for the changes made since");
    answer(renamed);check(p.xgramTopic==renamed&&p.changed==2,"and shows them");
    ForumRequests.sent.clear();p=new Profile();p.xgramTopicId=0;p.onFocus();p.onFocus();
    check(sent()==0,"an ordinary profile requests no topic");
    System.out.println("Topic profile: "+checks+" production checks passed");
  }
}
'''
        source = PROFILE.read_text(encoding="utf-8")
        fields = [line for line in source.splitlines() if " XGRAM_TOPIC_FRESH_MS = " in line or " long xgramTopicReceivedAt;" in line]
        self.assertEqual(len(fields), 2)
        methods = "\n".join(fields + [block(PROFILE, s) for s in (
            "private void xgramLoadTopic ()", "private boolean xgramTopicIsFresh ()", "public void onFocus ()")])
        methods = methods.replace("moe.kirao.mgx.topics.", "")
        run_java({"TopicProfileHarness.java": harness.replace("__METHODS__", methods).replace("__CHECK__", CHECK)}, "TopicProfileHarness")


class AuthorLookupTest(unittest.TestCase):
    def test_a_found_author_is_kept_and_a_failed_lookup_is_repeated(self):
        harness = r'''
import java.util.*;
public class AuthorHarness {
  @interface NotNull {}
  interface RunnableData<T> {void runWithData(T data);}
  static class ChatUtils {
    record AuthorInfo(long id,String name,String username) {}
    static AuthorInfo local;static ArrayList<RunnableData<AuthorInfo>> requests=new ArrayList<>();
    static AuthorInfo resolveUserLocal(Object t,long id){return local;}
    static void processAuthorRequest(Object t,long id,RunnableData<AuthorInfo> after){requests.add(after);}
  }
  Object tdlib;ChatUtils.AuthorInfo fetchedAuthor;long getAuthorId(){return 5;}
  __METHOD__
  __CHECK__
  public static void main(String[] args){
    AuthorHarness h=new AuthorHarness();ArrayList<ChatUtils.AuthorInfo> got=new ArrayList<>();
    h.fetchAuthor(got::add);ChatUtils.requests.get(0).runWithData(new ChatUtils.AuthorInfo(5,null,null));
    check(got.size()==1&&got.get(0).name()==null,"a failed lookup is reported");
    h.fetchAuthor(got::add);check(ChatUtils.requests.size()==2,"and tried again");
    ChatUtils.requests.get(1).runWithData(new ChatUtils.AuthorInfo(5,"Name",null));
    h.fetchAuthor(got::add);h.fetchAuthor(got::add);
    check(ChatUtils.requests.size()==2&&got.size()==4&&got.get(3).name().equals("Name"),"a found author is asked for once");
    ChatUtils.local=new ChatUtils.AuthorInfo(5,"Current name","user");h.fetchAuthor(got::add);
    check(got.get(4)==ChatUtils.local,"a user who is known by now comes first");
    System.out.println("Author lookup: "+checks+" production checks passed");
  }
}
'''.replace("__METHOD__", block(DETAILS, "private void fetchAuthor (")).replace("__CHECK__", CHECK)
        run_java({"AuthorHarness.java": harness}, "AuthorHarness")


class PersonalChannelRowTest(unittest.TestCase):
    def test_row_releases_its_media_and_can_be_reused(self):
        harness = r'''
import java.util.*;
public class RowHarness {
  static class Context {}
  static class FrameLayoutFix {FrameLayoutFix(Context c){}}
  interface AttachDelegate {void attach();void detach();}
  interface Destroyable {void performDestroy();}
  static class Media implements AttachDelegate,Destroyable {
    boolean attached=true,loaded=true,forced;
    public void attach(){attached=true;}public void detach(){attached=false;}public void performDestroy(){loaded=false;}void forceLayout(){forced=true;}
  }
  static class SmallChatView extends Media {}
  static class CustomTextView extends Media {
    boolean async=true;CustomTextView(){TGLegacyManager.instance().addEmojiListener(this);}void setAllowAsync(boolean v){async=v;}
    public void performDestroy(){super.performDestroy();TGLegacyManager.instance().removeEmojiListener(this);}
  }
  static class TGLegacyManager {
    static TGLegacyManager m=new TGLegacyManager();static TGLegacyManager instance(){return m;}ArrayList<Object> listeners=new ArrayList<>();
    void addEmojiListener(Object o){listeners.add(o);}void removeEmojiListener(Object o){listeners.remove(o);}
  }
  static class ViewController {
    ArrayList<Destroyable> destroyListeners;
    __ADD__
    void destroy(){__NOTIFY__}
  }
  static void register(ViewController themeProvider,ProfileChatWrapView wrapView){__REGISTER__}
  __CLASS__
  __CHECK__
  public static void main(String[] args){
    ArrayList<Object> listeners=TGLegacyManager.instance().listeners;
    SmallChatView chat=new SmallChatView();CustomTextView text=new CustomTextView();
    ProfileChatWrapView row=new ProfileChatWrapView(new Context(),chat,text);
    row.attach();row.detach();check(!chat.attached&&!text.attached,"a row that left the screen releases its receivers");
    row.attach();check(chat.attached&&text.attached&&text.async&&listeners.size()==1,"back on the screen as before");
    row.detach();row.performDestroy();
    check(!chat.loaded&&!text.loaded&&listeners.isEmpty(),"a recycled row holds no media");
    check(!text.async&&chat.forced,"the next text is laid out with the row, and the title is measured again");
    row.attach();check(text.async&&listeners.size()==1,"a reused row follows emoji loading again");
    row.detach();row.performDestroy();row.performDestroy();check(listeners.isEmpty(),"recycled, then dropped from the pool");
    // A screen that never destroys its list, as the own Settings: only the controller is destroyed.
    chat=new SmallChatView();text=new CustomTextView();row=new ProfileChatWrapView(new Context(),chat,text);
    ViewController screen=new ViewController();register(screen,row);row.attach();screen.destroy();
    check(!chat.loaded&&!text.loaded&&listeners.isEmpty(),"a destroyed screen leaves no media behind");
    row.performDestroy();check(listeners.isEmpty(),"a screen that also destroys its list may do it again");
    register(null,row);
    System.out.println("Personal channel row: "+checks+" production checks passed");
  }
}
'''.replace("__CLASS__", block(HOLDER, "private static class ProfileChatWrapView ")).replace("__CHECK__", CHECK)
        row = self.row_source()
        register = row[row.index("if (themeProvider != null) {\n          // Not every screen"):]
        harness = harness.replace("__REGISTER__", register[:register.index("}") + 1])
        harness = harness.replace("__ADD__", block(CONTROLLER, "public final void addDestroyListener ("))
        destroy = block(CONTROLLER, "public void destroy ()")
        notify = destroy[destroy.index("if (destroyListeners != null) {"):]
        harness = harness.replace("__NOTIFY__", notify[:notify.index("} else {")])
        run_java({"RowHarness.java": harness}, "RowHarness")

    def row_source(self):
        source = HOLDER.read_text(encoding="utf-8")
        row = source[source.index("        int textLeftMargin = Screen.dp(72f);\n        int textRightMargin"):]
        return row[:row.index("return new SettingHolder(wrapView);")]

    def test_every_screen_with_the_row_is_its_provider(self):
        # The row is released through the controller that the adapter was made with.
        screens = [path for path in JAVA.rglob("*.java") if "new ListItem(ListItem.TYPE_CHAT_PROFILE" in path.read_text(encoding="utf-8")]
        self.assertEqual({path.name for path in screens}, {"ProfileController.java", "SettingsController.java"})
        for path in screens:
            source = path.read_text(encoding="utf-8")
            self.assertEqual(source.count("new SettingsAdapter("), source.count("new SettingsAdapter(this)"), path.name)
            self.assertIn("super.destroy();", block(path, "public void destroy ()"), path.name)
        adapter = (BASE / "ui/SettingsAdapter.java").read_text(encoding="utf-8")
        self.assertIn("(View.OnClickListener) context : null, context);", adapter)

    def test_row_uses_the_wrapper(self):
        row = self.row_source()
        self.assertIn("new ProfileChatWrapView(context, chatView, subtitleView)", row)
        # SettingsAdapter finds the views by their position.
        self.assertLess(row.index("wrapView.addView(chatView);"), row.index("wrapView.addView(timeView);"))
        self.assertLess(row.index("wrapView.addView(timeView);"), row.index("wrapView.addView(textColumn);"))
        self.assertLess(row.index("textColumn.addView(subtitleView"), row.index("textColumn.addView(membersView"))


if __name__ == "__main__":
    unittest.main()

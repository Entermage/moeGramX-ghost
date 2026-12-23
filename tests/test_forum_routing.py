"""Run how a forum's topic list is placed on the screens: as Telegram X places a chat."""
import unittest

from test_chat_open_latency import ROOT, method, run_java

JAVA = ROOT / 'app/src/main/java'

HARNESS = r"""
import java.util.*;
public class RoutingHarness {
  static class TdApi {static class Chat {}}
  static class org {static class thunderdog {static class challegram {static class ui {static class MainController extends ForumTopicsController {MainController(Object c,Object t){super(c,t);}Object getValue(){return this;}} static class PasscodeController extends TdlibDelegate {}}}}}
  static class ForumTopicsController {
    static class Arguments {Arguments(TdApi.Chat c){}}
    Arguments arguments;ForumTopicsController(Object c,Object t){}void setArguments(Arguments a){arguments=a;}
  }
  static class NavigationController {
    final ArrayList<Object> stack=new ArrayList<>();boolean destroyed;String done="";
    boolean isDestroyed(){return destroyed;}boolean isEmpty(){return stack.isEmpty();}int getStackSize(){return stack.size();}
    void initController(Object c){done+="init ";stack.add(c);}void setControllerAnimated(Object c,boolean forward,boolean saveFirst){done+="replace "+forward+" "+saveFirst;}
    NavigationController getStack(){return this;}void insert(Object c,int i){done+="chats under it";stack.add(i,c);}
  }
  static class Activity {NavigationController navigation;boolean busy;NavigationController navigation(){return navigation;}boolean isNavigationBusy(){return busy;}}
  static class TdlibDelegate {Activity activity=new Activity();Activity context(){return activity;}Object tdlib(){return null;}}
  static boolean openTopicList(TdlibDelegate d,TdApi.Chat c,boolean replaceContext){d.activity.navigation.done+="over it "+replaceContext;return true;}
  METHOD
  static void check(String why,String expected,int screens,boolean replace,boolean busy,boolean destroyed){
    TdlibDelegate d=new TdlibDelegate();NavigationController n=d.activity.navigation=new NavigationController();for(int i=0;i<screens;i++)n.stack.add(i);
    d.activity.busy=busy;n.destroyed=destroyed;boolean opened=openRoutedTopicList(d,new TdApi.Chat(),replace);
    if(!n.done.equals(expected)||opened==expected.isEmpty())throw new AssertionError(why+": "+opened+" "+n.done);
  }
  public static void main(String[] args){
    check("from the chat list","over it false",1,true,false,false);
    check("over other screens: they go, as for a chat","replace true true",3,true,false,false);
    check("over other screens, to come back to","over it false",3,false,false,false);
    check("nothing on screen yet","init chats under it",0,true,false,false);
    check("nothing on screen yet, busy starting","init chats under it",0,false,true,false);
    check("a second tap while the first slides in","",1,true,true,false);
    check("a second tap over other screens","",3,false,true,false);
    check("closed","",3,true,false,true);
    TdlibDelegate locked=new org.thunderdog.challegram.ui.PasscodeController();NavigationController n=locked.activity.navigation=new NavigationController();n.stack.add(0);n.stack.add(locked);
    if(!openRoutedTopicList(locked,new TdApi.Chat(),false)||!n.done.equals("over it true"))throw new AssertionError("back asks for the passcode again: "+n.done);
    n.done="";if(!openRoutedTopicList(locked,new TdApi.Chat(),true)||!n.done.equals("replace true true"))throw new AssertionError("unlocked from the chat list: "+n.done);
    TdlibDelegate none=new TdlibDelegate();if(openRoutedTopicList(none,new TdApi.Chat(),true))throw new AssertionError("no navigation");
    System.out.println("routing checks passed");
  }
}
"""

PICKER = r"""
import java.util.*;
public class PickerHarness {
  static class TdApi {static class ForumTopic {}static class ForumTopics {ForumTopic[] topics={new ForumTopic(),new ForumTopic(),new ForumTopic()};}static class Error {}static class GetForumTopics {GetForumTopics(long c,String q,int a,boolean b,boolean d,int e,long f,int g,int limit){if(limit!=100)throw new AssertionError();}}}
  interface Handler {void onResult(TdApi.ForumTopics r,TdApi.Error e);}interface RunnableData<T> {}static class PickedTopic {}
  static class Tdlib {int asked;boolean fails;void send(TdApi.GetForumTopics q,Handler h){asked++;if(fails)h.onResult(null,new TdApi.Error());else h.onResult(new TdApi.ForumTopics(),null);}Tdlib ui(){return this;}void post(Runnable r){r.run();}}
  static class ViewController<T> {Tdlib tdlib=new Tdlib();Tdlib tdlib(){return tdlib;}boolean isDestroyed(){return false;}}
  static class UI {static void showError(TdApi.Error e){shown=-1;}}
  static class ForumTopicList {int size;boolean end,remembered;ForumTopicList(int size,boolean end,boolean remembered){this.size=size;this.end=end;this.remembered=remembered;}int size(){return size;}boolean isEndReached(){return end;}boolean isRemembered(){return remembered;}}
  static int shown;static List<TdApi.ForumTopic> loadedTopics(ForumTopicList l){return Collections.nCopies(l.size,new TdApi.ForumTopic());}
  static void showTopicPicker(ViewController<?> c,long chat,List<TdApi.ForumTopic> topics,RunnableData<PickedTopic> r){shown=topics.size();}
  METHOD
  static void check(String why,ForumTopicList l,boolean fails,int asked,int topics){ViewController<Object> c=new ViewController<>();c.tdlib.fails=fails;shown=0;showTopicPicker(c,7,l,null);if(c.tdlib.asked!=asked||shown!=topics)throw new AssertionError(why+": "+c.tdlib.asked+" "+shown);}
  public static void main(String[] args){
    check("all topics are loaded",new ForumTopicList(2,true,false),false,0,2);check("only the first page is",new ForumTopicList(20,false,false),false,1,3);
    check("what was known before may lack a new topic",new ForumTopicList(2,true,true),false,1,3);check("offline it is all there is",new ForumTopicList(2,true,true),true,1,2);
    check("nothing to choose from",new ForumTopicList(0,false,false),true,1,-1);
  }
}
"""


class ForumRoutingTest(unittest.TestCase):
    def run_picker(self, change=None):
        body = method((JAVA / 'moe/kirao/mgx/topics/XgramForums.java').read_text(), 'private static void showTopicPicker (ViewController<?> context, long chatId, ForumTopicList list,')
        if change:
            self.assertEqual(body.count(change[0]), 1)
            body = body.replace(*change)
        return run_java('PickerHarness', PICKER.replace('METHOD', body))

    def test_topic_picker(self):
        result = self.run_picker()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_picker_of_remembered_topics_is_rejected(self):
        result = self.run_picker(('list.isRemembered() || ', ''))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('what was known before may lack a new topic', result.stderr)

    def run_routing(self, change=None):
        body = method((JAVA / 'moe/kirao/mgx/topics/XgramForums.java').read_text(), 'public static boolean openRoutedTopicList (')
        if change:
            self.assertEqual(body.count(change[0]), 1)
            body = body.replace(*change)
        return run_java('RoutingHarness', HARNESS.replace('METHOD', body))

    def test_production_routing(self):
        result = self.run_routing()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_second_tap_is_rejected(self):
        result = self.run_routing(('context.context().isNavigationBusy()', 'false'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('a second tap while the first slides in', result.stderr)

    def test_passcode_screen_left_is_rejected(self):
        result = self.run_routing(('context instanceof org.thunderdog.challegram.ui.PasscodeController', 'false'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('back asks for the passcode again', result.stderr)

    def test_callers(self):
        # As TdlibUi.openChat for a chat: the screens over the chat list go unless asked to keep them, and who waits for
        # the chat to open is told only if it does. The profile goes back to the topic list it was opened from.
        chat = (JAVA / 'org/thunderdog/challegram/telegram/TdlibUi.java').read_text()
        self.assertIn('openRoutedTopicList(context, chat, (options & CHAT_OPTION_KEEP_STACK) == 0);\n        if (opened && after != null) {', chat)
        profile = (JAVA / 'org/thunderdog/challegram/ui/ProfileController.java').read_text()
        self.assertIn('(c instanceof MessagesController || c instanceof moe.kirao.mgx.topics.ForumTopicsController) && c.getChatId() == chat.id', profile)


if __name__ == '__main__':
    unittest.main()

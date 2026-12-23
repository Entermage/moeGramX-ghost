"""Two panes: the chat list under the "select a chat" placeholder is clipped but ready, and seen again after a fold.

The production methods of MoexTwoPane run against doubles of the views and of the navigation: the double measures only
views that aren't gone, as a pager creates its lists once it is measured. The width of the rows is checked with the
production split of the window. Real measuring and drawing need a device.
"""
from pathlib import Path
import unittest

from test_forum_navigation_counters import run_java
from test_chat_navigation import block

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java"
PANE = JAVA / "moe/kirao/mgx/layout/MoexTwoPane.java"
POLICY = JAVA / "moe/kirao/mgx/layout/MoexTwoPaneLayoutPolicy.java"
ROW = JAVA / "org/thunderdog/challegram/data/TGChat.java"

HARNESS = r"""
import java.util.*;import moe.kirao.mgx.layout.MoexTwoPaneLayoutPolicy;
public class RootHarness {
  @interface Nullable {}
  static int checks;static void check(boolean b,String m){checks++;if(!b)throw new AssertionError(m);}
  static class Gravity {static final int LEFT=3,TOP=48;}static class Rect {}
  static class Screen {static int window=1800;static int dp(float v){return Math.round(v);}static int currentWidth(){return window;}}
  static class Log {static void e(String s,Throwable t){}}static class Lang {static boolean rtl;static boolean rtl(){return rtl;}}
  static class MoexConfig {static boolean twoPaneLayout=true;}
  static class View {static final int VISIBLE=0,GONE=8;int visibility=VISIBLE,measured;Rect clip;int getMeasuredWidth(){return measured;}ViewGroup.LayoutParams params=new ViewGroup.MarginLayoutParams();ViewGroup parent;
    void setVisibility(int v){visibility=v;}void setClipBounds(Rect r){clip=r;}void setLayoutParams(ViewGroup.LayoutParams p){params=p;}ViewGroup.LayoutParams getLayoutParams(){return params;}}
  static class ViewGroup extends View {static class LayoutParams {static final int MATCH_PARENT=-1;}static class MarginLayoutParams extends LayoutParams {int leftMargin,rightMargin;}
    final List<View> children=new ArrayList<>();void addView(View v,int i){children.add(i,v);v.parent=this;}void removeView(View v){children.remove(v);v.parent=null;}int indexOfChild(View v){return children.indexOf(v);}int getChildCount(){return children.size();}void requestLayout(){}}
  static class FrameLayout {static class LayoutParams extends ViewGroup.MarginLayoutParams {LayoutParams(int w,int h){}LayoutParams(int w,int h,int g){}}}
  static class Views {static void removeFromParent(View v){if(v.parent!=null)v.parent.removeView(v);}}
  static class DividerView extends View {DividerView(Object c){}}static class HandleView extends View {HandleView(Object c){}void cancelDrag(){}}
  static class Tdlib {}
  static class ViewController<T> {final Activity context;ViewController<?> parent;NavigationController navigation;final View view=new View();boolean destroyed;ViewController(Activity c){context=c;}
    Activity context(){return context;}ViewController<?> getParentOrSelf(){return parent!=null?parent:this;}NavigationController navigationController(){return navigation;}View getValue(){return view;}boolean isDestroyed(){return destroyed;}}
  static class MainController extends ViewController<Void> {final Tdlib tdlib;final ViewController<Void> page;final View header=new View();MainController(Activity c,Tdlib t){super(c);tdlib=t;page=new ViewController<>(c);page.parent=this;}
    Tdlib tdlib(){return tdlib;}View getCustomHeaderCell(){return header;}void onFocus(){}}
  static class NavigationStack {interface ChangeListener {void onStackChanged(NavigationStack s);}final List<ViewController<?>> all=new ArrayList<>();ChangeListener listener;void addChangeListener(ChangeListener l){listener=l;}
    int size(){return all.size();}ViewController<?> get(int i){return all.get(i);}void changed(){if(listener!=null)listener.onStackChanged(this);}}
  static class NavigationController {final Activity context;final ViewGroup view=new ViewGroup();final NavigationStack stack=new NavigationStack();boolean destroyed;static int listWidth;static boolean fails;
    NavigationController(Activity c,boolean b){context=c;}NavigationStack getStack(){return stack;}ViewGroup getValue(){return view;}boolean isDestroyed(){return destroyed;}void destroy(){destroyed=true;}void onBlur(){}void onFocus(){}
    int getStackSize(){return stack.size();}ViewController<?> getCurrentStackItem(){return stack.size()>0?stack.get(stack.size()-1):null;}void addViewUnderHeader(View v){view.addView(v,0);}
    void initController(MainController c){if(fails)throw new RuntimeException("no left pane");stack.all.clear();stack.all.add(c);c.navigation=this;view.addView(c.view,0);listWidth=MoexTwoPane.chatListWidth(c.page);stack.changed();}
    void open(ViewController<?> c){ViewController<?> below=getCurrentStackItem();stack.all.add(c);stack.changed();view.addView(c.view,0);c.navigation=this;view.removeView(below.view);below.navigation=null;}
    ViewController<?> below(){ViewController<?> c=stack.get(stack.size()-2);view.addView(c.view,0);c.navigation=this;c.view.setVisibility(View.VISIBLE);return c;}
    void back(){below();ViewController<?> top=stack.all.remove(stack.size()-1);stack.changed();view.removeView(top.view);}
    void cancelledSwipe(){ViewController<?> c=below();view.removeView(c.view);c.navigation=null;}
    void replaceRoot(MainController c){View old=stack.size()>0?getCurrentStackItem().view:null;stack.all.clear();stack.changed();if(old!=null)view.removeView(old);stack.all.add(c);c.navigation=this;view.addView(c.view,0);stack.changed();}
    void start(MainController c){stack.all.add(c);stack.changed();c.navigation=this;view.addView(c.view,0);}}
  static class Activity {MoexTwoPane panes;MoexTwoPane moexTwoPane(){return panes;}void notifyBackPressAvailabilityChanged(){}}
  static class MoexTwoPane {
    static final float GUTTER_DP=12f,HANDLE_HEIGHT_DP=72f;final Activity context;final NavigationController navigation;final ViewGroup container=new ViewGroup();NavigationController leftNavigation;MainController leftMain;View divider,placeholder,underlay,hiddenRootView,hiddenHeaderCell;HandleView handle;
    boolean isActive,destroyed,updating,activityFocused=true;int leftWidth,dragListWidth=-1,listStart,listEnd,chatStart,chatEnd,gutterStart,gutterEnd;volatile int chatPaneWidth,listPaneWidth;
    MoexTwoPane(Activity c){context=c;c.panes=this;navigation=new NavigationController(c,true);container.addView(new View(),0);container.addView(navigation.view,1);navigation.stack.addChangeListener(s->update());}
    MainController mainRoot(){return navigation.stack.size()>0&&navigation.stack.get(0) instanceof MainController?(MainController)navigation.stack.get(0):null;}
    int usableWindowWidthDp(){return container.measured>0?container.measured:Screen.window;}int windowHeightDp(){return 1500;}int computeLeftWidth(){return MoexTwoPaneLayoutPolicy.defaultListWidthDp(usableWindowWidthDp());}
    void updateHighlight(){}void syncRootHeader(){}void focusLeft(){}View focusedChatView(){return null;}static void restoreChatFocus(View v){}View createPlaceholder(){return new View();}void cancelExpandedResize(){}
    METHODS
  }
  static void frame(MoexTwoPane p){for(View v:p.navigation.view.children)if(v.visibility==View.VISIBLE)v.measured=p.isActive?p.chatPaneWidth:p.container.measured;}
  static void resize(MoexTwoPane p,int width){Screen.window=width;p.update();p.container.measured=width;if(p.isActive)p.computeSplit(width);frame(p);p.update();frame(p);}
  static void shown(MainController root,String when){check(root.view.visibility==View.VISIBLE&&root.view.clip==null&&root.header.clip==null,when+": an invisible root view");}
  static void covered(MoexTwoPane p,MainController root,String when){check(root.view.clip!=null&&p.placeholder.visibility==View.VISIBLE,when+": the root is drawn under the placeholder");check(root.view.visibility==View.VISIBLE,when+": the lists of the root aren't ready for a fold");}
  static MoexTwoPane start(int width,Tdlib tdlib){Screen.window=width;Activity a=new Activity();MoexTwoPane p=new MoexTwoPane(a);p.navigation.start(new MainController(a,tdlib));p.container.measured=width;if(p.isActive)p.computeSplit(width);frame(p);p.update();frame(p);return p;}
  public static void main(String[] args){
    final int WIDE=1800,NARROW=400;Tdlib tdlib=new Tdlib();
    MoexTwoPane p=start(WIDE,tdlib);MainController root=p.mainRoot();covered(p,root,"started unfolded");
    resize(p,WIDE);covered(p,root,"still unfolded");
    ViewController<Void> chat=new ViewController<>(p.context);p.navigation.open(chat);frame(p);check(p.placeholder.visibility==View.GONE,"a chat covers the root");
    resize(p,WIDE);check(root.view.clip!=null&&chat.view.visibility==View.VISIBLE,"still a chat");
    p.navigation.back();covered(p,root,"back to the placeholder");
    p.navigation.open(chat);p.navigation.open(new ViewController<>(p.context));p.navigation.back();p.navigation.back();frame(p);covered(p,root,"back from two screens");
    p.navigation.open(chat);frame(p);check(root.view.measured>0,"its lists were created before a chat was opened: Back after a fold would slide in an empty page");resize(p,NARROW);check(!p.isActive,"one pane");shown(root,"folded with a chat open");p.navigation.back();shown(root,"then back");

    resize(p,WIDE);covered(p,root,"unfolded");resize(p,WIDE);covered(p,root,"and resized");resize(p,NARROW);shown(root,"folded again");
    p.navigation.open(chat);resize(p,WIDE);check(root.view.clip!=null&&chat.view.visibility==View.VISIBLE,"unfolded with a chat open");p.navigation.back();covered(p,root,"back after an unfold");
    p.navigation.open(chat);p.navigation.cancelledSwipe();check(root.view.clip!=null,"a cancelled swipe back shows nothing of the root");resize(p,NARROW);shown(root,"folded after a cancelled swipe");resize(p,WIDE);resize(p,NARROW);p.navigation.back();shown(root,"folded twice under a chat");
    p=start(WIDE,tdlib);root=p.mainRoot();covered(p,root,"another activity");resize(p,NARROW);shown(root,"folded from the placeholder");p.navigation.open(chat);p.navigation.back();shown(root,"and used");

    p=start(WIDE,tdlib);root=p.mainRoot();MoexConfig.twoPaneLayout=false;p.update();shown(root,"the setting is off");MoexConfig.twoPaneLayout=true;p.update();covered(p,root,"on again before a frame");
    MainController other=new MainController(p.context,new Tdlib());p.navigation.replaceRoot(other);shown(root,"the account before");covered(p,other,"another account");
    p.navigation.open(chat);p.removeLeft();shown(other,"destroyed under a chat");

    NavigationController.fails=true;p=start(WIDE,tdlib);check(!p.isActive&&p.listPaneWidth==0,"no left pane");shown(p.mainRoot(),"the left pane failed");NavigationController.fails=false;

    // The rows of a list are laid out for its pane, before anything is measured
    p=start(WIDE,tdlib);int list=p.listEnd-p.listStart;check(list>300&&list<500,"split");check(NavigationController.listWidth==list,"the first list of the left pane knew its width, got "+NavigationController.listWidth);
    check(MoexTwoPane.chatListWidth(p.leftMain.page)==list&&MoexTwoPane.chatListWidth(p.leftMain)==list,"a folder and its owner");check(MoexTwoPane.chatListWidth(p.mainRoot().page)==p.chatEnd-p.chatStart,"the right pane");
    check(MoexTwoPane.chatListWidth(new ViewController<>(p.context))==WIDE,"a list in no pane yet, e.g. a preview");ViewController<Void> archive=new ViewController<>(p.context);archive.navigation=p.leftNavigation;check(MoexTwoPane.chatListWidth(archive)==list,"another list on the left");
    MainController left=p.leftMain;resize(p,NARROW);check(p.leftMain==left&&MoexTwoPane.chatListWidth(left.page)==NARROW&&MoexTwoPane.chatListWidth(p.mainRoot().page)==NARROW,"folded: the window");
    p=start(NARROW,tdlib);NavigationController.listWidth=0;resize(p,WIDE);check(NavigationController.listWidth>300&&NavigationController.listWidth<500,"the first unfold, got "+NavigationController.listWidth);
    p.context.panes=null;check(MoexTwoPane.chatListWidth(p.mainRoot())==WIDE,"an activity without panes");
    System.out.println("Hidden root: "+checks+" checks passed");
  }
}
"""


def harness():
    methods = "\n".join(block(PANE, signature) for signature in (
        "public void update ()", "private void activate (Tdlib tdlib)", "private void computeSplit (int width)",
        "public static int chatListWidth (ViewController<?> chatList)", "public boolean isLeftNavigation (@Nullable NavigationController navigation)",
        "private void deactivate (boolean keepLeft)", "private void hideRoot (MainController root)", "private void showRoot ()",
        "private void removeLeft ()", "private void detachLeft ()", "private void updatePlaceholder ()"))
    return HARNESS.replace("METHODS", methods)


class TwoPaneHiddenRootTest(unittest.TestCase):
    def run_harness(self, source):
        return run_java({"RootHarness.java": source, "moe/kirao/mgx/layout/MoexTwoPaneLayoutPolicy.java": POLICY.read_text(encoding="utf-8")}, "RootHarness")

    def fails(self, message, old, new):
        source = harness()
        self.assertEqual(source.count(old), 1, old)
        result = self.run_harness(source.replace(old, new))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_root_is_clipped_and_ready_under_the_placeholder(self):
        result = self.run_harness(harness())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("checks passed", result.stdout)
        self.fails("folded with a chat open: an invisible root view", "hiddenRootView.setClipBounds(null);", "{}")
        self.fails("the lists of the root aren't ready for a fold", "placeholder.setVisibility(isActive && atRoot ? View.VISIBLE : View.GONE);",
                   "placeholder.setVisibility(isActive && atRoot ? View.VISIBLE : View.GONE); if (atRoot && hiddenRootView != null) hiddenRootView.setVisibility(View.GONE);")
        self.fails("the first list of the left pane knew its width", "containerWidth > 0 ? containerWidth : Screen.currentWidth()", "containerWidth")

    def test_rows_use_the_width_of_their_pane(self):
        self.assertNotIn("Screen.currentWidth()", ROW.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

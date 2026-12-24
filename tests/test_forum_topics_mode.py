"""Group topics mode (Off / Tabs / List / Sidebar) against TDLib 1.8.71's toggleSupergroupIsForum.

The production helpers of XgramForums that read the group's mode and build the request are compiled
unchanged with TDLib doubles. It checks that a group in sidebar layout is recognised and that each
choice sends the flags TDLib accepts (has_forum_sidebar must be false with tabs).
"""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_chat_navigation import block

ROOT = Path(__file__).resolve().parents[1]
FORUMS = ROOT / 'app/src/main/java/moe/kirao/mgx/topics/XgramForums.java'
SIGNATURES = (
    '  public static boolean groupHasForumTabs (',
    '  public static boolean groupHasForumSidebar (',
    '  static int currentTopicsMode (',
    '  static TdApi.ToggleSupergroupIsForum toggleForumRequest (',
)

HARNESS = r'''
public class TopicsModeHarness {
  @interface Nullable {}
  static class TdApi {
    static class Chat { long id; Chat(long id) { this.id = id; } }
    static class Supergroup { boolean hasForumTabs, hasForumSidebar; }
    static class ToggleSupergroupIsForum {
      final long supergroupId; final boolean isForum, hasForumTabs, hasForumSidebar;
      ToggleSupergroupIsForum(long id, boolean forum, boolean tabs, boolean sidebar) {
        supergroupId = id; isForum = forum; hasForumTabs = tabs; hasForumSidebar = sidebar;
      }
    }
  }
  static class Tdlib {
    boolean forum = true; final TdApi.Supergroup supergroup = new TdApi.Supergroup();
    boolean isForum(long chatId) { return forum; }
    TdApi.Supergroup chatToSupergroup(long chatId) { return supergroup; }
  }
  static final int TOPICS_MODE_OFF = 0, TOPICS_MODE_TABS = 1, TOPICS_MODE_LIST = 2, TOPICS_MODE_SIDEBAR = 3;
  METHODS
  static void check(boolean value, String message) { if (!value) throw new AssertionError(message); }
  static void request(int mode, boolean forum, boolean tabs, boolean sidebar, String name) {
    TdApi.ToggleSupergroupIsForum r = toggleForumRequest(7, mode);
    check(r.supergroupId == 7 && r.isForum == forum && r.hasForumTabs == tabs && r.hasForumSidebar == sidebar, name + " request has wrong flags");
    check(!(r.hasForumTabs && r.hasForumSidebar), name + " request sets tabs and sidebar together");
  }
  public static void main(String[] args) {
    TdApi.Chat chat = new TdApi.Chat(-100);
    Tdlib tdlib = new Tdlib();
    check(currentTopicsMode(tdlib, chat) == TOPICS_MODE_LIST, "plain forum is not List");
    tdlib.supergroup.hasForumSidebar = true;
    check(currentTopicsMode(tdlib, chat) == TOPICS_MODE_SIDEBAR, "sidebar group shown as another mode");
    tdlib.supergroup.hasForumTabs = true;
    check(currentTopicsMode(tdlib, chat) == TOPICS_MODE_TABS, "tabs did not win over a stale sidebar flag");
    tdlib.forum = false;
    check(currentTopicsMode(tdlib, chat) == TOPICS_MODE_OFF, "group without topics not Off");
    request(TOPICS_MODE_OFF, false, false, false, "Off");
    request(TOPICS_MODE_TABS, true, true, false, "Tabs");
    request(TOPICS_MODE_LIST, true, false, false, "List");
    request(TOPICS_MODE_SIDEBAR, true, false, true, "Sidebar");
    System.out.println("topics mode: ok");
  }
}
'''


def source(forums_text=None):
    path = FORUMS
    if forums_text is not None:
        tmp = Path(tempfile.mkdtemp(prefix='topics-mode-src-')) / 'XgramForums.java'
        tmp.write_text(forums_text)
        path = tmp
    methods = '\n'.join(block(path, s).replace('public static', 'static', 1) for s in SIGNATURES)
    return HARNESS.replace('METHODS', methods)


def run(java_source):
    with tempfile.TemporaryDirectory(prefix='topics-mode-') as temp:
        path = Path(temp) / 'TopicsModeHarness.java'
        path.write_text(java_source)
        compiled = subprocess.run(['javac', '-d', temp, str(path)], capture_output=True, text=True)
        if compiled.returncode:
            raise AssertionError(compiled.stderr)
        return subprocess.run(['java', '-ea', '-cp', temp, 'TopicsModeHarness'], capture_output=True, text=True, timeout=15)


class ForumTopicsModeTest(unittest.TestCase):
    def test_modes_and_requests(self):
        result = run(source())
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_negative_sidebar_never_sent(self):
        text = FORUMS.read_text()
        broken = text.replace('mode == TOPICS_MODE_TABS, mode == TOPICS_MODE_SIDEBAR);', 'mode == TOPICS_MODE_TABS, false);', 1)
        self.assertNotEqual(text, broken)
        result = run(source(broken))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Sidebar request has wrong flags', result.stderr)

    def test_negative_sidebar_group_not_recognised(self):
        text = FORUMS.read_text()
        broken = text.replace('return groupHasForumSidebar(tdlib, chat) ? TOPICS_MODE_SIDEBAR : TOPICS_MODE_LIST;', 'return TOPICS_MODE_LIST;', 1)
        self.assertNotEqual(text, broken)
        result = run(source(broken))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('sidebar group shown as another mode', result.stderr)

    def test_menu_offers_sidebar(self):
        prompt = block(FORUMS, '  public static void promptTopicsMode (')
        self.assertIn('R.id.btn_xgramTopicsSidebar', prompt)
        self.assertIn('toggleForumRequest(', prompt)
        self.assertNotIn('applyTopicsMode', FORUMS.read_text())


if __name__ == '__main__':
    unittest.main()

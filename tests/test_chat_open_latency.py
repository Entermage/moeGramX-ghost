"""Execute the production chat animation policy: a chat slides in as in Telegram X, once its first messages are there or
after half a second, and its title tells what is still loading only once it is in place."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/org/thunderdog/challegram'
TIMEOUT = 'public long getAsynchronousAnimationTimeout (boolean fastAnimation)'


def method(source, signature):
    start = source.index(signature)
    brace = source.index('{', start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


def run_java(name, harness):
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / (name + '.java')
        file.write_text(harness)
        subprocess.run(['javac', str(file)], check=True, capture_output=True, text=True)
        return subprocess.run(['java', '-cp', tmp, name], capture_output=True, text=True)


POLICY = '''
class Parent {
  BASE
}
class Chat extends Parent {
  Manager manager;
  ASYNC
  OVERRIDE
}
class Manager {
  boolean empty;
  int messages;
  boolean isTotallyEmpty() { return empty; }
  Manager getAdapter() { return this; }
  int getMessageCount() { return messages; }
}
public class ChatOpenPolicyHarness {
  static int checks;
  static void check(boolean pass, String message) {
    checks++;
    if (!pass) throw new AssertionError(message);
  }
  /** How long NavigationController waits for a history that takes this long. */
  static long wait(Chat c, long history, boolean fast) {
    return c.needAsynchronousAnimation() ? Math.min(history, c.getAsynchronousAnimationTimeout(fast)) : 0;
  }
  public static void main(String[] args) {
    Chat c = new Chat();
    check(!c.needAsynchronousAnimation(), "uncreated chat must not wait");
    c.manager = new Manager();
    check(wait(c, 20, false) == 20 && wait(c, 250, false) == 250, "a chat slides in before its messages");
    check(wait(c, 30000, false) == 500, "a slow server holds the chat for longer than Telegram X does");
    check(wait(c, 250, true) == 250 && wait(c, 30000, true) == 2000, "expanding a preview");
    c.manager.messages = 10;
    check(wait(c, 250, false) == 0, "messages are there, yet it waits");
    c.manager.messages = 0;
    c.manager.empty = true;
    check(wait(c, 250, false) == 0, "an empty chat waits for messages");
    System.out.println(checks + " policy assertions passed");
  }
}
'''

MAIN = '''
public class MainPolicyHarness {
  static class Page {boolean loading; boolean needAsynchronousAnimation() {return loading;}}
  static class Main {
    Page first; boolean moexWasShown;
    Page getCachedControllerForPosition(int position) {return first;}
    METHOD
  }
  static void check(boolean pass, String message) {if (!pass) throw new AssertionError(message);}
  public static void main(String[] args) {
    Main main = new Main();
    check(main.needAsynchronousAnimation(), "the first time it waits for the chats");
    main.first = new Page(); check(!main.needAsynchronousAnimation(), "which are there");
    main.first.loading = true; check(main.needAsynchronousAnimation(), "or not");
    main.moexWasShown = true; check(!main.needAsynchronousAnimation(), "the way back waits for the server");
    main.first = null; check(!main.needAsynchronousAnimation(), "the way back to another folder waits for nothing");
  }
}
'''

STATUS = '''
public class ChatStatusHarness {
  static class R {static class string {static final int MoexMessagesLoadFailed = 1, MoexUpdatingMessages = 2, LoadingMessages = 3;}}
  static class Lang {static String getString(int id) {return "s" + id;}}
  static class Header {String subtitle; void setTransientSubtitle(String s) {subtitle = s;}}
  static class Screen {
    Header headerCell = new Header();
    boolean focused, preview, forceTouch;
    boolean isFocused() {return focused;} boolean inPreviewMode() {return preview;} boolean isInForceTouchMode() {return forceTouch;}
    int historyStatus;
    METHODS
  }
  static void check(boolean pass, String message) {if (!pass) throw new AssertionError(message);}
  static void shown(Screen s, String text, String message) {check(java.util.Objects.equals(s.headerCell.subtitle, text), message + ": " + s.headerCell.subtitle);}
  public static void main(String[] args) {
    Screen s = new Screen();
    s.setHistoryLoading(true, false);
    shown(s, null, "the title changes while the chat slides in");
    s.focused = true; s.updateHistoryStatus(); // onFocus
    shown(s, "s3", "in place: still loading");
    s.setHistoryLoading(true, true); shown(s, "s2", "updating");
    s.setHistoryLoading(false, false); shown(s, null, "loaded");
    s.setHistoryLoadingError(); shown(s, "s1", "failed");
    s = new Screen(); s.setHistoryLoading(true, false); s.setHistoryLoading(false, false); s.focused = true; s.updateHistoryStatus();
    shown(s, null, "loaded before it was in place");
    s = new Screen(); s.preview = true; s.setHistoryLoading(true, false); shown(s, "s3", "a preview is never focused");
    s = new Screen(); s.forceTouch = true; s.setHistoryLoadingError(); shown(s, "s1", "nor is one that is held");
    s = new Screen(); s.headerCell = null; s.setHistoryLoading(true, false); // no title of its own
    System.out.println("chat status checks passed");
  }
}
'''


class ChatOpenLatencyTest(unittest.TestCase):
    def setUp(self):
        self.source = (JAVA / 'ui/MessagesController.java').read_text()

    def run_policy(self, override=''):
        base = (JAVA / 'navigation/ViewController.java').read_text()
        return run_java('ChatOpenPolicyHarness', POLICY.replace('BASE', method(base, TIMEOUT))
                        .replace('ASYNC', method(self.source, 'public boolean needAsynchronousAnimation ()')).replace('OVERRIDE', override))

    def run_status(self, change=None):
        methods = '\n'.join(method(self.source, s) for s in (
            'public void setHistoryLoadingError ()', 'public void setHistoryLoading (', 'private void updateHistoryStatus ()'))
        if change:
            self.assertEqual(methods.count(change[0]), 1)
            methods = methods.replace(*change)
        return run_java('ChatStatusHarness', STATUS.replace('METHODS', methods))

    def test_production_navigation_policy(self):
        self.assertNotIn(TIMEOUT, self.source)  # as Telegram X, the inherited wait
        result = self.run_policy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('6 policy assertions passed', result.stdout)

    def test_sliding_in_empty_is_rejected(self):
        result = self.run_policy('public long getAsynchronousAnimationTimeout (boolean fast) { return fast ? super.getAsynchronousAnimationTimeout(fast) : 0; }')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('a chat slides in before its messages', result.stderr)

    def test_way_back_to_the_chats(self):
        source = (JAVA / 'ui/MainController.java').read_text()
        policy = method(source, 'public boolean needAsynchronousAnimation ()').replace('ViewController<?>', 'Page')
        self.assertIn('    moexWasShown = true;\n', method(source, 'public void onFocus ()'))
        result = run_java('MainPolicyHarness', MAIN.replace('METHOD', policy))
        self.assertEqual(result.returncode, 0, result.stderr)
        result = run_java('MainPolicyHarness', MAIN.replace('METHOD', policy.replace('if (moexWasShown)', 'if (false)')))
        self.assertIn('the way back waits for the server', result.stderr)

    def test_production_status(self):
        result = self.run_status()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('    updateHistoryStatus();\n', method(self.source, 'public void onFocus ()'))

    def test_status_during_the_slide_is_rejected(self):
        result = self.run_status(('(isFocused() || inPreviewMode() || isInForceTouchMode())', 'true'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('the title changes while the chat slides in', result.stderr)


if __name__ == '__main__':
    unittest.main()

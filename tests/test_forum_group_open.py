"""Run the topic list's real navigation policy: it slides in as a chat does, once its topics are there or after half a
second, and at once if they are known or can't come soon."""
from pathlib import Path
import unittest

from test_chat_open_latency import ROOT, TIMEOUT, method, run_java

SOURCE = ROOT / 'app/src/main/java/moe/kirao/mgx/topics/ForumTopicsController.java'
BASE = ROOT / 'app/src/main/java/org/thunderdog/challegram/navigation/ViewController.java'

HARNESS = r"""
import java.util.*;
class ForumTopicList {
  boolean loaded, loading, remembered;
  int refreshes, loads;
  void loadMore() { loads++; }
  boolean isLoaded() { return loaded; }
  boolean isLoading() { return loading; }
  boolean isRemembered() { return remembered; }
  void refreshOnReturn() { refreshes++; remembered = false; }
}
class Screen {
  int slides;
  void onFocus() { }
  void executeScheduledAnimation() { slides++; }
  TIMEOUT
}
class Controller extends Screen {
  ForumTopicList list;
  final ForumTopicList obtained = new ForumTopicList();
  boolean listAttached, xgramFocusedOnce;
  int ensureCalls;
  ForumTopicList ensureList() { ensureCalls++; listAttached = true; return list = obtained; }
  void resumeSearch() { }
  static class Rows { void post(Runnable r) { } }
  Rows getRecyclerView() { return new Rows(); }
  void checkLoadMore() { }
  POLICY
}
public class ForumGroupOpenHarness {
  static int checks;
  static void check(boolean value, String message) {
    checks++;
    if (!value) throw new AssertionError(message);
  }
  static long wait(Controller c, long response, boolean fast) {
    return c.needAsynchronousAnimation() ? Math.min(response, c.getAsynchronousAnimationTimeout(fast)) : 0;
  }
  public static void main(String[] args) {
    Controller c = new Controller();
    check(wait(c, 250, false) == 0 && c.ensureCalls == 0, "asking whether to wait started network work");
    c.ensureList(); c.obtained.loading = true;
    check(wait(c, 20, false) == 20 && wait(c, 350, false) == 350, "the topic list slides in before its topics");
    check(wait(c, 30000, false) == 500 && wait(c, 30000, true) == 2000, "a slow server holds the topic list for longer than a chat");
    c.onFirstPageDelayed(c.obtained);
    check(c.slides == 1, "a first page that failed holds the topic list");
    c.obtained.loading = false;
    check(wait(c, 30000, false) == 0, "a page that has to wait for a flood wait holds the topic list");
    c.onFocus();
    check(c.obtained.refreshes == 0, "a list without topics is refreshed");
    check(c.obtained.loads == 1, "in front, a list without topics isn't asked for");
    c.obtained.loading = true;
    check(wait(c, 350, false) == 0, "the way back waits for the network");

    c = new Controller(); c.ensureList(); c.obtained.loaded = true;
    check(wait(c, 350, false) == 0, "topics are there, yet it waits");
    c.onFocus();
    check(c.obtained.refreshes == 0, "topics just loaded are loaded again after the slide");
    c.onFocus();
    check(c.obtained.refreshes == 1, "back in front, the list isn't refreshed");

    c = new Controller(); c.ensureList(); c.obtained.loaded = c.obtained.remembered = true;
    check(wait(c, 350, false) == 0, "known topics, yet it waits");
    check(c.obtained.refreshes == 0, "refreshed during the slide");
    c.onFocus();
    check(c.obtained.refreshes == 1, "known topics aren't refreshed once in place");
    System.out.println(checks + " forum group opening assertions passed");
  }
}
"""


class ForumGroupOpenTest(unittest.TestCase):
    def run_policy(self, change=None):
        source = SOURCE.read_text()
        policy = '\n'.join(method(source, s) for s in (
            'public boolean needAsynchronousAnimation ()', 'private void ensureLoadedList ()', 'public void onFocus ()', 'public void onFirstPageDelayed ('))
        if change:
            self.assertEqual(policy.count(change[0]), 1, change[0])
            policy = policy.replace(*change)
        return run_java('ForumGroupOpenHarness', HARNESS.replace('POLICY', policy).replace('TIMEOUT', method(BASE.read_text(), TIMEOUT)))

    def rejected(self, message, change):
        result = self.run_policy(change)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_production_policy(self):
        result = self.run_policy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('14 forum group opening assertions passed', result.stdout)
        source = SOURCE.read_text()
        self.assertIn('    executeScheduledAnimation();\n', method(source, 'public void onTopicsLoaded ('))

    def test_sliding_in_empty_is_rejected(self):
        self.rejected('the topic list slides in before its topics', ('return !xgramFocusedOnce &&', 'return false &&'))

    def test_waiting_on_the_way_back_is_rejected(self):
        self.rejected('the way back waits', ('return !xgramFocusedOnce &&', 'return'))

    def test_waiting_for_a_postponed_page_is_rejected(self):
        self.rejected('has to wait for a flood wait', (' && list.isLoading()', ''))

    def test_unconfirmed_topics_are_rejected(self):
        self.rejected("known topics aren't refreshed", ('(xgramFocusedOnce || list.isRemembered())', 'xgramFocusedOnce'))


if __name__ == '__main__':
    unittest.main()

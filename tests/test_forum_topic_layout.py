"""How often a row of the topic list lays out its text when the topic changes and while its counters animate."""
import re
import unittest
import test_history_preview as base
from test_history_preview import method

TOPIC = base.ROOT / 'app/src/main/java/moe/kirao/mgx/topics/TGForumTopic.java'

HARNESS = r'''
import java.util.*;

public class Harness {
  static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

  // ---- texts: each one built is kept ----
  static final List<Text> built = new ArrayList<>();
  static class ComplexReceiver {}
  static class TextStyleProvider {} static class TextEntity {} static class TextColorSets { static class Regular { static final int LIGHT = 0; } }
  static class Text {
    String value; int width; int getWidth() { return width; }
    boolean invalidateMediaContent(ComplexReceiver r, Object m) { return true; } void requestMedia(ComplexReceiver r) {}
    interface Margin { int get(int line, int y, int width, int height); } interface Media { void changed(Text t, Object m); }
    static class Builder {
      final Text text = new Text(); Builder(String value, int width, TextStyleProvider s, int color) { text.value = value; text.width = width; }
      Builder singleLine() { return this; } Builder ignoreNewLines() { return this; } Builder lineMarginProvider(Margin m) { return this; }
      Builder viewProvider(Object v) { return this; } Builder entities(TextEntity[] e, Media m) { return this; } Builder noClickable() { return this; }
      Text build() { built.add(text); return text; }
    }
  }
  static class StringUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } }
  static class Screen { static int dp(float v) { return (int) v; } }
  static class IntList { int size() { return 0; } }

  // ---- views ----
  static class View {}
  static class ForumTopicView extends View { static int getTextLeft() { return 58; } static int getRightPaddingPx() { return 15; } ComplexReceiver getTextMediaReceiver() { return null; } }
  static class Views implements Iterable<View> {
    final List<View> views = new ArrayList<>(); int invalidated; View findAnyTarget() { return views.isEmpty() ? null : views.get(0); }
    public Iterator<View> iterator() { return views.iterator(); } void invalidate() { invalidated++; } void invalidateContent(Object o) {}
  }

  /** Its width goes over to the new one in frames, each told as another size; at once without an animation. */
  static class Counter {
    final TGForumTopic callback; final ArrayDeque<Float> frames = new ArrayDeque<>(); float width; long count; Counter(TGForumTopic c) { callback = c; }
    float getScaledWidth(int padding) { return width > 0 ? width + padding : 0; }
    void setCount(long count, boolean muted, boolean animated) {
      if (this.count == count) return;
      this.count = count; frames.clear(); float to = count == 0 ? 0 : count < 10 ? 18 : 26;
      if (!animated) { width = to; callback.onCounterAppearanceChanged(this, true); return; }
      float from = width; for (int i = 1; i <= 12; i++) frames.add(i == 12 ? to : from + (to - from) * i / 12f);
    }
    boolean frame() { Float next = frames.poll(); if (next == null) return false; width = next; callback.onCounterAppearanceChanged(this, true); return true; }
  }

  static class Tdlib { static final int CHAT_MARKED_AS_UNREAD = -1; }
  static class Info {}
  static class Topic { Info info = new Info(); long order; boolean isPinned; int unreadCount, unreadMentionCount, unreadReactionCount; String text; Topic(String text, int unread) { this.text = text; unreadCount = unread; } }
  static class TdApi { static class ForumTopic extends Topic { ForumTopic(String text, int unread) { super(text, unread); } } static class ForumTopicInfo extends Info {} }
  static class Context { boolean isAttachedToNavigationController() { return true; } }

  static class TGForumTopic {
    final Views currentViews = new Views(); final Context context = new Context(); TdApi.ForumTopic topic; long shownOrder; boolean shownPinned, isViewAttached = true;
    final Counter counter = new Counter(this), mentionCounter = new Counter(this), reactionsCounter = new Counter(this);
    int currentWidth, textLeft, textIconsPadding, lastCounterAddWidth; Text prefix, text; String textValue; TextEntity[] textEntities; IntList textIconIds;
    TGForumTopic(TdApi.ForumTopic t) { topic = t; currentViews.views.add(new ForumTopicView()); setCounter(false); }
    boolean isMuted() { return false; } boolean iconMatches(Info i) { return true; } void buildIcon(Info i) {}
    void setTime() {} void layoutTitle() {} void layoutChatAction() {} void setText() { textValue = topic.text; layoutText(); }
    static TextStyleProvider textStyleProvider() { return null; }
    METHODS
    void fits() { check(text.width == currentWidth - 58 - 15 - getCounterAddWidth() && text.value.equals(topic.text), "the text doesn't fit beside the counters"); }
  }

  public static void main(String[] args) {
    TGForumTopic row = new TGForumTopic(new TdApi.ForumTopic("one", 3)); row.checkLayout(1000); row.fits();
    check(built.size() == 1, "laid out once to begin with");

    // A new message: its text beside the new counter, without the text before it in between.
    built.clear(); row.setTopic(new TdApi.ForumTopic("two", 12), false); row.fits();
    for (Text t : built) check(t.value.equals("two"), "the old text was laid out for a new message");
    check(built.size() == 1, "one layout for a new message, " + built.size());

    // The counter grows by eight pixels: a layout for each of them, not for each of twelve frames.
    row.setTopic(new TdApi.ForumTopic("three", 5), false); built.clear(); row.setTopic(new TdApi.ForumTopic("four", 15), true); row.fits();
    int frames = 0, before = row.currentViews.invalidated; while (row.counter.frame()) { row.fits(); frames++; }
    check(frames == 12 && row.currentViews.invalidated == before + 12, "each frame of the counter is drawn");
    check(built.size() == 1 + 8, "laid out for a frame of the same width, " + built.size());
    check(row.text.width == 1000 - 58 - 15 - 33, "the last width, " + row.text.width);
    // The same number of digits: nothing moves.
    built.clear(); row.setTopic(new TdApi.ForumTopic("five", 16), true); while (row.counter.frame()) row.fits();
    check(built.size() == 1, "laid out while the counter keeps its width, " + built.size());
    // A mention counts too.
    TdApi.ForumTopic mention = new TdApi.ForumTopic("six", 16); mention.unreadMentionCount = 1; row.setTopic(mention, false); row.fits();
    check(row.text.width == 1000 - 58 - 15 - 33 - 25, "beside both counters, " + row.text.width);

    // Off the screen: laid out once it comes back.
    row.isViewAttached = false; built.clear(); row.setTopic(new TdApi.ForumTopic("seven", 0), false); row.setTopic(new TdApi.ForumTopic("eight", 4), false);
    check(built.isEmpty(), "laid out off the screen"); row.isViewAttached = true; row.checkLayout(1000); row.fits(); check(built.size() == 1, "once back");
    System.out.println("Topic layout checks passed");
  }
}
'''

SIGNATURES = ('public void setTopic (TdApi.ForumTopic topic, boolean animated)', 'public void onCounterAppearanceChanged (', 'private boolean needAnimateChanges ()',
              'private void setCounter (', 'public boolean checkLayout (', 'private int getCounterAddWidth ()', 'private void layoutText ()')


class ForumTopicLayoutTest(unittest.TestCase):
    run_java = base.HistoryPreviewTest.run_java

    def run_harness(self, *changes):
        source = TOPIC.read_text(encoding='utf-8')
        for old, new in changes:
            self.assertEqual(source.count(old), 1, old)
            source = source.replace(old, new)
        methods = '\n'.join(re.sub(r'@(?:NonNull|Nullable) ', '', method(source, signature)) for signature in SIGNATURES)
        return self.run_java({'Harness.java': HARNESS.replace('METHODS', methods)})

    def rejected(self, message, *changes):
        result = self.run_harness(*changes)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertRegex(result.stderr, message)

    def test_production(self):
        result = self.run_harness()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('checks passed', result.stdout)

    def test_negative_old_text(self):
        counter = '    setCounter(animated);\n'
        self.rejected('the old text was laid out for a new message', (counter, ''), ('    int width = currentWidth;\n', counter + '    int width = currentWidth;\n'))

    def test_negative_each_frame(self):
        self.rejected('laid out for a frame of the same width', (' && getCounterAddWidth() != lastCounterAddWidth', ''))

    def test_negative_width_forgotten(self):
        self.rejected("the text doesn't fit beside the counters", ('    if (sizeChanged && currentWidth > 0 &&', '    if (false &&'))


if __name__ == '__main__':
    unittest.main()

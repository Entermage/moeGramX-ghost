"""Images inserted from the keyboard go to the chat, topic and message they were inserted for.

InputView.isChatOpen and MessagesController's delegating sendPhotosAndVideosCompressed are extracted
unchanged and run with doubles; the call from the photo editor is checked in the source. It does not
test Android's input connection, the photo editor or Telegram's servers.
"""
from pathlib import Path
import unittest

from test_chat_navigation import block
from test_preview_filter import run_java

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/org/thunderdog/challegram"
INPUT = JAVA / "component/chat/InputView.java"
CONTROLLER = JAVA / "ui/MessagesController.java"
SEND = "public boolean sendPhotosAndVideosCompressed ("


class KeyboardMediaTargetTest(unittest.TestCase):
    def test_other_forum_tab_does_not_drop_an_insertion(self):
        harness = r'''
import java.util.*;
public class KeyboardTargetHarness {
  @interface Nullable {}
  static class TdApi { static class MessageTopic {} }
  static class NavigationStack { List<Object> items = new ArrayList<>(); int indexOf (Object o) { return items.indexOf(o); } }
  static class Navigation { NavigationStack stack = new NavigationStack(); NavigationStack getStack () { return stack; } }
  static class Context { Navigation navigation = new Navigation(); Navigation navigation () { return navigation; } }
  static class MessagesController {
    Context context = new Context(); long chatId; TdApi.MessageTopic topic; boolean destroyed;
    Context context () { return context; }
    boolean isDestroyed () { return destroyed; }
    boolean compareChat (long chatId) { return this.chatId == chatId; }
    boolean compareChat (long chatId, TdApi.MessageTopic topic) { return this.chatId == chatId && this.topic == topic; }
  }
  __METHOD__
  static int checks;
  static void check (boolean value, String what) { if (!value) throw new AssertionError(what); checks++; }
  public static void main (String[] args) {
    MessagesController c = new MessagesController();
    c.chatId = 5; c.topic = new TdApi.MessageTopic();
    check(!isChatOpen(c, 5), "a closed chat is not in the stack");
    c.context.navigation.stack.items.add(c);
    check(isChatOpen(c, 5), "the chat it was inserted in");
    c.topic = new TdApi.MessageTopic();
    check(isChatOpen(c, 5), "another tab of the same forum");
    check(!isChatOpen(c, 6), "the controller moved to another chat");
    c.destroyed = true;
    check(!isChatOpen(c, 5), "a destroyed controller");
    System.out.println("Keyboard insertion target: " + checks + " checks passed");
  }
}
'''.replace("__METHOD__", block(INPUT, "private static boolean isChatOpen ("))
        run_java({"KeyboardTargetHarness.java": harness}, "KeyboardTargetHarness")

    def test_editor_sends_with_the_reply_taken_on_insertion(self):
        source = INPUT.read_text(encoding="utf-8")
        insertion = source[source.index("OnCommitContentListener callback"):source.index("private final class KeyboardInsertion")]
        self.assertEqual(insertion.count("obtainReplyTo()"), 1)
        self.assertEqual(insertion.count("sendPhotosAndVideosCompressed("), 1)
        call = insertion[insertion.index("sendPhotosAndVideosCompressed("):]
        self.assertTrue(call[:call.index(";")].endswith("hasSpoiler, replyInfo, topicId)"))
        full = CONTROLLER.read_text(encoding="utf-8")
        full = full[full.index(SEND, full.index(SEND) + 1):]
        self.assertIn("@Nullable ReplyInfo replyInfo, @Nullable TdApi.MessageTopic topicId", full[:full.index("{")])
        body = full[:full.index("List<TdApi.Function<?>> functions")]
        self.assertNotIn("obtainReplyTo()", body)
        self.assertNotIn("getMessageTopicId(", body)

    def test_other_senders_take_the_reply_bar_once(self):
        harness = r'''
public class ReplyBarHarness {
  static class TdApi { static class MessageTopic {} static class MessageSendOptions {} }
  static class ImageGalleryFile {}
  static class ReplyInfo { TdApi.MessageTopic inTopicId = new TdApi.MessageTopic(); }
  ReplyInfo reply = new ReplyInfo(), sentReply; TdApi.MessageTopic sentTopic; int taken, sent;
  ReplyInfo obtainReplyTo () { taken++; ReplyInfo r = reply; reply = null; return r; }
  TdApi.MessageTopic getMessageTopicId (ReplyInfo r) { return r != null ? r.inTopicId : null; }
  boolean sendPhotosAndVideosCompressed (ImageGalleryFile[] files, boolean group, TdApi.MessageSendOptions options, boolean markdown, boolean asFiles, boolean above, boolean spoiler, ReplyInfo r, TdApi.MessageTopic topic) {
    sent++; sentReply = r; sentTopic = topic; return true;
  }
  __METHOD__
  static void check (boolean value, String what) { if (!value) throw new AssertionError(what); }
  public static void main (String[] args) {
    ReplyBarHarness h = new ReplyBarHarness(); ReplyInfo r = h.reply;
    check(!h.sendPhotosAndVideosCompressed(new ImageGalleryFile[0], false, null, false, false, false, false), "nothing to send");
    check(h.reply == r && h.taken == 0, "an empty send keeps the reply bar");
    check(h.sendPhotosAndVideosCompressed(new ImageGalleryFile[1], false, null, false, false, false, false), "sent");
    check(h.sent == 1 && h.taken == 1 && h.sentReply == r && h.sentTopic == r.inTopicId, "the reply bar and its topic are used once");
    System.out.println("Reply bar of photo sends: 4 checks passed");
  }
}
'''.replace("__METHOD__", block(CONTROLLER, SEND))
        run_java({"ReplyBarHarness.java": harness}, "ReplyBarHarness")


if __name__ == "__main__":
    unittest.main()

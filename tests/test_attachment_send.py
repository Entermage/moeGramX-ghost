"""Run MessagesController's real attachment-send flow with a controllable file worker.

Since the 1838 merge this is upstream's flow (plus the reply restored with refused files): send() with clearSentFiles, restoreRefusedFiles and
the isTimeout slow-read path (the fork's sendingArguments / slowFileAccessRunnable / keepReply
backport was replaced). send, clearSentFiles, restoreRefusedFiles, closeSentReply and getFileName
are extracted unchanged; Android views, file reading and the TDLib transport are scripted. This
exercises restrictions, empty preparation, slow reads and refused files, scheduling, retries, chat
switches and partial batches; it is not an Android UI or Telegram server test.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'app/src/main/java/org/thunderdog/challegram/ui/MessagesController.java'


def method(text, signature):
    start = text.index(signature)
    depth = 0
    for i in range(text.index('{', start), len(text)):
        if text[i] == '{': depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0: return text[start:i + 1]
    raise ValueError(signature)


METHODS = (
    '  private void send (TdApi.MessageSendOptions sendOptions, boolean applyMarkdown)',
    '  private void clearSentFiles (',
    '  private void restoreRefusedFiles (',
    '  public void closeSentReply (',
    '  private static @Nullable String getFileName (',
)

HARNESS = r'''
import java.util.*;
public class AttachmentHarness {
  @interface Nullable {}
  static class TdApi {
    static class FormattedText { final String text; FormattedText(String t){text=t;} }
    static class Message {}
    static class Function<T> {}
    static class MessageSendOptions { java.lang.Object schedulingState; }
  }
  interface RunnableData<T> { void runWithData(T value); }
  interface RunnableBool { void runWithBool(boolean value); }
  static class View {}
  static class PopupLayout extends View {}
  static class ViewGroup extends View {
    final List<View> children=new ArrayList<>();
    int getChildCount(){return children.size();} View getChildAt(int i){return children.get(i);}
    void addView(View v,int i){children.add(i,v);}
  }
  static class InlineResult<T> {
    static final int TYPE_AUDIO=1, TYPE_DOCUMENT=2;
    int getType(){return TYPE_DOCUMENT;} String getId(){return "/sdcard/file";}
  }
  static class InlineResultCommon extends InlineResult<Object> {
    int getType(){return TYPE_AUDIO;} Object getTag(){return new MediaBottomFilesController.MusicEntry();} String getTitle(){return "title";}
  }
  static class MediaBottomFilesController { static class MusicEntry {} }
  static class Input {
    String draft="caption"; boolean blocked;
    TdApi.FormattedText getOutputText(boolean markdown){return new TdApi.FormattedText(draft);}
    CharSequence getText(){return draft;}
    void setInput(CharSequence text,boolean moveCursor,boolean byUser){draft=text.toString();}
  }
  static class Attached extends View {
    ArrayList<InlineResult<?>> items=new ArrayList<>();
    boolean isDisplayingItems(){return !items.isEmpty();}
    ArrayList<InlineResult<?>> getCurrentItems(){return new ArrayList<>(items);}
  }
  static class ReplyInfo { Object message=new Object(), quote; int checklistTaskId; String pollOptionId; }
  static class Arguments {}
  static class Manager { List<TdApi.Message> pending; void setSentMessages(List<TdApi.Message> m){pending=m;} }
  static class R { static class string { static int SlowFileAccess=1; } }
  static class Lang { static String getString(int i){return "slow";} }
  static class Toast { static int LENGTH_LONG=1; }
  static class MathUtils { static int clamp(int v,int lo,int hi){return Math.max(lo,Math.min(v,hi));} }
  static class StringUtils { static boolean equalsOrBothEmpty(String a,String b){return a==null||a.isEmpty()?b==null||b.isEmpty():a.equals(b);} }
  static class Td { static boolean isEmpty(TdApi.FormattedText t){return t==null||t.text==null||t.text.isEmpty();} }
  static class TD { static CharSequence toCharSequence(TdApi.FormattedText t){return t.text;} }
  static class UI {
    static List<Runnable> timers=new ArrayList<>();
    static void post(Runnable r){r.run();} static void post(Runnable r,int delay){timers.add(r);}
    static void cancel(Runnable r){timers.remove(r);} static void showToast(String s,int len){}
    static void tick(){for(Runnable r:new ArrayList<>(timers))r.run(); timers.clear();}
  }
  // Navigation of the activity: the chat is on the stack and focused, with the recorder closed.
  final List<Object> stack=new ArrayList<>(List.of(this));
  class RecordAudioVideoController { boolean isOpen(){return false;} void runOnceClosed(Runnable r){} }
  class Navigation { List<Object> getStack(){return stack;} }
  class Context {
    final ViewGroup root=new ViewGroup();
    Navigation navigation(){return new Navigation();} RecordAudioVideoController getRecordAudioVideoController(){return new RecordAudioVideoController();}
    ViewGroup getRootView(){return root;} void removeFromRoot(View v){root.children.remove(v);}
  }
  final Context context=new Context(); Context context(){return context;}
  boolean isFocused(){return true;} void addOneShotFocusListener(Runnable r){}
  boolean needHideAttachedFiles(){return false;}

  final Input inputView=new Input(); final View sendButton=new View(); final Attached attachedFiles=new Attached();
  final Manager manager=new Manager(); ReplyInfo reply=new ReplyInfo();
  Arguments arguments=new Arguments(); long chatId=1; boolean destroyed,isSendingText,slow,audioBlocked,networkOk=true,partial;
  int submitted; boolean scheduled; RunnableData<List<TdApi.Function<?>>> pendingFiles;
  boolean isEditingMessage(){return false;} void saveMessage(boolean markdown){}
  void showReply(Object msg,Object quote,int task,String poll,boolean byUser,boolean keyboard){ReplyInfo r=new ReplyInfo();r.message=msg;r.quote=quote;reply=r;}
  boolean hasAttachedFiles(){return true;} void sendText(boolean markdown,TdApi.MessageSendOptions options){}
  ReplyInfo getCurrentReplyId(){return reply;} ReplyInfo obtainReplyTo(){ReplyInfo r=reply;reply=null;return r;}
  void obtainLinkPreviewOptions(boolean reset){}
  long getChatId(){return chatId;}
  Arguments getArguments(){return arguments;} boolean isDestroyed(){return destroyed;}
  void setIsSendingText(boolean b){isSendingText=b;inputView.blocked=b;}
  void discardAttachedFiles(boolean animated){attachedFiles.items.clear();}
  void setFilesToAttach(List<InlineResult<?>> items,boolean animated){attachedFiles.items=new ArrayList<>(items);}
  boolean showAttachedFilesRestriction(List<MediaBottomFilesController.MusicEntry> music,List<String> files,List<String> names,TdApi.FormattedText caption,TdApi.MessageSendOptions o){
    return (slow && (o==null || o.schedulingState==null)) || (!music.isEmpty() && audioBlocked);
  }
  List<TdApi.Function<?>> getSendMusicFunctions(View v,List<MediaBottomFilesController.MusicEntry> music,boolean group,boolean allowReply,TdApi.FormattedText caption,TdApi.MessageSendOptions opts){
    return List.of(new TdApi.Function<>());
  }
  void sendFiles(View v,List<String> files,List<String> names,boolean group,ReplyInfo replyTo,TdApi.FormattedText caption,TdApi.MessageSendOptions opts,List<TdApi.Function<?>> music,RunnableData<List<TdApi.Function<?>>> ready){
    pendingFiles=ready; // Read on the media thread; the test answers it.
  }
  void executeSendMessageFunctions(long target,List<TdApi.Function<?>> f,List<TdApi.Message> sent,boolean schedule,RunnableBool done){
    if(f.isEmpty()){done.runWithBool(false);return;}
    check(target==1,"files sent to the chat opened meanwhile");
    submitted+=f.size();scheduled=schedule;
    if(networkOk||partial)sent.add(new TdApi.Message());done.runWithBool(networkOk);
  }
  SEND_METHODS
  static void check(boolean b,String message){if(!b)throw new AssertionError(message);}
  void intact(){check(inputView.draft.equals("caption")&&!attachedFiles.items.isEmpty()&&reply!=null,"draft/reply lost");}
  static AttachmentHarness create(){AttachmentHarness h=new AttachmentHarness();h.attachedFiles.items.add(new InlineResult<>());return h;}
  static List<TdApi.Function<?>> one(){return List.of(new TdApi.Function<>());}
  public static void main(String[] args){
    AttachmentHarness h=create(); TdApi.MessageSendOptions o=new TdApi.MessageSendOptions();
    switch(args[0]){
      case "slow-mode": h.slow=true;h.send(o,true);h.intact();check(!h.isSendingText&&h.submitted==0&&h.pendingFiles==null,"slow mode locked/prepared");break;
      case "late-restriction": {
        // A slow read clears the input; files refused later come back with the typed text.
        InlineResult<?> file=h.attachedFiles.items.get(0); Object replied=h.reply.message;
        h.send(o,true);check(h.isSendingText&&!UI.timers.isEmpty(),"preparation not pending");
        UI.tick();check(h.inputView.draft.isEmpty()&&h.attachedFiles.items.isEmpty()&&!h.isSendingText&&h.reply==null,"slow read did not clear the input");
        h.pendingFiles.runWithData(null);
        check(h.attachedFiles.items.equals(List.of(file))&&h.inputView.draft.equals("caption")&&h.submitted==0,"refused files/text not restored");
        check(h.reply!=null&&h.reply.message==replied,"refused files came back without their reply");
        break;
      }
      case "refused-new-reply": {
        // A reply chosen after the slow read cleared the input is kept over the refused one.
        h.send(o,true);UI.tick();ReplyInfo chosen=new ReplyInfo();h.reply=chosen;h.pendingFiles.runWithData(null);
        check(h.reply==chosen,"restoring refused files replaced the reply chosen meanwhile");
        break;
      }
      case "refused-elsewhere": {
        // Refused after the chat was left: nothing comes back into another chat.
        h.send(o,true);UI.tick();h.arguments=new Arguments();h.pendingFiles.runWithData(null);
        check(h.attachedFiles.items.isEmpty()&&h.inputView.draft.isEmpty(),"files restored into a different chat");
        break;
      }
      case "empty": h.send(o,true);h.pendingFiles.runWithData(Collections.emptyList());h.intact();check(!h.isSendingText&&h.submitted==0,"empty send");break;
      case "mixed-restriction": h.attachedFiles.items.add(new InlineResultCommon());h.send(o,true);h.pendingFiles.runWithData(null);h.intact();check(h.submitted==0&&!h.isSendingText&&h.attachedFiles.items.size()==2,"partial preparation sent");break;
      case "network-error": h.networkOk=false;h.send(o,true);h.pendingFiles.runWithData(one());h.intact();check(!h.isSendingText,"error left send locked");break;
      case "scheduled": h.slow=true;o.schedulingState=new Object();h.send(o,true);h.pendingFiles.runWithData(one());check(h.submitted==1&&h.scheduled&&!h.isSendingText&&h.inputView.draft.isEmpty(),"schedule failed");break;
      case "retry": h.send(o,true);UI.tick();h.pendingFiles.runWithData(null);h.send(o,true);h.pendingFiles.runWithData(one());check(h.submitted==1&&!h.isSendingText&&h.attachedFiles.items.isEmpty()&&h.inputView.draft.isEmpty(),"retry failed");break;
      case "typed-meanwhile": {
        // Only what was sent goes: a newly attached file and a different text stay.
        InlineResult<?> later=new InlineResult<>();
        h.send(o,true);h.attachedFiles.items.add(later);h.inputView.draft="typed meanwhile";h.pendingFiles.runWithData(one());
        check(h.attachedFiles.items.equals(List.of(later))&&h.inputView.draft.equals("typed meanwhile")&&h.reply==null&&!h.isSendingText,"sent cleanup removed unsent input");
        break;
      }
      case "reply-meanwhile": {
        // A reply chosen while sending is not the sent one and stays.
        ReplyInfo chosen=new ReplyInfo();
        h.send(o,true);h.reply=chosen;h.pendingFiles.runWithData(one());
        check(h.reply==chosen&&h.inputView.draft.isEmpty(),"sent cleanup closed a reply chosen meanwhile");
        break;
      }
      case "stale": h.send(o,true);h.chatId=2;h.pendingFiles.runWithData(one());h.intact();check(h.submitted==1&&!h.isSendingText,"leaving chat cancelled confirmed send or kept it locked");break;
      case "destroyed": h.send(o,true);h.destroyed=true;h.pendingFiles.runWithData(one());check(h.submitted==1,"destroying page cancelled confirmed send");break;
      case "partial": h.networkOk=false;h.partial=true;h.send(o,true);h.pendingFiles.runWithData(List.of(new TdApi.Function<>(),new TdApi.Function<>()));check(h.inputView.draft.isEmpty()&&!h.isSendingText,"accepted batch offered duplicate retry");break;
      default:throw new IllegalArgumentException(args[0]);
    }
    check(UI.timers.isEmpty(),"preparation timer leaked");System.out.println("ok "+args[0]);
  }
}
'''

CASES = ['slow-mode', 'late-restriction', 'refused-new-reply', 'refused-elsewhere', 'empty', 'mixed-restriction', 'network-error',
         'scheduled', 'retry', 'typed-meanwhile', 'reply-meanwhile', 'stale', 'destroyed', 'partial']


class AttachmentSendTest(unittest.TestCase):
    def run_source(self, source, cases, expected=0):
        with tempfile.TemporaryDirectory(prefix='attachment-send-') as temp:
            java = Path(temp) / 'AttachmentHarness.java'
            java.write_text(HARNESS.replace('SEND_METHODS', '\n'.join(method(source, s) for s in METHODS)))
            result = subprocess.run(['javac', '-encoding', 'UTF-8', '-d', temp, str(java)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            for case in cases:
                with self.subTest(case=case):
                    result = subprocess.run(['java', '-ea', '-cp', temp, 'AttachmentHarness', case], capture_output=True, text=True, timeout=20)
                    if expected == 0: self.assertEqual(result.returncode, 0, result.stderr)
                    else: self.assertNotEqual(result.returncode, 0, 'broken source unexpectedly passed ' + case)

    def test_attachment_lifecycle(self):
        self.run_source((ROOT / SOURCE).read_text(), CASES)

    def test_negative_refused_files_not_restored(self):
        source = (ROOT / SOURCE).read_text()
        old = '              restoreRefusedFiles(openedChat, replyTo, selectedItems, typedText);\n'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, ''), ['late-restriction'], expected=1)

    def test_negative_refused_files_lose_reply(self):
        source = (ROOT / SOURCE).read_text()
        guard = 'if (replyTo != null && reply == null && !isEditingMessage()) {\n'
        old = guard + '      showReply(replyTo.message, replyTo.quote, replyTo.checklistTaskId, replyTo.pollOptionId, false, false);\n'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, guard), ['late-restriction'], expected=1)

    def test_negative_refused_files_replace_new_reply(self):
        source = (ROOT / SOURCE).read_text()
        old = 'if (replyTo != null && reply == null && !isEditingMessage()) {'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, 'if (replyTo != null && !isEditingMessage()) {'), ['refused-new-reply'], expected=1)

    def test_negative_refused_preparation_keeps_send_locked(self):
        source = (ROOT / SOURCE).read_text()
        old = '              clearSentFiles(false, replyTo, selectedItems, typedText);\n'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, ''), ['mixed-restriction'], expected=1)

    def test_negative_chat_switch_keeps_send_locked(self):
        source = (ROOT / SOURCE).read_text()
        old = '              } else if (!isTimeout[0]) {\n                setIsSendingText(false);\n'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, '              } else if (!isTimeout[0]) {\n'), ['stale'], expected=1)

    def test_negative_files_follow_the_opened_chat(self):
        source = (ROOT / SOURCE).read_text()
        old = 'executeSendMessageFunctions(chatId, functions, sentMessages, isSchedule, done ->'
        self.assertEqual(source.count(old), 1)
        self.run_source(source.replace(old, old.replace('(chatId,', '(getChatId(),')), ['stale'], expected=1)


if __name__ == '__main__': unittest.main()

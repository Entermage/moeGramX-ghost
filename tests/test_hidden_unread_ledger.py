"""The hidden-unread ledger against a simulated chat: every answer is exact or "unknown".

Runs the unchanged production class on the JVM with random histories, update orders, reads on
this and other devices, deletions, gaps in the updates and scans that finish late.
"""
from pathlib import Path
import subprocess
import unittest

from test_preview_filter import run_java

LEDGER = Path(__file__).resolve().parents[1] / "app/src/main/java/moe/kirao/mgx/MoexHiddenUnreadLedger.java"

HARNESS = r"""
package moe.kirao.mgx;
import java.util.*;
public class LedgerHarness {
  static final class Msg {long id;boolean hidden,out;Msg(long i,boolean h,boolean o){id=i;hidden=h;out=o;}}
  static final class Chat {
    final TreeMap<Long,Msg> all=new TreeMap<>();long read,top;int unread;
    int unread(){int n=0;for(Msg m:all.tailMap(read,false).values())if(!m.out)n++;return n;}
    List<Long> hidden(){List<Long> l=new ArrayList<>();for(Msg m:all.tailMap(read,false).values())if(m.hidden&&!m.out)l.add(m.id);return l;}
  }
  static int exact,unknown;
  static void ask(MoexHiddenUnreadLedger ledger,Chat chat,int unread,long top,int truth,String when){
    int count=ledger.count(chat.read,top,unread);
    if(count==MoexHiddenUnreadLedger.UNKNOWN){unknown++;return;}
    exact++;
    if(count!=truth)throw new AssertionError("wrong count "+count+" instead of "+truth+" "+when);
  }
  static int singles;
  /** No answer, but the newest message is the only unread one: a visible one starts the ledger again. */
  static void single(MoexHiddenUnreadLedger ledger,Chat chat,String when){
    Msg top=chat.all.get(chat.top);
    if(chat.unread!=1||top==null||top.out||top.hidden||top.id<=chat.read||ledger.count(chat.read,chat.top,1)!=MoexHiddenUnreadLedger.UNKNOWN)return;
    singles++;ledger.startWithOnlyVisible(chat.read,chat.top);
    if(ledger.count(chat.read,chat.top,1)!=0)throw new AssertionError("a visible message alone is no state "+when);
  }
  public static void main(String[] args){
    run(false);int answers=exact,open=unknown;exact=unknown=0;
    run(true);
    // Chat open, top 20: hidden 15 of 5 unread. Hidden 21 arrives, then an own message is on its way (top unknown),
    // and the read update counts 21 already. True answer: 2.
    MoexHiddenUnreadLedger sending=new MoexHiddenUnreadLedger();sending.start(10,20,5,Arrays.asList(15L));sending.onNewMessage(21,true);
    if(sending.count(12,0,4)!=MoexHiddenUnreadLedger.UNKNOWN)throw new AssertionError("wrong count while a message is being sent");
    // The first scan of a chat: messages read long ago may be deleted meanwhile, unread ones may not.
    MoexHiddenUnreadLedger first=new MoexHiddenUnreadLedger();int before=first.startScan(10);first.onMessagesDeleted(new long[]{5,10});
    if(first.deletions()!=before)throw new AssertionError("a read message spoils the scan");
    first.onMessagesDeleted(new long[]{15});if(first.deletions()==before)throw new AssertionError("an unread message must spoil the scan");
    // The same with an older state known: read since, so its deletion spoils that state but not the scan.
    MoexHiddenUnreadLedger later=new MoexHiddenUnreadLedger();later.start(10,20,5,Arrays.asList(15L));before=later.startScan(16);later.onMessagesDeleted(new long[]{12});
    if(later.deletions()!=before)throw new AssertionError("a message read since the last state spoils the scan");
    if(later.count(16,20,2)!=MoexHiddenUnreadLedger.UNKNOWN)throw new AssertionError("the old state must not answer any more");
    if(singles==0)throw new AssertionError("a single visible message never helped");
    // Ordinary days: new messages and reading, every question after the updates of one message are complete.
    if(unknown*20>exact)throw new AssertionError("too rarely an answer: "+exact+" of "+(exact+unknown));
    System.out.println("Hidden unread ledger: "+answers+" exact, "+open+" unknown, none wrong; ordinary use "+exact+" exact, "+unknown+" unknown");
  }
  static void run(boolean calm){
    for(int seed=0;seed<4000;seed++){
      Random r=new Random(seed);Chat chat=new Chat();MoexHiddenUnreadLedger ledger=new MoexHiddenUnreadLedger();long next=10;
      for(int i=0;i<5;i++){next+=1+r.nextInt(3);chat.all.put(next,new Msg(next,r.nextBoolean(),r.nextInt(5)==0));}
      chat.top=next;chat.read=r.nextBoolean()?next:0;chat.unread=chat.unread();
      if(calm&&chat.unread>0)ledger.start(chat.read,chat.top,chat.unread,chat.hidden()); // the one scan
      long scanRead=0,scanTop=0;int scanUnread=0,scanDeletions=0;List<Long> scanHidden=null;
      for(int step=0;step<60;step++){
        String when="seed "+seed+" step "+step;
        switch(r.nextInt(calm?4:9)){
          case 0: case 1: case 2: { // a new message, with TDLib's order of updates and questions in between
            next+=1+r.nextInt(3);Msg m=new Msg(next,r.nextInt(3)==0,r.nextInt(6)==0);long oldRead=chat.read,oldTop=chat.top;boolean first=chat.unread==0;
            if(m.out){m.hidden=false;chat.all.put(m.id,m);chat.top=m.id;break;}
            if(first)ledger.start(oldRead,oldTop,0,Collections.emptyList());
            chat.all.put(m.id,m);
            boolean late=!calm&&r.nextInt(4)==0; // the unread count is told last while the chat is open
            if(!late){chat.unread++;if(!calm&&r.nextBoolean())ask(ledger,chat,chat.unread,oldTop,chat.hidden().size(),when+" count first");}
            ledger.onNewMessage(m.id,m.hidden);
            if(!calm&&r.nextBoolean()&&!late)ask(ledger,chat,chat.unread,oldTop,chat.hidden().size(),when+" message known");
            chat.top=m.id;
            if(late){
              if(r.nextBoolean()&&chat.unread>0)ask(ledger,chat,chat.unread,chat.top,-2,when+" count late, must be unknown");
              chat.unread++;
            }
            break;
          }
          case 3: { // read somewhere, up to any message
            List<Long> ids=new ArrayList<>(chat.all.tailMap(chat.read,false).keySet());
            if(!ids.isEmpty()){chat.read=ids.get(r.nextInt(ids.size()));chat.unread=chat.unread();}
            break;
          }
          case 4: { // deleted; the count follows with the next update
            List<Long> ids=new ArrayList<>(chat.all.keySet());if(ids.size()<2)break;long id=ids.get(r.nextInt(ids.size()-1));
            chat.all.remove(id);ledger.onMessagesDeleted(new long[]{id});chat.unread=chat.unread();break;
          }
          case 5: { // messages that came without updates
            if(r.nextInt(3)!=0)break;int n=1+r.nextInt(3);
            for(int i=0;i<n;i++){next+=1+r.nextInt(3);chat.all.put(next,new Msg(next,r.nextBoolean(),false));}
            chat.top=next;chat.unread=chat.unread();break;
          }
          case 6: { // a scan starts, and finishes later
            if(chat.unread>0){scanRead=chat.read;scanTop=chat.top;scanUnread=chat.unread;scanHidden=chat.hidden();scanDeletions=ledger.startScan(chat.read);}break;
          }
          case 7: if(scanHidden!=null){if(scanDeletions==ledger.deletions())ledger.start(scanRead,scanTop,scanUnread,scanHidden);scanHidden=null;}break;
          default: break;
        }
        if(chat.unread>0)ask(ledger,chat,chat.unread,chat.top,chat.hidden().size(),when);
        if(seed%2==0)single(ledger,chat,when);
      }
    }
  }
}
"""


class HiddenUnreadLedgerTest(unittest.TestCase):
    def run_with(self, change=None):
        source = LEDGER.read_text(encoding="utf-8")
        if change:
            self.assertEqual(source.count(change[0]), 1)
            source = source.replace(*change)
        run_java({"moe/kirao/mgx/MoexHiddenUnreadLedger.java": source,
                  "moe/kirao/mgx/LedgerHarness.java": HARNESS}, "moe.kirao.mgx.LedgerHarness")

    def fails(self, change):
        # Not any exception: a replacement that no longer matches must not pass for a caught fault.
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            self.run_with(change)
        self.assertEqual(caught.exception.cmd[0], "java")

    def test_answers_are_exact_or_unknown(self):
        self.run_with()

    def test_negative_deletions_ignored(self):
        self.fails(("known = false; // an unread", "// an unread"))

    def test_negative_deletion_during_scan_ignored(self):
        self.fails(("        deletions++;\n", ""))

    def test_negative_first_scan_ignores_deletions(self):
        self.fails(("messageId > scannedAfterId", "known && messageId > lastReadId"))

    def test_negative_read_messages_spoil_scans(self):
        self.fails(("messageId > scannedAfterId", "true"))

    def test_negative_unannounced_messages_forgotten(self):
        self.fails(("known = false; // messages came", "// messages came"))

    def test_negative_gap_ignored(self):
        self.fails(("      if (expected != unreadCount) {", "      if (false) {"))

    def test_negative_sending_ignored(self):
        self.fails(("if (!newMessages.isEmpty()) {", "if (false) {"))


if __name__ == "__main__":
    unittest.main()

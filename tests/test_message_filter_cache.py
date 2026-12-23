"""The remembered results of the keyword filter: the production MoexMessageFilter with counted pattern runs.

Only the call that runs a pattern is wrapped in a counter; Android and TDLib are the doubles of test_preview_filter.
"""
import subprocess
import unittest

from test_preview_filter import fixtures, run_java

FILTER = "moe/kirao/mgx/MoexMessageFilter.java"
RUN = "pattern.matcher(text).find()"

HARNESS = r"""
import java.util.concurrent.*;
import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.telegram.Tdlib;
import moe.kirao.mgx.*;
public class FilterCacheHarness {
  static final Tdlib tdlib=new Tdlib();static int checks;
  static void check(boolean value,String reason){checks++;if(!value)throw new AssertionError(reason);}
  static TdApi.Message message(String text){TdApi.Message m=new TdApi.Message();m.content.text=new String(text);return m;}
  /** Whether it is hidden, asked for the given number of times. Returns how often a pattern ran. */
  static int ask(String text,boolean hidden,int times){
    int before=Counter.runs.get();
    for(int i=0;i<times;i++)check(MoexMessageFilter.shouldHideInChat(tdlib,message(text),false)==hidden,"\""+text.substring(0,Math.min(20,text.length()))+"\" hidden: "+hidden);
    return Counter.runs.get()-before;
  }
  static String repeat(String s,int count){StringBuilder b=new StringBuilder();for(int i=0;i<count;i++)b.append(s);return b.toString();}
  public static void main(String[] args) throws Exception {
    MoexConfig c=MoexConfig.instance();c.setFilterEnabled(true);
    check(ask("Buy at Amazon",false,3)==0,"no patterns, nothing to run");
    c.setFilterPatterns("amazon\ncasino");
    check(ask("Buy at Amazon",true,5)==1,"the first pattern that matches, once for every row and list");
    check(ask("An ordinary text",false,5)==2,"a text that isn't hidden is remembered too");
    c.setFilterPatterns("ordinary");
    check(ask("An ordinary text",true,2)==1&&ask("Buy at Amazon",false,2)==1,"other patterns, other results");
    c.setFilterPatterns("Ordinary");c.setFilterCaseInsensitive(false);
    check(ask("An ordinary text",false,2)==1,"so with the case");
    c.setFilterEnabled(false);c.setFilterPatterns("text");check(ask("An ordinary text",false,2)==0,"switched off");
    c.setFilterEnabled(true);check(ask("An ordinary text",true,2)==1,"and on again");

    for(int i=0;i<63;i++)ask("text "+i,true,1);
    check(ask("An ordinary text",true,1)==0,"64 texts are kept");
    ask("text 63",true,1);ask("text 64",true,1);
    check(ask("An ordinary text",true,1)==0&&ask("text 0",true,1)==1,"those asked for last");
    String longText=repeat("0123456789abcdef",256);
    check(ask(longText,false,2)==1&&ask(longText+"text",true,2)==2,"longer ones aren't kept");

    // Another thread runs a slow pattern: who asks for a known text doesn't wait for it, and what it finds with patterns
    // that were replaced meanwhile isn't used.
    CountDownLatch running=new CountDownLatch(1),go=new CountDownLatch(1);
    Counter.during=()->{Counter.during=null;running.countDown();try{go.await(10,TimeUnit.SECONDS);}catch(InterruptedException e){}};
    ExecutorService other=Executors.newCachedThreadPool();
    try{
      Future<Boolean> slow=other.submit(()->MoexMessageFilter.matchesRegex(message("a slow text")));
      check(running.await(10,TimeUnit.SECONDS),"started");
      Future<Integer> known=other.submit(()->ask("An ordinary text",true,1));
      check(known.get(5,TimeUnit.SECONDS)==0,"known meanwhile");
      c.setFilterPatterns("nothing");go.countDown();
      check(slow.get(10,TimeUnit.SECONDS),"the old patterns hid it");
      check(ask("a slow text",false,2)==1,"the new ones don't");
    }finally{go.countDown();other.shutdownNow();}
    System.out.println("Filter results: "+checks+" production checks passed");
  }
}
"""


class MessageFilterCacheTest(unittest.TestCase):
    def run_harness(self, *changes):
        sources = fixtures()
        for old, new in ((RUN, "Counter.count(" + RUN + ")"), *changes):
            self.assertEqual(sources[FILTER].count(old), 1, old)
            sources[FILTER] = sources[FILTER].replace(old, new)
        sources["moe/kirao/mgx/Counter.java"] = """
package moe.kirao.mgx;
public class Counter {
  public static final java.util.concurrent.atomic.AtomicInteger runs=new java.util.concurrent.atomic.AtomicInteger();
  public static volatile Runnable during;
  static boolean count(boolean found){runs.incrementAndGet();Runnable r=during;if(r!=null)r.run();return found;}
}
"""
        sources["FilterCacheHarness.java"] = HARNESS
        run_java(sources, "FilterCacheHarness")

    def test_each_text_is_looked_through_once(self):
        self.run_harness()

    def test_negative_controls(self):
        for change in (("if (known != null) return known;", ""),
                       ("return size() > MAX_RESULTS;", "return false;"),
                       ("text.length() <= MAX_TEXT_LENGTH;", "true;")):
            with self.subTest(change[0]), self.assertRaises(subprocess.CalledProcessError) as caught:
                self.run_harness(change)
            self.assertEqual(caught.exception.cmd[0], "java")


if __name__ == "__main__":
    unittest.main()

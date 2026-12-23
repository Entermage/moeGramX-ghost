"""Small animations that play at the same time: how often the screen is drawn for them."""
import re
import unittest
import test_history_preview as base
from test_history_preview import method

JAVA = base.ROOT / 'app/src/main/java/org/thunderdog/challegram'
ACTOR = (JAVA / 'loader/gif/GifActor.java').read_text(encoding='utf-8')
LIMITER = (JAVA / 'receiver/RefreshRateLimiter.java').read_text(encoding='utf-8')
RECEIVER = (JAVA / 'loader/gif/GifReceiver.java').read_text(encoding='utf-8')
ASYNC = 'HandlerCompat.createAsync(Looper.getMainLooper()'
SNAP = 'file.hasOptimizations() ? Math.floor(now / frameDelay) * frameDelay : now'
SHARED = 'return maxFrameRate <= Config.MAX_ANIMATED_EMOJI_REFRESH_RATE;'

HARNESS = r'''
import java.util.*;

public class Harness {
  static double time; static double refresh = 60; static final Random random = new Random(5);
  static class SystemClock { static long uptimeMillis() { return (long) time; } }
  static class Screen { static float refreshRate() { return (float) refresh; } }
  static class Config { static final float MAX_ANIMATED_EMOJI_REFRESH_RATE = 30f; }
  static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }

  // ---- a row of the list, drawn at the next vsync once it is invalid ----
  static class View { boolean invalid; final List<Actor> actors = new ArrayList<>(); final Limiter limiter; View(float rate) { limiter = new Limiter(this, rate); } void invalidate() { invalid = true; } }
  static class Handler { double due = -1; void sendEmptyMessageDelayed(int what, long delay) { due = SystemClock.uptimeMillis() + delay; } void removeMessages(int what) { due = -1; } }
  static class Limiter {
    final View target; final float maxFrameRate; final Handler handler = new Handler(); final Set<Limiter> otherRefreshRateLimiters = new HashSet<>();
    static final int WHAT = 0; static final long SHARED_TICKS_TOLERANCE_MS = TOLERANCE, SHARED_TICKS_DELAY_MS = DELAY, SHARED_TICKS_MIN_GAP_MS = GAP; boolean isScheduled; long lastInvalidateTime, lastRequestTime;
    Limiter(View v, float rate) { target = v; maxFrameRate = rate; }
    LIMITER
  }

  // ---- an animation: its next frame is due, the row is told, the frame shows with the next draw, which asks for another ----
  static class GifFile { boolean small; boolean hasOptimizations() { return small; } int getFileId() { return 1; } }
  static class GifState { boolean isFrozen() { return false; } }
  static class GifBridge {
    static final GifBridge instance = new GifBridge(); static GifBridge instance() { return instance; }
    boolean scheduleNextFrame(Actor a, int id, long delay, boolean force) { a.due = SystemClock.uptimeMillis() + delay; return true; }
  }
  static class Actor {
    static final int FLAG_CANCELLED = 1; static final long MAX_FRAME_CLOCK_DRIFT_MS = 100;
    final GifFile file = new GifFile(); final boolean isLottie; final long[] metadata = new long[8]; final double frameRate; double nextFrameTime; long lastTimeStamp; int flags; GifState gif = new GifState();
    double due = -1; boolean canApply; int frames; double begin, shownAt; int longWaits;
    Actor(boolean small, boolean lottie, double fps) { file.small = small; isLottie = lottie; frameRate = fps; metadata[2] = (long) (fps * 1000); }
    double screenFrameRate() { return refresh; } double maxFrameRate() { return file.small ? 30 : 60; }
    SCHEDULE
  }

  /** The draws of the screen in the last 10 s of 20. */
  static int play(List<View> views, boolean stall) {
    double start = 2_000_000_000.0 + random.nextInt(1000000), from = start + 10000, end = from + 10000, step = 0.25, vsync = start + random.nextDouble() * 10;
    for (View v : views) for (Actor a : v.actors) a.begin = start + random.nextInt(3000);
    int draws = 0;
    for (time = start; time < end; time += step) {
      // Once something is to be drawn, messages that aren't asynchronous wait for it
      boolean barrier = false; for (View v : views) barrier |= v.invalid;
      if (stall && time > start + 5000 && time < start + 5400) { vsync = Math.max(vsync, time); continue; }
      for (View v : views) {
        for (Actor a : v.actors) {
          if (a.begin > 0 && time >= a.begin) { a.begin = 0; a.canApply = true; v.limiter.invalidate(); }
          if (a.due >= 0 && time >= a.due + a.lag() && (FRAMES_ASYNC || !barrier)) { a.due = -1; a.canApply = true; v.limiter.invalidate(); }
        }
        Handler h = v.limiter.handler; if (h.due >= 0 && time >= h.due && (LIMITER_ASYNC || !barrier)) { h.due = -1; v.limiter.onPerformInvalidate(); }
      }
      if (time >= vsync) {
        vsync += 1000.0 / refresh; boolean drawn = false;
        for (View v : views) if (v.invalid) {
          v.invalid = false; drawn = true;
          for (Actor a : v.actors) if (a.canApply) {
            a.canApply = false; a.scheduleNext(false);
            if (time >= from) { a.frames++; if (a.shownAt > 0 && time - a.shownAt > 55) a.longWaits++; } a.shownAt = time;
          }
        }
        if (drawn && time >= from) draws++;
      }
    }
    return draws;
  }

  public static void main(String[] args) {
    for (double rate : new double[] {60, 59.94, 60.3, 90, 120}) {
      refresh = rate; int total = 0, frames = 0, waits = 0, animations = 0;
      for (int run = 0; run < 30; run++) {
        List<View> views = new ArrayList<>(); int count = 3 + random.nextInt(8);
        for (int i = 0; i < count; i++) {
          View v = new View(30); views.add(v);
          // Videos among them have 30 frames per second at most
          for (int k = 1 + random.nextInt(3); k > 0; k--) { boolean lottie = random.nextInt(4) != 0; v.actors.add(new Actor(true, lottie, lottie && random.nextBoolean() ? 60 : 30)); }
        }
        int draws = play(views, run % 2 == 0); total += draws;
        check(draws <= 420, "drawn " + draws + " times in 10 s for rows of 30 frames per second at " + rate + " Hz");
        for (View v : views) for (Actor a : v.actors) { frames += a.frames; waits += a.longWaits; animations++; check(a.frames >= 270 && a.frames <= 310, "an animation shows " + a.frames + " frames in 10 s at " + rate + " Hz"); }
      }
      System.out.println(rate + " Hz: draws " + total / 30 + ", frames " + frames / animations + ", waits over 55 ms " + (float) waits / animations + " in 10 s");
      check(total / 30 <= 345, "drawn " + total / 30 + " times on average at " + rate + " Hz");
    }
    // Beside a big sticker, which draws the screen all the time, small animations keep their speed
    for (double rate : new double[] {60, 120}) for (int run = 0; run < 20; run++) {
      refresh = rate; List<View> views = new ArrayList<>(); for (int i = 0; i < 4; i++) { View v = new View(i == 0 ? 60 : 30); v.actors.add(new Actor(i != 0, true, 60)); views.add(v); }
      play(views, false);
      for (View v : views.subList(1, 4)) for (Actor a : v.actors) check(a.frames >= 290 && a.longWaits <= 2, "beside a big sticker a small one shows " + a.frames + " frames, " + a.longWaits + " of them late, at " + rate + " Hz");
    }
    refresh = 60;
    // Videos of another rate keep it
    for (int run = 0; run < 20; run++) {
      Actor video = new Actor(true, false, run % 2 == 0 ? 25 : 24); View row = new View(30); row.actors.add(video); play(Collections.singletonList(row), false);
      check(video.frames >= video.frameRate * 10 - 3 && video.longWaits == 0, "a video of " + video.frameRate + " frames per second shows " + video.frames + ", " + video.longWaits + " of them late");
    }
    // What appears once shows at once; a row with a big sticker keeps the rate of the screen
    View v = new View(30); time = 5_000_000; v.limiter.invalidate(); check(v.invalid, "the first picture waits"); v.invalid = false; time += 36; v.limiter.invalidate(); check(v.invalid, "a picture after a while waits");
    v.invalid = false; time += 20; v.limiter.invalidate(); check(!v.invalid && v.limiter.handler.due > time && v.limiter.handler.due <= time + 34, "waits until " + v.limiter.handler.due);
    View big = new View(60); big.limiter.invalidate(); time += 17; big.invalid = false; big.limiter.invalidate(); check(big.invalid, "a big sticker waits for the ticks");
    for (int i = 0; i < 1000; i++) {
      Actor a = new Actor(true, true, 60); time = 2_000_000_000L + random.nextInt(1000000); a.scheduleNext(false);
      check(a.nextFrameTime > time - 0.001 && a.nextFrameTime <= time + 34, "the next frame is due at " + (a.nextFrameTime - time));
      Actor b = new Actor(false, true, 60); b.scheduleNext(false); check(Math.abs(b.nextFrameTime - time - 1000.0 / 60) < 0.001, "a big sticker waits for the ticks of small ones");
    }
  }
}
'''


class AnimationTicksTest(unittest.TestCase):
    run_java = base.HistoryPreviewTest.run_java

    def run_ticks(self, actor=ACTOR, limiter=LIMITER, receiver=RECEIVER):
        limits = '\n'.join(method(limiter, name) for name in (
            'protected void onPerformInvalidate ()', 'private long minRefreshDelay ()', 'private boolean sharesTicks ()',
            'private long delayUntilNextTick (long now)', 'public void onInvalidatePerformed ()', 'public void invalidate ()')).replace('RefreshRateLimiter other', 'Limiter other')
        return self.run_java({'Harness.java': HARNESS.replace('FRAMES_ASYNC', str(ASYNC in receiver).lower()).replace('LIMITER_ASYNC', str(ASYNC in limiter).lower()).replace('SCHEDULE', method(actor, 'private void scheduleNext (boolean force)') + '\n    int lag() { return hashCode() & 1; }').replace('LIMITER', limits).replace('TOLERANCE', re.search(r'SHARED_TICKS_TOLERANCE_MS = (\d+);', limiter).group(1)).replace('DELAY,', re.search(r'SHARED_TICKS_DELAY_MS = (\d+);', limiter).group(1) + ',').replace('GAP;', re.search(r'SHARED_TICKS_MIN_GAP_MS = (\d+;)', limiter).group(1))})

    def test_drawn_once_for_all(self):
        result = self.run_ticks()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rows_are_drawn_by_their_limiter_only(self):
        # A receiver with a view draws it for each of its frames, besides what its listener does.
        row = (JAVA / 'component/dialogs/ChatView.java').read_text(encoding='utf-8')
        for name in ('emojiStatusReceiver', 'reactionsReceiver', 'textMediaReceiver'):
            self.assertRegex(row, name + r' = new ComplexReceiver\(\)\s+\.setUpdateListener\(refreshRateLimiter\);')
        self.assertIn('this.receiver = new ComplexReceiver();', (JAVA / 'data/ComplexMediaHolder.java').read_text(encoding='utf-8'))

    def test_negative_messages_wait_for_the_draw(self):
        self.assertIn('beside a big sticker', self.run_ticks(limiter=LIMITER.replace(ASYNC, 'new Handler(Looper.getMainLooper()')).stderr)
        # Those with the frames: needed once decoding takes long as well, which isn't played here.
        self.assertIn(ASYNC, RECEIVER)

    def test_negative_each_row_its_own_time(self):
        self.assertEqual(LIMITER.count(SHARED), 1)
        self.assertIn('times in 10 s for', self.run_ticks(limiter=LIMITER.replace(SHARED, 'return false;')).stderr)


if __name__ == '__main__':
    unittest.main()

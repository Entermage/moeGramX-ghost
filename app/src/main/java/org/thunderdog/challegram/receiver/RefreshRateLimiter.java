/*
 * This file is a part of Telegram X
 * Copyright © 2014 (tgx-android@pm.me)
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 *
 * File created on 13/09/2022, 23:53.
 */

package org.thunderdog.challegram.receiver;

import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;

import androidx.annotation.CallSuper;
import androidx.core.os.HandlerCompat;

import org.thunderdog.challegram.config.Config;
import org.thunderdog.challegram.loader.ComplexReceiverUpdateListener;
import org.thunderdog.challegram.loader.Receiver;
import org.thunderdog.challegram.loader.ReceiverUpdateListener;
import org.thunderdog.challegram.tool.Screen;

import java.util.HashSet;
import java.util.Set;

public class RefreshRateLimiter implements ComplexReceiverUpdateListener, ReceiverUpdateListener {
  private final View target;
  private final Handler handler;
  private final float maxFrameRate;

  private final Set<RefreshRateLimiter> otherRefreshRateLimiters = new HashSet<>();

  public RefreshRateLimiter (View target, float maxRefreshRate) {
    this.target = target;
    this.maxFrameRate = maxRefreshRate != 0f ? maxRefreshRate : 60.0f;
    // Asynchronous: others wait for the draw when one is due, and each tick would come a frame of the screen later
    this.handler = HandlerCompat.createAsync(Looper.getMainLooper(), msg -> {
      onPerformInvalidate();
      return true;
    });
  }

  public void attachOtherRefreshLimiter (RefreshRateLimiter limiter) {
    otherRefreshRateLimiters.add(limiter);
    limiter.otherRefreshRateLimiters.add(this);
  }

  private void forceInvalidate () {
    target.invalidate();
    onInvalidatePerformed();
    if (!otherRefreshRateLimiters.isEmpty()) {
      for (RefreshRateLimiter otherLimiter : otherRefreshRateLimiters) {
        otherLimiter.onInvalidatePerformed();
      }
    }
  }

  public ReceiverUpdateListener passThroughUpdateListener () {
    return receiver ->
      forceInvalidate();
  }

  public ComplexReceiverUpdateListener passThroughComplexUpdateListener () {
    return (key, receiver) ->
      forceInvalidate();
  }

  private boolean isScheduled;

  @CallSuper
  protected void onPerformInvalidate () {
    isScheduled = false;
    target.invalidate();
    lastInvalidateTime = SystemClock.uptimeMillis();
    if (!otherRefreshRateLimiters.isEmpty()) {
      for (RefreshRateLimiter otherLimiter : otherRefreshRateLimiters) {
        otherLimiter.onInvalidatePerformed();
      }
    }
  }

  private long minRefreshDelay () {
    return (long) (1000.0f / Math.min(Screen.refreshRate(), maxFrameRate));
  }

  private static final long SHARED_TICKS_TOLERANCE_MS = 3;
  private static final long SHARED_TICKS_DELAY_MS = 4;
  private static final long SHARED_TICKS_MIN_GAP_MS = 24;

  /**
   * Views with animated emoji: a list has many of them, and when each keeps the time since its own last frame, the screen
   * is drawn at its full rate. So all of them wait for the same ticks.
   */
  private boolean sharesTicks () {
    return maxFrameRate <= Config.MAX_ANIMATED_EMOJI_REFRESH_RATE;
  }

  private long delayUntilNextTick (long now) {
    final double tick = 1000.0 / maxFrameRate;
    // GifActor asks for the next frames one frame of the screen ahead: a moment later all have done it
    final double shift = Math.floor(1000.0 / Screen.refreshRate()) - SHARED_TICKS_DELAY_MS;
    return (long) Math.ceil((Math.floor((now + shift) / tick) + 1) * tick - shift) - now;
  }

  private long lastRequestTime;
  private long lastInvalidateTime;

  private static final int WHAT = 0;

  public void onInvalidatePerformed () {
    // Call when invalidate() was called on `target`
    if (isScheduled) {
      isScheduled = false;
      handler.removeMessages(WHAT);
      lastInvalidateTime = SystemClock.uptimeMillis();
    }
  }

  public void invalidate () {
    if (isScheduled) {
      // Do nothing, invalidate() will happen soon.
      return;
    }
    long now = SystemClock.uptimeMillis();
    long minDelay = minRefreshDelay();
    if (sharesTicks()) {
      long timeElapsedSinceLastRequest = now - lastRequestTime;
      lastRequestTime = now;
      if (timeElapsedSinceLastRequest >= minDelay + SHARED_TICKS_TOLERANCE_MS && now - lastInvalidateTime >= SHARED_TICKS_MIN_GAP_MS) {
        // A single change, or an animation with fewer frames. Not one that is late and asks right after it was drawn
        onPerformInvalidate();
      } else {
        isScheduled = true;
        handler.sendEmptyMessageDelayed(WHAT, delayUntilNextTick(now));
      }
      return;
    }
    long timeElapsedSinceLastInvalidate = now - lastInvalidateTime;
    if (lastInvalidateTime == 0 || timeElapsedSinceLastInvalidate >= minDelay) {
      // It's been a while since last invalidate, it's OK to perform it immediately
      onPerformInvalidate();
    } else {
      isScheduled = true;
      handler.sendEmptyMessageDelayed(WHAT, minDelay - timeElapsedSinceLastInvalidate);
    }
  }

  @Override
  public void onRequestInvalidate (Receiver receiver, long key) {
    invalidate();
  }

  @Override
  public void onRequestInvalidate (Receiver receiver) {
    invalidate();
  }
}

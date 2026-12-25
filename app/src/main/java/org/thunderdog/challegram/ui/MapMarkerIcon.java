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
 * File created on 08/03/2018
 */
package org.thunderdog.challegram.ui;

import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.U;
import org.thunderdog.challegram.component.dialogs.ChatView;
import org.thunderdog.challegram.loader.ImageCache;
import org.thunderdog.challegram.loader.ImageFile;
import org.thunderdog.challegram.loader.ImageLoader;
import org.thunderdog.challegram.loader.Watcher;
import org.thunderdog.challegram.loader.WatcherReference;
import org.thunderdog.challegram.telegram.Tdlib;
import org.thunderdog.challegram.telegram.TdlibAccentColor;
import org.thunderdog.challegram.tool.Paints;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.util.text.Letters;

import me.vkryl.core.lambda.Destroyable;

/** The pin with a photo that marks a person on any map. */
abstract class MapMarkerIcon implements Watcher, Destroyable {
  protected static final float ANCHOR_X = 0.5f, ANCHOR_Y = 0.907f;

  protected final Tdlib tdlib;

  private final WatcherReference reference = new WatcherReference(this);

  private Canvas canvas;
  private Bitmap icon;

  protected MapMarkerIcon (Tdlib tdlib) {
    this.tdlib = tdlib;
  }

  /** The photo has been loaded and drawn. */
  protected abstract void onIconChanged (@NonNull Bitmap icon);

  protected final @Nullable Bitmap newSelfIcon () {
    TdApi.User user = tdlib.myUser();
    TdlibAccentColor accentColor = tdlib.cache().userAccentColor(user);
    Letters letters = tdlib.cache().userLetters(user);
    TdApi.File avatar = user != null && user.profilePhoto != null ? user.profilePhoto.small : null;
    return newIcon(accentColor, letters, avatar);
  }

  protected final @Nullable Bitmap newIcon (TdApi.Message message) {
    TdlibAccentColor accentColor;
    Letters letters;
    TdApi.File avatar;
    switch (message.senderId.getConstructor()) {
      case TdApi.MessageSenderChat.CONSTRUCTOR: {
        TdApi.Chat chat = tdlib.chat(((TdApi.MessageSenderChat) message.senderId).chatId);
        accentColor = tdlib.chatAccentColor(chat);
        letters = tdlib.chatLetters(chat);
        avatar = chat != null && chat.photo != null ? chat.photo.small : null;
        break;
      }
      case TdApi.MessageSenderUser.CONSTRUCTOR: {
        TdApi.User user = tdlib.cache().user(((TdApi.MessageSenderUser) message.senderId).userId);
        accentColor = tdlib.cache().userAccentColor(user);
        letters = tdlib.cache().userLetters(user);
        avatar = user != null && user.profilePhoto != null ? user.profilePhoto.small : null;
        break;
      }
      default:
        throw new IllegalArgumentException(message.senderId.toString());
    }
    return newIcon(accentColor, letters, avatar);
  }

  private Drawable liveBackground;

  private static void drawAvatar (Canvas c, Bitmap bitmap) {
    BitmapShader shader = new BitmapShader(bitmap, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
    Matrix matrix = new Matrix();
    float scale = Screen.dp(52) / (float) bitmap.getWidth();
    matrix.postTranslate(Screen.dp(5), Screen.dp(5));
    matrix.postScale(scale, scale);
    Paint roundPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    roundPaint.setShader(shader);
    shader.setLocalMatrix(matrix);
    RectF rect = Paints.getRectF();
    rect.set(Screen.dp(5), Screen.dp(5), Screen.dp(52 + 5), Screen.dp(52 + 5));
    c.drawRoundRect(rect, Screen.dp(26), Screen.dp(26), roundPaint);
  }

  private void drawAvatar (Canvas c, TdlibAccentColor accentColor, Letters letters, TdApi.File avatar) {
    int cx = Screen.dp(62) / 2;
    int cy = Screen.dp(62f) / 2;
    int radius = Screen.dp(26f);

    final ImageFile imageFile;
    if (avatar != null) {
      imageFile = new ImageFile(tdlib, avatar);
      imageFile.setSwOnly(true);
      imageFile.setSize(ChatView.getDefaultAvatarCacheSize());
      synchronized (ImageCache.getReferenceCounters()) {
        Bitmap avatarBitmap = ImageCache.instance().getBitmap(imageFile);
        if (U.isValidBitmap(avatarBitmap)) {
          drawAvatar(c, avatarBitmap);
          return;
        }
      }
    } else {
      imageFile = null;
    }

    c.drawCircle(cx, cy, radius, Paints.fillingPaint(accentColor.getPrimaryColor()));
    Paint paint = Paints.getMediumTextPaint(19f, accentColor.getPrimaryContentColor(), letters.needFakeBold);
    float textWidth = Paints.measureLetters(letters, 19f);
    c.drawText(letters.text, cx - textWidth / 2, cy + Screen.dp(6.5f), paint);

    requestFile(imageFile);
  }

  private @Nullable Bitmap newIcon (TdlibAccentColor accentColor, Letters letters, TdApi.File avatar) {
    Bitmap result = null;
    boolean success = false;
    try {
      if (liveBackground == null) {
        liveBackground = UI.getResources().getDrawable(R.drawable.bg_livepin);
        liveBackground.setBounds(0, 0, Screen.dp(62f), Screen.dp(76f));
      }
      result = Bitmap.createBitmap(Screen.dp(62), Screen.dp(76), Bitmap.Config.ARGB_8888);
      result.eraseColor(0);
      Canvas c = new Canvas(result);
      liveBackground.draw(c);

      this.canvas = c;
      this.icon = result;

      drawAvatar(c, accentColor, letters, avatar);
      success = true;
    } catch (Throwable t) {
      Log.w(t);
    }
    if (!success && result != null) {
      try {
        result.recycle();
      } catch (Throwable ignored) { }
      result = null;
    }
    return result;
  }

  @Override
  public void performDestroy () {
    requestFile(null);
  }

  private ImageFile requestedFile;

  private void requestFile (ImageFile imageFile) {
    if (this.requestedFile == null && imageFile == null) {
      return;
    }
    if (this.requestedFile != null && imageFile != null && this.requestedFile.accountId() == imageFile.accountId() && this.requestedFile.getId() == imageFile.getId()) {
      return;
    }
    if (this.requestedFile != null) {
      ImageLoader.instance().removeWatcher(reference);
    }
    this.requestedFile = imageFile;
    if (imageFile != null) {
      ImageLoader.instance().requestFile(imageFile, reference);
    }
  }

  private boolean isRequested (ImageFile file) {
    return this.requestedFile != null && this.requestedFile.getId() == file.getId() && this.requestedFile.accountId() == file.accountId();
  }

  @Override
  public void imageLoaded (final ImageFile file, boolean successful, Bitmap bitmap) {
    if (successful && isRequested(file) && canvas != null && U.isValidBitmap(bitmap)) {
      drawAvatar(canvas, bitmap);
      UI.post(() -> {
        if (isRequested(file)) {
          onIconChanged(icon);
        }
      });
    }
  }

  @Override
  public void imageProgress (ImageFile file, float progress) { }
}

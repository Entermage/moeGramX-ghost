package org.thunderdog.challegram.data;

import android.graphics.Canvas;
import android.net.Uri;
import android.view.MotionEvent;
import android.view.View;

import androidx.annotation.StringRes;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.component.chat.MessageView;
import org.thunderdog.challegram.component.chat.MessagesManager;
import org.thunderdog.challegram.core.Lang;
import org.thunderdog.challegram.loader.Receiver;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.util.AppUpdater;

import moe.kirao.mgx.utils.SystemUtils;

public class TGMessageUnsupported extends TGMessageText implements TGInlineKeyboard.ClickListener, AppUpdater.Listener {
  private TGInlineKeyboard actionButton;
  private @StringRes int actionStringRes;
  private boolean isListeningForUpdates;

  public TGMessageUnsupported (MessagesManager context, TdApi.Message msg, TdApi.FormattedText text) {
    super(context, msg, text);
  }

  private @StringRes int findActionStringRes () {
    int state = context().appUpdater().state();
    if (state != AppUpdater.State.NONE && state != AppUpdater.State.CHECKING) {
      return R.string.AppUpdateInstall;
    }
    return buildExternalMessageLink() != null ? R.string.OpenInExternalApp : 0;
  }

  @Override
  protected void buildContent (int maxWidth) {
    super.buildContent(maxWidth);
    actionStringRes = findActionStringRes();
    if (actionStringRes == 0) {
      actionButton = null;
      return;
    }
    if (actionButton == null) {
      actionButton = new TGInlineKeyboard(this, false);
      actionButton.setViewProvider(currentViews);
    }
    actionButton.setCustom(0, Lang.getString(actionStringRes), maxWidth, false, this);
  }

  private int getActionButtonY () {
    return super.getContentHeight() + Screen.dp(6f);
  }

  @Override
  protected void drawContent (MessageView view, Canvas c, int startX, int startY, int maxWidth, Receiver preview, Receiver receiver) {
    super.drawContent(view, c, startX, startY, maxWidth, preview, receiver);
    if (actionButton != null) {
      actionButton.draw(view, c, startX, startY + getActionButtonY());
    }
  }

  @Override
  protected int getContentHeight () {
    return actionButton != null ? getActionButtonY() + TGInlineKeyboard.getButtonHeight() : super.getContentHeight();
  }

  @Override
  protected int getContentWidth () {
    return actionButton != null ? Math.max(super.getContentWidth(), actionButton.getWidth()) : super.getContentWidth();
  }

  @Override
  protected int getBottomLineContentWidth () {
    return actionButton != null ? BOTTOM_LINE_EXPAND_HEIGHT : super.getBottomLineContentWidth();
  }

  @Override
  public boolean onTouchEvent (MessageView view, MotionEvent e) {
    if (actionButton != null && actionButton.onTouchEvent(view, e)) {
      return true;
    }
    return super.onTouchEvent(view, e);
  }

  @Override
  public boolean performLongPress (View view, float x, float y) {
    boolean res = super.performLongPress(view, x, y);
    return (actionButton != null && actionButton.performLongPress(view)) || res;
  }

  @Override
  public void onClick (View view, TGInlineKeyboard keyboard, TGInlineKeyboard.Button button) {
    AppUpdater appUpdater = context().appUpdater();
    switch (appUpdater.state()) {
      case AppUpdater.State.AVAILABLE:
        appUpdater.downloadUpdate();
        break;
      case AppUpdater.State.READY_TO_INSTALL:
        appUpdater.installUpdate();
        break;
      case AppUpdater.State.DOWNLOADING:
      case AppUpdater.State.INSTALLING:
        break;
      default: {
        String link = buildExternalMessageLink();
        if (link != null && !SystemUtils.openInOtherApp(Uri.parse(link))) {
          button.showTooltip(view, R.string.NoOtherTelegramApp);
        }
        break;
      }
    }
  }

  @Override
  public void onAppUpdateStateChanged (int state, int oldState, boolean isApk) {
    if (findActionStringRes() != actionStringRes) {
      rebuildAndUpdateContent();
    }
    if (actionButton != null) {
      if (state == AppUpdater.State.DOWNLOADING || state == AppUpdater.State.INSTALLING) {
        actionButton.firstButton().showProgressDelayed();
      } else {
        actionButton.firstButton().hideProgress();
      }
    }
  }

  @Override
  protected void onMessageAttachStateChange (boolean isAttached) {
    if (isAttached && !isListeningForUpdates) {
      isListeningForUpdates = true;
      context().appUpdater().addListener(this);
    }
  }

  @Override
  protected void onMessageContainerDestroyed () {
    super.onMessageContainerDestroyed();
    if (isListeningForUpdates) {
      isListeningForUpdates = false;
      context().appUpdater().removeListener(this);
    }
  }
}

/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.data;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;
import androidx.annotation.Nullable;
import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.core.Lang;
import org.thunderdog.challegram.loader.ComplexReceiver;
import org.thunderdog.challegram.loader.Receiver;
import org.thunderdog.challegram.navigation.ViewController;
import org.thunderdog.challegram.telegram.TdlibUi;
import org.thunderdog.challegram.theme.Theme;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.widget.ArticleBodyView;
import java.util.ArrayList;
import java.util.List;

import tgx.td.Td;

public final class PageBlockExpandableQuote extends PageBlockRichText {
  private boolean expanded;
  private int fullHeight, visibleHeight;
  private final Paint label = new Paint(Paint.ANTI_ALIAS_FLAG);

  /** The whole quote as one text, or null if it has anything but paragraphs. */
  public static @Nullable TdApi.RichText joinText (TdApi.PageBlockExpandableBlockQuote quote) {
    List<TdApi.RichText> texts = new ArrayList<>();
    for (TdApi.PageBlock block : quote.blocks) {
      if (block.getConstructor() != TdApi.PageBlockParagraph.CONSTRUCTOR) return null;
      if (!texts.isEmpty()) texts.add(new TdApi.RichTextPlain("\n"));
      texts.add(((TdApi.PageBlockParagraph) block).text);
    }
    if (!Td.isEmpty(quote.credit)) {
      if (!texts.isEmpty()) texts.add(new TdApi.RichTextPlain("\n"));
      texts.add(new TdApi.RichTextItalic(quote.credit));
    }
    return new TdApi.RichTexts(texts.toArray(new TdApi.RichText[0]));
  }

  public PageBlockExpandableQuote (ViewController<?> context, TdApi.PageBlockExpandableBlockQuote quote, TdApi.RichText text, TdlibUi.UrlOpenParameters parameters) {
    super(context, quote, text, 0, TGMessage.getTextStyleProvider(), parameters);
    label.setTextSize(Screen.dp(14f));
  }
  @Override protected int computeHeight (View view, int width) {
    fullHeight = super.computeHeight(view, width);
    visibleHeight = expanded ? fullHeight : Math.min(fullHeight, Screen.dp(120f));
    return visibleHeight + (fullHeight > Screen.dp(120f) ? Screen.dp(40f) : 0);
  }
  @Override public boolean isClickable () { return true; }
  @Override public boolean handleTouchEvent (View view, MotionEvent event) { return event.getY() < visibleHeight && super.handleTouchEvent(view, event); }
  @Override public boolean onClick (View view, boolean longPress) {
    if (longPress || fullHeight <= Screen.dp(120f)) return false;
    expanded = !expanded; invalidateHeight(view); currentViews.invalidate();
    ArticleBodyView body = ArticleBodyView.find(view);
    if (body != null) body.relayoutArticle();
    return true;
  }
  @Override public void drawInternal (View view, Canvas canvas, Receiver preview, Receiver receiver, ComplexReceiver icons) {
    int save = canvas.save(); canvas.clipRect(0, 0, view.getWidth(), visibleHeight);
    super.drawInternal(view, canvas, preview, receiver, icons); canvas.restoreToCount(save);
    if (fullHeight > Screen.dp(120f)) {
      label.setColor(Theme.textLinkColor());
      String text = Lang.getString(expanded ? R.string.ArticleShowLess : R.string.ArticleReadMore);
      canvas.drawText(text, isFullyRtl() ? view.getWidth() - label.measureText(text) : 0, visibleHeight + Screen.dp(25f), label);
    }
  }
}

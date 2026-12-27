/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.widget;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.view.ViewTreeObserver;
import android.widget.TextView;
import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.component.chat.MessageViewGroup;
import org.thunderdog.challegram.component.inline.CustomResultView;
import org.thunderdog.challegram.core.Lang;
import org.thunderdog.challegram.data.PageBlock;
import org.thunderdog.challegram.data.PageBlockFile;
import org.thunderdog.challegram.data.TGMessageArticle;
import org.thunderdog.challegram.theme.ColorId;
import org.thunderdog.challegram.theme.Theme;
import org.thunderdog.challegram.tool.Fonts;
import org.thunderdog.challegram.tool.Paints;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.ui.SettingHolder;
import me.vkryl.core.lambda.Destroyable;

import java.util.ArrayList;
import java.util.List;

/** Real child views preserve native text links, file controls, table scrolling and slideshows. */
public final class ArticleBodyView extends ViewGroup implements Destroyable {
  private TGMessageArticle message;
  private int revision = -1;
  private boolean attached;
  private final List<TGMessageArticle.Row> visibleRows = new ArrayList<>();
  private final java.util.Set<View> attachedChildren = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
  private TextView expand;
  private int boundTop, boundBottom;
  private final Rect viewport = new Rect();
  private final ViewTreeObserver.OnPreDrawListener visibilityListener = () -> {
    // RecyclerView can move an already measured item without measuring its children again.
    // Check after layout, when local visibility reflects the item's new position.
    if (message != null && getLocalVisibleRect(viewport) &&
        (viewport.top < boundTop || Math.min(viewport.bottom, message.getArticleBodyHeight()) > boundBottom)) {
      requestLayout();
      return false;
    }
    return true;
  };

  @Override protected void onAttachedToWindow () { super.onAttachedToWindow(); getViewTreeObserver().addOnPreDrawListener(visibilityListener); }
  @Override protected void onDetachedFromWindow () { getViewTreeObserver().removeOnPreDrawListener(visibilityListener); super.onDetachedFromWindow(); }

  public ArticleBodyView (Context context) {
    super(context);
    setClipChildren(true);
    setLayoutParams(new ViewGroup.LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT));
  }

  public void setMessage (TGMessageArticle message) {
    if (this.message != message) {
      clear();
      this.message = message;
      revision = -1;
    }
    setVisibility(message == null ? GONE : VISIBLE);
    requestLayout();
  }

  private void clear () {
    for (int i = 0; i < getChildCount(); i++) {
      View child = getChildAt(i);
      setAttached(child, false);
      if (child instanceof PageBlockView) ((PageBlockView) child).setBlock(null);
      if (child instanceof Destroyable) ((Destroyable) child).performDestroy();
    }
    removeAllViews();
    visibleRows.clear();
    expand = null;
  }

  private void bind () {
    if (message == null) return;
    int screen = getResources().getDisplayMetrics().heightPixels;
    boolean visible = getLocalVisibleRect(viewport);
    int top = visible ? viewport.top : 0, bottom = visible ? Math.min(viewport.bottom, message.getArticleBodyHeight()) : Math.min(screen, message.getArticleBodyHeight());
    if (revision == message.getArticleRevision() && top >= boundTop && bottom <= boundBottom) return;
    clear();
    revision = message.getArticleRevision();
    boundTop = Math.max(0, top - screen); boundBottom = Math.min(message.getArticleBodyHeight(), bottom + screen);
    for (TGMessageArticle.Row row : message.getArticleRows()) {
      if (row.top >= boundBottom) break;
      if (row.top + row.height < boundTop) continue;
      PageBlock block = row.block;
      View child = SettingHolder.create(getContext(), message.tdlib(), block.getRelatedViewType(), null,
        view -> click(view, block), view -> longClick(view, block), message.controller(), null, null).itemView;
      // Instant View's adapter supplies opaque list backgrounds; messages use their
      // parent chat surface. This also prevents spacer rows painting colored bars.
      child.setBackground(null);
      addView(child, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
      child.setTag(block);
      if (child instanceof PageBlockView) ((PageBlockView) child).setBlock(block);
      else if (child instanceof PageBlockWrapView) ((PageBlockWrapView) child).setBlock(block);
      else if (child instanceof CustomResultView) ((CustomResultView) child).setInlineResult(((PageBlockFile) block).getFile());
      visibleRows.add(row);
      setAttached(child, attached);
    }
    if (message.hasExpandButton()) {
      expand = new TextView(getContext());
      expand.setText(Lang.getString(message.getExpandButtonText()));
      expand.setTextColor(Theme.textLinkColor());
      expand.setTypeface(Fonts.getRobotoMedium());
      expand.setTextSize(16f);
      expand.setGravity(Gravity.CENTER);
      expand.setOnClickListener(view -> message.expandArticle());
      addView(expand);
    }
  }

  private void click (View view, PageBlock block) {
    if (message == null || block.onClick(view, false)) return;
    if (block.getOriginalBlock() instanceof TdApi.PageBlockDetails) {
      TdApi.PageBlockDetails details = (TdApi.PageBlockDetails) block.getOriginalBlock();
      details.isOpen = !details.isOpen;
      message.rebuildArticle();
    }
  }

  private boolean longClick (View view, PageBlock block) {
    if (block.onClick(view, true)) return true;
    if (getParent() instanceof MessageViewGroup) {
      ((MessageViewGroup) getParent()).getMessageView().performArticleLongPress(getLeft() + view.getLeft(), getTop() + view.getTop());
      return true;
    }
    return false;
  }

  @Override public boolean dispatchTouchEvent (MotionEvent event) {
    if (message == null || message.messagesController().inSelectMode()) return false;
    return super.dispatchTouchEvent(event);
  }

  @Override protected void onMeasure (int widthSpec, int heightSpec) {
    setMeasuredDimension(MeasureSpec.getSize(widthSpec), MeasureSpec.getSize(heightSpec));
    bind();
    int width = getMeasuredWidth();
    for (int i = 0; i < visibleRows.size(); i++) {
      TGMessageArticle.Row row = visibleRows.get(i);
      getChildAt(i).measure(MeasureSpec.makeMeasureSpec(Math.max(1, width - row.left - row.right), MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(row.height, MeasureSpec.EXACTLY));
    }
    if (expand != null) expand.measure(widthSpec, MeasureSpec.makeMeasureSpec(Screen.dp(48f), MeasureSpec.EXACTLY));
  }

  @Override protected void onLayout (boolean changed, int l, int t, int r, int b) {
    for (int i = 0; i < visibleRows.size(); i++) {
      View child = getChildAt(i);
      TGMessageArticle.Row row = visibleRows.get(i);
      int left = row.left;
      child.layout(left, row.top, left + child.getMeasuredWidth(), row.top + row.height);
    }
    if (expand != null) expand.layout(0, message.getArticleBodyHeight(), getMeasuredWidth(), getMeasuredHeight());
  }

  @Override protected void dispatchDraw (Canvas canvas) {
    if (message == null) return;
    int save = canvas.save();
    canvas.clipRect(0, 0, getWidth(), message.getArticleBodyHeight());
    for (int i = 0; i < visibleRows.size(); i++) {
      View child = getChildAt(i);
      TGMessageArticle.Row row = visibleRows.get(i);
      // Record every bound child, including the overscan window. Hardware display lists
      // survive scrolling: omitting an offscreen row here leaves a permanent blank when
      // RecyclerView moves it onscreen without invalidating this view's display list.
      drawChild(canvas, child, getDrawingTime());
      drawContainers(canvas, row, child);
    }
    canvas.restoreToCount(save);
    if (expand != null) drawChild(canvas, expand, getDrawingTime());
  }

  private void drawContainers (Canvas canvas, TGMessageArticle.Row row, View child) {
    final Object[] containers = row.block.getContainers();
    if (containers.length == 0) return;
    final boolean rtl = message.getArticle().isRtl;
    final int direction = rtl ? -1 : 1;
    int x = rtl ? child.getRight() + row.indent : child.getLeft() - row.indent;
    final int end = x + row.indent * direction;
    for (int i = 0; i < containers.length; i++) {
      final Object container = containers[i];
      final int nextX = x + TGMessageArticle.getContainerIndent(container) * direction;
      if (rtl ? nextX < end : nextX > end) break; // Too deep, the indent is limited
      if (container instanceof PageBlock.ListItemInfo) {
        final PageBlock.ListItemInfo item = (PageBlock.ListItemInfo) container;
        if (item.firstBlock == row.block) {
          final int gap = item.list.hasCheckbox ? 0 : Screen.dp(6f) * direction;
          item.drawMarker(canvas, nextX - gap, row.top + row.block.getBulletTop(), rtl, 1f);
        }
      } else {
        drawQuoteLine(canvas, row, i, rtl ? x - Screen.dp(3f) : x);
      }
      x = nextX;
    }
  }

  private void drawQuoteLine (Canvas canvas, TGMessageArticle.Row row, int index, int left) {
    final boolean isFirst = !isInside(row.index - 1, row, index), isLast = !isInside(row.index + 1, row, index);
    final int width = Screen.dp(3f), padding = Screen.dp(2f);
    final RectF rect = Paints.getRectF();
    rect.set(left, row.top + (isFirst ? padding : 0), left + width, row.top + row.height - (isLast ? padding : 0));
    final Paint paint = Paints.fillingPaint(Theme.getColor(ColorId.blockQuoteLine));
    canvas.drawRoundRect(rect, width / 2f, width / 2f, paint);
    // The line goes on in the rows of the same quote
    if (!isFirst) canvas.drawRect(rect.left, rect.top, rect.right, rect.top + width, paint);
    if (!isLast) canvas.drawRect(rect.left, rect.bottom - width, rect.right, rect.bottom, paint);
  }

  private boolean isInside (int rowIndex, TGMessageArticle.Row row, int index) {
    final List<TGMessageArticle.Row> rows = message.getArticleRows();
    if (rowIndex < 0 || rowIndex >= rows.size()) return false;
    final Object[] other = rows.get(rowIndex).block.getContainers();
    return index < other.length && other[index] == row.block.getContainers()[index];
  }

  public static ArticleBodyView find (View child) {
    for (ViewParent parent = child.getParent(); parent instanceof View; parent = parent.getParent()) {
      if (parent instanceof ArticleBodyView) return (ArticleBodyView) parent;
    }
    return null;
  }

  public void relayoutArticle () { if (message != null) message.relayoutArticle(); }

  public boolean scrollToAnchor (String anchor) {
    return message != null && message.scrollToAnchor(this, anchor);
  }

  public boolean scrollToLoadedAnchor (TGMessageArticle expected, String anchor) {
    if (anchor == null || message == null || message != expected) return false;
    for (TGMessageArticle.Row row : message.getArticleRows()) {
      if (anchor.equals(row.block.getAnchor()) || row.block.hasChildAnchor(anchor)) {
        int top = row.top + (row.block.isAnchorOnBottom() ? row.height : row.block.getChildAnchorTop(anchor, Math.max(1, getWidth() - row.left - row.right)));
        post(() -> requestRectangleOnScreen(new Rect(0, top, getWidth(), top + Screen.dp(48f)), false));
        return true;
      }
    }
    return false;
  }

  private void setAttached (View child, boolean attached) {
    if (attached ? !attachedChildren.add(child) : !attachedChildren.remove(child)) return;
    if (child instanceof PageBlockView) { if (attached) ((PageBlockView) child).attach(); else ((PageBlockView) child).detach(); }
    else if (child instanceof PageBlockWrapView) { if (attached) ((PageBlockWrapView) child).attach(); else ((PageBlockWrapView) child).detach(); }
    else if (child instanceof CustomResultView) { if (attached) ((CustomResultView) child).attach(); else ((CustomResultView) child).detach(); }
  }
  public void attach () { attached = true; for (int i = 0; i < getChildCount(); i++) setAttached(getChildAt(i), true); }
  public void detach () { attached = false; for (int i = 0; i < getChildCount(); i++) setAttached(getChildAt(i), false); }
  @Override public void performDestroy () { clear(); message = null; }
}

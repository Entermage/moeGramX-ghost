/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.data;

import android.graphics.Canvas;
import android.view.View;
import androidx.annotation.NonNull;
import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.component.chat.MessageView;
import org.thunderdog.challegram.component.chat.MessagesManager;
import org.thunderdog.challegram.data.article.ArticleBlocks;
import org.thunderdog.challegram.data.article.ArticleRichText;
import org.thunderdog.challegram.loader.Receiver;
import org.thunderdog.challegram.telegram.TdlibUi;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.util.text.Text;
import org.thunderdog.challegram.util.text.TextWrapper;
import org.thunderdog.challegram.tool.Paints;
import org.thunderdog.challegram.unsorted.Settings;
import org.thunderdog.challegram.widget.ArticleBodyView;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import me.vkryl.core.lambda.Destroyable;

/** A rich message, shown with the blocks of Instant View. */
public final class TGMessageArticle extends TGMessage implements Text.ClickCallback {
  public static final class Row {
    public final PageBlock block;
    public final int index, top, height, indent, left, right;
    private Row (PageBlock block, int index, int top, int height, int indent, int left, int right) {
      this.block = block; this.index = index; this.top = top; this.height = height; this.indent = indent;
      this.left = left; this.right = right;
    }
  }

  private TdApi.RichMessage article;
  private List<PageBlock> blocks;
  private List<Row> rows = Collections.emptyList();
  private int width, height, bodyHeight, revision, requestGeneration;
  private boolean loading, loadFailed, hasWideBlocks;
  private float blocksFontSize;
  private String pendingAnchor;
  private java.lang.ref.WeakReference<ArticleBodyView> pendingAnchorView;

  public TGMessageArticle (MessagesManager manager, TdApi.Message message, TdApi.MessageRichMessage content) {
    super(manager, message);
    setArticle(content.message);
  }

  private void setArticle (TdApi.RichMessage article) {
    this.article = article;
    // Text and files are aligned with other messages, media and tables get the whole width
    boolean hasWideBlocks = false;
    for (TdApi.PageBlock block : article.blocks) {
      switch (block.getConstructor()) {
        case TdApi.PageBlockAnimation.CONSTRUCTOR:
        case TdApi.PageBlockPhoto.CONSTRUCTOR:
        case TdApi.PageBlockVideo.CONSTRUCTOR:
        case TdApi.PageBlockCover.CONSTRUCTOR:
        case TdApi.PageBlockCollage.CONSTRUCTOR:
        case TdApi.PageBlockSlideshow.CONSTRUCTOR:
        case TdApi.PageBlockEmbedded.CONSTRUCTOR:
        case TdApi.PageBlockMap.CONSTRUCTOR:
        case TdApi.PageBlockTable.CONSTRUCTOR:
          hasWideBlocks = true;
          break;
      }
    }
    this.hasWideBlocks = hasWideBlocks;
  }

  public TdApi.RichMessage getArticle () { return article; }
  public List<Row> getArticleRows () { return rows; }
  public int getArticleRevision () { return revision; }
  public int getArticleBodyHeight () { return bodyHeight; }
  public boolean hasExpandButton () { return height > bodyHeight; }
  public int getExpandButtonText () { return loading ? R.string.ArticleLoading : loadFailed ? R.string.ArticleRetry : R.string.ArticleReadMore; }

  @Override public boolean needViewGroup () { return true; }
  @Override protected boolean preferFullWidth () {
    return hasWideBlocks && UI.isPortrait() && !UI.isTablet() && isChannel() && !isEventLog();
  }
  @Override protected int getContentWidth () { return width; }
  @Override protected int getContentHeight () { return height; }
  @Override protected void drawContent (MessageView view, Canvas canvas, int x, int y, int maxWidth) { }
  @Override protected void drawContent (MessageView view, Canvas canvas, int x, int y, int maxWidth, Receiver preview, Receiver receiver) { }

  @Override protected void buildContent (int maxWidth) {
    width = maxWidth;
    final float fontSize = Settings.instance().getChatFontSize();
    if (blocks != null && blocksFontSize != fontSize) {
      destroyBlocks();
    }
    if (blocks == null) {
      blocksFontSize = fontSize;
      blocks = PageBlock.parseArticle(controller(), article, this);
      ArrayList<PageBlockMedia> media = new ArrayList<>();
      for (PageBlock block : blocks) {
        block.setIsChatContent();
        if (block instanceof PageBlockMedia) ((PageBlockMedia) block).setArticleMessage(getMessage());
        if (block instanceof PageBlockFile) ((PageBlockFile) block).setArticleMessage(this);
        if (block instanceof PageBlockMedia && ((PageBlockMedia) block).bindToList(controller(), null, media)) media.add((PageBlockMedia) block);
      }
    }
    List<Row> measured = new ArrayList<>(blocks.size());
    boolean fullWidth = useFullWidth();
    int top = 0;
    for (int i = 0; i < blocks.size(); i++) {
      PageBlock block = blocks.get(i);
      // Channel articles use the whole message width. Text and files need only
      // small reading margins, not the ordinary message's avatar column.
      boolean fullWidthMedia = fullWidth && block instanceof PageBlockMedia && block.isIndependent();
      int left = fullWidth && !fullWidthMedia ? Screen.dp(16f) : 0;
      int right = left;
      int rowWidth = Math.max(1, maxWidth - left - right);
      int indent = 0;
      for (Object container : block.getContainers()) {
        indent += getContainerIndent(container);
      }
      indent = Math.min(indent, rowWidth / 2);
      if (article.isRtl) right += indent; else left += indent;
      int rowHeight;
      try {
        rowHeight = block.getHeight(null, Math.max(1, rowWidth - indent));
      } catch (RuntimeException e) {
        // One bad block must not make the whole chat impossible to open
        Log.e("Cannot measure article block", e);
        if (block instanceof Destroyable) ((Destroyable) block).performDestroy();
        block = PageBlock.replaceUnsupported(controller(), block, article.isRtl);
        blocks.set(i, block);
        fullWidthMedia = false;
        rowHeight = block.getHeight(null, Math.max(1, rowWidth - indent));
      }
      // Photos may sit behind the channel avatar, but text and file controls
      // must start below it when they occupy the avatar column as well.
      if (top == 0 && rowHeight > 0 && fullWidth && !fullWidthMedia && hasHeader()) {
        top = Math.max(0, getHeaderPadding() + xAvatarRadius * 2 - getContentY());
      }
      measured.add(new Row(block, measured.size(), top, rowHeight, indent, left, right));
      top += rowHeight;
    }
    rows = Collections.unmodifiableList(measured);
    // A media block must not consume a fixed preview budget and hide all text below it.
    // Child views are already virtualized, so the complete document can retain its height.
    bodyHeight = top;
    height = bodyHeight + (!article.isFull ? Screen.dp(48f) : 0);
    revision++;
  }

  /** @see PageBlock#getContainers() */
  public static int getContainerIndent (Object container) {
    return container instanceof PageBlock.ListItemInfo ?
      ((PageBlock.ListItemInfo) container).getMessageIndent() : Screen.dp(12f);
  }

  private void destroyBlocks () {
    if (blocks == null) return;
    for (PageBlock block : blocks) {
      if (block instanceof Destroyable) ((Destroyable) block).performDestroy();
    }
    blocks = null;
  }

  public void rebuildArticle () {
    destroyBlocks();
    relayoutArticle();
  }
  public void relayoutArticle () {
    rebuildContent();
    invalidateContent(this);
    requestLayout();
  }

  public void expandArticle () {
    expandArticle(true);
  }

  private void expandArticle (boolean byUser) {
    if (loading) return;
    if (article.isFull) return;
    final int generation = ++requestGeneration;
    final long messageId = getId();
    loading = true;
    loadFailed = false;
    rebuildArticle();
    tdlib.send(new TdApi.GetFullRichMessage(getChatId(), messageId), (full, error) -> executeOnUiThreadOptional(() -> {
      if (generation != requestGeneration || messageId != getId()) return;
      loading = false;
      if (error != null || full == null || !full.isFull) {
        loadFailed = true;
        if (error != null && byUser) UI.showError(error);
      } else {
        setArticle(full);
      }
      rebuildArticle();
      if (article.isFull && pendingAnchor != null) {
        ArticleBodyView view = pendingAnchorView != null ? pendingAnchorView.get() : null;
        String anchor = pendingAnchor; pendingAnchor = null; pendingAnchorView = null;
        if (view != null) scrollToAnchor(view, anchor);
      }
    }));
  }

  @Override protected void onMessageAttachStateChange (boolean attached) {
    super.onMessageAttachStateChange(attached);
    // Full loading is part of reading a message, not an action hidden behind its last row.
    if (attached && !article.isFull && !loading && !loadFailed) {
      UI.post(() -> {
        if (isAttachedToView() && !article.isFull && !loading && !loadFailed) expandArticle(false);
      });
    }
  }

  public boolean scrollToAnchor (ArticleBodyView view, String anchor) {
    if (ArticleBlocks.revealAnchor(article.blocks, anchor)) {
      rebuildArticle();
      return view.scrollToLoadedAnchor(this, anchor);
    }
    if (!article.isFull) {
      pendingAnchor = anchor; pendingAnchorView = new java.lang.ref.WeakReference<>(view);
      expandArticle();
      return true;
    }
    return false;
  }

  @Override protected boolean updateMessageContent (TdApi.Message message, TdApi.MessageContent content, boolean isBottomMessage) {
    if (!(content instanceof TdApi.MessageRichMessage)) return false;
    requestGeneration++;
    loading = loadFailed = false;
    setArticle(((TdApi.MessageRichMessage) content).message);
    rebuildArticle();
    if (isAttachedToView() && !article.isFull) onMessageAttachStateChange(true);
    return true;
  }

  @Override protected void onMessageContainerDestroyed () {
    requestGeneration++;
    destroyBlocks();
    super.onMessageContainerDestroyed();
  }

  @Override public boolean onUrlClick (View view, String url, boolean isTextUrl, @NonNull TdlibUi.UrlOpenParameters parameters) {
    return clickCallback().onUrlClick(view, url, isTextUrl, parameters);
  }

  @Override public TdApi.LinkPreview findLinkPreview (String link) { return super.findLinkPreview(link); }
  @Override public boolean allowCopyText () { return canBeSaved(); }
  @Override public boolean canCopyContent () { return canBeSaved(); }
  public TdApi.FormattedText getArticleText () {
    return article.isFull ? new TdApi.FormattedText(ArticleRichText.preview(article, Integer.MAX_VALUE).text, new TdApi.TextEntity[0]) : null;
  }
  @Override public boolean onUsernameClick (String username) { return clickCallback().onUsernameClick(username); }
  @Override public boolean onUserClick (long userId) { return clickCallback().onUserClick(userId); }
  @Override public boolean onHashtagClick (String tag) { return clickCallback().onHashtagClick(tag); }
  @Override public boolean onCommandClick (View view, Text text, org.thunderdog.challegram.util.text.TextPart part, String command, boolean longPress) { return clickCallback().onCommandClick(view, text, part, command, longPress); }

  @Override public boolean onAnchorClick (View view, String anchor) {
    ArticleBodyView body = ArticleBodyView.find(view);
    return body != null && body.scrollToAnchor(anchor);
  }

  @Override public boolean onReferenceClick (View view, String name, String anchor, @NonNull TdlibUi.UrlOpenParameters parameters) {
    final TdApi.RichText reference = ArticleBlocks.findReference(article.blocks, anchor);
    if (reference == null || parameters.tooltip == null) return onAnchorClick(view, anchor);
    TextWrapper text = TextWrapper.parseRichText(controller(), this, reference, Paints.robotoStyleProvider(14f), parameters.tooltip.colorProvider(), parameters, null);
    parameters.tooltip.controller(controller()).show(text);
    return true;
  }

  @Override public boolean onButtonClick (View view, TdApi.InlineButton button, @NonNull TdlibUi.UrlOpenParameters parameters) {
    if (button.type instanceof TdApi.InlineKeyboardButtonTypeCopyText) {
      if (canBeSaved()) UI.copyText(((TdApi.InlineKeyboardButtonTypeCopyText) button.type).text, R.string.CopiedText);
      return true;
    }
    TGInlineKeyboard keyboard = new TGInlineKeyboard(this, false);
    TdApi.InlineKeyboardButton key = new TdApi.InlineKeyboardButton(TD.getText(button.text), 0, button.style, button.type);
    keyboard.set(getId(), new TdApi.ReplyMarkupInlineKeyboard(new TdApi.InlineKeyboardButton[][] {{key}}, false), Math.max(1, width), Math.max(1, width));
    return keyboard.clickFirstButton(view);
  }
}

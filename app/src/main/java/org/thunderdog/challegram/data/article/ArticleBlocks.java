/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.data.article;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;

import java.util.ArrayList;
import java.util.List;

/** Reads the blocks of a rich message: their plain text, anchors and references. */
public final class ArticleBlocks {
  private ArticleBlocks () { }

  private static final TdApi.PageBlock[] NO_BLOCKS = new TdApi.PageBlock[0];

  /** Blocks directly inside the block, without the items of a list. */
  private static @NonNull TdApi.PageBlock[] children (TdApi.PageBlock block) {
    switch (block.getConstructor()) {
      case TdApi.PageBlockBlockQuote.CONSTRUCTOR: return ((TdApi.PageBlockBlockQuote) block).blocks;
      case TdApi.PageBlockExpandableBlockQuote.CONSTRUCTOR: return ((TdApi.PageBlockExpandableBlockQuote) block).blocks;
      case TdApi.PageBlockDetails.CONSTRUCTOR: return ((TdApi.PageBlockDetails) block).blocks;
      case TdApi.PageBlockEmbeddedPost.CONSTRUCTOR: return ((TdApi.PageBlockEmbeddedPost) block).blocks;
      case TdApi.PageBlockCollage.CONSTRUCTOR: return ((TdApi.PageBlockCollage) block).blocks;
      case TdApi.PageBlockSlideshow.CONSTRUCTOR: return ((TdApi.PageBlockSlideshow) block).blocks;
      case TdApi.PageBlockCover.CONSTRUCTOR: return new TdApi.PageBlock[] {((TdApi.PageBlockCover) block).cover};
      default: return NO_BLOCKS;
    }
  }

  private static @Nullable TdApi.PageBlockCaption caption (TdApi.PageBlock block) {
    switch (block.getConstructor()) {
      case TdApi.PageBlockAnimation.CONSTRUCTOR: return ((TdApi.PageBlockAnimation) block).caption;
      case TdApi.PageBlockAudio.CONSTRUCTOR: return ((TdApi.PageBlockAudio) block).caption;
      case TdApi.PageBlockDocument.CONSTRUCTOR: return ((TdApi.PageBlockDocument) block).caption;
      case TdApi.PageBlockPhoto.CONSTRUCTOR: return ((TdApi.PageBlockPhoto) block).caption;
      case TdApi.PageBlockVideo.CONSTRUCTOR: return ((TdApi.PageBlockVideo) block).caption;
      case TdApi.PageBlockVoiceNote.CONSTRUCTOR: return ((TdApi.PageBlockVoiceNote) block).caption;
      case TdApi.PageBlockEmbedded.CONSTRUCTOR: return ((TdApi.PageBlockEmbedded) block).caption;
      case TdApi.PageBlockEmbeddedPost.CONSTRUCTOR: return ((TdApi.PageBlockEmbeddedPost) block).caption;
      case TdApi.PageBlockCollage.CONSTRUCTOR: return ((TdApi.PageBlockCollage) block).caption;
      case TdApi.PageBlockSlideshow.CONSTRUCTOR: return ((TdApi.PageBlockSlideshow) block).caption;
      case TdApi.PageBlockMap.CONSTRUCTOR: return ((TdApi.PageBlockMap) block).caption;
      default: return null;
    }
  }

  /** Text above the inner blocks. */
  private static @Nullable TdApi.RichText header (TdApi.PageBlock block) {
    switch (block.getConstructor()) {
      case TdApi.PageBlockTitle.CONSTRUCTOR: return ((TdApi.PageBlockTitle) block).title;
      case TdApi.PageBlockSubtitle.CONSTRUCTOR: return ((TdApi.PageBlockSubtitle) block).subtitle;
      case TdApi.PageBlockAuthorDate.CONSTRUCTOR: return ((TdApi.PageBlockAuthorDate) block).author;
      case TdApi.PageBlockHeader.CONSTRUCTOR: return ((TdApi.PageBlockHeader) block).header;
      case TdApi.PageBlockSubheader.CONSTRUCTOR: return ((TdApi.PageBlockSubheader) block).subheader;
      case TdApi.PageBlockSectionHeading.CONSTRUCTOR: return ((TdApi.PageBlockSectionHeading) block).text;
      case TdApi.PageBlockKicker.CONSTRUCTOR: return ((TdApi.PageBlockKicker) block).kicker;
      case TdApi.PageBlockParagraph.CONSTRUCTOR: return ((TdApi.PageBlockParagraph) block).text;
      case TdApi.PageBlockPreformatted.CONSTRUCTOR: return ((TdApi.PageBlockPreformatted) block).text;
      case TdApi.PageBlockFooter.CONSTRUCTOR: return ((TdApi.PageBlockFooter) block).footer;
      case TdApi.PageBlockThinking.CONSTRUCTOR: return ((TdApi.PageBlockThinking) block).text;
      case TdApi.PageBlockPullQuote.CONSTRUCTOR: return ((TdApi.PageBlockPullQuote) block).text;
      case TdApi.PageBlockDetails.CONSTRUCTOR: return ((TdApi.PageBlockDetails) block).header;
      case TdApi.PageBlockTable.CONSTRUCTOR: return ((TdApi.PageBlockTable) block).caption;
      case TdApi.PageBlockRelatedArticles.CONSTRUCTOR: return ((TdApi.PageBlockRelatedArticles) block).header;
      case TdApi.PageBlockMathematicalExpression.CONSTRUCTOR: return new TdApi.RichTextPlain(((TdApi.PageBlockMathematicalExpression) block).expression);
      default: return null;
    }
  }

  /** Text below the inner blocks. */
  private static @Nullable TdApi.RichText credit (TdApi.PageBlock block) {
    switch (block.getConstructor()) {
      case TdApi.PageBlockBlockQuote.CONSTRUCTOR: return ((TdApi.PageBlockBlockQuote) block).credit;
      case TdApi.PageBlockExpandableBlockQuote.CONSTRUCTOR: return ((TdApi.PageBlockExpandableBlockQuote) block).credit;
      case TdApi.PageBlockPullQuote.CONSTRUCTOR: return ((TdApi.PageBlockPullQuote) block).credit;
      default: return null;
    }
  }

  private static void appendLine (ArticlePlainText out, @Nullable TdApi.RichText line) {
    out.appendLine(new ArticlePlainText().append(line));
  }

  /** Stops soon after the limit, so the result may be longer. */
  static void appendText (ArticlePlainText out, TdApi.PageBlock[] blocks, int limit) {
    for (TdApi.PageBlock block : blocks) {
      if (out.length() >= limit) return;
      appendLine(out, header(block));
      if (block.getConstructor() == TdApi.PageBlockList.CONSTRUCTOR) {
        for (TdApi.PageBlockListItem item : ((TdApi.PageBlockList) block).items) {
          if (out.length() >= limit) return;
          ArticlePlainText text = new ArticlePlainText();
          appendText(text, item.blocks, limit);
          String marker = item.hasCheckbox ? (item.isChecked ? "☑" : "☐") : item.label;
          out.appendLine(marker.isEmpty() ? text : new ArticlePlainText().append(marker).append(" ").append(text));
        }
      } else if (block.getConstructor() == TdApi.PageBlockTable.CONSTRUCTOR) {
        for (TdApi.PageBlockTableCell[] row : ((TdApi.PageBlockTable) block).cells) {
          if (out.length() >= limit) return;
          ArticlePlainText text = new ArticlePlainText();
          for (TdApi.PageBlockTableCell cell : row) {
            if (text.length() > 0) text.append("\t");
            text.append(cell.text);
          }
          out.appendLine(text);
        }
      } else {
        appendText(out, children(block), limit);
      }
      TdApi.PageBlockCaption caption = caption(block);
      if (caption != null) {
        appendLine(out, caption.text);
        appendLine(out, caption.credit);
      }
      appendLine(out, credit(block));
    }
  }

  private interface TextVisitor {
    /** Returns true to stop. */
    boolean visit (TdApi.RichText text);
  }

  private static boolean visitText (@Nullable TdApi.RichText text, TextVisitor visitor) {
    if (text == null) return false;
    if (visitor.visit(text)) return true;
    if (text.getConstructor() == TdApi.RichTexts.CONSTRUCTOR) {
      for (TdApi.RichText child : ((TdApi.RichTexts) text).texts) {
        if (visitText(child, visitor)) return true;
      }
      return false;
    }
    return visitText(ArticleRichText.child(text), visitor);
  }

  /** Visits the texts and named anchors until the visitor stops; parents get the closed sections around that place. */
  private static boolean visit (TdApi.PageBlock[] blocks, @Nullable String anchor, @Nullable TextVisitor visitor, List<TdApi.PageBlockDetails> parents) {
    for (TdApi.PageBlock block : blocks) {
      if (anchor != null && block.getConstructor() == TdApi.PageBlockAnchor.CONSTRUCTOR && anchor.equals(((TdApi.PageBlockAnchor) block).name)) return true;
      TdApi.PageBlockCaption caption = caption(block);
      if (visitText(header(block), visitor) || visitText(credit(block), visitor) ||
        (caption != null && (visitText(caption.text, visitor) || visitText(caption.credit, visitor)))) return true;
      if (block.getConstructor() == TdApi.PageBlockList.CONSTRUCTOR) {
        for (TdApi.PageBlockListItem item : ((TdApi.PageBlockList) block).items) {
          if (visit(item.blocks, anchor, visitor, parents)) return true;
        }
      } else if (block.getConstructor() == TdApi.PageBlockTable.CONSTRUCTOR) {
        for (TdApi.PageBlockTableCell[] row : ((TdApi.PageBlockTable) block).cells) {
          for (TdApi.PageBlockTableCell cell : row) {
            if (visitText(cell.text, visitor)) return true;
          }
        }
      } else if (visit(children(block), anchor, visitor, parents)) {
        if (block.getConstructor() == TdApi.PageBlockDetails.CONSTRUCTOR) parents.add((TdApi.PageBlockDetails) block);
        return true;
      }
    }
    return false;
  }

  /** Opens the sections around the anchor. Returns false if there is no such anchor. */
  public static boolean revealAnchor (TdApi.PageBlock[] blocks, @Nullable String anchor) {
    if (anchor == null || anchor.isEmpty()) return false;
    List<TdApi.PageBlockDetails> parents = new ArrayList<>();
    boolean found = visit(blocks, anchor, text ->
      (text.getConstructor() == TdApi.RichTextAnchor.CONSTRUCTOR && anchor.equals(((TdApi.RichTextAnchor) text).name)) ||
      (text.getConstructor() == TdApi.RichTextReference.CONSTRUCTOR && anchor.equals(((TdApi.RichTextReference) text).name)), parents);
    if (found) {
      for (TdApi.PageBlockDetails details : parents) details.isOpen = true;
    }
    return found;
  }

  public static @Nullable TdApi.RichText findReference (TdApi.PageBlock[] blocks, @Nullable String name) {
    if (name == null || name.isEmpty()) return null;
    final TdApi.RichText[] result = new TdApi.RichText[1];
    visit(blocks, null, text -> {
      if (text.getConstructor() == TdApi.RichTextReference.CONSTRUCTOR && name.equals(((TdApi.RichTextReference) text).name)) {
        result[0] = ((TdApi.RichTextReference) text).text;
        return true;
      }
      return false;
    }, new ArrayList<>());
    return result[0];
  }
}

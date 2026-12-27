/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.data.article;

import org.drinkless.tdlib.TdApi;

/** Typed access to the child of rich-text wrappers. */
public final class ArticleRichText {
  private ArticleRichText () { }
  public static TdApi.RichText child (TdApi.RichText value) {
    switch (value.getConstructor()) {
      case TdApi.RichTextBold.CONSTRUCTOR: return ((TdApi.RichTextBold) value).text;
      case TdApi.RichTextItalic.CONSTRUCTOR: return ((TdApi.RichTextItalic) value).text;
      case TdApi.RichTextUnderline.CONSTRUCTOR: return ((TdApi.RichTextUnderline) value).text;
      case TdApi.RichTextStrikethrough.CONSTRUCTOR: return ((TdApi.RichTextStrikethrough) value).text;
      case TdApi.RichTextFixed.CONSTRUCTOR: return ((TdApi.RichTextFixed) value).text;
      case TdApi.RichTextSpoiler.CONSTRUCTOR: return ((TdApi.RichTextSpoiler) value).text;
      case TdApi.RichTextSubscript.CONSTRUCTOR: return ((TdApi.RichTextSubscript) value).text;
      case TdApi.RichTextSuperscript.CONSTRUCTOR: return ((TdApi.RichTextSuperscript) value).text;
      case TdApi.RichTextMarked.CONSTRUCTOR: return ((TdApi.RichTextMarked) value).text;
      case TdApi.RichTextButton.CONSTRUCTOR: return ((TdApi.RichTextButton) value).button.text;
      case TdApi.RichTextDateTime.CONSTRUCTOR: return ((TdApi.RichTextDateTime) value).text;
      case TdApi.RichTextMention.CONSTRUCTOR: return ((TdApi.RichTextMention) value).text;
      case TdApi.RichTextMentionName.CONSTRUCTOR: return ((TdApi.RichTextMentionName) value).text;
      case TdApi.RichTextHashtag.CONSTRUCTOR: return ((TdApi.RichTextHashtag) value).text;
      case TdApi.RichTextCashtag.CONSTRUCTOR: return ((TdApi.RichTextCashtag) value).text;
      case TdApi.RichTextBankCardNumber.CONSTRUCTOR: return ((TdApi.RichTextBankCardNumber) value).text;
      case TdApi.RichTextBotCommand.CONSTRUCTOR: return ((TdApi.RichTextBotCommand) value).text;
      case TdApi.RichTextUrl.CONSTRUCTOR: return ((TdApi.RichTextUrl) value).text;
      case TdApi.RichTextEmailAddress.CONSTRUCTOR: return ((TdApi.RichTextEmailAddress) value).text;
      case TdApi.RichTextPhoneNumber.CONSTRUCTOR: return ((TdApi.RichTextPhoneNumber) value).text;
      case TdApi.RichTextReference.CONSTRUCTOR: return ((TdApi.RichTextReference) value).text;
      case TdApi.RichTextReferenceLink.CONSTRUCTOR: return ((TdApi.RichTextReferenceLink) value).text;
      case TdApi.RichTextAnchorLink.CONSTRUCTOR: return ((TdApi.RichTextAnchorLink) value).text;
      case TdApi.RichTextTonAddress.CONSTRUCTOR: return ((TdApi.RichTextTonAddress) value).text;
      case TdApi.RichTextDiff.CONSTRUCTOR: return ((TdApi.RichTextDiff) value).text;
      default: return null;
    }
  }

  public static String plain (TdApi.RichText text) {
    return new ArticlePlainText().append(text).toString();
  }

  /** The beginning of the text. Spoilers stay marked, so that they are hidden in previews too. */
  public static TdApi.FormattedText preview (TdApi.RichMessage article, int limit) {
    ArticlePlainText out = new ArticlePlainText();
    ArticleBlocks.appendText(out, article.blocks, limit);
    return out.build(limit);
  }
}

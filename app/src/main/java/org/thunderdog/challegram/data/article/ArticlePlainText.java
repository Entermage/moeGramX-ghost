/* SPDX-License-Identifier: GPL-3.0-or-later */
package org.thunderdog.challegram.data.article;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;

import java.util.ArrayList;
import java.util.List;

/** Text of a rich message without formatting, which remembers where the spoilers are. */
final class ArticlePlainText {
  private final StringBuilder text = new StringBuilder();
  private final List<TdApi.TextEntity> spoilers = new ArrayList<>();

  public int length () {
    return text.length();
  }

  public ArticlePlainText append (String value) {
    text.append(value);
    return this;
  }

  public ArticlePlainText append (ArticlePlainText other) {
    for (TdApi.TextEntity spoiler : other.spoilers) {
      spoilers.add(new TdApi.TextEntity(text.length() + spoiler.offset, spoiler.length, spoiler.type));
    }
    text.append(other.text);
    return this;
  }

  public ArticlePlainText append (@Nullable TdApi.RichText value) {
    if (value == null) return this;
    switch (value.getConstructor()) {
      case TdApi.RichTextPlain.CONSTRUCTOR:
        text.append(((TdApi.RichTextPlain) value).text);
        break;
      case TdApi.RichTextCustomEmoji.CONSTRUCTOR:
        text.append(((TdApi.RichTextCustomEmoji) value).alternativeText);
        break;
      case TdApi.RichTextMathematicalExpression.CONSTRUCTOR:
        text.append(((TdApi.RichTextMathematicalExpression) value).expression);
        break;
      case TdApi.RichTexts.CONSTRUCTOR:
        for (TdApi.RichText item : ((TdApi.RichTexts) value).texts) append(item);
        break;
      case TdApi.RichTextSpoiler.CONSTRUCTOR: {
        final int start = text.length(), count = spoilers.size();
        append(((TdApi.RichTextSpoiler) value).text);
        spoilers.subList(count, spoilers.size()).clear(); // Covered by this one
        if (text.length() > start) {
          spoilers.add(new TdApi.TextEntity(start, text.length() - start, new TdApi.TextEntityTypeSpoiler()));
        }
        break;
      }
      default:
        append(ArticleRichText.child(value));
        break;
    }
    return this;
  }

  /** Adds the text on a new line, unless it is empty. */
  public void appendLine (ArticlePlainText line) {
    if (line.length() == 0) return;
    if (text.length() > 0 && text.charAt(text.length() - 1) != '\n') text.append('\n');
    append(line);
  }

  public TdApi.FormattedText build (int limit) {
    int end = text.length();
    if (end > limit) {
      end = limit > 0 && Character.isHighSurrogate(text.charAt(limit - 1)) ? limit - 1 : limit;
    }
    List<TdApi.TextEntity> entities = new ArrayList<>(spoilers.size());
    for (TdApi.TextEntity spoiler : spoilers) {
      if (spoiler.offset < end) {
        entities.add(new TdApi.TextEntity(spoiler.offset, Math.min(spoiler.length, end - spoiler.offset), spoiler.type));
      }
    }
    return new TdApi.FormattedText(text.substring(0, end), entities.toArray(new TdApi.TextEntity[0]));
  }

  @Override
  @NonNull
  public String toString () {
    return text.toString();
  }
}

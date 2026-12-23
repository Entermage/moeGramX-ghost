package moe.kirao.mgx;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.telegram.Tdlib;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Pattern;
import java.util.regex.PatternSyntaxException;

import tgx.td.ChatId;
import tgx.td.Td;

/**
 * Regex message filtering inspired by AyuGram4A's AyuFilter behavior.
 * This implementation is native to moegramX/TDLib and shares no Telegram UI code.
 */
public final class MoexMessageFilter {
  private static volatile List<Pattern> compiledPatterns;

  private MoexMessageFilter () { }

  private static final java.util.concurrent.atomic.AtomicLong configRevision = new java.util.concurrent.atomic.AtomicLong();

  /** After the change itself: see {@link #revision}. */
  public static void onConfigChanged () {
    compiledPatterns = null;
    configRevision.incrementAndGet();
  }

  /**
   * Another number whenever other messages may be hidden than before. Asked for before messages are filtered: they are
   * known to have gone through the present filter if it is still the same later.
   */
  public static long revision (Tdlib tdlib) {
    return configRevision.get() + MoexShadowUnreadManager.hiddenUsersRevision(tdlib);
  }

  public static boolean matchesRegex (TdApi.Message message) {
    if (!MoexConfig.filterEnabled || message == null) return false;
    TdApi.FormattedText text = Td.textOrCaption(message.content);
    if (text == null || text.text == null || text.text.isEmpty()) return false;
    for (Pattern pattern : patterns()) {
      if (pattern.matcher(text.text).find()) return true;
    }
    return false;
  }

  public static boolean mayHideRegexInChat (boolean isChannel) {
    return MoexConfig.filterEnabled && (MoexConfig.filterInChats || isChannel) &&
      !patterns().isEmpty();
  }

  public static boolean isShadowBanned (Tdlib tdlib, TdApi.Message message) {
    if (tdlib == null || message == null) return false;
    long userId = Td.getSenderUserId(message);
    return isShadowBannedUser(tdlib, userId);
  }

  public static boolean isShadowBannedUser (Tdlib tdlib, long userId) {
    if (tdlib == null || userId == 0) return false;
    return MoexConfig.instance().isShadowBanned(tdlib.id(), userId) ||
      MoexShadowUnreadManager.isMainBlocked(tdlib, userId);
  }

  public static boolean hidesNotificationsFrom (Tdlib tdlib, long userId) {
    return isShadowBannedUser(tdlib, userId) ||
      tdlib != null && userId != 0 && MoexShadowUnreadManager.isInSavedMainList(tdlib, userId);
  }

  public static boolean matches (Tdlib tdlib, TdApi.Message message) {
    return isShadowBanned(tdlib, message) || matchesRegex(message);
  }

  public static boolean shouldHideInChat (Tdlib tdlib, TdApi.Message message, boolean isChannel) {
    return isShadowBanned(tdlib, message) || ((MoexConfig.filterInChats || isChannel) && matchesRegex(message));
  }

  /**
   * An unread mention in a message that isn't shown: nothing would ever mark it as read, and the @ badge would stay.
   * Not in a voice or video message, nor in a live location: its sender would see it as played or watched.
   */
  public static boolean isHiddenUnreadMention (Tdlib tdlib, TdApi.Message message, boolean isChannel) {
    return message.containsUnreadMention && !(message.content instanceof TdApi.MessageVoiceNote) &&
      !(message.content instanceof TdApi.MessageVideoNote) && !(message.content instanceof TdApi.MessageLiveLocation) &&
      shouldHideInChat(tdlib, message, isChannel);
  }

  private static List<Pattern> patterns () {
    List<Pattern> result = compiledPatterns;
    if (result != null) return result;
    synchronized (MoexMessageFilter.class) {
      result = compiledPatterns;
      if (result != null) return result;
      int flags = Pattern.MULTILINE;
      if (MoexConfig.filterCaseInsensitive) {
        flags |= Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE;
      }
      ArrayList<Pattern> built = new ArrayList<>();
      String raw = MoexConfig.instance().getString(MoexConfig.KEY_FILTER_PATTERNS, "");
      for (String line : raw.split("\\R")) {
        String expression = line.trim();
        if (expression.isEmpty()) continue;
        try {
          built.add(Pattern.compile(expression, flags));
        } catch (PatternSyntaxException ignored) { }
      }
      compiledPatterns = result = Collections.unmodifiableList(built);
      return result;
    }
  }
}

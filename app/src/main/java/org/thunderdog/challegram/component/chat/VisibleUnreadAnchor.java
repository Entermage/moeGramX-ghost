package org.thunderdog.challegram.component.chat;

/** Bounded forward search in raw history; a read cursor need not itself be visible. */
public final class VisibleUnreadAnchor {
  public static final int PAGE_LIMIT = 100;
  public static final int MAX_PAGES = 5;
  /** With nothing to show instead, e.g. thousands of hidden unread messages after hidden read ones. */
  public static final int MAX_PAGES_EMPTY = 50;

  public enum Result { FOUND, CONTINUE, STOP }

  private final long boundary;
  private long cursor, targetMessageId;
  private int pages, failures, maxPages = MAX_PAGES;
  private boolean contextFound, askedAgain, errorShown;
  private Result terminal;

  public VisibleUnreadAnchor (long readBoundary) {
    boundary = cursor = readBoundary;
  }

  /** Without a message to show, on the screen or among those found so far, the search may go on for longer. */
  public void setNothingShown (boolean emptyList, boolean visibleFound) {
    contextFound |= visibleFound;
    maxPages = emptyList && !contextFound ? MAX_PAGES_EMPTY : MAX_PAGES;
  }

  /** Only hidden messages were found so far: what they were doesn't matter, only where the search goes on. */
  public boolean isOnlyHidden () {
    return !contextFound && targetMessageId == 0;
  }

  /** A page failed. Returns how often in a row, until another one comes. */
  public int onPageFailed () {
    return ++failures;
  }

  /** Whether an error is to be shown now: the first one, until another page comes. */
  public boolean showsError () {
    boolean isFirst = !errorShown;
    errorShown = true;
    return isFirst;
  }

  public Result acceptPage (long[] ids, boolean[] visibleIncoming, long knownLastMessageId) {
    if (ids.length != visibleIncoming.length) throw new IllegalArgumentException("Mismatched page flags");
    if (terminal != null) return terminal;
    pages++;
    failures = 0;
    errorShown = false;
    long nextCursor = cursor;
    for (int i = 0; i < ids.length; i++) {
      long id = ids[i];
      nextCursor = Math.max(nextCursor, id);
      if (id > boundary && visibleIncoming[i] && (targetMessageId == 0 || id < targetMessageId)) {
        targetMessageId = id;
      }
    }
    if (targetMessageId != 0) return terminal = Result.FOUND;
    boolean advanced = nextCursor > cursor;
    cursor = nextCursor;
    if (pages >= maxPages || knownLastMessageId != 0 && cursor >= knownLastMessageId) {
      return terminal = Result.STOP;
    }
    // TDLib can return only a cached anchor, or nothing. Retry once with a forward
    // window, but never loop on the same cursor. A short page alone is not EOF.
    // With nothing to show a later page is asked for again too: what follows it may be visible.
    if (advanced) {
      askedAgain = false; // each place may be asked for twice: the page limit still ends the search
    }
    if (ids.length == 0 || !advanced) {
      boolean mayAskAgain = !askedAgain && knownLastMessageId > cursor && (maxPages == MAX_PAGES_EMPTY || ids.length > 0 && pages == 1);
      if (!mayAskAgain) return terminal = Result.STOP;
      askedAgain = true;
    }
    return Result.CONTINUE;
  }

  public long boundary () { return boundary; }
  public long cursor () { return cursor; }
  public long targetMessageId () { return targetMessageId; }
  public int pages () { return pages; }
  public long delayMillis () { return Math.min(pages > MAX_PAGES ? 1500L : 1000L, 200L * pages); }
}

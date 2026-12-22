import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

// The production service class and push-start method are inserted unchanged.
// Android lifecycle, time and WorkManager are controlled doubles.
// Since the 1838 merge BaseForegroundService/PushProcessor are upstream's: the fork's per-service callback
// keys and direct stop path were dropped. The 60 s deadline was brought back for one-off tasks only.
public final class ForegroundServiceHarness {
  @interface NonNull { }
  @interface Nullable { }
  @interface DrawableRes { }
  @interface RequiresApi { int value(); }
  interface RunnableBool { void runWithBool(boolean value); }
  interface IBinder { }
  static class MainActivity { }
  static class Build {
    static class VERSION { static int SDK_INT = 35; }
    static class VERSION_CODES { static final int S = 31, UPSIDE_DOWN_CAKE = 34, VANILLA_ICE_CREAM = 35; }
  }
  static class android {
    static class app {
      static class ForegroundServiceStartNotAllowedException extends RuntimeException { }
    }
  }
  static class R {
    static class drawable { static final int baseline_sync_white_24 = 1; }
    static class string { static final int RetrievingMessages = 1, RetrieveMessagesError = 2, RetrievingText = 3; }
  }
  static class StringUtils { static boolean isEmpty(CharSequence value) { return value == null || value.length() == 0; } }
  static class Log { static String toString(Throwable t) { return t.toString(); } }
  static class Intents { static int mutabilityFlags(boolean value) { return 0; } static String getIntentClassName(Intent i) { return i.clazz.getSimpleName(); } }
  static class TDLib { static class Tag {
    static void notifications(String text, Object... args) { }
    static void notifications(long pushId, int accountId, String text, Object... args) { }
  } }
  static class TdlibAccount { static final int NO_ID = -1; String getLongName() { return "test"; } }
  static class TdlibManager { boolean isMultiUser() { return false; } TdlibAccount account(int id) { return new TdlibAccount(); } }
  static class TdlibNotificationManager { static final int ID_FOREGROUND_PENDING_TASK = 123, ID_FOREGROUND_FETCH_TASK = 124; }
  static class Lang { static String getString(int id, Object... values) { return "Checking for new messages"; } }
  static class U {
    static String getOtherNotificationChannel() { return "other"; }
    static void startForeground(Service service, int id, Object notification) { service.foreground = true; }
  }
  static class UI { static Context context; static Context getAppContext() { return context; } }
  static class AppContext { static Context get() { return UI.context; } }
  static class Looper { static Looper getMainLooper() { return new Looper(); } }
  static long now;
  static class Event { long at; Runnable action; Event(long at, Runnable action) { this.at = at; this.action = action; } }
  static final List<Event> events = new ArrayList<>();
  static class Handler {
    Handler(Looper looper) { }
    boolean post(Runnable action) { return postDelayed(action, 0); }
    boolean postDelayed(Runnable action, long delay) { events.add(new Event(now + delay, action)); return true; }
    void removeCallbacks(Runnable action) { events.removeIf(event -> event.action == action); }
  }
  static void flush() {
    while (true) {
      Event next = events.stream().filter(e -> e.at <= now).min(Comparator.comparingLong(e -> e.at)).orElse(null);
      if (next == null) return;
      events.remove(next);
      next.action.run();
    }
  }
  static void advance(long duration) { now += duration; flush(); }
  static class Intent {
    Class<?> clazz;
    String action;
    final Map<String, Object> extras = new HashMap<>();
    Intent() { }
    Intent(Context context, Class<?> clazz) { this.clazz = clazz; }
    Intent setAction(String action) { this.action = action; return this; }
    String getAction() { return action; }
    Intent putExtra(String key, Object value) { extras.put(key, value); return this; }
    String getStringExtra(String key) { return (String) extras.get(key); }
    CharSequence getCharSequenceExtra(String key) { return (CharSequence) extras.get(key); }
    long getLongExtra(String key, long fallback) { return ((Number) extras.getOrDefault(key, fallback)).longValue(); }
    int getIntExtra(String key, int fallback) { return ((Number) extras.getOrDefault(key, fallback)).intValue(); }
    boolean getBooleanExtra(String key, boolean fallback) { return (Boolean) extras.getOrDefault(key, fallback); }
  }
  static class Context {
    boolean reject;
    final Map<Class<?>, BaseForegroundService> services = new HashMap<>();
    final Map<Class<?>, Integer> lastIds = new HashMap<>();
    void dispatch(Intent intent) {
      if (reject) throw new android.app.ForegroundServiceStartNotAllowedException();
      int id = lastIds.merge(intent.clazz, 1, Integer::sum);
      new Handler(null).post(() -> {
        BaseForegroundService service = services.get(intent.clazz);
        if (service == null) {
          try { service = (BaseForegroundService) intent.clazz.getDeclaredConstructor().newInstance(); }
          catch (ReflectiveOperationException e) { throw new AssertionError(e); }
          service.context = this;
          services.put(intent.clazz, service);
          service.onCreate();
        }
        service.onStartCommand(intent, 0, id);
      });
    }
  }
  static class ContextCompat { static void startForegroundService(Context context, Intent intent) { context.dispatch(intent); } }
  static class Service extends Context {
    static final int START_STICKY = 1, START_NOT_STICKY = 2;
    Context context;
    boolean foreground;
    void onCreate() { }
    void onDestroy() { }
    int onStartCommand(Intent intent, int flags, int id) { return 0; }
    void onTimeout(int id) { }
    void onTimeout(int id, int type) { }
    IBinder onBind(Intent intent) { return null; }
    void stopForeground(boolean remove) { foreground = false; }
    void stopSelf() { stopSelf(context.lastIds.get(getClass())); }
    void stopSelf(int id) { stopSelfResult(id); }
    boolean stopSelfResult(int id) {
      if (context.lastIds.get(getClass()) != id) return false;
      new Handler(null).post(() -> {
        context.services.remove(getClass(), this);
        onDestroy();
      });
      return true;
    }
  }
  static class TdlibNotificationUtils { static Object newActivityIntent(int id, Intent intent, int flags) { return PendingIntent.getActivity(null, id, intent, flags); } }
  static class PendingIntent { static Object getActivity(Context context, int id, Intent intent, int flags) { return null; } }
  static class NotificationCompat { static class Builder {
    Builder(Context context, String channel) { }
    Builder setSmallIcon(int icon) { return this; }
    Builder setContentTitle(CharSequence title) { return this; }
    Builder setContentText(CharSequence text) { return this; }
    Builder setContentIntent(Object intent) { return this; }
    Object build() { return new Object(); }
  } }

  /* BASE_SERVICE */

  static class FetchNotificationService extends BaseForegroundService {
    @Override protected int getForegroundNotificationId() { return TdlibNotificationManager.ID_FOREGROUND_FETCH_TASK; }
    @Override protected long getTaskTimeoutMillis() { return /* FETCH_TIMEOUT */; }
    @Override protected void onTaskTimeout(long pushId, int accountId) { /* FETCH_ON_TIMEOUT */ }
    static boolean startForegroundTask(Context context, CharSequence title, CharSequence text, String channel,
      int icon, long pushId, int accountId, RunnableBool after) {
      return startTask(FetchNotificationService.class, context, title, text, channel, icon, pushId, accountId, after);
    }
    static boolean stopForegroundTask(Context context, long pushId, int accountId) {
      return stopTask(FetchNotificationService.class, context, pushId, accountId);
    }
  }
  static class ContactsService extends BaseForegroundService { }
  static class PushProcessor {
    /* PUSH_START */
  }
  static class SystemClock { static long uptimeMillis() { return now; } }
  enum ExistingWorkPolicy { REPLACE }
  enum NetworkType { CONNECTED }
  enum BackoffPolicy { LINEAR }
  static class Constraints { static class Builder {
    Builder setRequiredNetworkType(NetworkType type) { return this; }
    Constraints build() { return new Constraints(); }
  } }
  static class Data {
    Map<String, Object> values = new HashMap<>();
    static class Builder {
      Data data = new Data();
      Builder putLong(String key, long value) { data.values.put(key, value); return this; }
      Builder putInt(String key, int value) { data.values.put(key, value); return this; }
      Data build() { return data; }
    }
  }
  static class OneTimeWorkRequest {
    static final int MIN_BACKOFF_MILLIS = 10_000;
    Data data;
    Set<String> tags = new HashSet<>();
    static class Builder {
      OneTimeWorkRequest request = new OneTimeWorkRequest();
      Builder(Class<?> clazz) { }
      void setConstraints(Constraints constraints) { }
      void setInputData(Data data) { request.data = data; }
      void addTag(String tag) { request.tags.add(tag); }
      void setBackoffCriteria(BackoffPolicy policy, long delay, TimeUnit unit) { }
      OneTimeWorkRequest build() { return request; }
    }
  }
  static class WorkInfo {
    enum State { RUNNING, ENQUEUED, SUCCEEDED }
    State getState() { return State.ENQUEUED; }
  }
  static class LiveData<T> { T value; LiveData(T value) { this.value = value; } T getValue() { return value; } }
  static class WorkManager {
    static final WorkManager instance = new WorkManager();
    final Map<String, OneTimeWorkRequest> jobs = new HashMap<>();
    static WorkManager getInstance(Context context) { return instance; }
    void cancelAllWorkByTag(String tag) { jobs.values().removeIf(job -> job.tags.contains(tag)); }
    void cancelUniqueWork(String name) { jobs.remove(name); }
    void enqueueUniqueWork(String name, ExistingWorkPolicy policy, OneTimeWorkRequest job) { jobs.put(name, job); }
    LiveData<List<WorkInfo>> getWorkInfosForUniqueWorkLiveData(String name) {
      return new LiveData<>(jobs.containsKey(name) ? List.of(new WorkInfo()) : List.of());
    }
  }
  static class SyncTask {
    /* SYNC_METHODS */
  }

  static void check(boolean value, String message) { if (!value) throw new AssertionError(message); }
  static void start(Context c, long push, int account) {
    check(BaseForegroundService.startTask(FetchNotificationService.class, c, "Checking for new messages", null,
      "other", 1, push, account, null), "start rejected");
    flush();
  }
  static void stop(Context c, long push, int account) {
    check(BaseForegroundService.stopTask(FetchNotificationService.class, c, push, account), "stop rejected");
    flush();
  }
  static void startPersistent(Context c, long push, int account) {
    Intent intent = BaseForegroundService.newStartIntent(FetchNotificationService.class, c, "Keep alive", null,
      "other", 1, push, account, true, null, null);
    check(BaseForegroundService.startForegroundService(c, intent, push, account), "persistent start rejected");
    flush();
  }
  static BaseForegroundService service(Context c) { return c.services.get(FetchNotificationService.class); }
  static int taskCount(Context c) { return service(c) == null ? 0 : service(c).tasks.size(); }
  public static void main(String[] args) {
    Context c = new Context();
    UI.context = c;
    switch (args[0]) {
      case "late-start": {
        // processPush stops every start that was not refused at once (foregroundNotificationMayBeShown)
        int status = PushProcessor.showForegroundNotification(c, new TdlibManager(), false, 11, 0, true,
          new CountDownLatch(0));
        check(status != PushProcessor.ShowStatus.OK, "unconfirmed start returned success");
        if (status != PushProcessor.ShowStatus.NOT_SHOWN) stop(c, 11, 0);
        flush();
        check(taskCount(c) == 0, "late service start left an orphan notification");
        break;
      }
      case "interrupted": {
        Thread.currentThread().interrupt();
        int status = PushProcessor.showForegroundNotification(c, new TdlibManager(), false, 11, 0, true,
          new CountDownLatch(1));
        Thread.interrupted();
        check(status != PushProcessor.ShowStatus.OK, "interrupted wait returned success");
        if (status != PushProcessor.ShowStatus.NOT_SHOWN) stop(c, 11, 0);
        flush();
        check(taskCount(c) == 0, "interrupted service start left an orphan notification");
        break;
      }
      case "identity":
        start(c, 11, 0); start(c, 12, 1); stop(c, 11, 0);
        check(taskCount(c) == 1 && service(c).tasks.get(0).accountId == 1, "completion removed another account's task");
        stop(c, 11, 0);
        check(taskCount(c) == 1, "duplicate completion removed the remaining task");
        stop(c, 12, 1);
        check(taskCount(c) == 0 && service(c) == null, "last completion left notification visible");
        break;
      case "duplicate-start":
        start(c, 11, 0); start(c, 11, 0); stop(c, 11, 0);
        check(taskCount(c) == 0, "duplicate start required another stop");
        break;
      case "same-push-other-account":
        start(c, 11, 0); start(c, 11, 1); stop(c, 11, 0);
        check(taskCount(c) == 1 && service(c).tasks.get(0).accountId == 1, "account identity ignored");
        break;
      case "system-timeout": {
        // Android 15 dataSync limit: upstream's onTimeout(startId, fgsType) ends every task and the service
        start(c, 11, 0); start(c, 12, 1);
        service(c).onTimeout(c.lastIds.get(FetchNotificationService.class), 0);
        flush();
        check(service(c) == null, "system timeout left the foreground service running");
        start(c, 13, 0);
        check(taskCount(c) == 1, "a new push after the timeout could not start a task");
        break;
      }
      case "rejected-start-callback": {
        AtomicInteger calls = new AtomicInteger(); c.reject = true;
        check(!BaseForegroundService.startTask(FetchNotificationService.class, c, "test", null, "other", 1, 11, 0,
          success -> { check(!success, "rejected request reported success"); calls.incrementAndGet(); }), "rejected request accepted");
        c.reject = false;
        // The rejected callback must not stay registered, or the retry would only "wait for the pending start".
        check(BaseForegroundService.startTask(FetchNotificationService.class, c, "test", null, "other", 1, 11, 0,
          success -> { check(success, "retry failed"); calls.addAndGet(10); }), "retry not accepted");
        flush();
        check(calls.get() == 10 && taskCount(c) == 1, "rejected start leaked callback");
        break;
      }
      case "deadline":
        start(c, 11, 0); advance(59_999);
        check(taskCount(c) == 1, "task ended early");
        advance(1); flush();
        check(taskCount(c) == 0 && service(c) == null, "deadline did not end the task and the service");
        check(WorkManager.instance.jobs.containsKey("sync:0"), "deadline did not schedule the account retry");
        start(c, 12, 0); stop(c, 11, 0);
        check(taskCount(c) == 1, "stale completion removed a newer task");
        break;
      case "staggered-deadlines":
        start(c, 11, 0); advance(30_000); start(c, 12, 1); advance(30_000); flush();
        check(taskCount(c) == 1 && service(c).tasks.get(0).accountId == 1, "deadline removed a newer task");
        advance(30_000); flush(); check(taskCount(c) == 0, "second deadline did not stop task");
        break;
      case "cancel-deadline":
        start(c, 11, 0); stop(c, 11, 0);
        check(events.isEmpty(), "completed task left its deadline queued");
        advance(60_000); flush();
        check(WorkManager.instance.jobs.isEmpty(), "completed task still scheduled timeout retry");
        break;
      case "persistent-no-deadline":
        startPersistent(c, -1, TdlibAccount.NO_ID); start(c, 11, 0);
        advance(60_000); flush();
        check(taskCount(c) == 1 && service(c).tasks.get(0).persistent, "deadline did not end only the one-off task");
        advance(10 * 60_000); flush();
        check(taskCount(c) == 1, "deadline ended the persistent keep-alive task");
        check(!WorkManager.instance.jobs.containsKey("sync:all"), "persistent task scheduled a retry");
        break;
      case "sync-names":
        SyncTask.schedule(11, 0); SyncTask.schedule(12, 1);
        check(WorkManager.instance.jobs.keySet().equals(Set.of("sync:0", "sync:1")), "account retries replaced each other");
        SyncTask.cancel(0);
        check(WorkManager.instance.jobs.keySet().equals(Set.of("sync:1")), "account cancellation used a different name");
        SyncTask.schedule(13, -1);
        check(WorkManager.instance.jobs.keySet().equals(Set.of("sync:all")), "all-account job did not replace specific work");
        SyncTask.cancel(-1); check(WorkManager.instance.jobs.isEmpty(), "all-account cancellation left retries");
        break;
      default: throw new AssertionError(args[0]);
    }
  }
}

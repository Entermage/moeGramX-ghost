package moe.kirao.mgx.maps;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.thunderdog.challegram.BuildConfig;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.U;
import org.thunderdog.challegram.core.Lang;
import org.thunderdog.challegram.navigation.ViewController;
import org.thunderdog.challegram.theme.Theme;
import org.thunderdog.challegram.tool.Intents;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.unsorted.AppContext;
import org.thunderdog.challegram.unsorted.Settings;

import me.vkryl.core.collection.IntList;
import moe.kirao.mgx.MoexConfig;

/** The map used inside the app and the application that opens locations outside of it. */
public final class MapApps {
  private MapApps () { }

  // In-app map

  public static boolean canUseGoogleMaps (Context context) {
    return U.isGooglePlayServicesAvailable(context);
  }

  public static boolean useOpenStreetMap (Context context) {
    return MoexConfig.mapEngine == MoexConfig.MAP_ENGINE_OSM || !canUseGoogleMaps(context);
  }

  /** OpenStreetMap and the picker have only a light and a dark style, so satellite and terrain follow the theme. */
  public static boolean isDark (int mapType) {
    return mapType == Settings.MAP_TYPE_DARK || (mapType != Settings.MAP_TYPE_DEFAULT && Theme.isDark());
  }

  /** Map services ask applications to identify themselves. Nothing about the user is included. */
  static String userAgent () {
    return "moeGramX/" + BuildConfig.VERSION_NAME + " (" + BuildConfig.APPLICATION_ID + ")";
  }

  // Applications

  private static @Nullable String packageOf (int app) {
    switch (app) {
      case MoexConfig.MAP_APP_AMAP:
        return "com.autonavi.minimap";
      case MoexConfig.MAP_APP_BAIDU:
        return "com.baidu.BaiduMap";
      case MoexConfig.MAP_APP_YAHOO:
        return "jp.co.yahoo.android.apps.map";
    }
    return null;
  }

  private static boolean isInstalled (int app) {
    String packageName = packageOf(app);
    if (packageName == null) {
      return true; // Google Maps links work in a browser
    }
    try {
      return AppContext.get().getPackageManager().getApplicationInfo(packageName, 0).enabled;
    } catch (Throwable ignored) {
      return false;
    }
  }

  /** Google Maps, the installed applications with their own links, and the system chooser. */
  public static int[] availableApps () {
    IntList apps = new IntList(5);
    for (int app : new int[] {MoexConfig.MAP_APP_GOOGLE, MoexConfig.MAP_APP_AMAP, MoexConfig.MAP_APP_BAIDU, MoexConfig.MAP_APP_YAHOO, MoexConfig.MAP_APP_ASK}) {
      if (isInstalled(app)) {
        apps.append(app);
      }
    }
    return apps.get();
  }

  /** The chosen application, or Google Maps if it has been removed. */
  public static int currentApp () {
    return isInstalled(MoexConfig.mapApp) ? MoexConfig.mapApp : MoexConfig.MAP_APP_GOOGLE;
  }

  public static int idOf (int app) {
    switch (app) {
      case MoexConfig.MAP_APP_AMAP:
        return R.id.btn_mapAppAmap;
      case MoexConfig.MAP_APP_BAIDU:
        return R.id.btn_mapAppBaidu;
      case MoexConfig.MAP_APP_YAHOO:
        return R.id.btn_mapAppYahoo;
      case MoexConfig.MAP_APP_ASK:
        return R.id.btn_mapAppAsk;
      default:
        return R.id.btn_mapAppGoogle;
    }
  }

  public static int nameOf (int app) {
    switch (app) {
      case MoexConfig.MAP_APP_AMAP:
        return R.string.MapAppAmap;
      case MoexConfig.MAP_APP_BAIDU:
        return R.string.MapAppBaidu;
      case MoexConfig.MAP_APP_YAHOO:
        return R.string.MapAppYahoo;
      case MoexConfig.MAP_APP_ASK:
        return R.string.MapAppAsk;
      default:
        return R.string.MapPreviewProviderGoogle;
    }
  }

  public static int appOfId (int id) {
    for (int app = MoexConfig.MAP_APP_GOOGLE; app <= MoexConfig.MAP_APP_ASK; app++) {
      if (idOf(app) == id) {
        return app;
      }
    }
    return MoexConfig.MAP_APP_GOOGLE;
  }

  /**
   * Opens a place in one of the applications above.
   *
   * @return false if Google Maps has to be used: it was chosen, or the application did not open.
   */
  public static boolean open (int app, double latitude, double longitude, @Nullable String title, @Nullable String address, boolean needRoute) {
    if (app == MoexConfig.MAP_APP_GOOGLE) {
      return false;
    }
    String name = title != null && !title.isEmpty() ? title : address != null && !address.isEmpty() ? address : Lang.getString(R.string.DroppedPin);
    String link = MapLinks.build(app, latitude, longitude, name, needRoute);
    if (link == null) {
      return false;
    }
    try {
      Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(link));
      if (app == MoexConfig.MAP_APP_ASK) {
        intent = Intent.createChooser(intent, null);
      } else {
        intent.setPackage(packageOf(app));
      }
      UI.startActivity(intent);
      return true;
    } catch (Throwable t) {
      Log.w("Cannot open the chosen map application", t);
      return false;
    }
  }

  public static void openDirections (ViewController<?> context, double latitude, double longitude, @Nullable String title, @Nullable String address) {
    int app = currentApp();
    if (app == MoexConfig.MAP_APP_ASK) {
      // The system chooser can only open the place, without a route.
      showDirectionApps(context, latitude, longitude, title, address);
    } else {
      Intents.openDirections(app, latitude, longitude, title, address);
    }
  }

  public static void showDirectionApps (ViewController<?> context, double latitude, double longitude, @Nullable String title, @Nullable String address) {
    int[] apps = availableApps();
    int[] ids = new int[apps.length];
    String[] names = new String[apps.length];
    int[] icons = new int[apps.length];
    for (int i = 0; i < apps.length; i++) {
      boolean isChooser = apps[i] == MoexConfig.MAP_APP_ASK;
      ids[i] = idOf(apps[i]);
      names[i] = Lang.getString(isChooser ? R.string.MapAppOther : nameOf(apps[i]));
      icons[i] = isChooser ? R.drawable.baseline_open_in_browser_24 : R.drawable.baseline_map_24;
    }
    context.showOptions(Lang.getString(R.string.OpenInExternalApp), ids, names, null, icons, (itemView, id) -> {
      Intents.openDirections(appOfId(id), latitude, longitude, title, address);
      return true;
    });
  }

  public static @NonNull String currentAppName () {
    return Lang.getString(nameOf(currentApp()));
  }
}

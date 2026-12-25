package moe.kirao.mgx.maps;

import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.util.Locale;

import moe.kirao.mgx.MoexConfig;

/**
 * Links to places in map applications. Coordinates are always WGS-84, the ones Telegram sends:
 * AMap and Baidu Maps are asked to convert them to their own systems.
 */
final class MapLinks {
  private static final String SOURCE = "moeGramX";
  private static final String BAIDU_SOURCE = "andr.moegramx.app";

  private MapLinks () { }

  static String build (int app, double latitude, double longitude, String name, boolean needRoute) {
    // Not the locale of the user: some of them use a decimal comma or other digits.
    String lat = String.format(Locale.US, "%.6f", latitude);
    String lon = String.format(Locale.US, "%.6f", longitude);
    switch (app) {
      case MoexConfig.MAP_APP_AMAP:
        // https://lbs.amap.com/api/amap-mobile/guide/android/marker (…/route)
        return needRoute ?
          "amapuri://route/plan/?sourceApplication=" + SOURCE + "&dlat=" + lat + "&dlon=" + lon + "&dname=" + encode(name) + "&dev=1&t=0" :
          "androidamap://viewMap?sourceApplication=" + SOURCE + "&poiname=" + encode(name) + "&lat=" + lat + "&lon=" + lon + "&dev=1";
      case MoexConfig.MAP_APP_BAIDU:
        // https://lbsyun.baidu.com/faq/api?title=webapi/uri/andriod
        return needRoute ?
          "baidumap://map/direction?destination=" + encode("name:" + name.replace('|', ' ') + "|latlng:" + lat + "," + lon) + "&coord_type=wgs84&mode=driving&src=" + BAIDU_SOURCE :
          "baidumap://map/marker?location=" + lat + "," + lon + "&title=" + encode(name) + "&content=" + encode(name) + "&coord_type=wgs84&src=" + BAIDU_SOURCE;
      case MoexConfig.MAP_APP_YAHOO:
        // Has a button for directions. A route link without a starting point is not documented.
        return "https://map.yahoo.co.jp/place?lat=" + lat + "&lon=" + lon;
      case MoexConfig.MAP_APP_ASK:
        return "geo:" + lat + "," + lon + "?q=" + lat + "," + lon;
    }
    return null;
  }

  private static String encode (String value) {
    try {
      // Spaces as %20: a plus sign is kept literally by applications that read the link as a URI.
      return URLEncoder.encode(value, "UTF-8").replace("+", "%20");
    } catch (UnsupportedEncodingException e) {
      throw new IllegalStateException(e);
    }
  }
}

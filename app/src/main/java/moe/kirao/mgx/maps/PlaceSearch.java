package moe.kirao.mgx.maps;

import android.os.SystemClock;

import androidx.annotation.Nullable;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.tool.UI;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.UnsupportedEncodingException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/**
 * Places around a point, or with a name, from OpenStreetMap data. Telegram's own source (an inline bot) returns nothing.
 *
 * Uses the public Photon server of komoot, which has no key and asks for moderate use: requests are made only for a list
 * the user has opened, results are kept for an hour, and coordinates are rounded to about 10 meters.
 * https://photon.komoot.io, https://github.com/komoot/photon/blob/master/docs/api-v1.md
 */
public final class PlaceSearch {
  public static final class Place {
    public final String id, title, address;
    public final double latitude, longitude;
    private final String kind; // The main tag in OpenStreetMap, such as "amenity=cafe"

    private Place (String id, String kind, String title, String address, double latitude, double longitude) {
      this.id = id;
      this.kind = kind;
      this.title = title;
      this.address = address;
      this.latitude = latitude;
      this.longitude = longitude;
    }

    private boolean isBusiness () {
      return kind.startsWith("shop=") || kind.startsWith("amenity=");
    }
  }

  public interface Callback {
    /** Called on the UI thread, never after {@link Request#cancel()}. */
    void onPlacesLoaded (Request request, @Nullable List<Place> places); // null when it has failed
  }

  public static final class Request {
    private volatile boolean isCancelled;

    private Request () { }

    public void cancel () {
      // The connection is left alone: closing it here would be network access on the UI thread.
      isCancelled = true;
    }
  }

  private static final String SERVER = "https://photon.komoot.io/";
  private static final String NEARBY_CATEGORIES = "osm.amenity,osm.shop,osm.tourism,osm.leisure,osm.historic,osm.office," +
    "osm.railway.station,osm.aeroway.aerodrome,osm.aeroway.terminal,osm.man_made.tower,osm.natural.peak,osm.natural.beach";
  private static final String[] NEARBY_IGNORED = {"osm.amenity.vending_machine", "osm.amenity.telephone", "osm.amenity.post_box"};
  private static final String[] SEARCH_IGNORED = {"osm.highway", "osm.junction"};

  private static final int LIMIT = 50; // The server returns no more
  private static final int NEARBY_RADIUS_KM = 1;
  private static final double SEARCH_LATITUDES = .25; // About 28 km in each direction
  private static final double SAME_PLACE_METERS = 100, SAME_BUSINESS_METERS = 20;

  private static final int TIMEOUT_MS = 10000;
  private static final int MAX_RESPONSE_SIZE = 1024 * 1024;
  private static final int MAX_CACHED = 20;
  private static final long CACHE_TIME_MS = 60 * 60 * 1000;

  private static final class Cached {
    final List<Place> places;
    final long time;

    Cached (List<Place> places, long time) {
      this.places = places;
      this.time = time;
    }
  }

  private static final Map<String, Cached> cache = new LinkedHashMap<String, Cached>(MAX_CACHED, .75f, true) {
    @Override
    protected boolean removeEldestEntry (Map.Entry<String, Cached> eldest) {
      return size() > MAX_CACHED;
    }
  };

  private static final ThreadPoolExecutor executor = new ThreadPoolExecutor(3, 3, 30, TimeUnit.SECONDS, new LinkedBlockingQueue<>());

  static {
    executor.allowCoreThreadTimeOut(true);
  }

  private PlaceSearch () { }

  /** @param query null for places around the point */
  public static Request find (double latitude, double longitude, @Nullable String query, Callback callback) {
    Request request = new Request();
    executor.execute(() -> {
      if (request.isCancelled) {
        return;
      }
      List<Place> places;
      try {
        if (query == null) {
          places = byDistance(load(nearbyUrl(latitude, longitude), false), latitude, longitude);
        } else {
          places = load(searchUrl(latitude, longitude, query, true), true);
          if (areInterchangeable(places, query)) {
            places = byDistance(places, latitude, longitude);
          }
          if (places.isEmpty() && !request.isCancelled) {
            places = load(searchUrl(latitude, longitude, query, false), true);
          }
        }
      } catch (Throwable t) {
        // Not the address: it contains the location.
        Log.i("Unable to load places: %s", t.getClass().getSimpleName());
        places = null;
      }
      List<Place> result = places;
      UI.post(() -> {
        if (!request.isCancelled) {
          callback.onPlacesLoaded(request, result);
        }
      });
    });
    return request;
  }

  // Requests

  static String nearbyUrl (double latitude, double longitude) {
    StringBuilder b = new StringBuilder(SERVER).append("reverse?").append(point(latitude, longitude))
      .append("&radius=").append(NEARBY_RADIUS_KM)
      .append("&limit=").append(LIMIT)
      .append("&include=").append(NEARBY_CATEGORIES);
    for (String category : NEARBY_IGNORED) {
      b.append("&exclude=").append(category);
    }
    return b.toString();
  }

  static String searchUrl (double latitude, double longitude, String query, boolean onlyNear) {
    StringBuilder b = new StringBuilder(SERVER).append("api/?q=").append(encode(query))
      .append('&').append(point(latitude, longitude))
      .append("&zoom=14&limit=").append(LIMIT);
    for (String category : SEARCH_IGNORED) {
      b.append("&exclude=").append(category);
    }
    if (onlyNear) {
      double longitudes = Math.min(180, SEARCH_LATITUDES / Math.max(.001, Math.cos(Math.toRadians(latitude))));
      b.append("&bbox=").append(coordinate(Math.max(-180, longitude - longitudes)))
        .append(',').append(coordinate(Math.max(-90, latitude - SEARCH_LATITUDES)))
        .append(',').append(coordinate(Math.min(180, longitude + longitudes)))
        .append(',').append(coordinate(Math.min(90, latitude + SEARCH_LATITUDES)));
    } else if (isLatin(query)) {
      // The server puts places first whose main name is just the query. That name is the local one: without this,
      // "Tokyo Tower" finds restaurants in other countries before the tower.
      String language = Locale.getDefault().getLanguage();
      b.append("&lang=").append(language.equals("de") || language.equals("fr") ? language : "en"); // It has no others
    }
    return b.toString();
  }

  private static boolean isLatin (String text) {
    boolean hasLetters = false;
    for (int i = 0; i < text.length(); i++) {
      char c = text.charAt(i);
      if (c >= 0x2E80) {
        return false; // East Asian
      }
      hasLetters |= (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
    }
    return hasLetters;
  }

  private static String point (double latitude, double longitude) {
    return "lat=" + coordinate(latitude) + "&lon=" + coordinate(longitude);
  }

  private static String coordinate (double value) {
    return String.format(Locale.US, "%.4f", value);
  }

  private static String encode (String value) {
    try {
      return URLEncoder.encode(value, "UTF-8");
    } catch (UnsupportedEncodingException e) {
      throw new IllegalStateException(e);
    }
  }

  private static List<Place> load (String url, boolean withAddresses) throws IOException, JSONException {
    synchronized (cache) {
      Cached cached = cache.get(url);
      if (cached != null && SystemClock.elapsedRealtime() - cached.time < CACHE_TIME_MS) {
        return cached.places;
      }
    }
    List<Place> places = Collections.unmodifiableList(parse(download(url), withAddresses));
    synchronized (cache) {
      cache.put(url, new Cached(places, SystemClock.elapsedRealtime()));
    }
    return places;
  }

  private static String download (String url) throws IOException {
    HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
    try {
      connection.setConnectTimeout(TIMEOUT_MS);
      connection.setReadTimeout(TIMEOUT_MS);
      connection.setRequestProperty("User-Agent", MapApps.userAgent());
      int code = connection.getResponseCode();
      if (code != HttpURLConnection.HTTP_OK) {
        throw new IOException("HTTP " + code);
      }
      try (InputStream in = connection.getInputStream()) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int count;
        while ((count = in.read(buffer)) != -1) {
          out.write(buffer, 0, count);
          if (out.size() > MAX_RESPONSE_SIZE) {
            throw new IOException("Too large");
          }
        }
        return out.toString("UTF-8");
      }
    } finally {
      connection.disconnect();
    }
  }

  // Results

  /** @param withAddresses whether houses without a name are results too */
  static List<Place> parse (String json, boolean withAddresses) throws JSONException {
    JSONArray features = new JSONObject(json).getJSONArray("features");
    List<Place> places = new ArrayList<>(features.length());
    for (int i = 0; i < features.length(); i++) {
      JSONObject feature = features.optJSONObject(i);
      JSONObject properties = feature != null ? feature.optJSONObject("properties") : null;
      JSONObject geometry = feature != null ? feature.optJSONObject("geometry") : null;
      JSONArray point = geometry != null ? geometry.optJSONArray("coordinates") : null;
      if (properties == null || point == null) {
        continue;
      }
      String title = text(properties, "name"), address = address(properties);
      if (withAddresses && !isReadable(title) && !text(properties, "housenumber").isEmpty()) {
        String[] lines = addressLines(properties);
        if (lines[1].isEmpty() || !text(properties, "street").isEmpty()) {
          title = lines[0];
          address = lines[1];
        }
      }
      double longitude = point.optDouble(0, Double.NaN), latitude = point.optDouble(1, Double.NaN);
      if (!isReadable(title) || !(Math.abs(latitude) <= 90) || !(Math.abs(longitude) <= 180)) {
        continue;
      }
      String kind = text(properties, "osm_key") + "=" + text(properties, "osm_value");
      Place place = new Place(text(properties, "osm_type") + text(properties, "osm_id"), kind, title, address, latitude, longitude);
      if (!contains(places, place)) {
        places.add(place);
      }
    }
    return places;
  }

  private static String text (JSONObject object, String key) {
    return object.isNull(key) ? "" : object.optString(key, "").trim();
  }

  // Some objects are named with only a punctuation mark or an invisible character.
  private static boolean isReadable (String title) {
    for (int i = 0; i < title.length(); i += Character.charCount(title.codePointAt(i))) {
      if (Character.isLetterOrDigit(title.codePointAt(i))) {
        return true;
      }
    }
    return false;
  }

  // A station or a building is often drawn several times: as a point, as an area and for each line or entrance.
  // Shops of one chain can be next to each other.
  private static boolean contains (List<Place> places, Place place) {
    for (Place other : places) {
      double meters = other.isBusiness() && place.isBusiness() ? SAME_BUSINESS_METERS : SAME_PLACE_METERS;
      if (other.id.equals(place.id) || (other.title.equals(place.title) && distance(other, place.latitude, place.longitude) < meters)) {
        return true;
      }
    }
    return false;
  }

  /**
   * Whether the nearest result is the best one: these are the shops of a chain, or the query is a word like "pharmacy".
   * The server puts such a place first when it has just this name, no matter how far it is. But its order is right
   * for a certain place: with the nearest first, "Tokyo Tower" would find any other tower in Tokyo.
   */
  static boolean areInterchangeable (List<Place> places, String query) {
    String word = simplify(query);
    Map<String, Integer> titles = new HashMap<>(), kinds = new HashMap<>();
    int sameTitle = 0, sameKind = 0, withWord = 0;
    for (Place place : places) {
      sameTitle = Math.max(sameTitle, increment(titles, place.title));
      sameKind = Math.max(sameKind, increment(kinds, place.kind));
      if (simplify(place.title).contains(word)) {
        withWord++;
      }
    }
    int half = (places.size() + 1) / 2;
    return places.size() > 1 && ((sameTitle > 1 && sameTitle >= half) || (sameKind >= half && withWord >= half));
  }

  private static int increment (Map<String, Integer> counts, String key) {
    Integer count = counts.get(key);
    int newCount = count != null ? count + 1 : 1;
    counts.put(key, newCount);
    return newCount;
  }

  private static String simplify (String text) {
    return text.toLowerCase(Locale.ROOT).replaceAll("[\\s\u3000]", "");
  }

  static List<Place> byDistance (List<Place> places, double latitude, double longitude) {
    List<Place> sorted = new ArrayList<>(places);
    Collections.sort(sorted, (a, b) -> Double.compare(distance(a, latitude, longitude), distance(b, latitude, longitude)));
    return sorted;
  }

  private static double distance (Place place, double latitude, double longitude) {
    double longitudes = Math.abs(place.longitude - longitude);
    double x = Math.min(longitudes, 360 - longitudes) * Math.cos(Math.toRadians((place.latitude + latitude) / 2));
    return Math.hypot(x, place.latitude - latitude) * 111195;
  }

  // Address

  // Written as "5 Avenue Anatole France". Elsewhere the number follows the street.
  private static final List<String> NUMBER_FIRST = Arrays.asList(
    "AE", "AU", "BD", "CA", "DZ", "EG", "FR", "GB", "GH", "HK", "IE", "IN", "KE", "LB", "LK", "LU", "MA", "MC", "MT", "MY",
    "NG", "NZ", "PH", "PK", "SA", "SG", "TH", "TN", "US", "VN", "ZA"
  );

  static String address (JSONObject p) {
    String[] lines = addressLines(p);
    return lines[0].equals(lines[1]) ? lines[0] : join(", ", lines);
  }

  /** The street with the number, and the town. The second is empty if the first contains both. */
  private static String[] addressLines (JSONObject p) {
    String country = text(p, "countrycode").toUpperCase(Locale.US);
    String street = text(p, "street"), number = text(p, "housenumber"), locality = text(p, "locality");
    String city = text(p, "city"), district = text(p, "district"), state = text(p, "state"), county = text(p, "county");

    if (country.equals("CN")) {
      // Addresses there are not written like the ones of the mainland.
      String region = state + city;
      if (region.contains("香港") || region.contains("Hong Kong")) {
        country = "HK";
      } else if (region.contains("澳門") || region.contains("澳门") || region.contains("Macau") || region.contains("Macao")) {
        country = "MO";
      }
    }

    if (country.equals("JP")) {
      // The nearest street is not a part of the address. With a house number, "street" can be the number of the block.
      String area = (!number.isEmpty() && isNumber(street) ? street + "-" : "") + number;
      if (!area.isEmpty()) {
        // So can "locality" be the number of the district (1-chōme), without its name.
        area = join(isNumber(locality) ? "-" : isEastAsian(city) ? "" : " ", locality, area);
      } else {
        area = locality;
      }
      if (isEastAsian(city)) {
        return whole((city.startsWith(state) ? "" : state) + (county.endsWith("郡") ? county : "") + city +
          (district.endsWith("区") && !city.endsWith(district) ? district : "") + area);
      } else if (!area.isEmpty() && !city.isEmpty()) {
        return new String[] {join(", ", area, district), city};
      }
    }

    if (isEastAsian(city)) {
      switch (country) {
        case "CN":
        case "TW": {
          return whole((city.startsWith(state) ? "" : state) + city + (city.endsWith(district) ? "" : district) +
            (street.isEmpty() ? locality : street + number + (isNumber(number) ? (country.equals("CN") ? "号" : "號") : "")));
        }
        case "KR": {
          return whole(join(" ", city, street.isEmpty() ? locality : street, street.isEmpty() ? "" : number));
        }
      }
    }

    String line = street.isEmpty() ? locality : NUMBER_FIRST.contains(country) ? join(" ", number, street) : join(" ", street, number);
    String town = !city.isEmpty() ? city : !county.isEmpty() ? county : !state.isEmpty() ? state : text(p, "country");
    return new String[] {line, town};
  }

  private static String[] whole (String address) {
    return new String[] {address, ""};
  }

  private static boolean isEastAsian (String text) {
    return !text.isEmpty() && text.charAt(0) >= 0x2E80;
  }

  private static boolean isNumber (String text) {
    for (int i = 0; i < text.length(); i++) {
      if (!Character.isDigit(text.charAt(i))) {
        return false;
      }
    }
    return !text.isEmpty();
  }

  private static String join (String separator, String... parts) {
    StringBuilder b = new StringBuilder();
    for (String part : parts) {
      if (!part.isEmpty()) {
        b.append(b.length() > 0 ? separator : "").append(part);
      }
    }
    return b.toString();
  }
}

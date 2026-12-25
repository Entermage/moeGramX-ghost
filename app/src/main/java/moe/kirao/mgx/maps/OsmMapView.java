package moe.kirao.mgx.maps;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.ColorMatrixColorFilter;
import android.graphics.Paint;
import android.graphics.Point;
import android.graphics.drawable.GradientDrawable;
import android.location.Location;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.osmdroid.api.IMapController;
import org.osmdroid.config.Configuration;
import org.osmdroid.config.IConfigurationProvider;
import org.osmdroid.events.MapListener;
import org.osmdroid.events.ScrollEvent;
import org.osmdroid.events.ZoomEvent;
import org.osmdroid.tileprovider.MapTileProviderBase;
import org.osmdroid.tileprovider.tilesource.TileSourceFactory;
import org.osmdroid.util.BoundingBox;
import org.osmdroid.util.GeoPoint;
import org.osmdroid.views.CustomZoomButtonsController;
import org.osmdroid.views.MapView;
import org.osmdroid.views.Projection;
import org.osmdroid.views.overlay.Overlay;
import org.osmdroid.views.overlay.TilesOverlay;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.tool.Fonts;
import org.thunderdog.challegram.tool.Intents;
import org.thunderdog.challegram.tool.Paints;
import org.thunderdog.challegram.tool.Screen;

import java.io.File;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

import me.vkryl.android.widget.FrameLayoutFix;

/**
 * OpenStreetMap with the camera, marker and "my location" calls the app needs.
 *
 * Zoom levels are the ones Google Maps uses (256dp per tile), so both maps can share saved
 * positions and zoom constants.
 */
public final class OsmMapView extends FrameLayoutFix implements MapListener {
  public interface Listener {
    default void onMyLocationChange (@NonNull Location location) { }
    default void onCameraMoveStarted (boolean byUser) { }
    default void onCameraMove () { }
    default void onCameraIdle () { }
    default void onMapTouchDown () { }
    default void onMapTouchMove () { }
    default void onMapTouchUp () { }
    default void onMarkerClick (@NonNull Marker marker) { }
  }

  public static final class Marker {
    public final @Nullable Object tag;
    private double latitude, longitude;
    private @NonNull Bitmap bitmap;
    private final float anchorX, anchorY;
    private float alpha = 1f, zIndex;

    public Marker (@Nullable Object tag, double latitude, double longitude, @NonNull Bitmap bitmap, float anchorX, float anchorY) {
      this.tag = tag;
      this.latitude = latitude;
      this.longitude = longitude;
      this.bitmap = bitmap;
      this.anchorX = anchorX;
      this.anchorY = anchorY;
    }
  }

  public static final float MIN_ZOOM = 2f;
  // Same value the Google Maps SDK reports; closer zooms only enlarge the last tiles.
  public static final float MAX_ZOOM = 21f;

  // Tiles have 256px. One tile pixel per dp is blurry on phones, one per screen pixel is unreadable.
  private static final float TILE_SCALE = .75f;
  private static final double ZOOM_OFFSET = -Math.log(TILE_SCALE) / Math.log(2);
  // Tiles exist up to 19; anything below 20 still draws level 19.
  private static final double MAX_TILE_ZOOM = 19.95;

  private static final double MAX_LATITUDE = 85.0;
  private static final long ANIMATION_DURATION = 400l;
  private static final long IDLE_DELAY = 150l;

  private static final long CACHE_MAX_BYTES = 64l * 1024l * 1024l;
  private static final long CACHE_TRIM_BYTES = 48l * 1024l * 1024l;

  private static final String COPYRIGHT_URL = "https://www.openstreetmap.org/copyright";

  private static final int LAND_COLOR = 0xfff2efe9;
  private static final int LAND_COLOR_DARK = 0xff2a2825;

  // Inverted lightness with the original hues (invert, then rotate the hue by 180°), dimmed and less saturated.
  private static final ColorMatrixColorFilter DARK_FILTER = new ColorMatrixColorFilter(new float[] {
     .264f, -.948f, -.095f, 0f, 227f,
    -.282f, -.402f, -.095f, 0f, 227f,
    -.282f, -.948f,  .451f, 0f, 227f,
        0f,     0f,     0f, 1f,   0f
  });

  private static boolean isConfigured;

  private static void configure (Context context) {
    if (isConfigured) {
      return;
    }
    isConfigured = true;
    IConfigurationProvider config = Configuration.getInstance();
    config.setUserAgentValue(MapApps.userAgent());
    File directory = new File(context.getCacheDir(), "osm");
    config.setOsmdroidBasePath(directory);
    config.setOsmdroidTileCache(new File(directory, "tiles"));
    config.setTileFileSystemCacheMaxBytes(CACHE_MAX_BYTES);
    config.setTileFileSystemCacheTrimBytes(CACHE_TRIM_BYTES);
    config.setMapViewRecyclerFriendly(false);
    // The missing parts of a tile that is put together from smaller ones. The dark filter is applied to them too.
    MapTileProviderBase.setApproximationBackgroundColor(LAND_COLOR);
  }

  private final MapView map;
  private final TextView attributionView;
  private float attributionOffset;
  private final OsmLocationSource locationSource;
  private final List<Marker> markers = new ArrayList<>();

  private @Nullable Listener listener;
  private @Nullable Runnable pendingCamera, delayedMove;
  private @Nullable GeoPoint pendingCenter;
  private float pendingZoom;

  private boolean isMoving, isMovingByUser, isTouching;
  private boolean isGesture;
  private boolean isMyLocationEnabled, isResumed, isDestroyed;
  private @Nullable Location myLocation;

  public OsmMapView (Context context) {
    super(context);
    configure(context);

    map = new MapView(context, new OsmTileProvider(context)) {
      @Override
      public void requestLayout () {
        // Called in each frame of a move, for views that are placed on the map. This one has none.
        if (!isLayoutOccurred()) {
          super.requestLayout();
        }
      }
    };
    map.setTileSource(TileSourceFactory.MAPNIK);
    map.setTilesScaledToDpi(true);
    map.setTilesScaleFactor(TILE_SCALE);
    // The view can be detached and attached again while the page stays alive.
    map.setDestroyMode(false);
    map.getZoomController().setVisibility(CustomZoomButtonsController.Visibility.NEVER);
    map.setMultiTouchControls(true);
    map.setVerticalMapRepetitionEnabled(false);
    map.setScrollableAreaLimitLatitude(MAX_LATITUDE, -MAX_LATITUDE, 0);
    map.setMinZoomLevel(toTileZoom(MIN_ZOOM));
    map.setMaxZoomLevel(MAX_TILE_ZOOM);
    map.getOverlays().add(new MarkersOverlay());
    map.addMapListener(this);
    map.addOnFirstLayoutListener((v, left, top, right, bottom) -> {
      Runnable act = pendingCamera;
      pendingCamera = null;
      pendingCenter = null;
      if (act != null) {
        act.run();
      }
    });
    addView(map, FrameLayoutFix.newParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

    attributionView = new TextView(context);
    attributionView.setText(TileSourceFactory.MAPNIK.getCopyrightNotice());
    attributionView.setTypeface(Fonts.getRobotoRegular());
    attributionView.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 11f);
    attributionView.setPadding(Screen.dp(6f), Screen.dp(2f), Screen.dp(6f), Screen.dp(2f));
    attributionView.setOnClickListener(v -> Intents.openUriInBrowser(android.net.Uri.parse(COPYRIGHT_URL)));
    FrameLayoutFix.LayoutParams params = FrameLayoutFix.newParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.LEFT | Gravity.BOTTOM);
    params.leftMargin = params.bottomMargin = Screen.dp(6f);
    addView(attributionView, params);

    locationSource = new OsmLocationSource(context, this::setMyLocation);
    setDark(false);
  }

  public void setListener (@Nullable Listener listener) {
    this.listener = listener;
  }

  // Appearance

  public void setDark (boolean isDark) {
    TilesOverlay tiles = map.getOverlayManager().getTilesOverlay();
    tiles.setColorFilter(isDark ? DARK_FILTER : null);
    // The filter is applied to the placeholder too.
    tiles.setLoadingBackgroundColor(LAND_COLOR);
    tiles.setLoadingLineColor(LAND_COLOR);
    setBackgroundColor(isDark ? LAND_COLOR_DARK : LAND_COLOR);

    GradientDrawable background = new GradientDrawable();
    background.setColor(isDark ? 0xb3202020 : 0xccffffff);
    background.setCornerRadius(Screen.dp(4f));
    attributionView.setBackground(background);
    attributionView.setTextColor(isDark ? 0xffd0d0d0 : 0xff333333);
    map.invalidate();
  }

  /** Keeps the attribution above something that covers the bottom of the map; the map itself may move less. */
  public void setAttributionOffset (float offset) {
    attributionOffset = offset;
    attributionView.setTranslationY(offset - getTranslationY());
  }

  @Override
  public void setTranslationY (float translationY) {
    super.setTranslationY(translationY);
    setAttributionOffset(attributionOffset);
  }

  // Lifecycle

  public void resume () {
    if (!isResumed && !isDestroyed) {
      isResumed = true;
      map.onResume();
      checkLocationSource();
    }
  }

  public void pause () {
    if (isResumed) {
      isResumed = false;
      map.onPause();
      checkLocationSource();
    }
  }

  public void destroy () {
    if (!isDestroyed) {
      pause();
      isDestroyed = true;
      listener = null;
      pendingCamera = delayedMove = null;
      removeCallbacks(idleRunnable);
      map.getController().stopAnimation(false);
      map.onDetach();
    }
  }

  // My location

  public void setMyLocationEnabled (boolean isEnabled) {
    if (isMyLocationEnabled != isEnabled) {
      isMyLocationEnabled = isEnabled;
      checkLocationSource();
      map.invalidate();
    }
  }

  private void checkLocationSource () {
    if (isMyLocationEnabled && isResumed && !isDestroyed) {
      locationSource.start();
    } else {
      locationSource.stop();
    }
  }

  private void setMyLocation (@NonNull Location location) {
    if (isDestroyed) {
      return;
    }
    myLocation = location;
    map.invalidate();
    if (listener != null) {
      listener.onMyLocationChange(location);
    }
  }

  // Markers

  public void addMarker (@NonNull Marker marker) {
    if (!markers.contains(marker)) {
      markers.add(marker);
      sortMarkers();
    }
  }

  public void removeMarker (@NonNull Marker marker) {
    if (markers.remove(marker)) {
      map.invalidate();
    }
  }

  public void moveMarker (@NonNull Marker marker, double latitude, double longitude) {
    marker.latitude = latitude;
    marker.longitude = longitude;
    map.invalidate();
  }

  public void setMarkerBitmap (@NonNull Marker marker, @NonNull Bitmap bitmap) {
    marker.bitmap = bitmap;
    map.invalidate();
  }

  public void setMarkerAlpha (@NonNull Marker marker, float alpha) {
    marker.alpha = alpha;
    map.invalidate();
  }

  public void setMarkerZIndex (@NonNull Marker marker, float zIndex) {
    marker.zIndex = zIndex;
    sortMarkers();
  }

  private void sortMarkers () {
    // Stable: markers of one level stay in the order they were added.
    Collections.sort(markers, (a, b) -> Float.compare(a.zIndex, b.zIndex));
    map.invalidate();
  }

  // Camera

  private static double toTileZoom (float zoom) {
    return zoom + ZOOM_OFFSET;
  }

  public double latitude () {
    return pendingCenter != null ? pendingCenter.getLatitude() : map.getMapCenter().getLatitude();
  }

  public double longitude () {
    return pendingCenter != null ? pendingCenter.getLongitude() : map.getMapCenter().getLongitude();
  }

  public float zoom () {
    return pendingCenter != null ? pendingZoom : (float) (map.getZoomLevelDouble() - ZOOM_OFFSET);
  }

  private static GeoPoint toGeoPoint (double latitude, double longitude) {
    return new GeoPoint(Math.max(-MAX_LATITUDE, Math.min(MAX_LATITUDE, latitude)), longitude);
  }

  public void moveCamera (double latitude, double longitude, float zoom, boolean isAnimated) {
    GeoPoint center = toGeoPoint(latitude, longitude);
    if (!map.isLayoutOccurred()) {
      pendingCenter = center;
      pendingZoom = zoom;
      pendingCamera = () -> moveCamera(latitude, longitude, zoom, false);
      return;
    }
    if (delayMove(() -> moveCamera(latitude, longitude, zoom, isAnimated))) {
      return;
    }
    if (isAnimated && !isMoving && isAt(center, clampTileZoom(toTileZoom(zoom)))) {
      return; // The own location comes every second, also when it stays the same
    }
    beginAutomaticMove();
    IMapController controller = map.getController();
    if (isAnimated) {
      controller.animateTo(center, clampTileZoom(toTileZoom(zoom)), ANIMATION_DURATION);
    } else {
      controller.setZoom(toTileZoom(zoom));
      controller.setCenter(center);
    }
    scheduleIdle();
  }

  private boolean isAt (GeoPoint center, double tileZoom) {
    if (Math.abs(map.getZoomLevelDouble() - tileZoom) > .001) {
      return false;
    }
    Point point = map.getProjection().toPixels(center, null);
    return Math.abs(point.x - map.getWidth() / 2) <= 1 && Math.abs(point.y - map.getHeight() / 2) <= 1;
  }

  private static @Nullable Field pauseFling;

  static {
    try {
      pauseFling = MapView.class.getDeclaredField("pauseFling");
      pauseFling.setAccessible(true);
    } catch (Throwable t) {
      Log.w("osmdroid has changed", t);
    }
  }

  /** Every zoom, also one made by the app, blocks the next fling. That should only end the gesture that zoomed. */
  private void allowFling () {
    if (pauseFling != null) {
      try {
        pauseFling.setBoolean(map, false);
      } catch (Throwable t) {
        Log.w("Cannot allow a fling", t);
      }
    }
  }

  private static double clampTileZoom (double tileZoom) {
    return Math.max(toTileZoom(MIN_ZOOM), Math.min(MAX_TILE_ZOOM, tileZoom));
  }

  /** Shows the whole area; borders are {@code padding} pixels wide. */
  public void moveCamera (@NonNull MapBounds bounds, int padding, boolean isAnimated) {
    if (!map.isLayoutOccurred()) {
      pendingCenter = toGeoPoint(bounds.centerLatitude(), bounds.centerLongitude());
      pendingZoom = MIN_ZOOM;
      pendingCamera = () -> moveCamera(bounds, padding, false);
      return;
    }
    if (delayMove(() -> moveCamera(bounds, padding, isAnimated))) {
      return;
    }
    beginAutomaticMove();
    BoundingBox box = new BoundingBox(
      Math.min(MAX_LATITUDE, bounds.north()), bounds.east(),
      Math.max(-MAX_LATITUDE, bounds.south()), bounds.west()
    );
    int border = Math.max(0, Math.min(padding, Math.min(map.getWidth(), map.getHeight()) / 2 - Screen.dp(24f)));
    map.zoomToBoundingBox(box, isAnimated, border, map.getMaxZoomLevel(), ANIMATION_DURATION);
    scheduleIdle();
  }

  /**
   * A finger on the map goes first: the move waits until it is lifted, and is dropped if the map was moved with it.
   * Besides, osmdroid crashes when a move interrupts a double tap that is just starting.
   */
  private boolean delayMove (Runnable act) {
    if (isTouching) {
      delayedMove = act;
      return true;
    }
    return false;
  }

  private void runDelayedMove () {
    Runnable act = delayedMove;
    delayedMove = null;
    if (act != null && !(isMoving && isMovingByUser)) {
      act.run();
    }
  }

  private void beginAutomaticMove () {
    map.getController().stopAnimation(false);
    isGesture = false;
    if (isMoving && isMovingByUser) {
      finishMove();
    }
    startMove();
  }

  private void startMove () {
    if (!isMoving) {
      isMoving = true;
      isMovingByUser = isGesture;
      if (listener != null) {
        listener.onCameraMoveStarted(isMovingByUser);
      }
    }
  }

  private void finishMove () {
    removeCallbacks(idleRunnable);
    if (isMoving) {
      isMoving = false;
      if (listener != null) {
        // A zoom reaches its final position after its last event.
        listener.onCameraMove();
        listener.onCameraIdle();
      }
    }
  }

  private final Runnable idleRunnable = this::checkIdle;

  private void checkIdle () {
    if (isTouching || map.isAnimating()) {
      scheduleIdle();
    } else {
      finishMove();
    }
  }

  private void scheduleIdle () {
    removeCallbacks(idleRunnable);
    postDelayed(idleRunnable, IDLE_DELAY);
  }

  private void onCameraChanged () {
    // Changes before the first layout only restore the initial state.
    if (isDestroyed || !map.isLayoutOccurred()) {
      return;
    }
    startMove();
    if (listener != null) {
      listener.onCameraMove();
    }
    scheduleIdle();
  }

  @Override
  public boolean onScroll (ScrollEvent event) {
    onCameraChanged();
    return false;
  }

  @Override
  public boolean onZoom (ZoomEvent event) {
    onCameraChanged();
    return false;
  }

  @Override
  public boolean dispatchTouchEvent (MotionEvent e) {
    if (isDestroyed) {
      return false;
    }
    switch (e.getActionMasked()) {
      case MotionEvent.ACTION_DOWN: {
        isTouching = true;
        if (isMoving && !isMovingByUser) {
          map.getController().stopAnimation(false);
          finishMove();
        }
        isGesture = true;
        allowFling();
        if (listener != null) {
          listener.onMapTouchDown();
        }
        break;
      }
      case MotionEvent.ACTION_MOVE: {
        if (listener != null) {
          listener.onMapTouchMove();
        }
        break;
      }
      case MotionEvent.ACTION_UP:
      case MotionEvent.ACTION_CANCEL: {
        isTouching = false;
        boolean result = super.dispatchTouchEvent(e);
        // osmdroid starts a fling without requesting its first frame.
        map.postInvalidateOnAnimation();
        if (listener != null) {
          listener.onMapTouchUp();
        }
        runDelayedMove();
        return result;
      }
    }
    return super.dispatchTouchEvent(e);
  }

  // Drawing

  private final class MarkersOverlay extends Overlay {
    private final Point point = new Point();
    private final GeoPoint geoPoint = new GeoPoint(0d, 0d);
    private final Paint bitmapPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);

    private void locate (Projection projection, double latitude, double longitude) {
      geoPoint.setCoords(latitude, longitude);
      projection.toPixels(geoPoint, point);
    }

    @Override
    public void draw (Canvas c, Projection projection) {
      if (isMyLocationEnabled && myLocation != null) {
        drawMyLocation(c, projection, myLocation);
      }
      for (Marker marker : markers) {
        locate(projection, marker.latitude, marker.longitude);
        bitmapPaint.setAlpha(Math.round(255f * marker.alpha));
        c.drawBitmap(marker.bitmap, left(marker), top(marker), bitmapPaint);
      }
    }

    private float left (Marker marker) {
      return point.x - marker.bitmap.getWidth() * marker.anchorX;
    }

    private float top (Marker marker) {
      return point.y - marker.bitmap.getHeight() * marker.anchorY;
    }

    private void drawMyLocation (Canvas c, Projection projection, Location location) {
      locate(projection, location.getLatitude(), location.getLongitude());
      if (location.hasAccuracy()) {
        float radius = projection.metersToPixels(location.getAccuracy(), location.getLatitude(), projection.getZoomLevel());
        if (radius > Screen.dp(9f)) {
          c.drawCircle(point.x, point.y, radius, Paints.fillingPaint(0x222a7fff));
        }
      }
      c.drawCircle(point.x, point.y, Screen.dp(10f), Paints.fillingPaint(0x33000000));
      c.drawCircle(point.x, point.y, Screen.dp(9f), Paints.fillingPaint(0xffffffff));
      c.drawCircle(point.x, point.y, Screen.dp(6.5f), Paints.fillingPaint(0xff2a7fff));
    }

    @Override
    public boolean onSingleTapConfirmed (MotionEvent e, MapView mapView) {
      Projection projection = mapView.getProjection();
      for (int i = markers.size() - 1; i >= 0; i--) {
        Marker marker = markers.get(i);
        locate(projection, marker.latitude, marker.longitude);
        float x = e.getX() - left(marker);
        float y = e.getY() - top(marker);
        if (x >= 0 && y >= 0 && x < marker.bitmap.getWidth() && y < marker.bitmap.getHeight()) {
          if (listener != null) {
            listener.onMarkerClick(marker);
          }
          return true;
        }
      }
      return false;
    }
  }
}

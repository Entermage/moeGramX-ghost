package org.thunderdog.challegram.ui;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.location.Location;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.telegram.Tdlib;
import org.thunderdog.challegram.theme.ThemeDelegate;
import org.thunderdog.challegram.tool.Drawables;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.unsorted.Settings;

import java.util.List;

import moe.kirao.mgx.maps.MapApps;
import moe.kirao.mgx.maps.MapBounds;
import moe.kirao.mgx.maps.OsmMapView;

/** The map page with OpenStreetMap. Behaves like {@code MapGoogleController}. */
final class MapOsmController extends MapController<OsmMapView, MapOsmController.MarkerData> implements OsmMapView.Listener {
  private static final float DEFAULT_ZOOM_LEVEL = 16.0f;
  private static final float CLICK_ZOOM_LEVEL = 17.0f;

  private static final float FINISHED_BROADCAST_ALPHA = .6f;

  public MapOsmController (Context context, Tdlib tdlib) {
    super(context, tdlib);
  }

  // Set once the map is ready, like the GoogleMap object.
  private @Nullable OsmMapView map;

  static final class MarkerData extends MapMarkerIcon {
    private final OsmMapView map;
    private final OsmMapView.Marker marker;
    private boolean isActive = true;

    MarkerData (Tdlib tdlib, OsmMapView map, LocationPoint<MarkerData> point) {
      super(tdlib);
      this.map = map;
      boolean isLive = !point.isSelfLocation && point.isLiveLocation && point.message != null;
      Bitmap icon = point.isSelfLocation ? newSelfIcon() : isLive ? newIcon(point.message) : null;
      this.marker = icon != null ?
        new OsmMapView.Marker(point, point.latitude, point.longitude, icon, ANCHOR_X, ANCHOR_Y) :
        new OsmMapView.Marker(point, point.latitude, point.longitude, newPinIcon(), .5f, 40f / 44f);
      map.addMarker(marker);
      if (isLive) {
        map.setMarkerZIndex(marker, 1f);
      }
      setActive(isActive(point));
    }

    private static Bitmap newPinIcon () {
      int size = Screen.dp(44f);
      Bitmap bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
      Drawable drawable = Drawables.get(R.drawable.ic_map_pin_44);
      drawable.setBounds(0, 0, size, size);
      drawable.draw(new Canvas(bitmap));
      return bitmap;
    }

    private static boolean isActive (LocationPoint<MarkerData> point) {
      return point.message == null || ((TdApi.MessageLiveLocation) point.message.content).expiresIn > 0;
    }

    void setPosition (LocationPoint<MarkerData> point) {
      map.moveMarker(marker, point.latitude, point.longitude);
      setActive(isActive(point));
    }

    void setActive (boolean isActive) {
      if (this.isActive != isActive) {
        this.isActive = isActive;
        map.setMarkerAlpha(marker, isActive ? 1f : FINISHED_BROADCAST_ALPHA);
      }
    }

    void remove () {
      performDestroy();
      map.removeMarker(marker);
    }

    @Override
    protected void onIconChanged (@NonNull Bitmap icon) {
      map.setMarkerBitmap(marker, icon);
    }
  }

  @Override
  protected boolean isOpenStreetMap () {
    return true;
  }

  @Override
  protected OsmMapView createMapView (Context context, int marginBottom) {
    OsmMapView mapView = new OsmMapView(context);
    mapView.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    mapView.setPadding(0, 0, 0, marginBottom);
    mapView.setDark(MapApps.isDark(mapType()));
    return mapView;
  }

  @Override
  protected boolean needBackgroundMapInitialization (@NonNull OsmMapView mapView) {
    // Nothing to do there, but the page finishes its own initialization on this path only.
    return true;
  }

  @Override
  protected void initializeMap (@NonNull OsmMapView mapView, boolean inBackground) {
    if (inBackground || map != null) {
      return;
    }
    map = mapView;
    mapView.setListener(this);
    if (context.permissions().canAccessLocation()) {
      mapView.setMyLocationEnabled(true);
    }
    for (LocationPoint<MarkerData> point : pointsOfInterest()) {
      showPoint(point);
    }
    if (isSharingLiveLocation()) {
      LocationPoint<MarkerData> point = myLocation(false);
      if (point != null) {
        showPoint(point);
      }
    }
    Args args = getArgumentsStrict();
    if (args.camera != null) {
      mapView.moveCamera(args.camera.latitude, args.camera.longitude, args.camera.zoom, false);
      onUserMovedCamera();
    } else if (hasPlacesToShow()) {
      moveCamera(mapView, null, false, args.mode == MODE_DROPPED_PIN);
    } else {
      mapView.moveCamera(args.latitude, args.longitude, DEFAULT_ZOOM_LEVEL, false);
    }
    mapView.resume();
    executeScheduledAnimation();
  }

  @Override
  protected void resumeMap (@NonNull OsmMapView mapView) {
    if (context.permissions().canAccessLocation()) {
      // The permission could have been granted in the system settings.
      displayMyLocation(mapView);
    }
    mapView.resume();
  }

  @Override
  protected void pauseMap (@NonNull OsmMapView mapView) {
    mapView.pause();
  }

  @Override
  protected void destroyMap (@NonNull OsmMapView mapView) {
    map = null;
    mapView.destroy();
  }

  // Appearance

  @Override
  protected void onListOffsetChanged (@NonNull OsmMapView mapView, float offset) {
    mapView.setAttributionOffset(offset);
  }

  @Override
  protected void onApplyMapType (int oldType, int newType) {
    if (map != null) {
      map.setDark(MapApps.isDark(newType));
    }
  }

  @Override
  public void onThemeChanged (ThemeDelegate oldTheme, ThemeDelegate newTheme) {
    super.onThemeChanged(oldTheme, newTheme);
    if (map != null) {
      map.setDark(MapApps.isDark(mapType()));
    }
  }

  @Override
  protected boolean wouldRememberMapType (int newMapType) {
    return true;
  }

  @Override
  protected int[] getAvailableMapTypes () {
    return new int[] {
      Settings.MAP_TYPE_DEFAULT,
      Settings.MAP_TYPE_DARK
    };
  }

  // Points

  private void showPoint (LocationPoint<MarkerData> point) {
    if (point.data != null) {
      point.data.setPosition(point);
    } else if (map != null) {
      point.data = new MarkerData(tdlib, map, point);
    }
  }

  @Override
  protected void onPointOfInterestFocusStateChanged (LocationPoint<MarkerData> point, boolean isFocused) {
    if (point.data != null && map != null) {
      map.setMarkerZIndex(point.data.marker, isFocused ? 10f : point.isLiveLocation && point.message != null ? 1f : 0f);
    }
  }

  @Override
  protected void onPointOfInterestAdded (LocationPoint<MarkerData> point, int toIndex) {
    showPoint(point);
  }

  @Override
  protected void onPointOfInterestRemoved (LocationPoint<MarkerData> point, int fromIndex) {
    if (point.data != null) {
      point.data.remove();
      point.data = null;
    }
  }

  @Override
  protected void onPointOfInterestCoordinatesChanged (LocationPoint<MarkerData> point, int index) {
    if (point.data != null) {
      point.data.setPosition(point);
    }
  }

  @Override
  protected void onPointOfInterestActiveStateMightChanged (LocationPoint<MarkerData> point, boolean isActive) {
    if (point.data != null) {
      point.data.setActive(isActive);
    }
  }

  @Override
  @SuppressWarnings("unchecked")
  public void onMarkerClick (@NonNull OsmMapView.Marker marker) {
    if (marker.tag != null) {
      openPointMessage((LocationPoint<MarkerData>) marker.tag);
    }
  }

  // Camera

  private void moveCamera (OsmMapView mapView, @Nullable LocationPoint<MarkerData> specificPoint, boolean animated, boolean onlyFocus) {
    List<LocationPoint<MarkerData>> points = pointsOfInterest();
    LocationPoint<MarkerData> myLocation = myLocation(true);

    LocationPoint<MarkerData> singlePoint = specificPoint;
    if (singlePoint == null && points.size() + (myLocation != null ? 1 : 0) == 1) {
      singlePoint = myLocation != null ? myLocation : points.get(0);
    }
    if (singlePoint != null) {
      float zoom = specificPoint != null ? Math.max(mapView.zoom(), CLICK_ZOOM_LEVEL) : DEFAULT_ZOOM_LEVEL;
      mapView.moveCamera(singlePoint.latitude, singlePoint.longitude, zoom, animated);
      return;
    }

    MapBounds bounds = new MapBounds();
    if (myLocation != null) {
      bounds.include(myLocation.latitude, myLocation.longitude);
    }
    if (!onlyFocus) {
      for (LocationPoint<MarkerData> point : points) {
        bounds.include(point.latitude, point.longitude);
      }
    } else if (hasFocusPoint()) {
      LocationPoint<MarkerData> point = points.get(0);
      bounds.include(point.latitude, point.longitude);
    }
    if (!bounds.isEmpty()) {
      mapView.moveCamera(bounds.includeAround(111), Screen.dp(82f), animated);
    }
  }

  @Override
  protected @Nullable Camera currentCamera (@NonNull OsmMapView mapView) {
    return map != null ? new Camera(mapView.latitude(), mapView.longitude(), mapView.zoom()) : null;
  }

  @Override
  protected boolean onPositionRequested (@NonNull OsmMapView mapView, @Nullable LocationPoint<MarkerData> point, boolean animated, boolean needBearing, boolean onlyFocus) {
    if (map == null) {
      return false;
    }
    moveCamera(mapView, point, animated, onlyFocus);
    return animated;
  }

  @Override
  public void onCameraMoveStarted (boolean byUser) {
    if (byUser) {
      onUserMovedCamera();
    }
  }

  // My location

  @Override
  protected boolean displayMyLocation (@NonNull OsmMapView mapView) {
    if (map != null) {
      mapView.setMyLocationEnabled(true);
      return true;
    }
    return false;
  }

  @Override
  public void onMyLocationChange (@NonNull Location location) {
    Settings.instance().saveLastKnownLocation(location.getLatitude(), location.getLongitude(), location.getAccuracy());
    setMyLocation(location);
  }

  @Override
  protected boolean onBuildDirectionTo (@NonNull OsmMapView mapView, double latitude, double longitude) {
    return false;
  }

  @Override
  protected boolean onStartPeriodicBearingUpdates (@NonNull OsmMapView mapView) {
    return false;
  }

  @Override
  protected void onFinishPeriodicBearingUpdates (@NonNull OsmMapView mapView) { }
}

package org.thunderdog.challegram.component.attach;

import android.annotation.SuppressLint;
import android.content.Context;
import android.location.Location;
import android.view.MotionEvent;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.google.android.gms.maps.CameraUpdate;
import com.google.android.gms.maps.CameraUpdateFactory;
import com.google.android.gms.maps.GoogleMap;
import com.google.android.gms.maps.MapView;
import com.google.android.gms.maps.OnMapReadyCallback;
import com.google.android.gms.maps.model.LatLng;
import com.google.android.gms.maps.model.MapStyleOptions;

import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.unsorted.Settings;

import moe.kirao.mgx.maps.MapApps;
import moe.kirao.mgx.maps.OsmMapView;

/** The map a location to send is picked on. Zoom levels are the ones of Google Maps. */
interface LocationPickerMap {
  interface Callback {
    void onMapReady ();
    void onMapTouchDown ();
    void onMapTouchMove ();
    void onMapTouchUp ();
    void onCameraMoveStarted (boolean byUser);
    void onCameraMove ();
    void onCameraIdle ();
    void onCameraMoveCanceled ();
    void onMyLocationChange (Location location);
  }

  static LocationPickerMap newMap (Context context, Callback callback) {
    return MapApps.useOpenStreetMap(context) ? new Osm(context, callback) : new Google(context, callback);
  }

  @NonNull View getView ();
  /** Called on a background thread before {@link #create()}. */
  void preload ();
  /** Leads to {@link Callback#onMapReady()}. The methods below that work with the camera are available after it. */
  void create ();
  void resume ();
  void pause ();
  void destroy ();
  void updateTheme ();

  void enableMyLocation ();
  double latitude ();
  double longitude ();
  float zoom ();
  float minZoom ();
  float maxZoom ();
  void moveCamera (double latitude, double longitude, float zoom, boolean animated);
  /** Keeps the zoom level. */
  void animateCamera (double latitude, double longitude);

  final class Google implements LocationPickerMap, OnMapReadyCallback, GoogleMap.OnMyLocationChangeListener, GoogleMap.OnCameraMoveListener, GoogleMap.OnCameraMoveStartedListener, GoogleMap.OnCameraIdleListener, GoogleMap.OnCameraMoveCanceledListener {
    private final MapView mapView;
    private final Callback callback;
    private GoogleMap googleMap;
    private boolean isDark;

    Google (Context context, Callback callback) {
      this.callback = callback;
      this.mapView = new MapView(context) {
        @Override
        public boolean onInterceptTouchEvent (MotionEvent ev) {
          switch (ev.getAction()) {
            case MotionEvent.ACTION_DOWN: {
              callback.onMapTouchDown();
              break;
            }
            case MotionEvent.ACTION_MOVE: {
              callback.onMapTouchMove();
              break;
            }
            case MotionEvent.ACTION_UP: {
              callback.onMapTouchUp();
              break;
            }
          }
          return super.onInterceptTouchEvent(ev);
        }
      };
    }

    @NonNull
    @Override
    public View getView () {
      return mapView;
    }

    @Override
    public void preload () {
      mapView.onCreate(null);
    }

    @Override
    public void create () {
      mapView.onCreate(null);
      mapView.getMapAsync(this);
    }

    @Override
    public void onMapReady (@NonNull GoogleMap googleMap) {
      this.googleMap = googleMap;
      googleMap.getUiSettings().setMyLocationButtonEnabled(false);
      googleMap.getUiSettings().setZoomControlsEnabled(false);
      googleMap.getUiSettings().setCompassEnabled(false);
      googleMap.setOnMyLocationChangeListener(this);
      googleMap.setOnCameraMoveListener(this);
      googleMap.setOnCameraMoveStartedListener(this);
      googleMap.setOnCameraIdleListener(this);
      googleMap.setOnCameraMoveCanceledListener(this);
      updateTheme();
      callback.onMapReady();
    }

    @Override
    public void resume () {
      mapView.onResume();
    }

    @Override
    public void pause () {
      mapView.onPause();
    }

    @Override
    public void destroy () {
      mapView.onDestroy();
    }

    @Override
    public void updateTheme () {
      boolean isDark = MapApps.isDark(Settings.instance().getMapType());
      if (googleMap == null || this.isDark == isDark) {
        return; // A new map is light
      }
      try {
        googleMap.setMapStyle(isDark ? MapStyleOptions.loadRawResourceStyle(mapView.getContext(), R.raw.maps_night) : null);
        this.isDark = isDark;
      } catch (Throwable t) {
        Log.w("Cannot change the map style", t);
      }
    }

    @Override
    @SuppressLint("MissingPermission")
    public void enableMyLocation () {
      googleMap.setMyLocationEnabled(true);
    }

    @Override
    public double latitude () {
      return googleMap.getCameraPosition().target.latitude;
    }

    @Override
    public double longitude () {
      return googleMap.getCameraPosition().target.longitude;
    }

    @Override
    public float zoom () {
      return googleMap.getCameraPosition().zoom;
    }

    @Override
    public float minZoom () {
      return googleMap.getMinZoomLevel();
    }

    @Override
    public float maxZoom () {
      return googleMap.getMaxZoomLevel();
    }

    @Override
    public void moveCamera (double latitude, double longitude, float zoom, boolean animated) {
      CameraUpdate update = CameraUpdateFactory.newLatLngZoom(new LatLng(latitude, longitude), zoom);
      if (animated) {
        googleMap.animateCamera(update);
      } else {
        googleMap.moveCamera(update);
      }
    }

    @Override
    public void animateCamera (double latitude, double longitude) {
      googleMap.animateCamera(CameraUpdateFactory.newLatLng(new LatLng(latitude, longitude)));
    }

    @Override
    public void onMyLocationChange (@Nullable Location location) {
      callback.onMyLocationChange(location);
    }

    @Override
    public void onCameraMoveStarted (int reason) {
      callback.onCameraMoveStarted(reason == REASON_GESTURE);
    }

    @Override
    public void onCameraMove () {
      callback.onCameraMove();
    }

    @Override
    public void onCameraIdle () {
      callback.onCameraIdle();
    }

    @Override
    public void onCameraMoveCanceled () {
      callback.onCameraMoveCanceled();
    }
  }

  final class Osm implements LocationPickerMap, OsmMapView.Listener {
    private final OsmMapView mapView;
    private final Callback callback;

    Osm (Context context, Callback callback) {
      this.callback = callback;
      this.mapView = new OsmMapView(context);
      updateTheme();
    }

    @Override
    public void updateTheme () {
      mapView.setDark(MapApps.isDark(Settings.instance().getMapType()));
    }

    @NonNull
    @Override
    public View getView () {
      return mapView;
    }

    @Override
    public void preload () { }

    @Override
    public void create () {
      mapView.setListener(this);
      callback.onMapReady();
    }

    @Override
    public void resume () {
      mapView.resume();
    }

    @Override
    public void pause () {
      mapView.pause();
    }

    @Override
    public void destroy () {
      mapView.destroy();
    }

    @Override
    public void enableMyLocation () {
      mapView.setMyLocationEnabled(true);
    }

    @Override
    public double latitude () {
      return mapView.latitude();
    }

    @Override
    public double longitude () {
      return mapView.longitude();
    }

    @Override
    public float zoom () {
      return mapView.zoom();
    }

    @Override
    public float minZoom () {
      return OsmMapView.MIN_ZOOM;
    }

    @Override
    public float maxZoom () {
      return OsmMapView.MAX_ZOOM;
    }

    @Override
    public void moveCamera (double latitude, double longitude, float zoom, boolean animated) {
      mapView.moveCamera(latitude, longitude, zoom, animated);
    }

    @Override
    public void animateCamera (double latitude, double longitude) {
      mapView.moveCamera(latitude, longitude, mapView.zoom(), true);
    }

    @Override
    public void onMapTouchDown () {
      callback.onMapTouchDown();
    }

    @Override
    public void onMapTouchMove () {
      callback.onMapTouchMove();
    }

    @Override
    public void onMapTouchUp () {
      callback.onMapTouchUp();
    }

    @Override
    public void onCameraMoveStarted (boolean byUser) {
      callback.onCameraMoveStarted(byUser);
    }

    @Override
    public void onCameraMove () {
      callback.onCameraMove();
    }

    @Override
    public void onCameraIdle () {
      callback.onCameraIdle();
    }

    @Override
    public void onMyLocationChange (@NonNull Location location) {
      callback.onMyLocationChange(location);
    }
  }
}

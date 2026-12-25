/*
 * This file is a part of Telegram X
 * Copyright © 2014 (tgx-android@pm.me)
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 *
 * File created on 08/03/2018
 */
package org.thunderdog.challegram.ui;

import android.content.Context;
import android.graphics.Bitmap;
import android.location.Location;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.google.android.gms.maps.CameraUpdate;
import com.google.android.gms.maps.CameraUpdateFactory;
import com.google.android.gms.maps.GoogleMap;
import com.google.android.gms.maps.MapView;
import com.google.android.gms.maps.OnMapReadyCallback;
import com.google.android.gms.maps.model.BitmapDescriptorFactory;
import com.google.android.gms.maps.model.CameraPosition;
import com.google.android.gms.maps.model.LatLng;
import com.google.android.gms.maps.model.LatLngBounds;
import com.google.android.gms.maps.model.MapStyleOptions;
import com.google.android.gms.maps.model.Marker;
import com.google.android.gms.maps.model.MarkerOptions;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.R;
import org.thunderdog.challegram.telegram.Tdlib;
import org.thunderdog.challegram.tool.Screen;
import org.thunderdog.challegram.unsorted.Settings;

import java.util.List;

final class MapGoogleController extends MapController<MapView, MapGoogleController.MarkerData> implements OnMapReadyCallback, GoogleMap.OnMyLocationChangeListener, GoogleMap.OnCameraMoveStartedListener, GoogleMap.OnMarkerClickListener {
  private static final float DEFAULT_ZOOM_LEVEL = 16.0f;
  private static final float CLICK_ZOOM_LEVEL = 17.0f;

  public MapGoogleController (Context context, Tdlib tdlib) {
    super(context, tdlib);
  }

  @Override
  protected MapView createMapView (Context context, int marginBottom) {
    MapView mapView = new MapView(context);
    mapView.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    mapView.setPadding(0, 0, 0, marginBottom);
    return mapView;
  }

  private static final float FINISHED_BROADCAST_ALPHA = .6f;

  public static class MarkerData extends MapMarkerIcon {
    public Marker marker;

    public MarkerData (Tdlib tdlib, GoogleMap googleMap, LocationPoint<MarkerData> point) {
      super(tdlib);
      marker = googleMap.addMarker(newPoint(point));
      marker.setTag(point);
    }

    private MarkerOptions newPoint (LocationPoint<MarkerData> point) {
      LatLng latLng = new LatLng(point.latitude, point.longitude);
      MarkerOptions opts = new MarkerOptions();
      opts.position(latLng);
      Bitmap bitmap = null;
      if (point.isSelfLocation) {
        bitmap = newSelfIcon();
      } else if (point.isLiveLocation && point.message != null) {
        opts.zIndex(1f);
        this.isActive = ((TdApi.MessageLiveLocation) point.message.content).expiresIn > 0;
        opts.alpha(isActive ? 1f : FINISHED_BROADCAST_ALPHA);
        bitmap = newIcon(point.message);
      }
      if (bitmap != null) {
        opts.icon(BitmapDescriptorFactory.fromBitmap(bitmap));
        opts.anchor(ANCHOR_X, ANCHOR_Y);
      }
      return opts;
    }

    public void setPosition (LocationPoint<MarkerData> point) {
      marker.setPosition(new LatLng(point.latitude, point.longitude));
      setActive(point.message == null || ((TdApi.MessageLiveLocation) point.message.content).expiresIn > 0);
    }

    private boolean isActive = true;

    public void setActive (boolean isActive) {
      if (this.isActive != isActive) {
        this.isActive = isActive;
        marker.setAlpha(isActive ? 1f : FINISHED_BROADCAST_ALPHA);
      }
    }

    public void remove () {
      marker.remove();
    }

    @Override
    protected void onIconChanged (@NonNull Bitmap icon) {
      marker.setIcon(BitmapDescriptorFactory.fromBitmap(icon));
    }
  }

  @Override
  protected boolean needBackgroundMapInitialization (@NonNull MapView mapView) {
    return true;
  }

  @Override
  protected void initializeMap (@NonNull MapView mapView, boolean inBackground) {
    try {
      mapView.onCreate(null);
      if (!inBackground) {
        mapView.getMapAsync(this);
      }
    } catch (Throwable ignored) { }
  }

  @Override
  protected void resumeMap (@NonNull MapView mapView) {
    try { mapView.onResume(); } catch (Throwable ignored) { }
  }

  @Override
  protected void pauseMap (@NonNull MapView mapView) {
    try { mapView.onPause(); } catch (Throwable ignored) { }
  }

  @Override
  protected void destroyMap (@NonNull MapView mapView) {
    try { mapView.onPause(); } catch (Throwable ignored) { }
    try { mapView.onDestroy(); } catch (Throwable ignored) { }
  }

  @Override
  protected boolean onBuildDirectionTo (@NonNull MapView mapView, double latitude, double longitude) {
    return false;
  }

  @SuppressWarnings("MissingPermission")
  @Override
  protected boolean displayMyLocation (@NonNull MapView mapView) {
    if (googleMap != null) {
      try {
        googleMap.setMyLocationEnabled(true);
        return true;
      } catch (Throwable ignored) { }
    }
    return false;
  }

  private GoogleMap googleMap;

  private MapStyleOptions darkMapTheme;
  private MapStyleOptions getDarkMapTheme () {
    if (darkMapTheme == null) {
      darkMapTheme = MapStyleOptions.loadRawResourceStyle(context, R.raw.maps_night);
    }
    return darkMapTheme;
  }

  @Override
  protected void onApplyMapType (int oldType, int newType) {
    if (googleMap != null) {
      if (oldType == Settings.MAP_TYPE_DARK) {
        try { googleMap.setMapStyle(null); } catch (Throwable ignored) { }
      } else if (newType == Settings.MAP_TYPE_DARK) {
        try { googleMap.setMapStyle(getDarkMapTheme()); } catch (Throwable ignored) { }
      }
      switch (newType) {
        case Settings.MAP_TYPE_DEFAULT:
          googleMap.setMapType(GoogleMap.MAP_TYPE_NORMAL);
          break;
        case Settings.MAP_TYPE_DARK:
          googleMap.setMapType(GoogleMap.MAP_TYPE_NORMAL);
          break;
        case Settings.MAP_TYPE_TERRAIN:
          googleMap.setMapType(GoogleMap.MAP_TYPE_TERRAIN);
          break;
        case Settings.MAP_TYPE_HYBRID:
        case Settings.MAP_TYPE_SATELLITE:
          googleMap.setMapType(GoogleMap.MAP_TYPE_HYBRID);
          break;
      }
    }
  }

  @Override
  public void onMapReady (GoogleMap googleMap) {
    if (isDestroyed()) {
      return;
    }

    this.googleMap = googleMap;

    googleMap.getUiSettings().setMyLocationButtonEnabled(false);
    googleMap.getUiSettings().setZoomControlsEnabled(false);
    googleMap.getUiSettings().setCompassEnabled(false);
    googleMap.setOnMyLocationChangeListener(this);
    googleMap.setOnMarkerClickListener(this);

    googleMap.setOnCameraMoveStartedListener(this);

    if (context.permissions().canAccessLocation()) {
      try { googleMap.setMyLocationEnabled(true); } catch (Throwable ignored) { }
    }

    switch (mapType()) {
      case Settings.MAP_TYPE_DEFAULT:
        break;
      case Settings.MAP_TYPE_DARK:
        try { googleMap.setMapStyle(getDarkMapTheme()); } catch (Throwable ignored) { }
        break;
      case Settings.MAP_TYPE_TERRAIN:
        googleMap.setMapType(GoogleMap.MAP_TYPE_TERRAIN);
        break;
      case Settings.MAP_TYPE_SATELLITE:
      case Settings.MAP_TYPE_HYBRID:
        googleMap.setMapType(GoogleMap.MAP_TYPE_HYBRID);
        break;
    }

    List<LocationPoint<MarkerData>> points = pointsOfInterest();
    for (LocationPoint<MarkerData> point : points) {
      if (point.data != null) {
        point.data.setPosition(point);
      } else {
        point.data = new MarkerData(tdlib, googleMap, point);
      }
    }
    boolean isSharing = isSharingLiveLocation();
    if (isSharing) {
      LocationPoint<MarkerData> point = myLocation(false);
      if (point != null) {
        if (point.data != null) {
          point.data.setPosition(point);
        } else {
          point.data = new MarkerData(tdlib, googleMap, point);
        }
      }
    }
    Args args = getArgumentsStrict();
    if (args.camera != null) {
      googleMap.moveCamera(CameraUpdateFactory.newLatLngZoom(new LatLng(args.camera.latitude, args.camera.longitude), args.camera.zoom));
      onUserMovedCamera();
    } else if (hasPlacesToShow()) {
      googleMap.moveCamera(buildCamera(mapView(), null, false, args.mode == MODE_DROPPED_PIN));
    } else {
      googleMap.moveCamera(CameraUpdateFactory.newLatLngZoom(new LatLng(args.latitude, args.longitude), DEFAULT_ZOOM_LEVEL));
    }

    mapView().onResume();

    executeScheduledAnimation();
  }

  @Override
  protected void onPointOfInterestFocusStateChanged (LocationPoint<MarkerData> point, boolean isFocused) {
    if (point.data != null) {
      point.data.marker.setZIndex(isFocused ? 10f : point.isLiveLocation && point.message != null ? 1f : 0f);
    }
  }

  @Override
  protected void onPointOfInterestAdded (LocationPoint<MarkerData> point, int toIndex) {
    if (googleMap != null) {
      if (point.data != null) {
        point.data.setPosition(point);
      } else {
        point.data = new MarkerData(tdlib, googleMap, point);
      }
    }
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

  private CameraUpdate buildCamera (MapView mapView, @Nullable LocationPoint<MarkerData> specificPoint, boolean needBearing, boolean onlyFocus) {
    LocationPoint<MarkerData> singlePoint = specificPoint;
    List<LocationPoint<MarkerData>> pointOfInterests = pointsOfInterest();
    LocationPoint<MarkerData> myLocation = myLocation(true);

    if (singlePoint == null) {
      int totalCount = pointOfInterests.size();
      if (myLocation != null) {
        totalCount++;
      }
      if (totalCount == 1) {
        singlePoint = myLocation != null ? myLocation : pointOfInterests.get(0);
      }
    }

    if (singlePoint != null) {
      CameraPosition.Builder b = new CameraPosition.Builder();
      b.target(new LatLng(singlePoint.latitude, singlePoint.longitude));
      float zoom = DEFAULT_ZOOM_LEVEL;
      if (specificPoint != null) {
        zoom = Math.max(googleMap.getCameraPosition().zoom, CLICK_ZOOM_LEVEL);
      }
      b.zoom(zoom);
      if (needBearing) {
        b.bearing(singlePoint.bearing);
        b.tilt(45f);
      }
      return CameraUpdateFactory.newCameraPosition(b.build());
    }

    LatLngBounds.Builder b = new LatLngBounds.Builder();
    if (myLocation != null) {
      b.include(new LatLng(myLocation.latitude, myLocation.longitude));
    }
    if (onlyFocus) {
      if (hasFocusPoint()) {
        LocationPoint<MarkerData> point = pointOfInterests.get(0);
        b.include(new LatLng(point.latitude, point.longitude));
      }
    } else {
      for (LocationPoint<MarkerData> point : pointOfInterests) {
        b.include(new LatLng(point.latitude, point.longitude));
      }
    }

    LatLngBounds tmpBounds = b.build();
    LatLng center = tmpBounds.getCenter();
    int bound = 111;
    LatLng northEast = move(center, bound, bound);
    LatLng southWest = move(center, -bound, -bound);
    b.include(southWest);
    b.include(northEast);

    LatLngBounds bounds = b.build();

    int mapWidth = mapView.getMeasuredWidth();
    int mapHeight = mapView.getMeasuredHeight();

    if (mapWidth == 0 || mapHeight == 0) {
      mapWidth = context.getContentView().getMeasuredWidth();
      mapHeight = context.getContentView().getMeasuredHeight();
    }

    if (mapWidth == 0 || mapHeight == 0) {
      mapWidth = Screen.currentWidth();
      mapHeight = Screen.currentHeight();
    }

    return CameraUpdateFactory.newLatLngBounds(bounds, mapWidth, mapHeight, Screen.dp(82f));
  }

  private static final double EARTH_RADIUS = 6366198;
  /**
   * Create a new LatLng which lies toNorth meters north and toEast meters
   * east of startLL
   */
  private static LatLng move(LatLng startLL, double toNorth, double toEast) {
    double lonDiff = meterToLongitude(toEast, startLL.latitude);
    double latDiff = meterToLatitude(toNorth);
    return new LatLng(startLL.latitude + latDiff, startLL.longitude
      + lonDiff);
  }

  private static double meterToLongitude(double meterToEast, double latitude) {
    double latArc = Math.toRadians(latitude);
    double radius = Math.cos(latArc) * EARTH_RADIUS;
    double rad = meterToEast / radius;
    return Math.toDegrees(rad);
  }


  private static double meterToLatitude(double meterToNorth) {
    double rad = meterToNorth / EARTH_RADIUS;
    return Math.toDegrees(rad);
  }

  @Override
  protected @Nullable Camera currentCamera (@NonNull MapView mapView) {
    if (googleMap == null) {
      return null;
    }
    CameraPosition position = googleMap.getCameraPosition();
    return new Camera(position.target.latitude, position.target.longitude, position.zoom);
  }

  @Override
  protected boolean onPositionRequested (@NonNull MapView mapView, @Nullable LocationPoint<MarkerData> point, boolean animated, boolean needBearing, boolean onlyFocus) {
    if (googleMap != null && (point != null || hasPlacesToShow())) {
      CameraUpdate cameraUpdate = buildCamera(mapView, point, needBearing, onlyFocus);
      if (animated) {
        googleMap.animateCamera(cameraUpdate);
        return true;
      } else {
        googleMap.moveCamera(cameraUpdate);
      }
    }
    return false;
  }

  @Override
  public void onMyLocationChange (Location location) {
    Settings.instance().saveLastKnownLocation(location.getLatitude(), location.getLongitude(), location.getAccuracy());
    setMyLocation(location);
  }

  @Override
  @SuppressWarnings("unchecked")
  public boolean onMarkerClick (Marker marker) {
    LocationPoint<MarkerData> point = (LocationPoint<MarkerData>) marker.getTag();
    if (point != null) {
      openPointMessage(point);
    }
    return true;
  }

  @Override
  public void onCameraMoveStarted (int reason) {
    if (reason == REASON_GESTURE) {
      onUserMovedCamera();
    }
  }

  @Override
  protected boolean wouldRememberMapType (int newMapType) {
    switch (newMapType) {
      case Settings.MAP_TYPE_HYBRID:
      case Settings.MAP_TYPE_SATELLITE:
        return false;
    }
    return true;
  }

  @Override
  protected int[] getAvailableMapTypes () {
    return new int[] {
      Settings.MAP_TYPE_DEFAULT,
      Settings.MAP_TYPE_DARK,
      Settings.MAP_TYPE_SATELLITE,
      Settings.MAP_TYPE_TERRAIN
    };
  }

  /*private boolean hasBearing;
  private float bearing;
  private FusedLocationProviderClient bearingClient;
  private LocationCallback bearingCallback;*/

  @Override
  protected boolean onStartPeriodicBearingUpdates (@NonNull MapView mapView) {
    return false;
    /*if (!U.checkLocationPermission(context)) {
    }
    if (bearingCallback == null) {
      bearingCallback = new com.google.android.gms.location.LocationCallback() {
        @Override
        public void onLocationResult (LocationResult locationResult) {
          super.onLocationResult(locationResult);
          Location location = locationResult.getLastLocation();
          hasBearing = true;
          bearing = location.getBearing();
          location.
          setMyLocation(location);
        }
      };
    }
    LocationRequest request = LocationRequest.create()
      .setPriority(LocationRequest.PRIORITY_HIGH_ACCURACY)
      .setInterval(2000)
      .setFastestInterval(500);
    bearingClient = LocationServices.getFusedLocationProviderClient((Context) context);
    try {
      bearingClient.requestLocationUpdates(request, bearingCallback, Looper.getMainLooper());
      return true;
    } catch (Throwable ignored) {
      bearingClient = null;
    }
    return false;*/
  }

  @Override
  protected void onFinishPeriodicBearingUpdates (@NonNull MapView mapView) {
    /*if (bearingClient != null) {
      try { bearingClient.removeLocationUpdates(bearingCallback); } catch (Throwable ignored) { }
      bearingClient = null;
    }
    hasBearing = false;
    bearing = 0f;*/
  }
}

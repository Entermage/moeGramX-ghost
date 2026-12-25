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
 * File created on 01/12/2016
 */
package org.thunderdog.challegram.helper;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Looper;
import android.os.SystemClock;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.google.android.gms.common.api.ApiException;
import com.google.android.gms.common.api.GoogleApiClient;
import com.google.android.gms.common.api.ResolvableApiException;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationAvailability;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.LocationSettingsRequest;
import com.google.android.gms.location.LocationSettingsResponse;
import com.google.android.gms.location.LocationSettingsStatusCodes;
import com.google.android.gms.tasks.Task;

import org.thunderdog.challegram.BaseActivity;
import org.thunderdog.challegram.BuildConfig;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.U;
import org.thunderdog.challegram.config.Config;
import org.thunderdog.challegram.config.Device;
import org.thunderdog.challegram.navigation.ActivityResultHandler;
import org.thunderdog.challegram.tool.Intents;
import org.thunderdog.challegram.tool.UI;
import org.thunderdog.challegram.unsorted.Settings;
import org.thunderdog.challegram.util.ActivityPermissionResult;

import me.vkryl.core.lambda.CancellableRunnable;

public class LocationHelper implements ActivityResultHandler {
  // static API

  public interface LocationCallback {
    void onLocationResult (int errorCode, @Nullable Location location);
  }

  public interface LocationPermissionRequester {
    void requestPermissions (boolean skipAlert, Runnable onCancel, ActivityPermissionResult handler);
  }

  public static LocationHelper requestLocation (BaseActivity context, long timeout, boolean allowResolution, boolean needBackground, final @NonNull LocationCallback callback) {
    final LocationHelper helper = new LocationHelper(context, new LocationHelper.LocationChangeListener() {
      @Override
      public void onLocationResult (LocationHelper context, @NonNull String arg, @Nullable Location location) {
        context.destroy();
        callback.onLocationResult(ERROR_CODE_NONE, location);
      }

      @Override
      public void onLocationRequestFailed (LocationHelper context, int errorCode, @NonNull String arg, Location savedLocation) {
        context.destroy();
        callback.onLocationResult(errorCode, savedLocation);
      }
    }, true, needBackground);
    helper.receiveLocation("", null, timeout, allowResolution);
    return helper;
  }

  // dynamic API

  public interface LocationChangeListener {
    void onLocationResult (LocationHelper context, @NonNull String arg, @Nullable Location location);
    void onLocationRequestFailed (LocationHelper context, int errorCode, @NonNull String arg, @Nullable Location savedLocation);
  }

  private final Context context;
  private final LocationChangeListener listener;
  private final boolean allowCached, needBackground;
  private LocationPermissionRequester permissionRequester;

  public LocationHelper (Context context, LocationChangeListener listener, boolean allowCached, boolean needBackground) {
    this.context = context;
    this.listener = listener;
    this.allowCached = allowCached;
    this.needBackground = needBackground;
  }

  private String arg;
  private long timeout;
  private boolean[] lastSignal;

  public void setPermissionRequester(LocationPermissionRequester permissionRequester) {
    this.permissionRequester = permissionRequester;
  }

  public void checkLocationPermission (@NonNull String arg, @Nullable BaseActivity activity, boolean allowResolution) {
    this.arg = arg;
    this.timeout = -1;
    if (this.lastSignal != null) {
      this.lastSignal[0] = true;
    }
    stopManagerRequest();
    receiveLocationInternal(activity != null ? activity : UI.getContext(context), allowResolution, true, false);
  }

  public void receiveLocation (@NonNull String arg, @Nullable BaseActivity activity, long timeout, boolean allowResolution) {
    receiveLocation(arg, activity, timeout, allowResolution, false);
  }

  public void receiveLocation (@NonNull String arg, @Nullable BaseActivity activity, long timeout, boolean allowResolution, boolean skipPermissionAlert) {
    this.arg = arg;
    this.timeout = timeout;
    if (this.lastSignal != null) {
      this.lastSignal[0] = true;
    }
    final Runnable previousRequest = managerRequest;
    managerRequest = null;
    receiveLocationInternal(activity != null ? activity : UI.getContext(context), allowResolution, false, skipPermissionAlert);
    if (previousRequest != null) {
      // Not before the new request: GPS would be restarted, and with repeated requests never find anything.
      previousRequest.run();
    }
  }

  public void cancel () {
    this.arg = null;
    this.timeout = 0;
    if (this.lastSignal != null) {
      this.lastSignal[0] = true;
    }
    stopManagerRequest();
    // TODO
  }

  @SuppressWarnings("deprecation")
  private GoogleApiClient client; // TODO: rework to GoogleApi

  public static final int ERROR_CODE_NONE = 0;
  public static final int ERROR_CODE_PERMISSION = -1;
  public static final int ERROR_CODE_RESOLUTION = -2;
  public static final int ERROR_CODE_TIMEOUT = -3;
  public static final int ERROR_CODE_UNKNOWN = -4;
  public static final int ERROR_CODE_PERMISSION_CANCEL = -5;

  private static int checkLocationPermissions (Context context, boolean needBackground) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
      String[] permissions;
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && Config.REQUEST_BACKGROUND_LOCATION && needBackground) {
        permissions = new String[] {Manifest.permission.ACCESS_BACKGROUND_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION};
      } else {
        permissions = new String[] {Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION};
      }
      for (String permission : permissions) {
        int status = context.checkSelfPermission(permission);
        if (status != PackageManager.PERMISSION_GRANTED)
          return status;
      }
    }
    return PackageManager.PERMISSION_GRANTED;
  }

  @SuppressWarnings("deprecation")
  private void receiveLocationInternal (final BaseActivity activity, final boolean allowResolution, final boolean onlyCheck, final boolean skipAlert) {
    final boolean[] sendStatus = new boolean[1];
    lastSignal = sendStatus;
    final Context context = activity != null ? activity : this.context;
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
      if (checkLocationPermissions(context, needBackground) != PackageManager.PERMISSION_GRANTED) {
        if (allowResolution) {
          if (activity != null) {
            Runnable onCancel = () -> onReceiveLocationFailure(ERROR_CODE_PERMISSION_CANCEL);

            ActivityPermissionResult callback = (code, permissions, grantResults, grantCount) -> {
              if (sendStatus[0]) {
                return;
              }
              if (grantCount == permissions.length) {
                receiveLocationInternal(activity, true, onlyCheck, skipAlert);
              } else {
                onReceiveLocationFailure(ERROR_CODE_PERMISSION);
              }
            };

            if (permissionRequester != null) {
              permissionRequester.requestPermissions(skipAlert, onCancel, callback);
            } else {
              activity.requestLocationPermission(needBackground, skipAlert, onCancel, callback);
            }
          }
        } else {
          onReceiveLocationFailure(ERROR_CODE_PERMISSION);
        }
        return;
      }
    }

    if (!U.isGooglePlayServicesAvailable(context)) {
      // Google's client would only show a notification about the missing services and never answer.
      if (!onlyCheck) {
        receiveLocationViaManager(sendStatus);
      } else if (isLocationEnabled()) {
        onReceiveLocation(null);
      } else {
        onReceiveLocationFailure(ERROR_CODE_PERMISSION);
      }
      return;
    }

    try {
      if (client == null) {
        // TODO rework to GoogleApi
        GoogleApiClient.Builder b = new GoogleApiClient.Builder(context);
        b.addApi(LocationServices.API);
        client = b.build();
        client.connect();
      }

      final LocationSettingsRequest.Builder b = new LocationSettingsRequest.Builder()
        .addLocationRequest(LocationRequest.create())
        .setAlwaysShow(true);
      final LocationSettingsRequest request = b.build();
      Task<LocationSettingsResponse> task = LocationServices.getSettingsClient(context).checkLocationSettings(request);
      task.addOnCompleteListener(task1 -> {
        if (sendStatus[0]) {
          return;
        }
        try {
          LocationSettingsResponse response = task1.getResult(ApiException.class);
          if (onlyCheck) {
            onReceiveLocation(null);
            return;
          }
          receiveCurrentLocation(sendStatus, true);
        } catch (ApiException exception) {
          boolean retryWithoutGoogle = false;
          switch (exception.getStatusCode()) {
            case LocationSettingsStatusCodes.RESOLUTION_REQUIRED: {
              if (!allowResolution) {
                /*if (onlyCheck) {
                  onReceiveLocationFailure(ERROR_CODE_PERMISSION);
                } else {
                  receiveCurrentLocation(sendStatus, false);
                }*/
                onReceiveLocationFailure(ERROR_CODE_PERMISSION);
                return;
              }
              try {
                ResolvableApiException resolvable = (ResolvableApiException) exception;
                BaseActivity activity1 = UI.getContext(context);
                activity1.putActivityResultHandler(Intents.ACTIVITY_RESULT_RESOLUTION_INLINE, LocationHelper.this);
                resolvable.startResolutionForResult(
                  activity1,
                  Intents.ACTIVITY_RESULT_RESOLUTION_INLINE);
              } catch (Throwable t) {
                retryWithoutGoogle = true;
              }
              break;
            }
            case LocationSettingsStatusCodes.SETTINGS_CHANGE_UNAVAILABLE:
            default: {
              retryWithoutGoogle = true;
              break;
            }
          }
          if (retryWithoutGoogle) {
            if (onlyCheck) {
              onReceiveLocationFailure(ERROR_CODE_PERMISSION);
            } else {
              receiveCurrentLocation(sendStatus, false);
            }
          }
        }
      });
    } catch (Throwable t) {
      if (onlyCheck) {
        onReceiveLocationFailure(ERROR_CODE_UNKNOWN);
        return;
      }
      receiveCurrentLocation(sendStatus, false);
    }
  }

  private void receiveCurrentLocation (boolean[] signal, boolean tryGoogleClient) {
    if (BuildConfig.DEBUG && !Device.IS_SAMSUNG_SGS8 && false) {
      Location location = new Location("network");

      //Position, decimal degrees
      double lat = 25.2524984194875;
      double lon = 55.35813992608936;

      //Earth’s radius, sphere
      double R=6378137;

      //offsets in meters
      double dn = Math.random() * 8000.0;
      double de = Math.random() * 8000.0;

      //Coordinate offsets in radians
      double dLat = dn/R;
      double dLon = de/(R*Math.cos(Math.PI*lat/180.0));

      //OffsetPosition, decimal degrees
      double latO = lat + dLat * 180.0/Math.PI;
      double lonO = lon + dLon * 180/Math.PI;

      location.setLatitude(latO);
      location.setLongitude(lonO);

      onReceiveLocation(location);
    } else if (tryGoogleClient) {
      receiveLocationViaGoogleClient(signal);
    } else {
      receiveLocationViaManager(signal);
    }
  }

  @Override
  public void onActivityResult (int requestCode, int resultCode, Intent data) {
    if (requestCode != Intents.ACTIVITY_RESULT_RESOLUTION_INLINE || lastSignal == null || lastSignal[0]) {
      return;
    }
    if (resultCode == Activity.RESULT_OK) {
      receiveCurrentLocation(lastSignal, true);
    } else {
      onReceiveLocationFailure(ERROR_CODE_RESOLUTION);
    }
  }

  private void receiveLocationViaGoogleClient (final boolean[] signal) {
    if (signal[0]) {
      return;
    }

    if (checkLocationPermissions(context, needBackground) != PackageManager.PERMISSION_GRANTED) {
      onReceiveLocationFailure(ERROR_CODE_PERMISSION);
      return;
    }

    final FusedLocationProviderClient locationClient = LocationServices.getFusedLocationProviderClient(context);
    final CancellableRunnable[] timeout = new CancellableRunnable[1];
    /*final LocationListener listener = new LocationListener() {
      @Override
      public void onLocationChanged (Location location) {
        timeout[0].cancel();
        if (!signal[0]) {
          signal[0] = true;
          onReceiveLocation(location);
        }
      }
    };*/
    final com.google.android.gms.location.LocationCallback callback = new com.google.android.gms.location.LocationCallback() {
      @Override
      public void onLocationResult (LocationResult locationResult) {
        timeout[0].cancel();
        if (!signal[0]) {
          signal[0] = true;
          onReceiveLocation(locationResult.getLastLocation());
        }
        try { locationClient.removeLocationUpdates(this); } catch (Throwable ignored) { }
      }

      @Override
      public void onLocationAvailability (LocationAvailability locationAvailability) {
        if (!locationAvailability.isLocationAvailable()) {
          timeout[0].cancel();
          if (!signal[0]) {
            signal[0] = true;
            onReceiveLocationFailure(ERROR_CODE_PERMISSION);
          }
          try { locationClient.removeLocationUpdates(this); } catch (Throwable ignored) { }
        }
      }
    };
    timeout[0] = new CancellableRunnable() {
      @Override
      public void act () {
        if (!signal[0]) {
          signal[0] = true;
          try { locationClient.removeLocationUpdates(callback); } catch (Throwable ignored) { }
          Location location = null;
          try {
            location = locationClient.getLastLocation().getResult();
          } catch (SecurityException ignored) { }
            catch (Throwable t) {
            Log.w("getLastLocation error", t);
          }
          if (location == null && allowCached) {
            location = U.getLastKnownLocation(context, false);
          }
          if (location != null) {
            onReceiveLocation(location);
          } else {
            onReceiveLocationFailure(ERROR_CODE_TIMEOUT);
          }
        }
      }
    };
    timeout[0].removeOnCancel(UI.getAppHandler());
    if (this.timeout != -1) {
      UI.post(timeout[0], this.timeout);
    }
    try {
      LocationRequest request = LocationRequest.create()
        .setPriority(UI.isResumed() ? LocationRequest.PRIORITY_HIGH_ACCURACY : LocationRequest.PRIORITY_BALANCED_POWER_ACCURACY)
        .setNumUpdates(1)
        .setMaxWaitTime(5000);
      if (this.timeout != -1) {
        request.setExpirationDuration(this.timeout);
      }
      // The call itself does not throw when the services reject it, only its task fails.
      locationClient.requestLocationUpdates(request, callback, Looper.getMainLooper()).addOnFailureListener(t ->
        retryViaManager(signal, timeout[0])
      );
    } catch (Throwable t) {
      retryViaManager(signal, timeout[0]);
    }
  }

  private void retryViaManager (final boolean[] signal, CancellableRunnable timeout) {
    timeout.cancel();
    if (signal[0]) {
      return;
    }
    signal[0] = true;
    boolean[] newSignal = new boolean[1];
    this.lastSignal = newSignal;
    receiveLocationViaManager(newSignal);
  }

  private boolean isLocationEnabled () {
    try {
      LocationManager manager = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
      return manager != null && (manager.isProviderEnabled(LocationManager.GPS_PROVIDER) || manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER));
    } catch (Throwable t) {
      Log.w("Cannot check location providers", t);
      return false;
    }
  }

  private void receiveLocationViaManager (final boolean[] signal) {
    if (signal[0]) {
      return;
    }
    if (checkLocationPermissions(context, needBackground) != PackageManager.PERMISSION_GRANTED) {
      onReceiveLocationFailure(ERROR_CODE_PERMISSION);
      return;
    }

    final LocationManager manager = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
    if (manager == null) {
      postManagerFailure(signal, ERROR_CODE_UNKNOWN);
      return;
    }
    final CancellableRunnable[] timeout = new CancellableRunnable[1];
    final Runnable[] stopRequest = new Runnable[1];
    final android.location.LocationListener listener = new android.location.LocationListener() {
      @Override
      public void onLocationChanged (@NonNull Location location) {
        stopRequest[0].run();
        if (!signal[0]) {
          signal[0] = true;
          onReceiveLocation(location);
        }
      }

      // Abstract before Android 11.

      @Override
      public void onStatusChanged (String provider, int status, Bundle extras) { }

      @Override
      public void onProviderEnabled (@NonNull String provider) { }

      @Override
      public void onProviderDisabled (@NonNull String provider) { }
    };
    timeout[0] = new CancellableRunnable() {
      @Override
      public void act () {
        stopRequest[0].run();
        if (!signal[0]) {
          signal[0] = true;
          Location location = allowCached ? U.getLastKnownLocation(context, true) : null;
          if (location != null) {
            onReceiveLocation(location);
          } else {
            onReceiveLocationFailure(ERROR_CODE_TIMEOUT);
          }
        }
      }
    };
    timeout[0].removeOnCancel(UI.getAppHandler());
    stopRequest[0] = () -> {
      timeout[0].cancel();
      try {
        manager.removeUpdates(listener);
      } catch (Throwable t) {
        Log.e("LocationManager.removeUpdates failed. Probable resource leak", t);
      }
    };

    // Not every device has both providers.
    boolean isRequested = false, isEnabled = false, isDenied = false;
    for (String provider : new String[] {LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER}) {
      try {
        manager.requestLocationUpdates(provider, 1, 0, listener, Looper.getMainLooper()); // The caller's thread may have no looper
        isRequested = true;
        isEnabled |= manager.isProviderEnabled(provider);
      } catch (SecurityException ignored) {
        isDenied = true;
      } catch (Throwable t) {
        Log.w("Cannot request location from %s", t, provider);
      }
    }
    if (!isRequested) {
      postManagerFailure(signal, isDenied ? ERROR_CODE_PERMISSION : ERROR_CODE_UNKNOWN);
      return;
    }
    managerRequest = stopRequest[0];
    UI.post(timeout[0], !isEnabled ? 0 : this.timeout != -1 ? this.timeout : MANAGER_TIMEOUT);
  }

  // Later, because the caller may be waiting for this helper to be returned.
  private void postManagerFailure (final boolean[] signal, int errorCode) {
    UI.post(() -> {
      if (!signal[0]) {
        signal[0] = true;
        onReceiveLocationFailure(errorCode);
      }
    });
  }

  // Requests without a time limit: GPS alone may never answer indoors.
  private static final long MANAGER_TIMEOUT = 15000l;

  private @Nullable Runnable managerRequest; // Stops it

  private void stopManagerRequest () {
    if (managerRequest != null) {
      managerRequest.run();
      managerRequest = null;
    }
  }

  private void onReceiveLocation (@Nullable Location location) {
    Log.v("Location successfully received");
    if (arg != null) {
      if (location != null) {
        double latitude = location.getLatitude();
        double longitude = location.getLongitude();
        float accuracy = location.getAccuracy();
        Settings.instance().saveLastKnownLocation(latitude, longitude, accuracy);
        listener.onLocationResult(this, arg, location);
      } else {
        listener.onLocationResult(this, arg, null);
      }
    }
  }

  private void onReceiveLocationFailure (int code) {
    Log.v("Location receive failure, code: %d", code);
    if (arg != null) {
      Location savedLocation = allowCached ? getLastKnownLocation(context, false) : null;
      listener.onLocationRequestFailed(this, code, arg, savedLocation);
    }
  }

  private static final long MAX_CACHED_AGE = 10l * 60l * 1000l;

  /** A request that times out may return a location from any time since the last restart. This one can be used as the current location. */
  public static boolean isRecent (@NonNull Location location) {
    return SystemClock.elapsedRealtime() - timeOf(location) < MAX_CACHED_AGE;
  }

  /** Milliseconds since boot: GPS brings its own clock, which can differ from the one of the phone. */
  public static long timeOf (@NonNull Location location) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.JELLY_BEAN_MR1) {
      return location.getElapsedRealtimeNanos() / 1000000l;
    }
    return SystemClock.elapsedRealtime() - Math.max(0, System.currentTimeMillis() - location.getTime());
  }

  public static Location getLastKnownLocation (Context context, boolean allowGoogleClient) {
    if (allowGoogleClient) {
      // TODO final FusedLocationProviderClient locationClient = LocationServices.getFusedLocationProviderClient(context);
    }
    Settings.LastLocation lastLocation = Settings.instance().getLastKnownLocation();
    if (lastLocation != null) {
      Location location = new Location("network");
      location.setLatitude(lastLocation.latitude);
      location.setLongitude(lastLocation.longitude);
      location.setAccuracy(lastLocation.zoomOrAccuracy);
      return location;
    }
    return null;
  }

  public void destroy () {
    stopManagerRequest();
    if (client != null) {
      try { client.disconnect(); } catch (Throwable ignored) { }
      client = null;
    }
  }
}

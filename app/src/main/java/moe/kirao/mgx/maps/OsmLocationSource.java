package moe.kirao.mgx.maps;

import android.annotation.SuppressLint;
import android.content.Context;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.location.LocationRequest;
import android.os.Build;
import android.os.Bundle;
import android.os.Looper;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.helper.LocationHelper;

import java.util.ArrayList;
import java.util.List;

import me.vkryl.core.lambda.RunnableData;

/** Continuous updates of the current location without Google Play services. */
public final class OsmLocationSource implements LocationListener {
  private static final long UPDATE_INTERVAL = 1000l;

  private final Context context;
  private final @Nullable LocationManager manager;
  private final RunnableData<Location> callback;
  private boolean isStarted;
  private @Nullable Location lastLocation;

  OsmLocationSource (Context context, RunnableData<Location> callback) {
    this.context = context.getApplicationContext();
    this.manager = (LocationManager) this.context.getSystemService(Context.LOCATION_SERVICE);
    this.callback = callback;
  }

  private static List<String> findProviders (LocationManager manager) {
    List<String> available = manager.getAllProviders();
    List<String> result = new ArrayList<>(2);
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && available.contains(LocationManager.FUSED_PROVIDER)) {
      result.add(LocationManager.FUSED_PROVIDER);
      return result;
    }
    for (String provider : new String[] {LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER}) {
      if (available.contains(provider)) {
        result.add(provider);
      }
    }
    return result;
  }

  /** The current location, if the phone already knows it. */
  @SuppressLint("MissingPermission")
  public static @Nullable Location findRecent (Context context) {
    LocationManager manager = (LocationManager) context.getSystemService(Context.LOCATION_SERVICE);
    Location result = null;
    if (manager != null) {
      for (String provider : findProviders(manager)) {
        try {
          Location location = manager.getLastKnownLocation(provider);
          if (location != null && LocationHelper.isRecent(location) && isBetter(result, location)) {
            result = location;
          }
        } catch (Throwable t) {
          Log.w("Cannot read the last location of %s", t, provider);
        }
      }
    }
    return result;
  }

  @SuppressLint("MissingPermission")
  void start () {
    if (isStarted || manager == null) {
      return;
    }
    isStarted = true;
    for (String provider : findProviders(manager)) {
      try {
        Location cached = manager.getLastKnownLocation(provider);
        if (cached != null && LocationHelper.isRecent(cached)) {
          onLocationChanged(cached);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
          // The fused provider saves power by default and then may not use GPS at all.
          LocationRequest request = new LocationRequest.Builder(UPDATE_INTERVAL).setQuality(LocationRequest.QUALITY_HIGH_ACCURACY).build();
          manager.requestLocationUpdates(provider, request, context.getMainExecutor(), this);
        } else {
          manager.requestLocationUpdates(provider, UPDATE_INTERVAL, 0f, this, Looper.getMainLooper());
        }
      } catch (Throwable t) {
        // No permission, or the provider has just been removed.
        Log.w("Cannot receive location updates from %s", t, provider);
      }
    }
  }

  void stop () {
    if (isStarted && manager != null) {
      isStarted = false;
      try {
        manager.removeUpdates(this);
      } catch (Throwable t) {
        Log.w("Cannot stop location updates", t);
      }
    }
  }

  /** Whether a fix should replace the shown one: GPS and network report independently. */
  static boolean isBetter (long lastTime, float lastAccuracy, long time, float accuracy) {
    long age = time - lastTime;
    if (age < 0) {
      return false;
    }
    return accuracy <= lastAccuracy * 1.5f || age >= 10000l;
  }

  private static boolean isBetter (@Nullable Location lastLocation, Location location) {
    return lastLocation == null || isBetter(LocationHelper.timeOf(lastLocation), accuracyOf(lastLocation), LocationHelper.timeOf(location), accuracyOf(location));
  }

  private static float accuracyOf (Location location) {
    return location.hasAccuracy() ? location.getAccuracy() : 1000f;
  }

  @Override
  public void onLocationChanged (@NonNull Location location) {
    if (!isStarted) {
      return;
    }
    if (isBetter(lastLocation, location)) {
      lastLocation = location;
      callback.runWithData(location);
    }
  }

  // Abstract before Android 11.

  @Override
  public void onStatusChanged (String provider, int status, Bundle extras) { }

  @Override
  public void onProviderEnabled (@NonNull String provider) { }

  @Override
  public void onProviderDisabled (@NonNull String provider) { }
}

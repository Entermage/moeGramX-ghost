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
 * File created on 21/10/2016
 */
package org.thunderdog.challegram.component.attach;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationManager;
import android.os.Build;

import androidx.annotation.Nullable;

import org.drinkless.tdlib.TdApi;
import org.thunderdog.challegram.Log;
import org.thunderdog.challegram.telegram.Tdlib;
import org.thunderdog.challegram.unsorted.AppContext;

import java.util.ArrayList;
import java.util.List;

import moe.kirao.mgx.maps.PlaceSearch;

public class MediaLocationFinder {
  private static MediaLocationFinder instance;

  public static MediaLocationFinder instance () {
    if (instance == null) {
      instance = new MediaLocationFinder();
    }
    return instance;
  }

  private final LocationManager manager;

  private MediaLocationFinder () {
    LocationManager manager = null;
    try {
      manager = (LocationManager) AppContext.get().getSystemService(Context.LOCATION_SERVICE);
    } catch (Throwable t) {
      Log.e("LocationService is unavailable", t);
    }
    this.manager = manager;
  }

  public Location getLastKnownLocation () {
    if (manager == null) {
      return null;
    }
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && AppContext.get().checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
      return null;
    }
    List<String> providers = manager.getProviders(true);
    for (int i = providers.size() - 1; i >= 0; i--) {
      Location location = manager.getLastKnownLocation(providers.get(i));
      if (location != null) {
        return new Location(location);
      }
    }
    return null;
  }

  /** @param q null for places around the location */
  public static PlaceSearch.Request findNearbyPlaces (Tdlib tdlib, Location location, @Nullable String q, Callback callback) {
    return PlaceSearch.find(location.getLatitude(), location.getLongitude(), q, (request, places) -> {
      if (places == null) {
        callback.onNearbyPlacesErrorLoading(request, location);
        return;
      }
      TdApi.Location center = new TdApi.Location(location.getLatitude(), location.getLongitude(), location.getAccuracy());
      List<MediaLocationData> list = new ArrayList<>(places.size());
      for (PlaceSearch.Place place : places) {
        TdApi.Location position = new TdApi.Location(place.latitude, place.longitude, 0);
        list.add(new MediaLocationData(tdlib, new TdApi.Venue(position, place.title, place.address, "", place.id, ""), center));
      }
      callback.onNearbyPlacesLoaded(request, location, list);
    });
  }

  public interface Callback {
    void onNearbyPlacesLoaded (PlaceSearch.Request call, Location location, List<MediaLocationData> result);
    void onNearbyPlacesErrorLoading (PlaceSearch.Request call, Location location);
  }
}

package moe.kirao.mgx.maps;

import android.content.Context;
import android.graphics.drawable.Drawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

import org.osmdroid.tileprovider.MapTileProviderBasic;
import org.osmdroid.tileprovider.MapTileRequestState;
import org.osmdroid.tileprovider.modules.CantContinueException;
import org.osmdroid.tileprovider.modules.IFilesystemCache;
import org.osmdroid.tileprovider.modules.INetworkAvailablityCheck;
import org.osmdroid.tileprovider.modules.MapTileDownloader;
import org.osmdroid.tileprovider.modules.TileDownloader;
import org.osmdroid.tileprovider.tilesource.BitmapTileSourceBase;
import org.osmdroid.tileprovider.tilesource.ITileSource;
import org.osmdroid.tileprovider.tilesource.OnlineTileSourceBase;
import org.osmdroid.tileprovider.tilesource.TileSourceFactory;
import org.osmdroid.tileprovider.util.StreamUtils;
import org.thunderdog.challegram.Log;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Collections;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Tiles of openstreetmap.org. Behaves better than the provider of osmdroid when a tile does not come. That one asks for it
 * again in each frame, and draws the next frame because of that; has no timeouts, although two stalled connections block
 * all maps of the application; and downloads a tile without end when it cannot be saved.
 */
final class OsmTileProvider extends MapTileProviderBasic {
  private static final int TIMEOUT_MS = 15000;
  private static final long RETRY_DELAY_MS = 10000;

  // Until the next retry the map shows what it has for them: an old tile or an enlarged one.
  private final Set<Long> failedTiles = Collections.newSetFromMap(new ConcurrentHashMap<>());
  private final AtomicBoolean isRetryPosted = new AtomicBoolean();
  private final Handler handler = new Handler(Looper.getMainLooper());
  private final Runnable retry = this::retry;
  private volatile boolean isDetached;

  OsmTileProvider (Context context) {
    super(context.getApplicationContext(), TileSourceFactory.MAPNIK);
  }

  @Override
  protected MapTileDownloader createDownloaderProvider (INetworkAvailablityCheck networkCheck, ITileSource tileSource) {
    // Called by the constructor above: the fields of this class are not set yet.
    MapTileDownloader downloader = super.createDownloaderProvider(networkCheck, tileSource);
    downloader.setTileDownloader(new Downloader());
    return downloader;
  }

  @Override
  public void mapTileRequestFailed (MapTileRequestState state) {
    // Called for each source of tiles. The download is the last one.
    if (state.getCurrentProvider().getUsesDataConnection() && !isDetached) {
      failedTiles.add(state.getMapTile());
      if (isRetryPosted.compareAndSet(false, true)) {
        handler.postDelayed(retry, RETRY_DELAY_MS);
      }
    }
    super.mapTileRequestFailed(state);
  }

  @Override
  protected boolean isDowngradedMode (long tile) {
    return failedTiles.contains(tile) || super.isDowngradedMode(tile);
  }

  private void retry () {
    isRetryPosted.set(false);
    failedTiles.clear();
    // Draws the map, which asks for the tiles it needs. How often one is really downloaded is limited by osmdroid.
    for (Handler view : getTileRequestCompleteHandlers()) {
      if (view != null) {
        view.sendEmptyMessage(MAPTILE_SUCCESS_ID);
      }
    }
  }

  @Override
  public void detach () {
    isDetached = true;
    handler.removeCallbacks(retry);
    super.detach();
  }

  private static final class Downloader extends TileDownloader {
    @Override
    public Drawable downloadTile (long tile, int redirectCount, String url, IFilesystemCache cache, OnlineTileSourceBase source) throws CantContinueException {
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.KITKAT_WATCH) {
        return super.downloadTile(tile, redirectCount, url, cache, source); // Turns on TLS 1.2
      }
      HttpURLConnection connection = null;
      try {
        connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(TIMEOUT_MS);
        connection.setReadTimeout(TIMEOUT_MS);
        connection.setRequestProperty("User-Agent", MapApps.userAgent());
        int code = connection.getResponseCode();
        if (code != HttpURLConnection.HTTP_OK) {
          throw new IOException("HTTP " + code);
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (InputStream in = connection.getInputStream()) {
          StreamUtils.copy(in, out);
        }
        byte[] data = out.toByteArray();
        Drawable result = source.getDrawable(new ByteArrayInputStream(data));
        if (result == null) {
          throw new IOException("Not an image"); // The page of a Wi-Fi login, for example
        }
        long expires = source.getTileSourcePolicy().computeExpirationTime(connection, System.currentTimeMillis());
        cache.saveFile(source, tile, new ByteArrayInputStream(data), expires);
        // The map takes the tile from the cache. saveFile returns false in any case.
        Long savedExpires = cache.getExpirationTimestamp(source, tile);
        if (savedExpires == null || savedExpires != expires) {
          throw new IOException("Not saved");
        }
        return result;
      } catch (BitmapTileSourceBase.LowMemoryException e) {
        throw new CantContinueException(e);
      } catch (Throwable t) {
        // Not the address: it tells which place is viewed.
        Log.i("Unable to load a map tile: %s", t instanceof IOException && t.getClass() == IOException.class ? t.getMessage() : t.getClass().getSimpleName());
        return null;
      } finally {
        if (connection != null) {
          connection.disconnect();
        }
      }
    }
  }
}

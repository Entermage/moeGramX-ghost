package moe.kirao.mgx.maps;

/** The smallest area around some points, also when they lie on both sides of the 180° meridian. */
public final class MapBounds {
  private static final double EARTH_RADIUS = 6366198;

  private double south = Double.POSITIVE_INFINITY, north = Double.NEGATIVE_INFINITY;
  private double west = Double.NaN, east = Double.NaN;

  public boolean isEmpty () {
    return Double.isNaN(west);
  }

  public MapBounds include (double latitude, double longitude) {
    south = Math.min(south, latitude);
    north = Math.max(north, latitude);
    longitude = normalize(longitude);
    if (isEmpty()) {
      west = east = longitude;
    } else if (!containsLongitude(longitude)) {
      // Extend to the nearest side.
      if (distanceEast(longitude, west) < distanceEast(east, longitude)) {
        west = longitude;
      } else {
        east = longitude;
      }
    }
    return this;
  }

  /** Makes the area at least {@code 2 * meters} wide and high around its center. */
  public MapBounds includeAround (double meters) {
    double latitude = centerLatitude();
    double longitude = centerLongitude();
    double latitudeSpan = Math.toDegrees(meters / EARTH_RADIUS);
    double longitudeSpan = Math.min(90d, Math.toDegrees(meters / (Math.max(.01, Math.cos(Math.toRadians(latitude))) * EARTH_RADIUS)));
    include(latitude - latitudeSpan, longitude - longitudeSpan);
    include(latitude + latitudeSpan, longitude + longitudeSpan);
    return this;
  }

  private boolean containsLongitude (double longitude) {
    return west <= east ? west <= longitude && longitude <= east : west <= longitude || longitude <= east;
  }

  /** How far east one has to go from the first longitude to the second one. */
  private static double distanceEast (double from, double to) {
    return (to - from + 360d) % 360d;
  }

  private static double normalize (double longitude) {
    double result = ((longitude + 180d) % 360d + 360d) % 360d - 180d;
    return result == -180d && longitude > 0 ? 180d : result;
  }

  public double south () {
    return south;
  }

  public double north () {
    return north;
  }

  public double west () {
    return west;
  }

  public double east () {
    return east;
  }

  public double centerLatitude () {
    return (south + north) / 2d;
  }

  public double centerLongitude () {
    return normalize(west + distanceEast(west, east) / 2d);
  }
}

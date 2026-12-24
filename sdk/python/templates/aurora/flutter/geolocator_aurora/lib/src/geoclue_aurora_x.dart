// SPDX-FileCopyrightText: Copyright 2024-2026 Open Mobile Platform LLC <community@omp.ru>
// Copyright (c) 2024 Alexander Syrykh. All rights reserved.
// SPDX-License-Identifier: BSD-3-Clause

import 'dart:developer' as developer;

import 'package:geoclue_aurora/geoclue_aurora.dart';
import 'package:geolocator_platform_interface/geolocator_platform_interface.dart';

extension GeoClueLocationAccuracyStatus on GeoClueAccuracyLevel {
  LocationAccuracyStatus toStatus() {
    if (this == GeoClueAccuracyLevel.none) {
      return LocationAccuracyStatus.unknown;
    }
    if (this == GeoClueAccuracyLevel.detailed) {
      return LocationAccuracyStatus.precise;
    }
    return LocationAccuracyStatus.reduced;
  }
}

/// Extension for validating numeric values
extension CoordinateValidation on double {
  /// Checks whether the value is a valid finite number
  bool isNumber() => !isNaN && !isInfinite;
}

extension GeoClueLocationX on GeoClueLocation {
  /// Checks whether the (0, 0) fix should be treated as valid
  /// Coordinates at (0, 0) lie in the Gulf of Guinea and virtually never represent a real fix
  bool isZeroPosition() {
    return latitude == 0.0 && longitude == 0.0;
  }

  /// Checks whether both coordinates are valid
  bool hasValidCoordinates() {
    // Ensure the coordinates are finite numbers
    if (!latitude.isNumber() || !longitude.isNumber()) {
      return false;
    }

    // Handle the special case of (0, 0), which is almost always invalid
    // The point (0, 0) sits in the Gulf of Guinea off Africa, so it's unlikely to be real
    if (isZeroPosition()) {
      developer.log(
        'Coordinates at (0, 0): can\'t  get valid coordinates',
        name: 'geolocator_aurora',
      );
      return false;
    }

    return true;
  }

  Position toPosition(double? speed, double? direction) {
    return Position(
      accuracy: accuracy,
      altitude: altitude ?? 0,
      altitudeAccuracy: 0,
      heading: direction ?? 0,
      headingAccuracy: 0,
      latitude: latitude,
      longitude: longitude,
      timestamp: timestamp ?? DateTime.now(),
      speed: speed ?? 0,
      speedAccuracy: 0,
    );
  }
}

extension PositionX on Position {
  /// Checks whether the (0, 0) fix should be treated as valid
  /// Coordinates at (0, 0) lie in the Gulf of Guinea and virtually never represent a real fix
  bool isZeroPosition() {
    return latitude == 0.0 && longitude == 0.0;
  }

  /// Returns a new `Position` with the provided motion data while keeping all other fields.
  Position withMotion(double heading, double speed) {
    return Position(
      latitude: latitude,
      longitude: longitude,
      timestamp: timestamp,
      accuracy: accuracy,
      altitude: altitude,
      heading: heading,
      headingAccuracy: headingAccuracy,
      speed: speed,
      speedAccuracy: speedAccuracy,
      altitudeAccuracy: altitudeAccuracy,
    );
  }

  /// Returns a new `Position` with updated motion data and current timestamp while keeping all other fields.
  Position withUpdatedMotionAndTimestamp(double heading, double speed) {
    return Position(
      latitude: latitude,
      longitude: longitude,
      timestamp: DateTime.now(),
      accuracy: accuracy,
      altitude: altitude,
      heading: heading,
      headingAccuracy: headingAccuracy,
      speed: speed,
      speedAccuracy: speedAccuracy,
      altitudeAccuracy: altitudeAccuracy,
    );
  }

  /// Returns a new `Position` with updated motion data, timestamp, and location-specific accuracy fields.
  Position withUpdatedMotionAndLocationAccuracy(
    double heading,
    double speed,
    double accuracy,
    double? altitude,
    double speedAccuracy,
    double altitudeAccuracy,
    double headingAccuracy,
  ) {
    return Position(
      latitude: latitude,
      longitude: longitude,
      timestamp: DateTime.now(),
      accuracy: accuracy,
      altitude: altitude ?? this.altitude,
      heading: heading,
      headingAccuracy: headingAccuracy,
      speed: speed,
      speedAccuracy: speedAccuracy,
      altitudeAccuracy: altitudeAccuracy,
    );
  }
}

extension GeoClueLocationAccuracy on LocationAccuracy? {
  GeoClueAccuracyLevel toGeoClueAccuracyLevel() {
    switch (this) {
      case null:
        return GeoClueAccuracyLevel.none;
      case LocationAccuracy.reduced:
      case LocationAccuracy.lowest:
        return GeoClueAccuracyLevel.country;
      case LocationAccuracy.low:
        return GeoClueAccuracyLevel.region;
      case LocationAccuracy.medium:
        return GeoClueAccuracyLevel.locality;
      case LocationAccuracy.high:
        return GeoClueAccuracyLevel.postalcode;
      case LocationAccuracy.best:
        return GeoClueAccuracyLevel.street;
      case LocationAccuracy.bestForNavigation:
        return GeoClueAccuracyLevel.detailed;
      default:
        return GeoClueAccuracyLevel.none;
    }
  }
}

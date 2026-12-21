// SPDX-FileCopyrightText: Copyright 2024-2026 Open Mobile Platform LLC <community@omp.ru>
// Copyright (c) 2024 Alexander Syrykh. All rights reserved.
// SPDX-License-Identifier: BSD-3-Clause

import 'dart:async';
import 'dart:developer' as developer;
import 'dart:math';
import 'package:dbus/dbus.dart';
import 'geoclue_aurora_x.dart';
import 'package:flutter/services.dart';
import 'package:geoclue_aurora/geoclue_aurora.dart';
import 'package:geolocator_platform_interface/geolocator_platform_interface.dart';

class GeolocatorAurora extends GeolocatorPlatform {
  static Future<void> registerWith({
    GeoClueMaster? geoClueMaster,
    Map<String, String>? platformEnvironment,
  }) async {
    final GeoClueMaster master = geoClueMaster ?? GeoClueMaster();
    GeolocatorPlatform.instance = GeolocatorAurora(master);
  }

  GeolocatorAurora(this._master);

  final GeoClueMaster _master;
  Stream<GeoClueVelocity>? _onVelocityChanged;
  GeoClueVelocity? _velocity;

  /// Last valid speed (m/s)
  double _lastValidSpeed = 0.0;

  /// Last valid direction (degrees)
  double _lastValidDirection = 0.0;

  static const double _earthRadius = 6378137.0;
  final int _allResources = 1023;

  /// Most recent valid position
  Position? _lastValidPosition;

  /// Composite object that stores the latest known position
  Future<Position?> _lastKnown = Future(() => null);

  /// Validates velocity and heading
  /// Updates `_lastValidSpeed` and `_lastValidDirection`
  void _validateVelocity(double speed, double direction) {
    // Update cached speed if the value is valid
    if (speed.isNumber() && speed >= 0) {
      _lastValidSpeed = speed;
    }
    // Update cached direction if the value is valid
    if (direction.isNumber()) {
      _lastValidDirection = direction;
    }
  }

  /// Validates a location fix and returns the last known position when the current fix is invalid.
  Position _validateGeoClueLocation(
    GeoClueLocation location,
    double speed,
    double direction,
  ) {
    // Verify that latitude and longitude are valid numbers
    final bool isLatitudeValid = location.latitude.isNumber();
    final bool isLongitudeValid = location.longitude.isNumber();
    // Treat (0, 0) as an invalid fix given its location in the Gulf of Guinea
    final bool isZeroPosition = location.isZeroPosition();

    // Validate speed and heading
    _validateVelocity(speed, direction);

    if (isLatitudeValid && isLongitudeValid && !isZeroPosition) {
      // If coords are valid, convert to Position and update the cache
      final position = location.toPosition(
        _lastValidSpeed,
        _lastValidDirection,
      );
      _lastValidPosition = position;
      return position;
    } else if (_lastValidPosition != null) {
      // If coords are invalid but we have a cache, reuse it with a fresh timestamp
      // Use the cached position but update location-specific accuracy fields
      return _lastValidPosition!.withUpdatedMotionAndLocationAccuracy(
        _lastValidDirection,
        _lastValidSpeed,
        location.accuracy,
        location.altitude,
        0, // speedAccuracy
        0, // altitudeAccuracy
        0, // headingAccuracy
      );
    }

    // If no cached position exists, use the current coordinates with cached motion data
    return Position(
      accuracy: location.accuracy,
      altitude: location.altitude ?? 0,
      altitudeAccuracy: 0,
      heading: _lastValidDirection,
      headingAccuracy: 0,
      latitude: location.latitude,
      longitude: location.longitude,
      timestamp: location.timestamp ?? DateTime.now(),
      speed: _lastValidSpeed,
      speedAccuracy: 0,
    );
  }

  @override
  Future<LocationPermission> checkPermission() async {
    return LocationPermission.always;
  }

  @override
  Future<LocationPermission> requestPermission() async {
    return LocationPermission.always;
  }

  @override
  Future<bool> openLocationSettings() async {
    return false;
  }

  @override
  Future<Position?> getLastKnownPosition({
    bool forceLocationManager = false,
  }) async {
    return _lastKnown;
  }

  @override
  Future<Position> getCurrentPosition({
    LocationSettings? locationSettings,
  }) async {
    final timeLimit = locationSettings?.timeLimit;
    final currentPosition = _getCurrentPosition(locationSettings);

    if (timeLimit == null) {
      return currentPosition;
    }

    return currentPosition.timeout(
      timeLimit,
      onTimeout: () {
        developer.log(
          'Location request timed out after $timeLimit.',
          name: 'geolocator_aurora',
        );

        if (_lastValidPosition != null) {
          developer.log(
            'Returning cached position after location timeout.',
            name: 'geolocator_aurora',
          );
          return _lastValidPosition!;
        }

        throw TimeoutException('Location request timed out.', timeLimit);
      },
    );
  }

  Future<Position> _getCurrentPosition(
    LocationSettings? locationSettings,
  ) async {
    var speed = 0.0;
    var direction = 0.0;

    try {
      final velocity = await GeoClue.getVelocity(
        master: _master,
        accuracyLevel:
            locationSettings?.accuracy.toGeoClueAccuracyLevel() ??
            GeoClueAccuracyLevel.none,
        allowedResources: _allResources,
      );
      speed = velocity.speed;
      direction = velocity.direction;
    } catch (e) {
      // Use the most recent valid speed and direction
      developer.log(
        'Unable to fetch velocity updates: $e, reusing cached motion values.',
        name: 'geolocator_aurora',
      );
      speed = _lastValidSpeed;
      direction = _lastValidDirection;
    }

    try {
      final location = await GeoClue.getLocation(
        master: _master,
        accuracyLevel:
            locationSettings?.accuracy.toGeoClueAccuracyLevel() ??
            GeoClueAccuracyLevel.none,
        allowedResources: _allResources,
      );

      // Validate the coordinates before returning
      final position = _validateGeoClueLocation(location, speed, direction);
      _lastKnown = Future.value(position);
      return position;
    } catch (e) {
      developer.log('Unable to fetch location: $e', name: 'geolocator_aurora');
      // Return the cached position if one exists
      if (_lastValidPosition != null) {
        developer.log(
          'Returning cached position after location failure.',
          name: 'geolocator_aurora',
        );
        return _lastValidPosition!;
      }
      // Otherwise rethrow the exception
      developer.log(
        'No cached position available, rethrowing.',
        name: 'geolocator_aurora',
      );
      rethrow;
    }
  }

  @override
  Future<LocationAccuracyStatus> getLocationAccuracy() async {
    try {
      final hasClient = await _master.hasMasterClient();
      if (!hasClient) {
        return LocationAccuracyStatus.unknown;
      }

      final accuracyLevel = _master.availableAccuracyLevel;
      return accuracyLevel?.toStatus() ?? LocationAccuracyStatus.unknown;
    } catch (e) {
      return LocationAccuracyStatus.unknown;
    }
  }

  @override
  Stream<Position> getPositionStream({
    LocationSettings? locationSettings,
  }) async* {
    if (_onVelocityChanged == null) {
      _onVelocityChanged = GeoClue.getVelocityUpdates(
        master: _master,
        accuracyLevel: GeoClueAccuracyLevel.country,
        allowedResources: 1023,
      );
      _onVelocityChanged?.listen((data) {
        // Validate and cache valid speed and heading data
        _validateVelocity(data.speed, data.direction);
        _velocity = GeoClueVelocity(
          fields: data.fields,
          timestamp: data.timestamp,
          speed: _lastValidSpeed,
          direction: _lastValidDirection,
          climb: data.climb,
        );
      });
    }

    Stream<Position> positionStream =
        GeoClue.getLocationUpdates(
          master: _master,
          accuracyLevel:
              locationSettings?.accuracy.toGeoClueAccuracyLevel() ??
              GeoClueAccuracyLevel.none,
          allowedResources: _allResources,
        ).map((location) {
          // Use velocity updates when available, otherwise fall back to cached values
          final speed = _velocity?.speed ?? _lastValidSpeed;
          final direction = _velocity?.direction ?? _lastValidDirection;

          // Validate the coordinates before emitting the position
          final position = _validateGeoClueLocation(location, speed, direction);
          _lastKnown = Future.value(position);
          return position;
        });

    final timeLimit = locationSettings?.timeLimit;
    if (timeLimit != null) {
      positionStream = positionStream.timeout(
        timeLimit,
        onTimeout: (sink) {
          sink.addError(
            TimeoutException('Location stream timed out.', timeLimit),
          );
        },
      );
    }

    final distanceFilter = locationSettings?.distanceFilter;
    Position? lastEmittedPosition;

    await for (final position in positionStream) {
      if (_shouldEmitPosition(position, lastEmittedPosition, distanceFilter)) {
        lastEmittedPosition = position;
        yield position;
      }
    }
  }

  bool _shouldEmitPosition(
    Position position,
    Position? lastEmittedPosition,
    int? distanceFilter,
  ) {
    if (lastEmittedPosition == null ||
        distanceFilter == null ||
        distanceFilter <= 0) {
      return true;
    }

    final distance = distanceBetween(
      lastEmittedPosition.latitude,
      lastEmittedPosition.longitude,
      position.latitude,
      position.longitude,
    );

    return distance >= distanceFilter;
  }

  @override
  Future<LocationAccuracyStatus> requestTemporaryFullAccuracy({
    required String purposeKey,
  }) async {
    throw PlatformException(code: "PERMISSION_DENIED");
  }

  @override
  double distanceBetween(
    double startLatitude,
    double startLongitude,
    double endLatitude,
    double endLongitude,
  ) {
    final dLat = _toRadians(endLatitude - startLatitude);
    final dLon = _toRadians(endLongitude - startLongitude);

    final a =
        pow(sin(dLat / 2), 2) +
        pow(sin(dLon / 2), 2) *
            cos(_toRadians(startLatitude)) *
            cos(_toRadians(endLatitude));
    final c = 2 * asin(sqrt(a));

    return _earthRadius * c;
  }

  @override
  double bearingBetween(
    double startLatitude,
    double startLongitude,
    double endLatitude,
    double endLongitude,
  ) {
    final startLongitudeRadians = _toRadians(startLongitude);
    final startLatitudeRadians = _toRadians(startLatitude);
    final endLongitudeRadians = _toRadians(endLongitude);
    final endLatitudeRadians = _toRadians(endLatitude);

    final y =
        sin(endLongitudeRadians - startLongitudeRadians) *
        cos(endLatitudeRadians);
    final x =
        cos(startLatitudeRadians) * sin(endLatitudeRadians) -
        sin(startLatitudeRadians) *
            cos(endLatitudeRadians) *
            cos(endLongitudeRadians - startLongitudeRadians);

    return _toDegrees(atan2(y, x));
  }

  static double _toRadians(double degree) => degree * pi / 180;
  static double _toDegrees(double radians) => radians * 180 / pi;

  @override
  Stream<ServiceStatus> getServiceStatusStream() {
    final controller = StreamController<ServiceStatus>();
    Timer? timer = Timer.periodic(const Duration(seconds: 5), (_) {
      _checkServiceStatus(controller);
    });

    controller.onCancel = () {
      timer.cancel();
      controller.close();
    };

    _checkServiceStatus(controller);

    return controller.stream;
  }

  void _checkServiceStatus(StreamController<ServiceStatus> controller) async {
    try {
      final serviceEnabled = await isLocationServiceEnabled();
      if (!controller.isClosed) {
        controller.add(
          serviceEnabled ? ServiceStatus.enabled : ServiceStatus.disabled,
        );
      }
    } catch (e) {
      if (!controller.isClosed) {
        controller.add(ServiceStatus.disabled);
      }
    }
  }

  @override
  Future<bool> isLocationServiceEnabled() async {
    try {
      final isNewApi = await AuroraVersionService.instance.isNewGeoApi();
      final dbus = isNewApi ? DBusClient.system() : DBusClient.session();
      return await _checkGeoClueOnBus(dbus);
    } catch (e) {
      return false;
    }
  }

  Future<bool> _checkGeoClueOnBus(DBusClient bus) async {
    try {
      final response = await bus.callMethod(
        destination: 'org.freedesktop.DBus',
        path: DBusObjectPath('/org/freedesktop/DBus'),
        interface: 'org.freedesktop.DBus',
        name: 'ListNames',
        values: [],
        replySignature: DBusSignature('as'),
      );

      final names = (response.returnValues[0] as DBusArray).asStringArray();

      return names.any((name) {
        final nameStr = name.trim();
        return nameStr == "org.freedesktop.Geoclue" ||
            nameStr == "org.freedesktop.Geoclue.Master" ||
            nameStr == "org.freedesktop.Geoclue.Providers.Emulator";
      });
    } catch (_) {
      return false;
    }
  }
}

import 'package:collection/collection.dart';
import 'package:flet/flet.dart';
import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

LocationAccuracy? parseLocationAccuracy(String? value,
    [LocationAccuracy? defaultValue]) {
  if (value == null) return defaultValue;
  return LocationAccuracy.values.firstWhereOrNull(
          (e) => e.name.toLowerCase() == value.toLowerCase()) ??
      defaultValue;
}

extension PositionExtension on Position {
  Map<String, dynamic> toMap() => {
        "latitude": latitude,
        "longitude": longitude,
        "speed": speed,
        "altitude": altitude,
        "timestamp": timestamp,
        "accuracy": accuracy,
        "altitude_accuracy": altitudeAccuracy,
        "heading": heading,
        "heading_accuracy": headingAccuracy,
        "speed_accuracy": speedAccuracy,
        "floor": floor,
        "mocked": isMocked,
      };
}

LocationSettings? parseLocationSettings(dynamic value,
    {bool forSingleShot = false, LocationSettings? defaultValue}) {
  if (value == null) return defaultValue;

  var distanceFilter = parseInt(value["distance_filter"], 0)!;
  var accuracy =
      parseLocationAccuracy(value["accuracy"], LocationAccuracy.best)!;
  var timeLimit = parseDuration(value["time_limit"]);
  return LocationSettings(
      accuracy: accuracy,
      distanceFilter: distanceFilter,
      timeLimit: timeLimit);
}

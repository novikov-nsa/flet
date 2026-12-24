# Changelog

## 1.4.0
* Migrated to geolocator 14.0.2.
* Added support for `LocationSettings.timeLimit` and `LocationSettings.distanceFilter`.

## 1.3.1
* Fixed isLocationServiceEnabled() to check both system and session D-Bus buses for GeoClue services, fixing always-disabled status on Aurora OS >= 5.2.0

## 1.3.0
* Added support for flutter 3.35.7

## 1.2.0
* Added support for flutter 3.32.7.

## 1.1.0
* Added support for new GeoClue API in Aurora OS >= 5.2.0
* Implemented factory pattern for API version selection with backward compatibility

## 1.0.0
* Initial plugin implementation with position tracking and provider notifications

// SPDX-FileCopyrightText: Copyright 2023 Open Mobile Platform LLC <community@omp.ru>
// SPDX-License-Identifier: BSD-3-Clause
import 'dart:io';

import 'package:dbus/dbus.dart';
import 'package:flutter/services.dart';
import 'package:path_provider_aurora/ru_omp_deviceinfo_Storages.dart';
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';

/// The aurora implementation of [PathProviderPlatform]
///
/// This class implements the `package:path_provider` functionality for Aurora.
class PathProviderAurora extends PathProviderPlatform {
  final _methodChannel = const MethodChannel('path_provider_aurora');

  /// Registers this class as the default instance of [PathProviderPlatform]
  static void registerWith() {
    PathProviderPlatform.instance = PathProviderAurora();
  }

  /// Path to a directory where the application may place application support files.
  @override
  Future<String?> getApplicationSupportPath() async {
    String? path = await _methodChannel.invokeMethod<String>('getAppDataLocation');
    if (path == null) {
      return null;
    }
    return (await _getApplicationDirectory(path)).path;
  }

  /// Path to a directory where application specific cache data can be stored.
  @override
  Future<String?> getApplicationCachePath() async {
    String? path = await _methodChannel.invokeMethod<String>('getCacheLocation');
    if (path == null) {
      throw UnimplementedError('Failed to get CacheLocation.');
    }
    return (await _getApplicationDirectory(path)).path;
  }

  /// Path to the temporary directory on the device that is not backed up and is
  /// suitable for storing caches of downloaded files.
  ///
  /// TODO: QStandardPaths::TempLocation -> /tmp and is not accessible from the sandbox,
  /// so for now this method will call [getApplicationCachePath] and return its value.
  @override
  Future<String> getTemporaryPath() async {
    String? path = await _methodChannel.invokeMethod<String>('getCacheLocation');
    if (path == null) {
      throw UnimplementedError('Failed to get TemporaryLocation.');
    }
    return (await _getApplicationDirectory(path)).path;
  }

  /// Path to a directory where the application may place data that is
  /// user-generated, or that cannot otherwise be recreated by your application.
  @override
  Future<String> getApplicationDocumentsPath() async {
    String? path = await _methodChannel.invokeMethod<String>('getDocumentsLocation');
    if (path == null) {
      throw UnimplementedError('Failed to get DocumentsLocation.');
    }
    return path;
  }

  /// Path to the directory where downloaded files can be stored.
  /// This is typically only relevant on desktop operating systems.
  @override
  Future<String> getDownloadsPath() async {
    String? path = await _methodChannel.invokeMethod<String>('getDownloadLocation');
    if (path == null) {
      throw UnimplementedError('Failed to get DownloadLocation.');
    }
    return path;
  }

  static Future<List<Map<String, DBusValue>>> _readStorages() async {
    final DBusClient client = DBusClient.system();
    final RuOmpDeviceinfoStorages dbusObject = RuOmpDeviceinfoStorages(
      client,
      'ru.omp.deviceinfo',
      DBusObjectPath('/ru/omp/deviceinfo/Storages'),
    );

    final List<Map<String, DBusValue>> storages = [];
    try {
      storages.addAll(await dbusObject.callgetExternalStorageDrivesInfo());
    } catch (e) {
      throw Exception('Could not call getExternalStorageDrivesInfo(): $e');
    }

    return(storages);
  }

  static const String _driveTypeSD = 'SD';

  Iterable<String> iterateMountPoints(List<Map<String, DBusValue>> storages) sync* {
    for (final storage in storages) {
      final partitionsInfo = storage['partitionsInfo'];
      if (partitionsInfo == null || partitionsInfo is! DBusArray) {
        continue;
      }

      for (final child in partitionsInfo.children) {
        if (child is! DBusVariant || child.value is! DBusDict) {
          continue;
        }

        final DBusValue? mountPointValue = (child.value as DBusDict).children[const DBusString('mountPoint')];
        if (mountPointValue != null && mountPointValue is DBusVariant) {
          final String mountPath = mountPointValue.value.asString();
          if (Directory(mountPath).existsSync()) {
            yield mountPath;
          }
        }
      }
    }
  }

  @override
  // Returns first mount point of a connected SD-card. The `type` parameter is ignored.
  Future<String?> getExternalStoragePath() async {
    final List<Map<String, DBusValue>> storages = await _readStorages();
    storages.removeWhere((storage) {
      final DBusValue? driveType = storage['driveType'];
      return driveType is! DBusString || driveType.asString() != _driveTypeSD;
    });

    return iterateMountPoints(storages).firstOrNull;
  }

  /// Returns paths to Media folders if the `type` is specified.
  /// Returns mount points of external drives otherwise.
  @override
  Future<List<String>?> getExternalStoragePaths({StorageDirectory? type}) async {
    if (type == null) {
      final List<Map<String, DBusValue>> storages = await _readStorages();
      return List.from(iterateMountPoints(storages));
    }

    switch (type) {
      case StorageDirectory.pictures:
        return [await _methodChannel.invokeMethod<String>('getPicturesLocation')].whereType<String>().toList();
      case StorageDirectory.music:
        return [await _methodChannel.invokeMethod<String>('getMusicLocation')].whereType<String>().toList();
      case StorageDirectory.movies:
        return [await _methodChannel.invokeMethod<String>('getMoviesLocation')].whereType<String>().toList();
      default:
        throw UnsupportedError('Type $type is not supported.');
    }
  }

  @override
  Future<String?> getLibraryPath() async {
  String? path = await _methodChannel.invokeMethod<String>('getLibraryLocation');
    if (path == null) {
      throw UnimplementedError('Failed to get Library Path.');
    }
    return path;
  }

  /// Create application directory if not exist
  Future<Directory> _getApplicationDirectory(String path) async {
    final directory = Directory(path);
    if (!await directory.exists()) {
      directory.create(recursive: true);
    }
    return directory;
  }
}

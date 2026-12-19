// This file was generated using the following command and may be overwritten.
// dart-dbus generate-remote-object ru.omp.deviceinfo.Storages.xml

import 'package:dbus/dbus.dart';

class RuOmpDeviceinfoStorages extends DBusRemoteObject {
  /// Stream of ru.omp.deviceinfo.Storages.externalDriveChanged signals.
  RuOmpDeviceinfoStorages(DBusClient client, String destination, DBusObjectPath path) : super(client, name: destination, path: path);

  /// Invokes ru.omp.deviceinfo.Storages.getExternalStorageDrivesInfo()
  Future<List<Map<String, DBusValue>>> callgetExternalStorageDrivesInfo({bool noAutoStart = false, bool allowInteractiveAuthorization = false}) async {
    var result = await callMethod('ru.omp.deviceinfo.Storages', 'getExternalStorageDrivesInfo', [], replySignature: DBusSignature('aa{sv}'), noAutoStart: noAutoStart, allowInteractiveAuthorization: allowInteractiveAuthorization);
    return (result.returnValues[0] as DBusArray).children.map((child) => (child as DBusDict).children.map((key, value) => MapEntry((key as DBusString).value, (value as DBusVariant).value))).toList();
  }
}

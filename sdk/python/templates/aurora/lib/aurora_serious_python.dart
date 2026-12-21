import 'dart:ffi';
import 'dart:io';

import 'package:ffi/ffi.dart';
import 'package:path/path.dart' as p;
import 'package:serious_python_platform_interface/serious_python_platform_interface.dart';

void _preloadGlobalLibrary(String path) {
  final dlopen = DynamicLibrary.process().lookupFunction<
      Pointer<Void> Function(Pointer<Utf8>, Int32),
      Pointer<Void> Function(Pointer<Utf8>, int)>('dlopen');
  final cPath = path.toNativeUtf8();
  try {
    final handle = dlopen(cPath, 0x2 | 0x100); // RTLD_NOW | RTLD_GLOBAL
    if (handle == nullptr) {
      throw StateError('dlopen failed for $path');
    }
  } finally {
    malloc.free(cPath);
  }
}

/// Aurora's application payload lives under /usr/share/<bundle-id>, with
/// native libraries in `lib/`, while the executable itself is in /usr/bin.
///
/// The stock Linux implementation of serious_python looks next to the
/// executable only. This implementation uses the Aurora bundle directory and
/// also keeps a path-based fallback for `flutter run` development builds.
class SeriousPythonAurora extends SeriousPythonPlatform {
  SeriousPythonAurora(this.bundleId);

  final String bundleId;

  static void registerWith(String bundleId) {
    final instance = SeriousPythonAurora(bundleId);
    String libDir;
    try {
      libDir = p.join(instance._resolveBundleDir(), 'lib');
    } catch (_) {
      libDir = p.join('/usr/share', bundleId, 'lib');
    }
    final utilPath = p.join(libDir, 'libutil.so.1');
    if (File(utilPath).existsSync()) {
      _preloadGlobalLibrary(utilPath);
    }
    final pythonPath = p.join(libDir, 'libpython3.12.so.1.0');
    if (File(pythonPath).existsSync()) {
      _preloadGlobalLibrary(pythonPath);
    }
    final bridgePath = p.join(libDir, 'libdart_bridge.so');
    if (File(bridgePath).existsSync()) {
      DartBridge.open(bridgePath);
    }
    SeriousPythonPlatform.instance = instance;
  }

  String _resolveBundleDir() {
    final exeDir = p.dirname(Platform.resolvedExecutable);
    final candidates = <String>[
      p.join('/usr/share', bundleId),
      exeDir,
      p.join(exeDir, 'data'),
      p.join(p.dirname(exeDir), 'data'),
      p.join(p.dirname(exeDir), 'share', bundleId),
    ];
    for (final candidate in candidates) {
      if (File(p.join(candidate, 'lib', 'libdart_bridge.so')).existsSync() &&
          Directory(p.join(candidate, 'python3.12')).existsSync()) {
        return candidate;
      }
    }
    throw StateError(
      'serious_python: Aurora payload directory not found for $bundleId',
    );
  }

  @override
  Future<String> prepareApp() async {
    return p.join(_resolveBundleDir(), 'app');
  }

  @override
  Future<String?> run(
    String appPath, {
    String? script,
    List<String>? modulePaths,
    Map<String, String>? environmentVariables,
    bool? sync,
  }) async {
    final bundleDir = _resolveBundleDir();
    final appDir = p.dirname(appPath);
    final stdlibDir = p.join(bundleDir, 'python3.12');

    final pythonPaths = <String>[
      ...?modulePaths,
      appDir,
      p.join(appDir, '__pypackages__'),
      p.join(bundleDir, 'site-packages'),
      stdlibDir,
      p.join(stdlibDir, 'lib-dynload'),
    ];

    final env = <String, String>{
      'PYTHONDONTWRITEBYTECODE': '1',
      'PYTHONNOUSERSITE': '1',
      'PYTHONUNBUFFERED': '1',
      'LC_CTYPE': 'UTF-8',
      'PYTHONHOME': bundleDir,
      'PYTHONPATH': pythonPaths.join(':'),
      ...?environmentVariables,
    };

    final rc = runPython(
      bridge: DartBridge.instance,
      appPath: script == null ? appPath : null,
      script: script,
      modulePaths: pythonPaths,
      environmentVariables: env,
      sync: sync ?? false,
    );

    return rc != 0 ? 'Python exited with code $rc' : null;
  }
}

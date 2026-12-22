# Aurora OS target for Flet (local fork of v1.0.5)

This checkout is Flet v1.0.5 plus an implementation of the `aurora` build
target. It was created for building Flet apps for Aurora OS without copying
the Python app/runtime by hand.

## Usage

```bash
cd /Users/snovikov/AuroraOS/projects/shoppingnotepad
export PATH="$HOME/.local/bin:$PATH"
/Users/snovikov/AuroraOS/.venvs/flet/bin/flet build aurora
```

`flet` and `flet-cli` from this repository are installed editable in
`/Users/snovikov/AuroraOS/.venvs/flet`. After activating that venv, the
command is simply:

```bash
source /Users/snovikov/AuroraOS/.venvs/flet/bin/activate
flet build aurora
```

## Install into a project venv

Use both Python packages from this repository: `flet` (the Python SDK) and
`flet-cli` (the `flet` executable with the Aurora build target).

```bash
cd /path/to/project
uv venv .venv --python 3.13.1
uv pip install --python .venv/bin/python \
  -e /Users/snovikov/AuroraOS/flet-fork/sdk/python/packages/flet \
  -e /Users/snovikov/AuroraOS/flet-fork/sdk/python/packages/flet-cli
source .venv/bin/activate

flet --version                    # Flet: 1.0.5
flet build --help | grep aurora   # aurora target is present
```

If the venv already exists, activate it and install just the fork:

```bash
uv pip install -e /Users/snovikov/AuroraOS/flet-fork/sdk/python/packages/flet \
              -e /Users/snovikov/AuroraOS/flet-fork/sdk/python/packages/flet-cli
```

With an already-populated Flet 1.0.5 environment, `--no-deps` can be added to
avoid re-resolving dependencies. Install normal project requirements first:
running `uv pip install -r requirements.txt` or `uv sync` afterwards may
replace the editable fork with the PyPI `flet==1.0.5`. Reinstall the two
editable packages if that happens.

Without installing, the same CLI can be used for one build with:

```bash
PYTHONPATH=/Users/snovikov/AuroraOS/flet-fork/sdk/python/packages/flet-cli/src \
  /path/to/project/.venv/bin/flet build aurora
```

Optional flags:

```text
--aurora-flutter PATH   flutter-aurora executable (default: PATH, then ~/.local/bin)
--aurora-home DIR       resources with cli-runtime/armv7 and cli-runtime/aarch64
                        (default: $FLET_AURORA_HOME, then ../flet-aurora
                        next to this checkout)
--arch ...              Aurora architectures: armv7hl / aarch64 (or aliases
                        armv7 / arm64, both/all). Omit --arch to build both.
```

The build goes to `<app>/build/aurora_flutter` and the final RPM(s) to
`<app>/build/aurora/`. With no `--arch` both `armv7hl` and `aarch64` are
built sequentially; `--arch armv7hl` or `--arch aarch64` builds one.

## What `flet build aurora` does

1. Resolves the Python app directory and entry module using the same Flet
   options (`tool.flet.app.path`, `tool.flet.app.module`, `--module-name`).
2. Creates an Aurora Flutter shell with
   `flutter-aurora create --platforms=aurora --org ... --project-name ...`.
3. Copies the Aurora Dart/Flet shell from
   `sdk/python/templates/aurora/`:
   `main.dart`, `native_runtime.dart`, `python.dart`, `aurora_serious_python.dart`
   and the Aurora `CMakeLists.txt`.
4. Generates `lib/flet_generated.dart` with the Python module name and the
   Aurora bundle id; writes `pubspec.yaml` with the patched Flet Dart package,
   `path_provider_aurora`, `flet_geolocator_aurora`, `geolocator_aurora`,
   `workmanager 0.5.2` (Aurora mirror, which brings hosted
   `workmanager_aurora 1.7.1`), `flet_map` from
   `<project>/packages/flet_map/src/flutter/flet_map` plus a `flet`
   dependency override to the fork's `packages/flet`,
   `flutter_math_fork` override, `aurora.requiresExclude` and
   `aurora.permissions = [Location]`.
5. For each selected architecture copies its runtime seed from
   `flet-aurora/cli-runtime/armv7/` or `cli-runtime/aarch64/`
   (CPython 3.12.16, site-packages with Flet 1.0.5 + SQLAlchemy 2.0.49,
   libpython and libdart_bridge) and copies the application's `src/`
   directory into `flet_aurora_bundle/app/`.
6. Runs `flutter-aurora pub get` and
   `flutter-aurora build aurora --release --target-platform <arch>` where
   `<arch>` is `aurora-arm` (armv7hl) or `aurora-arm64` (aarch64).
7. Lets Aurora Flutter regenerate `aurora/desktop/*.desktop` once so that
   plugin permissions are filled, then applies the human display name
   (`tool.flet.product`), removes the autogen marker and rebuilds the RPM.
   It also adds `ExecDBus=<Exec value>` to `[X-Application]` (D-Bus
   activation for notification taps) and appends
   `[X-Task auroraGeofence]` (`Type=periodic`) and
   `[X-Task auroraGeofenceNow]` (`Type=worker`) with
   `Permissions=Location;DeviceInfo`.
   The Aurora spec is patched before the build for `webview_flutter_aurora`:
   it gets `webview_launcher`/`cryptopro_checker` macros, a
   `WEBVIEW_SUBPROCESS_LAUNCHER_INSTALL_PATH` cmake argument, install moves
   and `%files` entries. The template `main.cpp` calls
   `WebviewFlutterAuroraPluginStartProcess` / `...InitQCA`, and the template
   CMake adds the CEF link options, Qt includes/link and the compile-time
   launcher path.
8. Copies all resulting RPMs from
   `build/aurora/*/aurora-arm*/release/RPMS/` to `<app>/build/aurora/`.
   The first architecture also performs the two-pass desktop/permission
   update; remaining architectures build once with the already-updated
   desktop file.

## Source changes compared with upstream v1.0.5

- `sdk/python/packages/flet-cli/src/flet_cli/commands/aurora_build.py` —
  the Aurora builder.
- `build.py` — accepts `aurora` as a target and adds `--aurora-home` /
  `--aurora-flutter`; `handle()` dispatches aurora before the stock Flutter
  toolchain check (Flet 1.0.5 expects Flutter 3.44.8; Aurora Flutter is
  3.44.6) and before `serious_python` packaging.
- `build_base.py` — registers the `aurora` platform in the matrix.
- `sdk/python/packages/flet/src/flet/controls/types.py` —
  `PagePlatform.AURORA = "aurora"`.
- `packages/flet` — Aurora compatibility patches for Flet Dart:
  `file_picker ^10.3.3` and `FilePicker.platform` calls, no
  `CupertinoActivityType` in the share service.
- `packages/flutter_math_fork` — added `TargetPlatform.aurora` to its
  platform switches.
- `packages/path_provider_aurora` — the Aurora path_provider plugin.
- `sdk/python/templates/aurora/` — Aurora Dart template + CMake bundle hook.
- `sdk/python/templates/aurora/flutter/flet_geolocator_aurora/` — an
  Aurora-specific copy of Flet's geolocator extension. Aurora's `geolocator`
  package (from the Aurora pub mirror) only exports platform-interface types:
  this copy drops the unavailable `AndroidSettings`, `AppleSettings`,
  `ActivityType` and `WebSettings` branches. The generated project gets
  `geolocator_aurora` from the vendored copy
  `sdk/python/templates/aurora/flutter/geolocator_aurora/` (same source as
  upstream commit `ee1dc42…`, package version 1.4.0; vendored to make builds
  independent of the network) and registers `flet_geolocator.Extension()` in
  `flet_generated.dart`.
- The Aurora runtime seed contains Python `flet_geolocator` (the extension
  service) and `jeepney` (used by apps for D-Bus local notifications).
- `sdk/python/templates/aurora/lib/main.dart` — registers Workmanager periodic
  (15 minutes) and one-off tasks on Aurora, defines the `callbackDispatcher`
  entry point, obtains coordinates through `geolocator_aurora`, and runs the
  embedded Python `aurora_background` module (if the app supplies it) through
  SeriousPython. `native_runtime.dart` now notices
  `SeriousPython.runProgram` startup errors instead of leaving its exit
  completer pending.
- `sdk/python/templates/aurora/lib/aurora_serious_python.dart` — resolves the
  bundle directory with `_resolveBundleDir()` before preloading
  `libutil`/`libpython`. This matters for RuntimeManager background tasks:
  their Firejail sandbox exposes `/opt/app/.../current/data/lib` but not
  `/usr/share/com.novikovsa.shoppingnotepad/lib`. Without this, Python C
  extensions fail with `undefined symbol: Py_GenericAlias` / `PyExc_ValueError`.
- `sdk/python/templates/aurora/lib/python.dart` — boot-phase markers written
  to `python_boot.log`; `initialize_ctypes` errors are caught and logged
  instead of aborting the boot script.
- `sdk/python/templates/aurora/main.cpp` — initializes the Aurora WebView
  process and QCA before `aurora::FlutterApp` starts.
- `sdk/python/templates/aurora/CMakeLists.txt` — CEF link options, Qt
  include/link and `WEBVIEW_SUBPROCESS_LAUNCHER_INSTALL_PATH`.
- `flet_map` is registered in `flet_generated.dart` alongside the
  geolocator extension. `aurora_build.py` depends on
  `<project>/packages/flet_map` (a project-local path) and overrides `flet`
  to the fork because flet_map still declares a hosted flet constraint.
  Resolved Aurora packages: `webview_flutter 4.13.1+18`,
  `webview_flutter_aurora 1.15.1`, `aurora_libaurorawebview 2.0.1`,
  `aurora_libcef 2.0.0`. `flet_map` was also copied to the runtime seed
  `cli-runtime/armv7/site-packages/flet_map` and
  `cli-runtime/aarch64/site-packages/flet_map`.
- The `flet_map` JS bridge calls `sendAsyncMessage("FletVkMaps", payload)` on
  Aurora (not `channel.postMessage`, which does not deliver there).

The runtime seeds are outside this repository at
`flet-aurora/cli-runtime/armv7/` and `flet-aurora/cli-runtime/aarch64/`
(because of their size). Their layout and provenance are documented in
`flet-aurora/cli-runtime/README.md`.

## Current limits

- `armv7hl` / `aurora-arm` and `aarch64` / `aurora-arm64` are supported;
  `aurora-x64` is not configured (no runtime seed).
- Flet extensions registered via `tool.flet.dev_packages` are not wired into
  the Aurora target. The built-in `flet_geolocator_aurora` and `flet_map`
  extensions are registered in `flet_generated.dart`.
- Dependencies are taken from the fixed runtime seed. New Python packages
  must be installed into both `cli-runtime/armv7/site-packages` and
  `cli-runtime/aarch64/site-packages`.
- The Workmanager background-task wiring and `[X-Task]` desktop sections are
  currently added for every Aurora app built from this fork. An app should
  provide `aurora_background.py` (or remove the task registration) if it does
  not need geofence background checks. Workmanager background tasks must be
  tested via launch from the app icon, not via `flutter run`/SSH.
- The `flet_map` path dependency is project-local
  (`<project>/packages/flet_map`); another app needs to provide that package
  or adjust `_write_pubspec`. WebView/CEF adds roughly 94 MB to the RPM
  (total ~126 MB).
- The build overwrites `build/aurora_flutter` on every invocation. The first
  selected architecture uses two Flutter build passes intentionally
  (plugin permissions then display name); subsequent architectures use one.
- The bundle id must be `<org>.<dart_package_name>`; for `shoppingnotepad`
  this is `com.novikovsa.shoppingnotepad`.

"""Aurora OS target for ``flet build aurora``.

The regular Flet build pipeline uses Flutter's stock SDK and serious_python's
packaging command.  On Aurora those do not exist as such: the SDK is
``flutter-aurora`` (3.44.6), Python is a 3.12 runtime under
``/usr/share/<bundle-id>`` and packaging is done by the Aurora CMake runner.

This module keeps the Aurora path deliberately separate from the generic
pipeline so the Android/desktop/web builders stay untouched.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Optional

import yaml
from PIL import Image, ImageOps
from rich.markup import escape

from flet_cli.commands import aurora_deps
from flet_cli.commands.build_base import console, error_style, verbose1_style
from flet_cli.utils.pyproject_toml import load_pyproject_toml
from flet_cli.utils.python_versions import resolve_python_version
from flet.utils import slugify

ICON_SIZES = (86, 108, 128, 172)
EXCLUDED_APP_NAMES = (
    "__pycache__",
    "*.pyc",
    ".git",
    ".venv",
    "venv",
    ".dart_tool",
    "build",
)

# canonical Aurora archive arch -> (flutter-aurora target-platform, cli-runtime dir)
AURORA_ARCHITECTURES = {
    "armv7hl": ("aurora-arm", "armv7"),
    "aarch64": ("aurora-arm64", "aarch64"),
}
AURORA_ARCH_ALIASES = {
    "armv7hl": "armv7hl",
    "armv7": "armv7hl",
    "arm": "armv7hl",
    "arm32": "armv7hl",
    "aarch64": "aarch64",
    "arm64": "aarch64",
    "arm64-v8a": "aarch64",
}


def _resolve_aurora_architectures(cmd) -> list[str]:
    """CLI --arch (or pyproject) -> ordered unique Aurora architecture list."""
    raw = list(getattr(cmd.options, "target_arch", None) or [])
    if not raw:
        configured = cmd.get_pyproject("tool.flet.aurora.target_arch")
        if isinstance(configured, str):
            raw = [configured]
        elif isinstance(configured, list):
            raw = configured
    if not raw:
        # No explicit selection: build both supported architectures.
        return list(AURORA_ARCHITECTURES)

    result: list[str] = []
    for item in raw:
        for token in str(item).replace(",", " ").split():
            token = token.lower()
            if token in ("both", "all"):
                chosen = list(AURORA_ARCHITECTURES)
            else:
                canonical = AURORA_ARCH_ALIASES.get(token)
                if canonical is None:
                    cmd.cleanup(
                        1,
                        f"Unsupported Aurora architecture: {token!r}. "
                        "Use armv7hl or aarch64; omit --arch to build both.",
                    )
                chosen = [canonical]
            for arch in chosen:
                if arch not in result:
                    result.append(arch)
    return result or list(AURORA_ARCHITECTURES)


def _repo_root() -> Path:
    # .../flet-fork/sdk/python/packages/flet-cli/src/flet_cli/commands/aurora_build.py
    return Path(__file__).resolve().parents[7]


def _template_dir() -> Path:
    path = Path(__file__).resolve().parents[5] / "templates" / "aurora"
    if not path.is_dir():
        raise FileNotFoundError(f"Aurora template directory is missing: {path}")
    return path


def _find_flutter_aurora(cmd) -> str:
    configured = getattr(cmd.options, "aurora_flutter", None) or os.environ.get(
        "FLET_AURORA_FLUTTER"
    )
    candidates = [
        configured,
        shutil.which("flutter-aurora"),
        str(Path.home() / ".local" / "bin" / "flutter-aurora"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.is_dir():
            path = path / "bin" / "flutter"
        if path.is_file():
            return str(path)
    cmd.cleanup(
        1,
        "flutter-aurora was not found. Install Aurora Flutter and make "
        "`flutter-aurora` available in PATH, or pass --aurora-flutter.",
    )
    raise AssertionError("unreachable")


def _find_aurora_home(cmd) -> Path:
    configured = getattr(cmd.options, "aurora_home", None) or os.environ.get(
        "FLET_AURORA_HOME"
    )
    candidates = [configured]
    repo = _repo_root()
    candidates.extend(
        [
            repo.parent / "flet-aurora",
            repo / "flet-aurora",
        ]
    )
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser().resolve()
        if path.is_dir():
            return path
    cmd.cleanup(
        1,
        "Aurora runtime home was not found. Pass --aurora-home or set "
        "FLET_AURORA_HOME to the directory containing cli-runtime/armv7 "
        "and cli-runtime/aarch64.",
    )
    raise AssertionError("unreachable")


def _run(
    cmd,
    args: list[str],
    cwd: Path,
    *,
    env: Optional[dict[str, str]] = None,
    label: str = "",
):
    if cmd.verbose > 0:
        console.log(
            "Run subprocess: " + " ".join(str(a) for a in args),
            style=verbose1_style,
        )
    result = cmd.run(
        [str(a) for a in args],
        cwd=str(cwd),
        env=env,
        capture_output=cmd.verbose < 1,
    )
    if result.returncode != 0:
        if label:
            console.log(f"[bold red]{escape(label)} failed[/]", style=error_style)
        if isinstance(result.stdout, str) and result.stdout:
            console.log(result.stdout, style=verbose1_style)
        if isinstance(result.stderr, str) and result.stderr:
            console.log(result.stderr, style=error_style)
        cmd.cleanup(result.returncode)
    return result


def _initialize(cmd) -> None:
    """Set the subset of BaseBuildCommand state needed by the Aurora builder."""

    assert cmd.options
    options = cmd.options

    cmd.python_app_path = Path(options.python_app_path).resolve()
    if not cmd.python_app_path.is_dir():
        cmd.cleanup(
            1,
            f"Path to Flet app does not exist or is not a directory: "
            f"{escape(str(cmd.python_app_path))}",
        )

    cmd.get_pyproject = load_pyproject_toml(cmd.python_app_path)
    cmd.target_platform = "aurora"
    cmd.package_platform = "Aurora"
    cmd.config_platform = "aurora"
    cmd.require_android_sdk = False
    cmd.skip_flutter_doctor = True

    cmd.emojis = {
        "checkmark": "[green]OK[/]" if cmd.no_rich_output else "✅",
        "loading": "" if cmd.no_rich_output else "⏳",
        "success": "" if cmd.no_rich_output else "🥳",
        "directory": "" if cmd.no_rich_output else "📁",
    }

    cmd.rel_out_dir = str(options.output_dir or os.path.join("build", "aurora"))
    cmd.build_dir = cmd.python_app_path.joinpath("build")
    # Keep the Aurora Flutter shell separate from Flet's generic build/flutter
    # project; the template and dependency set are Aurora-specific.
    cmd.flutter_dir = cmd.build_dir.joinpath("aurora_flutter")
    cmd.out_dir = (
        Path(options.output_dir).resolve()
        if options.output_dir
        else cmd.python_app_path.joinpath(cmd.rel_out_dir)
    )

    # PythonRelease is only used for metadata/status here.  The actual bundled
    # interpreter is the 3.12.16 runtime from cli-runtime/<arch>.
    cmd.python_release = resolve_python_version("3.12", cmd.get_pyproject)
    cmd.flutter_dependencies = {}

    cmd.validate_entry_point()


def _metadata(cmd) -> dict[str, Any]:
    options = cmd.options
    get_pyproject = cmd.get_pyproject

    raw_name = (
        options.project_name
        or get_pyproject("project.name")
        or cmd.python_app_path.name
    )
    slug = str(slugify(str(raw_name)))
    project_name = slug.replace("-", "_")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", project_name):
        cmd.cleanup(
            1,
            f"Project name {project_name!r} is not a valid Dart package name. "
            "Use --project with a name such as `shoppingnotepad`.",
        )

    product_name = str(
        options.product_name
        or get_pyproject("tool.flet.product")
        or options.project_name
        or get_pyproject("project.name")
        or cmd.python_app_path.name
    ).strip()
    description = (
        options.description
        or get_pyproject("project.description")
        or get_pyproject("tool.poetry.description")
        or ""
    )
    description = " ".join(str(description).split())
    if not description:
        description = product_name

    org_name = (
        options.org_name
        or get_pyproject("tool.flet.aurora.org")
        or get_pyproject("tool.flet.org")
    )
    org_name = str(org_name).strip() if org_name else ""

    bundle_id = (
        options.bundle_id
        or get_pyproject("tool.flet.aurora.bundle_id")
        or get_pyproject("tool.flet.bundle_id")
        or f"{org_name or 'com.flet'}.{project_name}"
    )
    bundle_id = str(bundle_id).strip()

    version = (
        get_pyproject("project.version")
        or get_pyproject("tool.poetry.version")
        or "1.0.0"
    )

    # flutter-aurora create produces an application id from --org and
    # --project-name.  Aurora's binary/bundle directory name is that id.
    expected = f"{org_name or 'com.flet'}.{project_name}"
    if bundle_id != expected:
        prefix = bundle_id.rpartition(".")[0]
        tail = bundle_id.rpartition(".")[2]
        if prefix and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tail):
            org_name, project_name = prefix, tail
        else:
            cmd.cleanup(
                1,
                f"Unsupported Aurora bundle id {bundle_id!r}: it must be "
                f"<org>.<dart_package_name>, for example {expected!r}.",
            )

    return {
        "project_name": project_name,
        "artifact_name": bundle_id,
        "product_name": product_name,
        "description": description,
        "org_name": org_name or "com.flet",
        "bundle_id": bundle_id,
        "version": str(version),
        "module_name": cmd.python_module_name,
    }


def _write_generated_dart(cmd, meta: dict[str, Any]) -> None:
    assert cmd.flutter_dir
    content = "\n".join(
        [
            "// GENERATED FILE — written by `flet build aurora`.",
            "import 'package:flet/flet.dart';",
            "import 'package:flet_geolocator_aurora/flet_geolocator.dart'"
            " as flet_geolocator;",
            "import 'package:flet_map/flet_map.dart' as flet_map;",
            "",
            f"const pythonModuleName = {json.dumps(meta['module_name'])};",
            "const hideWindowOnStart = false;",
            'const bootScreenName = "flet";',
            "const Map<String, dynamic> bootScreenOptions = <String, dynamic>{};",
            f"const auroraBundleId = {json.dumps(meta['bundle_id'])};",
            "",
            "List<FletExtension> extensions = [",
            "  flet_geolocator.Extension(),",
            "  flet_map.Extension(),",
            "];",
            "",
        ]
    )
    (cmd.flutter_dir / "lib" / "flet_generated.dart").write_text(
        content, encoding="utf-8"
    )


def _write_pubspec(cmd, meta: dict[str, Any]) -> None:
    repo = _repo_root()
    pubspec = {
        "name": meta["project_name"],
        "description": meta["description"] or meta["product_name"],
        "organization": meta["org_name"],
        "license": "Proprietary",
        "publish_to": "none",
        "version": meta["version"],
        "environment": {"sdk": "^3.12.2"},
        "dependencies": {
            "flutter": {"sdk": "flutter"},
            "flutter_web_plugins": {"sdk": "flutter"},
            "cupertino_icons": "^1.0.8",
            "flet": {"path": str(repo / "packages" / "flet")},
            "ffi": "^2.1.4",
            "serious_python": "5.0.0",
            "serious_python_platform_interface": "5.0.0",
            "msgpack_dart": "^1.0.1",
            "package_info_plus": "^9.0.0",
            "path_provider": "^2.1.5",
            "path_provider_aurora": {
                "path": str(repo / "packages" / "path_provider_aurora")
            },
            "path": "^1.9.0",
            "window_manager": "^0.5.1",
            "flet_map": {
                "path": str(
                    cmd.package_app_path.parent
                    / "packages"
                    / "flet_map"
                    / "src"
                    / "flutter"
                    / "flet_map"
                )
            },
            "flet_geolocator_aurora": {
                "path": str(
                    repo
                    / "sdk"
                    / "python"
                    / "templates"
                    / "aurora"
                    / "flutter"
                    / "flet_geolocator_aurora"
                )
            },
            "geolocator_aurora": {
                "path": str(
                    repo
                    / "sdk"
                    / "python"
                    / "templates"
                    / "aurora"
                    / "flutter"
                    / "geolocator_aurora"
                )
            },
            "geolocator": "14.0.2",
            "workmanager": "0.5.2",
        },
        "dependency_overrides": {
            "flet": {"path": str(repo / "packages" / "flet")},
            "path_provider_platform_interface": "2.1.2",
            "flutter_math_fork": {
                "path": str(repo / "packages" / "flutter_math_fork")
            },
        },
        "dev_dependencies": {
            "flutter_test": {"sdk": "flutter"},
            "flutter_lints": "^2.0.0",
        },
        "flutter": {"uses-material-design": True},
        # Libraries shipped privately in lib/ next to the Python runtime.
        # They must not become external RPM requirements (resolved by RPATH).
        "aurora": {
            "permissions": ["Location"],
            "requiresExclude": [
                "python3",
                "python3.12",
                "util",
                "ncursesw",
                "crypt",
                "tcl9.0",
                "tcl9tk9.0",
            ]
        },
    }
    (cmd.flutter_dir / "pubspec.yaml").write_text(
        yaml.safe_dump(pubspec, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def _update_desktop(cmd, meta: dict[str, Any]) -> None:
    assert cmd.flutter_dir
    desktop_files = list((cmd.flutter_dir / "aurora" / "desktop").glob("*.desktop"))
    if len(desktop_files) != 1:
        cmd.cleanup(
            1,
            f"Expected one Aurora desktop file, found {len(desktop_files)}.",
        )
    path = desktop_files[0]
    lines = path.read_text(encoding="utf-8").splitlines()

    # flutter-aurora create marks this file as recreated on every build.  The
    # line must go or the custom display name will be overwritten by Flutter.
    if lines and lines[0].startswith("# This file will be recreated"):
        lines = lines[1:]
        if lines and not lines[0].strip():
            lines = lines[1:]

    for i, line in enumerate(lines):
        if line.startswith("Name="):
            lines[i] = f"Name={meta['product_name']}"
        elif line.startswith("Comment="):
            lines[i] = f"Comment={meta['description']}"

    exec_value = next(
        (line[len("Exec="):].strip() for line in lines
         if line.startswith("Exec=")),
        None,
    )
    if exec_value:
        try:
            x_app_start = next(
                i for i, line in enumerate(lines)
                if line.strip() == "[X-Application]"
            )
        except StopIteration:
            x_app_start = None
        if x_app_start is not None:
            x_app_end = next(
                (
                    i for i in range(x_app_start + 1, len(lines))
                    if lines[i].lstrip().startswith("[")
                ),
                len(lines),
            )
            x_app_block = lines[x_app_start:x_app_end]
            if not any(line.startswith("ExecDBus=") for line in x_app_block):
                lines.insert(x_app_start + 1, f"ExecDBus={exec_value}")

    for task_id, task_type in (
        ("auroraGeofence", "periodic"),
        ("auroraGeofenceNow", "worker"),
    ):
        task_section = f"[X-Task {task_id}]"
        if not any(line.strip() == task_section for line in lines):
            lines.extend([
                "",
                task_section,
                f"Type={task_type}",
                "Permissions=Location;DeviceInfo",
            ])

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _update_spec(cmd) -> None:
    """Patch the Aurora spec for webview_flutter_aurora's helper binaries."""
    assert cmd.flutter_dir
    specs = list((cmd.flutter_dir / "aurora" / "rpm").glob("*.spec"))
    if len(specs) != 1:
        cmd.cleanup(
            1, f"Expected one Aurora spec file, found {len(specs)}."
        )
    path = specs[0]
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines and lines[0].lstrip().startswith("%dnl This file will be recreated"):
        lines = lines[1:]
        if lines and not lines[0].strip():
            lines = lines[1:]
    text = "\n".join(lines) + "\n"

    if "%global webview_launcher" not in text:
        anchor = "%requires\n%dnl Place to add custom BuildRequires.\n"
        if anchor not in text:
            cmd.cleanup(1, "Aurora spec: %requires anchor not found.")
        text = text.replace(
            anchor,
            anchor
            + "\n%global webview_launcher "
            "%{_libexecdir}/%{name}/%{name}.webview-subprocess\n"
            + "%global cryptopro_checker "
            "%{_libexecdir}/%{name}/ru.auroraos.webview-cryptopro-checker\n",
            1,
        )

    if "WEBVIEW_SUBPROCESS_LAUNCHER_INSTALL_PATH" not in text:
        cmake_anchor = "       -DFLUTTER_ORG_NAME=%{orgName} \\\n"
        if cmake_anchor not in text:
            cmd.cleanup(1, "Aurora spec: cmake arguments anchor not found.")
        text = text.replace(
            cmake_anchor,
            cmake_anchor
            + "       -DWEBVIEW_SUBPROCESS_LAUNCHER_INSTALL_PATH="
            + "%{webview_launcher} \\\n",
            1,
        )

    if ".webview-subprocess" not in text.split("%install", 1)[-1].split("%files", 1)[0]:
        install_anchor = "%install\n%ninja_install\n"
        if install_anchor not in text:
            cmd.cleanup(1, "Aurora spec: %install anchor not found.")
        text = text.replace(
            install_anchor,
            install_anchor
            + "mkdir -p %{buildroot}%{_libexecdir}/%{name} && \\\n"
            "  mv %{buildroot}%{_bindir}/%{name}.webview-subprocess "
            "%{buildroot}%{webview_launcher} && \\\n"
            "  chmod +x %{buildroot}%{webview_launcher} && \\\n"
            "  mv %{buildroot}%{_libexecdir}/ru.auroraos.webview-cryptopro-checker "
            "%{buildroot}%{cryptopro_checker} && \\\n"
            "  chmod +x %{buildroot}%{cryptopro_checker}\n",
            1,
        )

    if "%{webview_launcher}" not in text.split("%files", 1)[-1]:
        files_anchor = "%files\n%{_bindir}/%{name}\n"
        if files_anchor not in text:
            cmd.cleanup(1, "Aurora spec: %files anchor not found.")
        text = text.replace(
            files_anchor,
            files_anchor
            + "%{webview_launcher}\n%{cryptopro_checker}\n",
            1,
        )

    path.write_text(text, encoding="utf-8")


def _apply_icons(cmd) -> None:
    assert cmd.flutter_dir
    source: Optional[Path] = None
    for candidate in (
        cmd.package_app_path / "assets" / "icon.png",
        cmd.python_app_path / "assets" / "icon.png",
        cmd.package_app_path / "icon.png",
    ):
        if candidate.is_file():
            source = candidate
            break
    if source is None:
        return

    try:
        with Image.open(source) as image:
            image = image.convert("RGBA")
            resampling = getattr(Image, "Resampling", Image).LANCZOS
            for size in ICON_SIZES:
                fitted = ImageOps.fit(image, (size, size), method=resampling)
                fitted.save(
                    cmd.flutter_dir / "aurora" / "icons" / f"{size}x{size}.png",
                    format="PNG",
                )
    except Exception as ex:
        console.log(
            f"Could not generate Aurora icons from {source}: {ex}",
            style=error_style,
        )

    # The Flet build normally treats assets/icon.png as source of truth.
    # Mirror it into the generated Flutter tree for consistency with template
    # tooling that may look at images/icon.png in other targets.
    images_dir = cmd.flutter_dir / "images"
    images_dir.mkdir(exist_ok=True)
    shutil.copy2(source, images_dir / "icon.png")


def _create_flutter_project(cmd, meta: dict[str, Any], flutter_exe: str) -> None:
    assert cmd.flutter_dir
    if cmd.flutter_dir.exists():
        shutil.rmtree(cmd.flutter_dir)
    cmd.flutter_dir.parent.mkdir(parents=True, exist_ok=True)

    _run(
        cmd,
        [
            flutter_exe,
            "create",
            "--platforms=aurora",
            "--template=app",
            "--org",
            meta["org_name"],
            "--project-name",
            meta["project_name"],
            str(cmd.flutter_dir),
        ],
        cwd=cmd.python_app_path,
        label="flutter-aurora create",
    )

    template = _template_dir()
    for source in (template / "lib").glob("*.dart"):
        if source.name != "flet_generated.dart":
            shutil.copy2(source, cmd.flutter_dir / "lib" / source.name)

    shutil.copy2(
        template / "CMakeLists.txt", cmd.flutter_dir / "aurora" / "CMakeLists.txt"
    )
    shutil.copy2(
        template / "main.cpp", cmd.flutter_dir / "aurora" / "main.cpp"
    )

    _write_generated_dart(cmd, meta)
    _write_pubspec(cmd, meta)
    _update_spec(cmd)
    # Do not touch aurora/desktop/*.desktop here. Flutter's Aurora build
    # helper re-renders that file while its autogen comment is present and
    # fills in plugin permissions (UserDirs, DeviceInfo, ...). The display
    # name and Comment are applied after the first build in _build_rpm().
    _apply_icons(cmd)


def _prepare_python_bundle(cmd, arch: str) -> None:
    assert cmd.flutter_dir
    assert cmd.package_app_path

    home = _find_aurora_home(cmd)
    runtime_dir = AURORA_ARCHITECTURES[arch][1]
    runtime = home / "cli-runtime" / runtime_dir
    required = [
        runtime / "python3.12",
        runtime / "site-packages",
        runtime / "lib" / "libdart_bridge.so",
        runtime / "lib" / "libpython3.12.so.1.0",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        cmd.cleanup(
            1,
            f"Aurora {arch} runtime is incomplete. Missing: "
            + ", ".join(missing),
        )

    bundle = cmd.flutter_dir / "flet_aurora_bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    shutil.copytree(runtime, bundle)

    if aurora_deps.enabled(cmd):
        deps_site_packages = aurora_deps.build_site_packages(cmd, arch)
        shutil.rmtree(bundle / "site-packages")
        shutil.copytree(deps_site_packages, bundle / "site-packages")

    app_dir = bundle / "app"
    shutil.copytree(
        cmd.package_app_path,
        app_dir,
        ignore=shutil.ignore_patterns(*EXCLUDED_APP_NAMES),
    )

    # The Aurora Flutter CMake runner checks for an app directory.  Python
    # imports `<module>.py` from this directory directly.
    if not app_dir.is_dir():
        cmd.cleanup(1, "Python app directory was not copied to the Aurora bundle.")


def _build_rpm(
    cmd,
    flutter_exe: str,
    meta: dict[str, Any],
    arch: str,
    *,
    first_arch: bool,
) -> Path:
    assert cmd.flutter_dir
    target = AURORA_ARCHITECTURES[arch][0]
    cmd.update_status("[bold blue]Building Aurora OS package...")

    _run(
        cmd,
        [flutter_exe, "pub", "get"],
        cwd=cmd.flutter_dir,
        label="flutter-aurora pub get",
    )
    _run(
        cmd,
        [
            flutter_exe,
            "build",
            "aurora",
            "--release",
            "--target-platform",
            target,
        ],
        cwd=cmd.flutter_dir,
        label=f"flutter-aurora build aurora ({arch})",
    )

    # The first build ran with the autogen comment in place, so flora_tools
    # regenerated desktop/spec/CMake and populated plugin permissions.  Now
    # apply the human display name and remove the autogen marker to preserve
    # those edits on the rebuild.  For the remaining architectures the
    # desktop is already final and a single build pass is enough.
    if first_arch:
        _update_desktop(cmd, meta)
        _run(
            cmd,
            [
                flutter_exe,
                "build",
                "aurora",
                "--release",
                "--target-platform",
                target,
            ],
            cwd=cmd.flutter_dir,
            label=f"flutter-aurora build aurora ({arch}, desktop metadata)",
        )

    pattern = str(
        cmd.flutter_dir
        / "build"
        / "aurora"
        / "*"
        / target
        / "release"
        / "RPMS"
        / "*.rpm"
    )
    rpms = [Path(p) for p in glob.glob(pattern)]
    if not rpms:
        cmd.cleanup(
            1,
            "Aurora build finished, but no RPM was found. Searched: " + pattern,
        )
    return max(rpms, key=lambda p: p.stat().st_mtime)


def run_aurora_build(cmd) -> None:
    """Entry point for the ``flet build aurora`` target."""

    _initialize(cmd)
    flutter_exe = _find_flutter_aurora(cmd)
    meta = _metadata(cmd)
    architectures = _resolve_aurora_architectures(cmd)

    cmd.update_status("[bold blue]Creating Aurora Flutter app shell...")
    _create_flutter_project(cmd, meta, flutter_exe)

    rpms: list[Path] = []
    for index, arch in enumerate(architectures):
        cmd.update_status(
            f"[bold blue]Packaging Python app for Aurora {arch}..."
        )
        _prepare_python_bundle(cmd, arch)
        rpms.append(
            _build_rpm(
                cmd,
                flutter_exe,
                meta,
                arch,
                first_arch=index == 0,
            )
        )

    cmd.update_status("[bold blue]Copying Aurora build output...")
    if cmd.out_dir.exists():
        shutil.rmtree(cmd.out_dir)
    cmd.out_dir.mkdir(parents=True, exist_ok=True)
    for rpm in rpms:
        shutil.copy2(rpm, cmd.out_dir / rpm.name)

    built_names = ", ".join(rpm.name for rpm in rpms)
    cmd.cleanup(
        0,
        message=(
            f"Successfully built your [cyan]Aurora OS .rpm[/cyan] "
            f"for {', '.join(architectures)}: {built_names}. "
            f"{cmd.emojis['success']} Find it in [cyan]{cmd.rel_out_dir}[/cyan] "
            f"directory. {cmd.emojis['directory']}"
        ),
    )

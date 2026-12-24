"""Run a Flet app on a connected Aurora OS device (`flet run --aurora`)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from flet_cli.commands import aurora_build
from flet_cli.utils.pyproject_toml import load_pyproject_toml

_BUILD_MAIN = "from flet_cli.cli import main; main()"

_ARCH_BY_FLUTTER_TARGET = {
    "aurora-arm": "armv7hl",
    "aurora-arm64": "aarch64",
}


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


class _BuildHelperContext:
    """Minimal build-command interface needed by aurora_build helpers."""

    def __init__(self, options) -> None:
        self.options = options

    def cleanup(self, exit_code: int, message=None) -> None:
        if message:
            print(message, file=sys.stderr)
        raise SystemExit(exit_code)


def _resolve_project(options) -> tuple[Path, str]:
    """Resolve the Flet project directory and entry-module name.

    Supports both `flet run path/to/main.py --aurora` and a directory argument
    (including the default `.`) with `tool.flet.app.path` from pyproject.toml.
    """
    if options.module:
        candidate = Path(options.script.replace(".", "/"))
        if candidate.is_dir():
            candidate = candidate.joinpath("__main__.py")
        else:
            candidate = candidate.with_suffix(".py")
        script_path = candidate
        if not script_path.is_absolute():
            script_path = Path.cwd() / script_path
        script_path = script_path.resolve()
    else:
        raw = Path(options.script).expanduser()
        if not raw.is_absolute():
            raw = Path.cwd() / raw
        raw = raw.resolve()
        if raw.is_dir():
            get_pyproject = load_pyproject_toml(raw)
            app_path = get_pyproject("tool.flet.app.path")
            module = get_pyproject("tool.flet.app.module") or "main"
            script_path = (raw / app_path / Path(str(module)).with_suffix(".py")
                           if app_path
                           else raw / Path(str(module)).with_suffix(".py"))
        else:
            script_path = raw
        script_path = script_path.resolve()

    if not script_path.is_file():
        _fail(f"File or directory not found: {script_path}")

    project_root = script_path.parent
    while True:
        if (project_root / "pyproject.toml").is_file():
            break
        if project_root.parent == project_root:
            project_root = script_path.parent
            break
        project_root = project_root.parent

    return project_root, script_path.stem


def _discover_devices(flutter_exe: str) -> list[dict]:
    try:
        result = subprocess.run(
            [flutter_exe, "devices", "--machine"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        _fail("flutter-aurora devices --machine timed out")
    except OSError as ex:
        _fail(f"Could not run flutter-aurora devices: {ex}")

    if result.returncode != 0:
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        _fail("flutter-aurora devices failed")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        _fail("flutter-aurora devices --machine returned non-JSON output")
    return [
        item
        for item in data
        if isinstance(item, dict)
        and str(item.get("targetPlatform", "")).startswith("aurora-")
    ]


def _select_device(devices: list[dict], requested: str | None) -> dict:
    if requested:
        matches = [
            item for item in devices
            if item.get("id") == requested
            or item.get("name") == requested
            or str(item.get("id", "")).startswith(requested)
        ]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            _fail(f"Aurora device not found: {requested}")
        _fail(
            f"Several Aurora devices match {requested!r}; use an exact id "
            "with --device."
        )

    if len(devices) == 1:
        return devices[0]
    if not devices:
        _fail(
            "No Aurora devices found. Check that the phone is connected and "
            "SSH is enabled, then run `flutter-aurora devices`."
        )
    lines = [
        f"  {item.get('id')}  {item.get('name')}  "
        f"[{item.get('targetPlatform')}]"
        for item in devices
    ]
    _fail(
        "Several Aurora devices found. Select one with --device:\n"
        + "\n".join(lines)
    )


def _select_architecture(device: dict, requested: str | None) -> str:
    if requested:
        canonical = aurora_build.AURORA_ARCH_ALIASES.get(requested.lower())
        if canonical is None:
            _fail(
                f"Unsupported Aurora architecture: {requested!r}. "
                "Use armv7hl or aarch64."
            )
    else:
        canonical = _ARCH_BY_FLUTTER_TARGET.get(
            str(device.get("targetPlatform", ""))
        )
        if canonical is None:
            _fail(
                "Cannot determine Aurora architecture for device "
                f"{device.get('id')!r}; pass --arch armv7hl|aarch64."
            )

    device_target = device.get("targetPlatform")
    expected = aurora_build.AURORA_ARCHITECTURES[canonical][0]
    if device_target and device_target != expected:
        _fail(
            f"Device {device.get('id')} has target {device_target}, "
            f"but --arch {canonical} requires {expected}."
        )
    return canonical


def run_aurora(cmd, options) -> None:
    project_root, module_name = _resolve_project(options)
    flutter_exe = aurora_build._find_flutter_aurora(
        _BuildHelperContext(options)
    )

    devices = _discover_devices(flutter_exe)
    device = _select_device(devices, options.aurora_device)
    arch = _select_architecture(device, options.aurora_arch)

    print(
        f"Running on Aurora device {device.get('id')} "
        f"({device.get('name')}), architecture {arch}..."
    )

    build_args = [
        sys.executable,
        "-c",
        _BUILD_MAIN,
        "build",
        "aurora",
        str(project_root),
        "--arch",
        arch,
        "--module-name",
        module_name,
        "--aurora-flutter",
        flutter_exe,
    ]
    if options.aurora_home:
        build_args.extend(["--aurora-home", options.aurora_home])

    build_result = subprocess.run(build_args, cwd=str(project_root))
    if build_result.returncode != 0:
        _fail("Aurora build failed")

    flutter_dir = project_root / "build" / "aurora_flutter"
    if not flutter_dir.is_dir():
        _fail(f"Aurora Flutter project not found: {flutter_dir}")

    flutter_args = [
        flutter_exe,
        "run",
        "--release",
        "--no-pub",
        "-d",
        str(device.get("id")),
    ]
    result = subprocess.run(flutter_args, cwd=str(flutter_dir))
    raise SystemExit(result.returncode)

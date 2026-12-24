"""Production Python dependency builds for the Aurora target.

The old Aurora runtime seed contains a fixed ``site-packages`` directory.
That is fine for a frozen demo, but not for a build tool: any change to the
application's Python dependencies would require editing both architecture
seeds by hand.

This module builds an architecture-specific site-packages from the app's
own declarations.  It runs pip inside an ARM Docker container (so compiled
extensions are built for the target ABI) and then layers the patched Flet
package from this fork over the installed Python package.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from flet_cli.commands.build_base import console, error_style, verbose1_style
from flet_cli.utils.project_dependencies import (
    get_poetry_dependencies,
    get_project_dependencies,
)
from flet.version import flet_version, flutter_version
from rich.markup import escape


DEFAULT_DOCKER_IMAGE = "python:3.12-bookworm"
DOCKER_PLATFORMS = {
    "armv7hl": "linux/arm/v7",
    "aarch64": "linux/arm64",
}
CONTAINER_DIR = "/flet-aurora-deps"

# Files/directories that must not be part of a dependency source snapshot.
SOURCE_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    "*.pyo",
    "*.egg-info",
    ".git",
    ".dart_tool",
    ".venv",
    "venv",
    "build",
)


def enabled(cmd) -> bool:
    """Return whether the app opted in to building its Python deps."""
    value = getattr(cmd.options, "aurora_build_python_deps", None)
    if value is None:
        value = cmd.get_pyproject("tool.flet.aurora.build_python_deps")
    return bool(value)


def _repo_root() -> Path:
    # .../flet-fork/sdk/python/packages/flet-cli/src/flet_cli/commands/aurora_deps.py
    return Path(__file__).resolve().parents[7]


def _hash_tree(root: Path) -> str:
    """Content hash of a source tree, independent of timestamps."""
    digest = hashlib.sha256()
    files = [
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix not in (".pyc", ".pyo")
    ]
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _collect_requirements(cmd, sources_dir: Path) -> tuple[str, set[str]]:
    """Write the dependency manifest and copy local dev packages to stage.

    Sources, in order:
      1. ``[project].dependencies`` (or Poetry dependencies);
      2. ``requirements.txt``;
      3. ``[tool.flet.aurora].dependencies``;
      4. the fork-provided Python packages (Flet geolocator).

    Names listed in ``tool.flet.dev_packages`` are local source directories.
    They are copied to the staged sources and referenced as file URLs so
    that pip builds them inside the target-architecture container.
    """
    project_root = cmd.python_app_path
    get_pyproject = cmd.get_pyproject
    dev_packages = get_pyproject("tool.flet.dev_packages") or {}
    dev_by_name = {
        canonicalize_name(str(name)): value
        for name, value in dev_packages.items()
    }

    lines: list[str] = []
    names: set[str] = set()
    copied_sources: set[str] = set()

    def _stage_source(name: str, source: Path) -> str:
        dest = sources_dir / name
        if name in copied_sources:
            return dest
        if source.is_dir():
            shutil.copytree(source, dest, ignore=SOURCE_IGNORE)
        elif source.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
        else:
            cmd.cleanup(
                1,
                f"Aurora local dependency {name!r} was not found: {source}",
            )
        copied_sources.add(name)
        return dest

    def _add(raw: str) -> None:
        spec = raw.strip()
        if not spec or spec.startswith("#"):
            return
        if spec.startswith("-"):
            # pip options commonly used in requirements files.
            if spec.startswith(("-r ", "--requirement ", "-c ", "--constraint ")):
                cmd.cleanup(
                    1,
                    "Nested -r/-c entries in requirements.txt are not supported "
                    f"by the Aurora dependency builder: {spec}",
                )
            lines.append(spec)
            return
        try:
            req = Requirement(spec)
        except InvalidRequirement:
            cmd.cleanup(1, f"Invalid Python dependency: {spec}")

        name = canonicalize_name(req.name)
        if name in names:
            return
        names.add(name)

        local = dev_by_name.get(name)
        if local and not req.url:
            source = (project_root / str(local)).resolve()
            _stage_source(name, source)
            extras = (
                "[" + ",".join(sorted(req.extras)) + "]"
                if req.extras
                else ""
            )
            spec = f"{req.name}{extras} @ file://{CONTAINER_DIR}/sources/{name}"
            if req.marker:
                spec += f"; {req.marker}"
        lines.append(spec)

    toml_deps = (
        get_poetry_dependencies(get_pyproject("tool.poetry.dependencies"))
        or get_project_dependencies(get_pyproject("project.dependencies"))
        or []
    )
    for dep in toml_deps:
        _add(dep)

    requirements_txt = project_root / "requirements.txt"
    if requirements_txt.exists():
        for raw in requirements_txt.read_text(encoding="utf-8").splitlines():
            _add(raw)

    for dep in get_project_dependencies(
        get_pyproject("tool.flet.aurora.dependencies")
    ) or []:
        _add(dep)

    if "flet" not in names:
        _add(f"flet=={flet_version}")

    # The Aurora template always registers the geolocator extension, so its
    # Python side must always be present regardless of app dependencies.
    geolocator_src = _repo_root() / "sdk" / "python" / "packages" / "flet-geolocator"
    _stage_source("flet-geolocator", geolocator_src)
    if "flet-geolocator" not in names:
        lines.append(
            f"flet-geolocator @ file://{CONTAINER_DIR}/sources/flet-geolocator"
        )
        names.add("flet-geolocator")

    return "\n".join(lines) + "\n", names


def _overlay_flet(site_packages: Path) -> None:
    """Replace PyPI flet files with the patched fork and restore its version."""
    flet_src = _repo_root() / "sdk" / "python" / "packages" / "flet" / "src" / "flet"
    target = site_packages / "flet"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(
        flet_src,
        target,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )

    version_py = target / "version.py"
    text = version_py.read_text(encoding="utf-8")
    text = text.replace(
        'flet_version = ""', f'flet_version = "{flet_version}"', 1
    )
    text = text.replace(
        'flutter_version = ""', f'flutter_version = "{flutter_version}"', 1
    )
    version_py.write_text(text, encoding="utf-8")


def _run_docker(cmd, arch: str, workdir: Path) -> None:
    image = (
        getattr(cmd.options, "aurora_python_deps_image", None)
        or os.environ.get("FLET_AURORA_DEPS_IMAGE")
        or DEFAULT_DOCKER_IMAGE
    )
    log_path = workdir / "pip.log"
    docker_args = [
        "docker",
        "run",
        "--rm",
        "--platform",
        DOCKER_PLATFORMS[arch],
        "-v",
        f"{workdir}:{CONTAINER_DIR}:rw",
        "-e",
        f"PIP_CACHE_DIR={CONTAINER_DIR}/pip-cache",
        image,
        "python",
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--root-user-action=ignore",
        "--no-input",
        "--timeout",
        "60",
        "--retries",
        "3",
        "--upgrade",
        "--target",
        f"{CONTAINER_DIR}/site-packages",
        "-r",
        f"{CONTAINER_DIR}/requirements.txt",
    ]
    if getattr(cmd, "verbose", 0) > 0:
        console.log(
            "Run subprocess: " + " ".join(docker_args),
            style=verbose1_style,
        )
    with log_path.open("wb") as log:
        try:
            result = subprocess.run(
                docker_args, stdout=log, stderr=subprocess.STDOUT
            )
        except FileNotFoundError:
            cmd.cleanup(
                1,
                "Docker was not found. The Aurora Python dependency build "
                "uses Docker; install Docker or pass "
                "--no-aurora-build-python-deps to use the fixed seed.",
            )
    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        if tail:
            console.log("\n".join(tail), style=error_style)
        cmd.cleanup(
            1,
            f"Aurora {arch} dependency build failed "
            f"(Docker platform {DOCKER_PLATFORMS[arch]}). "
            f"See {escape(str(log_path))}. "
            "For ARMv7 on macOS make sure binfmt is installed: "
            "docker run --privileged --rm tonistiigi/binfmt --install arm",
        )


def build_site_packages(cmd, arch: str) -> Path:
    """Install the app's declared Python deps for ``arch`` in Docker.

    The result lives in ``<app>/build/aurora_python_deps/<arch>/site-packages``
    and is cached until the requirements, local package sources, fork flet
    sources, image, architecture or Flet version change.
    """
    assert cmd.build_dir

    workdir = cmd.build_dir / "aurora_python_deps" / arch
    sources_dir = workdir / "sources"
    site_packages = workdir / "site-packages"
    state_path = workdir / "state.json"

    if sources_dir.exists():
        shutil.rmtree(sources_dir)
    sources_dir.mkdir(parents=True, exist_ok=True)

    cmd.update_status(
        f"[bold blue]Collecting Python dependencies for Aurora {arch}..."
    )
    requirements, _ = _collect_requirements(cmd, sources_dir)
    (workdir / "requirements.txt").write_text(requirements, encoding="utf-8")

    image = (
        getattr(cmd.options, "aurora_python_deps_image", None)
        or os.environ.get("FLET_AURORA_DEPS_IMAGE")
        or DEFAULT_DOCKER_IMAGE
    )
    flet_src = (
        _repo_root() / "sdk" / "python" / "packages" / "flet" / "src" / "flet"
    )
    fingerprint_parts = [
        f"image={image}",
        f"arch={arch}",
        f"flet_version={flet_version}",
        f"flutter_version={flutter_version}",
        f"requirements={requirements}",
        f"sources={_hash_tree(sources_dir)}",
        f"flet_src={_hash_tree(flet_src)}",
    ]
    fingerprint = hashlib.sha256(
        "\n".join(fingerprint_parts).encode("utf-8")
    ).hexdigest()

    if state_path.exists() and site_packages.is_dir():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            state = {}
        if state.get("fingerprint") == fingerprint:
            cmd.update_status(
                f"[bold blue]Using cached Python dependencies for Aurora {arch}"
            )
            return site_packages

    cmd.update_status(
        f"[bold blue]Installing Aurora {arch} Python dependencies in Docker..."
    )
    if site_packages.exists():
        shutil.rmtree(site_packages)
    _run_docker(cmd, arch, workdir)
    _overlay_flet(site_packages)
    state_path.write_text(
        json.dumps(
            {
                "fingerprint": fingerprint,
                "arch": arch,
                "image": image,
                "requirements": requirements,
                "flet_version": flet_version,
                "flutter_version": flutter_version,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return site_packages

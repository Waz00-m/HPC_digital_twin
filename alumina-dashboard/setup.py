"""Prepare the Python environment for the ALUMINA exhibit and its Simulation."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
import venv

from launch import MAP_ROOT, map_venv_python


def pinned_packages(requirements):
    packages = {}
    for line in requirements.read_text(encoding="utf-8-sig").splitlines():
        line = line.partition("#")[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"([\w.-]+)==([\w.!+-]+)", line, re.ASCII)
        if not match:
            raise ValueError(f"Expected a package==version pin in {requirements}: {line}")
        package, version = match.groups()
        packages[re.sub(r"[-_.]+", "-", package).lower()] = version
    return packages


def has_packages(python, packages):
    probe = (
        "import sys; from importlib.metadata import version; "
        "sys.exit(not all(version(name) == expected "
        "for name, expected in (pin.split('==', 1) for pin in sys.argv[1:])))"
    )
    pins = [f"{name}=={version}" for name, version in packages.items()]
    return subprocess.run([python, "-c", probe, *pins], capture_output=True).returncode == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", type=Path, help="Install offline using this local wheel directory")
    parser.add_argument("--requirements", type=Path, help="Optional compatible requirements lockfile")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.exit(1, "Set up ALUMINA with Python 3.12 or newer.\n")

    requirements = MAP_ROOT / "requirements.txt"
    python = map_venv_python()
    try:
        required = pinned_packages(requirements)
        if args.requirements:
            requirements = args.requirements.resolve()
        packages = pinned_packages(requirements)
        if not all(packages.get(name) == version for name, version in required.items()):
            raise ValueError("The lockfile must include the application's pinned package versions.")
        wheel_args = []
        if args.wheelhouse:
            wheelhouse = args.wheelhouse.resolve(strict=True)
            if not wheelhouse.is_dir():
                raise ValueError(f"Wheelhouse must be a directory: {wheelhouse}")
            wheel_args = ["--no-index", "--find-links", str(wheelhouse)]

        if not python.is_file():
            print(f"Creating the Python environment at {MAP_ROOT / '.venv'}", flush=True)
            venv.create(MAP_ROOT / ".venv", with_pip=True)
        if not has_packages(python, packages):
            if subprocess.run([python, "-m", "pip", "--version"], capture_output=True).returncode:
                subprocess.run([python, "-m", "ensurepip", "--default-pip"], check=True)
            subprocess.run(
                [python, "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                 "--only-binary", ":all:", *wheel_args, "-r", str(requirements)],
                check=True,
            )
            subprocess.run([python, "-m", "pip", "check"], check=True)
        subprocess.run([python, "-c", "import pandas, pydeck, shapely, streamlit"], check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"ALUMINA setup failed. {exc}\n")

    print("Setup complete. The pinned map packages are ready.")
    if sys.platform == "win32":
        print("Run Start-Alumina.bat to open the exhibit.")
    else:
        print(f'Run "{python}" "{Path(__file__).with_name("launch.py")}" --no-browser')


if __name__ == "__main__":
    main()

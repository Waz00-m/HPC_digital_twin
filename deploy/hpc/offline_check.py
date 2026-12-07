"""Read-only offline asset/runtime preflight; never installs or downloads anything."""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import importlib.metadata
import hashlib
import json
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


class Assets(HTMLParser):
    def __init__(self): super().__init__(); self.assets = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "img", "source", "iframe"} and attrs.get("src"):
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") in {"stylesheet", "preload", "modulepreload", "icon"}:
            self.assets.append(attrs.get("href", ""))


def audit(check_runtime=False, require_linux=False):
    errors, notes = [], []
    for entry in ("alumina-dashboard/dist/index.html", "alumina-dashboard/dist/energy.html", "foundry-dashboard/ui/world.html",
                  "dashboard/public/index.html", "simulator/public/index.html"):
        path = ROOT / entry
        if not path.is_file(): errors.append(f"Missing {entry}"); continue
        parser = Assets(); parser.feed(path.read_text(encoding="utf-8"))
        for asset in parser.assets:
            if asset.startswith(("data:", "blob:", "#")): continue
            if asset.startswith(("http:", "https:", "//")):
                errors.append(f"Remote runtime asset in {entry}: {asset}")
            elif not (path.parent / urlsplit(asset).path.lstrip("/")).is_file():
                errors.append(f"Missing local asset for {entry}: {asset}")

    app = ROOT / "alumina-dashboard/dist/app.js"
    if app.is_file():
        for specifier in re.findall(r"(?:from\s*|import\s*\(\s*)['\"]([^'\"]+)['\"]", app.read_text(encoding="utf-8")):
            if not specifier.startswith(".") or not (app.parent / specifier).is_file():
                errors.append(f"3D module is not bundled locally: {specifier}")
    for path in (ROOT / "alumina-dashboard/dist/style.css", ROOT / "alumina-dashboard/dist/engineering.css", ROOT / "alumina-dashboard/dist/exhibit.css", ROOT / "foundry-dashboard/ui/dist/world.css"):
        if not path.is_file(): errors.append(f"Missing built CSS: {path.name}"); continue
        for url in re.findall(r"url\(['\"]?(https?://[^)'\"]+)", path.read_text(encoding="utf-8")):
            errors.append(f"Remote CSS resource in {path.name}: {url}")
    world = (ROOT / "foundry-dashboard/ui/world.js").read_text(encoding="utf-8")
    if re.search(r"L\.tileLayer\(\s*['\"]https?://", world): errors.append("The map still requests internet tiles")
    built = ROOT / "foundry-dashboard/ui/dist/world.js"
    if not built.is_file() or not built.read_text(encoding="utf-8").endswith(world):
        errors.append("The map JavaScript bundle needs rebuilding")
    config = (ROOT / "foundry-dashboard/.streamlit/config.toml").read_text(encoding="utf-8")
    if "gatherUsageStats = false" not in config: errors.append("Streamlit usage telemetry is not disabled")
    if "enableStaticServing = true" not in config: errors.append("Local map tile serving is not enabled")
    atlas_dir = ROOT / "foundry-dashboard/static/geography"
    manifest_path = atlas_dir / "manifest.json"
    atlas_files = []
    if not manifest_path.is_file(): errors.append("Offline geography manifest is missing")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        atlas_files = manifest["tiles"] + manifest["assets"]
        for row in atlas_files:
            path = (atlas_dir / row["path"]).resolve()
            if not path.is_relative_to(atlas_dir.resolve()) or not path.is_file():
                errors.append(f"Missing or invalid offline geography asset: {row['path']}")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                errors.append(f"Offline geography hash mismatch: {row['path']}")
    for module in ("models.js", "motion.js", "studio.js", "exhibit-scene.js", "exhibit-clock.js", "stages.js", "energy.js"):
        path = ROOT / "alumina-dashboard/dist" / module
        for specifier in re.findall(r"from\s*['\"]([^'\"]+)['\"]",path.read_text(encoding="utf-8")):
            if not specifier.startswith(".") or not (path.parent / specifier).is_file():
                errors.append(f"Unbundled nested 3D module: {specifier}")
    source_dir = ROOT / "shared/offline-sources"
    catalogue = source_dir / "catalogue.json"
    documents = []
    if not catalogue.is_file(): errors.append("Offline source catalogue is missing")
    else:
        documents = json.loads(catalogue.read_text(encoding="utf-8"))["documents"]
        for row in documents:
            if row["status"] != "available": errors.append(f"Source not archived: {row['title']}"); continue
            filename = row.get("filename", "")
            path = source_dir / filename
            if filename != Path(filename).name or not path.is_file():
                errors.append(f"Missing saved source: {row['title']}"); continue
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                errors.append(f"Saved source hash mismatch: {row['title']}")

    runtime = {"os": platform.system(), "machine": platform.machine(),
               "python": platform.python_version(), "libc": platform.libc_ver()}
    if require_linux and platform.system() != "Linux": errors.append("Run this target check on PARAM Shavak's Linux environment")
    if check_runtime:
        if sys.version_info < (3, 11): errors.append("Python 3.11 or newer is required")
        runtime["packages"] = {}
        pinned = dict(line.strip().split("==", 1) for line in
                      (ROOT / "foundry-dashboard/requirements.txt").read_text().splitlines() if "==" in line)
        for package in ("streamlit", "pandas", "shapely", "pydeck"):
            try:
                runtime["packages"][package] = importlib.metadata.version(package)
                if runtime["packages"][package] != pinned[package]:
                    errors.append(f"Runtime {package} differs from the pinned requirement {pinned[package]}")
            except importlib.metadata.PackageNotFoundError: errors.append(f"Runtime package missing: {package}")
        if not shutil.which("node"): errors.append("Node is required for the SmartBin suite")
        else:
            version = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10)
            runtime["node"] = version.stdout.strip()
            if not runtime["node"] or int(runtime["node"].lstrip("v").split(".")[0]) < 20:
                errors.append("Node 20 or newer is required for the SmartBin suite")
            probe = subprocess.run(["node", "--input-type=module", "-e",
                "for (const name of ['mqtt','aedes']) import.meta.resolve(name)"],
                cwd=ROOT / "simulator", capture_output=True, text=True, timeout=10)
            if probe.returncode: errors.append("SmartBin's local MQTT/ broker Node modules are missing")
    notes.extend([
        "This check does not certify target GPU/browser drivers or block the host network.",
        "SmartBin live mode needs a local Ditto/Mongo/MQTT stack and its preloaded container images.",
        "Python wheels, Node runtime/modules and container images must match the target Linux platform.",
        "No sensor readings or database snapshots are bundled by this preflight.",
    ])
    return {"source_checks_passed": not errors, "errors": errors, "archived_sources": len(documents), "geography_assets":len(atlas_files),
            "runtime": runtime, "notes": notes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-runtime", action="store_true")
    parser.add_argument("--require-linux", action="store_true")
    args = parser.parse_args()
    report = audit(args.check_runtime, args.require_linux)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["source_checks_passed"] else 1)


if __name__ == "__main__": main()

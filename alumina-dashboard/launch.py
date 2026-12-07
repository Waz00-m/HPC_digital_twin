"""Start the 3D experience and India map together using local Python runtimes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parent
MAP_ROOT = ROOT.parent / "foundry-dashboard"
RUNTIME = ROOT.parent / ".runtime"
LOCAL_HTTP = build_opener(ProxyHandler({}))


def health(url):
    try:
        with LOCAL_HTTP.open(url, timeout=2) as response:
            if response.status == 200:
                return response.read().decode("utf-8")
    except (URLError, OSError):
        pass
    return None


def healthy_map(url):
    if health(url + "_stcore/health") != "ok":
        return False
    # Verify the app's static asset as well as Streamlit's framework health.
    try:
        manifest = json.loads(health(url + "app/static/geography/manifest.json") or "null")
        return isinstance(manifest, dict) and bool(manifest.get("tiles"))
    except ValueError:
        return False


def healthy_dashboard(url, simulator_url):
    try:
        result = json.loads(health(url) or "null")
        return (isinstance(result, dict) and result.get("service") == "alumina-dashboard"
                and result.get("simulator_url") == simulator_url)
    except ValueError:
        return False


def port_in_use(port):
    with socket.socket() as connection:
        connection.settimeout(0.5)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def map_venv_python():
    return MAP_ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def stop_service(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def start_service(name, command, cwd, ready):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    output = RUNTIME / f"{name}-launch.stdout.log"
    errors = RUNTIME / f"{name}-launch.stderr.log"
    with output.open("ab") as stdout, errors.open("ab") as stderr:
        process = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=sys.platform != "win32",
            env={**os.environ, "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"},
        )
    try:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if process.poll() is not None:
                detail = errors.read_text(encoding="utf-8", errors="replace")[-2000:]
                raise RuntimeError(f"{name} exited during startup.\n{detail}\nLog: {errors}")
            if ready():
                print(f"Started {name} (PID {process.pid}).", flush=True)
                return process
            time.sleep(0.25)
        raise RuntimeError(f"{name} did not become ready. Check {errors}")
    except (RuntimeError, OSError, KeyboardInterrupt):
        stop_service(process)
        raise


def main():
    parser = argparse.ArgumentParser(description="Start the ALUMINA and India map dashboards.")
    parser.add_argument("--port", type=int, default=8001, help="3D dashboard port (default 8001)")
    parser.add_argument("--map-port", type=int, default=8502, help="India map port (default 8502)")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not all(1 <= port <= 65535 for port in (args.port, args.map_port)) or args.port == args.map_port:
        parser.error("Choose two different ports between 1 and 65535")
    map_url = f"http://127.0.0.1:{args.map_port}/"
    dashboard_url = f"http://127.0.0.1:{args.port}/"
    started = {}

    def map_ready():
        return healthy_map(map_url)

    def dashboard_ready():
        return healthy_dashboard(dashboard_url + "health", map_url)

    try:
        reuse_map = map_ready()
        reuse_dashboard = dashboard_ready()
        if not reuse_map and port_in_use(args.map_port):
            raise RuntimeError(f"Port {args.map_port} is in use by another service. Use --map-port.")
        if not reuse_dashboard and port_in_use(args.port):
            raise RuntimeError(f"Port {args.port} is occupied or uses a different map URL. Use --port.")

        if not reuse_map:
            if not (MAP_ROOT / "app.py").is_file():
                raise RuntimeError(f"The India map source is missing: {MAP_ROOT / 'app.py'}")
            interpreter = map_venv_python()
            if not interpreter.is_file():
                interpreter = sys.executable
            probe = subprocess.run([interpreter, "-c", "import pandas, pydeck, shapely, streamlit"], capture_output=True)
            if probe.returncode:
                raise RuntimeError("Run Setup-Alumina.bat on Windows, or alumina-dashboard/setup.py with Python 3.12.")
            started["foundry-map"] = start_service(
                "foundry-map", [interpreter, "-m", "streamlit", "run", "app.py",
                                "--server.address", "127.0.0.1", "--server.port", str(args.map_port),
                                "--server.headless", "true"], MAP_ROOT, map_ready,
            )
        else:
            print("Reusing the running India map dashboard.", flush=True)

        if not reuse_dashboard:
            started["alumina-dashboard"] = start_service(
                "alumina-dashboard", [sys.executable, str(ROOT / "serve.py"), "--port", str(args.port),
                                      "--simulator-url", map_url, "--no-browser"], ROOT, dashboard_ready,
            )
        else:
            print("Reusing the running 3D dashboard.", flush=True)
        if started:
            RUNTIME.mkdir(parents=True, exist_ok=True)
            pids = {name: process.pid for name, process in started.items()}
            (RUNTIME / "alumina-started.json").write_text(json.dumps(pids, indent=2), encoding="utf-8")
    except (RuntimeError, OSError, KeyboardInterrupt) as error:
        for process in reversed(started.values()):
            stop_service(process)
        parser.exit(1, f"{error or 'Startup interrupted.'}\n")
    print(f"\n3D dashboard: {dashboard_url}\nIndia map:    {map_url}\nLogs:         {RUNTIME}", flush=True)
    if not args.no_browser:
        webbrowser.open(dashboard_url)


if __name__ == "__main__":
    main()

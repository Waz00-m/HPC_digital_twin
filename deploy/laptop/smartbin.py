#!/usr/bin/env python3
"""Set up and control the industrial SmartBin stack on one machine."""

import argparse
from contextlib import contextmanager, suppress
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
LAPTOP = Path(__file__).resolve().parent
VENV = ROOT / "backend/.venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DEFAULT_RUNTIME = ROOT / ".runtime/warehouse-150"
LOCAL = "127.0.0.1"
HTTP = build_opener(ProxyHandler({}))


def executable(name):
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"Install {name} and make it available on PATH.")
    return path


@contextmanager
def lock(path):
    """The OS releases the lock when its holder exits."""
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            if not path.stat().st_size:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError(f"Another SmartBin command holds {path.name}.") from exc
        else:
            import fcntl

            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(f"Another SmartBin command holds {path.name}.") from exc
        yield


def setup(developer):
    executable("node")
    DEFAULT_RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    with lock(DEFAULT_RUNTIME.parent / "warehouse-setup.lock"):
        if not PYTHON.exists():
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        probe = "import aiomqtt, fastapi, pydantic, uvicorn, yaml; assert hasattr(pydantic.BaseModel, 'model_validate')"
        result = subprocess.run([str(PYTHON), "-c", probe], capture_output=True)
        if result.returncode:
            subprocess.run([str(PYTHON), "-m", "ensurepip"], check=True)
            subprocess.run(
                [str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "backend/requirements.txt")], check=True,
            )
        if developer:
            node = executable("node")
            simulator = ROOT / "simulator"
            if subprocess.run([node, "-e", "require('aedes'); require('mqtt')"], cwd=simulator,
                              capture_output=True).returncode:
                npm = executable("npm.cmd" if os.name == "nt" else "npm")
                subprocess.run([npm, "ci"], cwd=simulator, check=True)


def available(port):
    with socket.socket() as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((LOCAL, port))
        except OSError as exc:
            raise RuntimeError(f"Port {port} is occupied. Stop the existing service or choose another port.") from exc


def compose(docker, *args):
    return subprocess.check_output([docker, "compose", "-f", str(ROOT / "mqtt/compose.yml"), *args],
                                   text=True, timeout=120).strip()


def fetch_json(url):
    with HTTP.open(url, timeout=1) as response:
        return json.load(response)


def wait_http(process, url, log_path):
    deadline = time.monotonic() + 20
    while process.poll() is None and time.monotonic() < deadline:
        try:
            with HTTP.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.2)
    raise RuntimeError(f"Service did not become ready. See {log_path}.")


def launch(name, command, port, endpoint, env, runtime, processes):
    log_path = runtime / f"{name}.log"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with log_path.open("ab") as log:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    processes.append(process)
    url = f"http://{LOCAL}:{port}"
    wait_http(process, f"{url}/{endpoint}", log_path)
    return url


def stop_processes(processes):
    for process in reversed(processes):
        if process.poll() is None:
            with suppress(ProcessLookupError):
                if os.name == "nt":
                    # The Windows venv launcher can own a second Python process.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                    if process.poll() is None:
                        process.terminate()
                else:
                    process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def service_env(args, runtime):
    env = os.environ.copy()
    local_broker = not args.udp_only and not (args.mqtt_host or args.mqtt_port)
    if local_broker:
        for name in ("MQTT_USERNAME", "MQTT_PASSWORD", "MQTT_TLS"):
            env.pop(name, None)
    tls = env.get("MQTT_TLS") == "1"
    mqtt_port = 1884 if local_broker else args.mqtt_port or (8883 if tls else 1883)
    backend_url = f"http://{LOCAL}:{args.backend_port}"
    env.update(
        SMARTBIN_CONFIG=str(runtime / "bins.json"), SMARTBIN_DB=str(runtime / "history.sqlite3"),
        SMARTBIN_API_URL=backend_url, SMARTBIN_BACKEND_PORT=str(args.backend_port),
        SMARTBIN_MQTT_ENABLED="0" if args.udp_only else "1", MQTT_HOST=args.mqtt_host or LOCAL,
        MQTT_PORT=str(mqtt_port), MQTT_BROKER_URL=f"mqtt://{LOCAL}:1884",
        SMARTBIN_UDP_BIND=args.udp_bind, SMARTBIN_UDP_PORT=str(args.udp_port or 0),
        SMARTBIN_UDP_GATEWAY=args.udp_gateway or "",
        SMARTBIN_INVENTORY_DIR=str(runtime / "inventory"), SMARTBIN_INDUSTRIAL_HOME="1",
        DASHBOARD_PORT=str(args.dashboard_port), SMARTBIN_BIND_HOST=LOCAL,
        SMARTBIN_INDUSTRIAL_DEVELOPER="1", SMARTBIN_SIMULATOR_FLEET_URL=backend_url + "/api/fleet",
        PORT=str(args.developer_port),
    )
    return env, local_broker


def settings(args):
    fields = ("mqtt_host", "mqtt_port", "udp_only", "udp_bind", "udp_port", "udp_gateway",
              "dashboard_port", "backend_port", "developer", "developer_port")
    return {field: getattr(args, field) for field in fields}


def reply(connection, data):
    connection.sendall(json.dumps(data).encode("utf-8") + b"\n")


def handle_control(listener, state, processes):
    connection, _ = listener.accept()
    try:
        connection.settimeout(2)
        with connection.makefile("rb") as incoming:
            message = incoming.readline(512).decode("ascii")
        token, _, action = message.strip().partition(" ")
        if not secrets.compare_digest(token, state["token"]):
            connection.close()
            return None
        if action == "stop":
            return connection
        if action == "status":
            response = {"dashboard": state["dashboard"], "developer": state["developer"],
                        "healthy": all(process.poll() is None for process in processes),
                        "settings": state["settings"]}
            try:
                response["ingestion"] = fetch_json(state["backend"] + "/health")["ingestion"]
            except (OSError, ValueError, KeyError):
                response["healthy"] = False
            reply(connection, response)
    except (OSError, UnicodeError):
        pass
    connection.close()
    return None


def supervise(args, runtime):
    state_file = runtime / "launcher.json"
    processes = []
    docker = broker = stopping_client = None
    with lock(runtime / "launcher.lock"), socket.socket() as listener:
        listener.bind((LOCAL, 0))
        listener.listen()
        state = {"control_port": listener.getsockname()[1], "token": secrets.token_urlsafe(32),
                 "settings": settings(args)}
        # Publish ownership before launching dependencies. Control replies begin once all services are up.
        pending = runtime / "launcher.tmp"
        pending.write_text(json.dumps(state), encoding="utf-8")
        pending.replace(state_file)
        try:
            ports = [args.dashboard_port, args.backend_port]
            if args.developer:
                ports.append(args.developer_port)
            for port in ports:
                available(port)
            node = executable("node")
            env, local_broker = service_env(args, runtime)
            if local_broker:
                docker = executable("docker")
                active = compose(docker, "ps", "--status", "running", "-q", "mqtt")
                if not active:
                    compose(docker, "up", "-d", "mqtt")
                    broker = compose(docker, "ps", "--status", "running", "-q", "mqtt")
                    active = broker
                if not active or compose(docker, "port", "mqtt", "1883") != f"{LOCAL}:1884":
                    raise RuntimeError(f"Expected the demo broker on {LOCAL}:1884.")
            subprocess.run([node, str(LAPTOP / "warehouse-config.mjs"), env["SMARTBIN_CONFIG"]], check=True)
            state["backend"] = launch(
                "collector", [str(PYTHON), str(LAPTOP / "warehouse-backend.py")],
                args.backend_port, "health", env, runtime, processes,
            )
            state["dashboard"] = launch(
                "dashboard", [node, str(ROOT / "dashboard/server.mjs")],
                args.dashboard_port, "industrial-start", env, runtime, processes,
            )
            state["developer"] = launch(
                "developer", [node, str(ROOT / "simulator/server.mjs")],
                args.developer_port, "health", env, runtime, processes,
            ) if args.developer else None
            while stopping_client is None:
                stopping_client = handle_control(listener, state, processes)
        finally:
            stop_processes(processes)
            error = None
            if broker:
                try:
                    subprocess.run([docker, "stop", broker], check=True, timeout=25)
                except (OSError, subprocess.SubprocessError) as exc:
                    error = f"Could not stop the broker started by SmartBin ({exc})."
            state_file.unlink(missing_ok=True)
            if stopping_client is not None:
                with stopping_client, suppress(OSError):
                    reply(stopping_client, {"error": error} if error else {"stopped": True})
            if error:
                raise RuntimeError(error)


def request(runtime, action, timeout=2):
    state_file = runtime / "launcher.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    try:
        with socket.create_connection((LOCAL, state["control_port"]), timeout=timeout) as connection:
            connection.sendall(f'{state["token"]} {action}\n'.encode("ascii"))
            with connection.makefile("rb") as incoming:
                line = incoming.readline(8192)
            return json.loads(line) if line else None
    except (OSError, ValueError):
        return None


def stop(runtime):
    answer = request(runtime, "stop", 45)
    if answer is None:
        if (runtime / "launcher.json").exists():
            raise RuntimeError("The launcher did not respond. Check launcher.log.")
        print("SmartBin is stopped.")
        return
    if answer.get("error"):
        raise RuntimeError(answer["error"])
    print("SmartBin stopped.")


def show_status(report):
    print(f'Dashboard  {report["dashboard"]}/')
    if report["developer"]:
        print(f'Developer  {report["developer"]}/')
    mqtt = report.get("ingestion", {}).get("mqtt", {})
    udp = report.get("ingestion", {}).get("udp", {})
    if mqtt.get("enabled"):
        state = "connected" if mqtt["connected"] else "connecting"
        print(f'MQTT       {mqtt["host"]}:{mqtt["port"]} ({state})')
    if udp.get("enabled"):
        print(f'UDP        {udp["bind"]}:{udp["port"]}')


def start(args, runtime):
    if args.restart:
        stop(runtime)
    report = request(runtime, "status")
    if report:
        if not report["healthy"] or report["settings"] != settings(args):
            raise RuntimeError("SmartBin is running with different settings or a stopped service. Use start --restart.")
        show_status(report)
        return
    setup(args.developer)
    runtime.mkdir(parents=True, exist_ok=True)
    log_path = runtime / "launcher.log"
    flags = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with log_path.open("ab") as log:
        process = subprocess.Popen(
            [sys.executable, __file__, *sys.argv[1:], "--supervise"],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **flags,
        )
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        report = request(runtime, "status", .5)
        if report and report["settings"] == settings(args) and report["healthy"]:
            show_status(report)
            return
        if process.poll() is not None:
            break
        time.sleep(.2)
    raise RuntimeError(f"SmartBin did not start. See {log_path}.")


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("use a port from 1 to 65535")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "start", "status", "stop"):
        command = commands.add_parser(name)
        if name != "setup":
            command.add_argument("--runtime", type=Path, default=DEFAULT_RUNTIME)
        if name in ("setup", "start"):
            command.add_argument("--developer", action="store_true")
        if name == "start":
            command.add_argument("--restart", action="store_true")
            command.add_argument("--supervise", action="store_true", help=argparse.SUPPRESS)
            command.add_argument("--dashboard-port", type=port, default=4331)
            command.add_argument("--backend-port", type=port, default=4334)
            command.add_argument("--developer-port", type=port, default=4338)
            command.add_argument("--mqtt-host")
            command.add_argument("--mqtt-port", type=port)
            command.add_argument("--udp-only", action="store_true")
            command.add_argument("--udp-port", type=port)
            command.add_argument("--udp-bind", default=LOCAL)
            command.add_argument("--udp-gateway")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.error("Use Python 3.12 or newer.")
    if args.command == "setup":
        setup(args.developer)
        print(f"SmartBin setup ready in {VENV}.")
        return
    runtime = args.runtime.resolve()
    if args.command == "stop":
        stop(runtime)
    elif args.command == "status":
        report = request(runtime, "status")
        if not report or not report["healthy"]:
            raise RuntimeError("SmartBin is stopped or a managed service is unavailable.")
        show_status(report)
    else:
        if args.udp_only and (not args.udp_port or args.mqtt_host or args.mqtt_port):
            parser.error("--udp-only requires --udp-port and no MQTT options.")
        if not args.udp_port and (args.udp_bind != LOCAL or args.udp_gateway):
            parser.error("--udp-bind and --udp-gateway require --udp-port.")
        if args.udp_port:
            ipaddress.IPv4Address(args.udp_bind)
            if args.udp_gateway:
                ipaddress.IPv4Address(args.udp_gateway)
        if args.developer and (args.udp_only or args.mqtt_host or args.mqtt_port):
            parser.error("--developer uses the local demo MQTT broker.")
        if args.developer and len(os.getenv("SMARTBIN_DEVELOPER_PASSWORD", "")) < 12:
            parser.error("Set SMARTBIN_DEVELOPER_PASSWORD to at least 12 characters.")
        if len({args.backend_port, args.dashboard_port, *([args.developer_port] if args.developer else [])}) < 2 + args.developer:
            parser.error("Set distinct HTTP ports for each service.")
        if args.supervise:
            def terminate(_signum, _frame):
                raise KeyboardInterrupt

            signal.signal(signal.SIGTERM, terminate)
            supervise(args, runtime)
        else:
            start(args, runtime)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"SmartBin: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)

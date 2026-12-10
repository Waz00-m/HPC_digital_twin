#!/usr/bin/env python3
"""Set up and control the industrial SmartBin stack on one machine."""

import argparse
from contextlib import contextmanager, suppress
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shlex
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
LOG_NAME = "collector.log"
PROFILE_NAME = "start-options.json"
UDP_FORMAT_ENV = {
    "udp_bin_field": "SMARTBIN_UDP_BIN_FIELD",
    "udp_weight_field": "SMARTBIN_UDP_WEIGHT_FIELD",
    "udp_weight_unit": "SMARTBIN_UDP_WEIGHT_UNIT",
}
START_DEFAULTS = {
    "mqtt_host": None, "mqtt_port": None, "mqtt_tls": False,
    "udp_only": False, "udp_bind": LOCAL, "udp_port": None, "udp_gateway": None,
    **dict.fromkeys(UDP_FORMAT_ENV),
    "dashboard_port": 4331, "backend_port": 4334, "developer": False, "developer_port": 4338,
}


class LockBusy(RuntimeError):
    pass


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
                raise LockBusy(f"Another SmartBin command holds {path.name}.") from exc
        else:
            import fcntl

            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LockBusy(f"Another SmartBin command holds {path.name}.") from exc
        yield


def setup(developer):
    node = executable("node")
    installed = False
    DEFAULT_RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    with lock(DEFAULT_RUNTIME.parent / "warehouse-setup.lock"):
        if not PYTHON.exists():
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
            installed = True
        probe = "import aiomqtt, fastapi, pydantic, uvicorn, yaml; assert hasattr(pydantic.BaseModel, 'model_validate')"
        result = subprocess.run([str(PYTHON), "-c", probe], capture_output=True)
        if result.returncode:
            subprocess.run([str(PYTHON), "-m", "ensurepip"], check=True)
            subprocess.run(
                [str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "backend/requirements.txt")], check=True,
            )
            installed = True
        if developer:
            simulator = ROOT / "simulator"
            if subprocess.run([node, "-e", "require('aedes'); require('mqtt')"], cwd=simulator,
                              capture_output=True).returncode:
                npm = executable("npm.cmd" if os.name == "nt" else "npm")
                subprocess.run([npm, "ci"], cwd=simulator, check=True)
                installed = True
    return installed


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


def launch(name, command, port, endpoint, env, runtime):
    log_path = runtime / f"{name}.log"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with log_path.open("ab") as log:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    try:
        wait_http(process, f"http://{LOCAL}:{port}/{endpoint}", log_path)
    except (RuntimeError, KeyboardInterrupt):
        stop_processes([process])
        raise
    return process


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
        for name in ("MQTT_USERNAME", "MQTT_PASSWORD"):
            env.pop(name, None)
    mqtt_port = 1884 if local_broker else args.mqtt_port or (8883 if args.mqtt_tls else 1883)
    backend_url = f"http://{LOCAL}:{args.backend_port}"
    env.update(
        SMARTBIN_CONFIG=str(runtime / "bins.json"), SMARTBIN_DB=str(runtime / "history.sqlite3"),
        SMARTBIN_API_URL=backend_url, SMARTBIN_BACKEND_PORT=str(args.backend_port),
        SMARTBIN_MQTT_ENABLED="0" if args.udp_only else "1", MQTT_HOST=args.mqtt_host or LOCAL,
        MQTT_PORT=str(mqtt_port), MQTT_TLS="1" if args.mqtt_tls else "0",
        MQTT_BROKER_URL=f"mqtt://{LOCAL}:1884",
        SMARTBIN_UDP_BIND=args.udp_bind, SMARTBIN_UDP_PORT=str(args.udp_port or 0),
        SMARTBIN_UDP_GATEWAY=args.udp_gateway or "",
        SMARTBIN_TELEMETRY_VERBOSE="1", SMARTBIN_INDUSTRIAL_HOME="1",
        DASHBOARD_PORT=str(args.dashboard_port), SMARTBIN_BIND_HOST=LOCAL,
        SMARTBIN_INDUSTRIAL_DEVELOPER="1", SMARTBIN_SIMULATOR_FLEET_URL=backend_url + "/api/fleet",
        PORT=str(args.developer_port), PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
    )
    for setting, name in UDP_FORMAT_ENV.items():
        env[name] = getattr(args, setting) or ""
    return env, local_broker


def settings(args):
    return {field: getattr(args, field) for field in START_DEFAULTS}


def resolve_start_options(args, runtime):
    options = START_DEFAULTS.copy()
    if not any(hasattr(args, key) for key in options):
        # A plain start uses the last working profile. Use an existing
        # supervisor's settings as a fallback when upgrading an older layout.
        profile = runtime / PROFILE_NAME
        try:
            saved = json.loads(profile.read_text(encoding="utf-8"))
        except FileNotFoundError:
            saved = {}
            with suppress(FileNotFoundError):
                saved = json.loads((runtime / "launcher.json").read_text(encoding="utf-8"))["settings"]
        options.update({key: saved[key] for key in options if key in saved})
    for setting, name in UDP_FORMAT_ENV.items():
        if os.environ.get(name):
            options[setting] = os.environ[name]
    if "MQTT_TLS" in os.environ:
        options["mqtt_tls"] = os.environ["MQTT_TLS"] == "1"
    for key, value in options.items():
        if not hasattr(args, key):
            setattr(args, key, value)
    if not (args.mqtt_host or args.mqtt_port):
        args.mqtt_tls = False
    if not args.udp_port:
        for setting in UDP_FORMAT_ENV:
            setattr(args, setting, None)


def write_runtime_json(path, data):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data), encoding="utf-8")
    pending.replace(path)


def reply(connection, data):
    connection.sendall(json.dumps(data).encode("utf-8") + b"\n")


class Stack:
    def __init__(self, args, runtime):
        self.args = args
        self.runtime = runtime
        self.env, local_broker = service_env(args, runtime)
        self.docker = executable("docker") if local_broker else None
        self.owned_broker = None
        self.node = executable("node")
        self.services = {
            "collector": ([str(PYTHON), str(LAPTOP / "warehouse-backend.py")], args.backend_port, "health"),
            "dashboard": ([self.node, str(ROOT / "dashboard/server.mjs")], args.dashboard_port, "industrial-start"),
        }
        if args.developer:
            self.services["developer"] = (
                [self.node, str(ROOT / "simulator/server.mjs")], args.developer_port, "health",
            )
        self.processes = {}

    def running(self, name):
        process = self.processes.get(name)
        return process is not None and process.poll() is None

    def ensure(self):
        started = []
        missing = [name for name in self.services if not self.running(name)]
        for name in missing:
            available(self.services[name][1])
        if self.docker:
            active = compose(self.docker, "ps", "--status", "running", "-q", "mqtt")
            if not active:
                compose(self.docker, "up", "-d", "mqtt")
                active = self.owned_broker = compose(self.docker, "ps", "--status", "running", "-q", "mqtt")
                started.append("MQTT broker")
            if not active or compose(self.docker, "port", "mqtt", "1883") != f"{LOCAL}:1884":
                raise RuntimeError(f"Expected the demo broker on {LOCAL}:1884.")
        if "collector" in missing:
            subprocess.run(
                [self.node, str(LAPTOP / "warehouse-config.mjs"), self.env["SMARTBIN_CONFIG"]], check=True,
            )
        for name in missing:
            command, port, endpoint = self.services[name]
            self.processes[name] = launch(name, command, port, endpoint, self.env, self.runtime)
            started.append(name)
        return started

    def status(self):
        services = {name: self.running(name) for name in self.services}
        response = {
            "dashboard": f"http://{LOCAL}:{self.args.dashboard_port}",
            "developer": f"http://{LOCAL}:{self.args.developer_port}" if self.args.developer else None,
            "healthy": all(services.values()),
            "services": services,
            "settings": settings(self.args),
        }
        if services["collector"]:
            try:
                response["ingestion"] = fetch_json(f"http://{LOCAL}:{self.args.backend_port}/health")["ingestion"]
            except (OSError, ValueError, KeyError):
                response["healthy"] = False
        return response

    def stop(self):
        stop_processes(list(self.processes.values()))
        if self.owned_broker:
            try:
                subprocess.run([self.docker, "stop", self.owned_broker], check=True, timeout=25)
            except (OSError, subprocess.SubprocessError) as exc:
                return f"Could not stop the broker started by SmartBin ({exc})."
        return None


def handle_control(listener, state, stack):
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
            reply(connection, stack.status())
        if action == "ensure":
            try:
                started = stack.ensure()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                reply(connection, {"error": str(exc)})
            else:
                reply(connection, {**stack.status(), "started": started})
    except (OSError, UnicodeError):
        pass
    connection.close()
    return None


def supervise(args, runtime):
    state_file = runtime / "launcher.json"
    stack = Stack(args, runtime)
    stopping_client = None
    with lock(runtime / "launcher.lock"), socket.socket() as listener:
        listener.bind((LOCAL, 0))
        listener.listen()
        state = {"control_port": listener.getsockname()[1], "token": secrets.token_urlsafe(32),
                 "settings": settings(args)}
        # Publish ownership before launching dependencies. Control replies begin once all services are up.
        write_runtime_json(state_file, state)
        try:
            stack.ensure()
            write_runtime_json(runtime / PROFILE_NAME, state["settings"])
            while stopping_client is None:
                stopping_client = handle_control(listener, state, stack)
        finally:
            error = stack.stop()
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
        address = f'{udp["bind"]}:{udp["port"]}'
        if udp["listening"]:
            print(f"UDP        {address} (listening)")
        else:
            print(f"UDP        {address} (not listening)", file=sys.stderr)
            if udp.get("error"):
                print(f'           {udp["error"]}', file=sys.stderr)
            print("           Free the gateway port or configure forwarding, then run start --restart.", file=sys.stderr)


def tail_log(runtime, once=False, window=False):
    log = runtime / LOG_NAME
    if not log.is_file():
        raise RuntimeError(f"No collector log yet. Start SmartBin to create {log}.")
    with log.open("rb") as stream:
        size = stream.seek(0, os.SEEK_END)
        offset = max(0, size - 32_768)
        stream.seek(offset)
        if offset:
            stream.readline()
        recent = stream.read().decode("utf-8", errors="replace").splitlines()[-35:]
        for line in recent:
            print(line, flush=True)
        while not once and (not window or (runtime / "launcher.json").is_file()):
            line = stream.readline()
            if line:
                print(line.decode("utf-8", errors="replace").rstrip("\r\n"), flush=True)
            else:
                time.sleep(.25)


def terminal_command(runtime):
    follow = [sys.executable, str(LAPTOP / "smartbin.py"), "logs", "--runtime", str(runtime), "--window"]
    if os.name == "nt":
        return follow, {"creationflags": subprocess.CREATE_NEW_CONSOLE}
    if sys.platform == "darwin":
        if not os.environ.get("SSH_TTY"):
            command_file = runtime / "collector-logs.command"
            command_file.write_text("#!/bin/bash\nexec " + shlex.join(follow) + "\n", encoding="utf-8")
            command_file.chmod(0o700)
            return ["/usr/bin/open", "-a", "Terminal", str(command_file)], {}
        return None
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        for name, options in (
            ("gnome-terminal", ["--title=SmartBin telemetry", "--"]),
            ("konsole", ["-p", "tabtitle=SmartBin telemetry", "-e"]),
            ("xfce4-terminal", ["--title=SmartBin telemetry", "--execute"]),
            ("x-terminal-emulator", ["-e"]),
            ("xterm", ["-T", "SmartBin telemetry", "-e"]),
        ):
            terminal = shutil.which(name)
            if terminal:
                return [terminal, *options, *follow], {}
    return None


def open_log_window(runtime):
    marker = runtime / "collector-window.pending"
    try:
        with lock(runtime / "collector-window-launch.lock"):
            try:
                with lock(runtime / "collector-window.lock"):
                    pass
            except LockBusy:
                return True
            with suppress(FileNotFoundError):
                if time.time() - marker.stat().st_mtime < 10:
                    return True
            terminal = terminal_command(runtime)
            if not terminal:
                return False
            marker.touch()
            command, options = terminal
            if os.name != "nt":
                options.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
            try:
                subprocess.Popen(command, **options)
            except OSError:
                marker.unlink(missing_ok=True)
                return False
    except LockBusy:
        return True
    except OSError:
        return False
    return True


def finish_start(args, runtime, report):
    show_status(report)
    if not args.no_logs_window and open_log_window(runtime):
        return
    print(f"Collector log  {runtime / LOG_NAME}")
    if not args.no_logs_window:
        print("To follow readings in a terminal, run the SmartBin logs command.")


def start(args, runtime):
    if args.restart:
        stop(runtime)
    report = request(runtime, "status")
    if report:
        if report["settings"] != settings(args):
            raise RuntimeError("SmartBin is running with different settings. Use start --restart to change them.")
        if "services" in report:
            repair = request(runtime, "ensure", 240)
            if repair is None or repair.get("error"):
                raise RuntimeError(repair["error"] if repair else "The SmartBin launcher did not respond.")
            report = repair
            if report["started"]:
                print("Started " + ", ".join(report["started"]) + ".")
            else:
                print("SmartBin is already running.")
        else:
            print("SmartBin is already running.")
        if not report["healthy"]:
            raise RuntimeError("A SmartBin service is unavailable. Check the logs or use start --restart.")
        finish_start(args, runtime, report)
        return
    setup(args.developer)
    runtime.mkdir(parents=True, exist_ok=True)
    log_path = runtime / "launcher.log"
    flags = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    command = [sys.executable, __file__, "start", "--runtime", str(runtime), "--supervise"]
    for field, value in settings(args).items():
        option = "--" + field.replace("_", "-")
        if value is True:
            command.append(option)
        elif value is not None and value is not False:
            command.extend((option, str(value)))
    with log_path.open("ab") as log:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **flags,
        )
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        report = request(runtime, "status", .5)
        if report and report["settings"] == settings(args) and report["healthy"]:
            finish_start(args, runtime, report)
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


def configure_udp(args):
    def prompt(label, validate, default=None):
        hint = f" [{default}]" if default is not None else ""
        while True:
            try:
                value = input(f"{label}{hint}: ").strip()
            except EOFError as exc:
                raise RuntimeError("Enter the receiver settings interactively or use --udp-port and --udp-bind.") from exc
            if not value and default is not None:
                return default
            try:
                return validate(value)
            except (ValueError, argparse.ArgumentTypeError):
                print("Invalid value. Try again.")

    saved_port = args.udp_port
    args.udp_port = prompt("ESP32 UDP destination port (1-65535)", port, saved_port)
    args.udp_bind = str(prompt("This receiver's LAN IPv4 address", ipaddress.IPv4Address,
                               args.udp_bind if saved_port is not None else None))
    if not (args.mqtt_host or args.mqtt_port or args.developer):
        args.udp_only = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "start", "status", "stop", "logs"):
        command = commands.add_parser(name, aliases=["run"] if name == "start" else [])
        if name != "setup":
            command.add_argument("--runtime", type=Path, default=DEFAULT_RUNTIME)
        if name in ("setup", "start"):
            command.add_argument("--developer", action="store_true",
                                 default=False if name == "setup" else argparse.SUPPRESS)
        if name == "logs":
            command.add_argument("--once", action="store_true", help="print recent lines without following updates")
            command.add_argument("--window", action="store_true", help=argparse.SUPPRESS)
        if name == "start":
            command.add_argument("--restart", action="store_true")
            command.add_argument("--configure", action="store_true", help="prompt for the UDP port and receiver address")
            command.add_argument("--no-logs-window", action="store_true", help="keep logs in a file for headless use")
            command.add_argument("--supervise", action="store_true", help=argparse.SUPPRESS)
            for field in START_DEFAULTS:
                if field == "developer":
                    continue
                kwargs = {"default": argparse.SUPPRESS}
                if field in ("udp_only", "mqtt_tls"):
                    kwargs["action"] = "store_true"
                elif field.endswith("_port"):
                    kwargs["type"] = port
                elif field == "udp_weight_unit":
                    kwargs["choices"] = ("g", "kg")
                command.add_argument("--" + field.replace("_", "-"), **kwargs)
    args = parser.parse_args(sys.argv[1:] or ["run"])
    if sys.version_info < (3, 12):
        parser.error("Use Python 3.12 or newer.")
    if args.command == "setup":
        if setup(args.developer):
            print(f"SmartBin setup ready in {VENV}.")
        else:
            print(f"SmartBin is already installed in {VENV}.")
        print("Next, run: bash deploy/laptop/smartbin.sh run")
        return
    runtime = args.runtime.resolve()
    if args.command == "stop":
        stop(runtime)
    elif args.command == "logs":
        if args.window:
            try:
                with lock(runtime / "collector-window.lock"):
                    (runtime / "collector-window.pending").unlink(missing_ok=True)
                    tail_log(runtime, window=True)
            except LockBusy:
                pass
        else:
            tail_log(runtime, once=args.once)
    elif args.command == "status":
        report = request(runtime, "status")
        if not report or not report["healthy"]:
            raise RuntimeError("SmartBin is stopped or a managed service is unavailable.")
        show_status(report)
    else:
        explicit_udp = hasattr(args, "udp_port")
        resolve_start_options(args, runtime)
        if not args.supervise and (args.configure or (args.command == "run" and not explicit_udp)):
            configure_udp(args)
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

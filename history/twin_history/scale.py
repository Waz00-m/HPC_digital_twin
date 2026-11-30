"""Laptop/offline/HPC entry point. Standard library only; Docker is optional."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import sys
import time
import uuid

from .fleet import base_bins, iter_fleet, write_fleet
from .profiles import ROOT, describe, load_profile
from .store import Store, canonical, utc_now
from .streaming import stage_database, stream_export
from .workloads import allocated_cpus, run_jobs, verify_inputs, write_json


def generate_history(profile, directory, base_owl=None):
    directory = Path(directory).resolve(); directory.mkdir(parents=True, exist_ok=True)
    database = directory / "history.sqlite3"
    if database.exists():
        raise ValueError("Choose a new dataset directory. Existing history will not be overwritten.")
    rows = profile["warehouses"] * profile["bins_per_warehouse"] * profile["steps"]
    if rows > profile["row_budget"]:
        raise ValueError("Requested rows exceed the profile row budget.")
    if shutil.disk_usage(directory).free < rows * 3072 + 64000000:
        raise ValueError("Insufficient disk headroom for this bounded synthetic dataset.")
    fleet = write_fleet(profile, directory / "fleet", base_owl)
    templates = base_bins(profile, base_owl)
    store = Store(database)
    started = time.perf_counter(); first_at = utc_now(); previous_at = ""; peak_batch = 0
    try:
        store.bind_source("synthetic://smartbin/offline", "smartbin-scale")
        with store.connection() as con:
            con.execute("INSERT INTO metadata(key,value) VALUES ('input_kind','synthetic-offline')")
        origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for step in range(profile["steps"]):
            at = utc_now()
            while at <= previous_at:
                time.sleep(.001); at = utc_now()
            previous_at = at
            simulation_time = (origin + timedelta(seconds=step * profile["simulation_step_seconds"])).isoformat().replace("+00:00", "Z")
            batch = []
            for item in iter_fleet(profile, templates):
                if item["attributes"]["type"] != "SmartBin":
                    continue
                attrs = item["attributes"]
                digest = hashlib.sha256((str(profile["seed"]) + ":" + item["thingId"]).encode()).digest()
                # A held reading deliberately tests repeated weights and original receipt times.
                weight = round(attrs["capacityKg"] * (.2 + int.from_bytes(digest[:4], "big") % 10000 / 10000), 6)
                attrs["simulation"] = {"time": simulation_time, "seed": profile["seed"], "mode": "hold", "isSynthetic": True}
                item.update(_revision=step + 1, _modified=simulation_time,
                    features={"load": {"properties": {"weightKg": weight, "unit": "kg", "warehouseId": attrs["warehouseId"],
                        "receivedAt": first_at, "source": "synthetic-offline"}}})
                batch.append(item)
                if len(batch) == profile["batch_size"]:
                    peak_batch = max(peak_batch, len(batch)); store.record_sample_batch(batch, at); batch = []
            if batch:
                peak_batch = max(peak_batch, len(batch)); store.record_sample_batch(batch, at)
        metrics = store.metrics()
    finally:
        store.close()
    result = {"profile": profile, "database": str(database), "input_kind": "synthetic-offline", "fleet": fleet,
        "rows": metrics["counts"]["samples"], "peak_batch_rows": peak_batch,
        "elapsed_seconds": time.perf_counter() - started,
        "clock": "sampled_at is wall capture time; simulation_time is generated virtual time in Thing attributes and stream exports",
        "throughput_scope": "Synthetic Thing-shaped states written directly to an isolated DB; MQTT/Ditto transport is bypassed and not benchmarked."}
    write_json(directory / "dataset.json", result)
    return result


def doctor():
    return {"platform": platform.platform(), "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "available_cpus": allocated_cpus(), "slurm": shutil.which("sbatch"), "pbs": shutil.which("qsub"),
        "docker": shutil.which("docker"), "gpu_probe": shutil.which("nvidia-smi"),
        "note": "No hardware, scheduler, container permission or model GPU support is inferred from the PARAM Shavak name."}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resource-bounded laptop development and portable HPC model jobs")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    for name in ("plan", "fleet", "run"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--profile", default="laptop")
        if name != "plan":
            cmd.add_argument("--output", type=Path)
            cmd.add_argument("--base-owl", type=Path)
        if name == "run":
            cmd.add_argument("--execute-hpc", action="store_true", help="Explicitly allow the larger hpc generation profile")
            cmd.add_argument("--no-models", action="store_true")
    models = commands.add_parser("models")
    models.add_argument("--db", type=Path, required=True); models.add_argument("--output", type=Path, required=True)
    models.add_argument("--profile", default="laptop"); models.add_argument("--workers", type=int)
    models.add_argument("--adapter", type=Path); models.add_argument("--partition", choices=("warehouse", "fleet"), default="warehouse")
    models.add_argument("--since"); models.add_argument("--until")
    models.add_argument("--scratch", type=Path)
    verify = commands.add_parser("verify-inputs")
    verify.add_argument("--directory", type=Path, required=True); verify.add_argument("--task", required=True)
    stage = commands.add_parser("stage")
    stage.add_argument("--db", type=Path, required=True); stage.add_argument("--output", type=Path, required=True)
    export = commands.add_parser("export")
    export.add_argument("--db", type=Path, required=True); export.add_argument("--output", type=Path, required=True)
    export.add_argument("--format", choices=("csv", "jsonl"), default="csv")
    export.add_argument("--batch-size", type=int, default=500); export.add_argument("--warehouse-id")
    export.add_argument("--since"); export.add_argument("--until"); export.add_argument("--include-thing", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        result = doctor()
    elif args.command == "verify-inputs":
        result = verify_inputs(args.directory, args.task)
    elif args.command == "stage":
        result = stage_database(args.db, args.output)
    elif args.command == "export":
        result = stream_export(args.db, args.output, format=args.format, batch_size=args.batch_size, warehouse_id=args.warehouse_id,
                               since=args.since, until=args.until, include_thing=args.include_thing)
    else:
        profile = load_profile(args.profile)
        if args.command == "plan":
            result = describe(profile)
        elif args.command == "models":
            result = run_jobs(args.db, args.output, profile, workers=args.workers, adapter=args.adapter,
                              partition=args.partition, since=args.since, until=args.until, scratch=args.scratch)
        else:
            output = args.output or ROOT / ".runtime" / profile["name"] / ("dataset-" + str(uuid.uuid4()))
            if args.command == "fleet":
                result = write_fleet(profile, output, args.base_owl)
            else:
                if profile["name"] == "hpc" and not args.execute_hpc:
                    raise ValueError("Use --execute-hpc only on an allocated machine with sufficient disk; use offline-scale for bounded laptop checks.")
                result = generate_history(profile, output, args.base_owl)
                if not args.no_models:
                    result["model_jobs"] = run_jobs(result["database"], output / "results", profile)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    if result.get("status") == "failed" or result.get("model_jobs", {}).get("status") == "failed":
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr); raise SystemExit(1)

"""Warehouse model tasks run locally or on one allocated HPC node."""
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import hashlib
import json
import multiprocessing
import os
import shutil
from pathlib import Path
import time
import uuid

from .models import PIPELINE_CHECK, load_adapter
from .store import Store, canonical, utc_now
from .streaming import INPUT_COLUMNS, iter_input_batches, stage_database


def allocated_cpus():
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    value = os.getenv("SLURM_CPUS_PER_TASK")
    if value:
        cpus = min(cpus, int(value))
    return max(1, cpus)


def write_json(path, value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(data)


def _task(database, output, warehouse, batch_size, max_rows, watermark, since, until, adapter_path):
    started = time.perf_counter(); run_id = str(uuid.uuid4())
    manifest = {"run_id": run_id, "warehouse_id": warehouse, "input_columns": list(INPUT_COLUMNS),
        "upper_sample_id": watermark, "sample_ids": [], "snapshot_ids": [], "excluded_sample_ids": [],
        "window": {"since": since, "until": until}, "input_database": database}
    try:
        adapter = load_adapter(adapter_path) if adapter_path else PIPELINE_CHECK
        if warehouse is not None and adapter.partition_by != "warehouse_id":
            raise ValueError("This adapter has not declared independent warehouse tasks. Set PARTITION_BY='warehouse_id' only if valid for the model, or choose --partition fleet.")
        rows, selected = [], 0
        for batch in iter_input_batches(database, warehouse_id=warehouse, batch_size=batch_size, upper_sample_id=watermark, since=since, until=until):
            selected += len(batch)
            if selected > max_rows:
                raise ValueError("Model task exceeds max_rows_per_task; narrow the time window. The model was not called on a truncated or arbitrarily split window.")
            for row in batch:
                if row["quality"] != "valid":
                    manifest["excluded_sample_ids"].append(row["sample_id"]); continue
                rows.append(row)
        if not rows:
            raise ValueError("No valid bin samples exist for this task.")
        if any(any(row.get(column) is None for column in adapter.required_columns) for row in rows):
            raise ValueError("Required model input is missing.")
        manifest.update(sample_ids=[row["sample_id"] for row in rows], snapshot_ids=[row["snapshot_id"] for row in rows],
                        input_sha256=hashlib.sha256(canonical(rows).encode()).hexdigest())
        result = adapter.run(rows, manifest)
        if len(canonical(result).encode()) > 5000000:
            raise ValueError("Model task output exceeds 5 MB.")
        record = {"run_id": run_id, "status": "completed", "model_name": adapter.name,
                  "model_version": adapter.version, "manifest": manifest, "output": result}
    except Exception as error:
        record = {"run_id": run_id, "status": "failed", "manifest": manifest,
                  "error": type(error).__name__ + ": " + str(error)}
    record["elapsed_seconds"] = time.perf_counter() - started
    key = hashlib.sha256((warehouse or "whole-fleet").encode()).hexdigest()[:20]
    name = "task-" + key + ".json"
    write_json(Path(output) / name, record)
    return {"warehouse_id": warehouse, "run_id": run_id, "status": record["status"],
            "rows": len(manifest["sample_ids"]), "result": name, "elapsed_seconds": record["elapsed_seconds"]}


def run_jobs(database, directory, profile, *, workers=None, adapter=None, partition="warehouse", since=None, until=None, scratch=None):
    workers = profile["workers"] if workers is None else workers
    if not isinstance(workers, int) or isinstance(workers, bool) or not 1 <= workers <= min(256, allocated_cpus()):
        raise ValueError("Workers must fit the available CPU allocation (" + str(allocated_cpus()) + ").")
    if partition not in ("warehouse", "fleet") or (partition == "fleet" and workers != 1):
        raise ValueError("Use warehouse tasks, or fleet with exactly one worker for a coupled model.")
    if workers > 1:
        # Child libraries must not multiply process count by BLAS thread count.
        for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[name] = "1"
    output = Path(directory).resolve() / ("run-" + str(uuid.uuid4()))
    output.mkdir(parents=True, exist_ok=False)
    staged = stage_database(database, output / "input.sqlite3")
    execution_database = staged["database"]
    if scratch:
        local = Path(scratch).resolve() / ("smartbin-" + output.name)
        local.mkdir(parents=True, exist_ok=False)
        execution_database = str(local / "input.sqlite3")
        shutil.copyfile(staged["database"], execution_database)
    store = Store(staged["database"], readonly=True)
    try:
        with store.read_connection() as con:
            watermark = con.execute("SELECT COALESCE(MAX(sample_id),0) FROM samples").fetchone()[0]
            warehouses = [row[0] for row in con.execute("SELECT DISTINCT s.warehouse_id FROM samples p JOIN snapshots s ON p.snapshot_id=s.snapshot_id WHERE s.model_type='SmartBin' ORDER BY s.warehouse_id")]
        if not warehouses or any(value is None for value in warehouses):
            raise ValueError("The staged input must contain bin samples with warehouse identities.")
    finally:
        store.close()
    tasks = warehouses if partition == "warehouse" else [None]
    identity = str(Path(adapter).resolve(strict=True)) if adapter else None
    started = time.perf_counter()
    index = {"status": "running", "created_at": utc_now(), "profile": profile, "workers": workers,
             "partition": partition, "input": staged, "upper_sample_id": watermark,
             "adapter_supplied": adapter is not None, "builtin_pipeline_check": adapter is None, "tasks": []}
    write_json(output / "started.json", index)
    def args(task):
        return (execution_database, str(output), task, profile["batch_size"], profile["max_rows_per_task"], watermark, since, until, identity)
    if workers == 1:
        index["tasks"] = [_task(*args(task)) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            remaining, pending = iter(tasks), {}
            while True:
                while len(pending) < workers * 2:
                    try:
                        task = next(remaining)
                    except StopIteration:
                        break
                    future = pool.submit(_task, *args(task)); pending[future] = task
                if not pending:
                    break
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    index["tasks"].append(future.result()); del pending[future]
    index["tasks"].sort(key=lambda item: item["warehouse_id"] or "")
    index.update(status="failed" if any(t["status"] != "completed" for t in index["tasks"]) else "completed",
                 elapsed_seconds=time.perf_counter() - started, result_directory=str(output),
                 input_rows=sum(t["rows"] for t in index["tasks"]),
                 throughput_scope="Offline SQLite-to-adapter processing, not MQTT/DITTO ingestion or HPC hardware validation.")
    write_json(output / "results.json", index)
    return index


def verify_inputs(directory, task_name):
    directory = Path(directory).resolve()
    task = (directory / task_name).resolve()
    if not task.is_relative_to(directory) or task.parent != directory:
        raise ValueError("Choose a task JSON directly inside the result directory.")
    index = json.loads((directory / "results.json").read_text(encoding="utf-8"))
    record = json.loads(task.read_text(encoding="utf-8")); manifest = record["manifest"]
    if record["status"] != "completed":
        raise ValueError("A failed task has no completed input manifest to verify.")
    database = directory / "input.sqlite3"
    digest = hashlib.sha256()
    with database.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != index["input"]["sha256"]:
        raise ValueError("Archived model input database has changed.")
    rows = []
    for batch in iter_input_batches(database, warehouse_id=manifest["warehouse_id"], upper_sample_id=manifest["upper_sample_id"],
            since=manifest["window"]["since"], until=manifest["window"]["until"]):
        rows.extend(row for row in batch if row["quality"] == "valid")
    if [row["sample_id"] for row in rows] != manifest["sample_ids"] or hashlib.sha256(canonical(rows).encode()).hexdigest() != manifest["input_sha256"]:
        raise ValueError("Model input rows do not match their recorded provenance.")
    return {"verified": True, "run_id": record["run_id"], "input_rows": len(rows), "input_sha256": manifest["input_sha256"]}

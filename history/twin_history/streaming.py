"""Bounded DB reads and portable, consistent snapshots for compute jobs."""
import csv
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import os

from .store import FEATURE_COLUMNS, Store, canonical, timestamp

INPUT_COLUMNS = ("sample_id", "sampled_at") + FEATURE_COLUMNS + ("simulation_time", "input_kind")


def stage_database(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file() or destination.exists() or source == destination:
        raise ValueError("Stage an existing DB into a new destination file, never over an existing database.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=30)) as read:
        with closing(sqlite3.connect(destination)) as write:
            read.backup(write)
    with closing(sqlite3.connect(destination)) as write:
        # The snapshot is closed before sharing it; workers never write it.
        write.execute("PRAGMA journal_mode=DELETE")
        if write.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("The staged database failed its integrity check.")
    digest = hashlib.sha256()
    with destination.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return {"database": str(destination), "sha256": digest.hexdigest(), "bytes": destination.stat().st_size}


def iter_input_batches(database, *, batch_size=500, warehouse_id=None, since=None, until=None, upper_sample_id=None, include_thing=False):
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 10000:
        raise ValueError("Batch size must be 1–10,000.")
    Store._filters(None, warehouse_id)
    since, until = (timestamp(value) if value else None for value in (since, until))
    if since and until and since > until:
        raise ValueError("Window start must not be after its end.")
    store = Store(database, readonly=True)
    try:
        with store.read_connection() as con:
            mode = con.execute("SELECT value FROM metadata WHERE key='input_kind'").fetchone()
            kind = mode[0] if mode else "recorded-ditto"
            maximum = con.execute("SELECT COALESCE(MAX(sample_id),0) FROM samples").fetchone()[0]
            upper = maximum if upper_sample_id is None else upper_sample_id
            if not isinstance(upper, int) or isinstance(upper, bool) or not 0 <= upper <= maximum:
                raise ValueError("Invalid frozen sample watermark.")
            clauses, args = ["s.model_type='SmartBin'", "p.sample_id<=?"], [upper]
            for column, op, value in (("s.warehouse_id", "=", warehouse_id), ("p.sampled_at", ">=", since), ("p.sampled_at", "<=", until)):
                if value is not None:
                    clauses.append(column + op + "?"); args.append(value)
            columns = "p.sample_id,p.sampled_at," + ",".join("s." + c for c in FEATURE_COLUMNS) + ",s.thing_json"
            cursor = con.execute("SELECT " + columns + " FROM samples p JOIN snapshots s ON s.snapshot_id=p.snapshot_id WHERE " + " AND ".join(clauses) + " ORDER BY p.sampled_at,p.sample_id", args)
            while True:
                raw = cursor.fetchmany(batch_size)
                if not raw:
                    break
                batch = []
                for record in raw:
                    row = dict(record); thing = json.loads(row.pop("thing_json"))
                    row["simulation_time"] = (thing.get("attributes", {}).get("simulation") or {}).get("time")
                    row["input_kind"] = "synthetic-ditto" if kind == "recorded-ditto" and thing.get("attributes", {}).get("isSynthetic") else kind
                    if include_thing:
                        row["thing"] = thing
                    batch.append(row)
                yield batch
    finally:
        store.close()


def stream_export(database, output, *, format="csv", **filters):
    output, database = Path(output).resolve(), Path(database).resolve()
    if format not in ("csv", "jsonl"):
        raise ValueError("Streaming format must be csv or jsonl.")
    if output.exists() or output == database:
        raise ValueError("Use a new export filename; existing files are preserved.")
    output.parent.mkdir(parents=True, exist_ok=True)
    count, digest = 0, hashlib.sha256()
    columns = list(INPUT_COLUMNS) + (["thing"] if filters.get("include_thing") else [])
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output.parent, prefix=".smartbin-stream-", delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=columns) if format == "csv" else None
            if writer:
                writer.writeheader()
            for batch in iter_input_batches(database, **filters):
                for row in batch:
                    digest.update((canonical(row) + "\n").encode()); count += 1
                    if writer:
                        writer.writerow({key: canonical(value) if isinstance(value, (dict, list)) else value for key, value in row.items()})
                    else:
                        stream.write(canonical(row) + "\n")
        if os.name == "nt":
            # Windows rename refuses an existing target and needs no hard-link privilege.
            temporary.rename(output)
        else:
            os.link(temporary, output)  # exclusive publication without replacing an existing file
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    return {"rows": count, "format": format, "row_sha256": digest.hexdigest(), "output": str(output), "batch_size": filters.get("batch_size", 500)}

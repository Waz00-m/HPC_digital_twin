# Laptop development and HPC profiles

The shared implementation is `history/twin_history/scale.py`, `fleet.py`, `streaming.py` and `workloads.py`. Configuration lives in `profiles/`. This workflow preserves the existing live demo and its database. Generated data is isolated and explicitly synthetic.

See [the completed local checks](VALIDATION.md) for measured test coverage and its limits. The live path remains spoofer/sensors → MQTT → Ditto → stored Thing data → Python model jobs → results. Offline development generates isolated Thing-shaped database fixtures before the Python jobs, bypassing MQTT and Ditto.

| Profile | Fleet | Generated history | Workers by default |
| --- | --- | --- | --- |
| laptop | 1 warehouse and 9 generated bins | 27 observations | 1 |
| offline-scale | 150 warehouses with 150 bins each | 45,000 observations | 1 |
| hpc | 150 warehouses with 150 bins each | 1,350,000 observations if explicitly generated | 1, overridden by allocation |

## Lightweight Windows session

From the repository root:

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/laptop/Start-Laptop.ps1 -PauseLive
~~~

`-PauseLive` validates Docker Compose project paths before stopping this project's live containers and history collector. It preserves databases/volumes and leaves other Docker projects alone. Omit it to keep the live services running. The existing live dashboard/spoofer may report unavailable while Ditto is paused.

The launcher creates a new small synthetic DB, runs a one-worker model check and serves the stored fixture at http://127.0.0.1:4323/api/samples. Health and counts are at `/health` and `/api/metrics`. It starts no Docker containers and does not pretend live sensors are connected. This finite fixture is not continuously sampled.

`.runtime/laptop/latest.json` records its database and results path. Previous sessions remain on disk. The original live history stays in `history/.data/things.sqlite3`. Stop the light API or resume the live stack with:

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/laptop/Stop-Laptop.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File Start-DigitalTwin.ps1 -WithHistory
~~~

On Linux/Mac, `bash deploy/laptop/start.sh` uses host Python 3.11+ and runs the API in the foreground; Ctrl+C stops it. `SMARTBIN_PYTHON` selects an interpreter. This optional host-only mode needs Python; the original normal Mac Docker edition still supplies Python inside its container.

## Check 22,500 bins without a live load

~~~powershell
npm.cmd run scale -- plan --profile offline-scale
npm.cmd run scale -- run --profile offline-scale
~~~

The second command creates a new directory under `.runtime/offline-scale/`, including `history.sqlite3`, `dataset.json`, fleet files and model results. It writes batches of at most 500 rows and runs warehouse checks serially. It bypasses MQTT/Ditto. The generated held weights are deterministic test data, not the boss's model.

`logical_readings_per_second` is a workload setting, not a measured rate. `sampled_at` remains wall capture time; the separate `simulation_time` clock is in streaming exports and `thing.attributes.simulation.time`. Generated data has `input_kind=synthetic-offline`. Equal weights retain separate samples and their original `reading_at`.

Generate only the ontology and fleet definitions with:

~~~powershell
npm.cmd run scale -- fleet --profile offline-scale --output ../.runtime/fleet-22500
~~~

Append `--base-owl PATH` when the real base model is available. It must define one warehouse and the configured bin count. Capacities and thresholds are copied from it. Otherwise the configured capacity is demonstration data. Every generated copy is synthetic, including the first, with source identities retained; the physical warehouse is provisioned separately. IDs such as `wh-001-bin-001` are unique in namespace `smartbin-scale`. Edit the base file routinely in Protégé; the full generated OWL is an output, not 22,500 manual entries.

The npm helper runs from `history/`, so explicit relative paths begin there. Existing output files are preserved; choose a new directory for each generation.

## Stream model inputs

The friendly existing fetch command keeps its safety limit. The new exporter reads a complete selection in bounded batches without a global row cap:

~~~powershell
npm.cmd run scale -- export --db PATH_TO_DB --format csv --batch-size 500 --output ../exports/large-inputs.csv
~~~

Filters: `--warehouse-id`, `--since`, `--until`; option `--include-thing` retains full original JSON. CSV/JSONL output adds `input_kind` and `simulation_time`. Output filenames must be new. Failed exports are not published as complete files.

Model tasks receive complete bounded warehouse windows. Oversized tasks fail rather than silently changing model semantics. Warehouse-parallel adapters must declare `PARTITION_BY="warehouse_id"`; coupled models use `--partition fleet --workers 1`. Results preserve input hashes and IDs, failed jobs, and a replayable DB snapshot.

## Live pipeline and target limitations

Ditto discovery now follows cursors, with a default 25,000-Thing guard and GET batches of at most 50. Timed samples commit bounded batches atomically. Native MQTT configuration uses one enforced wildcard subscription per warehouse and separate connection IDs for alternate namespaces.

The optional publisher defaults to a network-free plan:

~~~powershell
node simulator/publish-fleet.mjs --fleet .runtime/fleet-22500/fleet.jsonl --rate 22500
~~~

Publishing requires `--publish`, and fleets above 150 bins also require `--allow-large-fleet`. It uses one client and bounded QoS 1 messages in flight. Its reported rate measures broker acknowledgements, not Ditto or DB persistence. Source policies must be provisioned first. The current SSE-plus-GET collector can miss intermediate complete revisions; notifications and gap notices retain that limitation visibly.

This supports functional development and controlled future load tests. Sustaining 22,500 readings/s, durable delivery, database sizing and retention still require target-site measurements and storage decisions. The existing JavaScript Scenario lab retains its 100-bin safety limit; large model execution uses the new Python route. See [the HPC runbook](hpc/README.md).

# PARAM Shavak runbook

All three project surfaces must run offline. Read [the offline deployment contract](OFFLINE.md) before transferring or installing them; it covers runtime packages, local maps/sources, service images and target acceptance.

The actual HPC changes are in this directory:

- `preflight.sh`: read-only Python/CPU/tool discovery.
- `run-models.sh`: parallel model jobs on one allocated Linux node.
- `job.slurm.sh` and `job.pbs.sh`: editable scheduler templates.
- `collect.sh`: long-running history collector on an approved service host with an existing Ditto endpoint.

No PARAM Shavak machine has been accessed. CPU batch execution is implemented; GPU support depends on the supplied model and site libraries. These scripts do not assume which Shavak variant, scheduler, module names or container permissions exist. They do not install system services or submit jobs automatically.

## Environment and input

Copy the repository with `history/`, `profiles/` and `ontology/`. Load the site's Python 3.11+ module if necessary, then from the repository root:

~~~bash
python3 -m venv history/.venv
export SMARTBIN_ROOT="$PWD"
export SMARTBIN_PYTHON="$SMARTBIN_ROOT/history/.venv/bin/python"
bash deploy/hpc/preflight.sh
~~~

The check adapter needs no pip packages. Add real model dependencies to this environment once supplied. Create a consistent input snapshot on the laptop using SQLite's backup API:

~~~powershell
npm.cmd run scale -- stage --db .data/things.sqlite3 --output ../exports/hpc-input.sqlite3
~~~

Transfer this snapshot to approved HPC storage. Do not copy only the main live DB while a WAL/journal is active. Set the actual paths:

~~~bash
export SMARTBIN_INPUT_DB="/approved/project/hpc-input.sqlite3"
export SMARTBIN_OUTPUT="/approved/project/model-results"
~~~

The runner requires approved node-local scratch in `SMARTBIN_SCRATCH`, or uses site-provided `SLURM_TMPDIR`/`TMPDIR`. It archives a consistent input DB with each result run, then copies that closed snapshot to scratch for workers. Allow space for both copies. All worker DB connections are read only. Scratch is left for site cleanup rather than recursively deleted by the scripts.

## Run or submit

Submit from the repository root. Edit account, queue and resource directives to match the site. Slurm:

~~~bash
sbatch deploy/hpc/job.slurm.sh
~~~

PBS:

~~~bash
qsub -V deploy/hpc/job.pbs.sh
~~~

On an already allocated single node, or an approved standalone workstation:

~~~bash
export SMARTBIN_WORKERS=4
export SMARTBIN_SCRATCH="/approved/node/local/scratch"
bash deploy/hpc/run-models.sh
~~~

Worker count is checked against CPU affinity and `SLURM_CPUS_PER_TASK` when present. BLAS/OpenMP threads are capped at one per worker. Only a bounded number of jobs is submitted to the process pool. This is single-node process parallelism, not a claimed multi-node MPI deployment. The four-CPU/four-GB templates are examples, not model sizing guarantees.

The default adapter is `pipeline-check`, with `prediction=false`. For a supplied model set `SMARTBIN_ADAPTER` to its implemented file. Declare `PARTITION_BY="warehouse_id"` only for independently computable warehouses. For a coupled model use `SMARTBIN_PARTITION=fleet` with one worker. `SMARTBIN_SINCE` and `SMARTBIN_UNTIL` bound capture time. Oversized windows fail instead of running a model on silently truncated input.

## Results and replay

Each new `run-UUID` directory contains an archived `input.sqlite3` and SHA256, `started.json`, one `task-HASH.json` per completed/failed model task, and ordered `results.json` summaries with timings and counts. Failed tasks are retained and produce a nonzero exit status. This directory is the current HPC output interface for the future model-results UI; it is separate from the existing live API's `model_runs` table.

~~~bash
cd "$SMARTBIN_ROOT/history"
"$SMARTBIN_PYTHON" -m twin_history.scale verify-inputs \
  --directory /path/to/run-UUID --task task-HASH.json
~~~

Replay checks the archived DB and reconstructs exact original input rows. It still works after new live data arrives or scratch is cleared.

## Fleet generation and actual transport tests

Inspect `plan --profile hpc` first. On an allocated machine with sufficient disk, the following generates the larger synthetic dataset without publishing network traffic:

~~~bash
cd "$SMARTBIN_ROOT/history"
"$SMARTBIN_PYTHON" -m twin_history.scale run --profile hpc \
  --execute-hpc --no-models --output /approved/scratch/hpc-dataset
~~~

It produces 1,350,000 observations in bounded transactions. It does not prove 22,500 real messages/s. Use the one-worker `offline-scale` profile for laptop coverage.

For an approved existing Ditto service, review generated `fleet.owl`, then run `ontology/import_ontology.py --ontology PATH --namespace smartbin-scale` with `DITTO_URL`, `DITTO_USERNAME` and `DITTO_PASSWORD` in the environment. Configure native MQTT with `DITTO_NAMESPACE=smartbin-scale node mqtt/configure-ditto.mjs`. Node and the simulator's installed MQTT dependency are needed for this provisioning/load route only. Set `MQTT_DITTO_URI` to the broker address reachable by Ditto; namespace-specific connection IDs avoid overwriting the normal demo connection. These are explicit operator actions, never automatic laptop startup.

The load command is `node simulator/publish-fleet.mjs --fleet PATH --broker BROKER --steps 1 --rate 22500 --publish --allow-large-fleet`. Increase load gradually. Broker ACKs are not downstream storage confirmation; measure DB completeness, latency, gaps, backlog and memory separately. No exactly-once or target-rate claim is made.

For the live collector, set `DITTO_URL`, `DITTO_NAMESPACE`, `TWIN_HISTORY_DB` and credentials, then run `bash deploy/hpc/collect.sh` on a site-approved service host. Keep SQLite on node-local storage. Do not run permanent services on a shared login node without site authorization. Durable server-side ingestion/storage for the full target rate, retention and retry guarantees remains a target-infrastructure decision and benchmark.

References: [Slurm sbatch](https://slurm.schedmd.com/sbatch.html), [Ditto paging](https://eclipse.dev/ditto/basic-search.html#paging-with-cursor), [PARAM Shavak](https://cdac.gov.in/index.aspx?id=hpc_ss_param_shavak).

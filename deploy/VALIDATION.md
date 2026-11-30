# Laptop and HPC validation — 27 November 2026

The offline workload was exercised on the development laptop. It generated 150 synthetic warehouses, 22,500 bins and 45,000 observations in batches of at most 500 rows. Every bin retained two observations with an unchanged weight. The CSV export contained all 45,000 rows. The generated OWL contained 22,650 unique individuals and 22,500 bin-to-warehouse links.

All 150 warehouse checks completed with one Windows worker. The actual `deploy/hpc/run-models.sh` launcher also completed all 150 checks on Linux in a network-isolated Docker container limited to two CPUs and 512 MB, using two Python workers and a separate scratch copy. Per-warehouse model input hashes matched the Windows run. Archived-input replay succeeded.

Regression checks passed: 27 Python history/scale tests, 21 Node tests and 16 Mac installer decision/portability tests. All six shell scripts and three PowerShell scripts parsed. The Windows laptop service passed stop, restart and reuse checks; stopping it also stopped the child Python interpreter created by the Windows virtual-environment launcher.

The live SmartBin containers were paused with their volumes preserved. The separate synthetic API was left running on `http://127.0.0.1:4323`; the existing live database was not replaced.

This validates generated data, bounded database reads, model task partitioning and portable launchers. It does not validate PARAM Shavak hardware, a site's scheduler configuration, 22,500 MQTT/DITTO readings per second, or a scientific model. The adapter used was `pipeline-check`, which explicitly reports `prediction=false`. The real 150-bin base OWL and the boss's model have not been supplied.

Local evidence is excluded from the handoff archive: `.runtime/scale-validation-summary.json`, `.runtime/offline-scale-validation-20261127/`, `.runtime/hpc-linux-validation/` and `.runtime/scale-*-tests.log`.

# Offline deployment contract for PARAM Shavak

Recorded 2 December 2026. This requirement applies to ALUMINA, the India foundry simulator and the SmartBin digital-twin suite in this repository. If the third project means a different codebase, that codebase still needs this audit. No PARAM Shavak host has been accessed or certified.

## Runtime inventory

| Surface | Internet at runtime | Prepared local requirements |
| --- | --- | --- |
| ALUMINA 3D experience | None for the experience, scheduling or saved references | Local Three.js, machinery geometry, font, SVG fallback, CSS, browser WebGL drivers or 2D fallback, Python standard-library server |
| India foundry simulator | None for the map, placement, calculation or saved evidence | Local MapLibre/Leaflet/CSS, NASA image tiles, regional roads, settlement labels, India/state boundaries, source archive, compatible Python environment, browser-to-local-Streamlit WebSocket |
| SmartBin dashboard, simulator and history | None when all endpoints are local | Node 20+, installed `mqtt`/`aedes` modules, Python 3.11+ history runtime, approved local Ditto/Mongo/MQTT stack and stored ontology/data |

The India map renders a native MapLibre globe using 487 bundled NASA Blue Marble image tiles (December 2004, source 2 km/pixel), 1,859 generalised Natural Earth road segments and 3,788 GeoNames Indian settlement records. Pan, tilt, zoom, snap, placement, connections and post-run evidence are geographic overlays in the same renderer. The flat vector fallback works without WebGL 2. This is an India satellite overview; there is no elevation terrain, building model, live imagery, street-complete coverage or road routing. `static/geography/manifest.json` records attribution, extent, resolution and hashes. Local tiles are served through Streamlit's `/app/static/geography/` route; keep `enableStaticServing = true` and copy the complete directory. No browser cache or external map server is required.

Streamlit usage statistics were already disabled in `foundry-dashboard/.streamlit/config.toml`. The 3D server now restricts loaded resources and connections to its own origin with CSP. External original citation URLs remain provenance text; the default source buttons open local saved copies. No source refresh, geocoding, CDN, package install or Docker pull belongs in startup.

`shared/offline-sources/` contains 14 archived sources, approximately 37 MB before compression: eight PDFs and six plain-text web snapshots. Seven PDFs match hashes already recorded in the reviewed catalogue. New snapshots are retrieval copies, not new observations or validation of all claims. `catalogue.json` lists file hashes, MIME types, original URLs and dates. Attribution and licences remain bundled. Re-run `archive_sources.py --fetch-missing` only on an explicitly connected preparation machine when a new reviewed source pack is needed; never make it a runtime job.

## Preparation on a connected Linux staging machine

First collect the target's OS, CPU architecture, glibc, Python version, available Node version, graphics/browser support and approved container runtime. Match that environment for native wheels and executables. A Windows `.venv`, Windows `node_modules`, GPU driver or Docker Desktop installation cannot be copied as a Linux runtime.

For the map, choose a supported Python version (the current Windows validation uses Python 3.12) and build a complete local wheelhouse on matching Linux:

```bash
python3 -m venv /approved/staging/foundry-build
/approved/staging/foundry-build/bin/python -m pip install -r foundry-dashboard/requirements.txt
/approved/staging/foundry-build/bin/python -m pip freeze > /approved/transfer/requirements.lock
/approved/staging/foundry-build/bin/python -m pip wheel \
  -r /approved/transfer/requirements.lock --wheel-dir /approved/transfer/wheels
```

Transfer that lockfile and wheelhouse with the source/data bundle. On the disconnected target, using the same Python ABI and compatible Linux platform:

```bash
python3 -m venv foundry-dashboard/.venv
foundry-dashboard/.venv/bin/python -m pip install --no-index \
  --find-links /approved/transfer/wheels -r /approved/transfer/requirements.lock
```

The built frontend files ship in `ui/dist` and `alumina-dashboard/dist`; Node/Tailwind/npm are not needed to run those two frontends. To change/rebuild them offline, stage their locked development dependencies separately.

For SmartBin, prepare Node itself and the simulator's locked runtime modules on compatible Linux. A dedicated copy of `simulator/` can be installed on staging with `npm ci --omit=dev --cache /approved/transfer/npm-cache`; include the resulting compatible runtime modules, or the complete cache and lockfile for `npm ci --offline --omit=dev`. Verify install hooks/native modules on the target-compatible staging environment. History's current pipeline-check adapter uses only Python's standard library; later supplied models may need their own weights, wheels and native libraries.

For live SmartBin, preload every image used by the approved Ditto and MQTT Compose stacks, including Mongo, Ditto services/UI, Swagger, Nginx and Mosquitto. Record immutable image IDs/digests and the exact Compose configuration; do not depend on the upstream default `latest` tags. Export/import images with `docker image save` and `docker image load`, or prepare the site's approved Apptainer equivalent. Docker permissions and image architecture remain site decisions. Start preloaded services with `--pull never --no-build` so missing images fail visibly instead of reaching a registry. Include `ditto/deployment/helm/ditto/swaggerui-config` and all other mounted configuration, not only the Compose YAML.

Keep Ditto, MQTT and any identity provider on loopback or the approved local network. Copy a consistent database backup, ontology and required configuration separately; credentials, live volumes and sensor history are not part of a public source release. Preserve timestamps and distinguish stored/offline data from live sensors. Internet loss alone does not stop local MQTT; loss of the plant network does stop remote sensor arrivals.

## Preflight and launch without downloading

From the repository root on PARAM Shavak:

```bash
foundry-dashboard/.venv/bin/python deploy/hpc/offline_check.py --check-runtime --require-linux
bash deploy/hpc/start-foundry-offline.sh
```

The read-only check validates local assets/modules, built map freshness, telemetry configuration and every saved source hash. It reports OS/architecture/Python/libc; it does not install anything, connect to the internet, certify graphics drivers or claim that live Ditto is present. Node is checked because this contract covers the SmartBin suite too.

The launcher starts/reuses ALUMINA at `127.0.0.1:8001` and the map at `127.0.0.1:8502`. Local HTTP/WebSocket traffic is required even with internet disconnected. For another workstation, use an approved SSH tunnel or a configured local reverse proxy; `127.0.0.1` in a remote visitor's browser refers to that visitor's machine. No public bind is enabled automatically.

For SmartBin's stored synthetic development workflow, see `deploy/laptop/start.sh`; for model execution against an archived database, use the existing HPC runbook. Neither is a replacement for the local live Ditto/MQTT service stack.

## Acceptance on the actual machine

Use a fresh browser profile with empty cache and no WAN route, retain loopback/local-network access, and start from a stopped state. Check both 3D scenes, stage changes, 2D fallback, energy controls, navigation to the map, pan/zoom, placement, a connected simulation, saved source downloads and report tables. Check network logs for DNS/HTTP requests outside the approved local endpoints. Exercise SmartBin with the local services, persisted data and MQTT endpoint; separately verify its stored-history/model replay path. Reboot and repeat from the offline install media.

Target Linux wheels, Node/container payloads and this network-blocked PARAM Shavak acceptance are still pending. The local Windows source/runtime checks do not substitute for them.

Local verification on 2 December 2026: 42 Python tests pass, including rendering the active evidence route with non-loopback socket connections blocked. The 3D check passes for all nine models, entrance interpolation and six independent schedule comparisons. The built map has no tile-image elements; a live browser run completed and revealed evidence on the bundled vectors. Both saved-source interfaces opened local content. The offline source/runtime preflight passed on Windows with all 14 archived hashes checked; it has not been run on PARAM Shavak.

Official preparation references: [pip wheel/download](https://pip.pypa.io/en/stable/cli/pip_download/), [Docker image save](https://docs.docker.com/reference/cli/docker/image/save/), [Streamlit configuration](https://docs.streamlit.io/develop/api-reference/configuration/config.toml).

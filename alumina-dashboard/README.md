# ALUMINA dashboard — complete source

Integrated into the `aluminum-foundry` branch as `alumina-dashboard/`. The header's **Simulation** button opens the scrap-network simulator in `foundry-dashboard/`.

## Touchscreen exhibit

The title screen opens at the main URL. Swipe down to begin and to advance. Swipe up to go back. The camera climbs and flies between fixed stations while both visible operations continue running. Stages one through eight advance after 12 seconds of viewing, and holding the screen keeps the current model looping until the next swipe. The finishing stage waits indefinitely for input. Swiping down from finishing opens Replay and Home in the bottom 30% of the screen. Pointer movement tilts both symbols, and a touch or click triggers a ripple. Replay and starting again from Home both restore the opening blackout and vintage reveal. Arrow keys and the on-screen arrows also move through the stages. Reduced-motion settings use static views and manual navigation.

The energy calculator is available separately at `/energy.html`. The exhibit retains the supplied stage order. Direct links `/#process` and `/#stage-1` through `/#stage-9` open a stage.

## Offline requirement and motion

PARAM Shavak must run all three project surfaces offline. See ../deploy/hpc/OFFLINE.md for the runtime audit, local source library, Linux preparation and target acceptance still required. The touchscreen camera, model animation and locally bundled Manrope font run in the browser. Source buttons open the local archive, and the server restricts automatic asset loading to its own origin.

The engineering explainer now shows operating actions: scrap shrinks into a circulating melt pool, the slab feeds through milling/sawing, work rolls counter-rotate around moving strip, continuous wound-strip coils wind/unwind, a schematic gauge actuator responds, and finishing bands secure a coil. Detail controls pause, restart, scrub and change cycle speed. These are teaching animations with illustrative timing and dimensions, not physical plant predictions. The supplied “Stable rolling” label remains a conceptual stable-feed chapter; AFC/AGC operates during rolling. Casting is included in the material route but has no separate machine chapter.

Serve this folder with the provided `serve.py`/launcher so `/references` and `/source/` can read `../shared/offline-sources`. A generic static host must also publish equivalent local reference routes. The prepared source library is part of this repository integration and must be copied along with the frontend.

## Set up and start both dashboards

On Windows, run [Setup-Alumina.bat](../Setup-Alumina.bat) once with Python 3.12 installed. It prepares `foundry-dashboard/.venv` with the pinned Simulation packages and reuses a compatible environment. Then double-click [Start-Alumina.bat](../Start-Alumina.bat). It starts both apps on loopback, reuses healthy instances and opens the exhibit in your browser.

- 3D dashboard: `http://127.0.0.1:8001/`
- India map: `http://127.0.0.1:8502/`

Logs are written under `../.runtime/`. The 3D frontend needs no npm installation. The map navigation uses the locally bundled daisyUI 5.8.3 button CSS and includes its MIT licence.

Use the launcher's `--no-browser` option to start without opening a window. From the repository root on Windows:

```powershell
.\Start-Alumina.bat --no-browser
```

For an offline setup, pass `--wheelhouse` and the path to a prepared local wheel directory. Supply the matching pinned lockfile with `--requirements` when it is available. Wheels must match the installed Python and operating system. On Linux, run the following from the repository root:

```bash
python3.12 alumina-dashboard/setup.py --wheelhouse /path/to/wheels --requirements /path/to/requirements.lock
foundry-dashboard/.venv/bin/python alumina-dashboard/launch.py --no-browser
```

On an offline Windows workstation, pass those same options to `Setup-Alumina.bat` with Windows wheel and lockfile paths. A setup without `--wheelhouse` may download packages when needed. Startup uses the prepared environment and performs no package installation.

Use `--port 8003 --map-port 8503` to choose other ports. The launcher configures the map button to match. It does not replace services on occupied ports. To run only the 3D source, use `serve.py --no-browser`; the map must already be running. The local server exposes `/health` and redirects `/simulator` to the configured map URL, which can be set with `serve.py --simulator-url http://127.0.0.1:8502/`.

The instructions below describe the original portable source, with the integrated default port now set to 8001.

This package contains the complete source of the aluminium process website built for you: HTML, CSS, JavaScript, original 3D machinery, local fonts and 2D illustrations. It uses plain JavaScript and Three.js. It does not require React, an npm install, a cloud account, a database or ChatGPT sign-in.

## Run on Windows

1. Extract the entire ZIP.
2. Open the `Alumina_Dashboard_Source` folder.
3. For this repository, double-click `START_WINDOWS.bat` to launch both surfaces, or run `py -3 serve.py` for the 3D page alone at `http://127.0.0.1:8001/`.
4. When running `serve.py` directly, keep its terminal open; Ctrl+C stops that server.

You can also run this command from that folder:

```powershell
py -3 serve.py
```

If the `py` launcher is unavailable, use `python serve.py`. On Linux/macOS, use `python3 serve.py`.

If port 8001 is occupied:

```powershell
py -3 serve.py --port 8003
```

An alternative is to open `dist/index.html` with VS Code's Live Server. Use an HTTP server: opening the HTML file directly through `file://` can prevent the JavaScript module and 3D library from loading.

## Files to edit

| File | What it controls |
| --- | --- |
| `dist/index.html` | Page sections, navigation and dashboard structure |
| `dist/style.css` | Cobalt/black palette, typography, spacing and responsive layout |
| `dist/app.js` | Process content, scrolling, buttons, energy model and procedural 3D machinery |
| `dist/assets/` | Local Three.js library, font, schematic illustrations and third-party licences |
| `serve.py` | Optional local development server; not part of the dashboard runtime |
| `scripts/check.mjs` | Optional asset, schedule and 3D geometry verification using Node.js |
| `scripts/create-illustrations.py` | Regenerates the schematic SVG illustrations using Python |
| `INTEGRATION.md` | How to add the dashboard to another project |

## Integrating it

The entire working frontend is in `dist/`. Copy the contents of that folder into a static route in your other project, preserving `index.html`, `style.css`, `app.js` and the `assets/` folder together. See `INTEGRATION.md` for an embedding example and code locations for customisation.

This is currently a presentation dashboard with a local energy-scheduling demonstration. It is not yet connected to live sensors, factory equipment or another project's backend.

## Optional verification

Verified locally on 1 December 2026:

- Supplied checks pass: all nine Three.js models (416 meshes), required assets and six independent energy-schedule comparisons.
- Both browser WebGL scenes render; 2D/3D switching, process-guide stage jumps, previous-stage navigation and energy controls work.
- The India map button is visible on desktop and a 390px mobile viewport and opens the existing map successfully. Returning with the browser Back button refreshes schedule calculations from any restored form values.
- HTTP checks pass for linked assets, JavaScript MIME type, service health and the simulator redirect.
- The launcher starts both services on unused alternate ports, aligns the redirect target with the chosen map port and reuses already healthy services on a second launch. The temporary check instances were stopped; ports 8001 and 8502 remain running.

If Node.js is installed, run:

```text
node scripts/check.mjs
```

The check validates all nine Three.js machinery models, required local assets, task order and timing constraints, and scheduling cost against an independent exhaustive calculation.

## Process interpretation

The supplied route is: Remelt → Milling & sawing → Hot rolling → Spooling → Stable rolling → Cold rolling mill → AFC / AGC → Cold rolling → Finishing.

Cast stock is represented between remelting and milling. “Stable rolling” is retained from the supplied diagram and shown as a conceptual strip-feed stage pending a plant-specific definition. AFC/AGC is shown as a separate explanation chapter but operates as a feedback control layer during rolling.

## Demonstration data

Energy values are illustrative, not factory measurements. Four tasks use 160 kW for 1.25 h, 50 kW for 0.75 h, 100 kW for 2 h and 35 kW for 0.75 h. Both compared schedules consume 463.75 kWh. Peak electricity costs 2.2 times off-peak electricity. The quarter-hour model preserves task order within eight hours, allows waiting and excludes thermal-holding, alloy, maintenance and production constraints.

## 3D and dependencies

Three.js v0.170.0 and the Manrope font are included locally, together with their MIT and SIL Open Font licences. Keep those licence files when redistributing the corresponding assets. The equipment is schematic original geometry. A 2D illustration fallback is available when WebGL cannot run.

This portable export preserves the published website's frontend. The hosted copy's access controls are supplied by its hosting provider; those controls are not present or required in this source package. Add your other project's authentication if access restrictions are needed there.

# Warehouse dashboard

## Ditto-free Python mode

This is the simple data path. Install Python 3.9+, then from the repository root install dependencies with python -m pip install -r backend/requirements.txt and start the broker with docker compose -f mqtt/compose.yml up -d.

Run npm run backend, npm run dashboard, and npm --prefix simulator start in three terminals. Open http://127.0.0.1:4318, connect the local broker, then send a reading. The dashboard is at http://127.0.0.1:4321. Bin setup comes from backend/bins.yaml; latest readings are saved in backend/.data/smartbin.sqlite3. The Python service subscribes to MQTT and provides /api/fleet on port 4324. Set SMARTBIN_CONFIG, SMARTBIN_DB, MQTT_HOST, MQTT_PORT, or SMARTBIN_API_URL to change defaults.

The backend checks message topic and payload identity against the YAML configuration. It stores the latest valid weight per bin and calculates percentage and threshold status when /api/fleet is requested.

## Dashboard behavior

The warehouse view reads the latest weights and model settings from the Python API every three seconds. Choose a warehouse/status filter or select a bin for details. Missing readings and invalid models are shown explicitly; connection failures retain values labelled last known.

Open Scenario lab to compare how one handling team serves the selected bins. Start with the saved “Nine bins · one handling team” draft or the defaults, then press Compare strategies. The result identifies the first job, explains its safety margin, re-runs the queue with a delayed start, and compares three rules under identical demand. Inspect strategy changes the schedule and per-bin outcomes. On small screens a completed comparison moves focus to the result; View results returns there from the form.

Open Bin purposes & demand to configure each bin as Collection (incoming material, empty to 10%) or Inventory (outgoing material, replenish to 90%). Demand is a nonnegative kg/minute magnitude; the purpose controls its direction. Alert percentage is high for Collection, low for Inventory. Capacity and starting weight come from the Python API. Purpose, rates, alert overrides and service times are local scenario assumptions, not changes to bins.yaml or live readings. The warehouse overview uses the configured high-weight alert model.

Duration, delayed team start and travel times are above the expandable settings. Demand burst & uncertainty controls an optional twofold demand burst, minute-to-minute variation, trial count and seed. A seed makes synthetic trials repeatable. The nominal result includes the burst but no random variation; the trial table adds variation. Trial counts are illustrative outcomes, not calibrated real-world probabilities.

Drafts persist in .data/scenarios.json. Loading an old linear draft explicitly converts its signed rate to Collection/Inventory demand; the old single-emptying event is replaced by team service. Settings changes mark previous results as stale. Every comparison starts from a current Python API snapshot. Saved drafts contain configuration, not frozen telemetry or simulation results. Physical execution is not connected; neither comparisons nor saves publish MQTT or change live readings.

Build CSS after HTML/CSS/class changes with npm.cmd run build:css. It uses the installed Tailwind/daisyUI tools from ../simulator/node_modules; no second dependency tree is needed.

Run node server.mjs here only when the Python API is already running. The older Ditto-based path and its import/configuration tools remain in the repository for comparison, but are not needed for this Python mode.

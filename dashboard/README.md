# Warehouse dashboard

## Industrial SmartBin demo

### Docker-only setup on macOS

From the updated `HPC-smartbin` checkout or Mac demo folder, run `./Install-Mac.command` once. Run it again after updating an existing install so Docker rebuilds the images. Use `./Start-Mac.command` for later launches and `./Stop-Mac.command` to stop the stack.

Open the [industrial dashboard](http://127.0.0.1:4321/industrial-start), choose a warehouse count, and open a warehouse from the map. The Docker stack uses port `4321` for the dashboard, `4318` for the simulator, and `4324` for the collector. It stores industrial readings in `backend/.data/smartbin-industrial.sqlite3` and preserves the nine-bin database at `backend/.data/smartbin.sqlite3`.

If a warehouse opens without bins, check the [industrial inventory endpoint](http://127.0.0.1:4321/api/industrial/inventory?warehouses=1&warehouse=1). It should return 150 bins for Warehouse 1. If it reports that the source warehouse configuration is unavailable, rerun `./Install-Mac.command` from the updated folder.

### Python and Bash launcher

Run the launcher from the repository root. Install Python 3.12 or later and Node.js first. For the default local MQTT mode, start Docker with Compose available.

```powershell
python deploy/laptop/smartbin.py setup
python deploy/laptop/smartbin.py start
python deploy/laptop/smartbin.py status
python deploy/laptop/smartbin.py stop
```

On Linux or macOS, use the Bash entry point with the same commands and start options.

```bash
bash deploy/laptop/smartbin.sh setup
bash deploy/laptop/smartbin.sh start
bash deploy/laptop/smartbin.sh status
bash deploy/laptop/smartbin.sh stop
```

Setup prepares the Python environment without starting services. Start runs setup when needed and launches the collector and dashboard in the background. Use `start --restart` to apply new network settings. Stop shuts down the processes managed by this launcher and the local broker if it started that broker. It preserves readings and inventory checkpoints.

If the old Windows launcher already occupies the demo ports, run
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy\laptop\Start-Warehouse3D.ps1 -Stop` once before switching to the Python launcher.

Open [Industrial SmartBin](http://127.0.0.1:4331/) and choose 1–150 warehouses. The selected count defines the map, the warehouse selector and the Scenario Lab selector. Use **Fleet size** to change it. A [direct dashboard link](http://127.0.0.1:4331/warehouse-3d) opens all 150 warehouses by default. Stop the Docker-only Mac stack before using this launcher on the same machine so it can access the local MQTT port.

### Use the dashboard

Drag to explore the India map. Tap a building to descend into its warehouse. A mouse click works too, or use the Warehouse selector and **Open**. The teal roof light marks Warehouse 1. Inside a warehouse, drag to orbit, pinch or scroll to zoom, and tap a bin to inspect its SKU and stock. The bar-chart icon opens the movement panel. Use the flask icon for named what-if presets. The warehouse overview reports handling speed and queue statistics.

Warehouse 1 shows weights from UDP or MQTT received since the collector started. The other warehouses use a fixed bin mapping and weight adjustment. A bin stays blank until its mapped Warehouse 1 bin reports. The dashboard marks an idle feed as last available readings. Scenario Lab uses the available weights as its starting point and labels the result as a projection.

The [Natural Earth India outline](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/) shows stable illustrative warehouse placements.

With the Python and Bash launcher, set `SMARTBIN_DEVELOPER_PASSWORD` privately in your shell environment to a password of at least 12 characters and run `start --developer --restart` to enable MQTT injection. Open the [developer site](http://127.0.0.1:4338/) and sign in as `developer`. For a hosted deployment, use a private, authenticated HTTPS entry and broker-level topic permissions. The local demo broker listens on loopback, and the developer website pins writes to the configured source fleet.

### Connect gateway UDP or direct MQTT

On the Ubuntu receiver, use `bash deploy/laptop/smartbin.sh setup` to prepare dependencies. While the old receiver is still running, use `sudo ss -lunp` to find its UDP port and `ip -br -4 addr` to find the machine's LAN IPv4 address. Stop the old receiver before handing its UDP port to SmartBin.

```bash
bash deploy/laptop/smartbin.sh run
bash deploy/laptop/smartbin.sh status
```

Enter the ESP32 destination port and the receiver machine's LAN IPv4 address. Running `bash deploy/laptop/smartbin.sh` also opens the prompts. Press Return to keep a value shown in brackets, or use `bash deploy/laptop/smartbin.sh start` to launch with saved settings without prompts. To change settings while SmartBin is running, use `bash deploy/laptop/smartbin.sh run --restart`. Change a bin's weight, then check Warehouse 1 and the telemetry window. Use `bash deploy/laptop/smartbin.sh logs` to follow readings in the current terminal.

Use the Python and Bash launcher to configure the gateway or an existing broker. This example uses a broker at `192.168.1.20`, the dashboard machine at `192.168.1.30`, and the ESP32 gateway at `192.168.1.40`. Replace these with your actual addresses. Use the UDP destination port configured on the ESP32. Here that port is `4210`.

```powershell
# Both inputs at once
python deploy/laptop/smartbin.py start --restart --mqtt-host 192.168.1.20 --mqtt-port 1883 --udp-bind 192.168.1.30 --udp-port 4210 --udp-gateway 192.168.1.40

# UDP only
python deploy/laptop/smartbin.py start --restart --udp-only --udp-bind 192.168.1.30 --udp-port 4210 --udp-gateway 192.168.1.40

# Direct MQTT only
python deploy/laptop/smartbin.py start --restart --mqtt-host 192.168.1.20 --mqtt-port 1883
```

- **Gateway UDP.** Point the ESP32 at the dashboard machine's IP and the chosen UDP port. A firewall on that machine must allow inbound UDP on that port from the ESP32. The optional `--udp-gateway` filters by the sender IP. Without `--udp-bind` the listener stays on loopback. Send one UTF-8 JSON object per datagram (up to 4096 bytes), for example `{"warehouseId":"warehouse-demo-150","binId":"bin-001","weightKg":12.55}`. Confirm the gateway's actual packet format and IDs before deployment.
- **Direct MQTT.** Configure the bins and the collector to use the same existing broker. Publish to `smartbin/warehouse-demo-150/bin-001/weight` with the text payload `12.55`, or use the JSON object above with IDs matching the topic. Set `MQTT_USERNAME` and `MQTT_PASSWORD` in your environment if the broker requires them. Set `MQTT_TLS=1` for TLS using the system trust store. External broker and UDP-only modes can start without Docker.

For different UDP JSON keys, set `SMARTBIN_UDP_BIN_FIELD`, `SMARTBIN_UDP_WEIGHT_FIELD`, and `SMARTBIN_UDP_WEIGHT_UNIT` (either `g` or `kg`). For example, set the fields to `device.number` and `reading.net` with unit `g` for `{"device":{"number":70},"reading":{"net":279.05}}`. The UDP port and bind address are configurable and must match the gateway's destination. On a Mac using Docker, pass those options to `./Install-Mac.command` or `./Start-Mac.command`. Keep the gateway filter unset until you confirm which sender address the collector sees. If the old receiver is still running, check its listening port before switching.

The Bangalore UDP gateway sends a two-field packet such as `{"id":50,"weight":266.07}`. SmartBin reads its weight in grams and maps that example to Warehouse 1, `bin-050`. This format works with the default decoder.

Start opens a separate collector log window on supported desktops. In a headless session, use `bash deploy/laptop/smartbin.sh logs` or `bash macos/logs.sh --follow backend` for the Docker Mac setup. Check for accepted packets in that log before checking the dashboard. Both transports update the same latest reading, and the last accepted packet wins if both publish to one bin.

Open the collector's [health endpoint](http://127.0.0.1:4334/health) on the dashboard machine. MQTT reports connected after subscribing. UDP reports whether its socket is listening. Open a bin in Warehouse 1 to verify that a real packet updates its weight.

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

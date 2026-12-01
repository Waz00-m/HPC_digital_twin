# Aluminium demo backend handoff

This demo keeps the existing SmartBin services: Eclipse Ditto stores Things, Mosquitto carries MQTT readings, the dashboard serves a read API, and the history service stores post-Ditto snapshots in SQLite for Python retrieval. The Mac setup maps only illustrative bins and areas from `ontology/aluminium-foundry/example-plant.owl`.

## Mock readings

`ontology/aluminium-foundry/demo-readings.json` contains nine fictional weights in kilograms, with three normal, three attention and three over-capacity examples. The 85% threshold is an illustrative demo assumption. Publish readings with `Send-Aluminium-Demo.command` or `bash macos/publish-demo.sh`. Each MQTT JSON payload includes `binId`, `warehouseId` (the mapped area ID), `weightKg`, `timestamp`, `simulated: true`, `observationMode: "simulated"`, and `sourceSystem: "aluminium-plant-demo"`.

Topics use `smartbin/{area-id}/{DEMO-BIN-ID}/weight`. Ditto accepts only topics mapped to imported demo bins. The incoming mapper keeps the simulation marker and source in the Thing's `features.load.properties`.

## Dashboard API for later integration

While the local stack is running, request:

```http
GET http://127.0.0.1:4321/api/fleet
```

The response has `readAt`, `warehouses` (the existing API field for plant areas), and `bins`. Each bin includes its `id`, `thingId`, `displayName`, `areaName`, `materialType`, `capacityKg`, `weightKg`, `weightPercent`, `alertThresholdPercent`, `status`, `receivedAt`, `source`, `isDemo`, `evidenceStatus`, `simulated`, and `observationMode`. Values without a reading have `hasReading: false` and may omit derived weights. Waseem's dashboard can consume this endpoint later; that dashboard is not part of this backend task.

## Python history pipeline

The history API retrieves the stored Thing snapshots:

```http
GET http://127.0.0.1:4322/api/latest?include_thing=true
```

The host database is `history/.data/things.sqlite3`. Use the supplied Python CLI to fetch a bin's observed history:

```bash
bash macos/python.sh fetch --thing-id smartbin:DEMO-BIN-02 \
  --output /exports/DEMO-BIN-02.json
```

The existing `pipeline-check` proves DB-to-Python retrieval. The team's actual model is not connected; its input schema and adapter still need to be supplied before claiming model predictions.

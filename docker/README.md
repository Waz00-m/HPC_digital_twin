# Industrial Twin Engine — Self-Contained Docker Stack

All Docker files live inside `industrial_twin_engine/docker/` and use **loopback-only ports offset from the legacy SmartBin stack**, so both projects can coexist safely on the same machine.

## Port Map (Loopback-Only `127.0.0.1`)

| Service | Layer | Host Endpoint |
| :--- | :--- | :--- |
| `ite-api` (FastAPI + Pellet/HermiT + UI) | Layer 4 & 7 | `http://127.0.0.1:8085` |
| `ite-mqtt` (Eclipse Mosquitto 2) | Layer 2 | `mqtt://127.0.0.1:1885` |
| `ite-timescaledb` (PostgreSQL 16 + TimescaleDB) | Layer 5a | `127.0.0.1:5433` |
| `ite-graphdb` (Apache Jena Fuseki SPARQL) | Layer 5b | `http://127.0.0.1:3030` |
| `ite-ditto-gateway` (`--profile ditto`) | Layer 3 | `http://127.0.0.1:8095` |

## Commands

```powershell
cd industrial_twin_engine

# 1. Start Core Stack (Mosquitto + TimescaleDB + GraphDB + API + Live MQTT Listener)
docker compose -f docker/docker-compose.yml up -d --build

# 2. Optional: Start Full Stack including Eclipse Ditto (Layer 3)
docker compose -f docker/docker-compose.yml --profile ditto up -d --build

# 3. Stop everything cleanly (preserving volumes)
docker compose -f docker/docker-compose.yml --profile ditto down
```
